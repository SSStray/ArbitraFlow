import React from "react";
import {
  Pencil,
  LockKeyhole,
  Clock,
  Scale,
  RotateCcw,
  Trash2,
  ShieldAlert,
  Truck,
  Wallet,
} from "lucide-react";
import {
  STATUS_LABELS,
  ROLE_NAMES,
  calcRefundLimit,
  formatMoney,
  formatDateTime,
} from "../lib/constants";
import { WeightDeltaBar, CopyHash } from "./UiPrimitives";

export function CaseInspectorRail({
  caseData,
  scope,
  busy,
  onEditSnapshot,
  onFreeze,
  onFreezeTimeout,
  onAdjudicate,
  onExpireApproval,
  onCancelCase,
}) {
  const snap = caseData.snapshot || {};
  const refundLimit = calcRefundLimit(snap);
  const ratio =
    snap.order_amount > 0
      ? Math.min(100, Math.round((snap.requested_amount / snap.order_amount) * 100))
      : 0;
  const isAdmin = scope === "ADMIN_AUDIT";

  const canEdit = isAdmin && caseData.state === "INTAKE_INITIATOR";
  const canFreeze = isAdmin && caseData.state === "EVIDENCE_COLLECTION";
  const canTimeoutFreeze = isAdmin && caseData.state === "INTAKE_COUNTERPARTY";
  const canAdjudicate = isAdmin && caseData.state === "ADJUDICATION_FROZEN";
  const canExpire =
    isAdmin &&
    caseData.state === "HUMAN_REVIEW" &&
    caseData.status === "APPROVED";
  const canCancel =
    isAdmin &&
    ["INTAKE_INITIATOR", "INTAKE_COUNTERPARTY", "EVIDENCE_COLLECTION"].includes(
      caseData.state,
    );

  return (
    <aside className="inspector-rail" aria-label="案件风控与治理侧栏">
      <div className="inspector-section">
        <div className="inspector-title">
          <span>财务与赔付护栏</span>
          <Wallet size={13} />
        </div>
        <div className="kv-list">
          <div className="kv-row">
            <span>订单实付</span>
            <strong className="mono">{formatMoney(snap.order_amount)}</strong>
          </div>
          <div className="kv-row">
            <span>申请退款</span>
            <strong
              className="mono"
              style={{
                color:
                  snap.requested_amount > snap.order_amount
                    ? "var(--danger)"
                    : "var(--ink)",
              }}
            >
              {formatMoney(snap.requested_amount)}
            </strong>
          </div>
          <div className="kv-row">
            <span>历史已退</span>
            <strong className="mono">{formatMoney(snap.refunded_amount || 0)}</strong>
          </div>
          <div
            className="kv-row"
            style={{
              paddingTop: 6,
              borderTop: "1px solid var(--line)",
            }}
          >
            <span style={{ color: "var(--ink)", fontWeight: 600 }}>确定性可退上限</span>
            <strong className="mono" style={{ color: "var(--good)", fontSize: 14 }}>
              {formatMoney(refundLimit)}
            </strong>
          </div>
        </div>
        <div>
          <div className="kv-row" style={{ fontSize: 11, marginBottom: 4 }}>
            <span>申退占订单比例</span>
            <span className="mono">{ratio}%</span>
          </div>
          <div className="meter">
            <div
              style={{
                width: `${ratio}%`,
                background:
                  snap.requested_amount > snap.order_amount
                    ? "var(--danger)"
                    : "var(--primary)",
              }}
            />
          </div>
        </div>
      </div>

      <div className="inspector-section">
        <div className="inspector-title">
          <span>物流与订单快照</span>
          <Truck size={13} />
        </div>
        <div className="kv-list">
          <div className="kv-row">
            <span>发起方</span>
            <strong>{ROLE_NAMES[caseData.initiator] || caseData.initiator}</strong>
          </div>
          <div className="kv-row">
            <span>商品品类</span>
            <strong className="mono">{snap.category || "general"}</strong>
          </div>
          <div className="kv-row">
            <span>物流单号</span>
            <strong className="mono">{snap.tracking || "未录入"}</strong>
          </div>
          <div className="kv-row">
            <span>揽收时间</span>
            <strong className="mono">{formatDateTime(snap.pickup_at)}</strong>
          </div>
          <div className="kv-row">
            <span>签收时间</span>
            <strong className="mono">{formatDateTime(snap.delivered_at)}</strong>
          </div>
          <div className="kv-row">
            <span>报损时间</span>
            <strong className="mono">{formatDateTime(snap.claimed_at)}</strong>
          </div>
          <div className="kv-row">
            <span>响应截止</span>
            <strong className="mono">{formatDateTime(caseData.deadline)}</strong>
          </div>
        </div>
        <WeightDeltaBar
          expected={snap.expected_weight_g}
          shipped={snap.shipped_weight_g}
        />
      </div>

      <div className="inspector-section">
        <div className="inspector-title">
          <span>状态机与并发控制</span>
          <ShieldAlert size={13} />
        </div>
        <div className="kv-list">
          <div className="kv-row">
            <span>子状态</span>
            <strong>{STATUS_LABELS[caseData.status] || caseData.status}</strong>
          </div>
          <div className="kv-row">
            <span>单调令牌</span>
            <strong className="mono">fencing v{caseData.fencing_token}</strong>
          </div>
          <div className="kv-row">
            <span>超时冻结标记</span>
            <strong>{caseData.respondent_timeout ? "已触发超时" : "正常"}</strong>
          </div>
        </div>
        {caseData.draft_hash && (
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            <span style={{ fontSize: 11, color: "var(--muted)" }}>绑定草案哈希</span>
            <CopyHash value={caseData.draft_hash} />
          </div>
        )}
      </div>

      <div className="inspector-section">
        <div className="inspector-title">
          <span>治理快捷动作</span>
        </div>
        {!isAdmin ? (
          <div style={{ fontSize: 12, color: "var(--muted)", lineHeight: 1.5 }}>
            当前处于 <code>{scope}</code> 隔离预览视角，切回「管理员全景」后可执行状态机流转操作。
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
            {canEdit && (
              <button
                type="button"
                className="btn btn-sm"
                style={{ justifyContent: "flex-start" }}
                disabled={busy}
                onClick={onEditSnapshot}
              >
                <Pencil size={13} />
                编辑订单快照（PATCH）
              </button>
            )}
            {canFreeze && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                style={{ justifyContent: "flex-start" }}
                disabled={busy}
                onClick={onFreeze}
              >
                <LockKeyhole size={13} />
                冻结卷宗并三分支核验
              </button>
            )}
            {canTimeoutFreeze && (
              <button
                type="button"
                className="btn btn-warn btn-sm"
                style={{ justifyContent: "flex-start" }}
                disabled={busy}
                onClick={onFreezeTimeout}
                title="当相对方超过 deadline 仍未响应时，允许强制冻结现有材料"
              >
                <Clock size={13} />
                触发超时强制冻结
              </button>
            )}
            {canAdjudicate && (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                style={{ justifyContent: "flex-start" }}
                disabled={busy}
                onClick={onAdjudicate}
              >
                <Scale size={13} />
                运行裁决链与 Bandit 路由
              </button>
            )}
            {canExpire && (
              <button
                type="button"
                className="btn btn-warn btn-sm"
                style={{ justifyContent: "flex-start" }}
                disabled={busy}
                onClick={onExpireApproval}
                title="若审批已超过 expires_at 且未结算，可触发回退重审"
              >
                <RotateCcw size={13} />
                检验审批过期回退
              </button>
            )}
            {canCancel && (
              <button
                type="button"
                className="btn btn-danger btn-sm"
                style={{ justifyContent: "flex-start" }}
                disabled={busy}
                onClick={onCancelCase}
              >
                <Trash2 size={13} />
                撤销 / 取消案件
              </button>
            )}
            {!canEdit &&
              !canFreeze &&
              !canTimeoutFreeze &&
              !canAdjudicate &&
              !canExpire &&
              !canCancel && (
                <div style={{ fontSize: 12, color: "var(--muted)" }}>
                  当前处于终审或完结态，请在左侧主工作区进行审批、结算或冲正操作。
                </div>
              )}
          </div>
        )}
      </div>
    </aside>
  );
}
