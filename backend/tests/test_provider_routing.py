import sys
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from pydantic import SecretStr

from app.harness.model_gateway import ModelGateway, _litellm_model_options
from app.rag.embeddings import EmbeddingClient


def test_litellm_explicit_providers_and_no_base():
    prefixes = (
        "openai",
        "anthropic",
        "gemini",
        "vertex_ai",
        "bedrock",
        "azure",
        "cohere",
        "ollama",
        "huggingface",
        "groq",
        "mistral",
        "openrouter",
        "deepseek",
    )
    models = [prefix + "/org/model" for prefix in prefixes]
    for model in models:
        assert _litellm_model_options(model, "https://chat.invalid", models) == {
            "drop_params": True,
            "fallbacks": models,
        }
    assert _litellm_model_options("qwen-plus", None, ["unqualified"]) == {
        "drop_params": True,
        "fallbacks": ["unqualified"],
    }
    assert _litellm_model_options("org/model", "https://chat.invalid", []) == {
        "drop_params": True,
        "custom_llm_provider": "openai",
        "fallbacks": None,
    }


def test_litellm_model_routes_and_parse_status(settings, monkeypatch):
    settings.offline = False
    settings.llm_api_key = SecretStr("test")
    settings.llm_provider_mode = "litellm"
    settings.llm_base_url = "https://proxy.invalid/v1"
    settings.llm_model = "deepseek-chat"
    settings.llm_strong_model = "qwen-plus"
    settings.llm_strong_reasoning_effort = "high"
    settings.vlm_model = "custom-vlm-model"
    settings.llm_fallback_models = ["org/backup", "deepseek/backup", "plain"]
    completion = Mock(
        side_effect=[
            {"choices": [{"message": {"content": content}}]}
            for content in (
                "invalid JSON",
                "{}",
                '{"damage":"cracked"}',
                '{"reply":"ok"}',
            )
        ]
    )
    monkeypatch.setitem(sys.modules, "litellm", SimpleNamespace(completion=completion))
    gateway = ModelGateway(settings)
    traces = []
    assert gateway.call("intake", {}, {}, traces) == {}
    assert gateway.call("critic", {}, {}, traces, "strong") == {}
    assert gateway.describe_image(b"sample", "image/png") == "damage: cracked"
    settings.llm_model = "anthropic/claude"
    assert gateway.call("intake", {}, {}, traces) == {"reply": "ok"}
    assert [t["attributes"]["success"] for t in traces] == [False, True, True]
    calls = [call.kwargs for call in completion.call_args_list]
    assert [c["model"] for c in calls] == [
        "deepseek-chat",
        "qwen-plus",
        "custom-vlm-model",
        "anthropic/claude",
    ]
    assert calls[1]["reasoning_effort"] == "high"
    assert "custom_llm_provider" not in calls[-1]
    for call in calls[:-1]:
        assert call["custom_llm_provider"] == "openai"
    for call in calls:
        assert call["api_base"] == settings.llm_base_url
        assert call["drop_params"] is True
        assert call["fallbacks"] == [
            "openai/org/backup",
            "deepseek/backup",
            "openai/plain",
        ]


@pytest.mark.parametrize(
    "base",
    [
        "https://embedding.invalid/v1",
        "https://chat.invalid.example/v1",
        "https://chat.invalid@embedding.invalid/v1",
        "http://chat.invalid/v1",
        "https://chat.invalid:8443/v1",
    ],
)
def test_cross_origin_embedding_requires_separate_key(settings, base):
    settings.embedding_provider = "openai_compatible"
    settings.embedding_dimensions = 1
    settings.llm_base_url = "https://chat.invalid/v1"
    settings.llm_api_key = SecretStr("chat-only")
    settings.embedding_base_url = base
    settings.embedding_api_key = SecretStr("")
    handler = Mock(
        return_value=httpx.Response(
            200, json={"data": [{"index": 0, "embedding": [1]}]}
        )
    )
    client = EmbeddingClient(settings, httpx.MockTransport(handler))
    with pytest.raises(ValueError) as exc:
        client.embed("query")
    assert str(exc.value) == (
        "ARBITRAFLOW_EMBEDDING_API_KEY is required when embedding_base_url "
        "uses a different origin than llm_base_url"
    )
    handler.assert_not_called()
    settings.embedding_api_key = SecretStr("embedding-only")
    assert client.embed("query") == [1]
    assert handler.call_args.args[0].headers["Authorization"] == "Bearer embedding-only"


@pytest.mark.parametrize("base", [None, "https://CHAT.invalid:443/other/v2"])
def test_embedding_can_reuse_key_for_same_origin(settings, base):
    settings.embedding_provider = "openai_compatible"
    settings.embedding_dimensions = 1
    settings.llm_base_url = "https://chat.invalid/v1/"
    settings.llm_api_key = SecretStr("chat-only")
    settings.embedding_base_url = base
    settings.embedding_api_key = None

    def respond(request):
        assert request.headers["Authorization"] == "Bearer chat-only"
        assert request.url.host == "chat.invalid"
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1]}]})

    assert EmbeddingClient(settings, httpx.MockTransport(respond)).embed("query") == [1]
