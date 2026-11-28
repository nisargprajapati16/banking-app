from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, field_validator

from app.schemas.account import AccountBriefResponse
from app.schemas.common import MoneyAmount, PaginationMeta, StrictRequestModel


class DepositWithdrawRequest(StrictRequestModel):
    amount: MoneyAmount
    description: str | None = None

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            return None
        if len(trimmed) > 255:
            raise ValueError("description must be at most 255 characters.")
        return trimmed


class LedgerTransactionResponse(BaseModel):
    id: str
    account_id: str
    transaction_type: Literal["deposit", "withdrawal", "transfer_out", "transfer_in"]
    amount: str
    balance_after: str
    currency: str
    transfer_id: str | None
    counterparty_account_id: str | None
    description: str | None
    created_at: str


class DepositWithdrawResponse(BaseModel):
    transaction: LedgerTransactionResponse
    account: AccountBriefResponse


class TransactionHistoryItemResponse(BaseModel):
    id: str
    account_id: str
    transaction_type: Literal["deposit", "withdrawal", "transfer_out", "transfer_in"]
    amount: str
    balance_after: str
    currency: str
    transfer_id: str | None
    counterparty_account_id: str | None
    counterparty_account_number: str | None
    description: str | None
    created_at: str


class TransactionHistoryResponse(BaseModel):
    items: list[TransactionHistoryItemResponse]
    pagination: PaginationMeta
