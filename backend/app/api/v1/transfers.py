from __future__ import annotations

from fastapi import APIRouter, Depends, Header, status
from fastapi.responses import JSONResponse

from app.api.deps import get_db, require_customer
from app.core.exceptions import IdempotencyKeyRequiredError
from app.db.connection import DatabaseManager
from app.schemas.transfer import CreateTransferRequest, CreateTransferResponse
from app.services import transfer_service
from app.services.auth_service import AuthenticatedUser

router = APIRouter(prefix="/transfers", tags=["transfers"])


@router.post(
    "",
    response_model=CreateTransferResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_transfer(
    payload: CreateTransferRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(require_customer),
    db: DatabaseManager = Depends(get_db),
) -> JSONResponse:
    if idempotency_key is None:
        raise IdempotencyKeyRequiredError()
    trimmed_key = idempotency_key.strip()
    if not trimmed_key or len(trimmed_key) > 128:
        raise IdempotencyKeyRequiredError()

    response, status_code = transfer_service.execute_transfer(
        db,
        user_id=current_user.id,
        idempotency_key=trimmed_key,
        req=payload,
    )
    return JSONResponse(status_code=status_code, content=response.model_dump())
