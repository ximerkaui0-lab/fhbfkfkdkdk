"""Tests for structured logging and audit trail."""

from __future__ import annotations

import json
from pathlib import Path

from sentinelflow.config import LoggingConfig
from sentinelflow.logging_config import AuditLogger, JSONFormatter, setup_logging


class TestJSONFormatter:
    def test_format_output_is_valid_json(self) -> None:
        import logging

        fmt = JSONFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="hello %s",
            args=("world",),
            exc_info=None,
        )
        output = fmt.format(record)
        data = json.loads(output)
        assert data["message"] == "hello world"
        assert data["level"] == "INFO"
        assert "timestamp" in data


class TestAuditLogger:
    def test_log_classification(self, tmp_path: Path) -> None:
        config = LoggingConfig(
            audit_file=str(tmp_path / "audit.log"),
            output_file=str(tmp_path / "app.log"),
        )
        audit = AuditLogger(config)
        audit.log_classification(
            alert_id="EVT-001",
            original_severity="high",
            assigned_severity="P2",
            confidence=0.92,
            model_version="1.0.0",
            ttps=["T1071"],
        )
        log_content = (tmp_path / "audit.log").read_text()
        assert "EVT-001" in log_content
        assert "classification_decision" in log_content

    def test_log_pipeline_event(self, tmp_path: Path) -> None:
        config = LoggingConfig(
            audit_file=str(tmp_path / "audit.log"),
            output_file=str(tmp_path / "app.log"),
        )
        audit = AuditLogger(config)
        audit.log_pipeline_event("pipeline_start", {"lookback_hours": 24})
        log_content = (tmp_path / "audit.log").read_text()
        assert "pipeline_start" in log_content


class TestSetupLogging:
    def test_setup_creates_audit_logger(self, tmp_path: Path) -> None:
        config = LoggingConfig(
            output_file=str(tmp_path / "app.log"),
            audit_file=str(tmp_path / "audit.log"),
        )
        audit = setup_logging(config)
        assert isinstance(audit, AuditLogger)
