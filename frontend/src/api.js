const API_BASE = import.meta.env.VITE_API_BASE || "/api/v1";

export async function authenticateWithApiKey(apiKey) {
  const res = await fetch(`${API_BASE}/auth/token`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ api_key: apiKey }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Authentication failed (${res.status})`);
  }
  return res.json();
}

async function authFetch(path, token, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...(options.headers || {}),
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Request failed (${res.status})`);
  }
  return res;
}

export async function fetchOverview(token) {
  const res = await authFetch("/analytics/overview", token);
  return res.json();
}

export async function fetchCalls(token, { search = "", riskLevel = "", status = "", limit = 20, offset = 0 } = {}) {
  const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (search) params.set("search", search);
  if (riskLevel) params.set("risk_level", riskLevel);
  if (status) params.set("status", status);
  const res = await authFetch(`/calls?${params.toString()}`, token);
  return res.json();
}

export async function fetchCallDetail(token, callId) {
  const res = await authFetch(`/calls/${encodeURIComponent(callId)}`, token);
  return res.json();
}

export async function ingestCall(token, payload) {
  const res = await authFetch("/calls", token, {
    method: "POST",
    body: JSON.stringify(payload),
  });
  return res.json();
}

export async function fetchInvariants(token) {
  const res = await authFetch("/invariants", token);
  return res.json();
}

export async function toggleInvariant(token, invariantId, enabled) {
  const res = await authFetch(`/invariants/${encodeURIComponent(invariantId)}`, token, {
    method: "PATCH",
    body: JSON.stringify({ enabled }),
  });
  return res.json();
}

export async function downloadReport(token, format = "json", callId = null) {
  const path = callId
    ? `/reports/${encodeURIComponent(callId)}`
    : `/reports?format=${encodeURIComponent(format)}`;
  const res = await authFetch(path, token);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = callId
    ? `voiceguard_call_${callId}.json`
    : `voiceguard_audit_report.${format}`;
  a.click();
  URL.revokeObjectURL(url);
}
