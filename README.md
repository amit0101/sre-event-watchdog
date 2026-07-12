# SRE Event Watchdog

API-first Intelligent Observability & Event Watchdog — ingests JSONL logs, detects error spikes (rules + LLM), fires webhook alerts, and surfaces health trends on a React dashboard.

## Features

- **Log ingestion** — JSONL upload, raw body, and JSON batch endpoints with optional API key
- **Metrics** — windowed error aggregation, per-service breakdown, filterable timeseries
- **Hybrid detection** — per-service EWMA baselines, trend context, correlation, fast path (60s), AI analysis
- **Resilience** — OpenAI cache, payload truncation, automatic fallback on API failure
- **Alerting** — dedup, `open` → `ack` → `resolved` lifecycle, Slack Block Kit, webhook retry
- **Dashboard** — **Ops view** (default, monitoring-style) + **Classic view** toggle; chart filters; ack/resolve actions; quality panel

## Architecture

```mermaid
flowchart LR
    generator[generate_logs.py] -->|JSONL| ingest[POST_logs_ingest]
    ingest --> ingestion[IngestionService]
    ingestion --> db[(log_events)]
    db --> metrics[MetricsService]
    metrics --> detection[RuleDetection]
    detection -->|spike| ai[AIAnalyzer]
    detection -->|acute| fast[FastPath]
    ai --> alerts[(alerts)]
    fast --> alerts
    alerts --> webhook[WebhookDispatcher]
    webhook --> mock[mock_webhook]
    db --> dashboard[ReactDashboard]
    alerts --> dashboard
```

## Requirements

- Python 3.13
- Node.js 18+ (for dashboard build)
- OpenAI API key

## Quick Start

```bash
# Backend setup
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# Set OPENAI_API_KEY in .env

# Run API (serves built dashboard when frontend/dist exists)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Build dashboard (single-server demo)

```bash
cd frontend
npm install
npm run build
cd ..
uvicorn app.main:app --host 127.0.0.1 --port 8000
# Dashboard: http://127.0.0.1:8000/  (Ops view default; toggle Classic in top-right)
```

### Frontend dev mode (hot reload + API proxy)

```bash
# Terminal 1
uvicorn app.main:app --reload --port 8000

# Terminal 2
cd frontend && npm install && npm run dev
# Dashboard dev: http://127.0.0.1:5173
```

## Demo Walkthrough

```bash
# 1. Generate logs with an error spike
python generate_logs.py --spike -n 150 -o spike.jsonl

# Correlated cascade (auth → payment)
python generate_logs.py --correlated-spike -n 150 -o correlated.jsonl

# High-latency errors during spike window
python generate_logs.py --spike --latency-spike -n 150 -o latency.jsonl

# 2. Ingest
curl -F "file=@spike.jsonl" http://127.0.0.1:8000/logs/ingest

# 3. View metrics
curl "http://127.0.0.1:8000/metrics/errors?window_minutes=60"
curl "http://127.0.0.1:8000/metrics/timeseries?window_minutes=60&level=ERROR"
curl "http://127.0.0.1:8000/metrics/levels?window_minutes=60"

# 4. Run detection + AI enrichment + webhook
curl -X POST http://127.0.0.1:8000/analyze -H "Content-Type: application/json" -d '{"window_minutes":5}'

# 5. Alert lifecycle
curl http://127.0.0.1:8000/alerts
curl -X PATCH http://127.0.0.1:8000/alerts/1/ack -H "Content-Type: application/json" -d '{"ack_by":"oncall"}'
curl -X PATCH http://127.0.0.1:8000/alerts/1/resolution -H "Content-Type: application/json" -d '{"resolution":"true_positive"}'

# 6. Quality report
curl "http://127.0.0.1:8000/alerts/quality-report?days=7"

# 7. Check mock webhook receipts
curl http://127.0.0.1:8000/mock-webhook/received
```

Or use the dashboard **Analyze** button after ingesting logs.

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/logs/ingest` | Upload JSONL log file |
| POST | `/logs/ingest/raw` | Ingest raw JSONL body |
| POST | `/logs/ingest/batch` | Ingest JSON array of events |
| GET | `/metrics/errors` | Time-bucketed error counts/rates |
| GET | `/metrics/timeseries` | Filterable chart series (level, service) |
| GET | `/metrics/levels` | Per-level counts for filter chips |
| GET | `/metrics/health` | Backend health score |
| GET | `/metrics/services` | Per-service error breakdown |
| POST | `/analyze` | Run spike detection, AI analysis, alert + webhook |
| GET | `/alerts` | List recent alerts |
| PATCH | `/alerts/{id}/ack` | Acknowledge alert (`open` → `ack`) |
| PATCH | `/alerts/{id}/resolution` | Resolve alert (`true_positive`, `false_positive`, etc.) |
| GET | `/alerts/quality-report` | Alert quality metrics |
| GET | `/health` | Liveness probe |
| GET | `/ready` | Readiness (DB reachable) |
| POST | `/mock-webhook` | Local webhook sink |
| GET | `/docs` | OpenAPI/Swagger UI |

## Log Format (JSONL)

```json
{"timestamp":"2026-07-12T10:00:00Z","level":"ERROR","service":"payment-service","message":"timeout","trace_id":"abc-123","host":"host-a","pod":"pod-1","region":"us-east-1","http_status":503,"latency_ms":2400}
```

Fields: `timestamp` (ISO8601), `level` (`INFO|WARN|ERROR`), `service`, `message`, optional `trace_id`, `host`, `pod`, `region`, `http_status`, `latency_ms`.

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OPENAI_API_KEY` | Yes | — | OpenAI API key |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | Model for AI analysis |
| `DATABASE_URL` | No | `sqlite:///./watchdog.db` | SQLAlchemy DB URL |
| `WEBHOOK_URL` | No | `http://127.0.0.1:8000/mock-webhook` | Alert webhook target |
| `WEBHOOK_MAX_RETRIES` | No | `3` | Webhook delivery retries |
| `FAST_PATH_INTERVAL_SECONDS` | No | `18` | Fast-path scheduler cadence |
| `INGEST_API_KEY` | No | — | Optional ingest auth header |

## Production Database

Local dev uses SQLite. For production, set `DATABASE_URL` to Postgres (e.g. Supabase):

```
DATABASE_URL=postgresql+psycopg://user:pass@host:5432/watchdog
```

Install driver: `pip install psycopg[binary]`. No application code changes required.

## Testing

```bash
pytest -v
```

## Project Structure

```
app/
  main.py              # FastAPI app factory
  config.py            # pydantic-settings
  db.py, models.py     # SQLAlchemy layer
  schemas.py           # Pydantic DTOs
  api/                 # REST routers
  services/            # ingestion, metrics, detection, ai, alerting, correlation, fast_path
frontend/              # React SPA (Vite + Recharts) — Ops + Classic views
tests/                 # pytest suite (62 cases)
generate_logs.py       # synthetic log generator (--spike, --correlated-spike, --latency-spike)
sample_logs.jsonl      # sample data
DEVELOPMENT_PLAN.md    # build progress tracker
DETECTION_ENHANCEMENTS.md  # statistical detection phases 0–9
DECK_OUTLINE.md        # presentation outline
PRESENTATION.md        # submission deck (Markdown source)
docs/presentation/     # print-ready PDF + rendered diagram assets
prompts.md             # prompt audit log
```

## Presentation

- **Markdown:** [`PRESENTATION.md`](PRESENTATION.md)
- **PDF (print-ready):** [`docs/presentation/SRE_Event_Watchdog_Presentation.pdf`](docs/presentation/SRE_Event_Watchdog_Presentation.pdf)

Regenerate with `python scripts/build_presentation.py` (see [`SUBMISSION.md`](SUBMISSION.md) for options).

## Production Readiness

The MVP ships a working end-to-end watchdog. Production would close these gaps (full detail in deck Slide 15):

| Area | MVP (shipped) | Production path |
|------|---------------|-----------------|
| Database | SQLite, swappable via `DATABASE_URL` | Postgres + connection pooling |
| Migrations | Alembic versioned | Read replicas, time-partitioned events |
| Ingest | Batch POST | Queue/stream (Kafka/Redis) + workers |
| Detection | Rules + LLM on aggregates | Streaming aggregates or time-series DB |
| Auth | Optional `INGEST_API_KEY` | OAuth2/OIDC, secrets manager |
| Alerts | Dedup, lifecycle, webhook retry | Cooldowns, severity routing, multi-channel |
| Observability | `/health`, `/ready` | Structured JSON logs, request IDs, Prometheus, traces |
| CI/CD | Local pytest | GitHub Actions, Dockerfile, docker-compose |
| Retention | Keep all events | Rollups, TTL, archival tiers |

**Already covered:** pydantic-settings, DB indexes, LLM timeout/retry/fallback, analysis cache, alert dedup + `open`→`ack`→`resolved`, Slack Block Kit, 62 pytest cases.

## License

MIT (demo / educational project)
