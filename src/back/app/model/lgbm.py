import joblib
import numpy as np
import pandas as pd
from app.model.base import ETAModel


class LGBMETAModel(ETAModel):
    def __init__(self, path):
        self._model = joblib.load(path)

    @property
    def feature_names(self) -> list[str]:
        m = self._model
        return list(getattr(m, "feature_name_", None) or m.booster_.feature_name())

    def predict(self, X: pd.DataFrame) -> float:
        pred = self._model.predict(X[self.feature_names])
        return float(np.clip(pred, 0, None)[0])