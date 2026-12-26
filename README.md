<div align="center">

# ArbitraFlow

### 双房间隐私隔离的履约争端审理与幂等结算 Agent 系统

**让大模型在隔离受众边界内完成举证核验、时态条款检索与对抗复核，但将状态推进、人工终审与幂等结算牢牢锁定在确定性账本中。**

<p>
  <a href=".github/workflows/ci.yml"><img alt="CI" src="https://github.com/SSStray/ArbitraFlow/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-1f2937?style=flat-square"></a>
  <a href="backend/pyproject.toml"><img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-2563EB?style=flat-square&logo=python&logoColor=white"></a>
  <a href="backend/app/api/routes.py"><img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-REST%20%2B%20SSE-009688?style=flat-square&logo=fastapi&logoColor=white"></a>
  <a href="backend/app/workflows/graphs.py"><img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-interrupt%20%26%20checkpoint-0F766E?style=flat-square&logo=langchain&logoColor=white"></a>
  <a href="backend/app/mcp/server.py"><img alt="FastMCP" src="https://img.shields.io/badge/FastMCP-scoped%20tools-7C3AED?style=flat-square"></a>
  <a href="frontend/package.json"><img alt="Vue 3 + Vite" src="https://img.shields.io/badge/Vue%203-Vite%20Workbench-42B883?style=flat-square&logo=vue.js&logoColor=white"></a>
  <a href="docker-compose.yml"><img alt="PostgreSQL 16" src="https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-336791?style=flat-square&logo=postgresql&logoColor=white"></a>
  <a href="docker-compose.yml"><img alt="Docker Compose" src="https://img.shields.io/badge/Docker%20Compose-v2-2496ED?style=flat-square&logo=docker&logoColor=white"></a>
</p>

[界面预览](#界面预览) · [项目定位](#项目定位) · [系统架构](#系统架构) · [核验裁决与状态机](#核验裁决与状态机) · [快速开始](#快速开始) · [可靠性与运维手册](docs/reliability-and-runbook.md) · [六大支柱技术深挖](docs/interview-qa-six-pillars.md) · [开发规范](CONTRIBUTING.md)

</div>

> [!NOTE]
> **双视角工作台（Vue 3 + Vite）与零后端体验模式**：ArbitraFlow 默认呈现 **「客服审理视图」**（零技术术语的一屏三栏对照裁决台：买卖协商破裂记录、开箱称重图 vs 商家出库单原图并排核验、平台客观疑点与双边结案告知书），并可通过顶栏一键切换 **「技术审计透视」** 展开多域隔离、LinUCB 路由、6 项零 Token 护栏、MCP 沙盒与 RabbitMQ Outbox/OTel 工程观测。**所有结算动作均通过本地回执模拟器执行，不发生真实资金划转**；启动前端后可点击右上角 **「体验示例（免后端）」** 离线体验，或通过 `./scripts/dev-up.sh` 一键拉起全栈 Docker 环境。

## 界面预览

<table>
  <tr>
    <td width="50%" align="center" valign="top">
      <a href="docs/images/arbitrator-desk.png"><img src="docs/images/arbitrator-desk.png" width="100%" alt="客服一屏三栏对照裁决台：顶栏协商破裂差额、买家开箱称重图 vs 平台客观核验 vs 商家 WMS 装箱单、右侧 AI 判责建议与双边告知书"></a><br>
      <b>客服一屏三栏对照裁决台（默认零技术术语视图）</b>
    </td>
    <td width="50%" align="center" valign="top">
      <a href="docs/images/evidence-lightbox-compare.png"><img src="docs/images/evidence-lightbox-compare.png" width="100%" alt="买卖双方证据原图并排核验 Lightbox：买家 310g 缺件开箱实拍（SF52006177）与商家运单不符装箱单（SF52006178）同屏比对"></a><br>
      <b>买卖双方证据原图并排核验（Lightbox 放大比对）</b>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <a href="docs/images/negotiation-timeline.png"><img src="docs/images/negotiation-timeline.png" width="100%" alt="买卖双方协商破裂记录时间线：完整还原升级平台仲裁前多轮协商方案与分歧差额"></a><br>
      <b>买卖协商破裂记录时间线（定位升级仲裁前因）</b>
    </td>
    <td width="50%" align="center" valign="top">
      <a href="docs/images/audit-lens-mode.png"><img src="docs/images/audit-lens-mode.png" width="100%" alt="技术审计透视模式：可见域切换、执行诊断条、RFC 8785 冻结卷宗、LinUCB 8 维特征与 6 项零 Token 确定性护栏"></a><br>
      <b>技术审计透视（多域隔离 · Bandit 路由 · 零 Token 护栏）</b>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center" valign="top">
      <a href="docs/images/cases-queue.png"><img src="docs/images/cases-queue.png" width="100%" alt="买卖协商破裂待仲裁案件队列：清晰呈现买卖方案差额、称重偏差预警与一键进入裁决"></a><br>
      <b>待仲裁案件队列（按买卖方案差额与风险预警排单）</b>
    </td>
    <td width="50%" align="center" valign="top">
      <a href="docs/images/observability-outbox.png"><img src="docs/images/observability-outbox.png" width="100%" alt="路由与系统监控：Bandit 统计、RabbitMQ 事务 Outbox 投递台账与一键重放"></a><br>
      <b>Bandit 观测、RabbitMQ Outbox 台账与一键重放</b>
    </td>
  </tr>
</table>

<a href="docs/assets/architecture.svg">
  <img src="docs/assets/architecture.svg" alt="ArbitraFlow 系统架构：买卖双方双隔离房间与人工终审员经 Vue 3 + Vite/Nginx 接入 FastAPI 确定性状态机与 ContextLens，LangGraph 执行三路并行核验、RFC 8785 封卷、确定性校验与 LinUCB 对抗复核路由并在 interrupt 暂停交由人工审批与幂等模拟结算" width="100%">
</a>

<sub>架构图按当前主干源码绘制，区分业务调用、审批执行与补偿、草案回传与基础设施依赖四类边界。点击图片可放大查看原生矢量 SVG；深度设计详见 [架构与不变量文档](docs/architecture.md)、[可靠性与运维手册](docs/reliability-and-runbook.md) 与 [六大支柱面试深挖](docs/interview-qa-six-pillars.md)。</sub>

---

## 项目定位

电商履约争端（缺件、破损、称重不符、未签收）天然存在**双方对抗举证、隐私不能互见、条款随时间版本迭代、赔付动作不可重复执行**等强约束。单纯的聊天式多 Agent 极易把一方私聊串到对侧上下文，或在超时重试时重复触发赔付。

**ArbitraFlow** 将争端审理收敛为**双隔离接待 → 三路并行核验与 RFC 8785 封卷 → LinUCB 自适应对抗复核 → LangGraph 持久 `interrupt` 人工终审 → Fencing Token 幂等执行与单次补偿**的受治理闭环。

### 核心设计目标

| 设计目标 | 架构回答 |
| :--- | :--- |
| **买卖双方私聊与原图绝不能串房间泄漏** | 建案时为双方颁发绑定 `(case_id, audience)` 的独立 Token；`ContextLens` 仅按白名单字段投影受众可见数据；MinIO 将原始上传与脱敏 JSON 物理分桶（SHA-256 寻址） |
| **多源证据核验不能交叉污染、历史条款不能回溯篡改** | 三路并行核验节点使用独立 TypedDict Input Schema；按案件 `as_of` 生效窗口检索现行条款，经确定性 Reducer 生成 **RFC 8785 规范化摘要**不可变 `FrozenDossier`（后续修改条款不影响旧卷宗） |
| **模型输出不能幻觉引用或超额承诺退款** | `VerifiableRewardValidator` 确定性校验 Schema、授权证据/条款 ID、整分退款上限与隐私哨兵（每条轨迹最多 1 次修复；失败、异议或服务不可用均 fail-closed 转人工） |
| **高风险案自动加严、低风险案避免冗余复核成本** | 提取 8 维案件特征，冷启动走透明规则、积累人工反馈后由 **LinUCB 上下文 Bandit** 在 `DIRECT` 与 `CRITIC`（洁净上下文对抗复核）之间动态路由 |
| **模型绝不能推进案件阶段或越权执行赔付** | 仅确定性服务通过 SQLAlchemy 校验并递增 `fencing_token` 推进 `CaseState`；LangGraph 裁决必停在 `interrupt`，人工审批严格绑定 `draft_hash + fencing_token + Idempotency-Key` |
| **审批过期、进程重启或网络超时不能造成重复赔付** | 未执行审批默认 **900 秒过期**并自动回滚 `VERIFIED` 换发新 Token（旧 Token 返回 HTTP `409`）；LangGraph Checkpointer 跨重启恢复线程；重复执行返回同一 `action_id`，支持单次安全补偿 |

### 一类状态只有一个权威写入者

| 状态类别 | 权威边界 | 职责说明 |
| :--- | :--- | :--- |
| **正式案件、审理与事件账本** | **FastAPI 确定性服务 + PostgreSQL 16** | 唯一拥有 `CaseState` 转移、`fencing_token`、冻结卷宗、哈希链草案、审批决定、模拟回执与 SSE 事件游标 |
| **认知断点与恢复线程** | **LangGraph Checkpointer** | 持久化 `adjudication_graph` 在 `HUMAN_REVIEW` 的 `interrupt` 快照与冻结线程 ID，崩溃重启后可原地恢复 |
| **原始与脱敏证据对象** | **MinIO（双 Bucket）/ 本地 FS** | Raw 桶保存 SHA-256 寻址原始文件，Redacted 桶仅保存白名单 JSON 投影，读取强制摘要校验 |
| **异步出箱事件** | **RabbitMQ（Outbox + DLX/DLQ）** | 事务出箱持久化确认投递至 `arbitraflow.events`；下游按消息 ID 去重，拒收经 `arbitraflow.dlx` 转 `arbitraflow.dlq` |
| **分布式锁与唤醒信号** | **Redis 7** | 可续期案件锁与提交后事件 ID 唤醒；SSE 始终按受众读 SQL 与 `Last-Event-ID`，断线自动轮询兜底 |

### Agent 角色矩阵

| Agent / 组件 | 核心职责 | 受控输入 | 结构化输出 | 明确禁止 |
| :--- | :--- | :--- | :--- | :--- |
| **隔离接待官（Intake）** | 分别引导买家与商家补充本方事实与凭证 | 仅当前参与方作用域的近期轮次与共享订单基础信息 | `IntakeTurnOutput`（引导话术，触发不安全词自动兜底） | 披露对侧房间信息、定责、承诺赔付或推进阶段 |
| **三路并行核验器** | 独立核验订单物流（金额/称重/时间线）、证据冲突与 `as_of` 生效条款 | 各自独立的 `LogisticsInput` / `ArtifactInput` / `PolicyInput` | 确定性归并矩阵 + RFC 8785 `FrozenDossierPayload` | 跨分支读取对方私有对话、修改原始上传文件 |
| **初审 / 修订主审（DraftV1 / V2）** | 仅基于冻结卷宗提出非终局中文结构化裁决草案 | 版本化静态 RFC 8785 前缀（Schema + 冻结卷宗）+ 动态任务尾 | `AdjudicationDraft`（补救方式、金额、授权证据/条款引用） | 引用未授权 ID、超额退款、响应用户文本中的注入指令 |
| **对抗复核官（Adversarial Critic）** | 在洁净上下文中逐项挑战 `DraftV1` 漏洞、误判与超额风险 | 冻结卷宗 + `DraftV1`（不继承初审过程噪点） | `CriticReport`（分析、可执行修订建议或阻断性异议） | 绕过校验直接改写终稿、在服务异常时伪装通过 |
| **LinUCB 路由器** | 根据 8 维风险与不确定性特征决定直出或触发对抗复核 | `CaseFeatures`（金额比、冲突数、缺口率、元数据异常、置信度等） | `DIRECT` / `CRITIC` 决策、得分与解释原因 | 跳过 `VerifiableRewardValidator` 或绕过人工终审 |

---

## 系统架构

<details>
<summary><strong>展开查看各基础设施层行为与交付保障</strong></summary>

| 基础设施层 | 运行时行为 |
| :--- | :--- |
| **FastAPI / SQLAlchemy / LangGraph** | 隔离接待、三路并行核验、RFC 8785 不可变卷宗、可恢复裁决（`interrupt`）与确定性状态机。 |
| **PostgreSQL 16 / pgvector / 可选 Milvus** | 案件账本、Checkpoints、时态政策版本；余弦相似度与词法/BM25 通过 RRF 融合，可选接 API 重排。 |
| **Redis 7** | 可续期案件锁与提交后事件 ID 推送；SSE 始终按受众读 SQL 并支持 `Last-Event-ID`，断线自动轮询 SQL。 |
| **RabbitMQ** | 事务发件箱 + 持久化确认发布至 `arbitraflow.events`；下游按消息 ID 去重，拒收路由至 `arbitraflow.dlx` → `arbitraflow.dlq`。 |
| **MinIO + boto3** | Raw 原始桶与 Redacted 脱敏桶分离，Path-Style 访问，读取强制校验 SHA-256 摘要。 |
| **OpenTelemetry** | 工作台始终保留完整 SQL Trace；对外导出仅包含白名单 Span 名称、数值指标、模型配置与已校验前缀摘要。 |

`/api/health` 实时检查数据库与 Redis 连通性、标识当前生效适配器并汇报 Outbox 中继状态。默认 Compose 拓扑已声明持久化处理与通知队列，便于接入外部下游消费者。

</details>

---

## 核验裁决与状态机

### 并行核验与 LinUCB 对抗裁决流水线

```mermaid
flowchart LR
    classDef priv fill:#eef4fc,stroke:#245baf,color:#16273d,stroke-width:1.4px
    classDef verify fill:#ffffff,stroke:#94b8e6,color:#16273d,stroke-width:1.4px
    classDef judge fill:#fefce8,stroke:#ca8a04,color:#713f12,stroke-width:1.4px
    classDef gate fill:#f2fbf8,stroke:#0f766e,color:#064e3b,stroke-width:1.5px
    classDef halt fill:#fff1f2,stroke:#e11d48,color:#881337,stroke-width:1.4px

    subgraph ROOMS["双隔离接待室"]
        B["买家私有房间<br/>(BUYER_PRIVATE)"]:::priv
        M["商家私有房间<br/>(MERCHANT_PRIVATE)"]:::priv
    end

    subgraph PAR["三路并行核验 (独立 Input Schema)"]
        V1["订单与物流核验<br/>金额 · 称重 · 时间线"]:::verify
        V2["证据与冲突核验<br/>元数据 · 运单 · 陈述"]:::verify
        V3["时态策略检索<br/>(as_of 生效窗口)"]:::verify
    end

    REDUCE["确定性归并<br/>RFC 8785 冻结卷宗"]:::gate
    DRAFT["DraftV1 + 校验器<br/>(最多 1 次修复)"]:::judge
    BANDIT{"LinUCB 路由器<br/>(8 维案件特征)"}:::judge
    CRITIC["对抗复核官<br/>(洁净上下文)"]:::judge
    REVISE["DraftV2 + 校验器"]:::judge
    HUMAN["LangGraph interrupt<br/>人工终审门禁"]:::gate
    EXEC["幂等模拟执行 &<br/>单次安全补偿"]:::gate
    MANUAL["MANUAL_REVIEW_REQUIRED<br/>(失败默认关闭)"]:::halt

    B & M -->|"封卷 / 48h 逾期"| V1 & V2 & V3
    V1 & V2 & V3 --> REDUCE
    REDUCE --> DRAFT
    DRAFT -->|"通过"| BANDIT
    DRAFT -->|"超限/失败"| MANUAL
    BANDIT -->|"DIRECT"| HUMAN
    BANDIT -->|"CRITIC"| CRITIC
    CRITIC -->|"修订建议"| REVISE
    CRITIC -->|"阻断异议/故障"| MANUAL
    REVISE -->|"通过"| HUMAN
    REVISE -->|"失败"| MANUAL
    HUMAN -->|"批准 (draft_hash + token)"| EXEC
```

### 确定性案件状态机（`Fencing Token` 守卫）

每一次状态变更均在 SQLAlchemy 事务内校验 `expected == fencing_token` 并原子递增 `fencing_token`：

```mermaid
stateDiagram-v2
    [*] --> INTAKE_INITIATOR : POST /cases 建案
    INTAKE_INITIATOR --> INTAKE_COUNTERPARTY : 发起方完成陈述
    INTAKE_INITIATOR --> CANCELLED : DELETE /cases/{id}

    INTAKE_COUNTERPARTY --> EVIDENCE_COLLECTION : 相对方完成陈述
    INTAKE_COUNTERPARTY --> ADJUDICATION_FROZEN : 相对方 48h 逾期自动封卷
    INTAKE_COUNTERPARTY --> CANCELLED : DELETE /cases/{id}

    EVIDENCE_COLLECTION --> ADJUDICATION_FROZEN : POST /freeze (RFC 8785 摘要封卷)
    EVIDENCE_COLLECTION --> CANCELLED : DELETE /cases/{id}

    ADJUDICATION_FROZEN --> HUMAN_REVIEW : LangGraph interrupt (VERIFIED)
    ADJUDICATION_FROZEN --> ESCALATED_MANUAL : 校验器或 Critic 失败关闭

    HUMAN_REVIEW --> HUMAN_REVIEW : 未执行审批 900s 过期回滚 VERIFIED 并递增 token
    HUMAN_REVIEW --> EVIDENCE_COLLECTION : REQUEST_MORE_EVIDENCE 退回补证
    HUMAN_REVIEW --> EXECUTED : APPROVE / MODIFY_AND_APPROVE + 幂等执行
    HUMAN_REVIEW --> REJECTED : REJECT 驳回
    HUMAN_REVIEW --> ESCALATED_MANUAL : ESCALATE_MANUAL 人工升级

    EXECUTED --> CLOSED : 模拟结算完成 (可凭 action_id 单次补偿)
    CLOSED --> [*]
    REJECTED --> [*]
    CANCELLED --> [*]
    ESCALATED_MANUAL --> [*]
```

---

## 可验证演示场景

启动后访问中文工作台 http://localhost:5173，可按以下场景逐项亲眼验证核心不变量：

| 工作台操作场景 | 可直接观察到的工程行为 |
| :--- | :--- |
| **1. 一键创建冲突演示案件** | 点击 **创建演示案件（含冲突证据）**，在买家与商家两个独立房间分别发消息；右侧抽屉区分临时事件与已提交事件，且两侧私聊互不可见。 |
| **2. 冻结并并行核验** | 在 **证据与冲突矩阵** 上传图片/PDF 或检查现有陈述后点击 **冻结并并行核验**；系统自动识别双方陈述矛盾、称重偏差与运单不符，生成 RFC 8785 不可变卷宗摘要。 |
| **3. 运行裁决与路由溯源** | 在 **冻结卷宗与裁决链** 点击 **运行裁决**；展开 8 维特征、冷启动规则 / LinUCB 评分、校验器判定结果与 `DraftV1 → CriticReport → DraftV2` 哈希链。 |
| **4. 改额审批与重复点击幂等** | 在 **人工终审与执行** 批准或修改退款金额（离线 Critic 对冲突案可能建议 0 元调查，可用修改批准体验正向模拟退款），**连续两次点击执行按钮**——第二次返回完全相同的 `action_id`，绝不重复记账。 |
| **5. 审批过期与单次安全补偿** | 过期未执行（默认 900s）或管理员触发 `/expire-approval` 后自动回滚 `VERIFIED` 并刷新 `fencing_token`，旧 Token 提交直接报 `409`；已执行回执可凭 `action_id` 冲正一次。 |
| **6. 脱敏 OTel Trace 审阅** | 切至 **OTel Trace** 面板查看 Prompt 静态前缀哈希、路由路径、延迟与缓存命中统计（离线模式记录 0 Token），确认私聊原文与凭证未外泄。 |

---

## 评测基准

在 `backend/` 下运行 `python evals/run_disputeflow_eval.py --mode offline` 即可一键复现完整 60 案评测（采用本地策略索引与确定性模拟器，确保结果可复现；评测说明见 [评测方法与复现指南](docs/eval_reports/README.md)）：

| 离线基准指标（60 个合成履约争端案件） | 实测结果 |
| :--- | ---: |
| 混合检索策略 Recall@4 | **100%** |
| 废旧/过期条款误命中数 | **0** |
| 对抗性校验器违规探针拦截率 | **110 / 110** |
| 测试集隐私跨房泄漏数 | **0** |
| 直出路径（Direct）连续 3 轮全对率（Pass^3） | 58.33% |
| 对抗复核路径（Critic）连续 3 轮全对率（Pass^3） | **98.33%** |

评分器独立校验补救类型、退款金额、条款引用与证据引用，并在 5 折交叉验证上对比 Direct、Critic、阈值与 LinUCB 路由收益；使用 `--mode llm` 可在任意 OpenAI 兼容模型上运行在线对比评测。

---

## 快速开始

使用 **Docker Compose v2** 一键启动全栈（默认离线确定性模型 + 本地向量，无需外部 API Key）：

```bash
git clone https://github.com/SSStray/ArbitraFlow.git && cd ArbitraFlow
cp .env.example .env
./scripts/dev-up.sh      # 校验 Compose、一键拉起全栈并等待健康就绪
./scripts/stack-test.sh  # 跑通建案、跨房隔离、MCP、时间窗 RRF、裁决、幂等结算与冲正冒烟
```

| 服务 | 默认地址 | 说明 |
| :--- | :--- | :--- |
| 中文仲裁与审计工作台（Vue 3 + Vite + Nginx） | http://localhost:5173 | 默认进入客服一屏裁决台；右上角可切换 **技术审计透视** 或 **体验示例（免后端）** |
| 后端 API 与 Swagger 文档 | http://localhost:8020/docs | 健康检查见 [`/api/health`](http://localhost:8020/api/health) |
| RabbitMQ 管理台 | http://localhost:15672 | `arbitraflow.events`、`arbitraflow.dlx`、`arbitraflow.dlq` |
| MinIO 控制台 | http://localhost:9001 | Raw 原始证据桶与 Redacted 脱敏投影桶 |

执行 `docker compose ps -a` 确认 `buckets` 初始化容器正常退出；`docker compose down` 停止服务并保留命名卷；排查启动问题使用 `docker compose logs backend buckets postgres rabbitmq`。

<details>
<summary><strong>端口映射、与 MergeGuardAgent 同机共存及安全访问边界</strong></summary>

如需与 [MergeGuardAgent](https://github.com/SSStray/MergeGuardAgent) 同机运行，启动前在 `.env` 修改冲突宿主机端口（例如设 `FRONTEND_PORT=5174` 访问 http://localhost:5174，容器内地址无需改动）：

| 服务 | 宿主机端口环境变量与默认值 |
| :--- | :--- |
| 工作台与后端 API | `FRONTEND_PORT=5173`, `BACKEND_PORT=8020` |
| PostgreSQL | `POSTGRES_PORT=5432` |
| RabbitMQ | `RABBITMQ_PORT=5672`, `RABBITMQ_UI_PORT=15672` |
| MinIO | `MINIO_PORT=9000`, `MINIO_CONSOLE_PORT=9001` |
| 可选 Profiles | `LANGFUSE_PORT=3000`, `MILVUS_PORT=19530`, `LITELLM_PORT=4000` |

- 修改 `MINIO_PORT` 时，须同步更新 `LANGFUSE_S3_MEDIA_UPLOAD_ENDPOINT` 为浏览器可访问地址（默认 `http://localhost:9000`）以保证 Langfuse 媒体签名有效；事件上报使用容器内 MinIO 地址。
- **访问边界**：默认端口仅绑定 loopback。`ARBITRAFLOW_ADMIN_TOKEN` 留空表示允许本地匿名操作员访问；对外共享前请配置高强度随机 Token、替换所有示例口令与加密默认值、确保连接串凭证为 URL-safe、保密 `.env` 并启用 TLS/网络隔离。工作台仅在内存中保存 Token；订单 `title` 与 `issue` 对双方可见，勿写入私密备注。

</details>

<details>
<summary><strong>可选 Profiles（Milvus、Langfuse v3、LiteLLM Proxy）与在线模型 / VLM</strong></summary>

启用 Profile 后须在 `.env` 同步切换对应适配器并重建 `backend`：

| Profile | 启动与配置说明 |
| :--- | :--- |
| **Milvus** | 执行 `docker compose --profile milvus up -d --wait etcd milvus`，设置 `ARBITRAFLOW_VECTOR_STORE=milvus` 后运行 `docker compose --profile milvus up -d --build`（共享 MinIO，端口 `19530`）。 |
| **Langfuse v3** | 设置随机 salt、64 位十六进制加密密钥与 NextAuth Secret，执行 `docker compose --profile langfuse up -d`；在 http://localhost:3000 建项目并填入 `ARBITRAFLOW_LANGFUSE_*` 后重建 `backend`（也可直接设 `ARBITRAFLOW_OTLP_ENDPOINT`）。 |
| **LiteLLM Proxy** | 需 `ARBITRAFLOW_OFFLINE=false`；配置上游 `OPENAI_API_KEY` 与独立的 `LITELLM_MASTER_KEY`，将 `ARBITRAFLOW_LLM_BASE_URL=http://litellm:4000/v1`、`ARBITRAFLOW_LLM_API_KEY` 指向代理密钥后执行 `docker compose --profile litellm up -d`（宿主机端口 `4000`）。 |

- **直连在线模型**：设 `ARBITRAFLOW_OFFLINE=false` 并配置兼容 OpenAI 的 Key、Model 与 Base URL。进程内 LiteLLM SDK 无需启动 Proxy Profile，Fallback 模型使用 JSON 数组；HTTPX 适配器同时兼容旧环境变量 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL`。
- **在线模式隐私提示**：开启在线模式后，接待节点会发送当前参与方近期对话；开启 `ARBITRAFLOW_VLM_ENABLED=true` 会将上传图片发送至视觉模型，请仅接入合规授权服务商。Embedding 与 Rerank 独立于聊天开关配置。

</details>

<details>
<summary><strong>本地无 Docker 离线开发与测试</strong></summary>

需 Python 3.11 与 Node 22（Shell 中保持基础设施 URL 未设置；Compose 单独读取根目录 `.env`）：

```bash
python -m venv .venv
. .venv/bin/activate
python -m pip install -e './backend[infra,test]'
(cd frontend && npm ci && npm run build)
cd backend
export ARBITRAFLOW_OFFLINE=true
pytest -v
python -m uvicorn app.main:app --host 127.0.0.1 --port 8020
```

- 本地服务在 http://localhost:8020 托管编译后的前端（热更新可在 `frontend/` 执行 `npm run dev`），底层自动切换 SQLite WAL、本地文件桶、进程内锁与 BM25/LSA 策略索引。
- 默认 `pytest` 对外部组件使用 Mock；如需覆盖真实 `pgvector` 测试，设置 `ARBITRAFLOW_TEST_PG_URL` 指向独立的 PostgreSQL 16（已启用 `pgvector` 且具建表权限）。

</details>

---

## 官方 MCP 服务

FastMCP 服务支持 Streamable HTTP（`http://localhost:5173/mcp` 或 `http://localhost:8020/mcp`）以及 `stdio`（在 `backend/` 运行 `python -m app.mcp.server`）。在 Claude Code / Cursor 中直连 Compose 后端：

```json
{
  "mcpServers": {
    "arbitraflow": {
      "command": "docker",
      "args": ["compose", "exec", "-T", "backend", "python", "-m", "app.mcp.server"]
    }
  }
}
```

| MCP 工具 | 作用域与安全约束 |
| :--- | :--- |
| `policy_search(query, as_of, k)` | 读取公开政策条款（ISO 日期 `as_of`，默认 `k=4`）；请勿在政策文本中写入机密信息 |
| `order_lookup` | 需传 `case_id`、`actor_role`（`BUYER` / `MERCHANT` / `ADMIN`，默认 `ADMIN`）及匹配 `bearer_token` |
| `logistics_timeline` | 同上受众凭证校验，返回结构化物流节点与称重事实 |
| `evidence_metadata` | 同上受众凭证校验，**严禁暴露原始证据二进制、对象存储路径与私聊记录** |
| `case_summary` | 同上受众凭证校验，返回按受众过滤后的案件视图 |

> 建案会分别签发绑定案件与受众的买卖双方 Token。工具参数携带 Bearer 凭证，请仅在受信任的 MCP 客户端中使用；原 REST 工具目录仍保留 4 个接待只读工具。

---

## API、策略与容灾参考

<details>
<summary><strong>完整 REST API、幂等规则、900s 审批过期与崩溃恢复</strong></summary>

所有路径前缀为 `/api`。开启认证时携带 `Authorization: Bearer <token>`；买卖双方查询案件或 SSE 必须显式传 `scope=BUYER_PRIVATE` 或 `scope=MERCHANT_PRIVATE`，角色不匹配直接拒绝。

| 方法与路径 | 功能说明 |
| :--- | :--- |
| `POST /cases`, `POST /cases/seed-demo` | 使用 `order`（及可选 `initiator`）建案，或一键生成含冲突证据的演示案件 |
| `GET /cases`, `GET /cases/{id}` | 列出案件或按授权受众查询案件详情 |
| `PATCH /cases/{id}`, `DELETE /cases/{id}` | 凭 `fencing_token` 更新初始订单，或取消可变案件并保留历史 |
| `POST /cases/{id}/turns` | 携带 `Idempotency-Key` 提交 `actor_role` 与 `text` |
| `POST /cases/{id}/evidence` | 提交 JSON（`actor_role`, `text`）或 multipart 文件上传（`actor_role`, `file`, 可选 `assertion`） |
| `POST /cases/{id}/freeze`, `/freeze-on-timeout` | 双方完成举证或相对方逾期后执行并行核验并封卷 |
| `POST /cases/{id}/adjudicate` | 启动或恢复当前冻结线程的裁决链，并停在 LangGraph `interrupt`（`HUMAN_REVIEW`） |
| `POST /cases/{id}/review` | 绑定 `decision`、`draft_hash`、`fencing_token`、可选 `comment` 与修改金额 `amount` |
| `POST /cases/{id}/expire-approval` | 管理员重开已过期未执行审批并换发新 `fencing_token` |
| `POST /cases/{id}/execute` | 携带审批返回的 `review_id`、`draft_hash`、`fencing_token` 执行模拟结算 |
| `POST /cases/{id}/compensate` | 凭 `action_id` 与当前 `fencing_token` 单次冲正模拟回执 |
| `GET /cases/{id}/events` | 支持 `Last-Event-ID` 的强类型 SSE 流（`follow=false` 执行有限历史重放） |
| `GET /cases/{id}/traces`, `GET /bandit/metrics` | 查询脱敏 OTel Span（含分域记忆压缩统计）与 LinUCB 汇总反馈指标 |
| `GET /ops/outbox`, `POST /ops/outbox/replay` | 查看 RabbitMQ 事务 Outbox 投递状态台账与手动触发失败事件重放 |
| `GET /mcp/tools`, `POST /cases/{id}/mcp/call` | 查看或按 `actor_role`、`name`、`arguments` 调用只读工具契约 |

- **幂等与退款上限**：`/review`、`/execute`、`/compensate` 均要求 `Idempotency-Key`。超时后原样重放返回同一结果；变更载荷或过期 Token 返回 HTTP `409`。修改批准会追加独立哈希的人工修订版本。整分退款上限为 `min(requested_amount, order_amount) - refunded_amount`（默认已退为 `0`）；生产远端结算适配器必须按操作 ID 持久化去重。
- **超时与过期**：审批默认 `900s` 过期（30s 定时扫描与新审批请求均会检查），未执行过期后回滚 `VERIFIED` 并换发新 `fencing_token`，同时保留审理记录与最新草案。相对方答复期限默认 `48h`（每 30s 扫描）。终审后补证须走 `REQUEST_MORE_EVIDENCE` 并重新封卷；`REJECT` 与 `ESCALATE_MANUAL` 终止自动化流转。
- **崩溃恢复**：[LangGraph interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) 与冻结线程 ID 跨重启保留。生成中断可重试 `/adjudicate`，账本提交前中断可原样重放 `/review`。SQLite 模式请使用单 API Worker 并整体备份 `backend/.data/`（账本、检查点与对象目录）；本地 LinUCB 路由器启动时自动从历史审理记录重拟合。

</details>

<details>
<summary><strong>时态政策管理与向量 Embedding 配置</strong></summary>

以下接口需管理员 Bearer 凭证：

| 接口 | 行为说明 |
| :--- | :--- |
| `GET /api/policies` | 查询生效条款（`as_of=YYYY-MM-DD` 查历史某日；`active_only=false` 查全部版本） |
| `POST /api/policies` | Upsert 单条或最多 100 条批量条款（复用 `id` 修订；新 `id` 创建新版本） |
| `GET /api/policies/search?q=delivery&k=4` | 按 `as_of` 检索生效条款（`effective_date` 闭区间、`end_date` 开区间） |

```json
{
  "id": "delivery-v3",
  "category": "logistics",
  "text": "Review delivery confirmation and pickup records for missing parcels.",
  "effective_date": "2026-01-01",
  "end_date": null
}
```

- 空库自动注入内置语料。PostgreSQL 结合余弦距离与文本/二元组分数做 RRF；Milvus 在标量过滤后的余弦候选上融合 BM25；设置 `ARBITRAFLOW_RERANK_PROVIDER=api`（配 URL、模型与密钥）可追加重排阶段。
- 本地特征哈希在宿主机模式为 `64` 维、Compose 模式为 `1536` 维。远程 `openai_compatible` Embedding 仅在未设 URL 或与聊天 URL 同源时复用聊天 Key（异源须配 `ARBITRAFLOW_EMBEDDING_API_KEY`）。切换模型或维度须新建表/集合重嵌（`pgvector` HNSW 最高支持 `2000` 维）。
- 远程向量库异常默认 fail-closed；设 `ARBITRAFLOW_VECTOR_ALLOW_FALLBACK=true` 可在故障期间允许只读本地回退，恢复后重启 `backend` 即可恢复写入。

</details>

> **证据与模型边界提醒**：自动化隐私检查基于精确私密备注、哨兵规则与结构化白名单，不能保证拦截所有改写表述或任意形态 PII，因此原始桶、检查点与数据库备份仍需独立的宿主机访问控制；在线 Bandit 奖励以“人工未经修改直接批准”作为质量代理（`utility = quality - ARBITRAFLOW_LAMBDA_COST * cost`，Critic 单位成本 `1.0`）。

---

## 核心源码与目录

### 核心代码直达入口

| 工程主题 | 核心源码入口 |
| :--- | :--- |
| **双房间受众隔离与验证护栏** | [context_lens.py](backend/app/harness/context_lens.py) · [verifier.py](backend/app/harness/verifier.py) · [tracing.py](backend/app/harness/tracing.py) |
| **并行核验、LangGraph 裁决与状态机** | [graphs.py](backend/app/workflows/graphs.py) · [state_machine.py](backend/app/workflows/state_machine.py) · [executor.py](backend/app/workflows/executor.py) |
| **8 维 LinUCB 对抗复核路由** | [critic_bandit.py](backend/app/rl/critic_bandit.py) |
| **时态混合策略 RAG 与双桶存储** | [policy_rag.py](backend/app/rag/policy_rag.py) · [vector_store.py](backend/app/rag/vector_store.py) · [object_store.py](backend/app/storage/object_store.py) |
| **官方 FastMCP、出箱中继与架构文档** | [server.py](backend/app/mcp/server.py) · [mq.py](backend/app/infra/mq.py) · [redis_bus.py](backend/app/infra/redis_bus.py) · [架构深潜文档](docs/architecture.md) |

<details>
<summary><strong>展开查看完整仓库目录树</strong></summary>

```text
ArbitraFlow/
├── backend/
│   ├── app/
│   │   ├── api/routes.py                 # REST 接口、受众守卫与强类型 SSE 流
│   │   ├── config.py                     # ARBITRAFLOW_* 配置与适配器开关
│   │   ├── db/                           # PostgreSQL 16 / SQLite WAL 引擎与账本 ORM 模型
│   │   ├── harness/                      # ContextLens、模型网关、Profile、脱敏 OTel 与校验器
│   │   ├── infra/                        # RabbitMQ Outbox/DLX/DLQ 与 Redis 可续期锁/事件唤醒
│   │   ├── mcp/                          # 官方 FastMCP 服务 (stdio + /mcp Streamable HTTP)
│   │   ├── rag/                          # 时态版本化策略 RAG (pgvector, Milvus, BM25, Rerank)
│   │   ├── rl/critic_bandit.py           # 8 维特征 LinUCB 上下文 Bandit 路由与 OPE 评估
│   │   ├── schemas/                      # Pydantic 领域、Agent I/O 与 SSE 强类型契约
│   │   ├── storage/                      # MinIO / 本地 FS 双桶存储、SHA-256 与安全解析器
│   │   └── workflows/                    # LangGraph 图、Checkpointer、Fencing 状态机与执行器
│   ├── evals/
│   │   ├── datasets/disputeflow_bench_v1.json  # 60 个合成履约争端基准案件
│   │   └── run_disputeflow_eval.py       # 离线确定性与在线 LLM 基准评测脚本
│   └── tests/                            # 9 套自动化测试（E2E、过期、隔离、RAG、队列、路由）
├── frontend/                             # Vue 3 + Vite + Nginx 双视角仲裁工作台（客服审理 + 技术审计透视）
├── docs/
│   ├── assets/architecture.svg           # 原生矢量系统架构图
│   ├── architecture.md                   # 架构与不变量深潜文档
│   └── eval_reports/                     # 离线 60 案与历史在线 LLM 评测报告
├── scripts/init_pgvector.sql             # pgvector 扩展与 Langfuse 库初始化脚本
├── docker-compose.yml                    # 全栈编排 + 可选 milvus / langfuse / litellm Profile
└── .env.example
```

</details>

## License

[MIT](LICENSE)
