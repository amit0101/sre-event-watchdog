"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Validated runtime settings. Fails fast at startup if required vars are missing."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    openai_api_key: str = Field(..., description="OpenAI API key (required)")
    openai_model: str = Field(default="gpt-4o-mini", description="OpenAI model name")
    database_url: str = Field(
        default="sqlite:///./watchdog.db",
        description="SQLAlchemy database URL",
    )
    webhook_url: str = Field(
        default="http://127.0.0.1:8000/mock-webhook",
        description="Webhook destination for alert dispatch",
    )
    detection_window_minutes: int = Field(default=5, description="Spike detection window in minutes")
    spike_multiplier: float = Field(default=2.5, description="Per-service spike threshold vs EWMA baseline")
    fixed_error_threshold: int = Field(default=10, description="Absolute error count floor for spike detection")
    baseline_ewma_alpha: float = Field(default=0.3, description="EWMA smoothing factor for per-service baselines")
    baseline_cold_start_windows: int = Field(default=5, description="Min windows before per-service baseline is trusted")
    baseline_update_interval_seconds: int = Field(default=60, description="Scheduled baseline refresh interval")
    openai_timeout_seconds: float = Field(default=30.0, description="OpenAI request timeout")
    webhook_timeout_seconds: float = Field(default=10.0, description="Webhook dispatch timeout")
    webhook_max_retries: int = Field(default=3, description="Webhook delivery retry attempts")
    webhook_retry_backoff_seconds: float = Field(default=1.0, description="Initial webhook retry backoff")
    ingest_api_key: str | None = Field(default=None, description="Optional API key for ingest endpoints")
    ingest_max_bytes: int = Field(default=5_242_880, description="Max ingest payload size (5 MB default)")
    analyze_interval_minutes: int = Field(default=5, description="Scheduled analyze interval")
    analyze_on_ingest: bool = Field(default=True, description="Trigger analyze after error ingest")
    alert_dedup_window_minutes: int = Field(default=15, description="Dedup window for similar alerts")
    scheduler_enabled: bool = Field(default=True, description="Enable background analyze scheduler")
    correlation_baseline_multiplier: float = Field(
        default=1.5, description="Multiplier for cross-service correlation threshold"
    )
    fast_path_window_seconds: int = Field(default=60, description="Fast-path detection window in seconds")
    fast_path_interval_seconds: int = Field(default=18, description="Fast-path scheduler cadence in seconds")
    fast_path_min_errors: int = Field(default=5, description="Minimum errors for fast-path spike")
    fast_path_baseline_multiplier: float = Field(
        default=4.0, description="Fast-path rate multiplier vs service baseline"
    )
    analysis_cache_ttl_seconds: int = Field(default=600, description="OpenAI analysis cache TTL")
    analysis_payload_max_chars: int = Field(default=8000, description="Max serialized AI context size")
    app_name: str = Field(default="SRE Event Watchdog", description="Service display name")
    app_version: str = Field(default="0.4.0", description="Service version")

    @field_validator("openai_api_key")
    @classmethod
    def validate_openai_key_not_placeholder(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned or cleaned == "sk-your-key-here" or cleaned.startswith("sk-your-"):
            raise ValueError(
                "OPENAI_API_KEY appears to be a placeholder. Set a real key in .env"
            )
        return cleaned


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance (loaded once per process)."""
    return Settings()
