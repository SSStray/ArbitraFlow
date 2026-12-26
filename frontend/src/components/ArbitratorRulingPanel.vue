<script setup>
import { computed, ref, watch } from "vue";
import {
  Sparkles,
  CheckCircle2,
  AlertTriangle,
  Send,
  Copy,
  Check,
  RotateCcw,
  Undo2,
  ShieldCheck,
  LockKeyhole,
  ReceiptText,
  Eye,
  FileCheck2,
  RefreshCw,
} from "lucide-vue-next";
import { formatMoney, calcRefundLimit, ASSERTIONS } from "../lib/constants";
import { buildDualPartyNotices } from "../lib/arbitrationHelpers";

const ARBITRATOR_DECISIONS = [
  { id: "APPROVE", label: "采纳建议判责" },
  { id: "MODIFY_AND_APPROVE", label: "调整金额判责" },
  { id: "REQUEST_MORE_EVIDENCE", label: "退回要求补证" },
  { id: "REJECT", label: "驳回买家诉求" },
  { id: "ESCALATE_MANUAL", label: "转资深专员" },
];

const props = defineProps({
  caseData: { type: Object, required: true },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits([
  "verifyAndAdjudicate",
  "adjudicate",
  "review",
  "expireApproval",
  "execute",
  "compensate",
  "highlightEvidence",
]);

const snap = computed(() => props.caseData.snapshot || {});
const chain = computed(() => props.caseData.chain || []);
const drafts = computed(() =>
  chain.value.filter((c) =>
    ["DraftV1", "DraftV2", "HumanRevision"].includes(c.kind),
  ),
);
const latestDraft = computed(() => drafts.value.at(-1) || null);
const firstDraft = computed(
  () => chain.value.find((c) => c.kind === "DraftV1") || null,
);
const criticReport = computed(
  () => chain.value.find((c) => c.kind === "CriticReport") || null,
);
const latestReview = computed(() => (props.caseData.reviews || []).at(-1) || null);
const actions = computed(() => props.caseData.actions || []);
const settleAction = computed(
  () => actions.value.find((a) => a.kind === "SETTLE") || null,
);
const reverseAction = computed(
  () => actions.value.find((a) => a.kind === "REVERSE") || null,
);

const refundLimit = computed(() => calcRefundLimit(snap.value));
const suggestedAmount = computed(() =>
  Number(latestDraft.value?.payload?.recommended_refund_amount ?? 0),
);
const suggestedRec = computed(
  () => latestDraft.value?.payload?.recommendation || "REFUND",
);

const decision = ref("APPROVE");
const amount = ref(String(suggestedAmount.value));
const comment = ref("");
const noticeTab = ref("buyer");
const customBuyerNotice = ref(null);
const customMerchantNotice = ref(null);
const copiedTab = ref("");

watch(
  () => [props.caseData.id, props.caseData.draft_hash, suggestedAmount.value],
  () => {
    decision.value = "APPROVE";
    amount.value = String(suggestedAmount.value);
    comment.value = "";
    customBuyerNotice.value = null;
    customMerchantNotice.value = null;
  },
);

const canReview = computed(
  () =>
    props.caseData.state === "HUMAN_REVIEW" &&
    props.caseData.status === "VERIFIED" &&
    Boolean(props.caseData.draft_hash),
);
const canExecute = computed(
  () =>
    props.caseData.state === "HUMAN_REVIEW" &&
    props.caseData.status === "APPROVED" &&
    Boolean(latestReview.value),
);
const canCompensate = computed(
  () =>
    props.caseData.state === "EXECUTED" &&
    Boolean(settleAction.value) &&
    !reverseAction.value,
);
const canAutoVerify = computed(
  () => props.caseData.state === "EVIDENCE_COLLECTION",
);
const canOnlyAdjudicate = computed(
  () => props.caseData.state === "ADJUDICATION_FROZEN",
);

const effectiveDecision = computed(() =>
  canReview.value ? decision.value : latestReview.value?.decision || decision.value,
);

const effectiveAmount = computed(() => {
  if (canReview.value) {
    if (decision.value === "MODIFY_AND_APPROVE") {
      const parsed = Number(amount.value);
      return Number.isNaN(parsed) ? 0 : Math.max(0, parsed);
    }
    if (decision.value === "APPROVE") return suggestedAmount.value;
    return 0;
  }
  if (settleAction.value) return Number(settleAction.value.amount || 0);
  return suggestedAmount.value;
});

const autoNotices = computed(() =>
  buildDualPartyNotices({
    caseData: props.caseData,
    decision: effectiveDecision.value,
    amount: effectiveAmount.value,
    comment: canReview.value ? comment.value : latestReview.value?.comment || "",
  }),
);

const activeNoticeText = computed({
  get() {
    if (noticeTab.value === "buyer") {
      return customBuyerNotice.value !== null
        ? customBuyerNotice.value
        : autoNotices.value.buyerNotice;
    }
    return customMerchantNotice.value !== null
      ? customMerchantNotice.value
      : autoNotices.value.merchantNotice;
  },
  set(val) {
    if (noticeTab.value === "buyer") customBuyerNotice.value = val;
    else customMerchantNotice.value = val;
  },
});

const evidenceById = computed(() => {
  const map = new Map();
  for (const row of props.caseData.evidence || []) {
    if (row.item?.id) map.set(row.item.id, row);
  }
  return map;
});

const amountNum = computed(() => Number(amount.value));
const amountInvalid = computed(
  () =>
    decision.value === "MODIFY_AND_APPROVE" &&
    (amount.value === "" ||
      Number.isNaN(amountNum.value) ||
      amountNum.value < 0 ||
      amountNum.value > refundLimit.value),
);

const verdictLabel = computed(() => {
  if (suggestedRec.value === "REFUND") {
    return suggestedAmount.value >= refundLimit.value && refundLimit.value > 0
      ? "建议支持买家诉求"
      : "建议支持部分退款";
  }
  return suggestedRec.value === "DENY" ? "建议驳回退款诉求" : "建议先补充举证";
});

const revisedByCritic = computed(
  () =>
    Boolean(
      firstDraft.value &&
        latestDraft.value &&
        firstDraft.value.content_hash !== latestDraft.value.content_hash &&
        criticReport.value,
    ),
);

const submitBtnLabel = computed(() => {
  if (props.busy) return "正在提交判责…";
  if (decision.value === "APPROVE") {
    return `确认判责（支持退款 ${formatMoney(suggestedAmount.value)}）`;
  }
  if (decision.value === "MODIFY_AND_APPROVE") {
    return `确认判责（修订退款 ${formatMoney(effectiveAmount.value)}）`;
  }
  return (
    ARBITRATOR_DECISIONS.find((d) => d.id === decision.value)?.label ||
    "确认判责"
  );
});

function evidenceChipLabel(eid) {
  const row = evidenceById.value.get(eid);
  if (!row) return `凭证 ${eid.slice(0, 6)}`;
  const isBuyer = row.audience_scope === "BUYER_PRIVATE";
  return `${isBuyer ? "买家" : "商家"} · ${ASSERTIONS[row.item?.assertion] || "凭证"}`;
}

function selectDecision(id) {
  decision.value = id;
  if (
    id === "MODIFY_AND_APPROVE" &&
    (!amount.value || Number(amount.value) === 0)
  ) {
    amount.value = String(suggestedAmount.value || refundLimit.value);
  }
}

function handleSubmitRuling() {
  if (!canReview.value || props.busy || amountInvalid.value) return;
  const body = {
    draft_hash: props.caseData.draft_hash,
    fencing_token: props.caseData.fencing_token,
    decision: decision.value,
    comment: comment.value.trim(),
    ...(decision.value === "MODIFY_AND_APPROVE"
      ? { amount: Math.round(amountNum.value * 100) / 100 }
      : {}),
  };
  const key = `arb-review-${props.caseData.id}-${props.caseData.fencing_token}-${decision.value}-${Date.now()}`;
  emit("review", { body, idemKey: key });
}

function handleExecuteClick() {
  if (!canExecute.value || props.busy) return;
  const key = `arb-exec-${props.caseData.id}-${latestReview.value.id}-${props.caseData.draft_hash.slice(0, 12)}`;
  emit("execute", {
    body: {
      review_id: latestReview.value.id,
      draft_hash: props.caseData.draft_hash,
      fencing_token: props.caseData.fencing_token,
    },
    idemKey: key,
  });
}

function handleCompensateClick() {
  if (!canCompensate.value || props.busy) return;
  if (
    !window.confirm(
      `确认对实退 ${formatMoney(settleAction.value.amount)} 发起财务冲正回滚并关闭案件？`,
    )
  ) {
    return;
  }
  const key = `arb-comp-${props.caseData.id}-${settleAction.value.id}-${Date.now()}`;
  emit("compensate", {
    body: {
      action_id: settleAction.value.id,
      fencing_token: props.caseData.fencing_token,
    },
    idemKey: key,
  });
}

async function handleCopyNotice() {
  try {
    await navigator.clipboard.writeText(activeNoticeText.value);
    copiedTab.value = noticeTab.value;
    setTimeout(() => {
      copiedTab.value = "";
    }, 1800);
  } catch {
    // clipboard unavailable
  }
}
</script>

<template>
  <aside class="ruling-desk" aria-label="AI 判责建议与小二裁决台">
    <!-- 1. AI Assistant Recommendation Card -->
    <section class="card ruling-card">
      <div class="ruling-card-head">
        <div style="display: flex; align-items: center; gap: 7px">
          <Sparkles :size="15" style="color: var(--accent)" />
          <h2>AI 审理助手建议</h2>
        </div>
        <span v-if="latestDraft" class="pill emerald">
          <ShieldCheck :size="11" />
          已过合规风控核验
        </span>
        <span v-else class="pill slate">等待核验生成</span>
      </div>

      <div class="ruling-card-body">
        <div v-if="!latestDraft" class="ruling-pending-box">
          <p>
            {{
              canAutoVerify
                ? "双方初步材料已入库。点击下方按钮，系统将一次性比对包裹称重、运单一致性与适用平台规则，生成判责建议。"
                : canOnlyAdjudicate
                  ? "卷宗材料已完成核验并锁定，点击下方按钮立即生成 AI 判责建议。"
                  : "待买卖双方完成仲裁阶段补充陈述后，即可一键生成核验结论与判责建议。"
            }}
          </p>
          <button
            v-if="canAutoVerify"
            type="button"
            class="btn btn-primary"
            style="width: 100%"
            :disabled="busy"
            @click="emit('verifyAndAdjudicate')"
          >
            <Sparkles :size="14" />
            {{ busy ? "正在核验并生成建议…" : "一键核验并生成 AI 判责建议" }}
          </button>
          <button
            v-else-if="canOnlyAdjudicate"
            type="button"
            class="btn btn-primary"
            style="width: 100%"
            :disabled="busy"
            @click="emit('adjudicate')"
          >
            <Sparkles :size="14" />
            {{ busy ? "正在生成判责建议…" : "生成 AI 判责建议" }}
          </button>
        </div>

        <template v-else>
          <div class="verdict-banner">
            <div>
              <div class="verdict-kicker">{{ verdictLabel }}</div>
              <div class="verdict-amount tabular mono">
                {{ formatMoney(suggestedAmount) }}
              </div>
            </div>
            <div style="text-align: right">
              <div style="font-size: 11px; color: var(--muted)">订单可退上限</div>
              <div class="mono" style="font-size: 13px; font-weight: 600">
                {{ formatMoney(refundLimit) }}
              </div>
            </div>
          </div>

          <p class="verdict-rationale">
            {{ latestDraft.payload?.rationale || "请结合左侧三栏证据综合定责。" }}
          </p>

          <div v-if="revisedByCritic" class="critic-plain-note">
            <AlertTriangle :size="14" style="flex-shrink: 0; margin-top: 1px" />
            <span>
              <strong>复核提醒：</strong>
              {{
                criticReport.payload?.analysis ||
                "因存在多处证据冲突，系统已从初判金额回调为保守建议，请结合称重与运单原图做最终定责。"
              }}
            </span>
          </div>

          <div
            v-if="(latestDraft.payload?.evidence_refs || []).length > 0"
            class="citation-block"
          >
            <span class="citation-block-label">点击快速定位左侧举证原件：</span>
            <div class="actions-row" style="gap: 6px">
              <button
                v-for="eid in latestDraft.payload.evidence_refs"
                :key="eid"
                type="button"
                class="desk-cite-chip"
                @click="emit('highlightEvidence', eid)"
              >
                <Eye :size="12" />
                {{ evidenceChipLabel(eid) }}
              </button>
            </div>
          </div>

          <div class="compliance-foot">
            <CheckCircle2 :size="13" />
            <span>
              金额未超订单实付上限 · 仅引用已授权凭证与现行有效规则 · 无跨方隐私泄露
            </span>
          </div>
        </template>
      </div>
    </section>

    <!-- 2. Arbitrator Ruling & Dual-Party Closure Notice Desk -->
    <section class="card ruling-card">
      <div class="ruling-card-head">
        <div style="display: flex; align-items: center; gap: 7px">
          <FileCheck2 :size="15" />
          <h2>小二定责与双边告知</h2>
        </div>
        <span v-if="canExecute" class="pill amber">已定责 · 待执行退款</span>
        <span v-else-if="caseData.state === 'EXECUTED'" class="pill emerald">
          已原路退款
        </span>
        <span v-else-if="caseData.state === 'CLOSED'" class="pill slate">
          已冲正结案
        </span>
        <span v-else-if="caseData.state === 'REJECTED'" class="pill crimson">
          已驳回结案
        </span>
      </div>

      <div class="ruling-card-body">
        <form
          v-if="canReview"
          style="display: flex; flex-direction: column; gap: 12px"
          @submit.prevent="handleSubmitRuling"
        >
          <div class="decision-pill-grid">
            <button
              v-for="opt in ARBITRATOR_DECISIONS"
              :key="opt.id"
              type="button"
              :class="['decision-pill-btn', { selected: decision === opt.id }]"
              @click="selectDecision(opt.id)"
            >
              {{ opt.label }}
            </button>
          </div>

          <div v-if="decision === 'MODIFY_AND_APPROVE'" class="modify-amount-box">
            <div class="field">
              <label for="desk-mod-amount">
                最终裁决退款金额（可退上限 {{ formatMoney(refundLimit) }}）
              </label>
              <input
                id="desk-mod-amount"
                v-model="amount"
                type="number"
                min="0"
                :max="refundLimit"
                step="0.01"
              />
            </div>
            <div class="actions-row" style="gap: 6px">
              <button
                v-if="suggestedAmount > 0 && suggestedAmount !== refundLimit"
                type="button"
                class="quick-prompt-chip"
                @click="amount = String(suggestedAmount)"
              >
                采纳建议 {{ formatMoney(suggestedAmount) }}
              </button>
              <button
                v-if="refundLimit > 0"
                type="button"
                class="quick-prompt-chip"
                @click="amount = String(refundLimit)"
              >
                支持买家诉求 {{ formatMoney(refundLimit) }}
              </button>
              <button
                v-if="refundLimit >= 1"
                type="button"
                class="quick-prompt-chip"
                @click="amount = String(Math.round(refundLimit * 50) / 100)"
              >
                折中 50% ({{ formatMoney(Math.round(refundLimit * 50) / 100) }})
              </button>
            </div>
            <span v-if="amountInvalid" style="font-size: 12px; color: var(--danger)">
              退款金额需介于 ¥0.00 至 {{ formatMoney(refundLimit) }} 之间。
            </span>
          </div>

          <div class="field">
            <label for="desk-ruling-note">判责依据备注（内部归档）</label>
            <input
              id="desk-ruling-note"
              v-model="comment"
              maxlength="500"
              placeholder="例如：揽收称重少 50% 且商家装箱单运单号不符，核定赔付差价"
            />
          </div>

          <div class="notice-preview-box">
            <div class="notice-preview-head">
              <div class="notice-tabs" role="tablist">
                <button
                  type="button"
                  role="tab"
                  :aria-selected="noticeTab === 'buyer'"
                  :class="['notice-tab', { active: noticeTab === 'buyer' }]"
                  @click="noticeTab = 'buyer'"
                >
                  发给买家的结果通知
                </button>
                <button
                  type="button"
                  role="tab"
                  :aria-selected="noticeTab === 'merchant'"
                  :class="['notice-tab', { active: noticeTab === 'merchant' }]"
                  @click="noticeTab = 'merchant'"
                >
                  发给商家的判责说明
                </button>
              </div>
              <div class="actions-row" style="gap: 4px">
                <button
                  v-if="customBuyerNotice !== null || customMerchantNotice !== null"
                  type="button"
                  class="btn-icon"
                  style="width: 26px; height: 26px"
                  title="恢复系统推荐话术"
                  @click="
                    customBuyerNotice = null;
                    customMerchantNotice = null;
                  "
                >
                  <RefreshCw :size="12" />
                </button>
                <button
                  type="button"
                  class="btn btn-sm"
                  style="height: 26px; padding: 0 8px; font-size: 11.5px"
                  @click="handleCopyNotice"
                >
                  <Check v-if="copiedTab === noticeTab" :size="12" />
                  <Copy v-else :size="12" />
                  {{ copiedTab === noticeTab ? "已复制" : "复制" }}
                </button>
              </div>
            </div>

            <textarea
              v-model="activeNoticeText"
              class="notice-textarea"
              rows="4"
              :aria-label="
                noticeTab === 'buyer'
                  ? '发给买家的结果通知正文'
                  : '发给商家的判责说明正文'
              "
            />
            <div class="notice-privacy-hint">
              <LockKeyhole :size="11" />
              <span>
                双边通知独立下发：已自动隔离另一方私聊与内部备注，避免隐私越权。
              </span>
            </div>
          </div>

          <button
            type="submit"
            class="btn btn-primary"
            style="width: 100%; height: 40px"
            :disabled="busy || amountInvalid"
          >
            <Send :size="14" />
            {{ submitBtnLabel }}
          </button>
        </form>

        <div
          v-else-if="canExecute"
          style="display: flex; flex-direction: column; gap: 12px"
        >
          <div class="settled-callout warn">
            <strong>裁决已锁定 · 等待发起原路退款</strong>
            <span>
              本次核定退款金额
              <strong class="mono">{{ formatMoney(suggestedAmount) }}</strong>
              。确认无误后点击下方按钮发起安全打款（防重复结算保护）。
            </span>
          </div>

          <div class="notice-preview-box">
            <div class="notice-preview-head">
              <div class="notice-tabs">
                <button
                  type="button"
                  :class="['notice-tab', { active: noticeTab === 'buyer' }]"
                  @click="noticeTab = 'buyer'"
                >
                  买家结案通知
                </button>
                <button
                  type="button"
                  :class="['notice-tab', { active: noticeTab === 'merchant' }]"
                  @click="noticeTab = 'merchant'"
                >
                  商家判责说明
                </button>
              </div>
              <button
                type="button"
                class="btn btn-sm"
                style="height: 26px; padding: 0 8px; font-size: 11.5px"
                @click="handleCopyNotice"
              >
                <Check v-if="copiedTab === noticeTab" :size="12" />
                <Copy v-else :size="12" />
                {{ copiedTab === noticeTab ? "已复制" : "复制" }}
              </button>
            </div>
            <textarea
              :value="activeNoticeText"
              class="notice-textarea"
              rows="4"
              readonly
            />
          </div>

          <button
            type="button"
            class="btn btn-good"
            style="width: 100%; height: 40px"
            :disabled="busy"
            @click="handleExecuteClick"
          >
            <ReceiptText :size="15" />
            {{
              busy
                ? "正在发起原路退款…"
                : `一键原路退款 ${formatMoney(suggestedAmount)}`
            }}
          </button>

          <button
            type="button"
            class="btn btn-sm"
            style="align-self: flex-start"
            :disabled="busy"
            @click="emit('expireApproval')"
          >
            <RotateCcw :size="13" />
            审批超时回退重审
          </button>
        </div>

        <div
          v-else-if="
            caseData.state === 'EXECUTED' || caseData.state === 'CLOSED'
          "
          style="display: flex; flex-direction: column; gap: 12px"
        >
          <div :class="['settled-callout', reverseAction ? 'slate' : 'good']">
            <strong>
              {{
                reverseAction
                  ? "已完成财务冲正回滚并结案"
                  : `已原路退款 ${formatMoney(settleAction?.amount ?? suggestedAmount)}`
              }}
            </strong>
            <span>
              {{
                reverseAction
                  ? `原结算单 #${settleAction?.id} 已通过逆向冲正单 #${reverseAction.id} 撤回。`
                  : `资金流水单号 #${settleAction?.id ?? "—"}，双边结案通知已就绪。`
              }}
            </span>
          </div>

          <div class="notice-preview-box">
            <div class="notice-preview-head">
              <div class="notice-tabs">
                <button
                  type="button"
                  :class="['notice-tab', { active: noticeTab === 'buyer' }]"
                  @click="noticeTab = 'buyer'"
                >
                  买家结案通知
                </button>
                <button
                  type="button"
                  :class="['notice-tab', { active: noticeTab === 'merchant' }]"
                  @click="noticeTab = 'merchant'"
                >
                  商家判责说明
                </button>
              </div>
              <button
                type="button"
                class="btn btn-sm"
                style="height: 26px; padding: 0 8px; font-size: 11.5px"
                @click="handleCopyNotice"
              >
                <Check v-if="copiedTab === noticeTab" :size="12" />
                <Copy v-else :size="12" />
                {{ copiedTab === noticeTab ? "已复制" : "复制" }}
              </button>
            </div>
            <textarea
              :value="activeNoticeText"
              class="notice-textarea"
              rows="4"
              readonly
            />
          </div>

          <button
            v-if="canCompensate"
            type="button"
            class="btn btn-danger btn-sm"
            style="align-self: flex-start"
            :disabled="busy"
            @click="handleCompensateClick"
          >
            <Undo2 :size="13" />
            发现误判？发起财务冲正回滚
          </button>
        </div>

        <div
          v-else-if="
            ['REJECTED', 'ESCALATED_MANUAL', 'CANCELLED'].includes(
              caseData.state,
            )
          "
          class="settled-callout slate"
        >
          <strong>
            {{
              caseData.state === "REJECTED"
                ? "已驳回买家退款申请"
                : caseData.state === "ESCALATED_MANUAL"
                  ? "已移交资深仲裁专员处理"
                  : "案件已撤销关闭"
            }}
          </strong>
          <span>
            {{ latestReview?.comment || "本案已记录终审留档并结束当前队列处理。" }}
          </span>
        </div>

        <div v-else class="muted-callout">
          当前案件尚处于举证核验阶段，生成 AI 判责建议后即可在此一屏完成定责、编辑双边通知书并执行退款。
        </div>
      </div>
    </section>
  </aside>
</template>
