"""Allowlisted SQL and OpenTelemetry traces. Never serialize arbitrary model or user fields."""

import base64
import logging
import math
import re
import time
from threading import Lock

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor

from app.db.models import TraceSpan

NUMERIC = {
    "latency_ms",
    "start_time_ns",
    "end_time_ns",
    "prompt_cache_hit_tokens",
    "prompt_cache_miss_tokens",
    "completion_tokens",
    "retries",
    "prefix_cache_eligible",
    "success",
    "compacted_turns",
    "recent_turns",
    "context_chars",
    "context_budget_chars",
}

_providers: dict[tuple[str, str], TracerProvider] = {}
_provider_lock = Lock()


def timing(start, start_time_ns):
    end_time_ns = time.time_ns()
    elapsed = time.perf_counter() - start
    if start_time_ns is None:
        # Older callers supply only a monotonic start reading.
        start_time_ns = end_time_ns - round(elapsed * 1e9)
    return {
        "start_time_ns": start_time_ns,
        "end_time_ns": end_time_ns,
        "latency_ms": round(elapsed * 1000, 2),
    }


def span(name, prompt, profile, usage, start, ok, retries, *, start_time_ns=None):
    times = timing(start, start_time_ns)
    details = usage.get("prompt_tokens_details") or {}
    hit = usage.get("prompt_cache_hit_tokens")
    if hit is None:
        hit = details.get("cached_tokens") or usage.get("cached_tokens") or 0
    miss = usage.get(
        "prompt_cache_miss_tokens", max(0, (usage.get("prompt_tokens") or 0) - hit)
    )
    return {
        "name": name,
        "attributes": {
            "prefix_hash": prompt.prefix_hash,
            "prefix_cache_eligible": True,
            "model_profile": profile,
            **times,
            "prompt_cache_hit_tokens": hit,
            "prompt_cache_miss_tokens": miss or 0,
            "retries": retries,
            "completion_tokens": usage.get("completion_tokens") or 0,
            "success": ok,
        },
    }


NAMES = {"draft", "critic", "intake", "verification"}


def sanitized(a):
    attrs = {
        k: v
        for k, v in a.items()
        if k in NUMERIC and type(v) in (bool, int, float) and math.isfinite(v)
    }
    prefix = a.get("prefix_hash")
    if isinstance(prefix, str) and re.fullmatch("[0-9a-f]{64}", prefix):
        attrs["prefix_hash"] = prefix
    if a.get("model_profile") in ("offline", "fast", "strong"):
        attrs["model_profile"] = a["model_profile"]
    return attrs


def persist(session, case_id, records):
    for record in records:
        if record["name"] in NAMES:
            session.add(
                TraceSpan(
                    case_id=case_id,
                    name=record["name"],
                    attributes=sanitized(record["attributes"]),
                )
            )


def _provider(endpoint, auth_header):
    key = (endpoint, auth_header)
    with _provider_lock:
        if key not in _providers:
            headers = {"Authorization": auth_header} if auth_header else {}
            exporter = OTLPSpanExporter(endpoint=endpoint, headers=headers, timeout=2)
            provider = TracerProvider(
                resource=Resource.create({"service.name": "arbitraflow"}),
                shutdown_on_exit=False,
            )
            provider.add_span_processor(SimpleSpanProcessor(exporter))
            _providers[key] = provider
        return _providers[key]


def shutdown_tracing():
    with _provider_lock:
        providers = list(_providers.values())
        _providers.clear()
    for provider in providers:
        try:
            provider.shutdown()
        except Exception as exc:  # noqa: BLE001 - keep closing other exporters
            logging.getLogger(__name__).warning(
                "Trace shutdown failed (%s)", type(exc).__name__
            )


def export(settings, spans):
    endpoint = settings.otlp_endpoint
    auth_header = ""
    if (
        settings.langfuse_url
        and settings.langfuse_public_key
        and settings.langfuse_secret_key
    ):
        endpoint = settings.langfuse_url.rstrip("/") + "/api/public/otel/v1/traces"
        credentials = (
            settings.langfuse_public_key.get_secret_value()
            + ":"
            + settings.langfuse_secret_key.get_secret_value()
        )
        auth_header = "Basic " + base64.b64encode(credentials.encode()).decode()
    if not endpoint or not spans:
        return
    try:
        tracer = _provider(endpoint, auth_header).get_tracer("arbitraflow")
        parent = Context()
        for item in spans:
            if item.name not in NAMES:
                continue
            attrs = sanitized(item.attributes)
            start = attrs.pop("start_time_ns", None)
            end = attrs.pop("end_time_ns", None)
            if type(start) is not int or type(end) is not int or not 0 < start <= end:
                # Older persisted spans only have a duration.
                end = time.time_ns()
                start = end - int(max(0, attrs.get("latency_ms", 0)) * 1e6)
            current = tracer.start_span(
                item.name, context=parent, attributes=attrs, start_time=start
            )
            current.end(end_time=end)
            parent = trace.set_span_in_context(current, parent)
    except Exception as exc:  # noqa: BLE001 - telemetry must not invalidate a committed action
        logging.getLogger(__name__).warning(
            "Trace export failed (%s)", type(exc).__name__
        )
