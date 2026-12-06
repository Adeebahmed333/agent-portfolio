"""Agent tools over a local ticket store (SQLite) with an audit log.

Every tool call is recorded in `audit`; the only mutating tool, `write_back`, refuses a medium/high-risk action unless
an approval for that ticket is on record in the store.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .schema import ACTION_RISK, Decision, Ticket

KB_DIR = Path(__file__).resolve().parent.parent / "kb"


def load_kb(kb_dir: Path = KB_DIR) -> list[dict]:
    """Knowledge articles: one Markdown file each, YAML front matter + a short body paraphrasing a public doc.

    Every article names its public `source` URL; tests enforce it. Nothing here comes from any private runbook.
    """
    articles = []
    for f in sorted(kb_dir.glob("*.md")):
        _, front, body = f.read_text(encoding="utf-8").split("---", 2)
        try:
            meta = yaml.safe_load(front)
        except yaml.YAMLError as e:
            raise ValueError(f"bad front matter in {f.name}: {e}") from e
        articles.append({
            "id": meta["id"], "category": meta["category"], "title": meta["title"], "source": meta["source"],
            "also": [u.strip() for u in str(meta.get("also", "")).split(",") if u.strip()],
            "keywords": [str(k).lower() for k in meta.get("keywords", [])],
            # Optional scoping, e.g. an article for one database engine: eligible only if the ticket mentions one of
            # `requires_any`, and never if it mentions one of `excludes`.
            "requires_any": [str(k).lower() for k in meta.get("requires_any", [])],
            "excludes": [str(k).lower() for k in meta.get("excludes", [])],
            "steps": [str(s) for s in meta.get("steps", [])],
            "summary": " ".join(body.split()),
        })
    return articles


KNOWLEDGE = load_kb()


DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "triage.sqlite"
# What a successful write-back does to the ticket's state. Escalations and infrastructure changes stay open.
RESOLVING_ACTIONS = {"rerun_job", "reset_password", "restart_service", "no_action"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets(
    id TEXT PRIMARY KEY, title TEXT, description TEXT, service TEXT, opened_at TEXT, reporter TEXT,
    state TEXT NOT NULL DEFAULT 'New', category TEXT, severity TEXT, action TEXT, risk TEXT,
    approved INTEGER, approver TEXT, knowledge_refs TEXT NOT NULL DEFAULT '[]', work_notes TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS audit(ts TEXT, ticket_id TEXT, tool TEXT, payload TEXT, actor TEXT);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class TicketStore:
    """Local ticket table + audit log in one SQLite file (or ":memory:" for tests)."""

    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False + a lock: FastAPI runs sync endpoints in a thread pool and LangGraph may run nodes
        # in worker threads, so one connection is used from several threads.
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self.conn.executescript(SCHEMA)
            self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def reset(self) -> None:
        with self._lock:
            self.conn.executescript("DELETE FROM tickets; DELETE FROM audit;")
            self.conn.commit()

    # --- audit --------------------------------------------------------------
    def _log(self, ticket_id: str, tool: str, payload: dict, actor: str = "agent") -> None:
        with self._lock:
            self.conn.execute("INSERT INTO audit VALUES (?,?,?,?,?)",
                              (_now(), ticket_id, tool, json.dumps(payload, ensure_ascii=False), actor))
            self.conn.commit()

    def audit(self, ticket_id: str | None = None) -> list[dict]:
        q = "SELECT ts, ticket_id, tool, payload, actor FROM audit" + (" WHERE ticket_id=?" if ticket_id else "") + " ORDER BY rowid"
        with self._lock:
            rows = self.conn.execute(q, (ticket_id,) if ticket_id else ()).fetchall()
        return [{"ts": r[0], "id": r[1], "tool": r[2], "payload": json.loads(r[3]), "actor": r[4]} for r in rows]

    # --- reading the store ----------------------------------------------------
    def ticket(self, ticket_id: str) -> dict | None:
        with self._lock:
            row = self.conn.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["knowledge_refs"], d["work_notes"] = json.loads(d["knowledge_refs"]), json.loads(d["work_notes"])
        d["approved"] = None if d["approved"] is None else bool(d["approved"])
        return d

    def tickets(self, state: str | None = None) -> list[dict]:
        with self._lock:
            ids = [r[0] for r in self.conn.execute(
                "SELECT id FROM tickets" + (" WHERE state=?" if state else "") + " ORDER BY id", (state,) if state else ())]
        return [self.ticket(i) for i in ids]  # type: ignore[misc]

    # --- tools --------------------------------------------------------------
    def load(self, ticket: Ticket) -> bool:
        """Add a ticket from the stream as New. Returns False if it was already in the store (left untouched)."""
        v = ticket.agent_view()
        with self._lock:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO tickets(id, title, description, service, opened_at, reporter, updated_at) VALUES (?,?,?,?,?,?,?)",
                (v["id"], v["title"], v["description"], v["service"], v["opened_at"], v["reporter"], _now()))
            self.conn.commit()
        return cur.rowcount == 1

    def get_ticket(self, ticket_id: str) -> dict:
        self._log(ticket_id, "get_ticket", {})
        t = self.ticket(ticket_id)
        if t is None:
            raise KeyError(ticket_id)
        return {k: t[k] for k in ("id", "title", "description", "service", "opened_at", "reporter", "state")}

    def search_knowledge(self, ticket_id: str, query: str, category: str | None = None, limit: int = 3) -> list[dict]:
        q = query.lower()
        eligible = [a for a in KNOWLEDGE if not any(x in q for x in a["excludes"])
                    and (not a["requires_any"] or any(x in q for x in a["requires_any"]))]
        scored = [(sum(1 for k in art["keywords"] if k in q) + (2 if art["category"] == category else 0), art) for art in eligible]
        hits = [art for score, art in sorted(scored, key=lambda x: -x[0]) if score > 0][:limit]
        self._log(ticket_id, "search_knowledge", {"query": query[:200], "category": category, "hits": [h["id"] for h in hits]})
        return [{k: v for k, v in h.items() if k not in ("keywords", "requires_any", "excludes")} for h in hits]

    def request_approval(self, decision: Decision) -> dict:
        """Idempotent on purpose: LangGraph re-executes a node from its start when it resumes after an interrupt,
        so any side effect placed before `interrupt()` must tolerate running twice."""
        already = any(e["tool"] == "request_approval" and e["payload"].get("action") == decision.action
                      for e in self.audit(decision.id))
        if not already:
            self._log(decision.id, "request_approval", {"action": decision.action, "risk": decision.risk})
        return {"required": decision.risk != "low", "action": decision.action, "risk": decision.risk}

    def record_approval(self, ticket_id: str, approved: bool, approver: str, action: str | None = None) -> None:
        with self._lock:
            self.conn.execute(
                "UPDATE tickets SET approved=?, approver=?, action=COALESCE(?, action), "
                "state=CASE WHEN ? THEN state ELSE 'Needs review' END, updated_at=? WHERE id=?",
                (int(approved), approver, action, int(approved), _now(), ticket_id))
            self.conn.commit()
        self._log(ticket_id, "record_approval", {"approved": approved, "action": action}, actor=approver)

    def write_back(self, decision: Decision, approver: str) -> bool:
        """The only mutating tool. A medium/high-risk action is refused unless an approval for this exact action is
        on record in the store; the caller cannot assert approval itself."""
        rec = self.ticket(decision.id)
        if rec is None:
            raise KeyError(decision.id)
        on_record = rec["approved"] is True and rec["action"] == decision.action
        if ACTION_RISK[decision.action] != "low" and not on_record:
            self._log(decision.id, "write_back_refused", {"action": decision.action, "reason": "no approval on record"})
            return False
        state = "Resolved" if decision.action in RESOLVING_ACTIONS else "In Progress"
        note = f"[agent] {decision.action}: {decision.rationale} | steps: {' / '.join(decision.steps)} (approved by {approver})"
        with self._lock:
            self.conn.execute(
                "UPDATE tickets SET state=?, category=?, severity=?, action=?, risk=?, knowledge_refs=?, "
                "work_notes=json_insert(work_notes, '$[#]', ?), updated_at=? WHERE id=?",
                (state, decision.category, decision.severity, decision.action, decision.risk,
                 json.dumps(decision.knowledge_refs), note, _now(), decision.id))
            self.conn.commit()
        self._log(decision.id, "write_back", {"action": decision.action, "state": state}, actor=approver)
        return True
