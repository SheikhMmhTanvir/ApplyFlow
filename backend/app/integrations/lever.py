"""Lever public Postings API adapter.

GET https://api.lever.co/v0/postings/{site}?mode=json&skip=&limit=  (EU: api.eu.lever.co)
Public, unauthenticated, paginated with skip/limit.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from app.integrations.base import (
    FetchResult,
    SourceAdapter,
    SourceFetchError,
    build_normalized_job,
)
from app.services.normalization import html_to_text, parse_datetime

_SLUG = r"^[A-Za-z0-9._-]{1,100}$"


class LeverConfig(BaseModel):
    site: str = Field(pattern=_SLUG)
    company_name: str = ""
    region: Literal["global", "eu"] = "global"
    page_size: int = Field(default=100, ge=1, le=100)
    max_pages: int = Field(default=20, ge=1, le=100)


class LeverAdapter(SourceAdapter):
    source_type = "lever"
    config_model = LeverConfig
    description = "Lever public Postings API (api.lever.co)"

    async def fetch(self) -> FetchResult:
        cfg: LeverConfig = self.config
        host = "https://api.eu.lever.co" if cfg.region == "eu" else "https://api.lever.co"
        result = FetchResult()
        skip = 0
        for _ in range(cfg.max_pages):
            page = await self.http.get_json(f"{host}/v0/postings/{cfg.site}", params={"mode": "json", "skip": skip, "limit": cfg.page_size})
            if not isinstance(page, list):
                raise SourceFetchError("Unexpected Lever response shape")
            result.pages_fetched += 1
            for item in page:
                try:
                    result.jobs.append(self._parse(item, cfg))
                except (KeyError, TypeError, ValueError) as exc:
                    result.parse_errors.append(f"lever posting {item.get('id', '?')}: {exc}")
            if len(page) < cfg.page_size:
                break
            skip += cfg.page_size
        return result

    @staticmethod
    def _parse(item: dict[str, Any], cfg: LeverConfig) -> Any:
        cats = item.get("categories") or {}
        parts = [item.get("descriptionPlain") or html_to_text(item.get("description", ""))]
        for lst in item.get("lists") or []:
            parts.append(f"\n{lst.get('text', '')}:\n{html_to_text(lst.get('content', ''))}")
        parts.append(item.get("additionalPlain") or html_to_text(item.get("additional", "")))
        salary = None
        sr = item.get("salaryRange")
        if isinstance(sr, dict) and sr.get("min") is not None:
            interval = str(sr.get("interval", "")).replace("per-", "").replace("-salary", "")
            salary = (int(sr["min"]), int(sr["max"]) if sr.get("max") is not None else None, sr.get("currency", ""), interval)
        location = cats.get("location") or ", ".join(cats.get("allLocations") or [])
        return build_normalized_job(
            external_id=item["id"],
            title=item["text"],
            company=cfg.company_name or cfg.site,
            location=location,
            description="\n".join(p for p in parts if p),
            apply_url=item.get("applyUrl") or item.get("hostedUrl", ""),
            posted_at=parse_datetime(item.get("createdAt")),
            employment_hint=cats.get("commitment"),
            remote_hint=item.get("workplaceType") if item.get("workplaceType") not in (None, "unspecified") else None,
            salary=salary,
            raw={"id": item.get("id"), "team": cats.get("team"), "hostedUrl": item.get("hostedUrl")},
        )
