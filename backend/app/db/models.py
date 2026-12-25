from datetime import datetime
from typing import ClassVar
from uuid import uuid4

from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.schemas.domain import CaseState, utcnow

from .base import Base


class Case(Base):
    __tablename__ = "cases"
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: uuid4().hex)
    state: Mapped[str] = mapped_column(default=CaseState.INTAKE_INITIATOR)
    fencing_token: Mapped[int] = mapped_column(default=1)
    __mapper_args__: ClassVar = {
        "version_id_col": fencing_token,
        "version_id_generator": False,
    }
    snapshot: Mapped[dict] = mapped_column(JSON)
    initiator: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    respondent_timeout: Mapped[bool] = mapped_column(default=False)
    thread_id: Mapped[str | None]
    draft_hash: Mapped[str | None]
    status: Mapped[str] = mapped_column(default="PENDING")
    party_keys: Mapped[dict] = mapped_column(JSON)
    assessment: Mapped[dict] = mapped_column(JSON, default=dict)


class Entry:
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class PartyMessage(Entry, Base):
    __tablename__ = "messages"
    audience_scope: Mapped[str]
    sender: Mapped[str]
    text: Mapped[str]


class EvidenceArtifact(Entry, Base):
    __tablename__ = "evidence"
    audience_scope: Mapped[str]
    raw_path: Mapped[str]
    redacted_path: Mapped[str]
    parsed: Mapped[dict] = mapped_column(JSON)
    item: Mapped[dict] = mapped_column(JSON)


class FrozenDossier(Entry, Base):
    __tablename__ = "dossiers"
    thread_id: Mapped[str] = mapped_column(unique=True)
    content_hash: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)


class AdjudicationArtifact(Entry, Base):
    __tablename__ = "adjudications"
    thread_id: Mapped[str]
    kind: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)
    parent_hash: Mapped[str]
    content_hash: Mapped[str]


class HumanReview(Entry, Base):
    __tablename__ = "reviews"
    decision: Mapped[str]
    draft_hash: Mapped[str]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fencing_token: Mapped[int]
    comment: Mapped[str]


class ActionRecord(Entry, Base):
    __tablename__ = "actions"
    __table_args__ = (UniqueConstraint("case_id", "kind"),)
    kind: Mapped[str]
    receipt: Mapped[dict] = mapped_column(JSON)
    review_id: Mapped[int] = mapped_column(ForeignKey("reviews.id"))
    draft_hash: Mapped[str]
    amount: Mapped[float]


class StreamEvent(Entry, Base):
    __tablename__ = "events"
    audience_scope: Mapped[str]
    type: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)


class TraceSpan(Entry, Base):
    __tablename__ = "traces"
    name: Mapped[str]
    attributes: Mapped[dict] = mapped_column(JSON)


class IdempotencyRecord(Entry, Base):
    __tablename__ = "requests"
    __table_args__ = (UniqueConstraint("case_id", "operation", "key"),)
    operation: Mapped[str]
    key: Mapped[str]
    request_hash: Mapped[str]
    response: Mapped[dict] = mapped_column(JSON)


class BanditObservation(Entry, Base):
    __tablename__ = "observations"
    features: Mapped[list] = mapped_column(JSON)
    action: Mapped[str]
    quality: Mapped[float]
    cost: Mapped[float]
    propensity: Mapped[float]


class OutboxEvent(Entry, Base):
    __tablename__ = "outbox_events"
    __table_args__ = (CheckConstraint("status IN ('PENDING', 'PUBLISHED', 'FAILED')"),)
    routing_key: Mapped[str]
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(default="PENDING", index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
