"""
NutriScan FastAPI Security Controls:
- Sliding-window per-IP API rate limiting (stdlib threading + deque)
- Per-account brute-force login cooldown (consecutive failed password tracking)
- Configurable CORS origins & optional production HTTPS enforcement + security headers
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import defaultdict, deque


def _env_int(name: str, default: int) -> int:
    try:
        v = int(os.getenv(name, str(default)))
        return v if v > 0 else default
    except ValueError:
        return default


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._buckets[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= max_requests:
                retry_after = max(1, int(window_seconds - (now - dq[0])))
                return False, retry_after
            dq.append(now)
            return True, 0

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


class LoginAttemptGuard:
    """Locks out an account identifier temporarily after consecutive bad password failures."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 300) -> None:
        self.max_failures = max_failures
        self.window_seconds = window_seconds
        self._lock = threading.Lock()
        self._failures: dict[str, deque[float]] = defaultdict(deque)

    def _hash_key(self, normalized_email: str) -> str:
        # Hash email in memory keys so even debug dumps never reveal user emails
        return hashlib.sha256(normalized_email.strip().lower().encode("utf-8")).hexdigest()[:24]

    def is_locked(self, normalized_email: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        k = self._hash_key(normalized_email)
        with self._lock:
            dq = self._failures[k]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= self.max_failures:
                retry_after = max(1, int(self.window_seconds - (now - dq[0])))
                return True, retry_after
            return False, 0

    def record_failure(self, normalized_email: str) -> tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        k = self._hash_key(normalized_email)
        with self._lock:
            dq = self._failures[k]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            dq.append(now)
            if len(dq) >= self.max_failures:
                retry_after = max(1, int(self.window_seconds - (now - dq[0])))
                return True, retry_after
            return False, 0

    def clear_account(self, normalized_email: str) -> None:
        k = self._hash_key(normalized_email)
        with self._lock:
            self._failures.pop(k, None)

    def clear_all(self) -> None:
        with self._lock:
            self._failures.clear()


API_RATE_LIMITER = SlidingWindowRateLimiter()
LOGIN_ATTEMPT_GUARD = LoginAttemptGuard(
    max_failures=_env_int("NUTRISCAN_LOGIN_MAX_FAILS", 5),
    window_seconds=_env_int("NUTRISCAN_LOGIN_WINDOW_SEC", 300),
)


def reset_rate_limiters() -> None:
    API_RATE_LIMITER.clear()
    LOGIN_ATTEMPT_GUARD.clear_all()


def get_allowed_cors_origins() -> list[str]:
    raw = os.getenv("NUTRISCAN_CORS_ORIGINS", "").strip()
    if raw:
        return [o.strip() for o in raw.split(",") if o.strip()]
    if os.getenv("NUTRISCAN_ENV", "development").lower() == "production":
        return []
    return ["*"]


def get_rate_limit_rule(path: str) -> tuple[str, int, int]:
    if path.startswith("/auth/"):
        return ("auth", _env_int("NUTRISCAN_RATE_LIMIT_AUTH_RPM", 45), 60)
    return ("api", _env_int("NUTRISCAN_RATE_LIMIT_API_RPM", 240), 60)


def is_https_enforced() -> bool:
    return os.getenv("NUTRISCAN_ENFORCE_HTTPS", "0").strip() in ("1", "true", "TRUE", "yes")


def extract_client_ip(headers: Any, fallback_host: str | None) -> str:
    """
    Resolves client IP safely behind managed cloud reverse proxies (Render, Railway, Fly.io).
    Prefers trusted single-hop headers when present; falls back cleanly to socket host.
    """
    if os.getenv("NUTRISCAN_TRUST_PROXY", "1").strip() not in ("0", "false", "FALSE", "no"):
        for h in ("fly-client-ip", "cf-connecting-ip", "x-real-ip"):
            val = (headers.get(h) or "").strip()
            if val:
                return val
        xff = (headers.get("x-forwarded-for") or "").strip()
        if xff:
            first = xff.split(",")[0].strip()
            if first:
                return first
    return fallback_host or "unknown"
