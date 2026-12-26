<script setup>
import { computed } from "vue";
import {
  Activity,
  Cpu,
  ShieldCheck,
  AlertTriangle,
  Database,
} from "lucide-vue-next";

const STAGE_LABELS = {
  intake: "接待",
  verification: "三分支核验",
  draft: "初审草案",
  critic: "对抗 Critic",
};

const props = defineProps({
  caseData: { type: Object, default: null },
  traces: { type: Array, default: () => [] },
});

const summary = computed(() => {
  const byStage = new Map();
  let hit = 0;
  let miss = 0;
  let latestMemory = null;

  for (const span of props.traces || []) {
    const a = span.attributes || {};
    const prev = byStage.get(span.name) || { count: 0, ms: 0 };
    byStage.set(span.name, {
      count: prev.count + 1,
      ms: prev.ms + Number(a.latency_ms || 0),
    });
    hit += Number(a.prompt_cache_hit_tokens || 0);
    miss += Number(a.prompt_cache_miss_tokens || 0);
    if (a.context_budget_chars) {
      latestMemory = {
        compacted: Number(a.compacted_turns || 0),
        recent: Number(a.recent_turns || 0),
        chars: Number(a.context_chars || 0),
        budget: Number(a.context_budget_chars || 3200),
      };
    }
  }

  const totalTokens = hit + miss;
  const cacheRate = totalTokens > 0 ? Math.round((hit / totalTokens) * 100) : null;
  const lastReward = (props.caseData?.assessment?.rewards || []).at(-1);
  const route = props.caseData?.assessment?.route;
  const conflicts = props.caseData?.dossier?.payload?.matrix?.conflicts?.length ?? 0;

  return {
    stages: Array.from(byStage.entries()),
    cacheRate,
    hit,
    totalTokens,
    latestMemory,
    lastReward,
    route,
    conflicts,
  };
});

const passedCount = computed(() =>
  Math.max(0, 6 - (summary.value.lastReward?.violations || []).length),
);
</script>

<template>
  <div
    v-if="summary.stages.length > 0 || summary.lastReward"
    class="diagnostics-strip"
    role="status"
    aria-label="Agent 执行诊断条"
  >
    <div class="diagnostics-group">
      <span class="diagnostics-label">
        <Activity :size="12" />
        执行轨迹
      </span>
      <span
        v-for="[stage, info] in summary.stages"
        :key="stage"
        class="diag-chip mono"
      >
        {{ STAGE_LABELS[stage] || stage }} · {{ info.ms.toFixed(1) }}ms
      </span>
    </div>

    <div class="diagnostics-group">
      <span
        v-if="summary.cacheRate !== null"
        class="diag-chip mono"
        :title="`命中 ${summary.hit} / 总输入 ${summary.totalTokens} tokens`"
      >
        <Cpu :size="11" />
        前缀缓存 {{ summary.cacheRate }}%
      </span>

      <span
        v-if="summary.latestMemory"
        class="diag-chip mono"
        title="ContextLens 按可见域隔离滑动窗口与早期对话摘要压缩统计"
      >
        <Database :size="11" />
        上下文 {{ summary.latestMemory.chars }}/{{
          summary.latestMemory.budget
        }}字 · 压缩 {{ summary.latestMemory.compacted }}轮
      </span>

      <span
        v-if="summary.route"
        :class="[
          'diag-chip',
          summary.route.action === 'CRITIC' ? 'warn' : 'good',
        ]"
      >
        Bandit →
        {{ summary.route.action === "CRITIC" ? "Critic 复核" : "直通送审" }}
      </span>

      <span
        v-if="summary.lastReward"
        :class="['diag-chip', summary.lastReward.passed ? 'good' : 'danger']"
      >
        <ShieldCheck v-if="summary.lastReward.passed" :size="12" />
        <AlertTriangle v-else :size="12" />
        零 Token 护栏 {{ passedCount }}/6
      </span>

      <span v-if="summary.conflicts > 0" class="diag-chip danger">
        冲突 {{ summary.conflicts }} 项
      </span>
    </div>
  </div>
</template>
