"""Adapter registry: maps a source type to its adapter class."""

from __future__ import annotations

from typing import Any

from app.integrations.ashby import AshbyAdapter
from app.integrations.base import PoliteHttpClient, SourceAdapter
from app.integrations.career_page import CareerPageAdapter
from app.integrations.demo import DemoAdapter
from app.integrations.greenhouse import GreenhouseAdapter
from app.integrations.json_api import JsonApiAdapter
from app.integrations.lever import LeverAdapter
from app.integrations.remotive import RemotiveAdapter
from app.integrations.rss import RSSAdapter
from app.integrations.smartrecruiters import SmartRecruitersAdapter
from app.integrations.workable import WorkableAdapter

ADAPTERS: dict[str, type[SourceAdapter]] = {
    a.source_type: a
    for a in (
        GreenhouseAdapter,
        LeverAdapter,
        AshbyAdapter,
        WorkableAdapter,
        SmartRecruitersAdapter,
        RemotiveAdapter,
        RSSAdapter,
        JsonApiAdapter,
        CareerPageAdapter,
        DemoAdapter,
    )
}


def get_adapter_class(source_type: str) -> type[SourceAdapter]:
    try:
        return ADAPTERS[str(source_type)]
    except KeyError as exc:
        raise ValueError(f"Unsupported source type: {source_type}") from exc


def build_adapter(source_type: str, config: dict[str, Any], http: PoliteHttpClient) -> SourceAdapter:
    return get_adapter_class(source_type)(config, http)


def adapter_catalog() -> list[dict[str, Any]]:
    return [
        {"type": t, "description": cls.description, "config_schema": cls.config_model.model_json_schema()} for t, cls in ADAPTERS.items()
    ]
