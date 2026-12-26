<script setup>
import { FolderOpen } from "lucide-vue-next";

defineProps({
  icon: { type: [Object, Function], default: () => FolderOpen },
  title: { type: String, default: "" },
  description: { type: String, default: "" },
});
</script>

<template>
  <div class="card empty-state">
    <component :is="icon" />
    <h3 v-if="title">{{ title }}</h3>
    <p v-if="description">{{ description }}</p>
    <slot name="action" />
  </div>
</template>
