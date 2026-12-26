<script setup>
import { computed } from "vue";
import {
  Scale,
  Inbox,
  FileCheck2,
  BookOpen,
  Wrench,
  Activity,
  X,
  PanelLeft,
  ChevronRight,
  RefreshCw,
  ShieldCheck,
  LogOut,
  Headset,
  SlidersHorizontal,
} from "lucide-vue-next";
import { STATE_META, caseNumber } from "../lib/constants";

const ALL_NAV_ITEMS = [
  { id: "cases", label: "待审案件队列", auditLabel: "案件队列", icon: Inbox, auditOnly: false },
  { id: "workspace", label: "一屏裁决台", auditLabel: "案件审理台（工程）", icon: FileCheck2, auditOnly: false },
  { id: "policies", label: "平台规则库", auditLabel: "条款库 · RRF", icon: BookOpen, auditOnly: false },
  { id: "mcp", label: "MCP 工具沙盒", auditLabel: "MCP 工具沙盒", icon: Wrench, auditOnly: true },
  { id: "observability", label: "路由与系统监控", auditLabel: "路由与系统监控", icon: Activity, auditOnly: true },
];

const props = defineProps({
  view: { type: String, required: true },
  cases: { type: Array, default: () => [] },
  activeCase: { type: Object, default: null },
  policyCount: { type: Number, default: 0 },
  health: { type: Object, default: null },
  busy: { type: Boolean, default: false },
  demoMode: { type: Boolean, default: false },
  auditMode: { type: Boolean, default: false },
  hasToken: { type: Boolean, default: false },
  mobileOpen: { type: Boolean, default: false },
});

const emit = defineEmits([
  "navigate",
  "selectCase",
  "toggleDemo",
  "toggleAuditMode",
  "logout",
  "update:mobileOpen",
]);

const pendingReviewCount = computed(
  () =>
    props.cases.filter(
      (item) => item.state === "HUMAN_REVIEW" && item.status === "VERIFIED",
    ).length,
);

const navItems = computed(() =>
  props.auditMode
    ? ALL_NAV_ITEMS
    : ALL_NAV_ITEMS.filter((item) => !item.auditOnly),
);

const recentCases = computed(() => props.cases.slice(0, 5));
const currentNav = computed(
  () => ALL_NAV_ITEMS.find((n) => n.id === props.view) || ALL_NAV_ITEMS[0],
);
const healthy = computed(() => props.health?.status === "ok");

function badgeFor(item) {
  if (item.id === "cases") {
    return {
      text:
        pendingReviewCount.value > 0
          ? `${pendingReviewCount.value} 待裁`
          : String(props.cases.length),
      tone: pendingReviewCount.value > 0 ? "warn" : "",
    };
  }
  if (item.id === "workspace" && props.activeCase) {
    return { text: caseNumber(props.activeCase.id), tone: "" };
  }
  if (item.id === "policies" && props.policyCount > 0) {
    return { text: String(props.policyCount), tone: "" };
  }
  if (item.id === "observability" && props.health) {
    return { text: healthy.value ? "OK" : "异常", tone: "" };
  }
  return null;
}

function caseTone(state) {
  return (STATE_META[state] || { tone: "slate", label: state }).tone;
}

function caseLabel(state) {
  return (STATE_META[state] || { tone: "slate", label: state }).label;
}
</script>

<template>
  <div class="shell">
    <aside :class="['sidebar', { open: mobileOpen }]">
      <div class="sidebar-brand">
        <span class="brand-mark">
          <Scale :size="15" :stroke-width="2.1" />
        </span>
        <div class="brand-text">
          <strong>ArbitraFlow</strong>
          <span>{{ auditMode ? "AI Audit Lens" : "平台售后仲裁工作台" }}</span>
        </div>
        <button
          type="button"
          class="btn-icon mobile-only"
          aria-label="关闭侧栏"
          @click="emit('update:mobileOpen', false)"
        >
          <X />
        </button>
      </div>

      <div class="sidebar-body">
        <nav class="nav-section" aria-label="主导航">
          <div class="nav-section-label">
            <span>{{ auditMode ? "工程审计模块" : "仲裁业务模块" }}</span>
          </div>
          <button
            v-for="item in navItems"
            :key="item.id"
            type="button"
            :class="['nav-item', { active: view === item.id }]"
            @click="
              emit('navigate', item.id);
              emit('update:mobileOpen', false);
            "
          >
            <component :is="item.icon" />
            <span class="nav-item-label">
              {{ auditMode ? item.auditLabel : item.label }}
            </span>
            <span
              v-if="badgeFor(item)"
              :class="['nav-badge', badgeFor(item).tone]"
            >
              {{ badgeFor(item).text }}
            </span>
          </button>
        </nav>

        <div class="nav-section">
          <div class="nav-section-label">
            <span>最近审理案件</span>
            <span class="mono">{{ cases.length }}</span>
          </div>
          <div
            v-if="recentCases.length === 0"
            style="padding: 8px 10px; font-size: 12px; color: var(--muted)"
          >
            暂无待处理争议
          </div>
          <button
            v-for="item in recentCases"
            v-else
            :key="item.id"
            type="button"
            :class="[
              'recent-case-btn',
              { active: view === 'workspace' && activeCase?.id === item.id },
            ]"
            @click="
              emit('selectCase', item.id);
              emit('update:mobileOpen', false);
            "
          >
            <div class="recent-case-top">
              <code>{{ caseNumber(item.id) }}</code>
              <span
                :class="['state-dot', caseTone(item.state)]"
                :title="caseLabel(item.state)"
              />
            </div>
            <div class="recent-case-title">{{ item.snapshot?.title }}</div>
          </button>
        </div>
      </div>

      <footer class="sidebar-footer">
        <div class="avatar">{{ auditMode ? "审" : "二" }}</div>
        <div class="footer-meta">
          <strong>{{ auditMode ? "技术审计视角" : "平台仲裁小二" }}</strong>
          <small>
            <span :class="['state-dot', healthy ? 'emerald' : 'amber']" />
            {{
              demoMode
                ? "离线体验示例运行中"
                : healthy
                  ? auditMode
                    ? `服务在线 · ${health.components?.llm_mode || "ready"}`
                    : "审理系统运行正常"
                  : "正在连接服务"
            }}
          </small>
        </div>
        <button
          v-if="hasToken"
          type="button"
          class="btn-icon"
          title="退出管理员令牌"
          @click="emit('logout')"
        >
          <LogOut :size="15" />
        </button>
      </footer>
    </aside>

    <div class="main-pane">
      <header class="topbar">
        <button
          type="button"
          class="btn-icon mobile-only"
          aria-label="打开菜单"
          @click="emit('update:mobileOpen', true)"
        >
          <PanelLeft />
        </button>

        <div class="breadcrumb">
          <button
            type="button"
            class="breadcrumb-link"
            @click="emit('navigate', 'cases')"
          >
            ArbitraFlow
          </button>
          <ChevronRight :size="14" />
          <template v-if="view === 'workspace' && activeCase">
            <button
              type="button"
              class="breadcrumb-link"
              @click="emit('navigate', 'cases')"
            >
              {{ auditMode ? "案件队列" : "待审案件队列" }}
            </button>
            <ChevronRight :size="14" />
            <code class="breadcrumb-current">{{ caseNumber(activeCase.id) }}</code>
          </template>
          <span v-else class="breadcrumb-current">
            {{ auditMode ? currentNav.auditLabel : currentNav.label }}
          </span>
        </div>

        <span class="spacer" />

        <div class="mode-toggle" role="group" aria-label="视图模式切换">
          <button
            type="button"
            :class="['mode-toggle-btn', { active: !auditMode }]"
            title="真实客服仲裁小二一屏对照裁决视图（零技术术语）"
            @click="auditMode && emit('toggleAuditMode', false)"
          >
            <Headset :size="13" />
            客服审理视图
          </button>
          <button
            type="button"
            :class="['mode-toggle-btn', { active: auditMode, audit: auditMode }]"
            title="展开多域隔离、LinUCB 路由、零 Token 护栏、MCP 沙盒与 Outbox/OTel 工程透视"
            @click="!auditMode && emit('toggleAuditMode', true)"
          >
            <SlidersHorizontal :size="13" />
            技术审计透视
          </button>
        </div>

        <button
          type="button"
          :class="['btn', 'btn-sm', { 'btn-warn': demoMode }]"
          :title="
            demoMode
              ? '当前处于零后端离线体验示例模式，点击切回真实后端 API'
              : '无需配置 LLM Key 或后端服务，一键体验完整仲裁与隔离流程'
          "
          @click="emit('toggleDemo')"
        >
          {{ demoMode ? "退出离线示例" : "体验示例（免后端）" }}
        </button>

        <span v-if="busy" class="topbar-chip busy">
          <RefreshCw :size="13" />
          正在处理
        </span>
        <span v-else-if="auditMode" class="topbar-chip live">
          <ShieldCheck :size="13" />
          {{ demoMode ? "离线审计模式" : "可见域隔离已启用" }}
        </span>
      </header>

      <slot />
    </div>
  </div>
</template>
