# 02 · agent-evals (weeks 4–9)

Goal: a pip-installable library + CLI that runs any agent callable over a JSONL dataset and produces a report with per-field accuracy, an LLM-as-judge score calibrated against human labels, p50/p95 latency, cost per 1,000 tasks, and a regression gate for CI (`agent-evals gate --baseline report.json --max-drop 0.02`).

Plan: extract `01-incident-triage-agent/triage/evals` into a package · add a judge with a calibration set (≥30 human-labelled items, report agreement) · CI gate command · publish to PyPI · 600-word write-up (post topic 2/3).

Done when: used by build 01 via `pip install agent-evals`; README shows a calibration table (judge vs human agreement) and a CI screenshot.
