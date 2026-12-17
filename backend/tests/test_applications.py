from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta

import docx
from sqlalchemy import select

from app.models import Job, Reminder
from app.services.notification_service import process_due_reminders


def make_app(client, synced, ext="demo-002"):  # type: ignore[no-untyped-def]
    job = next(j for j in synced if j["external_id"] == ext)
    r = client.post("/api/v1/applications", json={"job_id": job["id"]})
    assert r.status_code == 201, r.text
    return r.json()


def test_create_and_prevent_duplicates(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced)
    assert app["status"] == "saved" and app["events"][0]["event_type"] == "created"
    again = client.post("/api/v1/applications", json={"job_id": app["job_id"]})
    assert again.status_code == 409 and again.json()["error"]["details"]["application_id"] == app["id"]
    job = client.get(f"/api/v1/jobs/{app['job_id']}").json()
    assert job["application_id"] == app["id"]
    r = client.post("/api/v1/applications", json={"job_id": app["job_id"], "status": "applied"})
    assert r.status_code in (409, 422)


def test_duplicate_job_from_other_source_maps_to_same_application(client, profile, synced, db) -> None:  # type: ignore[no-untyped-def]
    original = db.get(Job, __import__("uuid").UUID(synced[0]["id"]))
    from app.models import JobSource
    from app.models.enums import SourceType

    src = JobSource(name="Other", source_type=SourceType.RSS, config={"url": "https://x.example/f"})
    db.add(src)
    db.flush()
    dup = Job(
        source_id=src.id,
        external_id="z",
        title=original.title,
        company=original.company,
        location=original.location,
        duplicate_of_id=original.id,
    )
    db.add(dup)
    db.commit()
    assert client.post("/api/v1/applications", json={"job_id": str(original.id)}).status_code == 201
    assert client.post("/api/v1/applications", json={"job_id": str(dup.id)}).status_code == 409


def test_status_history_notes_and_rules(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced)
    url = f"/api/v1/applications/{app['id']}"
    r = client.patch(url, json={"status": "interested", "note": "Looks great"})
    assert r.json()["status"] == "interested" and "Looks great" in r.json()["notes"]
    r = client.patch(url, json={"status": "applied"})
    assert r.json()["applied_at"] is not None and r.json()["submission_method"] == "manual"
    interview = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    r = client.patch(url, json={"status": "interview", "interview_dates": [interview]})
    body = r.json()
    types = [e["event_type"] for e in body["events"]]
    assert types.count("status_changed") == 3 and "note_added" in types and "interview_scheduled" in types
    back = client.patch(url, json={"status": "saved"})
    assert back.status_code == 422  # history can't be rewritten once submitted
    listed = client.get("/api/v1/applications", params={"status": "interview"}).json()
    assert listed["total"] == 1


def test_reminders_and_notifications(client, profile, synced, db) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced)
    soon = datetime.now(UTC) + timedelta(hours=1)
    client.patch(
        f"/api/v1/applications/{app['id']}",
        json={"deadline": soon.isoformat(), "next_follow_up_at": (datetime.now(UTC) - timedelta(minutes=1)).isoformat()},
    )
    keys = {r.dedupe_key.split(":")[0] for r in db.scalars(select(Reminder)).all()}
    assert {"deadline", "followup"} <= keys
    assert process_due_reminders(db) == 2
    assert process_due_reminders(db) == 0  # not delivered twice
    notes = client.get("/api/v1/notifications").json()
    kinds = {n["kind"] for n in notes["items"]}
    assert {"deadline", "follow_up"} <= kinds
    nid = notes["items"][0]["id"]
    assert client.patch(f"/api/v1/notifications/{nid}/read", json={"read": True}).json()["read_at"] is not None
    assert client.post("/api/v1/notifications/read-all").json()["updated"] >= 1
    assert client.get("/api/v1/notifications", params={"unread_only": True}).json()["total"] == 0


def test_documents_are_grounded_downloadable_and_approvable(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced, "demo-005")  # Django role that also asks for Redis, Celery, Docker...
    r = client.post(f"/api/v1/applications/{app['id']}/tailor-resume")
    assert r.status_code == 201, r.text
    resume = r.json()
    c = resume["content"]
    assert set(c["skills"]) == set(profile["skills"])  # nothing added, nothing invented
    assert c["highlighted_skills"][0] in ("Python", "Django")
    assert c["experience"][0]["highlights"][0].startswith("Built REST APIs")  # relevant bullet moved first
    assert c["education"] == [] or all("3.62/4.00" in (e.get("grade") or "3.62/4.00") for e in c["education"])
    assert any("Not added" in n and "Redis" in n for n in c["tailoring_notes"])
    letters = {}
    for tone in ("professional", "concise", "technical", "internship"):
        r = client.post(f"/api/v1/applications/{app['id']}/cover-letter", json={"tone": tone})
        assert r.status_code == 201
        letters[tone] = r.json()
        assert "Redis" not in r.json()["content"]["text"] and "Celery" not in r.json()["content"]["text"]
        assert "Meghna Commerce" in r.json()["content"]["text"]
    assert len({v["content"]["text"] for v in letters.values()}) == 4
    assert letters["internship"]["version"] == 4
    r = client.post(f"/api/v1/applications/{app['id']}/prepare-answers", json={"questions": None})
    items = r.json()["content"]["items"]
    assert len(items) == 7
    join = next(i for i in items if "join" in i["question"])
    assert join["answer"] == "I can join immediately."
    # downloads
    for fmt, magic in (("pdf", b"%PDF"), ("docx", b"PK"), ("txt", b"Test Candidate")):
        d = client.get(f"/api/v1/documents/{resume['id']}/download", params={"format": fmt})
        assert d.status_code == 200 and d.content.startswith(magic)
    text = "\n".join(
        p.text
        for p in docx.Document(
            io.BytesIO(client.get(f"/api/v1/documents/{letters['professional']['id']}/download", params={"format": "docx"}).content)
        ).paragraphs
    )
    assert "Dear Hiring Team" in text
    # edit + approve -> ready to apply
    edited = client.patch(f"/api/v1/documents/{letters['concise']['id']}", json={"content": {"text": "Edited by me"}}).json()
    assert edited["edited_by_user"] is True and edited["status"] == "draft"
    client.patch(f"/api/v1/documents/{resume['id']}", json={"approve": True})
    client.patch(f"/api/v1/documents/{letters['concise']['id']}", json={"approve": True})
    detail = client.get(f"/api/v1/applications/{app['id']}").json()
    assert detail["status"] == "ready_to_apply"
    assert client.patch(f"/api/v1/documents/{resume['id']}", json={"content": {"wrong": 1}}).status_code == 200
    assert client.patch(f"/api/v1/documents/{letters['concise']['id']}", json={"content": {"wrong": 1}}).status_code == 422


def test_generation_requires_verified_profile(client, synced) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced)
    r = client.post(f"/api/v1/applications/{app['id']}/prepare", json={})
    assert r.status_code == 422 and "profile" in r.json()["error"]["message"].lower()


def test_prepare_all(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced)
    r = client.post(f"/api/v1/applications/{app['id']}/prepare", json={"tone": "technical"})
    assert r.status_code == 200 and set(r.json()) == {"tailored_resume_id", "cover_letter_id", "answers_id"}
    assert client.get(f"/api/v1/applications/{app['id']}").json()["status"] == "preparing"


def test_submission_safety(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced)
    url = f"/api/v1/applications/{app['id']}/submit"
    r = client.post(url, json={"mode": "manual_confirmation", "confirm": False})
    assert r.status_code == 403  # no consent -> nothing recorded
    r = client.post(url, json={"mode": "api", "confirm": True})
    assert r.status_code == 403 and r.json()["error"]["details"]["fallback"] == "manual"
    r = client.post(url, json={"mode": "browser", "confirm": True})
    assert r.status_code == 403 and "disabled" in r.json()["error"]["message"]
    r = client.post(f"/api/v1/applications/{app['id']}/autofill")
    assert r.status_code == 403
    assert client.get(f"/api/v1/applications/{app['id']}").json()["applied_at"] is None
    r = client.post(url, json={"mode": "manual_confirmation", "confirm": True, "reference": "Confirmation email #123"})
    assert r.status_code == 200 and r.json()["application"]["submission_confirmed"] is True
    again = client.post(url, json={"mode": "manual_confirmation", "confirm": True})
    assert again.status_code == 409  # never apply twice
    runs = client.get("/api/v1/automation/runs").json()
    assert runs[0]["kind"] == "submit" and runs[0]["status"] == "success"


def test_unsave_removes_application_and_allows_saving_again(client, profile, synced, db) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced)
    soon = datetime.now(UTC) + timedelta(days=2)
    client.patch(f"/api/v1/applications/{app['id']}", json={"deadline": soon.isoformat(), "note": "remember this"})
    assert db.scalars(select(Reminder)).all()
    r = client.delete(f"/api/v1/applications/{app['id']}")
    assert r.status_code == 204
    assert client.get(f"/api/v1/applications/{app['id']}").status_code == 404
    db.expire_all()
    assert db.scalars(select(Reminder)).all() == []  # reminders go with it
    job = client.get(f"/api/v1/jobs/{app['job_id']}").json()
    assert job["application_id"] is None and job["application_status"] is None
    assert client.get("/api/v1/applications").json()["total"] == 0
    # the job can be saved again afterwards
    again = client.post("/api/v1/applications", json={"job_id": app["job_id"]})
    assert again.status_code == 201
    assert client.delete(f"/api/v1/applications/{app['id']}").status_code == 404


def test_submitted_application_cannot_be_deleted(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    app = make_app(client, synced)
    client.post(f"/api/v1/applications/{app['id']}/submit", json={"mode": "manual_confirmation", "confirm": True})
    r = client.delete(f"/api/v1/applications/{app['id']}")
    assert r.status_code == 409 and "Withdrawn" in r.json()["error"]["message"]
    assert client.get(f"/api/v1/applications/{app['id']}").status_code == 200
