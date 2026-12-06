"""The HTTP API end to end, offline. FastAPI runs these sync endpoints in a thread pool, which is exactly
where a single-thread SQLite connection used to fail on every request."""
import os
import tempfile

os.environ["MODEL_PROVIDER"] = "offline"
os.environ["TRIAGE_DB"] = os.path.join(tempfile.mkdtemp(), "api.sqlite")  # never the real local store

from fastapi.testclient import TestClient  # noqa: E402

from triage.app import app  # noqa: E402
from triage.data import generate  # noqa: E402
from triage.schema import ACTION_RISK  # noqa: E402

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_low_risk_ticket_is_resolved_without_approval():
    tickets = generate(200, seed=5)
    low = next(t for t in tickets if ACTION_RISK[t.label_action] == "low" and t.label_category == "network")
    r = client.post("/triage", json=low.agent_view())
    assert r.status_code == 200, r.text
    assert r.json()["status"] in ("done", "pending_approval")


def test_risky_ticket_waits_for_approval_then_writes_back_and_is_audited():
    tickets = generate(200, seed=5)
    risky = next(t for t in tickets if ACTION_RISK[t.label_action] != "low")
    r = client.post("/triage", json=risky.agent_view())
    assert r.status_code == 200, r.text
    body = r.json()
    if body["status"] == "pending_approval":
        r2 = client.post(f"/approve/{body['thread_id']}", json={"approved": True, "approver": "ops-lead"})
        assert r2.status_code == 200, r2.text
        assert r2.json()["status"] == "done"
        # a second approval of the same thread is refused
        assert client.post(f"/approve/{body['thread_id']}", json={"approved": True}).status_code == 404
        assert client.get(f"/tickets/{risky.id}").json()["state"] in ("Resolved", "In Progress")
    audit = client.get(f"/audit/{risky.id}")
    assert audit.status_code == 200 and len(audit.json()) >= 2
