from __future__ import annotations

import secrets
from pathlib import Path
from typing import Any

import pytest
from app.core.config import Settings
from app.db.connection import DatabaseManager
from app.main import create_app
from app.services import auth_service
from fastapi.testclient import TestClient


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "test_banking.db"


@pytest.fixture()
def jwt_secret() -> str:
    return secrets.token_urlsafe(32)


@pytest.fixture()
def test_settings(db_path: Path, jwt_secret: str) -> Settings:
    return Settings(
        app_env="test",
        database_path=str(db_path),
        jwt_secret_key=jwt_secret,
        jwt_access_token_expire_seconds=3600,
        bcrypt_rounds=4,
        cors_origins="http://localhost:3000,http://localhost:5173",
    )


@pytest.fixture()
def app(test_settings: Settings):
    return create_app(test_settings)


@pytest.fixture()
def client(app) -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db(app) -> DatabaseManager:
    return app.state.db


def register_and_login(
    client: TestClient,
    *,
    full_name: str,
    email: str,
    password: str = "SecurePass123",
    date_of_birth: str = "1995-05-15",
) -> dict[str, Any]:
    reg_resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": full_name,
            "email": email,
            "date_of_birth": date_of_birth,
            "password": password,
        },
    )
    assert reg_resp.status_code == 201, reg_resp.text
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200, login_resp.text
    data = login_resp.json()
    return {
        "user": data["user"],
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


def seed_and_login_admin(
    client: TestClient,
    db: DatabaseManager,
    *,
    email: str = "admin@bank.local",
    password: str = "AdminPass123",
    full_name: str = "System Administrator",
) -> dict[str, Any]:
    auth_service.seed_admin(
        db,
        email=email,
        password=password,
        full_name=full_name,
        bcrypt_rounds=4,
    )
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200, login_resp.text
    data = login_resp.json()
    return {
        "user": data["user"],
        "token": data["access_token"],
        "headers": {"Authorization": f"Bearer {data['access_token']}"},
    }


def open_account(
    client: TestClient,
    headers: dict[str, str],
    *,
    account_type: str = "checking",
    nickname: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"account_type": account_type}
    if nickname is not None:
        payload["nickname"] = nickname
    resp = client.post("/api/v1/accounts", json=payload, headers=headers)
    assert resp.status_code == 201, resp.text
    return resp.json()


def deposit_funds(
    client: TestClient,
    headers: dict[str, str],
    account_id: str,
    amount: str | float,
    description: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"amount": amount}
    if description is not None:
        payload["description"] = description
    resp = client.post(
        f"/api/v1/accounts/{account_id}/deposit",
        json=payload,
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()
