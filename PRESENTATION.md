# SRE Event Watchdog
### Intelligent Observability & Event Watchdog — Submission Deck

**Author:** AI-assisted build (Cursor Agent)  
**Version:** 0.4.0  
**Date:** 2026-07-12  
**Session time:** ~2 hours (MVP → enhancements → refinements)

**Print-ready PDF:** [`docs/presentation/SRE_Event_Watchdog_Presentation.pdf`](docs/presentation/SRE_Event_Watchdog_Presentation.pdf) — diagrams pre-rendered and screenshots sized for A4 landscape. Rebuild with `python scripts/build_presentation.py` (see [`SUBMISSION.md`](SUBMISSION.md)).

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

![End-to-end data flow: ingest → detect → alert → dashboard](docs/presentation/assets/solution-overview.png)

**Hybrid detection:** rules catch spikes fast; LLM explains *why*; fast path handles acute bursts without API latency.

---

## Slide 4 — Architecture (Layers)

![Layered architecture: API → services → data + dashboard](docs/presentation/assets/architecture-layers.png)

| Layer | Tech |
|-------|------|
| API | FastAPI, Pydantic v2, OpenAPI |
| Storage | SQLAlchemy, Alembic, SQLite default |
| AI | OpenAI `gpt-4o-mini`, strict JSON mode |
| UI | React + Vite + Recharts |
| Runtime | Single uvicorn process serves API + SPA |

---

## Slide 5 — Detection Pipeline

![Sequence: ingest → detect → correlate → AI → webhook](docs/presentation/assets/detection-pipeline.png)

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

![Alert states: open → ack → resolved](docs/presentation/assets/alert-lifecycle.png)

- **Dedup:** SHA-256 fingerprint (window + services + top template)
- **Webhook:** Slack Block Kit for `hooks.slack.com`, 3× retry with backoff
- **Feedback:** `GET /alerts/quality-report` — FP rate, agreement rate, cache hits

---

## Slide 9 — Dashboard: Ops View (Default)

Monitoring-platform design principles:

- Dark neutral chrome; **color only for severity, health, baseline breach**
- Monospace metrics, panel layout, filter chips
- Chart filters: time range, log level, service, count vs rate

![Ops Dashboard — critical health, error spike, alerts with ack actions](docs/screenshots/ops-dashboard-full.png)

**Features:** ingest/analyze actions, service table (click to filter), alert ack/resolve, 7-day quality panel.

---

## Slide 10 — Dashboard: Classic View

Original card-based layout preserved via **Ops ↔ Classic** toggle (preference saved in browser).

![Classic Dashboard — health score, trend chart, alert list](docs/screenshots/classic-dashboard-full.png)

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

## Slide 14 — Production & Cloud

| Area | MVP (shipped) | Production path |
|------|---------------|-----------------|
| Database | SQLite via SQLAlchemy | `DATABASE_URL` → Postgres (one env change) |
| Migrations | Alembic versioned | Connection pooling, read replicas |
| Auth | Optional `INGEST_API_KEY` | OAuth2/OIDC + secrets manager |
| Deploy | Local uvicorn | Docker + CI/CD + IaC |

**Cloud confirmation:** No project-specific cloud resources provisioned; local SQLite + OpenAI API only.

---

## Slide 15 — Next Steps (Production Readiness)

**Already in MVP** (not repeated below): pydantic-settings, `/health` + `/ready`, DB indexes, LLM timeout/retry/fallback on aggregates, analysis cache, alert dedup + `open`→`ack`→`resolved` lifecycle, webhook retry + Slack Block Kit, optional ingest auth, 62 pytest cases.

| Area | What to build next |
|------|-------------------|
| **Observability** | Structured JSON logs + per-request correlation IDs; Prometheus `/metrics`; OpenTelemetry traces |
| **API robustness** | `/api/v1` prefix, consistent error schema, rate limiting on ingest, pagination limits |
| **Reliability** | Idempotent ingest, malformed-line quarantine, circuit breakers, backpressure on ingest |
| **Security** | OAuth2/OIDC + JWT, RBAC, audit logging, PII redaction policy |
| **CI/CD** | GitHub Actions (ruff + mypy + pytest), Dockerfile + docker-compose |
| **Scalability** | Queue/stream ingest (Kafka/Redis) + workers; time-series store (TimescaleDB/ClickHouse) |
| **Alerting** | Cooldown windows, severity-based routing, multi-channel (PagerDuty/email) |
| **Retention** | Rollups, TTL, archival tiers (hot → warm → cold) |
| **GenAI cost** | Track LLM cost/latency as first-class metrics |

**Interview one-liner:** *"MVP runs on SQLite, but production Postgres is a config change — and the LLM is treated as an unreliable dependency with rule-based fallback."*

---

## Slide 16 — Results & Deliverables

### Built in ~2 hours

- [x] Full API-first watchdog (ingest → detect → alert → dashboard)
- [x] Statistical detection enhancements (Phases 0–9)
- [x] Refinement sprint (dedup, scheduler, Ops dashboard, ack, webhook hardening)
- [x] `prompts.md` audit log
- [x] Public GitHub repo
- [x] This presentation deck + PDF

---

## Appendix — Data Model (Simplified)

![Simplified data model](docs/presentation/assets/data-model.png)

---

*End of deck — this file is the editable source; the print-ready PDF is generated from `scripts/build_presentation.py`.*
