"""Playwright autofill against a local test server (no third-party sites are touched)."""

from __future__ import annotations

import asyncio
import os
import threading
import uuid
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.models import Job

FORM = """<html><body><h1>Apply</h1><form action="/thanks" method="post" enctype="multipart/form-data">
<label for="first_name">First Name</label><input id="first_name" name="first_name" required>
<label for="last_name">Last Name</label><input id="last_name" name="last_name" required>
<label for="email">Email</label><input id="email" name="email" type="email" required>
<label for="phone">Phone</label><input id="phone" name="phone">
<label>LinkedIn Profile <input name="urls[LinkedIn]"></label>
<label>Current company <input name="org"></label>
<label for="resume">Resume/CV</label><input id="resume" name="resume" type="file">
%EXTRA%
<button type="submit">Submit application</button></form></body></html>"""
EXTRA_REQUIRED = '<label for="auth">Are you legally authorized to work?</label><input id="auth" name="auth" required>'
CAPTCHA = '<html><body><form><input name="email"><div class="g-recaptcha" data-sitekey="x"></div></form></body></html>'
LOGIN = '<html><body><form><input name="user"><input type="password" name="pw"></form></body></html>'
POSTED: list[bytes] = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def _send(self, body: str, status: int = 200, ctype: str = "text/html") -> None:
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        pages = {
            "/robots.txt": ("User-agent: *\nDisallow: /private\n", "text/plain"),
            "/apply": (FORM.replace("%EXTRA%", ""), "text/html"),
            "/apply-extra": (FORM.replace("%EXTRA%", EXTRA_REQUIRED), "text/html"),
            "/captcha": (CAPTCHA, "text/html"),
            "/login": (LOGIN, "text/html"),
            "/private/apply": (FORM, "text/html"),
        }
        body, ctype = pages.get(self.path, ("not found", "text/plain"))
        self._send(body, 200 if self.path in pages else 404, ctype)

    def do_POST(self) -> None:  # noqa: N802
        POSTED.append(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        self._send("<html><body><h2>Thank you for applying! Your application has been received.</h2></body></html>")


def chromium_path() -> str | None:
    explicit = os.environ.get("BROWSER_EXECUTABLE_PATH")
    if explicit:
        return explicit
    for candidate in sorted(Path("/opt/pw-browsers").glob("chromium-*/chrome-linux*/chrome")):
        return str(candidate)
    return None


def can_launch(path: str | None) -> bool:
    async def _try() -> bool:
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            b = await p.chromium.launch(**({"executable_path": path} if path else {}))
            await b.close()
        return True

    try:
        return asyncio.run(_try())
    except Exception:  # noqa: BLE001
        return False


CHROMIUM = chromium_path()
pytestmark = pytest.mark.skipif(not can_launch(CHROMIUM), reason="Chromium for Playwright is not available")


@pytest.fixture
def server() -> Iterator[str]:
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


@pytest.fixture
def automation_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_BROWSER_AUTOMATION", "true")
    monkeypatch.setenv("AUTOMATION_ALLOWED_DOMAINS", "127.0.0.1")
    if CHROMIUM:
        monkeypatch.setenv("BROWSER_EXECUTABLE_PATH", CHROMIUM)
    get_settings.cache_clear()


def app_for(client, synced, db, url: str) -> str:  # type: ignore[no-untyped-def]
    job = db.scalar(select(Job).where(Job.id == uuid.UUID(synced[0]["id"])))
    job.apply_url = url
    db.commit()
    return client.post("/api/v1/applications", json={"job_id": str(job.id)}).json()["id"]


def upload_resume(client) -> None:  # type: ignore[no-untyped-def]
    from tests.conftest import RESUME_TEXT, make_pdf

    client.post("/api/v1/resumes/upload", files={"file": ("cv.pdf", make_pdf(RESUME_TEXT), "application/pdf")})


def test_autofill_fills_verified_fields_without_submitting(automation_on, client, profile, synced, db, server) -> None:  # type: ignore[no-untyped-def]
    upload_resume(client)
    app_id = app_for(client, synced, db, f"{server}/apply")
    POSTED.clear()
    r = client.post(f"/api/v1/applications/{app_id}/autofill")
    assert r.status_code == 200, r.text
    res = r.json()
    filled = {f["field"]: f["value"] for f in res["filled"]}
    assert res["status"] == "filled"
    assert filled["first_name"] == "Test" and filled["last_name"] == "Candidate"
    assert filled["email"] == "test.candidate@example.com" and filled["resume"].endswith(".pdf")
    assert "linkedin_url" not in filled  # profile has no LinkedIn URL -> left empty, never invented
    assert not any(f["field"] == "full_name" for f in res["filled"])  # "Current company" not mistaken for a name
    assert POSTED == []  # never submitted
    assert (get_settings().evidence_dir / res["screenshot"]).exists()
    detail = client.get(f"/api/v1/applications/{app_id}").json()
    assert detail["status"] == "saved" and detail["applied_at"] is None
    assert client.get(f"/api/v1/automation/runs/{res['run_id']}/evidence").status_code == 200


@pytest.mark.parametrize("path,reason", [("/captcha", "CAPTCHA"), ("/login", "signing in"), ("/private/apply", "robots.txt")])
def test_blocked_pages_fall_back_to_manual(automation_on, client, profile, synced, db, server, path, reason) -> None:  # type: ignore[no-untyped-def]
    app_id = app_for(client, synced, db, f"{server}{path}")
    res = client.post(f"/api/v1/applications/{app_id}/autofill").json()
    assert res["status"] == "blocked" and reason in res["reason"]
    run = client.get("/api/v1/automation/runs").json()[0]
    assert run["status"] == "blocked"


def test_domain_not_on_allowlist(automation_on, client, profile, synced, db) -> None:  # type: ignore[no-untyped-def]
    app_id = app_for(client, synced, db, "https://www.linkedin.com/jobs/view/1")
    res = client.post(f"/api/v1/applications/{app_id}/autofill").json()
    assert res["status"] == "blocked" and "allowlist" in res["reason"]


def test_approved_submission_requires_flag_consent_and_confirmation(
    automation_on, client, profile, synced, db, server, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    upload_resume(client)
    app_id = app_for(client, synced, db, f"{server}/apply")
    url = f"/api/v1/applications/{app_id}/submit"
    assert client.post(url, json={"mode": "browser", "confirm": True}).status_code == 403  # ENABLE_AUTO_SUBMISSION off
    monkeypatch.setenv("ENABLE_AUTO_SUBMISSION", "true")
    get_settings.cache_clear()
    assert client.post(url, json={"mode": "browser", "confirm": False}).status_code == 403  # no consent
    POSTED.clear()
    res = client.post(url, json={"mode": "browser", "confirm": True}).json()
    assert res["status"] == "submitted_confirmed" and len(POSTED) == 1
    assert b"test.candidate@example.com" in POSTED[0]
    assert res["application"]["status"] == "applied" and res["application"]["submission_method"] == "browser"
    assert client.post(url, json={"mode": "browser", "confirm": True}).status_code == 409  # never twice
    assert len(POSTED) == 1


def test_submission_stops_when_questions_need_the_user(automation_on, client, profile, synced, db, server, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("ENABLE_AUTO_SUBMISSION", "true")
    get_settings.cache_clear()
    app_id = app_for(client, synced, db, f"{server}/apply-extra")
    POSTED.clear()
    res = client.post(f"/api/v1/applications/{app_id}/submit", json={"mode": "browser", "confirm": True}).json()
    assert res["status"] == "blocked" and POSTED == []
    assert res["application"]["applied_at"] is None
