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
