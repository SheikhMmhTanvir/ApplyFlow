from __future__ import annotations

import hashlib

from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import RESUME_TEXT, make_docx, make_image_pdf, make_pdf

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def upload(client: TestClient, name: str, data: bytes, mime: str = PDF_MIME):  # type: ignore[no-untyped-def]
    return client.post("/api/v1/resumes/upload", files={"file": (name, data, mime)}, data={"label": "Main CV"})


def test_upload_and_parse_pdf(client: TestClient) -> None:
    data = make_pdf(RESUME_TEXT)
    r = upload(client, "cv.pdf", data)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["parse_status"] == "parsed" and body["is_default"] is True
    parsed = body["parsed_data"]
    assert parsed["contact"]["email"] == "test.candidate@example.com"
    assert {"Python", "FastAPI", "PostgreSQL"} <= set(parsed["skills"])
    assert parsed["cgpa"] == "3.62/4.00"
    assert parsed["experience"][0]["title"] == "Backend Intern"
    assert parsed["experience"][0]["start_date"] == "2024-06"
    assert parsed["projects"][0]["name"] == "Task API"
    # original stored unchanged
    original = client.get(f"/api/v1/resumes/{body['id']}/file")
    assert hashlib.sha256(original.content).hexdigest() == hashlib.sha256(data).hexdigest() == body["sha256"]


def test_upload_docx(client: TestClient) -> None:
    r = upload(client, "cv.docx", make_docx(RESUME_TEXT), DOCX_MIME)
    assert r.status_code == 201, r.text
    assert r.json()["parse_status"] == "parsed"
    assert "Django" in r.json()["parsed_data"]["skills"]


def test_scanned_pdf_reports_no_text(client: TestClient) -> None:
    r = upload(client, "scan.pdf", make_image_pdf())
    assert r.status_code == 201
    body = r.json()
    assert body["parse_status"] == "no_text"
    assert "OCR" in body["parse_error"]
    assert body["parsed_data"] == {}


def test_rejects_bad_files(client: TestClient) -> None:
    assert upload(client, "cv.txt", b"hello").status_code == 422
    assert upload(client, "cv.pdf", b"PK\x03\x04 not a pdf").status_code == 422  # magic mismatch
    assert upload(client, "cv.docx", b"PK\x03\x04garbage", DOCX_MIME).status_code == 422  # invalid docx zip
    files = list(get_settings().resume_dir.iterdir())
    assert files == []  # rejected uploads are not left on disk


def test_rejects_oversize(client: TestClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(type(get_settings()), "max_resume_bytes", property(lambda self: 1000))
    r = upload(client, "big.pdf", b"%PDF-1.4\n" + b"0" * 5000)
    assert r.status_code == 413


def test_duplicate_upload_conflict_and_safe_filename(client: TestClient) -> None:
    data = make_pdf(RESUME_TEXT)
    r1 = upload(client, "../../etc/passwd.pdf", data)
    assert r1.status_code == 201
    assert r1.json()["original_filename"] == "passwd.pdf"
    stored = list(get_settings().resume_dir.iterdir())
    assert len(stored) == 1 and stored[0].name.endswith(".pdf") and "passwd" not in stored[0].name
    r2 = upload(client, "again.pdf", data)
    assert r2.status_code == 409


def test_correct_default_apply_and_delete(client: TestClient) -> None:
    a = upload(client, "a.pdf", make_pdf(RESUME_TEXT)).json()
    b = upload(client, "b.docx", make_docx(RESUME_TEXT + "\nExtra"), DOCX_MIME).json()
    assert b["is_default"] is False
    corrected = dict(a["parsed_data"])
    corrected["skills"] = ["Python", "FastAPI"]
    r = client.patch(f"/api/v1/resumes/{a['id']}", json={"parsed_data": corrected, "is_default": False})
    assert r.json()["corrected_by_user"] is True
    client.patch(f"/api/v1/resumes/{b['id']}", json={"is_default": True})
    listed = {x["id"]: x["is_default"] for x in client.get("/api/v1/resumes").json()}
    assert listed == {a["id"]: False, b["id"]: True}
    result = client.post(f"/api/v1/resumes/{a['id']}/apply-to-profile", json={}).json()
    assert "full_name" in result["updated_fields"]
    profile = client.get("/api/v1/profile").json()
    assert profile["full_name"] == "Test Candidate" and profile["cgpa"] == "3.62/4.00"
    assert set(profile["skills"]) == {"Python", "FastAPI"}  # uses the user's corrected data
    assert client.delete(f"/api/v1/resumes/{b['id']}").status_code == 204
    remaining = client.get("/api/v1/resumes").json()
    assert len(remaining) == 1 and remaining[0]["is_default"] is True


def test_reparse(client: TestClient) -> None:
    a = upload(client, "a.pdf", make_pdf(RESUME_TEXT)).json()
    r = client.post(f"/api/v1/resumes/{a['id']}/parse")
    assert r.status_code == 200 and r.json()["parse_status"] == "parsed"
