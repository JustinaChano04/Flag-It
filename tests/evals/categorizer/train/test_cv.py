import numpy as np
import pandas as pd
import pytest

from flag_it.evals.categorizer.train.cv import (
    fold_indices,
    oof_predictions,
    paired_diff,
    render_markdown,
    small_merchants,
    summarize,
)
from flag_it.evals.categorizer.train.features import Features
from flag_it.evals.categorizer.train.model import LgbmCategorizer


def _train(n_merchants=12, per=6):
    cats = ["lodging", "meals_refreshments", "office_general_supplies"]
    rows = [
        (f"M{m}", cats[m % 3], 1.0 if i % 2 else 0.6)
        for m in range(n_merchants)
        for i in range(per)
    ]
    return pd.DataFrame(
        {
            "row_key": [f"k{i}" for i in range(len(rows))],
            "merchant_norm": [r[0] for r in rows],
            "MERCHANT": [f"{r[0]} STORE" for r in rows],
            "MCC_DESCRIPTION": [r[1].upper() for r in rows],
            "ITEM_DESCR": [r[1].replace("_", " ") for r in rows],
            "AMOUNT": 20.0,
            "category": [r[1] for r in rows],
            "weight": [r[2] for r in rows],
            "informative": True,
            "transaction_date": [
                pd.Timestamp("2024-01-15") + pd.DateOffset(months=3 * (i % 4))
                for i in range(len(rows))
            ],
            "lookup_category": "other_unclear",
            "lookup_confidence": 0.3,
        }
    )


def test_grouped_folds_never_split_a_merchant():
    train = _train()
    for fit_idx, held_idx in fold_indices(train, "grouped", folds=3, seed=1):
        fit_m = set(train.iloc[fit_idx]["merchant_norm"])
        assert fit_m.isdisjoint(train.iloc[held_idx]["merchant_norm"])


def test_temporal_folds_train_on_the_past_and_validate_the_next_quarter():
    train = _train()
    dates = pd.to_datetime(train["transaction_date"])
    splits = fold_indices(train, "temporal", folds=3, seed=1)
    assert [len(f) for f, _ in splits] == sorted(len(f) for f, _ in splits)  # expanding window
    held_quarters = []
    for fit_idx, held_idx in splits:
        assert dates.iloc[fit_idx].max() < dates.iloc[held_idx].min()
        assert dates.iloc[held_idx].dt.to_period("Q").nunique() == 1
        held_quarters.append(str(dates.iloc[held_idx].dt.to_period("Q").iloc[0]))
        # everything before the validation quarter is in the fit rows
        assert len(fit_idx) == (dates < dates.iloc[held_idx].min()).sum()
    assert held_quarters == ["2024Q2", "2024Q3", "2024Q4"]


def test_temporal_needs_more_quarters_than_folds():
    with pytest.raises(ValueError):
        fold_indices(_train(), "temporal", folds=4, seed=1)


def test_temporal_oof_marks_merchants_the_fold_saw(config):
    params = config.train.lgbm.model_copy(update={"n_estimators": 5, "min_child_samples": 1})
    train = _train()
    train.loc[train.index[-1], "merchant_norm"] = "ONLY_LAST"  # first appears in the last quarter
    oof = oof_predictions(
        lambda: LgbmCategorizer(params, Features(min_merchant_count=2)),
        train,
        "temporal",
        folds=3,
        repeats=1,
        seed=1,
    )
    assert not oof.set_index("row_key").at[train["row_key"].iloc[-1], "merchant_seen"]
    assert oof["merchant_seen"].sum() == len(oof) - 1


def test_every_row_is_held_out_once_per_repeat(config):
    params = config.train.lgbm.model_copy(update={"n_estimators": 5, "min_child_samples": 1})
    train = _train()
    oof = oof_predictions(
        lambda: LgbmCategorizer(params, Features(min_merchant_count=2)),
        train,
        "grouped",
        folds=3,
        repeats=2,
        seed=1,
    )
    counts = oof.groupby(["repeat", "row_key"]).size()
    assert len(counts) == 2 * len(train) and (counts == 1).all()
    assert oof["p_true"].between(0, 1).all()
    assert set(oof.columns) >= {"pred", "true", "weight", "merchant_norm", "informative"}


def test_parallel_folds_match_serial_folds(config):
    params = config.train.lgbm.model_copy(update={"n_estimators": 5, "min_child_samples": 1})
    build = lambda: LgbmCategorizer(params, Features(min_merchant_count=2))  # noqa: E731
    args = (build, _train(), "grouped", 3, 1, 1)
    serial, parallel = oof_predictions(*args, n_jobs=1), oof_predictions(*args, n_jobs=2)
    pd.testing.assert_frame_equal(serial, parallel)


def test_small_merchants_keeps_rows_at_merchants_under_the_cap():
    oof = pd.DataFrame({"row_key": list("abc") * 2, "merchant_rows": [2, 2, 1] * 2})
    assert small_merchants(oof, max_rows=2)["row_key"].unique().tolist() == ["c"]
    assert len(small_merchants(oof, max_rows=3)) == 6


def test_summarize_weights_rows():
    oof = pd.DataFrame(
        {
            "repeat": 0,
            "row_key": ["a", "b"],
            "true": ["x", "x"],
            "pred": ["x", "y"],
            "p_true": [1.0, np.exp(-1)],
            "weight": [1.0, 0.5],
        }
    )
    s = summarize(oof)
    assert s["accuracy"] == pytest.approx(1 / 1.5)
    assert s["log_loss"] == pytest.approx(0.5 / 1.5)


def _oof(correct, p_true):
    n = len(correct)
    return pd.DataFrame(
        {
            "repeat": 0,
            "row_key": [f"k{i}" for i in range(n)],
            "merchant_norm": [f"M{i // 2}" for i in range(n)],
            "true": "x",
            "pred": ["x" if c else "y" for c in correct],
            "p_true": p_true,
            "weight": 1.0,
        }
    )


def test_paired_diff_is_zero_for_identical_models():
    a = _oof([True, False] * 10, [0.9, 0.1] * 10)
    d = paired_diff(a, a, n_boot=200, seed=0)
    assert d["accuracy"] == (0.0, 0.0, 0.0)


def test_paired_diff_sees_a_uniform_gain():
    a = _oof([False] * 20, [0.2] * 20)
    b = _oof([True] * 20, [0.8] * 20)
    d = paired_diff(a, b, n_boot=200, seed=0)
    assert d["accuracy"] == pytest.approx((1.0, 1.0, 1.0))
    assert d["log_loss"][2] < 0  # lower log-loss is better


def _scored(correct, merchants=40):
    n = len(correct)
    return pd.DataFrame(
        {
            "repeat": 0,
            "fold": 0,
            "row_key": [f"k{i}" for i in range(n)],
            "merchant_norm": [f"M{i % merchants}" for i in range(n)],
            "merchant_seen": [i % 2 == 0 for i in range(n)],
            "merchant_rows": 30,
            "informative": [i % 3 == 0 for i in range(n)],
            "true": "lodging",
            "weight": 1.0,
            "pred": ["lodging" if c else "meals_refreshments" for c in correct],
            "p_true": [0.9 if c else 0.2 for c in correct],
        }
    )


def test_report_names_added_blocks_and_says_whether_a_gain_is_beyond_chance():
    ref = _scored([i % 2 == 0 for i in range(400)])  # 50% right
    better = _scored([True] * 400)
    oofs = {"temporal": {"lgbm-v0": ref, "lgbm-v0+item_text": better}}
    text = render_markdown("lgbm", oofs, {"temporal": ["design"]}, 20)
    assert "## Summary" in text and "| + `item_text` | +50.0" in text
    assert "a gain beyond chance" in text and "more confident in the right answer" in text
    same = render_markdown(
        "lgbm", {"temporal": {"lgbm-v0": ref, "lgbm-v0+x": ref}}, {"temporal": []}, 20
    )
    assert "not clearly different" in same
