<script setup>
import { computed } from "vue";
import {
  LockKeyhole,
  Scale,
  ArrowRight,
  Workflow,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  GitBranch,
} from "lucide-vue-next";
import {
  BANDIT_FEATURES,
  VERIFIER_GUARDRAILS,
  formatMoney,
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
  "freeze",
  "adjudicate",
  "goTab",
  "jumpToEvidence",
  "jumpToPolicy",
]);

const route = computed(() => props.caseData.assessment?.route || null);
const rewards = computed(() => props.caseData.assessment?.rewards || []);
const lastReward = computed(() => rewards.value.at(-1) || null);

function isGuardrailFailed(g) {
  const violations = lastReward.value?.violations || [];
  return (g.codes || []).some((code) => violations.includes(code));
}

function nodeClass(kind) {
  const k = (kind || "").toLowerCase();
  if (k.includes("critic")) return "critic";
  if (k.includes("human")) return "human";
  return "";
}
</script>

<template>
  <EmptyState
    v-if="scope !== 'ADMIN_AUDIT'"
    :icon="LockKeyhole"
    title="内部裁决卷宗与 Critic 复核链受隐私域保护"
    :description="`服务端在 ${scope} 视角下不返回内部冻结卷宗、Bandit 路由评分或未公开裁决草案。请切回「管理员全景」查看。`"
  />

  <EmptyState
    v-else-if="!caseData.dossier"
    :icon="LockKeyhole"
    title="尚未生成不可变冻结卷宗"
    description="完成双方接待与举证后，冻结卷宗将并行核验物流、证据与当前有效政策条款，生成 SHA-256 哈希快照。"
  >
    <template #action>
      <button
        type="button"
        class="btn btn-primary"
        :disabled="busy || caseData.state !== 'EVIDENCE_COLLECTION'"
        @click="emit('freeze')"
      >
        <LockKeyhole :size="14" />
        冻结卷宗并并行核验
      </button>
    </template>
  </EmptyState>

  <template v-else>
    <section class="card card-pad">
      <div class="card-head">
        <h3 class="card-title">
          <LockKeyhole />
          不可变冻结卷宗（Frozen Dossier）
        </h3>
        <button
          v-if="caseData.state === 'ADJUDICATION_FROZEN'"
          type="button"
          class="btn btn-primary btn-sm"
          :disabled="busy"
          @click="emit('adjudicate')"
        >
          <Scale :size="14" />
          运行裁决链
        </button>
        <button
          v-else
          type="button"
          class="btn btn-sm"
          @click="emit('goTab', 3)"
        >
          前往人工终审与执行
          <ArrowRight :size="13" />
        </button>
      </div>

      <div class="actions-row" style="margin-bottom: 12px">
        <CopyHash label="SHA-256" :value="caseData.dossier.content_hash" />
        <span class="pill info">政策基准日 {{ caseData.dossier.payload?.as_of }}</span>
        <span class="pill">
          授权证据
          {{ caseData.dossier.payload?.authorized_evidence_ids?.length || 0 }} 份
        </span>
        <span class="pill">
          生效条款 {{ caseData.dossier.payload?.active_policy_ids?.length || 0 }} 条
        </span>
      </div>

      <JsonDisclosure
        title="展开完整冻结卷宗快照（RFC 8785 Canonical Payload）"
        :data="caseData.dossier.payload"
      />
    </section>

    <section
      v-if="caseData.status === 'MANUAL_REVIEW_REQUIRED'"
      class="card card-pad"
      style="
        border-color: var(--danger-line);
        background: var(--danger-soft);
        color: var(--danger);
      "
    >
      <strong>护栏拦截：</strong>
      零 Token 校验器或对抗 Critic 复核未通过，系统已阻断自动执行并将案件转入人工处理。
    </section>

    <section v-if="route" class="card card-pad">
      <div class="card-head">
        <h3 class="card-title">
          <Workflow />
          LinUCB 条件 Critic 路由决策
        </h3>
        <span :class="['pill', route.action === 'CRITIC' ? 'amber' : 'emerald']">
          {{
            route.action === "CRITIC"
              ? "触发对抗 Critic 独立复核"
              : "直接送审（省 Critic 调用）"
          }}
        </span>
      </div>

      <div class="bandit-scores">
        <div :class="['score-tile', { winner: route.action === 'DIRECT' }]">
          <div>
            <div style="font-size: 12px; color: var(--muted)">DIRECT 直接路径得分</div>
            <strong class="mono" style="font-size: 18px">
              {{ Number(route.scores?.DIRECT || 0).toFixed(3) }}
            </strong>
          </div>
          <span v-if="route.action === 'DIRECT'" class="pill dark">已选中</span>
        </div>
        <div :class="['score-tile', { winner: route.action === 'CRITIC' }]">
          <div>
            <div style="font-size: 12px; color: var(--muted)">CRITIC 复核路径得分</div>
            <strong class="mono" style="font-size: 18px">
              {{ Number(route.scores?.CRITIC || 0).toFixed(3) }}
            </strong>
          </div>
          <span v-if="route.action === 'CRITIC'" class="pill amber">已选中</span>
        </div>
      </div>

      <div style="font-size: 12px; color: var(--muted); margin-bottom: 10px">
        路由触发原因：
        <code>
          {{
            route.reason === "cold-start threshold"
              ? "冷启动安全阈值策略"
              : route.reason
          }}
        </code>
      </div>

      <div class="features-grid">
        <div
          v-for="([key, val], idx) in Object.entries(route.features || {})"
          :key="key"
          class="feature-cell"
          :title="key"
        >
          <div class="kv-row" style="font-size: 11.5px">
            <span>{{ BANDIT_FEATURES[idx] || key }}</span>
            <strong class="mono">{{ Number(val).toFixed(2) }}</strong>
          </div>
          <div class="meter">
            <div
              :style="{
                width: `${Math.min(100, Math.max(0, Number(val) * 100))}%`,
              }"
            />
          </div>
        </div>
      </div>
    </section>

    <section v-if="rewards.length > 0" class="card card-pad">
      <div class="card-head">
        <h3 class="card-title">
          <ShieldCheck />
          零 Token 可验证奖励校验器（Verifiable Guardrails）
        </h3>
        <span :class="['pill', lastReward?.passed ? 'emerald' : 'crimson']">
          最终得分 {{ Number(lastReward?.reward_score || 0).toFixed(2) }} ·
          {{ lastReward?.passed ? "全部护栏通过" : "存在违规拦截" }}
        </span>
      </div>

      <div class="guardrail-strip">
        <div
          v-for="g in VERIFIER_GUARDRAILS"
          :key="g.key"
          :class="['guardrail-item', { fail: isGuardrailFailed(g) }]"
        >
          <AlertTriangle v-if="isGuardrailFailed(g)" :size="14" />
          <CheckCircle2 v-else :size="14" />
          <span>{{ g.label }}</span>
        </div>
      </div>

      <div style="display: flex; flex-direction: column; gap: 6px">
        <div
          v-for="(item, idx) in rewards"
          :key="idx"
          :style="{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '10px',
            padding: '8px 11px',
            borderRadius: '7px',
            border: `1px solid ${item.passed ? 'var(--good-line)' : 'var(--danger-line)'}`,
            background: item.passed ? 'var(--good-soft)' : 'var(--danger-soft)',
            fontSize: '12.5px',
          }"
        >
          <span>
            <strong>第 {{ idx + 1 }} 轮校验：</strong>
            {{
              item.feedback_text ||
              (item.passed ? "全部确定性护栏校验通过" : "校验未通过")
            }}
          </span>
          <code class="mono" style="font-weight: 650">
            score {{ Number(item.reward_score).toFixed(2) }}
          </code>
        </div>
      </div>
    </section>

    <section v-if="(caseData.chain || []).length > 0" class="card card-pad">
      <div class="card-head">
        <h3 class="card-title">
          <GitBranch />
          不可变裁决版本链（Hash-Linked Artifact Chain）
        </h3>
        <span class="pill">{{ caseData.chain.length }} 个版本节点</span>
      </div>

      <div class="chain-timeline">
        <article
          v-for="(node, idx) in caseData.chain"
          :key="node.content_hash"
          :class="['chain-node', nodeClass(node.kind)]"
        >
          <div class="actions-row" style="justify-content: space-between">
            <div class="actions-row">
              <span class="pill dark">#{{ idx + 1 }} {{ node.kind }}</span>
              <span v-if="node.payload?.recommendation" class="pill info">
                建议：{{ node.payload.recommendation }} ·
                {{ formatMoney(node.payload.recommended_refund_amount) }}
              </span>
              <span
                v-if="typeof node.payload?.approved === 'boolean'"
                :class="['pill', node.payload.approved ? 'emerald' : 'amber']"
              >
                Critic {{ node.payload.approved ? "认可草案" : "提出修订意见" }}
              </span>
            </div>
            <CopyHash label="HASH" :value="node.content_hash" />
          </div>

          <p
            v-if="node.payload?.rationale || node.payload?.analysis"
            style="margin: 0; font-size: 13.5px; line-height: 1.6"
          >
            {{ node.payload.rationale || node.payload.analysis }}
          </p>

          <div
            v-if="Array.isArray(node.payload?.suggestions) && node.payload.suggestions.length > 0"
            style="
              padding: 9px 12px;
              border-radius: 7px;
              background: var(--warn-soft);
              border: 1px solid var(--warn-line);
              font-size: 12.5px;
              color: var(--warn);
            "
          >
            <strong>复核修订建议：</strong>
            {{ node.payload.suggestions.join("；") }}
          </div>

          <div
            v-if="
              (node.payload?.evidence_refs || node.payload?.cited_evidence_ids || []).length > 0 ||
              (node.payload?.policy_clause_refs || node.payload?.cited_policy_ids || []).length > 0
            "
            class="actions-row"
            style="gap: 5px"
          >
            <button
              v-for="eid in node.payload?.evidence_refs || node.payload?.cited_evidence_ids || []"
              :key="eid"
              type="button"
              class="citation-btn"
              title="点击跳回证据卡片核验原件"
              @click="emit('jumpToEvidence', eid)"
            >
              ↗ 证据 {{ eid.slice(0, 8) }}
            </button>
            <button
              v-for="pid in node.payload?.policy_clause_refs || node.payload?.cited_policy_ids || []"
              :key="pid"
              type="button"
              class="citation-btn policy"
              title="点击查看条款生效全文"
              @click="emit('jumpToPolicy', pid)"
            >
              § 条款 {{ pid }}
            </button>
          </div>

          <JsonDisclosure title="查看父哈希链与原始节点负载" :data="node" />
        </article>
      </div>
    </section>
  </template>
</template>
