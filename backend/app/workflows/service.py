import logging
import secrets
from contextlib import contextmanager
from datetime import UTC, timedelta
from hashlib import sha256
from time import perf_counter, time_ns
from uuid import uuid4

from langgraph.types import Command
from sqlalchemy import select

from app.db.base import database
from app.db.models import (
    ActionRecord,
    AdjudicationArtifact,
    BanditObservation,
    Case,
    EvidenceArtifact,
    FrozenDossier,
    HumanReview,
    PartyMessage,
    TraceSpan,
)
from app.harness import tracing
from app.harness.model_gateway import ModelGateway
from app.harness.profile import INTAKE_STATES, ScopeViolationError, intake_profile
from app.harness.verifier import VerifiableRewardValidator, unsafe_text
from app.infra.mq import RabbitMQOutboxRelay, enqueue
from app.infra.redis_bus import RedisCoordinationBus
from app.mcp.tools import ReadOnlyTools
from app.rag.service import PolicyRAGService
from app.rl.critic_bandit import CaseFeatures, LinUCBCriticRouter
from app.schemas.domain import AudienceScope as A
from app.schemas.domain import CaseState as S
from app.schemas.domain import EvidenceItem, NegotiationEntry, OrderSnapshot, PartyRole, utcnow
from app.schemas.domain import ReviewDecision as D
from app.storage.demo_media import buyer_unboxing_png, merchant_wms_slip_png
from app.storage.evidence_parser import EvidenceParser, observations
from app.storage.object_store import LocalBucketStore, S3MinioStore

from .checkpointer import checkpoint_saver, thread
from .executor import (
    DeterministicToolExecutor,
    bound_draft,
    latest_review,
    previous,
    remember,
)
from .graphs import adjudication_graph, append_version, intake_graph, verification_graph
from .state_machine import (
    APPROVALS,
    Conflict,
    canonical,
    digest,
    mutate,
    require_approval,
)
from .stream_ledger import emit


def rows(db, model, cid):
    return list(db.scalars(select(model).filter_by(case_id=cid).order_by(model.id)))


def fields(obj, *names):
    return {name: getattr(obj, name) for name in names}


def summary(c):
    return fields(
        c,
        "id",
        "state",
        "fencing_token",
        "initiator",
        "snapshot",
        "status",
        "created_at",
        "respondent_timeout",
        "deadline",
        "draft_hash",
    )


def require_case(db, cid, lock=False):
    case = db.get(Case, cid, with_for_update=lock)
    if case is None:
        raise LookupError("case not found")
    return case


def token_hash(token):
    return sha256(token.encode()).hexdigest()


class DisputeOrchestrationService:
    def __init__(self, settings, gateway=None):
        self.settings = settings
        self.engine, self.sessions = database(settings)
        self.store = (
            LocalBucketStore(settings.data_dir / "objects")
            if settings.store == "local"
            else S3MinioStore(
                settings.s3_endpoint,
                settings.s3_access_key,
                settings.s3_secret_key,
                settings.s3_region,
            )
        )
        self.gateway = gateway or ModelGateway(settings)
        self.parser = EvidenceParser(
            vlm=self.gateway.describe_image
            if settings.vlm_enabled and not settings.is_offline
            else None
        )
        self.rag = PolicyRAGService(settings, self.engine)
        self.tools = ReadOnlyTools(self.rag)
        self.executor = DeterministicToolExecutor()
        self.bus = RedisCoordinationBus(settings)
        self.relay = RabbitMQOutboxRelay(settings, self.sessions)
        self._checkpoint = checkpoint_saver(settings)
        self.saver = self._checkpoint.__enter__()
        self.intake = intake_graph(self.gateway)
        self.verification = verification_graph(self.rag)
        with self.sessions() as db:
            history = [
                fields(r, "action", "quality", "cost", "features")
                for r in db.scalars(select(BanditObservation))
            ]
        self.router = LinUCBCriticRouter().fit(history, settings.lambda_cost)
        self.judgment = adjudication_graph(
            self.gateway, self.router, self.saver, self.private_notes
        )

    def close(self):
        tracing.shutdown_tracing()
        self.bus.close()
        self.rag.close()
        self.gateway.close()
        self._checkpoint.__exit__(None, None, None)
        self.engine.dispose()

    def lock(self, cid):
        return self.bus.case_lock(cid)

    @contextmanager
    def transaction(self):
        with self.sessions.begin() as db:
            yield db
            notifications = db.info.get("notifications", [])
        for row in notifications:
            self.bus.publish_case_event(row.case_id, row.id)

    @contextmanager
    def write(self, cid):
        with self.lock(cid), self.transaction() as db:
            case = require_case(db, cid, True)
            yield db, case
            spans = [s for s in db.new if isinstance(s, TraceSpan)]
        tracing.export(self.settings, spans)

    def private_notes(self, cid, exclude=None):
        with self.sessions() as db:
            values = [
                r.text
                for r in rows(db, PartyMessage, cid)
                if r.sender != "ASSISTANT" and r.audience_scope != exclude
            ]
            values.extend(
                r.parsed.get("text", "")
                for r in rows(db, EvidenceArtifact, cid)
                if r.audience_scope != exclude
            )
            return [v for v in values if len(v) >= 6]

    def authorize(self, cid, scope, bearer):
        with self.sessions() as db:
            case = require_case(db, cid)
            if (
                bearer
                and scope in (A.BUYER_PRIVATE, A.MERCHANT_PRIVATE)
                and secrets.compare_digest(case.party_keys[scope], token_hash(bearer))
            ):
                return
            self.admin(bearer)

    def admin(self, bearer):
        expected = self.settings.admin_token
        if (
            expected
            and expected.get_secret_value()
            and secrets.compare_digest(
                token_hash(expected.get_secret_value()), token_hash(bearer)
            )
        ):
            return
        if expected or bearer:
            raise ScopeViolationError("admin access required")

    def create(self, order, initiator=PartyRole.BUYER):
        tokens = {r.scope: secrets.token_urlsafe(32) for r in PartyRole}
        with self.transaction() as db:
            c = Case(
                snapshot=order.model_dump(mode="json"),
                initiator=initiator,
                party_keys={k: token_hash(v) for k, v in tokens.items()},
            )
            db.add(c)
            db.flush()
            emit(db, c, "RUN_STARTED", {"state": c.state}, A.SHARED_FROZEN)
            return dict(summary(c), party_tokens=tokens)

    def list_cases(self):
        with self.sessions() as db:
            return [
                summary(c)
                for c in db.scalars(select(Case).order_by(Case.created_at.desc()))
            ]

    def detail(self, cid, scope=A.ADMIN_AUDIT):
        with self.sessions() as db:
            c = require_case(db, cid)
            data = summary(c)
            data["messages"] = [
                fields(r, "id", "audience_scope", "sender", "text", "created_at")
                for r in rows(db, PartyMessage, cid)
                if scope in (A.ADMIN_AUDIT, r.audience_scope)
            ]
            data["evidence"] = [
                fields(
                    r,
                    "id",
                    "audience_scope",
                    "raw_path",
                    "redacted_path",
                    "parsed",
                    "item",
                )
                for r in rows(db, EvidenceArtifact, cid)
                if scope in (A.ADMIN_AUDIT, r.audience_scope)
            ]
            if scope != A.ADMIN_AUDIT:
                return data
            frozen = db.scalar(select(FrozenDossier).filter_by(thread_id=c.thread_id))
            data.update(
                dossier=fields(frozen, "content_hash", "payload") if frozen else None,
                assessment=c.assessment,
                chain=[
                    fields(a, "kind", "payload", "parent_hash", "content_hash")
                    for a in rows(db, AdjudicationArtifact, cid)
                    if a.thread_id == c.thread_id
                ],
                reviews=[
                    fields(
                        r,
                        "id",
                        "decision",
                        "comment",
                        "draft_hash",
                        "fencing_token",
                        "expires_at",
                    )
                    for r in rows(db, HumanReview, cid)
                ],
                actions=[
                    fields(a, "id", "kind", "amount", "receipt", "draft_hash")
                    for a in rows(db, ActionRecord, cid)
                ],
            )
            return data

    def turn(self, cid, role, text, key):
        with self.lock(cid):
            return self._turn(cid, role, text, key)

    def _turn(self, cid, role, text, key):
        request = {"actor_role": role, "text": text}
        operation = "turn-" + role
        with self.write(cid) as (db, c):
            if cached := previous(db, c, operation, key, request):
                return cached
            intake_profile(role).check(role.scope, state=c.state)
            if c.state == S.INTAKE_INITIATOR and role != c.initiator:
                raise Conflict("initiator must speak first")
            messages = [
                fields(m, "text", "sender", "audience_scope")
                for m in rows(db, PartyMessage, cid)
                if m.audience_scope == role.scope
            ]
            new = {"text": text, "sender": role, "audience_scope": role.scope}
            out = self.intake.invoke(
                {"order": c.snapshot, "messages": messages + [new], "role": role.value}
            )
            reply = out["reply"]
            if unsafe_text(reply, self.private_notes(cid, role.scope)):
                raise ScopeViolationError("unsafe response")
            starting_token = c.fencing_token
            emit(db, c, "PROVISIONAL_DRAFT", {"reply": reply}, role.scope)

        # Publish the preview first. The second transaction binds the authoritative
        # turn to its original case version and commits it with the idempotency record.
        with self.write(cid) as (db, c):
            if cached := previous(db, c, operation, key, request):
                return cached
            target = None
            if c.state == S.INTAKE_INITIATOR:
                target = S.INTAKE_COUNTERPARTY
                c.deadline = utcnow() + timedelta(hours=self.settings.respondent_hours)
            elif c.state == S.INTAKE_COUNTERPARTY and role != c.initiator:
                target = S.EVIDENCE_COLLECTION
            mutate(c, target, expected=starting_token)
            db.add_all(
                [
                    PartyMessage(case_id=cid, **new),
                    PartyMessage(
                        case_id=cid,
                        text=reply,
                        sender="ASSISTANT",
                        audience_scope=role.scope,
                    ),
                ]
            )
            tracing.persist(db, cid, out["traces"])
            result = {
                "reply": reply,
                "state": c.state,
                "fencing_token": c.fencing_token,
            }
            emit(db, c, "FINAL_COMMITTED", result, role.scope)
            return remember(db, c, operation, key, request, result)

    def upload(
        self, cid, role, assertion, *, text=None, data=None, filename="", mime=""
    ):
        with self.write(cid) as (db, c):
            if c.state not in INTAKE_STATES:
                raise Conflict("evidence intake frozen")
            if data is not None:
                parsed = self.parser.parse(data, filename, mime)
                if text and text.strip():
                    combined = "\n".join(
                        part for part in (parsed.get("text", ""), text.strip()) if part
                    )
                    parsed["text"] = combined[:4000]
                if filename:
                    parsed["filename"] = filename[:160]
            else:
                data = canonical({"text": text, "assertion": assertion}).encode()
                parsed = {"kind": "statement", "text": text, "flags": []}
            item = EvidenceItem(
                id=uuid4().hex,
                audience_scope=role.scope,
                kind=parsed["kind"],
                metadata_flags=parsed["flags"],
                assertion=assertion,
                **observations(parsed["text"]),
            ).model_dump(mode="json")
            redacted = {k: item[k] for k in ("kind", "metadata_flags", "assertion")}
            record = EvidenceArtifact(
                case_id=cid,
                audience_scope=role.scope,
                parsed=parsed,
                item=item,
                raw_path=self.store.put("raw-evidence", data),
                redacted_path=self.store.put(
                    "redacted-evidence", canonical(redacted).encode()
                ),
            )
            db.add(record)
            mutate(c)
            enqueue(db, c, "case.evidence.uploaded", evidence_id=item["id"])
            emit(db, c, "EVIDENCE_CARD", redacted, role.scope)
            return fields(record, "raw_path", "redacted_path", "item", "parsed")

    def evidence_content(self, cid, eid, scope=A.ADMIN_AUDIT):
        with self.sessions() as db:
            require_case(db, cid)
            target = None
            for row in rows(db, EvidenceArtifact, cid):
                if row.item.get("id") == eid or str(row.id) == eid:
                    target = row
                    break
            if target is None:
                raise LookupError("evidence not found")
            if scope not in (A.ADMIN_AUDIT, target.audience_scope):
                raise ScopeViolationError("evidence scope denied")
            raw = self.store.get(target.raw_path)
            mime = target.parsed.get("mime") or "application/octet-stream"
            filename = target.parsed.get("filename") or f"evidence-{eid}"
            return raw, mime, filename

    def freeze_expired(self):
        now = utcnow()
        with self.sessions() as db:
            due = [
                (self.freeze_on_timeout, cid)
                for cid in db.scalars(
                    select(Case.id).where(
                        Case.state == S.INTAKE_COUNTERPARTY, Case.deadline <= now
                    )
                )
            ]
            due.extend(
                (self.expire_approval, cid)
                for cid in db.scalars(
                    select(Case.id)
                    .join(HumanReview)
                    .where(
                        Case.state == S.HUMAN_REVIEW,
                        Case.status == "APPROVED",
                        HumanReview.fencing_token == Case.fencing_token,
                        HumanReview.expires_at <= now,
                    )
                )
            )
        for job, cid in due:
            try:
                job(cid)
            except Conflict:
                continue  # A reply, review or execution may have won the row lock.
            except Exception as exc:  # noqa: BLE001 - keep scanning other deadlines after a failed job
                logging.getLogger(__name__).warning(
                    "%s failed (%s)", job.__name__, type(exc).__name__
                )

    def freeze_on_timeout(self, cid):
        return self.freeze(cid, timeout=True)

    def freeze(self, cid, timeout=False):
        with self.write(cid) as (db, c):
            if timeout:
                if (
                    c.state != S.INTAKE_COUNTERPARTY
                    or c.deadline.replace(tzinfo=UTC) > utcnow()
                ):
                    raise Conflict("counterparty deadline not reached")
                c.respondent_timeout = True
            elif c.state != S.EVIDENCE_COLLECTION:
                raise Conflict("both parties must respond")
            start_time_ns = time_ns()
            start = perf_counter()
            output = self.verification.invoke(
                {
                    "order": c.snapshot,
                    "items": [r.item for r in rows(db, EvidenceArtifact, cid)],
                    "respondent_timeout": c.respondent_timeout,
                    "as_of": utcnow().date().isoformat(),
                }
            )
            mutate(c, S.ADJUDICATION_FROZEN)
            c.thread_id = cid + "-" + str(c.fencing_token)
            c.assessment = {}
            c.draft_hash = None
            c.status = "FROZEN"
            enqueue(db, c, "case.frozen", content_hash=output["content_hash"])
            db.add(
                FrozenDossier(
                    case_id=cid,
                    thread_id=c.thread_id,
                    content_hash=output["content_hash"],
                    payload=output["dossier"],
                )
            )
            tracing.persist(
                db,
                cid,
                [
                    {
                        "name": "verification",
                        "attributes": {
                            **tracing.timing(start, start_time_ns),
                            "success": True,
                        },
                    }
                ],
            )
            emit(
                db,
                c,
                "STEP_FINISHED",
                {"step": "verification", "content_hash": output["content_hash"]},
                A.SHARED_FROZEN,
            )
            return {
                "content_hash": output["content_hash"],
                "dossier": output["dossier"],
            }

    def adjudicate(self, cid):
        with self.lock(cid):
            with self.write(cid) as (db, c):
                if c.state != S.ADJUDICATION_FROZEN:
                    raise Conflict("freeze first")
                frozen = db.scalar(
                    select(FrozenDossier).filter_by(thread_id=c.thread_id)
                )
                if digest(frozen.payload) != frozen.content_hash:
                    raise Conflict("frozen dossier drift")
                emit(db, c, "STEP_STARTED", {"step": "adjudication"})
                config = thread(c.thread_id)
                token = c.fencing_token
            snapshot = self.judgment.get_state(config)
            if not snapshot.values or (snapshot.next and not snapshot.interrupts):
                inputs = (
                    None
                    if snapshot.values
                    else {"dossier": frozen.payload, "case_id": cid}
                )
                # Persist validated provisional versions as each node completes. None can authorize settlement.
                for updates in self.judgment.stream(
                    inputs, config, stream_mode="updates", durability="sync"
                ):
                    for node, change in updates.items():
                        if (
                            node == "__interrupt__"
                            or not change
                            or not change.get("chain")
                        ):
                            continue
                        preview = change["chain"][-1]
                        with self.write(cid) as (db, case):
                            if case.fencing_token != token:
                                raise Conflict("adjudication superseded")
                            emit(db, case, "PROVISIONAL_DRAFT", preview)
                snapshot = self.judgment.get_state(config)
            result = snapshot.values
            with self.write(cid) as (db, c):
                if digest(result["dossier"]) != frozen.content_hash:
                    raise Conflict("checkpoint drift")
                verified = result["status"] == "VERIFIED" and bool(snapshot.interrupts)
                mutate(
                    c,
                    S.HUMAN_REVIEW if verified else S.ESCALATED_MANUAL,
                    expected=token,
                )
                c.status = result["status"] if verified else "MANUAL_REVIEW_REQUIRED"
                c.assessment = {
                    "route": result.get("route"),
                    "rewards": result.get("rewards", []),
                }
                for version in result.get("chain", []):
                    db.add(
                        AdjudicationArtifact(
                            case_id=cid, thread_id=c.thread_id, **version
                        )
                    )
                    if verified:
                        c.draft_hash = version["content_hash"]
                tracing.persist(db, cid, result["traces"])
                enqueue(
                    db, c, "case.adjudicated", status=c.status, draft_hash=c.draft_hash
                )
                if verified:
                    emit(
                        db,
                        c,
                        "FINAL_COMMITTED",
                        {"draft_hash": c.draft_hash, "stage": "adjudication"},
                    )
                emit(
                    db,
                    c,
                    "HUMAN_INTERRUPT" if verified else "RUN_ERROR",
                    {"status": c.status, "draft_hash": c.draft_hash},
                )
                return summary(c)

    def expire_approval(self, cid):
        with self.write(cid) as (db, c):
            self._expire_approval(db, c, latest_review(db, cid))
            return summary(c)

    @staticmethod
    def _expire_approval(db, c, review):
        require_approval(c, review)
        if review.expires_at.replace(tzinfo=UTC) > utcnow():
            raise Conflict("approval has not expired")
        actions = rows(db, ActionRecord, c.id)
        reversed_settlements = {
            (a.review_id, a.draft_hash, a.amount)
            for a in actions
            if a.kind == "REVERSE"
        }
        if any(
            a.kind != "REVERSE"
            and (a.review_id, a.draft_hash, a.amount) not in reversed_settlements
            for a in actions
        ):
            raise Conflict("case has an unreversed action")
        mutate(c)
        c.status = "VERIFIED"
        emit(
            db,
            c,
            "HUMAN_INTERRUPT",
            {
                "reason": "approval_expired",
                "review_id": review.id,
                "draft_hash": c.draft_hash,
                "fencing_token": c.fencing_token,
            },
        )

    def review(self, cid, key, request):
        update = None
        with self.write(cid) as (db, c):
            if cached := previous(db, c, "review", key, request):
                return cached
            # Bind the caller to the locked version before expiry can advance it.
            if request["fencing_token"] != c.fencing_token:
                raise Conflict("stale fencing token")
            prior = latest_review(db, cid)
            if c.state == S.HUMAN_REVIEW and c.status == "APPROVED":
                self._expire_approval(db, c, prior)
            if c.state != S.HUMAN_REVIEW or c.status != "VERIFIED":
                raise Conflict("no pending review")
            # A completed graph has already consumed its one interrupt. Only an
            # expired approval for this exact draft and prior version permits renewal.
            renewing = (
                prior is not None
                and prior.decision in APPROVALS
                and prior.draft_hash == c.draft_hash
                and prior.fencing_token + 1 == c.fencing_token
                and prior.expires_at.replace(tzinfo=UTC) <= utcnow()
            )
            draft, frozen = bound_draft(db, c, request["draft_hash"])
            decision = D(request["decision"])
            target = {
                D.REQUEST_MORE_EVIDENCE: S.EVIDENCE_COLLECTION,
                D.REJECT: S.REJECTED,
                D.ESCALATE_MANUAL: S.ESCALATED_MANUAL,
            }.get(decision)
            mutate(c, target)
            if decision == D.MODIFY_AND_APPROVE:
                draft.recommended_refund_amount = request["amount"]
                draft.recommendation = "REFUND" if request["amount"] else "DENY"
                if not VerifiableRewardValidator().validate(draft, frozen).passed:
                    raise Conflict("invalid modified amount")
                version = append_version(
                    {"chain": [{"content_hash": c.draft_hash}]},
                    "HumanRevision",
                    draft.model_dump(),
                )[-1]
                db.add(
                    AdjudicationArtifact(case_id=cid, thread_id=c.thread_id, **version)
                )
                c.draft_hash = version["content_hash"]
            c.status = "APPROVED" if decision in APPROVALS else decision.value
            review = HumanReview(
                case_id=cid,
                decision=decision,
                draft_hash=c.draft_hash,
                comment=request.get("comment", ""),
                fencing_token=c.fencing_token,
                expires_at=utcnow() + timedelta(seconds=self.settings.approval_seconds),
            )
            db.add(review)
            route = c.assessment["route"]
            update = {
                "action": route["action"],
                "features": CaseFeatures(**route["features"]).vector(),
                "quality": float(decision == D.APPROVE),
                "cost": float(route["action"] == "CRITIC"),
                "propensity": 1.0,
            }
            db.add(BanditObservation(case_id=cid, **update))
            db.flush()
            config = thread(c.thread_id)
            binding = {
                "request_hash": digest(request),
                "draft_hash": c.draft_hash,
                "decision": decision.value,
            }
            checkpoint = self.judgment.get_state(config)
            if checkpoint.interrupts:
                if (
                    checkpoint.values["chain"][-1]["content_hash"]
                    != request["draft_hash"]
                ):
                    raise Conflict("checkpoint draft mismatch")
                self.judgment.invoke(Command(resume=binding), config)
            elif not renewing and checkpoint.values.get("decision") != binding:
                raise Conflict("checkpoint decision mismatch")
            response = {
                "review_id": review.id,
                "draft_hash": c.draft_hash,
                "fencing_token": c.fencing_token,
                "decision": decision.value,
            }
            emit(db, c, "FINAL_COMMITTED", response)
            remember(db, c, "review", key, request, response)
            if decision == D.REQUEST_MORE_EVIDENCE:
                c.thread_id = c.draft_hash = None
                c.assessment = {}
        self.router.update(
            update["features"],
            update["action"],
            update["quality"] - self.settings.lambda_cost * update["cost"],
        )
        return response

    def execute(self, cid, key, request, reverse=False):
        with self.write(cid) as (db, c):
            fn = self.executor.compensate if reverse else self.executor.execute
            return fn(db, c, key, request)

    def seed_demo(self):
        created = self.create(
            OrderSnapshot(
                title="无线降噪耳机 Pro · 缺少充电盒",
                category="electronics",
                issue="电子产品配件缺失，包裹重量差异",
                order_amount=1299,
                requested_amount=399,
                claim_type="partial_refund",
                merchant_offer_amount=0,
                merchant_stance="仓库复核出库清单为完整套装，拒绝退款，要求买家提供快递网点红章称重证明。",
                negotiation_history=[
                    NegotiationEntry(
                        actor="BUYER",
                        action="发起仅退款（补退差价）",
                        amount=399,
                        summary="签收后 1 小时内开箱，发现包装内仅有左右耳机，缺少无线充电盒；电子秤实测整包 310g，申请补退充电盒差价 ¥399。",
                        at="2026-01-16T11:00:00Z",
                    ),
                    NegotiationEntry(
                        actor="MERCHANT",
                        action="拒绝退款方案",
                        amount=0,
                        summary="仓库 WMS 出库复核记录显示套装配件齐全并已加盖质检章，拒绝直接退款，请买家自行联系顺丰开具红章少件证明。",
                        at="2026-01-16T13:20:00Z",
                    ),
                    NegotiationEntry(
                        actor="BUYER",
                        action="二次协商并补传开箱称重图",
                        amount=399,
                        summary="顺丰派件员表示签收后无法补开红章证明，已上传带面单号 SF52006177 的开箱与 310g 称重照片，希望能尽快补发或退还 ¥399。",
                        at="2026-01-16T15:05:00Z",
                    ),
                    NegotiationEntry(
                        actor="MERCHANT",
                        action="再次拒绝协商",
                        amount=0,
                        summary="坚持以仓库出库复核单为准，无法承担配件缺失责任，维持 ¥0 退款方案。",
                        at="2026-01-16T16:40:00Z",
                    ),
                    NegotiationEntry(
                        actor="PLATFORM",
                        action="协商破裂 · 升级平台仲裁",
                        amount=None,
                        summary="买卖双方 2 轮自主协商无果（诉求差额 ¥399.00），买家申请平台小二介入裁决。",
                        at="2026-01-16T16:52:00Z",
                    ),
                ],
                tracking="SF52006177",
                expected_weight_g=620,
                shipped_weight_g=310,
                pickup_at="2026-01-14T08:00:00Z",
                delivered_at="2026-01-16T10:00:00Z",
                claimed_at="2026-01-16T11:00:00Z",
            )
        )
        cid = created["id"]
        self.turn(
            cid,
            PartyRole.BUYER,
            "刚拆封发现只有耳机，充电盒不在包装里，希望补退差价。",
            uuid4().hex,
        )
        self.turn(
            cid,
            PartyRole.MERCHANT,
            "仓库复核出库清单为完整套装，建议核对快递重量。",
            uuid4().hex,
        )
        self.upload(
            cid,
            PartyRole.BUYER,
            "shortage",
            text="开箱照片：充电盒槽位为空，电子秤实测 310g。运单 SF52006177",
            data=buyer_unboxing_png(),
            filename="buyer_unboxing_310g.png",
            mime="image/png",
        )
        self.upload(
            cid,
            PartyRole.MERCHANT,
            "intact",
            text="WMS 装箱复核单显示套装完整并盖质检章。运单 SF52006178",
            data=merchant_wms_slip_png(),
            filename="merchant_wms_packslip.png",
            mime="image/png",
        )
        return dict(self.detail(cid), party_tokens=created["party_tokens"])
