# SRE Event Watchdog — Submission Package

## Checklist

| Item | Status | Location |
|------|--------|----------|
| Public GitHub repository | See repo URL below | All source in repo root |
| `prompts.md` audit log | Complete | [`prompts.md`](prompts.md) |
| Presentation deck | Complete | [`PRESENTATION.md`](PRESENTATION.md) |
| Cloud resources decommissioned | Confirmed | See below |

---

## Repository

**GitHub:** https://github.com/amit0101/sre-event-watchdog

Clone and run:

```bash
git clone https://github.com/amit0101/sre-event-watchdog
cd sre-event-watchdog
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add OPENAI_API_KEY
cd frontend && npm install && npm run build && cd ..
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` — Ops dashboard is the default view.

---

## Audit Log

Full prompt history maintained in [`prompts.md`](prompts.md) (Turns 1–12), including architecture decisions, refinement priorities, detection enhancement phases, and elapsed time tracking.

---

## Presentation

Markdown deck with architecture diagrams and dashboard screenshots: [`PRESENTATION.md`](PRESENTATION.md)

Screenshots (1440×900 @2x):

- [`docs/screenshots/ops-dashboard.png`](docs/screenshots/ops-dashboard.png) — Ops view (default)
- [`docs/screenshots/classic-dashboard.png`](docs/screenshots/classic-dashboard.png) — Classic view

---

## Cloud Resources — Decommission Confirmation

**Confirmed: no project-specific cloud resources require decommissioning.**

This submission was built and demonstrated entirely on local infrastructure:

| Resource | Usage | Status |
|----------|-------|--------|
| SQLite (`watchdog.db`) | Local dev database | Local file only; not a cloud service |
| Uvicorn / FastAPI | Local API + dashboard server | Process stopped after demo |
| OpenAI API | LLM analysis (`gpt-4o-mini`) | API key in local `.env` only (not committed); no OpenAI project resources provisioned |
| Postgres / Supabase | Documented upgrade path only | **Never provisioned** for this project |
| Docker / CI | Deferred | **Never provisioned** |
| Webhook | Local `/mock-webhook` sink | In-process only |

No AWS, GCP, Azure, Heroku, Railway, Render, or Supabase accounts were opened or left running for this deliverable.

---

## Test & Quality Summary

- **62 pytest cases** — ingestion, detection, AI fallback, webhook, pipeline, phases 0–9, refinements
- **Version:** 0.4.0
- **Session elapsed:** ~2h (see `prompts.md`)
