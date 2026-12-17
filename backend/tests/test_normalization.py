from __future__ import annotations

from app.models.enums import EmploymentType, ExperienceLevel, RemoteType
from app.services import normalization as n
from app.services.skill_taxonomy import canonicalize, extract_skills


def test_salary_parsing() -> None:
    assert n.parse_salary("Pay: $50k - $70k per year") == (50000, 70000, "USD", "year")
    assert n.parse_salary("BDT 30,000 - 45,000 / month") == (30000, 45000, "BDT", "month")
    assert n.parse_salary("No salary listed") == (None, None, "", "")


def test_years_and_levels() -> None:
    assert n.parse_required_years("at least 3+ years of professional experience") == 3
    assert n.detect_experience_level("Senior Backend Engineer") == ExperienceLevel.SENIOR
    assert n.detect_experience_level("Backend Developer", required_years=1) == ExperienceLevel.ENTRY
    assert n.detect_experience_level("Software Engineer Intern") == ExperienceLevel.INTERNSHIP


def test_remote_and_employment() -> None:
    assert n.detect_remote_type("Remote - Worldwide") == RemoteType.REMOTE
    assert n.detect_remote_type("Dhaka (Hybrid)") == RemoteType.HYBRID
    assert n.detect_remote_type("Dhaka", description="This is an on-site role") == RemoteType.ONSITE
    assert n.detect_employment_type("Data Intern") == EmploymentType.INTERNSHIP
    assert n.detect_employment_type("Developer", hint="Part-time") == EmploymentType.PART_TIME


def test_html_and_skills() -> None:
    assert n.html_to_text("<p>A</p><ul><li>B</li></ul><script>x()</script>") == "A\n\n- B"
    assert extract_skills("We use Node.js, C++ and JavaScript; the rest is up to you") == ["Node.js", "C++", "JavaScript"]
    assert canonicalize("postgres") == "PostgreSQL" and canonicalize("Haskell") == "Haskell"
    req, pref = n.split_required_preferred("Requirements:\n- Python\nNice to have:\n- Docker")
    assert (req, pref) == (["Python"], ["Docker"])


def test_fingerprint_normalizes() -> None:
    assert n.job_fingerprint("Acme Ltd.", "Backend  Engineer", "Dhaka") == n.job_fingerprint("ACME LTD", "backend engineer", "dhaka")


def test_apply_url_keeps_only_http_links() -> None:
    from app.integrations.base import build_normalized_job

    def url(u: str) -> str:
        return build_normalized_job(external_id="1", title="Dev", company="Acme", apply_url=u).apply_url

    assert url("https://jobs.example.com/1") == "https://jobs.example.com/1"
    assert url("  HTTP://jobs.example.com/2 ") == "HTTP://jobs.example.com/2"
    assert url("javascript:alert(1)") == ""
    assert url(" JavaScript:alert(1)") == ""
    assert url("data:text/html,<script>alert(1)</script>") == ""
    assert url("/relative/path") == ""
