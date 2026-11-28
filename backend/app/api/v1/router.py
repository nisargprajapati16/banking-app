from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import accounts, admin, auth, health, transfers

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(accounts.router)
api_router.include_router(transfers.router)
api_router.include_router(admin.router)
