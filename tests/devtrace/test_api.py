"""The trace endpoints exist only with dev tools on, and intake shows up on the trace without changing intake."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from flag_it.api import create_app
from flag_it.deps import get_conn
from flag_it.devtrace import events
from flag_it.devtrace.queues import TracingStageQueue
from flag_it.fixtures.seed import seed
from flag_it.workers.queue import get_job_queue
from tests.devtrace.conftest import kinds
from tests.intake.test_service import item
from tests.pipeline.helpers import RecordingQueue


@pytest.fixture
def queue():
    return RecordingQueue()


@pytest.fixture
def client(conn, queue, redis):
    app = create_app()
    app.dependency_overrides[get_conn] = lambda: conn
    app.dependency_overrides[get_job_queue] = lambda: TracingStageQueue(queue, by="api")
    return TestClient(app)


def test_no_dev_routes_without_dev_tools(conn, monkeypatch):
    monkeypatch.delenv(events.DEV_TOOLS_ENV, raising=False)
    app = create_app()
    app.dependency_overrides[get_conn] = lambda: conn
    assert TestClient(app).get("/dev/status").status_code == 404


def test_status(client):
    assert client.get("/dev/status").json() == {"dev_tools": True, "events": True}


def test_an_accepted_transaction_is_traced_from_intake(client, queue):
    txn_id = client.post("/transactions", json=item()).json()["item"]["txn_id"]
    assert kinds(txn_id) == ["job.queued", "intake.accepted"]
    trace = client.get(f"/dev/transactions/{txn_id}/trace").json()
    assert trace["stage"] == "understand"
    assert trace["intake"]["raw"]["external_id"] == "A-1001"
    assert trace["runs"] == [] and trace["events_available"] is True
    [row] = [r for r in client.get("/dev/transactions").json()["items"] if r["txn_id"] == txn_id]
    assert row["stage"] == "understand" and row["merchant_name"] == "SQ *JOES CAFE"


def test_a_duplicate_is_an_event_on_the_first_transaction(client):
    txn_id = client.post("/transactions", json=item()).json()["item"]["txn_id"]
    client.post("/transactions", json=item())
    assert kinds(txn_id)[-1] == "intake.duplicate"


def test_an_invalid_item_goes_to_the_rejected_list(client):
    response = client.post("/transactions", json=item(agencynbr=None))
    assert response.json()["item"]["status"] == "invalid"  # the response itself is unchanged
    [rejected] = client.get("/dev/rejected").json()["items"]
    assert rejected["errors"][0]["field"] == "agencynbr"


def test_unknown_transaction_is_404(client):
    assert client.get(f"/dev/transactions/{uuid4()}/trace").status_code == 404


def test_a_decided_transaction_shows_its_runs_flags_and_snapshot(client, conn):
    seed(conn)
    txn_id = conn.execute(
        "SELECT txn_id FROM decision_run JOIN flag USING (txn_id) LIMIT 1"
    ).fetchone()["txn_id"]
    trace = client.get(f"/dev/transactions/{txn_id}/trace").json()
    assert trace["runs"] and trace["runs"][0]["snapshot"]["payload"]
    assert any(run["flags"] for run in trace["runs"])
    assert trace["understand"]["normalized"]
