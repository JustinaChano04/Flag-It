"""LightGBM categorizer. Its version names the feature blocks it uses: lgbm-v0, lgbm-v0+merchant_text."""

from dataclasses import dataclass, field

import lightgbm as lgb
import pandas as pd

from flag_it.evals.categorizer.config import LgbmParams
from flag_it.evals.categorizer.train.features import Features


@dataclass
class LgbmCategorizer:
    params: LgbmParams
    features: Features
    version: str = ""
    model: lgb.LGBMClassifier | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.version = self.version or "+".join(["lgbm-v0", *self.features.blocks])

    def fit(self, train: pd.DataFrame) -> "LgbmCategorizer":
        self.features.fit(train)
        self.model = lgb.LGBMClassifier(
            objective="multiclass",
            n_estimators=self.params.n_estimators,
            learning_rate=self.params.learning_rate,
            num_leaves=self.params.num_leaves,
            min_child_samples=self.params.min_child_samples,
            reg_lambda=self.params.reg_lambda,
            random_state=self.params.seed,
            deterministic=True,
            n_jobs=1,
            verbose=-1,
        ).fit(self.features.transform(train), train["category"], sample_weight=train["weight"])
        return self

    def predict_proba(self, rows: pd.DataFrame) -> pd.DataFrame:
        """One column per category seen in training, indexed by `row_key`."""
        return pd.DataFrame(
            self.model.predict_proba(self.features.transform(rows)),
            columns=self.model.classes_,
            index=pd.Index(rows["row_key"], name="row_key"),
        )

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        proba = self.predict_proba(rows)
        return pd.DataFrame({"category": proba.idxmax(axis=1), "confidence": proba.max(axis=1)})
