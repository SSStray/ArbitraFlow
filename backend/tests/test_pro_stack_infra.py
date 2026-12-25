"""Offline contract tests. An isolated PG16 instance can also run the SQL test."""

import asyncio
import base64
import json
import os
import re
import secrets
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import SecretStr
from sqlalchemy import create_engine, select, text
from test_evidence_and_rag import png

from app.config import Settings
from app.db.models import OutboxEvent, StreamEvent, TraceSpan
from app.harness import tracing
from app.harness.model_gateway import ModelGateway
from app.infra.mq import RabbitMQOutboxRelay
from app.infra.redis_bus import RedisCoordinationBus
from app.main import create_app
from app.mcp.server import create_mcp_server
from app.rag.embeddings import EmbeddingClient
from app.rag.policy_rag import CORPUS, PolicyHybridRAG
from app.rag.reranker import Reranker
from app.rag.service import PolicyRAGService
from app.rag.vector_store import MilvusPolicyStore, PgVectorPolicyStore, PolicyClause
from app.schemas.domain import AudienceScope as A
from app.storage.object_store import S3MinioStore
from app.workflows.checkpointer import checkpoint_saver
from app.workflows.service import DisputeOrchestrationService
from app.workflows.stream_ledger import emit, replay, stream

ROOT = Path(__file__).resolve().parents[2]
CASE_TOOLS = {"order_lookup", "logistics_timeline", "case_summary", "evidence_metadata"}


@pytest.mark.asyncio
async def test_official_mcp_scope_and_schemas(service):
    admin = secrets.token_urlsafe()
    service.settings.admin_token = SecretStr(admin)
    case = service.seed_demo()
    server = create_mcp_server(service)
    assert isinstance(server, FastMCP)
    tools = {tool.name: tool for tool in await server.list_tools()}
    assert tools.keys() == CASE_TOOLS | {"policy_search"}
    assert all(t.annotations.readOnlyHint for t in tools.values())
    assert tools["order_lookup"].inputSchema["required"] == ["case_id"]
    assert tools["policy_search"].inputSchema["properties"]["k"]["default"] == 4
    with pytest.raises(ToolError):
        await server.call_tool("policy_search", {"query": "物流", "k": 0})
    with pytest.raises(ToolError):
        await server.call_tool("order_lookup", {"actor_role": "OPERATOR"})
    results = await server.call_tool(
        "policy_search", {"query": "发霉", "as_of": "2024-01-01"}
    )
    assert "FRESH-v1" in str(results)
    for role, opposite in (("BUYER", "MERCHANT"), ("MERCHANT", "BUYER")):
        token = case["party_tokens"][role + "_PRIVATE"]
        args = {"case_id": case["id"], "actor_role": role, "bearer_token": token}
        for name in CASE_TOOLS:
            for invalid in (
                {"actor_role": opposite},
                {"actor_role": "ADMIN"},
                {"bearer_token": ""},
                {"bearer_token": secrets.token_urlsafe()},
            ):
                with pytest.raises(ToolError, match="admin access required"):
                    await server.call_tool(name, {**args, **invalid})
            result = str(await server.call_tool(name, args))
            assert "raw-evidence" not in result and token not in result
            for item in case["evidence"]:
                if name == "evidence_metadata":
                    assert (item["item"]["id"] in result) == (
                        item["audience_scope"] == role + "_PRIVATE"
                    )
                assert item["parsed"]["text"] not in result
    result = await server.call_tool(
        "evidence_metadata", {"case_id": case["id"], "bearer_token": admin}
    )
    assert all(e["item"]["id"] in str(result) for e in case["evidence"])


def test_mcp_mount_lifespan_health_and_spa(settings):
    app = create_app(settings)
    for path in ("/mcp", "/mcp/"):
        with TestClient(app) as client:
            response = client.post(
                path,
                json={"jsonrpc": "2.0", "method": "tools/list", "id": 1},
                headers={"Accept": "application/json, text/event-stream"},
                follow_redirects=False,
            )
            assert (
                response.status_code == 200
                and len(response.json()["result"]["tools"]) == 5
            )
            assert len(client.get("/api/mcp/tools").json()["tools"]) == 4
            assert client.get("/api/unknown").status_code == 404
            assert client.get("/api/health").json() == {
                "status": "ok",
                "components": {
                    "mcp": "fastmcp",
                    "vector_store": "local",
                    "llm_mode": "offline",
                    "object_store": "local",
                    "database": "sqlite",
                    "redis": "disabled",
                    "rabbitmq": "disabled",
                },
            }


def test_embeddings_and_reranker(settings):
    embeddings = EmbeddingClient(settings)
    vec = embeddings.embed("生鲜水果")
    assert len(vec) == 64 and vec == embeddings.embed("生鲜水果")
    assert sum(x * x for x in vec) == pytest.approx(1)
    settings.embedding_dimensions = 2
    settings.embedding_provider = "openai_compatible"
    settings.llm_api_key = SecretStr(secrets.token_urlsafe())
    settings.llm_base_url = "https://example.invalid/v1/"
    settings.rerank_api_key = settings.llm_api_key
    settings.rerank_url = settings.llm_base_url

    def mock(req):
        assert (
            req.headers["Authorization"]
            == "Bearer " + settings.llm_api_key.get_secret_value()
        )
        body = json.loads(req.content)
        if req.url.path == "/v1/embeddings":
            assert body["input"] == ["a", "b"] and body["dimensions"] == 2
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"index": 1, "embedding": [0, 1]},
                        {"index": 0, "embedding": [1, 0]},
                    ]
                },
            )
        assert req.url.path == "/v1/rerank" and body["top_n"] == 1
        assert body["documents"] == [c.text for c in CORPUS[:2]]
        return httpx.Response(200, json={"results": [{"index": 1}]})

    transport = httpx.MockTransport(mock)
    assert EmbeddingClient(settings, transport).embed_many(["a", "b"]) == [
        [1, 0],
        [0, 1],
    ]
    ranker = Reranker(settings, transport)
    assert ranker.rrf(CORPUS[:3], CORPUS[1:3])[0] == CORPUS[1]
    assert ranker.rerank("q", CORPUS[:2], 1) == CORPUS[:1]
    settings.rerank_provider = "api"
    assert ranker.rerank("q", CORPUS[:2], 1) == CORPUS[1:2]
    bad = Reranker(settings, httpx.MockTransport(lambda req: httpx.Response(500)))
    assert bad.rerank("q", CORPUS[:2], 1) == CORPUS[:1]


def test_policy_admin_ingestion_and_expiry(settings):
    settings.admin_token = SecretStr(secrets.token_urlsafe())
    with TestClient(create_app(settings)) as client:
        record = {
            "id": "new",
            "category": "test",
            "text": "专属海岛邮轮取消航次",
            "effective_date": "2025-01-01",
            "end_date": "2027-01-01",
        }
        for path in ("/api/policies", "/api/policies/search?q=test"):
            assert client.get(path).status_code == 403
        assert client.post("/api/policies", json=record).status_code == 403
        client.headers["Authorization"] = (
            "Bearer " + settings.admin_token.get_secret_value()
        )
        assert client.post("/api/policies", json=record).json() == record
        params = {"q": record["text"], "as_of": "2026-02-01", "k": 1}
        assert client.get("/api/policies/search", params=params).json() == [record]
        assert record not in client.get("/api/policies?as_of=2027-01-01").json()
        assert record in client.get("/api/policies?active_only=false").json()
        assert (
            client.post(
                "/api/policies", json=dict(record, end_date="2024-01-01")
            ).status_code
            == 422
        )
        edited = dict(record, text="海岛航次延误")
        assert client.post("/api/policies", json=[edited]).json() == [edited]
        all_rows = client.get("/api/policies?active_only=false").json()
        assert edited in all_rows and len(all_rows) == len(CORPUS) + 1


def test_policy_fallback_is_explicit_and_read_only(settings):
    settings.vector_store = "milvus"
    with patch("app.rag.service.MilvusPolicyStore", side_effect=ConnectionError):
        with pytest.raises(ConnectionError):
            PolicyRAGService(settings)
        settings.vector_allow_fallback = True
        with TestClient(create_app(settings)) as client:
            assert (
                "fallback"
                in client.get("/api/health").json()["components"]["vector_store"]
            )
            assert client.app.state.service.rag.search(
                "生鲜水果"
            ) == PolicyHybridRAG().search("生鲜水果")
            assert (
                client.post(
                    "/api/policies",
                    json={"id": "a", "text": "x", "effective_date": "2025-01-01"},
                ).status_code
                == 503
            )


def test_pgvector_statements_bound_and_filtered(settings):
    engine = MagicMock()
    db = engine.begin.return_value.__enter__.return_value
    db.scalar.return_value = 64
    read = engine.connect.return_value.__enter__.return_value
    read.execute.return_value = [("abc", "x", date(2025, 1, 1), None, "general")]
    store = PgVectorPolicyStore(engine, EmbeddingClient(settings), Reranker(settings))
    store.upsert_clauses(CORPUS[:2])
    ddl = " ".join(str(call.args[0]) for call in db.execute.call_args_list)
    assert "CREATE EXTENSION IF NOT EXISTS vector" in ddl and "vector(64)" in ddl
    assert "USING hnsw (embedding vector_cosine_ops)" in ddl and "ON CONFLICT" in ddl
    assert len(db.execute.call_args.args[1]) == 2
    assert store.search("sample query", as_of="2026-01-01")[0].id == "abc"
    dense, sparse = read.execute.call_args_list
    assert "<=>" in str(dense.args[0]) and "ts_rank_cd" in str(sparse.args[0])
    for call in (dense, sparse):
        sql, params = call.args
        assert (
            "effective_date <= :day AND (end_date IS NULL OR end_date > :day)"
            in str(sql)
        )
        assert "sample query" not in str(sql) and params["day"] == date(2026, 1, 1)


if os.getenv("DISPUTEFLOW_TEST_PG_URL"):

    def test_real_pg16_store(settings):
        engine = create_engine(os.environ["DISPUTEFLOW_TEST_PG_URL"])
        schema = "policy_test_" + secrets.token_hex(6)
        with engine.begin() as db:
            assert db.scalar(text("SHOW server_version")).startswith("16.")
            db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            db.execute(text(f"CREATE SCHEMA {schema}"))
            db.execute(text(f"SET search_path TO {schema}, public"))
        try:
            settings.vector_store = "pgvector"
            rag = PolicyRAGService(settings, engine)
            assert len(rag.corpus) == len(CORPUS)
            assert rag.search("生鲜水果腐坏", as_of="2024-12-31")[0].id == "FRESH-v1"
            assert rag.search("生鲜水果腐坏", as_of="2025-01-01")[0].id == "FRESH-v2"
            doc = PolicyClause(
                "pg", "邮轮取消航次", date(2026, 1, 1), date(2026, 2, 1), "travel"
            )
            rag.upsert_clauses([doc])
            assert rag.search(doc.text, as_of=doc.effective_date, k=1) == [doc]
            assert doc not in rag.search(doc.text, as_of=doc.end, k=50)
            assert doc in rag.search(doc.text, as_of=doc.end, k=50, active_only=False)
        finally:
            with engine.begin() as db:
                db.execute(text(f"DROP SCHEMA {schema} CASCADE"))
            engine.dispose()


def test_milvus_schema_upsert_and_filter(settings):
    client = MagicMock()
    client.has_collection.return_value = False
    store = MilvusPolicyStore(
        settings, EmbeddingClient(settings), Reranker(settings), client
    )
    assert client.create_schema.return_value.add_field.call_count == 6
    client.prepare_index_params.return_value.add_index.assert_called_once_with(
        field_name="embedding", index_type="AUTOINDEX", metric_type="COSINE"
    )
    store.upsert_clauses(CORPUS[:2])
    rows = client.upsert.call_args.kwargs["data"]
    assert len(rows[0]["embedding"]) == 64 and rows[0]["end_date_int"] == 0
    client.search.return_value = [[{"id": rows[0]["id"], "entity": rows[0]}]]
    client.query_iterator.return_value.next.side_effect = [rows, []]
    assert store.search("水果腐坏", as_of="2026-01-02")[0].id == "FRESH-v2"
    for call in (client.search, client.query_iterator):
        assert call.call_args.kwargs["filter"] == (
            "effective_date_int <= 20260102 and (end_date_int == 0 or end_date_int > 20260102)"
        )
    client.query_iterator.return_value.close.assert_called_once()
    store.close()


def test_redis_lock_notify_and_rate_limit(settings):
    settings.redis_url = "redis://example.invalid"
    with patch("redis.Redis.from_url") as connect:
        bus = RedisCoordinationBus(settings)
    redis = connect.return_value
    redis.set.side_effect = [False, True]
    with bus.case_lock("x"), bus.case_lock("x"):
        assert redis.set.call_count == 2
        assert redis.set.call_args.kwargs == {"nx": True, "px": 15000}
        lock_key, token = redis.set.call_args.args
        redis.eval.assert_not_called()
    script, keys, key, owner = redis.eval.call_args.args
    assert (keys, key, owner) == (1, lock_key, token)
    assert (
        "redis.call('get', KEYS[1]) == ARGV[1]" in script
        and "redis.call('del'" in script
    )
    bus.publish_case_event("x", 19)
    redis.publish.assert_called_once_with("disputeflow:events:x", "19")
    sub = bus.subscribe("x")
    sub.subscribe.assert_called_once_with("disputeflow:events:x")
    redis.eval.side_effect = [1, 2]
    assert bus.check_rate_limit("x", 1, 10)
    assert not bus.check_rate_limit("x", 1, 10)
    bus.close()


def test_notify_only_committed_events(service, cid):
    observed = []

    def check(case_id, event_id):
        with service.sessions() as db:
            assert db.get(StreamEvent, event_id).case_id == case_id
            observed.append(event_id)

    service.bus.publish_case_event = check
    with pytest.raises(RuntimeError), service.write(cid) as (db, case):
        emit(db, case, "STEP_STARTED", {})
        db.flush()
        raise RuntimeError
    assert observed == []
    with service.write(cid) as (db, case):
        emit(db, case, "STEP_STARTED", {})
    assert observed == [replay(service.sessions, cid, A.ADMIN_AUDIT)[-1].id]


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnect", [True, False])
async def test_redis_wakeup_always_replays_sql(service, cid, disconnect):
    after = replay(service.sessions, cid, A.ADMIN_AUDIT)[-1].id
    bus = MagicMock()
    sub = bus.subscribe.return_value

    def wake(timeout):
        with service.write(cid) as (db, case):
            emit(db, case, "STEP_STARTED", {"text": "hidden"}, A.MERCHANT_PRIVATE)
            emit(db, case, "STEP_FINISHED", {"text": "visible"}, A.BUYER_PRIVATE)
        if disconnect:
            raise ConnectionError
        return {"data": "untrusted notification"}

    sub.get_message.side_effect = wake
    gen = stream(service.sessions, cid, A.BUYER_PRIVATE, after, True, bus)
    try:
        frame = await asyncio.wait_for(anext(gen), timeout=2)
        assert "visible" in frame and "hidden" not in frame and "untrusted" not in frame
        assert f"id: {after + 2}" in frame
    finally:
        await gen.aclose()
    sub.close.assert_called_once()


def test_outbox_transaction_confirm_and_retry(service, cid, approved):
    from app.infra.mq import enqueue

    with pytest.raises(RuntimeError), service.write(cid) as (db, case):
        enqueue(db, case, "rolled.back")
        db.flush()
        raise RuntimeError
    result = service.execute(cid, "pay", approved)
    assert result == service.execute(cid, "pay", approved)
    request = {k: result[k] for k in ("action_id", "fencing_token")}
    service.execute(cid, "reverse", request, True)
    service.execute(cid, "reverse", request, True)
    with service.sessions() as db:
        rows = list(db.scalars(select(OutboxEvent).order_by(OutboxEvent.id)))
        assert [r.routing_key for r in rows] == [
            "case.evidence.uploaded",
            "case.evidence.uploaded",
            "case.frozen",
            "case.adjudicated",
            "case.settlement.executed",
            "case.settlement.compensated",
        ]
        assert all(r.status == "PENDING" and not r.attempts for r in rows)
    assert service.relay.relay_once() == 0
    service.settings.rabbitmq_url = "amqp://example.invalid"
    relay = RabbitMQOutboxRelay(service.settings, service.sessions)
    with patch("pika.BlockingConnection") as connect:
        channel = connect.return_value.channel.return_value
        channel.basic_publish.side_effect = RuntimeError("nack")
        assert relay.relay_once() == 0
        with service.sessions() as db:
            failed = db.get(OutboxEvent, rows[0].id)
            assert (
                failed.status == "FAILED"
                and failed.attempts == 1
                and failed.published_at is None
            )
        channel.basic_publish.side_effect = None
        assert relay.relay_once() == len(rows)
        assert relay.relay_once() == 0
        assert channel.confirm_delivery.call_count == 2
        for exchange in ("disputeflow.events", "disputeflow.dlx"):
            channel.exchange_declare.assert_any_call(
                exchange=exchange, exchange_type="topic", durable=True
            )
        channel.queue_declare.assert_any_call(queue="disputeflow.dlq", durable=True)
        for queue in (
            "disputeflow.evidence.processing",
            "disputeflow.settlement.notifications",
        ):
            channel.queue_declare.assert_any_call(
                queue=queue,
                durable=True,
                arguments={"x-dead-letter-exchange": "disputeflow.dlx"},
            )
        for call in channel.basic_publish.call_args_list:
            params = call.kwargs
            assert params["mandatory"] and params["properties"].delivery_mode == 2
            assert (
                params["properties"].message_id
                and json.loads(params["body"])["case_id"] == cid
            )
    with service.sessions() as db:
        assert all(
            r.status == "PUBLISHED" and r.published_at
            for r in db.scalars(select(OutboxEvent))
        )


def test_litellm_vlm_and_provider_usage(settings, monkeypatch):
    settings.offline = False
    settings.llm_provider_mode = "litellm"
    settings.llm_api_key = SecretStr(secrets.token_urlsafe())
    settings.llm_fallback_models = ["fallback"]
    settings.vlm_enabled = True
    settings.vlm_model = "vision"
    completion = MagicMock()
    monkeypatch.setitem(sys.modules, "litellm", SimpleNamespace(completion=completion))
    svc = DisputeOrchestrationService(settings)
    try:
        completion.return_value.model_dump.return_value = {
            "choices": [{"message": {"content": '{"reply":"ok"}'}}],
            "usage": {
                "prompt_tokens": 31,
                "prompt_tokens_details": {"cached_tokens": 11},
            },
        }
        traces = []
        assert svc.gateway.call("intake", {}, {}, traces)["reply"] == "ok"
        assert traces[0]["attributes"]["prompt_cache_miss_tokens"] == 20
        kwargs = completion.call_args.kwargs
        assert (
            kwargs["fallbacks"] == ["openai/fallback"]
            and kwargs["custom_llm_provider"] == "openai"
            and kwargs["drop_params"] is True
            and kwargs["timeout"] == settings.timeout_seconds
        )
        assert kwargs["api_base"] == settings.llm_base_url
        assert kwargs["api_key"] == settings.llm_api_key.get_secret_value()
        assert kwargs["response_format"] == {"type": "json_object"}
        completion.return_value = {
            "choices": [{"message": {"content": '{"amount":25,"tracking":"AA12345"}'}}]
        }
        image = png()
        result = svc.parser.parse(image, "photo.png", "image/png")
        assert "tracking: AA12345" in result["text"] and "amount: 25" in result["text"]
        kwargs = completion.call_args.kwargs
        assert kwargs["model"] == "vision"
        assert kwargs["custom_llm_provider"] == "openai"
        assert kwargs["fallbacks"] == ["openai/fallback"]
        assert kwargs["drop_params"] is True
        assert settings.llm_fallback_models == ["fallback"]
        image_url = kwargs["messages"][0]["content"][1]["image_url"]["url"]
        assert image_url == "data:image/png;base64," + base64.b64encode(image).decode()
    finally:
        svc.close()
    settings.offline = True
    assert ModelGateway(settings).describe_image(png(), "image/png") == ""
    assert completion.call_count == 2


def test_mock_transport_takes_precedence_over_litellm(settings):
    settings.offline = False
    settings.llm_provider_mode = "litellm"
    settings.llm_api_key = SecretStr(secrets.token_urlsafe())
    transport = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": '{"reply":"mock"}'}}],
                "usage": {"prompt_cache_hit_tokens": 9},
            },
        )
    )
    gw = ModelGateway(settings, transport)
    traces = []
    assert gw.call("intake", {}, {}, traces) == {"reply": "mock"}
    assert traces[0]["attributes"]["prompt_cache_hit_tokens"] == 9
    gw.close()


def test_minio_credentials_and_integrity(monkeypatch):
    for name in ("DISPUTEFLOW_S3_ACCESS_KEY", "DISPUTEFLOW_S3_SECRET_KEY"):
        monkeypatch.delenv(name, raising=False)
    key, secret = secrets.token_urlsafe(), secrets.token_urlsafe()
    monkeypatch.setenv("MINIO_ROOT_USER", key)
    monkeypatch.setenv("MINIO_ROOT_PASSWORD", secret)
    s = Settings()
    with patch("boto3.client") as factory:
        store = S3MinioStore("http://minio:9000", s.s3_access_key, s.s3_secret_key)
        kwargs = factory.call_args.kwargs
        assert (
            kwargs["aws_access_key_id"] == key
            and kwargs["aws_secret_access_key"] == secret
        )
        assert kwargs["config"].s3 == {"addressing_style": "path"}
        assert kwargs["config"].retries == {"max_attempts": 3}
        path = store.put("raw-evidence", b"sample")
        store.client.put_object.assert_called_once_with(
            Bucket="raw-evidence", Key=path.split("/")[1], Body=b"sample"
        )
        body = MagicMock()
        body.read.side_effect = [b"sample", b"changed"]
        store.client.get_object.return_value = {"Body": body}
        assert store.get(path) == b"sample"
        with pytest.raises(OSError):
            store.get(path)
        with pytest.raises(ValueError):
            S3MinioStore(None, key, None)


@pytest.mark.parametrize("langfuse", [False, True])
def test_otel_export_sanitization(settings, langfuse, request):
    request.addfinalizer(tracing.shutdown_tracing)
    settings.otlp_endpoint = "https://example.invalid/v1/traces"
    endpoint = settings.otlp_endpoint
    headers = {}
    if langfuse:
        pub, priv = secrets.token_urlsafe(), secrets.token_urlsafe()
        settings.langfuse_url = "https://example.invalid/"
        settings.langfuse_public_key, settings.langfuse_secret_key = (
            SecretStr(pub),
            SecretStr(priv),
        )
        endpoint = "https://example.invalid/api/public/otel/v1/traces"
        headers["Authorization"] = (
            "Basic " + base64.b64encode(f"{pub}:{priv}".encode()).decode()
        )
    spans = [
        TraceSpan(
            name="draft",
            attributes={
                "latency_ms": 3.25,
                "success": True,
                "prompt_cache_hit_tokens": "PRIVATE_NOTE",
                "evidence": "PRIVATE_NOTE",
                "prefix_hash": "PRIVATE_NOTE",
                "model_profile": "PRIVATE_NOTE",
            },
        ),
        TraceSpan(name="PRIVATE_NOTE", attributes={"latency_ms": 4}),
    ]
    with patch.object(tracing, "OTLPSpanExporter") as exporter:
        tracing.export(settings, spans)
        exporter.assert_called_once_with(endpoint=endpoint, headers=headers, timeout=2)
        exporter.return_value.export.assert_called_once()
        (span,) = exporter.return_value.export.call_args.args[0]
        assert span.resource.attributes["service.name"] == "disputeflow-agent"
        assert span.name == "draft" and dict(span.attributes) == {
            "latency_ms": 3.25,
            "success": True,
        }
        assert span.end_time - span.start_time == 3250000
        assert "PRIVATE_NOTE" not in span.to_json()


def test_otel_reuses_provider_by_endpoint_and_auth_until_close(settings):
    svc = DisputeOrchestrationService(settings)
    settings.otlp_endpoint = "https://one.invalid/v1/traces"
    records = [TraceSpan(name="draft", attributes={"latency_ms": 1})]
    exporters = [MagicMock() for _ in range(4)]
    with patch.object(tracing, "OTLPSpanExporter", side_effect=exporters) as factory:
        try:
            with ThreadPoolExecutor(4) as pool:
                list(pool.map(lambda _: tracing.export(settings, records), range(8)))
            assert factory.call_count == 1 and exporters[0].export.call_count == 8
            settings.otlp_endpoint = "https://two.invalid/api/public/otel/v1/traces"
            tracing.export(settings, records)
            settings.langfuse_url = "https://two.invalid"
            settings.langfuse_public_key = SecretStr("public")
            for secret in ("first", "second", "first"):
                settings.langfuse_secret_key = SecretStr(secret)
                tracing.export(settings, records)
            assert factory.call_count == 4
            assert [e.export.call_count for e in exporters] == [8, 1, 2, 1]
            assert all(not e.shutdown.called for e in exporters)
        finally:
            svc.close()
    tracing.shutdown_tracing()
    for e in exporters:
        e.shutdown.assert_called_once_with()


def test_otel_preserves_call_times_through_sql_and_export(service):
    before = time.time_ns()
    cid = service.seed_demo()["id"]
    service.freeze(cid)
    service.adjudicate(cid)
    after = time.time_ns()
    with service.sessions() as db:
        spans = list(db.scalars(select(TraceSpan).order_by(TraceSpan.id)))
    assert {s.name for s in spans} == {"intake", "verification", "draft", "critic"}
    service.settings.otlp_endpoint = "https://trace.invalid/v1/traces"
    with patch.object(tracing, "OTLPSpanExporter") as exporter:
        tracing.export(service.settings, spans)
        calls = exporter.return_value.export.call_args_list
        assert len(calls) == len(spans)
        for record, call in zip(spans, calls, strict=True):
            (sent,) = call.args[0]
            attrs = record.attributes
            assert before <= attrs["start_time_ns"] <= attrs["end_time_ns"] <= after
            assert sent.start_time == attrs["start_time_ns"]
            assert sent.end_time == attrs["end_time_ns"]
            assert sent.attributes["latency_ms"] == attrs["latency_ms"] >= 0
            before = sent.end_time


@pytest.mark.parametrize("driver", ["psycopg", "psycopg2"])
def test_checkpoint_driver_removed(settings, driver):
    settings.checkpoint_url = f"postgresql+{driver}://postgres:5432/disputeflow"
    with patch(
        "langgraph.checkpoint.postgres.PostgresSaver.from_conn_string"
    ) as connect:
        with checkpoint_saver(settings) as saver:
            saver.setup.assert_called_once()
        connect.assert_called_once_with("postgresql://postgres:5432/disputeflow")


def test_compose_stack_and_proxy():
    raw = (ROOT / "docker-compose.yml").read_text()
    config = yaml.safe_load(raw)
    services = config["services"]
    assert config["name"] == "disputeflow" and "devflow" not in raw
    assert not re.search(r"\$\{[A-Z_]+(?!:-)[}?]", raw)
    assert {s for s, v in services.items() if "profiles" not in v} == {
        "postgres",
        "redis",
        "rabbitmq",
        "minio",
        "buckets",
        "backend",
        "frontend",
    }
    for profile, expected in {
        "milvus": {"etcd", "milvus"},
        "langfuse": {"clickhouse", "langfuse", "langfuse-worker"},
        "litellm": {"litellm"},
    }.items():
        assert {
            s for s, v in services.items() if profile in v.get("profiles", [])
        } == expected
    # Check published defaults after resolving the host port expressions.
    defaults = yaml.safe_load(re.sub(r"\$\{\w+_PORT:-(\d+)\}", r"\1", raw))["services"]
    for name, port in {
        "backend": "8020:8020",
        "frontend": "5173:80",
        "rabbitmq": "5672:5672",
        "langfuse": "3000:3000",
        "litellm": "4000:4000",
    }.items():
        assert any(p.endswith(port) for p in defaults[name]["ports"])
    assert any(p.endswith("15672:15672") for p in defaults["rabbitmq"]["ports"])
    assert services["postgres"]["image"] == "pgvector/pgvector:pg16"
    for service in services.values():
        for mount in service.get("volumes", []):
            if mount.startswith("./"):
                assert (ROOT / mount.split(":")[0]).is_file()
        if "build" in service:
            assert (ROOT / service["build"] / "Dockerfile").is_file()
    assert (
        "CREATE EXTENSION IF NOT EXISTS vector"
        in (ROOT / "scripts/init_pgvector.sql").read_text()
    )
    redis = " ".join(services["redis"]["command"])
    assert 'if [ -n "$$REDIS_PASSWORD" ]' in redis
    assert (
        '--requirepass "$$REDIS_PASSWORD"' in redis and '--requirepass ""' not in redis
    )
    backend = services["backend"]
    for name in ("postgres", "rabbitmq", "redis"):
        assert backend["depends_on"][name]["condition"] == "service_healthy"
        assert services[name]["healthcheck"]["test"]
    assert (
        backend["depends_on"]["buckets"]["condition"]
        == "service_completed_successfully"
    )
    env = backend["environment"]
    for variable, host in (
        ("DATABASE_URL", "postgres:5432"),
        ("CHECKPOINT_URL", "postgres:5432"),
        ("REDIS_URL", "redis:6379"),
        ("RABBITMQ_URL", "rabbitmq:5672"),
        ("S3_ENDPOINT", "minio:9000"),
        ("MILVUS_URI", "milvus:19530"),
    ):
        assert host in env["DISPUTEFLOW_" + variable]
    assert env["DISPUTEFLOW_VECTOR_STORE"].endswith(":-pgvector}")
    assert env["DISPUTEFLOW_LLM_PROVIDER_MODE"].endswith(":-litellm}")
    nginx = (ROOT / "frontend/nginx.conf").read_text()
    for directive in (
        "proxy_buffering off;",
        "proxy_cache off;",
        "proxy_read_timeout 3600s;",
        "proxy_http_version 1.1;",
        'proxy_set_header Connection "";',
        "http://backend:8020",
    ):
        assert directive in nginx


def test_dashscope_rerank_request(settings):
    settings.rerank_provider = "api"
    settings.rerank_url = (
        "https://example.invalid/services/rerank/text-rerank/text-rerank"
    )

    def respond(request):
        data = json.loads(request.content)
        assert str(request.url) == settings.rerank_url
        assert data["input"]["query"] == "sample"
        assert data["parameters"]["top_n"] == 1
        return httpx.Response(200, json={"output": {"results": [{"index": 1}]}})

    ranker = Reranker(settings, httpx.MockTransport(respond))
    assert ranker.rerank("sample", CORPUS[:2], 1) == CORPUS[1:2]


def test_compose_defaults_parse_as_backend_settings(monkeypatch):
    with (ROOT / "docker-compose.yml").open() as source:
        env = yaml.safe_load(source)["services"]["backend"]["environment"]
    example = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.example").read_text().splitlines()
        if line and not line.startswith("#")
    )
    for values in ({}, example):
        for key, value in env.items():
            resolved = re.sub(
                r"\$\{([A-Z_0-9]+):-(.*?)\}",
                lambda m, values=values: values.get(m[1]) or m[2],
                value,
            )
            assert "$" not in resolved
            monkeypatch.setenv(key, resolved)
        s = Settings()
        assert s.store == "s3" and s.s3_access_key and s.s3_secret_key
        assert s.vector_store == "pgvector" and s.embedding_dimensions == 1536
        assert (
            s.is_offline
            and s.llm_provider_mode == "litellm"
            and not s.llm_fallback_models
        )
        assert s.redis_url and s.rabbitmq_url and s.database_url == s.checkpoint_url
