const TOKEN_STORAGE_KEY = "arbitraflow_admin_token";

let authToken =
  typeof window !== "undefined"
    ? window.sessionStorage.getItem(TOKEN_STORAGE_KEY) || ""
    : "";

export function getAuthToken() {
  return authToken;
}

export function setAuthToken(value) {
  authToken = (value || "").trim();
  if (typeof window !== "undefined") {
    if (authToken) window.sessionStorage.setItem(TOKEN_STORAGE_KEY, authToken);
    else window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export function clearAuthToken() {
  setAuthToken("");
}

export function authHeaders() {
  return authToken ? { Authorization: "Bearer " + authToken } : {};
}

function formatErrorDetail(status, detail) {
  if (status === 401 || status === 403) {
    return "请使用有效的管理员审核令牌登录";
  }
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        const loc = Array.isArray(item.loc) ? item.loc.slice(1).join(".") : "";
        return loc ? `${loc}: ${item.msg}` : item.msg;
      })
      .join("；");
  }
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  return `请求未成功（HTTP ${status}）`;
}

export class ApiError extends Error {
  constructor(message, status, detail) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export async function request(
  path,
  { method = "GET", body, idempotencyKey, signal } = {},
) {
  const isForm = body instanceof FormData;
  const headers = {
    ...authHeaders(),
    ...(!isForm && body !== undefined
      ? { "Content-Type": "application/json" }
      : {}),
    ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {}),
  };

  const response = await fetch("/api" + path, {
    method,
    headers,
    signal,
    body:
      body === undefined
        ? undefined
        : isForm
          ? body
          : JSON.stringify(body),
  });

  let payload = null;
  const text = await response.text();
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = { detail: text };
    }
  }

  if (!response.ok) {
    throw new ApiError(
      formatErrorDetail(response.status, payload?.detail),
      response.status,
      payload?.detail,
    );
  }
  return payload;
}

// Cases CRUD
export const listCases = () => request("/cases");

export const createCase = (order, initiator = "BUYER") =>
  request("/cases", { method: "POST", body: { order, initiator } });

export const seedDemoCase = () =>
  request("/cases/seed-demo", { method: "POST", body: {} });

export const getCase = (cid, scope = "ADMIN_AUDIT") =>
  request(`/cases/${encodeURIComponent(cid)}?scope=${encodeURIComponent(scope)}`);

export const updateCaseSnapshot = (cid, order, fencingToken) =>
  request(`/cases/${encodeURIComponent(cid)}`, {
    method: "PATCH",
    body: { order, fencing_token: fencingToken },
  });

export const cancelCase = (cid) =>
  request(`/cases/${encodeURIComponent(cid)}`, { method: "DELETE" });

// Intake, Evidence & Adjudication Lifecycle
export const sendTurn = (cid, actorRole, text, idempotencyKey) =>
  request(`/cases/${encodeURIComponent(cid)}/turns`, {
    method: "POST",
    body: { actor_role: actorRole, text },
    idempotencyKey: idempotencyKey || crypto.randomUUID(),
  });

export const uploadEvidenceFile = (cid, actorRole, assertion, file) => {
  const data = new FormData();
  data.append("file", file);
  data.append("actor_role", actorRole);
  data.append("assertion", assertion);
  return request(`/cases/${encodeURIComponent(cid)}/evidence`, {
    method: "POST",
    body: data,
  });
};

export const uploadEvidenceText = (cid, actorRole, assertion, text) =>
  request(`/cases/${encodeURIComponent(cid)}/evidence`, {
    method: "POST",
    body: { actor_role: actorRole, assertion, text },
  });

export const freezeCase = (cid) =>
  request(`/cases/${encodeURIComponent(cid)}/freeze`, {
    method: "POST",
    body: {},
  });

export const freezeCaseOnTimeout = (cid) =>
  request(`/cases/${encodeURIComponent(cid)}/freeze-on-timeout`, {
    method: "POST",
    body: {},
  });

export const adjudicateCase = (cid) =>
  request(`/cases/${encodeURIComponent(cid)}/adjudicate`, {
    method: "POST",
    body: {},
  });

export const submitReview = (cid, body, idempotencyKey) =>
  request(`/cases/${encodeURIComponent(cid)}/review`, {
    method: "POST",
    body,
    idempotencyKey,
  });

export const expireApproval = (cid) =>
  request(`/cases/${encodeURIComponent(cid)}/expire-approval`, {
    method: "POST",
    body: {},
  });

export const executeSettlement = (cid, body, idempotencyKey) =>
  request(`/cases/${encodeURIComponent(cid)}/execute`, {
    method: "POST",
    body,
    idempotencyKey,
  });

export const compensateSettlement = (cid, body, idempotencyKey) =>
  request(`/cases/${encodeURIComponent(cid)}/compensate`, {
    method: "POST",
    body,
    idempotencyKey,
  });

// Traces & SSE Events
export const getCaseTraces = (cid) =>
  request(`/cases/${encodeURIComponent(cid)}/traces`);

export function subscribeCaseEvents(
  cid,
  scope = "ADMIN_AUDIT",
  { onEvent, onStatus },
) {
  let cursor = 0;
  let timer = null;
  const controller = new AbortController();

  async function connect() {
    try {
      const res = await fetch(
        `/api/cases/${encodeURIComponent(cid)}/events?scope=${encodeURIComponent(scope)}`,
        {
          headers: { ...authHeaders(), "Last-Event-ID": String(cursor) },
          signal: controller.signal,
        },
      );
      if (!res.ok) throw new Error("SSE stream unavailable");
      const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
      let buf = "";
      onStatus?.(true);
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        const parts = (buf + value).split("\n\n");
        buf = parts.pop() || "";
        for (const part of parts) {
          const line = part.split("\n").find((l) => l.startsWith("data: "));
          if (!line) continue;
          try {
            const item = JSON.parse(line.slice(6));
            if (typeof item.id === "number") cursor = Math.max(cursor, item.id);
            onEvent?.(item);
          } catch {
            // ignore malformed heartbeat chunks
          }
        }
      }
    } catch {
      // reconnect below unless aborted
    }
    if (!controller.signal.aborted) {
      onStatus?.(false);
      timer = setTimeout(connect, 1800);
    }
  }

  connect();
  return () => {
    controller.abort();
    if (timer) clearTimeout(timer);
  };
}

// Policies (Versioned RRF Hybrid RAG)
export const listPolicies = ({ activeOnly = true, asOf = "" } = {}) => {
  const params = new URLSearchParams({ active_only: String(activeOnly) });
  if (asOf) params.set("as_of", asOf);
  return request(`/policies?${params.toString()}`);
};

export const upsertPolicy = (policy) =>
  request("/policies", { method: "POST", body: policy });

export const searchPolicies = ({ q, asOf = "", k = 4 }) => {
  const params = new URLSearchParams({ q, k: String(k) });
  if (asOf) params.set("as_of", asOf);
  return request(`/policies/search?${params.toString()}`);
};

// FastMCP Tools Sandbox
export const listMcpTools = () => request("/mcp/tools");

export const callMcpTool = (cid, actorRole, name, args = {}) =>
  request(`/cases/${encodeURIComponent(cid)}/mcp/call`, {
    method: "POST",
    body: { actor_role: actorRole, name, arguments: args },
  });

// Governance & System Health
export const getBanditMetrics = () => request("/bandit/metrics");
export const getHealth = () => request("/health");
