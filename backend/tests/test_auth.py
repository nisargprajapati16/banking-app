from __future__ import annotations

import json
import os
import secrets
import sqlite3
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt
import pytest
from app.cli import main as cli_main
from app.core.config import Settings
from app.core.security import hash_password, utc_now_iso
from app.db.connection import DatabaseManager
from app.main import create_app
from app.schemas import auth as auth_schemas
from app.schemas.auth import validate_date_of_birth
from fastapi.testclient import TestClient
from pydantic import ValidationError

from tests.conftest import (
    deposit_funds,
    open_account,
    register_and_login,
    seed_and_login_admin,
)


def test_health_endpoint(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok", "database": "connected"}


def test_cors_origins_parsing() -> None:
    settings = Settings(
        jwt_secret_key=secrets.token_urlsafe(32),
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
            "date_of_birth": "1995-05-15",
            "password": "SecurePass123",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    user = data["user"]
    assert user["full_name"] == "Alice Morgan"
    assert user["email"] == "alice@example.com"
    assert user["date_of_birth"] == "1995-05-15"
    assert user["role"] == "customer"
    assert "password" not in user
    assert "password_hash" not in user

    with db.read_connection() as conn:
        user_row = conn.execute(
            "SELECT date_of_birth FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
        assert user_row is not None
        assert user_row["date_of_birth"] == "1995-05-15"

        audit_row = conn.execute(
            "SELECT * FROM audit_logs WHERE action = 'user_registered' AND target_id = ?",
            (user["id"],),
        ).fetchone()
        assert audit_row is not None
        assert audit_row["outcome"] == "success"
        assert "SecurePass123" not in audit_row["metadata_json"]
        assert "1995-05-15" not in audit_row["metadata_json"]
        assert "date_of_birth" not in audit_row["metadata_json"]


def test_register_duplicate_email_case_insensitive(client: TestClient) -> None:
    first = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Morgan",
            "email": "alice@example.com",
            "date_of_birth": "1995-05-15",
            "password": "SecurePass123",
        },
    )
    assert first.status_code == 201

    dup = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Two",
            "email": "ALICE@example.com",
            "date_of_birth": "1995-05-15",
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
        json={
            "full_name": "Alice",
            "email": email,
            "date_of_birth": "1995-05-15",
            "password": password,
        },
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
            "date_of_birth": "1995-05-15",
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


def test_me_and_token_validation(client: TestClient, test_settings: Settings) -> None:
    auth = register_and_login(
        client,
        full_name="Alice",
        email="alice@example.com",
        date_of_birth="1995-05-15",
    )
    assert auth["user"]["date_of_birth"] == "1995-05-15"

    me_ok = client.get("/api/v1/auth/me", headers=auth["headers"])
    assert me_ok.status_code == 200
    assert me_ok.json()["email"] == "alice@example.com"
    assert me_ok.json()["date_of_birth"] == "1995-05-15"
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
    now = datetime.now(UTC)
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
    customer = register_and_login(client, full_name="Alice", email="alice@example.com")
    admin = seed_and_login_admin(client, db)

    # Customer cannot access admin endpoint
    cust_admin_resp = client.get("/api/v1/admin/accounts", headers=customer["headers"])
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
    accounts_after_logout = client.get("/api/v1/accounts", headers=customer["headers"])
    assert accounts_after_logout.status_code == 401
    assert accounts_after_logout.json()["error"]["code"] == "TOKEN_REVOKED"


def test_cli_init_db_and_seed_admin_idempotent(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli_db = tmp_path / "cli_test.db"
    ephemeral_pw = f"TestA1{secrets.token_urlsafe(12)}"
    monkeypatch.setenv("DATABASE_PATH", str(cli_db))
    monkeypatch.setenv("BOOTSTRAP_ADMIN_EMAIL", "cliadmin@bank.local")
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", ephemeral_pw)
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
        assert admins[0]["date_of_birth"] is None


def _ephemeral_password() -> str:
    return f"ValidA1{secrets.token_urlsafe(10)}"


def test_register_dob_missing_returns_422_and_creates_no_user(
    client: TestClient, db: DatabaseManager
) -> None:
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Missing Dob",
            "email": "missing.dob@example.com",
            "password": _ephemeral_password(),
        },
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["details"] == [
        {"field": "date_of_birth", "reason": "Field required"}
    ]
    with db.read_connection() as conn:
        row = conn.execute(
            "SELECT id FROM users WHERE email = 'missing.dob@example.com'"
        ).fetchone()
        assert row is None


@pytest.mark.parametrize(
    ("bad_dob", "expected_reason"),
    [
        (None, "Date of birth is required."),
        ("", "Date of birth is required."),
        ("   ", "Date of birth is required."),
        (19950515, "Date of birth must be a valid calendar date in YYYY-MM-DD format."),
        (True, "Date of birth must be a valid calendar date in YYYY-MM-DD format."),
        (
            ["1995-05-15"],
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            {"dob": "1995-05-15"},
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "05/15/1995",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "1995-5-15",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            " 1995-05-15",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "1995-05-15 ",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "1995-05-15\n",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "not-a-date",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "1995-05-15T00:00:00Z",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "2020-02-30",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "2023-02-29",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "1995-13-01",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "1995-04-31",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        (
            "0000-01-01",
            "Date of birth must be a valid calendar date in YYYY-MM-DD format.",
        ),
        ("2099-01-01", "Date of birth cannot be in the future."),
        ("9999-12-31", "Date of birth cannot be in the future."),
        (
            "1899-12-31",
            "Date of birth is outside the acceptable range "
            "(must be on or after 1900-01-01 and within the last 120 years).",
        ),
    ],
)
def test_register_dob_validation_rejections(
    client: TestClient,
    db: DatabaseManager,
    bad_dob: Any,
    expected_reason: str,
) -> None:
    email = f"invalid.{secrets.token_hex(4)}@example.com"
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Test Registrant",
            "email": email,
            "date_of_birth": bad_dob,
            "password": _ephemeral_password(),
        },
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["details"] == [
        {"field": "date_of_birth", "reason": expected_reason}
    ]
    with db.read_connection() as conn:
        assert (
            conn.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
            is None
        )


def test_register_dob_utc_boundaries_future_age_leap_and_lower_bound(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Fix current UTC date to 2026-06-15 for deterministic boundary checks
    monkeypatch.setattr(auth_schemas, "_utc_today", lambda: date(2026, 6, 15))

    # Tomorrow UTC -> future check triggers before age check
    future_resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Future User",
            "email": "future@example.com",
            "date_of_birth": "2026-06-16",
            "password": _ephemeral_password(),
        },
    )
    assert future_resp.status_code == 422
    assert future_resp.json()["error"]["details"] == [
        {"field": "date_of_birth", "reason": "Date of birth cannot be in the future."}
    ]

    # Turning 18 tomorrow -> rejected as underage
    underage_resp = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Almost Eighteen",
            "email": "almost18@example.com",
            "date_of_birth": "2008-06-16",
            "password": _ephemeral_password(),
        },
    )
    assert underage_resp.status_code == 422
    assert underage_resp.json()["error"]["details"] == [
        {
            "field": "date_of_birth",
            "reason": "Registrants must be at least 18 years old.",
        }
    ]

    # Exact 18th birthday today -> accepted
    exact_18 = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Exact Eighteen",
            "email": "exact18@example.com",
            "date_of_birth": "2008-06-15",
            "password": _ephemeral_password(),
        },
    )
    assert exact_18.status_code == 201
    assert exact_18.json()["user"]["date_of_birth"] == "2008-06-15"

    # Rolling 120-year lower bound: 1906-06-14 rejected, 1906-06-15 accepted
    too_old = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Too Old",
            "email": "tooold@example.com",
            "date_of_birth": "1906-06-14",
            "password": _ephemeral_password(),
        },
    )
    assert too_old.status_code == 422
    assert too_old.json()["error"]["details"] == [
        {
            "field": "date_of_birth",
            "reason": "Date of birth is outside the acceptable range "
            "(must be on or after 1900-01-01 and within the last 120 years).",
        }
    ]

    oldest_ok = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Oldest Valid",
            "email": "oldestok@example.com",
            "date_of_birth": "1906-06-15",
            "password": _ephemeral_password(),
        },
    )
    assert oldest_ok.status_code == 201
    assert oldest_ok.json()["user"]["date_of_birth"] == "1906-06-15"


def test_register_dob_leap_year_feb29_boundary(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Born 2008-02-29: in non-leap year 2026, eligibility begins on 2026-03-01
    monkeypatch.setattr(auth_schemas, "_utc_today", lambda: date(2026, 2, 28))
    day_before = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Leap Kid",
            "email": "leapkid@example.com",
            "date_of_birth": "2008-02-29",
            "password": _ephemeral_password(),
        },
    )
    assert day_before.status_code == 422
    assert day_before.json()["error"]["details"] == [
        {
            "field": "date_of_birth",
            "reason": "Registrants must be at least 18 years old.",
        }
    ]

    monkeypatch.setattr(auth_schemas, "_utc_today", lambda: date(2026, 3, 1))
    eligible_day = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Leap Adult",
            "email": "leapadult@example.com",
            "date_of_birth": "2008-02-29",
            "password": _ephemeral_password(),
        },
    )
    assert eligible_day.status_code == 201
    assert eligible_day.json()["user"]["date_of_birth"] == "2008-02-29"


def test_validate_date_of_birth_lower_bound_floor_and_leap_120() -> None:
    # When today - 120y < 1900-01-01, the floor 1900-01-01 applies
    assert (
        validate_date_of_birth("1900-01-01", today_utc=date(2015, 6, 1))
        == "1900-01-01"
    )
    with pytest.raises(ValueError, match="outside the acceptable range"):
        validate_date_of_birth("1899-12-31", today_utc=date(2015, 6, 1))

    # When today is 2020-02-29, 1900 is NOT a leap year -> rolling_min_dob = 1900-03-01
    assert (
        validate_date_of_birth("1900-03-01", today_utc=date(2020, 2, 29))
        == "1900-03-01"
    )
    with pytest.raises(ValueError, match="outside the acceptable range"):
        validate_date_of_birth("1900-02-28", today_utc=date(2020, 2, 29))


def test_seeded_admin_and_legacy_null_dob_compatibility(
    client: TestClient, db: DatabaseManager
) -> None:
    # Seeded admin returns date_of_birth: null on login and /auth/me
    admin_pw = _ephemeral_password()
    admin = seed_and_login_admin(
        client, db, email="admin.null@bank.local", password=admin_pw
    )
    assert admin["user"]["date_of_birth"] is None

    admin_me = client.get("/api/v1/auth/me", headers=admin["headers"])
    assert admin_me.status_code == 200
    assert admin_me.json()["date_of_birth"] is None

    # Pre-existing legacy customer row with NULL date_of_birth still logs in & loads /me
    legacy_pw = _ephemeral_password()
    legacy_id = str(uuid.uuid4())
    with db.write_transaction() as conn:
        conn.execute(
            """
            INSERT INTO users (id, email, full_name, date_of_birth, password_hash, role, created_at)
            VALUES (?, ?, ?, NULL, ?, 'customer', ?)
            """,
            (
                legacy_id,
                "legacy.customer@example.com",
                "Legacy Customer",
                hash_password(legacy_pw, rounds=4),
                utc_now_iso(),
            ),
        )

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "legacy.customer@example.com", "password": legacy_pw},
    )
    assert login_resp.status_code == 200
    login_data = login_resp.json()
    assert login_data["user"]["date_of_birth"] is None

    me_resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login_data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == legacy_id
    assert me_resp.json()["date_of_birth"] is None


def test_idempotent_startup_migration_adds_date_of_birth_to_legacy_db(
    tmp_path: Path,
) -> None:
    legacy_db_path = tmp_path / "legacy_banking.db"
    legacy_pw = _ephemeral_password()
    legacy_user_id = str(uuid.uuid4())

    # Simulate a pre-DOB persisted SQLite database lacking users.date_of_birth
    raw_conn = sqlite3.connect(str(legacy_db_path))
    try:
        raw_conn.execute(
            """
            CREATE TABLE users (
                id              TEXT PRIMARY KEY,
                email           TEXT NOT NULL UNIQUE,
                full_name       TEXT NOT NULL CHECK (length(trim(full_name)) >= 1 AND length(full_name) <= 120),
                password_hash   TEXT NOT NULL,
                role            TEXT NOT NULL CHECK (role IN ('customer', 'admin')),
                created_at      TEXT NOT NULL
            );
            """
        )
        raw_conn.execute(
            """
            INSERT INTO users (id, email, full_name, password_hash, role, created_at)
            VALUES (?, ?, ?, ?, 'customer', ?)
            """,
            (
                legacy_user_id,
                "migrated@example.com",
                "Migrated User",
                hash_password(legacy_pw, rounds=4),
                utc_now_iso(),
            ),
        )
        raw_conn.commit()
    finally:
        raw_conn.close()

    # Running init_db() migrates the table and is safe across repeated invocations
    mgr = DatabaseManager(str(legacy_db_path))
    mgr.init_db()
    mgr.init_db()

    with mgr.read_connection() as conn:
        cols = {
            row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        assert "date_of_birth" in cols
        row = conn.execute(
            "SELECT id, email, date_of_birth FROM users WHERE id = ?",
            (legacy_user_id,),
        ).fetchone()
        assert row is not None
        assert row["date_of_birth"] is None

    # DB-level CHECK constraint rejects malformed non-null date_of_birth
    with pytest.raises(sqlite3.IntegrityError):
        with mgr.write_transaction() as conn:
            conn.execute(
                """
                INSERT INTO users (id, email, full_name, date_of_birth, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, 'customer', ?)
                """,
                (
                    str(uuid.uuid4()),
                    "badcheck@example.com",
                    "Bad Check",
                    "05/15/1995",
                    hash_password(_ephemeral_password(), rounds=4),
                    utc_now_iso(),
                ),
            )

    # Booting the FastAPI app against the migrated DB works for both legacy & new users
    settings = Settings(
        app_env="test",
        database_path=str(legacy_db_path),
        jwt_secret_key=secrets.token_urlsafe(32),
        bcrypt_rounds=4,
    )
    with TestClient(create_app(settings)) as migrated_client:
        login_resp = migrated_client.post(
            "/api/v1/auth/login",
            json={"email": "migrated@example.com", "password": legacy_pw},
        )
        assert login_resp.status_code == 200
        assert login_resp.json()["user"]["date_of_birth"] is None
        token = login_resp.json()["access_token"]

        me_resp = migrated_client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert me_resp.status_code == 200
        assert me_resp.json()["date_of_birth"] is None

        reg_resp = migrated_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "New Post Migration",
                "email": "new.post@example.com",
                "date_of_birth": "1992-07-19",
                "password": _ephemeral_password(),
            },
        )
        assert reg_resp.status_code == 201
        assert reg_resp.json()["user"]["date_of_birth"] == "1992-07-19"


def test_dob_pii_isolation_jwt_audit_cross_customer_and_admin(
    client: TestClient, db: DatabaseManager, test_settings: Settings
) -> None:
    alice_dob = "1995-05-15"
    bob_dob = "1990-08-20"
    alice = register_and_login(
        client,
        full_name="Alice Morgan",
        email="alice.pii@example.com",
        password=_ephemeral_password(),
        date_of_birth=alice_dob,
    )
    bob = register_and_login(
        client,
        full_name="Bob Carter",
        email="bob.pii@example.com",
        password=_ephemeral_password(),
        date_of_birth=bob_dob,
    )
    admin = seed_and_login_admin(
        client,
        db,
        email="admin.pii@bank.local",
        password=_ephemeral_password(),
    )

    # 1. JWT claims must NOT contain date_of_birth
    decoded = jwt.decode(
        alice["token"],
        test_settings.jwt_secret_key,
        algorithms=[test_settings.jwt_algorithm],
    )
    assert "date_of_birth" not in decoded
    assert alice_dob not in json.dumps(decoded)

    # 2. Cross-customer operations must NEVER disclose Bob's DOB to Alice
    alice_acc = open_account(client, alice["headers"], account_type="checking")
    bob_acc = open_account(client, bob["headers"], account_type="checking")
    deposit_funds(client, alice["headers"], alice_acc["id"], "200.00")

    transfer_resp = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": alice_acc["id"],
            "destination_account_number": bob_acc["account_number"],
            "amount": "50.00",
            "description": "Transfer to Bob",
        },
        headers={**alice["headers"], "Idempotency-Key": "pii-check-transfer-1"},
    )
    assert transfer_resp.status_code == 201

    alice_me = client.get("/api/v1/auth/me", headers=alice["headers"])
    assert alice_me.status_code == 200
    assert alice_me.json()["date_of_birth"] == alice_dob
    assert bob_dob not in alice_me.text

    for resp in (
        client.get("/api/v1/accounts", headers=alice["headers"]),
        client.get(f"/api/v1/accounts/{alice_acc['id']}", headers=alice["headers"]),
        client.get(
            f"/api/v1/accounts/{alice_acc['id']}/transactions",
            headers=alice["headers"],
        ),
        transfer_resp,
    ):
        assert resp.status_code in (200, 201)
        assert "date_of_birth" not in resp.text
        assert alice_dob not in resp.text
        assert bob_dob not in resp.text

    # 3. Admin bulk accounts, freeze/unfreeze, and audit logs must NOT expose DOB
    admin_accounts = client.get("/api/v1/admin/accounts", headers=admin["headers"])
    assert admin_accounts.status_code == 200
    assert "date_of_birth" not in admin_accounts.text
    assert alice_dob not in admin_accounts.text
    assert bob_dob not in admin_accounts.text

    freeze_resp = client.post(
        f"/api/v1/admin/accounts/{alice_acc['id']}/freeze",
        json={"reason": "Routine PII isolation check"},
        headers=admin["headers"],
    )
    assert freeze_resp.status_code == 200
    assert "date_of_birth" not in freeze_resp.text
    assert alice_dob not in freeze_resp.text

    unfreeze_resp = client.post(
        f"/api/v1/admin/accounts/{alice_acc['id']}/unfreeze",
        json={"reason": "Verification completed"},
        headers=admin["headers"],
    )
    assert unfreeze_resp.status_code == 200
    assert "date_of_birth" not in unfreeze_resp.text
    assert alice_dob not in unfreeze_resp.text

    # Logout to also exercise logout audit log
    logout_resp = client.post("/api/v1/auth/logout", headers=alice["headers"])
    assert logout_resp.status_code == 200

    # 4. Audit logs (via API and directly in DB) must NEVER contain DOB PII
    audit_api = client.get(
        "/api/v1/admin/audit-logs?page_size=100", headers=admin["headers"]
    )
    assert audit_api.status_code == 200
    assert "date_of_birth" not in audit_api.text
    assert alice_dob not in audit_api.text
    assert bob_dob not in audit_api.text

    with db.read_connection() as conn:
        all_audit_rows = conn.execute("SELECT metadata_json FROM audit_logs").fetchall()
        assert len(all_audit_rows) >= 4
        for audit_row in all_audit_rows:
            assert "date_of_birth" not in audit_row["metadata_json"]
            assert alice_dob not in audit_row["metadata_json"]
            assert bob_dob not in audit_row["metadata_json"]
