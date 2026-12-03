from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, field_validator

from app.schemas.account import AccountType
from app.schemas.common import PaginationMeta, StrictRequestModel

AuditAction = Literal[
    "user_registered",
    "login_succeeded",
    "login_failed",
    "logout",
    "account_created",
    "deposit_succeeded",
    "deposit_failed",
    "withdrawal_succeeded",
    "withdrawal_failed",
    "transfer_succeeded",
    "transfer_failed",
    "account_frozen",
    "account_unfrozen",
    "access_denied",
]


class AdminAccountOwner(BaseModel):
    id: str
    full_name: str
    email: str


class AdminAccountResponse(BaseModel):
    id: str
    account_number: str
    account_type: AccountType
    nickname: str | None
    status: Literal["active", "frozen"]
    balance: str
    currency: str
    owner: AdminAccountOwner
    created_at: str
    updated_at: str


class AdminAccountListResponse(BaseModel):
    items: list[AdminAccountResponse]
    pagination: PaginationMeta


class FreezeReasonRequest(StrictRequestModel):
    reason: str

    @field_validator("reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        trimmed = value.strip()
        if len(trimmed) < 3 or len(trimmed) > 255:
            raise ValueError("reason must be between 3 and 255 characters.")
        return trimmed


class AuditLogResponse(BaseModel):
    id: str
    actor_user_id: str | None
    actor_role: Literal["anonymous", "customer", "admin", "system"]
    action: AuditAction
    outcome: Literal["success", "failure"]
    target_type: Literal["user", "account", "transfer", "session", "system"] | None
    target_id: str | None
    metadata: dict[str, Any]
    created_at: str


class AuditLogListResponse(BaseModel):
    items: list[AuditLogResponse]
    pagination: PaginationMeta
