"""Black-box QA tests for Module 02: Bank Accounts (US-02.1 through US-02.3)."""

from __future__ import annotations

import uuid

import httpx
import pytest

from conftest import (
    assert_error_envelope,
    assert_money_str,
    assert_utc_timestamp,
    deposit_funds,
    fetch_audit_logs,
    freeze_account_as_admin,
    open_account,
)


def test_us_02_1_ac1_ac2_open_checking_and_savings_accounts(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-02.1 AC-1 & AC-2: Open checking and savings accounts starting at 0.00 with unique numbers and audit logs."""
    cust = make_customer("Account Owner")

    checking = open_account(http_client, cust["token"], account_type="checking")
    savings = open_account(
        http_client,
        cust["token"],
        account_type="savings",
        nickname="  Emergency Fund  ",
    )

    assert checking["id"] != savings["id"]
    assert checking["account_number"] != savings["account_number"]
    assert checking["user_id"] == cust["user"]["id"]
    assert checking["account_type"] == "checking"
    assert checking["status"] == "active"
    assert checking["currency"] == "USD"
    assert_money_str(checking["balance"], "0.00")
    assert_utc_timestamp(checking["created_at"])
    assert_utc_timestamp(checking["updated_at"])

    assert savings["account_type"] == "savings"
    assert savings["nickname"] == "Emergency Fund"
    assert savings["status"] == "active"
    assert_money_str(savings["balance"], "0.00")

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="account_created",
        actor_id=cust["user"]["id"],
    )
    target_ids = {item["target_id"] for item in logs["items"]}
    assert checking["id"] in target_ids
    assert savings["id"] in target_ids


@pytest.mark.parametrize("bad_type", ["credit", "loan", "", "CHECKING"])
def test_us_02_1_ac3_unsupported_account_type_rejected(
    http_client: httpx.Client,
    make_customer,
    bad_type: str,
) -> None:
    """US-02.1 AC-3: Unsupported account_type is rejected with 422."""
    cust = make_customer("Bad Type")
    resp = http_client.post(
        "/api/v1/accounts",
        json={"account_type": bad_type},
        headers=cust["headers"],
    )
    assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_us_02_1_ac4_initial_balance_field_rejected_or_zeroed(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-02.1 AC-4: Passing starting balance in account creation is rejected (422) or forced to 0.00."""
    cust = make_customer("No Free Money")
    resp = http_client.post(
        "/api/v1/accounts",
        json={"account_type": "checking", "balance": "1000.00"},
        headers=cust["headers"],
    )
    if resp.status_code == 201:
        assert_money_str(resp.json()["balance"], "0.00")
    else:
        assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_us_02_1_ac5_unauthenticated_open_account_rejected(
    http_client: httpx.Client,
) -> None:
    """US-02.1 AC-5: Unauthenticated account creation fails with 401."""
    resp = http_client.post("/api/v1/accounts", json={"account_type": "checking"})
    assert_error_envelope(resp, 401, "UNAUTHENTICATED")


def test_us_02_2_ac1_ac2_ac3_list_owned_accounts_isolation(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-02.2 AC-1..3: List returns only caller's accounts, empty for new user, 401 for anon."""
    alice = make_customer("Alice List")
    bob = make_customer("Bob List")
    empty_user = make_customer("Empty List")

    # AC-2: Customer with no accounts gets empty list
    empty_resp = http_client.get("/api/v1/accounts", headers=empty_user["headers"])
    assert empty_resp.status_code == 200
    assert empty_resp.json() == {"items": []}

    alice_chk = open_account(http_client, alice["token"], "checking")
    alice_sav = open_account(
        http_client, alice["token"], "savings", nickname="Vacation"
    )
    bob_chk = open_account(http_client, bob["token"], "checking")

    deposit_funds(http_client, alice["token"], alice_chk["id"], "250.00")
    deposit_funds(http_client, alice["token"], alice_sav["id"], "1000.50")
    deposit_funds(http_client, bob["token"], bob_chk["id"], "999.00")
    freeze_account_as_admin(
        http_client, admin_token, alice_sav["id"], "Test freeze visibility"
    )

    resp = http_client.get("/api/v1/accounts", headers=alice["headers"])
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 2
    by_id = {item["id"]: item for item in items}
    assert set(by_id.keys()) == {alice_chk["id"], alice_sav["id"]}
    assert bob_chk["id"] not in by_id

    assert by_id[alice_chk["id"]]["status"] == "active"
    assert_money_str(by_id[alice_chk["id"]]["balance"], "250.00")
    assert by_id[alice_sav["id"]]["status"] == "frozen"
    assert_money_str(by_id[alice_sav["id"]]["balance"], "1000.50")

    # AC-3: Unauthenticated list rejected
    assert_error_envelope(http_client.get("/api/v1/accounts"), 401, "UNAUTHENTICATED")


def test_us_02_3_ac1_to_ac4_single_account_details_and_isolation(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-02.3 AC-1..4: Owner reads active/frozen own account; cross-customer denied; missing is 404; anon 401."""
    alice = make_customer("Alice Detail")
    bob = make_customer("Bob Detail")

    alice_acc = open_account(http_client, alice["token"], "savings")
    deposit_funds(http_client, alice["token"], alice_acc["id"], "500.00")
    freeze_account_as_admin(
        http_client, admin_token, alice_acc["id"], "Owner read frozen test"
    )

    bob_acc = open_account(http_client, bob["token"], "checking")

    # AC-1: Owner can still read frozen account
    own_resp = http_client.get(
        f"/api/v1/accounts/{alice_acc['id']}", headers=alice["headers"]
    )
    assert own_resp.status_code == 200
    own_data = own_resp.json()
    assert own_data["status"] == "frozen"
    assert_money_str(own_data["balance"], "500.00")

    # AC-2: Cross-customer read denied + access_denied audited
    cross_resp = http_client.get(
        f"/api/v1/accounts/{bob_acc['id']}", headers=alice["headers"]
    )
    assert_error_envelope(cross_resp, 403, "ACCOUNT_OWNERSHIP_REQUIRED")
    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="access_denied",
        actor_id=alice["user"]["id"],
        target_id=bob_acc["id"],
    )
    assert len(logs["items"]) >= 1

    # AC-3: Non-existent account
    missing_id = str(uuid.uuid4())
    assert_error_envelope(
        http_client.get(f"/api/v1/accounts/{missing_id}", headers=alice["headers"]),
        404,
        "ACCOUNT_NOT_FOUND",
    )

    # AC-4: Unauthenticated
    assert_error_envelope(
        http_client.get(f"/api/v1/accounts/{alice_acc['id']}"),
        401,
        "UNAUTHENTICATED",
    )


def test_us_02_1_ac6_open_current_account_with_and_without_nickname(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-02.1 AC-6: Open current accounts with/without nickname, 0.00 balance, unique numbers, audit logs."""
    cust = make_customer("Current Account Owner")

    cur_plain = open_account(http_client, cust["token"], account_type="current")
    cur_named = open_account(
        http_client,
        cust["token"],
        account_type="current",
        nickname="  Main Current  ",
    )

    assert cur_plain["id"] != cur_named["id"]
    assert cur_plain["account_number"] != cur_named["account_number"]
    assert cur_plain["user_id"] == cust["user"]["id"]
    assert cur_plain["account_type"] == "current"
    assert cur_plain["nickname"] is None
    assert cur_plain["status"] == "active"
    assert cur_plain["currency"] == "USD"
    assert_money_str(cur_plain["balance"], "0.00")
    assert_utc_timestamp(cur_plain["created_at"])
    assert_utc_timestamp(cur_plain["updated_at"])

    assert cur_named["account_type"] == "current"
    assert cur_named["nickname"] == "Main Current"
    assert cur_named["status"] == "active"
    assert_money_str(cur_named["balance"], "0.00")

    # Case-sensitive enum & initial-balance rejection apply to current accounts too
    upper_resp = http_client.post(
        "/api/v1/accounts",
        json={"account_type": "CURRENT"},
        headers=cust["headers"],
    )
    assert_error_envelope(upper_resp, 422, "VALIDATION_ERROR")

    funded_resp = http_client.post(
        "/api/v1/accounts",
        json={"account_type": "current", "balance": "100.00"},
        headers=cust["headers"],
    )
    if funded_resp.status_code == 201:
        assert_money_str(funded_resp.json()["balance"], "0.00")
    else:
        assert_error_envelope(funded_resp, 422, "VALIDATION_ERROR")

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="account_created",
        actor_id=cust["user"]["id"],
    )
    target_ids = {item["target_id"] for item in logs["items"]}
    assert cur_plain["id"] in target_ids
    assert cur_named["id"] in target_ids


def test_us_02_2_ac4_list_owned_accounts_including_current(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-02.2 AC-4: List returns checking, savings, and current owned accounts while excluding other users."""
    alice = make_customer("Alice AllTypes")
    bob = make_customer("Bob CurrentOnly")

    alice_chk = open_account(http_client, alice["token"], "checking")
    alice_sav = open_account(http_client, alice["token"], "savings")
    alice_cur = open_account(
        http_client, alice["token"], "current", nickname="Operating"
    )
    bob_cur = open_account(http_client, bob["token"], "current")

    deposit_funds(http_client, alice["token"], alice_chk["id"], "250.00")
    deposit_funds(http_client, alice["token"], alice_sav["id"], "1000.50")
    deposit_funds(http_client, alice["token"], alice_cur["id"], "425.75")
    deposit_funds(http_client, bob["token"], bob_cur["id"], "888.00")
    freeze_account_as_admin(
        http_client, admin_token, alice_sav["id"], "Mixed status list check"
    )

    resp = http_client.get("/api/v1/accounts", headers=alice["headers"])
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 3
    by_id = {item["id"]: item for item in items}
    assert set(by_id.keys()) == {alice_chk["id"], alice_sav["id"], alice_cur["id"]}
    assert bob_cur["id"] not in by_id

    assert by_id[alice_cur["id"]]["account_type"] == "current"
    assert by_id[alice_cur["id"]]["status"] == "active"
    assert by_id[alice_cur["id"]]["nickname"] == "Operating"
    assert_money_str(by_id[alice_cur["id"]]["balance"], "425.75")


def test_us_02_3_ac5_view_own_current_account_and_isolation(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-02.3 AC-5: Owner views active/frozen current account details; cross-customer access is denied."""
    alice = make_customer("Alice CurrentDetail")
    bob = make_customer("Bob CurrentDetail")

    alice_cur = open_account(
        http_client, alice["token"], "current", nickname="Everyday"
    )
    deposit_funds(http_client, alice["token"], alice_cur["id"], "425.75")

    active_resp = http_client.get(
        f"/api/v1/accounts/{alice_cur['id']}", headers=alice["headers"]
    )
    assert active_resp.status_code == 200
    active_data = active_resp.json()
    assert active_data["account_type"] == "current"
    assert active_data["status"] == "active"
    assert_money_str(active_data["balance"], "425.75")

    freeze_account_as_admin(
        http_client, admin_token, alice_cur["id"], "Current detail freeze check"
    )
    frozen_resp = http_client.get(
        f"/api/v1/accounts/{alice_cur['id']}", headers=alice["headers"]
    )
    assert frozen_resp.status_code == 200
    frozen_data = frozen_resp.json()
    assert frozen_data["account_type"] == "current"
    assert frozen_data["status"] == "frozen"
    assert_money_str(frozen_data["balance"], "425.75")

    cross_resp = http_client.get(
        f"/api/v1/accounts/{alice_cur['id']}", headers=bob["headers"]
    )
    assert_error_envelope(cross_resp, 403, "ACCOUNT_OWNERSHIP_REQUIRED")
    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="access_denied",
        actor_id=bob["user"]["id"],
        target_id=alice_cur["id"],
    )
    assert len(logs["items"]) >= 1
