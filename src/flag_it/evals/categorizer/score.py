"""Scores a categorizer against the human labels.

Overall accuracy is re-weighted to the real mix: a sampled row stands for population / sampled rows of its
group. `cant_tell` rows and the targeted extras are left out of it and reported on their own.

Labels changed on Claude's judgment during review carry `j:` in their note. A model trained on LLM
labels could agree with them because both are LLMs reading the same codebook, so the report gives
accuracy with and without them, and `exclude_judgment` leaves them out of every table.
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


JUDGMENT_TAG = "j:"


def scored_frame(
    labels: list[Label],
    samples: pd.DataFrame,
    rows: pd.DataFrame,
    predictions: pd.DataFrame,
    exclude_judgment: bool = False,
) -> pd.DataFrame:
    firsts = {k: l for (k, p), l in current(labels).items() if p == "first"}
    frame = samples[samples["row_key"].isin(firsts)].copy()
    frame["true"] = [firsts[k].category for k in frame["row_key"]]
    frame["confidence_label"] = [firsts[k].confidence for k in frame["row_key"]]
    frame["used_history"] = [firsts[k].used_history for k in frame["row_key"]]
    frame["judgment"] = [JUDGMENT_TAG in firsts[k].note for k in frame["row_key"]]
    frame["pred"] = predictions.loc[frame["row_key"], "category"].to_numpy()
    frame["pred_conf"] = predictions.loc[frame["row_key"], "confidence"].astype(float).to_numpy()
    frame["correct"] = frame["true"] == frame["pred"]
    pops = rows.groupby(["split", "group"]).size()
    frame["population"] = [pops.get((s, g), 0) for s, g in zip(frame["split"], frame["group"])]
    return reweigh(frame.reset_index(drop=True), exclude_judgment)


def reweigh(frame: pd.DataFrame, exclude_judgment: bool) -> pd.DataFrame:
    """Sets `weight`: population / scored rows of the group, 0 for rows left out of accuracy."""
    frame = frame.copy()
    scorable = ~frame["is_extra"] & (frame["confidence_label"] != "cant_tell")
    if exclude_judgment:
        scorable &= ~frame["judgment"]
    per_group = frame[scorable].groupby(["split", "group"]).size()
    frame["weight"] = [
        pop / per_group[(s, g)] if ok else 0.0
        for pop, s, g, ok in zip(frame["population"], frame["split"], frame["group"], scorable)
    ]
    return frame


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


def per_category(frame: pd.DataFrame, exclude_judgment: bool = False) -> pd.DataFrame:
    """Recall and precision per category on every labeled row that is not `cant_tell`, extras
    included and unweighted: the extras are where the rare categories are."""
    rows = frame[frame["confidence_label"] != "cant_tell"]
    if exclude_judgment:
        rows = rows[~rows["judgment"]]
    cats = sorted(set(rows["true"]) | set(rows["pred"]))
    out = []
    for c in cats:
        true_c, pred_c = rows["true"] == c, rows["pred"] == c
        hit = (true_c & pred_c).sum()
        out.append(
            {
                "category": c,
                "support": int(true_c.sum()),
                "recall": hit / true_c.sum() if true_c.any() else float("nan"),
                "precision": hit / pred_c.sum() if pred_c.any() else float("nan"),
            }
        )
    return pd.DataFrame(out)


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


_SLICE_NAMES = {
    "seen": {True: "seen", False: "new"},
    "informative": {True: "text", False: "generic"},
    "used_history": {True: "label needed history", False: "label from the row alone"},
}


def slice_accuracy(frame: pd.DataFrame, column: str) -> dict[str, tuple[float, int]]:
    scored = frame[frame["weight"] > 0]
    out = {}
    for value, part in scored.groupby(column):
        w = part["weight"]
        out[_SLICE_NAMES[column][bool(value)]] = (
            float((w * part["correct"]).sum() / w.sum()),
            len(part),
        )
    return out


def _pct(x: float) -> str:
    return "n/a" if x != x else f"{100 * x:.1f}%"


def render_markdown(
    model_version, set_names, frame, labels, rules, thresholds, exclude_judgment=False
) -> str:
    acc, margin, n = weighted_accuracy(frame)
    agree, pairs = self_agreement(labels)
    extras = frame[frame["is_extra"] & (frame["confidence_label"] != "cant_tell")]
    if exclude_judgment:
        extras = extras[~extras["judgment"]]
    n_judgment = int(frame["judgment"].sum())
    lines = [
        f"# Categorizer report: {model_version} on {', '.join(set_names)}",
        "",
        "## Accuracy",
        "",
        f"- Overall, re-weighted to the real mix: **{_pct(acc)} ± {_pct(margin)}** (n = {n})"
        + (f", without the {n_judgment} `j:` labels" if exclude_judgment and n_judgment else ""),
    ]
    if n_judgment and not exclude_judgment:
        j_acc, j_margin, j_n = weighted_accuracy(reweigh(frame, exclude_judgment=True))
        lines.append(
            f"- Without the {n_judgment} labels changed on Claude's judgment (`j:`): "
            f"{_pct(j_acc)} ± {_pct(j_margin)} (n = {j_n})"
        )
    lines += [
        f"- Labeler self-agreement (ceiling): {_pct(agree)} (n = {pairs})",
        "",
        "## Slices",
        "",
        "| Slice | Accuracy | n |",
        "|---|---|---|",
    ]
    for column in ("seen", "informative", "used_history"):
        for name, (a, k) in slice_accuracy(frame, column).items():
            lines.append(f"| {name} | {_pct(a)} | {k} |")
    if len(extras):
        lines.append(
            f"| targeted extras (unweighted) | {_pct(extras['correct'].mean())} | {len(extras)} |"
        )
    lines += [
        "",
        "## Per category",
        "",
        "Every labeled row except `cant_tell`, extras included, unweighted.",
        "",
        "| Category | Support | Recall | Precision |",
        "|---|---|---|---|",
    ]
    for r in per_category(frame, exclude_judgment).itertuples():
        lines.append(f"| {r.category} | {r.support} | {_pct(r.recall)} | {_pct(r.precision)} |")
    lines += [
        "",
        "## Costly errors",
        "",
        "Mistakes where the true category runs rules the predicted one doesn't.",
        "",
    ]
    errors = costly_errors(frame[~frame["judgment"]] if exclude_judgment else frame, rules)
    lines += (
        ["| True | Predicted | Rows | Rules skipped |", "|---|---|---|---|"]
        + [
            f"| {e['true']} | {e['pred']} | {e['count']} | {', '.join(e['missed_rules'])} |"
            for e in errors
        ]
        if errors
        else ["None."]
    )
    lines += [
        "",
        "## Coverage by confidence",
        "",
        "| Accept at ≥ | Coverage | Accuracy of accepted | `cant_tell` rows below |",
        "|---|---|---|---|",
    ]
    for p in coverage_curve(frame, thresholds):
        lines.append(
            f"| {p['threshold']:.1f} | {_pct(p['coverage'])} | {_pct(p['accuracy'])} | {_pct(p['cant_tell_below'])} |"
        )
    counts = frame["confidence_label"].value_counts().to_dict()
    lines += [
        "",
        "## Labels",
        "",
        f"- {len(frame)} labeled rows: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())),
        f"- `cant_tell` share: {_pct(counts.get('cant_tell', 0) / len(frame)) if len(frame) else 'n/a'}",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    import argparse
    from pathlib import Path

    from flag_it.contracts.rules import load_rules
    from flag_it.evals.categorizer.config import load_config
    from flag_it.evals.categorizer.data import prepare, read_raw
    from flag_it.evals.categorizer.labels import read_labels
    from flag_it.understand.categorize import load_lookup

    parser = argparse.ArgumentParser(prog="python -m flag_it.evals.categorizer.score")
    parser.add_argument("sets", nargs="+", help="sample sets to score together, such as pilot dev2")
    parser.add_argument("--llm-model", help="score this model's LLM labels instead of the lookup")
    parser.add_argument("--prompt-version", help="LLM prompt version (default: the current one)")
    parser.add_argument(
        "--exclude-judgment",
        action="store_true",
        help="leave out the labels changed on Claude's judgment (`j:` in the note)",
    )
    args = parser.parse_args(argv)
    config, rules = load_config(), load_rules()
    lookup = load_lookup(rules)
    rows = prepare(read_raw(config.data_path), lookup, config)
    samples = pd.concat(
        pd.read_csv(Path("evals/categorizer/samples") / f"{s}.csv") for s in args.sets
    )
    if args.llm_model:
        # imported here: trust.py imports this module
        from flag_it.evals.categorizer.labels import codebook_version
        from flag_it.evals.categorizer.llm.prompt import PROMPT_VERSION
        from flag_it.evals.categorizer.llm.store import latest, read_llm_labels
        from flag_it.evals.categorizer.llm.trust import LlmPredictor

        prompt = args.prompt_version or PROMPT_VERSION
        book = codebook_version()
        predictor = LlmPredictor(
            f"{args.llm_model}-{prompt}-{book}",
            latest(read_llm_labels(), args.llm_model, prompt, book),
            config.llm.confidence_scores,
        )
    else:
        predictor = LookupPredictor(lookup.version)
    labels = read_labels()
    frame = scored_frame(
        labels,
        samples,
        rows,
        predictor.predict(rows[rows["row_key"].isin(samples["row_key"])]),
        exclude_judgment=args.exclude_judgment,
    )
    suffix = "-no-j" if args.exclude_judgment else ""
    out = (
        Path("evals/categorizer/reports") / f"{'+'.join(args.sets)}-{predictor.version}{suffix}.md"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        render_markdown(
            predictor.version,
            args.sets,
            frame,
            labels,
            rules,
            config.coverage_thresholds,
            args.exclude_judgment,
        )
    )
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
