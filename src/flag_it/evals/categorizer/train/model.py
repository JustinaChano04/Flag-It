"""LightGBM categorizer on the v0 features."""

from dataclasses import dataclass, field

import lightgbm as lgb
import pandas as pd

from flag_it.evals.categorizer.config import LgbmParams
from flag_it.evals.categorizer.train.features import Features


@dataclass
class LgbmCategorizer:
    params: LgbmParams
    features: Features
    version: str = "lgbm-v0"
    model: lgb.LGBMClassifier | None = field(default=None, repr=False)

    def fit(self, train: pd.DataFrame) -> "LgbmCategorizer":
        self.features.fit(train)
        self.model = lgb.LGBMClassifier(
            objective="multiclass",
            n_estimators=self.params.n_estimators,
            learning_rate=self.params.learning_rate,
            num_leaves=self.params.num_leaves,
            min_child_samples=self.params.min_child_samples,
            random_state=self.params.seed,
            deterministic=True,
            n_jobs=1,
            verbose=-1,
        ).fit(self.features.transform(train), train["category"], sample_weight=train["weight"])
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        proba = self.model.predict_proba(self.features.transform(rows))
        best = proba.argmax(axis=1)
        return pd.DataFrame(
            {"category": self.model.classes_[best], "confidence": proba.max(axis=1)},
            index=pd.Index(rows["row_key"], name="row_key"),
        )
