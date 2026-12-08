from __future__ import annotations

import calendar
import re
from datetime import UTC, date, datetime
from typing import Any, Literal

from pydantic import BaseModel, field_validator

from app.schemas.common import StrictRequestModel

_EMAIL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$")
_ASCII_LETTER_RE = re.compile(r"[A-Za-z]")
_ASCII_DIGIT_RE = re.compile(r"[0-9]")
_DOB_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_MIN_DOB_FLOOR = date(1900, 1, 1)


def _utc_today() -> date:
    """Return the current UTC calendar date."""
    return datetime.now(UTC).date()


def validate_date_of_birth(value: Any, *, today_utc: date | None = None) -> str:
    """Validate Date of Birth according to US-01.1 and API contract check order."""
    # 1. Presence & Type
    if value is None:
        raise ValueError("Date of birth is required.")
    if not isinstance(value, str):
        raise ValueError(
            "Date of birth must be a valid calendar date in YYYY-MM-DD format."
        )
    if not value.strip():
        raise ValueError("Date of birth is required.")

    # 2. Strict Format & Calendar Validity
    if not _DOB_RE.match(value):
        raise ValueError(
            "Date of birth must be a valid calendar date in YYYY-MM-DD format."
        )

    year = int(value[0:4])
    month = int(value[5:7])
    day = int(value[8:10])
    try:
        dob = date(year, month, day)
    except ValueError as exc:
        raise ValueError(
            "Date of birth must be a valid calendar date in YYYY-MM-DD format."
        ) from exc

    today = today_utc if today_utc is not None else _utc_today()

    # 3. Non-Future Check (evaluated before minimum-age check)
    if dob > today:
        raise ValueError("Date of birth cannot be in the future.")

    # 4. Minimum Banking Age — 18+ Years Old (Feb 29 -> Mar 1 in non-leap years)
    if dob.month == 2 and dob.day == 29 and not calendar.isleap(dob.year + 18):
        eighteenth_birthday = date(dob.year + 18, 3, 1)
    else:
        eighteenth_birthday = date(dob.year + 18, dob.month, dob.day)
    if today < eighteenth_birthday:
        raise ValueError("Registrants must be at least 18 years old.")

    # 5. Lower Bound — max(1900-01-01, today_utc - 120 years)
    if (
        today.month == 2
        and today.day == 29
        and not calendar.isleap(today.year - 120)
    ):
        rolling_min_dob = date(today.year - 120, 3, 1)
    else:
        rolling_min_dob = date(today.year - 120, today.month, today.day)
    min_allowed_dob = max(_MIN_DOB_FLOOR, rolling_min_dob)
    if dob < min_allowed_dob:
        raise ValueError(
            "Date of birth is outside the acceptable range "
            "(must be on or after 1900-01-01 and within the last 120 years)."
        )

    return value


def validate_password_complexity(password: str) -> str:
    """Validate password length (8..128) and complexity (letter + digit)."""
    if len(password) < 8 or len(password) > 128:
        raise ValueError("Password must be between 8 and 128 characters long.")
    if not _ASCII_LETTER_RE.search(password):
        raise ValueError("Password must contain at least one letter (A-Z, a-z).")
    if not _ASCII_DIGIT_RE.search(password):
        raise ValueError("Password must contain at least one number (0-9).")
    return password


def normalize_valid_email(raw: str) -> str:
    """Trim, lowercase, and validate email format."""
    normalized = raw.strip().lower()
    if (
        not normalized
        or len(normalized) > 254
        or ".." in normalized
        or not _EMAIL_RE.match(normalized)
    ):
        raise ValueError("Invalid email address format.")
    return normalized


class RegisterRequest(StrictRequestModel):
    full_name: str
    email: str
    date_of_birth: str
    password: str

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed or len(trimmed) > 120:
            raise ValueError("full_name must be between 1 and 120 characters.")
        return trimmed

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return normalize_valid_email(value)

    @field_validator("date_of_birth", mode="before")
    @classmethod
    def validate_dob(cls, value: Any) -> str:
        return validate_date_of_birth(value)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_complexity(value)


class LoginRequest(StrictRequestModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        trimmed = value.strip().lower()
        if not trimmed:
            raise ValueError("email must not be empty.")
        return trimmed

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if not value:
            raise ValueError("password must not be empty.")
        return value


class UserResponse(BaseModel):
    id: str
    full_name: str
    email: str
    date_of_birth: str | None
    role: Literal["customer", "admin"]
    created_at: str


class RegisterResponse(BaseModel):
    user: UserResponse


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserResponse


class LogoutResponse(BaseModel):
    message: str
