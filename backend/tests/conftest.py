from __future__ import annotations

import io
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_TMP = tempfile.mkdtemp(prefix="applyflow-tests-")
os.environ.update(
    {
        "APP_ENV": "test",
        "DATABASE_URL": f"sqlite:///{_TMP}/bootstrap.db",
        "STORAGE_DIR": f"{_TMP}/storage",
        "SCHEDULER_ENABLED": "false",
        "AUTO_MIGRATE": "false",
        "AI_PROVIDER": "mock",
        "AI_API_KEY": "",
        "DEMO_MODE": "true",
        "LOG_JSON": "false",
        "LOG_LEVEL": "WARNING",
        "RATE_LIMIT_PER_MINUTE": "0",
        "ENABLE_BROWSER_AUTOMATION": "false",
        "ENABLE_AUTO_SUBMISSION": "false",
        "AUTH_RATE_LIMIT_PER_MINUTE": "0",
        "EMAIL_PROVIDER": "console",
        "CRON_SECRET": "test-cron-secret",
        "ADMIN_EMAILS": "",
        "STORAGE_BACKEND": "local",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database.base import Base  # noqa: E402
from app.database.session import SessionLocal, configure_engine  # noqa: E402

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture(autouse=True)
def fresh_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # TEST_DATABASE_URL runs the suite against another database (e.g. PostgreSQL); it is wiped per test.
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL or f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    from app.api.routes import auth as auth_routes

    auth_routes._public_cache.clear()
    engine = configure_engine(get_settings().DATABASE_URL)
    import app.models  # noqa: F401

    if TEST_DATABASE_URL:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    get_settings().ensure_storage()
    yield
    engine.dispose()
    get_settings.cache_clear()


@pytest.fixture
def db() -> Iterator[Any]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


CSRF = {"X-Requested-With": "ApplyFlow"}
OWNER_EMAIL = "owner@example.com"
PASSWORD = "correct horse battery"


def signup(c: TestClient, email: str, password: str = PASSWORD) -> dict[str, Any]:
    r = c.post("/api/v1/auth/register", json={"email": email, "password": password, "accept_terms": True})
    assert r.status_code == 201, r.text
    return r.json()["user"]


@pytest.fixture
def app_instance() -> Any:
    from app.main import create_app

    return create_app()


@pytest.fixture
def client(app_instance: Any) -> Iterator[TestClient]:
    """Signed in as the first account (an admin outside production)."""
    with TestClient(app_instance, headers=CSRF) as c:
        signup(c, OWNER_EMAIL)
        yield c


@pytest.fixture
def anon_client(client: TestClient, app_instance: Any) -> TestClient:
    return TestClient(app_instance, headers=CSRF)


@pytest.fixture
def make_user(client: TestClient, app_instance: Any) -> Any:
    """Factory: a new signed-in (non-admin) user with their own client."""

    def _make(email: str) -> TestClient:
        c = TestClient(app_instance, headers=CSRF)
        signup(c, email)
        return c

    return _make


PROFILE = {
    "full_name": "Test Candidate",
    "email": "test.candidate@example.com",
    "phone": "+8801700000000",
    "location": "Chattogram, Bangladesh",
    "github_url": "https://github.com/test-candidate",
    "university": "Example University",
    "degree": "B.Sc. in Computer Science and Engineering",
    "graduation_year": 2025,
    "cgpa": "3.62/4.00",
    "skills": ["python", "FastAPI", "Django", "SQL", "PostgreSQL", "Git", "pytest"],
    "experience": [
        {
            "title": "Backend Intern",
            "company": "Example Soft",
            "start_date": "2024-06",
            "end_date": "2024-11",
            "highlights": ["Wrote documentation", "Built REST APIs with FastAPI and PostgreSQL"],
        }
    ],
    "projects": [
        {"name": "Notes App", "description": "A small notes app.", "technologies": ["Django"], "highlights": []},
        {
            "name": "Task API",
            "description": "Task tracking REST API.",
            "technologies": ["FastAPI", "PostgreSQL"],
            "highlights": ["JWT authentication"],
        },
    ],
    "preferred_job_titles": ["Python Backend Developer", "Software Engineer Intern", "Junior Software Engineer"],
    "preferred_locations": ["Chattogram", "Dhaka", "Remote"],
    "remote_preference": "any",
    "employment_types": ["full_time", "internship"],
    "availability": "immediately",
}


@pytest.fixture
def profile(client: TestClient) -> dict[str, Any]:
    r = client.put("/api/v1/profile", json=PROFILE)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def synced(client: TestClient) -> list[dict[str, Any]]:
    r = client.post("/api/v1/jobs/sync", json={})
    assert r.status_code == 200, r.text
    jobs = client.get("/api/v1/jobs", params={"page_size": 100}).json()["items"]
    assert jobs
    return jobs


def make_pdf(text: str) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    y = 50
    for line in text.splitlines():
        page.insert_text((50, y), line, fontsize=10)
        y += 14
    data = doc.tobytes()
    doc.close()
    return data


def make_image_pdf() -> bytes:
    import pymupdf

    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 60), False)
    pix.clear_with(200)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data


def make_docx(text: str) -> bytes:
    import docx

    d = docx.Document()
    for line in text.splitlines():
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


RESUME_TEXT = """Test Candidate
test.candidate@example.com | +880 1712-345678 | github.com/test-candidate

Summary
Backend-focused computer science graduate.

Education
B.Sc. in Computer Science and Engineering
Example University, 2021 - 2025
CGPA: 3.62/4.00

Experience
Backend Intern | Example Soft
Jun 2024 - Nov 2024
- Built REST APIs with FastAPI and PostgreSQL

Projects
Task API | FastAPI, PostgreSQL
- JWT authentication

Technical Skills
Python, FastAPI, Django, SQL, Git

Certifications
- Python for Everybody 2022
"""
