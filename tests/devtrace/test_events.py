"""Trace events are best effort: off by default, never raise, bounded in size and lifetime."""

import json
from uuid import uuid4

from flag_it.devtrace import events
from tests.devtrace.fake_redis import BrokenRedis


def test_off_unless_dev_tools_is_set(monkeypatch):
    monkeypatch.delenv(events.DEV_TOOLS_ENV, raising=False)
    monkeypatch.setenv(events.REDIS_URL_ENV, "redis://localhost:6379/0")
    assert not events.enabled()
    assert events.client() is None
    events.emit(uuid4(), "job.started")  # a no-op, not an error
    assert events.read_events(uuid4()) is None


def test_off_without_redis_even_when_enabled(monkeypatch):
    monkeypatch.setenv(events.DEV_TOOLS_ENV, "1")
    monkeypatch.delenv(events.REDIS_URL_ENV, raising=False)
    assert events.client() is None


def test_events_come_back_in_order_with_their_data(redis):
    txn = uuid4()
    events.emit(txn, "job.started", job="decide", try_=1)
    events.emit(txn, "job.finished", job="decide", seconds=0.04)
    got = events.read_events(txn)
    assert [e["kind"] for e in got] == ["job.started", "job.finished"]
    assert got[1]["data"] == {"job": "decide", "seconds": 0.04}
    assert redis.ttl[f"flag_it:trace:{txn}"] == events.TTL_SECONDS


def test_a_redis_failure_never_reaches_the_caller(monkeypatch):
    monkeypatch.setenv(events.DEV_TOOLS_ENV, "1")
    monkeypatch.setattr(events, "client", lambda: BrokenRedis())
    events.emit(uuid4(), "job.started")
    events.reject({"index": 0})
    assert events.read_events(uuid4()) is None  # "unavailable", not an exception


def test_a_large_event_is_cut_and_marked(redis):
    txn = uuid4()
    events.emit(txn, "agent.request", system="x" * (events.MAX_EVENT_BYTES * 2))
    [event] = events.read_events(txn)
    assert event["data"]["truncated"] is True
    assert len(json.dumps(event["data"])) < events.MAX_EVENT_BYTES * 1.1


def test_no_txn_id_means_no_event(redis):
    events.emit(None, "job.started")
    assert not redis.streams


def test_rejected_items_are_capped_newest_first(redis):
    for index in range(events.MAX_REJECTED + 5):
        events.reject({"index": index})
    rejected = events.read_rejected()
    assert len(rejected) == events.MAX_REJECTED
    assert rejected[0]["index"] == events.MAX_REJECTED + 4
