"""Accounts: sign-up, sign-in, sessions, verification, password reset, deletion, admin, AI limits, cron."""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.models import CandidateProfile, User, UserSession
from app.services.email_service import OUTBOX
from tests.conftest import CSRF, OWNER_EMAIL, PASSWORD, RESUME_TEXT, make_pdf, signup


def _token_from_last_email(to: str) -> str:
    msg = next(m for m in reversed(OUTBOX) if m.to == to)
    return re.search(r"token=([\w-]+)", msg.text).group(1)  # type: ignore[union-attr]


def test_signup_signin_signout(client: TestClient, anon_client: TestClient) -> None:
    me = client.get("/api/v1/auth/me").json()["user"]
    assert me["email"] == OWNER_EMAIL and me["is_admin"] is True and me["email_verified"] is False
    # sign out, the cookie no longer works
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    # wrong password and unknown email give the same answer
    bad = anon_client.post("/api/v1/auth/login", json={"email": OWNER_EMAIL, "password": "nope-nope-nope"})
    unknown = anon_client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json()["error"]["message"] == unknown.json()["error"]["message"]
    ok = anon_client.post("/api/v1/auth/login", json={"email": "  OWNER@Example.com ", "password": PASSWORD})
    assert ok.status_code == 200 and anon_client.get("/api/v1/auth/me").status_code == 200
    cookie = ok.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_signup_validation(anon_client: TestClient, client: TestClient) -> None:
    r = anon_client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "short", "accept_terms": True})
    assert r.status_code == 422
    r = anon_client.post("/api/v1/auth/register", json={"email": "not-an-email", "password": PASSWORD, "accept_terms": True})
    assert r.status_code == 422
    r = anon_client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": PASSWORD, "accept_terms": False})
    assert r.status_code == 422
    r = anon_client.post("/api/v1/auth/register", json={"email": OWNER_EMAIL.upper(), "password": PASSWORD, "accept_terms": True})
    assert r.status_code == 409


def test_second_user_is_not_admin_and_admin_routes_are_protected(client: TestClient, make_user) -> None:  # type: ignore[no-untyped-def]
    bob = make_user("bob@example.com")
    assert bob.get("/api/v1/auth/me").json()["user"]["is_admin"] is False
    assert bob.get("/api/v1/admin/users").status_code == 403
    assert bob.post("/api/v1/jobs/sync", json={}).status_code == 403
    assert bob.post("/api/v1/automation/discover").status_code == 403
    assert bob.post("/api/v1/jobs/sources", json={"name": "x", "source_type": "demo", "config": {}}).status_code == 403
    # The source list, adapter catalog and per-source stats are admin-only
    assert bob.get("/api/v1/jobs/sources").status_code == 403
    assert bob.get("/api/v1/jobs/sources/catalog").status_code == 403
    assert bob.get("/api/v1/analytics/sources").status_code == 403
    assert bob.get("/api/v1/jobs").status_code == 200  # ...but everyone still sees the jobs


def test_production_first_user_is_not_admin_unless_listed(monkeypatch, app_instance) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("ADMIN_EMAILS", "boss@example.com")
    get_settings.cache_clear()
    with TestClient(app_instance, headers=CSRF, base_url="https://testserver") as c:
        assert signup(c, "stranger@example.com")["is_admin"] is False
        boss = TestClient(app_instance, headers=CSRF, base_url="https://testserver")
        assert signup(boss, "boss@example.com")["is_admin"] is True


def test_email_verification(client: TestClient) -> None:
    token = _token_from_last_email(OWNER_EMAIL)
    r = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 200 and r.json()["user"]["email_verified"] is True
    again = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert again.status_code == 422  # single use
    assert client.post("/api/v1/auth/verify-email", json={"token": "made-up"}).status_code == 422


def test_password_reset_flow(client: TestClient, anon_client: TestClient) -> None:
    r = anon_client.post("/api/v1/auth/forgot-password", json={"email": OWNER_EMAIL})
    assert r.status_code == 202
    unknown = anon_client.post("/api/v1/auth/forgot-password", json={"email": "ghost@example.com"})
    assert unknown.status_code == 202 and unknown.json() == r.json()  # no account discovery
    token = _token_from_last_email(OWNER_EMAIL)
    new_password = "a brand new passphrase"
    assert anon_client.post("/api/v1/auth/reset-password", json={"token": token, "password": "short"}).status_code == 422
    ok = anon_client.post("/api/v1/auth/reset-password", json={"token": token, "password": new_password})
    assert ok.status_code == 200
    # old sessions were signed out everywhere, the new password works, the old one does not
    assert client.get("/api/v1/auth/me").status_code == 401
    assert anon_client.post("/api/v1/auth/reset-password", json={"token": token, "password": new_password}).status_code == 422
    assert anon_client.post("/api/v1/auth/login", json={"email": OWNER_EMAIL, "password": PASSWORD}).status_code == 401
    assert anon_client.post("/api/v1/auth/login", json={"email": OWNER_EMAIL, "password": new_password}).status_code == 200


def test_change_password_keeps_this_session_only(client: TestClient, app_instance) -> None:  # type: ignore[no-untyped-def]
    other = TestClient(app_instance, headers=CSRF)
    assert other.post("/api/v1/auth/login", json={"email": OWNER_EMAIL, "password": PASSWORD}).status_code == 200
    bad = client.post("/api/v1/auth/change-password", json={"current_password": "wrong", "new_password": "another good one"})
    assert bad.status_code == 403
    ok = client.post("/api/v1/auth/change-password", json={"current_password": PASSWORD, "new_password": "another good one"})
    assert ok.status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401


def test_expired_session_is_rejected(client: TestClient, db) -> None:  # type: ignore[no-untyped-def]
    from datetime import UTC, datetime, timedelta

    for s in db.scalars(select(UserSession)).all():
        s.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    assert client.get("/api/v1/auth/me").status_code == 401


def test_csrf_header_required(client: TestClient) -> None:
    raw = TestClient(client.app, cookies=client.cookies)
    assert raw.put("/api/v1/profile", json={"full_name": "X"}).status_code == 403
    assert raw.get("/api/v1/profile").status_code == 200  # reads are fine


def test_auth_rate_limit(monkeypatch, anon_client: TestClient) -> None:  # type: ignore[no-untyped-def]
    from app.api.routes.auth import limiter

    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    limiter.hits.clear()
    codes = [anon_client.post("/api/v1/auth/login", json={"email": "a@b.co", "password": "x" * 8}).status_code for _ in range(5)]
    assert codes[:3] == [401, 401, 401] and codes[3] == 429
    limiter.hits.clear()


def test_auth_rate_limit_ignores_spoofed_forwarded_for(monkeypatch, anon_client: TestClient) -> None:  # type: ignore[no-untyped-def]
    # nginx/Render append the real address last; a client-chosen first entry must not open a new bucket.
    from app.api.routes.auth import limiter

    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "3")
    get_settings.cache_clear()
    limiter.hits.clear()
    body = {"email": "a@b.co", "password": "x" * 8}
    codes = [
        anon_client.post("/api/v1/auth/login", json=body, headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.9"}).status_code
        for i in range(5)
    ]
    assert codes[:3] == [401, 401, 401] and codes[3:] == [429, 429]
    # A different real client (last entry) still gets its own allowance.
    other = anon_client.post("/api/v1/auth/login", json=body, headers={"X-Forwarded-For": "203.0.113.10"})
    assert other.status_code == 401
    limiter.hits.clear()


def test_client_ip_respects_proxy_hops(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from starlette.requests import Request

    from app.core.client_ip import client_ip

    def req(xff: str | None) -> Request:
        headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
        return Request({"type": "http", "headers": headers, "client": ("198.51.100.1", 1234)})

    get_settings.cache_clear()
    assert client_ip(req("6.6.6.6, 203.0.113.9")) == "203.0.113.9"
    assert client_ip(req(None)) == "198.51.100.1"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "2")
    get_settings.cache_clear()
    assert client_ip(req("6.6.6.6, 203.0.113.9, 76.76.21.1")) == "203.0.113.9"
    assert client_ip(req("203.0.113.9")) == "203.0.113.9"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "0")
    get_settings.cache_clear()
    assert client_ip(req("6.6.6.6")) == "198.51.100.1"
    get_settings.cache_clear()


def test_delete_account_removes_everything(client: TestClient, synced, make_user, db) -> None:  # type: ignore[no-untyped-def]
    alice = make_user("alice@example.com")
    r = alice.post("/api/v1/resumes/upload", files={"file": ("cv.pdf", make_pdf(RESUME_TEXT), "application/pdf")})
    assert r.status_code == 201
    stored = list(get_settings().resume_dir.iterdir())
    assert len(stored) == 1
    alice.post("/api/v1/applications", json={"job_id": synced[0]["id"]})
    assert alice.request("DELETE", "/api/v1/account", json={"password": PASSWORD, "confirm": "nope"}).status_code == 422
    assert alice.request("DELETE", "/api/v1/account", json={"password": "wrong-password", "confirm": "DELETE"}).status_code == 403
    gone = alice.request("DELETE", "/api/v1/account", json={"password": PASSWORD, "confirm": "DELETE"})
    assert gone.status_code == 200 and gone.json()["files_removed"] == 1
    assert list(get_settings().resume_dir.iterdir()) == []
    db.expire_all()
    assert db.scalar(select(User).where(User.email == "alice@example.com")) is None
    assert len(db.scalars(select(CandidateProfile)).all()) == 1  # only the owner's profile is left
    assert alice.get("/api/v1/auth/me").status_code == 401
    # the job catalog is shared and stays
    assert client.get("/api/v1/jobs").json()["total"] == len(synced)


def test_only_admin_cannot_delete_account(client: TestClient) -> None:
    r = client.request("DELETE", "/api/v1/account", json={"password": PASSWORD, "confirm": "DELETE"})
    assert r.status_code == 409


def test_first_admin_claims_single_user_data(app_instance, db) -> None:  # type: ignore[no-untyped-def]
    legacy = CandidateProfile(full_name="Old Me")
    db.add(legacy)
    db.commit()
    with TestClient(app_instance, headers=CSRF) as c:
        signup(c, "me@example.com")
        assert c.get("/api/v1/profile").json()["full_name"] == "Old Me"


# ------------------------------------------------------------------------------ admin
def test_admin_users_and_limits(client: TestClient, make_user) -> None:  # type: ignore[no-untyped-def]
    make_user("bob@example.com")
    users = client.get("/api/v1/admin/users").json()
    assert users["total"] == 2
    bob = next(u for u in users["items"] if u["email"] == "bob@example.com")
    r = client.patch(f"/api/v1/admin/users/{bob['id']}", json={"ai_daily_limit": 3})
    assert r.json()["ai_daily_limit"] == 3 and r.json()["ai_limit_is_custom"] is True
    r = client.patch(f"/api/v1/admin/users/{bob['id']}", json={"reset_ai_limit": True})
    assert r.json()["ai_limit_is_custom"] is False
    me = next(u for u in users["items"] if u["email"] == OWNER_EMAIL)
    assert client.patch(f"/api/v1/admin/users/{me['id']}", json={"is_admin": False}).status_code == 409
    stats = client.get("/api/v1/admin/stats").json()
    assert stats["users"] == 2 and "ai_requests_today" in stats


def test_admin_can_disable_user(client: TestClient, make_user) -> None:  # type: ignore[no-untyped-def]
    bob = make_user("bob@example.com")
    bob_id = bob.get("/api/v1/auth/me").json()["user"]["id"]
    assert client.patch(f"/api/v1/admin/users/{bob_id}", json={"is_active": False}).status_code == 200
    assert bob.get("/api/v1/auth/me").status_code == 401
    r = bob.post("/api/v1/auth/login", json={"email": "bob@example.com", "password": PASSWORD})
    assert r.status_code == 403


def test_admin_source_import_and_delete(client: TestClient) -> None:
    payload = {
        "sources": [
            {"name": "Acme", "source_type": "greenhouse", "config": {"board_token": "acme", "company_name": "Acme"}},
            {"name": "Broken", "source_type": "greenhouse", "config": {}},
            {"name": "ApplyFlow Demo Jobs", "source_type": "demo", "config": {}},
        ]
    }
    r = client.post("/api/v1/admin/sources/import", json=payload).json()
    assert r["created"] == 1 and r["skipped_existing"] == ["ApplyFlow Demo Jobs"] and r["invalid"][0]["name"] == "Broken"
    acme = next(s for s in client.get("/api/v1/jobs/sources").json() if s["name"] == "Acme")
    assert client.delete(f"/api/v1/admin/sources/{acme['id']}").status_code == 204


def test_admin_sync_all_accepts_empty_body(client: TestClient) -> None:
    # The admin page posts {}; this used to fail with "Request validation failed".
    r = client.post("/api/v1/admin/sync", json={})
    assert r.status_code == 200, r.text
    assert r.json()["results"]
    demo = client.get("/api/v1/jobs/sources").json()[0]
    r = client.post("/api/v1/admin/sync", json={"source_ids": [demo["id"]]})
    assert r.status_code == 200 and len(r.json()["results"]) == 1


def test_admin_cannot_delete_source_in_use(client: TestClient, synced) -> None:  # type: ignore[no-untyped-def]
    client.post("/api/v1/applications", json={"job_id": synced[0]["id"]})
    demo = client.get("/api/v1/jobs/sources").json()[0]
    assert client.delete(f"/api/v1/admin/sources/{demo['id']}").status_code == 409


# ------------------------------------------------------------------------------ AI limits
def _cover(c: TestClient, job_id: str) -> dict:  # type: ignore[type-arg]
    app = c.post("/api/v1/applications", json={"job_id": job_id}).json()
    return c.post(f"/api/v1/applications/{app['id']}/cover-letter", json={}).json()


def test_ai_requires_verified_email(client: TestClient, profile, synced) -> None:  # type: ignore[no-untyped-def]
    doc = _cover(client, synced[0]["id"])
    assert doc["generated_by"] == "template"
    assert any("Verify your email" in w for w in doc["warnings"])


def test_ai_daily_limit(client: TestClient, profile, synced, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    client.post("/api/v1/auth/verify-email", json={"token": _token_from_last_email(OWNER_EMAIL)})
    monkeypatch.setenv("AI_DAILY_LIMIT_PER_USER", "2")
    get_settings.cache_clear()
    docs = [_cover(client, synced[i]["id"]) for i in range(3)]
    assert [d["generated_by"].startswith("mock") for d in docs] == [True, True, False]
    assert any("today's 2 AI requests" in w for w in docs[2]["warnings"])
    me = client.get("/api/v1/auth/me").json()["user"]
    assert me["ai_used_today"] == 2 and me["ai_daily_limit"] == 2


def test_verify_disabled_allows_ai(client: TestClient, profile, synced, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("REQUIRE_VERIFIED_EMAIL_FOR_AI", "false")
    get_settings.cache_clear()
    assert _cover(client, synced[0]["id"])["generated_by"].startswith("mock")


# ------------------------------------------------------------------------------ cron
def test_cron_requires_secret(anon_client: TestClient) -> None:
    raw = TestClient(anon_client.app)
    assert raw.post("/api/v1/cron/reminders").status_code == 401
    assert raw.post("/api/v1/cron/reminders", headers={"X-Cron-Secret": "wrong"}).status_code == 401
    ok = raw.post("/api/v1/cron/reminders", headers={"X-Cron-Secret": "test-cron-secret"})
    assert ok.status_code == 200 and "delivered" in ok.json()


def test_cron_sync_runs_in_background(client: TestClient, profile) -> None:  # type: ignore[no-untyped-def]
    raw = TestClient(client.app)
    r = raw.post("/api/v1/cron/sync", headers={"X-Cron-Secret": "test-cron-secret"})
    assert r.status_code == 202
    # TestClient runs background tasks before returning: jobs exist and were scored for the user
    assert client.get("/api/v1/jobs").json()["total"] > 0
    assert client.get("/api/v1/matches").json()["total"] > 0


def test_reminder_emails_only_for_opted_in_verified_users(client: TestClient, profile, synced, db) -> None:  # type: ignore[no-untyped-def]
    from datetime import UTC, datetime, timedelta

    from app.services.notification_service import process_due_reminders

    client.post("/api/v1/auth/verify-email", json={"token": _token_from_last_email(OWNER_EMAIL)})
    app = client.post("/api/v1/applications", json={"job_id": synced[0]["id"]}).json()
    client.patch(f"/api/v1/applications/{app['id']}", json={"next_follow_up_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()})
    before = len(OUTBOX)
    assert process_due_reminders(db) == 1
    assert len(OUTBOX) == before  # not opted in
    client.patch("/api/v1/settings", json={"email_notifications": True})
    client.patch(f"/api/v1/applications/{app['id']}", json={"next_follow_up_at": (datetime.now(UTC) - timedelta(minutes=2)).isoformat()})
    assert process_due_reminders(db) == 1
    assert OUTBOX[-1].to == OWNER_EMAIL and "Follow up" in OUTBOX[-1].subject


@pytest.fixture(autouse=True)
def _clear_outbox() -> None:
    OUTBOX.clear()


def test_console_email_prints_usable_link_outside_production(capsys, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.services.email_service import send_email

    monkeypatch.setattr(get_settings(), "EMAIL_PROVIDER", "console")
    monkeypatch.setattr(get_settings(), "APP_ENV", "development")
    assert send_email("dev@example.com", "Confirm", "Open http://localhost:8080/verify-email?token=abc123XYZ")
    assert "verify-email?token=abc123XYZ" in capsys.readouterr().out

    monkeypatch.setattr(get_settings(), "APP_ENV", "production")
    assert send_email("dev@example.com", "Confirm", "Open http://localhost:8080/verify-email?token=abc123XYZ")
    assert "abc123XYZ" not in capsys.readouterr().out


def test_dev_mode_on_a_public_url_gives_no_free_admin_or_docs(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    # A development .env reused on a public server must not make the first stranger an admin.
    from app.main import create_app

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("FRONTEND_URL", "https://applyflow.example.com")
    get_settings.cache_clear()
    try:
        with TestClient(create_app(), headers={"X-Requested-With": "XMLHttpRequest"}) as c:
            r = c.post("/api/v1/auth/register", json={"email": "first@example.com", "password": PASSWORD, "accept_terms": True})
            assert r.status_code == 201 and r.json()["user"]["is_admin"] is False
            assert c.get("/docs").status_code == 404
    finally:
        get_settings.cache_clear()


def test_dev_mode_on_localhost_keeps_first_user_admin(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.main import create_app

    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("FRONTEND_URL", "http://localhost:8080")
    get_settings.cache_clear()
    try:
        with TestClient(create_app(), headers={"X-Requested-With": "XMLHttpRequest"}) as c:
            r = c.post("/api/v1/auth/register", json={"email": "first@example.com", "password": PASSWORD, "accept_terms": True})
            assert r.json()["user"]["is_admin"] is True
            assert c.get("/docs").status_code == 200
    finally:
        get_settings.cache_clear()


def test_gmail_script_provider_posts_secret_and_follows_redirect(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import json as _json

    import httpx
    from pydantic import SecretStr

    from app.services.email_service import email_configured, send_email

    s = get_settings()
    monkeypatch.setattr(s, "EMAIL_PROVIDER", "gmail_script")
    monkeypatch.setattr(s, "EMAIL_SCRIPT_URL", "https://script.google.com/macros/s/abc/exec")
    monkeypatch.setattr(s, "EMAIL_API_KEY", SecretStr(""))
    assert not email_configured()
    monkeypatch.setattr(s, "EMAIL_API_KEY", SecretStr("s3cret"))
    monkeypatch.setattr(s, "EMAIL_FROM", "ApplyFlow <me@gmail.com>")
    assert email_configured()

    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "script.google.com":
            seen.append(_json.loads(request.content))
            return httpx.Response(302, headers={"Location": "https://script.googleusercontent.com/echo?x=1"})
        return httpx.Response(200, json={"ok": seen[-1]["secret"] == "s3cret"})

    assert send_email("u@example.com", "Confirm", "link", transport=httpx.MockTransport(handler))
    assert seen[-1]["to"] == "u@example.com" and seen[-1]["name"] == "ApplyFlow" and "Confirm" in seen[-1]["subject"]

    monkeypatch.setattr(s, "EMAIL_API_KEY", SecretStr("wrong"))
    assert not send_email("u@example.com", "Confirm", "link", transport=httpx.MockTransport(handler))


# ------------------------------------------------------------------------------ sign-in needs a confirmed email
@pytest.fixture
def verify_to_sign_in(monkeypatch):  # type: ignore[no-untyped-def]
    """Act as if a real email provider is set up (mail still lands in OUTBOX)."""
    from app.services import auth_service

    monkeypatch.setattr(auth_service, "_email_reaches_users", lambda: True)


def test_unverified_user_cannot_sign_in_until_link_opened(client: TestClient, app_instance, verify_to_sign_in) -> None:  # type: ignore[no-untyped-def]
    c = TestClient(app_instance, headers=CSRF)
    r = c.post("/api/v1/auth/register", json={"email": "new@example.com", "password": PASSWORD, "accept_terms": True})
    assert r.status_code == 201 and r.json()["verification_required"] is True
    assert "set-cookie" not in r.headers and c.get("/api/v1/auth/me").status_code == 401

    r = c.post("/api/v1/auth/login", json={"email": "new@example.com", "password": PASSWORD})
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"
    # a wrong password still gives the usual answer (no hint that the account exists)
    assert c.post("/api/v1/auth/login", json={"email": "new@example.com", "password": "nope-nope-nope"}).status_code == 401

    r = c.post("/api/v1/auth/verify-email", json={"token": _token_from_last_email("new@example.com")})
    assert r.status_code == 200 and r.json()["user"]["email_verified"] is True
    assert c.get("/api/v1/auth/me").status_code == 200  # opening the link signs them in
    assert c.post("/api/v1/auth/login", json={"email": "new@example.com", "password": PASSWORD}).status_code == 200


def test_resend_from_sign_in_page_needs_password_and_cooldown(client: TestClient, app_instance, verify_to_sign_in, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    c = TestClient(app_instance, headers=CSRF)
    c.post("/api/v1/auth/register", json={"email": "new@example.com", "password": PASSWORD, "accept_terms": True})
    url = "/api/v1/auth/login/resend-verification"
    assert c.post(url, json={"email": "new@example.com", "password": "nope-nope-nope"}).status_code == 401
    assert c.post(url, json={"email": "ghost@example.com", "password": PASSWORD}).status_code == 401
    assert c.post(url, json={"email": "new@example.com", "password": PASSWORD}).status_code == 429  # just sent at sign-up
    monkeypatch.setattr(get_settings(), "VERIFY_RESEND_COOLDOWN_SECONDS", 0)
    before = len(OUTBOX)
    r = c.post(url, json={"email": "new@example.com", "password": PASSWORD})
    assert r.status_code == 202 and r.json()["sent"] is True and len(OUTBOX) == before + 1


def test_existing_unverified_session_is_dropped_but_admin_is_never_locked_out(client: TestClient, make_user, verify_to_sign_in) -> None:  # type: ignore[no-untyped-def]
    bob = make_user("bob@example.com")  # signed in before the rule applied
    assert bob.get("/api/v1/auth/me").status_code == 401
    # the owner (admin) has not confirmed their email either, yet keeps working and can sign in
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": OWNER_EMAIL, "password": PASSWORD}).status_code == 200


def test_admin_email_is_exempt_even_before_promotion(monkeypatch, app_instance, verify_to_sign_in) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("ADMIN_EMAILS", "boss@example.com")
    get_settings.cache_clear()
    with TestClient(app_instance, headers=CSRF) as c:
        assert signup(c, "boss@example.com")["is_admin"] is True
        assert c.get("/api/v1/auth/me").status_code == 200


def test_console_email_does_not_block_sign_in(client: TestClient, make_user) -> None:  # type: ignore[no-untyped-def]
    # Local development prints links to the log, so nobody is locked out there.
    assert make_user("bob@example.com").get("/api/v1/auth/me").status_code == 200
    assert client.get("/api/v1/public/config").json()["verify_email_to_sign_in"] is False
