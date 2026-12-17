from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app import config
from app.clients import mbta, weather, traffic
from app.errors import ETAError
from app.features import (construir_features, features_paradas,
                          gap_adelante, t_hist_entre_paradas)


def _parse_ts(s: str | None) -> datetime:
    if not s:
        return datetime.now(timezone.utc)
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


class ETAService:
    def __init__(self, traza, paradas, sanitizer, modelo, cum_hist=None):
        self.traza = traza
        self.paradas = paradas
        self.sanitizer = sanitizer
        self.modelo = modelo
        self.cum_hist = cum_hist

    def vehiculos(self, direction_id: int) -> list[dict]:
        return mbta.listar_vehiculos(direction_id)

    def listar_paradas(self, direction_id: int) -> list[dict]:
        return self.paradas.listar(direction_id)

    def _features_extra(self, direction_id, shape_id, vehicle_id, vehiculos,
                        parada, dist) -> dict:
        """Features nuevas de la v2: paradas, histórico entre paradas y colectivo de adelante."""
        todas = self.paradas.listar(direction_id)
        paradas_rest, dist_prox = features_paradas(
            [p["distancia_parada_traza_km"] for p in todas],
            [p["stop_sequence"] for p in todas],
            dist, parada["stop_sequence"], config.MIN_DIST_RESTANTE_KM,
        )
        extra = {"paradas_restantes": paradas_rest, "dist_proxima_parada_km": dist_prox}

        if self.cum_hist is not None:
            extra["t_hist_entre_paradas"] = t_hist_entre_paradas(
                self.cum_hist, direction_id, parada["stop_sequence"], paradas_rest)

        # Colectivo de adelante: mismos criterios que en el pipeline (sin desviados)
        otros = []
        for v in vehiculos:
            if v["id"] == vehicle_id:
                continue
            lon_v, lat_v = v["longitude"], v["latitude"]
            if self.traza.distancia_fuera_de_traza(shape_id, lon_v, lat_v) > config.DESVIO_MAX_M:
                continue
            otros.append((self.traza.distancia_en_traza(shape_id, lon_v, lat_v),
                          v["current_status"]))
        gap, detenido = gap_adelante(dist, otros)
        extra["gap_adelante_km"] = gap
        extra["adelante_detenido"] = detenido
        return extra

    def calcular_eta(self, vehicle_id: str, direction_id: int, stop_id: str) -> dict:
        vehiculos = mbta.listar_vehiculos(direction_id)
        vehiculo = next((v for v in vehiculos if v["id"] == vehicle_id), None)
        if vehiculo is None:
            raise ETAError("El colectivo ya no está circulando en ese sentido", 404)
        parada = self.paradas.obtener(direction_id, stop_id)
        shape_id = config.SHAPE_BY_DIRECTION[direction_id]

        # --- Geometría (antes de llamar a TomTom / clima, para no gastar consultas en vano) ---
        lat, lon = vehiculo["latitude"], vehiculo["longitude"]
        dist = self.traza.distancia_en_traza(shape_id, lon, lat)
        desvio_m = self.traza.distancia_fuera_de_traza(shape_id, lon, lat)
        restante = parada["distancia_parada_traza_km"] - dist
        if restante <= config.MIN_DIST_RESTANTE_KM:
            raise ETAError("El colectivo ya pasó por esa parada o está llegando a ella", 409)

        extra = self._features_extra(direction_id, shape_id, vehicle_id, vehiculos,
                                     parada, dist)

        clima = weather.obtener_clima(lat, lon)
        trafico = traffic.obtener_trafico(lat, lon)
        ts = _parse_ts(vehiculo["updated_at"])

        # --- Sanitización (módulo intercambiable) ---
        raw = self.sanitizer.sanitize(
            {"vehicle": vehiculo, "clima": clima, "trafico": trafico, "timestamp": ts}
        )
        vehiculo, clima, trafico, ts = raw["vehicle"], raw["clima"], raw["trafico"], raw["timestamp"]

        X = construir_features(vehiculo, clima, trafico, ts, dist, restante, extra)

        # --- Predicción (modelo intercambiable) ---
        eta = self.modelo.predict(X)

        return {
            "eta_seconds": round(eta, 1),
            "vehicle": vehiculo,
            "stop": parada,
            "clima": clima,
            "trafico": trafico,
            "horario": {
                "timestamp_utc": ts.isoformat(),
                "hora_boston": ts.astimezone(ZoneInfo("America/New_York")).strftime("%H:%M:%S"),
                "dia_semana": ts.weekday(),
            },
            "distancias": {
                "distancia_en_traza_km": round(dist, 3),
                "distancia_restante_km": round(restante, 3),
                "desvio_traza_m": round(desvio_m, 1),
                "paradas_restantes": extra["paradas_restantes"],
            },
            "v2": {
                # NaN (por ejemplo, sin colectivo adelante) no se puede enviar en JSON
                k: (None if val != val else round(float(val), 3))
                for k, val in extra.items()
            },
        }
    