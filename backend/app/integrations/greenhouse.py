"""Greenhouse public Job Board API adapter.

GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true
Public, unauthenticated. The endpoint returns every open job in one response, so no pagination is needed.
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


class GreenhouseConfig(BaseModel):
    board_token: str = Field(pattern=_SLUG)
    company_name: str = ""


class GreenhouseAdapter(SourceAdapter):
    source_type = "greenhouse"
    config_model = GreenhouseConfig
    description = "Greenhouse public Job Board API (boards-api.greenhouse.io)"
    BASE_URL = "https://boards-api.greenhouse.io/v1/boards"

    async def fetch(self) -> FetchResult:
        cfg: GreenhouseConfig = self.config
        data = await self.http.get_json(f"{self.BASE_URL}/{cfg.board_token}/jobs", params={"content": "true"})
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceFetchError("Unexpected Greenhouse response shape")
        result = FetchResult(pages_fetched=1)
        for item in data["jobs"]:
            try:
                location = (item.get("location") or {}).get("name", "") if isinstance(item.get("location"), dict) else ""
                offices = ", ".join(o.get("name", "") for o in item.get("offices") or [] if isinstance(o, dict))
                result.jobs.append(
                    build_normalized_job(
                        external_id=str(item["id"]),
                        title=item["title"],
                        company=item.get("company_name") or cfg.company_name or cfg.board_token,
                        location=location or offices,
                        description=html_to_text(item.get("content", "")),
                        apply_url=item.get("absolute_url", ""),
                        posted_at=parse_datetime(item.get("first_published") or item.get("updated_at")),
                        raw={"id": item.get("id"), "updated_at": item.get("updated_at"), "requisition_id": item.get("requisition_id")},
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                result.parse_errors.append(f"greenhouse job {item.get('id', '?')}: {exc}")
        return result
