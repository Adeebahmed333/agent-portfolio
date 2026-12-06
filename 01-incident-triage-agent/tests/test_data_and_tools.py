from triage.data import generate, read_jsonl, write_jsonl
from triage.schema import ACTION_RISK, Decision
from triage.tools import TicketStore


def test_generator_is_deterministic_and_labelled(tmp_path):
    a, b = generate(60, seed=7), generate(60, seed=7)
    assert [t.id for t in a] == [t.id for t in b]
    assert [t.title for t in a] == [t.title for t in b]
    assert all(t.label_category and t.label_severity and t.label_action for t in a)
    assert len({t.label_category for t in a}) >= 5
    p = write_jsonl(a, tmp_path / "t.jsonl")
    back = read_jsonl(p)
    assert back[0] == a[0]


def test_agent_view_hides_labels():
    t = generate(1)[0]
    v = t.agent_view()
    assert "label_category" not in v and "label_action" not in v and "title" in v


def test_write_back_refuses_risky_action_without_approval_on_record():
    store = TicketStore()
    t = generate(1)[0]
    store.load(t)
    risky = Decision(id=t.id, category="database", severity="P2", action="kill_session", risk=ACTION_RISK["kill_session"])
    assert store.write_back(risky, approver="nobody") is False
    # a declined approval is on record but does not count
    store.record_approval(t.id, False, "reviewer", "kill_session")
    assert store.write_back(risky, approver="reviewer") is False
    assert store.ticket(t.id)["state"] == "Needs review"
    # an approval for a different action does not count either
    store.record_approval(t.id, True, "dba", "escalate_dba")
    assert store.write_back(risky, approver="dba") is False
    tools = [e["tool"] for e in store.audit(t.id)]
    assert tools.count("write_back_refused") == 3 and "write_back" not in tools
    store.record_approval(t.id, True, "dba", "kill_session")
    assert store.write_back(risky, approver="dba") is True
    assert store.ticket(t.id)["state"] == "In Progress"


def test_low_risk_write_back_and_knowledge_search():
    store = TicketStore()
    t = generate(1)[0]
    store.load(t)
    hits = store.search_knowledge(t.id, "payments-svc returning HTTP 500 errors after deploy", category="application")
    assert hits and hits[0]["id"] == "KB-APP-01" and hits[0]["source"].startswith("https://")
    low = Decision(id=t.id, category="job_failure", severity="P2", action="rerun_job", risk="low", steps=["Rerun the job"],
                   knowledge_refs=["KB-JOB-01"])
    assert store.write_back(low, approver="policy:auto-low-risk") is True
    rec = store.ticket(t.id)
    assert rec["state"] == "Resolved" and rec["knowledge_refs"] == ["KB-JOB-01"] and "Rerun the job" in rec["work_notes"][0]


def test_store_persists_across_connections_and_load_is_idempotent(tmp_path):
    db = tmp_path / "triage.sqlite"
    t = generate(1)[0]
    store = TicketStore(db)
    assert store.load(t) is True
    assert store.load(t) is False  # same ticket from the stream again: ignored, not reset
    d = Decision(id=t.id, category="network", severity="P2", action="escalate_network", risk="low", rationale="r")
    assert store.write_back(d, approver="policy:auto-low-risk")
    store.close()

    reopened = TicketStore(db)
    rec = reopened.ticket(t.id)
    assert rec["state"] == "In Progress" and rec["action"] == "escalate_network" and len(rec["work_notes"]) == 1
    assert [e["tool"] for e in reopened.audit(t.id)] == ["write_back"]
    assert len(reopened.tickets()) == 1
    reopened.close()


def test_hard_mode_rewrites_exact_shares_without_changing_labels():
    from collections import Counter

    std, hard = generate(200, seed=42), generate(200, seed=42, hard=True)
    assert [t.model_dump(include={"id", "label_category", "label_severity", "label_action", "service"}) for t in std] == \
           [t.model_dump(include={"id", "label_category", "label_severity", "label_action", "service"}) for t in hard]
    v = Counter(t.variant for t in hard)
    assert v["paraphrased"] + v["paraphrased+red_herring"] == 60      # 30%
    assert v["red_herring"] + v["paraphrased+red_herring"] == 50      # 25%
    assert Counter(t.variant for t in std) == {"standard": 200}
    assert [t.description for t in hard] == [t.description for t in generate(200, seed=42, hard=True)]  # deterministic
    changed = sum(a.title != b.title or a.description != b.description for a, b in zip(std, hard))
    assert 60 <= changed <= 110
    assert "variant" not in hard[0].agent_view()  # the agent never sees how a ticket was made
    assert all("{" not in t.title + t.description for t in hard)  # every template slot was filled
