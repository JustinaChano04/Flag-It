import pandas as pd
import pytest

from flag_it.evals.categorizer.train.__main__ import main
from flag_it.evals.categorizer.train.baseline import MerchantMajority
import pickle

import numpy as np

from flag_it.evals.categorizer.train.features import (
    PROFILE,
    RARE,
    Features,
    cardholder_history,
    item_text,
    merchant_history,
    merchant_text,
    profile_of,
)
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


def _history():
    rows = [
        ("AMAZON", "2024-01-05", "TONER", 20.0),
        ("AMAZON", "2024-01-06", "PIPETTE TIPS", 20.0),
        ("AMAZON", "2024-01-07", "", 20.0),
        ("AMAZON", "2024-01-08", "TONER", 20.0),
        ("HILTON", "2024-01-05", "", 100.0),
        ("HILTON", "2024-01-06", "", 300.0),
        ("LATE", "2024-06-01", "TONER", 20.0),  # after the training rows below
    ]
    frame = pd.DataFrame(
        rows, columns=["merchant_norm", "transaction_date", "ITEM_DESCR", "AMOUNT"]
    )
    return merchant_history(frame)


def test_profile_measures_how_varied_a_merchants_history_is():
    prof = profile_of(_history())
    amazon, hilton = prof.loc["AMAZON"], prof.loc["HILTON"]
    # first words TONER, PIPETTE, "", TONER: shares 1/2, 1/4, 1/4
    assert amazon["prof_word_entropy"] == pytest.approx(1.5)
    assert amazon["prof_distinct"] == pytest.approx(3 / 4)
    assert amazon["prof_blank"] == pytest.approx(1 / 4)
    assert amazon["prof_amount_sd"] == pytest.approx(0.0)
    assert amazon["prof_rows"] == pytest.approx(np.log1p(4))
    # always blank: no word variety, but marked as blank
    assert hilton["prof_word_entropy"] == pytest.approx(0.0)
    assert hilton["prof_blank"] == pytest.approx(1.0)
    assert hilton["prof_amount_sd"] > 0


def test_profile_reads_only_history_up_to_the_last_training_row():
    train = _train().assign(transaction_date=pd.Timestamp("2024-01-31"))
    feats = Features(min_merchant_count=2, merchant_profile=True, history=_history()).fit(train)
    assert "LATE" not in feats.profile.index
    rows = train.iloc[:2].assign(merchant_norm=["AMAZON", "LATE"])
    got = feats.transform(rows)
    assert got.columns[-len(PROFILE) :].tolist() == list(PROFILE)
    assert got["prof_blank"].iloc[0] == pytest.approx(0.25)
    assert got[list(PROFILE)].iloc[1].isna().all()  # no history yet: missing, not zero


def test_profile_block_needs_history_and_is_not_saved_with_the_model():
    train = _train().assign(transaction_date=pd.Timestamp("2024-01-31"))
    with pytest.raises(ValueError, match="history"):
        Features(merchant_profile=True).fit(train)
    feats = Features(min_merchant_count=2, merchant_profile=True, history=_history()).fit(train)
    loaded = pickle.loads(pickle.dumps(feats))
    assert loaded.history is None
    assert loaded.profile.equals(feats.profile)
    assert not [n for n in Features(min_merchant_count=2).fit(train).names if n.startswith("prof_")]


def _embeddings(texts):
    """Fake sentence vectors: a fixed random vector per text."""
    rng = np.random.default_rng(0)
    unique = sorted({t for t in texts if t})
    return pd.DataFrame(rng.normal(size=(len(unique), 8)), index=unique, dtype=np.float32)


def _embed_features(train):
    texts = [item_text(i) for i in train["ITEM_DESCR"]] + ["NEW GADGET"]
    return Features(min_merchant_count=1, item_embed=True, embeddings=_embeddings(texts))


def test_embed_block_gives_training_rows_out_of_fold_probabilities():
    train = _train(10)
    f = _embed_features(train).fit(train)
    cats = sorted(train["category"].unique())
    assert f.names[-len(cats) :] == [f"iemb_{c}" for c in cats]
    fitted = f.transform(train)[f.names[-len(cats) :]]
    # the same rows under new keys get the full model's probabilities instead
    full = f.transform(train.assign(row_key=train["row_key"] + "-new"))[f.names[-len(cats) :]]
    assert np.allclose(fitted.sum(axis=1), 1.0) and np.allclose(full.sum(axis=1), 1.0)
    assert not np.allclose(fitted.to_numpy(), full.to_numpy())


def test_embed_block_leaves_blank_text_missing_and_needs_embeddings():
    train = _train(10)
    f = _embed_features(train).fit(train)
    rows = train.head(2).assign(row_key=["x1", "x2"], ITEM_DESCR=["", "new gadget"])
    got = f.transform(rows)[f._iemb_names()]
    assert got.iloc[0].isna().all() and got.iloc[1].notna().all()
    with pytest.raises(ValueError, match="no embedding"):
        f.transform(rows.assign(ITEM_DESCR="never embedded"))
    with pytest.raises(ValueError, match="needs embeddings"):
        Features(item_embed=True).fit(train)


def test_lgbm_with_embed_block_fits_and_predicts(config):
    train = _train(10)
    model = LgbmCategorizer(config.train.lgbm, _embed_features(train)).fit(train)
    assert model.version == "lgbm-v0+item_embed"
    assert len(model.predict(train.head(3))) == 3


def _charges():
    # cardholder A: 3 travel charges on days 1-3, then two charges on day 4; B: one charge
    rows = [
        ("A", "2024-01-01", "airfare_baggage", "a1"),
        ("A", "2024-01-02", "airfare_baggage", "a2"),
        ("A", "2024-01-03", "lodging", "a3"),
        ("A", "2024-01-04", "lodging", "a4"),
        ("A", "2024-01-04", "lodging", None),
        ("B", "2024-01-02", "lodging", "b1"),
    ]
    return pd.DataFrame(
        rows, columns=["cardholder", "transaction_date", "lookup_category", "row_key"]
    )


def test_cardholder_history_reads_only_earlier_dates_and_the_last_n():
    h = cardholder_history(_charges(), n=2)
    assert list(h.columns) == ["chist_n", "chist_airfare_baggage", "chist_lodging"]
    assert list(h.index) == ["a1", "a2", "a3", "a4", "b1"]  # rows without a key are dropped
    assert h.loc["a1"].isna()[1:].all() and h.loc["a1", "chist_n"] == 0
    assert h.loc["a2"].tolist() == [1, 1.0, 0.0]
    assert h.loc["a4"].tolist() == [
        2,
        0.5,
        0.5,
    ]  # last 2 before day 4: a2, a3; not the day-4 charge
    assert h.loc["b1", "chist_n"] == 0  # A's charges are not B's


def test_cardholder_block_needs_its_table_and_every_row():
    train = _train(3)
    table = pd.DataFrame({"chist_n": 3.0, "chist_lodging": 1.0}, index=train["row_key"].to_numpy())
    f = Features(min_merchant_count=1, cardholder_mcc=True, cardholder=table).fit(train)
    assert f.names[-2:] == ["chist_n", "chist_lodging"]
    assert (f.transform(train)["chist_lodging"] == 1.0).all()
    with pytest.raises(ValueError, match="no cardholder history"):
        f.transform(train.assign(row_key="unknown"))
    with pytest.raises(ValueError, match="needs cardholder"):
        Features(cardholder_mcc=True).fit(train)
