"""ServiceNow Security Operations incident report generator."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

import aiohttp

from sentinelflow.config import ServiceNowConfig
from sentinelflow.models import EnrichedAlert, IncidentReport, Severity
from sentinelflow.resilience import CircuitBreaker, ResilienceConfig, retry_async

logger = logging.getLogger("sentinelflow.servicenow")

_PRIORITY_MAP: dict[Severity, str] = {
    Severity.P1: "1",
    Severity.P2: "2",
    Severity.P3: "3",
    Severity.P4: "4",
    Severity.P5: "5",
}


class ServiceNowClient:
    """Generate and optionally push incident reports to ServiceNow."""

    def __init__(
        self,
        config: ServiceNowConfig,
        resilience_config: ResilienceConfig,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._cfg = config
        self._resilience = resilience_config
        self._cb = CircuitBreaker(resilience_config)
        self._session = session

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            auth = aiohttp.BasicAuth(self._cfg.username, self._cfg.password)
            timeout = aiohttp.ClientTimeout(total=self._cfg.timeout_seconds)
            self._session = aiohttp.ClientSession(
                auth=auth,
                timeout=timeout,
                headers={"Content-Type": "application/json", "Accept": "application/json"},
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    # ------------------------------------------------------------------
    # Report generation
    # ------------------------------------------------------------------

    def build_report(self, enriched: EnrichedAlert) -> IncidentReport:
        """Build a structured incident report from an enriched alert."""
        severity = (
            enriched.classification.assigned_severity if enriched.classification else Severity.P3
        )
        severity_label = severity.value

        ttps = [t.technique_id for t in enriched.mitre_techniques]
        host_ctx: dict[str, Any] = {}
        if enriched.host_context:
            host_ctx = enriched.host_context.model_dump()

        confidence = enriched.classification.confidence if enriched.classification else 0.0

        return IncidentReport(
            incident_id=f"SF-{uuid.uuid4().hex[:12].upper()}",
            title=f"[{severity_label}] {enriched.alert.signature or 'Security Alert'}",
            description=self._build_description(enriched),
            severity=severity_label,
            priority=_PRIORITY_MAP.get(severity, "3"),
            source_alerts=[enriched.alert.event_id],
            src_ips=[enriched.alert.src_ip] if enriched.alert.src_ip else [],
            dest_ips=[enriched.alert.dest_ip] if enriched.alert.dest_ip else [],
            mitre_ttps=ttps,
            host_context=host_ctx,
            classification_confidence=confidence,
            recommended_actions=self._recommend_actions(severity, ttps),
            created_at=datetime.now(tz=UTC),
        )

    def build_reports(self, enriched_alerts: list[EnrichedAlert]) -> list[IncidentReport]:
        return [self.build_report(a) for a in enriched_alerts]

    # ------------------------------------------------------------------
    # ServiceNow integration
    # ------------------------------------------------------------------

    async def create_incident(self, report: IncidentReport) -> dict[str, Any]:
        """POST an incident to ServiceNow and return the response payload."""
        session = await self._get_session()
        url = f"{self._cfg.base_url}/table/{self._cfg.table}"
        payload = {
            "short_description": report.title,
            "description": report.description,
            "severity": report.priority,
            "priority": report.priority,
            "u_source_alerts": ",".join(report.source_alerts),
            "u_mitre_ttps": ",".join(report.mitre_ttps),
            "u_classification_confidence": str(report.classification_confidence),
        }

        async def _post() -> dict[str, Any]:
            async with session.post(url, json=payload) as resp:
                resp.raise_for_status()
                result: dict[str, Any] = await resp.json()
                return result

        result = await self._cb.call(retry_async, _post, self._resilience)
        logger.info("Created ServiceNow incident: %s", report.incident_id)
        return result

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_description(enriched: EnrichedAlert) -> str:
        lines = [
            f"Alert: {enriched.alert.signature}",
            f"Source IP: {enriched.alert.src_ip}",
            f"Destination IP: {enriched.alert.dest_ip}",
            f"Original Severity: {enriched.alert.severity}",
            f"Timestamp: {enriched.alert.timestamp.isoformat()}",
            "",
            f"Description: {enriched.alert.description}",
        ]
        if enriched.host_context:
            lines.extend(
                [
                    "",
                    "--- Host Context ---",
                    f"Hostname: {enriched.host_context.hostname}",
                    f"Platform: {enriched.host_context.platform_name}",
                    f"OS: {enriched.host_context.os_version}",
                    f"Status: {enriched.host_context.status}",
                ]
            )
        if enriched.mitre_techniques:
            lines.extend(["", "--- MITRE ATT&CK ---"])
            for t in enriched.mitre_techniques:
                lines.append(f"  {t.technique_id}: {t.name} ({t.tactic})")
        if enriched.classification:
            lines.extend(
                [
                    "",
                    "--- Classification ---",
                    f"Assigned Severity: {enriched.classification.assigned_severity.value}",
                    f"Confidence: {enriched.classification.confidence:.2%}",
                    f"Model: {enriched.classification.model_version}",
                ]
            )
        return "\n".join(lines)

    @staticmethod
    def _recommend_actions(severity: Severity, ttps: list[str]) -> list[str]:
        actions: list[str] = []
        if severity == Severity.P1:
            actions.extend(
                [
                    "Immediately escalate to SOC Tier 3 and CISO",
                    "Initiate incident response playbook",
                    "Isolate affected hosts via CrowdStrike containment",
                ]
            )
        elif severity == Severity.P2:
            actions.extend(
                [
                    "Escalate to SOC Tier 2 within 15 minutes",
                    "Investigate related alerts in Splunk",
                    "Validate host integrity via CrowdStrike",
                ]
            )
        elif severity == Severity.P3:
            actions.append("Queue for SOC Tier 1 review within 1 hour")
        else:
            actions.append("Log for trend analysis; no immediate action required")

        if ttps:
            actions.append(f"Review MITRE ATT&CK techniques: {', '.join(ttps)}")
        return actions
