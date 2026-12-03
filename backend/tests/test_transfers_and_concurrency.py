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


def test_internal_transfer_own_and_cross_customer_and_guards(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(client, full_name="Alice", email="alice@example.com")
    bob = register_and_login(client, full_name="Bob", email="bob@example.com")
    admin = seed_and_login_admin(client, db)

    a_chk = open_account(client, alice["headers"], account_type="checking")
    a_sav = open_account(client, alice["headers"], account_type="savings")
    b_chk = open_account(client, bob["headers"], account_type="checking")

    deposit_funds(client, alice["headers"], a_chk["id"], "300.00")
    deposit_funds(client, alice["headers"], a_sav["id"], "100.00")
    deposit_funds(client, bob["headers"], b_chk["id"], "50.00")

    # 1. Own account transfer by ID
    t1 = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_chk["id"],
            "destination_account_id": a_sav["id"],
            "amount": "125.50",
            "description": "Monthly savings transfer",
        },
        headers={**alice["headers"], "Idempotency-Key": "k-own-1"},
    )
    assert t1.status_code == 201
    t1_body = t1.json()
    assert t1_body["idempotent_replay"] is False
    assert t1_body["transfer"]["amount"] == "125.50"
    assert t1_body["transfer"]["source_balance_after"] == "174.50"

    # 2. Cross-customer transfer by account_number
    t2 = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_chk["id"],
            "destination_account_number": b_chk["account_number"],
            "amount": "74.50",
            "description": "Payment to Bob",
        },
        headers={**alice["headers"], "Idempotency-Key": "k-cross-1"},
    )
    assert t2.status_code == 201
    assert t2.json()["transfer"]["source_balance_after"] == "100.00"

    # Verify Bob's balance & transaction history (including counterparty_account_number)
    bob_hist = client.get(
        f"/api/v1/accounts/{b_chk['id']}/transactions?type=transfer",
        headers=bob["headers"],
    )
    assert bob_hist.status_code == 200
    items = bob_hist.json()["items"]
    assert len(items) == 1
    assert items[0]["transaction_type"] == "transfer_in"
    assert items[0]["amount"] == "74.50"
    assert items[0]["balance_after"] == "124.50"
    assert items[0]["counterparty_account_number"] == a_chk["account_number"]

    # 3. Same-account transfer rejected
    same = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_chk["id"],
            "destination_account_id": a_chk["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "k-same"},
    )
    assert same.status_code == 422
    assert same.json()["error"]["code"] == "SAME_ACCOUNT_TRANSFER"

    # 4. Neither or both destination fields rejected
    neither = client.post(
        "/api/v1/transfers",
        json={"source_account_id": a_chk["id"], "amount": "10.00"},
        headers={**alice["headers"], "Idempotency-Key": "k-neither"},
    )
    both = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_chk["id"],
            "destination_account_id": a_sav["id"],
            "destination_account_number": a_sav["account_number"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "k-both"},
    )
    assert neither.status_code == 422
    assert both.status_code == 422

    # 5. Insufficient funds rejected
    insuff = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_chk["id"],
            "destination_account_id": a_sav["id"],
            "amount": "100.01",
        },
        headers={**alice["headers"], "Idempotency-Key": "k-insuff"},
    )
    assert insuff.status_code == 409
    assert insuff.json()["error"]["code"] == "INSUFFICIENT_FUNDS"

    # 6. Non-owned source rejected
    non_owner = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": b_chk["id"],
            "destination_account_id": a_chk["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "k-owner"},
    )
    assert non_owner.status_code == 403
    assert non_owner.json()["error"]["code"] == "ACCOUNT_OWNERSHIP_REQUIRED"

    # 7. Frozen destination blocks transfer
    client.post(
        f"/api/v1/admin/accounts/{b_chk['id']}/freeze",
        json={"reason": "Freeze destination"},
        headers=admin["headers"],
    )
    frozen_dst = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_chk["id"],
            "destination_account_id": b_chk["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "k-frozen-dst"},
    )
    assert frozen_dst.status_code == 409
    assert frozen_dst.json()["error"]["code"] == "ACCOUNT_FROZEN"


def test_idempotency_replay_conflict_user_isolation_and_missing_key(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(client, full_name="Alice", email="alice@example.com")
    bob = register_and_login(client, full_name="Bob", email="bob@example.com")

    a1 = open_account(client, alice["headers"], account_type="checking")
    a2 = open_account(client, alice["headers"], account_type="savings")
    b1 = open_account(client, bob["headers"], account_type="checking")
    b2 = open_account(client, bob["headers"], account_type="savings")

    deposit_funds(client, alice["headers"], a1["id"], "200.00")
    deposit_funds(client, bob["headers"], b1["id"], "200.00")

    # Missing or whitespace Idempotency-Key -> 422 IDEMPOTENCY_KEY_REQUIRED
    no_key = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "10.00",
        },
        headers=alice["headers"],
    )
    blank_key = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "   "},
    )
    assert no_key.status_code == 422
    assert no_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"
    assert blank_key.status_code == 422
    assert blank_key.json()["error"]["code"] == "IDEMPOTENCY_KEY_REQUIRED"

    # Failed attempt does NOT poison idempotency key
    failed_first = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "500.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "retry-after-fund"},
    )
    assert failed_first.status_code == 409

    deposit_funds(client, alice["headers"], a1["id"], "400.00")  # now 600.00
    retry_after_fund = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "500.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "retry-after-fund"},
    )
    assert retry_after_fund.status_code == 201

    # Exact replay returns original transfer ID without double-debiting
    replay = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "500.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "retry-after-fund"},
    )
    assert replay.status_code == 201
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["transfer"]["id"] == retry_after_fund.json()["transfer"]["id"]

    # Balances stayed 100.00 and 500.00
    assert (
        client.get(f"/api/v1/accounts/{a1['id']}", headers=alice["headers"]).json()[
            "balance"
        ]
        == "100.00"
    )
    assert (
        client.get(f"/api/v1/accounts/{a2['id']}", headers=alice["headers"]).json()[
            "balance"
        ]
        == "500.00"
    )

    # Parameter mismatch with same key -> 409 IDEMPOTENCY_KEY_CONFLICT
    conflict = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": "retry-after-fund"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_KEY_CONFLICT"

    # Same key used by Bob is completely isolated
    bob_resp = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": b1["id"],
            "destination_account_id": b2["id"],
            "amount": "25.00",
        },
        headers={**bob["headers"], "Idempotency-Key": "retry-after-fund"},
    )
    assert bob_resp.status_code == 201
    assert bob_resp.json()["idempotent_replay"] is False


def test_concurrent_double_spend_transfers_prevented(app) -> None:
    with TestClient(app) as setup_client:
        alice = register_and_login(
            setup_client, full_name="Alice", email="alice@example.com"
        )
        src = open_account(setup_client, alice["headers"], account_type="checking")
        dst1 = open_account(setup_client, alice["headers"], account_type="savings")
        dst2 = open_account(setup_client, alice["headers"], account_type="savings")
        deposit_funds(setup_client, alice["headers"], src["id"], "100.00")

    barrier = Barrier(4)
    destinations = [dst1["id"], dst2["id"], dst1["id"], dst2["id"]]

    def send_transfer(idx: int) -> int:
        with TestClient(app) as worker_client:
            barrier.wait()
            resp = worker_client.post(
                "/api/v1/transfers",
                json={
                    "source_account_id": src["id"],
                    "destination_account_id": destinations[idx],
                    "amount": "75.00",
                },
                headers={**alice["headers"], "Idempotency-Key": f"conc-key-{idx}"},
            )
            return resp.status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(send_transfer, range(4)))

    assert statuses.count(201) == 1
    assert statuses.count(409) == 3

    with TestClient(app) as check_client:
        src_bal = check_client.get(
            f"/api/v1/accounts/{src['id']}", headers=alice["headers"]
        ).json()["balance"]
        d1_bal = check_client.get(
            f"/api/v1/accounts/{dst1['id']}", headers=alice["headers"]
        ).json()["balance"]
        d2_bal = check_client.get(
            f"/api/v1/accounts/{dst2['id']}", headers=alice["headers"]
        ).json()["balance"]

        assert src_bal == "25.00"
        assert sorted([d1_bal, d2_bal]) == ["0.00", "75.00"]


def test_concurrent_same_idempotency_key_executes_once(app) -> None:
    with TestClient(app) as setup_client:
        alice = register_and_login(
            setup_client, full_name="Alice", email="alice@example.com"
        )
        src = open_account(setup_client, alice["headers"], account_type="checking")
        dst = open_account(setup_client, alice["headers"], account_type="savings")
        deposit_funds(setup_client, alice["headers"], src["id"], "100.00")

    barrier = Barrier(5)

    def send_race(_idx: int) -> tuple[int, str]:
        with TestClient(app) as worker_client:
            barrier.wait()
            resp = worker_client.post(
                "/api/v1/transfers",
                json={
                    "source_account_id": src["id"],
                    "destination_account_id": dst["id"],
                    "amount": "60.00",
                },
                headers={**alice["headers"], "Idempotency-Key": "race-key"},
            )
            return resp.status_code, resp.json()["transfer"]["id"]

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(send_race, range(5)))

    assert all(code == 201 for code, _ in results)
    transfer_ids = {tid for _, tid in results}
    assert len(transfer_ids) == 1

    with TestClient(app) as check_client:
        assert (
            check_client.get(
                f"/api/v1/accounts/{src['id']}", headers=alice["headers"]
            ).json()["balance"]
            == "40.00"
        )
        assert (
            check_client.get(
                f"/api/v1/accounts/{dst['id']}", headers=alice["headers"]
            ).json()["balance"]
            == "60.00"
        )
        txs = check_client.get(
            f"/api/v1/accounts/{src['id']}/transactions?type=transfer_out",
            headers=alice["headers"],
        ).json()["items"]
        assert len(txs) == 1


def test_bidirectional_concurrent_transfers_no_deadlock(app) -> None:
    with TestClient(app) as setup_client:
        alice = register_and_login(
            setup_client, full_name="Alice", email="alice@example.com"
        )
        bob = register_and_login(setup_client, full_name="Bob", email="bob@example.com")
        a_acc = open_account(setup_client, alice["headers"], account_type="checking")
        b_acc = open_account(setup_client, bob["headers"], account_type="checking")
        deposit_funds(setup_client, alice["headers"], a_acc["id"], "100.00")
        deposit_funds(setup_client, bob["headers"], b_acc["id"], "100.00")

    barrier = Barrier(2)

    def alice_to_bob() -> int:
        with TestClient(app) as worker_client:
            barrier.wait()
            resp = worker_client.post(
                "/api/v1/transfers",
                json={
                    "source_account_id": a_acc["id"],
                    "destination_account_id": b_acc["id"],
                    "amount": "30.00",
                },
                headers={**alice["headers"], "Idempotency-Key": "a-to-b"},
            )
            return resp.status_code

    def bob_to_alice() -> int:
        with TestClient(app) as worker_client:
            barrier.wait()
            resp = worker_client.post(
                "/api/v1/transfers",
                json={
                    "source_account_id": b_acc["id"],
                    "destination_account_id": a_acc["id"],
                    "amount": "20.00",
                },
                headers={**bob["headers"], "Idempotency-Key": "b-to-a"},
            )
            return resp.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(alice_to_bob)
        f2 = pool.submit(bob_to_alice)
        assert f1.result() == 201
        assert f2.result() == 201

    with TestClient(app) as check_client:
        a_bal = check_client.get(
            f"/api/v1/accounts/{a_acc['id']}", headers=alice["headers"]
        ).json()["balance"]
        b_bal = check_client.get(
            f"/api/v1/accounts/{b_acc['id']}", headers=bob["headers"]
        ).json()["balance"]
        assert a_bal == "90.00"
        assert b_bal == "110.00"


def test_transfers_to_and_from_current_accounts(
    client: TestClient, db: DatabaseManager
) -> None:
    alice = register_and_login(client, full_name="Alice", email="alice@example.com")
    bob = register_and_login(client, full_name="Bob", email="bob@example.com")

    a_chk = open_account(client, alice["headers"], account_type="checking")
    a_cur = open_account(client, alice["headers"], account_type="current")
    b_cur = open_account(client, bob["headers"], account_type="current")

    deposit_funds(client, alice["headers"], a_chk["id"], "200.00")
    deposit_funds(client, alice["headers"], a_cur["id"], "50.00")

    # Checking -> Current (own accounts by ID)
    t_to_cur = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_chk["id"],
            "destination_account_id": a_cur["id"],
            "amount": "100.00",
            "description": "Fund current account",
        },
        headers={**alice["headers"], "Idempotency-Key": "cur-transfer-1"},
    )
    assert t_to_cur.status_code == 201
    assert t_to_cur.json()["transfer"]["source_balance_after"] == "100.00"

    # Current -> Current (cross-customer by account_number)
    t_from_cur = client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_cur["id"],
            "destination_account_number": b_cur["account_number"],
            "amount": "75.50",
            "description": "Vendor payment",
        },
        headers={**alice["headers"], "Idempotency-Key": "cur-transfer-2"},
    )
    assert t_from_cur.status_code == 201
    assert t_from_cur.json()["transfer"]["source_balance_after"] == "74.50"

    a_cur_detail = client.get(
        f"/api/v1/accounts/{a_cur['id']}", headers=alice["headers"]
    ).json()
    b_cur_detail = client.get(
        f"/api/v1/accounts/{b_cur['id']}", headers=bob["headers"]
    ).json()
    assert a_cur_detail["balance"] == "74.50"
    assert b_cur_detail["balance"] == "75.50"

    b_hist = client.get(
        f"/api/v1/accounts/{b_cur['id']}/transactions", headers=bob["headers"]
    ).json()
    assert len(b_hist["items"]) == 1
    assert b_hist["items"][0]["transaction_type"] == "transfer_in"
    assert b_hist["items"][0]["amount"] == "75.50"
    assert b_hist["items"][0]["counterparty_account_number"] == a_cur["account_number"]
