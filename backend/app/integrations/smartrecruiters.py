"""SmartRecruiters public Posting API adapter.

GET https://api.smartrecruiters.com/v1/companies/{company}/postings?offset=&limit=
GET https://api.smartrecruiters.com/v1/companies/{company}/postings/{id}   (full job ad)
Public, unauthenticated. The company identifier is the path in careers.smartrecruiters.com/<company>.
The list has no description, so the adapter fetches each job ad (capped by max_details).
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
_SECTIONS = ("jobDescription", "qualifications", "additionalInformation", "companyDescription")


class SmartRecruitersConfig(BaseModel):
    company: str = Field(pattern=_SLUG, description="Identifier from careers.smartrecruiters.com/<company>")
    company_name: str = ""
    page_size: int = Field(default=100, ge=1, le=100)
    max_pages: int = Field(default=20, ge=1, le=100)
    max_details: int = Field(default=100, ge=0, le=500, description="Job ads to fetch for full descriptions; 0 = titles only")


def _location(loc: Any) -> tuple[str, str | None]:
    if not isinstance(loc, dict):
        return "", None
    text = loc.get("fullLocation") or ", ".join(p for p in (loc.get("city"), loc.get("region"), loc.get("country")) if p)
    hint = "remote" if loc.get("remote") else ("hybrid" if loc.get("hybrid") else None)
    return str(text or ""), hint


def _description(detail: dict[str, Any]) -> str:
    sections = ((detail.get("jobAd") or {}).get("sections")) or {}
    parts = []
    for key in _SECTIONS:
        sec = sections.get(key)
        if isinstance(sec, dict) and sec.get("text"):
            title = sec.get("title") or ""
            body = html_to_text(sec["text"])
            parts.append(f"{title}\n{body}".strip() if title else body)
    return "\n\n".join(parts)


class SmartRecruitersAdapter(SourceAdapter):
    source_type = "smartrecruiters"
    config_model = SmartRecruitersConfig
    description = "SmartRecruiters public Posting API (api.smartrecruiters.com)"
    BASE_URL = "https://api.smartrecruiters.com/v1/companies"

    async def fetch(self) -> FetchResult:
        cfg: SmartRecruitersConfig = self.config
        base = f"{self.BASE_URL}/{cfg.company}/postings"
        result = FetchResult()
        items: list[dict[str, Any]] = []
        offset = 0
        for _ in range(cfg.max_pages):
            data = await self.http.get_json(base, params={"offset": offset, "limit": cfg.page_size})
            if not isinstance(data, dict) or not isinstance(data.get("content"), list):
                raise SourceFetchError("Unexpected SmartRecruiters response shape")
            result.pages_fetched += 1
            items.extend(i for i in data["content"] if isinstance(i, dict))
            offset += len(data["content"])
            total = data.get("totalFound")
            if len(data["content"]) < cfg.page_size or (isinstance(total, int) and offset >= total):
                break

        for n, item in enumerate(items):
            try:
                posting_id = str(item["id"])
                detail: dict[str, Any] = {}
                if n < cfg.max_details:
                    try:
                        fetched = await self.http.get_json(f"{base}/{posting_id}")
                        detail = fetched if isinstance(fetched, dict) else {}
                    except SourceFetchError as exc:
                        result.skipped.append(f"smartrecruiters job {posting_id} details: {exc}")
                location, remote_hint = _location(item.get("location"))
                employment = (item.get("typeOfEmployment") or {}).get("label") if isinstance(item.get("typeOfEmployment"), dict) else None
                company = cfg.company_name or (item.get("company") or {}).get("name") or cfg.company
                apply_url = (
                    detail.get("applyUrl") or detail.get("postingUrl") or f"https://jobs.smartrecruiters.com/{cfg.company}/{posting_id}"
                )
                result.jobs.append(
                    build_normalized_job(
                        external_id=posting_id,
                        title=item["name"],
                        company=company,
                        location=location,
                        description=_description(detail),
                        apply_url=apply_url,
                        posted_at=parse_datetime(item.get("releasedDate")),
                        employment_hint=employment,
                        remote_hint=remote_hint,
                        raw={
                            "id": posting_id,
                            "refNumber": item.get("refNumber"),
                            "department": (item.get("department") or {}).get("label"),
                        },
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                result.parse_errors.append(f"smartrecruiters job {item.get('id', '?')}: {exc}")
        return result
