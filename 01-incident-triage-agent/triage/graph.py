"""The LangGraph agent:

    intake -> classify -> enrich -> propose_fix -> approval (interrupt) -> write_back

Human-in-the-loop is a real LangGraph `interrupt`: medium/high-risk actions pause the graph; a human (or the eval
harness's simulated approver) resumes it with `Command(resume={...})`. Low-risk actions are auto-approved by policy.
"""
from __future__ import annotations

import time
import uuid
from typing import Callable, Optional, TypedDict, get_args

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import ValidationError

from .llm import Router
from .schema import ACTION_RISK, Category, Decision, Outcome, Severity, Ticket
from .tools import TicketStore

Approver = Callable[[dict], dict]  # receives the interrupt payload, returns {"approved": bool, "approver": str}

NODES = ["intake", "classify", "enrich", "propose_fix", "approval", "write_back"]


class TriageState(TypedDict, total=False):
    id: str
    ticket: dict
    classification: dict
    knowledge: list[dict]
    decision: dict
    approval_required: bool
    approved: bool
    approver: str
    written_back: bool
    trace: list[str]


def _trace(state: TriageState, node: str) -> list[str]:
    return [*state.get("trace", []), node]


class TriageGraph:
    def __init__(self, store: TicketStore, router: Router, auto_approve_risk: tuple[str, ...] = ("low",)):
        self.store = store
        self.router = router
        self.auto = set(auto_approve_risk)
        self.app = self._build()

    # --- nodes --------------------------------------------------------------
    def intake(self, state: TriageState) -> dict:
        return {"ticket": self.store.get_ticket(state["id"]), "trace": _trace(state, "intake")}

    def classify(self, state: TriageState) -> dict:
        raw = self.router.classify(state["ticket"])
        if raw.get("category") not in get_args(Category):
            raw["category"] = "other"
        if raw.get("severity") not in get_args(Severity):
            raw["severity"] = "P3"
        return {"classification": raw, "trace": _trace(state, "classify")}

    def enrich(self, state: TriageState) -> dict:
        t, c = state["ticket"], state["classification"]
        hits = self.store.search_knowledge(state["id"], f"{t['title']} {t['description']} {t['service']}", category=c["category"])
        return {"knowledge": hits, "trace": _trace(state, "enrich")}

    def propose_fix(self, state: TriageState) -> dict:
        c, kb = state["classification"], state.get("knowledge", [])
        raw = self.router.propose(state["ticket"], c, kb)
        action = raw.get("action") if raw.get("action") in ACTION_RISK else "no_action"
        try:
            decision = Decision(
                id=state["id"], category=c["category"], severity=c["severity"], action=action, risk=ACTION_RISK[action],
                rationale=raw.get("rationale", ""), steps=raw.get("steps", []), confidence=float(c.get("confidence", 0.5)),
                knowledge_refs=raw.get("knowledge_refs", []),
            )
        except ValidationError:
            decision = Decision(id=state["id"], category="other", severity="P3", action="no_action", risk="low",
                                rationale="model output invalid; defaulted to no_action", confidence=0.0)
        return {"decision": decision.model_dump(), "trace": _trace(state, "propose_fix")}

    def approval(self, state: TriageState) -> dict:
        decision = Decision(**state["decision"])
        gate = self.store.request_approval(decision)
        trace = _trace(state, "approval")
        if decision.risk in self.auto:
            self.store.record_approval(decision.id, True, "policy:auto-low-risk", decision.action)
            return {"approval_required": False, "approved": True, "approver": "policy:auto-low-risk", "trace": trace}
        # Pause here. The graph resumes when someone calls invoke(Command(resume={...})) on the same thread.
        # Everything above this line runs again on resume (LangGraph re-executes the node), so it must be idempotent.
        human = interrupt({
            "id": decision.id, "action": decision.action, "risk": decision.risk, "rationale": decision.rationale,
            "steps": decision.steps, "knowledge_refs": decision.knowledge_refs, "question": "Approve this action?", "gate": gate,
        })
        approved = bool(human.get("approved", False))
        approver = str(human.get("approver", "human"))
        self.store.record_approval(decision.id, approved, approver, decision.action)
        return {"approval_required": True, "approved": approved, "approver": approver, "trace": trace}

    def write_back(self, state: TriageState) -> dict:
        ok = self.store.write_back(Decision(**state["decision"]), state.get("approver", ""))
        return {"written_back": ok, "trace": _trace(state, "write_back")}

    # --- graph --------------------------------------------------------------
    def _build(self):
        g = StateGraph(TriageState)
        for name in NODES:
            g.add_node(name, getattr(self, name))
        g.add_edge(START, "intake")
        g.add_edge("intake", "classify")
        g.add_edge("classify", "enrich")
        g.add_edge("enrich", "propose_fix")
        g.add_edge("propose_fix", "approval")
        g.add_conditional_edges("approval", lambda s: "write" if s.get("approved") else "stop", {"write": "write_back", "stop": END})
        g.add_edge("write_back", END)
        return g.compile(checkpointer=MemorySaver())

    # --- running ------------------------------------------------------------
    def start(self, ticket: Ticket, thread_id: Optional[str] = None) -> tuple[str, dict]:
        """Run until done or until the approval interrupt. Returns (thread_id, state)."""
        self.store.load(ticket)
        tid = thread_id or str(uuid.uuid4())
        state = self.app.invoke({"id": ticket.id}, {"configurable": {"thread_id": tid}})
        return tid, state

    def resume(self, thread_id: str, approved: bool, approver: str) -> dict:
        return self.app.invoke(Command(resume={"approved": approved, "approver": approver}), {"configurable": {"thread_id": thread_id}})

    @staticmethod
    def pending_interrupt(state: dict) -> Optional[dict]:
        ints = state.get("__interrupt__") or []
        return ints[0].value if ints else None

    def run(self, ticket: Ticket, approver: Optional[Approver] = None) -> Outcome:
        """Synchronous end-to-end run; `approver` answers the interrupt (default: decline)."""
        o, _ = self.run_with_state(ticket, approver)
        return o

    def run_with_state(self, ticket: Ticket, approver: Optional[Approver] = None) -> tuple[Outcome, dict]:
        t0 = time.perf_counter()
        u = self.router.usage
        tok0, cost0 = (u.input_tokens, u.output_tokens), u.cost_usd
        tid, state = self.start(ticket)
        payload = self.pending_interrupt(state)
        if payload is not None:
            answer = approver(payload) if approver else {"approved": False, "approver": "nobody"}
            state = self.resume(tid, bool(answer.get("approved")), str(answer.get("approver", "human")))
        outcome = Outcome(
            decision=Decision(**state["decision"]),
            approved=bool(state.get("approved", False)),
            approver=state.get("approver", ""),
            written_back=bool(state.get("written_back", False)),
            latency_ms=int((time.perf_counter() - t0) * 1000),
            input_tokens=u.input_tokens - tok0[0],
            output_tokens=u.output_tokens - tok0[1],
            cost_usd=u.cost_usd - cost0,
        )
        return outcome, state
