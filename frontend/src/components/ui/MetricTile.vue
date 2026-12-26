<script setup>
defineProps({
  icon: { type: [Object, Function], default: null },
  label: { type: String, required: true },
  value: { type: [String, Number], required: true },
  sub: { type: String, default: "" },
  valueClass: { type: String, default: "" },
});
</script>

<template>
  <div class="card kpi-card">
    <div class="kpi-top">
      <span>{{ label }}</span>
      <component :is="icon" v-if="icon" />
    </div>
    <div :class="['kpi-value', 'tabular', valueClass]">{{ value }}</div>
    <div v-if="sub" class="kpi-sub">{{ sub }}</div>
  </div>
</template>
