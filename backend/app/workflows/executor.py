from datetime import UTC

from pydantic import ValidationError
from sqlalchemy import select

from app.db.models import (
    ActionRecord,
    AdjudicationArtifact,
    FrozenDossier,
    HumanReview,
    IdempotencyRecord,
)
from app.harness.verifier import VerifiableRewardValidator
from app.infra.mq import enqueue
from app.schemas.agents import AdjudicationDraft
from app.schemas.domain import CaseState as S
from app.schemas.domain import FrozenDossierPayload, OrderSnapshot, utcnow

from .state_machine import Conflict, digest, mutate, require_approval
from .stream_ledger import emit


def latest_review(db, cid):
    return db.scalar(
        select(HumanReview)
        .filter_by(case_id=cid)
        .order_by(HumanReview.id.desc())
        .limit(1)
    )


def previous(db, case, operation, key, request):
    if not key or not key.strip() or len(key) > 160:
        raise ValueError("invalid Idempotency-Key")
    row = db.scalar(
        select(IdempotencyRecord).filter_by(
            case_id=case.id, operation=operation, key=key
        )
    )
    if row is None:
        return None
    if row.request_hash != digest(request):
        raise Conflict("idempotency key reused for another request")
    return row.response


def remember(db, case, operation, key, request, response):
    db.add(
        IdempotencyRecord(
            case_id=case.id,
            operation=operation,
            key=key,
            request_hash=digest(request),
            response=response,
        )
    )
    return response


def bound_draft(db, case, draft_hash):
    dossier = db.scalar(
        select(FrozenDossier).filter_by(case_id=case.id, thread_id=case.thread_id)
    )
    if not dossier or digest(dossier.payload) != dossier.content_hash:
        raise Conflict("dossier integrity failure")
    parent = dossier.content_hash
    last = None
    for row in db.scalars(
        select(AdjudicationArtifact)
        .filter_by(case_id=case.id, thread_id=case.thread_id)
        .order_by(AdjudicationArtifact.id)
    ):
        if row.parent_hash != parent or row.content_hash != digest(
            {"parent_hash": parent, "kind": row.kind, "payload": row.payload}
        ):
            raise Conflict("broken artifact chain")
        parent = row.content_hash
        last = row
    if (
        not last
        or last.kind not in ("DraftV1", "DraftV2", "HumanRevision")
        or parent != case.draft_hash
        or parent != draft_hash
    ):
        raise Conflict("draft hash mismatch")
    frozen = FrozenDossierPayload.model_validate(dossier.payload)
    # Normalize snapshots sealed before optional fields existed through schema defaults.
    try:
        snapshot = OrderSnapshot.model_validate(case.snapshot).model_dump(mode="json")
    except ValidationError as exc:
        raise Conflict("invalid draft or stale snapshot") from exc
    if (
        frozen.order.model_dump(mode="json") != snapshot
        or not VerifiableRewardValidator().validate(last.payload, frozen).passed
    ):
        raise Conflict("invalid draft or stale snapshot")
    return AdjudicationDraft.model_validate(last.payload), frozen


class ReceiptAdapter:
    """Local settlement simulator. Remote adapters must deduplicate by operation_id."""

    def submit(self, operation_id, kind, amount):
        return {
            "provider": "local-simulator",
            "external_id": operation_id,
            "operation": kind,
            "amount": amount,
        }


class DeterministicToolExecutor:
    def __init__(self, adapter=None):
        self.adapter = adapter or ReceiptAdapter()

    def execute(self, db, case, key, request):
        if cached := previous(db, case, "execute", key, request):
            return cached
        review = latest_review(db, case.id)
        require_approval(case, review)
        if (
            review.draft_hash != request["draft_hash"]
            or review.id != request["review_id"]
        ):
            raise Conflict("approval binding mismatch")
        if review.expires_at.replace(tzinfo=UTC) <= utcnow():
            raise Conflict("approval expired")
        if request["fencing_token"] != case.fencing_token:
            raise Conflict("stale fencing token")
        draft, frozen = bound_draft(db, case, review.draft_hash)
        amount = draft.recommended_refund_amount
        if not 0 <= amount <= frozen.order.refund_ceiling:
            raise Conflict("refund limit")
        # One settlement per case. Reject before contacting the adapter even
        # if a stale case status disagrees with its action ledger.
        settlement = select(ActionRecord.id).filter_by(case_id=case.id, kind="SETTLE")
        if db.scalar(settlement) is not None:
            raise Conflict("case already settled")
        mutate(case, S.EXECUTED)
        case.status = "EXECUTED"
        db.flush()
        result = self._record(db, case, "SETTLE", amount, review.id)
        return remember(db, case, "execute", key, request, result)

    def compensate(self, db, case, key, request):
        if cached := previous(db, case, "compensate", key, request):
            return cached
        original = db.scalar(
            select(ActionRecord).filter_by(case_id=case.id, kind="SETTLE")
        )
        if (
            not original
            or original.id != request["action_id"]
            or case.state != S.EXECUTED
        ):
            raise Conflict("no reversible action")
        mutate(case, S.CLOSED, expected=request["fencing_token"])
        case.status = "COMPENSATED"
        db.flush()
        result = self._record(db, case, "REVERSE", original.amount, original.review_id)
        return remember(db, case, "compensate", key, request, result)

    def _record(self, db, case, kind, amount, review_id):
        operation_id = digest([case.id, review_id, kind, case.draft_hash])
        receipt = self.adapter.submit(operation_id, kind, amount)
        action = ActionRecord(
            case_id=case.id,
            kind=kind,
            review_id=review_id,
            draft_hash=case.draft_hash,
            amount=amount,
            receipt=receipt,
        )
        db.add(action)
        db.flush()
        result = {
            "action_id": action.id,
            "receipt": receipt,
            "draft_hash": case.draft_hash,
            "fencing_token": case.fencing_token,
        }
        emit(db, case, "FINAL_COMMITTED", result)
        emit(db, case, "RUN_FINISHED", {"status": case.status})
        routing = (
            "case.settlement.executed"
            if kind == "SETTLE"
            else "case.settlement.compensated"
        )
        enqueue(db, case, routing, action_id=action.id)
        return result
