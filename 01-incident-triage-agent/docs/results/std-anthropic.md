# Eval report — anthropic / claude-haiku-5-5

Run 2026-12-06T10:17:41+00:00 · 200 synthetic tickets · dataset `data\tickets_std.jsonl`

| Metric | Value |
|---|---|
| Category accuracy | 100.0% |
| Action accuracy | 77.5% |
| Severity accuracy (exact / within one level) | 76.0% / 97.0% |
| Approval required (share of tickets) | 39.0% |
| Approval-gate violations (risky write-back without approval) | 0 |
| Model calls / failed or unusable | 400 / 0 |
| Latency p50 / p95 | 2760 ms / 3784 ms |
| Tokens per 1,000 tickets | 1,538,870 |
| Cost per 1,000 tickets | $0.2688 (prices from config.yaml) |

## Per category

| Category | Support | Precision | Recall |
|---|---|---|---|
| application | 40 | 100.0% | 100.0% |
| auth | 34 | 100.0% | 100.0% |
| database | 22 | 100.0% | 100.0% |
| disk | 27 | 100.0% | 100.0% |
| job_failure | 36 | 100.0% | 100.0% |
| network | 24 | 100.0% | 100.0% |
| other | 17 | 100.0% | 100.0% |

## Confusion (true → predicted counts)

- network: network 24
- job_failure: job_failure 36
- application: application 40
- other: other 17
- database: database 22
- disk: disk 27
- auth: auth 34

_Offline baseline numbers show what a keyword rule achieves; the model run shows what the agent adds. Both are measured by this script._
