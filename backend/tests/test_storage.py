"""CV storage works on local disk and on S3-compatible buckets (Cloudflare R2, B2, S3)."""

from __future__ import annotations

import hashlib

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services import storage as storage_mod
from tests.conftest import RESUME_TEXT, make_pdf


@pytest.fixture
def s3_bucket(monkeypatch):  # type: ignore[no-untyped-def]
    moto = pytest.importorskip("moto")
    with moto.mock_aws():
        import boto3

        monkeypatch.setenv("STORAGE_BACKEND", "s3")
        monkeypatch.setenv("S3_BUCKET", "cvs")
        monkeypatch.setenv("S3_REGION", "us-east-1")
        monkeypatch.setenv("S3_ACCESS_KEY_ID", "test")
        monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "test")
        get_settings.cache_clear()
        storage_mod._build.cache_clear()
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="cvs")
        yield client
        storage_mod._build.cache_clear()


def test_resume_lifecycle_on_s3(client: TestClient, s3_bucket) -> None:  # type: ignore[no-untyped-def]
    data = make_pdf(RESUME_TEXT)
    r = client.post("/api/v1/resumes/upload", files={"file": ("cv.pdf", data, "application/pdf")})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["parse_status"] == "parsed"
    keys = [o["Key"] for o in s3_bucket.list_objects_v2(Bucket="cvs").get("Contents", [])]
    assert len(keys) == 1 and keys[0].startswith("applyflow/resumes/")
    assert list(get_settings().resume_dir.glob("*")) == []  # nothing on local disk
    got = client.get(f"/api/v1/resumes/{body['id']}/file")
    assert hashlib.sha256(got.content).hexdigest() == body["sha256"]
    assert client.post(f"/api/v1/resumes/{body['id']}/parse").json()["parse_status"] == "parsed"
    assert client.delete(f"/api/v1/resumes/{body['id']}").status_code == 204
    assert s3_bucket.list_objects_v2(Bucket="cvs").get("KeyCount", 0) == 0


def test_storage_keys_are_validated(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from app.core.exceptions import ValidationAppError

    local = storage_mod.LocalStorage(tmp_path)
    for bad in ("../etc/passwd", "resumes/../../x", "/abs/path", "resumes/a b.pdf"):
        with pytest.raises(ValidationAppError):
            local.put(bad, b"x")
    local.put("resumes/ok.pdf", b"data")
    assert local.get("resumes/ok.pdf") == b"data"


def test_missing_local_file_is_reported(client: TestClient) -> None:
    r = client.post("/api/v1/resumes/upload", files={"file": ("cv.pdf", make_pdf(RESUME_TEXT), "application/pdf")}).json()
    for f in get_settings().resume_dir.iterdir():
        f.unlink()  # e.g. a free host without a persistent disk restarted
    got = client.get(f"/api/v1/resumes/{r['id']}/file")
    assert got.status_code == 404 and "persistent disk" in got.json()["error"]["message"]
