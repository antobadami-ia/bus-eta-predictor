from typing import Literal

from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import config
from app.errors import ETAError
from app.geo.traza import ProcesadorTraza
from app.geo.paradas import CatalogoParadas
from app.sanitizer.base import RangeSanitizer
from app.model.tramos import TramosETAModel
from app.service import ETAService
from app.clients import traffic
from app.features import COLUMNAS_DISPONIBLES, cargar_tabla_hist

app = FastAPI(title="ETA colectivos MBTA - ruta 1")

# Para cambiar la sanitización o el modelo en el futuro, solo se tocan estas líneas:
sanitizer = RangeSanitizer()
modelo = TramosETAModel(config.MODEL_CERCA_PATH, config.MODEL_LEJOS_PATH,
                        config.UMBRAL_TRAMO_KM)
cum_hist = cargar_tabla_hist(config.TABLA_HIST_PATH)

desconocidas = [c for c in modelo.feature_names if c not in COLUMNAS_DISPONIBLES]
if desconocidas:
    raise RuntimeError(
        f"El modelo usa features que features.py no calcula: {desconocidas}. "
        f"Features del modelo: {modelo.feature_names}"
    )

servicio = ETAService(
    traza=ProcesadorTraza(config.GTFS_ZIP, set(config.SHAPE_BY_DIRECTION.values())),
    paradas=CatalogoParadas(config.PARADAS_CSV, config.GTFS_ZIP, config.SHAPE_BY_DIRECTION),
    sanitizer=sanitizer,
    modelo=modelo,
    cum_hist=cum_hist,
)


class ETARequest(BaseModel):
    vehicle_id: str = Field(..., min_length=1)
    direction_id: Literal[0, 1]
    stop_id: str = Field(..., min_length=1)

@app.exception_handler(ETAError)
async def eta_error_handler(request, exc: ETAError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})


@app.get("/api/vehicles")
def vehicles(direction: int = Query(..., ge=0, le=1)):
    return servicio.vehiculos(direction)


@app.get("/api/stops")
def stops(direction: int = Query(..., ge=0, le=1)):
    return servicio.listar_paradas(direction)


@app.post("/api/eta")
def eta(req: ETARequest):
    return servicio.calcular_eta(req.vehicle_id, req.direction_id, req.stop_id)

@app.get("/api/usage")
def usage():
    return {"tomtom": traffic.uso()}
