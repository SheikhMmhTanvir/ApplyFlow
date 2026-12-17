from __future__ import annotations

import json

import httpx
import pytest
import respx

from app.integrations.base import PoliteHttpClient, SourceConfigError, SourceFetchError
from app.integrations.registry import build_adapter
from app.models.enums import EmploymentType, ExperienceLevel, RemoteType


def http() -> PoliteHttpClient:
    return PoliteHttpClient(min_interval=0, backoff_base=0.01, max_retries=2)


@respx.mock
async def test_greenhouse_parses_and_normalizes() -> None:
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 101,
                        "title": "Software Engineer Intern",
                        "location": {"name": "Remote - Bangladesh"},
                        "content": "&lt;p&gt;Requirements:&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Python and Django&lt;/li&gt;&lt;/ul&gt;"
                        "&lt;p&gt;Nice to have: Docker&lt;/p&gt;",
                        "absolute_url": "https://boards.greenhouse.io/acme/jobs/101",
                        "updated_at": "2026-11-01T10:00:00-04:00",
                    },
                    {"title": "broken"},
                ],
                "meta": {"total": 2},
            },
        )
    )
    async with http() as h:
        result = await build_adapter("greenhouse", {"board_token": "acme", "company_name": "Acme"}, h).fetch()
    assert len(result.jobs) == 1 and len(result.parse_errors) == 1
    job = result.jobs[0]
    assert job.external_id == "101" and job.company == "Acme"
    assert job.remote_type == RemoteType.REMOTE
    assert job.employment_type == EmploymentType.INTERNSHIP and job.experience_level == ExperienceLevel.INTERNSHIP
    assert "Python and Django" in job.description and "<p>" not in job.description
    assert job.posted_at is not None and job.posted_at.utcoffset().total_seconds() == 0


@respx.mock
async def test_lever_paginates() -> None:
    def posting(i: int) -> dict:
        return {
            "id": f"p{i}",
            "text": f"Backend Engineer {i}",
            "categories": {"location": "Dhaka", "commitment": "Full-time"},
            "descriptionPlain": "Python, FastAPI. 2+ years of experience",
            "lists": [{"text": "Requirements", "content": "<li>SQL</li>"}],
            "hostedUrl": f"https://jobs.lever.co/acme/p{i}",
            "applyUrl": f"https://jobs.lever.co/acme/p{i}/apply",
            "createdAt": 1763000000000,
            "workplaceType": "hybrid",
            "salaryRange": {"min": 30000, "max": 40000, "currency": "BDT", "interval": "per-month-salary"},
        }

    route = respx.get("https://api.lever.co/v0/postings/acme")
    route.side_effect = [httpx.Response(200, json=[posting(1), posting(2)]), httpx.Response(200, json=[posting(3)])]
    async with http() as h:
        result = await build_adapter("lever", {"site": "acme", "page_size": 2}, h).fetch()
    assert result.pages_fetched == 2 and [j.external_id for j in result.jobs] == ["p1", "p2", "p3"]
    assert route.calls[1].request.url.params["skip"] == "2"
    j = result.jobs[0]
    assert j.remote_type == RemoteType.HYBRID and j.employment_type == EmploymentType.FULL_TIME
    assert (j.salary_min, j.salary_max, j.salary_currency, j.salary_period) == (30000, 40000, "BDT", "month")
    assert j.required_years == 2 and "SQL" in j.description


@respx.mock
async def test_ashby_and_remotive() -> None:
    respx.get("https://api.ashbyhq.com/posting-api/job-board/acme").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": "a1",
                        "title": "AI/ML Engineer Intern",
                        "location": "Remote",
                        "isRemote": True,
                        "isListed": True,
                        "employmentType": "Intern",
                        "descriptionPlain": "PyTorch",
                        "jobUrl": "https://jobs.ashbyhq.com/acme/a1",
                        "publishedAt": "2026-11-20T00:00:00Z",
                    },
                    {"id": "a2", "title": "Hidden", "isListed": False},
                ]
            },
        )
    )
    respx.get("https://remotive.com/api/remote-jobs").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 7,
                        "url": "https://remotive.com/remote-jobs/7",
                        "title": "Python Developer",
                        "company_name": "R Co",
                        "job_type": "full_time",
                        "publication_date": "2026-11-21T10:00:00",
                        "candidate_required_location": "Worldwide",
                        "salary": "$40k - $50k",
                        "description": "<p>FastAPI</p>",
                    }
                ]
            },
        )
    )
    async with http() as h:
        ashby = await build_adapter("ashby", {"board_name": "acme"}, h).fetch()
        remotive = await build_adapter("remotive", {"search": "python"}, h).fetch()
    assert [j.external_id for j in ashby.jobs] == ["a1"]
    assert ashby.jobs[0].employment_type == EmploymentType.INTERNSHIP and ashby.jobs[0].remote_type == RemoteType.REMOTE
    r = remotive.jobs[0]
    assert r.location == "Remote (Worldwide)" and r.salary_min == 40000 and r.remote_type == RemoteType.REMOTE


@respx.mock
async def test_rss_feed() -> None:
    feed = """<?xml version="1.0"?><rss version="2.0"><channel><title>Jobs</title>
      <item><title>Acme Ltd: Junior Python Developer</title><link>https://example.org/j/1</link><guid>g1</guid>
        <description>&lt;p&gt;Python, SQL&lt;/p&gt;</description><pubDate>Mon, 23 Nov 2026 10:00:00 +0000</pubDate></item>
      <item><title>Beta: Accountant</title><link>https://example.org/j/2</link><guid>g2</guid><description>Excel</description></item>
    </channel></rss>"""
    respx.get("https://example.org/feed.rss").mock(return_value=httpx.Response(200, text=feed))
    async with http() as h:
        result = await build_adapter(
            "rss", {"url": "https://example.org/feed.rss", "company_from_title": True, "include_keywords": ["python"]}, h
        ).fetch()
    assert len(result.jobs) == 1 and result.skipped == ["Accountant"]
    job = result.jobs[0]
    assert (job.company, job.title, job.external_id) == ("Acme Ltd", "Junior Python Developer", "g1")
    assert job.experience_level == ExperienceLevel.JUNIOR and job.posted_at.year == 2026


@respx.mock
async def test_json_api_page_pagination_and_field_map() -> None:
    route = respx.get("https://careers.example.com/api/jobs")
    route.side_effect = [
        httpx.Response(
            200,
            json={
                "data": {
                    "jobs": [
                        {"ref": 1, "name": "Dev 1", "loc": {"name": "Dhaka"}, "body": "Python"},
                        {"ref": 2, "name": "Dev 2", "loc": {"name": "Remote"}, "body": "Django"},
                    ]
                }
            },
        ),
        httpx.Response(200, json={"data": {"jobs": [{"ref": 3, "name": "Dev 3", "loc": {"name": "Chattogram"}, "body": "SQL"}]}}),
    ]
    cfg = {
        "url": "https://careers.example.com/api/jobs",
        "items_path": "data.jobs",
        "company_name": "Example",
        "fields": {"external_id": "ref", "title": "name", "location": "loc", "description": "body", "apply_url": "url"},
        "pagination": {"type": "page", "page_size": 2},
    }
    async with http() as h:
        result = await build_adapter("json_api", cfg, h).fetch()
    assert [j.external_id for j in result.jobs] == ["1", "2", "3"] and result.pages_fetched == 2
    assert route.calls[1].request.url.params["page"] == "2"
    assert result.jobs[1].remote_type == RemoteType.REMOTE


@respx.mock
async def test_json_api_refuses_cross_host_next_link() -> None:
    respx.get("https://careers.example.com/api").mock(
        return_value=httpx.Response(200, json={"items": [{"id": 1, "title": "A"}], "next": "https://evil.example/steal"})
    )
    cfg = {"url": "https://careers.example.com/api", "items_path": "items", "pagination": {"type": "next_url"}}
    async with http() as h:
        with pytest.raises(SourceFetchError):
            await build_adapter("json_api", cfg, h).fetch()


@respx.mock
async def test_career_page_jsonld_and_robots() -> None:
    posting = {
        "@context": "https://schema.org",
        "@type": "JobPosting",
        "title": "Python Developer Intern",
        "description": "<p>Python, FastAPI</p>",
        "datePosted": "2026-11-20",
        "validThrough": "2026-12-20T00:00:00Z",
        "employmentType": "INTERN",
        "hiringOrganization": {"@type": "Organization", "name": "PageCo"},
        "jobLocation": {"@type": "Place", "address": {"addressLocality": "Chattogram", "addressCountry": "BD"}},
        "baseSalary": {"currency": "BDT", "value": {"minValue": 15000, "maxValue": 20000, "unitText": "MONTH"}},
        "identifier": {"value": "PC-1"},
    }
    html = f'<html><script type="application/ld+json">{json.dumps({"@graph": [posting]})}</script></html>'
    respx.get("https://pageco.example/robots.txt").mock(return_value=httpx.Response(200, text="User-agent: *\nDisallow: /private\n"))
    respx.get("https://pageco.example/careers").mock(return_value=httpx.Response(200, text=html))
    private = respx.get("https://pageco.example/private/jobs")
    async with http() as h:
        result = await build_adapter(
            "career_page", {"urls": ["https://pageco.example/careers", "https://pageco.example/private/jobs"]}, h
        ).fetch()
    assert not private.called  # robots.txt honoured
    assert result.skipped and "robots.txt" in result.skipped[0]
    job = result.jobs[0]
    assert (job.external_id, job.company, job.location) == ("PC-1", "PageCo", "Chattogram, BD")
    assert job.employment_type == EmploymentType.INTERNSHIP and job.salary_min == 15000 and job.deadline is not None


@respx.mock
async def test_retries_transient_errors_and_honours_retry_after() -> None:
    route = respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs")
    route.side_effect = [httpx.Response(503), httpx.Response(429, headers={"Retry-After": "0"}), httpx.Response(200, json={"jobs": []})]
    async with http() as h:
        result = await build_adapter("greenhouse", {"board_token": "acme"}, h).fetch()
    assert route.call_count == 3 and result.jobs == []


@respx.mock
async def test_gives_up_after_max_retries_and_does_not_retry_404() -> None:
    respx.get("https://boards-api.greenhouse.io/v1/boards/down/jobs").mock(return_value=httpx.Response(502))
    nf = respx.get("https://boards-api.greenhouse.io/v1/boards/missing/jobs").mock(return_value=httpx.Response(404))
    respx.get("https://boards-api.greenhouse.io/v1/boards/slow/jobs").mock(side_effect=httpx.ReadTimeout("t"))
    async with http() as h:
        with pytest.raises(SourceFetchError, match="502"):
            await build_adapter("greenhouse", {"board_token": "down"}, h).fetch()
        with pytest.raises(SourceFetchError, match="404"):
            await build_adapter("greenhouse", {"board_token": "missing"}, h).fetch()
        with pytest.raises(SourceFetchError, match="Network error"):
            await build_adapter("greenhouse", {"board_token": "slow"}, h).fetch()
    assert nf.call_count == 1


async def test_invalid_config_rejected() -> None:
    async with http() as h:
        with pytest.raises(SourceConfigError):
            build_adapter("greenhouse", {"board_token": "../etc"}, h)
        with pytest.raises(SourceConfigError):
            build_adapter("rss", {"url": "ftp://x"}, h)


@respx.mock
async def test_workable_parses_jobs() -> None:
    respx.get("https://apply.workable.com/api/v1/widget/accounts/dhakasoft").mock(
        return_value=httpx.Response(
            200,
            json={
                "name": "Dhaka Soft",
                "jobs": [
                    {
                        "title": "Junior Backend Engineer",
                        "shortcode": "AB12CD",
                        "code": "",
                        "employment_type": "Full-time",
                        "telecommuting": False,
                        "url": "https://apply.workable.com/j/AB12CD",
                        "application_url": "https://apply.workable.com/j/AB12CD/apply",
                        "published_on": "2026-12-01",
                        "country": "Bangladesh",
                        "city": "Dhaka",
                        "state": "",
                        "locations": [{"country": "Bangladesh", "city": "Dhaka", "region": "Dhaka Division", "hidden": False}],
                        "description": "<p>Python, Django and PostgreSQL. 1+ years of experience.</p>",
                    },
                    {
                        "title": "Remote React Developer",
                        "shortcode": "EF34GH",
                        "telecommuting": True,
                        "url": "https://apply.workable.com/j/EF34GH",
                        "locations": [],
                        "country": "Bangladesh",
                    },
                    {"shortcode": "BROKEN"},
                ],
            },
        )
    )
    async with http() as h:
        result = await build_adapter("workable", {"account": "dhakasoft"}, h).fetch()
    assert [j.external_id for j in result.jobs] == ["AB12CD", "EF34GH"] and len(result.parse_errors) == 1
    first, second = result.jobs
    assert first.company == "Dhaka Soft" and first.location == "Dhaka, Dhaka Division, Bangladesh"
    assert first.apply_url.endswith("/AB12CD/apply") and first.employment_type == EmploymentType.FULL_TIME
    assert "Django" in first.description and "<p>" not in first.description and first.posted_at is not None
    assert second.remote_type == RemoteType.REMOTE and second.location == "Bangladesh" and second.apply_url.endswith("/EF34GH")


@respx.mock
async def test_smartrecruiters_paginates_and_fetches_details() -> None:
    base = "https://api.smartrecruiters.com/v1/companies/PolygonTechnology/postings"

    def posting(i: int) -> dict:
        return {
            "id": f"74{i}",
            "name": f"Software Engineer (Golang) {i}",
            "releasedDate": "2026-12-10T08:00:00.000Z",
            "company": {"identifier": "PolygonTechnology", "name": "Polygon Technology"},
            "location": {"city": "Dhaka", "country": "bd", "remote": i == 3, "fullLocation": "Dhaka, Dhaka Division, Bangladesh"},
            "typeOfEmployment": {"id": "permanent", "label": "Full-time"},
            "department": {"label": "Engineering"},
        }

    pages = respx.get(base)
    pages.side_effect = [
        httpx.Response(200, json={"offset": 0, "limit": 2, "totalFound": 3, "content": [posting(1), posting(2)]}),
        httpx.Response(200, json={"offset": 2, "limit": 2, "totalFound": 3, "content": [posting(3)]}),
    ]
    respx.get(f"{base}/741").mock(
        return_value=httpx.Response(
            200,
            json={
                "postingUrl": "https://jobs.smartrecruiters.com/PolygonTechnology/741-software-engineer",
                "applyUrl": "https://jobs.smartrecruiters.com/PolygonTechnology/741-software-engineer?oga=true",
                "jobAd": {
                    "sections": {
                        "jobDescription": {"title": "Job Description", "text": "<p>Build services in Go.</p>"},
                        "qualifications": {
                            "title": "Qualifications",
                            "text": "<ul><li>2+ years of experience with Go and Kubernetes</li></ul>",
                        },
                    }
                },
            },
        )
    )
    async with http() as h:
        result = await build_adapter("smartrecruiters", {"company": "PolygonTechnology", "page_size": 2, "max_details": 1}, h).fetch()
    assert result.pages_fetched == 2 and [j.external_id for j in result.jobs] == ["741", "742", "743"]
    assert pages.calls[1].request.url.params["offset"] == "2"
    first = result.jobs[0]
    assert first.company == "Polygon Technology" and first.location == "Dhaka, Dhaka Division, Bangladesh"
    assert first.apply_url.endswith("?oga=true") and "Kubernetes" in first.description and first.required_years == 2
    assert first.employment_type == EmploymentType.FULL_TIME
    # Beyond max_details: no detail call, falls back to the public job URL.
    assert result.jobs[1].apply_url == "https://jobs.smartrecruiters.com/PolygonTechnology/742" and result.jobs[1].description == ""
    assert result.jobs[2].remote_type == RemoteType.REMOTE


async def test_new_board_configs_are_validated() -> None:
    async with http() as h:
        with pytest.raises(SourceConfigError):
            build_adapter("workable", {"account": "bad/slug"}, h)
        with pytest.raises(SourceConfigError):
            build_adapter("smartrecruiters", {"company": "../x"}, h)
