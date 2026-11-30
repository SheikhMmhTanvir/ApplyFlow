"""Ashby public Job Posting API adapter.

GET https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true
Public, unauthenticated, single response.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.integrations.base import (
    FetchResult,
    SourceAdapter,
    SourceFetchError,
    build_normalized_job,
)
from app.services.normalization import html_to_text, parse_datetime

_SLUG = r"^[A-Za-z0-9._-]{1,100}$"


class AshbyConfig(BaseModel):
    board_name: str = Field(pattern=_SLUG)
    company_name: str = ""


class AshbyAdapter(SourceAdapter):
    source_type = "ashby"
    config_model = AshbyConfig
    description = "Ashby public Job Posting API (api.ashbyhq.com)"

    async def fetch(self) -> FetchResult:
        cfg: AshbyConfig = self.config
        data = await self.http.get_json(
            f"https://api.ashbyhq.com/posting-api/job-board/{cfg.board_name}", params={"includeCompensation": "true"}
        )
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceFetchError("Unexpected Ashby response shape")
        result = FetchResult(pages_fetched=1)
        for item in data["jobs"]:
            if item.get("isListed") is False:
                continue
            try:
                remote_hint = "remote" if item.get("isRemote") else item.get("workplaceType")
                secondary = [s.get("location", "") for s in item.get("secondaryLocations") or [] if isinstance(s, dict)]
                location = ", ".join([item.get("location", "")] + secondary).strip(", ")
                comp = (item.get("compensation") or {}).get("compensationTierSummary") or ""
                description = item.get("descriptionPlain") or html_to_text(item.get("descriptionHtml", ""))
                if comp:
                    description = f"{description}\n\nCompensation: {comp}"
                result.jobs.append(
                    build_normalized_job(
                        external_id=item["id"],
                        title=item["title"],
                        company=cfg.company_name or cfg.board_name,
                        location=location,
                        description=description,
                        apply_url=item.get("applyUrl") or item.get("jobUrl", ""),
                        posted_at=parse_datetime(item.get("publishedAt")),
                        employment_hint={
                            "Intern": "internship",
                            "FullTime": "full-time",
                            "PartTime": "part-time",
                            "Contract": "contract",
                            "Temporary": "temporary",
                        }.get(item.get("employmentType", ""), None),
                        remote_hint=remote_hint,
                        raw={"id": item.get("id"), "department": item.get("department"), "team": item.get("team")},
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                result.parse_errors.append(f"ashby job {item.get('id', '?')}: {exc}")
        return result
