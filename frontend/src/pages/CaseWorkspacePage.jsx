import React, { useState } from "react";
import {
  Check,
  Eye,
  MessagesSquare,
  FileSearch,
  Workflow,
  Stamp,
  LockKeyhole,
  ArrowLeft,
} from "lucide-react";
import { STAGES, STAGE_NAMES, SCOPES, caseNumber } from "../lib/constants";
import { StatusPill, EmptyState } from "../components/UiPrimitives";
import { CaseInspectorRail } from "../components/CaseInspectorRail";
import { TelemetryDrawer } from "../components/TelemetryDrawer";
import { AgentDiagnosticsBar } from "../components/AgentDiagnosticsBar";
import {
  RoomsView,
  EvidenceAndVerifyView,
  AdjudicationView,
  ReviewAndExecuteView,
} from "../components/WorkspaceTabs";

const WORKSPACE_TABS = [
  { id: 0, label: "双边隔离接待室", icon: MessagesSquare },
  { id: 1, label: "证据与三分支核验", icon: FileSearch },
  { id: 2, label: "冻结卷宗与裁决链", icon: Workflow },
  { id: 3, label: "人工终审与执行", icon: Stamp },
];

export function CaseWorkspacePage({
  caseData,
  traces,
  scope,
  onChangeScope,
  activeTab,
  onChangeTab,
  uploadRole,
  setUploadRole,
  busy,
  onBackToQueue,
  onEditSnapshot,
  onSendTurn,
  onUploadFile,
  onUploadText,
  onFreeze,
  onFreezeTimeout,
  onAdjudicate,
  onReview,
  onExpireApproval,
  onExecute,
  onCompensate,
  onCancelCase,
  onJumpToPolicy,
}) {
  const [highlightedEvidenceId, setHighlightedEvidenceId] = useState(null);

  if (!caseData) {
    return (
      <div className="page-scroll">
        <div className="page-container">
          <EmptyState
            title="未选择审理案件"
            description="请先从案件队列选择一条争议单，或新建真实案件进入三栏审理工作台。"
            action={
              <button
                type="button"
                className="btn btn-primary"
                onClick={onBackToQueue}
              >
                <ArrowLeft size={14} />
                返回案件队列
              </button>
            }
          />
        </div>
      </div>
    );
  }

  function handleJumpToEvidence(evidenceId) {
    setHighlightedEvidenceId(evidenceId);
    onChangeTab(1);
    setTimeout(() => {
      setHighlightedEvidenceId((curr) => (curr === evidenceId ? null : curr));
    }, 3200);
  }

  const currentStep = STAGES.indexOf(caseData.state);
  const scopeMeta = SCOPES.find((s) => s.id === scope) || SCOPES[0];

  return (
    <div className="workspace-shell">
      <section className="case-header-bar">
        <div className="case-header-top">
          <div className="case-title-group">
            <div className="case-title-line">
              <code
                style={{ fontSize: 12.5, color: "var(--muted)", fontWeight: 600 }}
              >
                {caseNumber(caseData.id)}
              </code>
              <h1>{caseData.snapshot?.title}</h1>
              <StatusPill state={caseData.state} />
            </div>
            <p className="case-subtitle">{caseData.snapshot?.issue}</p>
          </div>

          <div
            className="scope-switcher"
            role="group"
            aria-label="参与方可见域切换"
          >
            {SCOPES.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`scope-btn ${scope === item.id ? "active" : ""}`}
                onClick={() => onChangeScope(item.id)}
                title={item.desc}
              >
                {item.id === "ADMIN_AUDIT" ? <Eye /> : <LockKeyhole />}
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div className="stage-bar" aria-label="6 阶段确定性状态机进度">
          {STAGE_NAMES.map((stageName, idx) => {
            const done =
              currentStep >= 0 && (idx < currentStep || currentStep === 5);
            const current = idx === currentStep && currentStep !== 5;
            return (
              <div
                key={stageName}
                className={`stage-step ${done ? "done" : current ? "current" : ""}`}
              >
                <span className="stage-num">
                  {done ? <Check size={11} /> : idx + 1}
                </span>
                <span>{stageName}</span>
              </div>
            );
          })}
        </div>
      </section>

      {scope === "ADMIN_AUDIT" && (
        <AgentDiagnosticsBar caseData={caseData} traces={traces} />
      )}

      <nav className="workspace-tabs" aria-label="审理工作区标签">
        {WORKSPACE_TABS.map((t) => {
          const Icon = t.icon;
          let count = null;
          if (t.id === 1) count = (caseData.evidence || []).length;
          if (t.id === 2 && caseData.chain?.length) count = caseData.chain.length;
          if (t.id === 3 && caseData.actions?.length) count = caseData.actions.length;
          return (
            <button
              key={t.id}
              type="button"
              className={`ws-tab ${activeTab === t.id ? "active" : ""}`}
              onClick={() => onChangeTab(t.id)}
            >
              <Icon />
              <span>{t.label}</span>
              {count !== null && <span className="seg-count">{count}</span>}
            </button>
          );
        })}
      </nav>

      <div className="workspace-body">
        <div className="workspace-main">
          {scope !== "ADMIN_AUDIT" && (
            <div className="scope-banner">
              <div className="scope-banner-left">
                <LockKeyhole size={15} />
                <span>
                  <strong>可见域隔离实时模拟（{scopeMeta.short}）：</strong>
                  {scopeMeta.desc}（服务端当前仅返回{" "}
                  {(caseData.messages || []).length} 条消息与{" "}
                  {(caseData.evidence || []).length} 份证据）
                </span>
              </div>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => onChangeScope("ADMIN_AUDIT")}
              >
                切回管理员全景
              </button>
            </div>
          )}

          {activeTab === 0 && (
            <RoomsView
              caseData={caseData}
              scope={scope}
              busy={busy}
              onSendTurn={onSendTurn}
              onJumpEvidence={(role) => {
                setUploadRole(role);
                onChangeTab(1);
              }}
            />
          )}

          {activeTab === 1 && (
            <EvidenceAndVerifyView
              caseData={caseData}
              scope={scope}
              uploadRole={uploadRole}
              setUploadRole={setUploadRole}
              busy={busy}
              highlightedEvidenceId={highlightedEvidenceId}
              onUploadFile={onUploadFile}
              onUploadText={onUploadText}
              onFreeze={onFreeze}
              onGoTab={onChangeTab}
              onJumpToEvidence={handleJumpToEvidence}
              onJumpToPolicy={onJumpToPolicy}
            />
          )}

          {activeTab === 2 && (
            <AdjudicationView
              caseData={caseData}
              scope={scope}
              busy={busy}
              onFreeze={onFreeze}
              onAdjudicate={onAdjudicate}
              onGoTab={onChangeTab}
              onJumpToEvidence={handleJumpToEvidence}
              onJumpToPolicy={onJumpToPolicy}
            />
          )}

          {activeTab === 3 && (
            <ReviewAndExecuteView
              caseData={caseData}
              scope={scope}
              busy={busy}
              onReview={onReview}
              onExpireApproval={onExpireApproval}
              onExecute={onExecute}
              onCompensate={onCompensate}
              onGoTab={onChangeTab}
            />
          )}
        </div>

        <CaseInspectorRail
          caseData={caseData}
          scope={scope}
          busy={busy}
          onEditSnapshot={onEditSnapshot}
          onFreeze={onFreeze}
          onFreezeTimeout={onFreezeTimeout}
          onAdjudicate={onAdjudicate}
          onExpireApproval={onExpireApproval}
          onCancelCase={onCancelCase}
        />
      </div>

      <TelemetryDrawer
        key={`${caseData.id}-${scope}`}
        caseId={caseData.id}
        scope={scope}
        traces={traces}
      />
    </div>
  );
}
