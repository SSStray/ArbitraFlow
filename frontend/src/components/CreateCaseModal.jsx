import React, { useState, useEffect } from "react";
import { CASE_PRESETS, CATEGORIES, formatMoney } from "../lib/constants";
import { Modal } from "./UiPrimitives";

function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function toIsoOrNull(localStr) {
  if (!localStr) return null;
  const d = new Date(localStr);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

function buildInitialForm(initialOrder, initialInitiator = "BUYER") {
  const o = initialOrder || CASE_PRESETS[0].order;
  return {
    initiator: initialInitiator,
    title: o.title || "",
    category: o.category || "electronics",
    issue: o.issue || "",
    order_amount: String(o.order_amount ?? ""),
    requested_amount: String(o.requested_amount ?? ""),
    refunded_amount: String(o.refunded_amount ?? 0),
    tracking: o.tracking || "",
    expected_weight_g: o.expected_weight_g != null ? String(o.expected_weight_g) : "",
    shipped_weight_g: o.shipped_weight_g != null ? String(o.shipped_weight_g) : "",
    pickup_at: toLocalInput(o.pickup_at),
    delivered_at: toLocalInput(o.delivered_at),
    claimed_at: toLocalInput(o.claimed_at),
  };
}

export function CreateCaseModal({
  open,
  mode = "create",
  initialOrder = null,
  initialInitiator = "BUYER",
  busy = false,
  onClose,
  onSubmit,
}) {
  const [form, setForm] = useState(() =>
    buildInitialForm(initialOrder, initialInitiator),
  );
  const [error, setError] = useState("");

  useEffect(() => {
    if (open) {
      setForm(buildInitialForm(initialOrder, initialInitiator));
      setError("");
    }
  }, [open, initialOrder, initialInitiator]);

  const setField = (key, value) => setForm((prev) => ({ ...prev, [key]: value }));

  const orderNum = Number(form.order_amount || 0);
  const reqNum = Number(form.requested_amount || 0);
  const refundedNum = Number(form.refunded_amount || 0);
  const ceiling = Math.max(0, Math.min(orderNum, reqNum) - refundedNum);

  async function handleSave(e) {
    e.preventDefault();
    setError("");
    if (!form.title.trim() || !form.issue.trim()) {
      setError("请填写商品标题和争议描述。");
      return;
    }
    if (Number.isNaN(orderNum) || orderNum <= 0 || Number.isNaN(reqNum) || reqNum < 0) {
      setError("请填写有效的实付金额与申请退款金额（最多两位小数）。");
      return;
    }

    const order = {
      title: form.title.trim(),
      category: form.category || "general",
      issue: form.issue.trim(),
      order_amount: Math.round(orderNum * 100) / 100,
      requested_amount: Math.round(reqNum * 100) / 100,
      refunded_amount: Math.round(Math.max(0, refundedNum) * 100) / 100,
      tracking: form.tracking.trim(),
      expected_weight_g: form.expected_weight_g ? Math.round(Number(form.expected_weight_g)) : null,
      shipped_weight_g: form.shipped_weight_g !== "" ? Math.round(Number(form.shipped_weight_g)) : null,
      pickup_at: toIsoOrNull(form.pickup_at),
      delivered_at: toIsoOrNull(form.delivered_at),
      claimed_at: toIsoOrNull(form.claimed_at),
    };

    const ok = await onSubmit(order, form.initiator);
    if (ok) onClose();
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={mode === "edit" ? "编辑订单快照（仅发起方接待阶段可用）" : "新建履约争议案件"}
      subtitle={
        mode === "edit"
          ? "修改订单金额、物流或称重信息，提交时校验单调 fencing_token。"
          : "录入真实订单快照并进入 6 阶段确定性状态机，或快速套用典型场景模板。"
      }
      footer={
        <>
          <button type="button" className="btn" onClick={onClose} disabled={busy}>
            取消
          </button>
          <button
            type="submit"
            form="case-intake-form"
            className="btn btn-primary"
            disabled={busy}
          >
            {busy ? "提交中…" : mode === "edit" ? "保存订单快照" : "创建案件并进入审理"}
          </button>
        </>
      }
    >
      {mode === "create" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <span style={{ fontSize: 11.5, fontWeight: 600, color: "var(--muted)" }}>
            快速套用典型业务场景（可继续手动修改任意字段）
          </span>
          <div className="actions-row">
            {CASE_PRESETS.map((preset) => (
              <button
                key={preset.id}
                type="button"
                className="btn btn-sm"
                onClick={() => setForm(buildInitialForm(preset.order, preset.initiator))}
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>
      )}

      {error && (
        <div
          style={{
            padding: "9px 12px",
            borderRadius: 8,
            background: "var(--danger-soft)",
            border: "1px solid var(--danger-line)",
            color: "var(--danger)",
            fontSize: 12.5,
          }}
        >
          {error}
        </div>
      )}

      <form id="case-intake-form" onSubmit={handleSave} className="form-grid">
        <div className="field full">
          <label htmlFor="case-title">商品与争议标题 *</label>
          <input
            id="case-title"
            required
            maxLength={120}
            value={form.title}
            onChange={(e) => setField("title", e.target.value)}
            placeholder="例如：无线降噪耳机 Pro · 缺少充电盒"
          />
        </div>

        <div className="field">
          <label htmlFor="case-category">商品品类</label>
          <select
            id="case-category"
            value={form.category}
            onChange={(e) => setField("category", e.target.value)}
          >
            {CATEGORIES.map((cat) => (
              <option key={cat.id} value={cat.id}>
                {cat.label} ({cat.id})
              </option>
            ))}
          </select>
        </div>

        {mode === "create" && (
          <div className="field">
            <label htmlFor="case-initiator">争议发起方</label>
            <select
              id="case-initiator"
              value={form.initiator}
              onChange={(e) => setField("initiator", e.target.value)}
            >
              <option value="BUYER">买家（BUYER）</option>
              <option value="MERCHANT">商家（MERCHANT）</option>
            </select>
          </div>
        )}

        <div className="field full">
          <label htmlFor="case-issue">核心争议诉求与背景 *</label>
          <textarea
            id="case-issue"
            required
            maxLength={400}
            value={form.issue}
            onChange={(e) => setField("issue", e.target.value)}
            placeholder="描述收货异常、物流争议、双方分歧点等…"
          />
        </div>

        <div className="field">
          <label htmlFor="order-amount">订单实付金额（元）*</label>
          <input
            id="order-amount"
            type="number"
            min="0.01"
            step="0.01"
            required
            value={form.order_amount}
            onChange={(e) => setField("order_amount", e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="req-amount">申请退款金额（元）*</label>
          <input
            id="req-amount"
            type="number"
            min="0"
            step="0.01"
            required
            value={form.requested_amount}
            onChange={(e) => setField("requested_amount", e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="refunded-amount">历史已退金额（元）</label>
          <input
            id="refunded-amount"
            type="number"
            min="0"
            step="0.01"
            value={form.refunded_amount}
            onChange={(e) => setField("refunded_amount", e.target.value)}
          />
        </div>

        <div className="field">
          <label>确定性护栏 · 实时可退上限</label>
          <div
            className="mono"
            style={{
              padding: "8px 11px",
              borderRadius: 8,
              border: "1px solid var(--line)",
              background: "var(--bg)",
              fontWeight: 600,
              color: reqNum > orderNum ? "var(--danger)" : "var(--ink)",
            }}
          >
            {formatMoney(ceiling)}
            {reqNum > orderNum && " （申请已超实付，将触发冲突拦截）"}
          </div>
        </div>

        <div className="field">
          <label htmlFor="tracking-no">物流运单号</label>
          <input
            id="tracking-no"
            maxLength={50}
            value={form.tracking}
            onChange={(e) => setField("tracking", e.target.value)}
            placeholder="例如：SF52006177"
          />
        </div>

        <div
          className="field"
          style={{
            display: "grid",
            gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1fr)",
            gap: 8,
            minWidth: 0,
          }}
        >
          <div className="field">
            <label htmlFor="exp-weight">预期重量 (g)</label>
            <input
              id="exp-weight"
              type="number"
              min="1"
              value={form.expected_weight_g}
              onChange={(e) => setField("expected_weight_g", e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="ship-weight">揽收重量 (g)</label>
            <input
              id="ship-weight"
              type="number"
              min="0"
              value={form.shipped_weight_g}
              onChange={(e) => setField("shipped_weight_g", e.target.value)}
            />
          </div>
        </div>

        <div className="field">
          <label htmlFor="pickup-at">物流揽收时间</label>
          <input
            id="pickup-at"
            type="datetime-local"
            value={form.pickup_at}
            onChange={(e) => setField("pickup_at", e.target.value)}
          />
        </div>

        <div className="field">
          <label htmlFor="delivered-at">物流签收时间</label>
          <input
            id="delivered-at"
            type="datetime-local"
            value={form.delivered_at}
            onChange={(e) => setField("delivered_at", e.target.value)}
          />
        </div>

        <div className="field full">
          <label htmlFor="claimed-at">发起报损 / 申请时间</label>
          <input
            id="claimed-at"
            type="datetime-local"
            value={form.claimed_at}
            onChange={(e) => setField("claimed_at", e.target.value)}
          />
        </div>
      </form>
    </Modal>
  );
}
