import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.features import COLUMNAS_DISPONIBLES


@pytest.fixture
def client():
    modelo_falso = MagicMock()
    modelo_falso.feature_names = list(COLUMNAS_DISPONIBLES)

    with patch("app.geo.traza.ProcesadorTraza"), \
         patch("app.geo.paradas.CatalogoParadas"), \
         patch("app.features.cargar_tabla_hist", return_value={}), \
         patch("app.model.tramos.TramosETAModel", return_value=modelo_falso):
        sys.modules.pop("app.main", None)
        main = importlib.import_module("app.main")
        yield TestClient(main.app)

    sys.modules.pop("app.main", None)