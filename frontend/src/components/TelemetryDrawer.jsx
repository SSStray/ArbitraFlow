import React, { useEffect, useMemo, useState } from "react";
import { Terminal, Activity, ChevronDown, ChevronUp } from "lucide-react";
import { subscribeCaseEvents } from "../api/client";
import { EVENT_NAMES, formatTime } from "../lib/constants";

export function TelemetryDrawer({ caseId, scope, traces }) {
  const [tab, setTab] = useState("");
  const [events, setEvents] = useState([]);
  const [live, setLive] = useState(false);

  useEffect(() => {
    setEvents([]);
    setLive(false);
    const unsubscribe = subscribeCaseEvents(caseId, scope, {
      onEvent: (item) => {
        setEvents((prev) => {
          if (prev.some((e) => e.id === item.id)) return prev;
          return [item, ...prev].slice(0, 120);
        });
      },
      onStatus: (connected) => setLive(connected),
    });
    return unsubscribe;
  }, [caseId, scope]);

  const cacheSummary = useMemo(() => {
    let hit = 0;
    let miss = 0;
    for (const span of traces || []) {
      hit += Number(span.attributes?.prompt_cache_hit_tokens || 0);
      miss += Number(span.attributes?.prompt_cache_miss_tokens || 0);
    }
    const total = hit + miss;
    return {
      hit,
      miss,
      rate: total > 0 ? ((hit / total) * 100).toFixed(1) : null,
    };
  }, [traces]);

  return (
    <section className={`telemetry-drawer ${tab ? "open" : ""}`}>
      <div className="drawer-bar">
        <button
          type="button"
          className={`drawer-tab ${tab === "events" ? "active" : ""}`}
          onClick={() => setTab(tab === "events" ? "" : "events")}
        >
          <Terminal />
          AG-UI 事件流（SSE）
          <span className="seg-count">{events.length}</span>
        </button>

        <button
          type="button"
          className={`drawer-tab ${tab === "traces" ? "active" : ""}`}
          onClick={() => setTab(tab === "traces" ? "" : "traces")}
        >
          <Activity />
          OTel Trace
          <span className="seg-count">{traces.length}</span>
        </button>

        {cacheSummary.rate !== null && (
          <span className="pill" style={{ fontSize: 11 }}>
            前缀缓存命中 {cacheSummary.rate}%（{cacheSummary.hit}/{cacheSummary.hit + cacheSummary.miss} tok）
          </span>
        )}

        <span className="spacer" />

        <span
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            fontSize: 11.5,
            color: live ? "var(--good)" : "var(--muted)",
          }}
        >
          <span className={`state-dot ${live ? "emerald" : "amber"}`} />
          {live ? `SSE 已连接 (${scope})` : "重连中…"}
        </span>

        <button
          type="button"
          className="btn-icon"
          aria-label="展开或收起实时观测抽屉"
          onClick={() => setTab(tab ? "" : "events")}
        >
          {tab ? <ChevronDown /> : <ChevronUp />}
        </button>
      </div>

      {tab && (
        <div className="drawer-body">
          {tab === "events" ? (
            events.length === 0 ? (
              <div style={{ padding: 12, fontSize: 12, color: "var(--muted)" }}>
                暂无事件，在工作区触发对话、上传或裁决操作后将实时推送。
              </div>
            ) : (
              events.map((ev) => (
                <details key={ev.id} className="json-disclosure">
                  <summary>
                    <span className="log-row">
                      <time className="mono">{formatTime(ev.timestamp)}</time>
                      <code style={{ color: "var(--ink)" }}>{ev.type}</code>
                      <code>{ev.audience_scope}</code>
                      <span>{EVENT_NAMES[ev.type] || ev.type}</span>
                    </span>
                  </summary>
                  <pre>{JSON.stringify(ev.payload, null, 2)}</pre>
                </details>
              ))
            )
          ) : traces.length === 0 ? (
            <div style={{ padding: 12, fontSize: 12, color: "var(--muted)" }}>
              当前案件尚未产生 OTel Trace（非管理员视角不返回内部追踪）。
            </div>
          ) : (
            [...traces].reverse().map((span) => {
              const a = span.attributes || {};
              return (
                <details key={span.id} className="json-disclosure">
                  <summary>
                    <span className="log-row">
                      <time className="mono">{formatTime(span.created_at)}</time>
                      <code style={{ color: "var(--ink)" }}>
                        {span.name} · {a.model_profile || "CPU"}
                      </code>
                      <code>{a.prefix_hash ? a.prefix_hash.slice(0, 12) : "—"}</code>
                      <span className="mono">
                        {Number(a.latency_ms || 0).toFixed(1)} ms · 缓存命中{" "}
                        {a.prompt_cache_hit_tokens || 0} / 未命中{" "}
                        {a.prompt_cache_miss_tokens || 0}
                      </span>
                    </span>
                  </summary>
                  <pre>{JSON.stringify(a, null, 2)}</pre>
                </details>
              );
            })
          )}
        </div>
      )}
    </section>
  );
}
