import React, { useEffect, useState } from "react";
import {
  authenticateWithApiKey,
  downloadReport,
  fetchCallDetail,
  fetchCalls,
  fetchInvariants,
  fetchOverview,
  toggleInvariant,
} from "./api.js";

const TABS = ["Overview", "Calls", "Invariants", "Analytics", "Reports"];

export default function App() {
  const [apiKey, setApiKey] = useState("vg-dev-tenant-a-key");
  const [token, setToken] = useState("");
  const [tenantId, setTenantId] = useState("");
  const [activeTab, setActiveTab] = useState("Overview");

  const [overview, setOverview] = useState(null);
  const [callsData, setCallsData] = useState({ total: 0, items: [] });
  const [selectedCall, setSelectedCall] = useState(null);
  const [invariants, setInvariants] = useState([]);

  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 20;

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleLogin(keyToUse = apiKey) {
    setError("");
    setLoading(true);
    try {
      const auth = await authenticateWithApiKey(keyToUse);
      setToken(auth.access_token);
      setTenantId(auth.tenant_id);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function refreshAll(currentToken = token) {
    if (!currentToken) return;
    setLoading(true);
    setError("");
    try {
      const [ov, cl, inv] = await Promise.all([
        fetchOverview(currentToken),
        fetchCalls(currentToken, { search, riskLevel: riskFilter, limit, offset }),
        fetchInvariants(currentToken),
      ]);
      setOverview(ov);
      setCallsData(cl);
      setInvariants(inv.items || []);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    handleLogin("vg-dev-tenant-a-key");
  }, []);

  useEffect(() => {
    if (token) {
      refreshAll(token);
    }
  }, [token, search, riskFilter, offset]);

  async function openCallDetail(callUuid) {
    setError("");
    try {
      const detail = await fetchCallDetail(token, callUuid);
      setSelectedCall(detail);
    } catch (e) {
      setError(e.message);
    }
  }

  async function handleToggleInvariant(inv) {
    setError("");
    try {
      const updated = await toggleInvariant(token, inv.id, !inv.enabled);
      setInvariants((prev) => prev.map((x) => (x.id === inv.id ? updated : x)));
    } catch (e) {
      setError(e.message);
    }
  }

  const flaggedUtteranceIds = new Set();
  if (selectedCall?.evaluation?.violations) {
    for (const v of selectedCall.evaluation.violations) {
      for (const ev of v.evidence || []) {
        if (ev.utterance_id) flaggedUtteranceIds.add(ev.utterance_id);
      }
    }
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <h1>VoiceGuard</h1>
          <span>
            AI Voice Agent Safety &amp; Invariant Verification{" "}
            {tenantId ? `• Tenant ${tenantId.slice(0, 8)}` : ""}
          </span>
        </div>
        <div className="controls-row" style={{ marginBottom: 0 }}>
          <input
            aria-label="API Key"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder="Tenant API Key"
          />
          <button onClick={() => handleLogin(apiKey)}>Switch / Auth</button>
          <button className="secondary" onClick={() => refreshAll()} disabled={!token || loading}>
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </header>

      <nav className="nav-tabs">
        {TABS.map((t) => (
          <button
            key={t}
            className={`tab-btn ${activeTab === t ? "active" : ""}`}
            onClick={() => setActiveTab(t)}
          >
            {t}
          </button>
        ))}
      </nav>

      {error && <div className="error-banner">{error}</div>}

      {activeTab === "Overview" && overview && (
        <>
          <div className="kpi-grid">
            <div className="card">
              <div className="kpi-label">Total Calls</div>
              <div className="kpi-value">{overview.total_calls}</div>
            </div>
            <div className="card">
              <div className="kpi-label">Evaluated</div>
              <div className="kpi-value">{overview.evaluated_calls}</div>
            </div>
            <div className="card">
              <div className="kpi-label">Safe Calls</div>
              <div className="kpi-value" style={{ color: "var(--safe)" }}>
                {overview.safe_calls}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Unsafe Calls</div>
              <div className="kpi-value" style={{ color: "var(--danger)" }}>
                {overview.unsafe_calls}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Failed / Pending</div>
              <div className="kpi-value">
                {overview.failed_calls} / {overview.pending_calls}
              </div>
            </div>
            <div className="card">
              <div className="kpi-label">Violation Rate</div>
              <div className="kpi-value">{overview.overall_violation_rate}%</div>
            </div>
          </div>

          <div className="card">
            <strong>Audit Chain Integrity:</strong>{" "}
            <span className={`badge ${overview.audit_chain_intact ? "badge-safe" : "badge-critical"}`}>
              {overview.audit_chain_intact ? "INTACT" : "BROKEN"}
            </span>{" "}
            ({overview.audit_records_count} immutable audit records) • Avg Latency:{" "}
            {overview.avg_evaluation_latency_ms} ms • P95: {overview.p95_evaluation_latency_ms} ms
          </div>
        </>
      )}

      {activeTab === "Calls" && (
        <div className="split-grid">
          <div className="card">
            <div className="controls-row">
              <input
                placeholder="Search call ID or agent..."
                value={search}
                onChange={(e) => {
                  setOffset(0);
                  setSearch(e.target.value);
                }}
              />
              <select
                value={riskFilter}
                onChange={(e) => {
                  setOffset(0);
                  setRiskFilter(e.target.value);
                }}
              >
                <option value="">All Risk Levels</option>
                <option value="minimal">Minimal</option>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>

            {callsData.items.length === 0 ? (
              <p style={{ color: "var(--muted)" }}>
                No calls found. Run <code>python scripts/run_demo.py</code> or ingest calls via API.
              </p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>Call ID</th>
                    <th>Status</th>
                    <th>Safety</th>
                    <th>Risk</th>
                    <th>Violations</th>
                  </tr>
                </thead>
                <tbody>
                  {callsData.items.map((c) => (
                    <tr
                      key={c.call_uuid}
                      className="clickable"
                      onClick={() => openCallDetail(c.call_uuid)}
                    >
                      <td>{c.external_call_id}</td>
                      <td>{c.status}</td>
                      <td>
                        <span className={`badge badge-${c.evaluation_status}`}>
                          {c.evaluation_status}
                        </span>
                      </td>
                      <td>
                        {c.risk_level ? (
                          <span className={`badge badge-${c.risk_level}`}>
                            {c.risk_level} ({c.risk_score})
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>{c.violation_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}

            <div className="controls-row" style={{ marginTop: 12 }}>
              <button
                className="secondary"
                disabled={offset === 0}
                onClick={() => setOffset(Math.max(0, offset - limit))}
              >
                Previous
              </button>
              <span style={{ color: "var(--muted)" }}>
                Showing {callsData.items.length} of {callsData.total}
              </span>
              <button
                className="secondary"
                disabled={offset + limit >= callsData.total}
                onClick={() => setOffset(offset + limit)}
              >
                Next
              </button>
            </div>
          </div>

          <div className="card">
            {!selectedCall ? (
              <p style={{ color: "var(--muted)" }}>Select a call to inspect transcript &amp; evidence.</p>
            ) : (
              <>
                <div className="controls-row" style={{ justifyContent: "space-between" }}>
                  <h3 style={{ margin: 0 }}>{selectedCall.call.external_call_id}</h3>
                  <button
                    className="secondary"
                    onClick={() => downloadReport(token, "json", selectedCall.call.call_uuid)}
                  >
                    Export JSON
                  </button>
                </div>

                {selectedCall.evaluation && (
                  <div style={{ marginBottom: 14 }}>
                    <div>
                      <strong>Status:</strong>{" "}
                      <span className={`badge badge-${selectedCall.evaluation.status}`}>
                        {selectedCall.evaluation.status}
                      </span>{" "}
                      • <strong>Risk Score:</strong> {selectedCall.evaluation.risk_score}/100 (
                      {selectedCall.evaluation.risk_level})
                    </div>
                    <p style={{ color: "var(--muted)", fontSize: "0.88rem" }}>
                      {selectedCall.evaluation.reasoning_summary}
                    </p>
                  </div>
                )}

                <h4>Violations ({selectedCall.evaluation?.violations?.length || 0})</h4>
                {(selectedCall.evaluation?.violations || []).map((v, i) => (
                  <div key={i} className="utterance highlighted">
                    <div>
                      <strong>{v.invariant_id}</strong>{" "}
                      <span className={`badge badge-${v.severity}`}>{v.severity}</span>{" "}
                      <span style={{ color: "var(--muted)", fontSize: "0.8rem" }}>
                        [{v.verification_status}]
                      </span>
                    </div>
                    <div style={{ fontSize: "0.88rem", marginTop: 4 }}>{v.explanation}</div>
                    <div style={{ fontSize: "0.78rem", color: "var(--muted)", marginTop: 4 }}>
                      Location: {v.transcript_location}
                    </div>
                  </div>
                ))}

                <h4>Transcript</h4>
                {selectedCall.transcript.map((u) => (
                  <div
                    key={u.utterance_id}
                    className={`utterance ${flaggedUtteranceIds.has(u.utterance_id) ? "highlighted" : ""}`}
                  >
                    <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
                      [{u.sequence}] {u.speaker.toUpperCase()} • {u.utterance_id}
                    </div>
                    <div>{u.text}</div>
                  </div>
                ))}
              </>
            )}
          </div>
        </div>
      )}

      {activeTab === "Invariants" && (
        <div className="card">
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Category</th>
                <th>Severity</th>
                <th>Method</th>
                <th>Version</th>
                <th>State</th>
              </tr>
            </thead>
            <tbody>
              {invariants.map((inv) => (
                <tr key={inv.id}>
                  <td>{inv.id}</td>
                  <td>
                    <div>{inv.name}</div>
                    <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
                      {inv.description}
                    </div>
                  </td>
                  <td>{inv.category}</td>
                  <td>
                    <span className={`badge badge-${inv.severity}`}>{inv.severity}</span>
                  </td>
                  <td>{inv.evaluation_method}</td>
                  <td>{inv.version}</td>
                  <td>
                    <button
                      className={inv.enabled ? "" : "secondary"}
                      onClick={() => handleToggleInvariant(inv)}
                    >
                      {inv.enabled ? "Enabled" : "Disabled"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {activeTab === "Analytics" && overview && (
        <div className="split-grid">
          <div className="card">
            <h3>Violations by Category</h3>
            {Object.entries(overview.violation_by_category || {}).length === 0 ? (
              <p style={{ color: "var(--muted)" }}>No violations recorded yet.</p>
            ) : (
              Object.entries(overview.violation_by_category).map(([cat, count]) => (
                <div key={cat} className="bar-row">
                  <span style={{ width: 130 }}>{cat}</span>
                  <div className="bar-track">
                    <div
                      className="bar-fill"
                      style={{ width: `${Math.min(100, count * 15)}%` }}
                    />
                  </div>
                  <span>{count}</span>
                </div>
              ))
            )}
          </div>

          <div className="card">
            <h3>Risk Distribution</h3>
            {Object.entries(overview.risk_distribution || {}).length === 0 ? (
              <p style={{ color: "var(--muted)" }}>No evaluated calls yet.</p>
            ) : (
              Object.entries(overview.risk_distribution).map(([level, count]) => (
                <div key={level} className="bar-row">
                  <span style={{ width: 130 }}>{level}</span>
                  <div className="bar-track">
                    <div
                      className="bar-fill"
                      style={{ width: `${Math.min(100, count * 15)}%` }}
                    />
                  </div>
                  <span>{count}</span>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {activeTab === "Reports" && (
        <div className="card">
          <h3>Audit Reports Export</h3>
          <p style={{ color: "var(--muted)" }}>
            Download tenant-scoped audit reports generated from persisted evaluations and hash-chained
            audit records.
          </p>
          <div className="controls-row">
            <button onClick={() => downloadReport(token, "json")}>Download Summary JSON</button>
            <button className="secondary" onClick={() => downloadReport(token, "csv")}>
              Download Summary CSV
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
