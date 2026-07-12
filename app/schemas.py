"""Pydantic request/response schemas."""

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class LogLevel(str, Enum):
    INFO = "INFO"
    WARN = "WARN"
    ERROR = "ERROR"


class LogEventCreate(BaseModel):
    timestamp: datetime
    level: LogLevel
    service: str = Field(min_length=1, max_length=128)
    message: str = Field(min_length=1)
    trace_id: str | None = Field(default=None, max_length=64)
    host: str | None = Field(default=None, max_length=128)
    pod: str | None = Field(default=None, max_length=128)
    region: str | None = Field(default=None, max_length=64)
    http_status: int | None = Field(default=None, ge=100, le=599)
    latency_ms: int | None = Field(default=None, ge=0)
    template_id: str | None = Field(default=None, max_length=64)


class LogEventResponse(BaseModel):
    id: int
    timestamp: datetime
    level: str
    service: str
    message: str
    trace_id: str | None
    host: str | None
    pod: str | None
    region: str | None
    http_status: int | None
    latency_ms: int | None
    template_id: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class IngestResponse(BaseModel):
    ingested: int
    skipped: int
    errors: list[str] = Field(default_factory=list)
    analyze_triggered: bool = False
    analyze_message: str | None = None


class ErrorBucket(BaseModel):
    bucket_start: datetime
    bucket_end: datetime
    error_count: int
    error_rate: float


class MetricsErrorsResponse(BaseModel):
    buckets: list[ErrorBucket]
    total_errors: int
    baseline: float
    window_minutes: int
    bucket_minutes: int


class ServiceMetric(BaseModel):
    service: str
    error_count: int
    share: float


class ServiceMetricsResponse(BaseModel):
    services: list[ServiceMetric]
    total_errors: int
    baseline: float
    window_minutes: int


class HealthScoreResponse(BaseModel):
    score: int
    status: str
    total_errors: int
    baseline: float
    latest_error_rate: float
    error_rate_ratio: float
    open_alerts: int
    high_severity_alerts: int
    window_minutes: int


class AIAnalysisResult(BaseModel):
    is_anomaly: bool
    severity: str = Field(pattern=r"^(low|medium|high)$")
    likely_cause: str
    confidence: float = Field(ge=0.0, le=1.0)


class AnalyzeRequest(BaseModel):
    window_minutes: int = Field(default=5, ge=1, le=60)


class AnalyzeResponse(BaseModel):
    spike_detected: bool
    alert: "AlertResponse | None" = None
    message: str


class AlertResponse(BaseModel):
    id: int
    created_at: datetime
    window_start: datetime
    window_end: datetime
    severity: str
    error_count: int
    baseline: float
    services: dict[str, Any]
    summary: str
    webhook_status: str
    is_anomaly: bool
    likely_cause: str | None
    confidence: float | None
    ai_source: str
    dedup_key: str
    status: str
    trigger_source: str
    resolution: str | None = None
    resolved_by: str | None = None
    resolved_at: datetime | None = None
    rule_severity: str | None = None
    ai_severity: str | None = None
    agreement: bool | None = None

    model_config = {"from_attributes": True}


class AlertsListResponse(BaseModel):
    alerts: list[AlertResponse]
    total: int


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str


class ReadyResponse(BaseModel):
    status: str
    database: str
    scheduler: str


class WebhookPayload(BaseModel):
    alert_id: int
    severity: str
    summary: str
    error_count: int
    baseline: float
    window_start: datetime
    window_end: datetime
    services: dict[str, Any]
    likely_cause: str | None = None
    needs_review: bool | None = None
    agreement: bool | None = None


class MetricsLevelsResponse(BaseModel):
    levels: list[dict[str, int | str]]
    window_minutes: int
    service: str | None = None


class TimeseriesBucket(BaseModel):
    bucket_start: datetime
    bucket_end: datetime
    count: int
    rate: float


class MetricsTimeseriesResponse(BaseModel):
    buckets: list[TimeseriesBucket]
    total: int
    baseline: float
    window_minutes: int
    bucket_minutes: int
    level: str | None = None
    service: str | None = None


class AlertAckRequest(BaseModel):
    ack_by: str | None = Field(default=None, max_length=128)


class AlertResolutionRequest(BaseModel):
    resolution: str = Field(pattern=r"^(true_positive|false_positive|duplicate|ignored)$")
    resolved_by: str | None = Field(default=None, max_length=128)


class AlertQualityReport(BaseModel):
    period_days: int
    total_alerts: int
    resolved_alerts: int
    false_positive_count: int
    false_positive_rate: float
    agreement_count: int
    agreement_rate: float
    top_false_positive_templates: list[dict[str, Any]]
    ai_fallback_count: int
    analysis_cache_hits: int


class WebhookReceiptResponse(BaseModel):
    received: bool
    alert_id: int | None = None
