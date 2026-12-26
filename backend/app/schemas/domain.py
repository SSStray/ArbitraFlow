from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field


def utcnow():
    return datetime.now(UTC)


def cents(value: float):
    if Decimal(str(value)).as_tuple().exponent < -2:
        raise ValueError("amount must be in whole cents")
    return value


Money = Annotated[float, Field(ge=0, le=1e9, strict=True), AfterValidator(cents)]


class StrictModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", allow_inf_nan=False, str_strip_whitespace=True
    )


class CaseState(StrEnum):
    INTAKE_INITIATOR = "INTAKE_INITIATOR"
    INTAKE_COUNTERPARTY = "INTAKE_COUNTERPARTY"
    EVIDENCE_COLLECTION = "EVIDENCE_COLLECTION"
    ADJUDICATION_FROZEN = "ADJUDICATION_FROZEN"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    EXECUTED = "EXECUTED"
    CLOSED = "CLOSED"
    REJECTED = "REJECTED"
    ESCALATED_MANUAL = "ESCALATED_MANUAL"
    CANCELLED = "CANCELLED"


class AudienceScope(StrEnum):
    BUYER_PRIVATE = "BUYER_PRIVATE"
    MERCHANT_PRIVATE = "MERCHANT_PRIVATE"
    SHARED_FROZEN = "SHARED_FROZEN"
    ADMIN_AUDIT = "ADMIN_AUDIT"


class PartyRole(StrEnum):
    BUYER = "BUYER"
    MERCHANT = "MERCHANT"

    @property
    def scope(self):
        return AudienceScope(self.value + "_PRIVATE")


class ReviewDecision(StrEnum):
    APPROVE = "APPROVE"
    MODIFY_AND_APPROVE = "MODIFY_AND_APPROVE"
    REQUEST_MORE_EVIDENCE = "REQUEST_MORE_EVIDENCE"
    REJECT = "REJECT"
    ESCALATE_MANUAL = "ESCALATE_MANUAL"


class NegotiationEntry(StrictModel):
    actor: Literal["BUYER", "MERCHANT", "PLATFORM"]
    action: str = Field(min_length=1, max_length=60)
    amount: Money | None = None
    summary: str = Field(min_length=1, max_length=400)
    at: AwareDatetime


class OrderSnapshot(StrictModel):
    title: str = Field(min_length=1, max_length=120)
    category: str = Field(default="general", max_length=40)
    issue: str = Field(min_length=1, max_length=400)
    order_amount: Money
    requested_amount: Money
    refunded_amount: Money = 0
    claim_type: Literal[
        "partial_refund", "return_refund", "full_refund", "resend", "other"
    ] = "partial_refund"
    merchant_offer_amount: Money | None = None
    merchant_stance: str = Field(default="", max_length=400)
    negotiation_history: list[NegotiationEntry] = Field(
        default_factory=list, max_length=20
    )
    tracking: str = Field(default="", max_length=50)
    expected_weight_g: int | None = Field(None, gt=0)
    shipped_weight_g: int | None = Field(None, ge=0)
    pickup_at: AwareDatetime | None = None
    delivered_at: AwareDatetime | None = None
    claimed_at: AwareDatetime | None = None

    @property
    def refund_ceiling(self) -> float:
        limit = min(self.requested_amount, self.order_amount)
        remaining = Decimal(str(limit)) - Decimal(str(self.refunded_amount))
        return float(max(0, remaining))


class EvidenceItem(StrictModel):
    id: str
    audience_scope: AudienceScope
    kind: Literal["image", "pdf", "statement"]
    metadata_flags: list[str] = Field(default_factory=list)
    observed_amount: Money | None = None
    observed_tracking: str | None = None
    assertion: Literal[
        "damage", "shortage", "nonreceipt", "intact", "delivered", "other"
    ] = "other"


class FactMatrix(StrictModel):
    facts: list[str]
    conflicts: list[str]
    gaps: list[str]
    rows: list[dict[str, str | list[str]]]


CaseFactMatrix = FactMatrix


class FrozenDossierPayload(StrictModel):
    order: OrderSnapshot
    as_of: date
    respondent_timeout: bool
    authorized_evidence_ids: list[str]
    active_policy_ids: list[str]
    clauses: dict[str, str]
    matrix: FactMatrix
    branches: dict
    party_statements: dict[str, str] = Field(default_factory=dict)
