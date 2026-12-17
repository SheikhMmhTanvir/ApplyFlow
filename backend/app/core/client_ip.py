"""The caller's IP address for rate limiting, without trusting client-supplied headers."""

from __future__ import annotations

from starlette.requests import Request

from app.core.config import get_settings


def client_ip(request: Request) -> str:
    """Return the client address as seen by the outermost trusted proxy.

    Proxies *append* to X-Forwarded-For, so its first entries can be anything the client sent.
    With N trusted proxies the real address is the N-th entry from the right. (uvicorn's
    ``--forwarded-allow-ips='*'`` takes the first entry instead, which is why this does not
    use ``request.client`` when the header is present.)
    """
    hops = get_settings().TRUSTED_PROXY_HOPS
    forwarded = request.headers.get("x-forwarded-for", "")
    if hops > 0 and forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            return parts[-hops] if len(parts) >= hops else parts[0]
    return request.client.host if request.client else "unknown"
