<script setup>
import { computed } from "vue";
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
} from "lucide-vue-next";
import {
  STATUS_LABELS,
  ROLE_NAMES,
  calcRefundLimit,
  formatMoney,
  formatDateTime,
} from "../lib/constants";
import WeightDeltaBar from "./ui/WeightDeltaBar.vue";
import CopyHash from "./ui/CopyHash.vue";

const props = defineProps({
  caseData: { type: Object, required: true },
  scope: { type: String, default: "ADMIN_AUDIT" },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits([
  "editSnapshot",
  "freeze",
  "freezeTimeout",
  "adjudicate",
  "expireApproval",
  "cancelCase",
]);

const snap = computed(() => props.caseData.snapshot || {});
const refundLimit = computed(() => calcRefundLimit(snap.value));
const ratio = computed(() =>
  snap.value.order_amount > 0
    ? Math.min(
        100,
        Math.round((snap.value.requested_amount / snap.value.order_amount) * 100),
      )
    : 0,
);
const isAdmin = computed(() => props.scope === "ADMIN_AUDIT");
const canEdit = computed(
  () => isAdmin.value && props.caseData.state === "INTAKE_INITIATOR",
);
const canFreeze = computed(
  () => isAdmin.value && props.caseData.state === "EVIDENCE_COLLECTION",
);
const canTimeoutFreeze = computed(
  () => isAdmin.value && props.caseData.state === "INTAKE_COUNTERPARTY",
);
const canAdjudicate = computed(
  () => isAdmin.value && props.caseData.state === "ADJUDICATION_FROZEN",
);
const canExpire = computed(
  () =>
    isAdmin.value &&
    props.caseData.state === "HUMAN_REVIEW" &&
    props.caseData.status === "APPROVED",
);
const canCancel = computed(
  () =>
    isAdmin.value &&
    ["INTAKE_INITIATOR", "INTAKE_COUNTERPARTY", "EVIDENCE_COLLECTION"].includes(
      props.caseData.state,
    ),
);
const hasActions = computed(
  () =>
    canEdit.value ||
    canFreeze.value ||
    canTimeoutFreeze.value ||
    canAdjudicate.value ||
    canExpire.value ||
    canCancel.value,
);
</script>

<template>
  <aside class="inspector-rail" aria-label="案件风控与治理侧栏">
    <div class="inspector-section">
      <div class="inspector-title">
        <span>财务与赔付护栏</span>
        <Wallet :size="13" />
      </div>
      <div class="kv-list">
        <div class="kv-row">
          <span>订单实付</span>
          <strong class="mono">{{ formatMoney(snap.order_amount) }}</strong>
        </div>
        <div class="kv-row">
          <span>申请退款</span>
          <strong
            class="mono"
            :style="{
              color:
                snap.requested_amount > snap.order_amount
                  ? 'var(--danger)'
                  : 'var(--ink)',
            }"
          >
            {{ formatMoney(snap.requested_amount) }}
          </strong>
        </div>
        <div class="kv-row">
          <span>历史已退</span>
          <strong class="mono">{{ formatMoney(snap.refunded_amount || 0) }}</strong>
        </div>
        <div class="kv-row" style="padding-top: 6px; border-top: 1px solid var(--line)">
          <span style="color: var(--ink); font-weight: 600">确定性可退上限</span>
          <strong class="mono" style="color: var(--good); font-size: 14px">
            {{ formatMoney(refundLimit) }}
          </strong>
        </div>
      </div>
      <div>
        <div class="kv-row" style="font-size: 11px; margin-bottom: 4px">
          <span>申退占订单比例</span>
          <span class="mono">{{ ratio }}%</span>
        </div>
        <div class="meter">
          <div
            :style="{
              width: `${ratio}%`,
              background:
                snap.requested_amount > snap.order_amount
                  ? 'var(--danger)'
                  : 'var(--primary)',
            }"
          />
        </div>
      </div>
    </div>

    <div class="inspector-section">
      <div class="inspector-title">
        <span>物流与订单快照</span>
        <Truck :size="13" />
      </div>
      <div class="kv-list">
        <div class="kv-row">
          <span>发起方</span>
          <strong>{{ ROLE_NAMES[caseData.initiator] || caseData.initiator }}</strong>
        </div>
        <div class="kv-row">
          <span>商品品类</span>
          <strong class="mono">{{ snap.category || "general" }}</strong>
        </div>
        <div class="kv-row">
          <span>物流单号</span>
          <strong class="mono">{{ snap.tracking || "未录入" }}</strong>
        </div>
        <div class="kv-row">
          <span>揽收时间</span>
          <strong class="mono">{{ formatDateTime(snap.pickup_at) }}</strong>
        </div>
        <div class="kv-row">
          <span>签收时间</span>
          <strong class="mono">{{ formatDateTime(snap.delivered_at) }}</strong>
        </div>
        <div class="kv-row">
          <span>报损时间</span>
          <strong class="mono">{{ formatDateTime(snap.claimed_at) }}</strong>
        </div>
        <div class="kv-row">
          <span>响应截止</span>
          <strong class="mono">{{ formatDateTime(caseData.deadline) }}</strong>
        </div>
      </div>
      <WeightDeltaBar
        :expected="snap.expected_weight_g"
        :shipped="snap.shipped_weight_g"
      />
    </div>

    <div class="inspector-section">
      <div class="inspector-title">
        <span>状态机与并发控制</span>
        <ShieldAlert :size="13" />
      </div>
      <div class="kv-list">
        <div class="kv-row">
          <span>子状态</span>
          <strong>{{ STATUS_LABELS[caseData.status] || caseData.status }}</strong>
        </div>
        <div class="kv-row">
          <span>单调令牌</span>
          <strong class="mono">fencing v{{ caseData.fencing_token }}</strong>
        </div>
        <div class="kv-row">
          <span>超时冻结标记</span>
          <strong>{{ caseData.respondent_timeout ? "已触发超时" : "正常" }}</strong>
        </div>
      </div>
      <div
        v-if="caseData.draft_hash"
        style="display: flex; flex-direction: column; gap: 4px"
      >
        <span style="font-size: 11px; color: var(--muted)">绑定草案哈希</span>
        <CopyHash :value="caseData.draft_hash" />
      </div>
    </div>

    <div class="inspector-section">
      <div class="inspector-title">
        <span>治理快捷动作</span>
      </div>
      <div v-if="!isAdmin" style="font-size: 12px; color: var(--muted); line-height: 1.5">
        当前处于 <code>{{ scope }}</code> 隔离预览视角，切回「管理员全景」后可执行状态机流转操作。
      </div>
      <div v-else style="display: flex; flex-direction: column; gap: 7px">
        <button
          v-if="canEdit"
          type="button"
          class="btn btn-sm"
          style="justify-content: flex-start"
          :disabled="busy"
          @click="emit('editSnapshot')"
        >
          <Pencil :size="13" />
          编辑订单快照（PATCH）
        </button>
        <button
          v-if="canFreeze"
          type="button"
          class="btn btn-primary btn-sm"
          style="justify-content: flex-start"
          :disabled="busy"
          @click="emit('freeze')"
        >
          <LockKeyhole :size="13" />
          冻结卷宗并三分支核验
        </button>
        <button
          v-if="canTimeoutFreeze"
          type="button"
          class="btn btn-warn btn-sm"
          style="justify-content: flex-start"
          :disabled="busy"
          title="当相对方超过 deadline 仍未响应时，允许强制冻结现有材料"
          @click="emit('freezeTimeout')"
        >
          <Clock :size="13" />
          触发超时强制冻结
        </button>
        <button
          v-if="canAdjudicate"
          type="button"
          class="btn btn-primary btn-sm"
          style="justify-content: flex-start"
          :disabled="busy"
          @click="emit('adjudicate')"
        >
          <Scale :size="13" />
          运行裁决链与 Bandit 路由
        </button>
        <button
          v-if="canExpire"
          type="button"
          class="btn btn-warn btn-sm"
          style="justify-content: flex-start"
          :disabled="busy"
          title="若审批已超过 expires_at 且未结算，可触发回退重审"
          @click="emit('expireApproval')"
        >
          <RotateCcw :size="13" />
          检验审批过期回退
        </button>
        <button
          v-if="canCancel"
          type="button"
          class="btn btn-danger btn-sm"
          style="justify-content: flex-start"
          :disabled="busy"
          @click="emit('cancelCase')"
        >
          <Trash2 :size="13" />
          撤销 / 取消案件
        </button>
        <div v-if="!hasActions" style="font-size: 12px; color: var(--muted)">
          当前处于终审或完结态，请在左侧主工作区进行审批、结算或冲正操作。
        </div>
      </div>
    </div>
  </aside>
</template>
