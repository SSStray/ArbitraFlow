<script setup>
import { ref } from "vue";
import { Check, Copy } from "lucide-vue-next";
import { shortHash } from "../../lib/constants";

const props = defineProps({
  value: { type: String, default: "" },
  label: { type: String, default: "" },
});

const copied = ref(false);

async function onCopy() {
  if (!props.value) return;
  try {
    await navigator.clipboard.writeText(props.value);
    copied.value = true;
    setTimeout(() => {
      copied.value = false;
    }, 1600);
  } catch {
    // clipboard unavailable
  }
}
</script>

<template>
  <span v-if="!value" class="mono" style="color: var(--muted)">—</span>
  <span v-else class="hash-chip" :title="value">
    <span v-if="label" style="color: var(--muted)">{{ label }}</span>
    <span>{{ shortHash(value, 12, 8) }}</span>
    <button type="button" aria-label="复制哈希" @click="onCopy">
      <Check v-if="copied" />
      <Copy v-else />
    </button>
  </span>
</template>
