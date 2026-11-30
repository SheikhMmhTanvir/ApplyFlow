"""RSS / Atom job feed adapter."""

from __future__ import annotations

import feedparser
from pydantic import AnyHttpUrl, BaseModel, Field

from app.integrations.base import (
    FetchResult,
    SourceAdapter,
    SourceFetchError,
    build_normalized_job,
)
from app.services.normalization import (
    clean_whitespace,
    content_hash,
    html_to_text,
    parse_datetime,
)


class RSSConfig(BaseModel):
    url: AnyHttpUrl
    company_name: str = ""
    company_from_title: bool = Field(default=False, description="Split titles like 'Company: Job title' (We Work Remotely style).")
    default_location: str = ""
    include_keywords: list[str] = Field(default_factory=list, max_length=50)


class RSSAdapter(SourceAdapter):
    source_type = "rss"
    config_model = RSSConfig
    description = "Any RSS/Atom job feed"

    async def fetch(self) -> FetchResult:
        cfg: RSSConfig = self.config
        response = await self.http.get(
            str(cfg.url), headers={"Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"}
        )
        feed = feedparser.parse(response.content)
        if feed.bozo and not feed.entries:
            raise SourceFetchError(f"Could not parse feed: {type(feed.bozo_exception).__name__}")
        result = FetchResult(pages_fetched=1)
        keywords = [k.lower() for k in cfg.include_keywords]
        for entry in feed.entries:
            try:
                title = clean_whitespace(entry.get("title", ""))
                company = cfg.company_name
                if cfg.company_from_title and ":" in title:
                    company, title = (part.strip() for part in title.split(":", 1))
                body = ""
                if entry.get("content"):
                    body = entry["content"][0].get("value", "")
                body = html_to_text(body or entry.get("summary", ""))
                if keywords and not any(k in f"{title} {body}".lower() for k in keywords):
                    result.skipped.append(title)
                    continue
                link = entry.get("link", "")
                external_id = entry.get("id") or link or content_hash(title, company)
                published = entry.get("published_parsed") or entry.get("updated_parsed")
                posted_at = None
                if published:
                    from calendar import timegm

                    posted_at = parse_datetime(timegm(published))
                location = entry.get("region") or entry.get("location") or cfg.default_location
                if not title:
                    raise ValueError("missing title")
                result.jobs.append(
                    build_normalized_job(
                        external_id=external_id,
                        title=title,
                        company=company or (feed.feed.get("title", "") if not cfg.company_from_title else ""),
                        location=location,
                        description=body,
                        apply_url=link,
                        posted_at=posted_at,
                        raw={"id": external_id},
                    )
                )
            except (KeyError, TypeError, ValueError) as exc:
                result.parse_errors.append(f"rss entry: {exc}")
        return result
