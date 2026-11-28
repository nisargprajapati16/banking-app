from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.cli import main as cli_main
from app.core.config import Settings
from app.db.connection import DatabaseManager
from tests.conftest import register_and_login, seed_and_login_admin


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected"}


def test_cors_origins_parsing() -> None:
    settings = Settings(
        jwt_secret_key="test-secret-key-at-least-32-characters-long",
        cors_origins="http://localhost:3000, http://localhost:5173",
    )
    assert settings.cors_origins_list == [
        "http://localhost:3000",
        "http://localhost:5173",
    ]


def test_missing_jwt_secret_key_fails_boot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_register_happy_path_and_normalization(
    client: TestClient, db: DatabaseManager
) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "  Alice Morgan  ",
            "email": "  Alice@Example.com ",
            "password": "SecurePass123",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    user = data["user"]
    assert user["full_name"] == "Alice Morgan"
    assert user["email"] == "alice@example.com"
    assert user["role"] == "customer"
    assert "password" not in user
    assert "password_hash" not in user

    with db.read_connection() as conn:
        audit_row = conn.execute(
            "SELECT * FROM audit_logs WHERE action = 'user_registered' AND target_id = ?",
            (user["id"],),
        ).fetchone()
        assert audit_row is not None
        assert audit_row["outcome"] == "success"
        assert "SecurePass123" not in audit_row["metadata_json"]


def test_register_duplicate_email_case_insensitive(client: TestClient) -> None:
    first = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Morgan",
            "email": "alice@example.com",
            "password": "SecurePass123",
        },
    )
    assert first.status_code == 201

    dup = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Two",
            "email": "ALICE@example.com",
            "password": "SecurePass123",
        },
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "EMAIL_ALREADY_EXISTS"


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("not-an-email", "SecurePass123"),
        ("alice@example.com", "short1"),
        ("alice@example.com", "12345678"),
        ("alice@example.com", "abcdefgh"),
    ],
)
def test_register_validation_errors(
    client: TestClient, email: str, password: str
) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Alice", "email": email, "password": password},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert len(body["error"]["details"]) >= 1


def test_register_rejects_role_escalation(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Mallory",
            "email": "mallory@example.com",
            "password": "SecurePass123",
            "role": "admin",
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_login_generic_invalid_credentials_and_audit(
    client: TestClient, db: DatabaseManager
) -> None:
    register_and_login(client, full_name="Alice", email="alice@example.com")

    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword1"},
    )
    unknown_email = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword1"},
    )

    assert wrong_pw.status_code == 401
    assert unknown_email.status_code == 401
    assert wrong_pw.json() == unknown_email.json()
    assert wrong_pw.json()["error"]["code"] == "INVALID_CREDENTIALS"

    with db.read_connection() as conn:
        failed_logs = conn.execute(
            "SELECT * FROM audit_logs WHERE action = 'login_failed'"
        ).fetchall()
        assert len(failed_logs) == 2
        for row in failed_logs:
            assert row["outcome"] == "failure"
            assert "WrongPassword1" not in row["metadata_json"]


def test_me_and_token_validation(
    client: TestClient, test_settings: Settings
) -> None:
    auth = register_and_login(client, full_name="Alice", email="alice@example.com")

    me_ok = client.get("/api/v1/auth/me", headers=auth["headers"])
    assert me_ok.status_code == 200
    assert me_ok.json()["email"] == "alice@example.com"
    assert "password_hash" not in me_ok.json()

    # No token
    assert client.get("/api/v1/auth/me").status_code == 401

    # Tampered token
    bad_resp = client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer invalid.jwt.token"}
    )
    assert bad_resp.status_code == 401
    assert bad_resp.json()["error"]["code"] == "INVALID_TOKEN"

    # Expired token
    now = datetime.now(timezone.utc)
    expired_token = jwt.encode(
        {
            "sub": auth["user"]["id"],
            "jti": "00000000-0000-0000-0000-000000000000",
            "role": "customer",
            "iat": int((now - timedelta(hours=2)).timestamp()),
            "exp": int((now - timedelta(hours=1)).timestamp()),
        },
        test_settings.jwt_secret_key,
        algorithm=test_settings.jwt_algorithm,
    )
    exp_resp = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert exp_resp.status_code == 401
    assert exp_resp.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_logout_revokes_session_and_role_boundaries(
    client: TestClient, db: DatabaseManager
) -> None:
    customer = register_and_login(
        client, full_name="Alice", email="alice@example.com"
    )
    admin = seed_and_login_admin(client, db)

    # Customer cannot access admin endpoint
    cust_admin_resp = client.get(
        "/api/v1/admin/accounts", headers=customer["headers"]
    )
    assert cust_admin_resp.status_code == 403
    assert cust_admin_resp.json()["error"]["code"] == "FORBIDDEN"

    # Admin cannot access customer banking endpoints
    admin_cust_resp = client.post(
        "/api/v1/accounts",
        json={"account_type": "checking"},
        headers=admin["headers"],
    )
    assert admin_cust_resp.status_code == 403
    assert admin_cust_resp.json()["error"]["code"] == "FORBIDDEN"

    # Logout revokes token immediately
    logout_resp = client.post("/api/v1/auth/logout", headers=customer["headers"])
    assert logout_resp.status_code == 200
    assert logout_resp.json() == {"message": "Logged out successfully."}

    after_logout = client.get("/api/v1/auth/me", headers=customer["headers"])
    assert after_logout.status_code == 401
    assert after_logout.json()["error"]["code"] == "TOKEN_REVOKED"

    # Protected endpoints also reject revoked token
    accounts_after_logout = client.get(
        "/api/v1/accounts", headers=customer["headers"]
    )
    assert accounts_after_logout.status_code == 401
    assert accounts_after_logout.json()["error"]["code"] == "TOKEN_REVOKED"


def test_cli_init_db_and_seed_admin_idempotent(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli_db = tmp_path / "cli_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(cli_db))
    monkeypatch.setenv("BOOTSTRAP_ADMIN_EMAIL", "cliadmin@bank.local")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "CliAdmin123")
    monkeypatch.setenv("BCRYPT_ROUNDS", "4")

    assert cli_main(["init-db"]) == 0
    assert os.path.exists(cli_db)
    assert cli_main(["seed-admin"]) == 0
    # Second invocation must be idempotent
    assert cli_main(["seed-admin"]) == 0

    mgr = DatabaseManager(str(cli_db))
    with mgr.read_connection() as conn:
        admins = conn.execute(
            "SELECT * FROM users WHERE email = 'cliadmin@bank.local'"
        ).fetchall()
        assert len(admins) == 1
        assert admins[0]["role"] == "admin"
