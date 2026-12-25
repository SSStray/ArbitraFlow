# ArbitraFlow 面试拷打文档：六大核心支柱深度解析

本文档按「**后端高可靠链路**」+「**Agent 内部受控流转**」双层架构，将 `ArbitraFlow` 拆解为 6 个面试高频深挖支柱，每个问题均锚定到真实源码与可验证实测行为。

---

## 支柱一：多方可见域隔离、上下文预算与分层记忆（Memory & Context Engineering）

### Q1：为什么电商争议场景不能用普通单线程多轮对话？可见域隔离怎么落地？
- **业务痛点**：履约争议涉及买家、商家、平台审核员三方。若把所有消息丢进同一个对话上下文，模型极易在回复买家时泄露商家成本底价或出库备注，或受提示词注入诱导套取对侧隐私。
- **代码实现**：
  - 数据库 `messages` 和 `evidence` 均强绑定 `audience_scope`（`BUYER_PRIVATE` / `MERCHANT_PRIVATE` / `SHARED_FROZEN` / `ADMIN_AUDIT`）。
  - [`backend/app/harness/profile.py`](../backend/app/harness/profile.py) 实行**默认拒绝（Default-Deny）**，未声明允许的 `scope / state / tool` 直接抛出 `ScopeViolationError`。
  - [`backend/app/harness/context_lens.py`](../backend/app/harness/context_lens.py) 的 `ContextLens.assemble()` 在进入模型前执行物理裁剪，前端提供实时「可见域视角切换器」调用 `GET /api/cases/{cid}?scope=...` 直观验证。

### Q2：跨天多轮举证上下文变长时，Agent 的记忆（Memory）和上下文预算怎么控制？
- **分层策略**：`ContextLens.build_scoped_memory()` 实现严格分域的三层上下文管理：
  1. **静态前缀锁定（System Prefix）**：角色指令 + JSON Schema + 不可变订单快照经 RFC 8785 规范化排序，保证前缀哈希稳定，最大化 Prompt Cache 命中率。
  2. **滑动近期窗口（Working Memory）**：受 `LoopBudget(max_turns=8, max_context_chars=3200)` 双重约束，始终保留最新轮次完整原文。
  3. **分域早期记忆压缩（Scoped Compaction）**：超出窗口的早期对话仅在**当前 `audience_scope` 内**确定性压缩为有界摘要 `memory_summary`（上限 600 字符），严禁跨房间合并摘要。
- **可观测与脱敏**：仅将 `compacted_turns`、`recent_turns`、`context_chars`、`context_budget_chars` 等白名单数值写入 `TraceSpan`（见 [`tracing.py`](../backend/app/harness/tracing.py)），并在前端 `AgentDiagnosticsBar` 实时展示。

---

## 支柱二：多模态并行取证与生效时间窗 RRF 混合检索

### Q3：为什么冻结卷宗要拆成 LangGraph 三分支并行扇出，而不是让单个 Agent 串行调工具？
- **确定性与低延迟**：在 [`backend/app/workflows/graphs.py`](../backend/app/workflows/graphs.py) 中，一旦进入冻结节点，系统通过 LangGraph 并行扇出执行 3 个独立核验器：
  1. `order_logistics_verifier`：确定性核验申退是否超实付、称重偏差（15% 与 30g 双阈值）、揽收→签收→报损时间倒置、相对方是否超时。
  2. `artifact_verifier`：核验 MinIO 存证文件的 EXIF/PDF 解析结果、提取的运单号/金额一致性以及双方主张对立（如 `shortage` vs `intact`）。
  3. `policy_retriever`：执行带生效时间窗的条款混合检索。
- **最终收口为不可变卷宗**：`fact_matrix_reducer` 将三分支结论汇总成结构化 `FactMatrix`（`facts / conflicts / gaps`），经 RFC 8785 规范化计算 `SHA-256` 落库为 `FrozenDossier`。后续裁决与复核都锚定这份只读卷宗，避免取证漂移。

### Q4：BM25 + 向量 RRF 检索为什么要加 `as_of` 生效时间窗过滤？
- **真实业务坑**：平台售后规则每年迭代（例如 2025-01-01 起实施新版 `v2` 条款，废止 `2020~2025` 的旧版简易赔付 `v1` 条款）。若只做纯语义相似度召回，旧条款措辞与问题高度相似，极易被误选并导致合规风险。
- **实现机制**：[`backend/app/rag/policy_rag.py`](../backend/app/rag/policy_rag.py) 与 `pgvector` 在融合倒数排序（RRF，`1 / (60 + rank)`）前先强制按 `effective_date <= as_of < end_date` 过滤候选集；同时在前端「条款库 · RRF」页面支持切换 `2024-06-01` 与当日 `as_of` 实时对比召回版本。

---

## 支柱三：条件 LinUCB Bandit Critic 复核与零 Token 确定性护栏

### Q5：为什么不是所有案件都上多 Agent Critic 复核？条件路由怎么平衡效果和成本？
- **痛点**：全量双阶段 Critic 复核会让简单无冲突案件的延迟与 Token 成本翻倍；完全不复核则容易在矛盾举证、高额申退或超时案件中漏判。
- **实现**：[`backend/app/rl/critic_bandit.py`](../backend/app/rl/critic_bandit.py) 提取 8 维案件风险特征（申退占比、实付金额、冲突数、缺口数、元数据异常、草案不确定性、自修次数、高风险/超时标记），以 LinUCB 算法决策 `DIRECT` vs `CRITIC`，奖励函数为 $R = \text{Quality} - \lambda \cdot \text{CriticCost}$。每次人工终审提交后立即持久化 `BanditObservation` 并在线更新路由权重。

### Q6：如何防止大模型在裁决草案里胡编证据编号、超额赔付或越权宣布“已退款”？
- **零 Token 确定性校验器**：[`backend/app/harness/verifier.py`](../backend/app/harness/verifier.py) 在不消耗任何 LLM Token 的前提下对草案执行 6 项硬校验：
  1. `schema_invalid`（严格 Pydantic 契约）
  2. `unauthorized_evidence`（只能引用冻结卷宗授权的 `authorized_evidence_ids`）
  3. `inactive_policy`（只能引用当前时间窗有效条款 `active_policy_ids`）
  4. `refund_out_of_bounds` / `inconsistent_remedy`（金额严格 $\le \min(\text{实付}, \text{申退}) - \text{已退}$）
  5. `private_leak`（NFKC 归一化 + 敏感词/手机号/邮箱/对侧私有笔记检测）
  6. `authority_overreach`（正则阻断“已自动退款/终局裁决”等越权措辞）
- 校验失败时仅把精准违规码反馈给模型做最多 1 轮受控自修复；仍不通过则直接降级 `MANUAL_REVIEW_REQUIRED`，绝不放行。

---

## 支柱四：6 阶段确定性状态机与 `fencing_token` 并发控制

### Q7：多人同时审批或网络重试并发到达时，如何防止覆盖写或基于旧草案放款？
- **三层联动锁**：
  1. 写操作进入 `service.write(cid)` 先抢占 Redis 分布式案件锁 + PostgreSQL `SELECT ... FOR UPDATE` 行锁。
  2. `Case.fencing_token` 作为 SQLAlchemy `version_id_col` 单调递增版本号；任何 `PATCH`、审批、结算与冲正请求都必须携带客户端读取到的 `fencing_token`，一旦版本过期立刻抛出 `409 Conflict`。
  3. `bound_draft()` 每次执行前重算整条 `FrozenDossier → DraftV1 → CriticReport → DraftV2 → HumanRevision` 的父子哈希链，防篡改且防陈旧草案被误执行。

---

## 支柱五：HITL 人工终审、审批超时回退、幂等结算与逆向冲正

### Q8：点击“执行结算”时网络超时，前端重试会不会重复打款？如果打错了怎么兜底？
- **幂等账本 + 唯一约束**：`IdempotencyRecord` 以 `(case_id, operation, key)` 建联合唯一索引，并校验 `request_hash` 防止同一 Key 复用不同载荷；`ActionRecord` 对 `(case_id, kind)` 建唯一约束，数据库层兜底单案仅允许一笔 `SETTLE`。
- **审批超时回退**：`HumanReview.expires_at` 到期且未结算时，触发 `expire_approval` 递增 `fencing_token` 并将状态回退至 `VERIFIED` 重审。
- **资金逆向冲正**：已结算案件支持调用 `POST /api/cases/{cid}/compensate` 生成带唯一外部回执号的 `REVERSE` 记录并将状态收口为 `CLOSED / COMPENSATED`。

---

## 支柱六：RabbitMQ 事务 Outbox、多实例 SSE 断线续传与工程化治理

### Q9：为什么不用内存队列发异步通知？多实例部署下前端 SSE 断线怎么保证不丢事件？
- **事务 Outbox**：业务落库与 `outbox_events` 写在同一事务内，杜绝“数据库提交成功但 MQ 投递丢失”的双写不一致；中继器配合 `FOR UPDATE SKIP LOCKED` 并发认领 + Publisher Confirms + 死信队列 `arbitraflow.dlq`，并提供 `/api/ops/outbox` 与 `/api/ops/outbox/replay` 支持运维可视化排障和重放。
- **多实例 SSE 断线续传**：所有事件先持久化至 `StreamEvent`（单调递增 `id`），再经 Redis Pub/Sub 跨实例广播；前端重连携带 `Last-Event-ID` 先从数据库补齐缺失区间，再无缝切回实时订阅。

### Q10：如何保证这套系统不是一次性的“简历玩具”？
- **自动化验证闭环**：后端 96 项 `pytest`（覆盖隔离、检查点续跑、审批过期、幂等并发、架构分层依赖约束）+ 前端原生 `node --test` 单元测试 + GitHub Actions CI + Prometheus 告警规则单测（`promtool`）+ 一键全栈冒烟脚本 `scripts/stack-test.sh` + 零后端离线体验模式（Standalone Demo Mode）。
