"""Rate limiting, security headers, and response cache policy."""
from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque
from typing import Deque, Optional

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.core.config import settings
from app.core.security import get_client_ip

# Only API calls consume the per-minute request budget. Static uploads and the
# health probe can be requested far more often (a gallery page loads many
# images), and counting them would throttle legitimate browsing.
_RATE_LIMITED_PREFIX = "/api/"
_CACHE_EXEMPT_PREFIXES = ("/api/v1/auth",)


class SecurityHeadersAndRateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app):
        super().__init__(app)
        self._hits: dict[str, Deque[float]] = defaultdict(deque)
        self._last_sweep = time.time()

    def _sweep(self, now: float, window: float) -> None:
        """Drop empty/stale buckets so the dictionary cannot grow forever."""
        for client_ip, bucket in list(self._hits.items()):
            while bucket and now - bucket[0] > window:
                bucket.popleft()
            if not bucket:
                self._hits.pop(client_ip, None)
        self._last_sweep = now

    def _apply_headers(self, response: Response, request: Request) -> None:
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-XSS-Protection"] = "0"
        # API responses are data, not documents. The interactive development
        # docs need their bundled CDN assets and inline initialization script.
        if request.url.path.rstrip("/") == "/api/docs":
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; script-src 'self' https://cdn.jsdelivr.net "
                "'unsafe-inline'; style-src 'self' https://cdn.jsdelivr.net "
                "'unsafe-inline'; img-src 'self' data: https://fastapi.tiangolo.com; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
                "object-src 'none'"
            )
        else:
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
            )
        request_id: Optional[str] = getattr(request.state, "request_id", None)
        if request_id:
            response.headers["X-Request-ID"] = request_id
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=()"
        )
        is_https = request.url.scheme == "https"
        if not is_https and settings.TRUST_PROXY_HEADERS:
            forwarded_proto = request.headers.get("x-forwarded-proto", "")
            is_https = forwarded_proto.rsplit(",", 1)[-1].strip().lower() == "https"
        if settings.ENVIRONMENT == "production" or is_https:
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        if request.url.path.startswith(_RATE_LIMITED_PREFIX) and (
            "authorization" in request.headers
            or request.url.path.startswith(_CACHE_EXEMPT_PREFIXES)
            or "/credentials" in request.url.path
        ):
            response.headers["Cache-Control"] = "no-store, max-age=0"
            response.headers["Pragma"] = "no-cache"

    async def dispatch(self, request: Request, call_next) -> Response:
        request.state.request_id = uuid.uuid4().hex
        if request.method == "OPTIONS" or not request.url.path.startswith(
            _RATE_LIMITED_PREFIX
        ):
            response = await call_next(request)
            self._apply_headers(response, request)
            return response

        client_ip = get_client_ip(request)
        now = time.time()
        window = 60.0
        if now - self._last_sweep > window or len(self._hits) > 10_000:
            self._sweep(now, window)

        bucket = self._hits[client_ip]
        while bucket and now - bucket[0] > window:
            bucket.popleft()
        if (
            settings.RATE_LIMIT_PER_MINUTE > 0
            and len(bucket) >= settings.RATE_LIMIT_PER_MINUTE
            and settings.ENVIRONMENT != "test"
        ):
            response = JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Please try again shortly."},
                headers={"Retry-After": "60"},
            )
            self._apply_headers(response, request)
            return response
        bucket.append(now)

        response = await call_next(request)
        self._apply_headers(response, request)
        return response
