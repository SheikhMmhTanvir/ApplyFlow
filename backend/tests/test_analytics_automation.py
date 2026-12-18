from __future__ import annotations

from sqlalchemy import func, select

from app.models import Application, Job


def test_analytics_reflect_database(client, profile, synced, db) -> None:  # type: ignore[no-untyped-def]
    empty = client.get("/api/v1/analytics/summary").json()
    assert empty["applications_submitted"] == 0 and empty["response_rate"] is None  # no fake rates
    ids = [j["id"] for j in synced[:4]]
    apps = [client.post("/api/v1/applications", json={"job_id": i}).json()["id"] for i in ids]
    for app_id, path in zip(apps, (["applied"], ["applied", "interview"], ["applied", "interview", "rejected"], []), strict=True):
        for status in path:
            assert client.patch(f"/api/v1/applications/{app_id}", json={"status": status}).status_code == 200
    client.post(f"/api/v1/applications/{apps[3]}/cover-letter", json={})
    s = client.get("/api/v1/analytics/summary").json()
    assert s["total_jobs_discovered"] == db.scalar(select(func.count(Job.id))) == 16
    assert s["applications_total"] == db.scalar(select(func.count(Application.id))) == 4
    assert s["applications_submitted"] == 3
    assert s["interviews"] == 2  # the rejected one still counts: it reached the interview stage
    assert s["rejections"] == 1 and s["offers"] == 0
    assert s["applications_prepared"] == 1
    assert s["response_rate"] == round(100 * 2 / 3, 1)
    assert s["interview_conversion_rate"] == round(100 * 2 / 3, 1)
    assert s["by_status"]["preparing"] == 1
    src = client.get("/api/v1/analytics/sources").json()
    assert src[0]["jobs"] == 16 and src[0]["applications"] == 4
    weeks = client.get("/api/v1/analytics/activity", params={"weeks": 4}).json()
    assert len(weeks) == 4 and weeks[-1]["applied"] == 3 and weeks[-1]["created"] == 4 and weeks[-1]["discovered"] == 16


def test_automation_pipeline_levels(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    client.patch("/api/v1/settings", json={"auto_save_threshold": 75})
    r = client.post("/api/v1/automation/execute", json={"level": 2})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "success" and body["saved"] >= 1 and body["prepared"] == body["saved"]
    apps = client.get("/api/v1/applications", params={"page_size": 100}).json()["items"]
    assert len(apps) == body["saved"]
    assert all(a["status"] == "preparing" and a["applied_at"] is None for a in apps)  # nothing submitted
    assert all((a["match_score"] or 0) >= 75 for a in apps)
    # running again does not duplicate applications
    again = client.post("/api/v1/automation/execute", json={"level": 4}).json()
    assert again["saved"] == 0
    run = client.get("/api/v1/automation/runs", params={"kind": "execute"}).json()[0]
    assert any("Level 4" in entry["msg"] for entry in run["log"])
    notes = client.get("/api/v1/notifications").json()
    assert any(n["kind"] == "new_match" for n in notes["items"])


def test_discover_and_match_endpoints(client) -> None:  # type: ignore[no-untyped-def]
    d = client.post("/api/v1/automation/discover").json()
    assert d["status"] == "success" and d["results"][0]["created"] == 16
    m = client.post("/api/v1/automation/match").json()
    assert m["matched"] == 16
    kinds = [r["kind"] for r in client.get("/api/v1/automation/runs").json()]
    assert kinds[:2] == ["match", "discover"]


RAW_DB_ERROR = (
    "IntegrityError: (psycopg.errors.UniqueViolation) duplicate key value violates unique constraint "
    '"uq_job_matches_job_id_profile_id" [SQL: INSERT INTO job_matches ...'
)


def test_users_never_see_internal_errors(client, synced, make_user, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """A failed run shows a plain sentence to users; database errors stay in the server log."""
    from app.services import automation_service
    from app.services.application_service import GENERIC_RUN_ERROR

    alice = make_user("alice@example.com")

    def boom(*_a, **_k):  # type: ignore[no-untyped-def]
        raise RuntimeError(RAW_DB_ERROR)

    monkeypatch.setattr(automation_service, "match_jobs", boom)
    r = alice.post("/api/v1/automation/execute", json={"level": 1})
    assert r.status_code == 200 and r.json()["status"] == "failed"
    run = alice.get("/api/v1/automation/runs").json()[0]
    assert run["error_message"] == GENERIC_RUN_ERROR
    assert "psycopg" not in str(run) and "SQL" not in str(run)
    notes = alice.get("/api/v1/notifications").json()
    assert "psycopg" not in str(notes)


def test_old_raw_errors_are_hidden_from_users_but_not_admins(client, make_user, db) -> None:  # type: ignore[no-untyped-def]
    from sqlalchemy import select

    from app.models import AutomationRun, CandidateProfile, User
    from app.models.enums import AutomationKind, AutomationStatus
    from app.services.application_service import GENERIC_RUN_ERROR

    alice = make_user("alice@example.com")
    for email in ("alice@example.com", "owner@example.com"):
        pid = db.scalars(select(CandidateProfile.id).join(User, User.id == CandidateProfile.user_id).where(User.email == email)).one()
        db.add(
            AutomationRun(
                profile_id=pid,
                kind=AutomationKind.EXECUTE,
                status=AutomationStatus.FAILED,
                trigger="manual",
                error_message=RAW_DB_ERROR,
                log=[{"msg": "Pipeline failed", "error": RAW_DB_ERROR}, {"msg": "Pipeline started"}],
            )
        )
    db.commit()
    user_run = alice.get("/api/v1/automation/runs").json()[0]
    assert user_run["error_message"] == GENERIC_RUN_ERROR
    assert user_run["log"][0]["error"] == GENERIC_RUN_ERROR and user_run["log"][1] == {"msg": "Pipeline started"}
    admin_run = client.get("/api/v1/automation/runs").json()[0]  # first account is admin outside production
    assert "psycopg" in admin_run["error_message"]
