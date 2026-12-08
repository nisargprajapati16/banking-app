from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass

import jwt

from app.core.config import Settings
from app.core.exceptions import (
    AppError,
    EmailAlreadyExistsError,
    InvalidCredentialsError,
    InvalidTokenError,
    TokenExpiredError,
    TokenRevokedError,
)
from app.core.security import (
    create_access_token,
    decode_access_token,
    format_utc_iso,
    hash_password,
    utc_now_iso,
    verify_password,
)
from app.db.connection import DatabaseManager
from app.repositories import session_repo, user_repo
from app.schemas.auth import (
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    RegisterRequest,
    RegisterResponse,
    UserResponse,
    normalize_valid_email,
    validate_password_complexity,
)
from app.services import audit_service


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str
    email: str
    full_name: str
    date_of_birth: str | None
    role: str
    created_at: str
    session_id: str


def _row_to_user_response(row: sqlite3.Row) -> UserResponse:
    return UserResponse(
        id=row["id"],
        full_name=row["full_name"],
        email=row["email"],
        date_of_birth=row["date_of_birth"],
        role=row["role"],
        created_at=row["created_at"],
    )


def register_customer(
    db: DatabaseManager,
    settings: Settings,
    req: RegisterRequest,
) -> RegisterResponse:
    password_hash = hash_password(req.password, rounds=settings.bcrypt_rounds)
    user_id = str(uuid.uuid4())
    now = utc_now_iso()

    try:
        with db.write_transaction() as conn:
            existing = user_repo.get_by_email(conn, req.email)
            if existing is not None:
                raise EmailAlreadyExistsError()

            user_row = user_repo.create_user(
                conn,
                user_id=user_id,
                email=req.email,
                full_name=req.full_name,
                date_of_birth=req.date_of_birth,
                password_hash=password_hash,
                role="customer",
                created_at=now,
            )
            audit_service.record_in_tx(
                conn,
                actor_user_id=user_id,
                actor_role="customer",
                action="user_registered",
                outcome="success",
                target_type="user",
                target_id=user_id,
                metadata={"email": req.email, "role": "customer"},
                created_at=now,
            )
    except sqlite3.IntegrityError as exc:
        raise EmailAlreadyExistsError() from exc

    return RegisterResponse(user=_row_to_user_response(user_row))


def login(
    db: DatabaseManager,
    settings: Settings,
    req: LoginRequest,
) -> LoginResponse:
    with db.read_connection() as conn:
        user_row = user_repo.get_by_email(conn, req.email)

    if user_row is None or not verify_password(req.password, user_row["password_hash"]):
        audit_service.record_standalone(
            db,
            actor_user_id=user_row["id"] if user_row is not None else None,
            actor_role=user_row["role"] if user_row is not None else "anonymous",
            action="login_failed",
            outcome="failure",
            target_type="user" if user_row is not None else None,
            target_id=user_row["id"] if user_row is not None else None,
            metadata={"email": req.email, "reason": "invalid_credentials"},
        )
        raise InvalidCredentialsError()

    session_id = str(uuid.uuid4())
    now = utc_now_iso()
    token, expires_dt = create_access_token(
        user_id=user_row["id"],
        session_id=session_id,
        role=user_row["role"],
        secret_key=settings.jwt_secret_key,
        expires_in=settings.jwt_access_token_expire_seconds,
        algorithm=settings.jwt_algorithm,
    )
    expires_at = format_utc_iso(expires_dt)

    with db.write_transaction() as conn:
        session_repo.create_session(
            conn,
            session_id=session_id,
            user_id=user_row["id"],
            expires_at=expires_at,
            created_at=now,
        )
        audit_service.record_in_tx(
            conn,
            actor_user_id=user_row["id"],
            actor_role=user_row["role"],
            action="login_succeeded",
            outcome="success",
            target_type="session",
            target_id=session_id,
            metadata={"email": user_row["email"], "role": user_row["role"]},
            created_at=now,
        )

    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_in=settings.jwt_access_token_expire_seconds,
        user=_row_to_user_response(user_row),
    )


def authenticate_token(
    db: DatabaseManager,
    settings: Settings,
    token: str,
) -> AuthenticatedUser:
    try:
        payload = decode_access_token(
            token,
            secret_key=settings.jwt_secret_key,
            algorithm=settings.jwt_algorithm,
        )
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError() from exc
    except jwt.PyJWTError as exc:
        raise InvalidTokenError() from exc

    session_id = payload.get("jti")
    user_id = payload.get("sub")
    if not isinstance(session_id, str) or not isinstance(user_id, str):
        raise InvalidTokenError()

    with db.read_connection() as conn:
        row = session_repo.get_session_with_user(conn, session_id)

    if row is None or row["session_user_id"] != user_id:
        raise InvalidTokenError()

    if row["session_revoked_at"] is not None:
        raise TokenRevokedError()

    if row["session_expires_at"] <= utc_now_iso():
        raise TokenExpiredError()

    return AuthenticatedUser(
        id=row["user_id"],
        email=row["email"],
        full_name=row["full_name"],
        date_of_birth=row["date_of_birth"],
        role=row["role"],
        created_at=row["user_created_at"],
        session_id=row["session_id"],
    )


def logout(db: DatabaseManager, current_user: AuthenticatedUser) -> LogoutResponse:
    now = utc_now_iso()
    try:
        with db.write_transaction() as conn:
            revoked = session_repo.revoke_session(
                conn,
                session_id=current_user.session_id,
                revoked_at=now,
            )
            if not revoked:
                raise TokenRevokedError()
            audit_service.record_in_tx(
                conn,
                actor_user_id=current_user.id,
                actor_role=current_user.role,
                action="logout",
                outcome="success",
                target_type="session",
                target_id=current_user.session_id,
                metadata={"email": current_user.email},
                created_at=now,
            )
    except AppError:
        raise

    return LogoutResponse(message="Logged out successfully.")


def seed_admin(
    db: DatabaseManager,
    *,
    email: str,
    password: str,
    full_name: str = "System Administrator",
    bcrypt_rounds: int = 12,
) -> bool:
    """Idempotently provision an admin user. Returns True if created, False if already exists."""
    normalized_email = normalize_valid_email(email)
    validate_password_complexity(password)
    trimmed_name = full_name.strip() or "System Administrator"
    if len(trimmed_name) > 120:
        trimmed_name = trimmed_name[:120]

    password_hash = hash_password(password, rounds=bcrypt_rounds)
    admin_id = str(uuid.uuid4())
    now = utc_now_iso()

    with db.write_transaction() as conn:
        existing = user_repo.get_by_email(conn, normalized_email)
        if existing is not None:
            return False

        user_repo.create_user(
            conn,
            user_id=admin_id,
            email=normalized_email,
            full_name=trimmed_name,
            date_of_birth=None,
            password_hash=password_hash,
            role="admin",
            created_at=now,
        )
        audit_service.record_in_tx(
            conn,
            actor_user_id=admin_id,
            actor_role="system",
            action="user_registered",
            outcome="success",
            target_type="user",
            target_id=admin_id,
            metadata={
                "email": normalized_email,
                "role": "admin",
                "source": "bootstrap",
            },
            created_at=now,
        )
    return True


def seed_admin_if_configured(db: DatabaseManager, settings: Settings) -> bool:
    """Seed bootstrap admin if both BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD are set."""
    email = (settings.bootstrap_admin_email or "").strip()
    password = settings.bootstrap_admin_password or ""
    if not email or not password:
        return False
    return seed_admin(
        db,
        email=email,
        password=password,
        full_name=settings.bootstrap_admin_name,
        bcrypt_rounds=settings.bcrypt_rounds,
    )
