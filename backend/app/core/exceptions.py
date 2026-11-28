from __future__ import annotations

from typing import Any


class AppError(Exception):
    """Base domain/API exception rendered into the canonical error envelope."""

    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        message: str,
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details or []

    def to_payload(self) -> dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "details": self.details,
            }
        }


class UnauthenticatedError(AppError):
    def __init__(
        self, message: str = "Authentication credentials were not provided."
    ) -> None:
        super().__init__(status_code=401, code="UNAUTHENTICATED", message=message)


class InvalidCredentialsError(AppError):
    def __init__(self, message: str = "Invalid email or password.") -> None:
        super().__init__(status_code=401, code="INVALID_CREDENTIALS", message=message)


class InvalidTokenError(AppError):
    def __init__(self, message: str = "Invalid authentication token.") -> None:
        super().__init__(status_code=401, code="INVALID_TOKEN", message=message)


class TokenExpiredError(AppError):
    def __init__(self, message: str = "Authentication token has expired.") -> None:
        super().__init__(status_code=401, code="TOKEN_EXPIRED", message=message)


class TokenRevokedError(AppError):
    def __init__(self, message: str = "Authentication token has been revoked.") -> None:
        super().__init__(status_code=401, code="TOKEN_REVOKED", message=message)


class ForbiddenError(AppError):
    def __init__(
        self, message: str = "You do not have permission to perform this action."
    ) -> None:
        super().__init__(status_code=403, code="FORBIDDEN", message=message)


class AccountOwnershipRequiredError(AppError):
    def __init__(self, message: str = "You do not own the specified account.") -> None:
        super().__init__(
            status_code=403, code="ACCOUNT_OWNERSHIP_REQUIRED", message=message
        )


class AccountNotFoundError(AppError):
    def __init__(self, message: str = "Account not found.") -> None:
        super().__init__(status_code=404, code="ACCOUNT_NOT_FOUND", message=message)


class UserNotFoundError(AppError):
    def __init__(self, message: str = "User not found.") -> None:
        super().__init__(status_code=404, code="USER_NOT_FOUND", message=message)


class EmailAlreadyExistsError(AppError):
    def __init__(
        self, message: str = "An account with this email already exists."
    ) -> None:
        super().__init__(
            status_code=409,
            code="EMAIL_ALREADY_EXISTS",
            message=message,
            details=[
                {"field": "email", "reason": "Email address is already registered."}
            ],
        )


class AccountFrozenError(AppError):
    def __init__(
        self, message: str = "Account is frozen and cannot perform balance changes."
    ) -> None:
        super().__init__(status_code=409, code="ACCOUNT_FROZEN", message=message)


class InsufficientFundsError(AppError):
    def __init__(
        self,
        message: str = "Insufficient funds in source account.",
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(
            status_code=409,
            code="INSUFFICIENT_FUNDS",
            message=message,
            details=details,
        )


class InvalidAccountStateError(AppError):
    def __init__(
        self, message: str = "Account is not in a valid state for this operation."
    ) -> None:
        super().__init__(status_code=409, code="INVALID_ACCOUNT_STATE", message=message)


class IdempotencyKeyConflictError(AppError):
    def __init__(
        self,
        message: str = "Idempotency-Key was already used with different transfer parameters.",
    ) -> None:
        super().__init__(
            status_code=409,
            code="IDEMPOTENCY_KEY_CONFLICT",
            message=message,
            details=[
                {
                    "field": "Idempotency-Key",
                    "reason": "Key is bound to a different request payload.",
                }
            ],
        )


class ValidationDomainError(AppError):
    def __init__(
        self,
        message: str = "Validation failed.",
        details: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(
            status_code=422,
            code="VALIDATION_ERROR",
            message=message,
            details=details,
        )


class InvalidAmountError(AppError):
    def __init__(self, reason: str) -> None:
        super().__init__(
            status_code=422,
            code="INVALID_AMOUNT",
            message=reason,
            details=[{"field": "amount", "reason": reason}],
        )


class InvalidDateRangeError(AppError):
    def __init__(
        self, message: str = "start_date must be less than or equal to end_date."
    ) -> None:
        super().__init__(
            status_code=422,
            code="INVALID_DATE_RANGE",
            message=message,
            details=[{"field": "start_date", "reason": message}],
        )


class SameAccountTransferError(AppError):
    def __init__(
        self, message: str = "Source and destination accounts must be different."
    ) -> None:
        super().__init__(
            status_code=422,
            code="SAME_ACCOUNT_TRANSFER",
            message=message,
            details=[{"field": "destination_account_id", "reason": message}],
        )


class IdempotencyKeyRequiredError(AppError):
    def __init__(
        self,
        message: str = "Idempotency-Key header is required and must be 1 to 128 characters.",
    ) -> None:
        super().__init__(
            status_code=422,
            code="IDEMPOTENCY_KEY_REQUIRED",
            message=message,
            details=[{"field": "Idempotency-Key", "reason": message}],
        )
