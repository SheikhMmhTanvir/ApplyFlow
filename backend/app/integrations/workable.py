"""Workable public job widget API adapter.

GET https://apply.workable.com/api/v1/widget/accounts/{account}?details=true
Public, unauthenticated, single response with every published job. The account is the
subdomain in apply.workable.com/<account>.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.integrations.base import (
    FetchResult,
    SourceAdapter,
    SourceFetchError,
    build_normalized_job,
)
from app.services.normalization import html_to_text, parse_datetime

_SLUG = r"^[A-Za-z0-9._-]{1,100}$"


class WorkableConfig(BaseModel):
    account: str = Field(pattern=_SLUG, description="Subdomain from apply.workable.com/<account>")
    company_name: str = ""


def _location(item: dict[str, Any]) -> str:
    places = []
    for loc in item.get("locations") or []:
        if isinstance(loc, dict) and not loc.get("hidden"):
            place = ", ".join(p for p in (loc.get("city"), loc.get("region"), loc.get("country")) if p)
            if place and place not in places:
                places.append(place)
    if not places:
        place = ", ".join(p for p in (item.get("city"), item.get("state"), item.get("country")) if p)
        if place:
            places.append(place)
    return "; ".join(places)


class WorkableAdapter(SourceAdapter):
    source_type = "workable"
    config_model = WorkableConfig
    description = "Workable public job widget API (apply.workable.com)"
    BASE_URL = "https://apply.workable.com/api/v1/widget/accounts"

    async def fetch(self) -> FetchResult:
        cfg: WorkableConfig = self.config
        data = await self.http.get_json(f"{self.BASE_URL}/{cfg.account}", params={"details": "true"})
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise SourceFetchError("Unexpected Workable response shape")
        company = cfg.company_name or str(data.get("name") or cfg.account)
        result = FetchResult(pages_fetched=1)
        for item in data["jobs"]:
            try:
                external_id = item.get("shortcode") or item["code"]
                result.jobs.append(
                    build_normalized_job(
                        external_id=external_id,
                        title=item["title"],
                        company=company,
                        location=_location(item),
                        description=html_to_text(item.get("description") or ""),
                        apply_url=item.get("application_url") or item.get("url") or item.get("shortlink") or "",
                        posted_at=parse_datetime(item.get("published_on") or item.get("created_at")),
                        employment_hint=item.get("employment_type") or None,
                        remote_hint="remote" if item.get("telecommuting") else None,
                        raw={"shortcode": item.get("shortcode"), "department": item.get("department"), "function": item.get("function")},
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                result.parse_errors.append(f"workable job {item.get('shortcode', '?')}: {exc}")
        return result
