from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.deps import get_db, require_customer
from app.db.connection import DatabaseManager
from app.schemas.account import (
    AccountListResponse,
    AccountResponse,
    CreateAccountRequest,
)
from app.schemas.transaction import (
    DepositWithdrawRequest,
    DepositWithdrawResponse,
    TransactionHistoryResponse,
)
from app.services import account_service, ledger_service
from app.services.auth_service import AuthenticatedUser

router = APIRouter(prefix="/accounts", tags=["accounts"])


@router.post(
    "",
    response_model=AccountResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_account(
    payload: CreateAccountRequest,
    current_user: AuthenticatedUser = Depends(require_customer),
    db: DatabaseManager = Depends(get_db),
) -> AccountResponse:
    return account_service.create_account(
        db,
        user_id=current_user.id,
        req=payload,
    )


@router.get(
    "",
    response_model=AccountListResponse,
    status_code=status.HTTP_200_OK,
)
def list_accounts(
    current_user: AuthenticatedUser = Depends(require_customer),
    db: DatabaseManager = Depends(get_db),
) -> AccountListResponse:
    return account_service.list_user_accounts(db, user_id=current_user.id)


@router.get(
    "/{account_id}",
    response_model=AccountResponse,
    status_code=status.HTTP_200_OK,
)
def get_account(
    account_id: str,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_customer),
    db: DatabaseManager = Depends(get_db),
) -> AccountResponse:
    return account_service.get_user_account(
        db,
        user_id=current_user.id,
        user_role=current_user.role,
        account_id=account_id,
        request_path=request.url.path,
    )


@router.post(
    "/{account_id}/deposit",
    response_model=DepositWithdrawResponse,
    status_code=status.HTTP_201_CREATED,
)
def deposit(
    account_id: str,
    payload: DepositWithdrawRequest,
    current_user: AuthenticatedUser = Depends(require_customer),
    db: DatabaseManager = Depends(get_db),
) -> DepositWithdrawResponse:
    return ledger_service.deposit(
        db,
        user_id=current_user.id,
        account_id=account_id,
        req=payload,
    )


@router.post(
    "/{account_id}/withdraw",
    response_model=DepositWithdrawResponse,
    status_code=status.HTTP_201_CREATED,
)
def withdraw(
    account_id: str,
    payload: DepositWithdrawRequest,
    current_user: AuthenticatedUser = Depends(require_customer),
    db: DatabaseManager = Depends(get_db),
) -> DepositWithdrawResponse:
    return ledger_service.withdraw(
        db,
        user_id=current_user.id,
        account_id=account_id,
        req=payload,
    )


@router.get(
    "/{account_id}/transactions",
    response_model=TransactionHistoryResponse,
    status_code=status.HTTP_200_OK,
)
def list_account_transactions(
    account_id: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    tx_type: Literal[
        "deposit", "withdrawal", "transfer_out", "transfer_in", "transfer"
    ]
    | None = Query(default=None, alias="type"),
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(require_customer),
    db: DatabaseManager = Depends(get_db),
) -> TransactionHistoryResponse:
    return ledger_service.list_transactions(
        db,
        user_id=current_user.id,
        account_id=account_id,
        page=page,
        page_size=page_size,
        tx_type=tx_type,
        start_date=start_date,
        end_date=end_date,
        request_path=request.url.path,
    )
