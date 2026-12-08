"""Black-box QA tests for Module 05: Transaction History & Audit Trail (US-05.1 through US-05.3)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import httpx
from conftest import (
    assert_error_envelope,
    assert_money_str,
    assert_utc_timestamp,
    deposit_funds,
    execute_transfer,
    fetch_audit_logs,
    freeze_account_as_admin,
    open_account,
    unique_key,
    withdraw_funds,
)


def test_us_05_1_ac1_to_ac5_paginated_history_newest_first_and_guards(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-05.1 AC-1..5: 25 transactions paginated newest-first, page boundaries, invalid params, ownership/auth."""
    alice = make_customer("Alice History")
    bob = make_customer("Bob History")
    acc = open_account(http_client, alice["token"], "checking")
    bob_acc = open_account(http_client, bob["token"], "checking")

    # Create 25 transactions (deposits 1.00 .. 25.00)
    for idx in range(1, 26):
        deposit_funds(
            http_client,
            alice["token"],
            acc["id"],
            f"{idx}.00",
            description=f"Deposit #{idx}",
        )

    # AC-1: Page 1 of 10 -> newest 10 (Deposit #25 down to #16)
    p1 = http_client.get(
        f"/api/v1/accounts/{acc['id']}/transactions",
        params={"page": 1, "page_size": 10},
        headers=alice["headers"],
    )
    assert p1.status_code == 200, p1.text
    d1 = p1.json()
    assert d1["pagination"] == {
        "page": 1,
        "page_size": 10,
        "total_count": 25,
        "total_pages": 3,
    }
    assert len(d1["items"]) == 10
    assert d1["items"][0]["description"] == "Deposit #25"
    assert d1["items"][-1]["description"] == "Deposit #16"
    for item in d1["items"]:
        assert item["account_id"] == acc["id"]
        assert item["transaction_type"] == "deposit"
        assert_money_str(item["amount"])
        assert_money_str(item["balance_after"])
        assert_utc_timestamp(item["created_at"])

    # AC-2: Page 3 returns oldest 5 (#5 down to #1), Page 4 returns empty list
    p3 = http_client.get(
        f"/api/v1/accounts/{acc['id']}/transactions",
        params={"page": 3, "page_size": 10},
        headers=alice["headers"],
    )
    assert p3.status_code == 200
    d3 = p3.json()
    assert [x["description"] for x in d3["items"]] == [
        f"Deposit #{i}" for i in range(5, 0, -1)
    ]

    p4 = http_client.get(
        f"/api/v1/accounts/{acc['id']}/transactions",
        params={"page": 4, "page_size": 10},
        headers=alice["headers"],
    )
    assert p4.status_code == 200
    d4 = p4.json()
    assert d4["items"] == []
    assert d4["pagination"]["total_count"] == 25
    assert d4["pagination"]["total_pages"] == 3

    # AC-3: Invalid pagination parameters -> 422
    for params in [{"page": 0}, {"page": -1}, {"page_size": 0}, {"page_size": 500}]:
        bad = http_client.get(
            f"/api/v1/accounts/{acc['id']}/transactions",
            params=params,
            headers=alice["headers"],
        )
        assert_error_envelope(bad, 422, "VALIDATION_ERROR")

    # AC-4: Cross-customer history denied
    cross = http_client.get(
        f"/api/v1/accounts/{bob_acc['id']}/transactions",
        headers=alice["headers"],
    )
    assert_error_envelope(cross, 403, "ACCOUNT_OWNERSHIP_REQUIRED")

    # AC-5: Non-existent account (404) and unauthenticated (401)
    assert_error_envelope(
        http_client.get(
            f"/api/v1/accounts/{uuid.uuid4()}/transactions", headers=alice["headers"]
        ),
        404,
        "ACCOUNT_NOT_FOUND",
    )
    assert_error_envelope(
        http_client.get(f"/api/v1/accounts/{acc['id']}/transactions"),
        401,
        "UNAUTHENTICATED",
    )


def test_us_05_2_ac1_to_ac4_filter_by_type_and_date_range(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-05.2 AC-1..4: Filter by transaction type & inclusive date range; reject invalid ranges/types."""
    alice = make_customer("Alice Filter")
    a1 = open_account(http_client, alice["token"], "checking")
    a2 = open_account(http_client, alice["token"], "savings")

    # 3 deposits, 2 withdrawals, 2 transfer_out, 1 transfer_in on a1
    d1 = deposit_funds(http_client, alice["token"], a1["id"], "100.00")
    deposit_funds(http_client, alice["token"], a1["id"], "50.00")
    deposit_funds(http_client, alice["token"], a1["id"], "25.00")
    withdraw_funds(http_client, alice["token"], a1["id"], "10.00")
    withdraw_funds(http_client, alice["token"], a1["id"], "5.00")
    execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a1["id"],
        destination_account_id=a2["id"],
        amount="20.00",
        idempotency_key=unique_key("f1"),
    )
    execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a1["id"],
        destination_account_id=a2["id"],
        amount="15.00",
        idempotency_key=unique_key("f2"),
    )
    execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a2["id"],
        destination_account_id=a1["id"],
        amount="10.00",
        idempotency_key=unique_key("f3"),
    )

    # AC-1: Type filters
    dep_resp = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"type": "deposit"},
        headers=alice["headers"],
    )
    assert dep_resp.status_code == 200
    assert dep_resp.json()["pagination"]["total_count"] == 3
    assert all(x["transaction_type"] == "deposit" for x in dep_resp.json()["items"])

    wdr_resp = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"type": "withdrawal"},
        headers=alice["headers"],
    )
    assert wdr_resp.status_code == 200
    assert wdr_resp.json()["pagination"]["total_count"] == 2

    tout_resp = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"type": "transfer_out"},
        headers=alice["headers"],
    )
    assert tout_resp.status_code == 200
    assert tout_resp.json()["pagination"]["total_count"] == 2

    tin_resp = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"type": "transfer_in"},
        headers=alice["headers"],
    )
    assert tin_resp.status_code == 200
    assert tin_resp.json()["pagination"]["total_count"] == 1

    tr_all = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"type": "transfer"},
        headers=alice["headers"],
    )
    assert tr_all.status_code == 200
    assert tr_all.json()["pagination"]["total_count"] == 3

    # AC-2: Combined type + inclusive date range using server's UTC date
    server_date = d1["transaction"]["created_at"][:10]
    combined = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={
            "type": "withdrawal",
            "start_date": server_date,
            "end_date": server_date,
        },
        headers=alice["headers"],
    )
    assert combined.status_code == 200
    assert combined.json()["pagination"]["total_count"] == 2

    # Non-matching future date range returns 0
    future_date = (datetime.now(UTC).date() + timedelta(days=30)).isoformat()
    future_resp = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"start_date": future_date, "end_date": future_date},
        headers=alice["headers"],
    )
    assert future_resp.status_code == 200
    assert future_resp.json()["pagination"]["total_count"] == 0
    assert future_resp.json()["items"] == []

    # AC-3: Inverted date range and malformed date -> 422
    inv_resp = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"start_date": "2026-11-20", "end_date": "2026-11-01"},
        headers=alice["headers"],
    )
    assert_error_envelope(inv_resp, 422, "INVALID_DATE_RANGE")

    bad_date = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"start_date": "2026-99-99"},
        headers=alice["headers"],
    )
    assert_error_envelope(bad_date, 422, "VALIDATION_ERROR")

    # AC-4: Unsupported transaction type -> 422
    bad_type = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions",
        params={"type": "wire_transfer"},
        headers=alice["headers"],
    )
    assert_error_envelope(bad_type, 422, "VALIDATION_ERROR")


def test_us_05_3_ac1_to_ac4_audit_trail_completeness_security_and_immutability(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-05.3 AC-1..4: Financial events & blocked attempts audited, secrets and raw DOB PII excluded, audit logs immutable."""
    secret_pw = "UltraSecretPass987!"
    alice_dob = "1991-07-23"
    alice = make_customer("Alice Audit", password=secret_pw, date_of_birth=alice_dob)
    bob = make_customer("Bob Audit")
    a1 = open_account(http_client, alice["token"], "checking")
    a2 = open_account(http_client, alice["token"], "savings")
    b1 = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], a1["id"], "100.00")

    # AC-1: Successful transfer audited
    tr = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a1["id"],
        destination_account_id=a2["id"],
        amount="50.00",
        idempotency_key=unique_key("aud"),
    )["transfer"]
    tr_logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="transfer_succeeded",
        target_id=tr["id"],
    )
    assert len(tr_logs["items"]) == 1
    entry = tr_logs["items"][0]
    assert entry["actor_user_id"] == alice["user"]["id"]
    assert entry["actor_role"] == "customer"
    assert entry["outcome"] == "success"
    assert_utc_timestamp(entry["created_at"])

    # AC-2: Frozen withdrawal & cross-account access denied audited
    freeze_account_as_admin(http_client, admin_token, a1["id"], "Audit freeze test")
    w_fail = http_client.post(
        f"/api/v1/accounts/{a1['id']}/withdraw",
        json={"amount": "10.00"},
        headers=alice["headers"],
    )
    assert w_fail.status_code == 409
    cross_fail = http_client.get(
        f"/api/v1/accounts/{b1['id']}", headers=alice["headers"]
    )
    assert cross_fail.status_code == 403

    w_logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="withdrawal_failed",
        outcome="failure",
        target_id=a1["id"],
    )
    assert len(w_logs["items"]) >= 1
    denied_logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="access_denied",
        actor_id=alice["user"]["id"],
        target_id=b1["id"],
    )
    assert len(denied_logs["items"]) >= 1

    # AC-3: Secrets and raw DOB PII excluded from registration/login audit entries
    actor_logs = fetch_audit_logs(
        http_client, admin_token, actor_id=alice["user"]["id"], page_size=50
    )
    target_logs = fetch_audit_logs(
        http_client, admin_token, target_id=alice["user"]["id"], page_size=50
    )
    serialized = f"{actor_logs} {target_logs}".lower()
    assert secret_pw.lower() not in serialized
    assert alice["token"].lower() not in serialized
    assert "password_hash" not in serialized
    assert alice_dob not in serialized
    assert "date_of_birth" not in serialized

    # AC-4: Immutability — no PUT/PATCH/DELETE endpoints allow modifying or deleting audit logs
    sample_id = entry["id"]
    for token_headers in [alice["headers"], {"Authorization": f"Bearer {admin_token}"}]:
        for method, path in [
            ("DELETE", "/api/v1/admin/audit-logs"),
            ("DELETE", f"/api/v1/admin/audit-logs/{sample_id}"),
            ("PATCH", f"/api/v1/admin/audit-logs/{sample_id}"),
            ("PUT", f"/api/v1/admin/audit-logs/{sample_id}"),
        ]:
            resp = http_client.request(
                method, path, headers=token_headers, json={"outcome": "tampered"}
            )
            assert resp.status_code in {403, 404, 405}, (
                f"Expected immutability rejection for {method} {path}, got {resp.status_code}"
            )
