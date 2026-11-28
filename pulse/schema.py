"""Typed schema for one app's one-month, one-kind total. Only validated rows are stored or briefed."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, ValidationError

Kind = Literal["charge", "fee", "tax", "refund", "chargeback"]


class EarningsRow(BaseModel):
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    app: str = Field(min_length=1, max_length=120)
    kind: Kind
    usd: float
    purchases: int = Field(default=0, ge=0)
    events: int = Field(default=0, ge=0)


def validate_rows(raw: list[dict]) -> tuple[list[EarningsRow], list[tuple[dict, str]]]:
    valid: list[EarningsRow] = []
    rejected: list[tuple[dict, str]] = []
    for item in raw:
        try:
            valid.append(EarningsRow(**item))
        except ValidationError as exc:
            first = exc.errors()[0]
            loc = ".".join(str(p) for p in first["loc"]) or "row"
            rejected.append((item, f"{loc}: {first['msg']}"))
    return valid, rejected
