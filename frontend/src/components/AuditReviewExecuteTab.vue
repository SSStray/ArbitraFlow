<script setup>
import { computed, ref } from "vue";
import {
  LockKeyhole,
  Stamp,
  ArrowRight,
  Scale,
  RotateCcw,
  ReceiptText,
  Undo2,
} from "lucide-vue-next";
import {
  DECISIONS,
  formatMoney,
  formatDateTime,
  calcRefundLimit,
} from "../lib/constants";
import CopyHash from "./ui/CopyHash.vue";
import JsonDisclosure from "./ui/JsonDisclosure.vue";
import EmptyState from "./ui/EmptyState.vue";

const props = defineProps({
  caseData: { type: Object, required: true },
  scope: { type: String, default: "ADMIN_AUDIT" },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits([
  "review",
  "expireApproval",
  "execute",
  "compensate",
  "goTab",
]);

const decision = ref("APPROVE");
const amount = ref("");
const comment = ref("");

const latestDraft = computed(() => (props.caseData.chain || []).at(-1)?.payload || {});
const latestReview = computed(() => (props.caseData.reviews || []).at(-1) || null);
const actions = computed(() => props.caseData.actions || []);
const settleAction = computed(
  () => actions.value.find((a) => a.kind === "SETTLE") || null,
);
const hasReversed = computed(() => actions.value.some((a) => a.kind === "REVERSE"));
const readyForReview = computed(
  () =>
    props.caseData.state === "HUMAN_REVIEW" &&
    props.caseData.status === "VERIFIED",
);
const refundLimit = computed(() => calcRefundLimit(props.caseData.snapshot));
const invalidModified = computed(
  () =>
    decision.value === "MODIFY_AND_APPROVE" &&
    (amount.value === "" ||
      Number(amount.value) < 0 ||
      Number(amount.value) > refundLimit.value),
);

function decisionLabel(id) {
  return DECISIONS.find((d) => d.id === id)?.label || id;
}

function handleSubmitReview() {
  if (props.busy || invalidModified.value) return;
  const body = {
    decision: decision.value,
    comment: comment.value.trim(),
    draft_hash: props.caseData.draft_hash,
    fencing_token: props.caseData.fencing_token,
  };
  if (decision.value === "MODIFY_AND_APPROVE") {
    body.amount = Math.round(Number(amount.value) * 100) / 100;
  }
  emit("review", {
    body,
    idemKey: `review-${props.caseData.draft_hash}-${props.caseData.fencing_token}`,
  });
}
</script>

<template>
  <EmptyState
    v-if="scope !== 'ADMIN_AUDIT'"
    :icon="LockKeyhole"
    title="人工终审与资金执行仅限管理员审计域"
    description="买家与商家无权访问或干预人工终审签批及下游结算执行。"
  />

  <EmptyState
    v-else-if="!caseData.draft_hash"
    :icon="Stamp"
    :title="
      caseData.status === 'MANUAL_REVIEW_REQUIRED'
        ? '裁决校验未通过，案件已转人工处理'
        : '尚无待签批的裁决草案'
    "
    description="请先完成卷宗冻结与裁决链运行，生成经过零 Token 护栏校验的草案后，再进入人工终审。"
  >
    <template #action>
      <button type="button" class="btn" @click="emit('goTab', 2)">
        前往冻结卷宗与裁决链
        <ArrowRight :size="13" />
      </button>
    </template>
  </EmptyState>

  <template v-else>
    <section class="card card-pad">
      <div class="card-head">
        <h3 class="card-title">
          <Scale />
          {{ readyForReview ? "待签批裁决草案" : "当前绑定裁决方案" }}
        </h3>
        <div class="actions-row">
          <span class="pill dark">
            建议赔付 {{ formatMoney(latestDraft.recommended_refund_amount) }}
          </span>
          <span class="pill emerald">可退上限 {{ formatMoney(refundLimit) }}</span>
        </div>
      </div>

      <p style="margin: 0 0 12px; font-size: 13.5px; line-height: 1.65">
        {{ latestDraft.rationale }}
      </p>

      <div
        class="actions-row"
        :style="{ marginBottom: readyForReview ? '16px' : '0' }"
      >
        <CopyHash label="DRAFT_HASH" :value="caseData.draft_hash" />
        <span class="pill">fencing_token v{{ caseData.fencing_token }}</span>
      </div>

      <form
        v-if="readyForReview"
        style="
          display: flex;
          flex-direction: column;
          gap: 14px;
          padding-top: 14px;
          border-top: 1px solid var(--line);
        "
        @submit.prevent="handleSubmitReview"
      >
        <div>
          <div
            style="
              font-size: 12px;
              font-weight: 600;
              color: var(--ink-secondary);
              margin-bottom: 8px;
            "
          >
            选择人工终审决定（将严格绑定当前草稿哈希与单调令牌）
          </div>
          <div class="decision-grid">
            <button
              v-for="d in DECISIONS"
              :key="d.id"
              type="button"
              :class="['decision-option', { selected: decision === d.id }]"
              @click="decision = d.id"
            >
              <strong>{{ d.label }}</strong>
              <small>{{ d.desc }}</small>
            </button>
          </div>
        </div>

        <div
          v-if="decision === 'MODIFY_AND_APPROVE'"
          class="field"
          style="max-width: 320px"
        >
          <label>
            核定退款金额（元 · 确定性上限 {{ formatMoney(refundLimit) }}）
          </label>
          <input
            v-model="amount"
            type="number"
            min="0"
            :max="refundLimit"
            step="0.01"
            required
            :placeholder="`0.00 ~ ${refundLimit.toFixed(2)}`"
          />
        </div>

        <div class="field">
          <label>审核签批意见（写入不可变审计台账）</label>
          <textarea
            v-model="comment"
            maxlength="500"
            placeholder="填写核定理由、证据采信说明或退回补证要求…"
          />
        </div>

        <div style="display: flex; justify-content: flex-end">
          <button
            type="submit"
            class="btn btn-primary"
            :disabled="busy || invalidModified"
          >
            <Stamp :size="14" />
            提交人工终审决定
          </button>
        </div>
      </form>
    </section>

    <section v-if="latestReview" class="card card-pad">
      <div class="card-head">
        <h3 class="card-title">
          <Stamp />
          最新人工签批记录 #{{ latestReview.id }}
        </h3>
        <div class="actions-row">
          <span class="pill info">{{ decisionLabel(latestReview.decision) }}</span>
          <button
            v-if="caseData.status === 'APPROVED'"
            type="button"
            class="btn btn-warn btn-sm"
            :disabled="busy"
            @click="emit('expireApproval')"
          >
            <RotateCcw :size="13" />
            校验超时回退重审
          </button>
        </div>
      </div>

      <div class="kv-list" style="margin-bottom: 10px">
        <div class="kv-row">
          <span>审批意见</span>
          <strong>{{ latestReview.comment || "（未填备注）" }}</strong>
        </div>
        <div class="kv-row">
          <span>审批有效期至（expires_at）</span>
          <strong class="mono">{{ formatDateTime(latestReview.expires_at) }}</strong>
        </div>
        <div class="kv-row">
          <span>绑定令牌</span>
          <strong class="mono">v{{ latestReview.fencing_token }}</strong>
        </div>
      </div>

      <JsonDisclosure title="展开完整审批签批凭证" :data="latestReview" />
    </section>

    <section
      v-if="['APPROVED', 'EXECUTED', 'COMPENSATED'].includes(caseData.status)"
      class="card card-pad"
    >
      <div class="card-head">
        <h3 class="card-title">
          <ReceiptText />
          幂等结算执行与冲正补偿台账
        </h3>
        <div class="actions-row">
          <button
            v-if="latestReview && ['APPROVED', 'EXECUTED'].includes(caseData.status)"
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="busy"
            @click="
              emit('execute', {
                body: {
                  review_id: latestReview.id,
                  draft_hash: latestReview.draft_hash,
                  fencing_token: latestReview.fencing_token,
                },
                idemKey: `execute-${latestReview.id}`,
              })
            "
          >
            <template v-if="settleAction">
              <RotateCcw :size="13" />
              重复执行验证幂等
            </template>
            <template v-else>执行已批准结算方案</template>
          </button>

          <button
            v-if="settleAction && caseData.state === 'EXECUTED' && !hasReversed"
            type="button"
            class="btn btn-danger btn-sm"
            :disabled="busy"
            @click="
              emit('compensate', {
                body: {
                  action_id: settleAction.id,
                  fencing_token: caseData.fencing_token,
                },
                idemKey: `compensate-${settleAction.id}`,
              })
            "
          >
            <Undo2 :size="13" />
            执行资金冲正（Compensate）
          </button>
        </div>
      </div>

      <p style="margin: 0 0 12px; font-size: 12.5px; color: var(--muted)">
        通过 RabbitMQ 事务 Outbox 与确定性 Idempotency-Key 保障同一审批单重复点击仅产生一条结算记录；已结算案件支持触发逆向冲正补偿（REVERSE）并推进至 CLOSED 闭环。
      </p>

      <div v-if="actions.length === 0" style="font-size: 13px; color: var(--muted)">
        尚未触发资金结算执行。
      </div>
      <div v-else style="display: flex; flex-direction: column; gap: 10px">
        <div
          v-for="act in actions"
          :key="act.id"
          style="
            padding: 12px 14px;
            border-radius: 9px;
            border: 1px solid var(--line);
            background: var(--surface-raised);
            display: flex;
            flex-direction: column;
            gap: 8px;
          "
        >
          <div class="actions-row" style="justify-content: space-between">
            <div class="actions-row">
              <span :class="['pill', act.kind === 'REVERSE' ? 'amber' : 'emerald']">
                {{ act.kind === "REVERSE" ? "逆向冲正 REVERSE" : "结算放款 SETTLE" }}
              </span>
              <strong class="mono">Action #{{ act.id }}</strong>
              <strong class="mono">{{ formatMoney(act.amount) }}</strong>
              <span class="pill">{{ act.receipt?.provider || "local-simulator" }}</span>
            </div>
            <CopyHash label="EXT_ID" :value="act.receipt?.external_id" />
          </div>
          <JsonDisclosure title="展开执行回执与幂等凭据" :data="act" />
        </div>
      </div>
    </section>
  </template>
</template>
