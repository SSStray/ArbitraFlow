import React from "react";
import {
  Scale,
  Inbox,
  FileCheck2,
  BookOpen,
  Wrench,
  Activity,
  X,
  PanelLeft,
  ChevronRight,
  RefreshCw,
  ShieldCheck,
  LogOut,
} from "lucide-react";
import { STATE_META, caseNumber } from "../lib/constants";

const NAV_ITEMS = [
  { id: "cases", label: "案件队列", icon: Inbox },
  { id: "workspace", label: "案件审理台", icon: FileCheck2 },
  { id: "policies", label: "条款库 · RRF", icon: BookOpen },
  { id: "mcp", label: "MCP 工具沙盒", icon: Wrench },
  { id: "observability", label: "路由与系统监控", icon: Activity },
];

export function AppShell({
  view,
  onNavigate,
  cases,
  activeCase,
  onSelectCase,
  policyCount,
  health,
  busy,
  demoMode,
  onToggleDemo,
  hasToken,
  onLogout,
  mobileOpen,
  setMobileOpen,
  children,
}) {
  const pendingReviewCount = cases.filter(
    (item) => item.state === "HUMAN_REVIEW" && item.status === "VERIFIED",
  ).length;

  const recentCases = cases.slice(0, 5);
  const currentNav = NAV_ITEMS.find((n) => n.id === view) || NAV_ITEMS[0];
  const healthy = health?.status === "ok";

  return (
    <div className="shell">
      <aside className={`sidebar ${mobileOpen ? "open" : ""}`}>
        <div className="sidebar-brand">
          <span className="brand-mark">
            <Scale size={15} strokeWidth={2.1} />
          </span>
          <div className="brand-text">
            <strong>ArbitraFlow</strong>
            <span>Dispute Governance</span>
          </div>
          <button
            type="button"
            className="btn-icon mobile-only"
            aria-label="关闭侧栏"
            onClick={() => setMobileOpen(false)}
          >
            <X />
          </button>
        </div>

        <div className="sidebar-body">
          <nav className="nav-section" aria-label="主导航">
            <div className="nav-section-label">
              <span>治理模块</span>
            </div>
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              let badge = null;
              let badgeTone = "";
              if (item.id === "cases") {
                badge = pendingReviewCount > 0 ? `${pendingReviewCount} 待审` : String(cases.length);
                badgeTone = pendingReviewCount > 0 ? "warn" : "";
              } else if (item.id === "workspace" && activeCase) {
                badge = caseNumber(activeCase.id);
              } else if (item.id === "policies" && policyCount > 0) {
                badge = String(policyCount);
              } else if (item.id === "observability" && health) {
                badge = healthy ? "OK" : "异常";
              }

              return (
                <button
                  key={item.id}
                  type="button"
                  className={`nav-item ${view === item.id ? "active" : ""}`}
                  onClick={() => {
                    onNavigate(item.id);
                    setMobileOpen(false);
                  }}
                >
                  <Icon />
                  <span className="nav-item-label">{item.label}</span>
                  {badge && <span className={`nav-badge ${badgeTone}`}>{badge}</span>}
                </button>
              );
            })}
          </nav>

          <div className="nav-section">
            <div className="nav-section-label">
              <span>最近案件</span>
              <span className="mono">{cases.length}</span>
            </div>
            {recentCases.length === 0 ? (
              <div style={{ padding: "8px 10px", fontSize: 12, color: "var(--muted)" }}>
                暂无案件记录
              </div>
            ) : (
              recentCases.map((item) => {
                const meta = STATE_META[item.state] || { tone: "slate", label: item.state };
                const isSelected = view === "workspace" && activeCase?.id === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    className={`recent-case-btn ${isSelected ? "active" : ""}`}
                    onClick={() => {
                      onSelectCase(item.id);
                      setMobileOpen(false);
                    }}
                  >
                    <div className="recent-case-top">
                      <code>{caseNumber(item.id)}</code>
                      <span className={`state-dot ${meta.tone}`} title={meta.label} />
                    </div>
                    <div className="recent-case-title">{item.snapshot.title}</div>
                  </button>
                );
              })
            )}
          </div>
        </div>

        <footer className="sidebar-footer">
          <div className="avatar">审</div>
          <div className="footer-meta">
            <strong>平台审核员</strong>
            <small>
              <span className={`state-dot ${healthy ? "emerald" : "amber"}`} />
              {healthy ? `后端正常 · ${health.components?.llm_mode || "ready"}` : "检查服务状态"}
            </small>
          </div>
          {hasToken && (
            <button
              type="button"
              className="btn-icon"
              title="退出管理员令牌"
              onClick={onLogout}
            >
              <LogOut size={15} />
            </button>
          )}
        </footer>
      </aside>

      <div className="main-pane">
        <header className="topbar">
          <button
            type="button"
            className="btn-icon mobile-only"
            aria-label="打开菜单"
            onClick={() => setMobileOpen(true)}
          >
            <PanelLeft />
          </button>

          <div className="breadcrumb">
            <button
              type="button"
              className="breadcrumb-link"
              onClick={() => onNavigate("cases")}
            >
              ArbitraFlow
            </button>
            <ChevronRight size={14} />
            {view === "workspace" && activeCase ? (
              <>
                <button
                  type="button"
                  className="breadcrumb-link"
                  onClick={() => onNavigate("cases")}
                >
                  案件队列
                </button>
                <ChevronRight size={14} />
                <code className="breadcrumb-current">{caseNumber(activeCase.id)}</code>
              </>
            ) : (
              <span className="breadcrumb-current">{currentNav.label}</span>
            )}
          </div>

          <span className="spacer" />

          <button
            type="button"
            className={`btn btn-sm ${demoMode ? "btn-warn" : ""}`}
            onClick={onToggleDemo}
            title={
              demoMode
                ? "当前处于零后端离线体验示例模式，点击切回真实后端 API"
                : "无需配置 LLM Key 或后端服务，一键体验完整审理、隔离与冲正流程"
            }
          >
            {demoMode ? "退出离线体验示例" : "体验示例（免后端）"}
          </button>

          {busy ? (
            <span className="topbar-chip busy">
              <RefreshCw size={13} />
              正在同步状态
            </span>
          ) : (
            <span className="topbar-chip live">
              <ShieldCheck size={13} />
              {demoMode ? "离线演示模式" : "可见域隔离已启用"}
            </span>
          )}
        </header>

        {children}
      </div>
    </div>
  );
}
