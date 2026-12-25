from hashlib import sha256

import rfc8785

from app.schemas.domain import CaseState as S


def canonical(value):
    return rfc8785.dumps(value).decode()


def digest(value):
    return sha256(rfc8785.dumps(value)).hexdigest()


class Conflict(ValueError):
    """An operation conflicts with the current authoritative record."""


APPROVALS = {"APPROVE", "MODIFY_AND_APPROVE"}


def require_approval(case, review):
    if (
        case.state != S.HUMAN_REVIEW
        or case.status != "APPROVED"
        or not review
        or review.decision not in APPROVALS
    ):
        raise Conflict("human approval required")
    if (
        review.draft_hash != case.draft_hash
        or review.fencing_token != case.fencing_token
    ):
        raise Conflict("stale approval")


TRANSITIONS = {
    S.INTAKE_INITIATOR: {S.INTAKE_COUNTERPARTY, S.CANCELLED},
    S.INTAKE_COUNTERPARTY: {S.EVIDENCE_COLLECTION, S.ADJUDICATION_FROZEN, S.CANCELLED},
    S.EVIDENCE_COLLECTION: {S.ADJUDICATION_FROZEN, S.CANCELLED},
    S.ADJUDICATION_FROZEN: {S.HUMAN_REVIEW, S.ESCALATED_MANUAL},
    S.HUMAN_REVIEW: {S.EVIDENCE_COLLECTION, S.EXECUTED, S.ESCALATED_MANUAL, S.REJECTED},
    S.EXECUTED: {S.CLOSED},
    S.CLOSED: set(),
    S.REJECTED: set(),
    S.CANCELLED: set(),
    S.ESCALATED_MANUAL: set(),
}


def mutate(case, target=None, *, expected=None):
    if expected is not None and case.fencing_token != expected:
        raise Conflict("stale fencing token")
    if target is not None:
        if target not in TRANSITIONS[case.state]:
            raise Conflict(f"invalid transition {case.state} -> {target}")
        if (
            case.state == S.INTAKE_COUNTERPARTY
            and target == S.ADJUDICATION_FROZEN
            and not case.respondent_timeout
        ):
            raise Conflict("respondent deadline pending")
        case.state = target
    case.fencing_token += 1
