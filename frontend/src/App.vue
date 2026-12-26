<script setup>
import { onMounted, ref, watch } from "vue";
import { Scale, LockKeyhole } from "lucide-vue-next";
import {
  listCases,
  createCase,
  seedDemoCase,
  getCase,
  updateCaseSnapshot,
  cancelCase,
  sendTurn,
  uploadEvidenceFile,
  uploadEvidenceText,
  freezeCase,
  freezeCaseOnTimeout,
  adjudicateCase,
  submitReview,
  expireApproval,
  executeSettlement,
  compensateSettlement,
  getCaseTraces,
  getBanditMetrics,
  getHealth,
  getOutboxStatus,
  replayOutbox,
  listPolicies,
  getAuthToken,
  setAuthToken,
  clearAuthToken,
  isDemoMode,
  setDemoMode,
  resetDemoStore,
} from "./api/client";
import AppShell from "./components/AppShell.vue";
import CreateCaseModal from "./components/CreateCaseModal.vue";
import ToastBanner from "./components/ui/ToastBanner.vue";
import CasesQueuePage from "./pages/CasesQueuePage.vue";
import CaseWorkspacePage from "./pages/CaseWorkspacePage.vue";
import PoliciesPage from "./pages/PoliciesPage.vue";
import McpSandboxPage from "./pages/McpSandboxPage.vue";
import ObservabilityPage from "./pages/ObservabilityPage.vue";

const view = ref("cases");
const cases = ref([]);
const activeCase = ref(null);
const traces = ref([]);
const scope = ref("ADMIN_AUDIT");
const workspaceTab = ref(0);
const uploadRole = ref("BUYER");
const policyJumpFilter = ref("");

const bandit = ref(null);
const health = ref(null);
const outbox = ref(null);
const policyCount = ref(0);

const demo = ref(isDemoMode());
const auditMode = ref(false);
const busy = ref(false);
const notice = ref(null);
const loginRequired = ref(false);
const loginTokenInput = ref("");
const mobileOpen = ref(false);
const modalState = ref({ open: false, mode: "create" });

let activeId = null;
let noticeTimer = null;

function notify(payload) {
  notice.value = payload;
  if (noticeTimer) clearTimeout(noticeTimer);
  if (payload) {
    noticeTimer = setTimeout(() => {
      notice.value = null;
    }, 4200);
  }
}

async function refreshTelemetry() {
  try {
    const [h, b, p, ob] = await Promise.all([
      getHealth().catch(() => null),
      getBanditMetrics().catch(() => null),
      listPolicies({ activeOnly: true }).catch(() => null),
      getOutboxStatus().catch(() => null),
    ]);
    if (h) health.value = h;
    if (b) bandit.value = b;
    if (Array.isArray(p)) policyCount.value = p.length;
    if (ob) outbox.value = ob;
  } catch {
    // background telemetry stays silent
  }
}

async function loadCaseDetail(
  cid,
  nextScope = "ADMIN_AUDIT",
  { switchView = false, resetTab = false } = {},
) {
  activeId = cid;
  if (switchView) view.value = "workspace";
  if (resetTab) workspaceTab.value = 0;
  try {
    const [detail, spanRows] = await Promise.all([
      getCase(cid, nextScope),
      nextScope === "ADMIN_AUDIT"
        ? getCaseTraces(cid).catch(() => [])
        : Promise.resolve([]),
    ]);
    if (activeId !== cid) return;
    activeCase.value = detail;
    traces.value = spanRows || [];
    if (nextScope === "ADMIN_AUDIT") {
      const exists = cases.value.some((row) => row.id === cid);
      if (!exists) cases.value = [detail, ...cases.value];
      else {
        cases.value = cases.value.map((row) =>
          row.id === cid ? { ...row, ...detail } : row,
        );
      }
    }
  } catch (err) {
    notify({ text: err.message, error: true });
  }
}

async function loadAll() {
  busy.value = true;
  try {
    const rows = await listCases();
    loginRequired.value = false;
    cases.value = rows || [];
    await refreshTelemetry();
    if (activeId && rows?.some((r) => r.id === activeId)) {
      await loadCaseDetail(activeId, scope.value);
    } else if (rows?.length) {
      activeId = rows[0].id;
      const detail = await getCase(rows[0].id, "ADMIN_AUDIT");
      const spanRows = await getCaseTraces(rows[0].id).catch(() => []);
      activeCase.value = detail;
      traces.value = spanRows || [];
    } else {
      activeId = null;
      activeCase.value = null;
      traces.value = [];
    }
  } catch (err) {
    if (err.status === 401 || err.status === 403) {
      loginRequired.value = true;
    } else {
      notify({
        text: `${err.message}（可点击右上角「体验示例（免后端）」离线演示）`,
        error: true,
      });
    }
  } finally {
    busy.value = false;
  }
}

onMounted(loadAll);
watch(demo, () => loadAll());

function handleToggleDemo() {
  const next = !demo.value;
  if (next) resetDemoStore();
  setDemoMode(next);
  activeId = null;
  scope.value = "ADMIN_AUDIT";
  view.value = "cases";
  demo.value = next;
  notify({
    text: next
      ? "已切换至零后端离线体验示例模式（含 2 份预置争议案与高清图文举证）"
      : "已切回实时后端 API 模式",
  });
}

function handleToggleAuditMode(nextAudit) {
  auditMode.value = nextAudit;
  if (!nextAudit && (view.value === "mcp" || view.value === "observability")) {
    view.value = "cases";
  }
  if (!nextAudit && scope.value !== "ADMIN_AUDIT" && activeCase.value?.id) {
    scope.value = "ADMIN_AUDIT";
    loadCaseDetail(activeCase.value.id, "ADMIN_AUDIT");
  }
  notify({
    text: nextAudit
      ? "已开启「技术审计透视」：展开多域隔离、LinUCB 路由、零 Token 护栏、MCP 沙盒与 Outbox/OTel 工程视图"
      : "已切回「客服审理视图」：零技术术语一屏对照裁决工作台",
  });
}

async function handleSelectCase(cid) {
  scope.value = "ADMIN_AUDIT";
  if (activeCase.value?.id === cid) {
    view.value = "workspace";
    workspaceTab.value = 0;
    loadCaseDetail(cid, "ADMIN_AUDIT").catch(() => {});
    return;
  }
  await loadCaseDetail(cid, "ADMIN_AUDIT", { switchView: true, resetTab: true });
}

async function handleChangeScope(nextScope) {
  scope.value = nextScope;
  if (nextScope === "BUYER_PRIVATE") uploadRole.value = "BUYER";
  if (nextScope === "MERCHANT_PRIVATE") uploadRole.value = "MERCHANT";
  if (activeCase.value?.id) {
    await loadCaseDetail(activeCase.value.id, nextScope);
  }
}

async function handleSeedDemo() {
  busy.value = true;
  try {
    const created = await seedDemoCase();
    cases.value = [created, ...cases.value];
    scope.value = "ADMIN_AUDIT";
    await loadCaseDetail(created.id, "ADMIN_AUDIT", {
      switchView: true,
      resetTab: true,
    });
    await refreshTelemetry();
    notify({ text: "已载入含协商破裂记录与高清图文凭证的演示案，已进入一屏裁决台" });
  } catch (err) {
    notify({ text: err.message, error: true });
  } finally {
    busy.value = false;
  }
}

async function handleCreateOrEditSubmit({ order, initiator }) {
  busy.value = true;
  try {
    if (modalState.value.mode === "edit" && activeCase.value) {
      await updateCaseSnapshot(
        activeCase.value.id,
        order,
        activeCase.value.fencing_token,
      );
      await loadCaseDetail(activeCase.value.id, scope.value);
      notify({ text: "订单快照已更新" });
    } else {
      const created = await createCase(order, initiator);
      cases.value = [created, ...cases.value];
      scope.value = "ADMIN_AUDIT";
      await loadCaseDetail(created.id, "ADMIN_AUDIT", {
        switchView: true,
        resetTab: true,
      });
      notify({ text: "新仲裁工单已创建并进入一屏裁决台" });
    }
    modalState.value = { open: false, mode: "create" };
    await refreshTelemetry();
  } catch (err) {
    notify({ text: err.message, error: true });
  } finally {
    busy.value = false;
  }
}

async function handleReplayOutbox() {
  busy.value = true;
  try {
    const res = await replayOutbox();
    await refreshTelemetry();
    notify({
      text: `Outbox 重放完成：本次投递 ${res?.replayed ?? 0} 条事件（Broker: ${res?.broker_status || "ok"}）`,
    });
  } catch (err) {
    notify({ text: err.message, error: true });
  } finally {
    busy.value = false;
  }
}

async function handleVerifyAndAdjudicate() {
  if (!activeCase.value) return;
  busy.value = true;
  try {
    if (activeCase.value.state === "EVIDENCE_COLLECTION") {
      await freezeCase(activeCase.value.id);
    }
    await adjudicateCase(activeCase.value.id);
    await loadCaseDetail(activeCase.value.id, scope.value);
    await refreshTelemetry();
    notify({ text: "已完成客观核验并生成 AI 判责建议，请确认定责与双边告知书" });
  } catch (err) {
    notify({ text: err.message, error: true });
  } finally {
    busy.value = false;
  }
}

async function runCaseAction(fn, successMessage, nextTab = null) {
  if (!activeCase.value) return;
  busy.value = true;
  try {
    const res = await fn(activeCase.value.id);
    await loadCaseDetail(activeCase.value.id, scope.value);
    await refreshTelemetry();
    if (nextTab !== null) workspaceTab.value = nextTab;
    if (successMessage) {
      const text =
        typeof successMessage === "function"
          ? successMessage(res)
          : successMessage;
      notify({ text });
    }
  } catch (err) {
    notify({ text: err.message, error: true });
  } finally {
    busy.value = false;
  }
}

function handleLoginSubmit() {
  setAuthToken(loginTokenInput.value);
  loadAll();
}

function handleLogout() {
  clearAuthToken();
  loginRequired.value = true;
}

function handleCancelCase() {
  if (!window.confirm("确认撤销并取消当前案件？取消后不可恢复。")) return;
  runCaseAction((cid) => cancelCase(cid), "案件已取消");
}
</script>

<template>
  <div v-if="loginRequired && !demo" class="login-shell">
    <div class="card login-card">
      <div style="display: flex; align-items: center; gap: 10px">
        <span class="brand-mark">
          <Scale :size="16" />
        </span>
        <div>
          <strong style="font-size: 16px">ArbitraFlow</strong>
          <div style="font-size: 12px; color: var(--muted)">
            履约争端审理平台 · 审核员身份认证
          </div>
        </div>
      </div>

      <p
        style="margin: 0; font-size: 13px; color: var(--muted); line-height: 1.55"
      >
        后端已开启管理员令牌鉴权，请输入管理员 Bearer Token 登录，或免登录直接进入离线体验示例。
      </p>

      <form
        style="display: flex; flex-direction: column; gap: 12px"
        @submit.prevent="handleLoginSubmit"
      >
        <div class="field">
          <label for="admin-token">管理员令牌</label>
          <input
            id="admin-token"
            v-model="loginTokenInput"
            type="password"
            required
            placeholder="输入管理员 Bearer Token"
            autofocus
          />
        </div>
        <button type="submit" class="btn btn-primary" :disabled="busy">
          <LockKeyhole :size="14" />
          {{ busy ? "验证中…" : "登录审理工作台" }}
        </button>
        <button type="button" class="btn" @click="handleToggleDemo">
          直接进入离线体验示例（免登录）
        </button>
      </form>
    </div>
    <ToastBanner :notice="notice" @dismiss="notice = null" />
  </div>

  <template v-else>
    <AppShell
      :view="view"
      :cases="cases"
      :active-case="activeCase"
      :policy-count="policyCount"
      :health="health"
      :busy="busy"
      :demo-mode="demo"
      :audit-mode="auditMode"
      :has-token="Boolean(getAuthToken()) && !demo"
      v-model:mobile-open="mobileOpen"
      @navigate="
        if ($event !== 'policies') policyJumpFilter = '';
        view = $event;
      "
      @select-case="handleSelectCase"
      @toggle-demo="handleToggleDemo"
      @toggle-audit-mode="handleToggleAuditMode"
      @logout="handleLogout"
    >
      <CasesQueuePage
        v-if="view === 'cases'"
        :cases="cases"
        :bandit="bandit"
        :audit-mode="auditMode"
        :busy="busy"
        @refresh="loadAll"
        @open-create="modalState = { open: true, mode: 'create' }"
        @seed-demo="handleSeedDemo"
        @select-case="handleSelectCase"
      />

      <CaseWorkspacePage
        v-else-if="view === 'workspace'"
        :case-data="activeCase"
        :traces="traces"
        :scope="scope"
        :audit-mode="auditMode"
        :active-tab="workspaceTab"
        v-model:upload-role="uploadRole"
        :busy="busy"
        @change-scope="handleChangeScope"
        @change-tab="workspaceTab = $event"
        @back-to-queue="view = 'cases'"
        @edit-snapshot="modalState = { open: true, mode: 'edit' }"
        @send-turn="
          runCaseAction((cid) => sendTurn(cid, $event.role, $event.text))
        "
        @upload-file="
          runCaseAction(
            (cid) =>
              uploadEvidenceFile(
                cid,
                $event.role,
                $event.assertion,
                $event.file,
                $event.caption || '',
              ),
            '证据文件已存证并完成元数据解析',
          )
        "
        @upload-text="
          runCaseAction(
            (cid) =>
              uploadEvidenceText(cid, $event.role, $event.assertion, $event.text),
            '文本证据已登记入库',
          )
        "
        @freeze="
          runCaseAction(
            (cid) => freezeCase(cid),
            '卷宗已冻结并完成三分支并行核验',
            1,
          )
        "
        @freeze-timeout="
          runCaseAction(
            (cid) => freezeCaseOnTimeout(cid),
            '已按相对方超时策略强制冻结卷宗',
            2,
          )
        "
        @verify-and-adjudicate="handleVerifyAndAdjudicate"
        @adjudicate="
          runCaseAction(
            (cid) => adjudicateCase(cid),
            '裁决链与零 Token 校验已完成',
            2,
          )
        "
        @review="
          runCaseAction(
            (cid) => submitReview(cid, $event.body, $event.idemKey),
            '判责决定已确认并锁定，可发起原路退款',
          )
        "
        @expire-approval="
          runCaseAction(
            (cid) => expireApproval(cid),
            '审批已超时回退至待重审状态',
          )
        "
        @execute="
          runCaseAction(
            (cid) => executeSettlement(cid, $event.body, $event.idemKey),
            (res) => `已原路发起退款，资金回执单号 #${res?.action_id ?? '—'}`,
          )
        "
        @compensate="
          runCaseAction(
            (cid) => compensateSettlement(cid, $event.body, $event.idemKey),
            (res) =>
              `已完成财务冲正回滚（冲正单 #${res?.action_id ?? '—'}），案件已关闭`,
          )
        "
        @cancel-case="handleCancelCase"
        @jump-to-policy="
          policyJumpFilter = $event;
          view = 'policies';
        "
      />

      <PoliciesPage
        v-else-if="view === 'policies'"
        :key="demo ? 'demo-policies' : 'live-policies'"
        :initial-filter="policyJumpFilter"
        @notify="notify"
        @count-change="policyCount = $event"
      />

      <McpSandboxPage
        v-else-if="view === 'mcp'"
        :key="demo ? 'demo-mcp' : 'live-mcp'"
        :cases="cases"
        :active-case-id="activeCase?.id || ''"
        @notify="notify"
      />

      <ObservabilityPage
        v-else-if="view === 'observability'"
        :cases="cases"
        :bandit="bandit"
        :health="health"
        :outbox="outbox"
        :busy="busy"
        @refresh="loadAll"
        @replay-outbox="handleReplayOutbox"
        @select-case="handleSelectCase"
      />
    </AppShell>

    <CreateCaseModal
      :open="modalState.open"
      :mode="modalState.mode"
      :initial-order="modalState.mode === 'edit' ? activeCase?.snapshot : null"
      :initial-initiator="
        modalState.mode === 'edit' ? activeCase?.initiator : 'BUYER'
      "
      :busy="busy"
      @close="modalState = { open: false, mode: 'create' }"
      @submit="handleCreateOrEditSubmit"
    />

    <ToastBanner :notice="notice" @dismiss="notice = null" />
  </template>
</template>
