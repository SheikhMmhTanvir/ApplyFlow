from __future__ import annotations

import pytest

from app.models.enums import ExperienceLevel, RemotePreference, RemoteType
from app.services.job_matching import CandidateSnapshot, compute_match, normalize_weights


def cand(**kw) -> CandidateSnapshot:  # type: ignore[no-untyped-def]
    base = dict(
        skills=["Python", "FastAPI", "SQL"],
        preferred_titles=["Python Backend Developer"],
        preferred_locations=["Dhaka", "Chattogram", "Remote"],
        remote_preference=RemotePreference.ANY,
        experience_years=0.5,
        employment_types=["full_time", "internship"],
    )
    base.update(kw)
    return CandidateSnapshot(**base)  # type: ignore[arg-type]


def match(c: CandidateSnapshot, **kw):  # type: ignore[no-untyped-def]
    base = dict(
        title="Python Backend Developer",
        location="Dhaka, Bangladesh",
        remote_type=RemoteType.ONSITE,
        experience_level=ExperienceLevel.JUNIOR,
        required_years=None,
        required_skills=["Python", "FastAPI", "Docker", "SQL"],
        preferred_skills=["AWS", "Python"],
    )
    base.update(kw)
    return compute_match(c, **base)  # type: ignore[arg-type]


def test_formula_is_weighted_45_25_15_15() -> None:
    r = match(cand(), preferred_skills=["AWS"])
    # skills: 3 of 4 required + 0 of 1 preferred (half weight) -> 3 / 4.5
    assert r.skill == pytest.approx(66.7, abs=0.1)
    assert (r.title, r.location, r.experience) == (100.0, 100.0, 100.0)
    expected = 0.45 * (300 / 4.5) + 0.25 * 100 + 0.15 * 100 + 0.15 * 100
    assert r.overall == pytest.approx(round(expected, 1))
    assert r.matched_skills == ["Python", "FastAPI", "SQL"] and r.missing_skills == ["Docker"]
    assert r.missing_preferred == ["AWS"]
    assert "Docker" in r.explanation


def test_scores_are_bounded_0_100() -> None:
    worst = match(
        cand(skills=[], preferred_titles=["Chef"], preferred_locations=["Tokyo"], remote_preference=RemotePreference.ONSITE),
        experience_level=ExperienceLevel.LEAD,
        required_years=10,
        title="Principal Architect",
    )
    best = match(cand(skills=["Python", "FastAPI", "Docker", "SQL", "AWS"]))
    assert 0 <= worst.overall <= 15 and best.overall == 100.0


def test_configurable_weights() -> None:
    r = match(cand(), weights={"skills": 100, "title": 0, "location": 0, "experience": 0}, preferred_skills=[])
    assert r.overall == 75.0
    assert normalize_weights({"skills": -5, "title": "x"})["skills"] == 0.0
    assert normalize_weights({"skills": 0, "title": 0, "location": 0, "experience": 0}) == normalize_weights(None)


def test_no_extracted_skills_is_neutral_and_explained() -> None:
    r = match(cand(), required_skills=[], preferred_skills=[])
    assert r.skill == 50.0 and "no skills could be extracted" in r.explanation


def test_location_rules() -> None:
    assert match(cand(), remote_type=RemoteType.REMOTE, location="Remote").location == 100.0
    assert match(cand(remote_preference=RemotePreference.REMOTE_ONLY), remote_type=RemoteType.ONSITE).location == 10.0
    assert match(cand(), location="Berlin, Germany").location == 0.0
    assert match(cand(), location="Sylhet, Bangladesh").location == 75.0
    assert match(cand(), remote_type=RemoteType.REMOTE, location="Remote (US only)").location == 70.0


def test_experience_gaps() -> None:
    r = match(cand(), required_years=3, experience_level=ExperienceLevel.MID)
    assert r.experience < 50 and any("3+ years" in g for g in r.experience_gaps)
    assert match(cand(), experience_level=ExperienceLevel.INTERNSHIP).experience == 100.0
    r = match(cand(employment_types=["full_time"]), experience_level=ExperienceLevel.INTERNSHIP)
    assert any("internship" in g for g in r.experience_gaps)


def test_title_relevance() -> None:
    c = cand(preferred_titles=["Software Engineer Intern", "Python Backend Developer"])
    assert match(c, title="Software Engineering Intern").title >= 80
    assert match(c, title="Backend Engineer (Python)").title >= 80
    assert match(c, title="Senior Accountant").title < 40


def test_match_api(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    job = next(j for j in synced if j["external_id"] == "demo-002")
    r = client.post(f"/api/v1/jobs/{job['id']}/match", json={"include_ai_explanation": True})
    assert r.status_code == 200
    m = r.json()
    assert 0 <= m["overall_score"] <= 100
    assert "FastAPI" in m["matched_skills"]
    assert client.get(f"/api/v1/matches/{m['id']}").json()["job_id"] == job["id"]
    listed = client.get("/api/v1/matches", params={"min_score": 0, "page_size": 100}).json()
    scores = [x["overall_score"] for x in listed["items"]]
    assert scores == sorted(scores, reverse=True) and listed["total"] == 16


def test_settings_weights_update_rescores(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    r = client.patch("/api/v1/settings", json={"match_weights": {"skills": 100, "title": 0, "location": 0, "experience": 0}})
    assert r.status_code == 200
    items = client.get("/api/v1/matches", params={"page_size": 100}).json()["items"]
    assert all(x["overall_score"] == pytest.approx(x["skill_score"], abs=0.11) for x in items)
    assert client.patch("/api/v1/settings", json={"match_weights": {"bogus": 1}}).status_code == 422


def test_overlapping_match_runs_do_not_fail(client, profile, synced) -> None:  # type: ignore[no-untyped-def]
    """Match and "Run pipeline" can score one user at the same time (seen live as an
    IntegrityError on job_matches). The second run must reuse the row, not crash."""
    import threading
    import time

    from sqlalchemy import delete, select

    from app.database.session import SessionLocal
    from app.models import CandidateProfile, Job, JobMatch
    from tests.conftest import TEST_DATABASE_URL

    if not TEST_DATABASE_URL.startswith("postgresql"):
        pytest.skip("row-level concurrency needs PostgreSQL (set TEST_DATABASE_URL)")

    from app.services.job_matching import match_jobs

    with SessionLocal() as s:
        pid = s.scalars(select(CandidateProfile.id)).first()
        job_id = s.scalars(select(Job.id).where(Job.is_active.is_(True), Job.duplicate_of_id.is_(None))).first()
        s.execute(delete(JobMatch).where(JobMatch.profile_id == pid))
        s.commit()

    # Run A has inserted the row but not committed yet, like a Match run still in progress.
    a = SessionLocal()
    a.add(JobMatch(job_id=job_id, profile_id=pid, overall_score=1, skill_score=1, title_score=1, location_score=1, experience_score=1))
    a.flush()

    errors: list[BaseException] = []

    def run_b() -> None:
        try:
            with SessionLocal() as b:
                match_jobs(b, profile_id=pid)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t = threading.Thread(target=run_b)
    t.start()
    time.sleep(1.0)  # B is now waiting on A's uncommitted row
    a.commit()
    a.close()
    t.join(timeout=60)
    assert not t.is_alive()
    assert errors == []
    with SessionLocal() as s:
        rows = s.scalars(select(JobMatch).where(JobMatch.profile_id == pid, JobMatch.job_id == job_id)).all()
        assert len(rows) == 1
        assert rows[0].overall_score != 1  # B re-scored the row A created


def test_concurrent_new_skill_does_not_fail(client) -> None:  # type: ignore[no-untyped-def]
    """Two syncs adding the same new skill at once (seen live as a UniqueViolation on
    ix_skills_normalized_name) must both succeed with one skill row."""
    import threading
    import time

    from sqlalchemy import select

    from app.database.session import SessionLocal
    from app.models import Skill
    from tests.conftest import TEST_DATABASE_URL

    if not TEST_DATABASE_URL.startswith("postgresql"):
        pytest.skip("row-level concurrency needs PostgreSQL (set TEST_DATABASE_URL)")

    from app.services.skill_service import get_or_create_skills

    a = SessionLocal()
    a.add(Skill(name="Zzzlang", normalized_name="zzzlang", category="other"))
    a.flush()

    errors: list[BaseException] = []
    got: list[str] = []

    def run_b() -> None:
        try:
            with SessionLocal() as b:
                skills = get_or_create_skills(b, ["Zzzlang", "Python"])
                got.extend(s.normalized_name for s in skills)
                b.commit()
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t = threading.Thread(target=run_b)
    t.start()
    time.sleep(1.0)
    a.commit()
    a.close()
    t.join(timeout=60)
    assert errors == []
    assert got == ["zzzlang", "python"]
    with SessionLocal() as s:
        assert len(s.scalars(select(Skill).where(Skill.normalized_name == "zzzlang")).all()) == 1
