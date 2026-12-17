"""Job source adapter framework.

Every adapter:
* fetches postings over async HTTPX through :class:`PoliteHttpClient`
  (identifying User-Agent, per-source minimum request interval, retries with
  exponential backoff for timeouts / 429 / 5xx, honours ``Retry-After``),
* handles pagination where the upstream API paginates,
* parses provider payloads into :class:`NormalizedJob`.

Adapters only talk to documented public endpoints or pages whose robots.txt
permits access. They never log in, solve CAPTCHAs or evade anti-bot measures.
"""

from __future__ import annotations

import asyncio
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, ClassVar

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings
from app.core.logging import get_logger
from app.models.enums import EmploymentType, ExperienceLevel, RemoteType
from app.services.normalization import (
    clean_whitespace,
    detect_employment_type,
    detect_experience_level,
    detect_remote_type,
    parse_required_years,
    parse_salary,
)

logger = get_logger(__name__)


class SourceFetchError(Exception):
    """Raised when a source cannot be fetched (after retries)."""

    def __init__(self, message: str, *, status_code: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class SourceConfigError(ValueError):
    pass


class NormalizedJob(BaseModel):
    external_id: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=300)
    company: str = ""
    location: str = ""
    description: str = ""
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str = ""
    salary_period: str = ""
    employment_type: EmploymentType = EmploymentType.UNKNOWN
    experience_level: ExperienceLevel = ExperienceLevel.UNKNOWN
    remote_type: RemoteType = RemoteType.UNKNOWN
    required_years: float | None = None
    posted_at: datetime | None = None
    deadline: datetime | None = None
    apply_url: str = ""
    raw: dict[str, Any] = Field(default_factory=dict)


def safe_http_url(url: str) -> str:
    """Keep only absolute http(s) links: a feed must not be able to plant javascript:/data: links."""
    url = (url or "").strip()
    return url if url.lower().startswith(("http://", "https://")) else ""


def build_normalized_job(
    *,
    external_id: str,
    title: str,
    company: str,
    location: str = "",
    description: str = "",
    apply_url: str = "",
    posted_at: datetime | None = None,
    deadline: datetime | None = None,
    employment_hint: str | None = None,
    remote_hint: str | None = None,
    salary: tuple[int | None, int | None, str, str] | None = None,
    raw: dict[str, Any] | None = None,
) -> NormalizedJob:
    """Shared normalization so every adapter classifies jobs identically."""
    title = clean_whitespace(title)[:300]
    company = clean_whitespace(company)[:200]
    location = clean_whitespace(location)[:300]
    required_years = parse_required_years(description)
    smin, smax, scur, sper = salary if salary and salary[0] is not None else parse_salary(description)
    return NormalizedJob(
        external_id=str(external_id)[:255],
        title=title,
        company=company,
        location=location,
        description=description.strip(),
        salary_min=smin,
        salary_max=smax,
        salary_currency=scur,
        salary_period=sper,
        employment_type=detect_employment_type(title, description, employment_hint),
        experience_level=detect_experience_level(title, description, required_years),
        remote_type=detect_remote_type(location, title, description, remote_hint),
        required_years=required_years,
        posted_at=posted_at,
        deadline=deadline,
        apply_url=safe_http_url(apply_url)[:1000],
        raw=raw or {},
    )


@dataclass
class FetchResult:
    jobs: list[NormalizedJob] = field(default_factory=list)
    pages_fetched: int = 0
    parse_errors: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


class PoliteHttpClient:
    """HTTPX wrapper adding rate limiting and retry with backoff."""

    RETRY_STATUSES: ClassVar[set[int]] = {408, 425, 429, 500, 502, 503, 504}

    def __init__(
        self,
        client: httpx.AsyncClient | None = None,
        *,
        min_interval: float = 1.0,
        max_retries: int | None = None,
        backoff_base: float = 0.5,
        max_backoff: float = 30.0,
    ):
        settings = get_settings()
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.HTTP_TIMEOUT_SECONDS),
            headers={"User-Agent": settings.HTTP_USER_AGENT, "Accept": "application/json, */*;q=0.5"},
            follow_redirects=True,
        )
        self.min_interval = max(0.0, min_interval)
        self.max_retries = settings.HTTP_MAX_RETRIES if max_retries is None else max_retries
        self.backoff_base = backoff_base
        self.max_backoff = max_backoff
        self._last_request = 0.0
        self.request_count = 0

    async def __aenter__(self) -> PoliteHttpClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    async def _respect_interval(self) -> None:
        wait = self._last_request + self.min_interval - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        self._last_request = time.monotonic()

    @staticmethod
    def _retry_after(response: httpx.Response) -> float | None:
        value = response.headers.get("Retry-After")
        if not value:
            return None
        try:
            return max(0.0, float(value))
        except ValueError:
            return None

    async def get(self, url: str, *, params: dict[str, Any] | None = None, headers: dict[str, str] | None = None) -> httpx.Response:
        attempt = 0
        while True:
            await self._respect_interval()
            self.request_count += 1
            try:
                response = await self.client.get(url, params=params, headers=headers)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt >= self.max_retries:
                    raise SourceFetchError(f"Network error after {attempt + 1} attempts: {type(exc).__name__}", retryable=True) from exc
                delay = min(self.max_backoff, self.backoff_base * 2**attempt + random.uniform(0, 0.1))
                logger.warning("Transient network error, retrying", extra={"url": url, "attempt": attempt + 1, "delay": delay})
                await asyncio.sleep(delay)
                attempt += 1
                continue
            if response.status_code in self.RETRY_STATUSES:
                if attempt >= self.max_retries:
                    raise SourceFetchError(
                        f"HTTP {response.status_code} after {attempt + 1} attempts",
                        status_code=response.status_code,
                        retryable=True,
                    )
                delay = self._retry_after(response)
                if delay is None:
                    delay = self.backoff_base * 2**attempt + random.uniform(0, 0.1)
                delay = min(self.max_backoff, delay)
                logger.warning("Retryable HTTP status", extra={"url": url, "status": response.status_code, "delay": delay})
                await asyncio.sleep(delay)
                attempt += 1
                continue
            if response.status_code >= 400:
                raise SourceFetchError(f"HTTP {response.status_code} from source", status_code=response.status_code)
            return response

    async def get_json(self, url: str, *, params: dict[str, Any] | None = None) -> Any:
        response = await self.get(url, params=params)
        try:
            return response.json()
        except ValueError as exc:
            raise SourceFetchError("Source returned invalid JSON") from exc


class SourceAdapter(ABC):
    """Base class for all job source adapters."""

    source_type: ClassVar[str]
    config_model: ClassVar[type[BaseModel]]
    description: ClassVar[str] = ""

    def __init__(self, config: dict[str, Any], http: PoliteHttpClient):
        self.config = self.validate_config(config)
        self.http = http

    @classmethod
    def validate_config(cls, config: dict[str, Any]) -> Any:
        try:
            return cls.config_model.model_validate(config or {})
        except ValidationError as exc:
            raise SourceConfigError("; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())) from exc

    @abstractmethod
    async def fetch(self) -> FetchResult:
        """Fetch and normalize all currently open postings from the source."""
