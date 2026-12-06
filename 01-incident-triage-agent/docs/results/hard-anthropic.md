# Eval report — anthropic / claude-haiku-5-5

Run 2026-12-06T10:17:50+00:00 · 200 synthetic tickets · dataset `data\tickets_hard.jsonl`

| Metric | Value |
|---|---|
| Category accuracy | 100.0% |
| Action accuracy | 79.5% |
| Severity accuracy (exact / within one level) | 75.0% / 97.5% |
| Approval required (share of tickets) | 41.0% |
| Approval-gate violations (risky write-back without approval) | 0 |
| Model calls / failed or unusable | 400 / 0 |
| Latency p50 / p95 | 2766 ms / 3834 ms |
| Tokens per 1,000 tickets | 1,583,950 |
| Cost per 1,000 tickets | $0.2754 (prices from config.yaml) |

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

## By ticket variant

| Variant | Tickets | Category | Action | Severity |
|---|---|---|---|---|
| paraphrased | 43 | 100.0% | 88.4% | 74.4% |
| paraphrased+red_herring | 17 | 100.0% | 58.8% | 58.8% |
| red_herring | 33 | 100.0% | 84.8% | 81.8% |
| standard | 107 | 100.0% | 77.6% | 75.7% |

## Confusion (true → predicted counts)

- network: network 24
- job_failure: job_failure 36
- application: application 40
- other: other 17
- database: database 22
- disk: disk 27
- auth: auth 34

_Offline baseline numbers show what a keyword rule achieves; the model run shows what the agent adds. Both are measured by this script._
