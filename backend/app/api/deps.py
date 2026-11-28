from __future__ import annotations

from fastapi import Depends, Request

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthenticatedError
from app.db.connection import DatabaseManager
from app.services import audit_service, auth_service
from app.services.auth_service import AuthenticatedUser


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


def get_db(request: Request) -> DatabaseManager:
    return request.app.state.db


def get_current_user(
    request: Request,
    db: DatabaseManager = Depends(get_db),
    settings: Settings = Depends(get_settings_dep),
) -> AuthenticatedUser:
    auth_header = request.headers.get("Authorization")
    if not auth_header:
        raise UnauthenticatedError()

    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise UnauthenticatedError("Invalid Authorization header format.")

    token = parts[1].strip()
    return auth_service.authenticate_token(db, settings, token)


def require_customer(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
) -> AuthenticatedUser:
    if current_user.role != "customer":
        audit_service.record_standalone(
            db,
            actor_user_id=current_user.id,
            actor_role=current_user.role,
            action="access_denied",
            outcome="failure",
            target_type="system",
            target_id=None,
            metadata={"path": request.url.path, "reason": "customer_role_required"},
        )
        raise ForbiddenError("Customer role is required for this operation.")
    return current_user


def require_admin(
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: DatabaseManager = Depends(get_db),
) -> AuthenticatedUser:
    if current_user.role != "admin":
        audit_service.record_standalone(
            db,
            actor_user_id=current_user.id,
            actor_role=current_user.role,
            action="access_denied",
            outcome="failure",
            target_type="system",
            target_id=None,
            metadata={"path": request.url.path, "reason": "admin_role_required"},
        )
        raise ForbiddenError("Administrator role is required for this operation.")
    return current_user
