from flag_it.evals.categorizer.data import prepare
from flag_it.evals.categorizer.history import history_for
from tests.evals.categorizer.conftest import make_raw


def test_history_is_the_cardholders_earlier_purchases_newest_first(lookup, config):
    raw = make_raw(
        [
            {"TRANSACTION_DATE": "2024-01-01", "MERCHANT": "OLD"},
            {"TRANSACTION_DATE": "2024-06-01", "MERCHANT": "NEWER"},
            {"TRANSACTION_DATE": "2025-02-01", "MERCHANT": "SAME DAY"},
            {"TRANSACTION_DATE": "2024-07-01", "MERCHANT": "OTHER PERSON", "LAST_NAME": "Roe"},
            {"TRANSACTION_DATE": "2025-02-01", "MERCHANT": "TARGET", "ROWID": "T"},
        ]
    )
    df = prepare(raw, lookup, config)
    key = "pcard_public_202502.csv:T"
    hist = history_for(df, [key], n=10)[key]
    assert [h["merchant"] for h in hist] == ["NEWER", "OLD"]
    assert hist[0] == {
        "date": "2024-06-01",
        "merchant": "NEWER",
        "mcc": "EATING PLACES  RESTAURANTS",
        "item": "GENERAL PURCHASE",
        "amount": 50.0,
    }


def test_history_is_capped_at_n(lookup, config):
    raw = make_raw(
        [{"TRANSACTION_DATE": f"2024-0{m}-01"} for m in range(1, 6)]
        + [{"TRANSACTION_DATE": "2025-02-01", "ROWID": "T"}]
    )
    df = prepare(raw, lookup, config)
    assert (
        len(history_for(df, ["pcard_public_202502.csv:T"], n=3)["pcard_public_202502.csv:T"]) == 3
    )
