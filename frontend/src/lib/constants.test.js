import test from "node:test";
import assert from "node:assert/strict";
import {
  CASE_PRESETS,
  VERIFIER_GUARDRAILS,
  calcRefundLimit,
  caseNumber,
  shortHash,
} from "./constants.js";

test("calcRefundLimit enforces order ceiling and prior refunds in exact cents", () => {
  assert.equal(
    calcRefundLimit({ order_amount: 1299, requested_amount: 399, refunded_amount: 0 }),
    399,
  );
  assert.equal(
    calcRefundLimit({ order_amount: 100.1, requested_amount: 250, refunded_amount: 20.05 }),
    80.05,
  );
  assert.equal(
    calcRefundLimit({ order_amount: 100, requested_amount: 80, refunded_amount: 95 }),
    0,
  );
});

test("caseNumber and shortHash format identifiers cleanly", () => {
  assert.equal(caseNumber("ed9495c4d5114bb28f6335f5e2b612ff"), "AF-ED9495C4");
  assert.equal(caseNumber(""), "—");
  assert.equal(shortHash("abcdef1234567890fedcba9876543210", 6, 4), "abcdef…3210");
});

test("all 6 zero-token guardrails map to non-empty backend violation codes", () => {
  assert.equal(VERIFIER_GUARDRAILS.length, 6);
  for (const g of VERIFIER_GUARDRAILS) {
    assert.ok(Array.isArray(g.codes) && g.codes.length >= 1);
  }
});

test("create-case scenario presets carry valid order snapshots", () => {
  assert.ok(CASE_PRESETS.length >= 3);
  for (const preset of CASE_PRESETS) {
    assert.ok(preset.order.title && preset.order.issue);
    assert.ok(preset.order.order_amount > 0);
    assert.ok(preset.order.requested_amount >= 0);
  }
});
