"""Black-box QA tests for Module 03: Deposits & Withdrawals (US-03.1 and US-03.2)."""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from conftest import (
    assert_error_envelope,
    assert_money_str,
    assert_utc_timestamp,
    auth_headers,
    deposit_funds,
    fetch_audit_logs,
    freeze_account_as_admin,
    new_http_client,
    open_account,
    withdraw_funds,
)


def test_us_03_1_ac1_valid_deposit_atomic_precision_and_audit(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-03.1 AC-1: Deposit updates balance with 2-decimal precision, creates ledger tx, and audits."""
    alice = make_customer("Alice Deposit")
    acc = open_account(http_client, alice["token"], "checking")

    first = deposit_funds(
        http_client, alice["token"], acc["id"], 100, description="Initial"
    )
    assert_money_str(first["transaction"]["amount"], "100.00")
    assert_money_str(first["account"]["balance"], "100.00")

    res = deposit_funds(
        http_client, alice["token"], acc["id"], "50.25", description="  Paycheck  "
    )
    tx = res["transaction"]
    acct = res["account"]
    assert tx["account_id"] == acc["id"]
    assert tx["transaction_type"] == "deposit"
    assert_money_str(tx["amount"], "50.25")
    assert_money_str(tx["balance_after"], "150.25")
    assert tx["currency"] == "USD"
    assert tx["description"] == "Paycheck"
    assert_utc_timestamp(tx["created_at"])
    assert_money_str(acct["balance"], "150.25")

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="deposit_succeeded",
        actor_id=alice["user"]["id"],
        target_id=acc["id"],
    )
    assert len(logs["items"]) >= 2


@pytest.mark.parametrize(
    "bad_amount",
    ["0.00", "0", "-10.00", -5, "12.345", 10.999, "10.500", "", "abc", True, None],
)
def test_us_03_1_ac2_invalid_deposit_amounts_rejected(
    http_client: httpx.Client,
    make_customer,
    bad_amount,
) -> None:
    """US-03.1 AC-2: Non-positive, >2dp, boolean, null, or non-numeric deposits rejected with 422."""
    alice = make_customer("Alice Bad Deposit")
    acc = open_account(http_client, alice["token"], "checking")
    deposit_funds(http_client, alice["token"], acc["id"], "100.00")

    resp = http_client.post(
        f"/api/v1/accounts/{acc['id']}/deposit",
        json={"amount": bad_amount},
        headers=alice["headers"],
    )
    assert_error_envelope(resp, 422, {"INVALID_AMOUNT", "VALIDATION_ERROR"})

    acct_resp = http_client.get(
        f"/api/v1/accounts/{acc['id']}", headers=alice["headers"]
    )
    assert_money_str(acct_resp.json()["balance"], "100.00")
    tx_resp = http_client.get(
        f"/api/v1/accounts/{acc['id']}/transactions", headers=alice["headers"]
    )
    assert tx_resp.json()["pagination"]["total_count"] == 1


def test_us_03_1_ac3_ac4_ac5_deposit_frozen_ownership_missing_and_unauth(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-03.1 AC-3..5: Frozen deposit blocked (409), cross-user denied (403), missing (404), anon (401)."""
    alice = make_customer("Alice Deposit Guards")
    bob = make_customer("Bob Deposit Guards")
    alice_acc = open_account(http_client, alice["token"], "checking")
    bob_acc = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], alice_acc["id"], "100.00")
    freeze_account_as_admin(
        http_client, admin_token, alice_acc["id"], "Freeze deposit check"
    )

    # AC-3: Frozen deposit blocked + audited
    frozen_resp = http_client.post(
        f"/api/v1/accounts/{alice_acc['id']}/deposit",
        json={"amount": "50.00"},
        headers=alice["headers"],
    )
    assert_error_envelope(frozen_resp, 409, "ACCOUNT_FROZEN")
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{alice_acc['id']}", headers=alice["headers"]
        ).json()["balance"],
        "100.00",
    )
    frozen_logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="deposit_failed",
        outcome="failure",
        target_id=alice_acc["id"],
    )
    assert len(frozen_logs["items"]) >= 1

    # AC-4: Cross-customer deposit denied + audited
    cross_resp = http_client.post(
        f"/api/v1/accounts/{bob_acc['id']}/deposit",
        json={"amount": "50.00"},
        headers=alice["headers"],
    )
    assert_error_envelope(cross_resp, 403, "ACCOUNT_OWNERSHIP_REQUIRED")
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{bob_acc['id']}", headers=bob["headers"]
        ).json()["balance"],
        "0.00",
    )

    # AC-5: Missing account & unauthenticated
    missing_resp = http_client.post(
        f"/api/v1/accounts/{uuid.uuid4()}/deposit",
        json={"amount": "25.00"},
        headers=alice["headers"],
    )
    assert_error_envelope(missing_resp, 404, "ACCOUNT_NOT_FOUND")

    unauth_resp = http_client.post(
        f"/api/v1/accounts/{bob_acc['id']}/deposit",
        json={"amount": "25.00"},
    )
    assert_error_envelope(unauth_resp, 401, "UNAUTHENTICATED")


def test_us_03_2_ac1_ac2_partial_and_exact_full_withdrawal(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-03.2 AC-1 & AC-2: Partial withdrawal and exact full-balance withdrawal to 0.00."""
    alice = make_customer("Alice Withdraw")
    acc = open_account(http_client, alice["token"], "checking")
    deposit_funds(http_client, alice["token"], acc["id"], "150.25")

    w1 = withdraw_funds(
        http_client, alice["token"], acc["id"], "50.25", description="ATM"
    )
    assert w1["transaction"]["transaction_type"] == "withdrawal"
    assert_money_str(w1["transaction"]["amount"], "50.25")
    assert_money_str(w1["transaction"]["balance_after"], "100.00")
    assert_money_str(w1["account"]["balance"], "100.00")

    w2 = withdraw_funds(
        http_client, alice["token"], acc["id"], "100.00", description="Close out"
    )
    assert_money_str(w2["transaction"]["balance_after"], "0.00")
    assert_money_str(w2["account"]["balance"], "0.00")

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="withdrawal_succeeded",
        actor_id=alice["user"]["id"],
        target_id=acc["id"],
    )
    assert len(logs["items"]) >= 2


def test_us_03_2_ac3_to_ac6_withdrawal_guards_insufficient_invalid_frozen_ownership(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-03.2 AC-3..6: Overdraw (409), invalid amount (422), frozen (409), cross-user (403)."""
    alice = make_customer("Alice Withdraw Guards")
    bob = make_customer("Bob Withdraw Guards")
    alice_acc = open_account(http_client, alice["token"], "checking")
    bob_acc = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], alice_acc["id"], "99.99")
    deposit_funds(http_client, bob["token"], bob_acc["id"], "500.00")

    # AC-3: Insufficient funds (99.99 < 100.00)
    overdraw = http_client.post(
        f"/api/v1/accounts/{alice_acc['id']}/withdraw",
        json={"amount": "100.00"},
        headers=alice["headers"],
    )
    assert_error_envelope(overdraw, 409, "INSUFFICIENT_FUNDS")
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{alice_acc['id']}", headers=alice["headers"]
        ).json()["balance"],
        "99.99",
    )

    # AC-4: Invalid amounts
    for bad in ["0.00", "-20.00", "10.999"]:
        resp = http_client.post(
            f"/api/v1/accounts/{alice_acc['id']}/withdraw",
            json={"amount": bad},
            headers=alice["headers"],
        )
        assert_error_envelope(resp, 422, {"INVALID_AMOUNT", "VALIDATION_ERROR"})

    # AC-5: Frozen withdrawal blocked
    freeze_account_as_admin(
        http_client, admin_token, alice_acc["id"], "Freeze withdraw check"
    )
    frozen_resp = http_client.post(
        f"/api/v1/accounts/{alice_acc['id']}/withdraw",
        json={"amount": "25.00"},
        headers=alice["headers"],
    )
    assert_error_envelope(frozen_resp, 409, "ACCOUNT_FROZEN")

    # AC-6: Cross-customer withdrawal denied
    cross_resp = http_client.post(
        f"/api/v1/accounts/{bob_acc['id']}/withdraw",
        json={"amount": "10.00"},
        headers=alice["headers"],
    )
    assert_error_envelope(cross_resp, 403, "ACCOUNT_OWNERSHIP_REQUIRED")
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{bob_acc['id']}", headers=bob["headers"]
        ).json()["balance"],
        "500.00",
    )

    fail_logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="withdrawal_failed",
        outcome="failure",
        target_id=alice_acc["id"],
    )
    assert len(fail_logs["items"]) >= 2


def test_us_03_2_ac7_concurrent_live_http_withdrawals_do_not_overdraw(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-03.2 AC-7: Parallel HTTP withdrawals of 80.00 from 100.00 allow at most one success."""
    alice = make_customer("Alice Concurrent Withdraw")
    acc = open_account(http_client, alice["token"], "checking")
    deposit_funds(http_client, alice["token"], acc["id"], "100.00")

    worker_count = 5
    barrier = threading.Barrier(worker_count)

    def _attempt_withdraw() -> tuple[int, str | None]:
        with new_http_client(timeout=20.0) as client:
            barrier.wait(timeout=10.0)
            resp = client.post(
                f"/api/v1/accounts/{acc['id']}/withdraw",
                json={"amount": "80.00", "description": "Concurrent ATM"},
                headers=auth_headers(alice["token"]),
            )
            code = None
            if resp.status_code != 201:
                code = resp.json().get("error", {}).get("code")
            return resp.status_code, code

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        results = list(pool.map(lambda _: _attempt_withdraw(), range(worker_count)))

    successes = [r for r in results if r[0] == 201]
    failures = [r for r in results if r[0] != 201]
    assert len(successes) == 1, (
        f"Expected exactly 1 concurrent withdrawal to succeed, got {results}"
    )
    assert all(
        status == 409 and code == "INSUFFICIENT_FUNDS" for status, code in failures
    ), f"Unexpected failure responses: {failures}"

    final_acc = http_client.get(
        f"/api/v1/accounts/{acc['id']}", headers=alice["headers"]
    ).json()
    assert_money_str(final_acc["balance"], "20.00")


def test_us_03_1_ac6_deposit_into_current_account_and_guards(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-03.1 AC-6: Deposit into active current account with precision, ownership, and frozen guards."""
    alice = make_customer("Alice CurrentDeposit")
    bob = make_customer("Bob CurrentDeposit")
    cur = open_account(http_client, alice["token"], "current")
    deposit_funds(http_client, alice["token"], cur["id"], "100.00")

    res = deposit_funds(
        http_client,
        alice["token"],
        cur["id"],
        "75.50",
        description="  Client retainer  ",
    )
    assert res["transaction"]["transaction_type"] == "deposit"
    assert_money_str(res["transaction"]["amount"], "75.50")
    assert_money_str(res["transaction"]["balance_after"], "175.50")
    assert res["transaction"]["description"] == "Client retainer"
    assert_money_str(res["account"]["balance"], "175.50")

    # Precision guard
    bad_prec = http_client.post(
        f"/api/v1/accounts/{cur['id']}/deposit",
        json={"amount": "12.345"},
        headers=alice["headers"],
    )
    assert_error_envelope(bad_prec, 422, {"INVALID_AMOUNT", "VALIDATION_ERROR"})

    # Ownership guard
    foreign = http_client.post(
        f"/api/v1/accounts/{cur['id']}/deposit",
        json={"amount": "10.00"},
        headers=bob["headers"],
    )
    assert_error_envelope(foreign, 403, "ACCOUNT_OWNERSHIP_REQUIRED")

    # Frozen guard
    freeze_account_as_admin(
        http_client, admin_token, cur["id"], "Freeze current deposit check"
    )
    frozen = http_client.post(
        f"/api/v1/accounts/{cur['id']}/deposit",
        json={"amount": "20.00"},
        headers=alice["headers"],
    )
    assert_error_envelope(frozen, 409, "ACCOUNT_FROZEN")
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{cur['id']}", headers=alice["headers"]
        ).json()["balance"],
        "175.50",
    )

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="deposit_succeeded",
        actor_id=alice["user"]["id"],
        target_id=cur["id"],
    )
    assert len(logs["items"]) >= 2


def test_us_03_2_ac8_withdraw_from_current_account_and_guards(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-03.2 AC-8: Withdraw from active current account; enforce overdraw, ownership, concurrency, and frozen guards."""
    alice = make_customer("Alice CurrentWithdraw")
    bob = make_customer("Bob CurrentWithdraw")
    cur = open_account(http_client, alice["token"], "current")
    deposit_funds(http_client, alice["token"], cur["id"], "175.50")

    w1 = withdraw_funds(http_client, alice["token"], cur["id"], "75.50")
    assert w1["transaction"]["transaction_type"] == "withdrawal"
    assert_money_str(w1["transaction"]["amount"], "75.50")
    assert_money_str(w1["transaction"]["balance_after"], "100.00")
    assert_money_str(w1["account"]["balance"], "100.00")

    # Overdraw attempt (100.01 > 100.00)
    overdraw = http_client.post(
        f"/api/v1/accounts/{cur['id']}/withdraw",
        json={"amount": "100.01"},
        headers=alice["headers"],
    )
    assert_error_envelope(overdraw, 409, "INSUFFICIENT_FUNDS")

    # Ownership guard
    foreign = http_client.post(
        f"/api/v1/accounts/{cur['id']}/withdraw",
        json={"amount": "10.00"},
        headers=bob["headers"],
    )
    assert_error_envelope(foreign, 403, "ACCOUNT_OWNERSHIP_REQUIRED")

    # Concurrency guard on current account
    worker_count = 4
    barrier = threading.Barrier(worker_count)

    def _attempt_withdraw() -> tuple[int, str | None]:
        with new_http_client(timeout=20.0) as client:
            barrier.wait(timeout=10.0)
            resp = client.post(
                f"/api/v1/accounts/{cur['id']}/withdraw",
                json={"amount": "60.00", "description": "Concurrent current"},
                headers=auth_headers(alice["token"]),
            )
            code = (
                None
                if resp.status_code == 201
                else resp.json().get("error", {}).get("code")
            )
            return resp.status_code, code

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        results = list(pool.map(lambda _: _attempt_withdraw(), range(worker_count)))

    wins = [r for r in results if r[0] == 201]
    losses = [r for r in results if r[0] != 201]
    assert len(wins) == 1, f"Expected 1 concurrent withdrawal win, got {results}"
    assert all(st == 409 and code == "INSUFFICIENT_FUNDS" for st, code in losses)
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{cur['id']}", headers=alice["headers"]
        ).json()["balance"],
        "40.00",
    )

    # Frozen guard
    freeze_account_as_admin(
        http_client, admin_token, cur["id"], "Freeze current withdraw check"
    )
    frozen = http_client.post(
        f"/api/v1/accounts/{cur['id']}/withdraw",
        json={"amount": "10.00"},
        headers=alice["headers"],
    )
    assert_error_envelope(frozen, 409, "ACCOUNT_FROZEN")

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="withdrawal_succeeded",
        actor_id=alice["user"]["id"],
        target_id=cur["id"],
    )
    assert len(logs["items"]) >= 2
