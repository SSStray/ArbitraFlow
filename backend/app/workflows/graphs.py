from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.harness.context_lens import ContextLens
from app.harness.profile import JUDGE, intake_profile
from app.harness.verifier import VerifiableRewardValidator, unsafe_text
from app.rl.critic_bandit import LinUCBCriticRouter, extract_case_features
from app.schemas.agents import (
    AdjudicationDraft,
    CriticReport,
    EvidenceVerifierOutput,
    IntakeTurnOutput,
    PolicyMatchOutput,
    VerifiableRewardResult,
)
from app.schemas.domain import (
    AudienceScope,
    CaseState,
    FactMatrix,
    FrozenDossierPayload,
    OrderSnapshot,
    PartyRole,
)

from .state_machine import canonical, digest


class Intake(TypedDict, total=False):
    role: str
    order: dict
    messages: list
    reply: str
    traces: list


def intake_graph(gateway):
    def receive(s):
        role = PartyRole(s["role"])
        profile = intake_profile(role)
        window = ContextLens.build_scoped_memory(profile, role.scope, s["messages"])
        tail = {"recent": window["recent"]}
        if window["memory_summary"]:
            tail["memory_summary"] = window["memory_summary"]
        traces = []
        result = gateway.call(
            "intake",
            s["order"],
            tail,
            traces,
        )
        if traces:
            traces[-1]["attributes"].update(window["stats"])
        reply = IntakeTurnOutput.model_validate(result).reply
        if unsafe_text(reply):
            reply = "请仅提供本方证据，案件将交人工审核。"
        return {"reply": reply, "traces": traces}

    g = StateGraph(Intake)
    g.add_node("private_intake", receive)
    g.add_edge(START, "private_intake")
    g.add_edge("private_intake", END)
    return g.compile()


class Verification(TypedDict, total=False):
    order: dict
    items: list
    as_of: str
    respondent_timeout: bool
    party_statements: dict
    logistics: dict
    artifacts: dict
    policy: dict
    dossier: dict
    content_hash: str


class LogisticsInput(TypedDict):
    order: dict
    respondent_timeout: bool


class ArtifactInput(TypedDict):
    order: dict
    items: list


class PolicyInput(TypedDict):
    order: dict
    as_of: str


def order_logistics_verifier(state):
    order = OrderSnapshot.model_validate(state["order"])
    out = EvidenceVerifierOutput(
        facts=[f"实付 ¥{order.order_amount:.2f}，申请 ¥{order.requested_amount:.2f}"]
    )
    if order.requested_amount > order.order_amount:
        out.conflicts.append("amount · 申请超过实付")
    expected, actual = order.expected_weight_g, order.shipped_weight_g
    if expected and actual is not None:
        out.facts.append(f"预期 {expected} g，揽收 {actual} g")
        if abs(expected - actual) > max(30, expected * 0.15):
            out.conflicts.append("weight · 称重偏差超过容差")
    if order.pickup_at and order.delivered_at:
        out.facts.append(
            f"揽收 {order.pickup_at.isoformat()}，签收 {order.delivered_at.isoformat()}"
        )
        if order.delivered_at < order.pickup_at:
            out.conflicts.append("timeline · 签收早于揽收")
        if order.claimed_at and order.claimed_at < order.delivered_at:
            out.conflicts.append("timeline · 报损早于签收")
    else:
        out.gaps.append("物流时间不完整")
    if state.get("respondent_timeout"):
        out.gaps.append("对方逾期未答复")
    return {"logistics": out.model_dump()}


def artifact_verifier(state):
    out = EvidenceVerifierOutput()
    items = sorted(state["items"], key=lambda e: e["id"])
    assertions = set()
    for item in items:
        ref = item["id"]
        out.evidence_refs.append(ref)
        assertions.add(item["assertion"])
        out.facts.append(f"{ref} · {item['kind']} · {item['assertion']}")
        for flag in sorted(item["metadata_flags"]):
            out.conflicts.append(f"{flag} · {ref}")
        if (
            item.get("observed_amount") is not None
            and item["observed_amount"] != state["order"]["order_amount"]
        ):
            out.conflicts.append(f"amount · {ref} 金额与实付不符")
        if (
            item.get("observed_tracking")
            and item["observed_tracking"] != state["order"]["tracking"]
        ):
            out.conflicts.append(f"tracking · {ref} 运单不符")
    if ("intact" in assertions and assertions & {"damage", "shortage"}) or {
        "delivered",
        "nonreceipt",
    } <= assertions:
        out.conflicts.append("testimony · 双方陈述相互矛盾")
    if not items:
        out.gaps.append("缺少证据")
    return {"artifacts": out.model_dump()}


def policy_retriever(state, rag):
    from datetime import date

    order = state["order"]
    matches = rag.search(
        order["issue"] + " " + order["title"],
        as_of=date.fromisoformat(state["as_of"]),
        active_only=True,
    )
    return {
        "policy": PolicyMatchOutput(
            clauses={m.id: m.text for m in matches}
        ).model_dump()
    }


def fact_matrix_reducer(s):
    branches = {key: s[key] for key in ("logistics", "artifacts", "policy")}
    clauses = s["policy"]["clauses"]
    matrix = FactMatrix(facts=[], conflicts=[], gaps=[], rows=[])
    for branch in ("logistics", "artifacts"):
        output = s[branch]
        for key in ("facts", "conflicts", "gaps"):
            for fact in output[key]:
                getattr(matrix, key).append(fact)
                refs = [r for r in output["evidence_refs"] if r in fact] or output[
                    "evidence_refs"
                ]
                matrix.rows.append(
                    {
                        "source": branch,
                        "kind": key,
                        "fact": fact,
                        "evidence_refs": refs,
                        "policy_clause_refs": list(clauses)[:2],
                    }
                )
    payload = FrozenDossierPayload(
        order=s["order"],
        as_of=s["as_of"],
        respondent_timeout=s.get("respondent_timeout", False),
        authorized_evidence_ids=s["artifacts"]["evidence_refs"],
        active_policy_ids=list(clauses),
        clauses=clauses,
        matrix=matrix,
        branches=branches,
        party_statements=dict(s.get("party_statements") or {}),
    ).model_dump(mode="json")
    return {"dossier": payload, "content_hash": digest(payload)}


def verification_graph(rag):
    graph = StateGraph(Verification)
    branches = {
        "order_logistics_verifier": order_logistics_verifier,
        "artifact_verifier": artifact_verifier,
        "policy_retriever": lambda s: policy_retriever(s, rag),
    }
    inputs = {
        "order_logistics_verifier": LogisticsInput,
        "artifact_verifier": ArtifactInput,
        "policy_retriever": PolicyInput,
    }
    for name, func in branches.items():
        graph.add_node(name, func, input_schema=inputs[name])
        graph.add_edge(START, name)
    graph.add_node("fact_matrix_reducer", fact_matrix_reducer)
    graph.add_edge(list(branches), "fact_matrix_reducer")
    graph.add_edge("fact_matrix_reducer", END)
    return graph.compile()


def sequential_single_context(inputs, rag):
    state = dict(inputs)
    state.update(order_logistics_verifier(state))
    state.update(artifact_verifier(state))
    state.update(policy_retriever(state, rag))
    return fact_matrix_reducer(state)


class Judgment(TypedDict, total=False):
    dossier: dict
    case_id: str
    chain: list
    traces: list
    rewards: list
    route: dict
    status: str
    forced_action: str
    decision: dict


def append_version(s, kind, payload):
    chain = s.get("chain", [])
    parent = chain[-1]["content_hash"] if chain else digest(s["dossier"])
    version = {"kind": kind, "payload": payload, "parent_hash": parent}
    return chain + [dict(version, content_hash=digest(version))]


def adjudication_graph(
    gateway, router=None, saver=None, private_notes=lambda case_id: ()
):
    router = router or LinUCBCriticRouter()
    validator = VerifiableRewardValidator()
    manual = "MANUAL_REVIEW_REQUIRED"

    def propose(s, revision=False):
        JUDGE.check(AudienceScope.SHARED_FROZEN, state=CaseState.ADJUDICATION_FROZEN)
        d = FrozenDossierPayload.model_validate(s["dossier"])
        traces = list(s.get("traces", []))
        rewards = list(s.get("rewards", []))
        notes = private_notes(s.get("case_id"))
        tail = {"task": "提出建议"}
        if revision:
            tail.update(
                previous=s["chain"][0]["payload"], critic=s["chain"][-1]["payload"]
            )
        remaining = JUDGE.budget.max_repairs - sum(not r["passed"] for r in rewards)
        for _ in range(remaining + 1):
            try:
                raw = gateway.call(
                    "draft",
                    s["dossier"],
                    tail,
                    traces,
                    "strong" if revision else "fast",
                )
            except Exception:  # noqa: BLE001 - fail closed for any provider failure
                return {"status": manual, "traces": traces, "rewards": rewards}
            reward = validator.validate(raw, d, notes)
            rewards.append(reward.model_dump())
            if reward.passed:
                draft = AdjudicationDraft.model_validate(raw)
                return {
                    "chain": append_version(
                        s, "DraftV2" if revision else "DraftV1", draft.model_dump()
                    ),
                    "status": "VERIFIED",
                    "traces": traces,
                    "rewards": rewards,
                }
            tail["feedback"] = reward.feedback_text
            if (
                "private_leak" not in reward.violations
                and "schema_invalid" not in reward.violations
            ):
                tail["repair_target"] = raw
        return {"status": manual, "traces": traces, "rewards": rewards}

    def route(s):
        d = FrozenDossierPayload.model_validate(s["dossier"])
        features = extract_case_features(
            d,
            AdjudicationDraft.model_validate(s["chain"][0]["payload"]),
            VerifiableRewardResult.model_validate(s["rewards"][0]),
        )
        x = features.vector()
        action, scores, reason = router.decide(x)
        if s.get("forced_action"):
            action, reason = s["forced_action"], "paired"
        return {
            "route": {
                "features": vars(features),
                "action": action,
                "scores": scores,
                "reason": reason,
            }
        }

    def critique(s):
        traces = list(s["traces"])
        try:
            raw = gateway.call(
                "critic",
                s["dossier"],
                {"draft": s["chain"][0]["payload"]},
                traces,
                "strong",
            )
            report = CriticReport.model_validate(raw)
            if unsafe_text(
                canonical(report.model_dump()), private_notes(s.get("case_id"))
            ):
                raise ValueError("unsafe critique")
        except Exception:  # noqa: BLE001 - fail closed for any provider failure
            report = CriticReport(
                analysis="复核失败",
                blocking_objections=["critic_unavailable"],
                suggestions=[],
            )
        return {
            "chain": append_version(s, "CriticReport", report.model_dump()),
            "traces": traces,
            "status": manual if report.blocking_objections else "VERIFIED",
        }

    def human(s):
        return {
            "decision": interrupt(
                {"status": s["status"], "draft_hash": s["chain"][-1]["content_hash"]}
            )
        }

    g = StateGraph(Judgment)
    g.add_node("draft_and_verify", propose)
    g.add_node("route", route)
    g.add_node("critic", critique)
    g.add_node("revise", lambda s: propose(s, True))
    g.add_edge(START, "draft_and_verify")
    g.add_conditional_edges(
        "draft_and_verify", lambda s: END if s["status"] == manual else "route"
    )
    gate = END
    if saver is not None:
        gate = "human_review"
        g.add_node(gate, human)
        g.add_edge(gate, END)
    g.add_conditional_edges(
        "route", lambda s: "critic" if s["route"]["action"] == "CRITIC" else gate
    )
    g.add_conditional_edges(
        "critic", lambda s: END if s["status"] == manual else "revise"
    )
    g.add_conditional_edges("revise", lambda s: END if s["status"] == manual else gate)
    return g.compile(checkpointer=saver)
