import React, { useEffect, useRef, useState } from "react";
import {
  ShoppingBag,
  Store,
  LockKeyhole,
  Scale,
  Paperclip,
  Send,
  CloudUpload,
  FileText,
  ArrowRight,
  GitBranch,
  FileSearch,
  AlertTriangle,
  CheckCircle2,
  Workflow,
  ShieldCheck,
  Stamp,
  ReceiptText,
  RotateCcw,
  Undo2,
  BookOpen,
  Truck,
  FileWarning,
  Info,
} from "lucide-react";
import {
  STAGES,
  ROLE_NAMES,
  ASSERTIONS,
  BANDIT_FEATURES,
  VERIFIER_GUARDRAILS,
  DECISIONS,
  formatMoney,
  formatTime,
  formatDateTime,
  calcRefundLimit,
} from "../lib/constants";
import {
  CopyHash,
  JsonDisclosure,
  WeightDeltaBar,
  EmptyState,
} from "./UiPrimitives";

const QUICK_PROMPTS = {
  BUYER: [
    "刚拆封检查，包裹内缺少关键配件且重量明显偏轻，申请退还差价。",
    "已上传开箱照片与运单信息，希望尽快核实物流称重并给出处理方案。",
  ],
  MERCHANT: [
    "仓库复核出库监控和装箱单均为完整套装，请核对快递揽收与派送重量。",
    "已补充出库单据与物流底单，主张商品发运完好，不同意无依据全额退款。",
  ],
};

function PrivateRoom({ role, caseData, busy, onSendTurn, onJumpEvidence }) {
  const [text, setText] = useState("");
  const scrollRef = useRef(null);
  const scope = `${role}_PRIVATE`;
  const isBuyer = role === "BUYER";
  const label = ROLE_NAMES[role];
  const messages = (caseData.messages || []).filter(
    (m) => m.audience_scope === scope,
  );
  const locked =
    !STAGES.slice(0, 3).includes(caseData.state) ||
    (caseData.state === STAGES[0] && role !== caseData.initiator);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages.length]);

  async function handleSubmit(e) {
    e.preventDefault();
    if (!text.trim() || locked || busy) return;
    const ok = await onSendTurn(role, text.trim());
    if (ok) setText("");
  }

  return (
    <section className={`card room-card ${isBuyer ? "buyer" : "merchant"}`}>
      <header className="room-head">
        <span className="room-icon">
          {isBuyer ? <ShoppingBag size={16} /> : <Store size={16} />}
        </span>
        <div style={{ flex: 1, minWidth: 0 }}>
          <h3>{label}私有接待室</h3>
          <code>{scope}</code>
        </div>
        <span className={`pill ${isBuyer ? "buyer" : "merchant"}`}>
          <LockKeyhole size={11} />
          仅{label}可见
        </span>
      </header>

      <div className="room-messages" ref={scrollRef}>
        {messages.length === 0 ? (
          <div style={{ margin: "auto", textAlign: "center", color: "var(--muted)", fontSize: 13 }}>
            {locked && caseData.state === STAGES[0]
              ? `等待发起方（${ROLE_NAMES[caseData.initiator]}）先提交首轮陈述`
              : `等待${label}发送事实陈述`}
          </div>
        ) : (
          messages.map((m) => {
            const isBot = m.sender === "ASSISTANT";
            return (
              <div key={m.id} className={`msg-item ${isBot ? "bot" : "party"}`}>
                <div className="msg-meta">
                  {isBot && <Scale size={11} />}
                  <span>{isBot ? "隔离接待 Agent" : label}</span>
                  <time className="mono">{formatTime(m.created_at)}</time>
                </div>
                <div className="msg-bubble">{m.text}</div>
              </div>
            );
          })
        )}
      </div>

      {!locked && (
        <div
          style={{
            display: "flex",
            gap: 6,
            padding: "6px 12px 0",
            background: "var(--surface)",
            overflowX: "auto",
          }}
        >
          {QUICK_PROMPTS[role].map((sample, idx) => (
            <button
              key={idx}
              type="button"
              className="pill"
              style={{
                cursor: "pointer",
                fontSize: 11,
                borderStyle: "dashed",
              }}
              onClick={() => setText(sample)}
              title={sample}
            >
              快捷话术 {idx + 1}
            </button>
          ))}
        </div>
      )}

      <form className="room-composer" onSubmit={handleSubmit}>
        <button
          type="button"
          className="btn-icon"
          title={`去上传${label}证据`}
          disabled={locked}
          onClick={() => onJumpEvidence(role)}
        >
          <Paperclip />
        </button>
        <input
          aria-label={`${label}私聊输入`}
          value={text}
          maxLength={4000}
          disabled={locked || busy}
          onChange={(e) => setText(e.target.value)}
          placeholder={
            locked ? "当前阶段已锁定该方对话" : `以${label}身份发送私密陈述…`
          }
        />
        <button
          type="submit"
          className="btn btn-primary btn-sm"
          disabled={!text.trim() || locked || busy}
          aria-label={`发送${label}消息`}
        >
          <Send size={13} />
          发送
        </button>
      </form>
    </section>
  );
}

export function RoomsView({ caseData, scope, busy, onSendTurn, onJumpEvidence }) {
  const showBuyer = scope === "ADMIN_AUDIT" || scope === "BUYER_PRIVATE";
  const showMerchant = scope === "ADMIN_AUDIT" || scope === "MERCHANT_PRIVATE";

  if (scope === "SHARED_FROZEN") {
    return (
      <EmptyState
        icon={LockKeyhole}
        title="共享卷宗域（SHARED_FROZEN）已物理屏蔽双方私聊"
        description="默认拒绝策略生效：在共享卷宗视角下，服务端返回 0 条买家/商家未公开私聊记录，仅暴露经过脱敏核验的共享事实与冻结快照。"
      />
    );
  }

  return (
    <div className="rooms-grid">
      {showBuyer ? (
        <PrivateRoom
          role="BUYER"
          caseData={caseData}
          busy={busy}
          onSendTurn={onSendTurn}
          onJumpEvidence={onJumpEvidence}
        />
      ) : (
        <div className="isolated-placeholder">
          <LockKeyhole size={26} />
          <strong style={{ color: "var(--ink)" }}>买家私有域（BUYER_PRIVATE）已隔离</strong>
          <span style={{ fontSize: 12.5, maxWidth: 300 }}>
            当前以商家可见域调用服务端 API，买家私聊与举证材料已被 ContextLens 物理过滤。
          </span>
        </div>
      )}

      {showMerchant ? (
        <PrivateRoom
          role="MERCHANT"
          caseData={caseData}
          busy={busy}
          onSendTurn={onSendTurn}
          onJumpEvidence={onJumpEvidence}
        />
      ) : (
        <div className="isolated-placeholder">
          <LockKeyhole size={26} />
          <strong style={{ color: "var(--ink)" }}>商家私有域（MERCHANT_PRIVATE）已隔离</strong>
          <span style={{ fontSize: 12.5, maxWidth: 300 }}>
            当前以买家可见域调用服务端 API，商家私聊与出库底单已被 ContextLens 物理过滤。
          </span>
        </div>
      )}
    </div>
  );
}

export function EvidenceAndVerifyView({
  caseData,
  scope,
  uploadRole,
  setUploadRole,
  busy,
  highlightedEvidenceId,
  onUploadFile,
  onUploadText,
  onFreeze,
  onGoTab,
  onJumpToEvidence,
  onJumpToPolicy,
}) {
  const [uploadMode, setUploadMode] = useState("file");
  const [assertion, setAssertion] = useState("shortage");
  const [file, setFile] = useState(null);
  const [statementText, setStatementText] = useState("");
  const [dragover, setDragover] = useState(false);
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (!highlightedEvidenceId) return;
    const el = document.getElementById(`evidence-card-${highlightedEvidenceId}`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [highlightedEvidenceId]);

  const openForUpload =
    STAGES.slice(0, 3).includes(caseData.state) &&
    (scope === "ADMIN_AUDIT" || scope === `${uploadRole}_PRIVATE`);
  const dossier = caseData.dossier?.payload;
  const evidenceList = caseData.evidence || [];

  async function submitFile() {
    if (!file || busy) return;
    const ok = await onUploadFile(uploadRole, assertion, file);
    if (ok) {
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  }

  async function submitText(e) {
    e.preventDefault();
    if (!statementText.trim() || busy) return;
    const ok = await onUploadText(uploadRole, assertion, statementText.trim());
    if (ok) setStatementText("");
  }

  return (
    <>
      {openForUpload && (
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <CloudUpload />
              提交举证材料（MinIO 原件存证 + 自动脱敏解析）
            </h3>
            <div className="seg-tabs">
              <button
                type="button"
                className={`seg-tab ${uploadMode === "file" ? "active" : ""}`}
                onClick={() => setUploadMode("file")}
              >
                图片 / PDF 文件
              </button>
              <button
                type="button"
                className={`seg-tab ${uploadMode === "text" ? "active" : ""}`}
                onClick={() => setUploadMode("text")}
              >
                文本陈述 / 单号证据
              </button>
            </div>
          </div>

          <div className="form-grid" style={{ marginBottom: 12 }}>
            <div className="field">
              <label>举证可见域</label>
              <select
                value={uploadRole}
                onChange={(e) => setUploadRole(e.target.value)}
                disabled={scope !== "ADMIN_AUDIT"}
              >
                <option value="BUYER">买家私有（BUYER_PRIVATE）</option>
                <option value="MERCHANT">商家私有（MERCHANT_PRIVATE）</option>
              </select>
            </div>
            <div className="field">
              <label>主张类型（Assertion）</label>
              <select
                value={assertion}
                onChange={(e) => setAssertion(e.target.value)}
              >
                {Object.entries(ASSERTIONS).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v} ({k})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {uploadMode === "file" ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div
                className={`dropzone ${dragover ? "dragover" : ""}`}
                onClick={() => fileInputRef.current?.click()}
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragover(true);
                }}
                onDragLeave={() => setDragover(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragover(false);
                  if (e.dataTransfer.files?.[0]) {
                    setFile(e.dataTransfer.files[0]);
                  }
                }}
              >
                <CloudUpload size={20} style={{ color: "var(--muted)" }} />
                <strong style={{ fontSize: 13 }}>
                  {file ? `已选择：${file.name}（${(file.size / 1024).toFixed(1)} KB）` : "点击或拖拽上传图片 / PDF 凭证"}
                </strong>
                <span style={{ fontSize: 12, color: "var(--muted)" }}>
                  支持 PNG、JPEG、WebP、PDF（最大 8 MB），自动提取 EXIF 元数据、金额与运单号
                </span>
                <input
                  ref={fileInputRef}
                  type="file"
                  hidden
                  accept="image/png,image/jpeg,image/webp,application/pdf"
                  onChange={(e) => setFile(e.target.files?.[0] || null)}
                />
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={!file || busy}
                  onClick={submitFile}
                >
                  上传原件并解析
                </button>
              </div>
            </div>
          ) : (
            <form onSubmit={submitText} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <div className="field">
                <label>举证正文（自动抽取运单号与金额）</label>
                <textarea
                  value={statementText}
                  maxLength={8000}
                  onChange={(e) => setStatementText(e.target.value)}
                  placeholder="例如：开箱照片显示充电盒槽位为空，面单运单号 SF52006177，实付 1299 元。"
                />
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end" }}>
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={!statementText.trim() || busy}
                >
                  登记文本证据
                </button>
              </div>
            </form>
          )}
        </section>
      )}

      <section className="card card-pad">
        <div className="card-head">
          <h3 className="card-title">
            <FileText />
            已登记证据清单
            <span className="pill">{evidenceList.length} 份</span>
          </h3>
          {!dossier && scope === "ADMIN_AUDIT" && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busy || caseData.state !== "EVIDENCE_COLLECTION"}
              onClick={onFreeze}
            >
              冻结卷宗并并行核验
              <ArrowRight size={13} />
            </button>
          )}
        </div>

        {evidenceList.length === 0 ? (
          <div style={{ fontSize: 13, color: "var(--muted)", padding: "8px 0" }}>
            当前视角下尚无已登记的证据材料。
          </div>
        ) : (
          <div className="evidence-grid">
            {evidenceList.map((ev) => {
              const isBuyer = ev.audience_scope === "BUYER_PRIVATE";
              const flags = ev.item?.metadata_flags || [];
              const isHighlighted =
                highlightedEvidenceId && ev.item?.id === highlightedEvidenceId;
              return (
                <article
                  key={ev.id}
                  id={`evidence-card-${ev.item?.id || ev.id}`}
                  className={`evidence-card ${isHighlighted ? "highlighted" : ""}`}
                >
                  <div className="actions-row" style={{ justifyContent: "space-between" }}>
                    <div className="actions-row" style={{ gap: 5 }}>
                      <span className={`pill ${isBuyer ? "buyer" : "merchant"}`}>
                        {isBuyer ? "买家私有" : "商家私有"}
                      </span>
                      <span className="pill">
                        {(ev.item?.kind || "file").toUpperCase()}
                      </span>
                      <span className="pill info">
                        {ASSERTIONS[ev.item?.assertion] || ev.item?.assertion}
                      </span>
                    </div>
                    <code style={{ fontSize: 11, color: "var(--muted)" }}>
                      {ev.item?.id?.slice(0, 8)}
                    </code>
                  </div>

                  <p className="evidence-excerpt">
                    {ev.parsed?.text || ev.parsed?.description || ev.parsed?.mime || "无文本摘要"}
                  </p>

                  {(ev.item?.observed_tracking ||
                    ev.item?.observed_amount != null ||
                    flags.length > 0) && (
                    <div className="actions-row" style={{ gap: 5 }}>
                      {ev.item?.observed_tracking && (
                        <span className="pill">识别运单 {ev.item.observed_tracking}</span>
                      )}
                      {ev.item?.observed_amount != null && (
                        <span className="pill">
                          识别金额 {formatMoney(ev.item.observed_amount)}
                        </span>
                      )}
                      {flags.map((f) => (
                        <span key={f} className="pill crimson">
                          <AlertTriangle size={11} />
                          {f}
                        </span>
                      ))}
                    </div>
                  )}

                  <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <CopyHash label="RAW" value={ev.raw_path} />
                    <CopyHash label="RED" value={ev.redacted_path} />
                  </div>

                  <JsonDisclosure
                    title="展开完整解析结构"
                    data={{ ...ev.parsed, ...ev.item }}
                  />
                </article>
              );
            })}
          </div>
        )}
      </section>

      {dossier && (
        <>
          <section className="card card-pad">
            <div className="card-head">
              <h3 className="card-title">
                <GitBranch />
                LangGraph 三分支并行核验结果
              </h3>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => onGoTab(2)}
              >
                查看冻结卷宗与裁决链
                <ArrowRight size={13} />
              </button>
            </div>

            <div className="branches-grid">
              {/* Branch 1: Logistics */}
              <div className="branch-card">
                <div className="card-head" style={{ marginBottom: 0 }}>
                  <strong style={{ fontSize: 13.5, display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <Truck size={15} />
                    订单与物流核验
                  </strong>
                  <span
                    className={`pill ${
                      dossier.branches?.logistics?.conflicts?.length ? "crimson" : "emerald"
                    }`}
                  >
                    {dossier.branches?.logistics?.conflicts?.length || 0} 冲突
                  </span>
                </div>
                <WeightDeltaBar
                  expected={dossier.order?.expected_weight_g}
                  shipped={dossier.order?.shipped_weight_g}
                />
                <ul className="branch-list">
                  {(dossier.branches?.logistics?.facts || []).map((f, i) => (
                    <li key={`lf-${i}`}>
                      <CheckCircle2 size={14} style={{ color: "var(--good)", flexShrink: 0, marginTop: 2 }} />
                      <span>{f}</span>
                    </li>
                  ))}
                  {(dossier.branches?.logistics?.conflicts || []).map((f, i) => (
                    <li key={`lc-${i}`} className="conflict">
                      <AlertTriangle size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                      <span>{f}</span>
                    </li>
                  ))}
                  {(dossier.branches?.logistics?.gaps || []).map((f, i) => (
                    <li key={`lg-${i}`} className="gap">
                      <Info size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Branch 2: Artifacts */}
              <div className="branch-card">
                <div className="card-head" style={{ marginBottom: 0 }}>
                  <strong style={{ fontSize: 13.5, display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <FileWarning size={15} />
                    证据与元数据核验
                  </strong>
                  <span
                    className={`pill ${
                      dossier.branches?.artifacts?.conflicts?.length ? "crimson" : "emerald"
                    }`}
                  >
                    {dossier.branches?.artifacts?.conflicts?.length || 0} 冲突
                  </span>
                </div>
                <ul className="branch-list">
                  {(dossier.branches?.artifacts?.conflicts || []).map((f, i) => (
                    <li key={`ac-${i}`} className="conflict">
                      <AlertTriangle size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                      <span>{f}</span>
                    </li>
                  ))}
                  {(dossier.branches?.artifacts?.gaps || []).map((f, i) => (
                    <li key={`ag-${i}`} className="gap">
                      <Info size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                      <span>{f}</span>
                    </li>
                  ))}
                  {(dossier.branches?.artifacts?.facts || []).map((f, i) => (
                    <li key={`af-${i}`}>
                      <CheckCircle2 size={14} style={{ color: "var(--good)", flexShrink: 0, marginTop: 2 }} />
                      <span>{f}</span>
                    </li>
                  ))}
                </ul>
              </div>

              {/* Branch 3: Policy */}
              <div className="branch-card">
                <div className="card-head" style={{ marginBottom: 0 }}>
                  <strong style={{ fontSize: 13.5, display: "inline-flex", alignItems: "center", gap: 6 }}>
                    <BookOpen size={15} />
                    时间窗适用条款（RRF）
                  </strong>
                  <span className="pill info">as_of {dossier.as_of}</span>
                </div>
                <ul className="branch-list">
                  {Object.entries(dossier.branches?.policy?.clauses || {}).map(
                    ([clauseId, clauseText]) => (
                      <li key={clauseId} style={{ flexDirection: "column", gap: 4 }}>
                        <code style={{ fontWeight: 650, color: "var(--buyer)", fontSize: 11.5 }}>
                          {clauseId}
                        </code>
                        <span>{clauseText}</span>
                      </li>
                    ),
                  )}
                </ul>
              </div>
            </div>
          </section>

          <section className="card">
            <div className="card-pad" style={{ paddingBottom: 12 }}>
              <div className="card-head" style={{ marginBottom: 0 }}>
                <h3 className="card-title">
                  <FileSearch />
                  事实与冲突矩阵（Fact Matrix）
                </h3>
                <div className="actions-row">
                  <span className="pill crimson">
                    {dossier.matrix?.conflicts?.length || 0} 项冲突
                  </span>
                  <span className="pill amber">
                    {dossier.matrix?.gaps?.length || 0} 项缺口
                  </span>
                  <span className="pill">
                    {dossier.matrix?.facts?.length || 0} 项已核实事实
                  </span>
                </div>
              </div>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th style={{ width: 90 }}>类别</th>
                    <th>核验结论</th>
                    <th style={{ width: 170 }}>关联证据编号</th>
                    <th style={{ width: 220 }}>引用生效条款</th>
                  </tr>
                </thead>
                <tbody>
                  {(dossier.matrix?.rows || []).map((row, idx) => (
                    <tr key={idx}>
                      <td>
                        <span
                          className={`pill ${
                            row.kind === "conflicts"
                              ? "crimson"
                              : row.kind === "gaps"
                                ? "amber"
                                : ""
                          }`}
                        >
                          {{ facts: "事实", gaps: "缺口", conflicts: "冲突" }[row.kind] || row.kind}
                        </span>
                      </td>
                      <td style={{ fontWeight: row.kind === "conflicts" ? 600 : 400 }}>
                        {row.fact}
                      </td>
                      <td>
                        <div className="actions-row" style={{ gap: 4 }}>
                          {(row.evidence_refs || []).length > 0 ? (
                            row.evidence_refs.map((ref) => (
                              <button
                                key={ref}
                                type="button"
                                className="citation-btn"
                                title="点击定位对应证据原件卡片"
                                onClick={() => onJumpToEvidence?.(ref)}
                              >
                                ↗ {ref.slice(0, 8)}
                              </button>
                            ))
                          ) : (
                            <span style={{ color: "var(--muted)", fontSize: 12 }}>
                              订单快照
                            </span>
                          )}
                        </div>
                      </td>
                      <td>
                        <div className="actions-row" style={{ gap: 4 }}>
                          {(row.policy_clause_refs || []).map((cid) => (
                            <button
                              key={cid}
                              type="button"
                              className="citation-btn policy"
                              title="点击前往条款库查看生效全文"
                              onClick={() => onJumpToPolicy?.(cid)}
                            >
                              § {cid}
                            </button>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </>
  );
}

export function AdjudicationView({
  caseData,
  scope,
  busy,
  onFreeze,
  onAdjudicate,
  onGoTab,
  onJumpToEvidence,
  onJumpToPolicy,
}) {
  if (scope !== "ADMIN_AUDIT") {
    return (
      <EmptyState
        icon={LockKeyhole}
        title="内部裁决卷宗与 Critic 复核链受隐私域保护"
        description={`服务端在 ${scope} 视角下不返回内部冻结卷宗、Bandit 路由评分或未公开裁决草案。请切回「管理员全景」查看。`}
      />
    );
  }

  if (!caseData.dossier) {
    return (
      <EmptyState
        icon={LockKeyhole}
        title="尚未生成不可变冻结卷宗"
        description="完成双方接待与举证后，冻结卷宗将并行核验物流、证据与当前有效政策条款，生成 SHA-256 哈希快照。"
        action={
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy || caseData.state !== "EVIDENCE_COLLECTION"}
            onClick={onFreeze}
          >
            <LockKeyhole size={14} />
            冻结卷宗并并行核验
          </button>
        }
      />
    );
  }

  const route = caseData.assessment?.route;
  const rewards = caseData.assessment?.rewards || [];
  const lastReward = rewards.at(-1);

  return (
    <>
      <section className="card card-pad">
        <div className="card-head">
          <h3 className="card-title">
            <LockKeyhole />
            不可变冻结卷宗（Frozen Dossier）
          </h3>
          {caseData.state === "ADJUDICATION_FROZEN" ? (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busy}
              onClick={onAdjudicate}
            >
              <Scale size={14} />
              运行裁决链
            </button>
          ) : (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => onGoTab(3)}
            >
              前往人工终审与执行
              <ArrowRight size={13} />
            </button>
          )}
        </div>

        <div className="actions-row" style={{ marginBottom: 12 }}>
          <CopyHash label="SHA-256" value={caseData.dossier.content_hash} />
          <span className="pill info">政策基准日 {caseData.dossier.payload?.as_of}</span>
          <span className="pill">
            授权证据 {caseData.dossier.payload?.authorized_evidence_ids?.length || 0} 份
          </span>
          <span className="pill">
            生效条款 {caseData.dossier.payload?.active_policy_ids?.length || 0} 条
          </span>
        </div>

        <JsonDisclosure
          title="展开完整冻结卷宗快照（RFC 8785 Canonical Payload）"
          data={caseData.dossier.payload}
        />
      </section>

      {caseData.status === "MANUAL_REVIEW_REQUIRED" && (
        <section
          className="card card-pad"
          style={{
            borderColor: "var(--danger-line)",
            background: "var(--danger-soft)",
            color: "var(--danger)",
          }}
        >
          <strong>护栏拦截：</strong>
          零 Token 校验器或对抗 Critic 复核未通过，系统已阻断自动执行并将案件转入人工处理。
        </section>
      )}

      {route && (
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <Workflow />
              LinUCB 条件 Critic 路由决策
            </h3>
            <span className={`pill ${route.action === "CRITIC" ? "amber" : "emerald"}`}>
              {route.action === "CRITIC" ? "触发对抗 Critic 独立复核" : "直接送审（省 Critic 调用）"}
            </span>
          </div>

          <div className="bandit-scores">
            <div className={`score-tile ${route.action === "DIRECT" ? "winner" : ""}`}>
              <div>
                <div style={{ fontSize: 12, color: "var(--muted)" }}>DIRECT 直接路径得分</div>
                <strong className="mono" style={{ fontSize: 18 }}>
                  {Number(route.scores?.DIRECT || 0).toFixed(3)}
                </strong>
              </div>
              {route.action === "DIRECT" && <span className="pill dark">已选中</span>}
            </div>
            <div className={`score-tile ${route.action === "CRITIC" ? "winner" : ""}`}>
              <div>
                <div style={{ fontSize: 12, color: "var(--muted)" }}>CRITIC 复核路径得分</div>
                <strong className="mono" style={{ fontSize: 18 }}>
                  {Number(route.scores?.CRITIC || 0).toFixed(3)}
                </strong>
              </div>
              {route.action === "CRITIC" && <span className="pill amber">已选中</span>}
            </div>
          </div>

          <div style={{ fontSize: 12, color: "var(--muted)", marginBottom: 10 }}>
            路由触发原因：
            <code>
              {route.reason === "cold-start threshold" ? "冷启动安全阈值策略" : route.reason}
            </code>
          </div>

          <div className="features-grid">
            {Object.entries(route.features || {}).map(([key, val], idx) => (
              <div key={key} className="feature-cell" title={key}>
                <div className="kv-row" style={{ fontSize: 11.5 }}>
                  <span>{BANDIT_FEATURES[idx] || key}</span>
                  <strong className="mono">{Number(val).toFixed(2)}</strong>
                </div>
                <div className="meter">
                  <div style={{ width: `${Math.min(100, Math.max(0, Number(val) * 100))}%` }} />
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {rewards.length > 0 && (
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <ShieldCheck />
              零 Token 可验证奖励校验器（Verifiable Guardrails）
            </h3>
            <span className={`pill ${lastReward?.passed ? "emerald" : "crimson"}`}>
              最终得分 {Number(lastReward?.reward_score || 0).toFixed(2)} ·{" "}
              {lastReward?.passed ? "全部护栏通过" : "存在违规拦截"}
            </span>
          </div>

          <div className="guardrail-strip">
            {VERIFIER_GUARDRAILS.map((g) => {
              const violations = lastReward?.violations || [];
              const failed = (g.codes || []).some((code) => violations.includes(code));
              return (
                <div
                  key={g.key}
                  className={`guardrail-item ${failed ? "fail" : ""}`}
                >
                  {failed ? <AlertTriangle size={14} /> : <CheckCircle2 size={14} />}
                  <span>{g.label}</span>
                </div>
              );
            })}
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {rewards.map((item, idx) => (
              <div
                key={idx}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: 10,
                  padding: "8px 11px",
                  borderRadius: 7,
                  border: `1px solid ${item.passed ? "var(--good-line)" : "var(--danger-line)"}`,
                  background: item.passed ? "var(--good-soft)" : "var(--danger-soft)",
                  fontSize: 12.5,
                }}
              >
                <span>
                  <strong>第 {idx + 1} 轮校验：</strong>
                  {item.feedback_text || (item.passed ? "全部确定性护栏校验通过" : "校验未通过")}
                </span>
                <code className="mono" style={{ fontWeight: 650 }}>
                  score {Number(item.reward_score).toFixed(2)}
                </code>
              </div>
            ))}
          </div>
        </section>
      )}

      {(caseData.chain || []).length > 0 && (
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <GitBranch />
              不可变裁决版本链（Hash-Linked Artifact Chain）
            </h3>
            <span className="pill">{caseData.chain.length} 个版本节点</span>
          </div>

          <div className="chain-timeline">
            {caseData.chain.map((node, idx) => {
              const kindLower = (node.kind || "").toLowerCase();
              const cls = kindLower.includes("critic")
                ? "critic"
                : kindLower.includes("human")
                  ? "human"
                  : "";
              const p = node.payload || {};
              const evRefs = p.evidence_refs || p.cited_evidence_ids || [];
              const polRefs = p.policy_clause_refs || p.cited_policy_ids || [];
              return (
                <article key={node.content_hash} className={`chain-node ${cls}`}>
                  <div className="actions-row" style={{ justifyContent: "space-between" }}>
                    <div className="actions-row">
                      <span className="pill dark">#{idx + 1} {node.kind}</span>
                      {p.recommendation && (
                        <span className="pill info">
                          建议：{p.recommendation} · {formatMoney(p.recommended_refund_amount)}
                        </span>
                      )}
                      {typeof p.approved === "boolean" && (
                        <span className={`pill ${p.approved ? "emerald" : "amber"}`}>
                          Critic {p.approved ? "认可草案" : "提出修订意见"}
                        </span>
                      )}
                    </div>
                    <CopyHash label="HASH" value={node.content_hash} />
                  </div>

                  {(p.rationale || p.analysis) && (
                    <p style={{ margin: 0, fontSize: 13.5, lineHeight: 1.6 }}>
                      {p.rationale || p.analysis}
                    </p>
                  )}

                  {Array.isArray(p.suggestions) && p.suggestions.length > 0 && (
                    <div
                      style={{
                        padding: "9px 12px",
                        borderRadius: 7,
                        background: "var(--warn-soft)",
                        border: "1px solid var(--warn-line)",
                        fontSize: 12.5,
                        color: "var(--warn)",
                      }}
                    >
                      <strong>复核修订建议：</strong>
                      {p.suggestions.join("；")}
                    </div>
                  )}

                  {(evRefs.length > 0 || polRefs.length > 0) && (
                    <div className="actions-row" style={{ gap: 5 }}>
                      {evRefs.map((eid) => (
                        <button
                          key={eid}
                          type="button"
                          className="citation-btn"
                          title="点击跳回证据卡片核验原件"
                          onClick={() => onJumpToEvidence?.(eid)}
                        >
                          ↗ 证据 {eid.slice(0, 8)}
                        </button>
                      ))}
                      {polRefs.map((pid) => (
                        <button
                          key={pid}
                          type="button"
                          className="citation-btn policy"
                          title="点击查看条款生效全文"
                          onClick={() => onJumpToPolicy?.(pid)}
                        >
                          § 条款 {pid}
                        </button>
                      ))}
                    </div>
                  )}

                  <JsonDisclosure title="查看父哈希链与原始节点负载" data={node} />
                </article>
              );
            })}
          </div>
        </section>
      )}
    </>
  );
}

export function ReviewAndExecuteView({
  caseData,
  scope,
  busy,
  onReview,
  onExpireApproval,
  onExecute,
  onCompensate,
  onGoTab,
}) {
  const [decision, setDecision] = useState("APPROVE");
  const [amount, setAmount] = useState("");
  const [comment, setComment] = useState("");

  if (scope !== "ADMIN_AUDIT") {
    return (
      <EmptyState
        icon={LockKeyhole}
        title="人工终审与资金执行仅限管理员审计域"
        description="买家与商家无权访问或干预人工终审签批及下游结算执行。"
      />
    );
  }

  if (!caseData.draft_hash) {
    return (
      <EmptyState
        icon={Stamp}
        title={
          caseData.status === "MANUAL_REVIEW_REQUIRED"
            ? "裁决校验未通过，案件已转人工处理"
            : "尚无待签批的裁决草案"
        }
        description="请先完成卷宗冻结与裁决链运行，生成经过零 Token 护栏校验的草案后，再进入人工终审。"
        action={
          <button type="button" className="btn" onClick={() => onGoTab(2)}>
            前往冻结卷宗与裁决链
            <ArrowRight size={13} />
          </button>
        }
      />
    );
  }

  const latestDraft = (caseData.chain || []).at(-1)?.payload || {};
  const latestReview = (caseData.reviews || []).at(-1);
  const actions = caseData.actions || [];
  const settleAction = actions.find((a) => a.kind === "SETTLE");
  const hasReversed = actions.some((a) => a.kind === "REVERSE");
  const readyForReview =
    caseData.state === "HUMAN_REVIEW" && caseData.status === "VERIFIED";
  const refundLimit = calcRefundLimit(caseData.snapshot);

  const invalidModified =
    decision === "MODIFY_AND_APPROVE" &&
    (amount === "" || Number(amount) < 0 || Number(amount) > refundLimit);

  function handleSubmitReview(e) {
    e.preventDefault();
    if (busy || invalidModified) return;
    const body = {
      decision,
      comment: comment.trim(),
      draft_hash: caseData.draft_hash,
      fencing_token: caseData.fencing_token,
    };
    if (decision === "MODIFY_AND_APPROVE") {
      body.amount = Math.round(Number(amount) * 100) / 100;
    }
    onReview(body, `review-${caseData.draft_hash}-${caseData.fencing_token}`);
  }

  return (
    <>
      <section className="card card-pad">
        <div className="card-head">
          <h3 className="card-title">
            <Scale />
            {readyForReview ? "待签批裁决草案" : "当前绑定裁决方案"}
          </h3>
          <div className="actions-row">
            <span className="pill dark">
              建议赔付 {formatMoney(latestDraft.recommended_refund_amount)}
            </span>
            <span className="pill emerald">可退上限 {formatMoney(refundLimit)}</span>
          </div>
        </div>

        <p style={{ margin: "0 0 12px", fontSize: 13.5, lineHeight: 1.65 }}>
          {latestDraft.rationale}
        </p>

        <div className="actions-row" style={{ marginBottom: readyForReview ? 16 : 0 }}>
          <CopyHash label="DRAFT_HASH" value={caseData.draft_hash} />
          <span className="pill">fencing_token v{caseData.fencing_token}</span>
        </div>

        {readyForReview && (
          <form
            onSubmit={handleSubmitReview}
            style={{
              display: "flex",
              flexDirection: "column",
              gap: 14,
              paddingTop: 14,
              borderTop: "1px solid var(--line)",
            }}
          >
            <div>
              <div style={{ fontSize: 12, fontWeight: 600, color: "var(--ink-secondary)", marginBottom: 8 }}>
                选择人工终审决定（将严格绑定当前草稿哈希与单调令牌）
              </div>
              <div className="decision-grid">
                {DECISIONS.map((d) => (
                  <button
                    key={d.id}
                    type="button"
                    className={`decision-option ${decision === d.id ? "selected" : ""}`}
                    onClick={() => setDecision(d.id)}
                  >
                    <strong>{d.label}</strong>
                    <small>{d.desc}</small>
                  </button>
                ))}
              </div>
            </div>

            {decision === "MODIFY_AND_APPROVE" && (
              <div className="field" style={{ maxWidth: 320 }}>
                <label>核定退款金额（元 · 确定性上限 {formatMoney(refundLimit)}）</label>
                <input
                  type="number"
                  min="0"
                  max={refundLimit}
                  step="0.01"
                  required
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  placeholder={`0.00 ~ ${refundLimit.toFixed(2)}`}
                />
              </div>
            )}

            <div className="field">
              <label>审核签批意见（写入不可变审计台账）</label>
              <textarea
                value={comment}
                maxLength={500}
                onChange={(e) => setComment(e.target.value)}
                placeholder="填写核定理由、证据采信说明或退回补证要求…"
              />
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end" }}>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={busy || invalidModified}
              >
                <Stamp size={14} />
                提交人工终审决定
              </button>
            </div>
          </form>
        )}
      </section>

      {latestReview && (
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <Stamp />
              最新人工签批记录 #{latestReview.id}
            </h3>
            <div className="actions-row">
              <span className="pill info">
                {DECISIONS.find((d) => d.id === latestReview.decision)?.label ||
                  latestReview.decision}
              </span>
              {caseData.status === "APPROVED" && (
                <button
                  type="button"
                  className="btn btn-warn btn-sm"
                  disabled={busy}
                  onClick={onExpireApproval}
                >
                  <RotateCcw size={13} />
                  校验超时回退重审
                </button>
              )}
            </div>
          </div>

          <div className="kv-list" style={{ marginBottom: 10 }}>
            <div className="kv-row">
              <span>审批意见</span>
              <strong>{latestReview.comment || "（未填备注）"}</strong>
            </div>
            <div className="kv-row">
              <span>审批有效期至（expires_at）</span>
              <strong className="mono">{formatDateTime(latestReview.expires_at)}</strong>
            </div>
            <div className="kv-row">
              <span>绑定令牌</span>
              <strong className="mono">v{latestReview.fencing_token}</strong>
            </div>
          </div>

          <JsonDisclosure title="展开完整审批签批凭证" data={latestReview} />
        </section>
      )}

      {["APPROVED", "EXECUTED", "COMPENSATED"].includes(caseData.status) && (
        <section className="card card-pad">
          <div className="card-head">
            <h3 className="card-title">
              <ReceiptText />
              幂等结算执行与冲正补偿台账
            </h3>
            <div className="actions-row">
              {latestReview && ["APPROVED", "EXECUTED"].includes(caseData.status) && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={busy}
                  onClick={() =>
                    onExecute(
                      {
                        review_id: latestReview.id,
                        draft_hash: latestReview.draft_hash,
                        fencing_token: latestReview.fencing_token,
                      },
                      `execute-${latestReview.id}`,
                    )
                  }
                >
                  {settleAction ? (
                    <>
                      <RotateCcw size={13} />
                      重复执行验证幂等
                    </>
                  ) : (
                    "执行已批准结算方案"
                  )}
                </button>
              )}
              {settleAction && caseData.state === "EXECUTED" && !hasReversed && (
                <button
                  type="button"
                  className="btn btn-danger btn-sm"
                  disabled={busy}
                  onClick={() =>
                    onCompensate(
                      {
                        action_id: settleAction.id,
                        fencing_token: caseData.fencing_token,
                      },
                      `compensate-${settleAction.id}`,
                    )
                  }
                >
                  <Undo2 size={13} />
                  执行资金冲正（Compensate）
                </button>
              )}
            </div>
          </div>

          <p style={{ margin: "0 0 12px", fontSize: 12.5, color: "var(--muted)" }}>
            通过 RabbitMQ 事务 Outbox 与确定性 Idempotency-Key 保障同一审批单重复点击仅产生一条结算记录；已结算案件支持触发逆向冲正补偿（REVERSE）并推进至 CLOSED 闭环。
          </p>

          {actions.length === 0 ? (
            <div style={{ fontSize: 13, color: "var(--muted)" }}>
              尚未触发资金结算执行。
            </div>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {actions.map((act) => (
                <div
                  key={act.id}
                  style={{
                    padding: "12px 14px",
                    borderRadius: 9,
                    border: "1px solid var(--line)",
                    background: "var(--surface-raised)",
                    display: "flex",
                    flexDirection: "column",
                    gap: 8,
                  }}
                >
                  <div className="actions-row" style={{ justifyContent: "space-between" }}>
                    <div className="actions-row">
                      <span
                        className={`pill ${act.kind === "REVERSE" ? "amber" : "emerald"}`}
                      >
                        {act.kind === "REVERSE" ? "逆向冲正 REVERSE" : "结算放款 SETTLE"}
                      </span>
                      <strong className="mono">Action #{act.id}</strong>
                      <strong className="mono">{formatMoney(act.amount)}</strong>
                      <span className="pill">{act.receipt?.provider || "local-simulator"}</span>
                    </div>
                    <CopyHash label="EXT_ID" value={act.receipt?.external_id} />
                  </div>
                  <JsonDisclosure title="展开执行回执与幂等凭据" data={act} />
                </div>
              ))}
            </div>
          )}
        </section>
      )}
    </>
  );
}
