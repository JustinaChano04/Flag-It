"""Just enough of a Redis client for the trace: streams, lists, expiry, pipelines. Bytes in, bytes out."""

from collections import defaultdict


def _b(value) -> bytes:
    return value if isinstance(value, bytes) else str(value).encode()


class FakeRedis:
    def __init__(self) -> None:
        self.streams: dict[str, list] = defaultdict(list)
        self.lists: dict[str, list] = defaultdict(list)
        self.ttl: dict[str, int] = {}

    def pipeline(self):
        return self

    def execute(self):
        return []

    def xadd(self, key, fields, maxlen=None, approximate=False):
        stream = self.streams[key]
        stream.append((_b(f"{len(stream) + 1}-0"), {_b(k): _b(v) for k, v in fields.items()}))
        if maxlen is not None:
            del stream[:-maxlen]

    def xrange(self, key):
        return list(self.streams.get(key, []))

    def expire(self, key, seconds):
        self.ttl[key] = seconds

    def lpush(self, key, value):
        self.lists[key].insert(0, _b(value))

    def ltrim(self, key, start, end):
        self.lists[key] = self.lists[key][start : end + 1]

    def lrange(self, key, start, end):
        return self.lists[key][start : end + 1]


class BrokenRedis(FakeRedis):
    def execute(self):
        raise ConnectionError("redis is down")

    def xrange(self, key):
        raise ConnectionError("redis is down")
