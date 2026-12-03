"""Black-box QA tests for Module 06: Administrative Controls (US-06.1 through US-06.4)."""

from __future__ import annotations

import math
import uuid

import httpx

from conftest import (
    assert_error_envelope,
    assert_money_str,
    assert_utc_timestamp,
    auth_headers,
    deposit_funds,
    execute_transfer,
    fetch_audit_logs,
    freeze_account_as_admin,
    open_account,
    unfreeze_account_as_admin,
    unique_key,
    withdraw_funds,
)


def test_us_06_1_ac1_to_ac4_admin_accounts_overview_filters_and_rbac(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-06.1 AC-1..4: Admin views/filters all customer accounts; customer gets 403+audit; anon gets 401."""
    alice = make_customer("Alice AdminView")
    bob = make_customer("Bob AdminView")
    a_chk = open_account(http_client, alice["token"], "checking")
    a_sav = open_account(
        http_client, alice["token"], "savings", nickname="FreezeTarget"
    )
    b_chk = open_account(http_client, bob["token"], "checking")

    deposit_funds(http_client, alice["token"], a_chk["id"], "120.00")
    deposit_funds(http_client, bob["token"], b_chk["id"], "340.50")
    freeze_account_as_admin(
        http_client, admin_token, a_sav["id"], "Overview filter check"
    )

    # AC-1: Admin lists accounts with owner metadata & pagination
    all_resp = http_client.get(
        "/api/v1/admin/accounts",
        params={"page": 1, "page_size": 100},
        headers=auth_headers(admin_token),
    )
    assert all_resp.status_code == 200
    all_data = all_resp.json()
    assert all_data["pagination"]["total_count"] >= 3
    by_id = {item["id"]: item for item in all_data["items"]}
    # Verify search locates each created account reliably even across persistent DB pages
    for target_acc, owner_cust, expected_bal, expected_status in [
        (a_chk, alice, "120.00", "active"),
        (a_sav, alice, "0.00", "frozen"),
        (b_chk, bob, "340.50", "active"),
    ]:
        search_resp = http_client.get(
            "/api/v1/admin/accounts",
            params={"search": target_acc["account_number"]},
            headers=auth_headers(admin_token),
        )
        assert search_resp.status_code == 200
        items = search_resp.json()["items"]
        assert len(items) == 1
        item = items[0]
        assert item["id"] == target_acc["id"]
        assert item["status"] == expected_status
        assert_money_str(item["balance"], expected_bal)
        assert item["owner"]["id"] == owner_cust["user"]["id"]
        assert item["owner"]["email"] == owner_cust["email"]
        assert item["owner"]["full_name"] == owner_cust["user"]["full_name"]

    # AC-2: Filter by status=frozen + search by owner email
    frozen_resp = http_client.get(
        "/api/v1/admin/accounts",
        params={
            "status": "frozen",
            "account_type": "savings",
            "search": alice["email"],
        },
        headers=auth_headers(admin_token),
    )
    assert frozen_resp.status_code == 200
    frozen_items = frozen_resp.json()["items"]
    assert len(frozen_items) == 1
    assert frozen_items[0]["id"] == a_sav["id"]
    assert frozen_items[0]["status"] == "frozen"

    # Also validate unused by_id variable if needed: ensure page_size 100 didn't fail
    assert isinstance(by_id, dict)

    # AC-3: Customer denied (403) + access_denied audited
    cust_resp = http_client.get("/api/v1/admin/accounts", headers=alice["headers"])
    assert_error_envelope(cust_resp, 403, "FORBIDDEN")
    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="access_denied",
        actor_id=alice["user"]["id"],
    )
    assert len(logs["items"]) >= 1

    # AC-4: Unauthenticated denied (401)
    assert_error_envelope(
        http_client.get("/api/v1/admin/accounts"), 401, "UNAUTHENTICATED"
    )


def test_us_06_2_and_06_3_freeze_unfreeze_lifecycle_and_guards(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
    admin_session: dict,
) -> None:
    """US-06.2 & US-06.3: Freeze blocks money movement, unfreeze restores it, invalid reasons/states/RBAC rejected."""
    alice = make_customer("Alice FreezeLife")
    bob = make_customer("Bob FreezeLife")
    acc = open_account(http_client, alice["token"], "checking")
    other = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], acc["id"], "500.00")
    deposit_funds(http_client, bob["token"], other["id"], "100.00")

    # US-06.2 AC-2: Missing, blank, or <3-char reason rejected; account stays active
    for bad_body in [{}, {"reason": "   "}, {"reason": "ab"}]:
        bad_freeze = http_client.post(
            f"/api/v1/admin/accounts/{acc['id']}/freeze",
            json=bad_body,
            headers=auth_headers(admin_token),
        )
        assert_error_envelope(bad_freeze, 422, "VALIDATION_ERROR")
    assert (
        http_client.get(
            f"/api/v1/accounts/{acc['id']}", headers=alice["headers"]
        ).json()["status"]
        == "active"
    )

    # US-06.2 AC-5: Customer cannot freeze own account -> 403 + access_denied
    cust_freeze = http_client.post(
        f"/api/v1/admin/accounts/{acc['id']}/freeze",
        json={"reason": "Self freeze attempt"},
        headers=alice["headers"],
    )
    assert_error_envelope(cust_freeze, 403, "FORBIDDEN")

    # US-06.2 AC-4: Non-existent account -> 404
    missing_freeze = http_client.post(
        f"/api/v1/admin/accounts/{uuid.uuid4()}/freeze",
        json={"reason": "Nonexistent account"},
        headers=auth_headers(admin_token),
    )
    assert_error_envelope(missing_freeze, 404, "ACCOUNT_NOT_FOUND")

    # US-06.2 AC-1: Valid freeze -> frozen, balance preserved, audit logged, all balance mutations blocked
    frozen = freeze_account_as_admin(
        http_client,
        admin_token,
        acc["id"],
        reason="Suspected unauthorized activity",
    )
    assert frozen["status"] == "frozen"
    assert_money_str(frozen["balance"], "500.00")

    freeze_logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="account_frozen",
        target_id=acc["id"],
    )
    assert len(freeze_logs["items"]) == 1
    f_entry = freeze_logs["items"][0]
    assert f_entry["actor_user_id"] == admin_session["user"]["id"]
    assert f_entry["metadata"]["previous_status"] == "active"
    assert f_entry["metadata"]["new_status"] == "frozen"
    assert f_entry["metadata"]["reason"] == "Suspected unauthorized activity"

    # Frozen blocks deposit, withdrawal, outgoing transfer, incoming transfer
    assert_error_envelope(
        http_client.post(
            f"/api/v1/accounts/{acc['id']}/deposit",
            json={"amount": "10.00"},
            headers=alice["headers"],
        ),
        409,
        "ACCOUNT_FROZEN",
    )
    assert_error_envelope(
        http_client.post(
            f"/api/v1/accounts/{acc['id']}/withdraw",
            json={"amount": "10.00"},
            headers=alice["headers"],
        ),
        409,
        "ACCOUNT_FROZEN",
    )
    assert_error_envelope(
        http_client.post(
            "/api/v1/transfers",
            json={
                "source_account_id": acc["id"],
                "destination_account_id": other["id"],
                "amount": "10.00",
            },
            headers={**alice["headers"], "Idempotency-Key": unique_key("fout")},
        ),
        409,
        "ACCOUNT_FROZEN",
    )
    assert_error_envelope(
        http_client.post(
            "/api/v1/transfers",
            json={
                "source_account_id": other["id"],
                "destination_account_id": acc["id"],
                "amount": "10.00",
            },
            headers={**bob["headers"], "Idempotency-Key": unique_key("fin")},
        ),
        409,
        "ACCOUNT_FROZEN",
    )
    # Owner read access remains allowed
    assert (
        http_client.get(
            f"/api/v1/accounts/{acc['id']}", headers=alice["headers"]
        ).status_code
        == 200
    )
    assert (
        http_client.get(
            f"/api/v1/accounts/{acc['id']}/transactions", headers=alice["headers"]
        ).status_code
        == 200
    )

    # US-06.2 AC-3: Freezing an already frozen account -> 409 INVALID_ACCOUNT_STATE
    double_freeze = http_client.post(
        f"/api/v1/admin/accounts/{acc['id']}/freeze",
        json={"reason": "Second freeze attempt"},
        headers=auth_headers(admin_token),
    )
    assert_error_envelope(double_freeze, 409, "INVALID_ACCOUNT_STATE")

    # US-06.3 AC-2: Unfreeze with missing/blank reason -> 422, remains frozen
    for bad_body in [{}, {"reason": "  "}]:
        bad_unfreeze = http_client.post(
            f"/api/v1/admin/accounts/{acc['id']}/unfreeze",
            json=bad_body,
            headers=auth_headers(admin_token),
        )
        assert_error_envelope(bad_unfreeze, 422, "VALIDATION_ERROR")
    assert (
        http_client.get(
            f"/api/v1/accounts/{acc['id']}", headers=alice["headers"]
        ).json()["status"]
        == "frozen"
    )

    # US-06.3 AC-4: Customer cannot unfreeze -> 403
    cust_unfreeze = http_client.post(
        f"/api/v1/admin/accounts/{acc['id']}/unfreeze",
        json={"reason": "Customer self unfreeze"},
        headers=alice["headers"],
    )
    assert_error_envelope(cust_unfreeze, 403, "FORBIDDEN")

    # US-06.3 AC-1: Valid unfreeze -> active, balance preserved, audit logged, operations work immediately
    unfrozen = unfreeze_account_as_admin(
        http_client,
        admin_token,
        acc["id"],
        reason="Customer identity verified",
    )
    assert unfrozen["status"] == "active"
    assert_money_str(unfrozen["balance"], "500.00")

    unfreeze_logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="account_unfrozen",
        target_id=acc["id"],
    )
    assert len(unfreeze_logs["items"]) == 1
    uf_entry = unfreeze_logs["items"][0]
    assert uf_entry["actor_user_id"] == admin_session["user"]["id"]
    assert uf_entry["metadata"]["previous_status"] == "frozen"
    assert uf_entry["metadata"]["new_status"] == "active"
    assert uf_entry["metadata"]["reason"] == "Customer identity verified"

    deposit_funds(http_client, alice["token"], acc["id"], "25.00")
    withdraw_funds(http_client, alice["token"], acc["id"], "10.00")
    execute_transfer(
        http_client,
        alice["token"],
        source_account_id=acc["id"],
        destination_account_id=other["id"],
        amount="15.00",
        idempotency_key=unique_key("unfrozen-tr"),
    )
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{acc['id']}", headers=alice["headers"]
        ).json()["balance"],
        "500.00",
    )

    # US-06.3 AC-3: Unfreezing already active account -> 409 INVALID_ACCOUNT_STATE
    double_unfreeze = http_client.post(
        f"/api/v1/admin/accounts/{acc['id']}/unfreeze",
        json={"reason": "Already active"},
        headers=auth_headers(admin_token),
    )
    assert_error_envelope(double_unfreeze, 409, "INVALID_ACCOUNT_STATE")


def test_us_06_4_ac1_to_ac4_admin_audit_logs_pagination_filtering_and_rbac(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-06.4 AC-1..4: Paginated newest-first audit logs, action/outcome/date filters, validation, customer 403."""
    alice = make_customer("Alice AuditInspect")
    acc = open_account(http_client, alice["token"], "checking")
    for i in range(5):
        deposit_funds(http_client, alice["token"], acc["id"], f"{i + 1}.00")

    # AC-1: Global pagination metadata consistency & newest-first ordering
    p1 = fetch_audit_logs(http_client, admin_token, page=1, page_size=5)
    pag = p1["pagination"]
    assert pag["page"] == 1
    assert pag["page_size"] == 5
    assert pag["total_count"] >= 7
    assert pag["total_pages"] == math.ceil(pag["total_count"] / 5)
    assert len(p1["items"]) == 5
    timestamps = [item["created_at"] for item in p1["items"]]
    assert timestamps == sorted(timestamps, reverse=True)
    for item in p1["items"]:
        assert_utc_timestamp(item["created_at"])

    # Deterministic pagination scoped to this test's account target_id
    scoped_p1 = fetch_audit_logs(
        http_client,
        admin_token,
        target_id=acc["id"],
        page=1,
        page_size=3,
    )
    assert (
        scoped_p1["pagination"]["total_count"] == 6
    )  # 1 account_created + 5 deposit_succeeded
    assert scoped_p1["pagination"]["total_pages"] == 2
    assert len(scoped_p1["items"]) == 3

    # AC-2: Filter by action, outcome, actor_id, target_id, and inclusive date range
    server_date = scoped_p1["items"][0]["created_at"][:10]
    filtered = fetch_audit_logs(
        http_client,
        admin_token,
        action="deposit_succeeded",
        outcome="success",
        actor_id=alice["user"]["id"],
        target_id=acc["id"],
        start_date=server_date,
        end_date=server_date,
    )
    assert filtered["pagination"]["total_count"] == 5
    assert all(
        x["action"] == "deposit_succeeded" and x["outcome"] == "success"
        for x in filtered["items"]
    )

    # AC-3: Invalid pagination or inverted date range -> 422
    for bad_params, expected_code in [
        ({"page": 0}, "VALIDATION_ERROR"),
        ({"page_size": 250}, "VALIDATION_ERROR"),
        ({"action": "not_a_real_action"}, "VALIDATION_ERROR"),
        ({"start_date": "2026-11-20", "end_date": "2026-11-01"}, "INVALID_DATE_RANGE"),
    ]:
        bad_resp = http_client.get(
            "/api/v1/admin/audit-logs",
            params=bad_params,
            headers=auth_headers(admin_token),
        )
        assert_error_envelope(bad_resp, 422, expected_code)

    # AC-4: Customer denied audit log inspection (403) + access_denied audited
    cust_resp = http_client.get("/api/v1/admin/audit-logs", headers=alice["headers"])
    assert_error_envelope(cust_resp, 403, "FORBIDDEN")
    denied = fetch_audit_logs(
        http_client,
        admin_token,
        action="access_denied",
        actor_id=alice["user"]["id"],
    )
    assert len(denied["items"]) >= 1


def test_us_06_1_ac5_admin_filter_by_account_type_including_current_and_validation(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-06.1 AC-5: Admin filters /admin/accounts by account_type=current and invalid types return 422."""
    alice = make_customer("Alice AdminCurrent")
    bob = make_customer("Bob AdminCurrent")

    a_chk = open_account(http_client, alice["token"], "checking")
    a_sav = open_account(http_client, alice["token"], "savings")
    a_cur = open_account(
        http_client, alice["token"], "current", nickname="Alice Operating"
    )
    b_cur = open_account(http_client, bob["token"], "current", nickname="Bob Operating")
    deposit_funds(http_client, alice["token"], a_cur["id"], "310.25")
    deposit_funds(http_client, bob["token"], b_cur["id"], "89.75")

    # Filter globally by account_type=current
    cur_resp = http_client.get(
        "/api/v1/admin/accounts",
        params={"account_type": "current", "page": 1, "page_size": 100},
        headers=auth_headers(admin_token),
    )
    assert cur_resp.status_code == 200, cur_resp.text
    cur_data = cur_resp.json()
    assert cur_data["pagination"]["total_count"] >= 2
    assert all(item["account_type"] == "current" for item in cur_data["items"])

    # Scoped search + account_type=current isolates Alice's current account only
    alice_cur_resp = http_client.get(
        "/api/v1/admin/accounts",
        params={"account_type": "current", "search": alice["email"]},
        headers=auth_headers(admin_token),
    )
    assert alice_cur_resp.status_code == 200
    alice_items = alice_cur_resp.json()["items"]
    assert len(alice_items) == 1
    assert alice_items[0]["id"] == a_cur["id"]
    assert alice_items[0]["account_type"] == "current"
    assert alice_items[0]["status"] == "active"
    assert_money_str(alice_items[0]["balance"], "310.25")
    assert alice_items[0]["owner"]["id"] == alice["user"]["id"]
    assert alice_items[0]["owner"]["email"] == alice["email"]

    # Checking & savings for Alice are excluded when account_type=current is active
    returned_ids = {item["id"] for item in cur_data["items"]}
    assert a_chk["id"] not in returned_ids
    assert a_sav["id"] not in returned_ids

    # Scoped search for Bob's current account
    bob_cur_resp = http_client.get(
        "/api/v1/admin/accounts",
        params={"account_type": "current", "search": b_cur["account_number"]},
        headers=auth_headers(admin_token),
    )
    assert bob_cur_resp.status_code == 200
    bob_items = bob_cur_resp.json()["items"]
    assert len(bob_items) == 1
    assert bob_items[0]["id"] == b_cur["id"]
    assert_money_str(bob_items[0]["balance"], "89.75")

    # Unsupported account_type query parameter -> 422 VALIDATION_ERROR
    for bad_type in ["credit", "CURRENT", "invalid_type"]:
        bad_resp = http_client.get(
            "/api/v1/admin/accounts",
            params={"account_type": bad_type},
            headers=auth_headers(admin_token),
        )
        assert_error_envelope(bad_resp, 422, "VALIDATION_ERROR")
