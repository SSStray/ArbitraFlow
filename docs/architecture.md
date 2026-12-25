# ArbitraFlow Architecture & Invariants

This guide documents the internal trust boundaries, canonical hashing chain, routing mathematics, and transactional invariants of **ArbitraFlow** (`disputeflow-agent`).

---

## 1. Dual-Room Privacy Isolation (`ContextLens`)

Fulfillment disputes involve adversarial counterparties who must not see each other's raw uploads, private notes, or unverified claims prior to human review. ArbitraFlow enforces audience isolation at four layers:

1. **Scoped Party Credentials**: Case creation mints distinct bearer tokens bound to `(case_id, BUYER_PRIVATE)` and `(case_id, MERCHANT_PRIVATE)`. Every REST query, SSE stream (`GET /api/cases/{id}/events`), and FastMCP call validates both role and audience scope.
2. **Allowlisted `ContextLens` Assembly** (`backend/app/harness/context_lens.py`):
   - `message` sources project only `("sender", "text")` matching `audience_scope`.
   - `evidence` sources project only `("id", "kind", "assertion", "metadata_flags")`.
   - `fact` sources project only `("fact", "evidence_refs", "policy_clause_refs")`.
3. **Dual-Bucket Evidence Storage** (`backend/app/storage/`): Raw binary uploads live in a SHA-256 content-addressed raw bucket; only allowlisted JSON projections are written to the redacted bucket and exposed to shared adjudication or MCP `evidence_metadata`.
4. **Sanitized Telemetry**: OpenTelemetry spans export only approved span names, timing/numerical metrics, model profiles, and SHA-256 prompt prefix digests — never raw transcripts, images, or private notes.

---

## 2. Parallel Verification & RFC 8785 Provenance Chain

When both parties complete intake (or after the 48-hour counterparty deadline expires), `verification_graph` (`backend/app/workflows/graphs.py`) runs three isolated nodes with strictly typed input schemas so branches cannot cross-contaminate:

| Branch Node | Input Schema | Verification Checks |
| :--- | :--- | :--- |
| `order_logistics_verifier` | `LogisticsInput` (`order`, `respondent_timeout`) | Requested vs paid amount, expected vs shipped weight tolerance (`max(30g, 15%)`), pickup/delivery/claim timeline order, respondent timeout gap |
| `artifact_verifier` | `ArtifactInput` (`order`, `items`) | Deterministic ID ordering, metadata anomaly flags (`exif`, `mime`, etc.), observed amount/tracking mismatches, contradictory assertions (`intact` vs `damage`/`shortage`; `delivered` vs `nonreceipt`) |
| `policy_retriever` | `PolicyInput` (`order`, `as_of`) | Point-in-time active clauses (`effective_date <= as_of < end_date`) via RRF over cosine + lexical/BM25 scores (and optional API reranker) |

`fact_matrix_reducer` merges branch outputs deterministically into `FrozenDossierPayload` and hashes its **RFC 8785 canonical JSON** with SHA-256 (`content_hash`). Every subsequent artifact (`DraftV1`, `CriticReport`, `DraftV2`, and any modified human revision) records `parent_hash` and its own RFC 8785 `content_hash`, creating a tamper-evident provenance chain rooted at the frozen dossier.

---

## 3. Verifiable Guardrails & LinUCB Critic Routing

### Verifiable Proposal Validator (`backend/app/harness/verifier.py`)
Every generated draft (`DraftV1` / `DraftV2`) is validated deterministically against the frozen dossier before entering human review:
- Valid Pydantic `AdjudicationDraft` schema
- Every `evidence_ref` in `authorized_evidence_ids` and every `policy_clause_ref` in `active_policy_ids`
- Refund amount within `0 <= amount <= max(0, min(order_amount, requested_amount) - refunded_amount)`
- Zero leaked private notes, sentinel patterns, or unauthorized execution promises

At most **one repair attempt** is allowed per trajectory; failed repairs, unsafe critiques, blocking critic objections, or provider errors fail closed to `MANUAL_REVIEW_REQUIRED`.

### 8-Feature LinUCB Contextual Bandit (`backend/app/rl/critic_bandit.py`)
After `DraftV1` passes validation, `route` extracts an 8-dimensional context vector `x`:

1. `amount_ratio` — requested-to-order ratio weighted by order tier
2. `order_amount_norm` — `min(order_amount / 2000, 1.0)`
3. `conflict_count_norm` — `min(len(conflicts) / 5, 1.0)`
4. `evidence_gap_ratio` — `gaps / (gaps + facts)`
5. `metadata_anomaly_flag` — presence of `exif` / `timeline` / `tracking` / `mime` conflicts
6. `draft_uncertainty` — `1 - draft_v1.confidence`
7. `repair_triggered_flag` — whether `DraftV1` failed initial validation
8. `high_risk_category_or_timeout_flag` — respondent timeout or high-risk category (`electronics`, `luxury`, `perishable`)

During cold start (`count == 0`), a transparent rule routes high-risk or uncertain cases to `CRITIC`. Once reviewed cases accumulate, LinUCB selects `argmax_a (theta_a^T x + alpha * sqrt(x^T A_a^-1 x))` over `{"DIRECT", "CRITIC"}` using online reward:

```text
utility = quality - DISPUTEFLOW_LAMBDA_COST * cost
```

where `quality` uses unchanged human approval as a proxy and `CRITIC` incurs a unit cost (`1.0`).

---

## 4. Fencing-Token Review, Expiry & Idempotent Execution

```mermaid
sequenceDiagram
    autonumber
    actor Op as Human Operator
    participant API as FastAPI Service & State Machine
    participant DB as PostgreSQL (Ledger + Checkpoints)
    participant MQ as RabbitMQ Outbox + Redis Locks
    participant SIM as Settlement Simulator

    API->>DB: Freeze dossier (RFC 8785 hash, fencing_token++)
    API->>DB: Run LangGraph adjudication -> pause at interrupt (HUMAN_REVIEW, VERIFIED)
    Op->>API: POST /review (decision, draft_hash, fencing_token, Idempotency-Key)
    API->>DB: Validate hash + fencing_token, resume interrupt, commit APPROVED (token++)
    API->>MQ: Relay post-commit event ID to Redis & outbox message to RabbitMQ

    alt Unexecuted past 900s approval TTL
        API->>DB: 30s deadline scan / expire-approval -> revert to VERIFIED (new fencing_token)
        Note over Op,API: Stale execute calls with old token fail with HTTP 409
    else Executed within TTL
        Op->>API: POST /execute (review_id, draft_hash, fencing_token, Idempotency-Key)
        API->>DB: require_approval() + whole-cent refund cap check
        API->>SIM: Run idempotent local receipt simulator
        API->>DB: Transition EXECUTED -> CLOSED (token++), persist action_id
        opt Single-use reversal
            Op->>API: POST /compensate (action_id, fencing_token, Idempotency-Key)
            API->>SIM: Reverse simulated receipt once & update ledger
        end
    end
```

### Core Transactional Invariants
- **Single Mutation Authority**: Only the deterministic workflow service mutates `CaseState`; LLM nodes never mutate database state directly.
- **Optimistic Fencing (`mutate`)**: Every state transition asserts `case.fencing_token == expected`, checks `TRANSITIONS[case.state]`, and increments `fencing_token` inside the same database transaction.
- **Idempotency & Conflict Safety**: `POST /turns`, `/review`, `/execute`, and `/compensate` require `Idempotency-Key`. Replaying an identical request returns the recorded response; mismatched payloads or stale tokens fail with HTTP `409`.
- **Transactional Outbox & SSE Consistency**: RabbitMQ publishes occur via the outbox relay (`disputeflow.events` with `disputeflow.dlx` / `disputeflow.dlq`). Redis carries renewable case locks and wake-up event IDs, while SSE streams always read authoritative SQL rows with audience filtering and `Last-Event-ID`.
