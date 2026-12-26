<script setup>
import { computed } from "vue";
import {
  Activity,
  RefreshCw,
  Database,
  Server,
  HardDrive,
  Radio,
  Cpu,
  Wrench,
  Layers,
  Workflow,
  CheckCircle2,
  AlertTriangle,
  Gauge,
  Scale,
  RotateCcw,
} from "lucide-vue-next";
import { STATE_META, caseNumber, formatDateTime } from "../lib/constants";
import MetricTile from "../components/ui/MetricTile.vue";

const COMPONENT_META = {
  database: {
    label: "主关系型数据库",
    icon: Database,
    role: "事务状态机与 LangGraph Checkpointer",
  },
  vector_store: {
    label: "向量与 RRF 检索层",
    icon: Layers,
    role: "pgvector / 混合条款检索",
  },
  object_store: {
    label: "证据对象存储",
    icon: HardDrive,
    role: "MinIO / 本地不可变原件存证",
  },
  redis: {
    label: "分布式锁与 SSE 总线",
    icon: Radio,
    role: "多实例并发锁与事件 Pub/Sub",
  },
  rabbitmq: {
    label: "异步 Outbox 队列",
    icon: Server,
    role: "事务发件箱投递与死信队列",
  },
  mcp: {
    label: "只读工具协议栈",
    icon: Wrench,
    role: "官方 FastMCP 只读取证服务",
  },
  llm_mode: {
    label: "模型网关路由模式",
    icon: Cpu,
    role: "LiteLLM 多模型回退 / 离线确定性模式",
  },
};

const props = defineProps({
  cases: { type: Array, default: () => [] },
  bandit: { type: Object, default: null },
  health: { type: Object, default: null },
  outbox: { type: Object, default: null },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits(["refresh", "replayOutbox", "selectCase"]);

const obs = computed(() => props.bandit?.observations ?? 0);
const criticCount = computed(() => props.bandit?.critic_count ?? 0);
const criticPct = computed(() =>
  obs.value > 0 ? `${((criticCount.value / obs.value) * 100).toFixed(1)}%` : "0.0%",
);
const approvalPct = computed(() =>
  obs.value > 0
    ? `${((props.bandit?.approval_rate ?? 0) * 100).toFixed(1)}%`
    : "冷启动",
);

const stateCounts = computed(() => {
  const map = {};
  for (const c of props.cases) {
    map[c.state] = (map[c.state] || 0) + 1;
  }
  return map;
});

const components = computed(() => props.health?.components || {});
const counts = computed(
  () => props.outbox?.counts || { PENDING: 0, PUBLISHED: 0, FAILED: 0 },
);

function isComponentHealthy(value) {
  if (!value) return false;
  const v = String(value).toLowerCase();
  return !(v.includes("unavail") || v.includes("error") || v.includes("fail"));
}

function pctFor(stateKey) {
  const count = stateCounts.value[stateKey] || 0;
  return props.cases.length > 0
    ? Math.round((count / props.cases.length) * 100)
    : 0;
}
</script>

<template>
  <div class="page-scroll">
    <div class="page-container">
      <div class="page-header">
        <div>
          <div class="page-eyebrow">
            Policy Routing Telemetry · Outbox Ledger · Health
          </div>
          <h1>Bandit 路由观测、Outbox 台账与健康矩阵</h1>
          <p>
            实时监控 LinUCB 条件 Critic 路由效果、RabbitMQ 事务 Outbox 投递与失败重放，以及 7 大基础设施组件运行状态。
          </p>
        </div>
        <button
          type="button"
          class="btn"
          :disabled="busy"
          @click="emit('refresh')"
        >
          <RefreshCw />
          实时探测刷新
        </button>
      </div>

      <section class="kpi-grid">
        <MetricTile
          :icon="Workflow"
          label="Bandit 累计反馈样本"
          :value="obs"
          sub="每次人工终审后回流在线更新权重"
        />
        <MetricTile
          :icon="Scale"
          label="Critic 升级触发率"
          :value="criticPct"
          :sub="`累计触发对抗复核 ${criticCount} / ${obs} 次`"
        />
        <MetricTile
          :icon="CheckCircle2"
          label="人工直接批准率"
          :value="approvalPct"
          sub="衡量建议方案无需人工改价的首过表现"
        />
        <MetricTile
          :icon="Gauge"
          label="成本惩罚系数 λ"
          :value="
            bandit?.lambda_cost != null
              ? Number(bandit.lambda_cost).toFixed(2)
              : '—'
          "
          sub="Reward = Quality − λ · CriticCost"
        />
      </section>

      <section class="card">
        <div class="card-pad" style="padding-bottom: 14px">
          <div class="card-head" style="margin-bottom: 10px">
            <h3 class="card-title">
              <Server />
              RabbitMQ 事务 Outbox 投递台账（<code>GET /api/ops/outbox</code>）
            </h3>
            <div class="actions-row">
              <span class="pill emerald">已投递 {{ counts.PUBLISHED }}</span>
              <span :class="['pill', counts.PENDING > 0 ? 'amber' : '']">
                待投递 {{ counts.PENDING }}
              </span>
              <span :class="['pill', counts.FAILED > 0 ? 'crimson' : '']">
                失败待重放 {{ counts.FAILED }}
              </span>
              <button
                type="button"
                class="btn btn-primary btn-sm"
                :disabled="busy"
                @click="emit('replayOutbox')"
              >
                <RotateCcw :size="13" />
                立即触发 Outbox 重放
              </button>
            </div>
          </div>
          <div style="font-size: 12.5px; color: var(--muted)">
            所有状态流转与结算事件均先与业务表同事务写入
            <code>outbox_events</code>，再由中继器配合
            <code>FOR UPDATE SKIP LOCKED</code> 投递至 RabbitMQ（Broker 状态：<code>{{
              outbox?.broker_status || "—"
            }}</code>）。
          </div>
        </div>

        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th style="width: 70px">ID</th>
                <th style="width: 130px">案件号</th>
                <th>路由键（Routing Key）</th>
                <th style="width: 110px">投递状态</th>
                <th style="width: 80px">尝试次数</th>
                <th style="width: 140px">创建时间</th>
                <th style="width: 140px">确认投递时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="(outbox?.recent || []).length === 0">
                <td
                  colspan="7"
                  style="color: var(--muted); text-align: center; padding: 20px"
                >
                  暂无 Outbox 事件记录
                </td>
              </tr>
              <tr
                v-for="ev in outbox?.recent || []"
                v-else
                :key="ev.id"
                class="clickable"
                @click="emit('selectCase', ev.case_id)"
              >
                <td class="mono">#{{ ev.id }}</td>
                <td>
                  <code>{{ caseNumber(ev.case_id) }}</code>
                </td>
                <td>
                  <code style="font-weight: 550">{{ ev.routing_key }}</code>
                </td>
                <td>
                  <span
                    :class="[
                      'pill',
                      ev.status === 'PUBLISHED'
                        ? 'emerald'
                        : ev.status === 'FAILED'
                          ? 'crimson'
                          : 'amber',
                    ]"
                  >
                    {{ ev.status }}
                  </span>
                </td>
                <td class="mono">{{ ev.attempts }}</td>
                <td class="mono" style="font-size: 12px; color: var(--muted)">
                  {{ formatDateTime(ev.created_at) }}
                </td>
                <td class="mono" style="font-size: 12px; color: var(--muted)">
                  {{ formatDateTime(ev.published_at) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="card card-pad">
        <div class="card-head">
          <h3 class="card-title">
            <Activity />
            生产基础设施组件健康度（<code>GET /api/health</code>）
          </h3>
          <span :class="['pill', health?.status === 'ok' ? 'emerald' : 'crimson']">
            {{ health?.status === "ok" ? "全部核心组件就绪" : "服务探测中 / 异常" }}
          </span>
        </div>

        <div class="health-grid">
          <div
            v-for="(meta, key) in COMPONENT_META"
            :key="key"
            class="health-card"
          >
            <div class="actions-row" style="justify-content: space-between">
              <span
                style="
                  display: inline-flex;
                  align-items: center;
                  gap: 7px;
                  font-weight: 600;
                  font-size: 13px;
                "
              >
                <component :is="meta.icon" :size="15" style="color: var(--muted)" />
                {{ meta.label }}
              </span>
              <span
                :class="[
                  'pill',
                  isComponentHealthy(components[key]) ? 'emerald' : 'crimson',
                ]"
                style="font-size: 10.5px"
              >
                <CheckCircle2
                  v-if="isComponentHealthy(components[key])"
                  :size="11"
                />
                <AlertTriangle v-else :size="11" />
                {{ components[key] || "unknown" }}
              </span>
            </div>
            <div style="font-size: 12px; color: var(--muted); line-height: 1.45">
              {{ meta.role }}
            </div>
          </div>
        </div>
      </section>

      <section class="card card-pad">
        <div class="card-head">
          <h3 class="card-title">
            <Layers />
            当前案件状态机分布
          </h3>
          <span class="pill">共 {{ cases.length }} 例案件</span>
        </div>

        <div style="display: flex; flex-direction: column; gap: 10px">
          <div
            v-for="(meta, stateKey) in STATE_META"
            :key="stateKey"
            style="
              display: grid;
              grid-template-columns: 140px minmax(0, 1fr) 80px;
              gap: 12px;
              align-items: center;
            "
          >
            <div
              style="display: flex; align-items: center; gap: 7px; font-size: 12.5px"
            >
              <span :class="['state-dot', meta.tone]" />
              <span>{{ meta.label }}</span>
            </div>
            <div class="meter" style="height: 7px">
              <div :style="{ width: `${pctFor(stateKey)}%` }" />
            </div>
            <div
              class="mono"
              style="text-align: right; font-size: 12px; color: var(--muted)"
            >
              {{ stateCounts[stateKey] || 0 }} ({{ pctFor(stateKey) }}%)
            </div>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>
