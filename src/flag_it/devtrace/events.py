"""Write and read trace events. Every write is best effort: a trace must never break the pipeline.

    emit(txn_id, "job.started", job="decide", try_=1)

Layout in Redis (the same server as the queue, FLAG_IT_REDIS_URL):
- `flag_it:trace:<txn_id>`: a stream of events for one transaction. It expires TTL_SECONDS after its last
  event and keeps at most MAX_EVENTS_PER_TXN, so a looping job cannot fill the server.
- `flag_it:trace:rejected`: the last MAX_REJECTED intake items that were invalid (they have no txn_id).

Nothing is written unless FLAG_IT_DEV_TOOLS=1 and FLAG_IT_REDIS_URL is set. One event is limited to
MAX_EVENT_BYTES of JSON; a larger one is cut and marked `truncated`.
"""

import json
import logging
import os
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
from uuid import UUID

DEV_TOOLS_ENV = "FLAG_IT_DEV_TOOLS"
REDIS_URL_ENV = "FLAG_IT_REDIS_URL"
TTL_SECONDS = 24 * 3600
MAX_EVENTS_PER_TXN = 2000
MAX_REJECTED = 50
MAX_EVENT_BYTES = 64 * 1024
REJECTED_KEY = "flag_it:trace:rejected"

log = logging.getLogger(__name__)


def enabled() -> bool:
    return os.environ.get(DEV_TOOLS_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


def _key(txn_id: UUID | str) -> str:
    return f"flag_it:trace:{txn_id}"


@lru_cache
def _client(url: str):
    import redis  # installed with arq

    return redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)


def client():
    """The Redis client for traces, or None when tracing is off or Redis is not configured."""
    url = os.environ.get(REDIS_URL_ENV)
    return _client(url) if enabled() and url else None


def _encode(data: dict[str, Any]) -> str:
    text = json.dumps(data, default=str)
    if len(text) <= MAX_EVENT_BYTES:
        return text
    return json.dumps({"truncated": True, "size": len(text), "head": text[:MAX_EVENT_BYTES]})


def emit(txn_id: UUID | str | None, kind: str, **data: Any) -> None:
    """Record one event on a transaction's trace. Never raises."""
    if txn_id is None:
        return
    try:
        redis = client()
        if redis is None:
            return
        fields = {"kind": kind, "at": datetime.now(timezone.utc).isoformat(), "data": _encode(data)}
        pipe = redis.pipeline()
        pipe.xadd(_key(txn_id), fields, maxlen=MAX_EVENTS_PER_TXN, approximate=True)
        pipe.expire(_key(txn_id), TTL_SECONDS)
        pipe.execute()
    except Exception as error:  # a trace is never worth a failed job
        log.debug("trace event %s for %s not recorded: %r", kind, txn_id, error)


def reject(item: dict[str, Any]) -> None:
    """Record an invalid intake item. Never raises."""
    try:
        redis = client()
        if redis is None:
            return
        entry = {"at": datetime.now(timezone.utc).isoformat(), **item}
        pipe = redis.pipeline()
        pipe.lpush(REJECTED_KEY, _encode(entry))
        pipe.ltrim(REJECTED_KEY, 0, MAX_REJECTED - 1)
        pipe.expire(REJECTED_KEY, TTL_SECONDS)
        pipe.execute()
    except Exception as error:
        log.debug("rejected intake item not recorded: %r", error)


def read_events(txn_id: UUID | str) -> list[dict[str, Any]] | None:
    """The transaction's events, oldest first, or None when events can't be read (off, or Redis down)."""
    redis = client()
    if redis is None:
        return None
    try:
        entries = redis.xrange(_key(txn_id))
    except Exception as error:
        log.warning("trace events for %s unavailable: %r", txn_id, error)
        return None
    events = []
    for event_id, fields in entries:
        fields = {k.decode(): v.decode() for k, v in fields.items()}
        events.append(
            {
                "id": event_id.decode(),
                "kind": fields["kind"],
                "at": fields["at"],
                "data": json.loads(fields["data"]),
            }
        )
    return events


def read_rejected() -> list[dict[str, Any]] | None:
    redis = client()
    if redis is None:
        return None
    try:
        return [json.loads(raw) for raw in redis.lrange(REJECTED_KEY, 0, MAX_REJECTED - 1)]
    except Exception as error:
        log.warning("rejected intake items unavailable: %r", error)
        return None
