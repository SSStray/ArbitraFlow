// Standalone zero-backend Demo Engine mirroring ArbitraFlow's exact REST contracts.
// Enables instant interactive exploration (scope isolation, 3-branch verify, Bandit/Critic,
// time-window RRF policies, FastMCP isolation, HITL approval, idempotent settle & reverse)
// even when no backend server or LLM API key is running.

import { buildDemoEvidenceSvgDataUrl } from "../lib/arbitrationHelpers.js";

const DEMO_POLICIES_INITIAL = [
  {
    id: "PART-v2",
    category: "electronics",
    effective_date: "2025-01-01",
    end_date: null,
    text: "电子产品缺配件、少件漏发，核实装箱清单和开箱记录后补寄或退差价。",
  },
  {
    id: "WEIGHT-v2",
    category: "logistics",
    effective_date: "2025-01-01",
    end_date: null,
    text: "快递称重重量差异、空包或短少，复核揽收、中转与派送重量和封签。",
  },
  {
    id: "FRESH-v2",
    category: "fresh",
    effective_date: "2025-01-01",
    end_date: null,
    text: "生鲜水果腐坏、发霉、变质或化冻，签收后及时留存开箱照片，按受损比例退款。",
  },
  {
    id: "COLD-v2",
    category: "fresh",
    effective_date: "2025-01-01",
    end_date: null,
    text: "冷链运输断温需核对温控记录、冰袋状态及签收时间。",
  },
  {
    id: "SIGN-v2",
    category: "logistics",
    effective_date: "2025-01-01",
    end_date: null,
    text: "未收到货、虚假签收或冒签，调取签收底单、配送定位和授权代收证明。",
  },
  {
    id: "CONFLICT-v2",
    category: "general",
    effective_date: "2025-01-01",
    end_date: null,
    text: "证据冲突、缺失、时间倒置或运单不符须补证核验，不宜直接认定责任。",
  },
  {
    id: "LIMIT-v2",
    category: "general",
    effective_date: "2025-01-01",
    end_date: null,
    text: "退款金额不得超过订单实付金额，扣除已退部分，所有执行须人工批准。",
  },
  {
    id: "TIMEOUT-v2",
    category: "general",
    effective_date: "2025-01-01",
    end_date: null,
    text: "商家或买家逾期未答复可冻结现有材料，不推定超时方承担全部责任。",
  },
  {
    id: "PART-v1",
    category: "electronics",
    effective_date: "2020-01-01",
    end_date: "2025-01-01",
    text: "电子产品缺配件、少件漏发，适用旧版简易赔付流程。",
  },
  {
    id: "WEIGHT-v1",
    category: "logistics",
    effective_date: "2020-01-01",
    end_date: "2025-01-01",
    text: "快递称重重量差异、空包或短少，适用旧版简易赔付流程。",
  },
  {
    id: "FRESH-v1",
    category: "fresh",
    effective_date: "2020-01-01",
    end_date: "2025-01-01",
    text: "生鲜水果腐坏、发霉、变质或化冻，适用旧版简易赔付流程。",
  },
];

function fakeHash(seed) {
  let h1 = 0xdeadbeef ^ seed.length;
  let h2 = 0x41c6ce57 ^ seed.length;
  for (let i = 0; i < seed.length; i++) {
    const ch = seed.charCodeAt(i);
    h1 = Math.imul(h1 ^ ch, 2654435761);
    h2 = Math.imul(h2 ^ ch, 1597334677);
  }
  const part = (n) => (n >>> 0).toString(16).padStart(8, "0");
  return (part(h1) + part(h2) + part(h1 ^ h2) + part(h1 + h2)).repeat(2);
}

function nowIso() {
  return new Date().toISOString();
}

function clone(v) {
  return JSON.parse(JSON.stringify(v));
}

function scorePolicy(query, text) {
  const q = query.toLowerCase();
  const t = text.toLowerCase();
  let score = 0;
  for (const ch of q) {
    if (ch.trim() && t.includes(ch)) score += 1;
  }
  for (let i = 0; i < q.length - 1; i++) {
    const bi = q.slice(i, i + 2);
    if (bi.trim().length === 2 && t.includes(bi)) score += 3;
  }
  return score;
}

export function createDemoStore() {
  const policies = clone(DEMO_POLICIES_INITIAL);
  let seq = 10;

  const case1Id = "demo01a9c4b2e8710f4c318e92ab44d1";
  const ev1Buyer = "ev11a06e71b7e1e24cb6926f5569560a";
  const ev1Merchant = "ev22ee96308407ad4d079d74be076685";
  const dossier1Hash = fakeHash("dossier-demo-1");
  const draft1Hash = fakeHash("draft1-demo-1");
  const critic1Hash = fakeHash("critic1-demo-1");
  const draft2Hash = fakeHash("draft2-demo-1");

  const case2Id = "demo02f8b173c92a4e50b81d62cc90e3";
  const ev2Buyer = "ev33501fb3fe03b04781b7d7c1b0b713";

  const cases = new Map([
    [
      case1Id,
      {
        id: case1Id,
        state: "HUMAN_REVIEW",
        fencing_token: 6,
        initiator: "BUYER",
        status: "VERIFIED",
        created_at: "2026-12-24T09:10:00Z",
        respondent_timeout: false,
        deadline: "2026-12-26T09:10:00Z",
        draft_hash: draft2Hash,
        snapshot: {
          title: "无线降噪耳机 Pro · 缺少充电盒（示例待终审）",
          category: "electronics",
          issue: "电子产品配件缺失，包裹称重偏差 50%，双方运单陈述矛盾",
          order_amount: 1299,
          requested_amount: 399,
          refunded_amount: 0,
          claim_type: "partial_refund",
          merchant_offer_amount: 0,
          merchant_stance:
            "仓库复核出库清单为完整套装，拒绝退款，要求买家提供快递网点红章称重证明。",
          negotiation_history: [
            {
              actor: "BUYER",
              action: "发起仅退款（补退差价）",
              amount: 399,
              summary:
                "签收后 1 小时内开箱，发现包装内仅有左右耳机，缺少无线充电盒；电子秤实测整包 310g，申请补退差价 ¥399。",
              at: "2026-12-22T11:00:00Z",
            },
            {
              actor: "MERCHANT",
              action: "拒绝退款方案",
              amount: 0,
              summary:
                "仓库 WMS 出库复核记录显示套装配件齐全并已加盖质检章，拒绝直接退款，请买家自行联系顺丰开具红章少件证明。",
              at: "2026-12-22T13:20:00Z",
            },
            {
              actor: "BUYER",
              action: "二次协商并补传开箱称重图",
              amount: 399,
              summary:
                "顺丰派件员表示签收后无法补开红章证明，已上传带面单号 SF52006177 的开箱与 310g 称重照片，希望尽快补退 ¥399。",
              at: "2026-12-22T15:05:00Z",
            },
            {
              actor: "MERCHANT",
              action: "再次拒绝协商",
              amount: 0,
              summary:
                "坚持以仓库出库复核单为准，无法承担配件缺失责任，维持 ¥0 退款方案。",
              at: "2026-12-22T16:40:00Z",
            },
            {
              actor: "PLATFORM",
              action: "协商破裂 · 升级平台仲裁",
              amount: null,
              summary:
                "买卖双方 2 轮自主协商无果（诉求差额 ¥399.00），买家申请平台小二介入裁决。",
              at: "2026-12-22T16:52:00Z",
            },
          ],
          tracking: "SF52006177",
          expected_weight_g: 620,
          shipped_weight_g: 310,
          pickup_at: "2026-12-20T08:00:00Z",
          delivered_at: "2026-12-22T10:00:00Z",
          claimed_at: "2026-12-22T11:00:00Z",
        },
        messages: [
          {
            id: 1,
            audience_scope: "BUYER_PRIVATE",
            sender: "BUYER",
            text: "刚拆封发现只有耳机本体，充电盒槽位是空的，希望补退充电盒差价 399 元。",
            created_at: "2026-12-24T09:11:00Z",
          },
          {
            id: 2,
            audience_scope: "BUYER_PRIVATE",
            sender: "ASSISTANT",
            text: "已记录您的说明。请补充开箱照片、运单或订单凭证，便于核对时间和商品状态。",
            created_at: "2026-12-24T09:11:05Z",
          },
          {
            id: 3,
            audience_scope: "MERCHANT_PRIVATE",
            sender: "MERCHANT",
            text: "仓库复核出库监控和装箱单为完整套装，建议核对快递揽收与中转称重。",
            created_at: "2026-12-24T09:15:00Z",
          },
          {
            id: 4,
            audience_scope: "MERCHANT_PRIVATE",
            sender: "ASSISTANT",
            text: "已记录出库说明。请补充装箱清单、揽收重量与对应运单，便于核对发货情况。",
            created_at: "2026-12-24T09:15:04Z",
          },
        ],
        evidence: [
          {
            id: 1,
            audience_scope: "BUYER_PRIVATE",
            raw_path: "raw-evidence/" + fakeHash("raw-1"),
            redacted_path: "redacted-evidence/" + fakeHash("red-1"),
            parsed: {
              text: "开箱照片：充电盒槽位为空，电子秤实测 310g。运单 SF52006177",
              mime: "image/svg+xml",
              filename: "buyer_unboxing_310g.png",
              preview_data_url: buildDemoEvidenceSvgDataUrl("buyer_unboxing"),
            },
            item: {
              id: ev1Buyer,
              audience_scope: "BUYER_PRIVATE",
              kind: "image",
              assertion: "shortage",
              metadata_flags: [],
              observed_tracking: "SF52006177",
              observed_amount: null,
            },
          },
          {
            id: 2,
            audience_scope: "MERCHANT_PRIVATE",
            raw_path: "raw-evidence/" + fakeHash("raw-2"),
            redacted_path: "redacted-evidence/" + fakeHash("red-2"),
            parsed: {
              text: "WMS 装箱复核单显示套装完整并盖质检章。运单 SF52006178",
              mime: "image/svg+xml",
              filename: "merchant_wms_packslip.png",
              preview_data_url: buildDemoEvidenceSvgDataUrl("merchant_wms"),
            },
            item: {
              id: ev1Merchant,
              audience_scope: "MERCHANT_PRIVATE",
              kind: "image",
              assertion: "intact",
              metadata_flags: [],
              observed_tracking: "SF52006178",
              observed_amount: null,
            },
          },
        ],
        dossier: {
          content_hash: dossier1Hash,
          payload: {
            as_of: "2026-12-25",
            respondent_timeout: false,
            authorized_evidence_ids: [ev1Buyer, ev1Merchant],
            active_policy_ids: ["PART-v2", "WEIGHT-v2", "CONFLICT-v2", "LIMIT-v2"],
            order: {
              title: "无线降噪耳机 Pro · 缺少充电盒（示例待终审）",
              category: "electronics",
              issue: "电子产品配件缺失，包裹称重偏差 50%，双方运单陈述矛盾",
              order_amount: 1299,
              requested_amount: 399,
              refunded_amount: 0,
              tracking: "SF52006177",
              expected_weight_g: 620,
              shipped_weight_g: 310,
            },
            branches: {
              logistics: {
                facts: [
                  "实付 ¥1299.00，申请 ¥399.00",
                  "预期 620 g，揽收 310 g",
                  "揽收 2026-12-20T08:00:00Z，签收 2026-12-22T10:00:00Z",
                ],
                conflicts: ["weight · 称重偏差超过容差（-310g / -50%）"],
                gaps: [],
              },
              artifacts: {
                facts: [
                  `${ev1Buyer} · statement · shortage`,
                  `${ev1Merchant} · statement · intact`,
                ],
                conflicts: [
                  `tracking · ${ev1Merchant} 运单不符（SF52006178 ≠ SF52006177）`,
                  "testimony · 双方陈述相互矛盾（shortage vs intact）",
                ],
                gaps: [],
              },
              policy: {
                clauses: {
                  "PART-v2": DEMO_POLICIES_INITIAL[0].text,
                  "WEIGHT-v2": DEMO_POLICIES_INITIAL[1].text,
                  "CONFLICT-v2": DEMO_POLICIES_INITIAL[5].text,
                },
              },
            },
            matrix: {
              facts: ["实付 ¥1299.00，申请 ¥399.00", "预期 620 g，揽收 310 g"],
              conflicts: [
                "weight · 称重偏差超过容差",
                `tracking · ${ev1Merchant} 运单不符`,
                "testimony · 双方陈述相互矛盾",
              ],
              gaps: [],
              rows: [
                {
                  kind: "conflicts",
                  fact: "weight · 称重偏差超过容差（预期 620g，揽收 310g）",
                  evidence_refs: [],
                  policy_clause_refs: ["WEIGHT-v2", "PART-v2"],
                },
                {
                  kind: "conflicts",
                  fact: `tracking · ${ev1Merchant} 运单不符（SF52006178 ≠ SF52006177）`,
                  evidence_refs: [ev1Merchant],
                  policy_clause_refs: ["CONFLICT-v2"],
                },
                {
                  kind: "conflicts",
                  fact: "testimony · 买家主张缺件与商家主张完好相互矛盾",
                  evidence_refs: [ev1Buyer, ev1Merchant],
                  policy_clause_refs: ["CONFLICT-v2", "PART-v2"],
                },
                {
                  kind: "facts",
                  fact: "实付 ¥1299.00，申请 ¥399.00，未超出可退上限",
                  evidence_refs: [ev1Buyer],
                  policy_clause_refs: ["LIMIT-v2"],
                },
              ],
            },
          },
        },
        assessment: {
          route: {
            action: "CRITIC",
            reason: "cold-start threshold",
            scores: { DIRECT: 0.356, CRITIC: 0.642 },
            features: {
              ratio: 0.31,
              amount: 0.65,
              conflicts: 0.75,
              gaps: 0.0,
              meta_flags: 0.0,
              uncertainty: 0.5,
              repaired: 0.0,
              high_risk: 1.0,
            },
          },
          rewards: [
            {
              passed: true,
              reward_score: 1.0,
              violations: [],
              feedback_text: "核验通过（6 项零 Token 确定性护栏全绿）",
            },
          ],
        },
        chain: [
          {
            kind: "DraftV1",
            parent_hash: dossier1Hash,
            content_hash: draft1Hash,
            payload: {
              recommendation: "REFUND",
              recommended_refund_amount: 399,
              confidence: 0.54,
              rationale:
                "依据揽收称重偏差 50% 及买家开箱缺件陈述，初拟支持退还差价 ¥399.00。",
              evidence_refs: [ev1Buyer, ev1Merchant],
              policy_clause_refs: ["PART-v2", "WEIGHT-v2"],
            },
          },
          {
            kind: "CriticReport",
            parent_hash: draft1Hash,
            content_hash: critic1Hash,
            payload: {
              approved: false,
              analysis:
                "检测到商家装箱单运单号 SF52006178 与订单运单 SF52006177 不一致且存在 3 项未决冲突，初稿直接全额支持差价风险偏高。",
              blocking_objections: [],
              suggestions: [
                "存在运单不符与称重冲突，建议保守给出折中建议或暂缓核实，同时完整引用 CONFLICT-v2 与 WEIGHT-v2。",
              ],
            },
          },
          {
            kind: "DraftV2",
            parent_hash: critic1Hash,
            content_hash: draft2Hash,
            payload: {
              recommendation: "REFUND",
              recommended_refund_amount: 199.5,
              confidence: 0.86,
              rationale:
                "结合复核意见：揽收称重确实少 310g（支持配件缺失），但商家装箱单运单号存疑且双方口径矛盾，建议先核定折中差价 ¥199.50，或由小二结合称重原图调整为全额差价 ¥399.00 / 退回补证。",
              evidence_refs: [ev1Buyer, ev1Merchant],
              policy_clause_refs: ["WEIGHT-v2", "CONFLICT-v2"],
            },
          },
        ],
        reviews: [],
        actions: [],
        traces: [
          {
            id: 1,
            name: "intake",
            created_at: "2026-12-24T09:11:05Z",
            attributes: {
              model_profile: "fast",
              prefix_hash: fakeHash("prefix-intake-buyer"),
              latency_ms: 142.3,
              prompt_cache_hit_tokens: 420,
              prompt_cache_miss_tokens: 180,
              compacted_turns: 2,
              recent_turns: 4,
              context_chars: 486,
              context_budget_chars: 3200,
              success: true,
            },
          },
          {
            id: 2,
            name: "verification",
            created_at: "2026-12-24T09:20:01Z",
            attributes: {
              model_profile: "offline",
              latency_ms: 14.8,
              prompt_cache_hit_tokens: 0,
              prompt_cache_miss_tokens: 0,
              success: true,
            },
          },
          {
            id: 3,
            name: "draft",
            created_at: "2026-12-24T09:20:04Z",
            attributes: {
              model_profile: "fast",
              prefix_hash: fakeHash("prefix-adjudicate"),
              latency_ms: 618.4,
              prompt_cache_hit_tokens: 1240,
              prompt_cache_miss_tokens: 510,
              success: true,
            },
          },
          {
            id: 4,
            name: "critic",
            created_at: "2026-12-24T09:20:06Z",
            attributes: {
              model_profile: "strong",
              prefix_hash: fakeHash("prefix-adjudicate"),
              latency_ms: 782.1,
              prompt_cache_hit_tokens: 1240,
              prompt_cache_miss_tokens: 390,
              success: true,
            },
          },
        ],
      },
    ],
    [
      case2Id,
      {
        id: case2Id,
        state: "EVIDENCE_COLLECTION",
        fencing_token: 3,
        initiator: "BUYER",
        status: "OPEN",
        created_at: "2026-12-25T05:20:00Z",
        respondent_timeout: false,
        deadline: "2026-12-27T05:20:00Z",
        draft_hash: null,
        snapshot: {
          title: "智利车厘子 JJ 级 5 斤装 · 冷链化冻发霉（示例举证中）",
          category: "fresh",
          issue: "冷链配送延迟 18 小时导致冰袋融化，约四成果实变软发霉，申请部分退款",
          order_amount: 268,
          requested_amount: 120,
          refunded_amount: 0,
          claim_type: "partial_refund",
          merchant_offer_amount: 40,
          merchant_stance: "生鲜长途运输偶有轻微损耗，最多愿补偿 ¥40 退款，不同意退 ¥120。",
          negotiation_history: [
            {
              actor: "BUYER",
              action: "发起部分退款",
              amount: 120,
              summary: "冷链延迟 18 小时，收到时冰袋全化成水，约四成车厘子软烂发霉，申请按受损比例退款 ¥120。",
              at: "2026-12-23T19:45:00Z",
            },
            {
              actor: "MERCHANT",
              action: "提出折中退款方案",
              amount: 40,
              summary: "出库加放了双倍生物冰袋，寒潮导致中转延误，愿意补偿 ¥40。",
              at: "2026-12-23T21:10:00Z",
            },
            {
              actor: "PLATFORM",
              action: "协商破裂 · 升级平台仲裁",
              amount: null,
              summary: "双方就坏果赔付比例未达成一致（分歧差额 ¥80.00），申请平台介入裁决。",
              at: "2026-12-23T22:00:00Z",
            },
          ],
          tracking: "JD88412093",
          expected_weight_g: 2800,
          shipped_weight_g: 2760,
          pickup_at: "2026-12-21T06:00:00Z",
          delivered_at: "2026-12-23T19:00:00Z",
          claimed_at: "2026-12-23T19:45:00Z",
        },
        messages: [
          {
            id: 11,
            audience_scope: "BUYER_PRIVATE",
            sender: "BUYER",
            text: "收到时冰袋已经完全化成水，表层和底层大约四成车厘子发软发霉，申请退款 120 元。",
            created_at: "2026-12-25T05:21:00Z",
          },
          {
            id: 12,
            audience_scope: "BUYER_PRIVATE",
            sender: "ASSISTANT",
            text: "已记录您的情况，请保留开箱发霉照片及签收时间记录。",
            created_at: "2026-12-25T05:21:04Z",
          },
          {
            id: 13,
            audience_scope: "MERCHANT_PRIVATE",
            sender: "MERCHANT",
            text: "出库加放了双倍生物冰袋，物流因寒潮中转延误，愿意按核实比例协商补偿。",
            created_at: "2026-12-25T05:25:00Z",
          },
        ],
        evidence: [
          {
            id: 21,
            audience_scope: "BUYER_PRIVATE",
            raw_path: "raw-evidence/" + fakeHash("raw-fresh-1"),
            redacted_path: "redacted-evidence/" + fakeHash("red-fresh-1"),
            parsed: {
              text: "开箱照片显示冰袋完全融化，约四成车厘子发霉变软，运单 JD88412093",
              mime: "image/svg+xml",
              filename: "fresh_cherries_spoilage.png",
              preview_data_url: buildDemoEvidenceSvgDataUrl("fresh_spoilage"),
            },
            item: {
              id: ev2Buyer,
              audience_scope: "BUYER_PRIVATE",
              kind: "image",
              assertion: "damage",
              metadata_flags: [],
              observed_tracking: "JD88412093",
              observed_amount: null,
            },
          },
        ],
        dossier: null,
        assessment: {},
        chain: [],
        reviews: [],
        actions: [],
        traces: [
          {
            id: 10,
            name: "intake",
            created_at: "2026-12-25T05:21:04Z",
            attributes: {
              model_profile: "fast",
              prefix_hash: fakeHash("prefix-intake-fresh"),
              latency_ms: 96.2,
              prompt_cache_hit_tokens: 380,
              prompt_cache_miss_tokens: 140,
              compacted_turns: 0,
              recent_turns: 2,
              context_chars: 212,
              context_budget_chars: 3200,
              success: true,
            },
          },
        ],
      },
    ],
  ]);

  const outbox = [
    {
      id: 3,
      case_id: case1Id,
      routing_key: "case.adjudicated",
      status: "PUBLISHED",
      attempts: 1,
      created_at: "2026-12-24T09:20:06Z",
      published_at: "2026-12-24T09:20:07Z",
    },
    {
      id: 2,
      case_id: case1Id,
      routing_key: "case.frozen",
      status: "PUBLISHED",
      attempts: 1,
      created_at: "2026-12-24T09:20:01Z",
      published_at: "2026-12-24T09:20:02Z",
    },
    {
      id: 1,
      case_id: case2Id,
      routing_key: "case.evidence.uploaded",
      status: "PUBLISHED",
      attempts: 1,
      created_at: "2026-12-25T05:22:10Z",
      published_at: "2026-12-25T05:22:11Z",
    },
  ];

  const bandit = {
    observations: 4,
    critic_count: 2,
    lambda_cost: 0.12,
    approval_rate: 0.75,
  };

  function summary(c) {
    return clone({
      id: c.id,
      state: c.state,
      fencing_token: c.fencing_token,
      initiator: c.initiator,
      snapshot: c.snapshot,
      status: c.status,
      created_at: c.created_at,
      respondent_timeout: c.respondent_timeout,
      deadline: c.deadline,
      draft_hash: c.draft_hash,
    });
  }

  function detail(cid, scope = "ADMIN_AUDIT") {
    const c = cases.get(cid);
    if (!c) throw new Error("示例案件不存在");
    const base = summary(c);
    base.messages = clone(
      c.messages.filter(
        (m) => scope === "ADMIN_AUDIT" || m.audience_scope === scope,
      ),
    );
    base.evidence = clone(
      c.evidence.filter(
        (e) => scope === "ADMIN_AUDIT" || e.audience_scope === scope,
      ),
    );
    if (scope !== "ADMIN_AUDIT") return base;
    base.dossier = clone(c.dossier);
    base.assessment = clone(c.assessment);
    base.chain = clone(c.chain);
    base.reviews = clone(c.reviews);
    base.actions = clone(c.actions);
    return base;
  }

  function pushOutbox(cid, routingKey) {
    outbox.unshift({
      id: outbox.length + 1,
      case_id: cid,
      routing_key: routingKey,
      status: "PUBLISHED",
      attempts: 1,
      created_at: nowIso(),
      published_at: nowIso(),
    });
  }

  return {
    listCases: () => Array.from(cases.values()).map(summary),
    getCase: (cid, scope) => detail(cid, scope),
    getCaseTraces: (cid) => clone(cases.get(cid)?.traces || []),
    createCase: (order, initiator = "BUYER") => {
      const id = fakeHash(`demo-new-${++seq}-${Date.now()}`).slice(0, 32);
      const item = {
        id,
        state: "INTAKE_INITIATOR",
        fencing_token: 1,
        initiator,
        status: "OPEN",
        created_at: nowIso(),
        respondent_timeout: false,
        deadline: new Date(Date.now() + 48 * 3600 * 1000).toISOString(),
        draft_hash: null,
        snapshot: clone(order),
        messages: [],
        evidence: [],
        dossier: null,
        assessment: {},
        chain: [],
        reviews: [],
        actions: [],
        traces: [],
      };
      cases.set(id, item);
      return summary(item);
    },
    seedDemoCase: () => {
      const created = createDemoStore().getCase(case2Id, "ADMIN_AUDIT");
      const id = fakeHash(`demo-seed-${++seq}-${Date.now()}`).slice(0, 32);
      created.id = id;
      created.created_at = nowIso();
      created.traces = [];
      cases.set(id, created);
      return detail(id, "ADMIN_AUDIT");
    },
    updateCaseSnapshot: (cid, order) => {
      const c = cases.get(cid);
      if (!c || c.state !== "INTAKE_INITIATOR") {
        throw new Error("仅发起方接待阶段允许编辑订单快照");
      }
      c.snapshot = clone(order);
      c.fencing_token += 1;
      return detail(cid, "ADMIN_AUDIT");
    },
    cancelCase: (cid) => {
      const c = cases.get(cid);
      c.state = "CANCELLED";
      c.status = "CANCELLED";
      c.fencing_token += 1;
      return detail(cid, "ADMIN_AUDIT");
    },
    sendTurn: (cid, role, text) => {
      const c = cases.get(cid);
      const scope = `${role}_PRIVATE`;
      c.messages.push({
        id: ++seq,
        audience_scope: scope,
        sender: role,
        text,
        created_at: nowIso(),
      });
      c.messages.push({
        id: ++seq,
        audience_scope: scope,
        sender: "ASSISTANT",
        text:
          role === "MERCHANT"
            ? "已记录出库说明。请补充装箱清单、揽收重量与对应运单，便于核对发货情况。"
            : "已记录您的说明。请补充开箱照片、运单或订单凭证，便于核对时间和商品状态。",
        created_at: nowIso(),
      });
      if (c.state === "INTAKE_INITIATOR" && role === c.initiator) {
        c.state = "INTAKE_COUNTERPARTY";
      } else if (c.state === "INTAKE_COUNTERPARTY" && role !== c.initiator) {
        c.state = "EVIDENCE_COLLECTION";
      }
      const scopedCount = c.messages.filter((m) => m.audience_scope === scope).length;
      c.traces.push({
        id: ++seq,
        name: "intake",
        created_at: nowIso(),
        attributes: {
          model_profile: "offline",
          prefix_hash: fakeHash(`prefix-${cid}-${scope}`),
          latency_ms: 48.5,
          prompt_cache_hit_tokens: 320,
          prompt_cache_miss_tokens: 95,
          compacted_turns: Math.max(0, scopedCount - 8),
          recent_turns: Math.min(8, scopedCount),
          context_chars: Math.min(3200, scopedCount * 75),
          context_budget_chars: 3200,
          success: true,
        },
      });
      c.fencing_token += 1;
      return { ok: true };
    },
    uploadEvidenceText: (cid, role, assertion, text) => {
      const c = cases.get(cid);
      const eid = fakeHash(`ev-${cid}-${++seq}`).slice(0, 32);
      const trackMatch = text.match(/[A-Z]{2}\d{6,}/);
      c.evidence.push({
        id: ++seq,
        audience_scope: `${role}_PRIVATE`,
        raw_path: "raw-evidence/" + fakeHash(eid + "raw"),
        redacted_path: "redacted-evidence/" + fakeHash(eid + "red"),
        parsed: { text, mime: "text/plain" },
        item: {
          id: eid,
          audience_scope: `${role}_PRIVATE`,
          kind: "statement",
          assertion,
          metadata_flags: [],
          observed_tracking: trackMatch ? trackMatch[0] : null,
          observed_amount: null,
        },
      });
      pushOutbox(cid, "case.evidence.uploaded");
      return { id: eid };
    },
    uploadEvidenceFile: (cid, role, assertion, file, caption = "") => {
      const c = cases.get(cid);
      const eid = fakeHash(`evf-${cid}-${++seq}`).slice(0, 32);
      const text =
        caption?.trim() || `离线示例解析文件：${file?.name || "evidence.png"}`;
      const trackMatch = text.match(/[A-Z]{2}\d{6,}/);
      const isPdf = file?.type === "application/pdf";
      let previewUrl = null;
      if (!isPdf && typeof URL !== "undefined" && file instanceof Blob) {
        try {
          previewUrl = URL.createObjectURL(file);
        } catch {
          previewUrl = null;
        }
      }
      c.evidence.push({
        id: ++seq,
        audience_scope: `${role}_PRIVATE`,
        raw_path: "raw-evidence/" + fakeHash(eid + "raw"),
        redacted_path: "redacted-evidence/" + fakeHash(eid + "red"),
        parsed: {
          text,
          mime: file?.type || "image/png",
          filename: file?.name || "evidence.png",
          ...(previewUrl ? { preview_data_url: previewUrl } : {}),
        },
        item: {
          id: eid,
          audience_scope: `${role}_PRIVATE`,
          kind: isPdf ? "pdf" : "image",
          assertion,
          metadata_flags: [],
          observed_tracking: trackMatch ? trackMatch[0] : null,
          observed_amount: null,
        },
      });
      pushOutbox(cid, "case.evidence.uploaded");
      return { id: eid };
    },
    freezeCase: (cid) => {
      const c = cases.get(cid);
      if (c.state !== "EVIDENCE_COLLECTION") {
        throw new Error("需双方完成接待进入证据收集阶段后方可冻结");
      }
      const snap = c.snapshot;
      const evIds = c.evidence.map((e) => e.item.id);
      const matched = policies
        .filter((p) => !p.end_date)
        .sort((a, b) => scorePolicy(snap.issue + snap.title, b.text) - scorePolicy(snap.issue + snap.title, a.text))
        .slice(0, 3);
      const clausesMap = Object.fromEntries(matched.map((p) => [p.id, p.text]));
      const h = fakeHash(`dossier-${cid}-${c.fencing_token}`);
      c.dossier = {
        content_hash: h,
        payload: {
          as_of: new Date().toISOString().slice(0, 10),
          respondent_timeout: false,
          authorized_evidence_ids: evIds,
          active_policy_ids: matched.map((p) => p.id),
          order: clone(snap),
          branches: {
            logistics: {
              facts: [`实付 ¥${snap.order_amount}，申请 ¥${snap.requested_amount}`],
              conflicts:
                snap.expected_weight_g &&
                snap.shipped_weight_g != null &&
                Math.abs(snap.expected_weight_g - snap.shipped_weight_g) >
                  Math.max(30, snap.expected_weight_g * 0.15)
                  ? ["weight · 称重偏差超过容差"]
                  : [],
              gaps: [],
            },
            artifacts: {
              facts: c.evidence.map((e) => `${e.item.id} · ${e.item.kind} · ${e.item.assertion}`),
              conflicts: [],
              gaps: evIds.length === 0 ? ["缺少证据"] : [],
            },
            policy: { clauses: clausesMap },
          },
          matrix: {
            facts: [`实付 ¥${snap.order_amount}，申请 ¥${snap.requested_amount}`],
            conflicts: [],
            gaps: [],
            rows: [
              {
                kind: "facts",
                fact: `实付 ¥${snap.order_amount}，申请 ¥${snap.requested_amount}，已核对 ${evIds.length} 份证据`,
                evidence_refs: evIds,
                policy_clause_refs: matched.map((p) => p.id),
              },
            ],
          },
        },
      };
      c.state = "ADJUDICATION_FROZEN";
      c.status = "FROZEN";
      c.fencing_token += 1;
      c.traces.push({
        id: ++seq,
        name: "verification",
        created_at: nowIso(),
        attributes: { model_profile: "offline", latency_ms: 11.4, success: true },
      });
      pushOutbox(cid, "case.frozen");
      return detail(cid, "ADMIN_AUDIT");
    },
    freezeCaseOnTimeout: () => {
      throw new Error("离线示例：相对方截止时间尚未到期");
    },
    adjudicateCase: (cid) => {
      const c = cases.get(cid);
      const limit = Math.min(c.snapshot.order_amount, c.snapshot.requested_amount) - (c.snapshot.refunded_amount || 0);
      const dHash = fakeHash(`draft-${cid}-${c.fencing_token}`);
      c.assessment = {
        route: {
          action: "DIRECT",
          reason: "linucb-ucb",
          scores: { DIRECT: 0.784, CRITIC: 0.412 },
          features: {
            ratio: Math.min(1, c.snapshot.requested_amount / Math.max(1, c.snapshot.order_amount)),
            amount: 0.25,
            conflicts: 0,
            gaps: 0,
            meta_flags: 0,
            uncertainty: 0.14,
            repaired: 0,
            high_risk: 0,
          },
        },
        rewards: [
          { passed: true, reward_score: 1.0, violations: [], feedback_text: "核验通过" },
        ],
      };
      c.chain = [
        {
          kind: "DraftV1",
          parent_hash: c.dossier.content_hash,
          content_hash: dHash,
          payload: {
            recommendation: "REFUND",
            recommended_refund_amount: Math.max(0, limit),
            confidence: 0.91,
            rationale: "核验物流与有效政策条款后，无核心冲突，按可退上限建议支持退款。",
            evidence_refs: c.dossier.payload.authorized_evidence_ids,
            policy_clause_refs: c.dossier.payload.active_policy_ids.slice(0, 2),
          },
        },
      ];
      c.draft_hash = dHash;
      c.state = "HUMAN_REVIEW";
      c.status = "VERIFIED";
      c.fencing_token += 1;
      c.traces.push({
        id: ++seq,
        name: "draft",
        created_at: nowIso(),
        attributes: {
          model_profile: "fast",
          prefix_hash: fakeHash(`adj-${cid}`),
          latency_ms: 420.6,
          prompt_cache_hit_tokens: 980,
          prompt_cache_miss_tokens: 340,
          success: true,
        },
      });
      pushOutbox(cid, "case.adjudicated");
      return summary(c);
    },
    submitReview: (cid, body) => {
      const c = cases.get(cid);
      c.fencing_token += 1;
      if (body.decision === "MODIFY_AND_APPROVE") {
        const prev = c.chain.at(-1);
        const nextPayload = {
          ...prev.payload,
          recommended_refund_amount: body.amount,
          recommendation: body.amount > 0 ? "REFUND" : "DENY",
        };
        const h = fakeHash(`human-${cid}-${c.fencing_token}`);
        c.chain.push({
          kind: "HumanRevision",
          parent_hash: prev.content_hash,
          content_hash: h,
          payload: nextPayload,
        });
        c.draft_hash = h;
      }
      if (body.decision === "REQUEST_MORE_EVIDENCE") {
        c.state = "EVIDENCE_COLLECTION";
        c.status = "REQUEST_MORE_EVIDENCE";
        c.draft_hash = null;
      } else if (body.decision === "REJECT") {
        c.state = "REJECTED";
        c.status = "REJECTED";
      } else if (body.decision === "ESCALATE_MANUAL") {
        c.state = "ESCALATED_MANUAL";
        c.status = "ESCALATED_MANUAL";
      } else {
        c.status = "APPROVED";
      }
      const rev = {
        id: c.reviews.length + 1,
        decision: body.decision,
        comment: body.comment || "",
        draft_hash: c.draft_hash || body.draft_hash,
        fencing_token: c.fencing_token,
        expires_at: new Date(Date.now() + 24 * 3600 * 1000).toISOString(),
      };
      c.reviews.push(rev);
      bandit.observations += 1;
      return { review_id: rev.id, draft_hash: rev.draft_hash, fencing_token: rev.fencing_token, decision: rev.decision };
    },
    expireApproval: () => {
      throw new Error("离线示例：当前审批仍在有效期内，尚未过期");
    },
    executeSettlement: (cid, body) => {
      const c = cases.get(cid);
      const existing = c.actions.find((a) => a.kind === "SETTLE");
      if (existing) {
        return { action_id: existing.id, receipt: existing.receipt, draft_hash: existing.draft_hash, fencing_token: c.fencing_token };
      }
      const amount = c.chain.at(-1)?.payload?.recommended_refund_amount ?? 0;
      c.state = "EXECUTED";
      c.status = "EXECUTED";
      c.fencing_token += 1;
      const act = {
        id: c.actions.length + 1,
        kind: "SETTLE",
        amount,
        draft_hash: body.draft_hash,
        receipt: {
          provider: "demo-simulator",
          external_id: fakeHash(`settle-${cid}-${body.review_id}`),
          operation: "SETTLE",
          amount,
        },
      };
      c.actions.push(act);
      pushOutbox(cid, "case.settlement.executed");
      return { action_id: act.id, receipt: act.receipt, draft_hash: act.draft_hash, fencing_token: c.fencing_token };
    },
    compensateSettlement: (cid, body) => {
      const c = cases.get(cid);
      const settle = c.actions.find((a) => a.id === body.action_id && a.kind === "SETTLE");
      if (!settle) throw new Error("无可冲正结算记录");
      c.state = "CLOSED";
      c.status = "COMPENSATED";
      c.fencing_token += 1;
      const rev = {
        id: c.actions.length + 1,
        kind: "REVERSE",
        amount: settle.amount,
        draft_hash: c.draft_hash,
        receipt: {
          provider: "demo-simulator",
          external_id: fakeHash(`reverse-${cid}-${settle.id}`),
          operation: "REVERSE",
          amount: settle.amount,
        },
      };
      c.actions.push(rev);
      pushOutbox(cid, "case.settlement.compensated");
      return { action_id: rev.id, receipt: rev.receipt, draft_hash: rev.draft_hash, fencing_token: c.fencing_token };
    },
    listPolicies: ({ activeOnly = true, asOf = "" } = {}) => {
      const day = asOf || new Date().toISOString().slice(0, 10);
      return clone(
        policies.filter(
          (p) => !activeOnly || (p.effective_date <= day && (!p.end_date || day < p.end_date)),
        ),
      );
    },
    upsertPolicy: (pol) => {
      const idx = policies.findIndex((p) => p.id === pol.id);
      if (idx >= 0) policies[idx] = clone(pol);
      else policies.unshift(clone(pol));
      return clone(pol);
    },
    searchPolicies: ({ q, asOf = "", k = 4 }) => {
      const day = asOf || new Date().toISOString().slice(0, 10);
      const valid = policies.filter(
        (p) => p.effective_date <= day && (!p.end_date || day < p.end_date),
      );
      return clone(
        valid
          .sort((a, b) => scorePolicy(q, b.text) - scorePolicy(q, a.text))
          .slice(0, k),
      );
    },
    listMcpTools: () => ({
      tools: [
        { name: "evidence_metadata", description: "evidence metadata", annotations: { readOnlyHint: true } },
        { name: "logistics_timeline", description: "logistics timeline", annotations: { readOnlyHint: true } },
        { name: "order_lookup", description: "order lookup", annotations: { readOnlyHint: true } },
        { name: "policy_search", description: "policy search", annotations: { readOnlyHint: true } },
      ],
    }),
    callMcpTool: (cid, role, name, args = {}) => {
      const c = cases.get(cid);
      if (!c) throw new Error("案件不存在");
      if (!["INTAKE_INITIATOR", "INTAKE_COUNTERPARTY", "EVIDENCE_COLLECTION"].includes(c.state)) {
        throw new Error("outside agent capability（该案件已冻结/完结，接待期只读工具被 Profile 默认拒绝）");
      }
      if (name === "policy_search") {
        const day = new Date().toISOString().slice(0, 10);
        const hits = policies
          .filter((p) => p.effective_date <= day && (!p.end_date || day < p.end_date))
          .sort((a, b) => scorePolicy(args.query || "", b.text) - scorePolicy(args.query || "", a.text))
          .slice(0, 4);
        return { structuredContent: { result: Object.fromEntries(hits.map((h) => [h.id, h.text])) }, isError: false };
      }
      if (name === "evidence_metadata") {
        const scope = `${role}_PRIVATE`;
        return {
          structuredContent: {
            result: c.evidence
              .filter((e) => e.audience_scope === scope)
              .map((e) => ({
                id: e.item.id,
                kind: e.item.kind,
                assertion: e.item.assertion,
                metadata_flags: e.item.metadata_flags,
              })),
          },
          isError: false,
        };
      }
      if (name === "order_lookup") {
        const { title, category, order_amount, requested_amount } = c.snapshot;
        return { structuredContent: { result: { title, category, order_amount, requested_amount } }, isError: false };
      }
      const { tracking, expected_weight_g, shipped_weight_g, pickup_at, delivered_at } = c.snapshot;
      return { structuredContent: { result: { tracking, expected_weight_g, shipped_weight_g, pickup_at, delivered_at } }, isError: false };
    },
    getBanditMetrics: () => clone(bandit),
    getHealth: () => ({
      status: "ok",
      components: {
        database: "demo-in-memory",
        vector_store: "demo-rrf",
        object_store: "demo-local",
        redis: "demo-simulated",
        rabbitmq: "demo-outbox",
        mcp: "fastmcp-demo",
        llm_mode: "standalone-demo",
      },
    }),
    getOutboxStatus: () => ({
      broker_status: "demo-ok",
      total: outbox.length,
      counts: {
        PENDING: outbox.filter((o) => o.status === "PENDING").length,
        PUBLISHED: outbox.filter((o) => o.status === "PUBLISHED").length,
        FAILED: outbox.filter((o) => o.status === "FAILED").length,
      },
      recent: clone(outbox.slice(0, 20)),
    }),
    replayOutbox: () => ({ replayed: 0, broker_status: "demo-ok" }),
  };
}
