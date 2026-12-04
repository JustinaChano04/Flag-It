from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest

from flag_it.evals.categorizer.data import train_order
from flag_it.evals.categorizer.llm.store import LlmLabel
from flag_it.evals.categorizer.train.labels import LabelLeak, training_frame

T0 = datetime(2026, 12, 3, tzinfo=timezone.utc)


def _label(key, category="meals_refreshments", confidence="sure", purpose="train", **over):
    fields = dict(
        row_key=key,
        purpose=purpose,
        model="claude-haiku-5-5",
        prompt_version="p2",
        codebook_version="v1.3",
        category=category,
        confidence=confidence,
        misfit=False,
        labeled_at=T0,
        input_tokens=0,
        cache_read_tokens=0,
        cache_write_tokens=0,
        output_tokens=0,
    )
    return LlmLabel(**{**fields, **over})


@pytest.fixture
def rows():
    return pd.DataFrame(
        {
            "row_key": [f"t{i}" for i in range(6)] + ["d0", "x0"],
            "split": ["train"] * 6 + ["dev", "test"],
            "AMOUNT": range(8),
        }
    )


def test_config_has_train_settings(config):
    assert config.train.model == "claude-haiku-5-5"
    assert config.train.weights == {"sure": 1.0, "best_guess": 0.6}


def test_keeps_train_labels_under_the_key_with_weights(rows, config):
    labels = [
        _label("t0"),
        _label("t1", confidence="best_guess"),
        _label("t2", confidence="cant_tell"),
        _label("t3", model="claude-sonnet-5-5"),
        _label("t4", codebook_version="v1.2"),
    ]
    frame = training_frame(rows, labels, config.train, seed=21)
    assert sorted(frame["row_key"]) == ["t0", "t1"]
    assert dict(zip(frame["row_key"], frame["weight"])) == {"t0": 1.0, "t1": 0.6}
    assert "AMOUNT" in frame.columns


def test_newest_label_wins(rows, config):
    labels = [
        _label("t0", category="lodging", labeled_at=T0 + timedelta(hours=1)),
        _label("t0", category="airfare_baggage"),
    ]
    frame = training_frame(rows, labels, config.train, seed=21)
    assert frame["category"].tolist() == ["lodging"]


def test_eval_labels_on_dev_rows_are_ignored(rows, config):
    frame = training_frame(rows, [_label("t0"), _label("d0", purpose="eval")], config.train, 21)
    assert frame["row_key"].tolist() == ["t0"]


@pytest.mark.parametrize("key", ["d0", "x0"])
def test_a_train_label_off_the_train_split_raises(rows, config, key):
    with pytest.raises(LabelLeak):
        training_frame(rows, [_label(key)], config.train, 21)


def test_rows_come_in_draw_order(rows, config):
    labels = [_label(f"t{i}") for i in range(6)]
    frame = training_frame(rows, labels, config.train, 21)
    assert frame["row_key"].tolist() == train_order(rows, 21)
