"""Shared schema building blocks."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def make_page(items: list[T], total: int, params: PageParams) -> dict[str, object]:
    pages = (total + params.page_size - 1) // params.page_size if total else 0
    return {"items": items, "total": total, "page": params.page, "page_size": params.page_size, "pages": pages}


class Message(BaseModel):
    message: str
