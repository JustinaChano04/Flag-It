"""Cross-validation on the training labels, to rank feature variants before any dev check.

Two schemes, because they answer different questions:
- `temporal` (the main number): expanding folds by calendar quarter. Each fold trains on every
  quarter before one quarter and validates on that quarter, as production and dev do (train on the
  past, predict the next quarter). No model sees rows dated after the rows it predicts, so features
  that recognise a merchant or read history are not flattered by future rows. Folds are fixed, so
  it runs once.
- `grouped`: folds split by `merchant_norm`, so every held-out row is at a merchant its fold's
  model never saw. This is the new-merchant check; it mixes dates, which matters little there.

Random folds (`stratified`, used until 2026-12-09) were dropped: a model could learn a merchant
from its later rows and then predict its earlier ones.

Scores are against the Haiku labels with their confidence weights, so they measure agreement with
Haiku, not with people. They rank variants; the human dev set measures accuracy. A comparison
between two variants is paired (same rows, same folds) and its interval comes from resampling
merchants, since rows at one merchant are not independent.

Reports also split rows by whether the fold's model saw the merchant, and show rows at small
merchants (fewer than `small_merchant_rows` labels). In the grouped scheme the small-merchant slice
is the realistic new-merchant number: a held-out AMAZON (591 rows) is never new in production.
"""

import warnings
from collections.abc import Callable

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.model_selection import StratifiedGroupKFold

SCHEMES = ("temporal", "grouped")
EPS = 1e-6  # floor on the true category's probability, so one sure miss can't dominate log-loss


def quarters(train: pd.DataFrame) -> pd.PeriodIndex:
    return pd.PeriodIndex(pd.to_datetime(train["transaction_date"]), freq="Q")


def fold_indices(
    train: pd.DataFrame, scheme: str, folds: int, seed: int
) -> list[tuple[np.ndarray, np.ndarray]]:
    """(fit rows, held-out rows) per fold. For `temporal`, `folds` is the number of validation
    quarters (the last ones), each fit on every earlier quarter, and `seed` is unused."""
    if scheme == "temporal":
        q = quarters(train)
        ordered = sorted(q.unique())
        if len(ordered) <= folds:
            raise ValueError(f"{len(ordered)} quarters can't give {folds} temporal folds")
        return [(np.flatnonzero(q < v), np.flatnonzero(q == v)) for v in ordered[-folds:]]
    if scheme == "grouped":
        y = train["category"].to_numpy()
        with warnings.catch_warnings():  # classes with fewer rows than folds are expected
            warnings.simplefilter("ignore", UserWarning)
            split = StratifiedGroupKFold(folds, shuffle=True, random_state=seed)
            return list(split.split(train, y, groups=train["merchant_norm"].to_numpy()))
    raise ValueError(scheme)


def describe_folds(train: pd.DataFrame, scheme: str, folds: int, seed: int) -> list[str]:
    """A markdown table of what each fold trains and validates on."""
    train = train.reset_index(drop=True)
    q = quarters(train).astype(str)
    lines = [
        "| Fold | Trains on | Rows | Validates on | Rows | Validation rows at a merchant the fold saw |",
        "|---|---|---|---|---|---|",
    ]
    for i, (fit, held) in enumerate(fold_indices(train, scheme, folds, seed)):
        seen = train["merchant_norm"].iloc[held].isin(set(train["merchant_norm"].iloc[fit]))
        if scheme == "temporal":
            fit_q, held_q = f"{q[fit].min()} to {q[fit].max()}", q[held][0]
        else:
            fit_q, held_q = "the other folds' merchants", f"fold {i + 1}'s merchants"
        lines.append(
            f"| {i + 1} | {fit_q} | {len(fit)} | {held_q} | {len(held)} | {100 * seen.mean():.0f}% |"
        )
    return lines


def _fit_and_predict(build, train, fit_idx, held_idx, repeat, fold) -> pd.DataFrame:
    fit = train.iloc[fit_idx]
    return predict_held(build().fit(fit), fit, train.iloc[held_idx], repeat, fold)


def predict_held(
    model, fit: pd.DataFrame, held: pd.DataFrame, repeat: int, fold: int
) -> pd.DataFrame:
    """One row per held-out row: the fitted model's prediction and what the slices need."""
    if hasattr(model, "predict_proba"):
        proba = model.predict_proba(held)
        pred = proba.idxmax(axis=1).to_numpy()
        p_true = [
            float(proba.at[k, c]) if c in proba.columns else 0.0
            for k, c in zip(held["row_key"], held["category"])
        ]
    else:
        pred = model.predict(held)["category"].to_numpy()
        p_true = np.nan
    return pd.DataFrame(
        {
            "repeat": repeat,
            "fold": fold,
            "row_key": held["row_key"].to_numpy(),
            "merchant_norm": held["merchant_norm"].to_numpy(),
            "merchant_seen": held["merchant_norm"].isin(set(fit["merchant_norm"])).to_numpy(),
            "merchant_rows": held["merchant_rows"].to_numpy(),
            "informative": held["informative"].to_numpy(),
            "true": held["category"].to_numpy(),
            "weight": held["weight"].to_numpy(),
            "pred": pred,
            "p_true": p_true,
        }
    )


def oof_predictions(
    build: Callable[[], object],
    train: pd.DataFrame,
    scheme: str,
    folds: int,
    repeats: int,
    seed: int,
    n_jobs: int = 1,
) -> pd.DataFrame:
    """Each held-out row predicted by a model fit on its fold's fit rows, once per repeat.

    `merchant_seen` says whether the fold's fit rows had the row's merchant; `merchant_rows` is the
    merchant's labeled row count in all of `train`.
    `p_true` is the probability given to the labeled category (0 if that category was missing from
    the fold's training rows; NaN for a model without probabilities). Folds run in `n_jobs`
    processes; the result is the same for any `n_jobs`.
    """
    train = train.reset_index(drop=True)
    train = train.assign(merchant_rows=train.groupby("merchant_norm")["row_key"].transform("size"))
    jobs = [
        delayed(_fit_and_predict)(build, train, fit_idx, held_idx, r, fold)
        for r in range(repeats)
        for fold, (fit_idx, held_idx) in enumerate(fold_indices(train, scheme, folds, seed + r))
    ]
    return pd.concat(Parallel(n_jobs=n_jobs)(jobs), ignore_index=True)


def small_merchants(oof: pd.DataFrame, max_rows: int) -> pd.DataFrame:
    """Rows at merchants with fewer than `max_rows` labeled rows in the whole training frame."""
    return oof[oof["merchant_rows"] < max_rows]


def _row_loss(oof: pd.DataFrame) -> pd.Series:
    return -np.log(oof["p_true"].clip(lower=EPS))


def summarize(oof: pd.DataFrame) -> dict[str, float]:
    """Weighted accuracy and log-loss over all repeats; `accuracy_sd` is the spread across repeats."""
    correct = (oof["pred"] == oof["true"]).astype(float)
    w = oof["weight"]
    per_repeat = (correct * w).groupby(oof["repeat"]).sum() / w.groupby(oof["repeat"]).sum()
    no_proba = oof["p_true"].isna().any()
    return {
        "accuracy": float((correct * w).sum() / w.sum()),
        "accuracy_sd": float(per_repeat.std()) if len(per_repeat) > 1 else float("nan"),
        "log_loss": float("nan") if no_proba else float((_row_loss(oof) * w).sum() / w.sum()),
        "rows": int(oof["row_key"].nunique()),
    }


def _per_row(oof: pd.DataFrame) -> pd.DataFrame:
    frame = oof.assign(correct=(oof["pred"] == oof["true"]).astype(float), loss=_row_loss(oof))
    return frame.groupby("row_key").agg(
        merchant_norm=("merchant_norm", "first"),
        weight=("weight", "first"),
        accuracy=("correct", "mean"),
        log_loss=("loss", "mean"),
    )


def paired_diff(
    a: pd.DataFrame, b: pd.DataFrame, n_boot: int = 2000, seed: int = 0
) -> dict[str, tuple[float, float, float]]:
    """b minus a, per metric: (point, 2.5th, 97.5th percentile) over merchant resamples.

    Both frames must cover the same rows with the same folds (same scheme, seed and repeats).
    """
    ra = _per_row(a)
    rb = _per_row(b).reindex(ra.index)
    w = ra["weight"]
    groups = ra.groupby("merchant_norm").ngroup().to_numpy()
    n_groups = groups.max() + 1
    w_g = np.bincount(groups, weights=w, minlength=n_groups)
    idx = np.random.default_rng(seed).integers(0, n_groups, size=(n_boot, n_groups))
    out = {}
    for metric in ("accuracy", "log_loss"):
        d = (rb[metric] - ra[metric]).to_numpy()
        if np.isnan(d).any():
            continue
        d_g = np.bincount(groups, weights=d * w, minlength=n_groups)
        point = float(d_g.sum() / w_g.sum())
        boot = d_g[idx].sum(axis=1) / w_g[idx].sum(axis=1)
        out[metric] = (point, float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5)))
    return out


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def _delta(ref: pd.DataFrame, other: pd.DataFrame) -> tuple[str, str]:
    d = paired_diff(ref, other)
    acc = d["accuracy"]
    da = f"{100*acc[0]:+.1f} [{100*acc[1]:+.1f}, {100*acc[2]:+.1f}]"
    if "log_loss" not in d:
        return da, "n/a"
    ll = d["log_loss"]
    return da, f"{ll[0]:+.3f} [{ll[1]:+.3f}, {ll[2]:+.3f}]"


def _variant_table(by_variant: dict[str, pd.DataFrame], with_sd: bool) -> list[str]:
    variants = list(by_variant)
    ref = by_variant[variants[0]]
    sd_head = " ± sd over repeats |" if with_sd else ""
    lines = [
        f"| Variant | Accuracy |{sd_head} Δ accuracy | Log-loss | Δ log-loss |",
        "|---|---|" + ("---|" if with_sd else "") + "---|---|---|",
    ]
    for v in variants:
        s = summarize(by_variant[v])
        da, dl = ("reference", "reference") if v == variants[0] else _delta(ref, by_variant[v])
        ll = "n/a" if np.isnan(s["log_loss"]) else f"{s['log_loss']:.3f}"
        sd = " n/a |" if np.isnan(s["accuracy_sd"]) else f" {100 * s['accuracy_sd']:.1f} |"
        lines.append(f"| {v} | {_pct(s['accuracy'])} |{sd if with_sd else ''} {da} | {ll} | {dl} |")
    return lines


def _added(ref: str, other: str) -> str:
    """`other`'s name relative to the reference: the blocks it adds, or its full name."""
    extra = [b for b in other.split("+") if b not in ref.split("+")]
    gone = [b for b in ref.split("+") if b not in other.split("+")]
    return f"`{other}`" if gone or not extra else "+ " + " + ".join(f"`{b}`" for b in extra)


def _verdict(name: str, ref: pd.DataFrame, other: pd.DataFrame) -> str:
    """One sentence: the accuracy and log-loss differences and whether their intervals exclude 0."""
    d = paired_diff(ref, other)
    point, low, high = (100 * x for x in d["accuracy"])
    if low > 0:
        acc = f"accuracy {point:+.1f} points [{low:+.1f}, {high:+.1f}], a gain beyond chance"
    elif high < 0:
        acc = f"accuracy {point:+.1f} points [{low:+.1f}, {high:+.1f}], a loss beyond chance"
    else:
        acc = f"accuracy {point:+.1f} points [{low:+.1f}, {high:+.1f}], not clearly different"
    if "log_loss" not in d:
        return f"{name}: {acc}."
    point, low, high = d["log_loss"]
    if high < 0:
        ll = "more confident in the right answer (log-loss beyond chance)"
    elif low > 0:
        ll = "less confident in the right answer (log-loss beyond chance)"
    else:
        ll = "log-loss not clearly different"
    return f"{name}: {acc}; {ll} ({point:+.3f})."


def _verdicts(by_variant: dict[str, pd.DataFrame]) -> list[str]:
    names = list(by_variant)
    ref = by_variant[names[0]]
    if len(names) < 2:
        return []
    out = ["", "**This run:**", ""]
    for v in names[1:]:
        out.append("- " + _verdict(_added(names[0], v), ref, by_variant[v]))
    return out


SCHEME_NOTES = {
    "temporal": [
        "## Temporal folds: predicting the next quarter",
        "",
        "Why: this is how the model runs in production, trained on the past and predicting the "
        "next quarter. It is the main number. Each fold trains on every quarter before one quarter "
        "and predicts that quarter, so no model sees a row dated after the rows it predicts.",
    ],
    "grouped": [
        "## Grouped folds: merchants the model never saw",
        "",
        "Why: to test merchants the model has no rows for. Each fold holds out whole merchants. "
        "The folds mix dates, so a feature that reads a merchant's history sees rows from around "
        "the predicted ones and looks better here than it is; judge such features on the temporal "
        "folds. The folds are reshuffled for each repeat; **± sd over repeats** is how much the "
        "accuracy moves between reshuffles.",
    ],
}


def render_markdown(
    model_kind: str,
    oofs: dict[str, dict[str, pd.DataFrame]],
    designs: dict[str, list[str]],
    small_merchant_rows: int,
) -> str:
    """`oofs[scheme][variant]`; the first variant is the reference the others are compared to.
    `designs[scheme]` is a short description of the scheme's folds, shown above its results."""
    first = next(iter(oofs.values()))
    names = list(first)
    lines = [
        f"# Cross-validation: {model_kind}",
        "",
        "This report decides whether a feature is worth keeping: each variant is the same model "
        "with different feature blocks, trained and tested on the same folds, and compared with "
        f"the first variant, `{names[0]}` (the reference). The `explain` report shows where a "
        "model fails and what it relies on; this one measures whether a change helps.",
        "",
        "## How to read it",
        "",
        "Rows are scored against the categories Claude Haiku assigned, not human labels, so the "
        'numbers measure agreement with Haiku: use them to rank variants. A "best guess" label '
        'counts less than a "sure" one.',
        "",
        "| Column | What it means |",
        "|---|---|",
        "| Accuracy | Share of rows where the predicted category matches the label. |",
        "| Δ accuracy | The variant's accuracy minus the reference's, in percentage points, on the "
        "same rows. |",
        "| [low, high] | The range the true difference plausibly lies in (95% interval). If it "
        "excludes 0, the difference is unlikely to be chance; if it includes 0, the data cannot "
        "tell the variant from the reference. It comes from resampling whole merchants, because "
        "rows at one merchant succeed or fail together: one merchant that improves can move many "
        "rows at once. |",
        "| Log-loss | How sure the model was of the labeled category: the average of −ln(probability "
        "it gave that category); 0.693 is 50%, 0.105 is 90%. Lower is better. It also improves "
        "when a right answer becomes more confident, which accuracy ignores. |",
        "| Δ log-loss | The variant's log-loss minus the reference's; negative is better. |",
        "",
        "Each fold scheme has the same tables: all rows first, then slices of the rows, so a gain "
        "can be traced to where it happens.",
        "",
        "## Summary",
        "",
        "| Variant | " + " | ".join(f"{s} Δ accuracy" for s in oofs) + " |",
        "|---|" + "---|" * len(oofs),
    ]
    for v in names[1:]:
        cells = [_delta(oofs[s][names[0]], oofs[s][v])[0] for s in oofs]
        lines.append(f"| {_added(names[0], v)} | " + " | ".join(cells) + " |")
    if len(names) == 1:
        lines.append(f"| `{names[0]}` | " + " | ".join("reference" for _ in oofs) + " |")
    for scheme, by_variant in oofs.items():
        ref = next(iter(by_variant.values()))
        with_sd = ref["repeat"].nunique() > 1
        lines += [
            "",
            *SCHEME_NOTES.get(scheme, [f"## {scheme}"]),
            "",
            *designs[scheme],
            "",
            "### All rows",
            "",
            *_variant_table(by_variant, with_sd),
            *_verdicts(by_variant),
        ]
        slices = {
            "Merchants seen by the fold's model": (
                lambda o: o[o["merchant_seen"]],
                "Most production rows: the model trained on rows from the same merchant.",
            ),
            "Merchants new to the fold's model": (
                lambda o: o[~o["merchant_seen"]],
                "The model has only the merchant's name, MCC, amount and item text to go on.",
            ),
            f"Merchants with fewer than {small_merchant_rows} labeled rows": (
                lambda o: small_merchants(o, small_merchant_rows),
                "Small merchants, where little is known about the merchant. In the grouped "
                "folds this is the realistic new-merchant number: a held-out AMAZON is never "
                "new in production.",
            ),
        }
        for title, (pick, why) in slices.items():
            part = pick(ref)
            if part.empty or len(part) == len(ref):
                continue
            sliced = {v: pick(o) for v, o in by_variant.items()}
            lines += ["", f"### {title} ({part['row_key'].nunique()} rows)", "", why, ""]
            lines += _variant_table(sliced, with_sd=False)
            lines += _verdicts(sliced)
        text_rows = ref.loc[ref["informative"], "row_key"].nunique()
        generic_rows = ref.loc[~ref["informative"], "row_key"].nunique()
        lines += [
            "",
            "### Item text that names something, against generic text",
            "",
            "Accuracy only. Generic item text is blank, a format phrase such as GENERAL PURCHASE, "
            "or the merchant's own name; a feature that reads the item text can only help the "
            "first column.",
            "",
            f"| Variant | Text rows ({text_rows}) | Generic rows ({generic_rows}) |",
            "|---|---|---|",
        ]
        for v, oof in by_variant.items():
            text, generic = oof[oof["informative"]], oof[~oof["informative"]]
            lines.append(
                f"| {v} | {_pct(summarize(text)['accuracy'])} "
                f"| {_pct(summarize(generic)['accuracy'])} |"
            )
    return "\n".join(lines) + "\n"
