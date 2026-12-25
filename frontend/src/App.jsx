import React, { useCallback, useEffect, useRef, useState } from "react";
import { Scale, LockKeyhole } from "lucide-react";
import {
  listCases,
  createCase,
  seedDemoCase,
  getCase,
  updateCaseSnapshot,
  cancelCase,
  sendTurn,
  uploadEvidenceFile,
  uploadEvidenceText,
  freezeCase,
  freezeCaseOnTimeout,
  adjudicateCase,
  submitReview,
  expireApproval,
  executeSettlement,
  compensateSettlement,
  getCaseTraces,
  getBanditMetrics,
  getHealth,
  getOutboxStatus,
  replayOutbox,
  listPolicies,
  getAuthToken,
  setAuthToken,
  clearAuthToken,
  isDemoMode,
  setDemoMode,
  resetDemoStore,
} from "./api/client";
import { AppShell } from "./components/AppShell";
import { CreateCaseModal } from "./components/CreateCaseModal";
import { Toast } from "./components/UiPrimitives";
import { CasesQueuePage } from "./pages/CasesQueuePage";
import { CaseWorkspacePage } from "./pages/CaseWorkspacePage";
import { PoliciesPage } from "./pages/PoliciesPage";
import { McpSandboxPage } from "./pages/McpSandboxPage";
import { ObservabilityPage } from "./pages/ObservabilityPage";

export default function App() {
  const [view, setView] = useState("cases");
  const [cases, setCases] = useState([]);
  const [activeCase, setActiveCase] = useState(null);
  const [traces, setTraces] = useState([]);
  const [scope, setScope] = useState("ADMIN_AUDIT");
  const [workspaceTab, setWorkspaceTab] = useState(0);
  const [uploadRole, setUploadRole] = useState("BUYER");
  const [policyJumpFilter, setPolicyJumpFilter] = useState("");

  const [bandit, setBandit] = useState(null);
  const [health, setHealth] = useState(null);
  const [outbox, setOutbox] = useState(null);
  const [policyCount, setPolicyCount] = useState(0);

  const [demo, setDemo] = useState(() => isDemoMode());
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [loginRequired, setLoginRequired] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const [modalState, setModalState] = useState({ open: false, mode: "create" });
  const activeIdRef = useRef(null);

  const notify = useCallback((payload) => {
    setNotice(payload);
  }, []);

  useEffect(() => {
    if (!notice) return;
    const t = setTimeout(() => setNotice(null), 4200);
    return () => clearTimeout(t);
  }, [notice]);

  const refreshTelemetry = useCallback(async () => {
    try {
      const [h, b, p, ob] = await Promise.all([
        getHealth().catch(() => null),
        getBanditMetrics().catch(() => null),
        listPolicies({ activeOnly: true }).catch(() => null),
        getOutboxStatus().catch(() => null),
      ]);
      if (h) setHealth(h);
      if (b) setBandit(b);
      if (Array.isArray(p)) setPolicyCount(p.length);
      if (ob) setOutbox(ob);
    } catch {
      // background telemetry refresh should stay silent
    }
  }, []);

  const loadCaseDetail = useCallback(
    async (
      cid,
      nextScope = "ADMIN_AUDIT",
      { switchView = false, resetTab = false } = {},
    ) => {
      activeIdRef.current = cid;
      if (switchView) setView("workspace");
      if (resetTab) setWorkspaceTab(0);
      try {
        const [detail, spanRows] = await Promise.all([
          getCase(cid, nextScope),
          nextScope === "ADMIN_AUDIT"
            ? getCaseTraces(cid).catch(() => [])
            : Promise.resolve([]),
        ]);
        if (activeIdRef.current !== cid) return;
        setActiveCase(detail);
        setTraces(spanRows || []);
        if (nextScope === "ADMIN_AUDIT") {
          setCases((prev) => {
            const exists = prev.some((row) => row.id === cid);
            if (!exists) return [detail, ...prev];
            return prev.map((row) =>
              row.id === cid ? { ...row, ...detail } : row,
            );
          });
        }
      } catch (err) {
        notify({ text: err.message, error: true });
      }
    },
    [notify],
  );

  const loadAll = useCallback(async () => {
    setBusy(true);
    try {
      const rows = await listCases();
      setLoginRequired(false);
      setCases(rows || []);
      await refreshTelemetry();
      if (activeIdRef.current && rows?.some((r) => r.id === activeIdRef.current)) {
        await loadCaseDetail(activeIdRef.current, scope);
      } else if (rows?.length) {
        activeIdRef.current = rows[0].id;
        const detail = await getCase(rows[0].id, "ADMIN_AUDIT");
        const spanRows = await getCaseTraces(rows[0].id).catch(() => []);
        setActiveCase(detail);
        setTraces(spanRows || []);
      } else {
        activeIdRef.current = null;
        setActiveCase(null);
        setTraces([]);
      }
    } catch (err) {
      if (err.status === 401 || err.status === 403) {
        setLoginRequired(true);
      } else {
        notify({
          text: `${err.message}（可点击右上角「体验示例（免后端）」离线演示）`,
          error: true,
        });
      }
    } finally {
      setBusy(false);
    }
  }, [loadCaseDetail, notify, refreshTelemetry, scope]);

  useEffect(() => {
    loadAll();
  }, [demo]);

  function handleToggleDemo() {
    const next = !demo;
    if (next) resetDemoStore();
    setDemoMode(next);
    activeIdRef.current = null;
    setScope("ADMIN_AUDIT");
    setView("cases");
    setDemo(next);
    notify({
      text: next
        ? "已切换至零后端离线体验示例模式（含 2 份预置争议案与完整隔离模拟）"
        : "已切回实时后端 API 模式",
    });
  }

  async function handleSelectCase(cid) {
    setScope("ADMIN_AUDIT");
    await loadCaseDetail(cid, "ADMIN_AUDIT", { switchView: true, resetTab: true });
  }

  async function handleChangeScope(nextScope) {
    setScope(nextScope);
    if (nextScope === "BUYER_PRIVATE") setUploadRole("BUYER");
    if (nextScope === "MERCHANT_PRIVATE") setUploadRole("MERCHANT");
    if (activeCase?.id) {
      await loadCaseDetail(activeCase.id, nextScope);
    }
  }

  async function handleSeedDemo() {
    setBusy(true);
    try {
      const created = await seedDemoCase();
      setCases((prev) => [created, ...prev]);
      setScope("ADMIN_AUDIT");
      await loadCaseDetail(created.id, "ADMIN_AUDIT", {
        switchView: true,
        resetTab: true,
      });
      await refreshTelemetry();
      notify({ text: "已生成含称重与运单冲突的演示案件，已进入审理台" });
    } catch (err) {
      notify({ text: err.message, error: true });
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateOrEditSubmit(order, initiator) {
    setBusy(true);
    try {
      if (modalState.mode === "edit" && activeCase) {
        await updateCaseSnapshot(activeCase.id, order, activeCase.fencing_token);
        await loadCaseDetail(activeCase.id, scope);
        notify({ text: "订单快照已更新（fencing_token 已递增）" });
      } else {
        const created = await createCase(order, initiator);
        setCases((prev) => [created, ...prev]);
        setScope("ADMIN_AUDIT");
        await loadCaseDetail(created.id, "ADMIN_AUDIT", {
          switchView: true,
          resetTab: true,
        });
        notify({ text: "新案件已创建并进入 6 阶段确定性状态机" });
      }
      await refreshTelemetry();
      return true;
    } catch (err) {
      notify({ text: err.message, error: true });
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function handleReplayOutbox() {
    setBusy(true);
    try {
      const res = await replayOutbox();
      await refreshTelemetry();
      notify({
        text: `Outbox 重放完成：本次投递 ${res?.replayed ?? 0} 条事件（Broker: ${res?.broker_status || "ok"}）`,
      });
    } catch (err) {
      notify({ text: err.message, error: true });
    } finally {
      setBusy(false);
    }
  }

  async function runCaseAction(fn, successMessage, nextTab = null) {
    if (!activeCase) return false;
    setBusy(true);
    try {
      const res = await fn(activeCase.id);
      await loadCaseDetail(activeCase.id, scope);
      await refreshTelemetry();
      if (nextTab !== null) setWorkspaceTab(nextTab);
      if (successMessage) {
        const text =
          typeof successMessage === "function"
            ? successMessage(res)
            : successMessage;
        notify({ text });
      }
      return true;
    } catch (err) {
      notify({ text: err.message, error: true });
      return false;
    } finally {
      setBusy(false);
    }
  }

  if (loginRequired && !demo) {
    return (
      <div className="login-shell">
        <div className="card login-card">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span className="brand-mark">
              <Scale size={16} />
            </span>
            <div>
              <strong style={{ fontSize: 16 }}>ArbitraFlow</strong>
              <div style={{ fontSize: 12, color: "var(--muted)" }}>
                履约争端审理平台 · 审核员身份认证
              </div>
            </div>
          </div>

          <p style={{ margin: 0, fontSize: 13, color: "var(--muted)", lineHeight: 1.55 }}>
            后端已开启管理员令牌鉴权，请输入管理员 Bearer Token 登录，或免登录直接进入离线体验示例。
          </p>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              setAuthToken(e.target.elements.token.value);
              loadAll();
            }}
            style={{ display: "flex", flexDirection: "column", gap: 12 }}
          >
            <div className="field">
              <label htmlFor="admin-token">管理员令牌</label>
              <input
                id="admin-token"
                name="token"
                type="password"
                required
                placeholder="输入管理员 Bearer Token"
                autoFocus
              />
            </div>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              <LockKeyhole size={14} />
              {busy ? "验证中…" : "登录审理工作台"}
            </button>
            <button type="button" className="btn" onClick={handleToggleDemo}>
              直接进入离线体验示例（免登录）
            </button>
          </form>
        </div>
        <Toast notice={notice} onDismiss={() => setNotice(null)} />
      </div>
    );
  }

  return (
    <>
      <AppShell
        view={view}
        onNavigate={(nextView) => {
          if (nextView !== "policies") setPolicyJumpFilter("");
          setView(nextView);
        }}
        cases={cases}
        activeCase={activeCase}
        onSelectCase={handleSelectCase}
        policyCount={policyCount}
        health={health}
        busy={busy}
        demoMode={demo}
        onToggleDemo={handleToggleDemo}
        hasToken={Boolean(getAuthToken()) && !demo}
        onLogout={() => {
          clearAuthToken();
          setLoginRequired(true);
        }}
        mobileOpen={mobileOpen}
        setMobileOpen={setMobileOpen}
      >
        {view === "cases" && (
          <CasesQueuePage
            cases={cases}
            bandit={bandit}
            busy={busy}
            onRefresh={loadAll}
            onOpenCreate={() => setModalState({ open: true, mode: "create" })}
            onSeedDemo={handleSeedDemo}
            onSelectCase={handleSelectCase}
          />
        )}

        {view === "workspace" && (
          <CaseWorkspacePage
            caseData={activeCase}
            traces={traces}
            scope={scope}
            onChangeScope={handleChangeScope}
            activeTab={workspaceTab}
            onChangeTab={setWorkspaceTab}
            uploadRole={uploadRole}
            setUploadRole={setUploadRole}
            busy={busy}
            onBackToQueue={() => setView("cases")}
            onEditSnapshot={() => setModalState({ open: true, mode: "edit" })}
            onSendTurn={(role, text) =>
              runCaseAction((cid) => sendTurn(cid, role, text))
            }
            onUploadFile={(role, assertion, file) =>
              runCaseAction(
                (cid) => uploadEvidenceFile(cid, role, assertion, file),
                "证据文件已存证并完成元数据解析",
              )
            }
            onUploadText={(role, assertion, text) =>
              runCaseAction(
                (cid) => uploadEvidenceText(cid, role, assertion, text),
                "文本证据已登记入库",
              )
            }
            onFreeze={() =>
              runCaseAction(
                (cid) => freezeCase(cid),
                "卷宗已冻结并完成三分支并行核验",
                1,
              )
            }
            onFreezeTimeout={() =>
              runCaseAction(
                (cid) => freezeCaseOnTimeout(cid),
                "已按相对方超时策略强制冻结卷宗",
                2,
              )
            }
            onAdjudicate={() =>
              runCaseAction(
                (cid) => adjudicateCase(cid),
                "裁决链与零 Token 校验已完成",
                2,
              )
            }
            onReview={(body, idemKey) =>
              runCaseAction(
                (cid) => submitReview(cid, body, idemKey),
                "人工终审决定已绑定并落库",
              )
            }
            onExpireApproval={() =>
              runCaseAction(
                (cid) => expireApproval(cid),
                "审批已超时回退至待重审状态（VERIFIED）",
              )
            }
            onExecute={(body, idemKey) =>
              runCaseAction(
                (cid) => executeSettlement(cid, body, idemKey),
                (res) => `已返回幂等执行回执 Action #${res?.action_id ?? "—"}`,
              )
            }
            onCompensate={(body, idemKey) =>
              runCaseAction(
                (cid) => compensateSettlement(cid, body, idemKey),
                (res) =>
                  `已完成逆向冲正补偿 Action #${res?.action_id ?? "—"}，案件已关闭`,
              )
            }
            onCancelCase={() => {
              if (!window.confirm("确认撤销并取消当前案件？取消后不可恢复。")) {
                return;
              }
              runCaseAction((cid) => cancelCase(cid), "案件已取消（CANCELLED）");
            }}
            onJumpToPolicy={(clauseId) => {
              setPolicyJumpFilter(clauseId);
              setView("policies");
            }}
          />
        )}

        {view === "policies" && (
          <PoliciesPage
            key={demo ? "demo-policies" : "live-policies"}
            initialFilter={policyJumpFilter}
            onNotify={notify}
            onCountChange={setPolicyCount}
          />
        )}

        {view === "mcp" && (
          <McpSandboxPage
            key={demo ? "demo-mcp" : "live-mcp"}
            cases={cases}
            activeCaseId={activeCase?.id}
            onNotify={notify}
          />
        )}

        {view === "observability" && (
          <ObservabilityPage
            cases={cases}
            bandit={bandit}
            health={health}
            outbox={outbox}
            busy={busy}
            onRefresh={loadAll}
            onReplayOutbox={handleReplayOutbox}
            onSelectCase={handleSelectCase}
          />
        )}
      </AppShell>

      <CreateCaseModal
        open={modalState.open}
        mode={modalState.mode}
        initialOrder={modalState.mode === "edit" ? activeCase?.snapshot : null}
        initialInitiator={
          modalState.mode === "edit" ? activeCase?.initiator : "BUYER"
        }
        busy={busy}
        onClose={() => setModalState({ open: false, mode: "create" })}
        onSubmit={handleCreateOrEditSubmit}
      />

      <Toast notice={notice} onDismiss={() => setNotice(null)} />
    </>
  );
}
