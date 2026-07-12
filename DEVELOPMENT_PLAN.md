# SRE Event Watchdog — Development Plan

Track MVP build progress. Check items off as each deliverable is completed and verified.

**Goal:** Python, API-first SRE watchdog — ingest logs, detect error spikes (rules + LLM), fire webhook alerts, dashboard for health trends.

**Target:** MVP in 4–6 hours (max window: 16h)

**Detection enhancements:** See [DETECTION_ENHANCEMENTS.md](DETECTION_ENHANCEMENTS.md) for the phased statistical detection and analysis roadmap (Phases 0–9).

---

## Progress Summary

| Step | Name | Status |
|------|------|--------|
| 1 | Scaffold + config + `/health` | Done |
| 2 | DB + ingest + sample data + generator | Done |
| 3 | Metrics aggregation + `/metrics/errors` | Done |
| 4 | Rule detection + `/analyze` + alerts table | Done |
| 5 | LLM enrichment + strict JSON + fallback | Done |
| 6 | Webhook + mock receiver | Done |
| 7 | Dashboard (React SPA) | Done |
| 8 | pytest + README + deck outline | Done |

---

## Architecture Reference

```mermaid
flowchart LR
    logSource[LogSource_or_generator] -->|JSONL| ingest[POST_logs_ingest]
    ingest --> ingestion[IngestionService]
    ingestion --> db[(log_events)]
    db --> metrics[MetricsService]
    metrics --> detection[RuleDetection]
    detection -->|spike| ai[AIAnalyzer]
    detection -->|no_spike| done[NoAlert]
    ai --> alerts[(alerts)]
    alerts --> webhook[WebhookDispatcher]
    webhook --> mock[mock_webhook]
    db --> dashboard[Dashboard]
    alerts --> dashboard
```

---

## Step 1 — Scaffold + Config + Health

- [x] Project directory structure (`app/`, `app/api/`)
- [x] `requirements.txt` (pinned: FastAPI, Uvicorn, Pydantic, pydantic-settings)
- [x] `app/config.py` — pydantic-settings, `.env` loading, required var validation
- [x] `app/main.py` — FastAPI app factory, lifespan, router registration
- [x] `app/api/health.py` — `GET /health` liveness endpoint
- [x] `.env.example` with all env vars documented
- [x] `.gitignore` (includes `.env`, `.venv`, `*.db`, `frontend/dist/`)
- [x] Python 3.13 venv created and deps installed
- [x] Server starts and `/health` returns 200
- [x] OpenAPI docs available at `/docs`

---

## Step 2 — DB Models + Ingest + Sample Data

- [x] Add SQLAlchemy to `requirements.txt`
- [x] `app/db.py` — engine, session factory, `Base`, init helper
- [x] `app/models.py` — `LogEvent` ORM model (id, timestamp, level, service, message, trace_id, created_at)
- [x] Indexes on `timestamp`, `service`, `level`
- [x] `app/schemas.py` — Pydantic request/response schemas for log ingest
- [x] `app/services/ingestion.py` — parse JSONL, validate, normalize, persist
- [x] `app/api/ingest.py` — `POST /logs/ingest` (file upload + JSON batch)
- [x] Wire ingest router in `app/main.py`
- [x] DB tables created on startup
- [x] `sample_logs.jsonl` — representative log lines
- [x] `generate_logs.py` — synthetic generator with optional error-spike injection
- [x] Manual verify: ingest sample file, rows in DB

---

## Step 3 — Metrics Aggregation

- [x] `app/services/metrics.py` — windowed error aggregation + rolling baseline
- [x] `app/api/metrics.py` — `GET /metrics/errors` (time-bucketed counts/rates)
- [x] Wire metrics router in `app/main.py`
- [x] Manual verify: ingest logs, endpoint returns chart-ready series

---

## Step 4 — Rule Detection + Analyze + Alerts Table

- [x] `app/models.py` — `Alert` ORM model (id, created_at, window_start, window_end, severity, error_count, baseline, services JSON, summary, webhook_status)
- [x] `app/services/detection.py` — spike detection (2× baseline OR fixed threshold over 5-min windows)
- [x] `app/api/analyze.py` — `POST /analyze` runs detection, persists alert on breach
- [x] `app/api/alerts.py` — `GET /alerts` lists past incidents
- [x] Wire analyze + alerts routers in `app/main.py`
- [x] Manual verify: spike in generator triggers alert record

---

## Step 5 — LLM Enrichment + Fallback

- [x] Add `openai` SDK to `requirements.txt`
- [x] `app/services/ai_analyzer.py` — OpenAI client, JSON mode, retry logic
- [x] Strict JSON schema: `{ is_anomaly, severity, likely_cause, confidence }`
- [x] Aggregated summary only (per-service counts, baselines, top messages, ~10 samples)
- [x] Fallback on OpenAI failure — rule result + templated summary (graceful degradation)
- [x] Integrate AI layer into detection flow (only when spike flagged)
- [x] Manual verify: alert summary enriched by LLM (or fallback if key invalid)

---

## Step 6 — Webhook + Mock Receiver

- [x] `app/services/alerting.py` — build Slack/Teams-style payload, dispatch, record status
- [x] `app/api/webhook.py` — `POST /mock-webhook` logs receipt locally
- [x] `WEBHOOK_URL` config drives dispatch target (default: local mock)
- [x] `webhook_status` persisted on each alert
- [x] Manual verify: breach fires webhook, mock endpoint logs payload

---

## Step 7 — Dashboard (React SPA)

- [x] Scaffold `frontend/` — Vite + React
- [x] Chart library (Chart.js or Recharts) — error-rate trend
- [x] Health score / status display
- [x] Recent alerts panel (severity + AI summary)
- [x] "Run Analyze" demo button → `POST /analyze`
- [x] Vite dev proxy to FastAPI for local dev
- [x] `npm run build` → serve `frontend/dist/` via FastAPI `StaticFiles`
- [x] Single-server runtime (uvicorn only in demo/prod)
- [x] Manual verify: dashboard loads, charts populate, analyze button works

---

## Step 8 — Tests + Docs + Deck

- [x] Add `pytest`, `httpx` to `requirements.txt`
- [x] `tests/` — ingest parsing tests
- [x] `tests/` — spike detection tests (fixture with injected spike)
- [x] `README.md` — setup, run, demo steps, architecture diagram
- [x] Postgres/Supabase production upgrade path documented
- [x] Deck outline (slides: problem, architecture, demo flow, production path)
- [x] All pytest green (8 passed)

---

## Deliverables Checklist (MVP Complete)

- [x] All API endpoints live (`/logs/ingest`, `/metrics/errors`, `/analyze`, `/alerts`, `/health`, `/ready`, `/mock-webhook`)
- [x] Hybrid detection (rules + LLM + fallback)
- [x] Dashboard with charts and alerts
- [x] `sample_logs.jsonl` + `generate_logs.py`
- [x] `prompts.md` audit log maintained
- [x] `.env.example` + `.gitignore`
- [x] End-to-end demo path documented in README

---

## Environment Variables

| Variable | Required | Default |
|----------|----------|---------|
| `OPENAI_API_KEY` | Yes | — |
| `OPENAI_MODEL` | No | `gpt-4o-mini` |
| `DATABASE_URL` | No | `sqlite:///./watchdog.db` |
| `WEBHOOK_URL` | No | `http://127.0.0.1:8000/mock-webhook` |

---

*Last updated: 2026-07-12 — Refinement priorities 1–4 complete (v0.4.0)*

---

## Refinement Backlog (post-review)

Items below are **structurally present** but need further dev before calling this production-ready.

### Placeholder / partial — prioritize next

| Area | Status | Gap |
|------|--------|-----|
| **LLM enrichment** | Done | Live OpenAI path verified (`source=openai`). Fallback + unit tests added. |
| **Webhook alerting** | Done | Generic JSON + in-process mock + HTTP path. Retry still optional. |
| **Health score** | Done | `GET /metrics/health` backend API; dashboard consumes it. |
| **Automated detection** | Done | APScheduler interval + stream trigger on error ingest. |
| **Alert lifecycle** | Done | Dedup + `open` → `ack` → `resolved`; resolution API + dashboard actions. |
| **Ingest API** | Done | `/logs/ingest/raw`, size limit, optional `X-API-Key` auth. |
| **Storage layer** | Done | Alembic migrations + repositories. SQLite default, Postgres via env. |
| **Tests** | Done | 62 pytest cases across all pipeline stages. |
| **Dashboard UX** | Done | v3 Ops view (default) + Classic toggle; chart filters; ack/resolve; quality panel. |
| **Ops / packaging** | Deferred | Docker/CI optional per user request. |

### Suggested next-sprint order (brief)

1. ~~Validate LLM path end-to-end~~ — Done
2. ~~Alert dedup + state~~ — Done (`open`/`ack`/`resolved`)
3. ~~Webhook hardening~~ — Done (Slack Block Kit, retry/backoff)
4. ~~Scheduled analyze~~ — Done (+ fast path)
5. ~~Health score API~~ — Done
6. ~~Dashboard v2/v3~~ — Done (Ops + Classic views)
7. **Migrations + Postgres** — Alembic done; smoke test still optional
8. **Docker + CI** — Deferred
