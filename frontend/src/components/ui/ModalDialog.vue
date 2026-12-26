<script setup>
import { X } from "lucide-vue-next";

defineProps({
  open: { type: Boolean, default: false },
  title: { type: String, default: "" },
  subtitle: { type: String, default: "" },
});

const emit = defineEmits(["close"]);
</script>

<template>
  <div
    v-if="open"
    class="modal-backdrop"
    role="dialog"
    aria-modal="true"
    @click.self="emit('close')"
  >
    <div class="modal-panel">
      <div class="modal-head">
        <div>
          <h2>{{ title }}</h2>
          <div
            v-if="subtitle"
            style="font-size: 12px; color: var(--muted); margin-top: 2px"
          >
            {{ subtitle }}
          </div>
        </div>
        <button
          type="button"
          class="btn-icon"
          aria-label="关闭弹窗"
          @click="emit('close')"
        >
          <X />
        </button>
      </div>
      <div class="modal-body">
        <slot />
      </div>
      <div v-if="$slots.footer" class="modal-foot">
        <slot name="footer" />
      </div>
    </div>
  </div>
</template>
