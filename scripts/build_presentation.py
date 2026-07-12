#!/usr/bin/env python3
"""Build print-optimized HTML and PDF presentation from deck template."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRES_DIR = ROOT / "docs" / "presentation"
DIAGRAMS_DIR = PRES_DIR / "diagrams"
ASSETS_DIR = PRES_DIR / "assets"
SCREENSHOTS_DIR = ROOT / "docs" / "screenshots"


def render_mermaid_diagrams() -> None:
    """Render .mmd files to PNG via mermaid-cli (npx)."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    for mmd in sorted(DIAGRAMS_DIR.glob("*.mmd")):
        out = ASSETS_DIR / f"{mmd.stem}.png"
        cmd = [
            "npx",
            "-y",
            "@mermaid-js/mermaid-cli",
            "-i",
            str(mmd),
            "-o",
            str(out),
            "-b",
            "transparent",
            "-w",
            "1600",
            "-H",
            "900",
            "-s",
            "2",
        ]
        print(f"Rendering {mmd.name} → {out.name}")
        subprocess.run(cmd, cwd=ROOT, check=True)


def capture_dashboard_screenshots(base_url: str) -> None:
    """Capture full-width dashboard screenshots with Playwright."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit("Install playwright: pip install playwright && playwright install chromium") from exc

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    viewports = {"ops": 1440, "classic": 1440}

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, width in viewports.items():
            page = browser.new_page(viewport={"width": width, "height": 900}, device_scale_factor=2)
            page.goto(base_url, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(2500)
            if name == "classic":
                page.click("text=Classic")
                page.wait_for_timeout(1500)
            path = SCREENSHOTS_DIR / f"{name}-dashboard-full.png"
            page.screenshot(path=str(path), full_page=False)
            print(f"Screenshot saved: {path}")
        browser.close()


def build_html() -> str:
    """Return complete HTML deck."""
    def img(path: str, alt: str, frame_class: str = "") -> str:
        return (
            f'<div class="image-frame {frame_class}">'
            f'<img src="{path}" alt="{alt}" />'
            f"</div>"
            f'<p class="image-caption">{alt}</p>'
        )

    def diagram(name: str, caption: str, frame_class: str = "wide") -> str:
        return (
            f'<div class="diagram-frame {frame_class}">'
            f'<img src="assets/{name}.png" alt="{caption}" />'
            f"</div>"
            f'<p class="image-caption">{caption}</p>'
        )

    slides = []

    slides.append(
        """
    <section class="slide title-slide">
      <div class="slide-body">
        <p class="slide-kicker">Submission Deck · v0.4.0</p>
        <h1 class="slide-title">SRE Event Watchdog</h1>
        <p class="slide-subtitle">API-first intelligent observability for microservice logs — rules + LLM hybrid detection, webhook alerts, and an Ops monitoring dashboard.</p>
        <div class="badge-row">
          <span class="badge">FastAPI</span>
          <span class="badge">OpenAI JSON</span>
          <span class="badge">EWMA Baselines</span>
          <span class="badge">React Ops UI</span>
        </div>
        <p class="title-meta">Author: AI-assisted build (Cursor) · Date: 2026-07-12 · Session: ~2 hours</p>
      </div>
      <div class="slide-footer"><span>SRE Event Watchdog</span><span>Slide 1</span></div>
    </section>
        """
    )

    slides.append(
        """
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 2</p><h2 class="slide-title">Problem</h2></div>
      <div class="slide-body">
        <p>Microservice architectures generate <strong>high-volume, heterogeneous logs</strong>. Manual triage is slow and spikes are easy to miss.</p>
        <table>
          <tr><th>Pain</th><th>Impact</th></tr>
          <tr><td>Manual log triage</td><td>Slow incident response</td></tr>
          <tr><td>Single-window thresholds</td><td>Miss escalating trends</td></tr>
          <tr><td>Raw log noise</td><td>Hard to spot root cause</td></tr>
          <tr><td>Alert fatigue</td><td>Duplicate / low-quality pages</td></tr>
        </table>
        <div class="highlight-box"><strong>Goal:</strong> Automate spike detection, enrich with AI context, and give SREs a familiar monitoring surface.</div>
      </div>
      <div class="slide-footer"><span>Problem</span><span>Slide 2</span></div>
    </section>
        """
    )

    slides.append(
        f"""
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 3</p><h2 class="slide-title">Solution Overview</h2></div>
      <div class="slide-body">
        {diagram("solution-overview", "End-to-end data flow: ingest → detect → alert → dashboard")}
        <p><strong>Hybrid detection:</strong> rules catch spikes fast; LLM explains why; fast path handles acute bursts without API latency.</p>
      </div>
      <div class="slide-footer"><span>Solution</span><span>Slide 3</span></div>
    </section>
        """
    )

    slides.append(
        f"""
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 4</p><h2 class="slide-title">Architecture Layers</h2></div>
      <div class="slide-body two-col">
        <div>{diagram("architecture-layers", "Layered architecture: API → services → data + dashboard", "tall")}</div>
        <div>
          <table>
            <tr><th>Layer</th><th>Technology</th></tr>
            <tr><td>API</td><td>FastAPI, Pydantic v2, OpenAPI</td></tr>
            <tr><td>Storage</td><td>SQLAlchemy, Alembic, SQLite</td></tr>
            <tr><td>AI</td><td>OpenAI gpt-4o-mini, JSON mode</td></tr>
            <tr><td>UI</td><td>React + Vite + Recharts</td></tr>
            <tr><td>Runtime</td><td>Single uvicorn process</td></tr>
          </table>
        </div>
      </div>
      <div class="slide-footer"><span>Architecture</span><span>Slide 4</span></div>
    </section>
        """
    )

    slides.append(
        f"""
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 5</p><h2 class="slide-title">Detection Pipeline</h2></div>
      <div class="slide-body">
        {diagram("detection-pipeline", "Sequence: ingest → detect → correlate → AI → webhook", "wide")}
        <p>Phases 0–9 delivered: schema, EWMA baselines, trends, template clustering, correlation, fast path, latency features, ensemble, feedback loop, cost guardrails.</p>
      </div>
      <div class="slide-footer"><span>Detection</span><span>Slide 5</span></div>
    </section>
        """
    )

    slides.append(
        """
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 6</p><h2 class="slide-title">Statistical Detection</h2></div>
      <div class="slide-body">
        <table>
          <tr><th>Capability</th><th>Method</th></tr>
          <tr><td>Per-service baseline</td><td>EWMA (α=0.3), cold-start fallback</td></tr>
          <tr><td>Spike rule</td><td>rate &gt; 2.5× baseline OR count ≥ max(10, 3×baseline)</td></tr>
          <tr><td>Trend context</td><td>Last 3 windows → escalation vs recovery</td></tr>
          <tr><td>Template dedup</td><td>Normalize UUIDs/IPs → template_id</td></tr>
          <tr><td>Correlation</td><td>Earliest ERROR → auth → payment</td></tr>
          <tr><td>Fast path</td><td>≥5 errors in 60s AND ≥4× baseline</td></tr>
          <tr><td>Ensemble</td><td>needs_review when severities diverge</td></tr>
        </table>
      </div>
      <div class="slide-footer"><span>Detection</span><span>Slide 6</span></div>
    </section>
        """
    )

    slides.append(
        """
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 7</p><h2 class="slide-title">AI Analysis (Cost-Aware)</h2></div>
      <div class="slide-body two-col">
        <div>
          <h3>Input (aggregated only)</h3>
          <ul>
            <li>Per-service counts &amp; EWMA baselines</li>
            <li>Top templates + trend context</li>
            <li>Correlated services, latency/status</li>
          </ul>
          <p><strong>Guardrails:</strong> 10-min cache, payload truncation, rule fallback.</p>
        </div>
        <div>
          <h3>Output (strict JSON)</h3>
          <div class="json-block">{
  "is_anomaly": true,
  "severity": "high",
  "likely_cause": "auth-service JWT failures cascading to payment-service",
  "confidence": 0.85
}</div>
        </div>
      </div>
      <div class="slide-footer"><span>AI</span><span>Slide 7</span></div>
    </section>
        """
    )

    slides.append(
        f"""
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 8</p><h2 class="slide-title">Alert Lifecycle &amp; Webhooks</h2></div>
      <div class="slide-body two-col">
        <div>{diagram("alert-lifecycle", "Alert states: open → ack → resolved")}</div>
        <div>
          <ul>
            <li><strong>Dedup:</strong> SHA-256 fingerprint (window + services + template)</li>
            <li><strong>Webhook:</strong> Slack Block Kit, 3× retry with backoff</li>
            <li><strong>Feedback:</strong> quality-report API (FP rate, agreement)</li>
          </ul>
        </div>
      </div>
      <div class="slide-footer"><span>Alerts</span><span>Slide 8</span></div>
    </section>
        """
    )

    ops_img = "../screenshots/ops-dashboard-full.png"
    if not (SCREENSHOTS_DIR / "ops-dashboard-full.png").exists():
        ops_img = "../screenshots/ops-dashboard.png"

    slides.append(
        f"""
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 9</p><h2 class="slide-title">Dashboard — Ops View (Default)</h2></div>
      <div class="slide-body">
        <p>Grafana-inspired layout: neutral chrome, color only for severity/health. Filters for time range, log level, service, and metric type.</p>
        {img(ops_img, "Ops dashboard — health critical, error spike, alerts with ack/resolve actions")}
      </div>
      <div class="slide-footer"><span>Dashboard</span><span>Slide 9</span></div>
    </section>
        """
    )

    classic_img = "../screenshots/classic-dashboard-full.png"
    if not (SCREENSHOTS_DIR / "classic-dashboard-full.png").exists():
        classic_img = "../screenshots/classic-dashboard.png"

    slides.append(
        f"""
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 10</p><h2 class="slide-title">Dashboard — Classic View</h2></div>
      <div class="slide-body">
        <p>Original card layout preserved via Ops ↔ Classic toggle (saved in browser localStorage).</p>
        {img(classic_img, "Classic dashboard — health score, trend chart, alert list")}
      </div>
      <div class="slide-footer"><span>Dashboard</span><span>Slide 10</span></div>
    </section>
        """
    )

    slides.append(
        """
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 11</p><h2 class="slide-title">API Surface</h2></div>
      <div class="slide-body">
        <table>
          <tr><th>Endpoint</th><th>Purpose</th></tr>
          <tr><td>POST /logs/ingest</td><td>JSONL upload</td></tr>
          <tr><td>GET /metrics/timeseries</td><td>Filterable chart data</td></tr>
          <tr><td>GET /metrics/health</td><td>Backend health score</td></tr>
          <tr><td>POST /analyze</td><td>Full detection pipeline</td></tr>
          <tr><td>PATCH /alerts/{id}/ack</td><td>Acknowledge alert</td></tr>
          <tr><td>PATCH /alerts/{id}/resolution</td><td>Feedback loop</td></tr>
          <tr><td>GET /alerts/quality-report</td><td>Tuning metrics</td></tr>
        </table>
        <p>OpenAPI documentation: <strong>/docs</strong></p>
      </div>
      <div class="slide-footer"><span>API</span><span>Slide 11</span></div>
    </section>
        """
    )

    slides.append(
        """
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 12</p><h2 class="slide-title">Live Demo Flow</h2></div>
      <div class="slide-body two-col">
        <div class="code-block">python generate_logs.py --correlated-spike -n 200 -o spike.jsonl
curl -F "file=@spike.jsonl" http://localhost:8000/logs/ingest
curl -X POST http://localhost:8000/analyze \\
  -d '{"window_minutes":5}'
open http://localhost:8000/
curl http://localhost:8000/mock-webhook/received</div>
        <div>
          <h3>Browser verification (v0.4.0)</h3>
          <ul>
            <li>Health: <strong>critical</strong> (score 2–10%)</li>
            <li>82 errors / 60m, 4 open alerts</li>
            <li>Correlation: auth-service → payment-service</li>
            <li>Chart spike visible; ack/resolve live</li>
          </ul>
        </div>
      </div>
      <div class="slide-footer"><span>Demo</span><span>Slide 12</span></div>
    </section>
        """
    )

    slides.append(
        """
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 13</p><h2 class="slide-title">Testing &amp; Quality</h2></div>
      <div class="slide-body three-col">
        <div class="stat-card"><h3>Pipeline</h3><p>Ingest → metrics → detect → alert → webhook</p></div>
        <div class="stat-card"><h3>Phases 0–9</h3><p>Baselines, trends, templates, correlation, fast path</p></div>
        <div class="stat-card"><h3>Total</h3><p><strong>62 pytest cases</strong> — all green</p></div>
      </div>
      <div class="slide-body"><div class="code-block">pytest -v</div></div>
      <div class="slide-footer"><span>Testing</span><span>Slide 13</span></div>
    </section>
        """
    )

    slides.append(
        """
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 14</p><h2 class="slide-title">Production &amp; Cloud</h2></div>
      <div class="slide-body">
        <table>
          <tr><th>Area</th><th>MVP (shipped)</th><th>Production path</th></tr>
          <tr><td>Database</td><td>SQLite via SQLAlchemy</td><td>DATABASE_URL → Postgres</td></tr>
          <tr><td>Migrations</td><td>Alembic versioned</td><td>Connection pooling, read replicas</td></tr>
          <tr><td>Auth</td><td>Optional INGEST_API_KEY</td><td>OAuth2/OIDC + secrets manager</td></tr>
          <tr><td>Deploy</td><td>Local uvicorn</td><td>Docker + CI/CD + IaC</td></tr>
        </table>
        <div class="highlight-box"><strong>Cloud confirmation:</strong> No project-specific cloud resources provisioned. Local SQLite + OpenAI API only.</div>
      </div>
      <div class="slide-footer"><span>Production</span><span>Slide 14</span></div>
    </section>
        """
    )

    slides.append(
        """
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 15</p><h2 class="slide-title">Next Steps — Production Readiness</h2></div>
      <div class="slide-body">
        <p><span class="done-badge">✓ Already in MVP:</span> pydantic-settings, /health + /ready, DB indexes, LLM timeout/retry/fallback, analysis cache, alert dedup + lifecycle, webhook retry + Slack, optional ingest auth, 62 pytest cases.</p>
        <table class="compact-table">
          <tr><th>Area</th><th>What to build next</th></tr>
          <tr><td>Observability</td><td>Structured JSON logs + request IDs; Prometheus /metrics; OpenTelemetry traces</td></tr>
          <tr><td>API robustness</td><td>/api/v1 prefix, consistent error schema, rate limiting, pagination limits</td></tr>
          <tr><td>Reliability</td><td>Idempotent ingest, malformed-line quarantine, circuit breakers, backpressure</td></tr>
          <tr><td>Security</td><td>OAuth2/OIDC + JWT, RBAC, audit logging, PII redaction policy</td></tr>
          <tr><td>CI/CD</td><td>GitHub Actions (ruff + mypy + pytest), Dockerfile + docker-compose</td></tr>
          <tr><td>Scalability</td><td>Queue/stream ingest + workers; time-series store (TimescaleDB/ClickHouse)</td></tr>
          <tr><td>Alerting</td><td>Cooldown windows, severity-based routing, multi-channel (PagerDuty/email)</td></tr>
          <tr><td>Retention</td><td>Rollups, TTL, archival tiers (hot → warm → cold)</td></tr>
          <tr><td>GenAI cost</td><td>Track LLM cost/latency as first-class metrics</td></tr>
        </table>
        <div class="highlight-box"><em>"MVP runs on SQLite, but production Postgres is a config change — and the LLM is treated as an unreliable dependency with rule-based fallback."</em></div>
      </div>
      <div class="slide-footer"><span>Next Steps</span><span>Slide 15</span></div>
    </section>
        """
    )

    slides.append(
        f"""
    <section class="slide">
      <div class="slide-header"><p class="slide-kicker">Slide 16</p><h2 class="slide-title">Results &amp; Deliverables</h2></div>
      <div class="slide-body two-col">
        <div>
          <h3>Built in ~2 hours</h3>
          <ul class="checklist">
            <li>Full API-first watchdog</li>
            <li>Detection enhancements (Phases 0–9)</li>
            <li>Ops dashboard + ack lifecycle</li>
            <li>prompts.md audit log</li>
            <li>Public GitHub repo</li>
            <li>Presentation deck + PDF</li>
          </ul>
        </div>
        <div>
          <h3>Repository</h3>
          <p><strong>github.com/amit0101/sre-event-watchdog</strong></p>
          {diagram("data-model", "Simplified data model (appendix)", "tall")}
        </div>
      </div>
      <div class="slide-footer"><span>Results</span><span>Slide 16</span></div>
    </section>
        """
    )

    css_path = PRES_DIR / "print.css"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>SRE Event Watchdog — Presentation</title>
  <link rel="stylesheet" href="print.css" />
</head>
<body>
<div class="deck">
{''.join(slides)}
</div>
</body>
</html>
"""


def write_html() -> Path:
    html = build_html()
    out = PRES_DIR / "deck.html"
    out.write_text(html, encoding="utf-8")
    print(f"Wrote {out}")
    return out


def generate_pdf(html_path: Path, pdf_path: Path) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise SystemExit("Install playwright: pip install playwright && playwright install chromium") from exc

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(html_path.as_uri(), wait_until="networkidle")
        page.wait_for_timeout(1000)
        page.pdf(
            path=str(pdf_path),
            format="A4",
            landscape=True,
            print_background=True,
            margin={"top": "14mm", "right": "16mm", "bottom": "14mm", "left": "16mm"},
            prefer_css_page_size=True,
        )
        browser.close()
    print(f"Wrote {pdf_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build presentation HTML and PDF")
    parser.add_argument("--skip-diagrams", action="store_true")
    parser.add_argument("--capture-screenshots", action="store_true")
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--pdf-only", action="store_true")
    args = parser.parse_args()

    if not args.pdf_only:
        if not args.skip_diagrams:
            render_mermaid_diagrams()
        if args.capture_screenshots:
            capture_dashboard_screenshots(args.base_url)
        write_html()

    html_path = PRES_DIR / "deck.html"
    if not html_path.exists():
        write_html()
    pdf_path = PRES_DIR / "SRE_Event_Watchdog_Presentation.pdf"
    generate_pdf(html_path.resolve(), pdf_path)


if __name__ == "__main__":
    main()
