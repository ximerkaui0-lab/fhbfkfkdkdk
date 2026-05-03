"""Tests for the CrowdStrike Falcon API client with mocked HTTP responses."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from sentinelflow.config import CrowdStrikeConfig, ResilienceConfig
from sentinelflow.crowdstrike_client import CrowdStrikeClient


def _mock_response(payload: dict, status: int = 200) -> AsyncMock:
    """Create a mock aiohttp response as an async context manager."""
    resp = AsyncMock()
    resp.status = status
    resp.raise_for_status = MagicMock()
    resp.json = AsyncMock(return_value=payload)
    cm = AsyncMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


class TestCrowdStrikeClient:
    @pytest.mark.asyncio
    async def test_get_host_by_ip(
        self,
        crowdstrike_config: CrowdStrikeConfig,
        resilience_config: ResilienceConfig,
    ) -> None:
        mock_session = AsyncMock()
        mock_session.closed = False

        # Responses cycle: 1) OAuth token, 2) device query, 3) device details
        responses = [
            _mock_response({"access_token": "test-token"}),
            _mock_response({"resources": ["dev-abc123"]}),
            _mock_response(
                {
                    "resources": [
                        {
                            "device_id": "dev-abc123",
                            "hostname": "WS-FINANCE-042",
                            "os_version": "Windows 10",
                            "platform_name": "Windows",
                            "status": "normal",
                            "tags": ["pci-scope"],
                        }
                    ]
                }
            ),
        ]
        call_idx = 0

        def _route_call(*args: object, **kwargs: object) -> AsyncMock:
            nonlocal call_idx
            resp = responses[call_idx]
            call_idx += 1
            return resp

        mock_session.post = MagicMock(side_effect=_route_call)
        mock_session.get = MagicMock(side_effect=_route_call)

        client = CrowdStrikeClient(crowdstrike_config, resilience_config, session=mock_session)
        host = await client.get_host_by_ip("10.0.1.50")
        assert host is not None
        assert host.hostname == "WS-FINANCE-042"
        assert host.device_id == "dev-abc123"

    @pytest.mark.asyncio
    async def test_no_device_found(
        self,
        crowdstrike_config: CrowdStrikeConfig,
        resilience_config: ResilienceConfig,
    ) -> None:
        mock_session = AsyncMock()
        mock_session.closed = False

        responses = [
            _mock_response({"access_token": "test-token"}),
            _mock_response({"resources": []}),
        ]
        call_idx = 0

        def _route_call(*args: object, **kwargs: object) -> AsyncMock:
            nonlocal call_idx
            resp = responses[call_idx]
            call_idx += 1
            return resp

        mock_session.post = MagicMock(side_effect=_route_call)
        mock_session.get = MagicMock(side_effect=_route_call)

        client = CrowdStrikeClient(crowdstrike_config, resilience_config, session=mock_session)
        host = await client.get_host_by_ip("192.168.99.99")
        assert host is None

    @pytest.mark.asyncio
    async def test_get_device_details_empty_list(
        self,
        crowdstrike_config: CrowdStrikeConfig,
        resilience_config: ResilienceConfig,
    ) -> None:
        mock_session = AsyncMock()
        mock_session.closed = False
        client = CrowdStrikeClient(crowdstrike_config, resilience_config, session=mock_session)
        hosts = await client.get_device_details([])
        assert hosts == []
