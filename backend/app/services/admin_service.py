from __future__ import annotations

import json
import sqlite3

from app.core.exceptions import (
    AccountNotFoundError,
    InvalidAccountStateError,
    ValidationDomainError,
)
from app.core.money import format_cents_to_usd
from app.core.security import utc_now_iso
from app.db.connection import DatabaseManager
from app.repositories import account_repo, audit_repo
from app.schemas.admin import (
    AdminAccountListResponse,
    AdminAccountOwner,
    AdminAccountResponse,
    AuditLogListResponse,
    AuditLogResponse,
)
from app.schemas.common import PaginationMeta, parse_date_range
from app.services import audit_service


def _row_to_admin_account(row: sqlite3.Row) -> AdminAccountResponse:
    return AdminAccountResponse(
        id=row["id"],
        account_number=row["account_number"],
        account_type=row["account_type"],
        nickname=row["nickname"],
        status=row["status"],
        balance=format_cents_to_usd(int(row["balance_cents"])),
        currency=row["currency"],
        owner=AdminAccountOwner(
            id=row["owner_id"],
            full_name=row["owner_full_name"],
            email=row["owner_email"],
        ),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def list_accounts(
    db: DatabaseManager,
    *,
    status: str | None,
    account_type: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> AdminAccountListResponse:
    normalized_search: str | None = None
    if search is not None:
        trimmed = search.strip()
        if len(trimmed) > 100:
            raise ValidationDomainError(
                message="search must be at most 100 characters.",
                details=[
                    {"field": "search", "reason": "Must be at most 100 characters."}
                ],
            )
        normalized_search = trimmed if trimmed else None

    with db.read_connection() as conn:
        rows, total_count = account_repo.list_admin_accounts(
            conn,
            status=status,
            account_type=account_type,
            search=normalized_search,
            page=page,
            page_size=page_size,
        )

    return AdminAccountListResponse(
        items=[_row_to_admin_account(r) for r in rows],
        pagination=PaginationMeta.build(
            page=page,
            page_size=page_size,
            total_count=total_count,
        ),
    )


def freeze_account(
    db: DatabaseManager,
    *,
    admin_id: str,
    account_id: str,
    reason: str,
) -> AdminAccountResponse:
    now = utc_now_iso()
    with db.write_transaction() as conn:
        account_row = account_repo.get_by_id(conn, account_id)
        if account_row is None:
            raise AccountNotFoundError()

        if account_row["status"] == "frozen":
            raise InvalidAccountStateError("Account is already frozen.")

        updated = account_repo.update_status(
            conn,
            account_id=account_id,
            expected_status="active",
            new_status="frozen",
            updated_at=now,
        )
        if not updated:
            raise InvalidAccountStateError("Account is already frozen.")

        audit_service.record_in_tx(
            conn,
            actor_user_id=admin_id,
            actor_role="admin",
            action="account_frozen",
            outcome="success",
            target_type="account",
            target_id=account_id,
            metadata={
                "account_number": account_row["account_number"],
                "previous_status": "active",
                "new_status": "frozen",
                "reason": reason,
            },
            created_at=now,
        )
        admin_row = account_repo.get_admin_account_by_id(conn, account_id)
        assert admin_row is not None

    return _row_to_admin_account(admin_row)


def unfreeze_account(
    db: DatabaseManager,
    *,
    admin_id: str,
    account_id: str,
    reason: str,
) -> AdminAccountResponse:
    now = utc_now_iso()
    with db.write_transaction() as conn:
        account_row = account_repo.get_by_id(conn, account_id)
        if account_row is None:
            raise AccountNotFoundError()

        if account_row["status"] == "active":
            raise InvalidAccountStateError("Account is already active.")

        updated = account_repo.update_status(
            conn,
            account_id=account_id,
            expected_status="frozen",
            new_status="active",
            updated_at=now,
        )
        if not updated:
            raise InvalidAccountStateError("Account is already active.")

        audit_service.record_in_tx(
            conn,
            actor_user_id=admin_id,
            actor_role="admin",
            action="account_unfrozen",
            outcome="success",
            target_type="account",
            target_id=account_id,
            metadata={
                "account_number": account_row["account_number"],
                "previous_status": "frozen",
                "new_status": "active",
                "reason": reason,
            },
            created_at=now,
        )
        admin_row = account_repo.get_admin_account_by_id(conn, account_id)
        assert admin_row is not None

    return _row_to_admin_account(admin_row)


def list_audit_logs(
    db: DatabaseManager,
    *,
    action: str | None,
    outcome: str | None,
    actor_id: str | None,
    target_id: str | None,
    start_date: str | None,
    end_date: str | None,
    page: int,
    page_size: int,
) -> AuditLogListResponse:
    resolved_start, resolved_end = parse_date_range(start_date, end_date)

    normalized_actor = actor_id.strip() if actor_id and actor_id.strip() else None
    normalized_target = target_id.strip() if target_id and target_id.strip() else None

    with db.read_connection() as conn:
        rows, total_count = audit_repo.list_audit_logs(
            conn,
            action=action,
            outcome=outcome,
            actor_id=normalized_actor,
            target_id=normalized_target,
            start_date=resolved_start,
            end_date=resolved_end,
            page=page,
            page_size=page_size,
        )

    items = [
        AuditLogResponse(
            id=r["id"],
            actor_user_id=r["actor_user_id"],
            actor_role=r["actor_role"],
            action=r["action"],
            outcome=r["outcome"],
            target_type=r["target_type"],
            target_id=r["target_id"],
            metadata=json.loads(r["metadata_json"]) if r["metadata_json"] else {},
            created_at=r["created_at"],
        )
        for r in rows
    ]

    return AuditLogListResponse(
        items=items,
        pagination=PaginationMeta.build(
            page=page,
            page_size=page_size,
            total_count=total_count,
        ),
    )
