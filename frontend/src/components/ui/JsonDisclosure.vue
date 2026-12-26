<script setup>
import { computed } from "vue";

const props = defineProps({
  data: { type: [Object, Array, String, Number, Boolean], default: null },
  title: { type: String, default: "查看原始审计 JSON" },
});

const pretty = computed(() => JSON.stringify(props.data, null, 2));
</script>

<template>
  <details class="json-disclosure">
    <summary>{{ title }}</summary>
    <pre>{{ pretty }}</pre>
  </details>
</template>
