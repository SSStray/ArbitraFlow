import test from "node:test";
import assert from "node:assert/strict";
import {
  calcNegotiationGap,
  humanizeConflict,
  buildDualPartyNotices,
  getEvidencePreviewUrl,
  buildDemoEvidenceSvgDataUrl,
} from "./arbitrationHelpers.js";

test("calcNegotiationGap computes gap and rounds cleanly from negotiation history", () => {
  const res = calcNegotiationGap({
    requested_amount: 399,
    merchant_offer_amount: 0,
    negotiation_history: [
      { actor: "BUYER", action: "申退", amount: 399, summary: "缺件", at: "2026-01-16T11:00:00Z" },
      { actor: "MERCHANT", action: "拒绝", amount: 0, summary: "完整", at: "2026-01-16T13:00:00Z" },
      { actor: "BUYER", action: "二轮", amount: 399, summary: "补图", at: "2026-01-16T15:00:00Z" },
      { actor: "MERCHANT", action: "再拒", amount: 0, summary: "不退", at: "2026-01-16T16:00:00Z" },
      { actor: "PLATFORM", action: "升级", amount: null, summary: "介入", at: "2026-01-16T16:30:00Z" },
    ],
  });
  assert.equal(res.buyerAmount, 399);
  assert.equal(res.merchantAmount, 0);
  assert.equal(res.gap, 399);
  assert.equal(res.rounds, 2);
  assert.equal(res.hasHistory, true);
});

test("humanizeConflict translates technical conflict strings to plain arbitrator language", () => {
  const w = humanizeConflict("weight · 称重偏差超过容差", {
    expected_weight_g: 620,
    shipped_weight_g: 310,
  });
  assert.equal(w.tag, "称重异常");
  assert.match(w.title, /310g.*620g.*50%/);

  const t = humanizeConflict("tracking · SF52006178 运单不符", {
    tracking: "SF52006177",
  });
  assert.equal(t.tag, "运单不符");
  assert.match(t.title, /SF52006178.*SF52006177/);
});

test("buildDualPartyNotices respects ceiling and drafts separate buyer and merchant texts", () => {
  const notices = buildDualPartyNotices({
    caseData: {
      snapshot: {
        title: "无线降噪耳机 Pro",
        tracking: "SF52006177",
        order_amount: 1299,
        requested_amount: 399,
        refunded_amount: 0,
        expected_weight_g: 620,
        shipped_weight_g: 310,
      },
    },
    decision: "MODIFY_AND_APPROVE",
    amount: 9999,
    comment: "依据称重差异核定",
  });
  // Must clamp amount to refund ceiling ¥399.00
  assert.match(notices.buyerNotice, /¥399\.00/);
  assert.match(notices.merchantNotice, /¥399\.00/);
  assert.match(notices.merchantNotice, /平台判责执行通知/);
  assert.match(notices.buyerNotice, /平台仲裁结果通知/);
});

test("getEvidencePreviewUrl resolves both demo SVG data URLs and live scoped content endpoints", () => {
  const demoUrl = buildDemoEvidenceSvgDataUrl("buyer_unboxing");
  assert.ok(demoUrl.startsWith("data:image/svg+xml"));

  assert.equal(
    getEvidencePreviewUrl("case1", { parsed: { preview_data_url: demoUrl }, item: { id: "e1", kind: "image" } }),
    demoUrl,
  );
  assert.equal(
    getEvidencePreviewUrl("case1", { parsed: {}, item: { id: "e1", kind: "image" } }, "ADMIN_AUDIT"),
    "/api/cases/case1/evidence/e1/content?scope=ADMIN_AUDIT",
  );
  assert.equal(
    getEvidencePreviewUrl("case1", { parsed: {}, item: { id: "e2", kind: "statement" } }),
    null,
  );
});
