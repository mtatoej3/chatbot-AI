"""Schemi condivisi e mixin di immutabilità (RF-21, RF-22).

I modelli di input che estendono `ImmutableFieldsGuard` rifiutano con 422 e
messaggio esplicito qualsiasi body che contenga campi impostati dal sistema,
prima che la richiesta arrivi alla logica di business.
"""

from __future__ import annotations

from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, model_validator

SYSTEM_FIELDS: frozenset[str] = frozenset(
    {"uploaded_by", "created_by", "created_at", "updated_by", "updated_at", "id", "owner_id"}
)


def normalize_tag(tag: str) -> str:
    return " ".join(tag.strip().lower().split())


def normalize_tags(tags: list[str] | None) -> list[str]:
    if not tags:
        return []
    seen: dict[str, None] = {}
    for t in tags:
        n = normalize_tag(t)
        if n and len(n) <= 64:
            seen.setdefault(n, None)
    return list(seen)


class ImmutableFieldsGuard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    immutable_fields: ClassVar[frozenset[str]] = SYSTEM_FIELDS

    @model_validator(mode="before")
    @classmethod
    def _reject_system_fields(cls, data: Any) -> Any:
        if isinstance(data, dict):
            forbidden = sorted(k for k in data if k in cls.immutable_fields)
            if forbidden:
                names = ", ".join(forbidden)
                raise ValueError(
                    f"I campi {names} sono impostati dal sistema e non sono modificabili"
                )
        return data


class HealthStatus(BaseModel):
    status: str
    service: str
    checks: dict[str, str] = {}
