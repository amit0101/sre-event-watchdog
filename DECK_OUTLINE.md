# SRE Event Watchdog — Presentation Deck Outline

## Slide 1 — Title
- **SRE Event Watchdog**: Intelligent Observability MVP
- API-first · Rules + LLM · Webhook alerts · Live dashboard

## Slide 2 — Problem
- Microservices emit high-volume logs; manual triage is slow
- Error spikes are easy to miss until customers are impacted
- Need automated detection with human-readable incident context

## Slide 3 — Solution Overview
- Ingest JSONL logs via REST API
- Windowed metrics + rolling baseline
- Hybrid detection: rules flag spikes → LLM confirms & explains
- Webhook alerts + dashboard for SRE visibility

## Slide 4 — Architecture (show mermaid)
- Log generator → `/logs/ingest` → SQLite/Postgres
- Metrics → Detection → AI analyzer → Alerts → Webhook
- Dashboard reads metrics + alerts APIs

## Slide 5 — Tech Stack
- Python 3.13, FastAPI, SQLAlchemy, Pydantic v2
- OpenAI JSON mode (`gpt-4o-mini` default)
- React + Vite + Recharts dashboard
- Single uvicorn process serves API + built SPA

## Slide 6 — Detection Logic
- Rule layer: `error_rate > 2× baseline` OR `count ≥ threshold`
- AI layer: aggregated summary only (no raw log dump)
- Fallback on OpenAI failure — graceful degradation

## Slide 7 — Live Demo Flow
1. `python generate_logs.py --spike -o spike.jsonl`
2. `curl -F file=@spike.jsonl http://localhost:8000/logs/ingest`
3. `curl -X POST http://localhost:8000/analyze`
4. Open dashboard — health score, chart, alert card
5. Show `/mock-webhook/received` payload

## Slide 8 — API Surface
- `/logs/ingest`, `/metrics/errors`, `/analyze`, `/alerts`
- `/health`, `/ready`, `/mock-webhook`
- OpenAPI at `/docs`

## Slide 9 — Production Upgrade Path
- Swap `DATABASE_URL` to Postgres/Supabase (one env change)
- Point `WEBHOOK_URL` to Slack/Teams/PagerDuty
- Containerize with `python:3.13-slim`
- Optional: scheduled analyze cron, auth on ingest

## Slide 10 — Results & Next Steps
- MVP delivered in single session: ingest → detect → alert → visualize
- Tests: ingestion parsing + spike fixture
- Next: multi-tenant auth, retention policies, PagerDuty integration
