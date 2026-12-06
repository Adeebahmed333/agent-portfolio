# 03 · SAP order-to-cash agent (weeks 10–16)

Goal: an agent that works order-to-cash exceptions (credit hold, pricing mismatch, missing delivery block reason) over a mock OData service shaped like SAP sales-order APIs, with a human-approval step for anything that changes an order, an eval set of 100 synthetic exceptions, and a cost/latency report. Doubles as take-home practice for FDE loops.

Plan: mock OData service (FastAPI) with `SalesOrder`, `BillingBlock`, `CreditLimit` entities · synthetic exception generator · LangGraph graph: detect → gather context → propose resolution → approval → apply · evals via build 02 · 3-minute demo video.

Done when: `make demo` resolves 10 exceptions end to end with approvals; README carries the eval table and cost per 1,000 exceptions.
