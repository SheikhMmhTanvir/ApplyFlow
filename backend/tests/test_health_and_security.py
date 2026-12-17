from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.config import get_settings


def test_startup_health_and_ready(client: TestClient) -> None:
    assert client.get("/health").json()["status"] == "ok"
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["database"] == "ok"


def test_demo_source_seeded_on_startup(client: TestClient) -> None:
    sources = client.get("/api/v1/jobs/sources").json()
    assert [s["source_type"] for s in sources] == ["demo"]


def test_security_headers(client: TestClient) -> None:
    r = client.get("/api/v1/profile")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert r.headers["X-Frame-Options"] == "DENY"
    assert "X-Request-ID" in r.headers


def test_consistent_error_envelope(client: TestClient) -> None:
    r = client.get("/api/v1/jobs/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"
    r = client.get("/api/v1/jobs/not-a-uuid")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_cors_allows_frontend_only(client: TestClient) -> None:
    ok = client.options("/api/v1/profile", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    bad = client.options("/api/v1/profile", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert bad.headers.get("access-control-allow-origin") is None


def test_request_body_limit(client: TestClient) -> None:
    limit = get_settings().MAX_REQUEST_SIZE_MB * 1024 * 1024
    r = client.put("/api/v1/profile", content=b"x", headers={"content-length": str(limit + 1), "content-type": "application/json"})
    assert r.status_code == 413


def test_rate_limit(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        codes = [c.get("/api/v1/public/config").status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert codes[3] == 429


def test_search_is_injection_safe(client: TestClient, synced) -> None:  # type: ignore[no-untyped-def]
    r = client.get("/api/v1/jobs", params={"q": "' OR 1=1 --"})
    assert r.status_code == 200
    assert r.json()["total"] == 0
    r = client.get("/api/v1/jobs", params={"q": "%"})
    assert r.json()["total"] == 0  # LIKE wildcards are escaped


def test_unhandled_errors_do_not_leak(client: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.services import analytics_service

    def boom(db):  # type: ignore[no-untyped-def]
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(analytics_service, "summary", boom)
    c = TestClient(client.app, raise_server_exceptions=False, cookies=client.cookies)
    r = c.get("/api/v1/analytics/summary")
    assert r.status_code == 500
    assert "secret" not in r.text
