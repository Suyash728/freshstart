"""Pydantic schemas and LangGraph state for FreshStart."""

from __future__ import annotations

import hashlib
from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field


class Email(BaseModel):
    """Normalized email ingested from a mailbox provider."""

    id: str
    message_hash: str
    subject: str
    sender: str
    sender_domain: str
    date: str
    body: str
    headers: dict[str, str] = Field(default_factory=dict)
    folder: str = "INBOX"
    raw_eml: str | None = None
    # Where the email came from. Only "gmail" emails get real Gmail/Calendar side
    # effects; fixture emails are processed identically but actions are simulated.
    source: Literal["fixture", "gmail"] = "fixture"

    @classmethod
    def compute_hash(cls, sender: str, subject: str, date: str, body: str) -> str:
        """Deterministic sha256 hash across stable email components."""
        data = f"{sender.strip().lower()}|{subject.strip()}|{date.strip()}|{body.strip()}"
        return hashlib.sha256(data.encode("utf-8")).hexdigest()


class Triage(BaseModel):
    """Triage verdict classifying if an email is offer-related or injection."""

    is_offer: bool
    confidence: float = Field(ge=0.0, le=1.0)
    injection_flagged: bool = False
    reason: str


class OfferFacts(BaseModel):
    """Structured facts extracted from an offer email."""

    employer: str
    role: str
    sender_domain: str
    ctc: str | None = None
    joining_date: str | None = None
    deadlines_raw: list[str] = Field(default_factory=list)
    money_mentions: list[str] = Field(default_factory=list)
    asks_pii: list[str] = Field(default_factory=list)


class Evidence(BaseModel):
    """Result of an individual deterministic verification check."""

    id: str
    email_id: str
    check_name: str
    status: Literal["pass", "fail", "suspicious", "unknown"]
    summary: str
    detail: dict[str, Any] = Field(default_factory=dict)
    simulated: bool = False


class Verdict(BaseModel):
    """Final decision synthesizing evidence and deterministic policy."""

    id: str | None = None
    email_id: str | None = None
    verdict: Literal["verified", "suspicious", "scam"]
    reasons: list[str] = Field(default_factory=list)
    cited_evidence_ids: list[str] = Field(default_factory=list)
    policy_hit: str | None = None


class Action(BaseModel):
    """Allowlisted action to be executed."""

    action_type: str
    target: str
    status: str
    detail: dict[str, Any] = Field(default_factory=dict)


class OfferTimeline(BaseModel):
    """Extracted timeline and deadline events for verified offers."""

    offer_id: str
    employer: str
    stage: str = "offer"
    deadlines: list[dict[str, Any]] = Field(default_factory=list)
    last_mail_at: str
    needs_followup: bool = False


class Budget(BaseModel):
    """Per-run caps to prevent loops and runaway costs."""

    llm_calls: int = 0
    actions: int = 0
    max_llm_calls: int = 30
    max_actions: int = 20

    def can_call_llm(self) -> bool:
        return self.llm_calls < self.max_llm_calls

    def can_act(self) -> bool:
        return self.actions < self.max_actions

    def can_execute_action(self) -> bool:
        return self.can_act()

    def record_llm(self) -> None:
        self.llm_calls += 1

    def record_action(self) -> None:
        self.actions += 1


class GraphState(TypedDict, total=False):
    """LangGraph execution state passed between workflow nodes."""

    run_id: str
    email: Email
    triage: Triage | None
    facts: OfferFacts | None
    evidence: list[Evidence]
    verdict: Verdict | None
    actions: list[Action]
    timeline: OfferTimeline | None
    stop_requested: bool
    budget: Budget
    policy_hit: str | None
    error: str | None
