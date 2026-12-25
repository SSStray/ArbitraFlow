from typing import Literal

from pydantic import Field

from .domain import Money, StrictModel


class IntakeTurnOutput(StrictModel):
    reply: str = Field(min_length=1, max_length=1200)


class EvidenceVerifierOutput(StrictModel):
    facts: list[str] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)


class PolicyMatchOutput(StrictModel):
    clauses: dict[str, str]


class AdjudicationDraft(StrictModel):
    rationale: str = Field(min_length=1, max_length=2500)
    evidence_refs: list[str]
    policy_clause_refs: list[str] = Field(min_length=1)
    recommended_refund_amount: Money
    confidence: float = Field(ge=0, le=1, strict=True)
    recommendation: Literal["REFUND", "DENY", "INVESTIGATE"]


class CriticReport(StrictModel):
    analysis: str = Field(min_length=1, max_length=1600)
    blocking_objections: list[str]
    suggestions: list[str]


class VerifiableRewardResult(StrictModel):
    passed: bool
    reward_score: float
    violations: list[str]
    feedback_text: str
