"""Thread-safe in-memory rate limiting for failed login attempts.

The general request limiter lives in ``middleware/security_middleware.py``.
This module adds a much stricter sliding-window limiter around credentials:

* 5 failed attempts per client IP + account identifier (default)
* 25 failed attempts per client IP across all accounts (default)

Successful logins clear the account-specific bucket, while the IP bucket is
allowed to age out naturally so an attacker cannot reset it by logging into a
different account they control. The data is process-local, which matches the
current single-process SQLite deployment. A multi-worker deployment should use
a shared store (for example Redis).
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Deque, Dict

from app.core.config import settings


class SlidingWindowLimiter:
    """Count events in a rolling time window and report when a key is blocked."""

    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max(1, max_attempts)
        self.window_seconds = max(1, window_seconds)
        self._hits: Dict[str, Deque[float]] = {}
        self._lock = threading.Lock()

    def _prune_locked(self, key: str, now: float) -> Deque[float]:
        bucket = self._hits.get(key)
        if bucket is None:
            bucket = deque()
            self._hits[key] = bucket
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket

    def retry_after(self, key: str) -> int:
        """Return seconds until the key is allowed again (0 means allowed)."""
        now = time.monotonic()
        with self._lock:
            bucket = self._prune_locked(key, now)
            if len(bucket) < self.max_attempts:
                return 0
            return max(1, math.ceil(bucket[0] + self.window_seconds - now))

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            bucket = self._prune_locked(key, now)
            bucket.append(now)
            # Avoid unbounded memory growth if many unique probe identifiers
            # are used against a long-running process. Prune expired hits, then
            # drop any now-empty buckets.
            if len(self._hits) > 10_000:
                cutoff = now - self.window_seconds
                for stale_key in list(self._hits):
                    stale_bucket = self._hits[stale_key]
                    while stale_bucket and stale_bucket[0] <= cutoff:
                        stale_bucket.popleft()
                    if not stale_bucket:
                        self._hits.pop(stale_key, None)

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


_attempt_limiter = SlidingWindowLimiter(
    settings.LOGIN_MAX_FAILED_ATTEMPTS,
    settings.LOGIN_FAILURE_WINDOW_SECONDS,
)
_ip_limiter = SlidingWindowLimiter(
    settings.LOGIN_IP_MAX_FAILED_ATTEMPTS,
    settings.LOGIN_FAILURE_WINDOW_SECONDS,
)


def _attempt_key(ip_address: str, identifier: str) -> str:
    return f"{ip_address}|{identifier.lower()}"


def login_retry_after(ip_address: str, identifier: str) -> int:
    """Return the longest active cooldown for this login attempt, or 0."""
    return max(
        _attempt_limiter.retry_after(_attempt_key(ip_address, identifier)),
        _ip_limiter.retry_after(f"ip:{ip_address}"),
    )


def record_login_failure(ip_address: str, identifier: str) -> None:
    """Count a failed credential check against both the account and IP buckets."""
    _attempt_limiter.record_failure(_attempt_key(ip_address, identifier))
    _ip_limiter.record_failure(f"ip:{ip_address}")


def clear_login_failures(ip_address: str, identifier: str) -> None:
    """Clear the account bucket after a successful login."""
    _attempt_limiter.reset(_attempt_key(ip_address, identifier))
