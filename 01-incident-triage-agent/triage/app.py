"""FastAPI wrapper: POST a ticket, get a decision or a pending approval; approve it; read the audit log.

uvicorn triage.app:app --reload
"""
from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from .graph import TriageGraph
from .llm import Router
from .schema import Ticket
from .tools import DEFAULT_DB, TicketStore

app = FastAPI(title="incident-triage-agent", version="0.1.0")
_router = Router.from_config()
_store = TicketStore(os.getenv("TRIAGE_DB", str(DEFAULT_DB)))
_graph = TriageGraph(_store, _router)
_pending: dict[str, str] = {}  # thread_id -> ticket id


class Approval(BaseModel):
    approved: bool
    approver: str = "api-user"


@app.get("/health")
def health() -> dict:
    return {"ok": True, "provider": _router.provider, "model": _router.model}


@app.post("/triage")
def triage(ticket: Ticket) -> dict:
    tid, state = _graph.start(ticket)
    payload = TriageGraph.pending_interrupt(state)
    if payload is not None:
        _pending[tid] = ticket.id
        return {"status": "pending_approval", "thread_id": tid, "proposal": payload}
    return {"status": "done", "thread_id": tid, "decision": state["decision"], "approved": state.get("approved"),
            "written_back": state.get("written_back", False)}


@app.post("/approve/{thread_id}")
def approve(thread_id: str, body: Approval) -> dict:
    if thread_id not in _pending:
        raise HTTPException(404, "unknown or already-resolved thread")
    state = _graph.resume(thread_id, body.approved, body.approver)
    _pending.pop(thread_id, None)
    return {"status": "done", "decision": state["decision"], "approved": state.get("approved"),
            "written_back": state.get("written_back", False)}


@app.get("/audit/{ticket_id}")
def audit(ticket_id: str) -> list[dict]:
    return _store.audit(ticket_id)


@app.get("/tickets/{ticket_id}")
def ticket(ticket_id: str) -> dict:
    t = _store.ticket(ticket_id)
    if t is None:
        raise HTTPException(404, "unknown ticket")
    return t


@app.get("/usage")
def usage() -> dict:
    u = _router.usage
    return {"calls": u.calls, "input_tokens": u.input_tokens, "output_tokens": u.output_tokens, "cost_usd": round(u.cost_usd, 6)}
