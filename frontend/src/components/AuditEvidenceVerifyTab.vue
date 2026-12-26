<script setup>
import { computed, nextTick, ref, watch } from "vue";
import {
  CloudUpload,
  FileText,
  ArrowRight,
  GitBranch,
  FileSearch,
  AlertTriangle,
  CheckCircle2,
  Truck,
  FileWarning,
  BookOpen,
  Info,
} from "lucide-vue-next";
import { STAGES, ASSERTIONS, formatMoney } from "../lib/constants";
import { getEvidencePreviewUrl } from "../lib/arbitrationHelpers";
import CopyHash from "./ui/CopyHash.vue";
import JsonDisclosure from "./ui/JsonDisclosure.vue";
import WeightDeltaBar from "./ui/WeightDeltaBar.vue";

const props = defineProps({
  caseData: { type: Object, required: true },
  scope: { type: String, default: "ADMIN_AUDIT" },
  uploadRole: { type: String, default: "BUYER" },
  busy: { type: Boolean, default: false },
  highlightedEvidenceId: { type: String, default: null },
});

const emit = defineEmits([
  "update:uploadRole",
  "uploadFile",
  "uploadText",
  "freeze",
  "goTab",
  "jumpToEvidence",
  "jumpToPolicy",
]);

const uploadMode = ref("file");
const assertion = ref("shortage");
const file = ref(null);
const fileCaption = ref("");
const statementText = ref("");
const dragover = ref(false);
const fileInput = ref(null);

watch(
  () => props.highlightedEvidenceId,
  async (id) => {
    if (!id) return;
    await nextTick();
    document
      .getElementById(`evidence-card-${id}`)
      ?.scrollIntoView({ behavior: "smooth", block: "center" });
  },
);

const openForUpload = computed(
  () =>
    STAGES.slice(0, 3).includes(props.caseData.state) &&
    (props.scope === "ADMIN_AUDIT" ||
      props.scope === `${props.uploadRole}_PRIVATE`),
);
const dossier = computed(() => props.caseData.dossier?.payload || null);
const evidenceList = computed(() => props.caseData.evidence || []);

function submitFile() {
  if (!file.value || props.busy) return;
  emit("uploadFile", {
    role: props.uploadRole,
    assertion: assertion.value,
    file: file.value,
    caption: fileCaption.value,
  });
  file.value = null;
  fileCaption.value = "";
  if (fileInput.value) fileInput.value.value = "";
}

function submitText() {
  if (!statementText.value.trim() || props.busy) return;
  emit("uploadText", {
    role: props.uploadRole,
    assertion: assertion.value,
    text: statementText.value.trim(),
  });
  statementText.value = "";
}

function kindLabel(kind) {
  return { facts: "事实", gaps: "缺口", conflicts: "冲突" }[kind] || kind;
}
</script>

<template>
  <section v-if="openForUpload" class="card card-pad">
    <div class="card-head">
      <h3 class="card-title">
        <CloudUpload />
        提交举证材料（MinIO 原件存证 + 自动脱敏解析）
      </h3>
      <div class="seg-tabs">
        <button
          type="button"
          :class="['seg-tab', { active: uploadMode === 'file' }]"
          @click="uploadMode = 'file'"
        >
          图片 / PDF 文件
        </button>
        <button
          type="button"
          :class="['seg-tab', { active: uploadMode === 'text' }]"
          @click="uploadMode = 'text'"
        >
          文本陈述 / 单号证据
        </button>
      </div>
    </div>

    <div class="form-grid" style="margin-bottom: 12px">
      <div class="field">
        <label>举证可见域</label>
        <select
          :value="uploadRole"
          :disabled="scope !== 'ADMIN_AUDIT'"
          @change="emit('update:uploadRole', $event.target.value)"
        >
          <option value="BUYER">买家私有（BUYER_PRIVATE）</option>
          <option value="MERCHANT">商家私有（MERCHANT_PRIVATE）</option>
        </select>
      </div>
      <div class="field">
        <label>主张类型（Assertion）</label>
        <select v-model="assertion">
          <option v-for="(v, k) in ASSERTIONS" :key="k" :value="k">
            {{ v }} ({{ k }})
          </option>
        </select>
      </div>
    </div>

    <div
      v-if="uploadMode === 'file'"
      style="display: flex; flex-direction: column; gap: 10px"
    >
      <div class="field">
        <label>图片/PDF 备注说明（选填，支持自动抽取运单号）</label>
        <input
          v-model="fileCaption"
          placeholder="例如：开箱照片显示充电盒槽位为空，运单 SF52006177"
        />
      </div>
      <div
        :class="['dropzone', { dragover }]"
        @click="fileInput?.click()"
        @dragover.prevent="dragover = true"
        @dragleave="dragover = false"
        @drop.prevent="
          dragover = false;
          if ($event.dataTransfer?.files?.[0]) file = $event.dataTransfer.files[0];
        "
      >
        <CloudUpload :size="20" style="color: var(--muted)" />
        <strong style="font-size: 13px">
          {{
            file
              ? `已选择：${file.name}（${(file.size / 1024).toFixed(1)} KB）`
              : "点击或拖拽上传图片 / PDF 凭证"
          }}
        </strong>
        <span style="font-size: 12px; color: var(--muted)">
          支持 PNG、JPEG、WebP、PDF（最大 8 MB），自动提取 EXIF 元数据、金额与运单号
        </span>
        <input
          ref="fileInput"
          type="file"
          hidden
          accept="image/png,image/jpeg,image/webp,application/pdf"
          @change="file = $event.target.files?.[0] || null"
        />
      </div>
      <div style="display: flex; justify-content: flex-end">
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!file || busy"
          @click="submitFile"
        >
          上传原件并解析
        </button>
      </div>
    </div>

    <form
      v-else
      style="display: flex; flex-direction: column; gap: 10px"
      @submit.prevent="submitText"
    >
      <div class="field">
        <label>举证正文（自动抽取运单号与金额）</label>
        <textarea
          v-model="statementText"
          maxlength="8000"
          placeholder="例如：开箱照片显示充电盒槽位为空，面单运单号 SF52006177，实付 1299 元。"
        />
      </div>
      <div style="display: flex; justify-content: flex-end">
        <button
          type="submit"
          class="btn btn-primary"
          :disabled="!statementText.trim() || busy"
        >
          登记文本证据
        </button>
      </div>
    </form>
  </section>

  <section class="card card-pad">
    <div class="card-head">
      <h3 class="card-title">
        <FileText />
        已登记证据清单
        <span class="pill">{{ evidenceList.length }} 份</span>
      </h3>
      <button
        v-if="!dossier && scope === 'ADMIN_AUDIT'"
        type="button"
        class="btn btn-primary btn-sm"
        :disabled="busy || caseData.state !== 'EVIDENCE_COLLECTION'"
        @click="emit('freeze')"
      >
        冻结卷宗并并行核验
        <ArrowRight :size="13" />
      </button>
    </div>

    <div
      v-if="evidenceList.length === 0"
      style="font-size: 13px; color: var(--muted); padding: 8px 0"
    >
      当前视角下尚无已登记的证据材料。
    </div>
    <div v-else class="evidence-grid">
      <article
        v-for="ev in evidenceList"
        :id="`evidence-card-${ev.item?.id || ev.id}`"
        :key="ev.id"
        :class="[
          'evidence-card',
          { highlighted: highlightedEvidenceId && ev.item?.id === highlightedEvidenceId },
        ]"
      >
        <div class="actions-row" style="justify-content: space-between">
          <div class="actions-row" style="gap: 5px">
            <span
              :class="[
                'pill',
                ev.audience_scope === 'BUYER_PRIVATE' ? 'buyer' : 'merchant',
              ]"
            >
              {{ ev.audience_scope === "BUYER_PRIVATE" ? "买家私有" : "商家私有" }}
            </span>
            <span class="pill">{{ (ev.item?.kind || "file").toUpperCase() }}</span>
            <span class="pill info">
              {{ ASSERTIONS[ev.item?.assertion] || ev.item?.assertion }}
            </span>
          </div>
          <code style="font-size: 11px; color: var(--muted)">
            {{ ev.item?.id?.slice(0, 8) }}
          </code>
        </div>

        <img
          v-if="ev.item?.kind === 'image' && getEvidencePreviewUrl(caseData.id, ev, scope)"
          :src="getEvidencePreviewUrl(caseData.id, ev, scope)"
          :alt="ev.parsed?.text || '证据原图'"
          style="
            width: 100%;
            aspect-ratio: 16 / 10;
            object-fit: cover;
            border-radius: 7px;
            border: 1px solid var(--line);
          "
        />

        <p class="evidence-excerpt">
          {{ ev.parsed?.text || ev.parsed?.description || ev.parsed?.mime || "无文本摘要" }}
        </p>

        <div
          v-if="
            ev.item?.observed_tracking ||
            ev.item?.observed_amount != null ||
            (ev.item?.metadata_flags || []).length > 0
          "
          class="actions-row"
          style="gap: 5px"
        >
          <span v-if="ev.item?.observed_tracking" class="pill">
            识别运单 {{ ev.item.observed_tracking }}
          </span>
          <span v-if="ev.item?.observed_amount != null" class="pill">
            识别金额 {{ formatMoney(ev.item.observed_amount) }}
          </span>
          <span
            v-for="f in ev.item?.metadata_flags || []"
            :key="f"
            class="pill crimson"
          >
            <AlertTriangle :size="11" />
            {{ f }}
          </span>
        </div>

        <div style="display: flex; flex-direction: column; gap: 4px">
          <CopyHash label="RAW" :value="ev.raw_path" />
          <CopyHash label="RED" :value="ev.redacted_path" />
        </div>

        <JsonDisclosure
          title="展开完整解析结构"
          :data="{ ...ev.parsed, ...ev.item }"
        />
      </article>
    </div>
  </section>

  <template v-if="dossier">
    <section class="card card-pad">
      <div class="card-head">
        <h3 class="card-title">
          <GitBranch />
          LangGraph 三分支并行核验结果
        </h3>
        <button
          type="button"
          class="btn btn-sm"
          @click="emit('goTab', 2)"
        >
          查看冻结卷宗与裁决链
          <ArrowRight :size="13" />
        </button>
      </div>

      <div class="branches-grid">
        <div class="branch-card">
          <div class="card-head" style="margin-bottom: 0">
            <strong
              style="font-size: 13.5px; display: inline-flex; align-items: center; gap: 6px"
            >
              <Truck :size="15" />
              订单与物流核验
            </strong>
            <span
              :class="[
                'pill',
                dossier.branches?.logistics?.conflicts?.length
                  ? 'crimson'
                  : 'emerald',
              ]"
            >
              {{ dossier.branches?.logistics?.conflicts?.length || 0 }} 冲突
            </span>
          </div>
          <WeightDeltaBar
            :expected="dossier.order?.expected_weight_g"
            :shipped="dossier.order?.shipped_weight_g"
          />
          <ul class="branch-list">
            <li
              v-for="(f, i) in dossier.branches?.logistics?.facts || []"
              :key="`lf-${i}`"
            >
              <CheckCircle2
                :size="14"
                style="color: var(--good); flex-shrink: 0; margin-top: 2px"
              />
              <span>{{ f }}</span>
            </li>
            <li
              v-for="(f, i) in dossier.branches?.logistics?.conflicts || []"
              :key="`lc-${i}`"
              class="conflict"
            >
              <AlertTriangle :size="14" style="flex-shrink: 0; margin-top: 2px" />
              <span>{{ f }}</span>
            </li>
            <li
              v-for="(f, i) in dossier.branches?.logistics?.gaps || []"
              :key="`lg-${i}`"
              class="gap"
            >
              <Info :size="14" style="flex-shrink: 0; margin-top: 2px" />
              <span>{{ f }}</span>
            </li>
          </ul>
        </div>

        <div class="branch-card">
          <div class="card-head" style="margin-bottom: 0">
            <strong
              style="font-size: 13.5px; display: inline-flex; align-items: center; gap: 6px"
            >
              <FileWarning :size="15" />
              证据与元数据核验
            </strong>
            <span
              :class="[
                'pill',
                dossier.branches?.artifacts?.conflicts?.length
                  ? 'crimson'
                  : 'emerald',
              ]"
            >
              {{ dossier.branches?.artifacts?.conflicts?.length || 0 }} 冲突
            </span>
          </div>
          <ul class="branch-list">
            <li
              v-for="(f, i) in dossier.branches?.artifacts?.conflicts || []"
              :key="`ac-${i}`"
              class="conflict"
            >
              <AlertTriangle :size="14" style="flex-shrink: 0; margin-top: 2px" />
              <span>{{ f }}</span>
            </li>
            <li
              v-for="(f, i) in dossier.branches?.artifacts?.gaps || []"
              :key="`ag-${i}`"
              class="gap"
            >
              <Info :size="14" style="flex-shrink: 0; margin-top: 2px" />
              <span>{{ f }}</span>
            </li>
            <li
              v-for="(f, i) in dossier.branches?.artifacts?.facts || []"
              :key="`af-${i}`"
            >
              <CheckCircle2
                :size="14"
                style="color: var(--good); flex-shrink: 0; margin-top: 2px"
              />
              <span>{{ f }}</span>
            </li>
          </ul>
        </div>

        <div class="branch-card">
          <div class="card-head" style="margin-bottom: 0">
            <strong
              style="font-size: 13.5px; display: inline-flex; align-items: center; gap: 6px"
            >
              <BookOpen :size="15" />
              时间窗适用条款（RRF）
            </strong>
            <span class="pill info">as_of {{ dossier.as_of }}</span>
          </div>
          <ul class="branch-list">
            <li
              v-for="[clauseId, clauseText] in Object.entries(
                dossier.branches?.policy?.clauses || {},
              )"
              :key="clauseId"
              style="flex-direction: column; gap: 4px"
            >
              <code
                style="font-weight: 650; color: var(--buyer); font-size: 11.5px"
              >
                {{ clauseId }}
              </code>
              <span>{{ clauseText }}</span>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <section class="card">
      <div class="card-pad" style="padding-bottom: 12px">
        <div class="card-head" style="margin-bottom: 0">
          <h3 class="card-title">
            <FileSearch />
            事实与冲突矩阵（Fact Matrix）
          </h3>
          <div class="actions-row">
            <span class="pill crimson">
              {{ dossier.matrix?.conflicts?.length || 0 }} 项冲突
            </span>
            <span class="pill amber">
              {{ dossier.matrix?.gaps?.length || 0 }} 项缺口
            </span>
            <span class="pill">
              {{ dossier.matrix?.facts?.length || 0 }} 项已核实事实
            </span>
          </div>
        </div>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th style="width: 90px">类别</th>
              <th>核验结论</th>
              <th style="width: 170px">关联证据编号</th>
              <th style="width: 220px">引用生效条款</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, idx) in dossier.matrix?.rows || []" :key="idx">
              <td>
                <span
                  :class="[
                    'pill',
                    row.kind === 'conflicts'
                      ? 'crimson'
                      : row.kind === 'gaps'
                        ? 'amber'
                        : '',
                  ]"
                >
                  {{ kindLabel(row.kind) }}
                </span>
              </td>
              <td :style="{ fontWeight: row.kind === 'conflicts' ? 600 : 400 }">
                {{ row.fact }}
              </td>
              <td>
                <div class="actions-row" style="gap: 4px">
                  <template v-if="(row.evidence_refs || []).length > 0">
                    <button
                      v-for="refId in row.evidence_refs"
                      :key="refId"
                      type="button"
                      class="citation-btn"
                      title="点击定位对应证据原件卡片"
                      @click="emit('jumpToEvidence', refId)"
                    >
                      ↗ {{ refId.slice(0, 8) }}
                    </button>
                  </template>
                  <span v-else style="color: var(--muted); font-size: 12px">
                    订单快照
                  </span>
                </div>
              </td>
              <td>
                <div class="actions-row" style="gap: 4px">
                  <button
                    v-for="cid in row.policy_clause_refs || []"
                    :key="cid"
                    type="button"
                    class="citation-btn policy"
                    title="点击前往条款库查看生效全文"
                    @click="emit('jumpToPolicy', cid)"
                  >
                    § {{ cid }}
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>
