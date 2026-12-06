"""Data model for a generic IT-helpdesk ticket stream. Synthetic only; field names are deliberately vendor-neutral."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Category = Literal["application", "job_failure", "auth", "network", "disk", "database", "other"]
Severity = Literal["P1", "P2", "P3", "P4"]
Action = Literal[
    "rerun_job", "restart_service", "reset_password", "escalate_network", "extend_disk",
    "kill_session", "escalate_dba", "no_action",
]
Risk = Literal["low", "medium", "high"]

# Which actions carry which risk. Low-risk actions may be auto-approved; the rest need a human.
ACTION_RISK: dict[str, Risk] = {
    "no_action": "low",
    "rerun_job": "low",
    "escalate_network": "low",
    "escalate_dba": "low",
    "reset_password": "medium",
    "restart_service": "medium",
    "extend_disk": "high",
    "kill_session": "high",
}

LABEL_FIELDS = {"label_category", "label_severity", "label_action", "variant"}


class Ticket(BaseModel):
    id: str
    title: str
    description: str
    service: str
    opened_at: str
    reporter: str
    # Ground truth (present only in the synthetic dataset; the agent never sees these fields)
    label_category: Optional[Category] = None
    label_severity: Optional[Severity] = None
    label_action: Optional[Action] = None
    # How the ticket was generated: standard | paraphrased | red_herring | paraphrased+red_herring (hidden from the agent)
    variant: Optional[str] = None

    def agent_view(self) -> dict:
        """What the agent is allowed to see: no labels."""
        return self.model_dump(exclude=LABEL_FIELDS)


class Decision(BaseModel):
    id: str
    category: Category
    severity: Severity
    action: Action
    risk: Risk
    rationale: str = ""
    steps: list[str] = Field(default_factory=list)
    confidence: float = Field(0.5, ge=0, le=1)
    knowledge_refs: list[str] = Field(default_factory=list)


class Outcome(BaseModel):
    decision: Decision
    approved: bool
    approver: str
    written_back: bool
    latency_ms: int
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
