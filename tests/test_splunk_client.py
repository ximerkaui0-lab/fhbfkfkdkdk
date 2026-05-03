"""Tests for the Splunk ES API client with mocked HTTP responses."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from sentinelflow.config import ResilienceConfig, SplunkConfig
from sentinelflow.splunk_client import SplunkClient, _parse_timestamp


@pytest.fixture()
def splunk_client(
    splunk_config: SplunkConfig, resilience_config: ResilienceConfig
) -> SplunkClient:
    return SplunkClient(splunk_config, resilience_config)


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


class TestSplunkClient:
    def test_build_spl(self, splunk_client: SplunkClient) -> None:
        spl = splunk_client._build_spl()
        assert 'index="notable"' in spl
        assert "earliest=-24h" in spl

    def test_build_spl_custom_lookback(self, splunk_client: SplunkClient) -> None:
        spl = splunk_client._build_spl(lookback_hours=6)
        assert "earliest=-6h" in spl

    @pytest.mark.asyncio
    async def test_get_notable_events(
        self, splunk_config: SplunkConfig, resilience_config: ResilienceConfig
    ) -> None:
        mock_session = AsyncMock()
        mock_session.closed = False

        mock_session.post = MagicMock(return_value=_mock_response({"sid": "test-sid-123"}))
        mock_session.get = MagicMock(
            return_value=_mock_response(
                {
                    "results": [
                        {
                            "event_id": "EVT-001",
                            "src_ip": "10.0.1.50",
                            "dest_ip": "203.0.113.10",
                            "signature": "Malware Callback",
                            "severity": "high",
                            "_time": "2024-06-15T10:30:00+00:00",
                            "description": "C2 beacon detected",
                        },
                        {
                            "event_id": "EVT-002",
                            "src_ip": "10.0.2.100",
                            "dest_ip": "198.51.100.5",
                            "signature": "Brute Force",
                            "severity": "medium",
                            "_time": "2024-06-15T10:31:00+00:00",
                            "description": "Multiple failed logins",
                        },
                    ]
                }
            )
        )

        client = SplunkClient(splunk_config, resilience_config, session=mock_session)
        alerts = await client.get_notable_events()
        assert len(alerts) == 2
        assert alerts[0].event_id == "EVT-001"
        assert alerts[0].src_ip == "10.0.1.50"
        assert alerts[1].signature == "Brute Force"


class TestParseTimestamp:
    def test_iso_format(self) -> None:
        ts = _parse_timestamp("2024-06-15T10:30:00+00:00")
        assert ts.year == 2024
        assert ts.month == 6

    def test_epoch(self) -> None:
        ts = _parse_timestamp(1718444400.0)
        assert ts.year == 2024

    def test_empty_string(self) -> None:
        ts = _parse_timestamp("")
        assert ts is not None

    def test_none(self) -> None:
        ts = _parse_timestamp(None)
        assert ts is not None
