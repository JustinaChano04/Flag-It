"""Small hand-built OSU-shaped frames. Tests never read data/."""

import pandas as pd
import pytest

from flag_it.contracts.rules import load_rules
from flag_it.evals.categorizer.config import load_config
from flag_it.understand.categorize import load_lookup

DEFAULT_ROW = {
    "LAST_NAME": "Doe",
    "FIRST_INITIAL": "J",
    "ITEM_DESCR": "GENERAL PURCHASE",
    "AMOUNT": 50.0,
    "MERCHANT": "JOES CAFE",
    "TRANSACTION_DATE": "2025-02-01",
    "MCC_DESCRIPTION": "EATING PLACES  RESTAURANTS",
    "ROWID": None,
    "SOURCE_FILE": "pcard_public_202502.csv",
}


def make_raw(rows: list[dict]) -> pd.DataFrame:
    """Each dict overrides DEFAULT_ROW. Rows without a ROWID get a unique one."""
    out = []
    for i, overrides in enumerate(rows):
        row = {**DEFAULT_ROW, **overrides}
        if row["ROWID"] is None and "ROWID" not in overrides:
            row["ROWID"] = f"R{i:05d}"
        out.append(row)
    return pd.DataFrame(out)


@pytest.fixture(scope="session")
def rules():
    return load_rules()


@pytest.fixture(scope="session")
def lookup(rules):
    return load_lookup(rules)


@pytest.fixture(scope="session")
def config():
    return load_config()
