<script setup>
import { computed } from "vue";
import { AlertTriangle, CheckCircle2 } from "lucide-vue-next";

const props = defineProps({
  expected: { type: Number, default: null },
  shipped: { type: Number, default: null },
});

const exp = computed(() => Number(props.expected || 0));
const act = computed(() => Number(props.shipped ?? 0));
const diff = computed(() => (exp.value > 0 ? act.value - exp.value : 0));
const pct = computed(() =>
  exp.value > 0 ? Math.round((Math.abs(diff.value) / exp.value) * 100) : 0,
);
const anomaly = computed(
  () =>
    exp.value > 0 &&
    Math.abs(diff.value) > Math.max(30, exp.value * 0.15),
);
const ratio = computed(() =>
  exp.value > 0
    ? Math.min(100, Math.max(6, Math.round((act.value / exp.value) * 100)))
    : 100,
);
</script>

<template>
  <div v-if="expected || shipped != null" class="weight-box">
    <div class="kv-row">
      <span>称重 / 标准</span>
      <strong class="mono">
        {{ shipped != null ? `${act}g` : "缺失" }} / {{ exp ? `${exp}g` : "—" }}
      </strong>
    </div>
    <template v-if="exp > 0 && shipped != null">
      <div class="weight-track">
        <div
          :class="['weight-fill', { anomaly }]"
          :style="{ width: `${ratio}%` }"
        />
      </div>
      <div class="kv-row" style="font-size: 11.5px">
        <span
          :style="{
            color: anomaly ? 'var(--danger)' : 'var(--good)',
            display: 'inline-flex',
            alignItems: 'center',
            gap: '4px',
          }"
        >
          <AlertTriangle v-if="anomaly" :size="12" />
          <CheckCircle2 v-else :size="12" />
          {{
            anomaly
              ? `偏差 ${diff > 0 ? "+" : ""}${diff} g（${pct}%，超 15% 容差）`
              : "称重在正常容差范围内"
          }}
        </span>
        <span class="mono">{{ ratio }}%</span>
      </div>
    </template>
  </div>
</template>
