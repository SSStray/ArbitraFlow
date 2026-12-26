<script setup>
import { computed, ref } from "vue";
import {
  ShoppingBag,
  Store,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ZoomIn,
  Columns2,
  MessageSquarePlus,
  Truck,
  Clock,
  BookOpen,
  Sparkles,
  Pencil,
  Trash2,
  ArrowRight,
  FileText,
} from "lucide-vue-next";
import {
  STAGES,
  ASSERTIONS,
  ROLE_NAMES,
  caseNumber,
  formatMoney,
  formatDateTime,
  calcRefundLimit,
} from "../lib/constants";
import {
  CLAIM_TYPE_LABELS,
  NEGOTIATION_ACTOR_LABELS,
  calcNegotiationGap,
  humanizeConflict,
  getEvidencePreviewUrl,
} from "../lib/arbitrationHelpers";
import StatusPill from "./ui/StatusPill.vue";
import WeightDeltaBar from "./ui/WeightDeltaBar.vue";
import EvidenceLightboxModal from "./EvidenceLightboxModal.vue";
import PartyFollowupDrawer from "./PartyFollowupDrawer.vue";
import ArbitratorRulingPanel from "./ArbitratorRulingPanel.vue";

const props = defineProps({
  caseData: { type: Object, required: true },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits([
  "editSnapshot",
  "cancelCase",
  "sendTurn",
  "uploadFile",
  "uploadText",
  "freezeTimeout",
  "verifyAndAdjudicate",
  "adjudicate",
  "review",
  "expireApproval",
  "execute",
  "compensate",
  "jumpToPolicy",
]);

const historyOpen = ref(false);
const lightboxRow = ref(null);
const followupRole = ref(null);
const highlightedId = ref(null);

const snap = computed(() => props.caseData.snapshot || {});
const refundLimit = computed(() => calcRefundLimit(snap.value));
const negotiation = computed(() => calcNegotiationGap(snap.value));

const buyerMessages = computed(() =>
  (props.caseData.messages || []).filter(
    (m) => m.audience_scope === "BUYER_PRIVATE" && m.sender === "BUYER",
  ),
);
const merchantMessages = computed(() =>
  (props.caseData.messages || []).filter(
    (m) => m.audience_scope === "MERCHANT_PRIVATE" && m.sender === "MERCHANT",
  ),
);

const buyerEvidence = computed(() =>
  (props.caseData.evidence || []).filter(
    (e) => e.audience_scope === "BUYER_PRIVATE",
  ),
);
const merchantEvidence = computed(() =>
  (props.caseData.evidence || []).filter(
    (e) => e.audience_scope === "MERCHANT_PRIVATE",
  ),
);

const buyerImageRow = computed(
  () =>
    buyerEvidence.value.find((e) =>
      Boolean(getEvidencePreviewUrl(props.caseData.id, e, "ADMIN_AUDIT")),
    ) || null,
);
const merchantImageRow = computed(
  () =>
    merchantEvidence.value.find((e) =>
      Boolean(getEvidencePreviewUrl(props.caseData.id, e, "ADMIN_AUDIT")),
    ) || null,
);

const conflictItems = computed(() => {
  const matrixRows = props.caseData.dossier?.payload?.matrix?.rows || [];
  const conflictRows = matrixRows.filter((r) => r.kind === "conflicts");
  if (conflictRows.length > 0) {
    return conflictRows.map((row, idx) => ({
      id: `m-${idx}`,
      ...humanizeConflict(row.fact, snap.value),
      evidenceRefs: row.evidence_refs || [],
    }));
  }
  const rawConflicts = props.caseData.dossier?.payload?.matrix?.conflicts || [];
  if (rawConflicts.length > 0) {
    return rawConflicts.map((raw, idx) => ({
      id: `c-${idx}`,
      ...humanizeConflict(raw, snap.value),
      evidenceRefs: [],
    }));
  }
  const live = [];
  if (
    snap.value.expected_weight_g &&
    snap.value.shipped_weight_g != null &&
    Math.abs(snap.value.expected_weight_g - snap.value.shipped_weight_g) >
      Math.max(30, snap.value.expected_weight_g * 0.15)
  ) {
    live.push({
      id: "live-weight",
      ...humanizeConflict("weight", snap.value),
      evidenceRefs: [],
    });
  }
  for (const ev of props.caseData.evidence || []) {
    const obs = ev.item?.observed_tracking;
    if (obs && snap.value.tracking && obs !== snap.value.tracking) {
      live.push({
        id: `live-track-${ev.item.id}`,
        ...humanizeConflict(`tracking · ${obs}`, snap.value),
        evidenceRefs: [ev.item.id],
      });
    }
  }
  const buyerShort = buyerEvidence.value.some((e) =>
    ["shortage", "damage", "nonreceipt"].includes(e.item?.assertion),
  );
  const merchantIntact = merchantEvidence.value.some((e) =>
    ["intact", "delivered"].includes(e.item?.assertion),
  );
  if (buyerShort && merchantIntact) {
    live.push({
      id: "live-testimony",
      ...humanizeConflict("testimony", snap.value),
      evidenceRefs: [
        buyerEvidence.value[0]?.item?.id,
        merchantEvidence.value[0]?.item?.id,
      ].filter(Boolean),
    });
  }
  return live;
});

const policyClauses = computed(() => {
  const map =
    props.caseData.dossier?.payload?.clauses ||
    props.caseData.dossier?.payload?.branches?.policy?.clauses ||
    {};
  return Object.entries(map);
});

const claimGapHours = computed(() => {
  if (!snap.value.delivered_at || !snap.value.claimed_at) return null;
  const d1 = new Date(snap.value.delivered_at).getTime();
  const d2 = new Date(snap.value.claimed_at).getTime();
  if (Number.isNaN(d1) || Number.isNaN(d2)) return null;
  return Math.round(((d2 - d1) / 3600000) * 10) / 10;
});

const canEdit = computed(() => props.caseData.state === "INTAKE_INITIATOR");
const canCancel = computed(() => STAGES.slice(0, 3).includes(props.caseData.state));
const canTimeoutFreeze = computed(
  () => props.caseData.state === "INTAKE_COUNTERPARTY",
);

function previewUrlOf(row) {
  return getEvidencePreviewUrl(props.caseData.id, row, "ADMIN_AUDIT");
}

function isMismatch(row) {
  const obs = row.item?.observed_tracking;
  return Boolean(obs && snap.value.tracking && obs !== snap.value.tracking);
}

function isTampered(row) {
  return (row.item?.metadata_flags || []).includes("exif_edited");
}

function handleHighlightEvidence(eid) {
  if (!eid) return;
  highlightedId.value = eid;
  setTimeout(() => {
    if (highlightedId.value === eid) highlightedId.value = null;
  }, 3200);
}
</script>

<template>
  <div class="desk-shell">
    <!-- Compact Customer-Service Case Header + Negotiation Breakdown Strip -->
    <header class="desk-header">
      <div class="desk-header-top">
        <div class="case-title-group">
          <div class="case-title-line">
            <code
              style="font-size: 12.5px; color: var(--muted); font-weight: 600"
            >
              {{ caseNumber(caseData.id) }}
            </code>
            <h1>{{ snap.title }}</h1>
            <StatusPill :state="caseData.state" />
            <span
              v-if="caseData.deadline && STAGES.slice(0, 4).includes(caseData.state)"
              class="pill slate"
            >
              <Clock :size="11" />
              响应截止 {{ formatDateTime(caseData.deadline) }}
            </span>
          </div>
        </div>

        <div class="actions-row">
          <button
            v-if="buyerImageRow && merchantImageRow"
            type="button"
            class="btn btn-sm"
            @click="lightboxRow = buyerImageRow"
          >
            <Columns2 :size="13" />
            核验双方证据图
          </button>
          <button
            v-if="canEdit"
            type="button"
            class="btn btn-sm"
            :disabled="busy"
            @click="emit('editSnapshot')"
          >
            <Pencil :size="13" />
            编辑订单
          </button>
          <button
            v-if="canCancel"
            type="button"
            class="btn btn-sm"
            style="color: var(--danger)"
            :disabled="busy"
            @click="emit('cancelCase')"
          >
            <Trash2 :size="13" />
            撤单
          </button>
        </div>
      </div>

      <section class="negotiation-strip" aria-label="买卖双方协商破裂摘要">
        <div class="neg-party buyer">
          <div class="neg-party-label">
            <ShoppingBag :size="13" />
            <span>
              买家诉求 · {{ CLAIM_TYPE_LABELS[snap.claim_type] || "仅退差价" }}
            </span>
          </div>
          <div class="neg-party-main">
            <strong class="mono tabular">
              {{ formatMoney(negotiation.buyerAmount) }}
            </strong>
            <span>{{ buyerMessages.at(-1)?.text || snap.issue }}</span>
          </div>
        </div>

        <div class="neg-gap-center">
          <span class="neg-gap-badge">
            协商破裂 · 差额
            <strong class="mono">{{ formatMoney(negotiation.gap) }}</strong>
          </span>
          <span class="neg-gap-sub">
            {{
              negotiation.hasHistory
                ? `双方自主协商 ${negotiation.rounds} 轮无果，升级平台仲裁`
                : "买卖双方内部协商未达成一致，已升级平台介入"
            }}
          </span>
          <button
            v-if="negotiation.hasHistory"
            type="button"
            class="neg-toggle-btn"
            @click="historyOpen = !historyOpen"
          >
            {{
              historyOpen
                ? "收起协商记录"
                : `查看协商破裂记录（${negotiation.history.length} 条）`
            }}
            <ChevronUp v-if="historyOpen" :size="13" />
            <ChevronDown v-else :size="13" />
          </button>
        </div>

        <div class="neg-party merchant">
          <div class="neg-party-label">
            <Store :size="13" />
            <span>
              商家底线 ·
              {{ negotiation.merchantAmount > 0 ? "愿部分让步" : "拒绝退款" }}
            </span>
          </div>
          <div class="neg-party-main">
            <strong class="mono tabular">
              {{ formatMoney(negotiation.merchantAmount) }}
            </strong>
            <span>
              {{
                snap.merchant_stance ||
                merchantMessages.at(-1)?.text ||
                "坚持按出库记录核查，尚未同意买家退款诉求。"
              }}
            </span>
          </div>
        </div>
      </section>

      <div v-if="historyOpen && negotiation.hasHistory" class="neg-timeline">
        <div
          v-for="(entry, idx) in negotiation.history"
          :key="`${entry.at}-${idx}`"
          :class="['neg-step', entry.actor.toLowerCase()]"
        >
          <span class="neg-step-dot" />
          <div class="neg-step-body">
            <div class="neg-step-head">
              <span
                :class="[
                  'pill',
                  entry.actor === 'BUYER'
                    ? 'buyer'
                    : entry.actor === 'MERCHANT'
                      ? 'merchant'
                      : 'amber',
                ]"
              >
                {{ NEGOTIATION_ACTOR_LABELS[entry.actor] || entry.actor }}
              </span>
              <strong>{{ entry.action }}</strong>
              <span
                v-if="entry.amount !== null && entry.amount !== undefined"
                class="mono"
                style="font-size: 12px; font-weight: 600"
              >
                方案 {{ formatMoney(entry.amount) }}
              </span>
              <time
                class="mono"
                style="margin-left: auto; font-size: 11.5px; color: var(--muted)"
              >
                {{ formatDateTime(entry.at) }}
              </time>
            </div>
            <p>{{ entry.summary }}</p>
          </div>
        </div>
      </div>
    </header>

    <!-- Main Split: Left 3-Column Comparison + Sticky Right Ruling & Dual-Party Notice Panel -->
    <div class="desk-body">
      <div class="desk-left-scroll">
        <div class="desk-three-col">
          <!-- Column 1: Buyer Evidence -->
          <section class="desk-col buyer" aria-label="买家举证栏">
            <header class="desk-col-head">
              <div style="display: flex; align-items: center; gap: 7px">
                <ShoppingBag :size="15" style="color: var(--buyer)" />
                <h3>买家举证</h3>
              </div>
              <span class="pill buyer">{{ buyerEvidence.length }} 份凭证</span>
            </header>

            <div class="desk-col-body">
              <div v-if="buyerMessages.length > 0" class="party-quote-card buyer">
                <span class="party-quote-label">买家仲裁补充陈述</span>
                <p>{{ buyerMessages.at(-1).text }}</p>
              </div>

              <div v-if="buyerEvidence.length === 0" class="desk-empty-col">
                <FileText :size="20" />
                <span>买家暂未上传图片或书面证据</span>
              </div>

              <article
                v-for="row in buyerEvidence"
                v-else
                :key="row.item?.id || row.id"
                :class="[
                  'desk-ev-card',
                  {
                    highlighted: highlightedId === row.item?.id,
                    flagged: isMismatch(row) || isTampered(row),
                  },
                ]"
              >
                <button
                  v-if="row.item?.kind === 'image' && previewUrlOf(row)"
                  type="button"
                  class="desk-ev-thumb"
                  title="点击放大查看证据原图"
                  @click="lightboxRow = row"
                >
                  <img
                    :src="previewUrlOf(row)"
                    :alt="row.parsed?.text || '买家证据照片'"
                  />
                  <span class="desk-ev-zoom-badge">
                    <ZoomIn :size="12" />
                    放大核验
                  </span>
                </button>

                <div class="desk-ev-tags">
                  <span class="pill">
                    {{ ASSERTIONS[row.item?.assertion] || row.item?.assertion }}
                  </span>
                  <span
                    v-if="row.item?.observed_tracking"
                    :class="['pill', isMismatch(row) ? 'crimson' : 'emerald']"
                  >
                    <Truck :size="11" />
                    {{ row.item.observed_tracking }}
                    {{ isMismatch(row) ? " 不符" : " 匹配" }}
                  </span>
                  <span v-if="isTampered(row)" class="pill crimson">
                    <AlertTriangle :size="11" />
                    疑似修图
                  </span>
                </div>

                <p class="desk-ev-caption">
                  {{
                    row.parsed?.text ||
                    (row.item?.kind === "image"
                      ? "已上传图片凭证，点击上方缩略图核验细节。"
                      : "书面举证材料")
                  }}
                </p>
              </article>
            </div>

            <footer class="desk-col-foot">
              <button
                type="button"
                class="btn btn-sm"
                style="width: 100%"
                @click="followupRole = 'BUYER'"
              >
                <MessageSquarePlus :size="13" />
                向买家定向补证 / 查看私聊 ({{ buyerMessages.length }})
              </button>
            </footer>
          </section>

          <!-- Column 2: Platform Objective Facts & Active Rules -->
          <section class="desk-col objective" aria-label="平台客观核验栏">
            <header class="desk-col-head">
              <div style="display: flex; align-items: center; gap: 7px">
                <ShieldCheck :size="15" style="color: var(--ink)" />
                <h3>平台客观核验</h3>
              </div>
              <span v-if="conflictItems.length > 0" class="pill crimson">
                发现 {{ conflictItems.length }} 处疑点
              </span>
              <span v-else class="pill emerald">客观核验一致</span>
            </header>

            <div class="desk-col-body">
              <div class="obj-facts-grid">
                <div class="obj-stat">
                  <span>订单实付</span>
                  <strong class="mono">{{ formatMoney(snap.order_amount) }}</strong>
                </div>
                <div class="obj-stat">
                  <span>可退上限</span>
                  <strong class="mono" style="color: var(--good)">
                    {{ formatMoney(refundLimit) }}
                  </strong>
                </div>
                <div class="obj-stat wide">
                  <span>订单实际运单号</span>
                  <strong class="mono">{{ snap.tracking || "—" }}</strong>
                </div>
              </div>

              <WeightDeltaBar
                :expected="snap.expected_weight_g"
                :shipped="snap.shipped_weight_g"
              />

              <div
                v-if="snap.pickup_at || snap.delivered_at || snap.claimed_at"
                class="logistics-mini-bar"
              >
                <div>
                  <span>揽收</span>
                  <strong class="mono">{{ formatDateTime(snap.pickup_at) }}</strong>
                </div>
                <ArrowRight :size="12" style="color: var(--muted)" />
                <div>
                  <span>签收</span>
                  <strong class="mono">
                    {{ formatDateTime(snap.delivered_at) }}
                  </strong>
                </div>
                <ArrowRight :size="12" style="color: var(--muted)" />
                <div>
                  <span>报损</span>
                  <strong class="mono">{{ formatDateTime(snap.claimed_at) }}</strong>
                </div>
              </div>

              <div v-if="claimGapHours !== null" class="claim-speed-note">
                <span v-if="claimGapHours < 0" style="color: var(--danger)">
                  <AlertTriangle :size="12" /> 报损时间早于签收时间，存在时序倒置异常
                </span>
                <span v-else-if="claimGapHours <= 24" style="color: var(--good)">
                  <CheckCircle2 :size="12" /> 签收后 {{ claimGapHours }} 小时内及时报损（符合验货时效）
                </span>
                <span v-else style="color: var(--warn)">
                  <Clock :size="12" /> 签收后 {{ claimGapHours }} 小时报损，建议核实延迟报损原因
                </span>
              </div>

              <div class="obj-section">
                <div class="obj-section-title">系统比对疑点与矛盾</div>
                <div v-if="conflictItems.length === 0" class="obj-ok-box">
                  <CheckCircle2 :size="14" />
                  <span>重量、运单及双方陈述未发现核心矛盾。</span>
                </div>
                <div
                  v-else
                  style="display: flex; flex-direction: column; gap: 7px"
                >
                  <button
                    v-for="item in conflictItems"
                    :key="item.id"
                    type="button"
                    :class="['conflict-callout', item.severity]"
                    :title="
                      item.evidenceRefs?.length
                        ? '点击高亮定位对应证据卡片'
                        : undefined
                    "
                    @click="
                      item.evidenceRefs?.length &&
                        handleHighlightEvidence(item.evidenceRefs[0])
                    "
                  >
                    <div class="conflict-callout-top">
                      <span
                        :class="[
                          'pill',
                          item.severity === 'danger' ? 'crimson' : 'amber',
                        ]"
                      >
                        {{ item.tag }}
                      </span>
                      <strong>{{ item.title }}</strong>
                    </div>
                    <p>{{ item.detail }}</p>
                  </button>
                </div>
              </div>

              <div v-if="policyClauses.length > 0" class="obj-section">
                <div class="obj-section-title">
                  <span>适用平台规则（现行有效）</span>
                  <button
                    type="button"
                    class="inline-link-btn"
                    @click="emit('jumpToPolicy', policyClauses[0][0])"
                  >
                    <BookOpen :size="11" />
                    规则库
                  </button>
                </div>
                <div style="display: flex; flex-direction: column; gap: 6px">
                  <div
                    v-for="[pid, text] in policyClauses"
                    :key="pid"
                    class="policy-snippet-card"
                  >
                    <p>{{ text }}</p>
                  </div>
                </div>
              </div>

              <div
                v-if="caseData.state === 'INTAKE_INITIATOR'"
                class="intake-guide-box"
              >
                <span>
                  当前为新立案件，请先补齐发起方（{{
                    ROLE_NAMES[caseData.initiator]
                  }}）陈述。
                </span>
                <button
                  type="button"
                  class="btn btn-primary btn-sm"
                  @click="followupRole = caseData.initiator"
                >
                  录入{{ ROLE_NAMES[caseData.initiator] }}陈述
                </button>
              </div>

              <div v-if="canTimeoutFreeze" class="intake-guide-box">
                <span>
                  等待相对方回复举证。若相对方逾期未答复，可按超时规则锁定现有材料。
                </span>
                <div class="actions-row">
                  <button
                    type="button"
                    class="btn btn-primary btn-sm"
                    @click="
                      followupRole =
                        caseData.initiator === 'BUYER' ? 'MERCHANT' : 'BUYER'
                    "
                  >
                    补录相对方回复
                  </button>
                  <button
                    type="button"
                    class="btn btn-warn btn-sm"
                    :disabled="busy"
                    @click="emit('freezeTimeout')"
                  >
                    超时强制冻结
                  </button>
                </div>
              </div>

              <button
                v-if="caseData.state === 'EVIDENCE_COLLECTION'"
                type="button"
                class="btn btn-primary"
                style="width: 100%"
                :disabled="busy"
                @click="emit('verifyAndAdjudicate')"
              >
                <Sparkles :size="14" />
                {{ busy ? "正在交叉核验…" : "完成材料核验并生成 AI 判责建议" }}
              </button>
            </div>
          </section>

          <!-- Column 3: Merchant Defense -->
          <section class="desk-col merchant" aria-label="商家抗辩栏">
            <header class="desk-col-head">
              <div style="display: flex; align-items: center; gap: 7px">
                <Store :size="15" style="color: var(--merchant)" />
                <h3>商家抗辩</h3>
              </div>
              <span class="pill merchant">{{ merchantEvidence.length }} 份凭证</span>
            </header>

            <div class="desk-col-body">
              <div
                v-if="merchantMessages.length > 0"
                class="party-quote-card merchant"
              >
                <span class="party-quote-label">商家仲裁申诉说明</span>
                <p>{{ merchantMessages.at(-1).text }}</p>
              </div>

              <div v-if="merchantEvidence.length === 0" class="desk-empty-col">
                <FileText :size="20" />
                <span>商家暂未上传出库或物流凭证</span>
              </div>

              <article
                v-for="row in merchantEvidence"
                v-else
                :key="row.item?.id || row.id"
                :class="[
                  'desk-ev-card',
                  {
                    highlighted: highlightedId === row.item?.id,
                    flagged: isMismatch(row) || isTampered(row),
                  },
                ]"
              >
                <button
                  v-if="row.item?.kind === 'image' && previewUrlOf(row)"
                  type="button"
                  class="desk-ev-thumb"
                  title="点击放大查看证据原图"
                  @click="lightboxRow = row"
                >
                  <img
                    :src="previewUrlOf(row)"
                    :alt="row.parsed?.text || '商家出库凭证'"
                  />
                  <span class="desk-ev-zoom-badge">
                    <ZoomIn :size="12" />
                    放大核验
                  </span>
                </button>

                <div class="desk-ev-tags">
                  <span class="pill">
                    {{ ASSERTIONS[row.item?.assertion] || row.item?.assertion }}
                  </span>
                  <span
                    v-if="row.item?.observed_tracking"
                    :class="['pill', isMismatch(row) ? 'crimson' : 'emerald']"
                  >
                    <Truck :size="11" />
                    {{ row.item.observed_tracking }}
                    {{ isMismatch(row) ? " 不符" : " 匹配" }}
                  </span>
                  <span v-if="isTampered(row)" class="pill crimson">
                    <AlertTriangle :size="11" />
                    疑似修图
                  </span>
                </div>

                <p class="desk-ev-caption">
                  {{
                    row.parsed?.text ||
                    (row.item?.kind === "image"
                      ? "已上传图片凭证，点击上方缩略图核验细节。"
                      : "书面举证材料")
                  }}
                </p>
              </article>
            </div>

            <footer class="desk-col-foot">
              <button
                type="button"
                class="btn btn-sm"
                style="width: 100%"
                @click="followupRole = 'MERCHANT'"
              >
                <MessageSquarePlus :size="13" />
                向商家定向补证 / 查看私聊 ({{ merchantMessages.length }})
              </button>
            </footer>
          </section>
        </div>
      </div>

      <ArbitratorRulingPanel
        :case-data="caseData"
        :busy="busy"
        @verify-and-adjudicate="emit('verifyAndAdjudicate')"
        @adjudicate="emit('adjudicate')"
        @review="emit('review', $event)"
        @expire-approval="emit('expireApproval')"
        @execute="emit('execute', $event)"
        @compensate="emit('compensate', $event)"
        @highlight-evidence="handleHighlightEvidence"
      />
    </div>

    <EvidenceLightboxModal
      :open="Boolean(lightboxRow)"
      :case-id="caseData.id"
      scope="ADMIN_AUDIT"
      :order-tracking="snap.tracking || ''"
      :active-row="lightboxRow"
      :buyer-image-row="buyerImageRow"
      :merchant-image-row="merchantImageRow"
      @close="lightboxRow = null"
    />

    <PartyFollowupDrawer
      :open="Boolean(followupRole)"
      :role="followupRole || 'BUYER'"
      :case-data="caseData"
      :busy="busy"
      @close="followupRole = null"
      @send-turn="emit('sendTurn', $event)"
      @upload-file="emit('uploadFile', $event)"
      @upload-text="emit('uploadText', $event)"
    />
  </div>
</template>
