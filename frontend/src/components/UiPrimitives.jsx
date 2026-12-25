import React, { useState } from "react";
import {
  Check,
  Copy,
  X,
  FolderOpen,
  AlertTriangle,
  CheckCircle2,
  OctagonAlert,
} from "lucide-react";
import { STATE_META, shortHash } from "../lib/constants";

export function StatusPill({ state, label, tone }) {
  const meta = STATE_META[state] || { label: state || "未知", tone: "slate" };
  return (
    <span className={`pill ${tone || meta.tone}`}>{label || meta.label}</span>
  );
}

export function CopyHash({ value, label }) {
  const [copied, setCopied] = useState(false);
  if (!value) return <span className="mono" style={{ color: "var(--muted)" }}>—</span>;

  async function onCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // clipboard blocked in non-secure context
    }
  }

  return (
    <span className="hash-chip" title={value}>
      {label && <span style={{ color: "var(--muted)" }}>{label}</span>}
      <span>{shortHash(value, 12, 8)}</span>
      <button type="button" onClick={onCopy} aria-label="复制哈希">
        {copied ? <Check /> : <Copy />}
      </button>
    </span>
  );
}

export function JsonDisclosure({ data, title = "查看原始审计 JSON" }) {
  return (
    <details className="json-disclosure">
      <summary>{title}</summary>
      <pre>{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}

export function MetricTile({ icon: Icon, label, value, sub, valueClass = "" }) {
  return (
    <div className="card kpi-card">
      <div className="kpi-top">
        <span>{label}</span>
        {Icon && <Icon />}
      </div>
      <div className={`kpi-value tabular ${valueClass}`}>{value}</div>
      {sub && <div className="kpi-sub">{sub}</div>}
    </div>
  );
}

export function WeightDeltaBar({ expected, shipped }) {
  if (!expected && shipped == null) return null;
  const exp = Number(expected || 0);
  const act = Number(shipped ?? 0);
  const diff = exp > 0 ? act - exp : 0;
  const pct = exp > 0 ? Math.round((Math.abs(diff) / exp) * 100) : 0;
  const anomaly = exp > 0 && Math.abs(diff) > Math.max(30, exp * 0.15);
  const ratio = exp > 0 ? Math.min(100, Math.max(6, Math.round((act / exp) * 100))) : 100;

  return (
    <div className="weight-box">
      <div className="kv-row">
        <span>称重 / 标准</span>
        <strong className="mono">
          {shipped != null ? `${act}g` : "缺失"} / {exp ? `${exp}g` : "—"}
        </strong>
      </div>
      {exp > 0 && shipped != null && (
        <>
          <div className="weight-track">
            <div
              className={`weight-fill ${anomaly ? "anomaly" : ""}`}
              style={{ width: `${ratio}%` }}
            />
          </div>
          <div className="kv-row" style={{ fontSize: "11.5px" }}>
            <span style={{ color: anomaly ? "var(--danger)" : "var(--good)", display: "inline-flex", alignItems: "center", gap: 4 }}>
              {anomaly ? <AlertTriangle size={12} /> : <CheckCircle2 size={12} />}
              {anomaly ? `偏差 ${diff > 0 ? "+" : ""}${diff} g（${pct}%，超 15% 容差）` : "称重在正常容差范围内"}
            </span>
            <span className="mono">{ratio}%</span>
          </div>
        </>
      )}
    </div>
  );
}

export function EmptyState({ icon: Icon = FolderOpen, title, description, action }) {
  return (
    <div className="card empty-state">
      <Icon />
      {title && <h3>{title}</h3>}
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

export function Modal({ open, title, subtitle, onClose, children, footer }) {
  if (!open) return null;
  return (
    <div
      className="modal-backdrop"
      role="dialog"
      aria-modal="true"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose?.();
      }}
    >
      <div className="modal-panel">
        <div className="modal-head">
          <div>
            <h2>{title}</h2>
            {subtitle && (
              <div style={{ fontSize: 12, color: "var(--muted)", marginTop: 2 }}>
                {subtitle}
              </div>
            )}
          </div>
          <button
            type="button"
            className="btn-icon"
            aria-label="关闭弹窗"
            onClick={onClose}
          >
            <X />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function Toast({ notice, onDismiss }) {
  if (!notice) return null;
  return (
    <div
      role="status"
      className={`toast ${notice.error ? "error" : ""}`}
      onClick={onDismiss}
    >
      {notice.error ? <OctagonAlert /> : <CheckCircle2 />}
      <span>{notice.text}</span>
    </div>
  );
}
