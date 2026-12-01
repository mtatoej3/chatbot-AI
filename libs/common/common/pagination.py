"""Paginazione page/size (default 20, max 100)."""

from __future__ import annotations

from typing import Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel

T = TypeVar("T")

DEFAULT_SIZE = 20
MAX_SIZE = 100


class PageParams(BaseModel):
    page: int = 1
    size: int = DEFAULT_SIZE

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size

    @property
    def limit(self) -> int:
        return self.size


def page_params(
    page: int = Query(1, ge=1, description="Numero di pagina (da 1)"),
    size: int = Query(DEFAULT_SIZE, ge=1, le=MAX_SIZE, description="Elementi per pagina (max 100)"),
) -> PageParams:
    return PageParams(page=page, size=size)


class Page(BaseModel, Generic[T]):
    items: list[T]
    page: int
    size: int
    total: int

    @classmethod
    def build(cls, items: list[T], params: PageParams, total: int) -> Page[T]:
        return cls(items=items, page=params.page, size=params.size, total=total)
