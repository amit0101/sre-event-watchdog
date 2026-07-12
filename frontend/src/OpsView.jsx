import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const TIME_RANGES = [
  { label: "15m", minutes: 15 },
  { label: "1h", minutes: 60 },
  { label: "6h", minutes: 360 },
];

const LEVELS = ["ALL", "ERROR", "WARN", "INFO"];
const METRIC_TYPES = [
  { id: "count", label: "Count" },
  { id: "rate", label: "Rate/min" },
  { id: "both", label: "Both" },
];

function severityClass(severity) {
  return `ops-severity ops-severity-${severity || "low"}`;
}

function statusClass(status) {
  return `ops-status ops-status-${status || "unknown"}`;
}

function AlertRow({ alert, onAck, onResolve }) {
  const needsReview = alert.services?.needs_review;
  const correlated = alert.services?.correlated_services || [];
  const canAck = alert.status === "open";
  const canResolve = alert.status === "open" || alert.status === "ack";

  return (
    <div className="ops-alert-row">
      <div className="ops-alert-head">
        <span className={severityClass(alert.severity)}>{alert.severity}</span>
        <span className="ops-mono">#{alert.id}</span>
        <span className={`ops-pill ${statusClass(alert.status)}`}>{alert.status}</span>
        {needsReview && <span className="ops-flag-review">needs review</span>}
        {alert.ai_source === "fast_path" && <span className="ops-pill ops-pill-muted">fast path</span>}
      </div>
      <p className="ops-alert-summary">{alert.likely_cause || alert.summary}</p>
      <div className="ops-alert-meta ops-mono">
        <span>{new Date(alert.created_at).toLocaleString()}</span>
        <span>{alert.error_count} err</span>
        <span>{alert.trigger_source}</span>
        <span>{alert.ai_source}</span>
        {alert.agreement === false && <span className="ops-flag-review">disagreement</span>}
      </div>
      {correlated.length > 0 && (
        <div className="ops-alert-correlation ops-mono">
          Correlated: {correlated.map((c) => c.direction || c.service).join(" · ")}
        </div>
      )}
      <div className="ops-alert-actions">
        {canAck && (
          <button type="button" className="ops-btn ops-btn-ghost" onClick={() => onAck(alert.id)}>
            Ack
          </button>
        )}
        {canResolve && (
          <>
            <button
              type="button"
              className="ops-btn ops-btn-ghost"
              onClick={() => onResolve(alert.id, "true_positive")}
            >
              True +
            </button>
            <button
              type="button"
              className="ops-btn ops-btn-ghost"
              onClick={() => onResolve(alert.id, "false_positive")}
            >
              False +
            </button>
            <button type="button" className="ops-btn ops-btn-ghost" onClick={() => onResolve(alert.id, "ignored")}>
              Ignore
            </button>
          </>
        )}
        {alert.resolution && <span className="ops-mono ops-muted">resolution: {alert.resolution}</span>}
      </div>
    </div>
  );
}

export default function OpsView({
  health,
  ready,
  healthScore,
  services,
  alerts,
  quality,
  loading,
  error,
  message,
  analyzing,
  ingesting,
  onAnalyze,
  onIngestClick,
  fileRef,
  onIngest,
  onAck,
  onResolve,
  fetchTimeseries,
  fetchLevelSummary,
}) {
  const [windowMinutes, setWindowMinutes] = useState(60);
  const [level, setLevel] = useState("ERROR");
  const [service, setService] = useState("all");
  const [metricType, setMetricType] = useState("count");
  const [timeseries, setTimeseries] = useState(null);
  const [levelSummary, setLevelSummary] = useState(null);
  const [chartLoading, setChartLoading] = useState(false);

  const serviceOptions = useMemo(() => {
    const names = (services?.services ?? []).map((s) => s.service);
    return ["all", ...names];
  }, [services]);

  useEffect(() => {
    let cancelled = false;
    async function loadChart() {
      setChartLoading(true);
      try {
        const [ts, lv] = await Promise.all([
          fetchTimeseries({ windowMinutes, level, service }),
          fetchLevelSummary(windowMinutes, service),
        ]);
        if (!cancelled) {
          setTimeseries(ts);
          setLevelSummary(lv);
        }
      } catch {
        if (!cancelled) {
          setTimeseries(null);
          setLevelSummary(null);
        }
      } finally {
        if (!cancelled) setChartLoading(false);
      }
    }
    loadChart();
    return () => {
      cancelled = true;
    };
  }, [windowMinutes, level, service, fetchTimeseries, fetchLevelSummary]);

  const chartData = useMemo(
    () =>
      (timeseries?.buckets ?? []).map((b) => ({
        time: new Date(b.bucket_start).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        count: b.count,
        rate: b.rate,
        baseline: timeseries?.baseline ?? 0,
      })),
    [timeseries]
  );

  const showCount = metricType === "count" || metricType === "both";
  const showRate = metricType === "rate" || metricType === "both";

  return (
    <div className="ops-view">
      <header className="ops-topbar">
        <div className="ops-topbar-left">
          <div className="ops-brand">
            <span className="ops-brand-mark">◆</span>
            <div>
              <h1>Event Watchdog</h1>
              <p className="ops-mono">
                {health ? `${health.service} · v${health.version}` : "—"}
                {ready && ` · db:${ready.database} · sched:${ready.scheduler}`}
              </p>
            </div>
          </div>
        </div>
        <div className="ops-topbar-right">
          <input
            ref={fileRef}
            type="file"
            accept=".jsonl,.txt,.log"
            onChange={onIngest}
            style={{ display: "none" }}
          />
          <button type="button" className="ops-btn ops-btn-ghost" onClick={onIngestClick} disabled={ingesting}>
            {ingesting ? "Ingesting…" : "Ingest"}
          </button>
          <button type="button" className="ops-btn" onClick={onAnalyze} disabled={analyzing}>
            {analyzing ? "Running…" : "Analyze"}
          </button>
        </div>
      </header>

      {error && <div className="ops-banner ops-banner-error">{error}</div>}
      {message && <div className="ops-banner">{message}</div>}

      <div className="ops-layout">
        <main className="ops-main">
          <section className="ops-panel ops-stats-row">
            <div className="ops-stat">
              <span className="ops-stat-label">Health</span>
              <span className={`ops-stat-value ${statusClass(healthScore?.status)}`}>
                {loading ? "—" : `${healthScore?.score ?? 0}`}
              </span>
              <span className="ops-stat-sub ops-mono">{healthScore?.status ?? "unknown"}</span>
            </div>
            <div className="ops-stat">
              <span className="ops-stat-label">Errors ({windowMinutes}m)</span>
              <span className="ops-stat-value ops-mono">{healthScore?.total_errors ?? 0}</span>
              <span className="ops-stat-sub ops-mono">baseline {healthScore?.baseline ?? 0}/min</span>
            </div>
            <div className="ops-stat">
              <span className="ops-stat-label">Rate vs baseline</span>
              <span
                className={`ops-stat-value ops-mono ${
                  (healthScore?.error_rate_ratio ?? 0) > 2 ? "ops-highlight-warn" : ""
                }`}
              >
                {healthScore?.error_rate_ratio ?? 0}×
              </span>
              <span className="ops-stat-sub ops-mono">{healthScore?.latest_error_rate ?? 0}/min</span>
            </div>
            <div className="ops-stat">
              <span className="ops-stat-label">Open alerts</span>
              <span
                className={`ops-stat-value ops-mono ${
                  (healthScore?.open_alerts ?? 0) > 0 ? "ops-highlight-danger" : ""
                }`}
              >
                {healthScore?.open_alerts ?? 0}
              </span>
              <span className="ops-stat-sub ops-mono">{healthScore?.high_severity_alerts ?? 0} high</span>
            </div>
          </section>

          <section className="ops-panel">
            <div className="ops-panel-head">
              <h2>Event volume</h2>
              <div className="ops-controls">
                <div className="ops-segmented">
                  {TIME_RANGES.map((r) => (
                    <button
                      key={r.minutes}
                      type="button"
                      className={windowMinutes === r.minutes ? "active" : ""}
                      onClick={() => setWindowMinutes(r.minutes)}
                    >
                      {r.label}
                    </button>
                  ))}
                </div>
                <select className="ops-select ops-mono" value={level} onChange={(e) => setLevel(e.target.value)}>
                  {LEVELS.map((l) => (
                    <option key={l} value={l}>
                      {l}
                    </option>
                  ))}
                </select>
                <select className="ops-select ops-mono" value={service} onChange={(e) => setService(e.target.value)}>
                  {serviceOptions.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
                <div className="ops-segmented">
                  {METRIC_TYPES.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      className={metricType === m.id ? "active" : ""}
                      onClick={() => setMetricType(m.id)}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {levelSummary?.levels?.length > 0 && (
              <div className="ops-level-chips">
                {levelSummary.levels.map((item) => (
                  <button
                    key={item.level}
                    type="button"
                    className={`ops-chip ${level === item.level ? "active" : ""}`}
                    onClick={() => setLevel(item.level)}
                  >
                    <span className="ops-mono">{item.level}</span>
                    <span className="ops-mono">{item.count}</span>
                  </button>
                ))}
              </div>
            )}

            <div className="ops-chart-wrap">
              {chartLoading ? (
                <p className="ops-muted">Loading chart…</p>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData}>
                    <CartesianGrid stroke="#2a2f36" strokeDasharray="2 6" vertical={false} />
                    <XAxis dataKey="time" stroke="#6b7280" tick={{ fill: "#9ca3af", fontSize: 11 }} />
                    <YAxis stroke="#6b7280" tick={{ fill: "#9ca3af", fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{
                        background: "#14171c",
                        border: "1px solid #2a2f36",
                        borderRadius: 4,
                        color: "#e5e7eb",
                        fontFamily: "ui-monospace, monospace",
                        fontSize: 12,
                      }}
                    />
                    {level === "ERROR" && timeseries?.baseline > 0 && (
                      <ReferenceLine
                        y={timeseries.baseline}
                        stroke="#f59e0b"
                        strokeDasharray="4 4"
                        label={{ value: "baseline", fill: "#f59e0b", fontSize: 10 }}
                      />
                    )}
                    {showCount && (
                      <Line
                        type="monotone"
                        dataKey="count"
                        name="count"
                        stroke={level === "ERROR" ? "#ef4444" : "#9ca3af"}
                        strokeWidth={2}
                        dot={false}
                      />
                    )}
                    {showRate && (
                      <Line
                        type="monotone"
                        dataKey="rate"
                        name="rate/min"
                        stroke="#9ca3af"
                        strokeWidth={metricType === "both" ? 1.5 : 2}
                        strokeDasharray={metricType === "both" ? "4 3" : undefined}
                        dot={false}
                      />
                    )}
                  </LineChart>
                </ResponsiveContainer>
              )}
            </div>
            <p className="ops-panel-foot ops-mono ops-muted">
              {timeseries?.total ?? 0} events · bucket {timeseries?.bucket_minutes ?? 5}m
              {service !== "all" ? ` · service ${service}` : ""}
            </p>
          </section>

          <section className="ops-panel">
            <div className="ops-panel-head">
              <h2>Services</h2>
            </div>
            <div className="ops-table">
              <div className="ops-table-row ops-table-head ops-mono">
                <span>Service</span>
                <span>Errors</span>
                <span>Share</span>
              </div>
              {services?.services?.length ? (
                services.services.map((s) => (
                  <button
                    key={s.service}
                    type="button"
                    className={`ops-table-row ops-table-clickable ${service === s.service ? "active" : ""}`}
                    onClick={() => setService(s.service)}
                  >
                    <span>{s.service}</span>
                    <span className="ops-mono">{s.error_count}</span>
                    <span className="ops-mono">{Math.round(s.share * 100)}%</span>
                  </button>
                ))
              ) : (
                <p className="ops-muted">No errors by service in window.</p>
              )}
            </div>
          </section>
        </main>

        <aside className="ops-sidebar">
          <section className="ops-panel">
            <div className="ops-panel-head">
              <h2>Alerts</h2>
              <span className="ops-mono ops-muted">{alerts?.total ?? 0}</span>
            </div>
            <div className="ops-alert-list">
              {alerts?.alerts?.length ? (
                alerts.alerts.map((alert) => (
                  <AlertRow key={alert.id} alert={alert} onAck={onAck} onResolve={onResolve} />
                ))
              ) : (
                <p className="ops-muted">No alerts. Ingest spike logs or run analyze.</p>
              )}
            </div>
          </section>

          <section className="ops-panel">
            <div className="ops-panel-head">
              <h2>Quality (7d)</h2>
            </div>
            <div className="ops-quality ops-mono">
              <div className="ops-quality-row">
                <span>FP rate</span>
                <span>{((quality?.false_positive_rate ?? 0) * 100).toFixed(1)}%</span>
              </div>
              <div className="ops-quality-row">
                <span>Agreement</span>
                <span>{((quality?.agreement_rate ?? 0) * 100).toFixed(1)}%</span>
              </div>
              <div className="ops-quality-row">
                <span>Resolved</span>
                <span>
                  {quality?.resolved_alerts ?? 0}/{quality?.total_alerts ?? 0}
                </span>
              </div>
              <div className="ops-quality-row">
                <span>AI fallback</span>
                <span>{quality?.ai_fallback_count ?? 0}</span>
              </div>
              <div className="ops-quality-row">
                <span>Cache hits</span>
                <span>{quality?.analysis_cache_hits ?? 0}</span>
              </div>
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
