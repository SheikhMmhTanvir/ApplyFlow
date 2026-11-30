"""Remotive public remote-jobs API adapter.

GET https://remotive.com/api/remote-jobs
Remotive asks API users to call it at most a few times per day and to link back to the original
posting (we keep the Remotive URL as the apply URL). Keep the sync interval >= 6 hours.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.integrations.base import (
    FetchResult,
    SourceAdapter,
    SourceFetchError,
    build_normalized_job,
)
from app.services.normalization import clean_whitespace, html_to_text, parse_datetime

_SLUG = r"^[A-Za-z0-9._-]{1,100}$"


class RemotiveConfig(BaseModel):
    category: str = Field(default="software-dev", pattern=r"^[a-z0-9-]{1,50}$")
    search: str = Field(default="", max_length=100)
    limit: int = Field(default=100, ge=1, le=500)

    @field_validator("search")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class RemotiveAdapter(SourceAdapter):
    source_type = "remotive"
    config_model = RemotiveConfig
    description = "Remotive public remote-jobs API (remotive.com/api). Limit calls to a few per day."

    async def fetch(self) -> FetchResult:
        cfg: RemotiveConfig = self.config
        params: dict[str, Any] = {"category": cfg.category, "limit": cfg.limit}
        if cfg.search:
            params["search"] = cfg.search
        data = await self.http.get_json("https://remotive.com/api/remote-jobs", params=params)
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceFetchError("Unexpected Remotive response shape")
        result = FetchResult(pages_fetched=1)
        for item in data["jobs"]:
            try:
                location = clean_whitespace(item.get("candidate_required_location") or "Remote")
                if "remote" not in location.lower():
                    location = f"Remote ({location})"
                result.jobs.append(
                    build_normalized_job(
                        external_id=str(item["id"]),
                        title=item["title"],
                        company=item.get("company_name", ""),
                        location=location,
                        description=html_to_text(item.get("description", ""))
                        + (f"\n\nSalary: {item['salary']}" if item.get("salary") else ""),
                        apply_url=item.get("url", ""),
                        posted_at=parse_datetime(item.get("publication_date")),
                        employment_hint=(item.get("job_type") or "").replace("_", "-"),
                        remote_hint="remote",
                        raw={"id": item.get("id"), "category": item.get("category")},
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                result.parse_errors.append(f"remotive job {item.get('id', '?')}: {exc}")
        return result
