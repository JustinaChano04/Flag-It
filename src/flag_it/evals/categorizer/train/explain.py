"""Where a LightGBM categorizer loses accuracy and what it leans on, on the temporal folds.

Three views of the same out-of-fold predictions (each fold trains on earlier quarters only):
- Errors: accuracy and share of all errors by slice, per-category recall and precision, and the
  most common confusions. This says where accuracy is lost.
- SHAP: each feature's contribution to the predicted category's score (LightGBM's own TreeSHAP,
  `pred_contrib=True`), summed by feature group. On wrong rows, the contribution to the predicted
  category minus the contribution to the labeled one says which features pushed the model wrong.
- Interactions: gain of every split, credited to each feature split on above it in the same tree
  (the xgbfir measure). A pair with high gain is one the trees already combine.

SHAP shows use, not value: a feature the model leans on may add nothing the others don't, and
correlated features (`merchant` and the merchant-name n-grams) split credit between them. Whether
a feature helps is measured by `cv` ablation. Scores are against the Haiku labels.
"""

from collections import defaultdict

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

from flag_it.evals.categorizer.train import cv

GROUPS = {"mcc": "mcc", "merchant": "merchant", "amount": "amount"}
PREFIXES = {
    "item_": "item words",
    "mchr_": "merchant n-grams",
    "mword_": "merchant words",
    "ichr_": "item n-grams",
}
MERCHANT_SIZES = [(1, "1 labeled row"), (5, "2-4"), (20, "5-19"), (np.inf, "20 or more")]
AMOUNT_BANDS = [(25, "under $25"), (100, "$25-100"), (500, "$100-500"), (np.inf, "$500 or more")]


def group_of(feature: str) -> str:
    if feature in GROUPS:
        return GROUPS[feature]
    for prefix, group in PREFIXES.items():
        if feature.startswith(prefix):
            return group
    raise ValueError(feature)


def _band(value: float, bands: list[tuple[float, str]]) -> str:
    return next(name for upper, name in bands if value < upper)


def interaction_gain(trees: pd.DataFrame) -> dict[tuple[str, str], float]:
    """Each split's gain credited to every other feature split on above it in its tree. Keys are
    sorted feature pairs. `trees` is `Booster.trees_to_dataframe()`."""
    splits = trees[trees["split_feature"].notna()]
    out: dict[tuple[str, str], float] = defaultdict(float)
    for _, tree in splits.groupby("tree_index"):
        parent = dict(zip(tree["node_index"], tree["parent_index"]))
        feature = dict(zip(tree["node_index"], tree["split_feature"]))
        for node, f, gain in zip(tree["node_index"], tree["split_feature"], tree["split_gain"]):
            above, up = set(), parent[node]
            while isinstance(up, str):  # the root's parent is missing
                above.add(feature[up])
                up = parent.get(up)
            for a in above - {f}:
                out[tuple(sorted((a, f)))] += float(gain)
    return dict(out)


def _explain_fold(build, train: pd.DataFrame, fit_idx, held_idx, fold: int):
    fit, held = train.iloc[fit_idx], train.iloc[held_idx]
    model = build().fit(fit)
    oof = cv.predict_held(model, fit, held, 0, fold).assign(amount=held["AMOUNT"].to_numpy())
    x = model.features.transform(held)
    names = list(x.columns)
    classes = list(model.model.classes_)
    contrib = model.model.predict(x, pred_contrib=True).reshape(len(x), len(classes), -1)
    contrib = contrib[:, :, : len(names)]  # the last column is the bias
    rows = np.arange(len(x))
    pred_k = np.array([classes.index(p) for p in oof["pred"]])
    used = pd.DataFrame(contrib[rows, pred_k], columns=names, index=oof.index)
    # on wrong rows: how much each feature favored the predicted category over the labeled one
    wrong = (oof["pred"] != oof["true"]) & oof["true"].isin(classes)
    true_k = np.array([classes.index(t) if t in classes else -1 for t in oof["true"]])
    w = wrong.to_numpy()
    misled = pd.DataFrame(
        contrib[rows[w], pred_k[w]] - contrib[rows[w], true_k[w]],
        columns=names,
        index=oof.index[w],
    )
    pairs = interaction_gain(model.model.booster_.trees_to_dataframe())
    return oof, used, misled, pairs


def explain_folds(build, train: pd.DataFrame, folds: int, n_jobs: int = 1):
    """Out-of-fold predictions on the temporal folds, with per-row SHAP for the predicted category
    (`used`), the wrong rows' push toward the wrong category (`misled`), and interaction gain
    summed over the folds' models. Rows are aligned by index across the three frames."""
    train = train.reset_index(drop=True)
    train = train.assign(merchant_rows=train.groupby("merchant_norm")["row_key"].transform("size"))
    jobs = [
        delayed(_explain_fold)(build, train, fit_idx, held_idx, fold)
        for fold, (fit_idx, held_idx) in enumerate(cv.fold_indices(train, "temporal", folds, 0))
    ]
    parts = Parallel(n_jobs=n_jobs)(jobs)
    oof = pd.concat([p[0] for p in parts], ignore_index=True)
    # feature vocabularies differ by fold: a word missing from a fold contributes 0 there
    used = pd.concat([p[1] for p in parts], ignore_index=True).fillna(0.0)
    offsets = np.cumsum([0] + [len(p[0]) for p in parts[:-1]])
    misled = pd.concat([p[2].set_axis(p[2].index + off) for p, off in zip(parts, offsets)]).fillna(
        0.0
    )
    pairs: dict[tuple[str, str], float] = defaultdict(float)
    for p in parts:
        for k, v in p[3].items():
            pairs[k] += v
    return oof, used, misled, dict(pairs)


def by_group(contrib: pd.DataFrame, absolute: bool = True) -> pd.DataFrame:
    """Per row, the contributions summed within each feature group (absolute values first, unless
    `absolute` is False)."""
    values = contrib.abs() if absolute else contrib
    return values.T.groupby(group_of).sum().T


def slice_table(oof: pd.DataFrame) -> pd.DataFrame:
    """Weighted accuracy and share of all (weighted) errors, per slice."""
    wrong = (oof["pred"] != oof["true"]) * oof["weight"]
    total_wrong = wrong.sum()
    slices = {
        "seen": oof["merchant_seen"].map(
            {True: "merchant seen by the fold", False: "merchant new"}
        ),
        "text": oof["informative"].map({True: "item text says what", False: "generic item text"}),
        "merchant size": oof["merchant_rows"].map(lambda n: _band(n, MERCHANT_SIZES)),
        "amount": oof["amount"].map(lambda a: _band(a, AMOUNT_BANDS)),
        "label": oof["weight"].map(lambda w: "sure" if w >= 1 else "best guess"),
    }
    out = []
    for kind, values in slices.items():
        for value, part in oof.groupby(values, sort=False):
            w = part["weight"]
            out.append(
                {
                    "slice": kind,
                    "value": value,
                    "rows": len(part),
                    "accuracy": float((w * (part["pred"] == part["true"])).sum() / w.sum()),
                    "share_of_errors": float(wrong[part.index].sum() / total_wrong),
                }
            )
    order = {name: i for i, (_, name) in enumerate(MERCHANT_SIZES + AMOUNT_BANDS)}
    frame = pd.DataFrame(out)
    frame["_o"] = frame["value"].map(order).fillna(-1)
    return frame.sort_values(["slice", "_o", "value"], kind="stable").drop(columns="_o")


def category_table(oof: pd.DataFrame) -> pd.DataFrame:
    w = oof["weight"]
    out = []
    for c in sorted(set(oof["true"]) | set(oof["pred"])):
        t, p = oof["true"] == c, oof["pred"] == c
        hit = (w * (t & p)).sum()
        out.append(
            {
                "category": c,
                "rows": int(t.sum()),
                "recall": hit / w[t].sum() if t.any() else np.nan,
                "precision": hit / w[p].sum() if p.any() else np.nan,
            }
        )
    return pd.DataFrame(out).sort_values("rows", ascending=False)


def confusions(oof: pd.DataFrame, top: int = 15) -> pd.DataFrame:
    wrong = oof[oof["pred"] != oof["true"]]
    counts = wrong.groupby(["true", "pred"])["weight"].agg(["size", "sum"]).reset_index()
    counts["share_of_errors"] = counts["sum"] / wrong["weight"].sum()
    return counts.sort_values("sum", ascending=False).head(top)


def _pct(x: float) -> str:
    return "n/a" if pd.isna(x) else f"{100 * x:.1f}%"


def _share_columns(oof: pd.DataFrame, groups: pd.DataFrame) -> dict[str, pd.Series]:
    correct = oof["pred"] == oof["true"]
    picks = {
        "All": slice(None),
        "Seen": oof["merchant_seen"],
        "New": ~oof["merchant_seen"],
        "Right": correct,
        "Wrong": ~correct,
        "Text": oof["informative"],
        "Generic": ~oof["informative"],
    }
    out = {}
    for name, pick in picks.items():
        mean = groups[pick].mean()
        out[name] = mean / mean.sum()
    return out


def render_markdown(
    version: str,
    oof: pd.DataFrame,
    used: pd.DataFrame,
    misled: pd.DataFrame,
    pairs: dict[tuple[str, str], float],
    designs: list[str],
) -> str:
    s = cv.summarize(oof)
    lines = [
        f"# Explain: {version}",
        "",
        "Temporal folds: each fold trains on earlier quarters and predicts the next one. Scored "
        "against the Haiku labels, weighted by label confidence. SHAP shows what the model uses, "
        "not whether a feature helps (that is `cv`); correlated features split credit.",
        "",
        *designs,
        "",
        f"Accuracy {_pct(s['accuracy'])}, log-loss {s['log_loss']:.3f}, {s['rows']} rows.",
        "",
        "## Where accuracy is lost",
        "",
        "Share of errors is the slice's part of all weighted errors.",
        "",
        "| Slice | Value | Rows | Accuracy | Share of errors |",
        "|---|---|---|---|---|",
    ]
    for r in slice_table(oof).itertuples():
        lines.append(
            f"| {r.slice} | {r.value} | {r.rows} | {_pct(r.accuracy)} | {_pct(r.share_of_errors)} |"
        )
    lines += ["", "| Category | Rows | Recall | Precision |", "|---|---|---|---|"]
    for r in category_table(oof).itertuples():
        lines.append(f"| {r.category} | {r.rows} | {_pct(r.recall)} | {_pct(r.precision)} |")
    lines += [
        "",
        "Most common confusions:",
        "",
        "| Labeled | Predicted | Rows | Share of errors |",
        "|---|---|---|---|",
    ]
    for r in confusions(oof).itertuples():
        lines.append(f"| {r.true} | {r.pred} | {r.size} | {_pct(r.share_of_errors)} |")

    groups = by_group(used)
    shares = _share_columns(oof, groups)
    cols = list(shares)
    lines += [
        "",
        "## What the model leans on (SHAP)",
        "",
        "Share of the mean absolute SHAP value for the predicted category, by feature group. "
        "Seen/new: whether the fold's training rows had the merchant. Text/generic: whether the "
        "item text names something beyond the merchant.",
        "",
        "| Group | " + " | ".join(cols) + " |",
        "|---|" + "---|" * len(cols),
    ]
    for g in groups.columns:
        lines.append(f"| {g} | " + " | ".join(_pct(shares[c][g]) for c in cols) + " |")
    mean_abs = used.abs().mean().sort_values(ascending=False)
    lines += [
        "",
        "Top features (mean absolute SHAP, predicted category):",
        "",
        "| Feature | Group | Mean abs SHAP | Share |",
        "|---|---|---|---|",
    ]
    for f, v in mean_abs.head(20).items():
        lines.append(f"| `{f}` | {group_of(f)} | {v:.3f} | {_pct(v / mean_abs.sum())} |")

    push = by_group(misled, absolute=False).mean()
    feature_push = misled.mean().sort_values(ascending=False)
    lines += [
        "",
        "## What pushed wrong rows wrong",
        "",
        f"On the {len(misled)} wrong rows: SHAP for the predicted category minus SHAP for the "
        "labeled one. Positive means the feature favored the wrong answer.",
        "",
        "| Group | Mean push toward the wrong category |",
        "|---|---|",
    ]
    for g, v in push.sort_values(ascending=False).items():
        lines.append(f"| {g} | {v:+.3f} |")
    lines += ["", "| Feature | Group | Mean push |", "|---|---|---|"]
    for f, v in feature_push.head(15).items():
        lines.append(f"| `{f}` | {group_of(f)} | {v:+.3f} |")

    group_pairs: dict[tuple[str, str], float] = defaultdict(float)
    for (a, b), gain in pairs.items():
        group_pairs[tuple(sorted((group_of(a), group_of(b))))] += gain
    total = sum(group_pairs.values())
    lines += [
        "",
        "## Interactions the trees already use",
        "",
        "Split gain credited to each pair of features where one is split on above the other in "
        "the same tree, summed over the folds' models. A large share means the trees already "
        "combine the pair, so an explicit cross feature has little to add.",
        "",
        "| Group pair | Share of pair gain |",
        "|---|---|",
    ]
    for (a, b), gain in sorted(group_pairs.items(), key=lambda kv: -kv[1])[:10]:
        lines.append(f"| {a} × {b} | {_pct(gain / total)} |")
    with_amount = sorted(
        ((b if a == "amount" else a, g) for (a, b), g in pairs.items() if "amount" in (a, b)),
        key=lambda kv: -kv[1],
    )
    amount_total = sum(g for _, g in with_amount)
    lines += [
        "",
        f"Features combined with `amount` ({_pct(amount_total / total)} of all pair gain):",
        "",
        "| Feature | Group | Share of amount's pair gain |",
        "|---|---|---|",
    ]
    for f, g in with_amount[:15]:
        lines.append(f"| `{f}` | {group_of(f)} | {_pct(g / amount_total)} |")
    return "\n".join(lines) + "\n"
