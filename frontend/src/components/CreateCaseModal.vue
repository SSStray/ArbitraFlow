<script setup>
import { computed, reactive, ref, watch } from "vue";
import { CASE_PRESETS, CATEGORIES, formatMoney } from "../lib/constants";
import ModalDialog from "./ui/ModalDialog.vue";

const props = defineProps({
  open: { type: Boolean, default: false },
  mode: { type: String, default: "create" },
  initialOrder: { type: Object, default: null },
  initialInitiator: { type: String, default: "BUYER" },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits(["close", "submit"]);

function toLocalInput(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours(),
  )}:${pad(d.getMinutes())}`;
}

function toIsoOrNull(localStr) {
  if (!localStr) return null;
  const d = new Date(localStr);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

function buildFormState(orderObj, initRole = "BUYER") {
  const o = orderObj || CASE_PRESETS[0].order;
  return {
    initiator: initRole,
    title: o.title || "",
    category: o.category || "electronics",
    issue: o.issue || "",
    order_amount: String(o.order_amount ?? ""),
    requested_amount: String(o.requested_amount ?? ""),
    refunded_amount: String(o.refunded_amount ?? 0),
    claim_type: o.claim_type || "partial_refund",
    merchant_offer_amount:
      o.merchant_offer_amount != null ? String(o.merchant_offer_amount) : "0",
    merchant_stance: o.merchant_stance || "",
    negotiation_history: Array.isArray(o.negotiation_history)
      ? o.negotiation_history
      : [],
    tracking: o.tracking || "",
    expected_weight_g:
      o.expected_weight_g != null ? String(o.expected_weight_g) : "",
    shipped_weight_g:
      o.shipped_weight_g != null ? String(o.shipped_weight_g) : "",
    pickup_at: toLocalInput(o.pickup_at),
    delivered_at: toLocalInput(o.delivered_at),
    claimed_at: toLocalInput(o.claimed_at),
  };
}

const form = reactive(buildFormState(props.initialOrder, props.initialInitiator));
const error = ref("");

function applyPreset(orderObj, initRole) {
  Object.assign(form, buildFormState(orderObj, initRole));
}

watch(
  () => [props.open, props.initialOrder, props.initialInitiator],
  ([isOpen]) => {
    if (isOpen) {
      applyPreset(props.initialOrder, props.initialInitiator);
      error.value = "";
    }
  },
);

const orderNum = computed(() => Number(form.order_amount || 0));
const reqNum = computed(() => Number(form.requested_amount || 0));
const refundedNum = computed(() => Number(form.refunded_amount || 0));
const ceiling = computed(() =>
  Math.max(0, Math.min(orderNum.value, reqNum.value) - refundedNum.value),
);

function handleSave() {
  error.value = "";
  if (!form.title.trim() || !form.issue.trim()) {
    error.value = "请填写商品标题和争议描述。";
    return;
  }
  if (
    Number.isNaN(orderNum.value) ||
    orderNum.value <= 0 ||
    Number.isNaN(reqNum.value) ||
    reqNum.value < 0
  ) {
    error.value = "请填写有效的实付金额与申请退款金额（最多两位小数）。";
    return;
  }

  const offerVal =
    form.merchant_offer_amount === ""
      ? null
      : Math.round(Math.max(0, Number(form.merchant_offer_amount)) * 100) / 100;

  const order = {
    title: form.title.trim(),
    category: form.category || "general",
    issue: form.issue.trim(),
    order_amount: Math.round(orderNum.value * 100) / 100,
    requested_amount: Math.round(reqNum.value * 100) / 100,
    refunded_amount: Math.round(Math.max(0, refundedNum.value) * 100) / 100,
    claim_type: form.claim_type || "partial_refund",
    merchant_offer_amount: offerVal,
    merchant_stance: form.merchant_stance.trim(),
    negotiation_history: form.negotiation_history || [],
    tracking: form.tracking.trim(),
    expected_weight_g: form.expected_weight_g
      ? Math.round(Number(form.expected_weight_g))
      : null,
    shipped_weight_g:
      form.shipped_weight_g !== ""
        ? Math.round(Number(form.shipped_weight_g))
        : null,
    pickup_at: toIsoOrNull(form.pickup_at),
    delivered_at: toIsoOrNull(form.delivered_at),
    claimed_at: toIsoOrNull(form.claimed_at),
  };

  emit("submit", { order, initiator: form.initiator });
}
</script>

<template>
  <ModalDialog
    :open="open"
    :title="mode === 'edit' ? '编辑订单快照（仅初始受理阶段可用）' : '新建履约仲裁工单'"
    :subtitle="
      mode === 'edit'
        ? '修改订单金额、物流或称重信息，提交时校验并发版本号。'
        : '录入买卖协商破裂升级的订单事实，或快速套用典型电商纠纷模板。'
    "
    @close="emit('close')"
  >
    <div
      v-if="mode === 'create'"
      style="display: flex; flex-direction: column; gap: 6px"
    >
      <span style="font-size: 11.5px; font-weight: 600; color: var(--muted)">
        快速套用典型业务场景（含预设协商破裂记录，可继续修改任意字段）
      </span>
      <div class="actions-row">
        <button
          v-for="preset in CASE_PRESETS"
          :key="preset.id"
          type="button"
          class="btn btn-sm"
          @click="applyPreset(preset.order, preset.initiator)"
        >
          {{ preset.label }}
        </button>
      </div>
    </div>

    <div
      v-if="error"
      style="
        padding: 9px 12px;
        border-radius: 8px;
        background: var(--danger-soft);
        border: 1px solid var(--danger-line);
        color: var(--danger);
        font-size: 12.5px;
      "
    >
      {{ error }}
    </div>

    <form
      id="case-intake-form"
      class="form-grid"
      @submit.prevent="handleSave"
    >
      <div class="field full">
        <label for="case-title">商品与争议标题 *</label>
        <input
          id="case-title"
          v-model="form.title"
          required
          maxlength="120"
          placeholder="例如：无线降噪耳机 Pro · 缺少充电盒"
        />
      </div>

      <div class="field">
        <label for="case-category">商品品类</label>
        <select id="case-category" v-model="form.category">
          <option v-for="cat in CATEGORIES" :key="cat.id" :value="cat.id">
            {{ cat.label }} ({{ cat.id }})
          </option>
        </select>
      </div>

      <div v-if="mode === 'create'" class="field">
        <label for="case-initiator">仲裁发起方</label>
        <select id="case-initiator" v-model="form.initiator">
          <option value="BUYER">买家（BUYER）</option>
          <option value="MERCHANT">商家（MERCHANT）</option>
        </select>
      </div>

      <div class="field full">
        <label for="case-issue">核心争议诉求与协商破裂背景 *</label>
        <textarea
          id="case-issue"
          v-model="form.issue"
          required
          maxlength="400"
          placeholder="描述收货异常、物流争议、双方协商无果的分歧点…"
        />
      </div>

      <div class="field">
        <label for="order-amount">订单实付金额（元）*</label>
        <input
          id="order-amount"
          v-model="form.order_amount"
          type="number"
          min="0.01"
          step="0.01"
          required
        />
      </div>

      <div class="field">
        <label for="req-amount">买家诉求退款（元）*</label>
        <input
          id="req-amount"
          v-model="form.requested_amount"
          type="number"
          min="0"
          step="0.01"
          required
        />
      </div>

      <div class="field">
        <label for="merchant-offer">商家协商愿退金额（元）</label>
        <input
          id="merchant-offer"
          v-model="form.merchant_offer_amount"
          type="number"
          min="0"
          step="0.01"
        />
      </div>

      <div class="field">
        <label>确定性护栏 · 实时可退上限</label>
        <div
          class="mono"
          :style="{
            padding: '8px 11px',
            borderRadius: '8px',
            border: '1px solid var(--line)',
            background: 'var(--bg)',
            fontWeight: 600,
            color: reqNum > orderNum ? 'var(--danger)' : 'var(--ink)',
          }"
        >
          {{ formatMoney(ceiling) }}
          {{ reqNum > orderNum ? " （申请已超实付，将触发冲突拦截）" : "" }}
        </div>
      </div>

      <div class="field full">
        <label for="merchant-stance">商家协商底线与抗辩摘要</label>
        <input
          id="merchant-stance"
          v-model="form.merchant_stance"
          maxlength="400"
          placeholder="例如：仓库复核出库完整，拒绝退款，要求买家提供快递红章称重证明"
        />
      </div>

      <div class="field">
        <label for="tracking-no">物流运单号</label>
        <input
          id="tracking-no"
          v-model="form.tracking"
          maxlength="50"
          placeholder="例如：SF52006177"
        />
      </div>

      <div
        class="field"
        style="
          display: grid;
          grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
          gap: 8px;
          min-width: 0;
        "
      >
        <div class="field">
          <label for="exp-weight">标准重量 (g)</label>
          <input
            id="exp-weight"
            v-model="form.expected_weight_g"
            type="number"
            min="1"
          />
        </div>
        <div class="field">
          <label for="ship-weight">揽收重量 (g)</label>
          <input
            id="ship-weight"
            v-model="form.shipped_weight_g"
            type="number"
            min="0"
          />
        </div>
      </div>

      <div class="field">
        <label for="pickup-at">物流揽收时间</label>
        <input id="pickup-at" v-model="form.pickup_at" type="datetime-local" />
      </div>

      <div class="field">
        <label for="delivered-at">物流签收时间</label>
        <input
          id="delivered-at"
          v-model="form.delivered_at"
          type="datetime-local"
        />
      </div>

      <div class="field full">
        <label for="claimed-at">发起报损 / 申请时间</label>
        <input id="claimed-at" v-model="form.claimed_at" type="datetime-local" />
      </div>
    </form>

    <template #footer>
      <button
        type="button"
        class="btn"
        :disabled="busy"
        @click="emit('close')"
      >
        取消
      </button>
      <button
        type="submit"
        form="case-intake-form"
        class="btn btn-primary"
        :disabled="busy"
      >
        {{ busy ? "提交中…" : mode === "edit" ? "保存订单快照" : "创建工单并进入裁决台" }}
      </button>
    </template>
  </ModalDialog>
</template>
