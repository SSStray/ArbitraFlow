import React, { useEffect, useMemo, useState } from "react";
import {
  BookOpen,
  Search,
  Plus,
  Calendar,
  RefreshCw,
  History,
  CheckCircle2,
} from "lucide-react";
import { listPolicies, searchPolicies, upsertPolicy } from "../api/client";
import { todayIso } from "../lib/constants";
import { Modal, EmptyState } from "../components/UiPrimitives";

const SAMPLE_QUERIES = [
  "电子产品缺配件 称重偏差",
  "生鲜水果腐坏发霉 冰袋化冻",
  "虚假签收 未收到货",
  "超时未答复 冻结材料",
];

export function PoliciesPage({ initialFilter = "", onNotify, onCountChange }) {
  const [activeOnly, setActiveOnly] = useState(false);
  const [corpus, setCorpus] = useState([]);
  const [loading, setLoading] = useState(false);
  const [filterText, setFilterText] = useState(initialFilter);

  useEffect(() => {
    if (initialFilter) {
      setFilterText(initialFilter);
      setActiveOnly(false);
    }
  }, [initialFilter]);

  // RRF search state
  const [query, setQuery] = useState("电子产品缺配件 称重偏差");
  const [asOf, setAsOf] = useState(todayIso());
  const [topK, setTopK] = useState(4);
  const [results, setResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [lastSearchMeta, setLastSearchMeta] = useState(null);

  // Upsert modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    id: "",
    category: "general",
    effective_date: todayIso(),
    end_date: "",
    text: "",
  });

  async function loadCorpus(onlyActive = activeOnly) {
    setLoading(true);
    try {
      const items = await listPolicies({ activeOnly: onlyActive });
      setCorpus(items || []);
      if (!onlyActive) {
        const activeCount = (items || []).filter(
          (c) => !c.end_date || c.end_date > todayIso(),
        ).length;
        onCountChange?.(activeCount);
      } else {
        onCountChange?.((items || []).length);
      }
    } catch (err) {
      onNotify({ text: err.message, error: true });
    } finally {
      setLoading(false);
    }
  }

  async function runSearch(nextQ = query, nextAsOf = asOf, nextK = topK) {
    if (!nextQ.trim()) return;
    setSearching(true);
    try {
      const matched = await searchPolicies({
        q: nextQ.trim(),
        asOf: nextAsOf,
        k: nextK,
      });
      setResults(matched || []);
      setLastSearchMeta({ q: nextQ.trim(), asOf: nextAsOf, k: nextK });
    } catch (err) {
      onNotify({ text: err.message, error: true });
    } finally {
      setSearching(false);
    }
  }

  useEffect(() => {
    loadCorpus(activeOnly);
  }, [activeOnly]);

  useEffect(() => {
    runSearch("电子产品缺配件 称重偏差", todayIso(), 4);
  }, []);

  async function handleSavePolicy(e) {
    e.preventDefault();
    if (!form.id.trim() || !form.text.trim()) return;
    setSaving(true);
    try {
      await upsertPolicy({
        id: form.id.trim(),
        category: form.category.trim() || "general",
        effective_date: form.effective_date,
        end_date: form.end_date ? form.end_date : null,
        text: form.text.trim(),
      });
      onNotify({ text: `条款 ${form.id.trim()} 已写入 pgvector / RRF 索引` });
      setModalOpen(false);
      setForm({
        id: "",
        category: "general",
        effective_date: todayIso(),
        end_date: "",
        text: "",
      });
      await loadCorpus(activeOnly);
      if (query.trim()) await runSearch();
    } catch (err) {
      onNotify({ text: err.message, error: true });
    } finally {
      setSaving(false);
    }
  }

  const filteredCorpus = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return corpus;
    return corpus.filter(
      (c) =>
        c.id.toLowerCase().includes(q) ||
        c.text.toLowerCase().includes(q) ||
        (c.category || "").toLowerCase().includes(q),
    );
  }, [corpus, filterText]);

  const today = todayIso();

  return (
    <div className="page-scroll">
      <div className="page-container">
        <div className="page-header">
          <div>
            <div className="page-eyebrow">Versioned Policy RAG · BM25 + Vector RRF</div>
            <h1>条款知识库与时间窗 RRF 混合检索</h1>
            <p>
              验证按 <code>as_of</code> 生效时间窗过滤的混合检索行为，确保过期旧版条款绝不被误选，支持热更新版本化条款。
            </p>
          </div>
          <div className="actions-row">
            <button
              type="button"
              className="btn"
              onClick={() => loadCorpus(activeOnly)}
              disabled={loading}
            >
              <RefreshCw />
              刷新条款
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => setModalOpen(true)}
            >
              <Plus />
              新增 / 更新条款
            </button>
          </div>
        </div>

        {/* Interactive RRF Time-Window Retrieval Studio */}
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <Search />
              时间窗 RRF 混合检索实验台
            </h3>
            <div className="actions-row">
              <button
                type="button"
                className={`btn btn-sm ${asOf === today ? "btn-primary" : ""}`}
                onClick={() => {
                  setAsOf(today);
                  runSearch(query, today, topK);
                }}
              >
                <CheckCircle2 size={13} />
                当前日期（验证现行 v2）
              </button>
              <button
                type="button"
                className={`btn btn-sm ${asOf === "2024-06-01" ? "btn-warn" : ""}`}
                onClick={() => {
                  setAsOf("2024-06-01");
                  runSearch(query, "2024-06-01", topK);
                }}
              >
                <History size={13} />
                回溯 2024-06-01（验证历史 v1）
              </button>
            </div>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              runSearch();
            }}
            style={{
              display: "grid",
              gridTemplateColumns: "minmax(0, 1fr) 170px 100px auto",
              gap: 10,
              alignItems: "end",
              marginBottom: 10,
            }}
          >
            <div className="field">
              <label htmlFor="rrf-query">检索争议关键词或描述</label>
              <input
                id="rrf-query"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="输入争议事实，例如：无线耳机缺件、包裹重量偏差…"
              />
            </div>
            <div className="field">
              <label htmlFor="rrf-date">生效基准日（as_of）</label>
              <input
                id="rrf-date"
                type="date"
                value={asOf}
                onChange={(e) => setAsOf(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="rrf-k">Top-K</label>
              <select
                id="rrf-k"
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
              >
                <option value={4}>Top 4</option>
                <option value={6}>Top 6</option>
                <option value={10}>Top 10</option>
              </select>
            </div>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={searching || !query.trim()}
            >
              <Search size={14} />
              {searching ? "检索中…" : "执行 RRF 检索"}
            </button>
          </form>

          <div className="actions-row" style={{ marginBottom: 14, gap: 6 }}>
            <span style={{ fontSize: 11.5, color: "var(--muted)" }}>示例检索：</span>
            {SAMPLE_QUERIES.map((sq) => (
              <button
                key={sq}
                type="button"
                className="pill"
                style={{ cursor: "pointer" }}
                onClick={() => {
                  setQuery(sq);
                  runSearch(sq, asOf, topK);
                }}
              >
                {sq}
              </button>
            ))}
          </div>

          {lastSearchMeta && (
            <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 10 }}>
              基准日 <code style={{ color: "var(--ink)" }}>{lastSearchMeta.asOf}</code>{" "}
              命中 Top-{results.length} 条有效条款：
            </div>
          )}

          {results.length === 0 ? (
            <div style={{ fontSize: 13, color: "var(--muted)", padding: "8px 0" }}>
              该时间窗下无匹配的生效条款。
            </div>
          ) : (
            <div className="evidence-grid">
              {results.map((item, idx) => {
                const expiredNow = Boolean(item.end_date && item.end_date <= today);
                return (
                  <article key={item.id} className="evidence-card">
                    <div className="actions-row" style={{ justifyContent: "space-between" }}>
                      <div className="actions-row" style={{ gap: 6 }}>
                        <span className="pill dark">#{idx + 1}</span>
                        <code style={{ fontWeight: 650, fontSize: 12.5 }}>{item.id}</code>
                      </div>
                      <span className={`pill ${expiredNow ? "amber" : "emerald"}`}>
                        {expiredNow ? "历史旧版" : "现行生效"}
                      </span>
                    </div>
                    <p className="evidence-excerpt">{item.text}</p>
                    <div className="kv-row" style={{ fontSize: 11.5 }}>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 4 }}>
                        <Calendar size={12} />
                        生效窗口
                      </span>
                      <code className="mono">
                        {item.effective_date} → {item.end_date || "持续有效"}
                      </code>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>

        {/* Full Versioned Policy Repository Table */}
        <section className="card">
          <div className="toolbar">
            <div className="seg-tabs">
              <button
                type="button"
                className={`seg-tab ${!activeOnly ? "active" : ""}`}
                onClick={() => setActiveOnly(false)}
              >
                全部版本（含历史失效）
              </button>
              <button
                type="button"
                className={`seg-tab ${activeOnly ? "active" : ""}`}
                onClick={() => setActiveOnly(true)}
              >
                仅当前生效条款
              </button>
            </div>

            <div className="search-box">
              <Search />
              <input
                type="search"
                value={filterText}
                onChange={(e) => setFilterText(e.target.value)}
                placeholder="筛选条款编号或正文…"
                aria-label="筛选条款"
              />
            </div>
          </div>

          {filteredCorpus.length === 0 ? (
            <div style={{ padding: 20 }}>
              <EmptyState
                icon={BookOpen}
                title="没有符合条件的条款"
                description="尝试切换版本筛选或清空关键词。"
              />
            </div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 150 }}>条款 ID</th>
                    <th style={{ width: 110 }}>分类</th>
                    <th>条款正文</th>
                    <th style={{ width: 210 }}>生效时间窗</th>
                    <th style={{ width: 110 }}>当前状态</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredCorpus.map((c) => {
                    const isExpired = Boolean(c.end_date && c.end_date <= today);
                    const isFuture = c.effective_date > today;
                    return (
                      <tr key={c.id}>
                        <td>
                          <code style={{ fontWeight: 650 }}>{c.id}</code>
                        </td>
                        <td>
                          <span className="pill">{c.category || "general"}</span>
                        </td>
                        <td style={{ lineHeight: 1.55 }}>{c.text}</td>
                        <td className="mono" style={{ fontSize: 12, color: "var(--muted)" }}>
                          {c.effective_date} → {c.end_date || "∞"}
                        </td>
                        <td>
                          <span
                            className={`pill ${
                              isExpired ? "amber" : isFuture ? "info" : "emerald"
                            }`}
                          >
                            {isExpired ? "已过期" : isFuture ? "待生效" : "生效中"}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <Modal
          open={modalOpen}
          onClose={() => setModalOpen(false)}
          title="新增 / 更新版本化政策条款"
          subtitle="提交后写入条款索引（支持设置生效与失效日期，用于时间窗过滤）。"
          footer={
            <>
              <button type="button" className="btn" onClick={() => setModalOpen(false)}>
                取消
              </button>
              <button
                type="submit"
                form="policy-upsert-form"
                className="btn btn-primary"
                disabled={saving}
              >
                {saving ? "写入中…" : "保存并建立索引"}
              </button>
            </>
          }
        >
          <form id="policy-upsert-form" onSubmit={handleSavePolicy} className="form-grid">
            <div className="field">
              <label htmlFor="pol-id">条款 ID *</label>
              <input
                id="pol-id"
                required
                value={form.id}
                onChange={(e) => setForm({ ...form, id: e.target.value })}
                placeholder="例如：CUSTOM-BATTERY-v2"
              />
            </div>
            <div className="field">
              <label htmlFor="pol-cat">适用分类</label>
              <input
                id="pol-cat"
                value={form.category}
                onChange={(e) => setForm({ ...form, category: e.target.value })}
                placeholder="electronics / fresh / general"
              />
            </div>
            <div className="field">
              <label htmlFor="pol-eff">生效日期 *</label>
              <input
                id="pol-eff"
                type="date"
                required
                value={form.effective_date}
                onChange={(e) => setForm({ ...form, effective_date: e.target.value })}
              />
            </div>
            <div className="field">
              <label htmlFor="pol-end">失效日期（留空表示持续有效）</label>
              <input
                id="pol-end"
                type="date"
                value={form.end_date}
                onChange={(e) => setForm({ ...form, end_date: e.target.value })}
              />
            </div>
            <div className="field full">
              <label htmlFor="pol-text">条款正文 *</label>
              <textarea
                id="pol-text"
                required
                value={form.text}
                onChange={(e) => setForm({ ...form, text: e.target.value })}
                placeholder="输入完整规则条文，系统将同步生成 BM25 与向量索引…"
              />
            </div>
          </form>
        </Modal>
      </div>
    </div>
  );
}
