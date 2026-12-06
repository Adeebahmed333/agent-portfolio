"""Incident-triage agent: a LangGraph agent over a synthetic, generic IT-helpdesk ticket stream.

Synthetic data only. Classify -> enrich -> propose fix -> human approval (interrupt) -> write back, with an audit log,
an eval harness and token/cost accounting.
"""

__version__ = "0.1.0"
