import { useMemo } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

function severityClass(severity) {
  return `badge badge-${severity || "low"}`;
}

export default function ClassicView({
  health,
  ready,
  healthScore,
  metrics,
  services,
  alerts,
  loading,
  error,
  message,
  analyzing,
  ingesting,
  onAnalyze,
  onIngestClick,
  fileRef,
  onIngest,
}) {
  const chartData = useMemo(
    () =>
      (metrics?.buckets ?? []).map((b) => ({
        time: new Date(b.bucket_start).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        errors: b.error_count,
        rate: b.error_rate,
        baseline: metrics?.baseline ?? 0,
      })),
    [metrics]
  );

  return (
    <div className="classic-view">
      <header className="header">
        <div>
          <h1 className="title">SRE Event Watchdog</h1>
          <p className="subtitle">
            {health ? `${health.service} v${health.version}` : "Loading..."}
            {ready && (
              <span className={`ready-pill ready-${ready.status}`}>
                DB {ready.database} · Scheduler {ready.scheduler}
              </span>
            )}
          </p>
        </div>
        <div className="header-actions">
          <input
            ref={fileRef}
            type="file"
            accept=".jsonl,.txt,.log"
            onChange={onIngest}
            style={{ display: "none" }}
          />
          <button className="btn btn-secondary" onClick={onIngestClick} disabled={ingesting}>
            {ingesting ? "Ingesting..." : "Ingest Logs"}
          </button>
          <button className="btn" onClick={onAnalyze} disabled={analyzing}>
            {analyzing ? "Analyzing..." : "Run Analyze"}
          </button>
        </div>
      </header>

      {error && <p className="error">{error}</p>}
      {message && <p className="muted banner">{message}</p>}

      <div className="grid">
        <div className="card">
          <h2>Health Score</h2>
          <div className={`health-score health-${healthScore?.status || "unknown"}`}>
            {loading ? "—" : `${healthScore?.score ?? 0}%`}
          </div>
          <p className="muted">Status: {healthScore?.status ?? "unknown"}</p>
          <p className="muted">Open alerts: {healthScore?.open_alerts ?? 0}</p>
        </div>
        <div className="card">
          <h2>Error Summary</h2>
          <p>
            Total errors (60m): <strong>{healthScore?.total_errors ?? 0}</strong>
          </p>
          <p>
            Baseline: <strong>{healthScore?.baseline ?? 0}</strong> errors/min
          </p>
          <p>
            Latest rate: <strong>{healthScore?.latest_error_rate ?? 0}</strong> ({healthScore?.error_rate_ratio ?? 0}×
            baseline)
          </p>
        </div>
        <div className="card">
          <h2>Service Breakdown</h2>
          {services?.services?.length ? (
            services.services.slice(0, 5).map((s) => (
              <div key={s.service} className="service-row">
                <span>{s.service}</span>
                <span>
                  {s.error_count} ({Math.round(s.share * 100)}%)
                </span>
              </div>
            ))
          ) : (
            <p className="muted">No service errors in window.</p>
          )}
        </div>
      </div>

      <div className="card" style={{ marginBottom: 24 }}>
        <h2>Error Rate Trend</h2>
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#334155" />
              <XAxis dataKey="time" stroke="#94a3b8" />
              <YAxis stroke="#94a3b8" />
              <Tooltip contentStyle={{ background: "#1e293b", border: "1px solid #334155" }} />
              <Legend />
              <ReferenceLine y={metrics?.baseline ?? 0} stroke="#fbbf24" strokeDasharray="4 4" label="baseline" />
              <Line name="Errors" type="monotone" dataKey="errors" stroke="#60a5fa" strokeWidth={2} dot={false} />
              <Line name="Rate/min" type="monotone" dataKey="rate" stroke="#f87171" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="card">
        <h2>Recent Alerts</h2>
        {alerts?.alerts?.length ? (
          alerts.alerts.map((alert) => (
            <div key={alert.id} className="alert-item">
              <span className={severityClass(alert.severity)}>{alert.severity}</span>
              <span className="muted" style={{ marginLeft: 8 }}>
                {new Date(alert.created_at).toLocaleString()} · {alert.trigger_source}
              </span>
              <p>{alert.summary}</p>
              <p className="muted">
                {alert.error_count} errors · webhook: {alert.webhook_status} · source: {alert.ai_source} · status:{" "}
                {alert.status}
              </p>
            </div>
          ))
        ) : (
          <p className="muted">No alerts yet. Ingest logs with a spike or run analyze.</p>
        )}
      </div>
    </div>
  );
}
