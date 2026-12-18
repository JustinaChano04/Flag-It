"""Assemble one transaction's trace from the stage tables, plus its events from Redis.

This is a read-only view for developers. It reads the tables directly (not through the contract models), so
it shows what is stored, including rows a model would reject.
"""

from typing import Any
from uuid import UUID

from flag_it.db.connection import Conn
from flag_it.devtrace import events

Row = dict[str, Any]


def _all(conn: Conn, sql: str, *args: Any) -> list[Row]:
    return conn.execute(sql, args).fetchall()


def _one(conn: Conn, sql: str, *args: Any) -> Row | None:
    return conn.execute(sql, args).fetchone()


def stage(understood: bool, latest_route: str | None, has_run: bool) -> str:
    """Where the transaction is now, in one word the list can show."""
    if not understood:  # intake writes the normalized row; understand writes the category
        return "understand"
    if not has_run:
        return "decide"
    return latest_route or "investigate"


def build_trace(conn: Conn, txn_id: UUID) -> Row | None:
    txn = _one(conn, "SELECT * FROM txn WHERE txn_id = %s", txn_id)
    if txn is None:
        return None
    raw = _one(conn, "SELECT * FROM raw_transaction WHERE raw_id = %s", txn["raw_id"])
    normalized = _all(
        conn, "SELECT * FROM normalized_transaction WHERE txn_id = %s ORDER BY created_at", txn_id
    )
    categories = _all(
        conn, "SELECT * FROM category_result WHERE txn_id = %s ORDER BY created_at", txn_id
    )
    anomalies = _all(
        conn, "SELECT * FROM anomaly_result WHERE txn_id = %s ORDER BY created_at", txn_id
    )

    files = _all(conn, "SELECT * FROM receipt_file WHERE txn_id = %s ORDER BY uploaded_at", txn_id)
    extractions = _all(
        conn, "SELECT * FROM receipt_extraction WHERE txn_id = %s ORDER BY created_at", txn_id
    )
    receipts = [
        {"file": f, "extractions": [e for e in extractions if e["receipt_id"] == f["receipt_id"]]}
        for f in files
    ]

    snapshots = {
        s["snapshot_id"]: s
        for s in _all(conn, "SELECT * FROM combined_expense_snapshot WHERE txn_id = %s", txn_id)
    }
    flags = _all(conn, "SELECT * FROM flag WHERE txn_id = %s ORDER BY check_id", txn_id)
    verdicts = _all(
        conn,
        "SELECT v.* FROM agent_verdict v JOIN decision_run r USING (decision_id) "
        "WHERE r.txn_id = %s ORDER BY v.check_id",
        txn_id,
    )
    reviews = _all(
        conn,
        "SELECT o.* FROM review_outcome o JOIN decision_run r USING (decision_id) "
        "WHERE r.txn_id = %s ORDER BY o.created_at",
        txn_id,
    )
    runs = []
    for run in _all(
        conn, "SELECT * FROM decision_run WHERE txn_id = %s ORDER BY created_at DESC", txn_id
    ):
        did = run["decision_id"]
        runs.append(
            {
                "run": run,
                "snapshot": snapshots.get(run["snapshot_id"]),
                "flags": [f for f in flags if f["decision_id"] == did],
                "agent_verdicts": [v for v in verdicts if v["decision_id"] == did],
                "reviews": [o for o in reviews if o["decision_id"] == did],
            }
        )

    trace_events = events.read_events(txn_id)
    latest = runs[0]["run"] if runs else None
    return {
        "txn_id": txn_id,
        "stage": stage(bool(categories), latest["route"] if latest else None, latest is not None),
        "created_at": txn["created_at"],
        "intake": {"txn": txn, "raw": raw},
        "understand": {"normalized": normalized, "categories": categories, "anomalies": anomalies},
        "receipts": receipts,
        "runs": runs,
        "events": trace_events or [],
        "events_available": trace_events is not None,
    }


def recent(conn: Conn, limit: int = 50) -> list[Row]:
    """The newest transactions, with where each one is now."""
    rows = _all(
        conn,
        """
        SELECT t.txn_id, t.created_at, r.merchant_name, r.amount, r.source, r.external_id, r.source_file,
               EXISTS (SELECT 1 FROM category_result c WHERE c.txn_id = t.txn_id) AS understood,
               latest.route, latest.decision_id IS NOT NULL AS has_run, latest.created_at AS run_at,
               (SELECT count(*) FROM decision_run d WHERE d.txn_id = t.txn_id) AS runs
        FROM txn t
        JOIN raw_transaction r USING (raw_id)
        LEFT JOIN LATERAL (
            SELECT decision_id, route, created_at FROM decision_run d
            WHERE d.txn_id = t.txn_id ORDER BY created_at DESC LIMIT 1
        ) latest ON true
        ORDER BY t.created_at DESC
        LIMIT %s
    """,
        limit,
    )
    for row in rows:
        row["stage"] = stage(row.pop("understood"), row["route"], row.pop("has_run"))
    return rows
