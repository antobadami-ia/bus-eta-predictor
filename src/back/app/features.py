import json
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

# Todas las columnas que esta función puede producir. Cada modelo usa solo las suyas.
COLUMNAS_DISPONIBLES = [
    "direction_id", "distancia_en_traza", "current_speed", "free_flow_speed",
    "current_travel_time", "freeflow_travel_time", "hora_sin", "hora_cos",
    "current_status_encoded", "dia_semana", "es_fin_de_semana", "occupancy_encoded",
    "distancia_restante_km", "eta_teorico_freeflow", "eta_teorico_actual",
    "ratio_velocidad", "ratio_tiempo_via", "progreso_recorrido",
    "temperature_2m", "precipitation", "relative_humidity_2m", "weather_code",
    "is_day_encoded",
    "paradas_restantes", "dist_proxima_parada_km", "t_hist_entre_paradas",
    "gap_adelante_km", "adelante_detenido",
]

CATEGORICAS = ["direction_id", "current_status_encoded", "dia_semana",
               "occupancy_encoded", "weather_code", "is_day_encoded"]

STATUS_MAP = {"STOPPED_AT": 0, "IN_TRANSIT_TO": 1}   # INCOMING_AT (no mapeado) -> 1
OCCUPANCY_MAP = {"MANY_SEATS_AVAILABLE": 1, "FEW_SEATS_AVAILABLE": 2, "FULL": 3}


def _div(a, b):
    return a / b if b else float("nan")


def cargar_tabla_hist(path) -> dict:
    """JSON {direccion: {secuencia: segundos acumulados}} -> claves enteras."""
    with open(path) as f:
        raw = json.load(f)
    return {int(d): {int(k): float(v) for k, v in s.items()} for d, s in raw.items()}


def features_paradas(dist_paradas, seq_paradas, dist_bus, seq_objetivo, min_dist):
    """paradas_restantes y distancia a la próxima parada (igual que en el pipeline)."""
    dist = np.asarray(dist_paradas, dtype=float)
    seq = np.asarray(seq_paradas)
    futuras = (dist - dist_bus) > min_dist
    paradas_restantes = int(((seq <= seq_objetivo) & futuras).sum())
    dist_prox = float((dist[futuras] - dist_bus).min())
    return paradas_restantes, dist_prox


def t_hist_entre_paradas(cum_hist: dict, direction_id: int, seq_objetivo: int,
                         paradas_restantes: int) -> float:
    c = cum_hist[direction_id]
    seq_prox = seq_objetivo - paradas_restantes + 1
    return c[seq_objetivo] - c[seq_prox]


def gap_adelante(dist_propia, otros):
    """otros: [(distancia_en_traza_km, current_status)] de los demás colectivos
    del mismo sentido, sin los que van desviados."""
    delante = [(d, s) for d, s in otros if d > dist_propia]
    if not delante:
        return float("nan"), float("nan")
    d, s = min(delante, key=lambda x: x[0])
    return d - dist_propia, float(s == "STOPPED_AT")


def construir_features(vehicle: dict, clima: dict, trafico: dict, ts: datetime,
                       distancia_en_traza: float, distancia_restante: float,
                       extra: dict | None = None) -> pd.DataFrame:
    seg = ts.hour * 3600 + ts.minute * 60 + ts.second
    cs, ff = trafico["current_speed"], trafico["free_flow_speed"]
    ct, ft = trafico["current_travel_time"], trafico["freeflow_travel_time"]
    boston = ts.astimezone(ZoneInfo("America/New_York"))

    fila = {
        "direction_id": int(vehicle["direction_id"]),
        "distancia_en_traza": distancia_en_traza,
        "current_speed": cs,
        "free_flow_speed": ff,
        "current_travel_time": ct,
        "freeflow_travel_time": ft,
        "hora_sin": float(np.sin(2 * np.pi * seg / 86400)),
        "hora_cos": float(np.cos(2 * np.pi * seg / 86400)),
        "current_status_encoded": STATUS_MAP.get(vehicle["current_status"], 1),
        "dia_semana": ts.weekday(),                       # UTC, como en el pipeline
        "es_fin_de_semana": int(boston.weekday() >= 5),
        "occupancy_encoded": OCCUPANCY_MAP.get(vehicle["occupancy_status"], 1),
        "distancia_restante_km": distancia_restante,
        "eta_teorico_freeflow": _div(distancia_restante, ff) * 3600,
        "eta_teorico_actual": _div(distancia_restante, cs) * 3600,
        "ratio_velocidad": _div(cs, ff),
        "ratio_tiempo_via": _div(ct, ft),
        "progreso_recorrido": _div(distancia_en_traza, distancia_en_traza + distancia_restante),
        # clima
        "temperature_2m": clima.get("temperature_2m"),
        "precipitation": clima.get("precipitation"),
        "relative_humidity_2m": clima.get("relative_humidity_2m"),
        "weather_code": clima.get("weather_code"),
        "is_day_encoded": clima.get("is_day"),
    }
    if extra:
        fila.update(extra)

    X = pd.DataFrame([fila])
    for col in CATEGORICAS:
        if col in X.columns:
            X[col] = X[col].astype("category")
    return X