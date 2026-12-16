import math
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from app.features import (COLUMNAS_DISPONIBLES, construir_features, features_paradas,
                          gap_adelante, t_hist_entre_paradas)
from app.model.tramos import TramosETAModel

VEHICULO = {"direction_id": 0, "current_status": "IN_TRANSIT_TO", "occupancy_status": "FULL"}
CLIMA = {"temperature_2m": 4.1, "precipitation": 0.0, "relative_humidity_2m": 81,
         "weather_code": 3, "is_day": 0}
TRAFICO = {"current_speed": 12.0, "free_flow_speed": 17.0,
           "current_travel_time": 196.0, "freeflow_travel_time": 138.0}
TS = datetime(2026, 12, 4, 15, 0, tzinfo=timezone.utc)
EXTRA = {"paradas_restantes": 2, "dist_proxima_parada_km": 0.3, "t_hist_entre_paradas": 120.0,
         "gap_adelante_km": 0.8, "adelante_detenido": 1.0}


def _construir():
    return construir_features(VEHICULO, CLIMA, TRAFICO, TS, 2.971, 0.585, EXTRA)


def test_se_calculan_todas_las_columnas():
    X = _construir()
    assert set(X.columns) == set(COLUMNAS_DISPONIBLES)
    assert len(X) == 1


def test_valores_derivados():
    X = _construir()
    assert X["eta_teorico_actual"].iloc[0] == pytest.approx(0.585 / 12.0 * 3600)
    assert X["ratio_velocidad"].iloc[0] == pytest.approx(12.0 / 17.0)
    assert X["occupancy_encoded"].iloc[0] == 3
    assert X["es_fin_de_semana"].iloc[0] == 0


def test_features_de_paradas():
    restantes, prox = features_paradas([0.5, 1.0, 1.5, 2.0], [1, 2, 3, 4], 0.7, 3, 0.03)
    assert restantes == 2
    assert prox == pytest.approx(0.3)


def test_tiempo_historico_entre_paradas():
    cum = {0: {1: 60.0, 2: 150.0, 3: 270.0}}
    assert t_hist_entre_paradas(cum, 0, 3, 2) == 120.0


def test_colectivo_de_adelante():
    otros = [(0.5, "IN_TRANSIT_TO"), (1.8, "STOPPED_AT"), (2.5, "IN_TRANSIT_TO")]
    gap, detenido = gap_adelante(1.0, otros)
    assert gap == pytest.approx(0.8)
    assert detenido == 1.0


def test_sin_colectivo_adelante():
    gap, detenido = gap_adelante(1.0, [])
    assert math.isnan(gap) and math.isnan(detenido)


@pytest.mark.parametrize("distancia, esperado", [(0.5, 100.0), (1.0, 900.0), (3.0, 900.0)])
def test_eleccion_del_modelo_segun_distancia(distancia, esperado):
    cerca, lejos = MagicMock(), MagicMock()
    cerca.predict.return_value = 100.0
    lejos.predict.return_value = 900.0
    with patch("app.model.tramos.LGBMETAModel", side_effect=[cerca, lejos]):
        modelo = TramosETAModel("cerca.pkl", "lejos.pkl", 1.0)
    X = pd.DataFrame([{"distancia_restante_km": distancia}])
    assert modelo.predict(X) == esperado