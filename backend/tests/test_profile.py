from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import PROFILE


def test_new_profile_is_empty_not_fabricated(client: TestClient) -> None:
    p = client.get("/api/v1/profile").json()
    # only the sign-up email is pre-filled; nothing is invented
    assert p["full_name"] == "" and p["email"] == "owner@example.com" and p["skills"] == [] and p["experience"] == []
    assert p["cgpa"] == ""


def test_update_profile_and_canonical_skills(client: TestClient) -> None:
    r = client.put("/api/v1/profile", json=PROFILE)
    assert r.status_code == 200
    p = r.json()
    assert p["full_name"] == "Test Candidate"
    assert p["cgpa"] == "3.62/4.00"  # preserved exactly
    assert "Python" in p["skills"] and "python" not in p["skills"]
    assert p["completeness"] > 80
    # partial update keeps other fields
    r = client.put("/api/v1/profile", json={"phone": "+8801811111111", "skills": ["Python", "Docker"]})
    p = r.json()
    assert p["phone"] == "+8801811111111" and p["full_name"] == "Test Candidate"
    assert p["skills"] == ["Python", "Docker"]


def test_profile_validation(client: TestClient) -> None:
    for bad in (
        {"email": "nope"},
        {"github_url": "javascript:alert(1)"},
        {"cgpa": "excellent"},
        {"experience": [{"title": "x", "start_date": "June"}]},
        {"remote_preference": "mars"},
    ):
        r = client.put("/api/v1/profile", json=bad)
        assert r.status_code == 422, bad
        assert r.json()["error"]["code"] == "validation_error"


def test_saving_profile_scores_jobs_for_a_new_user(synced, make_user) -> None:  # type: ignore[no-untyped-def]
    # Regression: users who signed up after the last sync saw "n/a" everywhere until they pressed "Re-score".
    bob = make_user("bob-scores@example.com")
    assert all(j["match"] is None for j in bob.get("/api/v1/jobs", params={"page_size": 100}).json()["items"])
    assert bob.put("/api/v1/profile", json={"full_name": "Bob"}).status_code == 200
    assert all(j["match"] is None for j in bob.get("/api/v1/jobs", params={"page_size": 100}).json()["items"])  # nothing to score with yet
    assert bob.put("/api/v1/profile", json={"skills": ["Python", "SQL"]}).status_code == 200
    jobs = bob.get("/api/v1/jobs", params={"page_size": 100}).json()["items"]
    assert jobs and all(j["match"] is not None for j in jobs)
    assert bob.get("/api/v1/matches").json()["total"] == len(jobs)
    assert bob.get("/api/v1/notifications").json()["total"] == 0  # no burst of "new match" notifications


def test_completeness_starts_at_zero_and_counts_real_entries(client: TestClient) -> None:
    # the sign-up email is filled automatically, so it must not count as progress
    assert client.get("/api/v1/profile").json()["completeness"] == 0
    p = client.put("/api/v1/profile", json={"full_name": "A B", "education": [{"institution": "BUET"}]}).json()
    assert p["completeness"] == 18  # 2 of 11
    # blank list entries don't count
    p = client.put("/api/v1/profile", json={"projects": [{"name": "  "}]}).json()
    assert p["completeness"] == 18


def test_applying_a_resume_rescores_in_the_background(synced, make_user) -> None:  # type: ignore[no-untyped-def]
    # Regression: "Apply resume to profile" re-scored the whole catalog inside the request,
    # which on the live site ran past the proxy timeout and the button spun forever.
    from tests.conftest import RESUME_TEXT, make_pdf

    carol = make_user("carol-resume@example.com")
    r = carol.post("/api/v1/resumes/upload", files={"file": ("cv.pdf", make_pdf(RESUME_TEXT), "application/pdf")}, data={"label": ""})
    assert r.status_code == 201, r.text
    result = carol.post(f"/api/v1/resumes/{r.json()['id']}/apply-to-profile", json={"overwrite": True}).json()
    assert result["rescoring"] is True and result["added_skills"]
    jobs = carol.get("/api/v1/jobs", params={"page_size": 100}).json()["items"]
    assert jobs and all(j["match"] is not None for j in jobs)  # the background task ran after the response


def test_background_rescore_runs_once_more_for_a_change_made_meanwhile(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import uuid

    from app.services import job_matching, rescore

    pid = uuid.uuid4()
    calls: list[int] = []

    def fake_match_jobs(db, **kwargs):  # type: ignore[no-untyped-def]
        calls.append(1)
        if len(calls) == 1:
            rescore.rescore_profile(pid)  # a second save arrives while the first run is busy
            assert len(calls) == 1  # ...it does not start a parallel run
        return 0

    monkeypatch.setattr(job_matching, "match_jobs", fake_match_jobs)
    rescore.mark_pending(pid)
    assert rescore.is_rescoring(pid)
    rescore.rescore_profile(pid)
    assert len(calls) == 2 and not rescore.is_rescoring(pid)
