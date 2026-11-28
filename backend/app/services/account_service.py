from __future__ import annotations

import sqlite3
import uuid

from app.core.exceptions import AccountNotFoundError, AccountOwnershipRequiredError
from app.core.money import format_cents_to_usd
from app.core.security import utc_now_iso
from app.db.connection import DatabaseManager
from app.repositories import account_repo
from app.schemas.account import (
    AccountListResponse,
    AccountResponse,
    CreateAccountRequest,
)
from app.services import audit_service


def row_to_account_response(row: sqlite3.Row) -> AccountResponse:
    return AccountResponse(
        id=row["id"],
        user_id=row["user_id"],
        account_number=row["account_number"],
        account_type=row["account_type"],
        nickname=row["nickname"],
        status=row["status"],
        balance=format_cents_to_usd(int(row["balance_cents"])),
        currency=row["currency"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_account(
    db: DatabaseManager,
    *,
    user_id: str,
    req: CreateAccountRequest,
) -> AccountResponse:
    account_id = str(uuid.uuid4())
    now = utc_now_iso()

    with db.write_transaction() as conn:
        account_number = account_repo.allocate_next_account_number(conn)
        account_row = account_repo.create_account(
            conn,
            account_id=account_id,
            user_id=user_id,
            account_number=account_number,
            account_type=req.account_type,
            nickname=req.nickname,
            created_at=now,
        )
        audit_service.record_in_tx(
            conn,
            actor_user_id=user_id,
            actor_role="customer",
            action="account_created",
            outcome="success",
            target_type="account",
            target_id=account_id,
            metadata={
                "account_number": account_number,
                "account_type": req.account_type,
                "nickname": req.nickname,
            },
            created_at=now,
        )

    return row_to_account_response(account_row)


def list_user_accounts(db: DatabaseManager, *, user_id: str) -> AccountListResponse:
    with db.read_connection() as conn:
        rows = account_repo.list_by_user(conn, user_id)
    return AccountListResponse(items=[row_to_account_response(r) for r in rows])


def get_user_account(
    db: DatabaseManager,
    *,
    user_id: str,
    user_role: str,
    account_id: str,
    request_path: str,
) -> AccountResponse:
    with db.read_connection() as conn:
        row = account_repo.get_by_id(conn, account_id)

    if row is None:
        raise AccountNotFoundError()

    if row["user_id"] != user_id:
        audit_service.record_standalone(
            db,
            actor_user_id=user_id,
            actor_role=user_role,
            action="access_denied",
            outcome="failure",
            target_type="account",
            target_id=account_id,
            metadata={"path": request_path, "reason": "account_ownership_required"},
        )
        raise AccountOwnershipRequiredError()

    return row_to_account_response(row)
