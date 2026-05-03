"""Tests for domain models."""

from __future__ import annotations

from sentinelflow.models import (
    ClassificationResult,
    CrowdStrikeHost,
    EnrichedAlert,
    IncidentReport,
    MitreTechnique,
    Severity,
    SplunkAlert,
)


class TestSplunkAlert:
    def test_creation(self, sample_alert: SplunkAlert) -> None:
        assert sample_alert.event_id == "EVT-001"
        assert sample_alert.src_ip == "10.0.1.50"

    def test_serialization(self, sample_alert: SplunkAlert) -> None:
        data = sample_alert.model_dump()
        assert "event_id" in data
        restored = SplunkAlert.model_validate(data)
        assert restored.event_id == sample_alert.event_id


class TestCrowdStrikeHost:
    def test_creation(self, sample_host: CrowdStrikeHost) -> None:
        assert sample_host.hostname == "WS-FINANCE-042"
        assert "pci-scope" in sample_host.tags


class TestMitreTechnique:
    def test_creation(self, sample_technique: MitreTechnique) -> None:
        assert sample_technique.technique_id == "T1071"
        assert sample_technique.tactic == "command-and-control"


class TestClassificationResult:
    def test_severity_enum(self) -> None:
        r = ClassificationResult(assigned_severity=Severity.P1, confidence=0.95)
        assert r.assigned_severity == Severity.P1
        assert r.confidence == 0.95


class TestEnrichedAlert:
    def test_full_enrichment(self, sample_enriched: EnrichedAlert) -> None:
        assert sample_enriched.host_context is not None
        assert len(sample_enriched.mitre_techniques) == 1
        assert sample_enriched.classification is not None
        assert sample_enriched.classification.assigned_severity == Severity.P2

    def test_partial_enrichment(self, sample_alert: SplunkAlert) -> None:
        enriched = EnrichedAlert(alert=sample_alert)
        assert enriched.host_context is None
        assert enriched.classification is None
        assert len(enriched.enrichment_errors) == 0


class TestIncidentReport:
    def test_serialization(self) -> None:
        report = IncidentReport(
            incident_id="SF-TEST123",
            title="[P1] Test Incident",
            description="Test",
            severity="P1",
            priority="1",
            source_alerts=["EVT-001"],
            mitre_ttps=["T1071"],
        )
        data = report.model_dump(mode="json")
        assert data["incident_id"] == "SF-TEST123"
        assert "T1071" in data["mitre_ttps"]
