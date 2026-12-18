"""A stage queue that also records each queued job on the transaction's trace."""

from flag_it.devtrace import events
from flag_it.pipeline.jobs import JobSpec, StageQueue


class TracingStageQueue:
    def __init__(self, inner: StageQueue, by: str, txn_id=None) -> None:
        """`txn_id` is used for a job whose payload has none (investigate names only its run)."""
        self._inner = inner
        self.by = by
        self.txn_id = txn_id

    def enqueue(self, spec: JobSpec) -> None:
        self._inner.enqueue(spec)
        events.emit(
            spec.payload.get("txn_id") or self.txn_id,
            "job.queued",
            job=spec.name,
            job_id=spec.job_id,
            by=self.by,
        )

    def close(self) -> None:
        close = getattr(self._inner, "close", None)
        if close is not None:
            close()
