import { useCallback, useEffect, useState } from "react";
import {
  ackAlert,
  fetchAlerts,
  fetchHealth,
  fetchHealthScore,
  fetchLevelSummary,
  fetchMetrics,
  fetchQualityReport,
  fetchReady,
  fetchServiceMetrics,
  fetchTimeseries,
  ingestFile,
  resolveAlert,
  runAnalyze,
} from "../api";

export function useWatchdogData(windowMinutes = 60) {
  const [health, setHealth] = useState(null);
  const [ready, setReady] = useState(null);
  const [healthScore, setHealthScore] = useState(null);
  const [metrics, setMetrics] = useState(null);
  const [services, setServices] = useState(null);
  const [alerts, setAlerts] = useState(null);
  const [quality, setQuality] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setError("");
    try {
      const [h, r, hs, m, s, a, q] = await Promise.all([
        fetchHealth(),
        fetchReady(),
        fetchHealthScore(windowMinutes),
        fetchMetrics(windowMinutes),
        fetchServiceMetrics(windowMinutes),
        fetchAlerts(20),
        fetchQualityReport(7),
      ]);
      setHealth(h);
      setReady(r);
      setHealthScore(hs);
      setMetrics(m);
      setServices(s);
      setAlerts(a);
      setQuality(q);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [windowMinutes]);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 15000);
    return () => clearInterval(id);
  }, [refresh]);

  async function handleAnalyze() {
    const result = await runAnalyze();
    await refresh();
    return result;
  }

  async function handleIngest(file) {
    const result = await ingestFile(file);
    await refresh();
    return result;
  }

  async function handleAck(alertId) {
    await ackAlert(alertId);
    await refresh();
  }

  async function handleResolve(alertId, resolution) {
    await resolveAlert(alertId, resolution);
    await refresh();
  }

  return {
    health,
    ready,
    healthScore,
    metrics,
    services,
    alerts,
    quality,
    loading,
    error,
    setError,
    refresh,
    handleAnalyze,
    handleIngest,
    handleAck,
    handleResolve,
    fetchTimeseries,
    fetchLevelSummary,
  };
}
