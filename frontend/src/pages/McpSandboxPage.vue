<script setup>
import { computed, onMounted, ref, watch } from "vue";
import {
  Wrench,
  Play,
  ShieldCheck,
  LockKeyhole,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
} from "lucide-vue-next";
import { listMcpTools, callMcpTool } from "../api/client";
import { caseNumber, formatTime } from "../lib/constants";
import EmptyState from "../components/ui/EmptyState.vue";

const TOOL_DESCRIPTIONS = {
  order_lookup: "只读查询订单核心字段（商品、品类、实付金额、申请退款金额）。",
  logistics_timeline: "只读查询物流轨迹元数据（运单号、预期/实测重量、揽收与签收时间）。",
  evidence_metadata: "受 ContextLens 严格隔离：仅返回当前角色私有可见域下的证据元数据。",
  policy_search: "基于当前有效时间窗执行 BM25 + 向量 RRF 政策条款检索。",
};

const props = defineProps({
  cases: { type: Array, default: () => [] },
  activeCaseId: { type: String, default: "" },
});

const emit = defineEmits(["notify"]);

const tools = ref([]);
const selectedTool = ref("");
const caseId = ref(props.activeCaseId || props.cases[0]?.id || "");
const actorRole = ref("BUYER");
const policyQuery = ref("电子产品缺配件 称重偏差");
const running = ref(false);
const history = ref([]);

async function loadTools() {
  try {
    const res = await listMcpTools();
    const items = res?.tools || [];
    tools.value = items;
    if (!selectedTool.value && items.length > 0) {
      selectedTool.value = items[0].name;
    }
  } catch (err) {
    emit("notify", { text: err.message, error: true });
  }
}

onMounted(loadTools);

watch(
  () => [props.cases, props.activeCaseId],
  () => {
    if (!caseId.value && props.cases.length > 0) {
      caseId.value = props.activeCaseId || props.cases[0].id;
    }
  },
);

const activeToolMeta = computed(
  () => tools.value.find((t) => t.name === selectedTool.value) || tools.value[0],
);
const needsQuery = computed(() => activeToolMeta.value?.name === "policy_search");

async function handleRun() {
  if (!caseId.value || !activeToolMeta.value) return;
  running.value = true;
  const t0 = performance.now();
  const args = needsQuery.value ? { query: policyQuery.value.trim() } : {};
  try {
    const res = await callMcpTool(
      caseId.value,
      actorRole.value,
      activeToolMeta.value.name,
      args,
    );
    const elapsed = Math.round(performance.now() - t0);
    history.value = [
      {
        id: crypto.randomUUID(),
        ts: new Date().toISOString(),
        caseId: caseId.value,
        actorRole: actorRole.value,
        tool: activeToolMeta.value.name,
        args,
        elapsed,
        ok: !res?.isError,
        result: res?.structuredContent?.result ?? res,
      },
      ...history.value.slice(0, 14),
    ];
  } catch (err) {
    const elapsed = Math.round(performance.now() - t0);
    history.value = [
      {
        id: crypto.randomUUID(),
        ts: new Date().toISOString(),
        caseId: caseId.value,
        actorRole: actorRole.value,
        tool: activeToolMeta.value.name,
        args,
        elapsed,
        ok: false,
        error: err.message,
      },
      ...history.value.slice(0, 14),
    ];
  } finally {
    running.value = false;
  }
}
</script>

<template>
  <div class="page-scroll">
    <div class="page-container">
      <div class="page-header">
        <div>
          <div class="page-eyebrow">Official FastMCP · Read-Only Tool Surface</div>
          <h1>MCP 只读工具沙盒与隔离验证</h1>
          <p>
            在线调试官方 FastMCP 注册的只读工具；切换 <code>BUYER</code> 与
            <code>MERCHANT</code> 角色调用 <code>evidence_metadata</code>，直观验证可见域隔离边界。
          </p>
        </div>
        <button type="button" class="btn" @click="loadTools">
          <RefreshCw />
          重新拉取工具目录
        </button>
      </div>

      <div class="split-two">
        <section class="card card-pad">
          <div class="card-head">
            <h3 class="card-title">
              <Wrench />
              已注册只读工具
              <span class="pill">{{ tools.length }}</span>
            </h3>
          </div>
          <div style="display: flex; flex-direction: column; gap: 8px">
            <button
              v-for="tool in tools"
              :key="tool.name"
              type="button"
              :class="[
                'decision-option',
                { selected: activeToolMeta?.name === tool.name },
              ]"
              @click="selectedTool = tool.name"
            >
              <div
                class="actions-row"
                style="justify-content: space-between; width: 100%"
              >
                <code style="font-weight: 650; font-size: 13px">{{ tool.name }}</code>
                <span
                  :class="[
                    'pill',
                    activeToolMeta?.name === tool.name ? 'dark' : 'emerald',
                  ]"
                  :style="{
                    fontSize: '10.5px',
                    borderColor:
                      activeToolMeta?.name === tool.name
                        ? 'rgba(255,255,255,0.25)'
                        : undefined,
                  }"
                >
                  <ShieldCheck :size="11" />
                  readOnly
                </span>
              </div>
              <small>{{ TOOL_DESCRIPTIONS[tool.name] || tool.description }}</small>
            </button>
          </div>
        </section>

        <div style="display: flex; flex-direction: column; gap: 16px">
          <section class="card card-pad">
            <div class="card-head">
              <h3 class="card-title">
                <Play />
                工具调用执行器（<code>{{ activeToolMeta?.name || "—" }}</code>）
              </h3>
              <span class="pill info">
                <LockKeyhole :size="11" />
                强制绑定 Profile + Scope
              </span>
            </div>

            <EmptyState
              v-if="cases.length === 0"
              :icon="Wrench"
              title="需要先有至少一个案件才能调用沙盒工具"
              description="请先前往「案件队列」创建或生成一个争议案件，再回到此处验证 MCP 工具隔离响应。"
            />

            <form v-else class="form-grid" @submit.prevent="handleRun">
              <div class="field full">
                <label for="mcp-case">目标案件</label>
                <select id="mcp-case" v-model="caseId">
                  <option v-for="c in cases" :key="c.id" :value="c.id">
                    {{ caseNumber(c.id) }} · {{ c.snapshot?.title }}（{{ c.state }}）
                  </option>
                </select>
              </div>

              <div class="field full">
                <label>调用方角色（决定可见域 Scope）</label>
                <div class="seg-tabs" style="width: fit-content">
                  <button
                    type="button"
                    :class="['seg-tab', { active: actorRole === 'BUYER' }]"
                    @click="actorRole = 'BUYER'"
                  >
                    买家 BUYER_PRIVATE
                  </button>
                  <button
                    type="button"
                    :class="['seg-tab', { active: actorRole === 'MERCHANT' }]"
                    @click="actorRole = 'MERCHANT'"
                  >
                    商家 MERCHANT_PRIVATE
                  </button>
                </div>
              </div>

              <div v-if="needsQuery" class="field full">
                <label for="mcp-query">参数：query *</label>
                <input
                  id="mcp-query"
                  v-model="policyQuery"
                  required
                  placeholder="输入条款检索词…"
                />
              </div>
              <div v-else class="field full">
                <label>输入参数（Input Schema）</label>
                <div
                  class="mono"
                  style="
                    padding: 8px 11px;
                    border-radius: 8px;
                    background: var(--bg);
                    border: 1px solid var(--line);
                    font-size: 12px;
                    color: var(--muted);
                  "
                >
                  {} — 该只读工具无需额外入参，直接从案件上下文安全读取。
                </div>
              </div>

              <div
                class="field full"
                style="
                  flex-direction: row;
                  justify-content: space-between;
                  align-items: center;
                "
              >
                <span style="font-size: 12px; color: var(--muted)">
                  注意：接待阶段的只读工具在案件冻结或完结后会被状态机 Profile 自动拦截（验证默认拒绝边界）。
                </span>
                <button
                  type="submit"
                  class="btn btn-primary"
                  :disabled="running || !caseId || !activeToolMeta"
                >
                  <Play :size="14" />
                  {{ running ? "调用中…" : "执行 MCP 调用" }}
                </button>
              </div>
            </form>
          </section>

          <section class="card card-pad">
            <div class="card-head">
              <h3 class="card-title">调用结果与审计日志</h3>
              <span class="pill">{{ history.length }} 次调用</span>
            </div>

            <div
              v-if="history.length === 0"
              style="font-size: 13px; color: var(--muted); padding: 8px 0"
            >
              点击上方「执行 MCP 调用」查看结构化返回结果。建议分别用
              <code>BUYER</code> 和 <code>MERCHANT</code> 调用
              <code>evidence_metadata</code> 对比返回条目。
            </div>
            <div v-else style="display: flex; flex-direction: column; gap: 12px">
              <div
                v-for="entry in history"
                :key="entry.id"
                style="
                  border: 1px solid var(--line);
                  border-radius: 9px;
                  padding: 13px;
                  background: var(--surface-raised);
                  display: flex;
                  flex-direction: column;
                  gap: 8px;
                "
              >
                <div class="actions-row" style="justify-content: space-between">
                  <div class="actions-row" style="gap: 6px">
                    <span :class="['pill', entry.ok ? 'emerald' : 'crimson']">
                      <CheckCircle2 v-if="entry.ok" :size="11" />
                      <AlertTriangle v-else :size="11" />
                      {{ entry.ok ? "ALLOW" : "DENIED" }}
                    </span>
                    <code style="font-weight: 650">{{ entry.tool }}</code>
                    <span
                      :class="[
                        'pill',
                        entry.actorRole === 'BUYER' ? 'buyer' : 'merchant',
                      ]"
                    >
                      {{ entry.actorRole }}_PRIVATE
                    </span>
                    <code style="font-size: 11.5px; color: var(--muted)">
                      {{ caseNumber(entry.caseId) }}
                    </code>
                  </div>
                  <span class="mono" style="font-size: 11.5px; color: var(--muted)">
                    {{ entry.elapsed }} ms · {{ formatTime(entry.ts) }}
                  </span>
                </div>
                <pre
                  v-if="entry.ok"
                  style="
                    margin: 0;
                    padding: 10px 12px;
                    border-radius: 7px;
                    background: #171614;
                    color: #e9e6df;
                    font-size: 12px;
                    overflow-x: auto;
                    max-height: 260px;
                  "
                >{{ JSON.stringify(entry.result, null, 2) }}</pre>
                <div
                  v-else
                  style="
                    padding: 9px 12px;
                    border-radius: 7px;
                    background: var(--danger-soft);
                    border: 1px solid var(--danger-line);
                    color: var(--danger);
                    font-size: 12.5px;
                  "
                >
                  {{ entry.error }}
                </div>
              </div>
            </div>
          </section>
        </div>
      </div>
    </div>
  </div>
</template>
