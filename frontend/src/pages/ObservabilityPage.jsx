import React from "react";
import {
  Activity,
  RefreshCw,
  Database,
  Server,
  HardDrive,
  Radio,
  Cpu,
  Wrench,
  Layers,
  Workflow,
  CheckCircle2,
  AlertTriangle,
  Gauge,
  Scale,
  RotateCcw,
} from "lucide-react";
import { STATE_META, caseNumber, formatDateTime } from "../lib/constants";
import { MetricTile } from "../components/UiPrimitives";

const COMPONENT_META = {
  database: { label: "主关系型数据库", icon: Database, role: "事务状态机与 LangGraph Checkpointer" },
  vector_store: { label: "向量与 RRF 检索层", icon: Layers, role: "pgvector / 混合条款检索" },
  object_store: { label: "证据对象存储", icon: HardDrive, role: "MinIO / 本地不可变原件存证" },
  redis: { label: "分布式锁与 SSE 总线", icon: Radio, role: "多实例并发锁与事件 Pub/Sub" },
  rabbitmq: { label: "异步 Outbox 队列", icon: Server, role: "事务发件箱投递与死信队列" },
  mcp: { label: "只读工具协议栈", icon: Wrench, role: "官方 FastMCP 只读取证服务" },
  llm_mode: { label: "模型网关路由模式", icon: Cpu, role: "LiteLLM 多模型回退 / 离线确定性模式" },
};

function isComponentHealthy(value) {
  if (!value) return false;
  const v = String(value).toLowerCase();
  return !(v.includes("unavail") || v.includes("error") || v.includes("fail"));
}

export function ObservabilityPage({
  cases,
  bandit,
  health,
  outbox,
  busy,
  onRefresh,
  onReplayOutbox,
  onSelectCase,
}) {
  const obs = bandit?.observations ?? 0;
  const criticCount = bandit?.critic_count ?? 0;
  const criticPct = obs > 0 ? `${((criticCount / obs) * 100).toFixed(1)}%` : "0.0%";
  const approvalPct =
    obs > 0 ? `${((bandit?.approval_rate ?? 0) * 100).toFixed(1)}%` : "冷启动";

  const stateCounts = {};
  for (const c of cases) {
    stateCounts[c.state] = (stateCounts[c.state] || 0) + 1;
  }

  const components = health?.components || {};
  const counts = outbox?.counts || { PENDING: 0, PUBLISHED: 0, FAILED: 0 };

  return (
    <div className="page-scroll">
      <div className="page-container">
        <div className="page-header">
          <div>
            <div className="page-eyebrow">Policy Routing Telemetry · Outbox Ledger · Health</div>
            <h1>Bandit 路由观测、Outbox 台账与健康矩阵</h1>
            <p>
              实时监控 LinUCB 条件 Critic 路由效果、RabbitMQ 事务 Outbox 投递与失败重放，以及 7 大基础设施组件运行状态。
            </p>
          </div>
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={onRefresh}
          >
            <RefreshCw />
            实时探测刷新
          </button>
        </div>

        {/* Bandit KPI Strip */}
        <section className="kpi-grid">
          <MetricTile
            icon={Workflow}
            label="Bandit 累计反馈样本"
            value={obs}
            sub="每次人工终审后回流在线更新权重"
          />
          <MetricTile
            icon={Scale}
            label="Critic 升级触发率"
            value={criticPct}
            sub={`累计触发对抗复核 ${criticCount} / ${obs} 次`}
          />
          <MetricTile
            icon={CheckCircle2}
            label="人工直接批准率"
            value={approvalPct}
            sub="衡量建议方案无需人工改价的首过表现"
          />
          <MetricTile
            icon={Gauge}
            label="成本惩罚系数 λ"
            value={bandit?.lambda_cost != null ? Number(bandit.lambda_cost).toFixed(2) : "—"}
            sub="Reward = Quality − λ · CriticCost"
          />
        </section>

        {/* Outbox Transactional Ledger & Replay */}
        <section className="card">
          <div className="card-pad" style={{ paddingBottom: 14 }}>
            <div className="card-head" style={{ marginBottom: 10 }}>
              <h3 className="card-title">
                <Server />
                RabbitMQ 事务 Outbox 投递台账（<code>GET /api/ops/outbox</code>）
              </h3>
              <div className="actions-row">
                <span className="pill emerald">已投递 {counts.PUBLISHED}</span>
                <span className={`pill ${counts.PENDING > 0 ? "amber" : ""}`}>
                  待投递 {counts.PENDING}
                </span>
                <span className={`pill ${counts.FAILED > 0 ? "crimson" : ""}`}>
                  失败待重放 {counts.FAILED}
                </span>
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={busy}
                  onClick={onReplayOutbox}
                >
                  <RotateCcw size={13} />
                  立即触发 Outbox 重放
                </button>
              </div>
            </div>
            <div style={{ fontSize: 12.5, color: "var(--muted)" }}>
              所有状态流转与结算事件均先与业务表同事务写入 <code>outbox_events</code>，再由中继器配合 <code>FOR UPDATE SKIP LOCKED</code> 投递至 RabbitMQ（Broker 状态：<code>{outbox?.broker_status || "—"}</code>）。
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 70 }}>ID</th>
                  <th style={{ width: 130 }}>案件号</th>
                  <th>路由键（Routing Key）</th>
                  <th style={{ width: 110 }}>投递状态</th>
                  <th style={{ width: 80 }}>尝试次数</th>
                  <th style={{ width: 140 }}>创建时间</th>
                  <th style={{ width: 140 }}>确认投递时间</th>
                </tr>
              </thead>
              <tbody>
                {(outbox?.recent || []).length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ color: "var(--muted)", textAlign: "center", padding: 20 }}>
                      暂无 Outbox 事件记录
                    </td>
                  </tr>
                ) : (
                  outbox.recent.map((ev) => (
                    <tr
                      key={ev.id}
                      className="clickable"
                      onClick={() => onSelectCase?.(ev.case_id)}
                    >
                      <td className="mono">#{ev.id}</td>
                      <td>
                        <code>{caseNumber(ev.case_id)}</code>
                      </td>
                      <td>
                        <code style={{ fontWeight: 550 }}>{ev.routing_key}</code>
                      </td>
                      <td>
                        <span
                          className={`pill ${
                            ev.status === "PUBLISHED"
                              ? "emerald"
                              : ev.status === "FAILED"
                                ? "crimson"
                                : "amber"
                          }`}
                        >
                          {ev.status}
                        </span>
                      </td>
                      <td className="mono">{ev.attempts}</td>
                      <td className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>
                        {formatDateTime(ev.created_at)}
                      </td>
                      <td className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>
                        {formatDateTime(ev.published_at)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        {/* Infrastructure Health Matrix */}
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <Activity />
              生产基础设施组件健康度（<code>GET /api/health</code>）
            </h3>
            <span className={`pill ${health?.status === "ok" ? "emerald" : "crimson"}`}>
              {health?.status === "ok" ? "全部核心组件就绪" : "服务探测中 / 异常"}
            </span>
          </div>

          <div className="health-grid">
            {Object.entries(COMPONENT_META).map(([key, meta]) => {
              const Icon = meta.icon;
              const rawVal = components[key];
              const ok = isComponentHealthy(rawVal);
              return (
                <div key={key} className="health-card">
                  <div className="actions-row" style={{ justifyContent: "space-between" }}>
                    <span
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: 7,
                        fontWeight: 600,
                        fontSize: 13,
                      }}
                    >
                      <Icon size={15} style={{ color: "var(--muted)" }} />
                      {meta.label}
                    </span>
                    <span className={`pill ${ok ? "emerald" : "crimson"}`} style={{ fontSize: 10.5 }}>
                      {ok ? <CheckCircle2 size={11} /> : <AlertTriangle size={11} />}
                      {rawVal || "unknown"}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.45 }}>
                    {meta.role}
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* Case Pipeline Distribution */}
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <Layers />
              当前案件状态机分布
            </h3>
            <span className="pill">共 {cases.length} 例案件</span>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            {Object.entries(STATE_META).map(([stateKey, meta]) => {
              const count = stateCounts[stateKey] || 0;
              const pct = cases.length > 0 ? Math.round((count / cases.length) * 100) : 0;
              return (
                <div
                  key={stateKey}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "140px minmax(0, 1fr) 80px",
                    gap: 12,
                    alignItems: "center",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12.5 }}>
                    <span className={`state-dot ${meta.tone}`} />
                    <span>{meta.label}</span>
                  </div>
                  <div className="meter" style={{ height: 7 }}>
                    <div style={{ width: `${pct}%` }} />
                  </div>
                  <div className="mono" style={{ textAlign: "right", fontSize: 12, color: "var(--muted)" }}>
                    {count} ({pct}%)
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </div>
    </div>
  );
}
