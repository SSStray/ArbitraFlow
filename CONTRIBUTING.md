# 开发与贡献规范

本文档定义 `ArbitraFlow` 的代码分层约束、本地验证命令、可靠性边界与提交约定，确保多人协作或持续演进不破坏核心隔离与幂等保证。

## 目录职责与依赖方向

```text
backend/app/
├── schemas/    # 领域模型与严格契约（不得反向依赖 api / workflows / infra）
├── harness/    # Profile、ContextLens 记忆隔离、零 Token 护栏、模型网关与 OTel 脱敏（不得依赖 api）
├── rag/        # 版本化政策条款与 BM25 + 向量 RRF 检索（不得依赖 api / workflows）
├── mcp/        # 官方 FastMCP 只读工具注册与权限过滤
├── rl/         # LinUCB 条件 Critic 路由
├── infra/      # Redis 分布式锁/SSE 总线、RabbitMQ 事务 Outbox 中继
├── workflows/  # 6 阶段确定性状态机、LangGraph 编排与幂等执行器
└── api/        # FastAPI 路由、鉴权与异常映射
```

`backend/tests/test_memory_and_ops.py` 中的 `test_backend_layering_boundaries` 会在 CI 中自动校验以上依赖方向。

```text
frontend/src/
├── api/        # 全量后端 API 客户端与 Demo Mode 透明路由
├── demo/       # 零后端独立交互体验引擎（不依赖服务端即可运行）
├── lib/        # 领域常量、场景预设与金额护栏格式化工具
├── components/ # AppShell、诊断条、右侧风控侧栏、工作区标签与弹窗
└── pages/      # 5 大业务模块页面（案件队列 / 审理台 / 条款库 / MCP 沙盒 / 监控）
```

## 本地验证命令

### 后端单测与分层校验

```bash
cd backend
pip install -e ".[test]"
pytest -q
```

### 前端单测与生产构建

```bash
cd frontend
npm ci
npm test
npm run build
```

### 一键启动全栈与真实冒烟测试

```bash
./scripts/dev-up.sh
./scripts/stack-test.sh
```

### Prometheus 告警规则校验

```bash
docker run --rm --entrypoint /bin/promtool -w /rules -v "$PWD/ops:/rules:ro" prom/prometheus:v3.2.1 check rules alerts.yml
docker run --rm --entrypoint /bin/promtool -w /rules -v "$PWD/ops:/rules:ro" prom/prometheus:v3.2.1 test rules alert-tests.yml
```

## 安全与提交规范

- 任何新字段写入 `TraceSpan` 前必须经由 `backend/app/harness/tracing.py` 的白名单过滤，禁止记录用户原始陈述、手机号、邮箱或密钥。
- 不要提交 `.env`、`node_modules`、`dist` 或本地运行数据目录。
- Commit 遵循 `<type>(<scope>): <中文说明>` 格式（例如 `feat(frontend): 增加零后端离线体验示例模式与前端单元测试`）。
