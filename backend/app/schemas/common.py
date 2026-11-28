from __future__ import annotations

import math
import re
from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict

from app.core.exceptions import InvalidDateRangeError, ValidationDomainError
from app.core.money import parse_usd_to_cents
from app.core.security import format_utc_iso

_DATE_ONLY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

MoneyAmount = Annotated[int, BeforeValidator(parse_usd_to_cents)]


class StrictRequestModel(BaseModel):
    """Base request model rejecting unknown fields."""

    model_config = ConfigDict(extra="forbid")


class PaginationMeta(BaseModel):
    page: int
    page_size: int
    total_count: int
    total_pages: int

    @classmethod
    def build(cls, *, page: int, page_size: int, total_count: int) -> PaginationMeta:
        total_pages = math.ceil(total_count / page_size) if total_count > 0 else 0
        return cls(
            page=page,
            page_size=page_size,
            total_count=total_count,
            total_pages=total_pages,
        )


class ErrorDetailItem(BaseModel):
    field: str
    reason: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetailItem]


class ErrorResponse(BaseModel):
    error: ErrorBody


def parse_date_bound(raw: str | None, *, field_name: str, is_end: bool) -> str | None:
    """Parse an ISO date (YYYY-MM-DD) or ISO-8601 datetime into a UTC Z string."""
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        raise ValidationDomainError(
            message=f"Invalid {field_name} format.",
            details=[{"field": field_name, "reason": "Date value must not be empty."}],
        )

    if _DATE_ONLY_RE.match(value):
        try:
            parsed_date = datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise ValidationDomainError(
                message=f"Invalid {field_name} format.",
                details=[
                    {
                        "field": field_name,
                        "reason": "Expected valid YYYY-MM-DD date or ISO-8601 datetime.",
                    }
                ],
            ) from exc
        if is_end:
            dt = parsed_date.replace(
                hour=23, minute=59, second=59, microsecond=999999, tzinfo=UTC
            )
        else:
            dt = parsed_date.replace(
                hour=0, minute=0, second=0, microsecond=0, tzinfo=UTC
            )
        return format_utc_iso(dt)

    normalized = value[:-1] + "+00:00" if value.endswith("Z") else value
    try:
        dt = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValidationDomainError(
            message=f"Invalid {field_name} format.",
            details=[
                {
                    "field": field_name,
                    "reason": "Expected valid YYYY-MM-DD date or ISO-8601 datetime.",
                }
            ],
        ) from exc

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return format_utc_iso(dt)


def parse_date_range(
    start_date: str | None,
    end_date: str | None,
) -> tuple[str | None, str | None]:
    """Parse and validate inclusive start_date and end_date bounds."""
    resolved_start = parse_date_bound(start_date, field_name="start_date", is_end=False)
    resolved_end = parse_date_bound(end_date, field_name="end_date", is_end=True)
    if (
        resolved_start is not None
        and resolved_end is not None
        and resolved_start > resolved_end
    ):
        raise InvalidDateRangeError()
    return resolved_start, resolved_end
