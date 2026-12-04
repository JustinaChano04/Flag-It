"""Features for the trained categorizer. v0: the original columns only (decisions.md 2026-12-03).

Everything learned (merchant buckets, MCC levels, the TF-IDF vocabulary) is fit on training rows only.
v0 uses only the row itself; later features that read history must use earlier-dated rows only.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

RARE = "__rare__"


@dataclass
class Features:
    min_merchant_count: int = 5
    max_terms: int = 300
    merchants: list[str] = field(default_factory=list)
    mccs: list[str] = field(default_factory=list)
    tfidf: TfidfVectorizer | None = None

    def fit(self, train: pd.DataFrame) -> "Features":
        counts = train["merchant_norm"].value_counts()
        self.merchants = sorted(counts[counts >= self.min_merchant_count].index) + [RARE]
        self.mccs = sorted(train["MCC_DESCRIPTION"].astype(str).unique()) + [RARE]
        self.tfidf = TfidfVectorizer(
            token_pattern=r"(?u)\b[A-Za-z][A-Za-z]+\b",
            lowercase=True,
            min_df=3,
            max_features=self.max_terms,
            sublinear_tf=True,
        ).fit(train["ITEM_DESCR"].fillna("").astype(str))
        return self

    @property
    def names(self) -> list[str]:
        return ["mcc", "merchant", "amount"] + [
            f"item_{t}" for t in self.tfidf.get_feature_names_out()
        ]

    def transform(self, rows: pd.DataFrame) -> pd.DataFrame:
        known_m, known_c = set(self.merchants), set(self.mccs)
        merchant = [m if m in known_m else RARE for m in rows["merchant_norm"]]
        mcc = [c if c in known_c else RARE for c in rows["MCC_DESCRIPTION"].astype(str)]
        text = self.tfidf.transform(rows["ITEM_DESCR"].fillna("").astype(str)).toarray()
        out = pd.DataFrame(text, columns=self.names[3:], index=rows.index)
        out.insert(0, "amount", rows["AMOUNT"].astype(float).to_numpy())
        out.insert(0, "merchant", pd.Categorical(merchant, categories=self.merchants))
        out.insert(0, "mcc", pd.Categorical(mcc, categories=self.mccs))
        return out.astype({c: np.float32 for c in out.columns if c.startswith("item_")})
