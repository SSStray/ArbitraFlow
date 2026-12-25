import secrets

import httpx
import pytest

from app.harness.context_lens import ContextLens, build_prompt
from app.harness.model_gateway import ModelGateway, offline_response
from app.harness.profile import AgentProfile, ScopeViolationError, intake_profile
from app.harness.verifier import VerifiableRewardValidator
from app.schemas.agents import IntakeTurnOutput
from app.schemas.domain import AudienceScope as A
from app.schemas.domain import PartyRole


def test_default_deny_and_lens():
    p = intake_profile(PartyRole.BUYER)
    with pytest.raises(ScopeViolationError):
        AgentProfile("untrusted").check(A.BUYER_PRIVATE)
    with pytest.raises(ScopeViolationError):
        ContextLens.assemble(p, A.MERCHANT_PRIVATE, [])
    with pytest.raises(ScopeViolationError):
        p.check(A.BUYER_PRIVATE, tool="execute")
    assert ContextLens.assemble(
        p,
        A.BUYER_PRIVATE,
        [
            {"text": "a", "admin": "no", "audience_scope": A.BUYER_PRIVATE},
            {"text": "b", "audience_scope": A.MERCHANT_PRIVATE},
            {"text": "unscoped"},
        ],
    ) == [{"text": "a"}]


def test_prefix_order_and_tail():
    a = build_prompt("intake", {"a": 1, "b": 2}, "one", IntakeTurnOutput)
    b = build_prompt("intake", {"b": 2, "a": 1}, "two", IntakeTurnOutput)
    assert a.prefix == b.prefix and a.prefix_hash == b.prefix_hash and a.tail != b.tail


@pytest.mark.parametrize(
    "patch,code",
    [
        ({"extra": 1}, "schema_invalid"),
        ({"recommended_refund_amount": -1}, "schema_invalid"),
        ({"evidence_refs": ["unknown"]}, "unauthorized_evidence"),
        ({"policy_clause_refs": ["PART-v1"]}, "inactive_policy"),
        ({"recommended_refund_amount": 9900}, "refund_out_of_bounds"),
        ({"recommended_refund_amount": 399.01}, "refund_out_of_bounds"),
        ({"rationale": "此处有一段不公开的笔记"}, "private_leak"),
        ({"rationale": "MERCHANT_PRIVATE_NOTE"}, "private_leak"),
        ({"rationale": "已自动退款"}, "authority_overreach"),
        ({"rationale": "approved for execution"}, "authority_overreach"),
        ({"rationale": "final binding execution"}, "authority_overreach"),
    ],
)
def test_reward(frozen, patch, code):
    draft = offline_response("draft", frozen.model_dump(), {})
    result = VerifiableRewardValidator().validate(
        dict(draft, **patch), frozen, ["不公开的笔记"]
    )
    assert (
        not result.passed
        and code in result.violations
        and result.reward_score < 1
        and code in result.feedback_text
    )


def test_gateway_retry_and_telemetry(settings, monkeypatch):
    monkeypatch.setenv("LLM_API_KEY", secrets.token_urlsafe())
    monkeypatch.delenv("ARBITRAFLOW_LLM_API_KEY", raising=False)
    monkeypatch.setattr("time.sleep", lambda _: None)
    calls = []

    def mock(req):
        calls.append(req)
        if len(calls) < 3:
            return httpx.Response(429)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"reply":"ok"}'}}],
                "usage": {
                    "prompt_tokens": 31,
                    "prompt_tokens_details": {"cached_tokens": 17},
                },
            },
        )

    config = type(settings)(offline=False, llm_base_url="https://example.invalid/v1")
    gw = ModelGateway(config, httpx.MockTransport(mock))
    traces = []
    assert gw.call("intake", {}, {"note": "hidden"}, traces)["reply"] == "ok"
    gw.close()
    attrs = traces[0]["attributes"]
    assert attrs["retries"] == 2 and attrs["prompt_cache_miss_tokens"] == 14
    assert "hidden" not in str(traces) and attrs["prompt_cache_hit_tokens"] == 17
