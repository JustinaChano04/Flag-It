"""The dev worker records each job's life and the agent's conversation, and changes nothing else."""

import asyncio
from uuid import uuid4

import pytest
from arq.worker import Retry, get_kwargs

from flag_it.decide.agent.llm import LlmUnavailable, Message, Reply, ToolUse
from flag_it.devtrace import events
from flag_it.devtrace.llm import TracingClient
from flag_it.devtrace.worker import DevWorkerSettings, traced
from flag_it.pipeline.jobs import understand_spec
from flag_it.workers.settings import WorkerSettings
from tests.devtrace.conftest import kinds
from tests.pipeline.helpers import RecordingQueue


def ctx(**extra):
    return {
        "queue": RecordingQueue(),
        "job_id": "understand:x",
        "job_try": 1,
        "max_tries": 5,
        **extra,
    }


def test_arq_sees_the_same_settings_as_the_real_worker():
    """Arq reads only the class's own attributes, so compare what Arq itself would read."""
    dev, prod = get_kwargs(DevWorkerSettings), get_kwargs(WorkerSettings)
    assert dev.keys() == prod.keys()
    assert [f.name for f in dev["functions"]] == [f.name for f in prod["functions"]]
    assert [c.name for c in dev["cron_jobs"]] == [c.name for c in prod["cron_jobs"]]
    for key in ("on_startup", "on_shutdown", "max_tries", "keep_result", "redis_settings"):
        assert dev[key] == prod[key], key


def test_a_finished_job_and_the_jobs_it_queued(redis):
    txn = uuid4()
    queue = RecordingQueue()

    async def job(context, payload):
        context["queue"].enqueue(understand_spec(txn))

    asyncio.run(traced("understand", job)(ctx(queue=queue), {"txn_id": str(txn)}))
    assert kinds(txn) == ["job.started", "job.queued", "job.finished"]
    assert len(queue.specs) == 1  # the real queue still got the job
    assert events.read_events(txn)[1]["data"]["by"] == "understand"


def test_a_retry_records_its_cause(redis):
    txn = uuid4()

    async def job(context, payload):
        try:
            raise RuntimeError("auth failed")
        except RuntimeError as error:
            raise Retry(defer=30) from error

    with pytest.raises(Retry):
        asyncio.run(traced("investigate", job)(ctx(), {"txn_id": str(txn)}))
    retry = events.read_events(txn)[-1]
    assert retry["kind"] == "job.retry"
    assert (
        retry["data"]["error"] == "RuntimeError: auth failed"
        and retry["data"]["defer_seconds"] == 30
    )
    assert retry["data"]["payload"] == {
        "txn_id": str(txn)
    }  # so the page can tell which run it belongs to


def test_a_failure_is_recorded_and_raised(redis):
    txn = uuid4()

    async def job(context, payload):
        raise ValueError("boom")

    with pytest.raises(ValueError):
        asyncio.run(traced("decide", job)(ctx(), {"txn_id": str(txn)}))
    assert kinds(txn)[-1] == "job.failed"


class Scripted:
    model_tag = "scripted"

    def __init__(self, *replies):
        self.replies = list(replies)

    def complete(self, *, system, messages, tools, force_tool=None):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_the_agent_conversation_is_recorded_once_per_message(redis):
    txn, decision = uuid4(), uuid4()
    client = TracingClient(
        Scripted(Reply(tool_uses=(ToolUse("t1", "merchant_history", {}),)), Reply(text="done")),
        txn,
        decision,
    )
    first = [Message("user", "judge this")]
    reply = client.complete(system="SYS", messages=first, tools=())
    second = [
        *first,
        Message("assistant", "", reply.tool_uses),
        Message("user", text="tool result"),
    ]
    client.complete(system="SYS", messages=second, tools=())
    got = events.read_events(txn)
    assert [e["kind"] for e in got] == [
        "agent.request",
        "agent.reply",
        "agent.request",
        "agent.reply",
    ]
    assert got[0]["data"]["system"] == "SYS" and len(got[0]["data"]["messages"]) == 1
    assert [m["text"] for m in got[2]["data"]["messages"]] == ["tool result"]  # only what is new
    assert got[1]["data"]["tool_uses"][0]["name"] == "merchant_history"


def test_an_agent_error_is_recorded_and_raised(redis):
    txn = uuid4()
    client = TracingClient(Scripted(LlmUnavailable("no key")), txn, uuid4())
    with pytest.raises(LlmUnavailable):
        client.complete(system="S", messages=[Message("user", "x")], tools=())
    assert kinds(txn) == ["agent.request", "agent.error"]


def test_a_queued_job_without_a_txn_id_is_recorded_on_the_queuing_job(redis):
    txn = uuid4()

    async def job(context, payload):
        from flag_it.pipeline.jobs import investigate_spec

        context["queue"].enqueue(investigate_spec(uuid4(), uuid4(), ("OSU-PRH-05a",)))

    asyncio.run(traced("decide", job)(ctx(), {"txn_id": str(txn)}))
    assert kinds(txn) == ["job.started", "job.queued", "job.finished"]
