"""Reads the OSU export and adds the columns sampling and scoring need. Pure except read_raw."""

import re
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from flag_it.evals.categorizer.config import EvalConfig
from flag_it.intake.normalize import merchant_norm
from flag_it.understand.categorize import FALLBACK_CATEGORY, MccLookup

_CONF_LABELS = ((0.9, "high"), (0.7, "medium"))  # anything lower, or unmapped, is "low"


def read_raw(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype={"ROWID": str, "SOURCE_FILE": str}, low_memory=False)


def _words(text: str) -> str:
    return " ".join(re.sub(r"[^A-Z0-9& ]", " ", str(text).upper()).split())


def is_informative(item: str, merchant: str, config: EvalConfig) -> bool:
    """True when the item text names something beyond the merchant: not generic, not the merchant's name."""
    words = _words(item).split()
    units = {u.upper() for u in config.unit_words}
    while words and words[-1] in units:
        words.pop()
    text = " ".join(words)
    if not text or text in {_words(g) for g in config.generic_items}:
        return False
    return not _words(merchant).startswith(text)


def _split_of(day: date, splits: dict) -> str | None:
    for name, (start, end) in splits.items():
        if start <= day <= end:
            return name
    return None


def _conf_label(confidence: float) -> str:
    for floor, label in _CONF_LABELS:
        if confidence >= floor:
            return label
    return "low"


def group_of(seen: bool, conf_label: str, informative: bool) -> str:
    return f"{'seen' if seen else 'new'}/{conf_label}/{'text' if informative else 'generic'}"


def prepare(raw: pd.DataFrame, lookup: MccLookup, config: EvalConfig) -> pd.DataFrame:
    df = raw.copy()
    df["transaction_date"] = pd.to_datetime(df["TRANSACTION_DATE"]).dt.date
    df = df[(df["AMOUNT"] > 0) & (df["transaction_date"] >= config.first_date)].copy()
    df["split"] = [_split_of(d, config.splits) for d in df["transaction_date"]]
    df = df[df["split"].notna()].copy()

    has_id = df["ROWID"].notna()
    df["row_key"] = None
    df.loc[has_id, "row_key"] = df.loc[has_id, "SOURCE_FILE"] + ":" + df.loc[has_id, "ROWID"]
    scored = df.loc[df["split"] != "train", "row_key"]
    if scored.isna().any() or scored.duplicated().any():
        raise ValueError("dev or test rows have missing or duplicate SOURCE_FILE:ROWID keys")

    df["cardholder"] = (
        df["LAST_NAME"].astype(str).str.strip().str.upper()
        + "|"
        + df["FIRST_INITIAL"].astype(str).str.strip().str.upper()
    )
    df["merchant_norm"] = [
        merchant_norm(str(m), str(c)) for m, c in zip(df["MERCHANT"], df["MCC_DESCRIPTION"])
    ]
    found = [lookup.get(str(c)) for c in df["MCC_DESCRIPTION"]]
    df["lookup_category"] = [f[0] if f else FALLBACK_CATEGORY for f in found]
    df["lookup_confidence"] = [f[1] if f else 0.0 for f in found]
    df["lookup_conf_label"] = df["lookup_confidence"].map(_conf_label)
    df["informative"] = [
        is_informative(i, m, config) for i, m in zip(df["ITEM_DESCR"], df["MERCHANT"])
    ]
    train_merchants = set(df.loc[df["split"] == "train", "merchant_norm"])
    df["seen"] = df["merchant_norm"].isin(train_merchants)
    df["group"] = [
        group_of(s, c, i) for s, c, i in zip(df["seen"], df["lookup_conf_label"], df["informative"])
    ]
    return df.reset_index(drop=True)


def train_order(rows: pd.DataFrame, seed: int) -> list[str]:
    """Every keyed training row in one fixed random order: the first 5,000 sit inside the first 10,000."""
    keys = sorted(rows.loc[(rows["split"] == "train") & rows["row_key"].notna(), "row_key"])
    return [keys[i] for i in np.random.RandomState(seed).permutation(len(keys))]
