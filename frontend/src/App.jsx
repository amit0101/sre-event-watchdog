import { useRef, useState } from "react";
import ClassicView from "./ClassicView";
import OpsView from "./OpsView";
import { useWatchdogData } from "./hooks/useWatchdogData";

const VIEW_KEY = "watchdog-dashboard-view";

export default function App() {
  const [view, setView] = useState(() => localStorage.getItem(VIEW_KEY) || "ops");
  const [windowMinutes] = useState(60);
  const [analyzing, setAnalyzing] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [message, setMessage] = useState("");
  const fileRef = useRef(null);

  const data = useWatchdogData(windowMinutes);

  function switchView(next) {
    setView(next);
    localStorage.setItem(VIEW_KEY, next);
  }

  async function handleAnalyze() {
    setAnalyzing(true);
    setMessage("");
    data.setError("");
    try {
      const result = await data.handleAnalyze();
      setMessage(result.message);
    } catch (err) {
      data.setError(err.message);
    } finally {
      setAnalyzing(false);
    }
  }

  async function handleIngest(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    setIngesting(true);
    setMessage("");
    data.setError("");
    try {
      const result = await data.handleIngest(file);
      const parts = [`Ingested ${result.ingested} events`];
      if (result.analyze_triggered) parts.push(`Analyze: ${result.analyze_message}`);
      setMessage(parts.join(" · "));
    } catch (err) {
      data.setError(err.message);
    } finally {
      setIngesting(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function handleAck(alertId) {
    try {
      await data.handleAck(alertId);
      setMessage(`Alert #${alertId} acknowledged`);
    } catch (err) {
      data.setError(err.message);
    }
  }

  async function handleResolve(alertId, resolution) {
    try {
      await data.handleResolve(alertId, resolution);
      setMessage(`Alert #${alertId} marked ${resolution}`);
    } catch (err) {
      data.setError(err.message);
    }
  }

  const shared = {
    health: data.health,
    ready: data.ready,
    healthScore: data.healthScore,
    metrics: data.metrics,
    services: data.services,
    alerts: data.alerts,
    quality: data.quality,
    loading: data.loading,
    error: data.error,
    message,
    analyzing,
    ingesting,
    onAnalyze: handleAnalyze,
    onIngestClick: () => fileRef.current?.click(),
    fileRef,
    onIngest: handleIngest,
  };

  return (
    <div className={`app-shell view-${view}`}>
      <div className="view-toggle-bar">
        <span className="view-toggle-label">Dashboard</span>
        <div className="view-toggle">
          <button
            type="button"
            className={view === "ops" ? "active" : ""}
            onClick={() => switchView("ops")}
          >
            Ops
          </button>
          <button
            type="button"
            className={view === "classic" ? "active" : ""}
            onClick={() => switchView("classic")}
          >
            Classic
          </button>
        </div>
      </div>

      {view === "ops" ? (
        <OpsView
          {...shared}
          onAck={handleAck}
          onResolve={handleResolve}
          fetchTimeseries={data.fetchTimeseries}
          fetchLevelSummary={data.fetchLevelSummary}
        />
      ) : (
        <ClassicView {...shared} />
      )}
    </div>
  );
}
