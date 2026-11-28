from __future__ import annotations

import uuid
from typing import Any

from app.core.exceptions import (
    AccountFrozenError,
    AccountNotFoundError,
    AccountOwnershipRequiredError,
    AppError,
    InsufficientFundsError,
)
from app.core.money import format_cents_to_usd
from app.core.security import utc_now_iso
from app.db.connection import DatabaseManager
from app.repositories import account_repo, ledger_repo
from app.schemas.account import AccountBriefResponse
from app.schemas.common import PaginationMeta, parse_date_range
from app.schemas.transaction import (
    DepositWithdrawRequest,
    DepositWithdrawResponse,
    LedgerTransactionResponse,
    TransactionHistoryItemResponse,
    TransactionHistoryResponse,
)
from app.services import audit_service


def deposit(
    db: DatabaseManager,
    *,
    user_id: str,
    account_id: str,
    req: DepositWithdrawRequest,
) -> DepositWithdrawResponse:
    amount_cents = req.amount
    amount_str = format_cents_to_usd(amount_cents)
    pending_audit: dict[str, Any] | None = None

    try:
        with db.write_transaction() as conn:
            account_row = account_repo.get_by_id(conn, account_id)
            if account_row is None:
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "deposit_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": account_id,
                    "metadata": {"amount": amount_str, "reason": "account_not_found"},
                }
                raise AccountNotFoundError()

            if account_row["user_id"] != user_id:
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "access_denied",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": account_id,
                    "metadata": {
                        "operation": "deposit",
                        "amount": amount_str,
                        "reason": "account_ownership_required",
                    },
                }
                raise AccountOwnershipRequiredError()

            if account_row["status"] != "active":
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "deposit_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": account_id,
                    "metadata": {
                        "account_number": account_row["account_number"],
                        "amount": amount_str,
                        "reason": "account_frozen",
                    },
                }
                raise AccountFrozenError(
                    "Account is frozen; deposits are not permitted."
                )

            now = utc_now_iso()
            updated = account_repo.credit_active_account(
                conn,
                account_id=account_id,
                amount_cents=amount_cents,
                updated_at=now,
            )
            if not updated:
                raise AccountFrozenError(
                    "Account is frozen; deposits are not permitted."
                )

            new_balance_cents = int(account_row["balance_cents"]) + amount_cents
            tx_id = str(uuid.uuid4())
            tx_row = ledger_repo.create_entry(
                conn,
                tx_id=tx_id,
                account_id=account_id,
                transaction_type="deposit",
                amount_cents=amount_cents,
                balance_after_cents=new_balance_cents,
                transfer_id=None,
                counterparty_account_id=None,
                description=req.description,
                created_at=now,
            )
            audit_service.record_in_tx(
                conn,
                actor_user_id=user_id,
                actor_role="customer",
                action="deposit_succeeded",
                outcome="success",
                target_type="account",
                target_id=account_id,
                metadata={
                    "account_number": account_row["account_number"],
                    "amount": amount_str,
                    "balance_after": format_cents_to_usd(new_balance_cents),
                    "transaction_id": tx_id,
                },
                created_at=now,
            )
    except AppError:
        if pending_audit is not None:
            audit_service.record_standalone(db, **pending_audit)
        raise

    return DepositWithdrawResponse(
        transaction=LedgerTransactionResponse(
            id=tx_row["id"],
            account_id=tx_row["account_id"],
            transaction_type=tx_row["transaction_type"],
            amount=format_cents_to_usd(int(tx_row["amount_cents"])),
            balance_after=format_cents_to_usd(int(tx_row["balance_after_cents"])),
            currency=tx_row["currency"],
            transfer_id=tx_row["transfer_id"],
            counterparty_account_id=tx_row["counterparty_account_id"],
            description=tx_row["description"],
            created_at=tx_row["created_at"],
        ),
        account=AccountBriefResponse(
            id=account_row["id"],
            account_number=account_row["account_number"],
            status=account_row["status"],
            balance=format_cents_to_usd(new_balance_cents),
            currency=account_row["currency"],
        ),
    )


def withdraw(
    db: DatabaseManager,
    *,
    user_id: str,
    account_id: str,
    req: DepositWithdrawRequest,
) -> DepositWithdrawResponse:
    amount_cents = req.amount
    amount_str = format_cents_to_usd(amount_cents)
    pending_audit: dict[str, Any] | None = None

    try:
        with db.write_transaction() as conn:
            account_row = account_repo.get_by_id(conn, account_id)
            if account_row is None:
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "withdrawal_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": account_id,
                    "metadata": {"amount": amount_str, "reason": "account_not_found"},
                }
                raise AccountNotFoundError()

            if account_row["user_id"] != user_id:
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "access_denied",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": account_id,
                    "metadata": {
                        "operation": "withdrawal",
                        "amount": amount_str,
                        "reason": "account_ownership_required",
                    },
                }
                raise AccountOwnershipRequiredError()

            if account_row["status"] != "active":
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "withdrawal_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": account_id,
                    "metadata": {
                        "account_number": account_row["account_number"],
                        "amount": amount_str,
                        "reason": "account_frozen",
                    },
                }
                raise AccountFrozenError(
                    "Account is frozen; withdrawals are not permitted."
                )

            current_balance_cents = int(account_row["balance_cents"])
            if current_balance_cents < amount_cents:
                available_str = format_cents_to_usd(current_balance_cents)
                pending_audit = {
                    "actor_user_id": user_id,
                    "actor_role": "customer",
                    "action": "withdrawal_failed",
                    "outcome": "failure",
                    "target_type": "account",
                    "target_id": account_id,
                    "metadata": {
                        "account_number": account_row["account_number"],
                        "amount": amount_str,
                        "available_balance": available_str,
                        "reason": "insufficient_funds",
                    },
                }
                raise InsufficientFundsError(
                    message="Insufficient funds in account.",
                    details=[
                        {
                            "field": "amount",
                            "reason": (
                                f"Requested withdrawal of {amount_str} exceeds "
                                f"available balance of {available_str}."
                            ),
                        }
                    ],
                )

            now = utc_now_iso()
            updated = account_repo.debit_active_account(
                conn,
                account_id=account_id,
                amount_cents=amount_cents,
                updated_at=now,
            )
            if not updated:
                raise InsufficientFundsError(message="Insufficient funds in account.")

            new_balance_cents = current_balance_cents - amount_cents
            tx_id = str(uuid.uuid4())
            tx_row = ledger_repo.create_entry(
                conn,
                tx_id=tx_id,
                account_id=account_id,
                transaction_type="withdrawal",
                amount_cents=amount_cents,
                balance_after_cents=new_balance_cents,
                transfer_id=None,
                counterparty_account_id=None,
                description=req.description,
                created_at=now,
            )
            audit_service.record_in_tx(
                conn,
                actor_user_id=user_id,
                actor_role="customer",
                action="withdrawal_succeeded",
                outcome="success",
                target_type="account",
                target_id=account_id,
                metadata={
                    "account_number": account_row["account_number"],
                    "amount": amount_str,
                    "balance_after": format_cents_to_usd(new_balance_cents),
                    "transaction_id": tx_id,
                },
                created_at=now,
            )
    except AppError:
        if pending_audit is not None:
            audit_service.record_standalone(db, **pending_audit)
        raise

    return DepositWithdrawResponse(
        transaction=LedgerTransactionResponse(
            id=tx_row["id"],
            account_id=tx_row["account_id"],
            transaction_type=tx_row["transaction_type"],
            amount=format_cents_to_usd(int(tx_row["amount_cents"])),
            balance_after=format_cents_to_usd(int(tx_row["balance_after_cents"])),
            currency=tx_row["currency"],
            transfer_id=tx_row["transfer_id"],
            counterparty_account_id=tx_row["counterparty_account_id"],
            description=tx_row["description"],
            created_at=tx_row["created_at"],
        ),
        account=AccountBriefResponse(
            id=account_row["id"],
            account_number=account_row["account_number"],
            status=account_row["status"],
            balance=format_cents_to_usd(new_balance_cents),
            currency=account_row["currency"],
        ),
    )


def list_transactions(
    db: DatabaseManager,
    *,
    user_id: str,
    account_id: str,
    page: int,
    page_size: int,
    tx_type: str | None,
    start_date: str | None,
    end_date: str | None,
    request_path: str,
) -> TransactionHistoryResponse:
    resolved_start, resolved_end = parse_date_range(start_date, end_date)

    with db.read_connection() as conn:
        account_row = account_repo.get_by_id(conn, account_id)
        if account_row is None:
            raise AccountNotFoundError()

        if account_row["user_id"] != user_id:
            audit_service.record_standalone(
                db,
                actor_user_id=user_id,
                actor_role="customer",
                action="access_denied",
                outcome="failure",
                target_type="account",
                target_id=account_id,
                metadata={"path": request_path, "reason": "account_ownership_required"},
            )
            raise AccountOwnershipRequiredError()

        rows, total_count = ledger_repo.list_account_transactions(
            conn,
            account_id=account_id,
            transaction_type=tx_type,
            start_date=resolved_start,
            end_date=resolved_end,
            page=page,
            page_size=page_size,
        )

    items = [
        TransactionHistoryItemResponse(
            id=r["id"],
            account_id=r["account_id"],
            transaction_type=r["transaction_type"],
            amount=format_cents_to_usd(int(r["amount_cents"])),
            balance_after=format_cents_to_usd(int(r["balance_after_cents"])),
            currency=r["currency"],
            transfer_id=r["transfer_id"],
            counterparty_account_id=r["counterparty_account_id"],
            counterparty_account_number=r["counterparty_account_number"],
            description=r["description"],
            created_at=r["created_at"],
        )
        for r in rows
    ]

    return TransactionHistoryResponse(
        items=items,
        pagination=PaginationMeta.build(
            page=page,
            page_size=page_size,
            total_count=total_count,
        ),
    )
