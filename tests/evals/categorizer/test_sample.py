import pandas as pd

from flag_it.evals.categorizer.config import SetPlan
from flag_it.evals.categorizer.data import prepare
from flag_it.evals.categorizer.sample import allocate, draw_relabel, draw_sample, is_extra
from tests.evals.categorizer.conftest import make_raw


def test_allocate_is_proportional_and_sums_to_n():
    got = allocate({"a": 600, "b": 300, "c": 100}, 10)
    assert got == {"a": 6, "b": 3, "c": 1}
    assert sum(allocate({"a": 5, "b": 5, "c": 5}, 7).values()) == 7


def test_allocate_takes_everything_when_n_exceeds_the_pool():
    assert allocate({"a": 2, "b": 1}, 10) == {"a": 2, "b": 1}


def _pool(lookup, config):
    rows = [{"TRANSACTION_DATE": "2024-05-01", "MERCHANT": "KNOWN SHOP"}]
    rows += [{"MERCHANT": "KNOWN SHOP"} for _ in range(80)]  # dev, seen
    rows += [{"MERCHANT": f"NEW{i} X"} for i in range(40)]  # dev, new
    rows += [{"MERCHANT": "BIG", "AMOUNT": 9000.0} for _ in range(5)]  # dev, new, extra
    return prepare(make_raw(rows), lookup, config)


def test_new_merchants_get_their_share(lookup, config):
    df = _pool(lookup, config)
    s = draw_sample(df, "pilot", SetPlan(split="dev", n=20, extras=0, seed=1), config, set())
    assert len(s) == 20
    assert (~s["seen"]).sum() == 5  # 25% of 20
    assert set(s.columns) >= {"row_key", "group", "is_extra", "set_name"}


def test_extras_are_drawn_separately_and_flagged(lookup, config):
    df = _pool(lookup, config)
    s = draw_sample(df, "test", SetPlan(split="dev", n=10, extras=3, seed=1), config, set())
    extras = s[s["is_extra"]]
    assert len(extras) == 3
    assert extras["row_key"].isin(df.loc[is_extra(df, config.extras), "row_key"]).all()
    assert not s["row_key"].duplicated().any()


def test_sampling_is_repeatable_and_respects_exclusions(lookup, config):
    df = _pool(lookup, config)
    plan = SetPlan(split="dev", n=20, extras=0, seed=7)
    first = draw_sample(df, "pilot", plan, config, set())
    assert (
        first["row_key"].tolist()
        == draw_sample(df, "pilot", plan, config, set())["row_key"].tolist()
    )
    second = draw_sample(df, "dev2", plan, config, set(first["row_key"]))
    assert not set(second["row_key"]) & set(first["row_key"])


def test_is_extra_matches_category_amount_and_mcc_prefix(lookup, config):
    df = prepare(
        make_raw(
            [
                {"AMOUNT": 5000.0},
                {"MCC_DESCRIPTION": "CHARITABLE AND SOCIAL SERVICE ORGANIZATI"},
                {"AMOUNT": 20.0},
            ]
        ),
        lookup,
        config,
    )
    assert is_extra(df, config.extras).tolist() == [True, True, False]


def test_relabel_picks_a_repeatable_subset():
    keys = [f"k{i}" for i in range(100)]
    picked = draw_relabel(keys, 30, seed=4)
    assert len(picked) == 30 and set(picked) <= set(keys)
    assert picked == draw_relabel(list(reversed(keys)), 30, seed=4)
