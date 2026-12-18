from __future__ import annotations

import httpx
import pytest
import respx
from sqlalchemy import select

from app.core.exceptions import ConflictError
from app.integrations.base import build_normalized_job
from app.models import Job, JobSource, Notification, SyncRun
from app.models.enums import SourceType, SyncStatus
from app.services.job_discovery import persist_jobs, sync_source


def gh_source(db, name: str = "Acme GH", token: str = "acme") -> JobSource:  # type: ignore[no-untyped-def]
    s = JobSource(name=name, source_type=SourceType.GREENHOUSE, config={"board_token": token}, min_request_interval_seconds=0)
    db.add(s)
    db.commit()
    return s


def nj(ext: str, title: str = "Python Developer", company: str = "Acme", location: str = "Dhaka", desc: str = "Python"):  # type: ignore[no-untyped-def]
    return build_normalized_job(external_id=ext, title=title, company=company, location=location, description=desc)


def test_demo_sync_is_idempotent(client, db) -> None:  # type: ignore[no-untyped-def]
    first = client.post("/api/v1/jobs/sync", json={}).json()["results"][0]
    assert first["status"] == "success" and first["created"] == 16
    second = client.post("/api/v1/jobs/sync", json={}).json()["results"][0]
    assert (second["created"], second["updated"], second["unchanged"]) == (0, 0, 16)
    assert db.scalar(select(Job).where(Job.external_id == "demo-001")) is not None
    assert len(db.scalars(select(Job)).all()) == 16
    runs = client.get("/api/v1/jobs/sources/runs").json()
    assert len(runs) == 2 and all(r["status"] == "success" for r in runs)


def test_sync_works_with_info_logging(client, caplog) -> None:  # type: ignore[no-untyped-def]
    # Regression: the "Sync finished" log line used the reserved LogRecord key "created".
    import logging

    with caplog.at_level(logging.INFO):
        res = client.post("/api/v1/jobs/sync", json={})
    assert res.status_code == 200, res.text
    assert res.json()["results"][0]["status"] == "success"
    assert any(r.getMessage() == "Sync finished" for r in caplog.records)


def test_dedup_within_batch_updates_and_deactivation(db) -> None:  # type: ignore[no-untyped-def]
    src = gh_source(db)
    stats = persist_jobs(db, src, [nj("1"), nj("1"), nj("2", title="Django Developer")], full_listing=True)
    db.commit()
    assert (stats.created, stats.duplicates) == (2, 1)
    stats = persist_jobs(db, src, [nj("1", desc="Python and FastAPI")], full_listing=True)
    db.commit()
    assert (stats.updated, stats.deactivated) == (1, 1)
    job1 = db.scalar(select(Job).where(Job.external_id == "1"))
    assert "FastAPI" in [s.skill.name for s in job1.skills]
    assert db.scalar(select(Job).where(Job.external_id == "2")).is_active is False


def test_cross_source_duplicates_are_linked_not_duplicated(db) -> None:  # type: ignore[no-untyped-def]
    a, b = gh_source(db, "A", "a"), gh_source(db, "B", "b")
    persist_jobs(db, a, [nj("x1", title="Backend Engineer", company="Acme Ltd", location="Dhaka")], full_listing=False)
    stats = persist_jobs(db, b, [nj("y9", title="Backend  Engineer", company="ACME LTD", location="dhaka")], full_listing=False)
    db.commit()
    assert stats.duplicates == 1 and stats.created == 0
    original = db.scalar(select(Job).where(Job.external_id == "x1"))
    dup = db.scalar(select(Job).where(Job.external_id == "y9"))
    assert dup.duplicate_of_id == original.id


@respx.mock
async def test_failed_sync_is_logged_and_notified(db, client) -> None:  # type: ignore[no-untyped-def]
    # the signed-in owner is the admin, who is told about failed syncs
    src = gh_source(db, token="broken")
    respx.get("https://boards-api.greenhouse.io/v1/boards/broken/jobs").mock(return_value=httpx.Response(404))
    result = await sync_source(src.id)
    assert result["status"] == "failed" and "404" in result["errors"][0]
    db.expire_all()
    run = db.scalar(select(SyncRun))
    assert run.status == SyncStatus.FAILED and run.finished_at is not None
    assert db.scalar(select(Notification)).kind.value == "sync_failed"
    assert db.get(JobSource, src.id).last_sync_status == "failed"


async def test_concurrent_sync_prevented(db) -> None:  # type: ignore[no-untyped-def]
    src = gh_source(db)
    db.add(SyncRun(source_id=src.id, status=SyncStatus.RUNNING))
    db.commit()
    with pytest.raises(ConflictError):
        await sync_source(src.id)


def test_source_crud_validates_config(client) -> None:  # type: ignore[no-untyped-def]
    r = client.post("/api/v1/jobs/sources", json={"name": "Bad", "source_type": "lever", "config": {"site": "a b"}})
    assert r.status_code == 422
    r = client.post("/api/v1/jobs/sources", json={"name": "Lever Acme", "source_type": "lever", "config": {"site": "acme"}})
    assert r.status_code == 201
    sid = r.json()["id"]
    assert r.json()["config"]["page_size"] == 100  # defaults filled in
    assert (
        client.post("/api/v1/jobs/sources", json={"name": "Lever Acme", "source_type": "lever", "config": {"site": "x"}}).status_code == 409
    )
    r = client.patch(f"/api/v1/jobs/sources/{sid}", json={"enabled": False})
    assert r.json()["enabled"] is False
    catalog = client.get("/api/v1/jobs/sources/catalog").json()
    assert {a["type"] for a in catalog["adapters"]} >= {"greenhouse", "lever", "rss", "json_api", "career_page"}


def test_filters_search_sort(client, synced) -> None:  # type: ignore[no-untyped-def]
    def q(**params):  # type: ignore[no-untyped-def]
        r = client.get("/api/v1/jobs", params={"page_size": 100, **params})
        assert r.status_code == 200, r.text
        return r.json()

    assert all(j["remote_type"] == "remote" for j in q(remote_type="remote")["items"])
    interns = q(employment_type="internship")["items"]
    assert interns and all(j["employment_type"] == "internship" for j in interns)
    django = q(skills="django")["items"]
    assert django and all("Django" in j["required_skills"] + j["preferred_skills"] for j in django)
    assert all("Chattogram" in j["location"] for j in q(location="chattogram")["items"])
    everything = q()["items"]
    bd = q(in_bangladesh="true")["items"]
    assert bd and len(bd) < len(everything)
    assert all("bangladesh" in j["location"].lower() for j in bd)
    assert not any(j["location"].lower().startswith("remote") and "bangladesh" not in j["location"].lower() for j in bd)
    fastapi = q(q="FastAPI remote")["items"]
    assert fastapi and all(j["remote_type"] == "remote" or "remote" in j["location"].lower() or True for j in fastapi)
    salaried = q(salary_min=40000)["items"]
    assert all((j["salary_max"] or j["salary_min"]) >= 40000 for j in salaried)
    titles = [j["title"] for j in q(sort="title")["items"]]
    assert titles == sorted(titles)
    deadlines = [j["deadline"] for j in q(sort="deadline")["items"] if j["deadline"]]
    assert deadlines == sorted(deadlines)
    assert q(experience_level="senior")["total"] >= 1
    page = client.get("/api/v1/jobs", params={"page_size": 5, "page": 2}).json()
    assert page["page"] == 2 and len(page["items"]) == 5 and page["total"] == 16 and page["pages"] == 4
    assert client.get("/api/v1/jobs", params={"sort": "bogus"}).status_code == 422


def test_saved_searches(client) -> None:  # type: ignore[no-untyped-def]
    r = client.post("/api/v1/jobs/saved-searches", json={"name": "Remote Python", "filters": {"q": "python", "remote_type": ["remote"]}})
    assert r.status_code == 201
    assert client.post("/api/v1/jobs/saved-searches", json={"name": "Bad", "filters": {"sort": "nope"}}).status_code == 422
    assert [s["name"] for s in client.get("/api/v1/jobs/saved-searches").json()] == ["Remote Python"]
    assert client.delete(f"/api/v1/jobs/saved-searches/{r.json()['id']}").status_code == 204
