"""The pipeline worker with the developer trace switched on. The real worker module is not changed.

    FLAG_IT_DEV_TOOLS=1 .venv/bin/python -m arq flag_it.devtrace.worker.DevWorkerSettings

Same jobs, same sweeps, same settings as flag_it.workers.settings.WorkerSettings. Each job is wrapped so its
start, finish, retry and failure are trace events; the queue records every job it queues and who queued it;
the investigate job's model client records the agent's conversation. Arq gives each job its own copy of the
context, so swapping the client or the queue for one job does not affect another.
"""

import time
from collections.abc import Awaitable, Callable
from functools import wraps
from typing import Any
from uuid import UUID

from arq.cron import cron
from arq.worker import Retry, func

from flag_it.contracts.decide import DecisionRun
from flag_it.devtrace import events
from flag_it.devtrace.llm import TracingClient
from flag_it.devtrace.queues import TracingStageQueue
from flag_it.pipeline import sweeps
from flag_it.pipeline.jobs import DECIDE, INVESTIGATE, READ_RECEIPT, UNDERSTAND
from flag_it.workers import settings as real

Job = Callable[..., Awaitable[None]]


def _decision_txn(ctx: dict, decision_id: str) -> UUID | None:
    with ctx["connect"]() as conn:
        row = conn.execute(
            "SELECT txn_id FROM decision_run WHERE decision_id = %s", (decision_id,)
        ).fetchone()
    return row["txn_id"] if row else None


def traced(name: str, job: Job) -> Job:
    @wraps(job)
    async def wrapper(ctx: dict, payload: dict[str, Any]) -> None:
        txn_id = payload.get("txn_id")
        if txn_id is None and "decision_id" in payload:
            try:
                txn_id = _decision_txn(ctx, payload["decision_id"])
            except Exception:
                txn_id = None
        ctx = {**ctx, "queue": TracingStageQueue(ctx["queue"], by=name, txn_id=txn_id)}
        if name == INVESTIGATE and txn_id is not None and "llm" in ctx and "decision_id" in payload:
            ctx["llm"] = TracingClient(ctx["llm"], txn_id, payload["decision_id"])
        common = {
            "job": name,
            "job_id": ctx.get("job_id"),
            "try": ctx.get("job_try", 1),
            "max_tries": ctx.get("max_tries"),
            "payload": payload,
        }  # every event says which run it is for
        events.emit(txn_id, "job.started", **common)
        started = time.monotonic()
        try:
            await job(ctx, payload)
        except Retry as retry:
            cause = retry.__cause__
            events.emit(
                txn_id,
                "job.retry",
                **common,
                defer_seconds=_seconds(retry.defer_score),
                error=f"{type(cause).__name__}: {cause}" if cause else None,
            )
            raise
        except Exception as error:
            events.emit(
                txn_id,
                "job.failed",
                **common,
                error=f"{type(error).__name__}: {error}",
                seconds=round(time.monotonic() - started, 3),
            )
            raise
        events.emit(txn_id, "job.finished", **common, seconds=round(time.monotonic() - started, 3))

    return wrapper


def _seconds(defer_score: int | None) -> float | None:
    return defer_score / 1000 if defer_score else None


def traced_sweep(name: str, sweep: Job) -> Job:
    """A sweep that finds nothing leaves no trace; one that queues work shows on that transaction as `by`."""

    @wraps(sweep)
    async def wrapper(ctx: dict) -> None:
        await sweep({**ctx, "queue": TracingStageQueue(ctx["queue"], by=f"sweep:{name}")})

    return wrapper


async def sweep_stuck_runs(ctx: dict) -> None:
    """As the real stuck-run sweep, plus an event on each run it ends."""

    def end_stuck(conn, now):
        ended: list[DecisionRun] = list(sweeps.stuck_runs(conn, now, real.PIPELINE))
        for run in ended:
            real.log.error(
                "run %s for %s had no route after %d minutes: sent to human_review",
                run.decision_id,
                run.txn_id,
                real.PIPELINE.stuck_after_minutes,
            )
            events.emit(
                run.txn_id,
                "sweep.ended_stuck_run",
                decision_id=str(run.decision_id),
                stuck_after_minutes=real.PIPELINE.stuck_after_minutes,
            )
        return ()

    await real._sweep(ctx, end_stuck)


def _stage(job: Job, name: str):
    return func(traced(name, job), name=name, keep_result=real.KEEP_RESULT)


class DevWorkerSettings:
    # Arq reads settings from the class's own __dict__, not inherited ones, so every setting is listed here.
    functions = [
        _stage(real.understand_job, UNDERSTAND),
        _stage(real.decide_job, DECIDE),
        _stage(real.investigate_job, INVESTIGATE),
        _stage(real.read_receipt_job, READ_RECEIPT),
    ]
    cron_jobs = [
        cron(traced_sweep("due_reruns", real.sweep_due_reruns), name="sweep_due_reruns"),
        cron(
            traced_sweep("unrun_transactions", real.sweep_unrun_transactions),
            name="sweep_unrun_transactions",
        ),
        cron(
            traced_sweep("unread_receipts", real.sweep_unread_receipts),
            name="sweep_unread_receipts",
        ),
        cron(traced_sweep("lost_receipts", real.sweep_lost_receipts), name="sweep_lost_receipts"),
        cron(sweep_stuck_runs, name="sweep_stuck_runs"),
    ]
    on_startup = real.WorkerSettings.on_startup
    on_shutdown = real.WorkerSettings.on_shutdown
    max_tries = real.WorkerSettings.max_tries
    keep_result = real.WorkerSettings.keep_result
    redis_settings = real.WorkerSettings.redis_settings
