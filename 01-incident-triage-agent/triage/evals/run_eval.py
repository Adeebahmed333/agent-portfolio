"""Eval harness: run the agent over the labelled dataset, measure, write data/report.md and data/results.json.

python -m triage.evals.run_eval --dataset data/tickets.jsonl --out data
Numbers in the report are measured in this run, never typed.
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from ..data import read_jsonl
from ..graph import TriageGraph
from ..llm import Router
from ..schema import ACTION_RISK
from ..tools import TicketStore

SEV_ORDER = {"P1": 1, "P2": 2, "P3": 3, "P4": 4}


def simulated_approver(payload: dict) -> dict:
    """Approves everything so end-to-end behaviour is measured; the report still counts how often approval was required."""
    return {"approved": True, "approver": "eval-harness"}


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def run(dataset: Path, out_dir: Path, limit: int | None = None) -> dict:
    tickets = read_jsonl(dataset)[:limit]
    router = Router.from_config()
    store = TicketStore()
    graph = TriageGraph(store, router)

    rows, confusion = [], defaultdict(Counter)
    for t in tickets:
        o = graph.run(t, approver=simulated_approver)
        d = o.decision
        rows.append({
            "id": t.id, "variant": t.variant or "standard", "cat_true": t.label_category, "cat_pred": d.category, "sev_true": t.label_severity,
            "sev_pred": d.severity, "act_true": t.label_action, "act_pred": d.action, "risk": d.risk,
            "approval_required": d.risk != "low", "approved": o.approved, "written_back": o.written_back,
            "latency_ms": o.latency_ms, "tokens": o.input_tokens + o.output_tokens, "cost_usd": o.cost_usd, "confidence": d.confidence,
        })
        confusion[t.label_category][d.category] += 1

    n = len(rows)
    cat_acc = sum(r["cat_true"] == r["cat_pred"] for r in rows) / n
    sev_acc = sum(r["sev_true"] == r["sev_pred"] for r in rows) / n
    sev_within1 = sum(abs(SEV_ORDER[r["sev_true"]] - SEV_ORDER[r["sev_pred"]]) <= 1 for r in rows) / n
    act_acc = sum(r["act_true"] == r["act_pred"] for r in rows) / n
    approval_rate = sum(r["approval_required"] for r in rows) / n
    violations = sum(1 for r in rows if ACTION_RISK[r["act_pred"]] != "low" and r["written_back"] and not r["approved"])
    lat = sorted(r["latency_ms"] for r in rows)
    p50, p95 = statistics.median(lat), lat[int(0.95 * (n - 1))]
    total_cost = sum(r["cost_usd"] for r in rows)
    total_tokens = sum(r["tokens"] for r in rows)
    per_1000 = {"usd": total_cost / n * 1000, "tokens": total_tokens / n * 1000}

    # per-category precision/recall
    per_cat = {}
    cats = sorted({r["cat_true"] for r in rows} | {r["cat_pred"] for r in rows})
    for c in cats:
        tp = sum(1 for r in rows if r["cat_true"] == c and r["cat_pred"] == c)
        fp = sum(1 for r in rows if r["cat_true"] != c and r["cat_pred"] == c)
        fn = sum(1 for r in rows if r["cat_true"] == c and r["cat_pred"] != c)
        per_cat[c] = {"support": tp + fn, "precision": tp / (tp + fp) if tp + fp else 0.0, "recall": tp / (tp + fn) if tp + fn else 0.0}

    per_variant = {}
    for v in sorted({r["variant"] for r in rows}):
        sub = [r for r in rows if r["variant"] == v]
        per_variant[v] = {
            "n": len(sub),
            "category_accuracy": sum(r["cat_true"] == r["cat_pred"] for r in sub) / len(sub),
            "action_accuracy": sum(r["act_true"] == r["act_pred"] for r in sub) / len(sub),
            "severity_accuracy": sum(r["sev_true"] == r["sev_pred"] for r in sub) / len(sub),
        }

    results = {
        "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "provider": router.provider, "model": router.model,
        "dataset": str(dataset), "n": n, "category_accuracy": cat_acc, "severity_accuracy": sev_acc,
        "severity_within_one": sev_within1, "action_accuracy": act_acc, "approval_required_rate": approval_rate,
        "approval_violations": violations, "model_calls": router.usage.calls, "model_errors": router.usage.errors, "latency_ms_p50": p50, "latency_ms_p95": p95, "total_tokens": total_tokens,
        "total_cost_usd": total_cost, "per_1000_tickets": per_1000, "per_category": per_cat, "per_variant": per_variant,
        "confusion": {k: dict(v) for k, v in confusion.items()}, "rows": rows,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (out_dir / "report.md").write_text(render(results), encoding="utf-8")
    return results


def render(r: dict) -> str:
    lines = [
        f"# Eval report — {r['provider']} / {r['model']}",
        "",
        f"Run {r['run_at']} · {r['n']} synthetic tickets · dataset `{r['dataset']}`",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Category accuracy | {pct(r['category_accuracy'])} |",
        f"| Action accuracy | {pct(r['action_accuracy'])} |",
        f"| Severity accuracy (exact / within one level) | {pct(r['severity_accuracy'])} / {pct(r['severity_within_one'])} |",
        f"| Approval required (share of tickets) | {pct(r['approval_required_rate'])} |",
        f"| Approval-gate violations (risky write-back without approval) | {r['approval_violations']} |",
        f"| Model calls / failed or unusable | {r['model_calls']} / {r['model_errors']} |",
        f"| Latency p50 / p95 | {r['latency_ms_p50']:.0f} ms / {r['latency_ms_p95']:.0f} ms |",
        f"| Tokens per 1,000 tickets | {r['per_1000_tickets']['tokens']:,.0f} |",
        f"| Cost per 1,000 tickets | ${r['per_1000_tickets']['usd']:.4f} (prices from config.yaml) |",
        "",
        "## Per category",
        "",
        "| Category | Support | Precision | Recall |",
        "|---|---|---|---|",
    ]
    for c, m in r["per_category"].items():
        lines.append(f"| {c} | {m['support']} | {pct(m['precision'])} | {pct(m['recall'])} |")
    if len(r["per_variant"]) > 1:
        lines += ["", "## By ticket variant", "", "| Variant | Tickets | Category | Action | Severity |", "|---|---|---|---|---|"]
        for v, m in r["per_variant"].items():
            lines.append(f"| {v} | {m['n']} | {pct(m['category_accuracy'])} | {pct(m['action_accuracy'])} | {pct(m['severity_accuracy'])} |")
    lines += ["", "## Confusion (true → predicted counts)", ""]
    for true, preds in r["confusion"].items():
        lines.append(f"- {true}: " + ", ".join(f"{p} {n}" for p, n in sorted(preds.items(), key=lambda x: -x[1])))
    lines += ["", "_Offline baseline numbers show what a keyword rule achieves; the model run shows what the agent adds. Both are measured by this script._"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="data/tickets.jsonl")
    ap.add_argument("--out", default="data")
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    res = run(Path(a.dataset), Path(a.out), a.limit)
    print(f"category {pct(res['category_accuracy'])} · action {pct(res['action_accuracy'])} · severity {pct(res['severity_accuracy'])} · "
          f"violations {res['approval_violations']} · p95 {res['latency_ms_p95']:.0f} ms · report -> {a.out}/report.md")
