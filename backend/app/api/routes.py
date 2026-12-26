from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response, StreamingResponse
from pydantic import Field, model_validator
from sqlalchemy import select

from app.db.models import BanditObservation, OutboxEvent, TraceSpan
from app.harness.profile import intake_profile
from app.rag.vector_store import PolicyClause
from app.schemas.domain import AudienceScope as A
from app.schemas.domain import CaseState as S
from app.schemas.domain import Money, OrderSnapshot, PartyRole, StrictModel
from app.schemas.domain import ReviewDecision as D
from app.storage.evidence_parser import MAX_BYTES
from app.workflows.service import fields, rows
from app.workflows.state_machine import Conflict, mutate
from app.workflows.stream_ledger import stream

router = APIRouter(prefix="/api")
Idem = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=160)]


def bearer(request: Request):
    return request.headers.get("authorization", "").removeprefix("Bearer ")


def admin(request: Request):
    svc = request.app.state.service
    svc.admin(bearer(request))
    return svc


Admin = Annotated[object, Depends(admin)]


def scoped(request, cid, scope):
    svc = request.app.state.service
    svc.authorize(cid, scope, bearer(request))
    return svc


class Create(StrictModel):
    order: OrderSnapshot
    initiator: PartyRole = PartyRole.BUYER


class Turn(StrictModel):
    actor_role: PartyRole
    text: str = Field(min_length=1, max_length=4000)


class Evidence(StrictModel):
    actor_role: PartyRole
    assertion: Literal[
        "damage", "shortage", "nonreceipt", "intact", "delivered", "other"
    ] = "other"
    text: str = Field(min_length=1, max_length=8000)


class Binding(StrictModel):
    draft_hash: str
    fencing_token: int


class Review(Binding):
    decision: D
    amount: Money | None = None
    comment: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def modified(self):
        if (self.decision == D.MODIFY_AND_APPROVE) != (self.amount is not None):
            raise ValueError("only modified approval requires amount")
        return self


class Execution(Binding):
    review_id: int


class Compensation(StrictModel):
    action_id: int
    fencing_token: int


class ToolCall(StrictModel):
    actor_role: PartyRole
    name: str
    arguments: dict = Field(default_factory=dict)


class Edit(StrictModel):
    order: OrderSnapshot
    fencing_token: int


@router.get("/cases")
def cases(svc: Admin):
    return svc.list_cases()


@router.post("/cases")
def create(body: Create, svc: Admin):
    return svc.create(body.order, body.initiator)


@router.post("/cases/seed-demo")
def seed(svc: Admin):
    return svc.seed_demo()


@router.get("/cases/{cid}")
def detail(cid: str, request: Request, scope: A = A.ADMIN_AUDIT):
    return scoped(request, cid, scope).detail(cid, scope)


@router.patch("/cases/{cid}")
def edit(cid: str, body: Edit, svc: Admin):
    with svc.write(cid) as (_, case):
        if case.state != S.INTAKE_INITIATOR:
            raise Conflict("order snapshot sealed")
        mutate(case, expected=body.fencing_token)
        case.snapshot = body.order.model_dump(mode="json")
    return svc.detail(cid)


@router.delete("/cases/{cid}")
def cancel(cid: str, svc: Admin):
    with svc.write(cid) as (_, case):
        mutate(case, S.CANCELLED)
        case.status = "CANCELLED"
    return svc.detail(cid)


@router.post("/cases/{cid}/turns")
def turn(cid: str, body: Turn, key: Idem, request: Request):
    return scoped(request, cid, body.actor_role.scope).turn(
        cid, body.actor_role, body.text, key
    )


@router.post("/cases/{cid}/evidence")
async def upload(cid: str, request: Request):
    if int(request.headers.get("content-length", "0")) > MAX_BYTES + 65536:
        raise ValueError("evidence exceeds 8 MiB")
    if request.headers.get("content-type", "").startswith("multipart/form-data"):
        async with request.form(max_files=1, max_fields=5) as form:
            role = PartyRole(form["actor_role"])
            svc = scoped(request, cid, role.scope)
            f = form["file"]
            if not hasattr(f, "read"):
                raise ValueError("file required")
            data = await f.read(MAX_BYTES + 1)
            caption = form.get("caption") or form.get("text")
            return await run_in_threadpool(
                svc.upload,
                cid,
                role,
                form.get("assertion", "other"),
                text=str(caption) if caption else None,
                data=data,
                filename=f.filename or "",
                mime=f.content_type or "",
            )
    body = Evidence.model_validate(await request.json())
    svc = scoped(request, cid, body.actor_role.scope)
    return await run_in_threadpool(
        svc.upload, cid, body.actor_role, body.assertion, text=body.text
    )


@router.get("/cases/{cid}/evidence/{eid}/content")
def evidence_content(
    cid: str, eid: str, request: Request, scope: A = A.ADMIN_AUDIT
):
    svc = scoped(request, cid, scope)
    raw, mime, _filename = svc.evidence_content(cid, eid, scope)
    return Response(
        content=raw,
        media_type=mime,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=300",
        },
    )


@router.post("/cases/{cid}/freeze")
def freeze(cid: str, svc: Admin):
    return svc.freeze(cid)


@router.post("/cases/{cid}/freeze-on-timeout")
def timeout(cid: str, svc: Admin):
    return svc.freeze_on_timeout(cid)


@router.post("/cases/{cid}/adjudicate")
def adjudicate(cid: str, svc: Admin):
    return svc.adjudicate(cid)


@router.post("/cases/{cid}/review")
def review(cid: str, body: Review, svc: Admin, key: Idem):
    return svc.review(cid, key, body.model_dump(mode="json"))


@router.post("/cases/{cid}/expire-approval")
def expire_approval(cid: str, svc: Admin):
    return svc.expire_approval(cid)


@router.post("/cases/{cid}/execute")
def execute(cid: str, body: Execution, svc: Admin, key: Idem):
    return svc.execute(cid, key, body.model_dump())


@router.post("/cases/{cid}/compensate")
def compensate(cid: str, body: Compensation, svc: Admin, key: Idem):
    return svc.execute(cid, key, body.model_dump(), reverse=True)


@router.get("/cases/{cid}/events")
def events(
    cid: str,
    request: Request,
    scope: A = A.ADMIN_AUDIT,
    follow: bool = True,
    last_event_id: Annotated[int, Header(alias="Last-Event-ID", ge=0)] = 0,
):
    svc = scoped(request, cid, scope)
    return StreamingResponse(
        stream(svc.sessions, cid, scope, last_event_id, follow, svc.bus),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/cases/{cid}/traces")
def traces(cid: str, svc: Admin):
    with svc.sessions() as db:
        return [
            fields(t, "id", "name", "attributes", "created_at")
            for t in rows(db, TraceSpan, cid)
        ]


@router.get("/bandit/metrics")
def metrics(svc: Admin):
    with svc.sessions() as db:
        observations = list(db.scalars(select(BanditObservation)))
        return {
            "observations": len(observations),
            "critic_count": sum(r.action == "CRITIC" for r in observations),
            "lambda_cost": svc.settings.lambda_cost,
            "approval_rate": sum(r.quality for r in observations)
            / max(1, len(observations)),
        }


@router.get("/ops/outbox")
def outbox_status(svc: Admin, limit: Annotated[int, Query(ge=1, le=100)] = 30):
    with svc.sessions() as db:
        all_rows = list(
            db.scalars(select(OutboxEvent).order_by(OutboxEvent.id.desc()))
        )
        counts = {"PENDING": 0, "PUBLISHED": 0, "FAILED": 0}
        for row in all_rows:
            if row.status in counts:
                counts[row.status] += 1
        return {
            "broker_status": svc.relay.status,
            "total": len(all_rows),
            "counts": counts,
            "recent": [
                fields(
                    row,
                    "id",
                    "case_id",
                    "routing_key",
                    "status",
                    "attempts",
                    "created_at",
                    "published_at",
                )
                for row in all_rows[:limit]
            ],
        }


@router.post("/ops/outbox/replay")
def outbox_replay(svc: Admin):
    replayed = svc.relay.relay_once(batch=50)
    return {"replayed": replayed, "broker_status": svc.relay.status}


@router.get("/mcp/tools")
def tools(svc: Admin):
    return {"tools": svc.tools.list_tools(intake_profile(PartyRole.BUYER))}


@router.post("/cases/{cid}/mcp/call")
def call_tool(cid: str, body: ToolCall, request: Request):
    scope = body.actor_role.scope
    svc = scoped(request, cid, scope)
    case = svc.detail(cid, scope)
    result = svc.tools.call_tool(
        body.name,
        body.arguments,
        profile=intake_profile(body.actor_role),
        scope=scope,
        state=case["state"],
        order=case["snapshot"],
        evidence=[r["item"] for r in case["evidence"]],
    )
    return {"structuredContent": {"result": result}, "isError": False}


@router.get("/health")
def health(request: Request):
    svc = request.app.state.service
    s = svc.settings
    with svc.engine.connect() as db:
        db.execute(select(1))
    redis_status = "disabled"
    if svc.bus.client is not None:
        try:
            redis_status = "ok" if svc.bus.client.ping() else "unavailable"
        except svc.bus.errors:
            redis_status = "unavailable"
    return {
        "status": "ok",
        "components": {
            "database": svc.engine.dialect.name,
            "vector_store": svc.rag.status,
            "object_store": s.store,
            "redis": redis_status,
            "rabbitmq": svc.relay.status,
            "mcp": "fastmcp",
            "llm_mode": "offline" if s.is_offline else s.llm_provider_mode,
        },
    }


class PolicyInput(StrictModel):
    id: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=8000)
    category: str = Field(default="general", min_length=1, max_length=128)
    effective_date: date
    end_date: date | None = None

    @model_validator(mode="after")
    def valid_period(self):
        if self.end_date and self.end_date <= self.effective_date:
            raise ValueError("Invalid policy period")
        return self


def policy_response(clause):
    return PolicyInput(
        id=clause.id,
        text=clause.text,
        category=getattr(clause, "category", "general"),
        effective_date=clause.effective_date,
        end_date=clause.end,
    )


@router.get("/policies")
def policies(svc: Admin, active_only: bool = True, as_of: date | None = None):
    day = as_of or date.today()
    return [
        policy_response(c)
        for c in svc.rag.corpus
        if not active_only or (c.effective_date <= day and (not c.end or day < c.end))
    ]


@router.post("/policies")
def upsert_policies(
    svc: Admin,
    body: PolicyInput
    | Annotated[list[PolicyInput], Field(min_length=1, max_length=100)],
):
    batch = body if isinstance(body, list) else [body]
    if len({c.id for c in batch}) != len(batch):
        raise ValueError("Duplicate policy IDs")
    try:
        svc.rag.upsert_clauses(
            [
                PolicyClause(c.id, c.text, c.effective_date, c.end_date, c.category)
                for c in batch
            ]
        )
    except ConnectionError as exc:
        raise HTTPException(503, "Policy store unavailable") from exc
    return body


@router.get("/policies/search")
def search_policies(
    svc: Admin,
    q: Annotated[str, Query(min_length=1, max_length=500)],
    as_of: date | None = None,
    k: Annotated[int, Query(ge=1, le=50)] = 4,
):
    return [policy_response(c) for c in svc.rag.search(q, as_of=as_of, k=k)]
