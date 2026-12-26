<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { Terminal, Activity, ChevronDown, ChevronUp } from "lucide-vue-next";
import { subscribeCaseEvents } from "../api/client";
import { EVENT_NAMES, formatTime } from "../lib/constants";

const props = defineProps({
  caseId: { type: String, required: true },
  scope: { type: String, default: "ADMIN_AUDIT" },
  traces: { type: Array, default: () => [] },
});

const tab = ref("");
const events = ref([]);
const live = ref(false);
let unsubscribe = null;

function connectStream() {
  if (unsubscribe) {
    unsubscribe();
    unsubscribe = null;
  }
  events.value = [];
  live.value = false;
  if (!props.caseId) return;
  unsubscribe = subscribeCaseEvents(props.caseId, props.scope, {
    onEvent: (item) => {
      if (events.value.some((e) => e.id === item.id)) return;
      events.value = [item, ...events.value].slice(0, 120);
    },
    onStatus: (connected) => {
      live.value = connected;
    },
  });
}

watch(
  () => [props.caseId, props.scope],
  () => connectStream(),
  { immediate: true },
);

onBeforeUnmount(() => {
  if (unsubscribe) unsubscribe();
});

const cacheSummary = computed(() => {
  let hit = 0;
  let miss = 0;
  for (const span of props.traces || []) {
    hit += Number(span.attributes?.prompt_cache_hit_tokens || 0);
    miss += Number(span.attributes?.prompt_cache_miss_tokens || 0);
  }
  const total = hit + miss;
  return {
    hit,
    miss,
    rate: total > 0 ? ((hit / total) * 100).toFixed(1) : null,
  };
});

const reversedTraces = computed(() => [...(props.traces || [])].reverse());
</script>

<template>
  <section :class="['telemetry-drawer', { open: Boolean(tab) }]">
    <div class="drawer-bar">
      <button
        type="button"
        :class="['drawer-tab', { active: tab === 'events' }]"
        @click="tab = tab === 'events' ? '' : 'events'"
      >
        <Terminal />
        AG-UI 事件流（SSE）
        <span class="seg-count">{{ events.length }}</span>
      </button>

      <button
        type="button"
        :class="['drawer-tab', { active: tab === 'traces' }]"
        @click="tab = tab === 'traces' ? '' : 'traces'"
      >
        <Activity />
        OTel Trace
        <span class="seg-count">{{ traces.length }}</span>
      </button>

      <span v-if="cacheSummary.rate !== null" class="pill" style="font-size: 11px">
        前缀缓存命中 {{ cacheSummary.rate }}%（{{ cacheSummary.hit }}/{{
          cacheSummary.hit + cacheSummary.miss
        }}
        tok）
      </span>

      <span class="spacer" />

      <span
        :style="{
          display: 'inline-flex',
          alignItems: 'center',
          gap: '6px',
          fontSize: '11.5px',
          color: live ? 'var(--good)' : 'var(--muted)',
        }"
      >
        <span :class="['state-dot', live ? 'emerald' : 'amber']" />
        {{ live ? `SSE 已连接 (${scope})` : "重连中…" }}
      </span>

      <button
        type="button"
        class="btn-icon"
        aria-label="展开或收起实时观测抽屉"
        @click="tab = tab ? '' : 'events'"
      >
        <ChevronDown v-if="tab" />
        <ChevronUp v-else />
      </button>
    </div>

    <div v-if="tab" class="drawer-body">
      <template v-if="tab === 'events'">
        <div
          v-if="events.length === 0"
          style="padding: 12px; font-size: 12px; color: var(--muted)"
        >
          暂无事件，在工作区触发对话、上传或裁决操作后将实时推送。
        </div>
        <details
          v-for="ev in events"
          v-else
          :key="ev.id"
          class="json-disclosure"
        >
          <summary>
            <span class="log-row">
              <time class="mono">{{ formatTime(ev.timestamp) }}</time>
              <code style="color: var(--ink)">{{ ev.type }}</code>
              <code>{{ ev.audience_scope }}</code>
              <span>{{ EVENT_NAMES[ev.type] || ev.type }}</span>
            </span>
          </summary>
          <pre>{{ JSON.stringify(ev.payload, null, 2) }}</pre>
        </details>
      </template>

      <template v-else>
        <div
          v-if="traces.length === 0"
          style="padding: 12px; font-size: 12px; color: var(--muted)"
        >
          当前案件尚未产生 OTel Trace（非管理员视角不返回内部追踪）。
        </div>
        <details
          v-for="span in reversedTraces"
          v-else
          :key="span.id"
          class="json-disclosure"
        >
          <summary>
            <span class="log-row">
              <time class="mono">{{ formatTime(span.created_at) }}</time>
              <code style="color: var(--ink)">
                {{ span.name }} · {{ span.attributes?.model_profile || "CPU" }}
              </code>
              <code>
                {{
                  span.attributes?.prefix_hash
                    ? span.attributes.prefix_hash.slice(0, 12)
                    : "—"
                }}
              </code>
              <span class="mono">
                {{ Number(span.attributes?.latency_ms || 0).toFixed(1) }} ms · 缓存命中
                {{ span.attributes?.prompt_cache_hit_tokens || 0 }} / 未命中
                {{ span.attributes?.prompt_cache_miss_tokens || 0 }}
              </span>
            </span>
          </summary>
          <pre>{{ JSON.stringify(span.attributes || {}, null, 2) }}</pre>
        </details>
      </template>
    </div>
  </section>
</template>
