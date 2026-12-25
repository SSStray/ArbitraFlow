from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]


def test_minio_readiness_and_bucket_init():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    server, buckets = services["minio"], services["buckets"]
    assert (
        server["image"]
        == buckets["image"]
        == ("coollabsio/minio:RELEASE.2025-10-15T17-29-55Z")
    )
    assert server["healthcheck"] == {
        "test": ["CMD", "mc", "ready", "local"],
        "interval": "5s",
        "timeout": "4s",
        "retries": 20,
    }
    assert buckets["depends_on"]["minio"]["condition"] == "service_healthy"
    assert buckets["environment"] == server["environment"]
    shell, flags, script = buckets["entrypoint"]
    assert (shell, flags) == ("/bin/sh", "-ec")
    assert "until" not in script and "while" not in script
    assert "mc alias set local http://minio:9000" in script
    assert "mc mb --ignore-existing" in script
    for name in ("raw-evidence", "redacted-evidence", "langfuse", "milvus"):
        assert "local/" + name in script


def test_host_ports_and_browser_endpoints():
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    example = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.example").read_text().splitlines()
        if line and not line.startswith("#")
    )
    readme = (ROOT / "README.md").read_text()
    ports = [
        ("postgres", "POSTGRES_PORT", 5432, 5432),
        ("rabbitmq", "RABBITMQ_PORT", 5672, 5672),
        ("rabbitmq", "RABBITMQ_UI_PORT", 15672, 15672),
        ("minio", "MINIO_PORT", 9000, 9000),
        ("minio", "MINIO_CONSOLE_PORT", 9001, 9001),
        ("backend", "BACKEND_PORT", 8020, 8020),
        ("frontend", "FRONTEND_PORT", 5173, 80),
        ("langfuse", "LANGFUSE_PORT", 3000, 3000),
        ("milvus", "MILVUS_PORT", 19530, 19530),
        ("litellm", "LITELLM_PORT", 4000, 4000),
    ]
    assert sum(len(s.get("ports", [])) for s in services.values()) == len(ports)
    for service, var, default, target in ports:
        host = "${" + var + ":-" + str(default) + "}"
        assert f"127.0.0.1:{host}:{target}" in services[service]["ports"]
        assert example[var] == str(default) and var in readme
    for service in ("langfuse", "langfuse-worker"):
        env = services[service]["environment"]
        assert env["LANGFUSE_S3_MEDIA_UPLOAD_ENDPOINT"] == (
            "${LANGFUSE_S3_MEDIA_UPLOAD_ENDPOINT:-http://localhost:9000}"
        )
        assert env["LANGFUSE_S3_EVENT_UPLOAD_ENDPOINT"] == "http://minio:9000"
        assert env["NEXTAUTH_URL"] == "http://localhost:${LANGFUSE_PORT:-3000}"
    assert example["LANGFUSE_S3_MEDIA_UPLOAD_ENDPOINT"] == "http://localhost:9000"
    proxy = next(line for line in readme.splitlines() if "| **LiteLLM Proxy** |" in line)
    assert "ARBITRAFLOW_OFFLINE=false" in proxy


def test_frontend_healthcheck_and_publication_exclusions():
    runtime = (ROOT / "frontend/Dockerfile").read_text().rsplit("FROM ", 1)[-1]
    assert (
        "HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 "
        'CMD ["wget", "-qO-", "http://127.0.0.1/"]'
    ) in runtime
    assert {
        "resume/",
        ".serena/",
        "target/",
        ".live_cache*",
        ".swrbench_cache/",
        "/dist/",
    } <= set((ROOT / ".gitignore").read_text().splitlines())
