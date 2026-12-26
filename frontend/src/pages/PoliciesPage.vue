<script setup>
import { computed, onMounted, reactive, ref, watch } from "vue";
import {
  BookOpen,
  Search,
  Plus,
  Calendar,
  RefreshCw,
  History,
  CheckCircle2,
} from "lucide-vue-next";
import { listPolicies, searchPolicies, upsertPolicy } from "../api/client";
import { todayIso } from "../lib/constants";
import ModalDialog from "../components/ui/ModalDialog.vue";
import EmptyState from "../components/ui/EmptyState.vue";

const SAMPLE_QUERIES = [
  "电子产品缺配件 称重偏差",
  "生鲜水果腐坏发霉 冰袋化冻",
  "虚假签收 未收到货",
  "超时未答复 冻结材料",
];

const props = defineProps({
  initialFilter: { type: String, default: "" },
});

const emit = defineEmits(["notify", "countChange"]);

const activeOnly = ref(false);
const corpus = ref([]);
const loading = ref(false);
const filterText = ref(props.initialFilter);

const query = ref("电子产品缺配件 称重偏差");
const asOf = ref(todayIso());
const topK = ref(4);
const results = ref([]);
const searching = ref(false);
const lastSearchMeta = ref(null);

const modalOpen = ref(false);
const saving = ref(false);
const form = reactive({
  id: "",
  category: "general",
  effective_date: todayIso(),
  end_date: "",
  text: "",
});

const today = todayIso();

watch(
  () => props.initialFilter,
  (val) => {
    if (val) {
      filterText.value = val;
      activeOnly.value = false;
    }
  },
);

async function loadCorpus(onlyActive = activeOnly.value) {
  loading.value = true;
  try {
    const items = await listPolicies({ activeOnly: onlyActive });
    corpus.value = items || [];
    if (!onlyActive) {
      const activeCount = (items || []).filter(
        (c) => !c.end_date || c.end_date > todayIso(),
      ).length;
      emit("countChange", activeCount);
    } else {
      emit("countChange", (items || []).length);
    }
  } catch (err) {
    emit("notify", { text: err.message, error: true });
  } finally {
    loading.value = false;
  }
}

async function runSearch(
  nextQ = query.value,
  nextAsOf = asOf.value,
  nextK = topK.value,
) {
  if (!nextQ.trim()) return;
  searching.value = true;
  try {
    const matched = await searchPolicies({
      q: nextQ.trim(),
      asOf: nextAsOf,
      k: Number(nextK),
    });
    results.value = matched || [];
    lastSearchMeta.value = { q: nextQ.trim(), asOf: nextAsOf, k: Number(nextK) };
  } catch (err) {
    emit("notify", { text: err.message, error: true });
  } finally {
    searching.value = false;
  }
}

watch(activeOnly, (val) => loadCorpus(val));

onMounted(() => {
  loadCorpus(activeOnly.value);
  runSearch("电子产品缺配件 称重偏差", todayIso(), 4);
});

async function handleSavePolicy() {
  if (!form.id.trim() || !form.text.trim()) return;
  saving.value = true;
  try {
    await upsertPolicy({
      id: form.id.trim(),
      category: form.category.trim() || "general",
      effective_date: form.effective_date,
      end_date: form.end_date ? form.end_date : null,
      text: form.text.trim(),
    });
    emit("notify", { text: `条款 ${form.id.trim()} 已写入 pgvector / RRF 索引` });
    modalOpen.value = false;
    Object.assign(form, {
      id: "",
      category: "general",
      effective_date: todayIso(),
      end_date: "",
      text: "",
    });
    await loadCorpus(activeOnly.value);
    if (query.value.trim()) await runSearch();
  } catch (err) {
    emit("notify", { text: err.message, error: true });
  } finally {
    saving.value = false;
  }
}

const filteredCorpus = computed(() => {
  const q = filterText.value.trim().toLowerCase();
  if (!q) return corpus.value;
  return corpus.value.filter(
    (c) =>
      c.id.toLowerCase().includes(q) ||
      c.text.toLowerCase().includes(q) ||
      (c.category || "").toLowerCase().includes(q),
  );
});
</script>

<template>
  <div class="page-scroll">
    <div class="page-container">
      <div class="page-header">
        <div>
          <div class="page-eyebrow">Versioned Policy RAG · BM25 + Vector RRF</div>
          <h1>平台规则库与生效时间窗检索</h1>
          <p>
            按 <code>as_of</code> 生效时间窗检索当前有效规则，确保过期旧版规则绝不被误选，支持热更新版本化条款。
          </p>
        </div>
        <div class="actions-row">
          <button
            type="button"
            class="btn"
            :disabled="loading"
            @click="loadCorpus(activeOnly)"
          >
            <RefreshCw />
            刷新条款
          </button>
          <button
            type="button"
            class="btn btn-primary"
            @click="modalOpen = true"
          >
            <Plus />
            新增 / 更新规则
          </button>
        </div>
      </div>

      <section class="card card-pad">
        <div class="card-head">
          <h3 class="card-title">
            <Search />
            时间窗规则混合检索实验台
          </h3>
          <div class="actions-row">
            <button
              type="button"
              :class="['btn', 'btn-sm', { 'btn-primary': asOf === today }]"
              @click="
                asOf = today;
                runSearch(query, today, topK);
              "
            >
              <CheckCircle2 :size="13" />
              当前日期（验证现行 v2）
            </button>
            <button
              type="button"
              :class="['btn', 'btn-sm', { 'btn-warn': asOf === '2024-06-01' }]"
              @click="
                asOf = '2024-06-01';
                runSearch(query, '2024-06-01', topK);
              "
            >
              <History :size="13" />
              回溯 2024-06-01（验证历史 v1）
            </button>
          </div>
        </div>

        <form
          style="
            display: grid;
            grid-template-columns: minmax(0, 1fr) 170px 100px auto;
            gap: 10px;
            align-items: end;
            margin-bottom: 10px;
          "
          @submit.prevent="runSearch()"
        >
          <div class="field">
            <label for="rrf-query">检索争议关键词或描述</label>
            <input
              id="rrf-query"
              v-model="query"
              placeholder="输入争议事实，例如：无线耳机缺件、包裹重量偏差…"
            />
          </div>
          <div class="field">
            <label for="rrf-date">生效基准日（as_of）</label>
            <input id="rrf-date" v-model="asOf" type="date" />
          </div>
          <div class="field">
            <label for="rrf-k">Top-K</label>
            <select id="rrf-k" v-model.number="topK">
              <option :value="4">Top 4</option>
              <option :value="6">Top 6</option>
              <option :value="10">Top 10</option>
            </select>
          </div>
          <button
            type="submit"
            class="btn btn-primary"
            :disabled="searching || !query.trim()"
          >
            <Search :size="14" />
            {{ searching ? "检索中…" : "执行规则检索" }}
          </button>
        </form>

        <div class="actions-row" style="margin-bottom: 14px; gap: 6px">
          <span style="font-size: 11.5px; color: var(--muted)">示例检索：</span>
          <button
            v-for="sq in SAMPLE_QUERIES"
            :key="sq"
            type="button"
            class="pill"
            style="cursor: pointer"
            @click="
              query = sq;
              runSearch(sq, asOf, topK);
            "
          >
            {{ sq }}
          </button>
        </div>

        <div
          v-if="lastSearchMeta"
          style="font-size: 12px; color: var(--muted); margin-bottom: 10px"
        >
          基准日 <code style="color: var(--ink)">{{ lastSearchMeta.asOf }}</code> 命中
          Top-{{ results.length }} 条有效规则：
        </div>

        <div
          v-if="results.length === 0"
          style="font-size: 13px; color: var(--muted); padding: 8px 0"
        >
          该时间窗下无匹配的生效规则。
        </div>
        <div v-else class="evidence-grid">
          <article
            v-for="(item, idx) in results"
            :key="item.id"
            class="evidence-card"
          >
            <div class="actions-row" style="justify-content: space-between">
              <div class="actions-row" style="gap: 6px">
                <span class="pill dark">#{{ idx + 1 }}</span>
                <code style="font-weight: 650; font-size: 12.5px">{{ item.id }}</code>
              </div>
              <span
                :class="[
                  'pill',
                  item.end_date && item.end_date <= today ? 'amber' : 'emerald',
                ]"
              >
                {{ item.end_date && item.end_date <= today ? "历史旧版" : "现行生效" }}
              </span>
            </div>
            <p class="evidence-excerpt">{{ item.text }}</p>
            <div class="kv-row" style="font-size: 11.5px">
              <span style="display: inline-flex; align-items: center; gap: 4px">
                <Calendar :size="12" />
                生效窗口
              </span>
              <code class="mono">
                {{ item.effective_date }} → {{ item.end_date || "持续有效" }}
              </code>
            </div>
          </article>
        </div>
      </section>

      <section class="card">
        <div class="toolbar">
          <div class="seg-tabs">
            <button
              type="button"
              :class="['seg-tab', { active: !activeOnly }]"
              @click="activeOnly = false"
            >
              全部版本（含历史失效）
            </button>
            <button
              type="button"
              :class="['seg-tab', { active: activeOnly }]"
              @click="activeOnly = true"
            >
              仅当前生效条款
            </button>
          </div>

          <div class="search-box">
            <Search />
            <input
              v-model="filterText"
              type="search"
              placeholder="筛选条款编号或正文…"
              aria-label="筛选条款"
            />
          </div>
        </div>

        <div v-if="filteredCorpus.length === 0" style="padding: 20px">
          <EmptyState
            :icon="BookOpen"
            title="没有符合条件的条款"
            description="尝试切换版本筛选或清空关键词。"
          />
        </div>
        <div v-else class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th style="width: 150px">条款 ID</th>
                <th style="width: 110px">分类</th>
                <th>条款正文</th>
                <th style="width: 210px">生效时间窗</th>
                <th style="width: 110px">当前状态</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="c in filteredCorpus" :key="c.id">
                <td>
                  <code style="font-weight: 650">{{ c.id }}</code>
                </td>
                <td>
                  <span class="pill">{{ c.category || "general" }}</span>
                </td>
                <td style="line-height: 1.55">{{ c.text }}</td>
                <td class="mono" style="font-size: 12px; color: var(--muted)">
                  {{ c.effective_date }} → {{ c.end_date || "∞" }}
                </td>
                <td>
                  <span
                    :class="[
                      'pill',
                      c.end_date && c.end_date <= today
                        ? 'amber'
                        : c.effective_date > today
                          ? 'info'
                          : 'emerald',
                    ]"
                  >
                    {{
                      c.end_date && c.end_date <= today
                        ? "已过期"
                        : c.effective_date > today
                          ? "待生效"
                          : "生效中"
                    }}
                  </span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <ModalDialog
        :open="modalOpen"
        title="新增 / 更新版本化政策条款"
        subtitle="提交后写入条款索引（支持设置生效与失效日期，用于时间窗过滤）。"
        @close="modalOpen = false"
      >
        <form
          id="policy-upsert-form"
          class="form-grid"
          @submit.prevent="handleSavePolicy"
        >
          <div class="field">
            <label for="pol-id">条款 ID *</label>
            <input
              id="pol-id"
              v-model="form.id"
              required
              placeholder="例如：CUSTOM-BATTERY-v2"
            />
          </div>
          <div class="field">
            <label for="pol-cat">适用分类</label>
            <input
              id="pol-cat"
              v-model="form.category"
              placeholder="electronics / fresh / general"
            />
          </div>
          <div class="field">
            <label for="pol-eff">生效日期 *</label>
            <input id="pol-eff" v-model="form.effective_date" type="date" required />
          </div>
          <div class="field">
            <label for="pol-end">失效日期（留空表示持续有效）</label>
            <input id="pol-end" v-model="form.end_date" type="date" />
          </div>
          <div class="field full">
            <label for="pol-text">条款正文 *</label>
            <textarea
              id="pol-text"
              v-model="form.text"
              required
              placeholder="输入完整规则条文，系统将同步生成 BM25 与向量索引…"
            />
          </div>
        </form>
        <template #footer>
          <button type="button" class="btn" @click="modalOpen = false">取消</button>
          <button
            type="submit"
            form="policy-upsert-form"
            class="btn btn-primary"
            :disabled="saving"
          >
            {{ saving ? "写入中…" : "保存并建立索引" }}
          </button>
        </template>
      </ModalDialog>
    </div>
  </div>
</template>
