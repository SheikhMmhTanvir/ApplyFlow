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
