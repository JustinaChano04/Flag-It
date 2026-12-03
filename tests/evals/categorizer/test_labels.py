import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from flag_it.evals.categorizer.labels import (
    Label,
    append_labels,
    codebook_version,
    current,
    ingest,
    read_labels,
)
from flag_it.evals.categorizer.labelstudio import parse_export

EXPORT = json.loads((Path(__file__).parent / "ls_export.json").read_text())


def test_parse_takes_the_newest_annotation_and_skips_cancelled():
    parsed = parse_export(EXPORT)
    assert len(parsed) == 1
    p = parsed[0]
    assert (p.row_key, p.category, p.confidence, p.misfit, p.used_history, p.note, p.seconds) == (
        "f.csv:A",
        "services_shipping_fees",
        "best_guess",
        True,
        True,
        "advertising",
        12.0,
    )


def test_ingest_stamps_labeler_and_version(rules):
    [label] = ingest(EXPORT, rules, "JC", "v1.0", {"f.csv:A", "f.csv:B"})
    assert (label.labeler, label.codebook_version, label.label_pass) == ("JC", "v1.0", "first")


def test_ingest_rejects_unknown_categories_and_keys(rules):
    bad = json.loads(json.dumps(EXPORT))
    bad[0]["annotations"][1]["result"][0]["value"]["choices"] = ["books: Books"]
    with pytest.raises(ValueError, match="books") as err:
        ingest(bad, rules, "JC", "v1.0", set())
    assert "f.csv:A" in str(err.value)  # unknown key reported in the same error


def _label(key, when, category="lodging", label_pass="first"):
    return Label(
        row_key=key,
        set_name="pilot",
        label_pass=label_pass,
        category=category,
        confidence="sure",
        misfit=False,
        note="",
        labeler="JC",
        labeled_at=when,
        seconds=None,
        codebook_version="v1.0",
    )


def test_labels_round_trip_and_newest_wins(tmp_path):
    path = tmp_path / "labels.csv"
    t1, t2 = datetime(2026, 12, 1, tzinfo=timezone.utc), datetime(2026, 12, 2, tzinfo=timezone.utc)
    append_labels(path, [_label("k", t1, "lodging")])
    append_labels(path, [_label("k", t2, "airfare_baggage"), _label("k", t1, "lodging", "relabel")])
    labels = read_labels(path)
    assert len(labels) == 3
    now = current(labels)
    assert now[("k", "first")].category == "airfare_baggage"
    assert now[("k", "relabel")].category == "lodging"


def test_codebook_version_is_read_from_the_header(tmp_path):
    p = tmp_path / "codebook.md"
    p.write_text("# Codebook\n\n**Version:** v1.2 (pilot).\n")
    assert codebook_version(p) == "v1.2"
