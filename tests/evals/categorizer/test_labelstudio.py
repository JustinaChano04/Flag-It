import html
from pathlib import Path

from flag_it.evals.categorizer.data import prepare
from flag_it.evals.categorizer.history import history_for
from flag_it.evals.categorizer.labelstudio import (
    LAYOUT_PATH,
    TASK_DATA_KEYS,
    label_config,
    to_tasks,
)
from flag_it.evals.categorizer.sample import SAMPLE_COLUMNS
from tests.evals.categorizer.conftest import make_raw

REPO = Path(__file__).resolve().parents[3]


def test_layout_lists_every_category_by_id(rules):
    xml = label_config(rules)
    for category_id, name in rules.categories.items():
        assert f'value="{category_id}: {html.escape(name)}"' in xml
    for value in ("sure", "best_guess", "cant_tell", "misfit", "used_history"):
        assert f'value="{value}"' in xml


def test_the_committed_layout_is_current(rules):
    assert (REPO / LAYOUT_PATH).read_text() == label_config(rules)


def _one_task(lookup, config, merchant="ACME <b>TOOLS</b>"):
    raw = make_raw(
        [
            {"TRANSACTION_DATE": "2024-06-01", "MERCHANT": "PAST & CO"},
            {"MERCHANT": merchant, "MCC_DESCRIPTION": "BOOK STORES", "ROWID": "T"},
        ]
    )
    df = prepare(raw, lookup, config)
    key = "pcard_public_202502.csv:T"
    sample = df[df.row_key == key].assign(set_name="pilot", is_extra=False)[SAMPLE_COLUMNS]
    return to_tasks(sample, df, history_for(df, [key], 10), "first")[0]["data"]


def test_tasks_never_carry_the_lookup_category(lookup, config):
    data = _one_task(lookup, config)
    assert set(data) == TASK_DATA_KEYS
    text = " ".join(str(v) for v in data.values())
    assert "office_general_supplies" not in text and "Office & general supplies" not in text


def test_task_text_is_escaped(lookup, config):
    data = _one_task(lookup, config)
    assert "<b>" not in data["history_html"] and "PAST &amp; CO" in data["history_html"]
    assert "ACME <b>TOOLS</b>" in data["row_text"]  # Text tags show plain text, not HTML
