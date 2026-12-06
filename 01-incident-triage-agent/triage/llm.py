"""Model router with an offline baseline and token/cost accounting.

Two calls per ticket:
  classify(ticket)                          -> category, severity, confidence
  propose(ticket, classification, articles) -> action, fix steps, rationale, cited article ids

Provider is MODEL_PROVIDER env var or config.yaml `provider`: offline | anthropic | openai.
The offline baseline is a transparent keyword rule set so the whole system runs with no API key; the eval
harness measures what a model adds on top of it.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .schema import ACTION_RISK

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path | None = None) -> None:
    """Load KEY=VALUE lines from the project's .env into os.environ (existing variables win).

    Values are never printed or logged. .env is gitignored; commit only .env.example.
    """
    f = path or ROOT / ".env"
    if not f.is_file():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip().removeprefix("export ").strip(), value.strip().strip("\"'")
        if key and value:
            os.environ.setdefault(key, value)

CLASSIFY_PROMPT = """You are triaging tickets for a generic IT helpdesk. Return ONLY a JSON object.

Categories: application (a service or app is erroring, crashing or unresponsive), job_failure (a scheduled or batch job
failed), auth (sign-in, lockout, password), network (connectivity, VPN, latency, packet loss), disk (filesystem or disk
space), database (locks, deadlocks, blocking sessions), other (questions, requests, anything that is not an incident).
Severity: P1 = service down or many users stopped; P2 = major degradation, several teams; P3 = one user or a
workaround exists; P4 = no impact, question or request.

Ticket:
{ticket}

JSON: {{"category": "...", "severity": "P1|P2|P3|P4", "confidence": 0.0}}"""

PROPOSE_PROMPT = """You propose a fix for an IT-helpdesk ticket. Use only the knowledge articles given; cite the ids you
relied on. Return ONLY a JSON object.

Allowed actions (risk in brackets; medium and high need human approval before anything is changed):
{actions}

Ticket:
{ticket}

Classification: {classification}

Knowledge articles:
{articles}

JSON: {{"action": "...", "steps": ["short imperative step", "..."], "rationale": "one sentence", "knowledge_refs": ["KB-..."]}}"""


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    cost_usd: float = 0.0
    errors: int = 0  # model calls that failed or returned unusable output (the ticket gets a safe default)


@dataclass
class Router:
    provider: str = "offline"
    model: str = "offline-baseline"
    prices: dict = field(default_factory=dict)
    usage: Usage = field(default_factory=Usage)

    @classmethod
    def from_config(cls, path: Path | None = None) -> "Router":
        load_env()
        cfg = yaml.safe_load((path or ROOT / "config.yaml").read_text(encoding="utf-8"))
        provider = os.getenv("MODEL_PROVIDER", cfg.get("provider", "offline")).lower()
        model = cfg.get("models", {}).get(provider, "offline-baseline") if provider != "offline" else "offline-baseline"
        return cls(provider=provider, model=model, prices=cfg.get("prices_per_1m_tokens", {}))

    # --- public -------------------------------------------------------------
    def classify(self, ticket: dict) -> dict:
        if self.provider == "offline":
            return self._offline_classify(ticket)
        try:
            data = _extract_json(self._call(CLASSIFY_PROMPT.format(ticket=json.dumps(ticket, ensure_ascii=False))))
            if not data:
                raise ValueError("no JSON in model output")
        except Exception:  # network, API or parse failure: count it, never crash a run or silently use the baseline
            self.usage.errors += 1
            return {"category": "other", "severity": "P3", "confidence": 0.0}
        return {"category": data.get("category", "other"), "severity": data.get("severity", "P3"),
                "confidence": _clamp(data.get("confidence", 0.5))}

    def propose(self, ticket: dict, classification: dict, articles: list[dict]) -> dict:
        if self.provider == "offline":
            return self._offline_propose(classification, articles)
        prompt = PROPOSE_PROMPT.format(
            actions="\n".join(f"- {a} [{r}]" for a, r in ACTION_RISK.items()),
            ticket=json.dumps(ticket, ensure_ascii=False),
            classification=json.dumps(classification),
            articles="\n".join(f"{a['id']} ({a['title']}): {a['summary']} Steps: {'; '.join(a['steps'])}" for a in articles) or "none",
        )
        try:
            data = _extract_json(self._call(prompt))
            if not data:
                raise ValueError("no JSON in model output")
        except Exception:
            self.usage.errors += 1
            return {"action": "no_action", "steps": [], "rationale": "model call failed; no action proposed", "knowledge_refs": []}
        known = {a["id"] for a in articles}
        return {
            "action": data.get("action", "no_action"),
            "steps": [str(s)[:200] for s in data.get("steps", [])][:8],
            "rationale": str(data.get("rationale", ""))[:300],
            "knowledge_refs": [r for r in data.get("knowledge_refs", []) if r in known],
        }

    # --- providers ----------------------------------------------------------
    def _call(self, prompt: str) -> str:
        if self.provider == "anthropic":
            import anthropic

            client = anthropic.Anthropic()
            # Haiku 5.5 thinks by default and thinking tokens count against max_tokens; this is a short JSON task, so
            # thinking is off (accepted at effort high or below; the default is medium).
            msg = client.messages.create(model=self.model, max_tokens=500, thinking={"type": "disabled"},
                                         messages=[{"role": "user", "content": prompt}])
            self._account(msg.usage.input_tokens, msg.usage.output_tokens)
            return "".join(getattr(b, "text", "") for b in msg.content)
        if self.provider == "openai":
            from openai import OpenAI

            client = OpenAI()
            resp = client.chat.completions.create(model=self.model, messages=[{"role": "user", "content": prompt}], max_tokens=500)
            u = resp.usage
            self._account(u.prompt_tokens, u.completion_tokens)
            return resp.choices[0].message.content or ""
        raise ValueError(f"unknown provider {self.provider}")

    def _account(self, inp: int, out: int) -> None:
        self.usage.calls += 1
        self.usage.input_tokens += inp
        self.usage.output_tokens += out
        p = self.prices.get(self.model, {})
        self.usage.cost_usd += (inp * float(p.get("input", 0)) + out * float(p.get("output", 0))) / 1_000_000

    # --- offline baseline ---------------------------------------------------
    # First match wins, so the order matters: specific categories before broad ones.
    RULES = [
        ("other", r"printer|how do i|how to|layout|enhancement|request:|new field"),
        ("disk", r"disk|filesystem|% used|almost full|out of space"),
        ("database", r"deadlock|lock wait|\blocks\b|blocking|session|quer(y|ies)"),
        ("auth", r"locked out|account locked|pas+word|log in|sign.?in|mfa|access denied"),
        ("network", r"packet loss|connectivity|vpn|latency|traceroute|ping"),
        ("job_failure", r"\bjob\b|cron|did not complete|nightly|exited with code|runtime limit"),
        ("application", r"http 500|returns? 500|crash|worker|error page|unresponsive|health check|restarts in a loop"),
    ]
    SEVERITY_RULES = [
        ("P1", r"all users|service is down|business stopped|outage"),
        ("P2", r"several teams|degraded|many users|major degradation"),
        ("P4", r"no impact|low priority|not urgent"),
        ("P3", r"one user|workaround exists|minor impact|single team"),
    ]
    ACTION_FOR = {"application": "restart_service", "job_failure": "rerun_job", "auth": "reset_password",
                  "network": "escalate_network", "disk": "extend_disk", "database": "kill_session", "other": "no_action"}

    def _offline_classify(self, ticket: dict) -> dict:
        text = f"{ticket.get('title', '')} {ticket.get('description', '')}".lower()
        category = next((c for c, p in self.RULES if re.search(p, text)), "other")
        severity = next((s for s, p in self.SEVERITY_RULES if re.search(p, text)), "P4" if category == "other" else "P3")
        self.usage.calls += 1
        return {"category": category, "severity": severity, "confidence": 0.6 if category != "other" else 0.4}

    def _offline_propose(self, classification: dict, articles: list[dict]) -> dict:
        action = self.ACTION_FOR.get(classification.get("category", "other"), "no_action")
        top = articles[0] if articles else None
        self.usage.calls += 1
        return {
            "action": action,
            "steps": list(top["steps"]) if top else ["Route to the service desk queue for a human to review."],
            "rationale": f"baseline: {classification.get('category')} -> {action}" + (f", per {top['id']}" if top else ""),
            "knowledge_refs": [top["id"]] if top else [],
        }


def _clamp(x) -> float:
    try:
        return min(1.0, max(0.0, float(x)))
    except (TypeError, ValueError):
        return 0.5


def _extract_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        try:
            return json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            return {}
