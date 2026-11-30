"""Public career pages exposing schema.org JobPosting structured data (robots.txt honoured)."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from pydantic import AnyHttpUrl, BaseModel, Field

from app.core.config import get_settings
from app.integrations.base import (
    FetchResult,
    NormalizedJob,
    SourceAdapter,
    build_normalized_job,
)
from app.services.normalization import (
    content_hash,
    html_to_text,
    parse_datetime,
)


class CareerPageConfig(BaseModel):
    urls: list[AnyHttpUrl] = Field(min_length=1, max_length=25)
    company_name: str = ""


_JSONLD_RE = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)


def _iter_job_postings(node: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(node, list):
        for x in node:
            found += _iter_job_postings(x)
    elif isinstance(node, dict):
        t = node.get("@type")
        types = t if isinstance(t, list) else [t]
        if "JobPosting" in types:
            found.append(node)
        for key in ("@graph", "itemListElement", "item", "mainEntity"):
            if key in node:
                found += _iter_job_postings(node[key])
    return found


def _format_location(job_location: Any) -> str:
    locs = job_location if isinstance(job_location, list) else [job_location]
    names: list[str] = []
    for loc in locs:
        if not isinstance(loc, dict):
            continue
        addr = loc.get("address") or {}
        if isinstance(addr, dict):
            country = addr.get("addressCountry")
            if isinstance(country, dict):
                country = country.get("name")
            parts = [addr.get("addressLocality"), addr.get("addressRegion"), country]
            names.append(", ".join(str(p) for p in parts if p))
        elif isinstance(addr, str):
            names.append(addr)
    return " / ".join(n for n in names if n)


class CareerPageAdapter(SourceAdapter):
    """Reads schema.org ``JobPosting`` structured data from public career pages.

    robots.txt is fetched and honoured for every host before any page is requested;
    disallowed URLs are skipped and reported in the sync log.
    """

    source_type = "career_page"
    config_model = CareerPageConfig
    description = "Public career pages exposing schema.org JobPosting JSON-LD (robots.txt honoured)"

    async def _allowed(self, url: str, cache: dict[str, RobotFileParser | None]) -> bool:
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in cache:
            rp = RobotFileParser()
            try:
                resp = await self.http.client.get(f"{origin}/robots.txt")
                if resp.status_code in (401, 403):
                    rp.disallow_all = True
                elif resp.status_code >= 400:
                    rp.allow_all = True
                else:
                    rp.parse(resp.text.splitlines())
            except Exception:  # noqa: BLE001 - unreachable robots.txt => be conservative
                rp.disallow_all = True
            cache[origin] = rp
        rp = cache[origin]
        return bool(rp and rp.can_fetch(get_settings().HTTP_USER_AGENT, url))

    async def fetch(self) -> FetchResult:
        cfg: CareerPageConfig = self.config
        result = FetchResult()
        robots: dict[str, RobotFileParser | None] = {}
        for url in map(str, cfg.urls):
            if not await self._allowed(url, robots):
                result.skipped.append(f"robots.txt disallows {url}")
                continue
            response = await self.http.get(url, headers={"Accept": "text/html"})
            result.pages_fetched += 1
            for block in _JSONLD_RE.findall(response.text):
                try:
                    data = json.loads(block.strip())
                except json.JSONDecodeError:
                    result.parse_errors.append(f"invalid JSON-LD on {url}")
                    continue
                for posting in _iter_job_postings(data):
                    try:
                        result.jobs.append(self._parse(posting, url, cfg))
                    except (KeyError, TypeError, ValueError) as exc:
                        result.parse_errors.append(f"JobPosting on {url}: {exc}")
        return result

    @staticmethod
    def _parse(p: dict[str, Any], page_url: str, cfg: CareerPageConfig) -> NormalizedJob:
        title = p.get("title")
        if not title:
            raise ValueError("JobPosting without title")
        org = p.get("hiringOrganization")
        company = org.get("name") if isinstance(org, dict) else (org if isinstance(org, str) else "")
        ident = p.get("identifier")
        if isinstance(ident, dict):
            ident = ident.get("value")
        apply_url = urljoin(page_url, p.get("url") or page_url)
        external_id = str(ident or p.get("url") or content_hash(title, company, page_url))
        salary = None
        base = p.get("baseSalary")
        if isinstance(base, dict) and isinstance(base.get("value"), dict):
            v = base["value"]
            lo = v.get("minValue", v.get("value"))
            if lo is not None:
                hi = v.get("maxValue")
                salary = (
                    int(float(lo)),
                    int(float(hi)) if hi is not None else None,
                    base.get("currency", ""),
                    str(v.get("unitText", "")).lower(),
                )
        emp = p.get("employmentType")
        emp = ", ".join(emp) if isinstance(emp, list) else emp
        remote_hint = "remote" if str(p.get("jobLocationType", "")).upper() == "TELECOMMUTE" else None
        return build_normalized_job(
            external_id=external_id,
            title=str(title),
            company=company or cfg.company_name,
            location=_format_location(p.get("jobLocation")) or ("Remote" if remote_hint else ""),
            description=html_to_text(str(p.get("description", ""))),
            apply_url=apply_url,
            posted_at=parse_datetime(p.get("datePosted")),
            deadline=parse_datetime(p.get("validThrough")),
            employment_hint=str(emp or "").replace("_", "-") or None,
            remote_hint=remote_hint,
            salary=salary,
            raw={"page": page_url, "identifier": ident},
        )
