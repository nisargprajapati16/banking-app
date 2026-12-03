from __future__ import annotations

import sqlite3

import pytest
from app.db.connection import DatabaseManager
from fastapi.testclient import TestClient

from tests.conftest import (
    deposit_funds,
    open_account,
    register_and_login,
    seed_and_login_admin,
)


def test_admin_overview_freeze_unfreeze_and_audit_logs(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(
        client, full_name="Alice Morgan", email="alice@example.com"
    )
    bob = register_and_login(client, full_name="Bob Carter", email="bob@example.com")
    admin = seed_and_login_admin(client, db)

    a1 = open_account(client, alice["headers"], account_type="checking")
    a2 = open_account(client, alice["headers"], account_type="savings")
    b1 = open_account(client, bob["headers"], account_type="checking")
    deposit_funds(client, alice["headers"], a1["id"], "500.00")

    # Overview lists all 3 accounts
    overview = client.get("/api/v1/admin/accounts", headers=admin["headers"])
    assert overview.status_code == 200
    assert overview.json()["pagination"]["total_count"] == 3

    # Search filter works & escapes % safely
    search_alice = client.get(
        "/api/v1/admin/accounts?search=alice", headers=admin["headers"]
    )
    assert search_alice.json()["pagination"]["total_count"] == 2
    search_pct = client.get(
        "/api/v1/admin/accounts?search=%25", headers=admin["headers"]
    )
    assert search_pct.json()["pagination"]["total_count"] == 0

    # Freeze validation & happy path
    bad_reason = client.post(
        f"/api/v1/admin/accounts/{a1['id']}/freeze",
        json={"reason": "  "},
        headers=admin["headers"],
    )
    assert bad_reason.status_code == 422

    freeze_ok = client.post(
        f"/api/v1/admin/accounts/{a1['id']}/freeze",
        json={"reason": "Suspected unauthorized activity"},
        headers=admin["headers"],
    )
    assert freeze_ok.status_code == 200
    assert freeze_ok.json()["status"] == "frozen"
    assert freeze_ok.json()["balance"] == "500.00"

    # Double freeze -> 409 INVALID_ACCOUNT_STATE
    freeze_again = client.post(
        f"/api/v1/admin/accounts/{a1['id']}/freeze",
        json={"reason": "Duplicate freeze"},
        headers=admin["headers"],
    )
    assert freeze_again.status_code == 409
    assert freeze_again.json()["error"]["code"] == "INVALID_ACCOUNT_STATE"

    # Filter admin accounts by status=frozen
    frozen_list = client.get(
        "/api/v1/admin/accounts?status=frozen", headers=admin["headers"]
    )
    assert frozen_list.json()["pagination"]["total_count"] == 1
    assert frozen_list.json()["items"][0]["id"] == a1["id"]

    # Customer cannot freeze/unfreeze or inspect audit logs
    assert (
        client.post(
            f"/api/v1/admin/accounts/{a2['id']}/freeze",
            json={"reason": "Customer attempt"},
            headers=alice["headers"],
        ).status_code
        == 403
    )
    assert (
        client.get("/api/v1/admin/audit-logs", headers=alice["headers"]).status_code
        == 403
    )

    # Unfreeze active account -> 409 INVALID_ACCOUNT_STATE
    unfreeze_active = client.post(
        f"/api/v1/admin/accounts/{b1['id']}/unfreeze",
        json={"reason": "Already active"},
        headers=admin["headers"],
    )
    assert unfreeze_active.status_code == 409
    assert unfreeze_active.json()["error"]["code"] == "INVALID_ACCOUNT_STATE"

    # Unfreeze frozen account -> 200 and deposits resume
    unfreeze_ok = client.post(
        f"/api/v1/admin/accounts/{a1['id']}/unfreeze",
        json={"reason": "Customer identity verified"},
        headers=admin["headers"],
    )
    assert unfreeze_ok.status_code == 200
    assert unfreeze_ok.json()["status"] == "active"
    deposit_funds(client, alice["headers"], a1["id"], "25.00")

    # Audit log inspection & filters
    audit_frozen = client.get(
        f"/api/v1/admin/audit-logs?action=account_frozen&target_id={a1['id']}",
        headers=admin["headers"],
    )
    assert audit_frozen.status_code == 200
    logs = audit_frozen.json()["items"]
    assert len(logs) == 1
    assert logs[0]["actor_user_id"] == admin["user"]["id"]
    assert logs[0]["metadata"]["reason"] == "Suspected unauthorized activity"

    # Invalid audit log date range / pagination
    assert (
        client.get(
            "/api/v1/admin/audit-logs?start_date=2026-11-30&end_date=2026-11-01",
            headers=admin["headers"],
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/admin/audit-logs?page=0", headers=admin["headers"]
        ).status_code
        == 422
    )


def test_ledger_and_audit_immutability_triggers(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(client, full_name="Alice", email="alice@example.com")
    acc = open_account(client, alice["headers"], account_type="checking")
    deposit_funds(client, alice["headers"], acc["id"], "10.00")

    with db.write_transaction() as conn:
        with pytest.raises(sqlite3.DatabaseError, match="immutable"):
            conn.execute("UPDATE ledger_transactions SET amount_cents = 999")

        with pytest.raises(sqlite3.DatabaseError, match="immutable"):
            conn.execute("DELETE FROM ledger_transactions")

        with pytest.raises(sqlite3.DatabaseError, match="immutable"):
            conn.execute("UPDATE audit_logs SET outcome = 'failure'")

        with pytest.raises(sqlite3.DatabaseError, match="immutable"):
            conn.execute("DELETE FROM audit_logs")


def test_admin_filter_accounts_by_type_including_current(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(
        client, full_name="Alice Morgan", email="alice@example.com"
    )
    bob = register_and_login(client, full_name="Bob Carter", email="bob@example.com")
    admin = seed_and_login_admin(client, db)

    chk = open_account(client, alice["headers"], account_type="checking")
    sav = open_account(client, alice["headers"], account_type="savings")
    cur = open_account(
        client, bob["headers"], account_type="current", nickname="Bob Current"
    )
    deposit_funds(client, bob["headers"], cur["id"], "300.00")

    # Filter by account_type=current
    cur_resp = client.get(
        "/api/v1/admin/accounts?account_type=current", headers=admin["headers"]
    )
    assert cur_resp.status_code == 200
    cur_body = cur_resp.json()
    assert cur_body["pagination"]["total_count"] == 1
    assert cur_body["items"][0]["id"] == cur["id"]
    assert cur_body["items"][0]["account_type"] == "current"
    assert cur_body["items"][0]["balance"] == "300.00"
    assert cur_body["items"][0]["owner"]["email"] == "bob@example.com"

    # Filter by checking & savings also work
    chk_resp = client.get(
        "/api/v1/admin/accounts?account_type=checking", headers=admin["headers"]
    )
    assert chk_resp.status_code == 200
    assert [i["id"] for i in chk_resp.json()["items"]] == [chk["id"]]

    sav_resp = client.get(
        "/api/v1/admin/accounts?account_type=savings", headers=admin["headers"]
    )
    assert sav_resp.status_code == 200
    assert [i["id"] for i in sav_resp.json()["items"]] == [sav["id"]]

    # Unsupported account_type query param rejected with 422 VALIDATION_ERROR
    bad_resp = client.get(
        "/api/v1/admin/accounts?account_type=crypto", headers=admin["headers"]
    )
    assert bad_resp.status_code == 422
    assert bad_resp.json()["error"]["code"] == "VALIDATION_ERROR"
