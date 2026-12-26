<script setup>
import { CheckCircle2, OctagonAlert } from "lucide-vue-next";

defineProps({
  notice: { type: Object, default: null },
});

const emit = defineEmits(["dismiss"]);
</script>

<template>
  <div
    v-if="notice"
    role="status"
    :class="['toast', { error: notice.error }]"
    @click="emit('dismiss')"
  >
    <OctagonAlert v-if="notice.error" />
    <CheckCircle2 v-else />
    <span>{{ notice.text }}</span>
  </div>
</template>
