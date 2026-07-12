# SRE Event Watchdog
### Intelligent Observability & Event Watchdog — Submission Deck

**Author:** AI-assisted build (Cursor Agent)  
**Version:** 0.4.0  
**Date:** 2026-07-12  
**Session time:** ~2 hours (MVP → enhancements → refinements)

---

## Slide 1 — Title

# SRE Event Watchdog

**API-first intelligent observability for microservice logs**

- Ingest JSONL logs via REST
- Statistical + LLM hybrid spike detection
- Webhook alerts with Slack Block Kit
- Ops-style monitoring dashboard (Grafana-inspired)

---

## Slide 2 — Problem

Microservice architectures generate **high-volume, heterogeneous logs**.

| Pain | Impact |
|------|--------|
| Manual log triage | Slow incident response |
| Single-window thresholds | Miss escalating trends |
| Raw log noise | Hard to spot root cause |
| Alert fatigue | Duplicate / low-quality pages |

**Goal:** Automate spike detection, enrich with AI context, and give SREs a familiar monitoring surface.

---

## Slide 3 — Solution Overview

```mermaid
flowchart LR
    logs[Log Generator / App] -->|JSONL| ingest[POST /logs/ingest]
    ingest --> db[(log_events)]
    db --> metrics[Metrics + Baselines]
    metrics --> rules[Per-service EWMA Rules]
    rules -->|spike| ai[OpenAI JSON Analysis]
    rules -->|acute| fast[Fast Path 60s]
    ai --> alerts[(alerts)]
    fast --> alerts
    alerts --> webhook[Webhook + Slack]
    db --> dash[Ops Dashboard]
    alerts --> dash
```

**Hybrid detection:** rules catch spikes fast; LLM explains *why*; fast path handles acute bursts without API latency.

---

## Slide 4 — Architecture (Layers)

```mermaid
flowchart TB
    subgraph api [API Layer]
        ingest[/logs/ingest/]
        metrics[/metrics/*/]
        analyze[/analyze/]
        alerts[/alerts/*/]
    end
    subgraph services [Services]
        ingestion[Ingestion + Templates]
        detection[Detection + Correlation]
        ai[AI Analyzer + Cache]
        alerting[Webhook + Retry]
    end
    subgraph data [Data]
        sqlite[(SQLite / Postgres)]
        alembic[Alembic Migrations]
    end
    subgraph ui [Dashboard]
        ops[Ops View default]
        classic[Classic View]
    end
    api --> services --> data
    api --> ui
```

| Layer | Tech |
|-------|------|
| API | FastAPI, Pydantic v2, OpenAPI |
| Storage | SQLAlchemy, Alembic, SQLite default |
| AI | OpenAI `gpt-4o-mini`, strict JSON mode |
| UI | React + Vite + Recharts |
| Runtime | Single uvicorn process serves API + SPA |

---

## Slide 5 — Detection Pipeline

```mermaid
sequenceDiagram
    participant L as Logs
    participant I as Ingest
    participant D as Detection
    participant T as Trends
    participant C as Correlation
    participant A as OpenAI
    participant W as Webhook

    L->>I: JSONL batch
    I->>I: Normalize → template_id
    I->>D: Rule evaluation (5m window)
    D->>T: Record window_history
    alt Per-service spike
        D->>C: Find correlated services
        C->>A: Aggregated context only
        A-->>D: is_anomaly, severity, cause
        D->>W: Alert + dedup + Slack blocks
    end
    Note over D: Parallel: Fast path every 18s (60s window, no AI)
```

**Phases delivered (0–9):** schema, EWMA baselines, trends, template clustering, correlation, fast path, latency features, ensemble/disagreement, feedback loop, cost guardrails.

---

## Slide 6 — Statistical Detection Highlights

| Capability | Method |
|------------|--------|
| Per-service baseline | EWMA (`α=0.3`), cold-start fallback |
| Spike rule | `rate > 2.5× baseline` OR `count ≥ max(10, 3×baseline)` |
| Trend context | Last 3 windows → escalation vs recovery |
| Template dedup | Normalize UUIDs/IPs/numbers → `template_id` |
| Correlation | Earliest ERROR ordering → `auth → payment` |
| Fast path | ≥5 errors in 60s AND ≥4× baseline |
| Ensemble | `needs_review` when rule/AI severity diverge |

---

## Slide 7 — AI Analysis (Cost-Aware)

**Input (aggregated only — never raw full logs):**

- Per-service counts, EWMA baselines, top templates
- Trend + `rate_of_change_pct`
- Correlated services, latency/status breakdown

**Output (strict JSON):**

```json
{
  "is_anomaly": true,
  "severity": "high",
  "likely_cause": "auth-service JWT failures cascading to payment-service",
  "confidence": 0.85
}
```

**Guardrails:** 10-min analysis cache, payload truncation, rule-based fallback on API failure.

---

## Slide 8 — Alert Lifecycle & Webhooks

```mermaid
stateDiagram-v2
    [*] --> open: Spike detected
    open --> ack: PATCH /alerts/id/ack
    ack --> resolved: PATCH /alerts/id/resolution
    open --> resolved: Direct resolution
    resolved --> [*]
```

- **Dedup:** SHA-256 fingerprint (window + services + top template)
- **Webhook:** Slack Block Kit for `hooks.slack.com`, 3× retry with backoff
- **Feedback:** `GET /alerts/quality-report` — FP rate, agreement rate, cache hits

---

## Slide 9 — Dashboard: Ops View (Default)

Monitoring-platform design principles:

- Dark neutral chrome; **color only for severity, health, baseline breach**
- Monospace metrics, panel layout, filter chips
- Chart filters: time range, log level, service, count vs rate

![Ops Dashboard — critical health, error spike, alerts with ack actions](docs/screenshots/ops-dashboard.png)

**Features:** ingest/analyze actions, service table (click to filter), alert ack/resolve, 7-day quality panel.

---

## Slide 10 — Dashboard: Classic View

Original card-based layout preserved via **Ops ↔ Classic** toggle (preference saved in browser).

![Classic Dashboard — health score, trend chart, alert list](docs/screenshots/classic-dashboard.png)

---

## Slide 11 — API Surface

| Endpoint | Purpose |
|----------|---------|
| `POST /logs/ingest` | JSONL upload |
| `GET /metrics/timeseries` | Filterable chart data |
| `GET /metrics/health` | Backend health score |
| `POST /analyze` | Full detection pipeline |
| `PATCH /alerts/{id}/ack` | Acknowledge |
| `PATCH /alerts/{id}/resolution` | Feedback loop |
| `GET /alerts/quality-report` | Tuning metrics |
| `GET /ready` | DB + scheduler status |

OpenAPI: `/docs`

---

## Slide 12 — Live Demo Flow

```bash
# Correlated spike (auth → payment)
python generate_logs.py --correlated-spike -n 200 -o spike.jsonl
curl -F "file=@spike.jsonl" http://localhost:8000/logs/ingest
curl -X POST http://localhost:8000/analyze -d '{"window_minutes":5}'
open http://localhost:8000/    # Ops dashboard
curl http://localhost:8000/mock-webhook/received
```

**Observed in browser check (v0.4.0):**

- Health: **critical** (score 2–10%)
- 82 errors / 60m, 4 open alerts
- Correlation: `auth-service → payment-service`
- Chart spike visible; ack/resolve actions live

---

## Slide 13 — Testing & Quality

| Suite | Count |
|-------|-------|
| MVP pipeline | ingest → metrics → detect → alert |
| Detection phases 0–9 | baselines, trends, templates, correlation, fast path |
| Refinements | ack lifecycle, webhook retry, timeseries API |
| **Total** | **62 pytest cases** |

```bash
pytest -v   # all green
```

---

## Slide 14 — Production Upgrade Path

| Area | Path |
|------|------|
| Database | `DATABASE_URL=postgresql+psycopg://...` (one env change) |
| Webhooks | `WEBHOOK_URL` → Slack / PagerDuty |
| Auth | `INGEST_API_KEY` header (optional) |
| Scheduler | APScheduler: analyze 5m + fast path 18s + baselines 60s |
| Packaging | Docker + CI (deferred) |

**Cloud confirmation:** No project-specific cloud resources provisioned; local SQLite + OpenAI API only.

---

## Slide 15 — Results & Deliverables

### Built in ~2 hours

- [x] Full API-first watchdog (ingest → detect → alert → dashboard)
- [x] Statistical detection enhancements (Phases 0–9)
- [x] Refinement sprint (dedup, scheduler, Ops dashboard, ack, webhook hardening)
- [x] `prompts.md` audit log
- [x] Public GitHub repo
- [x] This presentation deck + screenshots

### Next (optional)

- Postgres smoke test, Docker/CI
- PagerDuty integration, multi-tenant auth
- Drain3 template clustering

---

## Appendix — Data Model (Simplified)

```mermaid
erDiagram
    log_events ||--o{ log_templates : template_id
    log_events }o--|| service_baselines : service
    alerts }o--|| window_history : context
    log_events {
        int id
        datetime timestamp
        string level
        string service
        string message
        string template_id
    }
    alerts {
        int id
        string severity
        string status
        string dedup_key
        string resolution
    }
    service_baselines {
        string service
        float error_rate_ewma
    }
```

---

*End of deck — export to PDF/PPT via Marp, Slidev, or paste sections into Google Slides.*
