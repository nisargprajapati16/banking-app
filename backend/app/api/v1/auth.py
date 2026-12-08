from __future__ import annotations

from fastapi import APIRouter, Depends, status

from app.api.deps import get_current_user, get_db, get_settings_dep
from app.core.config import Settings
from app.db.connection import DatabaseManager
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    RegisterRequest,
    RegisterResponse,
    UserResponse,
)
from app.services import auth_service
from app.services.auth_service import AuthenticatedUser

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    db: DatabaseManager = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> RegisterResponse:
    return auth_service.register_customer(db, settings, payload)


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
)
def login(
    payload: LoginRequest,
    db: DatabaseManager = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> LoginResponse:
    return auth_service.login(db, settings, payload)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
def me(current_user: AuthenticatedUser = Depends(get_current_user)) -> UserResponse:
    return UserResponse(
        id=current_user.id,
        full_name=current_user.full_name,
        email=current_user.email,
        date_of_birth=current_user.date_of_birth,
        role=current_user.role,  # type: ignore[arg-type]
        created_at=current_user.created_at,
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
)
def logout(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
) -> LogoutResponse:
    return auth_service.logout(db, current_user)
