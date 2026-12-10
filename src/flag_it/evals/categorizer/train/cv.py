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


def render_markdown(
    model_kind: str,
    oofs: dict[str, dict[str, pd.DataFrame]],
    designs: dict[str, list[str]],
    small_merchant_rows: int,
) -> str:
    """`oofs[scheme][variant]`; the first variant is the reference the others are compared to.
    `designs[scheme]` is a short description of the scheme's folds, shown above its results."""
    lines = [
        f"# Cross-validation: {model_kind}",
        "",
        "Scored on the Haiku training labels, weighted by label confidence: agreement with Haiku, "
        "not human accuracy, so use it to rank variants. Δ is against the first variant, paired on "
        "the same rows, with a 95% interval from resampling merchants; lower log-loss is better.",
    ]
    for scheme, by_variant in oofs.items():
        ref = next(iter(by_variant.values()))
        with_sd = ref["repeat"].nunique() > 1
        lines += [
            "",
            f"## {scheme}",
            "",
            *designs[scheme],
            "",
            *_variant_table(by_variant, with_sd),
        ]
        slices = {
            "Merchant seen by the fold's model": lambda o: o[o["merchant_seen"]],
            "Merchant new to the fold's model": lambda o: o[~o["merchant_seen"]],
            f"Merchants with fewer than {small_merchant_rows} labeled rows": lambda o: small_merchants(
                o, small_merchant_rows
            ),
        }
        for title, pick in slices.items():
            part = pick(ref)
            if part.empty or len(part) == len(ref):
                continue
            lines += ["", f"{title} ({part['row_key'].nunique()} rows):", ""]
            lines += _variant_table({v: pick(o) for v, o in by_variant.items()}, with_sd=False)
        lines += ["", "| Variant | Text rows | Generic rows |", "|---|---|---|"]
        for v, oof in by_variant.items():
            text, generic = oof[oof["informative"]], oof[~oof["informative"]]
            lines.append(
                f"| {v} | {_pct(summarize(text)['accuracy'])} "
                f"| {_pct(summarize(generic)['accuracy'])} |"
            )
    return "\n".join(lines) + "\n"
