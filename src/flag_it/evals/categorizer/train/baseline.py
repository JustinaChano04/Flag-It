"""Baseline: the merchant's most common training category, else the MCC lookup."""

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class MerchantMajority:
    version: str = "merchant-majority-v0"
    table: dict[str, tuple[str, float]] = field(default_factory=dict)

    def fit(self, train: pd.DataFrame) -> "MerchantMajority":
        """Majority by summed weight per merchant_norm; ties go to the alphabetically first category,
        so a refit on the same labels gives the same table. Confidence is the majority's weight share.
        """
        sums = train.groupby(["merchant_norm", "category"])["weight"].sum().reset_index()
        sums = sums.sort_values(
            ["merchant_norm", "weight", "category"], ascending=[True, False, True]
        )
        totals = sums.groupby("merchant_norm")["weight"].sum()
        top = sums.drop_duplicates("merchant_norm")
        self.table = {
            m: (c, float(w / totals[m]))
            for m, c, w in zip(top["merchant_norm"], top["category"], top["weight"])
        }
        return self

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        cats, confs = [], []
        for m, lc, lconf in zip(
            rows["merchant_norm"], rows["lookup_category"], rows["lookup_confidence"]
        ):
            c, p = self.table.get(m, (lc, float(lconf)))
            cats.append(c)
            confs.append(p)
        return pd.DataFrame(
            {"category": cats, "confidence": confs}, index=pd.Index(rows["row_key"], name="row_key")
        )
