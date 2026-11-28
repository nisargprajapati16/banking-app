from __future__ import annotations

from pydantic import BaseModel, field_validator, model_validator

from app.schemas.common import MoneyAmount, StrictRequestModel


class CreateTransferRequest(StrictRequestModel):
    source_account_id: str
    destination_account_id: str | None = None
    destination_account_number: str | None = None
    amount: MoneyAmount
    description: str | None = None

    @field_validator("source_account_id")
    @classmethod
    def validate_source_account_id(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("source_account_id must not be empty.")
        return trimmed

    @field_validator("destination_account_id")
    @classmethod
    def validate_destination_account_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed if trimmed else None

    @field_validator("destination_account_number")
    @classmethod
    def validate_destination_account_number(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        return trimmed if trimmed else None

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

    @model_validator(mode="after")
    def validate_destination_xor(self) -> CreateTransferRequest:
        has_id = self.destination_account_id is not None
        has_num = self.destination_account_number is not None
        if has_id == has_num:
            raise ValueError(
                "Provide exactly one of destination_account_id or destination_account_number."
            )
        return self


class TransferDetailResponse(BaseModel):
    id: str
    source_account_id: str
    source_account_number: str
    destination_account_id: str
    destination_account_number: str
    amount: str
    currency: str
    description: str | None
    source_balance_after: str
    created_at: str


class CreateTransferResponse(BaseModel):
    transfer: TransferDetailResponse
    idempotency_key: str
    idempotent_replay: bool
