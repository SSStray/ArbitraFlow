<script setup>
import { computed, reactive } from "vue";
import {
  ShoppingBag,
  Store,
  LockKeyhole,
  Scale,
  Paperclip,
  Send,
} from "lucide-vue-next";
import { STAGES, ROLE_NAMES, formatTime } from "../lib/constants";
import EmptyState from "./ui/EmptyState.vue";

const QUICK_PROMPTS = {
  BUYER: [
    "刚拆封检查，包裹内缺少关键配件且重量明显偏轻，申请退还差价。",
    "已上传开箱照片与运单信息，希望尽快核实物流称重并给出处理方案。",
  ],
  MERCHANT: [
    "仓库复核出库监控和装箱单均为完整套装，请核对快递揽收与派送重量。",
    "已补充出库单据与物流底单，主张商品发运完好，不同意无依据全额退款。",
  ],
};

const props = defineProps({
  caseData: { type: Object, required: true },
  scope: { type: String, default: "ADMIN_AUDIT" },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits(["sendTurn", "jumpEvidence"]);

const drafts = reactive({ BUYER: "", MERCHANT: "" });

const showBuyer = computed(
  () => props.scope === "ADMIN_AUDIT" || props.scope === "BUYER_PRIVATE",
);
const showMerchant = computed(
  () => props.scope === "ADMIN_AUDIT" || props.scope === "MERCHANT_PRIVATE",
);

function roomMessages(role) {
  const s = `${role}_PRIVATE`;
  return (props.caseData.messages || []).filter((m) => m.audience_scope === s);
}

function isLocked(role) {
  return (
    !STAGES.slice(0, 3).includes(props.caseData.state) ||
    (props.caseData.state === STAGES[0] && role !== props.caseData.initiator)
  );
}

function submit(role) {
  const text = (drafts[role] || "").trim();
  if (!text || isLocked(role) || props.busy) return;
  emit("sendTurn", { role, text });
  drafts[role] = "";
}
</script>

<template>
  <EmptyState
    v-if="scope === 'SHARED_FROZEN'"
    :icon="LockKeyhole"
    title="共享卷宗域（SHARED_FROZEN）已物理屏蔽双方私聊"
    description="默认拒绝策略生效：在共享卷宗视角下，服务端返回 0 条买家/商家未公开私聊记录，仅暴露经过脱敏核验的共享事实与冻结快照。"
  />

  <div v-else class="rooms-grid">
    <template
      v-for="cfg in [
        { role: 'BUYER', visible: showBuyer, cls: 'buyer', label: '买家', other: '商家' },
        { role: 'MERCHANT', visible: showMerchant, cls: 'merchant', label: '商家', other: '买家' },
      ]"
      :key="cfg.role"
    >
      <section v-if="cfg.visible" :class="['card', 'room-card', cfg.cls]">
        <header class="room-head">
          <span class="room-icon">
            <ShoppingBag v-if="cfg.role === 'BUYER'" :size="16" />
            <Store v-else :size="16" />
          </span>
          <div style="flex: 1; min-width: 0">
            <h3>{{ cfg.label }}私有接待室</h3>
            <code>{{ cfg.role }}_PRIVATE</code>
          </div>
          <span :class="['pill', cfg.cls]">
            <LockKeyhole :size="11" />
            仅{{ cfg.label }}可见
          </span>
        </header>

        <div class="room-messages">
          <div
            v-if="roomMessages(cfg.role).length === 0"
            style="margin: auto; text-align: center; color: var(--muted); font-size: 13px"
          >
            {{
              isLocked(cfg.role) && caseData.state === STAGES[0]
                ? `等待发起方（${ROLE_NAMES[caseData.initiator]}）先提交首轮陈述`
                : `等待${cfg.label}发送事实陈述`
            }}
          </div>
          <div
            v-for="m in roomMessages(cfg.role)"
            v-else
            :key="m.id"
            :class="['msg-item', m.sender === 'ASSISTANT' ? 'bot' : 'party']"
          >
            <div class="msg-meta">
              <Scale v-if="m.sender === 'ASSISTANT'" :size="11" />
              <span>{{ m.sender === "ASSISTANT" ? "隔离接待 Agent" : cfg.label }}</span>
              <time class="mono">{{ formatTime(m.created_at) }}</time>
            </div>
            <div class="msg-bubble">{{ m.text }}</div>
          </div>
        </div>

        <div
          v-if="!isLocked(cfg.role)"
          style="
            display: flex;
            gap: 6px;
            padding: 6px 12px 0;
            background: var(--surface);
            overflow-x: auto;
          "
        >
          <button
            v-for="(sample, idx) in QUICK_PROMPTS[cfg.role]"
            :key="idx"
            type="button"
            class="pill"
            style="cursor: pointer; font-size: 11px; border-style: dashed"
            :title="sample"
            @click="drafts[cfg.role] = sample"
          >
            快捷话术 {{ idx + 1 }}
          </button>
        </div>

        <form class="room-composer" @submit.prevent="submit(cfg.role)">
          <button
            type="button"
            class="btn-icon"
            :title="`去上传${cfg.label}证据`"
            :disabled="isLocked(cfg.role)"
            @click="emit('jumpEvidence', cfg.role)"
          >
            <Paperclip />
          </button>
          <input
            v-model="drafts[cfg.role]"
            :aria-label="`${cfg.label}私聊输入`"
            maxlength="4000"
            :disabled="isLocked(cfg.role) || busy"
            :placeholder="
              isLocked(cfg.role)
                ? '当前阶段已锁定该方对话'
                : `以${cfg.label}身份发送私密陈述…`
            "
          />
          <button
            type="submit"
            class="btn btn-primary btn-sm"
            :disabled="!drafts[cfg.role].trim() || isLocked(cfg.role) || busy"
          >
            <Send :size="13" />
            发送
          </button>
        </form>
      </section>

      <div v-else class="isolated-placeholder">
        <LockKeyhole :size="26" />
        <strong style="color: var(--ink)">
          {{ cfg.label }}私有域（{{ cfg.role }}_PRIVATE）已隔离
        </strong>
        <span style="font-size: 12.5px; max-width: 300px">
          当前以{{ cfg.other }}可见域调用服务端 API，{{ cfg.label }}私聊与举证材料已被 ContextLens 物理过滤。
        </span>
      </div>
    </template>
  </div>
</template>
