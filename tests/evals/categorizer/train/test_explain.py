import numpy as np
import pandas as pd
import pytest

from flag_it.evals.categorizer.train.explain import (
    by_group,
    describe,
    explain_folds,
    group_of,
    interaction_gain,
    render_markdown,
    slice_table,
)
from flag_it.evals.categorizer.train.features import Features
from flag_it.evals.categorizer.train.model import LgbmCategorizer

from .test_cv import _train


def _noisy_train():
    train = _train(n_merchants=12, per=8)
    flip = train.index % 5 == 0  # some labels disagree with the merchant, so some rows are wrong
    train.loc[flip, "category"] = "lodging"
    train["AMOUNT"] = np.linspace(5, 900, len(train))
    return train


def test_features_map_to_their_groups():
    assert [group_of(f) for f in ["mcc", "merchant", "amount", "item_toner", "mchr__AB"]] == [
        "mcc",
        "merchant",
        "amount",
        "item words",
        "merchant n-grams",
    ]
    with pytest.raises(ValueError):
        group_of("something_else")


def test_features_are_described_with_how_their_text_is_cut():
    assert describe("ichr__AIR") == (
        'Item text: a word starting with "AIR"',
        "4-character chunk `␣AIR`",
    )
    assert describe("ichr_AIR") == (
        'Item text: "AIR" anywhere in a word',
        "3-character chunk `AIR`",
    )
    assert describe("mchr_S_") == ('Merchant name: a word ending in "S"', "2-character chunk `S␣`")
    assert describe("mchr__AB_")[0] == 'Merchant name: the whole word "AB"'
    assert describe("item_room") == ('Item text: the word "ROOM"', "whole word")
    assert describe("mcc") == ("Merchant category code", "one value per code")
    assert describe("chist_lodging")[0] == "Cardholder's last 10 charges: share in lodging"
    assert describe("iemb_lodging") == (
        "Item text embedding: looks like lodging",
        "category probability",
    )


def test_interaction_gain_credits_each_split_to_the_features_above_it():
    # tree 0: root splits on a; its left child on b; b's left child on a again
    trees = pd.DataFrame(
        {
            "tree_index": [0, 0, 0, 0],
            "node_index": ["0-S0", "0-S1", "0-S2", "0-L0"],
            "parent_index": [np.nan, "0-S0", "0-S1", "0-S2"],
            "split_feature": ["a", "b", "a", None],
            "split_gain": [10.0, 4.0, 2.0, np.nan],
        }
    )
    # b under a: 4; a under b (and a): 2 credited to (a, b) once; the root has nothing above
    assert interaction_gain(trees) == {("a", "b"): 6.0}


def test_explain_folds_align_predictions_and_shap(config):
    params = config.train.lgbm.model_copy(update={"n_estimators": 20, "min_child_samples": 1})
    train = _noisy_train()
    oof, used, misled, pairs = explain_folds(
        lambda: LgbmCategorizer(params, Features(min_merchant_count=2)), train, folds=3
    )
    assert len(used) == len(oof) and (used.index == oof.index).all()
    wrong = oof.index[oof["pred"] != oof["true"]]
    assert len(wrong) and set(misled.index) == set(wrong)
    assert set(by_group(used).columns) <= {"mcc", "merchant", "amount", "item words"}
    assert all(isinstance(k, tuple) and len(k) == 2 for k in pairs)
    shares = slice_table(oof).groupby("slice")["share_of_errors"].sum()
    assert np.allclose(shares, 1.0)
    text = render_markdown("lgbm-v0", oof, used, misled, pairs, ["design"])
    for heading in ("Where accuracy is lost", "SHAP", "pushed wrong rows", "Interactions"):
        assert heading in text
