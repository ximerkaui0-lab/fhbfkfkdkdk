"""Async Splunk Enterprise Security REST API client."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import aiohttp

from sentinelflow.config import SplunkConfig
from sentinelflow.models import SplunkAlert
from sentinelflow.resilience import CircuitBreaker, ResilienceConfig, retry_async

logger = logging.getLogger("sentinelflow.splunk")


class SplunkClient:
    """Query Splunk ES notable events via the REST API (OAuth2 bearer)."""

    def __init__(
        self,
        config: SplunkConfig,
        resilience_config: ResilienceConfig,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._cfg = config
        self._resilience = resilience_config
        self._cb = CircuitBreaker(resilience_config)
        self._session = session

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = aiohttp.TCPConnector(ssl=self._cfg.verify_ssl)
            timeout = aiohttp.ClientTimeout(total=self._cfg.timeout_seconds)
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout,
                headers={
                    "Authorization": f"Bearer {self._cfg.token}",
                    "Content-Type": "application/json",
                },
            )
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    # ------------------------------------------------------------------
    # Notable event queries
    # ------------------------------------------------------------------

    def _build_spl(self, lookback_hours: int | None = None) -> str:
        hours = lookback_hours or self._cfg.lookback_hours
        return (
            f'search index="{self._cfg.notable_index}" earliest=-{hours}h latest=now '
            "| fields event_id, src_ip, dest_ip, signature, severity, "
            "_time, description "
            f"| head {self._cfg.max_results}"
        )

    async def _search(self, spl: str) -> list[dict[str, Any]]:
        session = await self._get_session()
        url = f"{self._cfg.base_url}/services/search/jobs"

        async def _create_job() -> str:
            async with session.post(
                url,
                data={"search": spl, "output_mode": "json", "exec_mode": "oneshot"},
            ) as resp:
                resp.raise_for_status()
                payload = await resp.json()
                return str(payload.get("sid", ""))

        sid = await self._cb.call(retry_async, _create_job, self._resilience)

        results_url = f"{self._cfg.base_url}/services/search/jobs/{sid}/results"

        async def _fetch_results() -> list[dict[str, Any]]:
            async with session.get(
                results_url, params={"output_mode": "json", "count": self._cfg.max_results}
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                return list(data.get("results", []))

        return await self._cb.call(retry_async, _fetch_results, self._resilience)

    async def get_notable_events(
        self,
        lookback_hours: int | None = None,
    ) -> list[SplunkAlert]:
        """Retrieve notable events from Splunk and parse into domain models."""
        spl = self._build_spl(lookback_hours)
        logger.info("Running SPL query (lookback=%dh)", lookback_hours or self._cfg.lookback_hours)

        raw_events = await self._search(spl)
        logger.info("Retrieved %d raw notable events", len(raw_events))

        alerts: list[SplunkAlert] = []
        for evt in raw_events:
            try:
                alerts.append(
                    SplunkAlert(
                        event_id=str(evt.get("event_id", "")),
                        src_ip=str(evt.get("src_ip", "")),
                        dest_ip=str(evt.get("dest_ip", "")),
                        signature=str(evt.get("signature", "")),
                        severity=str(evt.get("severity", "")),
                        timestamp=_parse_timestamp(evt.get("_time", "")),
                        description=str(evt.get("description", "")),
                        raw_event=evt,
                    )
                )
            except Exception:
                logger.warning("Skipping malformed event: %s", evt.get("event_id"))
        return alerts


def _parse_timestamp(raw: Any) -> datetime:  # noqa: ANN401
    """Best-effort timestamp parsing from Splunk ``_time`` field."""
    if isinstance(raw, (int, float)):
        return datetime.fromtimestamp(raw, tz=UTC)
    if isinstance(raw, str) and raw:
        for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(raw, fmt).replace(tzinfo=UTC)
            except ValueError:
                continue
    return datetime.now(tz=UTC)
