"""Async CrowdStrike Falcon Connect API client."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

from sentinelflow.config import CrowdStrikeConfig
from sentinelflow.models import CrowdStrikeHost
from sentinelflow.resilience import CircuitBreaker, ResilienceConfig, retry_async

logger = logging.getLogger("sentinelflow.crowdstrike")


class CrowdStrikeClient:
    """Query CrowdStrike Falcon for host context enrichment."""

    def __init__(
        self,
        config: CrowdStrikeConfig,
        resilience_config: ResilienceConfig,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        self._cfg = config
        self._resilience = resilience_config
        self._cb = CircuitBreaker(resilience_config)
        self._token: str | None = None
        self._session = session

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            connector = aiohttp.TCPConnector(ssl=self._cfg.verify_ssl)
            timeout = aiohttp.ClientTimeout(total=self._cfg.timeout_seconds)
            self._session = aiohttp.ClientSession(connector=connector, timeout=timeout)
        return self._session

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    # ------------------------------------------------------------------
    # OAuth2 client-credentials flow
    # ------------------------------------------------------------------

    async def _authenticate(self) -> str:
        session = await self._get_session()
        url = f"{self._cfg.base_url}/oauth2/token"

        async def _do_auth() -> str:
            async with session.post(
                url,
                data={
                    "client_id": self._cfg.client_id,
                    "client_secret": self._cfg.client_secret,
                },
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                return str(data["access_token"])

        token = await self._cb.call(retry_async, _do_auth, self._resilience)
        self._token = token
        logger.info("CrowdStrike OAuth2 token acquired")
        return token

    async def _ensure_token(self) -> str:
        if self._token is None:
            return await self._authenticate()
        return self._token

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}", "Accept": "application/json"}

    # ------------------------------------------------------------------
    # Device queries
    # ------------------------------------------------------------------

    async def find_device_ids(self, ip_address: str) -> list[str]:
        """Find CrowdStrike device IDs by IP address."""
        token = await self._ensure_token()
        session = await self._get_session()
        url = f"{self._cfg.base_url}/devices/queries/devices/v1"

        async def _query() -> list[str]:
            async with session.get(
                url,
                headers=self._auth_headers(token),
                params={"filter": f"local_ip:'{ip_address}'", "limit": 10},
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                resources: list[str] = data.get("resources", [])
                return resources

        return await self._cb.call(retry_async, _query, self._resilience)

    async def get_device_details(self, device_ids: list[str]) -> list[CrowdStrikeHost]:
        """Fetch device details for the given device IDs."""
        if not device_ids:
            return []

        token = await self._ensure_token()
        session = await self._get_session()
        url = f"{self._cfg.base_url}/devices/entities/devices/v2"

        async def _fetch() -> list[dict[str, Any]]:
            async with session.get(
                url,
                headers=self._auth_headers(token),
                params={"ids": device_ids},
            ) as resp:
                resp.raise_for_status()
                data = await resp.json()
                return list(data.get("resources", []))

        raw_devices = await self._cb.call(retry_async, _fetch, self._resilience)

        hosts: list[CrowdStrikeHost] = []
        for dev in raw_devices:
            hosts.append(
                CrowdStrikeHost(
                    device_id=str(dev.get("device_id", "")),
                    hostname=str(dev.get("hostname", "")),
                    os_version=str(dev.get("os_version", "")),
                    machine_domain=str(dev.get("machine_domain", "")),
                    platform_name=str(dev.get("platform_name", "")),
                    last_seen=str(dev.get("last_seen", "")),
                    status=str(dev.get("status", "")),
                    tags=list(dev.get("tags", [])),
                )
            )
        return hosts

    async def get_host_by_ip(self, ip_address: str) -> CrowdStrikeHost | None:
        """Convenience: look up a single host by IP address."""
        device_ids = await self.find_device_ids(ip_address)
        if not device_ids:
            logger.debug("No CrowdStrike host found for IP %s", ip_address)
            return None
        hosts = await self.get_device_details(device_ids[:1])
        return hosts[0] if hosts else None
