from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import get_db, require_admin
from app.db.connection import DatabaseManager
from app.schemas.account import AccountType
from app.schemas.admin import (
    AdminAccountListResponse,
    AdminAccountResponse,
    AuditAction,
    AuditLogListResponse,
    FreezeReasonRequest,
)
from app.services import admin_service
from app.services.auth_service import AuthenticatedUser

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get(
    "/accounts",
    response_model=AdminAccountListResponse,
    status_code=status.HTTP_200_OK,
)
def list_all_accounts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    account_status: Literal["active", "frozen"] | None = Query(
        default=None, alias="status"
    ),
    account_type: AccountType | None = Query(default=None),
    search: str | None = Query(default=None),
    _admin: AuthenticatedUser = Depends(require_admin),
    db: DatabaseManager = Depends(get_db),
) -> AdminAccountListResponse:
    return admin_service.list_accounts(
        db,
        status=account_status,
        account_type=account_type,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/accounts/{account_id}/freeze",
    response_model=AdminAccountResponse,
    status_code=status.HTTP_200_OK,
)
def freeze_account(
    account_id: str,
    payload: FreezeReasonRequest,
    admin: AuthenticatedUser = Depends(require_admin),
    db: DatabaseManager = Depends(get_db),
) -> AdminAccountResponse:
    return admin_service.freeze_account(
        db,
        admin_id=admin.id,
        account_id=account_id,
        reason=payload.reason,
    )


@router.post(
    "/accounts/{account_id}/unfreeze",
    response_model=AdminAccountResponse,
    status_code=status.HTTP_200_OK,
)
def unfreeze_account(
    account_id: str,
    payload: FreezeReasonRequest,
    admin: AuthenticatedUser = Depends(require_admin),
    db: DatabaseManager = Depends(get_db),
) -> AdminAccountResponse:
    return admin_service.unfreeze_account(
        db,
        admin_id=admin.id,
        account_id=account_id,
        reason=payload.reason,
    )


@router.get(
    "/audit-logs",
    response_model=AuditLogListResponse,
    status_code=status.HTTP_200_OK,
)
def list_audit_logs(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    action: AuditAction | None = Query(default=None),
    outcome: Literal["success", "failure"] | None = Query(default=None),
    actor_id: str | None = Query(default=None),
    target_id: str | None = Query(default=None),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    _admin: AuthenticatedUser = Depends(require_admin),
    db: DatabaseManager = Depends(get_db),
) -> AuditLogListResponse:
    return admin_service.list_audit_logs(
        db,
        action=action,
        outcome=outcome,
        actor_id=actor_id,
        target_id=target_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )
