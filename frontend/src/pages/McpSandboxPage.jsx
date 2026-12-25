import React, { useEffect, useState } from "react";
import {
  Wrench,
  Play,
  ShieldCheck,
  LockKeyhole,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";
import { listMcpTools, callMcpTool } from "../api/client";
import { caseNumber, formatTime } from "../lib/constants";
import { EmptyState } from "../components/UiPrimitives";

const TOOL_DESCRIPTIONS = {
  order_lookup: "只读查询订单核心字段（商品、品类、实付金额、申请退款金额）。",
  logistics_timeline: "只读查询物流轨迹元数据（运单号、预期/实测重量、揽收与签收时间）。",
  evidence_metadata: "受 ContextLens 严格隔离：仅返回当前角色私有可见域下的证据元数据。",
  policy_search: "基于当前有效时间窗执行 BM25 + 向量 RRF 政策条款检索。",
};

export function McpSandboxPage({ cases, activeCaseId, onNotify }) {
  const [tools, setTools] = useState([]);
  const [selectedTool, setSelectedTool] = useState("");
  const [caseId, setCaseId] = useState(activeCaseId || cases[0]?.id || "");
  const [actorRole, setActorRole] = useState("BUYER");
  const [policyQuery, setPolicyQuery] = useState("电子产品缺配件 称重偏差");
  const [running, setRunning] = useState(false);
  const [history, setHistory] = useState([]);

  async function loadTools() {
    try {
      const res = await listMcpTools();
      const items = res?.tools || [];
      setTools(items);
      if (!selectedTool && items.length > 0) {
        setSelectedTool(items[0].name);
      }
    } catch (err) {
      onNotify({ text: err.message, error: true });
    }
  }

  useEffect(() => {
    loadTools();
  }, []);

  useEffect(() => {
    if (!caseId && cases.length > 0) {
      setCaseId(activeCaseId || cases[0].id);
    }
  }, [cases, activeCaseId, caseId]);

  const activeToolMeta = tools.find((t) => t.name === selectedTool) || tools[0];
  const needsQuery = activeToolMeta?.name === "policy_search";

  async function handleRun(e) {
    e.preventDefault();
    if (!caseId || !activeToolMeta) return;
    setRunning(true);
    const t0 = performance.now();
    try {
      const args = needsQuery ? { query: policyQuery.trim() } : {};
      const res = await callMcpTool(caseId, actorRole, activeToolMeta.name, args);
      const elapsed = Math.round(performance.now() - t0);
      setHistory((prev) => [
        {
          id: crypto.randomUUID(),
          ts: new Date().toISOString(),
          caseId,
          actorRole,
          tool: activeToolMeta.name,
          args,
          elapsed,
          ok: !res?.isError,
          result: res?.structuredContent?.result ?? res,
        },
        ...prev.slice(0, 14),
      ]);
    } catch (err) {
      const elapsed = Math.round(performance.now() - t0);
      setHistory((prev) => [
        {
          id: crypto.randomUUID(),
          ts: new Date().toISOString(),
          caseId,
          actorRole,
          tool: activeToolMeta.name,
          args: needsQuery ? { query: policyQuery.trim() } : {},
          elapsed,
          ok: false,
          error: err.message,
        },
        ...prev.slice(0, 14),
      ]);
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="page-scroll">
      <div className="page-container">
        <div className="page-header">
          <div>
            <div className="page-eyebrow">Official FastMCP · Read-Only Tool Surface</div>
            <h1>MCP 只读工具沙盒与隔离验证</h1>
            <p>
              在线调试官方 FastMCP 注册的只读工具；切换 <code>BUYER</code> 与 <code>MERCHANT</code> 角色调用 <code>evidence_metadata</code>，直观验证可见域隔离边界。
            </p>
          </div>
          <button type="button" className="btn" onClick={loadTools}>
            <RefreshCw />
            重新拉取工具目录
          </button>
        </div>

        <div className="split-two">
          {/* Left: Tool Registry Catalog */}
          <section className="card card-pad">
            <div className="card-head">
              <h3 className="card-title">
                <Wrench />
                已注册只读工具
                <span className="pill">{tools.length}</span>
              </h3>
            </div>
            <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
              {tools.map((tool) => {
                const isSelected = activeToolMeta?.name === tool.name;
                return (
                  <button
                    key={tool.name}
                    type="button"
                    className={`decision-option ${isSelected ? "selected" : ""}`}
                    onClick={() => setSelectedTool(tool.name)}
                  >
                    <div className="actions-row" style={{ justifyContent: "space-between", width: "100%" }}>
                      <code style={{ fontWeight: 650, fontSize: 13 }}>{tool.name}</code>
                      <span
                        className={`pill ${isSelected ? "dark" : "emerald"}`}
                        style={{
                          fontSize: 10.5,
                          borderColor: isSelected ? "rgba(255,255,255,0.25)" : undefined,
                        }}
                      >
                        <ShieldCheck size={11} />
                        readOnly
                      </span>
                    </div>
                    <small>{TOOL_DESCRIPTIONS[tool.name] || tool.description}</small>
                  </button>
                );
              })}
            </div>
          </section>

          {/* Right: Interactive Scoped Runner & History */}
          <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <section className="card card-pad">
              <div className="card-head">
                <h3 className="card-title">
                  <Play />
                  工具调用执行器（<code>{activeToolMeta?.name || "—"}</code>）
                </h3>
                <span className="pill info">
                  <LockKeyhole size={11} />
                  强制绑定 Profile + Scope
                </span>
              </div>

              {cases.length === 0 ? (
                <EmptyState
                  icon={Wrench}
                  title="需要先有至少一个案件才能调用沙盒工具"
                  description="请先前往「案件队列」创建或生成一个争议案件，再回到此处验证 MCP 工具隔离响应。"
                />
              ) : (
                <form onSubmit={handleRun} className="form-grid">
                  <div className="field full">
                    <label htmlFor="mcp-case">目标案件</label>
                    <select
                      id="mcp-case"
                      value={caseId}
                      onChange={(e) => setCaseId(e.target.value)}
                    >
                      {cases.map((c) => (
                        <option key={c.id} value={c.id}>
                          {caseNumber(c.id)} · {c.snapshot?.title}（{c.state}）
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="field full">
                    <label>调用方角色（决定可见域 Scope）</label>
                    <div className="seg-tabs" style={{ width: "fit-content" }}>
                      <button
                        type="button"
                        className={`seg-tab ${actorRole === "BUYER" ? "active" : ""}`}
                        onClick={() => setActorRole("BUYER")}
                      >
                        买家 BUYER_PRIVATE
                      </button>
                      <button
                        type="button"
                        className={`seg-tab ${actorRole === "MERCHANT" ? "active" : ""}`}
                        onClick={() => setActorRole("MERCHANT")}
                      >
                        商家 MERCHANT_PRIVATE
                      </button>
                    </div>
                  </div>

                  {needsQuery ? (
                    <div className="field full">
                      <label htmlFor="mcp-query">参数：query *</label>
                      <input
                        id="mcp-query"
                        required
                        value={policyQuery}
                        onChange={(e) => setPolicyQuery(e.target.value)}
                        placeholder="输入条款检索词…"
                      />
                    </div>
                  ) : (
                    <div className="field full">
                      <label>输入参数（Input Schema）</label>
                      <div
                        className="mono"
                        style={{
                          padding: "8px 11px",
                          borderRadius: 8,
                          background: "var(--bg)",
                          border: "1px solid var(--line)",
                          fontSize: 12,
                          color: "var(--muted)",
                        }}
                      >
                        {"{}"} — 该只读工具无需额外入参，直接从案件上下文安全读取。
                      </div>
                    </div>
                  )}

                  <div className="field full" style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
                    <span style={{ fontSize: 12, color: "var(--muted)" }}>
                      注意：接待阶段的只读工具在案件冻结或完结后会被状态机 Profile 自动拦截（验证默认拒绝边界）。
                    </span>
                    <button
                      type="submit"
                      className="btn btn-primary"
                      disabled={running || !caseId || !activeToolMeta}
                    >
                      <Play size={14} />
                      {running ? "调用中…" : "执行 MCP 调用"}
                    </button>
                  </div>
                </form>
              )}
            </section>

            <section className="card card-pad">
              <div className="card-head">
                <h3 className="card-title">调用结果与审计日志</h3>
                <span className="pill">{history.length} 次调用</span>
              </div>

              {history.length === 0 ? (
                <div style={{ fontSize: 13, color: "var(--muted)", padding: "8px 0" }}>
                  点击上方「执行 MCP 调用」查看结构化返回结果。建议分别用 <code>BUYER</code> 和 <code>MERCHANT</code> 调用 <code>evidence_metadata</code> 对比返回条目。
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                  {history.map((entry) => (
                    <div
                      key={entry.id}
                      style={{
                        border: "1px solid var(--line)",
                        borderRadius: 9,
                        padding: 13,
                        background: "var(--surface-raised)",
                        display: "flex",
                        flexDirection: "column",
                        gap: 8,
                      }}
                    >
                      <div className="actions-row" style={{ justifyContent: "space-between" }}>
                        <div className="actions-row" style={{ gap: 6 }}>
                          <span className={`pill ${entry.ok ? "emerald" : "crimson"}`}>
                            {entry.ok ? <CheckCircle2 size={11} /> : <AlertTriangle size={11} />}
                            {entry.ok ? "ALLOW" : "DENIED"}
                          </span>
                          <code style={{ fontWeight: 650 }}>{entry.tool}</code>
                          <span className={`pill ${entry.actorRole === "BUYER" ? "buyer" : "merchant"}`}>
                            {entry.actorRole}_PRIVATE
                          </span>
                          <code style={{ fontSize: 11.5, color: "var(--muted)" }}>
                            {caseNumber(entry.caseId)}
                          </code>
                        </div>
                        <span className="mono" style={{ fontSize: 11.5, color: "var(--muted)" }}>
                          {entry.elapsed} ms · {formatTime(entry.ts)}
                        </span>
                      </div>
                      {entry.ok ? (
                        <pre
                          style={{
                            margin: 0,
                            padding: "10px 12px",
                            borderRadius: 7,
                            background: "#171614",
                            color: "#e9e6df",
                            fontSize: 12,
                            overflowX: "auto",
                            maxHeight: 260,
                          }}
                        >
                          {JSON.stringify(entry.result, null, 2)}
                        </pre>
                      ) : (
                        <div
                          style={{
                            padding: "9px 12px",
                            borderRadius: 7,
                            background: "var(--danger-soft)",
                            border: "1px solid var(--danger-line)",
                            color: "var(--danger)",
                            fontSize: 12.5,
                          }}
                        >
                          {entry.error}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </div>
      </div>
    </div>
  );
}
