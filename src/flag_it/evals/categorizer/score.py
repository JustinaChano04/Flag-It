"""Scores a categorizer against the human labels.

Overall accuracy is re-weighted to the real mix: a sampled row stands for population / sampled rows of its
group. `cant_tell` rows and the targeted extras are left out of it and reported on their own.
"""

from collections import Counter
from dataclasses import dataclass
from typing import Protocol

import pandas as pd

from flag_it.contracts.rules import RuleSet
from flag_it.evals.categorizer.labels import Label, current


class Predictor(Protocol):
    version: str

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame: ...


@dataclass(frozen=True)
class LookupPredictor:
    version: str

    def predict(self, rows: pd.DataFrame) -> pd.DataFrame:
        out = rows[["row_key", "lookup_category", "lookup_confidence"]].rename(
            columns={"lookup_category": "category", "lookup_confidence": "confidence"}
        )
        return out.set_index("row_key")


def scored_frame(
    labels: list[Label], samples: pd.DataFrame, rows: pd.DataFrame, predictions: pd.DataFrame
) -> pd.DataFrame:
    firsts = {k: l for (k, p), l in current(labels).items() if p == "first"}
    frame = samples[samples["row_key"].isin(firsts)].copy()
    frame["true"] = [firsts[k].category for k in frame["row_key"]]
    frame["confidence_label"] = [firsts[k].confidence for k in frame["row_key"]]
    frame["pred"] = predictions.loc[frame["row_key"], "category"].to_numpy()
    frame["pred_conf"] = predictions.loc[frame["row_key"], "confidence"].astype(float).to_numpy()
    frame["correct"] = frame["true"] == frame["pred"]
    pops = rows.groupby(["split", "group"]).size()
    frame["population"] = [pops.get((s, g), 0) for s, g in zip(frame["split"], frame["group"])]
    scorable = ~frame["is_extra"] & (frame["confidence_label"] != "cant_tell")
    per_group = frame[scorable].groupby(["split", "group"]).size()
    frame["weight"] = [
        pop / per_group[(s, g)] if ok else 0.0
        for pop, s, g, ok in zip(frame["population"], frame["split"], frame["group"], scorable)
    ]
    return frame.reset_index(drop=True)


def weighted_accuracy(frame: pd.DataFrame) -> tuple[float, float, int]:
    scored = frame[frame["weight"] > 0]
    if scored.empty:
        return float("nan"), float("nan"), 0
    g = scored.groupby(["split", "group"]).agg(
        n=("correct", "size"), acc=("correct", "mean"), pop=("population", "first")
    )
    w = g["pop"] / g["pop"].sum()
    acc = float((w * g["acc"]).sum())
    var = float((w**2 * g["acc"] * (1 - g["acc"]) / g["n"]).sum())
    return acc, 1.96 * var**0.5, len(scored)


def self_agreement(labels: list[Label]) -> tuple[float, int]:
    now = current(labels)
    pairs = [
        (now[(k, "first")], l)
        for (k, p), l in now.items()
        if p == "relabel" and (k, "first") in now
    ]
    if not pairs:
        return float("nan"), 0
    return sum(a.category == b.category for a, b in pairs) / len(pairs), len(pairs)


def rules_added(rules: RuleSet, category: str) -> set[str]:
    return {r.id for r in rules.rules if r.status == "active" and category in r.applies_to}


def costly_errors(frame: pd.DataFrame, rules: RuleSet) -> list[dict]:
    wrong = frame[(frame["true"] != frame["pred"]) & (frame["confidence_label"] != "cant_tell")]
    counts = Counter(zip(wrong["true"], wrong["pred"]))
    out = []
    for (true, pred), count in counts.most_common():
        missed = sorted(rules_added(rules, true) - rules_added(rules, pred))
        if missed:
            out.append({"true": true, "pred": pred, "count": count, "missed_rules": missed})
    return out


def coverage_curve(frame: pd.DataFrame, thresholds: list[float]) -> list[dict]:
    scored = frame[frame["weight"] > 0]
    cant = frame[~frame["is_extra"] & (frame["confidence_label"] == "cant_tell")]
    total = scored["weight"].sum()
    out = []
    for t in thresholds:
        took = scored[scored["pred_conf"] >= t]
        w = took["weight"].sum()
        out.append(
            {
                "threshold": t,
                "coverage": w / total if total else float("nan"),
                "accuracy": (took["weight"] * took["correct"]).sum() / w if w else float("nan"),
                "cant_tell_below": (cant["pred_conf"] < t).mean() if len(cant) else float("nan"),
            }
        )
    return out
