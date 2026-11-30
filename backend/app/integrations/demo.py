"""Demo source: serves bundled, clearly-labelled *fictional* job postings for local demo/test mode.

No network access. Every company name ends with "(Demo)" and every apply URL points to
example.com, so demo data can never be mistaken for a real opening.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, Field

from app.integrations.base import FetchResult, SourceAdapter, build_normalized_job

DEMO_FILE = Path(__file__).resolve().parent.parent / "data" / "demo_jobs.json"


class DemoConfig(BaseModel):
    limit: int = Field(default=100, ge=1, le=500)


class DemoAdapter(SourceAdapter):
    source_type = "demo"
    config_model = DemoConfig
    description = "Bundled fictional jobs for demo/test mode (no network)"

    async def fetch(self) -> FetchResult:
        cfg: DemoConfig = self.config
        items = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
        # Anchor to midnight UTC so repeated syncs on the same day are idempotent (no spurious updates).
        now = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        result = FetchResult(pages_fetched=1)
        for item in items[: cfg.limit]:
            result.jobs.append(
                build_normalized_job(
                    external_id=item["id"],
                    title=item["title"],
                    company=item["company"],
                    location=item["location"],
                    description=item["description"],
                    apply_url=item["apply_url"],
                    posted_at=now - timedelta(days=item.get("posted_days_ago", 1)),
                    deadline=(now + timedelta(days=item["deadline_in_days"])) if item.get("deadline_in_days") else None,
                    employment_hint=item.get("employment_type"),
                    remote_hint=item.get("remote"),
                    raw={"demo": True},
                )
            )
        return result
