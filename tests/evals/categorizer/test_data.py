import pytest

from flag_it.evals.categorizer.data import is_informative, prepare
from tests.evals.categorizer.conftest import make_raw


def test_splits_by_date_and_drops_credits_and_early_rows(lookup, config):
    raw = make_raw(
        [
            {"TRANSACTION_DATE": "2023-06-30"},  # before first_date: dropped
            {"TRANSACTION_DATE": "2024-12-31"},
            {"TRANSACTION_DATE": "2025-01-01"},
            {"TRANSACTION_DATE": "2025-04-01"},
            {"TRANSACTION_DATE": "2025-07-01"},  # after test: dropped
            {"TRANSACTION_DATE": "2025-02-01", "AMOUNT": -20.0},  # credit: dropped
        ]
    )
    df = prepare(raw, lookup, config)
    assert list(df["split"]) == ["train", "dev", "test"]


def test_seen_means_the_merchant_appears_in_training(lookup, config):
    raw = make_raw(
        [
            {"TRANSACTION_DATE": "2024-05-01", "MERCHANT": "JOES CAFE 123"},
            {"TRANSACTION_DATE": "2025-02-01", "MERCHANT": "JOES CAFE 999"},  # same merchant_norm
            {"TRANSACTION_DATE": "2025-02-01", "MERCHANT": "NEW PLACE"},
        ]
    )
    df = prepare(raw, lookup, config)
    assert list(df.loc[df.split == "dev", "seen"]) == [True, False]


def test_adds_lookup_output_key_and_group(lookup, config):
    raw = make_raw([{"MCC_DESCRIPTION": "BOOK STORES", "ROWID": "AAA", "ITEM_DESCR": "Product EA"}])
    row = prepare(raw, lookup, config).iloc[0]
    assert row["lookup_category"] == "office_general_supplies"
    assert row["lookup_conf_label"] == "low"
    assert row["row_key"] == "pcard_public_202502.csv:AAA"
    assert row["group"] == "new/low/generic"


def test_an_unknown_mcc_is_the_fallback_with_low_confidence(lookup, config):
    row = prepare(make_raw([{"MCC_DESCRIPTION": "NOT A REAL MCC"}]), lookup, config).iloc[0]
    assert (row["lookup_category"], row["lookup_confidence"], row["lookup_conf_label"]) == (
        "other_unclear",
        0.0,
        "low",
    )


def test_dev_and_test_rows_need_a_unique_key(lookup, config):
    with pytest.raises(ValueError, match="missing or duplicate"):
        prepare(make_raw([{"ROWID": "X"}, {"ROWID": "X"}]), lookup, config)
    with pytest.raises(ValueError, match="missing or duplicate"):
        prepare(make_raw([{"ROWID": float("nan")}]), lookup, config)


def test_training_rows_may_lack_a_key(lookup, config):
    df = prepare(
        make_raw([{"TRANSACTION_DATE": "2023-10-01", "ROWID": float("nan")}]), lookup, config
    )
    assert df.iloc[0]["row_key"] is None


@pytest.mark.parametrize(
    ("item", "merchant", "expected"),
    [
        ("GENERAL PURCHASE", "WALMART", False),
        ("Order Summary item", "AMAZON MARK", False),
        ("Product EA", "AMAZON", False),
        ("Eureka Water Company EACH", "EUREKA WATER COMPANY", False),  # item text is the merchant
        ("25 nmole DNA Oligo", "IDT", True),
        ("AIR TRAVEL", "AMERICAN AIR", True),  # names what was bought
        ("Facebook Ads EAC", "FACEBK JMDSTRQRF2", True),
        ("", "ANY", False),
    ],
)
def test_informative_item_text(item, merchant, expected, config):
    assert is_informative(item, merchant, config) is expected
