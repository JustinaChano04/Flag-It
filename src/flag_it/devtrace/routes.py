"""Developer trace endpoints. Mounted only when FLAG_IT_DEV_TOOLS=1 (see api.py), so they return 404 otherwise.

These are not part of the contract: their shape can change with the trace page.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query

from flag_it.db.connection import Conn
from flag_it.deps import get_conn
from flag_it.devtrace import events
from flag_it.devtrace.trace import build_trace, recent

router = APIRouter(prefix="/dev", tags=["dev"])

DbConn = Annotated[Conn, Depends(get_conn)]


@router.get("/status")
def status() -> dict[str, Any]:
    return {"dev_tools": True, "events": events.client() is not None}


@router.get("/transactions")
def list_transactions(
    conn: DbConn, limit: Annotated[int, Query(ge=1, le=200)] = 50
) -> dict[str, Any]:
    return {"items": recent(conn, limit)}


@router.get("/transactions/{txn_id}/trace")
def get_trace(txn_id: UUID, conn: DbConn) -> dict[str, Any]:
    trace = build_trace(conn, txn_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="unknown txn_id")
    return trace


@router.get("/rejected")
def rejected() -> dict[str, Any]:
    items = events.read_rejected()
    return {"items": items or [], "events_available": items is not None}
