from __future__ import annotations

import secrets
import sqlite3
from pathlib import Path

import pytest
from app.core.config import Settings
from app.core.security import hash_password
from app.db.connection import DatabaseManager
from app.main import create_app
from fastapi.testclient import TestClient


def _create_legacy_db(db_path: Path, *, password: str) -> dict[str, str]:
    """Create a pre-migration SQLite DB with CHECK (account_type IN ('checking', 'savings'))."""
    schema_path = Path(__file__).resolve().parents[1] / "app" / "db" / "schema.sql"
    current_schema = schema_path.read_text(encoding="utf-8")
    legacy_schema = current_schema.replace(
        "CHECK (account_type IN ('checking', 'savings', 'current'))",
        "CHECK (account_type IN ('checking', 'savings'))",
    )
    assert (
        "'current'"
        not in legacy_schema.split("CREATE TABLE IF NOT EXISTS accounts")[1].split(
            ");"
        )[0]
    )

    user_id = "11111111-1111-4111-8111-111111111111"
    acc_chk_id = "22222222-2222-4222-8222-222222222221"
    acc_sav_id = "22222222-2222-4222-8222-222222222222"
    transfer_id = "33333333-3333-4333-8333-333333333333"
    now = "2026-11-28T05:45:12.123456Z"
    password_hash = hash_password(password, rounds=4)

    conn = sqlite3.connect(str(db_path), isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(legacy_schema)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("BEGIN IMMEDIATE;")
        conn.execute(
            """
            INSERT INTO users (id, email, full_name, password_hash, role, created_at)
            VALUES (?, ?, ?, ?, 'customer', ?)
            """,
            (user_id, "legacy@example.com", "Legacy User", password_hash, now),
        )
        conn.execute(
            """
            INSERT INTO accounts (
                id, user_id, account_number, account_type, nickname,
                status, balance_cents, currency, created_at, updated_at
            )
            VALUES (?, ?, 'ACC-10000001', 'checking', 'Main Checking', 'active', 25000, 'USD', ?, ?)
            """,
            (acc_chk_id, user_id, now, now),
        )
        conn.execute(
            """
            INSERT INTO accounts (
                id, user_id, account_number, account_type, nickname,
                status, balance_cents, currency, created_at, updated_at
            )
            VALUES (?, ?, 'ACC-10000002', 'savings', 'Vault', 'active', 15000, 'USD', ?, ?)
            """,
            (acc_sav_id, user_id, now, now),
        )
        conn.execute(
            "UPDATE account_number_seq SET next_value = 10000003 WHERE id = 1;"
        )
        conn.execute(
            """
            INSERT INTO transfers (
                id, source_account_id, destination_account_id, initiated_by_user_id,
                amount_cents, currency, description, created_at
            )
            VALUES (?, ?, ?, ?, 5000, 'USD', 'Legacy transfer', ?)
            """,
            (transfer_id, acc_chk_id, acc_sav_id, user_id, now),
        )
        conn.execute(
            """
            INSERT INTO ledger_transactions (
                id, account_id, transaction_type, amount_cents, balance_after_cents,
                currency, transfer_id, counterparty_account_id, description, created_at
            )
            VALUES
                ('44444444-4444-4444-8444-444444444441', ?, 'deposit', 30000, 30000, 'USD', NULL, NULL, 'Seed', ?),
                ('44444444-4444-4444-8444-444444444442', ?, 'transfer_out', 5000, 25000, 'USD', ?, ?, 'Legacy transfer', ?),
                ('44444444-4444-4444-8444-444444444443', ?, 'transfer_in', 5000, 15000, 'USD', ?, ?, 'Legacy transfer', ?)
            """,
            (
                acc_chk_id,
                now,
                acc_chk_id,
                transfer_id,
                acc_sav_id,
                now,
                acc_sav_id,
                transfer_id,
                acc_chk_id,
                now,
            ),
        )
        conn.execute("COMMIT;")

        # Confirm legacy constraint blocks 'current' before migration
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO accounts (
                    id, user_id, account_number, account_type, nickname,
                    status, balance_cents, currency, created_at, updated_at
                )
                VALUES ('55555555-5555-4555-8555-555555555555', ?, 'ACC-10000099', 'current', NULL, 'active', 0, 'USD', ?, ?)
                """,
                (user_id, now, now),
            )
    finally:
        conn.close()

    return {
        "user_id": user_id,
        "acc_chk_id": acc_chk_id,
        "acc_sav_id": acc_sav_id,
        "transfer_id": transfer_id,
    }


def test_init_db_migrates_legacy_accounts_table_idempotently(tmp_path: Path) -> None:
    legacy_db_path = tmp_path / "legacy_banking.db"
    ephemeral_pw = f"Test1-{secrets.token_urlsafe(12)}"
    ids = _create_legacy_db(legacy_db_path, password=ephemeral_pw)

    db = DatabaseManager(str(legacy_db_path))
    db.init_db()

    # Running init_db() again must be an idempotent no-op
    db.init_db()

    with db.read_connection() as conn:
        # 1. Foreign keys must be ON
        assert conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1

        # 2. PRAGMA foreign_key_check must return no violations
        assert conn.execute("PRAGMA foreign_key_check;").fetchall() == []

        # 3. Child FK declarations must still point to 'accounts' (never 'accounts_old')
        transfer_fks = [
            dict(r)
            for r in conn.execute("PRAGMA foreign_key_list('transfers');").fetchall()
        ]
        ledger_fks = [
            dict(r)
            for r in conn.execute(
                "PRAGMA foreign_key_list('ledger_transactions');"
            ).fetchall()
        ]
        assert {fk["table"] for fk in transfer_fks} == {"accounts", "users"}
        assert {fk["table"] for fk in ledger_fks} == {"accounts", "transfers"}

        # 4. Recreated indexes exist on accounts
        idx_names = {
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'accounts';"
            ).fetchall()
        }
        assert {
            "idx_accounts_user_id",
            "idx_accounts_number",
            "idx_accounts_status_type",
        }.issubset(idx_names)

        # 5. Updated DDL includes 'current'
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'accounts';"
        ).fetchone()["sql"]
        assert "'current'" in ddl

        # 6. Existing rows preserved intact
        accounts = conn.execute(
            "SELECT id, account_number, account_type, balance_cents FROM accounts ORDER BY account_number ASC;"
        ).fetchall()
        assert [
            (r["id"], r["account_number"], r["account_type"], r["balance_cents"])
            for r in accounts
        ] == [
            (ids["acc_chk_id"], "ACC-10000001", "checking", 25000),
            (ids["acc_sav_id"], "ACC-10000002", "savings", 15000),
        ]
        assert conn.execute("SELECT COUNT(*) FROM transfers;").fetchone()[0] == 1
        assert (
            conn.execute("SELECT COUNT(*) FROM ledger_transactions;").fetchone()[0] == 3
        )

    # 7. Opening & transacting on a 'current' account via API works on migrated DB
    settings = Settings(
        app_env="test",
        database_path=str(legacy_db_path),
        jwt_secret_key=secrets.token_urlsafe(32),
        jwt_access_token_expire_seconds=3600,
        bcrypt_rounds=4,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "legacy@example.com", "password": ephemeral_pw},
        )
        assert login_resp.status_code == 200
        headers = {"Authorization": f"Bearer {login_resp.json()['access_token']}"}

        open_cur = client.post(
            "/api/v1/accounts",
            json={"account_type": "current", "nickname": "Migrated Current"},
            headers=headers,
        )
        assert open_cur.status_code == 201, open_cur.text
        cur_body = open_cur.json()
        assert cur_body["account_type"] == "current"
        assert cur_body["account_number"] == "ACC-10000003"
        assert cur_body["balance"] == "0.00"

        dep_resp = client.post(
            f"/api/v1/accounts/{cur_body['id']}/deposit",
            json={"amount": "100.50", "description": "Post-migration deposit"},
            headers=headers,
        )
        assert dep_resp.status_code == 201
        assert dep_resp.json()["account"]["balance"] == "100.50"


def test_init_db_rolls_back_and_restores_foreign_keys_on_fk_violation(
    tmp_path: Path,
) -> None:
    legacy_db_path = tmp_path / "legacy_orphan_fk.db"
    ephemeral_pw = f"Test1-{secrets.token_urlsafe(12)}"
    ids = _create_legacy_db(legacy_db_path, password=ephemeral_pw)

    # Inject an orphan transfers row while foreign_keys = OFF to trigger PRAGMA foreign_key_check
    raw_conn = sqlite3.connect(str(legacy_db_path), isolation_level=None)
    try:
        raw_conn.execute("PRAGMA foreign_keys = OFF;")
        raw_conn.execute(
            """
            INSERT INTO transfers (
                id, source_account_id, destination_account_id, initiated_by_user_id,
                amount_cents, currency, description, created_at
            )
            VALUES (
                '66666666-6666-4666-8666-666666666666',
                ?,
                '99999999-9999-4999-8999-999999999999',
                ?,
                1000,
                'USD',
                'Orphan FK row',
                '2026-11-28T06:00:00.000000Z'
            )
            """,
            (ids["acc_chk_id"], ids["user_id"]),
        )
    finally:
        raw_conn.close()

    db = DatabaseManager(str(legacy_db_path))
    with pytest.raises(RuntimeError, match="Foreign key check failed"):
        db.init_db()

    # Verify schema and rows rolled back intact
    with db.read_connection() as conn:
        assert conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
        ddl = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'accounts';"
        ).fetchone()["sql"]
        assert "'current'" not in ddl
        assert (
            conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'accounts_new';"
            ).fetchone()
            is None
        )
        accounts = conn.execute(
            "SELECT id, account_number, account_type, balance_cents FROM accounts ORDER BY account_number ASC;"
        ).fetchall()
        assert [
            (r["id"], r["account_number"], r["account_type"], r["balance_cents"])
            for r in accounts
        ] == [
            (ids["acc_chk_id"], "ACC-10000001", "checking", 25000),
            (ids["acc_sav_id"], "ACC-10000002", "savings", 15000),
        ]
        assert conn.execute("SELECT COUNT(*) FROM transfers;").fetchone()[0] == 2

    # Verify directly on the migration connection that finally restores PRAGMA foreign_keys = ON
    mig_conn = db.connect(enable_wal=False)
    try:
        assert mig_conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
        with pytest.raises(RuntimeError, match="Foreign key check failed"):
            db._migrate_accounts_add_current_type(mig_conn)
        assert not mig_conn.in_transaction
        assert mig_conn.execute("PRAGMA foreign_keys;").fetchone()[0] == 1
    finally:
        mig_conn.close()
