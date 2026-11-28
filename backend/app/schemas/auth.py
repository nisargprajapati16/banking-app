from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, field_validator

from app.schemas.common import StrictRequestModel

_EMAIL_RE = re.compile(r"^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$")
_ASCII_LETTER_RE = re.compile(r"[A-Za-z]")
_ASCII_DIGIT_RE = re.compile(r"[0-9]")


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
