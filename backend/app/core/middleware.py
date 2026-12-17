"""Security-oriented middleware: request size limit, rate limiting, security headers, access log."""

from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp

from app.core.client_ip import client_ip
from app.core.logging import get_logger

logger = get_logger("applyflow.access")


def _error(status: int, code: str, message: str, headers: dict[str, str] | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "details": None}}, headers=headers)


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, max_bytes: int):
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        length = request.headers.get("content-length")
        if length is not None:
            try:
                if int(length) > self.max_bytes:
                    return _error(413, "payload_too_large", "Request body is too large")
            except ValueError:
                return _error(400, "bad_request", "Invalid Content-Length header")
        return await call_next(request)


class CSRFMiddleware(BaseHTTPMiddleware):
    """Reject state-changing API calls that lack the ``X-Requested-With`` header.

    Browsers only let a page add a custom header to a cross-site request after a CORS
    preflight that our CORS policy approves, so a malicious site cannot forge requests that
    ride on the session cookie. The cron endpoints authenticate with their own secret.
    """

    UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        if request.method in self.UNSAFE and path.startswith("/api/") and not path.startswith("/api/v1/cron/"):
            if not request.headers.get("x-requested-with"):
                return _error(403, "csrf_failed", "Missing X-Requested-With header")
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Simple in-memory sliding-window limiter per client IP (sufficient for a single-user instance)."""

    def __init__(self, app: ASGIApp, per_minute: int):
        super().__init__(app)
        self.per_minute = per_minute
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if self.per_minute <= 0 or request.url.path in ("/health", "/ready"):
            return await call_next(request)
        key = client_ip(request)
        now = time.monotonic()
        window = self.hits[key]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self.per_minute:
            retry = max(1, int(60 - (now - window[0])))
            return _error(429, "rate_limited", "Too many requests", {"Retry-After": str(retry)})
        window.append(now)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id[:64]
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.url.path.startswith(("/docs", "/redoc")):
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        logger.info(
            "request",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "ms": round((time.perf_counter() - start) * 1000, 1),
                "request_id": request_id[:64],
            },
        )
        return response
