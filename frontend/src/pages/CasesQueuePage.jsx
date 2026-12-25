import React, { useMemo, useState } from "react";
import {
  Plus,
  Search,
  RefreshCw,
  ArrowRight,
  Clock,
  Scale,
  Wallet,
  ShieldAlert,
  Inbox,
  FlaskConical,
} from "lucide-react";
import {
  STAGES,
  STATE_META,
  STATUS_LABELS,
  ROLE_NAMES,
  caseNumber,
  formatMoney,
  formatDateTime,
} from "../lib/constants";
import { MetricTile, StatusPill, EmptyState } from "../components/UiPrimitives";

const FILTER_TABS = [
  { id: "all", label: "全部案件" },
  { id: "review", label: "待人工终审" },
  { id: "intake", label: "接待与举证" },
  { id: "adjudicate", label: "已冻结待裁决" },
  { id: "done", label: "已执行完结" },
  { id: "exception", label: "驳回 / 异常" },
];

export function CasesQueuePage({
  cases,
  bandit,
  busy,
  onRefresh,
  onOpenCreate,
  onSeedDemo,
  onSelectCase,
}) {
  const [group, setGroup] = useState("all");
  const [query, setQuery] = useState("");

  const stats = useMemo(() => {
    const pendingReview = cases.filter((c) => c.state === "HUMAN_REVIEW").length;
    const inPipeline = cases.filter((c) =>
      ["INTAKE_INITIATOR", "INTAKE_COUNTERPARTY", "EVIDENCE_COLLECTION", "ADJUDICATION_FROZEN"].includes(c.state),
    ).length;
    const disputedVolume = cases.reduce(
      (sum, c) => sum + Number(c.snapshot?.requested_amount || 0),
      0,
    );
    const totalOrderVolume = cases.reduce(
      (sum, c) => sum + Number(c.snapshot?.order_amount || 0),
      0,
    );
    const criticRate =
      bandit && bandit.observations > 0
        ? Math.round((bandit.critic_count / bandit.observations) * 100)
        : 0;
    const approvalRate =
      bandit && bandit.observations > 0
        ? Math.round((bandit.approval_rate || 0) * 100)
        : null;
    return {
      pendingReview,
      inPipeline,
      disputedVolume,
      totalOrderVolume,
      criticRate,
      approvalRate,
    };
  }, [cases, bandit]);

  const countsByGroup = useMemo(() => {
    const map = { all: cases.length, review: 0, intake: 0, adjudicate: 0, done: 0, exception: 0 };
    for (const item of cases) {
      const g = STATE_META[item.state]?.group || "exception";
      map[g] = (map[g] || 0) + 1;
    }
    return map;
  }, [cases]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return cases.filter((item) => {
      if (group !== "all" && (STATE_META[item.state]?.group || "exception") !== group) {
        return false;
      }
      if (!q) return true;
      const hay = [
        caseNumber(item.id),
        item.id,
        item.snapshot?.title,
        item.snapshot?.issue,
        item.snapshot?.tracking,
        item.snapshot?.category,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [cases, group, query]);

  return (
    <div className="page-scroll">
      <div className="page-container">
        <div className="page-header">
          <div>
            <div className="page-eyebrow">Dispute Operations Queue</div>
            <h1>履约争议案件队列</h1>
            <p>
              统一调度多方隔离举证、三分支并行核验、条件 Critic 复核与人工终审执行。
            </p>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="btn"
              onClick={onRefresh}
              disabled={busy}
            >
              <RefreshCw />
              刷新
            </button>
            <button
              type="button"
              className="btn"
              onClick={onSeedDemo}
              disabled={busy}
            >
              <FlaskConical />
              生成冲突演示案
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={onOpenCreate}
              disabled={busy}
            >
              <Plus />
              新建争议案件
            </button>
          </div>
        </div>

        <section className="kpi-grid" aria-label="案件运营指标">
          <MetricTile
            icon={ShieldAlert}
            label="待人工终审"
            value={stats.pendingReview}
            sub={
              stats.pendingReview > 0
                ? "存在挂起等待签批的裁决草案"
                : "当前无积压人工终审单"
            }
          />
          <MetricTile
            icon={Clock}
            label="举证与核验中"
            value={stats.inPipeline}
            sub={`全部累计案件 ${cases.length} 件`}
          />
          <MetricTile
            icon={Wallet}
            label="争议申退总额"
            value={formatMoney(stats.disputedVolume)}
            sub={`对应订单实付 ${formatMoney(stats.totalOrderVolume)}`}
          />
          <MetricTile
            icon={Scale}
            label="Bandit 路由批准率"
            value={stats.approvalRate != null ? `${stats.approvalRate}%` : "冷启动"}
            sub={
              bandit
                ? `已观测 ${bandit.observations} 次 · Critic 触发 ${stats.criticRate}%`
                : "等待首次终审回流"
            }
          />
        </section>

        <section className="card">
          <div className="toolbar">
            <div className="seg-tabs" role="tablist" aria-label="按阶段筛选">
              {FILTER_TABS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={group === t.id}
                  className={`seg-tab ${group === t.id ? "active" : ""}`}
                  onClick={() => setGroup(t.id)}
                >
                  {t.label}
                  <span className="seg-count">{countsByGroup[t.id] || 0}</span>
                </button>
              ))}
            </div>

            <div className="search-box">
              <Search />
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="搜索案件号、商品、运单号…"
                aria-label="搜索案件"
              />
            </div>
          </div>

          {filtered.length === 0 ? (
            <div style={{ padding: 24 }}>
              <EmptyState
                icon={Inbox}
                title={cases.length === 0 ? "暂无争议案件" : "没有匹配的案件"}
                description={
                  cases.length === 0
                    ? "你可以点击「新建争议案件」自定义真实订单与物流信息，或快速生成一例含称重/运单冲突的演示案件。"
                    : "尝试切换状态筛选标签或清空搜索关键词。"
                }
                action={
                  cases.length === 0 ? (
                    <div className="actions-row" style={{ marginTop: 6 }}>
                      <button type="button" className="btn btn-primary" onClick={onOpenCreate}>
                        <Plus />
                        新建争议案件
                      </button>
                      <button type="button" className="btn" onClick={onSeedDemo}>
                        <FlaskConical />
                        生成冲突演示案
                      </button>
                    </div>
                  ) : null
                }
              />
            </div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>案件编号</th>
                    <th>商品与争议摘要</th>
                    <th>申退 / 订单实付</th>
                    <th>6 阶段进度</th>
                    <th>治理状态</th>
                    <th>创建时间</th>
                    <th style={{ textAlign: "right" }}>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((item) => {
                    const step = STAGES.indexOf(item.state);
                    const snap = item.snapshot || {};
                    const weightAnomaly =
                      snap.expected_weight_g &&
                      snap.shipped_weight_g != null &&
                      Math.abs(snap.expected_weight_g - snap.shipped_weight_g) >
                        Math.max(30, snap.expected_weight_g * 0.15);

                    return (
                      <tr
                        key={item.id}
                        className="clickable"
                        onClick={() => onSelectCase(item.id)}
                      >
                        <td>
                          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                            <code style={{ fontWeight: 600, fontSize: 12.5 }}>
                              {caseNumber(item.id)}
                            </code>
                            <span
                              className={`pill ${item.initiator === "BUYER" ? "buyer" : "merchant"}`}
                              style={{ width: "fit-content", fontSize: 10.5 }}
                            >
                              {ROLE_NAMES[item.initiator] || item.initiator}发起
                            </span>
                          </div>
                        </td>
                        <td style={{ maxWidth: 340 }}>
                          <div style={{ fontWeight: 600, color: "var(--ink)" }}>
                            {snap.title}
                          </div>
                          <div
                            style={{
                              fontSize: 12,
                              color: "var(--muted)",
                              marginTop: 2,
                              overflow: "hidden",
                              textOverflow: "ellipsis",
                              whiteSpace: "nowrap",
                            }}
                          >
                            {snap.issue}
                          </div>
                          <div className="actions-row" style={{ marginTop: 5, gap: 5 }}>
                            {snap.tracking && (
                              <span className="pill" style={{ fontSize: 10.5 }}>
                                运单 {snap.tracking}
                              </span>
                            )}
                            {weightAnomaly && (
                              <span className="pill crimson" style={{ fontSize: 10.5 }}>
                                称重异常 {snap.shipped_weight_g}g / {snap.expected_weight_g}g
                              </span>
                            )}
                            {item.respondent_timeout && (
                              <span className="pill amber" style={{ fontSize: 10.5 }}>
                                对方超时
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="tabular mono">
                          <div style={{ fontWeight: 650, fontSize: 13.5 }}>
                            {formatMoney(snap.requested_amount)}
                          </div>
                          <div style={{ fontSize: 11.5, color: "var(--muted)" }}>
                            实付 {formatMoney(snap.order_amount)}
                          </div>
                        </td>
                        <td>
                          <StatusPill state={item.state} />
                          <div className="mini-progress" aria-hidden="true">
                            {STAGES.map((st, idx) => (
                              <span
                                key={st}
                                className={
                                  step >= 0 && (idx < step || step === 5)
                                    ? "done"
                                    : idx === step
                                      ? "current"
                                      : ""
                                }
                              />
                            ))}
                          </div>
                        </td>
                        <td>
                          <div style={{ fontSize: 12.5, fontWeight: 500 }}>
                            {STATUS_LABELS[item.status] || item.status}
                          </div>
                          <div className="mono" style={{ fontSize: 11, color: "var(--muted)" }}>
                            token v{item.fencing_token}
                          </div>
                        </td>
                        <td className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>
                          {formatDateTime(item.created_at)}
                        </td>
                        <td style={{ textAlign: "right" }}>
                          <button
                            type="button"
                            className="btn btn-sm"
                            onClick={(e) => {
                              e.stopPropagation();
                              onSelectCase(item.id);
                            }}
                          >
                            审理
                            <ArrowRight size={13} />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
