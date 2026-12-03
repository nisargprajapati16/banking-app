from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.db.connection import DatabaseManager
from fastapi.testclient import TestClient

from tests.conftest import (
    deposit_funds,
    open_account,
    register_and_login,
    seed_and_login_admin,
)


def test_open_list_and_get_accounts_with_isolation(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(client, full_name="Alice", email="alice@example.com")
    bob = register_and_login(client, full_name="Bob", email="bob@example.com")

    # Empty list initially
    assert client.get("/api/v1/accounts", headers=alice["headers"]).json() == {
        "items": []
    }

    acc1 = open_account(client, alice["headers"], account_type="checking")
    acc2 = open_account(
        client, alice["headers"], account_type="savings", nickname="Emergency Fund"
    )
    bob_acc = open_account(client, bob["headers"], account_type="checking")

    assert acc1["balance"] == "0.00"
    assert acc1["status"] == "active"
    assert acc1["account_number"] == "ACC-10000001"
    assert acc2["account_number"] == "ACC-10000002"
    assert acc2["nickname"] == "Emergency Fund"

    # Extra balance field rejected
    bad_open = client.post(
        "/api/v1/accounts",
        json={"account_type": "checking", "balance": "1000.00"},
        headers=alice["headers"],
    )
    assert bad_open.status_code == 422

    # Unsupported type rejected
    bad_type = client.post(
        "/api/v1/accounts",
        json={"account_type": "credit"},
        headers=alice["headers"],
    )
    assert bad_type.status_code == 422

    # Alice sees only her 2 accounts
    alice_list = client.get("/api/v1/accounts", headers=alice["headers"]).json()[
        "items"
    ]
    assert {item["id"] for item in alice_list} == {acc1["id"], acc2["id"]}

    # Alice cannot view Bob's account
    cross_get = client.get(
        f"/api/v1/accounts/{bob_acc['id']}", headers=alice["headers"]
    )
    assert cross_get.status_code == 403
    assert cross_get.json()["error"]["code"] == "ACCOUNT_OWNERSHIP_REQUIRED"

    # Non-existent account returns 404
    missing_get = client.get(
        "/api/v1/accounts/00000000-0000-0000-0000-000000000000",
        headers=alice["headers"],
    )
    assert missing_get.status_code == 404
    assert missing_get.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"

    # Frozen account remains readable by owner
    admin = seed_and_login_admin(client, db)
    freeze_resp = client.post(
        f"/api/v1/admin/accounts/{acc1['id']}/freeze",
        json={"reason": "Compliance review"},
        headers=admin["headers"],
    )
    assert freeze_resp.status_code == 200
    own_frozen = client.get(f"/api/v1/accounts/{acc1['id']}", headers=alice["headers"])
    assert own_frozen.status_code == 200
    assert own_frozen.json()["status"] == "frozen"


def test_deposit_and_withdraw_rules_and_frozen_guards(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(client, full_name="Alice", email="alice@example.com")
    bob = register_and_login(client, full_name="Bob", email="bob@example.com")
    admin = seed_and_login_admin(client, db)

    acc = open_account(client, alice["headers"], account_type="checking")
    bob_acc = open_account(client, bob["headers"], account_type="checking")

    # Deposit 100.00 then 50.25 -> 150.25
    deposit_funds(client, alice["headers"], acc["id"], "100.00", "Initial")
    dep = deposit_funds(client, alice["headers"], acc["id"], "50.25", "Paycheck")
    assert dep["transaction"]["transaction_type"] == "deposit"
    assert dep["transaction"]["amount"] == "50.25"
    assert dep["transaction"]["balance_after"] == "150.25"
    assert dep["account"]["balance"] == "150.25"

    # Invalid amounts rejected
    for bad_amt in ("0.00", "-10.00", "12.345", "10.500", True):
        r = client.post(
            f"/api/v1/accounts/{acc['id']}/deposit",
            json={"amount": bad_amt},
            headers=alice["headers"],
        )
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "INVALID_AMOUNT"

    # Withdraw 50.25 -> 100.00
    wd1 = client.post(
        f"/api/v1/accounts/{acc['id']}/withdraw",
        json={"amount": "50.25", "description": "ATM"},
        headers=alice["headers"],
    )
    assert wd1.status_code == 201
    assert wd1.json()["account"]["balance"] == "100.00"

    # Insufficient funds (100.01 > 100.00)
    insuff = client.post(
        f"/api/v1/accounts/{acc['id']}/withdraw",
        json={"amount": "100.01"},
        headers=alice["headers"],
    )
    assert insuff.status_code == 409
    assert insuff.json()["error"]["code"] == "INSUFFICIENT_FUNDS"

    # Exact full balance withdrawal -> 0.00
    wd_full = client.post(
        f"/api/v1/accounts/{acc['id']}/withdraw",
        json={"amount": "100.00"},
        headers=alice["headers"],
    )
    assert wd_full.status_code == 201
    assert wd_full.json()["account"]["balance"] == "0.00"

    # Cross-customer deposit/withdraw blocked
    assert (
        client.post(
            f"/api/v1/accounts/{bob_acc['id']}/deposit",
            json={"amount": "10.00"},
            headers=alice["headers"],
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/accounts/{bob_acc['id']}/withdraw",
            json={"amount": "10.00"},
            headers=alice["headers"],
        ).status_code
        == 403
    )

    # Freeze blocks deposit & withdraw
    deposit_funds(client, alice["headers"], acc["id"], "25.00")
    client.post(
        f"/api/v1/admin/accounts/{acc['id']}/freeze",
        json={"reason": "Security lock"},
        headers=admin["headers"],
    )

    dep_frozen = client.post(
        f"/api/v1/accounts/{acc['id']}/deposit",
        json={"amount": "10.00"},
        headers=alice["headers"],
    )
    wd_frozen = client.post(
        f"/api/v1/accounts/{acc['id']}/withdraw",
        json={"amount": "10.00"},
        headers=alice["headers"],
    )
    assert dep_frozen.status_code == 409
    assert dep_frozen.json()["error"]["code"] == "ACCOUNT_FROZEN"
    assert wd_frozen.status_code == 409
    assert wd_frozen.json()["error"]["code"] == "ACCOUNT_FROZEN"


def test_concurrent_withdrawals_do_not_overdraw(app) -> None:
    with TestClient(app) as setup_client:
        alice = register_and_login(
            setup_client, full_name="Alice", email="alice@example.com"
        )
        acc = open_account(setup_client, alice["headers"], account_type="checking")
        deposit_funds(setup_client, alice["headers"], acc["id"], "100.00")

    barrier = Barrier(4)

    def attempt_withdraw() -> int:
        with TestClient(app) as worker_client:
            barrier.wait()
            resp = worker_client.post(
                f"/api/v1/accounts/{acc['id']}/withdraw",
                json={"amount": "80.00"},
                headers=alice["headers"],
            )
            return resp.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(lambda _: attempt_withdraw(), range(4)))

    assert statuses.count(201) == 1
    assert statuses.count(409) == 3

    with TestClient(app) as check_client:
        final_acc = check_client.get(
            f"/api/v1/accounts/{acc['id']}", headers=alice["headers"]
        ).json()
        assert final_acc["balance"] == "20.00"


def test_transaction_history_pagination_and_filters(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(client, full_name="Alice", email="alice@example.com")
    acc = open_account(client, alice["headers"], account_type="checking")

    # Create 25 transactions (20 deposits, 5 withdrawals)
    for i in range(20):
        deposit_funds(client, alice["headers"], acc["id"], "10.00", f"dep-{i}")
    for i in range(5):
        resp = client.post(
            f"/api/v1/accounts/{acc['id']}/withdraw",
            json={"amount": "2.00", "description": f"wd-{i}"},
            headers=alice["headers"],
        )
        assert resp.status_code == 201

    # Page 1, page_size 10 -> newest first (wd-4 first)
    page1 = client.get(
        f"/api/v1/accounts/{acc['id']}/transactions?page=1&page_size=10",
        headers=alice["headers"],
    )
    assert page1.status_code == 200
    body1 = page1.json()
    assert len(body1["items"]) == 10
    assert body1["items"][0]["description"] == "wd-4"
    assert body1["pagination"] == {
        "page": 1,
        "page_size": 10,
        "total_count": 25,
        "total_pages": 3,
    }

    # Page 3 -> 5 oldest items; Page 4 -> empty
    page3 = client.get(
        f"/api/v1/accounts/{acc['id']}/transactions?page=3&page_size=10",
        headers=alice["headers"],
    )
    assert len(page3.json()["items"]) == 5
    page4 = client.get(
        f"/api/v1/accounts/{acc['id']}/transactions?page=4&page_size=10",
        headers=alice["headers"],
    )
    assert page4.json()["items"] == []
    assert page4.json()["pagination"]["total_count"] == 25

    # Filter by type
    wd_only = client.get(
        f"/api/v1/accounts/{acc['id']}/transactions?type=withdrawal",
        headers=alice["headers"],
    )
    assert wd_only.status_code == 200
    assert wd_only.json()["pagination"]["total_count"] == 5

    # Date range filtering (today includes all; past range returns 0)
    past = client.get(
        f"/api/v1/accounts/{acc['id']}/transactions?start_date=2020-01-01&end_date=2020-01-31",
        headers=alice["headers"],
    )
    assert past.status_code == 200
    assert past.json()["pagination"]["total_count"] == 0

    # Validation errors
    assert (
        client.get(
            f"/api/v1/accounts/{acc['id']}/transactions?page=0",
            headers=alice["headers"],
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/accounts/{acc['id']}/transactions?page_size=500",
            headers=alice["headers"],
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/v1/accounts/{acc['id']}/transactions?type=wire_transfer",
            headers=alice["headers"],
        ).status_code
        == 422
    )
    bad_range = client.get(
        f"/api/v1/accounts/{acc['id']}/transactions?start_date=2026-11-20&end_date=2026-11-01",
        headers=alice["headers"],
    )
    assert bad_range.status_code == 422
    assert bad_range.json()["error"]["code"] == "INVALID_DATE_RANGE"
    assert (
        client.get(
            f"/api/v1/accounts/{acc['id']}/transactions?start_date=2026-99-99",
            headers=alice["headers"],
        ).status_code
        == 422
    )


def test_current_account_lifecycle_deposit_withdraw_and_history(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(client, full_name="Alice", email="alice@example.com")
    bob = register_and_login(client, full_name="Bob", email="bob@example.com")

    chk = open_account(client, alice["headers"], account_type="checking")
    cur = open_account(
        client,
        alice["headers"],
        account_type="current",
        nickname="  Main Current  ",
    )
    bob_cur = open_account(client, bob["headers"], account_type="current")

    assert cur["account_type"] == "current"
    assert cur["nickname"] == "Main Current"
    assert cur["status"] == "active"
    assert cur["balance"] == "0.00"
    assert cur["currency"] == "USD"

    # Listed among Alice's accounts (and Bob's current account excluded)
    listed = client.get("/api/v1/accounts", headers=alice["headers"])
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert {item["id"] for item in items} == {chk["id"], cur["id"]}
    cur_listed = next(item for item in items if item["id"] == cur["id"])
    assert cur_listed["account_type"] == "current"

    # Single-account detail endpoint returns current account
    detail = client.get(f"/api/v1/accounts/{cur['id']}", headers=alice["headers"])
    assert detail.status_code == 200
    assert detail.json()["account_type"] == "current"
    assert detail.json()["balance"] == "0.00"

    # Cross-customer access to Bob's current account is still denied
    assert (
        client.get(
            f"/api/v1/accounts/{bob_cur['id']}", headers=alice["headers"]
        ).status_code
        == 403
    )

    # Deposit into current account
    dep = deposit_funds(
        client, alice["headers"], cur["id"], "500.00", "Client retainer"
    )
    assert dep["transaction"]["transaction_type"] == "deposit"
    assert dep["transaction"]["balance_after"] == "500.00"
    assert dep["account"]["balance"] == "500.00"

    # Withdraw from current account
    wd = client.post(
        f"/api/v1/accounts/{cur['id']}/withdraw",
        json={"amount": "125.25", "description": "Office rent"},
        headers=alice["headers"],
    )
    assert wd.status_code == 201
    assert wd.json()["transaction"]["transaction_type"] == "withdrawal"
    assert wd.json()["transaction"]["balance_after"] == "374.75"
    assert wd.json()["account"]["balance"] == "374.75"

    # Transaction history reflects both operations accurately
    hist = client.get(
        f"/api/v1/accounts/{cur['id']}/transactions", headers=alice["headers"]
    )
    assert hist.status_code == 200
    hist_items = hist.json()["items"]
    assert len(hist_items) == 2
    assert hist_items[0]["transaction_type"] == "withdrawal"
    assert hist_items[0]["balance_after"] == "374.75"
    assert hist_items[1]["transaction_type"] == "deposit"
    assert hist_items[1]["balance_after"] == "500.00"
