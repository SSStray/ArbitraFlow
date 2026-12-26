#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${ARBITRAFLOW_BASE_URL:-http://127.0.0.1:${FRONTEND_PORT:-5173}}"
AUTH_HEADER=()
if [[ -n "${ARBITRAFLOW_ADMIN_TOKEN:-}" ]]; then
  AUTH_HEADER=(-H "Authorization: Bearer ${ARBITRAFLOW_ADMIN_TOKEN}")
fi

echo "==> [1/9] Checking /api/health at ${BASE_URL}"
HEALTH=$(curl -fsS "${BASE_URL}/api/health")
echo "$HEALTH" | grep -q '"status":"ok"'

echo "==> [2/9] Creating custom dispute case"
CID=$(curl -fsS -X POST "${BASE_URL}/api/cases" "${AUTH_HEADER[@]}" \
  -H "Content-Type: application/json" \
  -d '{
    "initiator": "BUYER",
    "order": {
      "title": "StackTest 降噪耳机 · 缺充电盒",
      "category": "electronics",
      "issue": "开箱缺少充电盒且称重偏差 50%",
      "order_amount": 1000,
      "requested_amount": 300,
      "refunded_amount": 0,
      "tracking": "SF99887766",
      "expected_weight_g": 600,
      "shipped_weight_g": 300,
      "pickup_at": "2026-12-20T08:00:00Z",
      "delivered_at": "2026-12-22T10:00:00Z",
      "claimed_at": "2026-12-22T11:00:00Z"
    }
  }' | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
echo "    Created case: ${CID}"

echo "==> [3/9] Verifying dual-party intake & cross-scope isolation"
curl -fsS -X POST "${BASE_URL}/api/cases/${CID}/turns" "${AUTH_HEADER[@]}" \
  -H "Content-Type: application/json" -H "Idempotency-Key: smoke-b-${CID}" \
  -d '{"actor_role":"BUYER","text":"买家私有陈述：开箱缺充电盒。"}' >/dev/null
curl -fsS -X POST "${BASE_URL}/api/cases/${CID}/evidence" "${AUTH_HEADER[@]}" \
  -H "Content-Type: application/json" \
  -d '{"actor_role":"BUYER","assertion":"shortage","text":"开箱照片记录缺件，运单 SF99887766"}' >/dev/null

python3 - "${BASE_URL}" "${CID}" "${ARBITRAFLOW_ADMIN_TOKEN:-}" <<'PY'
import json, sys, urllib.request
base, cid, tok = sys.argv[1:4]
headers = {"Authorization": f"Bearer {tok}"} if tok else {}
def get(path):
    req = urllib.request.Request(base + path, headers=headers)
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())
def post(path, body):
    req = urllib.request.Request(
        base + path,
        data=json.dumps(body).encode(),
        headers={**headers, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())

b_view = get(f"/api/cases/{cid}?scope=BUYER_PRIVATE")
m_view = get(f"/api/cases/{cid}?scope=MERCHANT_PRIVATE")
assert len(b_view["messages"]) >= 1 and len(b_view["evidence"]) == 1
assert len(m_view["messages"]) == 0 and len(m_view["evidence"]) == 0

b_mcp = post(f"/api/cases/{cid}/mcp/call", {"actor_role": "BUYER", "name": "evidence_metadata", "arguments": {}})
m_mcp = post(f"/api/cases/{cid}/mcp/call", {"actor_role": "MERCHANT", "name": "evidence_metadata", "arguments": {}})
assert len(b_mcp["structuredContent"]["result"]) == 1
assert len(m_mcp["structuredContent"]["result"]) == 0
print("    Scope & FastMCP isolation verified OK")
PY

echo "==> [4/9] Verifying time-window RRF policy filtering (v2 vs historical v1)"
python3 - "${BASE_URL}" "${ARBITRAFLOW_ADMIN_TOKEN:-}" <<'PY'
import json, sys, urllib.parse, urllib.request
base, tok = sys.argv[1:3]
headers = {"Authorization": f"Bearer {tok}"} if tok else {}
q = urllib.parse.quote("电子产品缺配件")
def get(path):
    req = urllib.request.Request(base + path, headers=headers)
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())
v2 = get(f"/api/policies/search?q={q}&as_of=2026-12-25&k=3")
v1 = get(f"/api/policies/search?q={q}&as_of=2024-06-01&k=3")
assert any(x["id"].endswith("-v2") for x in v2), v2
assert any(x["id"].endswith("-v1") for x in v1), v1
print("    RRF as_of time-window filtering verified OK")
PY

echo "==> [5/9] Completing merchant turn, freezing dossier & adjudicating"
curl -fsS -X POST "${BASE_URL}/api/cases/${CID}/turns" "${AUTH_HEADER[@]}" \
  -H "Content-Type: application/json" -H "Idempotency-Key: smoke-m-${CID}" \
  -d '{"actor_role":"MERCHANT","text":"商家私有陈述：仓库出库完整。"}' >/dev/null
curl -fsS -X POST "${BASE_URL}/api/cases/${CID}/freeze" "${AUTH_HEADER[@]}" \
  -H "Content-Type: application/json" -d '{}' >/dev/null
curl -fsS -X POST "${BASE_URL}/api/cases/${CID}/adjudicate" "${AUTH_HEADER[@]}" \
  -H "Content-Type: application/json" -d '{}' >/dev/null

echo "==> [6/9] Submitting human review & verifying idempotent settlement + compensation"
python3 - "${BASE_URL}" "${CID}" "${ARBITRAFLOW_ADMIN_TOKEN:-}" <<'PY'
import json, sys, urllib.request
base, cid, tok = sys.argv[1:4]
base_headers = {"Authorization": f"Bearer {tok}"} if tok else {}
def req(method, path, body=None, idem=None):
    headers = dict(base_headers)
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode()
    if idem:
        headers["Idempotency-Key"] = idem
    r = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(r) as resp:
        return json.loads(resp.read())

case = req("GET", f"/api/cases/{cid}")
assert case["state"] == "HUMAN_REVIEW" and case["status"] == "VERIFIED"
rev = req("POST", f"/api/cases/{cid}/review", {
    "decision": "MODIFY_AND_APPROVE",
    "amount": 150.0,
    "comment": "stack smoke test",
    "draft_hash": case["draft_hash"],
    "fencing_token": case["fencing_token"],
}, idem=f"smoke-rev-{cid}")
exec_body = {"review_id": rev["review_id"], "draft_hash": rev["draft_hash"], "fencing_token": rev["fencing_token"]}
a1 = req("POST", f"/api/cases/{cid}/execute", exec_body, idem=f"smoke-exec-{cid}")
a2 = req("POST", f"/api/cases/{cid}/execute", exec_body, idem=f"smoke-exec-{cid}")
assert a1["action_id"] == a2["action_id"], "idempotent execution mismatch"
comp = req("POST", f"/api/cases/{cid}/compensate", {
    "action_id": a1["action_id"],
    "fencing_token": a1["fencing_token"],
}, idem=f"smoke-comp-{cid}")
assert comp["receipt"]["operation"] == "REVERSE"
final_case = req("GET", f"/api/cases/{cid}")
assert final_case["state"] == "CLOSED" and final_case["status"] == "COMPENSATED"
print(f"    Settlement #{a1['action_id']} + idempotent retry + REVERSE #{comp['action_id']} verified OK")
PY

echo "==> [7/9] Checking Outbox ops ledger & replay endpoint"
curl -fsS "${BASE_URL}/api/ops/outbox" "${AUTH_HEADER[@]}" | grep -q '"counts"'
curl -fsS -X POST "${BASE_URL}/api/ops/outbox/replay" "${AUTH_HEADER[@]}" \
  -H "Content-Type: application/json" -d '{}' | grep -q '"replayed"'

echo "==> [8/9] Checking Bandit routing metrics"
curl -fsS "${BASE_URL}/api/bandit/metrics" "${AUTH_HEADER[@]}" | grep -q '"observations"'

echo "==> [9/9] Verifying seeded negotiation history & scoped PNG evidence image preview"
python3 - "${BASE_URL}" "${ARBITRAFLOW_ADMIN_TOKEN:-}" <<'PY'
import json, sys, urllib.error, urllib.request
base, tok = sys.argv[1:3]
admin_hdr = {"Authorization": f"Bearer {tok}"} if tok else {}
req = urllib.request.Request(
    base + "/api/cases/seed-demo",
    data=b"{}",
    headers={**admin_hdr, "Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req) as resp:
    seeded = json.loads(resp.read())

cid = seeded["id"]
assert len(seeded["snapshot"]["negotiation_history"]) >= 4
buyer_ev = next(e for e in seeded["evidence"] if e["audience_scope"] == "BUYER_PRIVATE")
merchant_ev = next(e for e in seeded["evidence"] if e["audience_scope"] == "MERCHANT_PRIVATE")

# Admin preview returns PNG
img_req = urllib.request.Request(
    f"{base}/api/cases/{cid}/evidence/{buyer_ev['item']['id']}/content",
    headers=admin_hdr,
)
with urllib.request.urlopen(img_req) as resp:
    body = resp.read()
    assert resp.headers.get("Content-Type", "").startswith("image/png")
    assert body.startswith(b"\x89PNG\r\n\x1a\n")

# Cross-party scope denied (403)
buyer_hdr = {"Authorization": f"Bearer {seeded['party_tokens']['BUYER_PRIVATE']}"}
bad_req = urllib.request.Request(
    f"{base}/api/cases/{cid}/evidence/{merchant_ev['item']['id']}/content?scope=BUYER_PRIVATE",
    headers=buyer_hdr,
)
try:
    urllib.request.urlopen(bad_req)
    raise AssertionError("expected 403 for cross-scope evidence download")
except urllib.error.HTTPError as exc:
    assert exc.code == 403, f"expected 403, got {exc.code}"
print(f"    Seeded case {cid[:8]} negotiation history + PNG preview + 403 cross-scope verified OK")
PY

echo "ALL FULL-STACK SMOKE CHECKS PASSED."
