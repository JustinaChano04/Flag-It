import json
from datetime import datetime, timezone

from flag_it.evals.categorizer.llm.cost import estimate
from flag_it.evals.categorizer.llm.store import (
    LlmLabel,
    append_llm_labels,
    append_reasons,
    done_keys,
    read_llm_labels,
)


def _label(key, model="claude-haiku-5-5", prompt="p1", codebook="v1.0"):
    return LlmLabel(
        row_key=key,
        purpose="train",
        model=model,
        prompt_version=prompt,
        codebook_version=codebook,
        category="lodging",
        confidence="sure",
        misfit=False,
        labeled_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        input_tokens=300,
        cache_read_tokens=7000,
        cache_write_tokens=0,
        output_tokens=100,
    )


def test_round_trip_writes_header_once(tmp_path):
    path = tmp_path / "llm" / "labels.csv"
    append_llm_labels(path, [_label("f:1")])
    append_llm_labels(path, [_label("f:2")])
    assert [l.row_key for l in read_llm_labels(path)] == ["f:1", "f:2"]
    assert path.read_text().count("row_key") == 1


def test_read_missing_file_is_empty(tmp_path):
    assert read_llm_labels(tmp_path / "none.csv") == []


def test_done_keys_match_model_prompt_and_codebook():
    labels = [
        _label("a"),
        _label("b", model="claude-opus-5-5"),
        _label("c", prompt="p2"),
        _label("d", codebook="v1.1"),
    ]
    assert done_keys(labels, "claude-haiku-5-5", "p1", "v1.0") == {"a"}


def test_reasons_are_jsonl(tmp_path):
    path = tmp_path / "reasons.jsonl"
    append_reasons(path, [{"row_key": "a", "reason": "hotel"}])
    append_reasons(path, [{"row_key": "b", "reason": "gas"}])
    assert [json.loads(l)["row_key"] for l in path.read_text().splitlines()] == ["a", "b"]


def test_estimate_scales_and_discounts(config):
    one = estimate(100, 28000, 1200, "claude-opus-5-5", config.llm, batch=False)
    two = estimate(200, 28000, 1200, "claude-opus-5-5", config.llm, batch=False)
    half = estimate(200, 28000, 1200, "claude-opus-5-5", config.llm, batch=True)
    assert two["usd"] > one["usd"]
    assert abs(half["usd"] - two["usd"] / 2) < 1e-9
    assert one["requests"] == 100
