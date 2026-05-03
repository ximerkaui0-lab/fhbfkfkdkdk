"""Tests for resilience patterns (circuit breaker and retry logic)."""

from __future__ import annotations

import asyncio

import pytest

from sentinelflow.config import ResilienceConfig
from sentinelflow.resilience import CircuitBreaker, CircuitBreakerOpenError, CircuitState


@pytest.fixture()
def fast_resilience() -> ResilienceConfig:
    return ResilienceConfig(
        max_retries=2,
        base_delay_seconds=0.01,
        max_delay_seconds=0.05,
        circuit_breaker_threshold=2,
        circuit_breaker_timeout_seconds=1,
    )


class TestCircuitBreaker:
    @pytest.mark.asyncio
    async def test_starts_closed(self, fast_resilience: ResilienceConfig) -> None:
        cb = CircuitBreaker(fast_resilience)
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_opens_after_threshold(self, fast_resilience: ResilienceConfig) -> None:
        cb = CircuitBreaker(fast_resilience)

        async def _fail() -> None:
            raise ConnectionError("fail")

        for _ in range(fast_resilience.circuit_breaker_threshold):
            with pytest.raises(ConnectionError):
                await cb.call(_fail)

        assert cb.state == CircuitState.OPEN

    @pytest.mark.asyncio
    async def test_rejects_when_open(self, fast_resilience: ResilienceConfig) -> None:
        cb = CircuitBreaker(fast_resilience)

        async def _fail() -> None:
            raise ConnectionError("fail")

        for _ in range(fast_resilience.circuit_breaker_threshold):
            with pytest.raises(ConnectionError):
                await cb.call(_fail)

        with pytest.raises(CircuitBreakerOpenError):
            await cb.call(_fail)

    @pytest.mark.asyncio
    async def test_recovers_after_timeout(self, fast_resilience: ResilienceConfig) -> None:
        fast_resilience.circuit_breaker_timeout_seconds = 1
        cb = CircuitBreaker(fast_resilience)

        async def _fail() -> None:
            raise ConnectionError("fail")

        async def _succeed() -> str:
            return "ok"

        for _ in range(fast_resilience.circuit_breaker_threshold):
            with pytest.raises(ConnectionError):
                await cb.call(_fail)

        assert cb.state == CircuitState.OPEN
        await asyncio.sleep(1.1)

        result = await cb.call(_succeed)
        assert result == "ok"
        assert cb.state == CircuitState.CLOSED

    @pytest.mark.asyncio
    async def test_success_resets_count(self, fast_resilience: ResilienceConfig) -> None:
        cb = CircuitBreaker(fast_resilience)

        async def _succeed() -> str:
            return "ok"

        async def _fail() -> None:
            raise ConnectionError("fail")

        # One failure, then success → should reset
        with pytest.raises(ConnectionError):
            await cb.call(_fail)

        result = await cb.call(_succeed)
        assert result == "ok"
        assert cb.state == CircuitState.CLOSED
