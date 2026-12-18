"""Landing page data: real catalog numbers and a teaser of the newest jobs, without demo data."""

from __future__ import annotations

from typing import Any

from app.models import Job, JobSource
from app.models.enums import SourceType


def _add_jobs(db: Any) -> None:
    real = JobSource(name="Greenhouse Acme", source_type=SourceType.GREENHOUSE, config={"board_token": "acme"})
    demo = JobSource(name="Demo", source_type=SourceType.DEMO, config={})
    db.add_all([real, demo])
    db.flush()
    db.add_all(
        [
            Job(source_id=real.id, external_id="1", title="Python Developer", company="Acme", apply_url="https://acme.example/1"),
            Job(source_id=real.id, external_id="2", title="Backend Intern", company="Acme"),
            Job(source_id=real.id, external_id="3", title="Old role", company="Beta", is_active=False),
            Job(source_id=demo.id, external_id="d", title="Demo role", company="Demo Co"),
        ]
    )
    db.commit()


def test_public_stats_and_latest_jobs_skip_demo_and_closed(anon_client, db) -> None:  # type: ignore[no-untyped-def]
    _add_jobs(db)
    stats = anon_client.get("/api/v1/public/stats")
    assert stats.status_code == 200
    assert stats.json() == {"active_jobs": 2, "companies": 1, "new_this_week": 2, "sources": 1}

    latest = anon_client.get("/api/v1/public/latest-jobs").json()["items"]
    assert sorted(j["title"] for j in latest) == ["Backend Intern", "Python Developer"]
    # A teaser only: no apply link, description or ids for signed-out visitors.
    assert all(
        set(j)
        == {"title", "company", "location", "remote_type", "employment_type", "experience_level", "posted_at", "discovered_at", "skills"}
        for j in latest
    )


def test_public_stats_empty_catalog(anon_client) -> None:  # type: ignore[no-untyped-def]
    assert anon_client.get("/api/v1/public/stats").json()["active_jobs"] == 0
    assert anon_client.get("/api/v1/public/latest-jobs").json() == {"items": []}
