<script setup>
import { computed, ref } from "vue";
import {
  Plus,
  Search,
  RefreshCw,
  ArrowRight,
  Clock,
  Scale,
  Wallet,
  ShieldAlert,
  Inbox,
  FlaskConical,
} from "lucide-vue-next";
import {
  STAGES,
  STATE_META,
  STATUS_LABELS,
  ROLE_NAMES,
  caseNumber,
  formatMoney,
  formatDateTime,
} from "../lib/constants";
import {
  calcNegotiationGap,
  CLAIM_TYPE_LABELS,
} from "../lib/arbitrationHelpers";
import MetricTile from "../components/ui/MetricTile.vue";
import StatusPill from "../components/ui/StatusPill.vue";
import EmptyState from "../components/ui/EmptyState.vue";

const FILTER_TABS = [
  { id: "all", label: "全部案件" },
  { id: "review", label: "待小二裁决" },
  { id: "intake", label: "补证与核验" },
  { id: "adjudicate", label: "已锁定待判" },
  { id: "done", label: "已退款结案" },
  { id: "exception", label: "驳回 / 升级" },
];

const props = defineProps({
  cases: { type: Array, default: () => [] },
  bandit: { type: Object, default: null },
  auditMode: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits(["refresh", "openCreate", "seedDemo", "selectCase"]);

const group = ref("all");
const query = ref("");

const stats = computed(() => {
  const pendingReview = props.cases.filter(
    (c) => c.state === "HUMAN_REVIEW",
  ).length;
  const inPipeline = props.cases.filter((c) =>
    [
      "INTAKE_INITIATOR",
      "INTAKE_COUNTERPARTY",
      "EVIDENCE_COLLECTION",
      "ADJUDICATION_FROZEN",
    ].includes(c.state),
  ).length;
  const disputedVolume = props.cases.reduce(
    (sum, c) => sum + Number(c.snapshot?.requested_amount || 0),
    0,
  );
  const totalOrderVolume = props.cases.reduce(
    (sum, c) => sum + Number(c.snapshot?.order_amount || 0),
    0,
  );
  const anomalyCount = props.cases.filter((c) => {
    const s = c.snapshot || {};
    return (
      (s.expected_weight_g &&
        s.shipped_weight_g != null &&
        Math.abs(s.expected_weight_g - s.shipped_weight_g) >
          Math.max(30, s.expected_weight_g * 0.15)) ||
      c.respondent_timeout
    );
  }).length;
  const criticRate =
    props.bandit && props.bandit.observations > 0
      ? Math.round((props.bandit.critic_count / props.bandit.observations) * 100)
      : 0;
  const approvalRate =
    props.bandit && props.bandit.observations > 0
      ? Math.round((props.bandit.approval_rate || 0) * 100)
      : null;
  return {
    pendingReview,
    inPipeline,
    disputedVolume,
    totalOrderVolume,
    anomalyCount,
    criticRate,
    approvalRate,
  };
});

const countsByGroup = computed(() => {
  const map = {
    all: props.cases.length,
    review: 0,
    intake: 0,
    adjudicate: 0,
    done: 0,
    exception: 0,
  };
  for (const item of props.cases) {
    const g = STATE_META[item.state]?.group || "exception";
    map[g] = (map[g] || 0) + 1;
  }
  return map;
});

const filtered = computed(() => {
  const q = query.value.trim().toLowerCase();
  return props.cases.filter((item) => {
    if (
      group.value !== "all" &&
      (STATE_META[item.state]?.group || "exception") !== group.value
    ) {
      return false;
    }
    if (!q) return true;
    const hay = [
      caseNumber(item.id),
      item.id,
      item.snapshot?.title,
      item.snapshot?.issue,
      item.snapshot?.tracking,
      item.snapshot?.category,
    ]
      .filter(Boolean)
      .join(" ")
      .toLowerCase();
    return hay.includes(q);
  });
});

function hasWeightAnomaly(snap) {
  return Boolean(
    snap?.expected_weight_g &&
      snap?.shipped_weight_g != null &&
      Math.abs(snap.expected_weight_g - snap.shipped_weight_g) >
        Math.max(30, snap.expected_weight_g * 0.15),
  );
}

function stepClass(state, idx) {
  const step = STAGES.indexOf(state);
  if (step >= 0 && (idx < step || step === 5)) return "done";
  if (idx === step) return "current";
  return "";
}
</script>

<template>
  <div class="page-scroll">
    <div class="page-container">
      <div class="page-header">
        <div>
          <div class="page-eyebrow">
            {{ auditMode ? "Dispute Governance Queue" : "Platform Arbitration Desk" }}
          </div>
          <h1>
            {{
              auditMode
                ? "履约争议案件队列（审计模式）"
                : "买卖协商破裂 · 待仲裁案件队列"
            }}
          </h1>
          <p>
            {{
              auditMode
                ? "统一调度多方隔离举证、三分支并行核验、条件 Critic 复核与人工终审执行。"
                : "仅展示买卖双方自主协商无果、申请平台小二介入的售后争议单；点击任意工单进入一屏对照裁决台。"
            }}
          </p>
        </div>
        <div class="actions-row">
          <button
            type="button"
            class="btn"
            :disabled="busy"
            @click="emit('refresh')"
          >
            <RefreshCw />
            刷新
          </button>
          <button
            type="button"
            class="btn"
            :disabled="busy"
            @click="emit('seedDemo')"
          >
            <FlaskConical />
            {{ auditMode ? "生成冲突演示案" : "载入典型缺件案例" }}
          </button>
          <button
            type="button"
            class="btn btn-primary"
            :disabled="busy"
            @click="emit('openCreate')"
          >
            <Plus />
            新建仲裁工单
          </button>
        </div>
      </div>

      <section class="kpi-grid" aria-label="案件运营指标">
        <MetricTile
          :icon="ShieldAlert"
          label="待小二裁决"
          :value="stats.pendingReview"
          :sub="
            stats.pendingReview > 0
              ? 'AI 已完成核验，等待小二确认定责'
              : '当前无积压待裁决工单'
          "
        />
        <MetricTile
          :icon="Clock"
          label="补证与核验中"
          :value="stats.inPipeline"
          :sub="`累计受理争议 ${cases.length} 件`"
        />
        <MetricTile
          :icon="Wallet"
          label="涉案争议金额"
          :value="formatMoney(stats.disputedVolume)"
          :sub="`关联订单实付 ${formatMoney(stats.totalOrderVolume)}`"
        />
        <MetricTile
          v-if="auditMode"
          :icon="Scale"
          label="Bandit 路由批准率"
          :value="stats.approvalRate != null ? `${stats.approvalRate}%` : '冷启动'"
          :sub="
            bandit
              ? `已观测 ${bandit.observations} 次 · Critic 触发 ${stats.criticRate}%`
              : '等待首次终审回流'
          "
        />
        <MetricTile
          v-else
          :icon="Scale"
          label="重点风险预警单"
          :value="stats.anomalyCount"
          sub="含包裹称重偏差超 15% 或对方逾期未回复"
        />
      </section>

      <section class="card">
        <div class="toolbar">
          <div class="seg-tabs" role="tablist" aria-label="按阶段筛选">
            <button
              v-for="t in FILTER_TABS"
              :key="t.id"
              type="button"
              role="tab"
              :aria-selected="group === t.id"
              :class="['seg-tab', { active: group === t.id }]"
              @click="group = t.id"
            >
              {{ t.label }}
              <span class="seg-count">{{ countsByGroup[t.id] || 0 }}</span>
            </button>
          </div>

          <div class="search-box">
            <Search />
            <input
              v-model="query"
              type="search"
              placeholder="搜索工单号、商品、运单号…"
              aria-label="搜索案件"
            />
          </div>
        </div>

        <div v-if="filtered.length === 0" style="padding: 24px">
          <EmptyState
            :icon="Inbox"
            :title="cases.length === 0 ? '暂无待处理争议案件' : '没有匹配的案件'"
            :description="
              cases.length === 0
                ? '你可以点击「新建仲裁工单」录入真实订单，或一键载入含开箱称重与运单冲突的典型案例。'
                : '尝试切换状态筛选标签或清空搜索关键词。'
            "
          >
            <template v-if="cases.length === 0" #action>
              <div class="actions-row" style="margin-top: 6px">
                <button
                  type="button"
                  class="btn btn-primary"
                  @click="emit('openCreate')"
                >
                  <Plus />
                  新建仲裁工单
                </button>
                <button type="button" class="btn" @click="emit('seedDemo')">
                  <FlaskConical />
                  载入典型缺件案例
                </button>
              </div>
            </template>
          </EmptyState>
        </div>

        <div v-else class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>工单号</th>
                <th>商品与协商破裂摘要</th>
                <th>买家诉求 / 实付</th>
                <th>{{ auditMode ? "6 阶段进度" : "审理进度" }}</th>
                <th>{{ auditMode ? "治理状态" : "买卖方案差额" }}</th>
                <th>升级时间</th>
                <th style="text-align: right">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="item in filtered"
                :key="item.id"
                class="clickable"
                @click="emit('selectCase', item.id)"
              >
                <td>
                  <div style="display: flex; flex-direction: column; gap: 4px">
                    <code style="font-weight: 600; font-size: 12.5px">
                      {{ caseNumber(item.id) }}
                    </code>
                    <span
                      :class="[
                        'pill',
                        item.initiator === 'BUYER' ? 'buyer' : 'merchant',
                      ]"
                      style="width: fit-content; font-size: 10.5px"
                    >
                      {{
                        CLAIM_TYPE_LABELS[item.snapshot?.claim_type] ||
                        `${ROLE_NAMES[item.initiator] || item.initiator}申诉`
                      }}
                    </span>
                  </div>
                </td>
                <td style="max-width: 340px">
                  <div style="font-weight: 600; color: var(--ink)">
                    {{ item.snapshot?.title }}
                  </div>
                  <div
                    style="
                      font-size: 12px;
                      color: var(--muted);
                      margin-top: 2px;
                      overflow: hidden;
                      text-overflow: ellipsis;
                      white-space: nowrap;
                    "
                  >
                    {{ item.snapshot?.issue }}
                  </div>
                  <div class="actions-row" style="margin-top: 5px; gap: 5px">
                    <span
                      v-if="item.snapshot?.tracking"
                      class="pill"
                      style="font-size: 10.5px"
                    >
                      运单 {{ item.snapshot.tracking }}
                    </span>
                    <span
                      v-if="hasWeightAnomaly(item.snapshot)"
                      class="pill crimson"
                      style="font-size: 10.5px"
                    >
                      称重异常 {{ item.snapshot.shipped_weight_g }}g /
                      {{ item.snapshot.expected_weight_g }}g
                    </span>
                    <span
                      v-if="item.respondent_timeout"
                      class="pill amber"
                      style="font-size: 10.5px"
                    >
                      对方超时
                    </span>
                  </div>
                </td>
                <td class="tabular mono">
                  <div style="font-weight: 650; font-size: 13.5px">
                    {{ formatMoney(item.snapshot?.requested_amount) }}
                  </div>
                  <div style="font-size: 11.5px; color: var(--muted)">
                    实付 {{ formatMoney(item.snapshot?.order_amount) }}
                  </div>
                </td>
                <td>
                  <StatusPill :state="item.state" />
                  <div class="mini-progress" aria-hidden="true">
                    <span
                      v-for="(st, idx) in STAGES"
                      :key="st"
                      :class="stepClass(item.state, idx)"
                    />
                  </div>
                </td>
                <td>
                  <template v-if="auditMode">
                    <div style="font-size: 12.5px; font-weight: 500">
                      {{ STATUS_LABELS[item.status] || item.status }}
                    </div>
                    <div class="mono" style="font-size: 11px; color: var(--muted)">
                      token v{{ item.fencing_token }}
                    </div>
                  </template>
                  <template v-else>
                    <div
                      class="mono"
                      style="font-size: 12.5px; font-weight: 600; color: var(--ink)"
                    >
                      差额 {{ formatMoney(calcNegotiationGap(item.snapshot).gap) }}
                    </div>
                    <div style="font-size: 11.5px; color: var(--muted)">
                      商家愿退
                      {{ formatMoney(calcNegotiationGap(item.snapshot).merchantAmount) }}
                      {{
                        calcNegotiationGap(item.snapshot).hasHistory
                          ? ` · ${calcNegotiationGap(item.snapshot).rounds} 轮无果`
                          : ""
                      }}
                    </div>
                  </template>
                </td>
                <td class="mono" style="font-size: 12px; color: var(--muted)">
                  {{ formatDateTime(item.created_at) }}
                </td>
                <td style="text-align: right">
                  <button
                    type="button"
                    class="btn btn-sm"
                    @click.stop="emit('selectCase', item.id)"
                  >
                    {{ auditMode ? "审理" : "进入裁决" }}
                    <ArrowRight :size="13" />
                  </button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </div>
</template>
