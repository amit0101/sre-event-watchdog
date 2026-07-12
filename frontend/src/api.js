const API_BASE = import.meta.env.PROD ? "" : "";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, options);
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Request failed: ${path}`);
  }
  return res.json();
}

export async function fetchHealth() {
  return request("/health");
}

export async function fetchReady() {
  return request("/ready");
}

export async function fetchHealthScore(windowMinutes = 60) {
  return request(`/metrics/health?window_minutes=${windowMinutes}`);
}

export async function fetchMetrics(windowMinutes = 60) {
  return request(`/metrics/errors?window_minutes=${windowMinutes}`);
}

export async function fetchTimeseries({ windowMinutes = 60, bucketMinutes = 5, level = "ERROR", service = null }) {
  const params = new URLSearchParams({
    window_minutes: String(windowMinutes),
    bucket_minutes: String(bucketMinutes),
    level,
  });
  if (service && service !== "all") params.set("service", service);
  return request(`/metrics/timeseries?${params}`);
}

export async function fetchLevelSummary(windowMinutes = 60, service = null) {
  const params = new URLSearchParams({ window_minutes: String(windowMinutes) });
  if (service && service !== "all") params.set("service", service);
  return request(`/metrics/levels?${params}`);
}

export async function fetchServiceMetrics(windowMinutes = 60) {
  return request(`/metrics/services?window_minutes=${windowMinutes}`);
}

export async function fetchAlerts(limit = 20) {
  return request(`/alerts?limit=${limit}`);
}

export async function fetchQualityReport(days = 7) {
  return request(`/alerts/quality-report?days=${days}`);
}

export async function runAnalyze(windowMinutes = 5) {
  return request("/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ window_minutes: windowMinutes }),
  });
}

export async function ingestFile(file) {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/logs/ingest`, { method: "POST", body: form });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Ingest failed");
  }
  return res.json();
}

export async function ackAlert(alertId, ackBy = "dashboard") {
  return request(`/alerts/${alertId}/ack`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ack_by: ackBy }),
  });
}

export async function resolveAlert(alertId, resolution, resolvedBy = "dashboard") {
  return request(`/alerts/${alertId}/resolution`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resolution, resolved_by: resolvedBy }),
  });
}
