"""Tests for ServiceNow incident report generation."""

from __future__ import annotations

from sentinelflow.config import ResilienceConfig, ServiceNowConfig
from sentinelflow.models import EnrichedAlert, Severity
from sentinelflow.servicenow import ServiceNowClient


class TestServiceNowReportGeneration:
    def test_build_report(
        self,
        sample_enriched: EnrichedAlert,
        servicenow_config: ServiceNowConfig,
        resilience_config: ResilienceConfig,
    ) -> None:
        client = ServiceNowClient(servicenow_config, resilience_config)
        report = client.build_report(sample_enriched)
        assert report.incident_id.startswith("SF-")
        assert "[P2]" in report.title
        assert report.severity == "P2"
        assert report.priority == "2"
        assert "EVT-001" in report.source_alerts
        assert "T1071" in report.mitre_ttps

    def test_build_report_serialization(
        self,
        sample_enriched: EnrichedAlert,
        servicenow_config: ServiceNowConfig,
        resilience_config: ResilienceConfig,
    ) -> None:
        client = ServiceNowClient(servicenow_config, resilience_config)
        report = client.build_report(sample_enriched)
        data = report.model_dump(mode="json")
        assert isinstance(data, dict)
        assert "incident_id" in data
        assert "recommended_actions" in data

    def test_p1_report_has_escalation_actions(
        self,
        sample_enriched: EnrichedAlert,
        servicenow_config: ServiceNowConfig,
        resilience_config: ResilienceConfig,
    ) -> None:
        sample_enriched.classification.assigned_severity = Severity.P1  # type: ignore[union-attr]
        client = ServiceNowClient(servicenow_config, resilience_config)
        report = client.build_report(sample_enriched)
        assert any("CISO" in a for a in report.recommended_actions)
        assert any("isolate" in a.lower() for a in report.recommended_actions)

    def test_description_contains_host_context(
        self,
        sample_enriched: EnrichedAlert,
        servicenow_config: ServiceNowConfig,
        resilience_config: ResilienceConfig,
    ) -> None:
        client = ServiceNowClient(servicenow_config, resilience_config)
        report = client.build_report(sample_enriched)
        assert "WS-FINANCE-042" in report.description
        assert "Windows" in report.description

    def test_batch_reports(
        self,
        sample_enriched: EnrichedAlert,
        servicenow_config: ServiceNowConfig,
        resilience_config: ResilienceConfig,
    ) -> None:
        client = ServiceNowClient(servicenow_config, resilience_config)
        reports = client.build_reports([sample_enriched, sample_enriched])
        assert len(reports) == 2
        assert reports[0].incident_id != reports[1].incident_id
