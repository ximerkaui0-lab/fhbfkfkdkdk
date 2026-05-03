"""Alert correlation, enrichment, and triage pipeline."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

from sentinelflow.classifier import AlertClassifier
from sentinelflow.config import Settings
from sentinelflow.crowdstrike_client import CrowdStrikeClient
from sentinelflow.logging_config import AuditLogger
from sentinelflow.mitre_attack import MitreAttackLookup
from sentinelflow.models import EnrichedAlert, SplunkAlert
from sentinelflow.servicenow import ServiceNowClient
from sentinelflow.splunk_client import SplunkClient

logger = logging.getLogger("sentinelflow.pipeline")


class SentinelFlowPipeline:
    """Orchestrates the full alert triage workflow.

    1. Ingest notable events from Splunk ES
    2. Enrich with CrowdStrike host context
    3. Cross-reference MITRE ATT&CK TTPs
    4. Classify severity via ML model
    5. Generate ServiceNow incident reports
    """

    def __init__(
        self,
        settings: Settings,
        audit_logger: AuditLogger,
        *,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._settings = settings
        self._audit = audit_logger
        self._session = session

        self._splunk = SplunkClient(settings.splunk, settings.resilience, session=session)
        self._crowdstrike = CrowdStrikeClient(
            settings.crowdstrike, settings.resilience, session=session
        )
        self._mitre = MitreAttackLookup(settings.mitre)
        self._classifier = AlertClassifier(settings.classification)
        self._servicenow = ServiceNowClient(
            settings.servicenow, settings.resilience, session=session
        )
        self._semaphore = asyncio.Semaphore(settings.pipeline.concurrency)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def initialize(self) -> None:
        """Load ML model and MITRE ATT&CK data."""
        self._classifier.load()
        await self._mitre.load(self._session)
        logger.info("Pipeline initialized")

    async def close(self) -> None:
        await self._splunk.close()
        await self._crowdstrike.close()
        await self._servicenow.close()

    # ------------------------------------------------------------------
    # Main pipeline
    # ------------------------------------------------------------------

    async def run(self, lookback_hours: int | None = None) -> list[EnrichedAlert]:
        """Execute the full triage pipeline and return enriched alerts."""
        logger.info("Starting SentinelFlow pipeline run")
        self._audit.log_pipeline_event("pipeline_start", {"lookback_hours": lookback_hours})

        alerts = await self._splunk.get_notable_events(lookback_hours)
        logger.info("Ingested %d alerts from Splunk", len(alerts))

        enriched = await self._enrich_batch(alerts)
        logger.info("Enriched %d alerts", len(enriched))

        self._classify_batch(enriched)
        logger.info("Classified %d alerts", len(enriched))

        self._audit.log_pipeline_event(
            "pipeline_complete",
            {
                "total_alerts": len(enriched),
                "severity_distribution": self._severity_distribution(enriched),
            },
        )
        return enriched

    # ------------------------------------------------------------------
    # Enrichment
    # ------------------------------------------------------------------

    async def _enrich_batch(self, alerts: list[SplunkAlert]) -> list[EnrichedAlert]:
        """Enrich alerts concurrently, respecting the concurrency limit."""
        tasks = [self._enrich_single(alert) for alert in alerts]
        return await asyncio.gather(*tasks)

    async def _enrich_single(self, alert: SplunkAlert) -> EnrichedAlert:
        async with self._semaphore:
            enriched = EnrichedAlert(alert=alert)

            # CrowdStrike host context
            if alert.src_ip:
                try:
                    host = await self._crowdstrike.get_host_by_ip(alert.src_ip)
                    enriched.host_context = host
                except Exception as exc:
                    enriched.enrichment_errors.append(f"CrowdStrike lookup failed: {exc}")
                    logger.warning("CrowdStrike enrichment failed for %s: %s", alert.event_id, exc)

            # MITRE ATT&CK cross-reference
            try:
                text = f"{alert.signature} {alert.description}"
                techniques = self._mitre.extract_ttps_from_text(text)
                if not techniques:
                    techniques = self._mitre.match_by_keywords(text, max_results=3)
                enriched.mitre_techniques = techniques
            except Exception as exc:
                enriched.enrichment_errors.append(f"MITRE lookup failed: {exc}")
                logger.warning("MITRE enrichment failed for %s: %s", alert.event_id, exc)

            return enriched

    # ------------------------------------------------------------------
    # Classification
    # ------------------------------------------------------------------

    def _classify_batch(self, enriched: list[EnrichedAlert]) -> None:
        results = self._classifier.classify_batch(enriched)
        for alert, result in zip(enriched, results, strict=True):
            alert.classification = result
            self._audit.log_classification(
                alert_id=alert.alert.event_id,
                original_severity=alert.alert.severity,
                assigned_severity=result.assigned_severity.value,
                confidence=result.confidence,
                model_version=result.model_version,
                ttps=[t.technique_id for t in alert.mitre_techniques],
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _severity_distribution(enriched: list[EnrichedAlert]) -> dict[str, int]:
        dist: dict[str, int] = {}
        for a in enriched:
            key = a.classification.assigned_severity.value if a.classification else "unclassified"
            dist[key] = dist.get(key, 0) + 1
        return dist

    def get_reports(self, enriched: list[EnrichedAlert]) -> list[dict[str, Any]]:
        """Generate JSON-serialisable incident reports for ServiceNow."""
        reports = self._servicenow.build_reports(enriched)
        return [r.model_dump(mode="json") for r in reports]
