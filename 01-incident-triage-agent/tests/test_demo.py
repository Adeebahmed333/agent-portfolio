"""The one-command demo, end to end on a temp store (pytest has no terminal, so 'ask' must fall back to declining)."""
from triage.demo import main, run_demo
from triage.tools import TicketStore


def test_demo_approve_all_writes_every_ticket_back(tmp_path, capsys):
    db = tmp_path / "t.sqlite"
    s = run_demo(n=30, approve="all", db=db, dataset=tmp_path / "t.jsonl")
    assert s["processed"] == 30 and s["violations"] == 0
    assert s["approvals_asked"] > 0 and s["declined"] == 0
    store = TicketStore(db)
    rows = store.tickets()
    assert len(rows) == 30 and all(r["state"] in ("Resolved", "In Progress") for r in rows)
    assert all(r["work_notes"] and r["knowledge_refs"] for r in rows)
    assert "APPROVAL NEEDED" in capsys.readouterr().out


def test_demo_without_terminal_declines_risky_actions(tmp_path):
    db = tmp_path / "t.sqlite"
    s = run_demo(n=30, approve="ask", db=db, dataset=tmp_path / "t.jsonl")
    assert s["approved"] == 0 and s["declined"] == s["approvals_asked"] > 0
    store = TicketStore(db)
    assert len(store.tickets("Needs review")) == s["declined"]
    for r in store.tickets("Needs review"):
        tools = [e["tool"] for e in store.audit(r["id"])]
        assert "write_back" not in tools


def test_keep_only_processes_new_tickets_and_show_works(tmp_path, capsys):
    db, ds = tmp_path / "t.sqlite", tmp_path / "t.jsonl"
    run_demo(n=10, approve="all", db=db, dataset=ds)
    again = run_demo(n=12, approve="all", db=db, dataset=ds, keep=True)
    assert again["processed"] == 2 and len(TicketStore(db).tickets()) == 12
    assert main(["show", "TKT-0001", "--db", str(db)]) == 0
    assert "audit:" in capsys.readouterr().out


def test_terminal_approver_yes_no_all(monkeypatch, capsys):
    from triage.demo import TerminalApprover

    answers = iter(["y", "n", "a"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    ap = TerminalApprover("ask")
    p = {"action": "kill_session", "risk": "high", "steps": ["x"], "knowledge_refs": ["KB-DB-01"]}
    assert ap(p)["approved"] is True
    assert ap(p)["approved"] is False
    assert ap(p)["approved"] is True       # 'a' approves this one...
    assert ap(p)["approved"] is True       # ...and every one after it without asking
    assert ap.mode == "all" and ap.asked == 4
    assert "postgresql.org" in capsys.readouterr().out  # the cited public source is shown to the approver


def test_stdin_flag_reads_piped_answers_and_echoes_them(tmp_path, monkeypatch, capsys):
    import io

    monkeypatch.setattr("sys.stdin", io.StringIO("y\nn\n"))
    s = run_demo(n=30, approve="ask", db=tmp_path / "t.sqlite", dataset=tmp_path / "t.jsonl", stdin=True)
    out = capsys.readouterr().out
    assert s["approved"] == 1 and s["declined"] == s["approvals_asked"] - 1  # 'y', then 'n', then EOF -> decline the rest
    assert "remaining: y" in out and "remaining: n" in out  # the pipe does not echo, so the demo does
    assert str(tmp_path) not in out and "AppData" not in out and "C:\\" not in out  # no absolute paths in the transcript
    assert "from t.jsonl" in out and "store:  t.sqlite" in out  # outside the project: bare file names
