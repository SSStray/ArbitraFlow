import React, { useState, useEffect, useRef } from "react";
import {
  Layers,
  Plus,
  ChevronRight,
  ChevronUp,
  ChevronDown,
  ShieldCheck,
  Check,
  LockKeyhole,
  ShoppingBag,
  Store,
  Send,
  Paperclip,
  Activity,
  Workflow,
  MessagesSquare,
  FileSearch,
  Scale,
  Stamp,
  Terminal,
  PanelLeft,
  CloudUpload,
  FileText,
  ArrowRight,
  Sparkles,
  RotateCcw,
  OctagonAlert,
  ReceiptText,
  X,
  Inbox,
  RefreshCw,
  FolderOpen,
  CheckCircle2,
  GitBranch,
} from "lucide-react";

const stages = [
  "INTAKE_INITIATOR",
  "INTAKE_COUNTERPARTY",
  "EVIDENCE_COLLECTION",
  "ADJUDICATION_FROZEN",
  "HUMAN_REVIEW",
  "EXECUTED",
];
const names = [
  "发起方接待",
  "相对方接待",
  "证据收集",
  "冻结裁决",
  "人工终审",
  "执行完成",
];
const states = {
  ...Object.fromEntries(stages.map((key, i) => [key, names[i]])),
  CLOSED: "已关闭",
  REJECTED: "已驳回",
  ESCALATED_MANUAL: "已转人工",
  CANCELLED: "已取消",
};
const tabs = [
  [MessagesSquare, "双边隔离接待室"],
  [FileSearch, "证据与冲突矩阵"],
  [Workflow, "冻结卷宗与裁决链"],
  [Stamp, "人工终审与执行"],
];
const eventNames = {
  RUN_STARTED: "案件已创建",
  STEP_STARTED: "开始裁决",
  STEP_FINISHED: "并行核验完成",
  EVIDENCE_CARD: "证据已登记",
  PROVISIONAL_DRAFT: "临时输出",
  HUMAN_INTERRUPT: "等待人工终审",
  FINAL_COMMITTED: "正式落库",
  RUN_FINISHED: "执行已完成",
  RUN_ERROR: "需人工介入",
};
const decisions = {
  APPROVE: "批准建议",
  MODIFY_AND_APPROVE: "修改金额并批准",
  REQUEST_MORE_EVIDENCE: "要求补证",
  REJECT: "驳回申请",
  ESCALATE_MANUAL: "转人工处理",
};
const roleNames = { BUYER: "买家", MERCHANT: "商家" };
const featureNames = [
  "申请比例",
  "实付金额",
  "冲突数量",
  "证据缺口",
  "元数据异常",
  "草案不确定性",
  "触发修复",
  "高风险 / 超时",
];
const number = (id) => "DF-" + id.slice(0, 8).toUpperCase();
const money = (n) =>
  "¥" + n.toLocaleString("zh-CN", { minimumFractionDigits: 2 });
const time = (t) =>
  new Date(t.endsWith("Z") || t.includes("+") ? t : t + "Z").toLocaleTimeString(
    "zh-CN",
    { hour12: false },
  );
let token = "";
const auth = () => (token ? { Authorization: "Bearer " + token } : {});
async function api(path, body, key) {
  const file = body instanceof FormData;
  const response = await fetch("/api" + path, {
    method: body ? "POST" : "GET",
    headers: {
      ...auth(),
      ...(!file && body ? { "Content-Type": "application/json" } : {}),
      ...(key ? { "Idempotency-Key": key } : {}),
    },
    body: file ? body : JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok)
    throw new Error(
      response.status === 403
        ? "请使用有效的审核员令牌登录"
        : data.detail || "操作未成功",
    );
  return data;
}

function Sidebar({ cases, active, select, seed, busy, open, close }) {
  const step = stages.indexOf(active?.state);
  return (
    <aside className={open ? "open" : ""}>
      <div className="brand">
        <span className="logo">
          <Layers size={24} strokeWidth={2.4} />
        </span>{" "}
        DisputeFlow
        <button className="icon mobile" onClick={close}>
          <X />
        </button>
      </div>
      <div className="sideBody">
        <button className="primary seed" disabled={busy} onClick={seed}>
          <Plus size={17} />
          创建演示案件（含冲突证据）
        </button>
        <div className="sideLabel">
          案件列表 <small>{cases.length}</small>
        </div>
        <div className="caseList">
          {cases.map((c) => (
            <button
              key={c.id}
              onClick={() => select(c.id)}
              className={"case " + (active?.id === c.id ? "selected" : "")}
            >
              <div className="row between">
                <code>{number(c.id)}</code>
                <span className="mini">{states[c.state]}</span>
              </div>
              <strong>{c.snapshot.title}</strong>
            </button>
          ))}
          {!cases.length && (
            <div className="emptyList">
              <Inbox size={24} />
              暂无案件
            </div>
          )}
        </div>
        <div className="sideLabel steps">
          案件进度 <small>{step < 0 ? "—" : step + 1 + " / 6"}</small>
        </div>
        <div className="stepper">
          {names.map((n, i) => (
            <div
              key={n}
              className={
                i < step || step === 5 ? "done" : i === step ? "current" : ""
              }
            >
              <span>
                {i < step || step === 5 ? <Check size={13} /> : i + 1}
              </span>
              {n}
            </div>
          ))}
        </div>
      </div>
      <footer>
        <div className="avatar">审</div>
        <div>
          <b>平台审核员</b>
          <small>管理审计视图</small>
        </div>
        <ShieldCheck size={18} />
      </footer>
    </aside>
  );
}

function Room({ role, c, act, attach, disabled }) {
  const [value, set] = useState("");
  const messages = useRef();
  const scope = role + "_PRIVATE",
    buyer = role === "BUYER",
    label = roleNames[role];
  const list = c.messages.filter((m) => m.audience_scope === scope);
  const locked =
    !stages.slice(0, 3).includes(c.state) ||
    (c.state === stages[0] && role !== c.initiator);
  useEffect(() => {
    messages.current.scrollTop = messages.current.scrollHeight;
  }, [list.length]);
  async function submit(e) {
    e.preventDefault();
    if (
      value.trim() &&
      !locked &&
      !disabled &&
      (await act(
        "turns",
        { actor_role: role, text: value },
        crypto.randomUUID(),
      ))
    )
      set("");
  }
  return (
    <section className={"room card " + (buyer ? "buyer" : "merchant")}>
      <header>
        <span className="symbol">{buyer ? <ShoppingBag /> : <Store />}</span>
        <div>
          <h3>{label}私有对话</h3>
          <code>{scope}</code>
        </div>
        <span className="badge">
          <LockKeyhole size={12} />仅{label}可见
        </span>
      </header>
      <div className="messages" ref={messages}>
        {!list.length && <div className="placeholder">等待{label}发送说明</div>}
        {list.map((m) => {
          const bot = m.sender === "ASSISTANT";
          return (
            <div className={"message " + (bot ? "bot" : "")} key={m.id}>
              <div className="caption">
                {bot && <Sparkles size={13} />} {bot ? "接待助手" : label}{" "}
                <time>{time(m.created_at)}</time>
              </div>
              <div className="bubble">{m.text}</div>
            </div>
          );
        })}
      </div>
      <form className="composer" onSubmit={submit}>
        <button
          className="icon"
          type="button"
          title="上传证据"
          onClick={() => attach(role)}
          disabled={locked}
        >
          <Paperclip size={18} />
        </button>
        <input
          aria-label={label + "发言"}
          disabled={locked || disabled}
          value={value}
          maxLength={4000}
          onChange={(e) => set(e.target.value)}
          placeholder={
            locked ? "当前阶段已锁定对话" : "以" + label + "身份发送消息…"
          }
        />
        <button
          aria-label={"发送" + label + "消息"}
          className="send"
          disabled={!value.trim() || locked || disabled}
        >
          <Send size={16} />
        </button>
      </form>
    </section>
  );
}

function Hash({ value }) {
  return (
    <code className="hash" title={value}>
      {value}
    </code>
  );
}
function Raw({ data, title }) {
  return (
    <details>
      <summary>{title}</summary>
      <pre>{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}
function Empty({ children }) {
  return (
    <div className="empty card">
      <FolderOpen size={32} />
      {children}
    </div>
  );
}
function Evidence({ c, act, role, setRole, busy, go }) {
  const [file, setFile] = useState(null),
    [assertion, setAssertion] = useState("other");
  const input = useRef();
  const d = c.dossier?.payload;
  const open = stages.slice(0, 3).includes(c.state);
  async function upload() {
    const data = new FormData();
    data.append("file", file);
    data.append("actor_role", role);
    data.append("assertion", assertion);
    if (await act("evidence", data)) {
      setFile(null);
      input.current.value = "";
    }
  }
  return (
    <div className="stack">
      {open && (
        <div className="card box">
          <div className="row between wrap">
            <h3>
              <CloudUpload />
              上传证据
            </h3>
            <small>PNG、JPEG、WebP 或 PDF · 最大 8 MB</small>
          </div>
          <div className="row wrap upload">
            <select
              aria-label="证据来源"
              value={role}
              onChange={(e) => setRole(e.target.value)}
            >
              <option value="BUYER">买家私有</option>
              <option value="MERCHANT">商家私有</option>
            </select>
            <select
              aria-label="证据类型"
              value={assertion}
              onChange={(e) => setAssertion(e.target.value)}
            >
              {Object.entries({
                other: "其他说明",
                shortage: "缺件",
                damage: "损坏",
                nonreceipt: "未收到",
                intact: "完好",
                delivered: "已签收",
              }).map(([v, t]) => (
                <option value={v} key={v}>
                  {t}
                </option>
              ))}
            </select>
            <input
              type="file"
              ref={input}
              accept="image/png,image/jpeg,image/webp,application/pdf"
              onChange={(e) => setFile(e.target.files[0])}
            />
            <button
              className="primary"
              disabled={!file || busy}
              onClick={upload}
            >
              上传并解析
            </button>
          </div>
        </div>
      )}
      <div className="card box">
        <h3>
          <FileText />
          证据清单 · {c.evidence.length}
        </h3>
        {c.evidence.map((e) => (
          <details key={e.id}>
            <summary>
              <b>
                {roleNames[e.audience_scope.split("_")[0]]} ·{" "}
                {e.item.kind.toUpperCase()}
              </b>
              　{e.parsed.text?.slice(0, 42) || e.parsed.mime}　
              <code>{e.item.id.slice(0, 8)}</code>
            </summary>
            <p>原始对象 SHA-256</p>
            <Hash value={e.raw_path} />
            <p>脱敏对象 SHA-256</p>
            <Hash value={e.redacted_path} />
            <pre>{JSON.stringify({ ...e.parsed, ...e.item }, null, 2)}</pre>
          </details>
        ))}
        {!d && (
          <div className="row between wrap space">
            <small>冻结后，系统将并行核验物流、材料与平台条款。</small>
            <button
              className="primary"
              disabled={busy || c.state !== stages[2]}
              onClick={() => act("freeze")}
            >
              冻结并并行核验
              <ArrowRight />
            </button>
          </div>
        )}
      </div>
      {d && (
        <>
          <section className="card box">
            <div className="row between wrap">
              <h3>
                <GitBranch />
                三分支核验
              </h3>
              <button className="link" onClick={() => go(2)}>
                进入卷宗与裁决 <ArrowRight />
              </button>
            </div>
            {Object.entries(d.branches).map(([k, v]) => (
              <Raw
                key={k}
                title={
                  {
                    logistics: "订单与物流核验",
                    artifacts: "证据与元数据核验",
                    policy: "适用政策检索",
                  }[k]
                }
                data={v}
              />
            ))}
          </section>
          <section className="card box">
            <h3>
              <FileSearch />
              事实与冲突矩阵{" "}
              <span className="warn">{d.matrix.conflicts.length} 项冲突</span>
            </h3>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>类别</th>
                    <th>核验结果</th>
                    <th>证据编号</th>
                    <th>条款引用</th>
                  </tr>
                </thead>
                <tbody>
                  {d.matrix.rows.map((r, i) => (
                    <tr key={i}>
                      <td className={r.kind === "conflicts" ? "danger" : ""}>
                        {
                          { facts: "事实", gaps: "缺口", conflicts: "冲突" }[
                            r.kind
                          ]
                        }
                      </td>
                      <td>{r.fact}</td>
                      <td>
                        <code>
                          {r.evidence_refs
                            .map((id) => id.slice(0, 8))
                            .join(" / ") || "订单快照"}
                        </code>
                      </td>
                      <td>{r.policy_clause_refs.join(" · ")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function Judgment({ c, act, busy, go }) {
  const r = c.assessment?.route;
  if (!c.dossier)
    return (
      <Empty>
        冻结当前证据，生成只读卷宗。
        <button
          className="primary"
          disabled={busy || c.state !== stages[2]}
          onClick={() => act("freeze")}
        >
          冻结并并行核验
        </button>
      </Empty>
    );
  return (
    <div className="stack">
      <section className="card box">
        <div className="row between wrap">
          <h3>
            <LockKeyhole />
            冻结卷宗
          </h3>
          {c.state === stages[3] ? (
            <button
              className="primary"
              disabled={busy}
              onClick={() => act("adjudicate")}
            >
              运行裁决 <ArrowRight />
            </button>
          ) : (
            <button className="link" onClick={() => go(3)}>
              进入人工终审 <ArrowRight />
            </button>
          )}
        </div>
        <Hash value={c.dossier.content_hash} />
        <Raw title="展开卷宗快照与条款" data={c.dossier.payload} />
      </section>
      {c.status === "MANUAL_REVIEW_REQUIRED" && (
        <section className="box card danger">
          核验或复核未通过，已阻止执行并转人工处理。
        </section>
      )}
      {r && (
        <section className="card box">
          <div className="row between wrap">
            <h3>
              <Workflow />
              Bandit 路由{" "}
              <span className="tag">
                {r.action === "CRITIC" ? "升级复核" : "直接送审"}
              </span>
            </h3>
            <code>
              {r.reason === "cold-start threshold" ? "冷启动阈值" : r.reason}
              　DIRECT {r.scores.DIRECT.toFixed(3)}　CRITIC{" "}
              {r.scores.CRITIC.toFixed(3)}
            </code>
          </div>
          <div className="features">
            {Object.entries(r.features).map(([key, v], i) => (
              <div key={key} title={key}>
                <div className="row between">
                  {featureNames[i]}
                  <b>{v.toFixed(2)}</b>
                </div>
                <div className="meter">
                  <div style={{ width: v * 100 + "%" }} />
                </div>
              </div>
            ))}
          </div>
        </section>
      )}
      {c.assessment?.rewards?.length > 0 && (
        <section className="card box">
          <h3>
            <ShieldCheck />
            可验证奖励
          </h3>
          <p>结构校验 · 证据授权 · 有效条款 · 实付上限 · 隐私隔离 · 权限边界</p>
          {c.assessment.rewards.map((v, i) => (
            <p key={i} className={v.passed ? "good" : "danger"}>
              第 {i + 1} 次　{v.reward_score.toFixed(2)}　{v.feedback_text}
            </p>
          ))}
        </section>
      )}
      {c.chain.map((v) => (
        <section key={v.content_hash} className="card box">
          <h3>
            <GitBranch />
            {v.kind}
            {v.payload.recommendation && (
              <span className="tag">
                {v.payload.recommendation} ·{" "}
                {money(v.payload.recommended_refund_amount)}
              </span>
            )}
          </h3>
          <p>{v.payload.rationale || v.payload.analysis}</p>
          <b>{v.payload.suggestions?.join(" ")}</b>
          <Hash value={v.content_hash} />
          <Raw title="版本详情与父哈希" data={v} />
        </section>
      ))}
    </div>
  );
}

function Review({ c, act, busy, go }) {
  const [decision, setDecision] = useState("APPROVE"),
    [amount, setAmount] = useState(""),
    [comment, setComment] = useState("");
  const draft = c.chain.at(-1)?.payload;
  const review = c.reviews.at(-1);
  const ready = c.status === "VERIFIED";
  const { order_amount, requested_amount, refunded_amount = 0 } = c.snapshot;
  const refundLimit = Math.max(
    0,
    Math.round(Math.min(order_amount, requested_amount) * 100) -
      Math.round(refunded_amount * 100),
  ) / 100;
  function approve() {
    const body = {
      decision,
      comment,
      draft_hash: c.draft_hash,
      fencing_token: c.fencing_token,
    };
    if (decision === "MODIFY_AND_APPROVE") body.amount = Number(amount);
    act("review", body, "review-" + c.draft_hash + "-" + c.fencing_token);
  }
  function execute() {
    const { id, draft_hash, fencing_token } = review;
    act(
      "execute",
      { review_id: id, draft_hash, fencing_token },
      "execute-" + id,
    );
  }
  if (!c.draft_hash)
    return (
      <Empty>
        {c.status === "MANUAL_REVIEW_REQUIRED"
          ? "复核未通过，案件已转人工处理。"
          : "尚无可审核的裁决建议。"}
        <button className="link" onClick={() => go(2)}>
          查看卷宗与裁决链 <ArrowRight />
        </button>
      </Empty>
    );
  return (
    <div className="stack">
      <section className="card box">
        <h3>
          <Scale />
          {ready ? "待核定建议" : "核定方案"} ·{" "}
          {money(draft.recommended_refund_amount)}
        </h3>
        <p>{draft.rationale}</p>
        <Hash value={c.draft_hash} />
        {ready && (
          <div className="review">
            <label>
              审核决定
              <select
                value={decision}
                onChange={(e) => setDecision(e.target.value)}
              >
                {Object.entries(decisions).map(([v, t]) => (
                  <option key={v} value={v}>
                    {t}
                  </option>
                ))}
              </select>
            </label>
            {decision === "MODIFY_AND_APPROVE" && (
              <label>
                核定退款金额（上限 {money(refundLimit)}）
                <input
                  type="number"
                  min="0"
                  max={refundLimit}
                  step=".01"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                />
              </label>
            )}
            <label>
              审核意见
              <textarea
                value={comment}
                maxLength={500}
                onChange={(e) => setComment(e.target.value)}
                placeholder="填写审核理由或补证要求"
              />
            </label>
            <button
              className="primary"
              disabled={
                busy ||
                (decision === "MODIFY_AND_APPROVE" &&
                  (!amount || +amount < 0 || +amount > refundLimit))
              }
              onClick={approve}
            >
              提交审核决定
            </button>
          </div>
        )}
      </section>
      {review && (
        <section className="card box">
          <h3>
            <Stamp />
            最近审核 · {decisions[review.decision]}
          </h3>
          <p>{review.comment}</p>
          <Raw data={review} title="审批绑定信息与有效期" />
        </section>
      )}
      {["APPROVED", "EXECUTED"].includes(c.status) && (
        <section className="card box">
          <div className="row between wrap">
            <h3>
              <ReceiptText />
              幂等执行
            </h3>
            <button className="primary" onClick={execute} disabled={busy}>
              {c.actions.length ? (
                <>
                  <RotateCcw />
                  重复执行验证幂等
                </>
              ) : (
                "执行已批准方案"
              )}
            </button>
          </div>
          <p>本地模拟结算 · 相同请求只生成一条执行记录。</p>
          {c.actions.map((a) => (
            <div key={a.id}>
              <p className="good">
                ActionRecord #{a.id}　{money(a.amount)}　{a.receipt.provider}
              </p>
              <Hash value={a.receipt.external_id} />
              <Raw data={a} title="执行回执" />
            </div>
          ))}
        </section>
      )}
    </div>
  );
}

function Drawer({ id, traces }) {
  const [view, setView] = useState("event"),
    [events, setEvents] = useState([]),
    [live, setLive] = useState(false);
  useEffect(() => {
    let cursor = 0,
      timer;
    const controller = new AbortController();
    async function connect() {
      try {
        const res = await fetch("/api/cases/" + id + "/events", {
          headers: { ...auth(), "Last-Event-ID": String(cursor) },
          signal: controller.signal,
        });
        if (!res.ok) throw Error();
        const reader = res.body
          .pipeThrough(new TextDecoderStream())
          .getReader();
        let buf = "";
        setLive(true);
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          const parts = (buf + value).split("\n\n");
          buf = parts.pop();
          for (const part of parts) {
            const data = part.split("\n").find((l) => l.startsWith("data: "));
            if (!data) continue;
            const item = JSON.parse(data.slice(6));
            cursor = item.id;
            setEvents((old) => [item, ...old].slice(0, 120));
          }
        }
      } catch {}
      if (!controller.signal.aborted) {
        setLive(false);
        timer = setTimeout(connect, 1500);
      }
    }
    connect();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [id]);
  return (
    <section className={"drawer " + (view ? "expanded" : "")}>
      <div className="drawerHead">
        <button
          className={view === "event" ? "active" : ""}
          onClick={() => setView("event")}
        >
          <Terminal />
          AG-UI 事件流 <span className="count">{events.length}</span>
        </button>
        <button
          className={view === "trace" ? "active" : ""}
          onClick={() => setView("trace")}
        >
          <Activity />
          OTel Trace <span className="count">{traces.length}</span>
        </button>
        <span className="spacer" />
        <small className={live ? "good" : ""}>
          <i />
          {live ? "实时连接" : "连接中"}
        </small>
        <button
          className="icon"
          aria-label="收起或展开事件流"
          onClick={() => setView(view ? "" : "event")}
        >
          {view ? <ChevronDown /> : <ChevronUp />}
        </button>
      </div>
      {view && (
        <div className="log">
          {view === "event"
            ? events.map((e) => (
                <details key={e.id}>
                  <summary>
                    <span className="logRow">
                      <time>{time(e.timestamp)}</time>
                      <code className="event">{e.type}</code>
                      <code>{e.audience_scope}</code>
                      <span>{eventNames[e.type]}</span>
                    </span>
                  </summary>
                  <pre>{JSON.stringify(e.payload, null, 2)}</pre>
                </details>
              ))
            : [...traces].reverse().map((t) => {
                const a = t.attributes;
                return (
                  <details key={t.id}>
                    <summary>
                      <span className="logRow trace">
                        <time>{time(t.created_at)}</time>
                        <code className="event">
                          {t.name} · {a.model_profile || "CPU"}
                        </code>
                        <code>{a.prefix_hash?.slice(0, 14) || "—"}</code>
                        <span>
                          {a.latency_ms.toFixed(1)} ms　缓存命中{" "}
                          {a.prompt_cache_hit_tokens || 0} / 未命中{" "}
                          {a.prompt_cache_miss_tokens || 0}
                        </span>
                      </span>
                    </summary>
                    <pre>{JSON.stringify(a, null, 2)}</pre>
                  </details>
                );
              })}
        </div>
      )}
    </section>
  );
}

export default function App() {
  const [cases, setCases] = useState([]),
    [c, setCase] = useState(null),
    [tab, go] = useState(0),
    [role, setRole] = useState("BUYER");
  const [busy, setBusy] = useState(false),
    [notice, setNotice] = useState(null),
    [traces, setTraces] = useState([]),
    [menu, setMenu] = useState(false),
    [login, setLogin] = useState(false);
  const current = useRef(null);
  function fail(e) {
    setNotice({ text: e.message, error: true });
  }
  async function select(id, reset = true) {
    current.current = id;
    if (reset) {
      go(0);
      setMenu(false);
    }
    try {
      const [item, spans] = await Promise.all([
        api("/cases/" + id),
        api("/cases/" + id + "/traces"),
      ]);
      if (current.current !== id) return;
      setCase(item);
      setTraces(spans);
      setCases((old) => old.map((row) => (row.id === id ? item : row)));
    } catch (e) {
      fail(e);
    }
  }
  async function init() {
    try {
      const list = await api("/cases");
      setLogin(false);
      setCases(list);
      if (list.length) await select(list[0].id);
    } catch (e) {
      if (e.message.includes("登录")) setLogin(true);
      else fail(e);
    }
  }
  useEffect(() => {
    init();
  }, []);
  useEffect(() => {
    if (notice) {
      const t = setTimeout(() => setNotice(null), 4200);
      return () => clearTimeout(t);
    }
  }, [notice]);
  async function seed() {
    setBusy(true);
    try {
      const item = await api("/cases/seed-demo", {});
      setCases((old) => [item, ...old]);
      await select(item.id);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  }
  async function act(action, body = {}, key) {
    setBusy(true);
    try {
      const result = await api("/cases/" + c.id + "/" + action, body, key);
      if (action === "execute")
        setNotice({ text: "已返回执行回执 #" + result.action_id });
      await select(c.id, false);
      return true;
    } catch (e) {
      fail(e);
      return false;
    } finally {
      setBusy(false);
    }
  }
  const props = { c, act, busy, go };
  return (
    <div className="app">
      <Sidebar
        cases={cases}
        active={c}
        select={(id) => !busy && select(id)}
        seed={seed}
        busy={busy || login}
        open={menu}
        close={() => setMenu(false)}
      />
      <main>
        <div className="top">
          <button className="icon mobile" onClick={() => setMenu(true)}>
            <PanelLeft />
          </button>
          <span>履约争议工作台</span>
          {c && (
            <>
              <ChevronRight size={15} />
              <code>{number(c.id)}</code>
            </>
          )}
          <span className="spacer" />
          {busy ? (
            <small className="loading">
              <RefreshCw />
              处理中
            </small>
          ) : (
            <small>
              <ShieldCheck />
              隐私隔离已启用
            </small>
          )}
        </div>
        {login ? (
          <div className="welcome">
            <h2>审核员登录</h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                token = e.target.elements.token.value;
                init();
              }}
            >
              <input type="password" name="token" placeholder="管理员令牌" />
              <button className="primary">登录</button>
            </form>
          </div>
        ) : !c ? (
          <div className="welcome">
            <div className="visual">
              <span>
                <ShoppingBag />
              </span>
              <div />
              <span>
                <Scale />
              </span>
              <div />
              <span>
                <Store />
              </span>
            </div>
            <h1>履约争议工作台</h1>
            <p>从双边接待、证据核验到人工终审，追踪每一次裁决。</p>
            <button className="primary" onClick={seed} disabled={busy}>
              <Plus />
              创建演示案件（含冲突证据）
            </button>
          </div>
        ) : (
          <>
            <div className="headline">
              <div>
                <div className="row wrap">
                  <h1>{c.snapshot.title}</h1>
                  <span className="tag">{states[c.state]}</span>
                </div>
                <p>{c.snapshot.issue}</p>
              </div>
              <div className="amounts">
                <div>
                  <small>订单实付</small>
                  <b>{money(c.snapshot.order_amount)}</b>
                </div>
                <div>
                  <small>申请退款</small>
                  <b>{money(c.snapshot.requested_amount)}</b>
                </div>
              </div>
            </div>
            <nav>
              {tabs.map(([Icon, n], i) => (
                <button
                  key={n}
                  onClick={() => go(i)}
                  className={i === tab ? "active" : ""}
                >
                  <Icon />
                  {n}
                </button>
              ))}
            </nav>
            <div className="workspace" key={c.id + "-" + tab}>
              {tab === 0 ? (
                <div className="rooms">
                  {Object.keys(roleNames).map((r) => (
                    <Room
                      key={r}
                      c={c}
                      role={r}
                      act={act}
                      disabled={busy}
                      attach={(v) => {
                        setRole(v);
                        go(1);
                      }}
                    />
                  ))}
                </div>
              ) : tab === 1 ? (
                <Evidence {...props} role={role} setRole={setRole} />
              ) : tab === 2 ? (
                <Judgment {...props} />
              ) : (
                <Review {...props} />
              )}
            </div>
            <Drawer key={c.id} id={c.id} traces={traces} />
          </>
        )}
      </main>
      {notice && (
        <div
          role="status"
          className={"toast " + (notice.error ? "error" : "")}
          onClick={() => setNotice(null)}
        >
          {notice.error ? <OctagonAlert /> : <CheckCircle2 />}
          {notice.text}
        </div>
      )}
    </div>
  );
}
