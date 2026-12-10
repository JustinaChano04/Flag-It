import pandas as pd
import pytest

from flag_it.evals.categorizer.train.__main__ import main
from flag_it.evals.categorizer.train.baseline import MerchantMajority
from flag_it.evals.categorizer.train.features import RARE, Features, item_text, merchant_text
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


def test_merchant_text_keeps_the_whole_name():
    assert merchant_text("SQ *CLEAR CREEK GOLF CARS #1234") == "CLEAR CREEK GOLF CARS"
    assert merchant_text("dkc*digi-key corp.") == "DKC DIGI KEY CORP"


def test_merchant_text_block_is_off_by_default_and_fit_on_train_only():
    train = _train().assign(MERCHANT=lambda d: d["merchant_norm"] + " MARKETPLACE")
    assert not [n for n in Features(min_merchant_count=2).fit(train).names if n.startswith("mchr_")]
    feats = Features(min_merchant_count=2, merchant_text=True).fit(train)
    cols = [n for n in feats.names if n.startswith("mchr_")]
    assert cols and all(" " not in c for c in cols)
    x = feats.transform(train.assign(MERCHANT="ZZQX"))
    assert (x[cols].to_numpy() == 0).all()
    assert x.equals(feats.transform(train.assign(MERCHANT="ZZQX")))


def test_merchant_words_block_uses_whole_words_of_the_full_name():
    train = _train().assign(MERCHANT=lambda d: "SQ *" + d["merchant_norm"] + " SCIENTIFIC #12")
    feats = Features(min_merchant_count=2, merchant_words=True).fit(train)
    cols = [n for n in feats.names if n.startswith("mword_")]
    assert "mword_SCIENTIFIC" in cols and "mword_SQ" not in cols
    x = feats.transform(train.assign(MERCHANT="ACME SCIENTIFIC"))
    assert (x["mword_SCIENTIFIC"] > 0).all()
    assert (x[[c for c in cols if c != "mword_SCIENTIFIC"]].to_numpy() == 0).all()


def test_item_text_drops_format_words_digits_and_punctuation():
    stop = ("GENERAL PURCHASE", "PCE", "EA")
    assert item_text("Essential Values Ice Machi PCE|Brother TN820", stop) == (
        "ESSENTIAL VALUES ICE MACHI BROTHER TN"
    )
    assert item_text("GENERAL PURCHASE", stop) == ""
    assert item_text("2 EA PEAS", stop) == "PEAS"  # whole words only: PEAS keeps its EA


def test_item_text_block_is_off_by_default_and_fit_on_train_only():
    train = _train()
    assert not [n for n in Features(min_merchant_count=2).fit(train).names if n.startswith("ichr_")]
    feats = Features(min_merchant_count=2, item_text=True, item_stop=("BOX",)).fit(train)
    cols = [n for n in feats.names if n.startswith("ichr_")]
    assert cols and "ichr_BOX" not in cols and not any("BO" in c for c in cols)
    x = feats.transform(train.assign(ITEM_DESCR="ZZQX"))
    assert (x[cols].to_numpy() == 0).all()


def test_blocks_combine_in_a_fixed_order(config):
    feats = Features(item_text=True, merchant_words=True, merchant_text=True)
    assert feats.blocks == ["merchant_text", "merchant_words", "item_text"]
    assert (
        LgbmCategorizer(config.train.lgbm, feats).version
        == "lgbm-v0+merchant_text+merchant_words+item_text"
    )


def test_lgbm_version_names_its_blocks(config):
    feats = Features(merchant_text=True)
    assert LgbmCategorizer(config.train.lgbm, feats).version == "lgbm-v0+merchant_text"
    assert LgbmCategorizer(config.train.lgbm, Features()).version == "lgbm-v0"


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
