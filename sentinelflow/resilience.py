"""Resilience patterns: exponential backoff retries and circuit breaker."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from enum import Enum
from typing import Any, TypeVar

from tenacity import (
    RetryError,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from sentinelflow.config import ResilienceConfig

logger = logging.getLogger("sentinelflow.resilience")

T = TypeVar("T")


# ---------------------------------------------------------------------------
# Circuit breaker
# ---------------------------------------------------------------------------


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerOpenError(Exception):
    """Raised when the circuit breaker is open and requests are rejected."""


class CircuitBreaker:
    """Async-safe circuit breaker preventing cascading failures."""

    def __init__(self, config: ResilienceConfig) -> None:
        self._failure_threshold = config.circuit_breaker_threshold
        self._timeout = config.circuit_breaker_timeout_seconds
        self._failure_count = 0
        self._last_failure_time: float = 0.0
        self._state = CircuitState.CLOSED
        self._lock = asyncio.Lock()

    @property
    def state(self) -> CircuitState:
        return self._state

    async def call(
        self,
        func: Callable[..., Awaitable[T]],
        *args: Any,
        **kwargs: Any,
    ) -> T:
        async with self._lock:
            if self._state == CircuitState.OPEN:
                elapsed = time.monotonic() - self._last_failure_time
                if elapsed >= self._timeout:
                    logger.info("Circuit breaker transitioning to HALF_OPEN")
                    self._state = CircuitState.HALF_OPEN
                else:
                    raise CircuitBreakerOpenError(
                        f"Circuit open; retry after {self._timeout - elapsed:.1f}s"
                    )

        try:
            result = await func(*args, **kwargs)
        except Exception:
            await self._record_failure()
            raise
        else:
            await self._record_success()
            return result

    async def _record_failure(self) -> None:
        async with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.monotonic()
            if self._failure_count >= self._failure_threshold:
                logger.warning(
                    "Circuit breaker OPEN after %d failures",
                    self._failure_count,
                )
                self._state = CircuitState.OPEN

    async def _record_success(self) -> None:
        async with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                logger.info("Circuit breaker recovered → CLOSED")
            self._failure_count = 0
            self._state = CircuitState.CLOSED


# ---------------------------------------------------------------------------
# Retry decorator factory
# ---------------------------------------------------------------------------


def create_retry_decorator(config: ResilienceConfig) -> Any:  # noqa: ANN401
    """Build a tenacity retry decorator from the resilience config."""
    return retry(
        stop=stop_after_attempt(config.max_retries),
        wait=wait_exponential(
            multiplier=config.base_delay_seconds,
            max=config.max_delay_seconds,
        ),
        retry=retry_if_exception_type((ConnectionError, TimeoutError, OSError)),
        reraise=True,
    )


async def retry_async(
    func: Callable[..., Awaitable[T]],
    config: ResilienceConfig,
    *args: Any,
    **kwargs: Any,
) -> T:
    """Execute *func* with exponential-backoff retries."""
    last_exc: Exception | None = None
    delay = config.base_delay_seconds
    for attempt in range(1, config.max_retries + 1):
        try:
            return await func(*args, **kwargs)
        except (ConnectionError, TimeoutError, OSError) as exc:
            last_exc = exc
            logger.warning(
                "Attempt %d/%d failed: %s – retrying in %.1fs",
                attempt,
                config.max_retries,
                exc,
                delay,
            )
            await asyncio.sleep(delay)
            delay = min(delay * 2, config.max_delay_seconds)
    raise RetryError(last_exc)  # type: ignore[arg-type]
