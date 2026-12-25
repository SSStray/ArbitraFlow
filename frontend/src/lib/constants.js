export const STAGES = [
  "INTAKE_INITIATOR",
  "INTAKE_COUNTERPARTY",
  "EVIDENCE_COLLECTION",
  "ADJUDICATION_FROZEN",
  "HUMAN_REVIEW",
  "EXECUTED",
];

export const STAGE_NAMES = [
  "发起方接待",
  "相对方接待",
  "证据收集",
  "冻结裁决",
  "人工终审",
  "执行完成",
];

export const STATE_META = {
  INTAKE_INITIATOR: { label: "发起方接待", tone: "slate", group: "intake" },
  INTAKE_COUNTERPARTY: { label: "相对方接待", tone: "slate", group: "intake" },
  EVIDENCE_COLLECTION: { label: "证据收集", tone: "info", group: "intake" },
  ADJUDICATION_FROZEN: { label: "待运行裁决", tone: "amber", group: "adjudicate" },
  HUMAN_REVIEW: { label: "待人工终审", tone: "amber", group: "review" },
  EXECUTED: { label: "执行完成", tone: "emerald", group: "done" },
  CLOSED: { label: "已冲正关闭", tone: "slate", group: "done" },
  REJECTED: { label: "已驳回", tone: "crimson", group: "exception" },
  ESCALATED_MANUAL: { label: "已转人工", tone: "crimson", group: "exception" },
  CANCELLED: { label: "已取消", tone: "muted", group: "exception" },
};

export const STATUS_LABELS = {
  OPEN: "进行中",
  FROZEN: "卷宗已冻结",
  VERIFIED: "草案已校验 · 待终审",
  APPROVED: "已批准 · 待执行",
  EXECUTED: "已结算",
  COMPENSATED: "已冲正回滚",
  MANUAL_REVIEW_REQUIRED: "校验拦截 · 转人工",
  REJECTED: "已驳回",
  ESCALATED_MANUAL: "已升级人工",
  CANCELLED: "已取消",
};

export const SCOPES = [
  {
    id: "ADMIN_AUDIT",
    label: "管理员全景",
    short: "ADMIN_AUDIT",
    desc: "平台审核员审计视图：可同时查验双方隔离房间、全部证据、冻结卷宗、裁决链与审批记录。",
  },
  {
    id: "BUYER_PRIVATE",
    label: "买家可见域",
    short: "BUYER_PRIVATE",
    desc: "服务端隔离模拟：仅返回买家私聊与买家私有证据，商家消息与未公开内部草案完全不可见。",
  },
  {
    id: "MERCHANT_PRIVATE",
    label: "商家可见域",
    short: "MERCHANT_PRIVATE",
    desc: "服务端隔离模拟：仅返回商家私聊与商家私有证据，买家隐私记录与内部裁决完全不可见。",
  },
  {
    id: "SHARED_FROZEN",
    label: "共享卷宗域",
    short: "SHARED_FROZEN",
    desc: "服务端隔离模拟：仅暴露案件公共订单快照与共享流转事件，屏蔽双方未公开私聊。",
  },
];

export const ROLE_NAMES = {
  BUYER: "买家",
  MERCHANT: "商家",
};

export const ASSERTIONS = {
  shortage: "缺件 / 漏发",
  damage: "破损 / 变质",
  nonreceipt: "未收到 / 虚假签收",
  intact: "出库完好",
  delivered: "已正常签收",
  other: "其他补充说明",
};

export const CATEGORIES = [
  { id: "electronics", label: "数码电子" },
  { id: "fresh", label: "生鲜冷链" },
  { id: "apparel", label: "服装鞋帽" },
  { id: "home", label: "家居家电" },
  { id: "beauty", label: "美妆个护" },
  { id: "general", label: "综合品类" },
];

export const DECISIONS = [
  {
    id: "APPROVE",
    label: "批准建议方案",
    desc: "严格绑定当前草案哈希与单调令牌，允许下游幂等结算。",
  },
  {
    id: "MODIFY_AND_APPROVE",
    label: "修订金额并批准",
    desc: "在实付可退上限内手动调整退款金额，追加 HumanRevision 审计链。",
  },
  {
    id: "REQUEST_MORE_EVIDENCE",
    label: "打回要求补证",
    desc: "回退案件至证据收集阶段，清除旧线程并允许双方补充材料。",
  },
  {
    id: "REJECT",
    label: "驳回退款申请",
    desc: "终结流程并驳回本次争议诉求，写入不可变审计记录。",
  },
  {
    id: "ESCALATE_MANUAL",
    label: "升级专家人工",
    desc: "高风险或规则未覆盖情形，移交资深判责专员离线处理。",
  },
];

export const EVENT_NAMES = {
  RUN_STARTED: "案件初始化",
  STEP_STARTED: "节点开始执行",
  STEP_FINISHED: "并行核验完成",
  EVIDENCE_CARD: "证据入库登记",
  PROVISIONAL_DRAFT: "生成临时草案",
  HUMAN_INTERRUPT: "挂起等待人工终审",
  FINAL_COMMITTED: "正式提交落库",
  RUN_FINISHED: "结算流程完成",
  RUN_ERROR: "护栏拦截 / 需人工介入",
};

export const BANDIT_FEATURES = [
  "申请退款占比",
  "订单实付金额",
  "证据冲突数量",
  "信息缺口数量",
  "元数据异常数",
  "草案不确定性",
  "触发零Token自修",
  "高风险 / 超时",
];

export const VERIFIER_GUARDRAILS = [
  { key: "schema", label: "结构契约校验", codes: ["schema_invalid"] },
  { key: "evidence", label: "授权证据引用", codes: ["unauthorized_evidence"] },
  { key: "policy", label: "现行生效条款", codes: ["inactive_policy"] },
  {
    key: "ceiling",
    label: "实付退款上限",
    codes: ["refund_out_of_bounds", "inconsistent_remedy"],
  },
  { key: "privacy", label: "隐私可见域隔离", codes: ["private_leak"] },
  { key: "permission", label: "执行权限边界", codes: ["authority_overreach"] },
];

export const CASE_PRESETS = [
  {
    id: "electronics_shortage",
    label: "数码缺件 · 称重偏差",
    initiator: "BUYER",
    order: {
      title: "无线降噪耳机 Pro · 缺少充电盒",
      category: "electronics",
      issue: "买家反馈开箱缺少充电盒，揽收重量明显低于套装标准重量，商家称出库复核完整。",
      order_amount: 1299,
      requested_amount: 399,
      refunded_amount: 0,
      tracking: "SF52006177",
      expected_weight_g: 620,
      shipped_weight_g: 310,
      pickup_at: "2026-12-20T08:00:00Z",
      delivered_at: "2026-12-22T10:30:00Z",
      claimed_at: "2026-12-22T11:20:00Z",
    },
  },
  {
    id: "fresh_spoilage",
    label: "生鲜冷链 · 化冻变质",
    initiator: "BUYER",
    order: {
      title: "智利车厘子 JJ 级 5 斤装 · 冰袋融化发霉",
      category: "fresh",
      issue: "冷链配送延迟 18 小时导致冰袋完全融化，约四成果实变软发霉，申请部分退款。",
      order_amount: 268,
      requested_amount: 120,
      refunded_amount: 0,
      tracking: "JD88412093",
      expected_weight_g: 2800,
      shipped_weight_g: 2760,
      pickup_at: "2026-12-21T06:00:00Z",
      delivered_at: "2026-12-23T19:00:00Z",
      claimed_at: "2026-12-23T19:45:00Z",
    },
  },
  {
    id: "fake_signature",
    label: "高额订单 · 虚假签收争议",
    initiator: "BUYER",
    order: {
      title: "便携显示器 16 寸 OLED · 显示已签收但未收到货",
      category: "electronics",
      issue: "物流显示驿站代签但买家未授权代收且监控无取件记录，商家拒绝全额退款。",
      order_amount: 2199,
      requested_amount: 2199,
      refunded_amount: 0,
      tracking: "SF90118422",
      expected_weight_g: 1450,
      shipped_weight_g: 1440,
      pickup_at: "2026-12-19T14:00:00Z",
      delivered_at: "2026-12-21T16:10:00Z",
      claimed_at: "2026-12-21T18:05:00Z",
    },
  },
];

export const caseNumber = (id) =>
  id ? "AF-" + id.slice(0, 8).toUpperCase() : "—";

export const formatMoney = (n) => {
  const value = Number(n ?? 0);
  return (
    "¥" +
    value.toLocaleString("zh-CN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })
  );
};

export const formatTime = (t) => {
  if (!t) return "—";
  const normalized = t.endsWith("Z") || t.includes("+") ? t : t + "Z";
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return t;
  return d.toLocaleTimeString("zh-CN", { hour12: false });
};

export const formatDateTime = (t) => {
  if (!t) return "—";
  const normalized = t.endsWith("Z") || t.includes("+") ? t : t + "Z";
  const d = new Date(normalized);
  if (Number.isNaN(d.getTime())) return t;
  return d.toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
};

export const shortHash = (h, head = 12, tail = 6) => {
  if (!h) return "—";
  if (h.length <= head + tail + 3) return h;
  return `${h.slice(0, head)}…${h.slice(-tail)}`;
};

export const calcRefundLimit = (snapshot) => {
  if (!snapshot) return 0;
  const orderAmount = Number(snapshot.order_amount || 0);
  const requestedAmount = Number(snapshot.requested_amount || 0);
  const refundedAmount = Number(snapshot.refunded_amount || 0);
  return (
    Math.max(
      0,
      Math.round(Math.min(orderAmount, requestedAmount) * 100) -
        Math.round(refundedAmount * 100),
    ) / 100
  );
};

export const todayIso = () => new Date().toISOString().slice(0, 10);
