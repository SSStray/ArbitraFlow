import test from "node:test";
import assert from "node:assert/strict";
import {
  formatErrorDetail,
  isDemoMode,
  setDemoMode,
  listCases,
  getHealth,
} from "./client.js";

test("formatErrorDetail maps HTTP 401/403, FastAPI 422 arrays, and plain details", () => {
  assert.match(formatErrorDetail(403, "scope denied"), /管理员审核令牌/);
  assert.equal(
    formatErrorDetail(422, [{ loc: ["body", "order", "amount"], msg: "must be >= 0" }]),
    "order.amount: must be >= 0",
  );
  assert.equal(formatErrorDetail(409, "stale fencing token"), "stale fencing token");
  assert.equal(formatErrorDetail(500, null), "请求未成功（HTTP 500）");
});

test("client routes transparently to standalone demo engine when demoMode is enabled", async () => {
  setDemoMode(true);
  try {
    assert.equal(isDemoMode(), true);
    const cases = await listCases();
    assert.ok(Array.isArray(cases) && cases.length >= 2);
    const health = await getHealth();
    assert.equal(health.status, "ok");
    assert.equal(health.components.llm_mode, "standalone-demo");
  } finally {
    setDemoMode(false);
  }
});
