<script setup>
import { computed } from "vue";
import { STATE_META } from "../../lib/constants";

const props = defineProps({
  state: { type: String, default: "" },
  label: { type: String, default: "" },
  tone: { type: String, default: "" },
});

const meta = computed(
  () => STATE_META[props.state] || { label: props.state || "未知", tone: "slate" },
);
</script>

<template>
  <span :class="['pill', tone || meta.tone]">{{ label || meta.label }}</span>
</template>
