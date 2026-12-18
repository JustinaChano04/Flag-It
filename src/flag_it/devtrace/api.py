"""Hook the developer trace into the API from outside: the intake and receipt code are not changed.

    if devtrace.enabled(): devtrace.api.install(app)

- The trace endpoints (routes.py).
- The two queue dependencies are wrapped, so each queued job is also a trace event.
- A middleware reads the intake responses: accepted and duplicate items become events on their transaction,
  invalid items go to the rejected list.
"""

import json
import re

from fastapi import FastAPI, Request
from fastapi.responses import Response

from flag_it.contracts.jobs import ReadReceiptJob
from flag_it.devtrace import events
from flag_it.devtrace.queues import TracingStageQueue
from flag_it.devtrace.routes import router
from flag_it.understand.receipts import upload
from flag_it.workers.queue import get_job_queue

INTAKE_PATHS = re.compile(r"^/transactions(/batch)?$")


class TracingReceiptQueue:
    def __init__(self, inner) -> None:
        self._inner = inner

    def enqueue_read_receipt(self, job: ReadReceiptJob) -> None:
        self._inner.enqueue_read_receipt(job)
        events.emit(job.txn_id, "receipt.uploaded", receipt_id=str(job.receipt_id))
        events.emit(
            job.txn_id,
            "job.queued",
            job="read_receipt",
            job_id=f"read_receipt:{job.receipt_id}",
            by="api",
        )


def _record_intake(body: dict) -> None:
    items = body.get("items") or ([body["item"]] if "item" in body else [])
    for item in items:
        if item.get("status") == "invalid":
            events.reject(item)
        else:
            events.emit(
                item.get("txn_id"),
                f"intake.{item.get('status')}",
                external_id=item.get("external_id"),
            )


def install(app: FastAPI) -> None:
    app.include_router(router)
    app.dependency_overrides[get_job_queue] = lambda: TracingStageQueue(get_job_queue(), by="api")
    app.dependency_overrides[upload.get_queue] = lambda: TracingReceiptQueue(upload.get_queue())

    @app.middleware("http")
    async def trace_intake(request: Request, call_next):
        response = await call_next(request)
        if (
            request.method != "POST"
            or not INTAKE_PATHS.match(request.url.path)
            or response.status_code != 202
        ):
            return response
        body = b"".join([chunk async for chunk in response.body_iterator])
        try:
            _record_intake(json.loads(body))
        except Exception:  # a trace is never worth a failed request
            pass
        return Response(
            body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
        )
