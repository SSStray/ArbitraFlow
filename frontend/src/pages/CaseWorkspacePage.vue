<script setup>
import { computed, ref } from "vue";
import {
  Check,
  Eye,
  MessagesSquare,
  FileSearch,
  Workflow,
  Stamp,
  LockKeyhole,
  ArrowLeft,
} from "lucide-vue-next";
import { STAGES, STAGE_NAMES, SCOPES, caseNumber } from "../lib/constants";
import StatusPill from "../components/ui/StatusPill.vue";
import EmptyState from "../components/ui/EmptyState.vue";
import CaseInspectorRail from "../components/CaseInspectorRail.vue";
import TelemetryDrawer from "../components/TelemetryDrawer.vue";
import AgentDiagnosticsBar from "../components/AgentDiagnosticsBar.vue";
import ArbitratorDeskView from "../components/ArbitratorDeskView.vue";
import AuditRoomsTab from "../components/AuditRoomsTab.vue";
import AuditEvidenceVerifyTab from "../components/AuditEvidenceVerifyTab.vue";
import AuditAdjudicationTab from "../components/AuditAdjudicationTab.vue";
import AuditReviewExecuteTab from "../components/AuditReviewExecuteTab.vue";

const WORKSPACE_TABS = [
  { id: 0, label: "双边隔离接待室", icon: MessagesSquare },
  { id: 1, label: "证据与三分支核验", icon: FileSearch },
  { id: 2, label: "冻结卷宗与裁决链", icon: Workflow },
  { id: 3, label: "人工终审与执行", icon: Stamp },
];

const props = defineProps({
  caseData: { type: Object, default: null },
  traces: { type: Array, default: () => [] },
  scope: { type: String, default: "ADMIN_AUDIT" },
  auditMode: { type: Boolean, default: false },
  activeTab: { type: Number, default: 0 },
  uploadRole: { type: String, default: "BUYER" },
  busy: { type: Boolean, default: false },
});

const emit = defineEmits([
  "changeScope",
  "changeTab",
  "update:uploadRole",
  "backToQueue",
  "editSnapshot",
  "sendTurn",
  "uploadFile",
  "uploadText",
  "freeze",
  "freezeTimeout",
  "verifyAndAdjudicate",
  "adjudicate",
  "review",
  "expireApproval",
  "execute",
  "compensate",
  "cancelCase",
  "jumpToPolicy",
]);

const highlightedEvidenceId = ref(null);

const currentStep = computed(() =>
  props.caseData ? STAGES.indexOf(props.caseData.state) : -1,
);
const scopeMeta = computed(
  () => SCOPES.find((s) => s.id === props.scope) || SCOPES[0],
);

function handleJumpToEvidence(evidenceId) {
  highlightedEvidenceId.value = evidenceId;
  emit("changeTab", 1);
  setTimeout(() => {
    if (highlightedEvidenceId.value === evidenceId) {
      highlightedEvidenceId.value = null;
    }
  }, 3200);
}

function tabCount(id) {
  if (!props.caseData) return null;
  if (id === 1) return (props.caseData.evidence || []).length;
  if (id === 2 && props.caseData.chain?.length) return props.caseData.chain.length;
  if (id === 3 && props.caseData.actions?.length) return props.caseData.actions.length;
  return null;
}

function isStageDone(idx) {
  return currentStep.value >= 0 && (idx < currentStep.value || currentStep.value === 5);
}

function isStageCurrent(idx) {
  return idx === currentStep.value && currentStep.value !== 5;
}
</script>

<template>
  <div v-if="!caseData" class="page-scroll">
    <div class="page-container">
      <EmptyState
        title="未选择审理案件"
        description="请先从案件队列选择一条协商破裂升级的争议单，进入一屏对照裁决台。"
      >
        <template #action>
          <button
            type="button"
            class="btn btn-primary"
            @click="emit('backToQueue')"
          >
            <ArrowLeft :size="14" />
            返回案件队列
          </button>
        </template>
      </EmptyState>
    </div>
  </div>

  <!-- Default Mode: Customer-Service One-Screen Arbitrator Comparison Desk -->
  <ArbitratorDeskView
    v-else-if="!auditMode"
    :case-data="caseData"
    :busy="busy"
    @edit-snapshot="emit('editSnapshot')"
    @cancel-case="emit('cancelCase')"
    @send-turn="emit('sendTurn', $event)"
    @upload-file="emit('uploadFile', $event)"
    @upload-text="emit('uploadText', $event)"
    @freeze-timeout="emit('freezeTimeout')"
    @verify-and-adjudicate="emit('verifyAndAdjudicate')"
    @adjudicate="emit('adjudicate')"
    @review="emit('review', $event)"
    @expire-approval="emit('expireApproval')"
    @execute="emit('execute', $event)"
    @compensate="emit('compensate', $event)"
    @jump-to-policy="emit('jumpToPolicy', $event)"
  />

  <!-- Audit Lens Mode: Full Engineering Governance & Observability Workbench -->
  <div v-else class="workspace-shell">
    <section class="case-header-bar">
      <div class="case-header-top">
        <div class="case-title-group">
          <div class="case-title-line">
            <code style="font-size: 12.5px; color: var(--muted); font-weight: 600">
              {{ caseNumber(caseData.id) }}
            </code>
            <h1>{{ caseData.snapshot?.title }}</h1>
            <StatusPill :state="caseData.state" />
          </div>
          <p class="case-subtitle">{{ caseData.snapshot?.issue }}</p>
        </div>

        <div class="scope-switcher" role="group" aria-label="参与方可见域切换">
          <button
            v-for="item in SCOPES"
            :key="item.id"
            type="button"
            :class="['scope-btn', { active: scope === item.id }]"
            :title="item.desc"
            @click="emit('changeScope', item.id)"
          >
            <Eye v-if="item.id === 'ADMIN_AUDIT'" />
            <LockKeyhole v-else />
            {{ item.label }}
          </button>
        </div>
      </div>

      <div class="stage-bar" aria-label="6 阶段确定性状态机进度">
        <div
          v-for="(stageName, idx) in STAGE_NAMES"
          :key="stageName"
          :class="[
            'stage-step',
            { done: isStageDone(idx), current: isStageCurrent(idx) },
          ]"
        >
          <span class="stage-num">
            <Check v-if="isStageDone(idx)" :size="11" />
            <template v-else>{{ idx + 1 }}</template>
          </span>
          <span>{{ stageName }}</span>
        </div>
      </div>
    </section>

    <AgentDiagnosticsBar
      v-if="scope === 'ADMIN_AUDIT'"
      :case-data="caseData"
      :traces="traces"
    />

    <nav class="workspace-tabs" aria-label="审理工作区标签">
      <button
        v-for="t in WORKSPACE_TABS"
        :key="t.id"
        type="button"
        :class="['ws-tab', { active: activeTab === t.id }]"
        @click="emit('changeTab', t.id)"
      >
        <component :is="t.icon" />
        <span>{{ t.label }}</span>
        <span v-if="tabCount(t.id) !== null" class="seg-count">
          {{ tabCount(t.id) }}
        </span>
      </button>
    </nav>

    <div class="workspace-body">
      <div class="workspace-main">
        <div v-if="scope !== 'ADMIN_AUDIT'" class="scope-banner">
          <div class="scope-banner-left">
            <LockKeyhole :size="15" />
            <span>
              <strong>可见域隔离实时模拟（{{ scopeMeta.short }}）：</strong>
              {{ scopeMeta.desc }}（服务端当前仅返回
              {{ (caseData.messages || []).length }} 条消息与
              {{ (caseData.evidence || []).length }} 份证据）
            </span>
          </div>
          <button
            type="button"
            class="btn btn-sm"
            @click="emit('changeScope', 'ADMIN_AUDIT')"
          >
            切回管理员全景
          </button>
        </div>

        <AuditRoomsTab
          v-if="activeTab === 0"
          :case-data="caseData"
          :scope="scope"
          :busy="busy"
          @send-turn="emit('sendTurn', $event)"
          @jump-evidence="
            emit('update:uploadRole', $event);
            emit('changeTab', 1);
          "
        />

        <AuditEvidenceVerifyTab
          v-else-if="activeTab === 1"
          :case-data="caseData"
          :scope="scope"
          :upload-role="uploadRole"
          :busy="busy"
          :highlighted-evidence-id="highlightedEvidenceId"
          @update:upload-role="emit('update:uploadRole', $event)"
          @upload-file="emit('uploadFile', $event)"
          @upload-text="emit('uploadText', $event)"
          @freeze="emit('freeze')"
          @go-tab="emit('changeTab', $event)"
          @jump-to-evidence="handleJumpToEvidence"
          @jump-to-policy="emit('jumpToPolicy', $event)"
        />

        <AuditAdjudicationTab
          v-else-if="activeTab === 2"
          :case-data="caseData"
          :scope="scope"
          :busy="busy"
          @freeze="emit('freeze')"
          @adjudicate="emit('adjudicate')"
          @go-tab="emit('changeTab', $event)"
          @jump-to-evidence="handleJumpToEvidence"
          @jump-to-policy="emit('jumpToPolicy', $event)"
        />

        <AuditReviewExecuteTab
          v-else
          :case-data="caseData"
          :scope="scope"
          :busy="busy"
          @review="emit('review', $event)"
          @expire-approval="emit('expireApproval')"
          @execute="emit('execute', $event)"
          @compensate="emit('compensate', $event)"
          @go-tab="emit('changeTab', $event)"
        />
      </div>

      <CaseInspectorRail
        :case-data="caseData"
        :scope="scope"
        :busy="busy"
        @edit-snapshot="emit('editSnapshot')"
        @freeze="emit('freeze')"
        @freeze-timeout="emit('freezeTimeout')"
        @adjudicate="emit('adjudicate')"
        @expire-approval="emit('expireApproval')"
        @cancel-case="emit('cancelCase')"
      />
    </div>

    <TelemetryDrawer
      :case-id="caseData.id"
      :scope="scope"
      :traces="traces"
    />
  </div>
</template>
