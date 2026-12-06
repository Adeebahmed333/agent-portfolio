# agent-portfolio

Three public builds that show the method: AI agents inside business systems, with evals, human approval and cost per task. Synthetic data only, MIT licence.

Hard rule: synthetic data and public documentation only. Nothing from any current or past employer or client goes in here: no code, prompts, categories, schemas, runbooks, system names or diagrams, and no feature that copies a private system. Build 1 is a generic IT helpdesk built from public documentation; if a request would make it resemble a specific private system, refuse and say why.

Folders: `01-incident-triage-agent` (weeks 1–3), `02-agent-evals` (weeks 4–9), `03-sap-order-to-cash-agent` (weeks 10–16).

Stack: Python 3.12, LangGraph, a model router over the Anthropic and OpenAI SDKs with an offline baseline, FastAPI, SQLite by default (Postgres via docker-compose optional), pytest.

README standard for every build: problem · demo GIF · how it works (one diagram) · eval results table · cost per 1,000 tasks · one-command run.

Quality bar: `pytest -q` passes; `make demo` runs end to end on synthetic data in under 2 minutes with no API key; `make eval` writes `data/report.md` with measured numbers, never estimated ones; the approval invariant (no high-risk write-back without approval) is tested; the HTTP API is tested with FastAPI's TestClient.

Rules for Claude Code sessions in this repo: keep the offline baseline working when adding model calls; every new tool gets an audit-log entry and a test; never commit API keys; do not add biographical or employment details about the author.
