import pandas as pd
import pytest

from flag_it.evals.categorizer.train.__main__ import main
from flag_it.evals.categorizer.train.baseline import MerchantMajority
from flag_it.evals.categorizer.train.features import RARE, Features
from flag_it.evals.categorizer.train.model import LgbmCategorizer


def _train(n_rep=6):
    base = [
        ("AMAZON", "toner cartridge", "office_general_supplies", 1.0),
        ("AMAZON", "pipette tips", "lab_research_medical_supplies", 0.6),
        ("AMAZON", "pipette tips box", "lab_research_medical_supplies", 0.6),
        ("HILTON", "room charges", "lodging", 1.0),
    ]
    rows = [b for _ in range(n_rep) for b in base]
    return pd.DataFrame(
        {
            "row_key": [f"k{i}" for i in range(len(rows))],
            "merchant_norm": [r[0] for r in rows],
            "MCC_DESCRIPTION": ["BOOK STORES" if r[0] == "AMAZON" else "HOTELS" for r in rows],
            "ITEM_DESCR": [r[1] for r in rows],
            "AMOUNT": 50.0,
            "category": [r[2] for r in rows],
            "weight": [r[3] for r in rows],
            "lookup_category": "other_unclear",
            "lookup_confidence": 0.3,
        }
    )


def test_majority_uses_summed_weight_and_shares():
    model = MerchantMajority().fit(_train(1))
    # two best_guess rows (1.2) beat one sure row (1.0)
    assert model.table["AMAZON"] == ("lab_research_medical_supplies", pytest.approx(1.2 / 2.2))
    assert model.table["HILTON"] == ("lodging", 1.0)


def test_majority_ties_break_alphabetically():
    train = _train(1).iloc[[0, 3]].assign(merchant_norm="X")
    assert MerchantMajority().fit(train).table["X"][0] == "lodging"


def test_unseen_merchant_falls_back_to_the_lookup():
    rows = _train(1).iloc[:1].assign(merchant_norm="NEW", lookup_category="meals_refreshments")
    got = MerchantMajority().fit(_train(1)).predict(rows)
    assert got["category"].tolist() == ["meals_refreshments"]
    assert got["confidence"].tolist() == [0.3]
    assert got.index.name == "row_key"


def test_features_are_fit_on_train_only():
    feats = Features(min_merchant_count=2).fit(_train())
    assert "item_toner" in feats.names
    other = _train(1).assign(merchant_norm="NEW", ITEM_DESCR="zebra zebra zebra")
    x = feats.transform(other)
    assert "item_zebra" not in x.columns
    assert set(x["merchant"]) == {RARE}
    assert (x.filter(like="item_").to_numpy() == 0).all()
    assert x.equals(feats.transform(other))


def test_lgbm_fits_and_predicts_one_row_per_input(config):
    params = config.train.lgbm.model_copy(update={"n_estimators": 20, "min_child_samples": 1})
    train = _train()
    model = LgbmCategorizer(params, Features(min_merchant_count=2)).fit(train)
    got = model.predict(train)
    assert got.index.tolist() == train["row_key"].tolist()
    assert got.loc["k0", "category"] == "office_general_supplies"
    assert got.loc["k1", "category"] == "lab_research_medical_supplies"
    assert ((got["confidence"] > 0) & (got["confidence"] <= 1)).all()


def test_cli_refuses_test_without_the_flag():
    with pytest.raises(SystemExit):
        main(["run", "lgbm", "test"])
