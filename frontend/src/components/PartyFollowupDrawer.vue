<script setup>
import { computed, nextTick, ref, watch } from "vue";
import {
  X,
  ShoppingBag,
  Store,
  LockKeyhole,
  Send,
  CloudUpload,
  FileText,
  Scale,
} from "lucide-vue-next";
import { STAGES, ROLE_NAMES, ASSERTIONS, formatTime } from "../lib/constants";

const props = defineProps({
  open: { type: Boolean, default: false },
  role: { type: String, default: "BUYER" },
  caseData: { type: Object, default: null },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits(["close", "sendTurn", "uploadFile", "uploadText"]);

const text = ref("");
const assertion = ref("shortage");
const evText = ref("");
const fileCaption = ref("");
const fileInput = ref(null);
const scrollBox = ref(null);

const isBuyer = computed(() => props.role === "BUYER");
const label = computed(() => ROLE_NAMES[props.role] || props.role);
const partyScope = computed(() => `${props.role}_PRIVATE`);
const messages = computed(() =>
  (props.caseData?.messages || []).filter(
    (m) => m.audience_scope === partyScope.value,
  ),
);
const intakeOpen = computed(() =>
  STAGES.slice(0, 3).includes(props.caseData?.state),
);
const locked = computed(
  () =>
    !intakeOpen.value ||
    (props.caseData?.state === STAGES[0] &&
      props.role !== props.caseData?.initiator),
);

const prompts = computed(() => {
  const tr = props.caseData?.snapshot?.tracking || "本单对应运单";
  if (props.role === "MERCHANT") {
    return [
      `请核实装箱单与订单运单（${tr}）不一致的问题，补充本单打包监控截图或快递揽收称重底单。`,
      "请确认是否愿意调整协商退款方案，如逾期未提供有效反证将按平台客观核验结果判责。",
    ];
  }
  return [
    `请补充带快递面单号（${tr}）的完整外箱照片及开箱配件特写，便于平台核验少件情况。`,
    "请问您是否接受商家补发缺失配件或部分退款差价？请回复您的最低可接受方案。",
  ];
});

watch(
  () => [props.role, props.open],
  () => {
    assertion.value = props.role === "BUYER" ? "shortage" : "intact";
    text.value = "";
    evText.value = "";
    fileCaption.value = "";
  },
);

watch(
  () => [props.open, messages.value.length],
  async ([isOpen]) => {
    if (isOpen) {
      await nextTick();
      if (scrollBox.value) {
        scrollBox.value.scrollTop = scrollBox.value.scrollHeight;
      }
    }
  },
);

function handleSendMessage() {
  if (!text.value.trim() || locked.value || props.busy) return;
  emit("sendTurn", { role: props.role, text: text.value.trim() });
  text.value = "";
}

function handleFileChange(e) {
  const file = e.target.files?.[0];
  e.target.value = "";
  if (!file || !intakeOpen.value || props.busy) return;
  emit("uploadFile", {
    role: props.role,
    assertion: assertion.value,
    file,
    caption: fileCaption.value,
  });
  fileCaption.value = "";
}

function handleTextEvidence() {
  if (!evText.value.trim() || !intakeOpen.value || props.busy) return;
  emit("uploadText", {
    role: props.role,
    assertion: assertion.value,
    text: evText.value.trim(),
  });
  evText.value = "";
}
</script>

<template>
  <div
    v-if="open && caseData"
    class="drawer-backdrop"
    role="dialog"
    aria-modal="true"
    :aria-label="`${label}定向补证与私密沟通`"
    @click.self="emit('close')"
  >
    <aside class="side-drawer">
      <header class="side-drawer-head">
        <div style="display: flex; align-items: center; gap: 10px">
          <span
            class="room-icon"
            :style="{
              background: isBuyer
                ? 'var(--buyer-soft)'
                : 'var(--merchant-soft)',
              color: isBuyer ? 'var(--buyer)' : 'var(--merchant)',
            }"
          >
            <ShoppingBag v-if="isBuyer" :size="16" />
            <Store v-else :size="16" />
          </span>
          <div>
            <h2 style="margin: 0; font-size: 15.5px; font-weight: 650">
              向{{ label }}定向补证与沟通
            </h2>
            <div
              style="
                font-size: 12px;
                color: var(--muted);
                display: flex;
                align-items: center;
                gap: 4px;
                margin-top: 2px;
              "
            >
              <LockKeyhole :size="11" />
              私密隔离通道：对话与补传材料仅平台与{{ label }}可见，不会向另一方泄露
            </div>
          </div>
        </div>
        <button
          type="button"
          class="btn-icon"
          aria-label="关闭补证抽屉"
          @click="emit('close')"
        >
          <X />
        </button>
      </header>

      <div class="side-drawer-body">
        <section class="drawer-section">
          <div class="drawer-section-title">
            <span>{{ label }}专属沟通记录</span>
            <span class="pill">{{ messages.length }} 条</span>
          </div>

          <div ref="scrollBox" class="drawer-messages">
            <div
              v-if="messages.length === 0"
              style="
                margin: auto;
                text-align: center;
                font-size: 12.5px;
                color: var(--muted);
                padding: 24px 0;
              "
            >
              {{
                locked && caseData.state === STAGES[0]
                  ? `请先由发起方（${ROLE_NAMES[caseData.initiator]}）完成首轮陈述`
                  : `暂无${label}仲裁阶段补充沟通记录`
              }}
            </div>
            <div
              v-for="m in messages"
              v-else
              :key="m.id"
              :class="['msg-item', m.sender === 'ASSISTANT' ? 'bot' : 'party']"
            >
              <div class="msg-meta">
                <Scale v-if="m.sender === 'ASSISTANT'" :size="11" />
                <span>{{ m.sender === "ASSISTANT" ? "平台仲裁助手" : label }}</span>
                <time class="mono">{{ formatTime(m.created_at) }}</time>
              </div>
              <div class="msg-bubble">{{ m.text }}</div>
            </div>
          </div>

          <div v-if="!locked" class="quick-chip-row">
            <button
              v-for="(sample, idx) in prompts"
              :key="idx"
              type="button"
              class="quick-prompt-chip"
              :title="sample"
              @click="text = sample"
            >
              常用追问 {{ idx + 1 }}：{{ sample.slice(0, 22) }}…
            </button>
          </div>

          <form class="drawer-composer" @submit.prevent="handleSendMessage">
            <input
              v-model="text"
              :disabled="locked || busy"
              :placeholder="
                locked
                  ? '卷宗已进入冻结或终审阶段，需先「退回要求补证」方可继续沟通'
                  : `发送给${label}的补证通知或模拟${label}回复…`
              "
            />
            <button
              type="submit"
              class="btn btn-primary btn-sm"
              :disabled="!text.trim() || locked || busy"
            >
              <Send :size="13" />
              发送
            </button>
          </form>
        </section>

        <section class="drawer-section">
          <div class="drawer-section-title">
            <span>补传{{ label }}举证材料</span>
            <span :class="['pill', intakeOpen ? 'emerald' : 'slate']">
              {{ intakeOpen ? "允许补传" : "卷宗已锁定" }}
            </span>
          </div>

          <div v-if="!intakeOpen" class="muted-callout">
            当前案件已锁定卷宗并生成判责建议。如需向{{ label }}发起新一轮补证，请先在右侧裁决区选择「退回要求补证」退回补证阶段。
          </div>

          <div
            v-else
            style="display: flex; flex-direction: column; gap: 10px"
          >
            <div class="field">
              <label for="drawer-assertion">证据主张类型</label>
              <select id="drawer-assertion" v-model="assertion">
                <option v-for="(v, k) in ASSERTIONS" :key="k" :value="k">
                  {{ v }}
                </option>
              </select>
            </div>

            <div class="field">
              <label for="drawer-file-caption">
                图片/PDF 凭证备注（选填，可含运单号或称重数值）
              </label>
              <input
                id="drawer-file-caption"
                v-model="fileCaption"
                placeholder="例如：补传外箱面单特写，运单 SF52006177，称重 310g"
              />
            </div>

            <div
              class="dropzone"
              role="button"
              tabindex="0"
              @click="fileInput?.click()"
              @keydown.enter.space.prevent="fileInput?.click()"
            >
              <CloudUpload :size="18" />
              <strong style="font-size: 13px">
                上传{{ label }}照片 / PDF 凭证（PNG / JPG / WEBP / PDF）
              </strong>
              <span style="font-size: 11.5px; color: var(--muted)">
                系统将自动核验原图格式、EXIF 篡改痕迹并提取运单号
              </span>
              <input
                ref="fileInput"
                type="file"
                accept="image/png,image/jpeg,image/webp,application/pdf"
                style="display: none"
                @change="handleFileChange"
              />
            </div>

            <form
              style="display: flex; flex-direction: column; gap: 8px"
              @submit.prevent="handleTextEvidence"
            >
              <div class="field">
                <label for="drawer-text-ev">或直接录入文字凭证说明</label>
                <textarea
                  id="drawer-text-ev"
                  v-model="evText"
                  rows="2"
                  :placeholder="`录入${label}补充书面说明（如顺丰客服核实记录、仓库复核说明等）…`"
                />
              </div>
              <button
                type="submit"
                class="btn btn-sm"
                :disabled="!evText.trim() || busy"
                style="align-self: flex-start"
              >
                <FileText :size="13" />
                登记文字凭证
              </button>
            </form>
          </div>
        </section>
      </div>
    </aside>
  </div>
</template>
