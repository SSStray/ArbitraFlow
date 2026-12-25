# ArbitraFlow

> **Privacy-isolated multi-party dispute adjudication & idempotent settlement Agent** powered by LangGraph, RFC 8785 canonical dossiers, and LinUCB critic routing.

[![License: MIT](https://img.shields.io/badge/License-MIT-1f2937?style=flat-square)](LICENSE)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-2563eb?style=flat-square)](backend/pyproject.toml)
[![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-0f766e?style=flat-square)](backend/app/workflows/graphs.py)
[![FastMCP](https://img.shields.io/badge/Protocol-FastMCP-7c3aed?style=flat-square)](backend/app/mcp/server.py)
[![React 18 · Vite](https://img.shields.io/badge/Workbench-React%2018%20%C2%B7%20Vite-0284c7?style=flat-square)](frontend/package.json)
[![PostgreSQL · pgvector](https://img.shields.io/badge/Storage-PostgreSQL%20%C2%B7%20pgvector-334155?style=flat-square)](docker-compose.yml)

[Capabilities](#core-capabilities) · [Architecture](#architecture) · [Workflow & State Machine](#verification--adjudication-pipeline) · [Project Structure](#project-structure) · [Quick Start](#quick-start) · [MCP Server](#official-mcp-server) · [Benchmarks](#evaluation-summary) · [Docs](#documentation)

---

**ArbitraFlow** (`disputeflow-agent`) helps an operator investigate an e-commerce fulfillment dispute, compare evidence across two isolated private rooms, and review an AI-proposed settlement in a Chinese-language React workbench. Every settlement requires explicit human approval bound to the exact draft hash and fencing token before execution.

> [!NOTE]
> **Simulation boundary:** All settlements execute against a local receipt simulator — **no real funds move**, and all bundled policies and disputes are synthetic.

## Core Capabilities

- **Dual-Room Privacy Isolation (`ContextLens`)** — Buyer (`BUYER_PRIVATE`) and merchant (`MERCHANT_PRIVATE`) rooms use scoped party tokens, separate raw/redacted MinIO buckets, and allowlisted JSON projections so raw images, EXIF metadata, PDF text, and private transcripts stay out of shared dossiers.
- **Parallel Verification & Immutable RFC 8785 Dossier** — Three isolated LangGraph branches (logistics/order verifier, artifact verifier, temporal policy retriever) converge via a deterministic reducer into an immutable `FrozenDossier` sealed with a SHA-256 RFC 8785 canonical digest.
- **Verifiable Proposal Guardrails & LinUCB Critic Routing** — `VerifiableRewardValidator` enforces schema, authorized evidence/clause refs, refund caps, and privacy rules (with one repair attempt before failing closed). A **LinUCB contextual bandit** dynamically routes uncertain or high-risk cases through an independent **Adversarial Critic** (`DraftV1 -> CriticReport -> DraftV2`).
- **Fencing-Token Human Review & Idempotent Settlement** — Resumable LangGraph `interrupt` pauses at `HUMAN_REVIEW`; approvals bind `draft_hash` + monotonic `fencing_token` + `Idempotency-Key`, expire automatically after 900s if unexecuted, and support single-use compensation.
- **Temporal Hybrid RAG, Scoped FastMCP & Sanitized OTel** — `as_of` versioned policy retrieval combines `pgvector` (or optional `Milvus`) cosine similarity with lexical/BM25 RRF and optional API reranking, exposed via official **FastMCP** (`stdio` and `/mcp`) with sanitized OpenTelemetry tracing.

## Architecture

```mermaid
flowchart TB
    classDef client fill:#eef2ff,stroke:#4f46e5,color:#1e1b4b,stroke-width:1.5px
    classDef runtime fill:#eff6ff,stroke:#2563eb,color:#1e3a8a,stroke-width:1.5px
    classDef safety fill:#ecfdf5,stroke:#059669,color:#064e3b,stroke-width:1.5px
    classDef data fill:#f8fafc,stroke:#475569,color:#0f172a,stroke-width:1.5px
    classDef obs fill:#fefce8,stroke:#ca8a04,color:#713f12,stroke-width:1.5px

    subgraph EDGE["Client & Edge"]
        direction LR
        UI["React 18 + Vite Workbench<br/>(Chinese UI)"]:::client
        NGINX["Nginx Reverse Proxy · :5173"]:::client
        CLI["MCP Clients<br/>(Claude Code / Cursor)"]:::client
        UI --> NGINX
    end

    subgraph APP["FastAPI & LangGraph Runtime · :8020 (Python 3.11)"]
        direction TB
        API["FastAPI REST & Typed SSE<br/>(Last-Event-ID + Fencing Guard)"]:::runtime
        LENS["ContextLens & FastMCP Server<br/>(Scoped Read Tools · /mcp & stdio)"]:::safety
        WF["LangGraph Workflows<br/>(Intake · Parallel Verify · Adjudicate)"]:::runtime
        GUARD["VerifiableRewardValidator<br/>& LinUCB Critic Router"]:::safety
        EXEC["Fencing State Machine &<br/>Idempotent Settlement Simulator"]:::safety
        API --> LENS
        API --> WF
        WF --> GUARD
        API --> EXEC
    end

    subgraph STORE["Data, Vector & Messaging"]
        direction LR
        PG[("PostgreSQL 16 + pgvector<br/>Ledger · Checkpoints · Policies")]:::data
        MILVUS[("Milvus<br/>(Optional Vector)")]:::data
        REDIS["Redis 7<br/>Renewable Locks & Event IDs"]:::data
        MQ["RabbitMQ Outbox<br/>disputeflow.events + DLX/DLQ"]:::data
        MINIO[("MinIO Object Store<br/>Raw & Redacted Buckets")]:::data
    end

    subgraph OBS["Model Gateway & Telemetry"]
        direction LR
        LLM["HTTPX / LiteLLM SDK<br/>(Optional LiteLLM Proxy)"]:::obs
        OTEL["Sanitized OpenTelemetry<br/>(SQL Traces · Langfuse v3 · OTLP)"]:::obs
    end

    NGINX -->|"REST & SSE"| API
    NGINX -->|"Streamable HTTP /mcp"| LENS
    CLI -->|"stdio"| LENS
    WF --> PG
    LENS --> PG
    WF -.-> MILVUS
    WF --> MINIO
    API --> REDIS
    PG -->|"Transactional Outbox Relay"| MQ
    WF --> LLM
    WF --> OTEL
    EXEC --> PG
```

<details>
<summary><strong>Infrastructure Layer Behavior & Delivery Guarantees</strong></summary>

| Layer | Runtime Behavior |
| :--- | :--- |
| **FastAPI, SQLAlchemy, LangGraph** | Private intake, parallel verification, immutable RFC 8785 dossiers, resumable adjudication (`interrupt`), and deterministic state transitions. |
| **PostgreSQL 16, pgvector, Milvus** | Case ledger, LangGraph checkpoints, temporal policy versions, and cosine similarity fused with lexical/BM25 ranking via RRF. |
| **Redis 7** | Renewable case locks and post-commit event IDs. SSE always reads SQL with audience filtering and `Last-Event-ID`; disconnected subscribers poll SQL. |
| **RabbitMQ** | Transactional outbox, persistent publishes, and publisher confirms on `disputeflow.events`. Consumers deduplicate by message ID; rejected deliveries route via `disputeflow.dlx` to `disputeflow.dlq`. |
| **MinIO & boto3** | Separate raw and redacted buckets, path-style requests, and SHA-256 digest-checked reads. |
| **OpenTelemetry** | SQL traces remain queryable in the workbench. Only approved span names, numerical metrics, model profiles, and validated prefix digests are exported. |

The `/api/health` endpoint verifies database and Redis connectivity, reports active adapters, and exposes the outbox relay status. The default Compose stack declares durable processing and notification queues for downstream consumers.

</details>

## Verification & Adjudication Pipeline

```mermaid
flowchart LR
    classDef priv fill:#eef2ff,stroke:#4f46e5,color:#1e1b4b,stroke-width:1.5px
    classDef verify fill:#eff6ff,stroke:#2563eb,color:#1e3a8a,stroke-width:1.5px
    classDef judge fill:#fefce8,stroke:#ca8a04,color:#713f12,stroke-width:1.5px
    classDef gate fill:#ecfdf5,stroke:#059669,color:#064e3b,stroke-width:1.5px
    classDef halt fill:#fff1f2,stroke:#e11d48,color:#881337,stroke-width:1.5px

    subgraph ROOMS["Isolated Intake"]
        B["Buyer Room<br/>(BUYER_PRIVATE)"]:::priv
        M["Merchant Room<br/>(MERCHANT_PRIVATE)"]:::priv
    end

    subgraph PAR["Parallel Verification (Distinct Input Schemas)"]
        V1["Order & Logistics<br/>Verifier"]:::verify
        V2["Artifact & Conflict<br/>Verifier"]:::verify
        V3["Temporal Policy<br/>Retriever (as_of)"]:::verify
    end

    REDUCE["Deterministic Reducer<br/>RFC 8785 FrozenDossier"]:::gate
    DRAFT["DraftV1 + Verifier<br/>(Max 1 Repair)"]:::judge
    BANDIT{"LinUCB Router<br/>(8 Case Features)"}:::judge
    CRITIC["Adversarial Critic<br/>(Clean Context)"]:::judge
    REVISE["DraftV2 + Verifier"]:::judge
    HUMAN["LangGraph interrupt<br/>Human Review Gate"]:::gate
    EXEC["Idempotent Execute &<br/>Single-Use Compensate"]:::gate
    MANUAL["MANUAL_REVIEW_REQUIRED<br/>(Fail-Closed)"]:::halt

    B & M -->|"Freeze / Timeout"| V1 & V2 & V3
    V1 & V2 & V3 --> REDUCE
    REDUCE --> DRAFT
    DRAFT -->|"Pass"| BANDIT
    DRAFT -->|"Fail"| MANUAL
    BANDIT -->|"DIRECT"| HUMAN
    BANDIT -->|"CRITIC"| CRITIC
    CRITIC -->|"Suggestions"| REVISE
    CRITIC -->|"Blocking / Outage"| MANUAL
    REVISE -->|"Pass"| HUMAN
    REVISE -->|"Fail"| MANUAL
    HUMAN -->|"Approve (draft_hash + token)"| EXEC
```

## Dispute State Machine

Every state mutation checks `expected == fencing_token` in SQLAlchemy and increments `fencing_token` atomically:

```mermaid
stateDiagram-v2
    [*] --> INTAKE_INITIATOR : POST /cases
    INTAKE_INITIATOR --> INTAKE_COUNTERPARTY : Initiator turn submitted
    INTAKE_INITIATOR --> CANCELLED : DELETE /cases/{id}

    INTAKE_COUNTERPARTY --> EVIDENCE_COLLECTION : Counterparty turn submitted
    INTAKE_COUNTERPARTY --> ADJUDICATION_FROZEN : Counterparty 48h timeout
    INTAKE_COUNTERPARTY --> CANCELLED : DELETE /cases/{id}

    EVIDENCE_COLLECTION --> ADJUDICATION_FROZEN : POST /freeze (RFC 8785 seal)
    EVIDENCE_COLLECTION --> CANCELLED : DELETE /cases/{id}

    ADJUDICATION_FROZEN --> HUMAN_REVIEW : LangGraph interrupt (VERIFIED)
    ADJUDICATION_FROZEN --> ESCALATED_MANUAL : Verifier or critic fail-closed

    HUMAN_REVIEW --> HUMAN_REVIEW : Approval expires after 900s (reverts to VERIFIED + new token)
    HUMAN_REVIEW --> EVIDENCE_COLLECTION : REQUEST_MORE_EVIDENCE
    HUMAN_REVIEW --> EXECUTED : APPROVE / MODIFY_AND_APPROVE + execute
    HUMAN_REVIEW --> REJECTED : REJECT
    HUMAN_REVIEW --> ESCALATED_MANUAL : ESCALATE_MANUAL

    EXECUTED --> CLOSED : Settlement finalized (or single-use compensate)
    CLOSED --> [*]
    REJECTED --> [*]
    CANCELLED --> [*]
    ESCALATED_MANUAL --> [*]
```

## Project Structure

```text
ArbitraFlow/
├── backend/
│   ├── app/
│   │   ├── api/routes.py                 # REST endpoints, audience guards & typed SSE stream
│   │   ├── config.py                     # DISPUTEFLOW_* configuration & adapter flags
│   │   ├── db/                           # PostgreSQL 16 / SQLite WAL engine & ORM ledger models
│   │   ├── harness/                      # ContextLens, model gateway, profiles, OTel & reward verifier
│   │   ├── infra/                        # RabbitMQ outbox/DLX/DLQ relay & Redis renewable locks/bus
│   │   ├── mcp/                          # Official FastMCP server (stdio + Streamable HTTP /mcp)
│   │   ├── rag/                          # Temporal versioned policy RAG (pgvector, Milvus, BM25, rerank)
│   │   ├── rl/critic_bandit.py           # 8-feature LinUCB contextual bandit critic router & OPE
│   │   ├── schemas/                      # Pydantic domain, agent I/O & typed SSE event contracts
│   │   ├── storage/                      # MinIO / FS raw & redacted buckets, SHA-256 & safe parser
│   │   └── workflows/                    # LangGraph graphs, checkpointer, state machine & executor
│   ├── evals/
│   │   ├── datasets/disputeflow_bench_v1.json  # 60 synthetic fulfillment dispute cases
│   │   └── run_disputeflow_eval.py       # Offline deterministic & live LLM benchmark runner
│   ├── tests/                            # 9 test suites (E2E, expiry, isolation, RAG, infra, routing)
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/                             # React 18 + Vite + Nginx Chinese operator workbench
├── docs/
│   ├── architecture.md                   # Deep dive: privacy isolation, RFC 8785, fencing & LinUCB
│   └── eval_reports/                     # Offline 60-case & historical live LLM benchmark reports
├── scripts/init_pgvector.sql             # pgvector extension & Langfuse DB initialization
├── docker-compose.yml                    # Core stack + optional milvus / langfuse / litellm profiles
└── .env.example
```

## Quick Start

Run the full stack with **Docker Compose v2** (defaults use deterministic chat and local embeddings — no API keys required):

```bash
git clone https://github.com/SSStray/ArbitraFlow.git && cd ArbitraFlow
cp .env.example .env
docker compose up -d --build
```

| Service | Default URL | Notes |
| :--- | :--- | :--- |
| Operator Workbench (React + Nginx) | http://localhost:5173 | Click **创建演示案件（含冲突证据）** to start |
| Backend API & Swagger | http://localhost:8020/docs | Health check at [`/api/health`](http://localhost:8020/api/health) |
| RabbitMQ Management | http://localhost:15672 | `disputeflow.events`, `disputeflow.dlx`, `disputeflow.dlq` |
| MinIO Console | http://localhost:9001 | Separate raw and redacted evidence buckets |

Check startup with `docker compose ps -a` (the bucket initializer should exit cleanly). Use `docker compose down` to stop while preserving named volumes, or `docker compose logs backend buckets postgres rabbitmq` for startup diagnostics.

<details>
<summary><strong>Port Map, Coexistence with MergeGuardAgent & Access Boundary</strong></summary>

To run alongside [MergeGuardAgent](https://github.com/SSStray/MergeGuardAgent), override any conflicting host ports in `.env` before startup (for example, set `FRONTEND_PORT=5174` and open `http://localhost:5174`; container-internal addresses stay unchanged):

| Service | Host Port Variables & Defaults |
| :--- | :--- |
| Workbench & API | `FRONTEND_PORT=5173`, `BACKEND_PORT=8020` |
| PostgreSQL | `POSTGRES_PORT=5432` |
| RabbitMQ | `RABBITMQ_PORT=5672`, `RABBITMQ_UI_PORT=15672` |
| MinIO | `MINIO_PORT=9000`, `MINIO_CONSOLE_PORT=9001` |
| Optional Profiles | `LANGFUSE_PORT=3000`, `MILVUS_PORT=19530`, `LITELLM_PORT=4000` |

- If you change `MINIO_PORT`, update `LANGFUSE_S3_MEDIA_UPLOAD_ENDPOINT` to the matching browser-accessible URL (default `http://localhost:9000`) so Langfuse signs media URLs accurately; event uploads use the internal MinIO address.
- **Access boundary**: Published ports bind to loopback. An empty `DISPUTEFLOW_ADMIN_TOKEN` grants anonymous local operator access. Before sharing, set a strong random token, replace all public development passwords and encryption defaults, use URL-safe credentials in connection strings, keep `.env` private, and configure TLS/network controls. The workbench stores its token in memory only. The order `title` and `issue` are shared across rooms — keep private notes out of them.

</details>

<details>
<summary><strong>Optional Profiles (Milvus, Langfuse v3, LiteLLM Proxy) & Live Models</strong></summary>

Profiles launch additional services; select the matching adapter in `.env` and recreate `backend` afterward:

| Profile | Start & Configure |
| :--- | :--- |
| **Milvus** | `docker compose --profile milvus up -d --wait etcd milvus`, set `DISPUTEFLOW_VECTOR_STORE=milvus`, then `docker compose --profile milvus up -d --build` (shares MinIO; port `19530`). |
| **Langfuse v3** | Set a random salt, 64-char hex encryption key, and NextAuth secret; run `docker compose --profile langfuse up -d`; create a project at http://localhost:3000, populate both `DISPUTEFLOW_LANGFUSE_*` keys, and recreate `backend`. Alternatively set `DISPUTEFLOW_OTLP_ENDPOINT` to a full HTTP traces endpoint. |
| **LiteLLM Proxy** | Requires `DISPUTEFLOW_OFFLINE=false`. Set `OPENAI_API_KEY` for upstream and a distinct `LITELLM_MASTER_KEY`; point `DISPUTEFLOW_LLM_BASE_URL=http://litellm:4000/v1`, set `DISPUTEFLOW_LLM_API_KEY` to the proxy key, and run `docker compose --profile litellm up -d` (host port `LITELLM_PORT=4000`). |

- **Direct Live Chat**: Set `DISPUTEFLOW_OFFLINE=false` with a provider key, model, and OpenAI-compatible base URL. The in-process LiteLLM SDK works without the proxy profile; fallback models use a JSON array. The HTTPX adapter also honors legacy `LLM_API_KEY`, `LLM_BASE_URL`, and `LLM_MODEL`.
- **Privacy Note for Live Mode**: Live intake sends that party's recent turns; enabling `DISPUTEFLOW_VLM_ENABLED=true` sends uploaded images to the configured vision model. Use only providers authorized for this data. Embedding and reranking providers are configured independently of the chat switch.

</details>

<details>
<summary><strong>Local Offline Development (No Docker)</strong></summary>

Requires Python 3.11 and Node 22. Leave infrastructure URLs unset in your shell (Compose reads root `.env` separately):

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e './backend[infra,test]'
(cd frontend && npm ci && npm run build)
cd backend
export DISPUTEFLOW_OFFLINE=true
pytest -v
python -m uvicorn app.main:app --host 127.0.0.1 --port 8020
```

- Serves the built SPA at http://localhost:8020 (or run `npm run dev` in `frontend/` for hot reload).
- Local mode uses SQLite WAL, filesystem buckets, in-process locks, and the BM25/LSA policy index.
- To run real `pgvector` tests in `pytest`, set `DISPUTEFLOW_TEST_PG_URL` to an isolated PostgreSQL 16 database with `pgvector` and schema creation privileges.

</details>

<details>
<summary><strong>Workbench Walkthrough (5 Steps)</strong></summary>

1. Click **创建演示案件（含冲突证据）**. Inspect both isolated rooms and send a message from each side; the drawer displays provisional and committed events.
2. Open **证据与冲突矩阵**, inspect statements or upload an image/PDF, and click **冻结并并行核验** (the demo includes conflicting testimony, a weight discrepancy, and a tracking mismatch).
3. Open **冻结卷宗与裁决链** and click **运行裁决**. Inspect the frozen snapshot, 8 routing features, verifier results, and hash-linked versions (cold start uses a transparent rule; reviewed cases train LinUCB).
4. Open **人工终审与执行**, approve or modify the proposed amount, and click execute twice — the second call returns the identical `action_id` (the offline critic may recommend investigation with zero payout; use modified approval to test a positive simulated refund).
5. Open **OTel Trace** to inspect prefix hashes, selected route, latency, and provider-reported cache usage (offline mode logs zero token usage).

</details>

## Official MCP Server

The **FastMCP** server exposes scoped read-only tools over Streamable HTTP (`http://localhost:5173/mcp` or `http://localhost:8020/mcp`) and `stdio` (`python -m app.mcp.server` from `backend/`). For Claude Code or Cursor against the Compose stack:

```json
{
  "mcpServers": {
    "disputeflow": {
      "command": "docker",
      "args": ["compose", "exec", "-T", "backend", "python", "-m", "app.mcp.server"]
    }
  }
}
```

| Tool | Required Scope & Behavior |
| :--- | :--- |
| `policy_search(query, as_of, k)` | Reads public policy clauses (ISO `as_of`, default `k=4`); keep confidential data out of policy text. |
| `order_lookup` | Scoped by `case_id`, `actor_role` (`BUYER` / `MERCHANT` / `ADMIN`, default `ADMIN`), and matching `bearer_token`. |
| `logistics_timeline` | Same scoped credentials; returns structured logistics timestamps and weight facts. |
| `evidence_metadata` | Same scoped credentials; excludes raw evidence blobs, storage addresses, and private transcripts. |
| `case_summary` | Same scoped credentials; audience-filtered case snapshot. |

> Case creation issues distinct party tokens bound to `(case_id, audience)`. Use trusted MCP clients because tool arguments carry bearer credentials. The existing REST tool catalog retains its four intake tools.

## API, Policies & Recovery Reference

<details>
<summary><strong>REST API Endpoints, Idempotency, Expiry & Crash Recovery</strong></summary>

All routes are prefixed with `/api`. Include `Authorization: Bearer <token>` when authentication is enabled. Party queries must pass `scope=BUYER_PRIVATE` or `scope=MERCHANT_PRIVATE`; mismatched roles are rejected.

| Method & Path | Behavior |
| :--- | :--- |
| `POST /cases`, `POST /cases/seed-demo` | Create a case with `order` (and optional `initiator`) or seed the conflicting demo |
| `GET /cases`, `GET /cases/{id}` | List cases or inspect the authorized audience view |
| `PATCH /cases/{id}`, `DELETE /cases/{id}` | Update initial order with fencing token, or cancel a mutable case preserving history |
| `POST /cases/{id}/turns` | Submit `actor_role` and `text` with `Idempotency-Key` |
| `POST /cases/{id}/evidence` | Submit JSON (`actor_role`, `text`) or multipart (`actor_role`, `file`, optional `assertion`) |
| `POST /cases/{id}/freeze`, `/freeze-on-timeout` | Run parallel verification and seal dossier after both turns or counterparty deadline |
| `POST /cases/{id}/adjudicate` | Start or resume the frozen thread and pause at LangGraph `interrupt` (`HUMAN_REVIEW`) |
| `POST /cases/{id}/review` | Submit `decision`, `draft_hash`, `fencing_token`, optional `comment`, and modified `amount` |
| `POST /cases/{id}/expire-approval` | Admin endpoint to reopen an expired unexecuted approval and issue a fresh fencing token |
| `POST /cases/{id}/execute` | Execute simulated settlement using `review_id`, `draft_hash`, and `fencing_token` |
| `POST /cases/{id}/compensate` | Single-use reversal of a simulated action via `action_id` and current `fencing_token` |
| `GET /cases/{id}/events` | Typed SSE stream with `Last-Event-ID` (`follow=false` for finite replay) |
| `GET /cases/{id}/traces`, `GET /bandit/metrics` | Query sanitized OTel spans and aggregate LinUCB feedback |
| `GET /mcp/tools`, `POST /cases/{id}/mcp/call` | Inspect or invoke read-only contracts (`actor_role`, `name`, `arguments`) |

- **Idempotency & Refund Cap**: Review, execute, and compensate require `Idempotency-Key`. Replay the exact payload after a timeout; mismatched payloads or stale tokens return HTTP `409`. Modified approvals append a separately hashed human revision. Whole-cent refunds cannot exceed `min(requested_amount, order_amount) - refunded_amount` (default prior refund `0`). Production remote adapters must durably deduplicate the operation ID across retries.
- **Deadlines & Expiry**: Approvals expire after `900s` by default (checked on the 30s scan and incoming review requests), reverting unexecuted approvals to `VERIFIED` with a fresh fencing token while retaining history and latest draft. Counterparty deadline defaults to `48h` (scanned every 30s). Post-review evidence requires `REQUEST_MORE_EVIDENCE` and a re-freeze; `REJECT` and `ESCALATE_MANUAL` terminate automated flow.
- **Crash Recovery**: [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts) and frozen thread IDs survive restarts. Retry adjudication if interrupted mid-generation, or replay the identical review if interrupted before ledger commit. Run one API worker under SQLite, back up `backend/.data/` (ledger, checkpoints, objects) together; the local LinUCB router refits from review observations on startup.

</details>

<details>
<summary><strong>Temporal Policy Management & Vector Embeddings</strong></summary>

Requires administrator bearer credentials:

| Endpoint | Behavior |
| :--- | :--- |
| `GET /api/policies` | List active clauses (`as_of=YYYY-MM-DD` for point-in-time view; `active_only=false` for all versions) |
| `POST /api/policies` | Upsert one clause or a batch of up to 100 (reuse `id` to patch; new `id` for a new version) |
| `GET /api/policies/search?q=delivery&k=4` | Search effective clauses (optional `as_of`; `effective_date` inclusive, `end_date` exclusive) |

```json
{
  "id": "delivery-v3",
  "category": "logistics",
  "text": "Review delivery confirmation and pickup records for missing parcels.",
  "effective_date": "2026-01-01",
  "end_date": null
}
```

- An empty store seeds the built-in corpus. PostgreSQL fuses cosine distance with text/bigram scores via RRF; Milvus fuses scalar-filtered cosine candidates with BM25. Set `DISPUTEFLOW_RERANK_PROVIDER=api` (with rerank URL, model, and credentials) for an additional reranking stage.
- Local feature hashing uses `64` dims in host mode and `1536` in Compose. Remote `openai_compatible` embeddings reuse the chat key only when the embedding URL is unset or shares scheme/host/port (otherwise set `DISPUTEFLOW_EMBEDDING_API_KEY`). Re-embed in a fresh table/collection when changing models or dimensions (`pgvector` HNSW supports up to `2000` dims).
- Remote vector outages fail closed by default; set `DISPUTEFLOW_VECTOR_ALLOW_FALLBACK=true` to permit read-only local fallback until the store is restored and `backend` is restarted.

</details>

## Evidence & Model Boundaries

- **Content-Addressed Separation**: Raw uploads are SHA-256 addressed; the redacted bucket stores allowlisted JSON projections only, keeping raw pixels, EXIF strings, PDF text, and private transcripts outside shared dossiers while surfacing anomaly flags for human investigation.
- **Canonical Prompt Caching & Fail-Closed Guardrails**: Each LLM call separates a versioned RFC 8785 static prefix from a dynamic tail. `VerifiableRewardValidator` validates schema, authorized evidence/clauses, refund bounds, private text, and authority claims with at most one repair; failed repairs, unsafe critiques, blocking objections, or critic outages fail closed to `MANUAL_REVIEW_REQUIRED`.
- **Privacy & Reward Scope**: Automated privacy guards check exact private notes, sentinel patterns, and structured allowlists — they do not guarantee detection of arbitrary paraphrases or PII, so host-level access controls remain required for raw buckets, checkpoints, and DB backups. Online bandit reward treats unchanged human approval as the quality proxy (`utility = quality - DISPUTEFLOW_LAMBDA_COST * cost`, with critic invocation costing `1.0`).

## Evaluation Summary

Run the reproducible offline suite from `backend/` (`python evals/run_disputeflow_eval.py --mode offline`) to regenerate the [offline report](docs/eval_reports/disputeflow_eval_offline.md) and [JSON trajectories](docs/eval_reports/disputeflow_eval_offline.json). The offline suite intentionally uses the local policy index and deterministic simulator.

| Offline Benchmark Metric | Result |
| :--- | ---: |
| Synthetic dispute cases | **60** |
| Hybrid retrieval Recall@4 | **100%** |
| Deprecated policy hits | **0** |
| Blocked adversarial verifier probes | **110 / 110** |
| Delivered privacy leaks in test set | **0** |
| Direct route passing all 3 trials | 58.33% |
| Critic route passing all 3 trials | **98.33%** |

The evaluator scores remedy, amount, policy citations, and evidence citations independently against synthetic gold labels, comparing direct, critic, threshold, and LinUCB routing across 5 held-out folds. See also the [historical live LLM report](docs/eval_reports/disputeflow_eval_llm.md) (3-trial subset; running `--mode llm` sends synthetic inputs to your configured provider and may incur charges).

## Documentation

- [Architecture & Invariants Deep Dive](docs/architecture.md)
- [Offline Evaluation Report](docs/eval_reports/disputeflow_eval_offline.md) · [Historical Live LLM Report](docs/eval_reports/disputeflow_eval_llm.md)

## License

[MIT](LICENSE)
