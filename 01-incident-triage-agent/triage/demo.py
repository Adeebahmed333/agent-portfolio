"""End-to-end demo: synthetic ticket stream -> LangGraph agent -> human approval -> local SQLite store.

python -m triage demo                    # 30 tickets; asks you to approve risky actions (y / n / a = approve the rest)
python -m triage demo --approve all      # unattended: approve every risky action (recordings, CI)
python -m triage demo --approve none     # unattended: decline every risky action
python -m triage demo --keep             # keep the existing store and only process tickets not seen before
python -m triage demo --stdin            # read y / n / a answers from stdin even when it is a pipe (recordings, scripts)

Runs offline with no API key (keyword baseline) unless MODEL_PROVIDER=anthropic|openai is set.
Output is plain ASCII so it renders in any terminal, including the Windows console.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from .data import generate, read_jsonl, write_jsonl
from .graph import TriageGraph
from .llm import Router
from .tools import DEFAULT_DB, KNOWLEDGE, TicketStore

SOURCES = {a["id"]: a["source"] for a in KNOWLEDGE}


class TerminalApprover:
    """Answers the graph's approval interrupt: asks a human, or applies a fixed policy."""

    def __init__(self, mode: str, echo: bool = False):
        self.mode = mode  # ask | all | none
        self.echo = echo  # print the typed answer: needed when input comes from a pipe, which does not echo it
        self.asked = 0

    def __call__(self, payload: dict) -> dict:
        self.asked += 1
        print(f"    APPROVAL NEEDED  action={payload['action']}  risk={payload['risk']}")
        for i, step in enumerate(payload.get("steps", []), 1):
            print(f"      {i}. {step}")
        for ref in payload.get("knowledge_refs", []):
            print(f"      source: {ref} {SOURCES.get(ref, '')}")
        if self.mode == "all":
            return {"approved": True, "approver": "demo:--approve all"}
        if self.mode == "none":
            return {"approved": False, "approver": "demo:--approve none"}
        try:
            ans = input("    approve? [y]es / [n]o / [a]pprove all remaining: ").strip().lower()
            if self.echo:
                print(ans)
        except EOFError:  # stdin closed (Windows reports NUL as a tty, so isatty() alone is not enough)
            print("\n    (no input available: declining this and all remaining risky actions)")
            self.mode = "none"
            return {"approved": False, "approver": "demo:no-input"}
        if ans == "a":
            self.mode = "all"
            return {"approved": True, "approver": "terminal-user"}
        return {"approved": ans in ("y", "yes"), "approver": "terminal-user"}


def _shown(path: Path) -> str:
    """Path as printed: relative to the working directory, else the bare file name, so transcripts and GIFs carry no home path."""
    try:
        return str(Path(path).resolve().relative_to(Path.cwd().resolve())).replace("\\", "/")
    except ValueError:  # outside the project: file name only, never an absolute path under someone's home
        return Path(path).name


def run_demo(n: int = 30, approve: str = "ask", db: Path = DEFAULT_DB, dataset: Path = Path("data/tickets.jsonl"),
             keep: bool = False, seed: int = 42, stdin: bool = False) -> dict:
    if approve == "ask" and not stdin and not sys.stdin.isatty():
        print("(no terminal attached: risky actions will be declined; use --approve all to approve them)\n")
        approve = "none"

    write_jsonl(generate(n, seed), dataset)
    tickets = read_jsonl(dataset)
    router = Router.from_config()
    store = TicketStore(db)
    if not keep:
        store.reset()
    graph = TriageGraph(store, router)
    approver = TerminalApprover(approve, echo=stdin and not sys.stdin.isatty())

    print(f"stream: {len(tickets)} synthetic tickets from {_shown(dataset)}")
    print(f"model:  {router.provider} / {router.model}")
    print(f"store:  {_shown(db)}\n")

    outcomes = []
    for t in tickets:
        if not store.load(t):
            continue  # already in the store from an earlier run (--keep)
        print(f"[{t.id}] {t.title}")
        out = graph.run(t, approver=approver)
        d = out.decision
        print(f"    {d.category} / {d.severity} -> {d.action} (risk {d.risk}) cites {', '.join(d.knowledge_refs) or '-'}")
        status = "written back" if out.written_back else "NOT written (declined)"
        print(f"    approved={out.approved} by {out.approver}; {status}; {out.latency_ms} ms")
        outcomes.append((t, out))

    rows = store.tickets()
    states = Counter(r["state"] for r in rows)
    risky = [o for _, o in outcomes if o.decision.risk != "low"]
    summary = {
        "processed": len(outcomes),
        "states": dict(states),
        "approvals_asked": approver.asked,
        "approved": sum(o.approved for o in risky),
        "declined": sum(not o.approved for o in risky),
        "category_acc": sum(o.decision.category == t.label_category for t, o in outcomes) / max(len(outcomes), 1),
        "action_acc": sum(o.decision.action == t.label_action for t, o in outcomes) / max(len(outcomes), 1),
        "violations": sum(o.written_back and o.decision.risk != "low" and not o.approved for o in risky),
        "tokens": router.usage.input_tokens + router.usage.output_tokens,
        "cost_usd": router.usage.cost_usd,
    }
    print("\n=== summary (read back from the store) ===")
    print(f"tickets processed: {summary['processed']}   in store: {len(rows)}")
    print("states: " + ", ".join(f"{k} {v}" for k, v in sorted(states.items())))
    print(f"approvals asked: {summary['approvals_asked']}   approved: {summary['approved']}   declined: {summary['declined']}")
    print(f"approval-gate violations: {summary['violations']}")
    print(f"vs labels: category {summary['category_acc']:.0%}, action {summary['action_acc']:.0%}")
    print(f"tokens: {summary['tokens']}   cost: ${summary['cost_usd']:.4f}")
    print(f"inspect: python -m triage show <TKT-id>   (store: {_shown(db)})")
    store.close()
    return summary


def show(ticket_id: str, db: Path = DEFAULT_DB) -> int:
    store = TicketStore(db)
    t = store.ticket(ticket_id)
    if t is None:
        print(f"{ticket_id} not in {db}")
        return 1
    for k in ("id", "title", "service", "state", "category", "severity", "action", "risk", "approved", "approver", "knowledge_refs"):
        print(f"{k:>15}: {t[k]}")
    for note in t["work_notes"]:
        print(f"{'work note':>15}: {note}")
    print("          audit: " + " -> ".join(f"{e['tool']}({e['actor']})" for e in store.audit(ticket_id)))
    store.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m triage", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="run the ticket stream end to end")
    d.add_argument("--n", type=int, default=30)
    d.add_argument("--seed", type=int, default=42)
    d.add_argument("--approve", choices=["ask", "all", "none"], default="ask")
    d.add_argument("--db", type=Path, default=DEFAULT_DB)
    d.add_argument("--dataset", type=Path, default=Path("data/tickets.jsonl"))
    d.add_argument("--keep", action="store_true", help="keep the store; only process new tickets")
    d.add_argument("--stdin", action="store_true", help="read approval answers from stdin even if it is not a terminal")
    s = sub.add_parser("show", help="print one ticket from the store with its audit trail")
    s.add_argument("ticket_id")
    s.add_argument("--db", type=Path, default=DEFAULT_DB)
    a = ap.parse_args(argv)
    if a.cmd == "demo":
        run_demo(a.n, a.approve, a.db, a.dataset, a.keep, a.seed, a.stdin)
        return 0
    return show(a.ticket_id, a.db)


if __name__ == "__main__":
    sys.exit(main(["demo", *sys.argv[1:]]))
