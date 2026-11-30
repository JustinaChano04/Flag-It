import shutil
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from flag_it.evals.categorizer.data import prepare
from flag_it.evals.categorizer.labels import Label, append_labels
from flag_it.evals.categorizer.llm.__main__ import Paths, main, train_order
from flag_it.evals.categorizer.llm.store import read_llm_labels
from tests.evals.categorizer.conftest import make_raw
from tests.evals.categorizer.llm.fakes import FakeClient

REPO = Path(__file__).resolve().parents[4]


@pytest.fixture
def rows(lookup, config):
    raw = make_raw(
        [
            {"TRANSACTION_DATE": "2024-01-05", "MERCHANT": "HAMPTON INN", "ITEM_DESCR": "ROOM"},
            {"TRANSACTION_DATE": "2024-02-05", "MERCHANT": "FISHER SCI", "ITEM_DESCR": "VIALS"},
            {"TRANSACTION_DATE": "2024-03-05", "MERCHANT": "LOWES", "ITEM_DESCR": "BOLTS"},
            {"TRANSACTION_DATE": "2024-04-05", "MERCHANT": "NOKEY", "ROWID": float("nan")},
            {"TRANSACTION_DATE": "2025-02-05", "MERCHANT": "JOES CAFE"},
            {"TRANSACTION_DATE": "2025-05-05", "MERCHANT": "TEST CAFE"},
        ]
    )
    return prepare(raw, lookup, config)


@pytest.fixture
def root(tmp_path, rows):
    (tmp_path / "evals/categorizer/samples").mkdir(parents=True)
    shutil.copy(REPO / "evals/categorizer/codebook.md", tmp_path / "evals/categorizer/codebook.md")
    cols = ["row_key", "split", "group", "seen", "informative"]
    for name, split in (("pilot", "dev"), ("test", "test")):
        part = rows[rows["split"] == split][cols].assign(set_name=name, is_extra=False)
        part.to_csv(tmp_path / f"evals/categorizer/samples/{name}.csv", index=False)
    return tmp_path


def _run(argv, rows, root, client):
    main(argv, client=client, rows=rows, paths=Paths(root))


def test_dry_run_sends_nothing(rows, root, capsys):
    client = FakeClient()
    _run(["train", "--n", "2", "--model", "claude-haiku-5-5"], rows, root, client)
    assert client.messages.batches.created == [] and client.messages.calls == []
    out = capsys.readouterr().out
    assert "dry run" in out and "about $" in out


def test_train_stores_labels_and_skips_done_rows(rows, root, capsys):
    client = FakeClient()
    argv = ["train", "--n", "2", "--model", "claude-haiku-5-5", "--yes"]
    _run(argv, rows, root, client)
    labels = read_llm_labels(Paths(root).llm_labels)
    assert len(labels) == 2 and {l.purpose for l in labels} == {"train"}
    train_keys = set(rows.loc[rows["split"] == "train", "row_key"].dropna())
    assert {l.row_key for l in labels} <= train_keys
    reasons = (root / "exports/llm/reasons.jsonl").read_text()
    assert "hotel room" in reasons and "hotel room" not in Paths(root).llm_labels.read_text()
    _run(argv, rows, root, client)
    assert len(client.messages.batches.created) == 1
    assert "nothing to label" in capsys.readouterr().out


def test_train_order_is_nested_and_train_only(rows):
    order = train_order(rows, 21)
    assert set(order) == set(rows.loc[rows["split"] == "train", "row_key"].dropna())
    assert len(order) == 3  # the row without a ROWID has no key
    assert train_order(rows, 21)[:2] == order[:2]


def test_resume_collects_an_existing_batch(rows, root):
    client = FakeClient()
    argv = ["train", "--n", "3", "--model", "claude-haiku-5-5", "--yes"]
    _run(argv, rows, root, client)
    Paths(root).llm_labels.unlink()  # as if the run died before storing
    _run(
        ["train", "--n", "3", "--model", "claude-haiku-5-5", "--resume-batch", "batch_1"],
        rows,
        root,
        client,
    )
    assert len(client.messages.batches.created) == 1
    assert len(read_llm_labels(Paths(root).llm_labels)) == 3


def test_predict_refuses_test_rows_without_flag(rows, root):
    with pytest.raises(SystemExit):
        _run(["predict", "test", "--yes"], rows, root, FakeClient())


def test_predict_labels_dev_sets(rows, root):
    _run(
        ["predict", "pilot", "--sync", "--yes", "--model", "claude-haiku-5-5"],
        rows,
        root,
        FakeClient(),
    )
    labels = read_llm_labels(Paths(root).llm_labels)
    assert [l.purpose for l in labels] == ["eval"]


def test_unknown_model_is_refused(rows, root):
    with pytest.raises(SystemExit):
        _run(["train", "--n", "1", "--model", "gpt-x"], rows, root, FakeClient())


def test_worksheet_runs_reports_and_caches(rows, root):
    sheet = root / "exports/codebook-worksheet-marked.md"
    sheet.parent.mkdir(parents=True, exist_ok=True)
    sheet.write_text(
        "## `lodging`: Lodging\n\n| # | Merchant | MCC | Item | Amount | Your call |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| 1 | HAMPTON INN | EATING PLACES  RESTAURANTS | ROOM | $50.00 | here |\n"
        "| 2 | NOKEY | EATING PLACES  RESTAURANTS | GENERAL PURCHASE | $50.00 | ? |\n"
    )
    client = FakeClient()
    _run(["worksheet", "--yes", "--model", "claude-haiku-5-5"], rows, root, client)
    report = (root / "exports/llm/worksheet-claude-haiku-5-5.md").read_text()
    assert "1 of 1" in report
    assert len(client.messages.calls) == 2  # the unkeyed row is labeled too
    _run(["worksheet", "--yes", "--model", "claude-haiku-5-5"], rows, root, client)
    assert len(client.messages.calls) == 2  # cached
    assert not Paths(root).llm_labels.exists()  # worksheet answers stay in exports/


def test_trust_writes_a_report(rows, root):
    key = rows.loc[rows["split"] == "dev", "row_key"].iloc[0]
    label = Label(
        row_key=key,
        set_name="pilot",
        label_pass="first",
        category="lodging",
        confidence="sure",
        misfit=False,
        note="",
        labeler="JC",
        labeled_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        seconds=None,
        codebook_version="v1.0",
    )
    append_labels(Paths(root).human_labels, [label])
    argv = ["predict", "pilot", "--sync", "--yes", "--model", "claude-haiku-5-5"]
    _run(argv, rows, root, FakeClient())
    _run(["trust", "pilot", "--model", "claude-haiku-5-5"], rows, root, FakeClient())
    report = next((root / "evals/categorizer/reports").glob("trust-pilot-*.md")).read_text()
    assert "Agreement with your labels" in report and "100.0%" in report
