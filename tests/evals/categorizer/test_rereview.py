from datetime import datetime, timezone

from flag_it.evals.categorizer.data import prepare
from flag_it.evals.categorizer.labels import Label
from flag_it.evals.categorizer.rereview import affected
from tests.evals.categorizer.conftest import make_raw


def _label(key, version, label_pass="first"):
    return Label(
        row_key=key,
        set_name="pilot",
        label_pass=label_pass,
        category="meals_refreshments",
        confidence="sure",
        misfit=False,
        note="",
        labeler="JC",
        labeled_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        seconds=None,
        codebook_version=version,
    )


def test_affected_finds_old_labels_on_matching_rows(lookup, config):
    rows = prepare(
        make_raw(
            [
                {"MERCHANT": "EUREKA WATER COMPANY", "ROWID": "A"},
                {"MERCHANT": "EUREKA WATER COMPANY", "ROWID": "B"},
                {"MCC_DESCRIPTION": "BOOK STORES", "ROWID": "C"},
                {"MERCHANT": "OTHER", "ROWID": "D"},
            ]
        ),
        lookup,
        config,
    )
    k = lambda r: f"pcard_public_202502.csv:{r}"
    labels = [
        _label(k("A"), "v1.0"),
        _label(k("B"), "v1.1"),
        _label(k("C"), "v1.0"),
        _label(k("D"), "v1.0"),
        _label(k("A"), "v1.0", "relabel"),
    ]
    got = affected(labels, rows, "v1.1", {"eureka water"}, {"book stores"})
    assert got == [k("A"), k("C")]  # B already on v1.1, D doesn't match, relabel pass ignored
