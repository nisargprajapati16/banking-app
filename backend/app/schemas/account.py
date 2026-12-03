from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, field_validator

from app.schemas.common import StrictRequestModel

AccountType = Literal["checking", "savings", "current"]


class CreateAccountRequest(StrictRequestModel):
    account_type: AccountType
    nickname: str | None = None

    @field_validator("nickname")
    @classmethod
    def validate_nickname(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return None
        if len(trimmed) > 64:
            raise ValueError("nickname must be at most 64 characters.")
        return trimmed


class AccountResponse(BaseModel):
    id: str
    user_id: str
    account_number: str
    account_type: AccountType
    nickname: str | None
    status: Literal["active", "frozen"]
    balance: str
    currency: str
    created_at: str
    updated_at: str


class AccountListResponse(BaseModel):
    items: list[AccountResponse]


class AccountBriefResponse(BaseModel):
    id: str
    account_number: str
    status: Literal["active", "frozen"]
    balance: str
    currency: str
