"""Shared pytest fixtures for SentinelFlow tests."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from sentinelflow.config import (
    ClassificationConfig,
    CrowdStrikeConfig,
    LoggingConfig,
    MitreConfig,
    PipelineConfig,
    ResilienceConfig,
    ServiceNowConfig,
    Settings,
    SplunkConfig,
)
from sentinelflow.models import (
    ClassificationResult,
    CrowdStrikeHost,
    EnrichedAlert,
    MitreTechnique,
    Severity,
    SplunkAlert,
)


@pytest.fixture()
def splunk_config() -> SplunkConfig:
    return SplunkConfig(
        base_url="https://splunk.test:8089",
        token="test-token",
        verify_ssl=False,
        timeout_seconds=5,
    )


@pytest.fixture()
def crowdstrike_config() -> CrowdStrikeConfig:
    return CrowdStrikeConfig(
        base_url="https://api.cs.test",
        client_id="test-id",
        client_secret="test-secret",
        verify_ssl=False,
        timeout_seconds=5,
    )


@pytest.fixture()
def servicenow_config() -> ServiceNowConfig:
    return ServiceNowConfig(
        base_url="https://sn.test/api/now",
        username="admin",
        password="password",
        timeout_seconds=5,
    )


@pytest.fixture()
def resilience_config() -> ResilienceConfig:
    return ResilienceConfig(
        max_retries=2,
        base_delay_seconds=0.01,
        max_delay_seconds=0.1,
        circuit_breaker_threshold=3,
        circuit_breaker_timeout_seconds=1,
    )


@pytest.fixture()
def classification_config(tmp_path: object) -> ClassificationConfig:
    return ClassificationConfig(
        model_path=f"{tmp_path}/model.joblib",
        vectorizer_path=f"{tmp_path}/vec.joblib",
    )


@pytest.fixture()
def settings(
    splunk_config: SplunkConfig,
    crowdstrike_config: CrowdStrikeConfig,
    servicenow_config: ServiceNowConfig,
    resilience_config: ResilienceConfig,
    classification_config: ClassificationConfig,
) -> Settings:
    return Settings(
        splunk=splunk_config,
        crowdstrike=crowdstrike_config,
        servicenow=servicenow_config,
        resilience=resilience_config,
        classification=classification_config,
        mitre=MitreConfig(),
        logging=LoggingConfig(),
        pipeline=PipelineConfig(concurrency=5),
    )


@pytest.fixture()
def sample_alert() -> SplunkAlert:
    return SplunkAlert(
        event_id="EVT-001",
        src_ip="10.0.1.50",
        dest_ip="203.0.113.10",
        signature="Malware Callback - CnC Beacon",
        severity="high",
        timestamp=datetime(2024, 6, 15, 10, 30, 0, tzinfo=UTC),
        description="Suspicious outbound beacon detected to known C2 server T1071",
    )


@pytest.fixture()
def sample_host() -> CrowdStrikeHost:
    return CrowdStrikeHost(
        device_id="dev-abc123",
        hostname="WS-FINANCE-042",
        os_version="Windows 10 Enterprise 22H2",
        machine_domain="TECHCORP",
        platform_name="Windows",
        last_seen="2024-06-15T10:28:00Z",
        status="normal",
        tags=["finance", "pci-scope"],
    )


@pytest.fixture()
def sample_technique() -> MitreTechnique:
    return MitreTechnique(
        technique_id="T1071",
        name="Application Layer Protocol",
        tactic="command-and-control",
        description="Adversaries may communicate using application layer protocols.",
        url="https://attack.mitre.org/techniques/T1071",
    )


@pytest.fixture()
def sample_enriched(
    sample_alert: SplunkAlert,
    sample_host: CrowdStrikeHost,
    sample_technique: MitreTechnique,
) -> EnrichedAlert:
    return EnrichedAlert(
        alert=sample_alert,
        host_context=sample_host,
        mitre_techniques=[sample_technique],
        classification=ClassificationResult(
            assigned_severity=Severity.P2,
            confidence=0.92,
            model_version="1.0.0",
        ),
    )
