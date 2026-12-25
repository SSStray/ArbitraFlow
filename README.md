# ArbitraFlow

ArbitraFlow (`disputeflow-agent`) helps an operator investigate a fulfillment dispute, compare evidence from two private rooms, and review a proposed settlement in a Chinese-language React workbench. A human must approve the exact draft before execution. **All settlements use a local receipt simulator. No funds move.** The sample policies and disputes are synthetic.

## Docker Quick Start

```bash
git clone https://github.com/SSStray/ArbitraFlow.git && cd ArbitraFlow
cp .env.example .env
docker compose up -d --build
```

1. Copy `.env.example` to `.env`. The defaults use deterministic chat and local embeddings. No model credentials are needed.
2. Start Docker Desktop and run `docker compose up -d --build`. Check startup with `docker compose ps -a`. The bucket initializer should exit successfully.
3. Open the [workbench](http://localhost:5173), check [health](http://localhost:8020/api/health), or explore the [API](http://localhost:8020/docs). Select **创建演示案件（含冲突证据）** to begin.

Use `docker compose down` to stop the stack and retain its named volumes. For startup diagnostics, use `docker compose logs backend buckets postgres rabbitmq`.

To run alongside [MergeGuardAgent](https://github.com/SSStray/MergeGuardAgent), change any conflicting host ports in `.env` before startup. For example, set `FRONTEND_PORT=5174` and open `http://localhost:5174`. Container addresses stay unchanged.

| Service | Host port settings and defaults |
| --- | --- |
| Workbench and API | `FRONTEND_PORT=5173`, `BACKEND_PORT=8020` |
| PostgreSQL | `POSTGRES_PORT=5432` |
| RabbitMQ | `RABBITMQ_PORT=5672`, `RABBITMQ_UI_PORT=15672` |
| MinIO | `MINIO_PORT=9000`, `MINIO_CONSOLE_PORT=9001` |
| Optional profiles | `LANGFUSE_PORT=3000`, `MILVUS_PORT=19530`, `LITELLM_PORT=4000` |

If you change `MINIO_PORT`, set `LANGFUSE_S3_MEDIA_UPLOAD_ENDPOINT` to the matching browser-accessible URL (default `http://localhost:9000`). Langfuse uses this address to sign media URLs. Event uploads use the internal MinIO address.

**Access boundary.** Published ports bind to loopback. An empty `DISPUTEFLOW_ADMIN_TOKEN` grants anonymous local operator access. Set a strong random token, replace the public development passwords and encryption defaults, and configure TLS and network access controls before sharing. Keep `.env` private. Use URL-safe credentials in connection strings. The workbench keeps its token in memory. The order title and issue are shared, so keep private notes out of them.

## Architecture and tech stack

```mermaid
flowchart LR
    UI[React 18 and Vite] --> N[Nginx]
    N -->|REST and SSE| API[FastAPI]
    N -->|Streamable HTTP| MCP[FastMCP]
    CLI[MCP client] -->|stdio| MCP
    MCP --> Lens[Scoped read tools]
    API --> Lens
    API --> G[LangGraph workflows]
    Lens --> R[Policy retrieval]
    G --> R
    R --> V[pgvector or Milvus]
    G --> M[HTTPX or LiteLLM]
    G --> S[MinIO evidence]
    G --> DB[(PostgreSQL 16)]
    DB -->|Outbox relay| Q[RabbitMQ]
    API -->|Locks and SSE notifications| B[Redis]
    G -->|Sanitized spans| O[OTLP or Langfuse]
    G --> H[Human review]
    H --> E[Settlement simulator]
```

| Layer | Behavior |
| --- | --- |
| Python 3.11, FastAPI, SQLAlchemy, LangGraph | Private intake, parallel verification, immutable dossiers, resumable adjudication and human review |
| PostgreSQL, pgvector, optional Milvus | Case ledger, checkpoints, policy versions and cosine search with lexical ranking |
| Redis 7 | Renewable case locks and post-commit event IDs. SSE always reads SQL with audience filtering and `Last-Event-ID`. Disconnected subscribers poll SQL |
| RabbitMQ | Transactional outbox, persistent publishes and confirmations on `disputeflow.events`. Consumers should deduplicate by message ID. Rejected deliveries route through `disputeflow.dlx` to `disputeflow.dlq` |
| MinIO and boto3 | Separate raw and redacted buckets, path-style requests and digest-checked reads |
| OpenTelemetry | SQL traces remain available in the workbench. Only approved span names, numerical metrics, model profiles and validated prefix digests are exported |

The health endpoint checks database connectivity and Redis, identifies active adapters and reports the relay's last status. The default stack declares durable processing and notification queues. Integrate your own consumers for downstream processing.

## Optional profiles

Profiles start additional services. Select the corresponding adapter separately in `.env`. Recreate the backend after changing its settings.

| Profile | Start and configure |
| --- | --- |
| Milvus | Run `docker compose --profile milvus up -d --wait etcd milvus`, set `DISPUTEFLOW_VECTOR_STORE=milvus`, then run `docker compose --profile milvus up -d --build`. Milvus uses the shared MinIO server and port 19530 |
| Langfuse v3 | Set a random salt, a 64-character hex encryption key and a NextAuth secret. Run `docker compose --profile langfuse up -d`. Create a project at [localhost:3000](http://localhost:3000), populate both `DISPUTEFLOW_LANGFUSE_*` key fields and recreate the backend. Alternatively set `DISPUTEFLOW_OTLP_ENDPOINT` to a full HTTP traces endpoint |
| LiteLLM proxy | Live proxy chat requires `DISPUTEFLOW_OFFLINE=false`. Set `OPENAI_API_KEY` for the upstream and a distinct `LITELLM_MASTER_KEY`. Point `DISPUTEFLOW_LLM_BASE_URL` at `http://litellm:4000/v1`, set `DISPUTEFLOW_LLM_API_KEY` to the proxy credential and run `docker compose --profile litellm up -d`. Host clients use `LITELLM_PORT` (default 4000) |

For direct live chat, set `DISPUTEFLOW_OFFLINE=false`, a provider key, model and OpenAI-compatible base URL. The in-process LiteLLM SDK works independently of the proxy profile. Fallback models are a JSON array. The HTTPX adapter also supports the legacy `LLM_API_KEY`, `LLM_BASE_URL` and `LLM_MODEL` process variables.

Live intake transmits that party’s recent turns. Setting `DISPUTEFLOW_VLM_ENABLED=true` in live mode sends uploaded images to the configured vision model. Use only providers authorized to process these data. Embedding and reranking providers are configured independently of the chat switch.

## Local offline development

Use Python 3.11 and Node 22. Install dependencies once in a virtual environment. Leave infrastructure URLs unset in the shell. Compose reads the root `.env` separately.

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

The local server serves the built SPA at [localhost:8020](http://localhost:8020). For hot reload, run `npm run dev` in `frontend/`. Local mode uses SQLite WAL, filesystem buckets, in-process locks and the original BM25/LSA policy index. The default test suite uses mocks for external services. To include real pgvector coverage, set `DISPUTEFLOW_TEST_PG_URL` to an isolated PostgreSQL 16 database with the extension available and schema creation privileges.

## Official MCP server

The FastMCP server accepts Streamable HTTP at `http://localhost:5173/mcp` or directly at `http://localhost:8020/mcp`. Run `python -m app.mcp.server` from `backend/` for stdio. For Claude Code or Cursor launched at the repository root, this stdio configuration uses the running Compose backend and its data.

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

* `policy_search(query, as_of, k)` reads public policies. Dates use ISO format and the default limit is four. Keep confidential content out of policy clauses.
* `order_lookup`, `logistics_timeline`, `evidence_metadata` and `case_summary` require `case_id`. Supply `actor_role` as `BUYER`, `MERCHANT` or `ADMIN` and the matching `bearer_token` tool argument. The default role is `ADMIN`. Use trusted MCP clients because they handle these credentials.
* Case creation returns distinct party tokens for the two rooms. A party token is bound to its case and audience. Metadata excludes raw evidence, storage addresses and private transcripts. The existing REST tool catalog retains its four intake tools.

## Policy management

Use the administrator bearer credential for the following REST operations.

| Endpoint | Behavior |
| --- | --- |
| `GET /api/policies` | List active clauses. Supply `as_of=YYYY-MM-DD` for a historical day or `active_only=false` for all versions |
| `POST /api/policies` | Upsert one object or a list of up to 100. Reuse an ID to correct a clause and use a new ID for a distinct version |
| `GET /api/policies/search?q=delivery&k=4` | Search effective clauses, optionally with `as_of`. The start date is inclusive and the end date exclusive |

```json
{
  "id": "delivery-v3",
  "category": "logistics",
  "text": "Review delivery confirmation and pickup records for missing parcels.",
  "effective_date": "2026-01-01",
  "end_date": null
}
```

An empty store receives the built-in corpus. The local index applies upserts immediately in memory. PostgreSQL and Milvus persist updates. PostgreSQL combines cosine distance with text and bigram scores. Milvus uses scalar-filtered cosine candidates and a BM25 pass over eligible clauses. Reciprocal rank fusion is the default. Set `DISPUTEFLOW_RERANK_PROVIDER=api` with a rerank URL, model and credentials for an additional ranking pass.

Local feature hashing uses 64 dimensions in host mode and 1536 in Compose. To use a remote embedding provider, select `openai_compatible`. Embeddings can reuse the chat key when the embedding URL is unset or has the same scheme, host and port as the chat URL. For a different origin, set `DISPUTEFLOW_EMBEDDING_API_KEY`. Re-embed the complete corpus in a fresh table or collection whenever the embedding model, provider or dimensionality changes. The pgvector HNSW index supports up to 2000 dimensions.

Remote store errors normally fail the operation. Set `DISPUTEFLOW_VECTOR_ALLOW_FALLBACK=true` to permit read-only local retrieval from a snapshot or the built-in corpus during an outage. Health reports this state. Restore the configured service and restart the backend to resume writes.

## Workbench walkthrough

1. Click **创建演示案件（含冲突证据）**. Inspect the separate rooms and send a message from each side. The drawer lists provisional and committed events.
2. In **证据与冲突矩阵**, inspect existing statements or attach an image or PDF. Click **冻结并并行核验**. The sample has conflicting statements, a weight discrepancy and a tracking mismatch.
3. In **冻结卷宗与裁决链**, click **运行裁决**. Expand the snapshot, feature values, verifier results and version hashes. Cold start uses a transparent threshold. Reviewed cases then inform LinUCB.
4. In **人工终审与执行**, approve or modify the proposed amount. Click the execution button twice. The second request returns the same action ID. The offline critic may recommend investigation with zero payout. Use modified approval to demonstrate a positive simulated refund.
5. Inspect **OTel Trace** for prefix hashes, route, latency and provider-reported cache usage. The offline provider records zero token usage.

## API and recovery

All paths below start with `/api`. Send `Authorization: Bearer …` when authentication is enabled. A party querying a case or stream must set `scope=BUYER_PRIVATE` or `scope=MERCHANT_PRIVATE`. Requests with a mismatched role are denied.

| Method and path | Behavior |
| --- | --- |
| `POST /cases`, `POST /cases/seed-demo` | Create an order with `order` and optional `initiator`, or seed the conflicting demo |
| `GET /cases`, `GET /cases/{id}` | List cases or inspect the selected audience |
| `PATCH /cases/{id}`, `DELETE /cases/{id}` | Replace the initial order with a fencing token, or cancel a mutable case while retaining history |
| `POST /cases/{id}/turns` | Submit `actor_role` and `text` with `Idempotency-Key` |
| `POST /cases/{id}/evidence` | Send JSON with role and text, or multipart `actor_role`, `file` and optional `assertion` |
| `POST /cases/{id}/freeze`, `/freeze-on-timeout` | Verify and freeze after both turns, or after the counterparty deadline |
| `POST /cases/{id}/adjudicate` | Start or recover the current frozen thread and stop at human review |
| `POST /cases/{id}/review` | Bind `decision`, `draft_hash`, `fencing_token`, optional `comment` and a modified `amount` when applicable |
| `POST /cases/{id}/expire-approval` | Admins can reopen an expired, unexecuted approval and obtain the new fencing token |
| `POST /cases/{id}/execute` | Send `review_id`, `draft_hash` and `fencing_token` returned by approval |
| `POST /cases/{id}/compensate` | Reverse the simulated action once using its `action_id` and current `fencing_token` |
| `GET /cases/{id}/events` | Typed SSE with `Last-Event-ID`. Add `follow=false` for finite replay |
| `GET /cases/{id}/traces`, `GET /bandit/metrics` | Read sanitized spans and aggregate feedback |
| `GET /mcp/tools`, `POST /cases/{id}/mcp/call` | Inspect or invoke read-only contracts using `actor_role`, `name`, `arguments` |

Review, execution and compensation each require an `Idempotency-Key`. Replay the original payload with the same key after a timeout. Changed payloads or stale approvals return HTTP 409. A modified approval appends a separately hashed human revision. The refund limit in whole cents is the smaller of the requested and order amounts, less any prior `refunded_amount` on the order (default zero). A remote settlement adapter must durably deduplicate the supplied operation ID across retries, including timeouts after a remote commit.

Approvals expire after 900 seconds by default. The 30-second deadline scan and new review requests both check for expiry. An expired, unexecuted approval returns to `VERIFIED` with a new fencing token. The review history and latest draft stay intact. Refresh the case and use its current hash and token with a new idempotency key to review again.

The application scans counterparty deadlines every 30 seconds. The default deadline is 48 hours. New evidence after review requires `REQUEST_MORE_EVIDENCE` and another freeze. `REJECT` and `ESCALATE_MANUAL` terminate automated processing. Only the deterministic service changes stages. SQLAlchemy checks the fencing token on writes.

The [LangGraph interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) and frozen thread ID survive process restart. Retry adjudication after a crash during generation. Retry the identical review if the graph resumed before its ledger transaction committed. Use one API worker with the default SQLite configuration. Keep the ledger, checkpoints and object directories together when backing up `backend/.data/`. The local router refits from review observations at startup.

## Evidence and model boundaries

* A SHA-256 address identifies every raw object. The redacted bucket contains an allowlisted JSON projection. Image pixels, EXIF strings, PDF text and private transcripts stay outside the shared dossier. Metadata flags identify issues for human investigation.
* Parallel nodes receive distinct input fields. A deterministic reducer creates the matrix and RFC 8785 canonical digest. The frozen dossier captures the retrieved policy text and effective date. Editing a clause leaves existing dossiers unchanged.
* Each model sees a versioned static prefix and a separate changing tail. The proposal verifier checks schema, authorized evidence and clauses, amount, private text and authority claims. One repair is available per trajectory. Failed repair, unsafe criticism, blocking objections and critic outages require manual handling.
* The privacy checks use exact private notes, sentinel patterns and structured allowlists. Do not assume these rules detect every paraphrase or every form of personal data. Access to raw storage, private turns, checkpoints and database backups requires separate host controls.
* Online reward uses unchanged approval as a quality proxy. Critic invocation costs one normalized unit. Configure `DISPUTEFLOW_LAMBDA_COST` to change the penalty. The offline evaluator scores against synthetic gold fields independently.

## Evaluation summary

Run `python evals/run_disputeflow_eval.py --mode offline` from `backend/`. This regenerates the [offline report](docs/eval_reports/disputeflow_eval_offline.md) and [JSON trajectories](docs/eval_reports/disputeflow_eval_offline.json). The benchmark deliberately keeps its original local policy index and deterministic model simulator.

| Offline benchmark | Result |
| --- | ---: |
| Synthetic cases | 60 |
| Hybrid retrieval recall at four | 100% |
| Deprecated policy hits | 0 |
| Blocked verifier probes | 110 of 110 |
| Delivered leaks in the test set | 0 |
| Direct route passing all three trials | 58.33% |
| Critic route passing all three trials | 98.33% |

The scorer checks remedy, amount, policy and evidence. Five held-out folds compare direct, critic, threshold and LinUCB routing. The [historical live report](docs/eval_reports/disputeflow_eval_llm.md) uses a smaller three-trial subset. Running `--mode llm` sends synthetic inputs to the configured provider and may incur charges.

## License

[MIT](LICENSE)
