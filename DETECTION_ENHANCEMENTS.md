# Detection & Analysis Enhancements

Track statistical detection and analysis improvements extending the current MVP (rules → dedup → OpenAI JSON → alert).

**Reference:** linked from [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md)

Each phase is independently shippable and ordered by value-to-effort ratio. Later phases assume earlier schema changes exist.

---

## Progress Summary

| Phase | Name | Status |
|-------|------|--------|
| 0 | Schema additions | Done |
| 1 | Per-service, per-level baselines | Done |
| 2 | Trend context across windows | Done |
| 3 | Log pattern clustering | Done |
| 4 | Cross-service correlation | Done |
| 5 | Faster detection path (incremental) | Done |
| 6 | Richer feature set (latency/status) | Done |
| 7 | Ensemble / disagreement tracking | Done |
| 8 | Feedback loop for alert quality | Done |
| 9 | Cost/reliability guardrails | Done |

---

## Suggested Build Order

1. Phase 0 (schema) — blocking
2. Phase 1 (per-service baselines)
3. Phase 3 (clustering) — before Phase 2/4 quality
4. Phase 2 (trend context)
5. Phase 5 (fast path) — parallel with 2–4 after Phase 0
6. Phase 4 (correlation)
7. Phase 6 (latency/status)
8. Phase 7 (ensemble/disagreement)
9. Phase 8 (feedback loop)
10. Phase 9 (cost guardrails)

---

## Phase 0 — Schema additions (prerequisite)

### `log_events` — add columns

- [x] `host` TEXT NULL
- [x] `pod` TEXT NULL
- [x] `region` TEXT NULL
- [x] `http_status` INT NULL
- [x] `latency_ms` INT NULL
- [x] `template_id` TEXT NULL

### New table: `service_baselines`

- [x] `service`, `level`, `window_start`, `error_count`, `error_rate_ewma`, `updated_at`
- [x] PRIMARY KEY (`service`, `level`)

### New table: `log_templates`

- [x] `template_id`, `raw_examples` (JSON array), `first_seen`, `last_seen`, `occurrence_count`

### New table: `window_history`

- [x] `window_start`, `window_end`, `service`, `error_count`, `warn_count`, `info_count`, `top_template_ids`
- [x] PRIMARY KEY (`window_start`, `service`)

### `alerts` — add columns

- [x] `resolution`, `resolved_by`, `resolved_at`
- [x] `rule_severity`, `ai_severity`, `agreement`

### Generator & migrations

- [x] Alembic migration runs cleanly against existing data
- [x] All new columns nullable (old rows unaffected)
- [x] `generate_logs.py` emits optional `host`, `pod`, `region`, `http_status`, `latency_ms`
- [x] ERROR lines bias toward 5xx / high latency
- [x] Phase 0 tests pass

**Acceptance criteria:** migrations clean; generator updated; ingest accepts enriched fields.

---

## Phase 1 — Per-service, per-level baselines

**Replaces:** single global rolling average.

1. On ingest batch or scheduled job (every 1 min), update `service_baselines`:
   ```
   error_rate_ewma = alpha * current_window_rate + (1 - alpha) * previous_ewma
   ```
   `alpha = 0.3` (config-driven).
2. Rule layer: baseline by `(service, level)`; trigger when `error_rate[service] > 2.5 * baseline_ewma[service]` OR `error_count[service] >= max(10, 3 * baseline_ewma[service])`.
3. Cold start: services with < N windows (default 5) fall back to global baseline.

- [x] EWMA update on ingest/schedule
- [x] Per-service rule evaluation
- [x] Cold-start fallback
- [x] Unit tests: noisy vs quiet service

---

## Phase 2 — Trend context across windows

**Replaces:** single-window AI snapshot.

1. Pull last 3 windows per affected service from `window_history` on rule evaluation.
2. Add `trend` and `rate_of_change_pct` to AI input.
3. Update AI prompt for escalation vs recovering blip.
4. Log `window_history` on every window evaluation.

- [x] Window history recording
- [x] Trend payload in AI input
- [x] Prompt update
- [x] Spike replay references escalation language

---

## Phase 3 — Log pattern clustering

**Replaces:** exact-string `top_messages` in dedup.

1. Normalize at ingest: numbers, UUIDs, IPs, durations → placeholders; hash → `template_id`.
2. Regex normalization first (Drain3 optional later).
3. Store/update `log_templates` on ingest.
4. Dedup fingerprint uses `template_id` not raw message.
5. AI `top_messages` → top templates + example + count.

- [x] Normalization function
- [x] Template storage on ingest
- [x] Dedup uses template_id
- [x] Tests: same pattern, different trace_id → same template

---

## Phase 4 — Cross-service correlation

1. On rule fire for service A, check other services spiking (>1.5× baseline) same/preceding window.
2. Ordering heuristic: earliest ERROR per service → suspected direction A → B.
3. Add `correlated_services` to AI input.
4. Prompt: name root-cause service when correlation present; lower confidence when ambiguous.

- [x] Correlation detection
- [x] `correlated_services` in AI payload
- [x] `--correlated-spike` generator flag
- [x] Alert names upstream cause

---

## Phase 5 — Faster detection path

1. 60s window, evaluated every 15–20s (sliding).
2. Fast path (no AI): `error_count >= 5` in 60s AND `>= 4x` service baseline → immediate high severity alert, `ai_source: fast_path`, dedup applies.
3. Keep 5-min + AI path in parallel.

- [x] Fast-path evaluator
- [x] 15–20s cadence
- [x] Acute spike alert within one cycle

---

## Phase 6 — Richer feature set

1. Rule: `p95_latency_ms > 2x rolling p95 baseline` + elevated errors → bump severity.
2. AI input: `avg_latency_ms`, `p95_latency_ms`, `status_code_breakdown`.
3. No output schema expansion without consumer.

- [x] Latency baselines in rules
- [x] Richer AI input aggregates
- [x] `--latency-spike` generator flag

---

## Phase 7 — Ensemble / disagreement tracking

1. Store `rule_severity` and `ai_severity` separately; compute `agreement`.
2. If disagreement > one bucket → `needs_review: true` in webhook (don't block alert).

- [x] Rule severity mapping
- [x] `agreement` + `needs_review` flag
- [x] Webhook surfaces flag

---

## Phase 8 — Feedback loop

1. API to set `resolution` (`true_positive`, `false_positive`, `duplicate`, `ignored`).
2. Weekly/on-demand report: FP rate, agreement rate, top false-positive templates.

- [x] Resolution API
- [x] Quality report query

---

## Phase 9 — Cost/reliability guardrails

1. OpenAI cache keyed by `(service, top template_ids, error_count_bucket)`, TTL ~10 min.
2. Cap payload size (~2000 tokens); truncate by frequency.
3. Log fallback usage for Phase 8 report.

- [x] Analysis cache
- [x] Payload truncation
- [x] Fallback metrics

---

*Last updated: 2026-07-12 — All phases 0–9 complete*
