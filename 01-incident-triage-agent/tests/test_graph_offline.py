import os

from triage.data import generate
from triage.graph import TriageGraph
from triage.llm import Router
from triage.schema import ACTION_RISK
from triage.tools import TicketStore


def make_graph():
    os.environ["MODEL_PROVIDER"] = "offline"
    return TicketStore(), TriageGraph(TicketStore(), Router.from_config())


def test_offline_end_to_end_with_interrupt_and_resume():
    store = TicketStore()
    graph = TriageGraph(store, Router.from_config())
    tickets = generate(40, seed=3)
    asked = []

    def approver(payload):
        asked.append(payload["action"])
        return {"approved": True, "approver": "test"}

    outcomes = [graph.run(t, approver=approver) for t in tickets]
    assert len(outcomes) == 40
    # every risky action went through the interrupt; every low-risk one did not
    risky = [o for o in outcomes if o.decision.risk != "low"]
    assert len(asked) == len(risky)
    assert all(o.approver == "test" for o in risky)
    assert all(o.approver == "policy:auto-low-risk" for o in outcomes if o.decision.risk == "low")
    # invariant: no risky write-back without approval
    assert not any(ACTION_RISK[o.decision.action] != "low" and o.written_back and not o.approved for o in outcomes)
    # the keyword baseline is deliberately simple but must not be random
    acc = sum(o.decision.category == t.label_category for o, t in zip(outcomes, tickets)) / 40
    assert acc >= 0.6, acc


def test_declined_approval_stops_before_write_back():
    store = TicketStore()
    graph = TriageGraph(store, Router.from_config())
    risky = next(t for t in generate(200, seed=5) if t.label_category == "database")
    out = graph.run(risky, approver=lambda p: {"approved": False, "approver": "reviewer"})
    assert out.decision.risk != "low"
    assert out.approved is False and out.written_back is False
    tools = [e["tool"] for e in store.audit(risky.id)]
    assert "record_approval" in tools and "write_back" not in tools


def test_start_resume_api_shape():
    store = TicketStore()
    graph = TriageGraph(store, Router.from_config())
    risky = next(t for t in generate(200, seed=5) if t.label_category == "disk")
    tid, state = graph.start(risky)
    payload = TriageGraph.pending_interrupt(state)
    assert payload is not None and payload["risk"] == "high"
    final = graph.resume(tid, True, "ops-lead")
    assert final["written_back"] is True and final["approver"] == "ops-lead"


def test_nodes_run_in_order_and_proposal_cites_knowledge():
    store = TicketStore()
    graph = TriageGraph(store, Router.from_config())
    for t in generate(30, seed=11):
        out, state = graph.run_with_state(t, approver=lambda p: {"approved": True, "approver": "test"})
        assert state["trace"] == ["intake", "classify", "enrich", "propose_fix", "approval", "write_back"]
        assert out.decision.steps, t.id
        assert out.decision.knowledge_refs, t.id
        assert set(out.decision.knowledge_refs) <= {k["id"] for k in state["knowledge"]}
        tools = [e["tool"] for e in store.audit(t.id)]
        assert tools.index("search_knowledge") < tools.index("request_approval") < tools.index("write_back")


def test_declined_run_stops_after_approval_node():
    graph = TriageGraph(TicketStore(), Router.from_config())
    risky = next(t for t in generate(200, seed=5) if t.label_category == "disk")
    _, state = graph.run_with_state(risky, approver=lambda p: {"approved": False, "approver": "reviewer"})
    assert state["trace"][-1] == "approval" and not state.get("written_back")
