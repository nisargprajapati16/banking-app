from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.api.deps import get_db
from app.db.connection import DatabaseManager

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: DatabaseManager = Depends(get_db)) -> JSONResponse:
    if db.ping():
        return JSONResponse(
            status_code=status.HTTP_200_OK,
            content={"status": "ok", "database": "connected"},
        )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "error", "database": "error"},
    )
