"""Domain models used across the SentinelFlow pipeline."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Severity(Enum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"
    P5 = "P5"


SEVERITY_LABELS: dict[str, str] = {
    "P1": "Critical",
    "P2": "High",
    "P3": "Medium",
    "P4": "Low",
    "P5": "Informational",
}


class SplunkAlert(BaseModel):
    """Raw alert ingested from Splunk notable events."""

    event_id: str
    src_ip: str = ""
    dest_ip: str = ""
    signature: str = ""
    severity: str = ""
    timestamp: datetime
    description: str = ""
    raw_event: dict[str, Any] = Field(default_factory=dict)


class CrowdStrikeHost(BaseModel):
    """Host context retrieved from CrowdStrike Falcon."""

    device_id: str
    hostname: str = ""
    os_version: str = ""
    machine_domain: str = ""
    platform_name: str = ""
    last_seen: str = ""
    status: str = ""
    tags: list[str] = Field(default_factory=list)


class MitreTechnique(BaseModel):
    """A MITRE ATT&CK technique reference."""

    technique_id: str
    name: str
    tactic: str = ""
    description: str = ""
    url: str = ""


class ClassificationResult(BaseModel):
    """Output of the ML classification engine."""

    assigned_severity: Severity
    confidence: float
    model_version: str = "1.0.0"
    feature_importances: dict[str, float] = Field(default_factory=dict)


class EnrichedAlert(BaseModel):
    """Fully enriched and classified alert ready for incident creation."""

    alert: SplunkAlert
    host_context: CrowdStrikeHost | None = None
    mitre_techniques: list[MitreTechnique] = Field(default_factory=list)
    classification: ClassificationResult | None = None
    enrichment_errors: list[str] = Field(default_factory=list)


class IncidentReport(BaseModel):
    """Structured incident report for ServiceNow integration."""

    incident_id: str
    title: str
    description: str
    severity: str
    priority: str
    source_alerts: list[str] = Field(default_factory=list)
    src_ips: list[str] = Field(default_factory=list)
    dest_ips: list[str] = Field(default_factory=list)
    mitre_ttps: list[str] = Field(default_factory=list)
    host_context: dict[str, Any] = Field(default_factory=dict)
    classification_confidence: float = 0.0
    recommended_actions: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now())
    analyst_notes: str = ""
