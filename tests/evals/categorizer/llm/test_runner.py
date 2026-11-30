from types import SimpleNamespace

import pytest

from flag_it.evals.categorizer.llm.prompt import answer_schema
from flag_it.evals.categorizer.llm.runner import (
    BatchRunner,
    SyncRunner,
    build_params,
    parse_message,
)
from tests.evals.categorizer.llm.fakes import FakeClient, answer, message


def test_build_params(config, rules):
    params = build_params(
        "claude-haiku-5-5", config.llm, [{"type": "text", "text": "s"}], answer_schema(rules), "row"
    )
    assert params["model"] == "claude-haiku-5-5"
    assert params["max_tokens"] == config.llm.max_tokens
    assert params["output_config"]["effort"] == config.llm.effort
    assert params["output_config"]["format"]["type"] == "json_schema"
    assert params["messages"] == [{"role": "user", "content": "row"}]
    assert "fallbacks" not in params and "temperature" not in params


def test_parse_valid(rules):
    out = parse_message(message(answer("equipment_tools", "best_guess")), rules)
    assert out.error is None
    assert out.answer.category == "equipment_tools"
    assert out.usage == {
        "input_tokens": 300,
        "output_tokens": 120,
        "cache_read_tokens": 7000,
        "cache_write_tokens": 0,
    }


@pytest.mark.parametrize(
    "msg,needle",
    [
        (message(answer(), stop_reason="refusal"), "refusal"),
        (message(answer(), stop_reason="max_tokens"), "max_tokens"),
        (message(text="not json"), "invalid"),
        (message(answer("snacks")), "unknown category"),
    ],
)
def test_parse_errors(rules, msg, needle):
    out = parse_message(msg, rules)
    assert out.answer is None and needle in out.error


def test_sync_runner_maps_ids(rules):
    client = FakeClient(lambda p: message(answer(p["messages"][0]["content"])))
    params = {"r1": {"messages": [{"role": "user", "content": "lodging"}]}}
    params["r2"] = {"messages": [{"role": "user", "content": "parking_tolls"}]}
    out = SyncRunner(client, rules, workers=2).run(params)
    assert out["r1"].answer.category == "lodging"
    assert out["r2"].answer.category == "parking_tolls"


def test_batch_runner_polls_and_maps_back(rules):
    client = FakeClient(lambda p: message(answer(p["messages"][0]["content"])))
    client.messages.batches.polls_before_end = 3
    client.messages.batches.results_override = {
        "r000002": SimpleNamespace(type="expired"),
        "r000003": SimpleNamespace(
            type="errored", error=SimpleNamespace(type="invalid_request", message="bad")
        ),
    }
    seen = []
    runner = BatchRunner(client, rules, poll_seconds=0, on_created=seen.append)
    params = {
        "r000001": {"messages": [{"role": "user", "content": "lodging"}]},
        "r000002": {"messages": [{"role": "user", "content": "lodging"}]},
        "r000003": {"messages": [{"role": "user", "content": "lodging"}]},
    }
    out = runner.run(params)
    assert seen == ["batch_1"]
    assert out["r000001"].answer.category == "lodging"
    assert "expired" in out["r000002"].error
    assert "errored" in out["r000003"].error


def test_batch_runner_rejects_bad_custom_ids(rules):
    with pytest.raises(ValueError):
        BatchRunner(FakeClient(), rules, poll_seconds=0).run({"a:b": {}})


def test_batch_runner_resumes_without_creating(rules):
    client = FakeClient()
    client.messages.batches.create([{"custom_id": "r1", "params": {"messages": []}}])
    out = BatchRunner(client, rules, poll_seconds=0).run({}, resume_id="batch_1")
    assert len(client.messages.batches.created) == 1
    assert out["r1"].answer.category == "lodging"
