<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import {
  X,
  Columns2,
  Maximize2,
  AlertTriangle,
  CheckCircle2,
  Truck,
} from "lucide-vue-next";
import { ASSERTIONS } from "../lib/constants";
import { getEvidencePreviewUrl } from "../lib/arbitrationHelpers";

const props = defineProps({
  open: { type: Boolean, default: false },
  caseId: { type: String, default: "" },
  scope: { type: String, default: "ADMIN_AUDIT" },
  orderTracking: { type: String, default: "" },
  activeRow: { type: Object, default: null },
  buyerImageRow: { type: Object, default: null },
  merchantImageRow: { type: Object, default: null },
});

const emit = defineEmits(["close"]);

const compareMode = ref(false);
const canCompare = computed(() =>
  Boolean(props.buyerImageRow && props.merchantImageRow),
);

watch(
  () => [props.open, props.activeRow?.item?.id],
  ([isOpen]) => {
    if (!isOpen) compareMode.value = false;
  },
);

function onKeydown(e) {
  if (props.open && e.key === "Escape") emit("close");
}

onMounted(() => window.addEventListener("keydown", onKeydown));
onBeforeUnmount(() => window.removeEventListener("keydown", onKeydown));

const activeUrl = computed(() =>
  getEvidencePreviewUrl(props.caseId, props.activeRow, props.scope),
);
const buyerUrl = computed(() =>
  props.buyerImageRow
    ? getEvidencePreviewUrl(props.caseId, props.buyerImageRow, props.scope)
    : null,
);
const merchantUrl = computed(() =>
  props.merchantImageRow
    ? getEvidencePreviewUrl(props.caseId, props.merchantImageRow, props.scope)
    : null,
);

function isTrackingMismatch(row) {
  const obs = row?.item?.observed_tracking;
  return Boolean(obs && props.orderTracking && obs !== props.orderTracking);
}

function hasTamper(row) {
  return (row?.item?.metadata_flags || []).includes("exif_edited");
}
</script>

<template>
  <div
    v-if="open && activeRow"
    class="modal-backdrop"
    role="dialog"
    aria-modal="true"
    aria-label="证据原图核验"
    @click.self="emit('close')"
  >
    <div class="modal-panel lightbox-panel">
      <div class="modal-head">
        <div>
          <h2>{{ compareMode ? "买卖双方证据原图并排核验" : "举证原图放大核验" }}</h2>
          <div style="font-size: 12px; color: var(--muted); margin-top: 2px">
            直接核对商品内托、称重读数、快递面单与商家装箱单号是否一致
          </div>
        </div>
        <div class="actions-row">
          <button
            v-if="canCompare"
            type="button"
            :class="['btn', 'btn-sm', { 'btn-primary': compareMode }]"
            @click="compareMode = !compareMode"
          >
            <Maximize2 v-if="compareMode" :size="13" />
            <Columns2 v-else :size="13" />
            {{ compareMode ? "切回单图查看" : "左右并排对比双方原图" }}
          </button>
          <button
            type="button"
            class="btn-icon"
            aria-label="关闭原图核验"
            @click="emit('close')"
          >
            <X />
          </button>
        </div>
      </div>

      <div class="modal-body" style="background: #f5f4f0">
        <div v-if="compareMode && canCompare" class="lightbox-compare-grid">
          <div
            v-for="pane in [
              { row: buyerImageRow, url: buyerUrl, fallback: '买家上传的图片凭证' },
              { row: merchantImageRow, url: merchantUrl, fallback: '商家上传的出库凭证' },
            ]"
            :key="pane.row.item?.id || pane.row.id"
            class="lightbox-pane"
          >
            <div class="lightbox-meta-strip">
              <span
                :class="[
                  'pill',
                  pane.row.audience_scope === 'BUYER_PRIVATE'
                    ? 'buyer'
                    : 'merchant',
                ]"
              >
                {{
                  pane.row.audience_scope === "BUYER_PRIVATE"
                    ? "买家举证原图"
                    : "商家抗辩单据"
                }}
              </span>
              <span class="pill">
                {{ ASSERTIONS[pane.row.item?.assertion] || pane.row.item?.assertion }}
              </span>
              <span
                v-if="pane.row.item?.observed_tracking"
                :class="[
                  'pill',
                  isTrackingMismatch(pane.row) ? 'crimson' : 'emerald',
                ]"
              >
                <Truck :size="11" />
                运单 {{ pane.row.item.observed_tracking }}
                {{
                  isTrackingMismatch(pane.row)
                    ? `（≠ 订单 ${orderTracking}）`
                    : "（匹配订单）"
                }}
              </span>
              <span v-if="hasTamper(pane.row)" class="pill crimson">
                <AlertTriangle :size="11" />
                EXIF 疑似修图
              </span>
              <span v-else class="pill emerald">
                <CheckCircle2 :size="11" />
                原图格式有效
              </span>
            </div>
            <div class="lightbox-img-frame">
              <img :src="pane.url" :alt="pane.row.parsed?.text || pane.fallback" />
            </div>
            <p class="lightbox-caption">
              {{ pane.row.parsed?.text || pane.fallback }}
            </p>
          </div>
        </div>

        <div v-else class="lightbox-pane">
          <div class="lightbox-meta-strip">
            <span
              :class="[
                'pill',
                activeRow.audience_scope === 'BUYER_PRIVATE'
                  ? 'buyer'
                  : 'merchant',
              ]"
            >
              {{
                activeRow.audience_scope === "BUYER_PRIVATE"
                  ? "买家举证原图"
                  : "商家抗辩单据"
              }}
            </span>
            <span class="pill">
              {{ ASSERTIONS[activeRow.item?.assertion] || activeRow.item?.assertion }}
            </span>
            <span
              v-if="activeRow.item?.observed_tracking"
              :class="[
                'pill',
                isTrackingMismatch(activeRow) ? 'crimson' : 'emerald',
              ]"
            >
              <Truck :size="11" />
              运单 {{ activeRow.item.observed_tracking }}
              {{
                isTrackingMismatch(activeRow)
                  ? `（≠ 订单 ${orderTracking}）`
                  : "（匹配订单）"
              }}
            </span>
            <span v-if="hasTamper(activeRow)" class="pill crimson">
              <AlertTriangle :size="11" />
              EXIF 检测到编辑软件痕迹
            </span>
            <span v-else class="pill emerald">
              <CheckCircle2 :size="11" />
              原图格式核验通过
            </span>
            <span
              v-if="activeRow.parsed?.filename"
              class="mono"
              style="font-size: 11px; color: var(--muted)"
            >
              {{ activeRow.parsed.filename }}
            </span>
          </div>
          <div class="lightbox-img-frame single">
            <img :src="activeUrl" :alt="activeRow.parsed?.text || '举证原图'" />
          </div>
          <p v-if="activeRow.parsed?.text" class="lightbox-caption">
            {{ activeRow.parsed.text }}
          </p>
        </div>
      </div>
    </div>
  </div>
</template>
