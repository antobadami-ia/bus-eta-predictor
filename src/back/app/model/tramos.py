import pandas as pd
from app.model.base import ETAModel
from app.model.lgbm import LGBMETAModel


class TramosETAModel(ETAModel):
    """Dos modelos: uno para cuando falta menos de `umbral_km` y otro para el resto."""

    def __init__(self, path_cerca, path_lejos, umbral_km: float = 1.0):
        self.cerca = LGBMETAModel(path_cerca)
        self.lejos = LGBMETAModel(path_lejos)
        self.umbral_km = umbral_km

    @property
    def feature_names(self) -> list[str]:
        return sorted(set(self.cerca.feature_names) | set(self.lejos.feature_names))

    def predict(self, X: pd.DataFrame) -> float:
        d = float(X["distancia_restante_km"].iloc[0])
        return (self.cerca if d < self.umbral_km else self.lejos).predict(X)