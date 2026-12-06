# agent-portfolio

Public builds by Adeeb Ahmed — AI agents inside business systems, with evals, human approval and cost per task.

| Build | What it shows | Status |
|---|---|---|
| [01 · Incident-triage agent](01-incident-triage-agent/) | A LangGraph agent over a synthetic IT-helpdesk ticket stream: classify → enrich from public documentation → propose fix → human-approval interrupt → write back to a local store, with an audit log, two 200-ticket eval sets (standard and hard) and cost per 1,000 tickets | runs end to end (`make demo` offline; measured on Claude Haiku 5.5: 100% category on both sets at about $0.27 per 1,000 tickets; action accuracy 77–80%, see the README for why) |
| [02 · Agent evals](02-agent-evals/) | A small CLI/library: run any agent over a dataset, LLM-as-judge with calibration, regression gates for CI, token accounting | planned |
| [03 · SAP order-to-cash agent](03-sap-order-to-cash-agent/) | An agent working order-to-cash exceptions over a mock OData service, with approvals and an eval set | planned |

All data is synthetic. Nothing here comes from any employer or client.
