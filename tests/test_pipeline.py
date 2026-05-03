"""Tests for the SentinelFlow triage pipeline."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from sentinelflow.config import LoggingConfig, Settings
from sentinelflow.logging_config import AuditLogger
from sentinelflow.models import CrowdStrikeHost, EnrichedAlert, Severity, SplunkAlert
from sentinelflow.pipeline import SentinelFlowPipeline


@pytest.fixture()
def audit_logger(tmp_path: Path) -> AuditLogger:
    config = LoggingConfig(
        audit_file=str(tmp_path / "audit.log"),
        output_file=str(tmp_path / "app.log"),
    )
    return AuditLogger(config)


class TestPipeline:
    @pytest.mark.asyncio
    async def test_enrich_single(
        self,
        settings: Settings,
        audit_logger: AuditLogger,
        sample_alert: SplunkAlert,
    ) -> None:
        pipeline = SentinelFlowPipeline(settings, audit_logger)

        with patch.object(
            pipeline._crowdstrike,
            "get_host_by_ip",
            new_callable=AsyncMock,
            return_value=CrowdStrikeHost(
                device_id="dev-1", hostname="HOST-1", platform_name="Windows"
            ),
        ):
            enriched = await pipeline._enrich_single(sample_alert)
            assert isinstance(enriched, EnrichedAlert)
            assert enriched.host_context is not None
            assert enriched.host_context.hostname == "HOST-1"

    @pytest.mark.asyncio
    async def test_enrich_handles_cs_failure(
        self,
        settings: Settings,
        audit_logger: AuditLogger,
        sample_alert: SplunkAlert,
    ) -> None:
        pipeline = SentinelFlowPipeline(settings, audit_logger)

        with patch.object(
            pipeline._crowdstrike,
            "get_host_by_ip",
            new_callable=AsyncMock,
            side_effect=ConnectionError("API down"),
        ):
            enriched = await pipeline._enrich_single(sample_alert)
            assert enriched.host_context is None
            assert len(enriched.enrichment_errors) > 0

    def test_classify_batch(
        self,
        settings: Settings,
        audit_logger: AuditLogger,
        sample_alert: SplunkAlert,
    ) -> None:
        pipeline = SentinelFlowPipeline(settings, audit_logger)
        enriched = [EnrichedAlert(alert=sample_alert)]
        pipeline._classify_batch(enriched)
        assert enriched[0].classification is not None
        assert enriched[0].classification.assigned_severity in Severity

    def test_get_reports(
        self,
        settings: Settings,
        audit_logger: AuditLogger,
        sample_enriched: EnrichedAlert,
    ) -> None:
        pipeline = SentinelFlowPipeline(settings, audit_logger)
        reports = pipeline.get_reports([sample_enriched])
        assert len(reports) == 1
        assert reports[0]["severity"] == "P2"
        assert "incident_id" in reports[0]

    def test_severity_distribution(
        self,
        settings: Settings,
        audit_logger: AuditLogger,
        sample_enriched: EnrichedAlert,
    ) -> None:
        pipeline = SentinelFlowPipeline(settings, audit_logger)
        dist = pipeline._severity_distribution([sample_enriched, sample_enriched])
        assert dist == {"P2": 2}
