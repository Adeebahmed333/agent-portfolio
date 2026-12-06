# Eval report — offline / offline-baseline

Run 2026-12-06T09:25:48+00:00 · 200 synthetic tickets · dataset `data\tickets_hard.jsonl`

| Metric | Value |
|---|---|
| Category accuracy | 59.5% |
| Action accuracy | 59.5% |
| Severity accuracy (exact / within one level) | 85.0% / 94.5% |
| Approval required (share of tickets) | 51.0% |
| Approval-gate violations (risky write-back without approval) | 0 |
| Model calls / failed or unusable | 400 / 0 |
| Latency p50 / p95 | 13 ms / 19 ms |
| Tokens per 1,000 tickets | 0 |
| Cost per 1,000 tickets | $0.0000 (prices from config.yaml) |

## Per category

| Category | Support | Precision | Recall |
|---|---|---|---|
| application | 40 | 100.0% | 52.5% |
| auth | 34 | 83.9% | 76.5% |
| database | 22 | 50.0% | 50.0% |
| disk | 27 | 64.3% | 66.7% |
| job_failure | 36 | 83.3% | 55.6% |
| network | 24 | 50.0% | 29.2% |
| other | 17 | 26.7% | 94.1% |

## By ticket variant

| Variant | Tickets | Category | Action | Severity |
|---|---|---|---|---|
| paraphrased | 43 | 7.0% | 7.0% | 76.7% |
| paraphrased+red_herring | 17 | 0.0% | 0.0% | 94.1% |
| red_herring | 33 | 36.4% | 36.4% | 87.9% |
| standard | 107 | 97.2% | 97.2% | 86.0% |

## Confusion (true → predicted counts)

- network: network 7, database 7, disk 4, other 4, auth 2
- job_failure: job_failure 20, other 10, network 2, disk 2, database 1, auth 1
- application: application 21, other 11, job_failure 2, auth 2, network 2, disk 1, database 1
- other: other 16, disk 1
- database: database 11, other 8, disk 2, network 1
- disk: disk 18, other 4, network 2, database 2, job_failure 1
- auth: auth 26, other 7, job_failure 1

_Offline baseline numbers show what a keyword rule achieves; the model run shows what the agent adds. Both are measured by this script._
