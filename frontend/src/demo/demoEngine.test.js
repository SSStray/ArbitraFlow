import test from "node:test";
import assert from "node:assert/strict";
import { createDemoStore } from "./demoEngine.js";

test("demo engine enforces strict cross-party scope isolation on cases and MCP tools", () => {
  const store = createDemoStore();
  const cases = store.listCases();
  const intakeCase = cases.find((c) => c.state === "EVIDENCE_COLLECTION");
  assert.ok(intakeCase);

  const buyerView = store.getCase(intakeCase.id, "BUYER_PRIVATE");
  const merchantView = store.getCase(intakeCase.id, "MERCHANT_PRIVATE");
  const sharedView = store.getCase(intakeCase.id, "SHARED_FROZEN");

  assert.ok(buyerView.messages.every((m) => m.audience_scope === "BUYER_PRIVATE"));
  assert.ok(merchantView.messages.every((m) => m.audience_scope === "MERCHANT_PRIVATE"));
  assert.equal(sharedView.messages.length, 0);
  assert.equal(buyerView.dossier, undefined);

  const buyerMcp = store.callMcpTool(intakeCase.id, "BUYER", "evidence_metadata");
  const merchantMcp = store.callMcpTool(intakeCase.id, "MERCHANT", "evidence_metadata");
  assert.equal(buyerMcp.structuredContent.result.length, 1);
  assert.equal(merchantMcp.structuredContent.result.length, 0);
});

test("demo engine supports as_of time-window policy filtering and full lifecycle through compensation", () => {
  const store = createDemoStore();
  const v2Hits = store.searchPolicies({ q: "电子产品缺配件", asOf: "2026-12-25", k: 2 });
  const v1Hits = store.searchPolicies({ q: "电子产品缺配件", asOf: "2024-06-01", k: 2 });
  assert.ok(v2Hits.some((p) => p.id.endsWith("-v2")));
  assert.ok(v1Hits.some((p) => p.id.endsWith("-v1")));

  const created = store.createCase(
    {
      title: "测试商品",
      category: "electronics",
      issue: "缺配件",
      order_amount: 500,
      requested_amount: 200,
      refunded_amount: 0,
      tracking: "SF1000001",
    },
    "BUYER",
  );
  store.sendTurn(created.id, "BUYER", "缺少配件");
  store.sendTurn(created.id, "MERCHANT", "已核查出库");
  store.uploadEvidenceText(created.id, "BUYER", "shortage", "开箱缺件 SF1000001");
  store.freezeCase(created.id);
  store.adjudicateCase(created.id);

  const ready = store.getCase(created.id, "ADMIN_AUDIT");
  assert.equal(ready.state, "HUMAN_REVIEW");
  const rev = store.submitReview(created.id, {
    decision: "APPROVE",
    comment: "同意",
    draft_hash: ready.draft_hash,
    fencing_token: ready.fencing_token,
  });
  const settled = store.executeSettlement(created.id, {
    review_id: rev.review_id,
    draft_hash: rev.draft_hash,
    fencing_token: rev.fencing_token,
  });
  const idempotentRepeat = store.executeSettlement(created.id, {
    review_id: rev.review_id,
    draft_hash: rev.draft_hash,
    fencing_token: rev.fencing_token,
  });
  assert.equal(settled.action_id, idempotentRepeat.action_id);

  const comp = store.compensateSettlement(created.id, {
    action_id: settled.action_id,
    fencing_token: settled.fencing_token,
  });
  assert.equal(comp.receipt.operation, "REVERSE");
  assert.equal(store.getCase(created.id, "ADMIN_AUDIT").state, "CLOSED");
  assert.ok(store.getOutboxStatus().counts.PUBLISHED >= 4);
});
