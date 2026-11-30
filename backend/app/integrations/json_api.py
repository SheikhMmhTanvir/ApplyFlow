"""Generic adapter for official company careers JSON APIs (configurable field map + pagination)."""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import urljoin, urlparse

from pydantic import AnyHttpUrl, BaseModel, Field

from app.integrations.base import (
    FetchResult,
    NormalizedJob,
    SourceAdapter,
    SourceFetchError,
    build_normalized_job,
)
from app.services.normalization import (
    html_to_text,
    parse_datetime,
)


class FieldMap(BaseModel):
    external_id: str = "id"
    title: str = "title"
    company: str = ""
    location: str = "location"
    description: str = "description"
    apply_url: str = "url"
    posted_at: str = ""
    deadline: str = ""
    employment_type: str = ""
    remote: str = ""


class PaginationConfig(BaseModel):
    type: Literal["none", "page", "offset", "next_url"] = "none"
    page_param: str = "page"
    size_param: str = "per_page"
    page_size: int = Field(default=50, ge=1, le=500)
    start_page: int = 1
    next_url_path: str = "next"
    max_pages: int = Field(default=10, ge=1, le=100)


class JsonApiConfig(BaseModel):
    url: AnyHttpUrl
    items_path: str = Field(default="", description="Dot path to the list of jobs, e.g. 'data.jobs'. Empty = root.")
    company_name: str = ""
    fields: FieldMap = Field(default_factory=FieldMap)
    pagination: PaginationConfig = Field(default_factory=PaginationConfig)
    query_params: dict[str, str] = Field(default_factory=dict)


def get_path(data: Any, path: str) -> Any:
    if not path:
        return data
    cur = data
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return None
    return cur


class JsonApiAdapter(SourceAdapter):
    source_type = "json_api"
    config_model = JsonApiConfig
    description = "Official company careers JSON API with configurable field mapping and pagination"

    async def fetch(self) -> FetchResult:
        cfg: JsonApiConfig = self.config
        p = cfg.pagination
        result = FetchResult()
        url: str | None = str(cfg.url)
        page_no = p.start_page
        offset = 0
        for _ in range(p.max_pages):
            if url is None:
                break
            params: dict[str, Any] = dict(cfg.query_params)
            if p.type == "page":
                params.update({p.page_param: page_no, p.size_param: p.page_size})
            elif p.type == "offset":
                params.update({p.page_param: offset, p.size_param: p.page_size})
            data = await self.http.get_json(url, params=params or None)
            items = get_path(data, cfg.items_path)
            if not isinstance(items, list):
                raise SourceFetchError(f"items_path '{cfg.items_path}' did not resolve to a list")
            result.pages_fetched += 1
            for item in items:
                try:
                    result.jobs.append(self._parse(item, cfg))
                except (KeyError, TypeError, ValueError) as exc:
                    result.parse_errors.append(f"json item: {exc}")
            if p.type == "none":
                break
            if p.type == "next_url":
                nxt = get_path(data, p.next_url_path)
                url = urljoin(str(cfg.url), nxt) if isinstance(nxt, str) and nxt else None
                if url and urlparse(url).netloc != urlparse(str(cfg.url)).netloc:
                    raise SourceFetchError("Refusing to follow pagination link to a different host")
            elif len(items) < p.page_size:
                break
            page_no += 1
            offset += p.page_size
        return result

    @staticmethod
    def _parse(item: dict[str, Any], cfg: JsonApiConfig) -> NormalizedJob:
        f = cfg.fields

        def val(path: str) -> Any:
            return get_path(item, path) if path else None

        title = val(f.title)
        external_id = val(f.external_id)
        if not title or external_id in (None, ""):
            raise ValueError("missing id or title")
        location = val(f.location)
        if isinstance(location, dict):
            location = location.get("name") or ", ".join(str(v) for v in location.values() if isinstance(v, str))
        elif isinstance(location, list):
            location = ", ".join(str(x.get("name", x)) if isinstance(x, dict) else str(x) for x in location)
        remote_raw = val(f.remote)
        remote_hint = ("remote" if remote_raw else None) if isinstance(remote_raw, bool) else (str(remote_raw) if remote_raw else None)
        return build_normalized_job(
            external_id=str(external_id),
            title=str(title),
            company=str(val(f.company) or cfg.company_name),
            location=str(location or ""),
            description=html_to_text(str(val(f.description) or "")),
            apply_url=str(val(f.apply_url) or ""),
            posted_at=parse_datetime(val(f.posted_at)),
            deadline=parse_datetime(val(f.deadline)),
            employment_hint=str(val(f.employment_type) or "") or None,
            remote_hint=remote_hint,
            raw={"id": external_id},
        )
