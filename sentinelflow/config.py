"""Configuration loading and validation via Pydantic models."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_ENV_VAR_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _resolve_env_vars(value: str) -> str:
    """Replace ``${VAR}`` placeholders with environment variable values."""

    def _replace(match: re.Match[str]) -> str:
        name = match.group(1)
        env_val = os.environ.get(name)
        if env_val is None:
            return match.group(0)  # leave placeholder intact
        return env_val

    return _ENV_VAR_RE.sub(_replace, value)


def _walk_and_resolve(obj: Any) -> Any:  # noqa: ANN401
    if isinstance(obj, dict):
        return {k: _walk_and_resolve(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_walk_and_resolve(v) for v in obj]
    if isinstance(obj, str):
        return _resolve_env_vars(obj)
    return obj


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------


class SplunkConfig(BaseModel):
    base_url: str
    token: str = ""
    verify_ssl: bool = True
    timeout_seconds: int = 30
    notable_index: str = "notable"
    lookback_hours: int = 24
    max_results: int = 10_000


class CrowdStrikeConfig(BaseModel):
    base_url: str = "https://api.crowdstrike.com"
    client_id: str = ""
    client_secret: str = ""
    timeout_seconds: int = 30
    verify_ssl: bool = True


class ServiceNowConfig(BaseModel):
    base_url: str
    username: str = ""
    password: str = ""
    timeout_seconds: int = 30
    table: str = "sn_si_incident"


class ClassificationConfig(BaseModel):
    model_path: str = "models/rf_classifier.joblib"
    vectorizer_path: str = "models/tfidf_vectorizer.joblib"
    confidence_threshold: float = 0.85
    auto_classify_threshold: float = 0.70
    severity_map: dict[str, str] = Field(
        default_factory=lambda: {
            "P1": "Critical",
            "P2": "High",
            "P3": "Medium",
            "P4": "Low",
            "P5": "Informational",
        }
    )


class MitreConfig(BaseModel):
    attack_data_url: str = (
        "https://raw.githubusercontent.com/mitre/cti/master/"
        "enterprise-attack/enterprise-attack.json"
    )
    cache_ttl_hours: int = 24
    local_cache_path: str = "data/mitre_attack.json"


class ResilienceConfig(BaseModel):
    max_retries: int = 5
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 60.0
    circuit_breaker_threshold: int = 5
    circuit_breaker_timeout_seconds: int = 120


class LoggingConfig(BaseModel):
    level: str = "INFO"
    format: str = "json"  # noqa: A003
    output_file: str = "logs/sentinelflow.log"
    audit_file: str = "logs/audit.log"
    max_bytes: int = 10_485_760
    backup_count: int = 10

    @field_validator("level")
    @classmethod
    def _validate_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if v.upper() not in allowed:
            msg = f"Invalid log level: {v}"
            raise ValueError(msg)
        return v.upper()


class PipelineConfig(BaseModel):
    concurrency: int = 20
    batch_size: int = 500
    dedup_window_minutes: int = 60


# ---------------------------------------------------------------------------
# Root settings
# ---------------------------------------------------------------------------


class Settings(BaseModel):
    """Top-level application settings loaded from YAML."""

    splunk: SplunkConfig
    crowdstrike: CrowdStrikeConfig = CrowdStrikeConfig()
    servicenow: ServiceNowConfig = ServiceNowConfig(base_url="")
    classification: ClassificationConfig = ClassificationConfig()
    mitre: MitreConfig = MitreConfig()
    resilience: ResilienceConfig = ResilienceConfig()
    logging: LoggingConfig = LoggingConfig()
    pipeline: PipelineConfig = PipelineConfig()


def load_settings(path: str | Path = "config.yaml") -> Settings:
    """Load, resolve env-var placeholders, and validate settings from *path*."""
    raw_text = Path(path).read_text(encoding="utf-8")
    raw: dict[str, Any] = yaml.safe_load(raw_text) or {}
    resolved = _walk_and_resolve(raw)
    return Settings.model_validate(resolved)
