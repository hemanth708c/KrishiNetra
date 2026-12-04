"""Rate-limiter contract and process-local development implementation.

The in-memory implementation is for single-process local development only. It is
not safe for multi-worker or production deployments; use a shared Redis or
trusted ingress/gateway implementation there.
"""

import hashlib
import hmac
import math
import secrets
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from krishinetra_api.core.config import RateLimitConfigurationError, RuntimeSecuritySettings


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int | None = None


@runtime_checkable
class RateLimiter(Protocol):
    """Interface for a rate limiter backed by local or shared state."""

    def consume(self, key: str, *, limit: int, window_seconds: float) -> RateLimitDecision: ...


class InMemoryRateLimiter:
    """Thread-safe sliding-window limiter intended only for local development."""

    def __init__(
        self,
        *,
        max_keys: int = 10_000,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_keys < 1:
            raise ValueError("max_keys must be positive.")
        self._max_keys = max_keys
        self._clock = clock
        self._key_salt = secrets.token_bytes(32)
        self._events: OrderedDict[bytes, tuple[float, deque[float]]] = OrderedDict()
        self._lock = threading.Lock()

    def consume(self, key: str, *, limit: int, window_seconds: float) -> RateLimitDecision:
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Rate-limit key must not be empty.")
        if limit < 1 or window_seconds <= 0:
            raise ValueError("Rate limit and window must be positive.")

        now = self._clock()
        digest = hmac.new(self._key_salt, key.encode("utf-8"), hashlib.sha256).digest()
        cutoff = now - window_seconds
        with self._lock:
            self._remove_expired(now)
            entry = self._events.get(digest)
            if entry is not None:
                _, timestamps = entry
                while timestamps and timestamps[0] <= cutoff:
                    timestamps.popleft()
                if timestamps:
                    self._events.move_to_end(digest)
                    if len(timestamps) >= limit:
                        retry_after = max(1, math.ceil(timestamps[0] + window_seconds - now))
                        return RateLimitDecision(False, retry_after)
                else:
                    del self._events[digest]

            if digest not in self._events and len(self._events) >= self._max_keys:
                earliest_expiry = min(
                    timestamps[0] + window
                    for window, timestamps in self._events.values()
                    if timestamps
                )
                retry_after = max(1, math.ceil(earliest_expiry - now))
                return RateLimitDecision(False, retry_after)

            if digest not in self._events:
                self._events[digest] = (window_seconds, deque())
            stored_window, timestamps = self._events[digest]
            if stored_window != window_seconds:
                raise ValueError("A rate-limit key must use a consistent window.")
            timestamps.append(now)
            return RateLimitDecision(True)

    def _remove_expired(self, now: float) -> None:
        for digest, (window, timestamps) in list(self._events.items()):
            cutoff = now - window
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if not timestamps:
                del self._events[digest]


class TrustedIngressRateLimiter:
    """Pass-through adapter for deployments enforcing limits at trusted ingress."""

    def consume(self, key: str, *, limit: int, window_seconds: float) -> RateLimitDecision:
        del key, limit, window_seconds
        return RateLimitDecision(True)


def validate_rate_limiter_configuration(
    settings: RuntimeSecuritySettings,
    limiter: RateLimiter | None,
) -> None:
    """Reject local or absent rate limiting in production without explicit protection."""
    if settings.environment != "production":
        return
    if limiter is None and not settings.trusted_ingress_rate_limiting:
        raise RateLimitConfigurationError(
            "Production authentication requires shared rate limiting or trusted ingress protection."
        )
    if isinstance(limiter, InMemoryRateLimiter) and not settings.trusted_ingress_rate_limiting:
        raise RateLimitConfigurationError(
            "Production cannot use the in-memory limiter without trusted ingress protection."
        )
