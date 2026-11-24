import pytest

from flag_it.devtrace import events
from tests.devtrace.fake_redis import FakeRedis


@pytest.fixture
def redis(monkeypatch):
    """Dev tools on, with trace events going to an in-memory Redis."""
    fake = FakeRedis()
    monkeypatch.setenv(events.DEV_TOOLS_ENV, "1")
    monkeypatch.setattr(events, "client", lambda: fake)
    return fake


def kinds(txn_id) -> list[str]:
    return [event["kind"] for event in events.read_events(txn_id)]
