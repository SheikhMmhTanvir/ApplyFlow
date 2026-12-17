"""One user can never see or change another user's data."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.tenancy import tenant_scope
from app.models import Notification, Resume
from tests.conftest import PROFILE, RESUME_TEXT, make_pdf


def _setup_alice(alice: TestClient, synced: list[dict[str, Any]]) -> dict[str, Any]:
    assert alice.put("/api/v1/profile", json=PROFILE).status_code == 200
    alice.post("/api/v1/automation/match")
    resume = alice.post(
        "/api/v1/resumes/upload", files={"file": ("cv.pdf", make_pdf(RESUME_TEXT), "application/pdf")}, data={"label": "A"}
    ).json()
    job = synced[1]
    app = alice.post("/api/v1/applications", json={"job_id": job["id"]}).json()
    soon = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    alice.patch(f"/api/v1/applications/{app['id']}", json={"deadline": soon, "notes": "alice secret note"})
    doc = alice.post(f"/api/v1/applications/{app['id']}/cover-letter", json={"tone": "professional"}).json()
    alice.post("/api/v1/jobs/saved-searches", json={"name": "Mine", "filters": {"q": "python"}})
    alice.patch("/api/v1/settings", json={"match_threshold": 42})
    return {"resume": resume, "app": app, "job": job, "doc": doc}


def test_users_only_see_their_own_data(client: TestClient, synced, make_user) -> None:  # type: ignore[no-untyped-def]
    alice, bob = make_user("alice@example.com"), make_user("bob@example.com")
    a = _setup_alice(alice, synced)

    # Alice sees her things
    assert alice.get("/api/v1/applications").json()["total"] == 1
    assert len(alice.get("/api/v1/resumes").json()) == 1
    assert alice.get("/api/v1/matches").json()["total"] > 0
    assert alice.get("/api/v1/settings").json()["match_threshold"] == 42

    # Bob sees none of it
    assert bob.get("/api/v1/profile").json()["full_name"] == ""
    assert bob.get("/api/v1/applications").json()["total"] == 0
    assert bob.get("/api/v1/resumes").json() == []
    assert bob.get("/api/v1/matches").json()["total"] == 0
    assert bob.get("/api/v1/jobs/saved-searches").json() == []
    assert bob.get("/api/v1/notifications/reminders").json() == []
    assert bob.get("/api/v1/automation/runs").json() == []
    assert bob.get("/api/v1/settings").json()["match_threshold"] == 60
    notes = bob.get("/api/v1/notifications").json()
    assert notes["total"] == 0 and notes["unread"] == 0
    summary = bob.get("/api/v1/analytics/summary").json()
    assert summary["by_status"].get("saved", 0) == 0
    # shared catalog: same jobs, but no score/application of Alice's attached
    job = bob.get(f"/api/v1/jobs/{a['job']['id']}").json()
    assert job["application_id"] is None and job["match"] is None
    listed = bob.get("/api/v1/jobs", params={"page_size": 100}).json()
    assert listed["total"] == len(synced) and all(j["application_id"] is None for j in listed["items"])

    # Bob cannot read or touch Alice's objects by id
    rid, app_id, doc_id = a["resume"]["id"], a["app"]["id"], a["doc"]["id"]
    assert bob.get(f"/api/v1/resumes/{rid}").status_code == 404
    assert bob.get(f"/api/v1/resumes/{rid}/file").status_code == 404
    assert bob.patch(f"/api/v1/resumes/{rid}", json={"label": "pwned"}).status_code == 404
    assert bob.delete(f"/api/v1/resumes/{rid}").status_code == 404
    assert bob.get(f"/api/v1/applications/{app_id}").status_code == 404
    assert bob.patch(f"/api/v1/applications/{app_id}", json={"notes": "x"}).status_code == 404
    assert bob.post(f"/api/v1/applications/{app_id}/cover-letter", json={}).status_code == 404
    assert bob.get(f"/api/v1/documents/{doc_id}").status_code == 404
    assert bob.get(f"/api/v1/documents/{doc_id}/download").status_code == 404
    alice_note = alice.get("/api/v1/notifications").json()["items"][0]["id"]
    assert bob.patch(f"/api/v1/notifications/{alice_note}/read", json={"read": True}).status_code == 404
    match_id = alice.get("/api/v1/matches").json()["items"][0]["id"]
    assert bob.get(f"/api/v1/matches/{match_id}").status_code == 404
    assert bob.post("/api/v1/notifications/read-all").json()["updated"] == 0

    # Bob can save the same job and use the same saved-search name: uniqueness is per user
    assert bob.post("/api/v1/applications", json={"job_id": a["job"]["id"]}).status_code == 201
    assert bob.post("/api/v1/jobs/saved-searches", json={"name": "Mine", "filters": {}}).status_code == 201

    # Alice's data is untouched
    still = alice.get(f"/api/v1/applications/{app_id}").json()
    assert still["notes"] == "alice secret note"
    assert alice.get(f"/api/v1/resumes/{rid}").json()["label"] == "A"
    assert alice.get("/api/v1/applications").json()["total"] == 1


def test_export_contains_only_own_data(client: TestClient, synced, make_user) -> None:  # type: ignore[no-untyped-def]
    alice, bob = make_user("alice@example.com"), make_user("bob@example.com")
    _setup_alice(alice, synced)
    mine = alice.get("/api/v1/account/export").json()
    assert mine["account"]["email"] == "alice@example.com"
    assert len(mine["applications"]) == 1 and len(mine["resumes"]) == 1
    assert "stored_filename" not in mine["resumes"][0]
    theirs = bob.get("/api/v1/account/export").json()
    assert theirs["applications"] == [] and theirs["resumes"] == [] and theirs["documents"] == []


def test_orm_scoping_blocks_queries_and_cross_user_writes(client: TestClient, synced, make_user, db) -> None:  # type: ignore[no-untyped-def]
    import pytest

    from app.core.tenancy import TenantViolationError
    from app.database.session import SessionLocal

    alice, bob = make_user("alice@example.com"), make_user("bob@example.com")
    _setup_alice(alice, synced)
    bob.put("/api/v1/profile", json={"full_name": "Bob"})
    alice_pid = db.scalar(select(Resume.profile_id))
    from app.models import CandidateProfile

    bob_pid = db.scalar(select(CandidateProfile.id).where(CandidateProfile.full_name == "Bob"))
    with tenant_scope(bob_pid):
        s = SessionLocal()
        try:
            assert s.scalars(select(Resume)).all() == []
            assert s.scalars(select(Notification)).all() == []
            assert s.get(CandidateProfile, alice_pid) is None
            s.add(Notification(profile_id=alice_pid, kind="info", title="spoof"))
            with pytest.raises(TenantViolationError):
                s.flush()
        finally:
            s.rollback()
            s.close()


def test_requests_without_sign_in_are_rejected(anon_client: TestClient) -> None:
    for method, path in [
        ("get", "/api/v1/profile"),
        ("get", "/api/v1/jobs"),
        ("get", "/api/v1/applications"),
        ("get", "/api/v1/resumes"),
        ("get", "/api/v1/settings"),
        ("get", "/api/v1/notifications"),
        ("post", "/api/v1/automation/execute"),
        ("get", "/api/v1/auth/me"),
        ("get", "/api/v1/admin/users"),
    ]:
        r = getattr(anon_client, method)(path)
        assert r.status_code == 401, (path, r.status_code)
        assert r.json()["error"]["code"] == "not_authenticated"
