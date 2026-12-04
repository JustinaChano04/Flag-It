from datetime import datetime, timezone

import pandas as pd
import pytest

from flag_it.evals.categorizer.labels import Label
from flag_it.evals.categorizer.score import (
    costly_errors,
    coverage_curve,
    per_category,
    render_markdown,
    rules_added,
    scored_frame,
    slice_accuracy,
    self_agreement,
    weighted_accuracy,
)


def _label(key, category, confidence="sure", label_pass="first", note=""):
    return Label(
        row_key=key,
        set_name="s",
        label_pass=label_pass,
        category=category,
        confidence=confidence,
        misfit=False,
        note=note,
        labeler="JC",
        labeled_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        seconds=None,
        codebook_version="v1.0",
    )


def _frame(judgment_on=(), exclude_judgment=False):
    # Group A: 900 rows in the split, 2 sampled, both right. Group B: 100 rows, 2 sampled, 1 right.
    rows = pd.DataFrame(
        {
            "row_key": [f"r{i}" for i in range(1000)],
            "split": "dev",
            "group": ["A"] * 900 + ["B"] * 100,
        }
    )
    samples = pd.DataFrame(
        {
            "row_key": ["r0", "r1", "r900", "r901", "r902"],
            "group": ["A", "A", "B", "B", "B"],
            "is_extra": False,
            "seen": True,
            "informative": False,
            "split": "dev",
        }
    )
    labels = [
        _label("r0", "lodging"),
        _label("r1", "lodging"),
        _label("r900", "lodging"),
        _label("r901", "lodging"),
        _label("r902", "lodging", "cant_tell"),
    ]
    labels = [
        (
            _label(l.row_key, l.category, l.confidence, note="changed in review (j: x)")
            if l.row_key in judgment_on
            else l
        )
        for l in labels
    ]
    preds = pd.DataFrame(
        {
            "category": ["lodging", "lodging", "lodging", "airfare_baggage", "lodging"],
            "confidence": [0.9, 0.9, 0.5, 0.9, 0.2],
        },
        index=pd.Index(["r0", "r1", "r900", "r901", "r902"], name="row_key"),
    )
    return scored_frame(labels, samples, rows, preds, exclude_judgment=exclude_judgment)


def test_accuracy_is_weighted_to_the_real_mix():
    acc, margin, n = weighted_accuracy(_frame())
    assert n == 4  # cant_tell is not scored
    assert acc == pytest.approx(0.9 * 1.0 + 0.1 * 0.5)
    assert margin == pytest.approx(1.96 * (0.1**2 * 0.25 / 2) ** 0.5)


def test_coverage_curve_and_cant_tell_below_threshold():
    curve = {p["threshold"]: p for p in coverage_curve(_frame(), [0.0, 0.6])}
    assert curve[0.0]["coverage"] == pytest.approx(1.0)
    # At 0.6, r900 (weight 50, conf 0.5) is escalated: accepted weight 900 + 50 of 1000.
    assert curve[0.6]["coverage"] == pytest.approx(0.95)
    assert curve[0.6]["accuracy"] == pytest.approx(900 / 950)
    assert curve[0.6]["cant_tell_below"] == pytest.approx(1.0)


def test_self_agreement_pairs_the_two_passes():
    labels = [
        _label("a", "lodging"),
        _label("a", "lodging", label_pass="relabel"),
        _label("b", "lodging"),
        _label("b", "airfare_baggage", label_pass="relabel"),
    ]
    assert self_agreement(labels) == (0.5, 2)


def test_costly_errors_name_the_rules_the_mistake_skips(rules):
    missed = rules_added(rules, "equipment_tools") - rules_added(rules, "office_general_supplies")
    assert "OSU-EQP-01" in missed
    frame = pd.DataFrame(
        {
            "true": ["equipment_tools", "lodging"],
            "pred": ["office_general_supplies", "lodging"],
            "is_extra": False,
            "confidence_label": "sure",
        }
    )
    [err] = costly_errors(frame, rules)
    assert (err["true"], err["pred"], err["count"]) == (
        "equipment_tools",
        "office_general_supplies",
        1,
    )
    assert "OSU-EQP-01" in err["missed_rules"]


def test_slices_split_seen_and_new():
    frame = _frame()
    frame.loc[frame["row_key"] == "r0", "seen"] = False
    got = slice_accuracy(frame, "seen")
    assert set(got) == {"seen", "new"}
    assert got["new"] == (1.0, 1)


def test_report_has_the_headline_sections(rules):
    text = render_markdown("lookup-abc", ["pilot"], _frame(), [], rules, [0.0, 0.6])
    for heading in (
        "## Accuracy",
        "## Slices",
        "## Costly errors",
        "## Coverage by confidence",
        "## Labels",
    ):
        assert heading in text
    assert "lookup-abc" in text


def test_slices_split_labels_that_needed_history():
    frame = _frame()
    assert not frame["used_history"].any()  # the default: labeled from the row alone
    frame.loc[frame["row_key"] == "r901", "used_history"] = True
    got = slice_accuracy(frame, "used_history")
    assert set(got) == {"label needed history", "label from the row alone"}
    assert got["label needed history"] == (0.0, 1)


def test_judgment_labels_are_flagged_and_can_be_left_out():
    frame = _frame(judgment_on={"r901"})
    assert frame.loc[frame["row_key"] == "r901", "judgment"].item()
    assert weighted_accuracy(frame)[2] == 4
    excluded = _frame(judgment_on={"r901"}, exclude_judgment=True)
    acc, _, n = weighted_accuracy(excluded)
    assert n == 3  # r901, the only wrong row, is out; group B is now r900 alone, weight 100
    assert acc == pytest.approx(1.0)


def test_report_gives_accuracy_without_judgment_labels(rules):
    text = render_markdown("m", ["test"], _frame(judgment_on={"r901"}), [], rules, [0.0])
    assert "Without the 1 labels changed on Claude's judgment" in text
    plain = render_markdown("m", ["test"], _frame(), [], rules, [0.0])
    assert "judgment" not in plain


def test_per_category_recall_and_precision():
    got = per_category(_frame()).set_index("category")
    # true lodging x4 (cant_tell r902 left out); r901 predicted airfare
    assert got.loc["lodging", "support"] == 4
    assert got.loc["lodging", "recall"] == pytest.approx(0.75)
    assert got.loc["lodging", "precision"] == pytest.approx(1.0)
    assert got.loc["airfare_baggage", "support"] == 0
    assert got.loc["airfare_baggage", "precision"] == pytest.approx(0.0)


def test_report_has_a_per_category_table(rules):
    assert "## Per category" in render_markdown("m", ["s"], _frame(), [], rules, [0.0])
