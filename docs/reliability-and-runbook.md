# ArbitraFlow 可靠性设计、故障演练与运维手册

本文档说明 `ArbitraFlow` 在高并发、跨天挂起、第三方模型抖动、消息中间件异常及资金结算敏感场景下的可靠性边界、监控告警与故障恢复步骤。

---

## 1. 并发控制与状态一致性的四道防线

| 防线 | 实现位置 | 解决的问题 |
|---|---|---|
| **分布式案件互斥锁** | `backend/app/infra/redis_bus.py` (`case_lock`) | 多实例部署下同一案件同时收到买家发言、商家举证或管理员冻结请求时串行化写入，防止状态撕裂 |
| **数据库行锁 + 单调 `fencing_token`** | `backend/app/db/models.py` (`version_id_col`) + `state_machine.py` (`mutate`) | 即使分布式锁因 GC/网络抖动失效，旧审批或过期请求仍会因 `fencing_token` 不匹配返回 `409 Conflict` |
| **确定性 6 阶段状态机** | `backend/app/workflows/state_machine.py` (`TRANSITIONS`) | 所有流转必须经过合法有向边，Agent 推理层被 `AgentProfile.forbidden_actions` 硬剥离状态迁移与资金执行权 |
| **草稿哈希 + 幂等键账本** | `backend/app/workflows/executor.py` (`bound_draft` / `previous`) | 终审批复与结算执行强制校验 RFC 8785 规范化 `draft_hash` 链完整性，同一 `Idempotency-Key` 重复点击仅生成一条 `ActionRecord` |

---

## 2. 长周期挂起、超时冻结与审批过期回退

1. **跨天举证与崩溃续跑**：`LangGraph` 裁决图接入 PostgreSQL `Checkpointer`，人工终审在 `interrupt` 处持久化暂停；后端进程重启后，管理员提交终审仍可基于同一 `thread_id` 与 `draft_hash` 无缝 `Command(resume=...)` 续跑。
2. **相对方超时强制冻结（`POST /api/cases/{cid}/freeze-on-timeout`）**：后台定时巡检（每 30 秒 `freeze_expired`）或管理员手动触发，在超过 `deadline` 后标记 `respondent_timeout=true` 并冻结已有材料，避免案件无限期挂起；同时遵循 `TIMEOUT-v2` 条款，不机械推定超时方全责。
3. **审批超时回退重审（`POST /api/cases/{cid}/expire-approval`）**：`HumanReview` 绑定 `expires_at` 有效期；若批准后长期未执行且尚无未冲正的结算记录，自动或手动回退至 `HUMAN_REVIEW / VERIFIED` 并递增 `fencing_token`，旧审批失效须重新签批。
4. **已结算资金逆向冲正（`POST /api/cases/{cid}/compensate`）**：已落库 `SETTLE` 记录的案件支持携带 `action_id` 与 `fencing_token` 执行幂等逆向补偿，写入 `REVERSE` 账本记录并将案件收口为 `CLOSED / COMPENSATED`。

---

## 3. 上下文记忆预算与前缀缓存治理

- **按可见域隔离的分层记忆压缩（`backend/app/harness/context_lens.py`）**：
  - `ContextLens.build_scoped_memory(profile, scope, sources)` 先执行默认拒绝的 `assemble()` 过滤，确保买家记忆永不混入商家发言。
  - 在 `LoopBudget(max_turns=8, max_context_chars=3200, max_memory_chars=600)` 约束下，保留最新完整滑动窗口，并将溢出早期对话确定性压缩为有界摘要 `memory_summary`。
  - 每次接待调用仅把纯数值指标（`compacted_turns`、`recent_turns`、`context_chars`、`context_budget_chars`）经白名单写入 `TraceSpan`，严禁任何用户原文、手机号或邮箱进入追踪日志。
- **静态前缀锁定（Static Prefix Lock）**：`build_prompt()` 使用 RFC 8785 规范化 JSON 固定系统指令、Schema 与不可变冻结卷宗作为 `system` 前缀，仅将动态对话/Critic 反馈放入 `user` 尾部，最大化模型供应商的前缀缓存命中率。

---

## 4. RabbitMQ 事务 Outbox 与死信重放

- 所有关键业务事件（`case.evidence.uploaded`、`case.frozen`、`case.adjudicated`、`case.settlement.executed`、`case.settlement.compensated`）与主状态变更在同一数据库事务内写入 `outbox_events` 表。
- 后台中继器每 2 秒以 `SELECT ... FOR UPDATE SKIP LOCKED` 认领 `PENDING / FAILED` 记录，开启 Publisher Confirms 投递至持久化主题交换机 `arbitraflow.events`；消费失败队列绑定死信交换机 `arbitraflow.dlx` → `arbitraflow.dlq`。
- **运维排查与手工重放**：
  - 实时查看台账：`GET /api/ops/outbox`（前端「路由与系统监控」页面可直接可视化查看 `PENDING / PUBLISHED / FAILED` 计数与事件明细）。
  - 恢复 RabbitMQ 后一键重放：`POST /api/ops/outbox/replay`（或点击监控台「立即触发 Outbox 重放」按钮）。

---

## 5. Prometheus 告警规则与应急排查

告警规则与单测位于 [`ops/alerts.yml`](../ops/alerts.yml) 与 [`ops/alert-tests.yml`](../ops/alert-tests.yml)，CI 每次提交自动通过 `promtool` 校验：

| 告警名 | 触发条件 | 建议排查步骤 |
|---|---|---|
| `ArbitraFlowOutboxBacklog` | `arbitraflow_outbox_pending > 20` 持续 3m | 检查 RabbitMQ 容器与磁盘水位，调用 `/api/ops/outbox` 定位卡住路由键 |
| `ArbitraFlowOutboxFailures` | `arbitraflow_outbox_failed > 0` 持续 2m | 查看 `arbitraflow.dlq` 死信原因，恢复下游后执行 `/api/ops/outbox/replay` |
| `ArbitraFlowGuardrailBlockSpike` | 零 Token 护栏拦截率 > 15% 持续 5m | 检查上游模型是否变更输出格式，或核查 `policies` 表中是否存在刚失效条款 |
| `ArbitraFlowApprovalExpirySpike` | 15 分钟内审批过期回退 >= 5 次 | 检查人工审核值班 SLA 与结算执行通道状态 |
| `ArbitraFlowRedisCoordinationDown` | `arbitraflow_redis_up == 0` 持续 1m | 立即恢复 Redis 实例，核查 SSE 重连与分布式锁可用性 |

---

## 6. 故障演练与全栈冒烟验证

在本地或预发环境执行一键启动与 8 步全栈冒烟脚本，验证跨方隔离、FastMCP 边界、时间窗 RRF、状态机、幂等结算、逆向冲正与 Outbox 台账：

```bash
./scripts/dev-up.sh
./scripts/stack-test.sh
```
