"""Structured JSON logging for audit trail compliance."""

from __future__ import annotations

import json
import logging
import logging.handlers
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sentinelflow.config import LoggingConfig


class JSONFormatter(logging.Formatter):
    """Emit log records as single-line JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        if record.exc_info and record.exc_info[1] is not None:
            log_entry["exception"] = self.formatException(record.exc_info)
        if hasattr(record, "extra_data"):
            log_entry["data"] = record.extra_data
        return json.dumps(log_entry, default=str)


class AuditLogger:
    """Dedicated audit logger for classification decisions and compliance."""

    def __init__(self, config: LoggingConfig) -> None:
        self._logger = logging.getLogger("sentinelflow.audit")
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False

        audit_path = Path(config.audit_file)
        audit_path.parent.mkdir(parents=True, exist_ok=True)

        handler = logging.handlers.RotatingFileHandler(
            audit_path,
            maxBytes=config.max_bytes,
            backupCount=config.backup_count,
        )
        handler.setFormatter(JSONFormatter())
        # Replace existing handlers so the logger always writes to the
        # configured path (avoids stale handles across reconfiguration).
        self._logger.handlers.clear()
        self._logger.addHandler(handler)

    def log_classification(
        self,
        alert_id: str,
        original_severity: str,
        assigned_severity: str,
        confidence: float,
        model_version: str,
        ttps: list[str],
    ) -> None:
        record_data = {
            "event_type": "classification_decision",
            "alert_id": alert_id,
            "original_severity": original_severity,
            "assigned_severity": assigned_severity,
            "confidence": round(confidence, 4),
            "model_version": model_version,
            "mitre_ttps": ttps,
            "timestamp": datetime.now(tz=UTC).isoformat(),
        }
        self._logger.info(
            "Classification decision for %s",
            alert_id,
            extra={"extra_data": record_data},
        )

    def log_pipeline_event(self, event_type: str, details: dict[str, Any]) -> None:
        record_data = {
            "event_type": event_type,
            **details,
            "timestamp": datetime.now(tz=UTC).isoformat(),
        }
        self._logger.info(
            "Pipeline event: %s",
            event_type,
            extra={"extra_data": record_data},
        )


def setup_logging(config: LoggingConfig) -> AuditLogger:
    """Configure application-wide structured logging and return the audit logger."""
    root = logging.getLogger("sentinelflow")
    root.setLevel(getattr(logging, config.level, logging.INFO))

    log_path = Path(config.output_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    file_handler = logging.handlers.RotatingFileHandler(
        log_path,
        maxBytes=config.max_bytes,
        backupCount=config.backup_count,
    )
    file_handler.setFormatter(JSONFormatter())

    console_handler = logging.StreamHandler()
    if config.format == "json":
        console_handler.setFormatter(JSONFormatter())
    else:
        console_handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )

    if not root.handlers:
        root.addHandler(file_handler)
        root.addHandler(console_handler)

    return AuditLogger(config)
