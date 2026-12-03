"""Black-box QA tests for Module 04: Internal Transfers (US-04.1 through US-04.3)."""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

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
    new_http_client,
    open_account,
    unique_key,
)


def test_us_04_1_ac1_transfer_between_own_accounts_atomic_and_audited(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-04.1 AC-1: Own-account transfer updates both balances, writes linked ledger rows, and audits."""
    alice = make_customer("Alice Own Transfer")
    chk = open_account(http_client, alice["token"], "checking")
    sav = open_account(http_client, alice["token"], "savings")
    deposit_funds(http_client, alice["token"], chk["id"], "300.00")
    deposit_funds(http_client, alice["token"], sav["id"], "100.00")

    key = unique_key("own-tr")
    res = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=chk["id"],
        destination_account_id=sav["id"],
        amount="125.50",
        description="Monthly savings",
        idempotency_key=key,
    )
    assert res["idempotency_key"] == key
    assert res["idempotent_replay"] is False
    tr = res["transfer"]
    assert tr["source_account_id"] == chk["id"]
    assert tr["destination_account_id"] == sav["id"]
    assert_money_str(tr["amount"], "125.50")
    assert tr["currency"] == "USD"
    assert_money_str(tr["source_balance_after"], "174.50")
    assert_utc_timestamp(tr["created_at"])

    chk_after = http_client.get(
        f"/api/v1/accounts/{chk['id']}", headers=alice["headers"]
    ).json()
    sav_after = http_client.get(
        f"/api/v1/accounts/{sav['id']}", headers=alice["headers"]
    ).json()
    assert_money_str(chk_after["balance"], "174.50")
    assert_money_str(sav_after["balance"], "225.50")

    chk_txs = http_client.get(
        f"/api/v1/accounts/{chk['id']}/transactions", headers=alice["headers"]
    ).json()["items"]
    sav_txs = http_client.get(
        f"/api/v1/accounts/{sav['id']}/transactions", headers=alice["headers"]
    ).json()["items"]
    out_tx = next(t for t in chk_txs if t["transfer_id"] == tr["id"])
    in_tx = next(t for t in sav_txs if t["transfer_id"] == tr["id"])
    assert out_tx["transaction_type"] == "transfer_out"
    assert_money_str(out_tx["amount"], "125.50")
    assert_money_str(out_tx["balance_after"], "174.50")
    assert out_tx["counterparty_account_id"] == sav["id"]
    assert in_tx["transaction_type"] == "transfer_in"
    assert_money_str(in_tx["amount"], "125.50")
    assert_money_str(in_tx["balance_after"], "225.50")
    assert in_tx["counterparty_account_id"] == chk["id"]

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="transfer_succeeded",
        actor_id=alice["user"]["id"],
        target_id=tr["id"],
    )
    assert len(logs["items"]) >= 1


def test_us_04_1_ac2_cross_customer_transfer_by_account_number(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-04.1 AC-2: Transfer to another customer's account addressed by destination_account_number."""
    alice = make_customer("Alice Sender")
    bob = make_customer("Bob Receiver")
    alice_acc = open_account(http_client, alice["token"], "checking")
    bob_acc = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], alice_acc["id"], "200.00")
    deposit_funds(http_client, bob["token"], bob_acc["id"], "50.00")

    res = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=alice_acc["id"],
        destination_account_number=bob_acc["account_number"],
        amount="75.00",
        description="Rent split",
        idempotency_key=unique_key("p2p"),
    )
    assert res["transfer"]["destination_account_id"] == bob_acc["id"]
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{alice_acc['id']}", headers=alice["headers"]
        ).json()["balance"],
        "125.00",
    )
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{bob_acc['id']}", headers=bob["headers"]
        ).json()["balance"],
        "125.00",
    )


def test_us_04_1_ac3_to_ac8_transfer_rejections_and_atomicity(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-04.1 AC-3..8: Same-account, insufficient funds, frozen source/dest, foreign source, invalid, missing."""
    alice = make_customer("Alice Transfer Guards")
    bob = make_customer("Bob Transfer Guards")
    a1 = open_account(http_client, alice["token"], "checking")
    a2 = open_account(http_client, alice["token"], "savings")
    b1 = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], a1["id"], "40.00")
    deposit_funds(http_client, alice["token"], a2["id"], "100.00")
    deposit_funds(http_client, bob["token"], b1["id"], "500.00")

    # AC-3: Same-account transfer
    same_resp = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a1["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("same")},
    )
    assert_error_envelope(same_resp, 422, "SAME_ACCOUNT_TRANSFER")

    # AC-4: Insufficient funds (40.01 > 40.00)
    insuff_resp = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "40.01",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("insuff")},
    )
    assert_error_envelope(insuff_resp, 409, "INSUFFICIENT_FUNDS")

    # AC-5a: Frozen destination
    freeze_account_as_admin(http_client, admin_token, a2["id"], "Freeze destination")
    frozen_dest_resp = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("fdest")},
    )
    assert_error_envelope(frozen_dest_resp, 409, "ACCOUNT_FROZEN")

    # AC-5b: Frozen source
    freeze_account_as_admin(http_client, admin_token, a1["id"], "Freeze source")
    frozen_src_resp = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": b1["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("fsrc")},
    )
    assert_error_envelope(frozen_src_resp, 409, "ACCOUNT_FROZEN")

    # AC-6: Source owned by another user
    foreign_resp = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": b1["id"],
            "destination_account_id": a1["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("foreign")},
    )
    assert_error_envelope(foreign_resp, 403, "ACCOUNT_OWNERSHIP_REQUIRED")

    # AC-7: Invalid amount, missing/both destination addressing, non-existent account
    for bad_amount in ["0.00", "-1.00", "10.123"]:
        r = http_client.post(
            "/api/v1/transfers",
            json={
                "source_account_id": a1["id"],
                "destination_account_id": b1["id"],
                "amount": bad_amount,
            },
            headers={**alice["headers"], "Idempotency-Key": unique_key("badamt")},
        )
        assert_error_envelope(r, 422, {"INVALID_AMOUNT", "VALIDATION_ERROR"})

    both_dest = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": b1["id"],
            "destination_account_number": b1["account_number"],
            "amount": "5.00",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("both")},
    )
    assert_error_envelope(both_dest, 422, "VALIDATION_ERROR")

    missing_dest = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": str(uuid.uuid4()),
            "amount": "5.00",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("missing")},
    )
    assert_error_envelope(missing_dest, 404, "ACCOUNT_NOT_FOUND")

    # AC-8: Conservation — none of the rejected transfers mutated any balance
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{a1['id']}", headers=alice["headers"]
        ).json()["balance"],
        "40.00",
    )
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{a2['id']}", headers=alice["headers"]
        ).json()["balance"],
        "100.00",
    )
    assert_money_str(
        http_client.get(f"/api/v1/accounts/{b1['id']}", headers=bob["headers"]).json()[
            "balance"
        ],
        "500.00",
    )

    fail_logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="transfer_failed",
        outcome="failure",
        actor_id=alice["user"]["id"],
    )
    assert len(fail_logs["items"]) >= 3


def test_us_04_2_ac1_to_ac4_idempotency_replay_conflict_isolation_and_missing_key(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-04.2 AC-1..4: Idempotency replay returns original transfer without double-debit; 409 conflict; user isolation; missing key."""
    alice = make_customer("Alice Idem")
    bob = make_customer("Bob Idem")
    a1 = open_account(http_client, alice["token"], "checking")
    a2 = open_account(http_client, alice["token"], "savings")
    a3 = open_account(http_client, alice["token"], "savings")
    b1 = open_account(http_client, bob["token"], "checking")
    b2 = open_account(http_client, bob["token"], "savings")

    deposit_funds(http_client, alice["token"], a1["id"], "200.00")
    deposit_funds(http_client, alice["token"], a2["id"], "50.00")
    deposit_funds(http_client, bob["token"], b1["id"], "100.00")

    shared_key = unique_key("retry")

    # AC-1: Initial execution & replay
    first = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a1["id"],
        destination_account_id=a2["id"],
        amount="60.00",
        description="Idempotent payment",
        idempotency_key=shared_key,
    )
    assert first["idempotent_replay"] is False

    replay = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a1["id"],
        destination_account_id=a2["id"],
        amount="60.00",
        description="Idempotent payment",
        idempotency_key=shared_key,
    )
    assert replay["transfer"]["id"] == first["transfer"]["id"]
    assert_money_str(replay["transfer"]["amount"], "60.00")
    assert replay["idempotent_replay"] is True

    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{a1['id']}", headers=alice["headers"]
        ).json()["balance"],
        "140.00",
    )
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{a2['id']}", headers=alice["headers"]
        ).json()["balance"],
        "110.00",
    )
    a1_txs = http_client.get(
        f"/api/v1/accounts/{a1['id']}/transactions", headers=alice["headers"]
    ).json()["items"]
    assert sum(1 for t in a1_txs if t["transfer_id"] == first["transfer"]["id"]) == 1

    # AC-2: Reuse same key with different amount or destination -> 409 IDEMPOTENCY_KEY_CONFLICT
    diff_amount = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a2["id"],
            "amount": "70.00",
            "description": "Idempotent payment",
        },
        headers={**alice["headers"], "Idempotency-Key": shared_key},
    )
    assert_error_envelope(diff_amount, 409, "IDEMPOTENCY_KEY_CONFLICT")

    diff_dest = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a1["id"],
            "destination_account_id": a3["id"],
            "amount": "60.00",
            "description": "Idempotent payment",
        },
        headers={**alice["headers"], "Idempotency-Key": shared_key},
    )
    assert_error_envelope(diff_dest, 409, "IDEMPOTENCY_KEY_CONFLICT")

    # AC-3: User isolation — Bob uses the exact same key string independently
    bob_res = execute_transfer(
        http_client,
        bob["token"],
        source_account_id=b1["id"],
        destination_account_id=b2["id"],
        amount="25.00",
        idempotency_key=shared_key,
    )
    assert bob_res["idempotent_replay"] is False
    assert bob_res["transfer"]["id"] != first["transfer"]["id"]
    assert_money_str(
        http_client.get(f"/api/v1/accounts/{b2['id']}", headers=bob["headers"]).json()[
            "balance"
        ],
        "25.00",
    )

    # AC-4: Missing or blank Idempotency-Key -> 422 IDEMPOTENCY_KEY_REQUIRED
    for bad_headers in [alice["headers"], {**alice["headers"], "Idempotency-Key": ""}]:
        resp = http_client.post(
            "/api/v1/transfers",
            json={
                "source_account_id": a1["id"],
                "destination_account_id": a2["id"],
                "amount": "5.00",
            },
            headers=bad_headers,
        )
        assert_error_envelope(resp, 422, "IDEMPOTENCY_KEY_REQUIRED")


def test_us_04_3_ac1_concurrent_double_spend_prevention(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-04.3 AC-1: Parallel transfers with distinct keys exceeding balance allow at most one debit."""
    alice = make_customer("Alice DoubleSpend")
    bob = make_customer("Bob DoubleSpend")
    src = open_account(http_client, alice["token"], "checking")
    dest_a = open_account(http_client, alice["token"], "savings")
    dest_b = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], src["id"], "100.00")

    targets = [dest_a["id"], dest_b["id"], dest_a["id"], dest_b["id"]]
    barrier = threading.Barrier(len(targets))

    def _send(dest_id: str) -> tuple[int, str | None, str]:
        with new_http_client(timeout=20.0) as client:
            barrier.wait(timeout=10.0)
            resp = client.post(
                "/api/v1/transfers",
                json={
                    "source_account_id": src["id"],
                    "destination_account_id": dest_id,
                    "amount": "75.00",
                },
                headers={
                    **auth_headers(alice["token"]),
                    "Idempotency-Key": unique_key("ds"),
                },
            )
            code = (
                None
                if resp.status_code == 201
                else resp.json().get("error", {}).get("code")
            )
            return resp.status_code, code, dest_id

    with ThreadPoolExecutor(max_workers=len(targets)) as pool:
        results = list(pool.map(_send, targets))

    wins = [r for r in results if r[0] == 201]
    losses = [r for r in results if r[0] != 201]
    assert len(wins) == 1, f"Expected exactly 1 winning transfer, got {results}"
    assert all(st == 409 and code == "INSUFFICIENT_FUNDS" for st, code, _ in losses), (
        f"Unexpected failures: {losses}"
    )

    src_bal = Decimal(
        http_client.get(
            f"/api/v1/accounts/{src['id']}", headers=alice["headers"]
        ).json()["balance"]
    )
    da_bal = Decimal(
        http_client.get(
            f"/api/v1/accounts/{dest_a['id']}", headers=alice["headers"]
        ).json()["balance"]
    )
    db_bal = Decimal(
        http_client.get(
            f"/api/v1/accounts/{dest_b['id']}", headers=bob["headers"]
        ).json()["balance"]
    )

    assert src_bal == Decimal("25.00")
    assert da_bal + db_bal == Decimal("75.00")
    assert src_bal + da_bal + db_bal == Decimal("100.00")


def test_us_04_3_ac2_concurrent_same_idempotency_key_race(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-04.3 AC-2: Simultaneous identical requests sharing one Idempotency-Key execute at most once."""
    alice = make_customer("Alice SameKey Race")
    src = open_account(http_client, alice["token"], "checking")
    dest = open_account(http_client, alice["token"], "savings")
    deposit_funds(http_client, alice["token"], src["id"], "100.00")

    race_key = unique_key("race")
    workers = 4
    barrier = threading.Barrier(workers)

    def _race(_: int) -> httpx.Response:
        with new_http_client(timeout=20.0) as client:
            barrier.wait(timeout=10.0)
            return client.post(
                "/api/v1/transfers",
                json={
                    "source_account_id": src["id"],
                    "destination_account_id": dest["id"],
                    "amount": "60.00",
                    "description": "Race test",
                },
                headers={**auth_headers(alice["token"]), "Idempotency-Key": race_key},
            )

    with ThreadPoolExecutor(max_workers=workers) as pool:
        responses = list(pool.map(_race, range(workers)))

    ok_responses = [r.json() for r in responses if r.status_code == 201]
    assert len(ok_responses) == workers, (
        f"Expected all concurrent replays to settle as 201, got {[r.status_code for r in responses]}"
    )
    transfer_ids = {item["transfer"]["id"] for item in ok_responses}
    assert len(transfer_ids) == 1

    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{src['id']}", headers=alice["headers"]
        ).json()["balance"],
        "40.00",
    )
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{dest['id']}", headers=alice["headers"]
        ).json()["balance"],
        "60.00",
    )
    src_txs = http_client.get(
        f"/api/v1/accounts/{src['id']}/transactions", headers=alice["headers"]
    ).json()["items"]
    assert sum(1 for t in src_txs if t["transaction_type"] == "transfer_out") == 1


def test_us_04_3_ac3_bidirectional_simultaneous_transfers_without_deadlock(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """US-04.3 AC-3: Alice->Bob and Bob->Alice concurrently succeed cleanly without deadlock."""
    alice = make_customer("Alice Bidir")
    bob = make_customer("Bob Bidir")
    a_acc = open_account(http_client, alice["token"], "checking")
    b_acc = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], a_acc["id"], "100.00")
    deposit_funds(http_client, bob["token"], b_acc["id"], "100.00")

    barrier = threading.Barrier(2)

    def _run_transfer(token: str, src_id: str, dst_id: str, amt: str) -> httpx.Response:
        with new_http_client(timeout=20.0) as client:
            barrier.wait(timeout=10.0)
            return client.post(
                "/api/v1/transfers",
                json={
                    "source_account_id": src_id,
                    "destination_account_id": dst_id,
                    "amount": amt,
                },
                headers={**auth_headers(token), "Idempotency-Key": unique_key("bidir")},
            )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(
            _run_transfer, alice["token"], a_acc["id"], b_acc["id"], "30.00"
        )
        f2 = pool.submit(_run_transfer, bob["token"], b_acc["id"], a_acc["id"], "20.00")
        r1 = f1.result(timeout=25.0)
        r2 = f2.result(timeout=25.0)

    assert r1.status_code == 201, r1.text
    assert r2.status_code == 201, r2.text

    a_final = http_client.get(
        f"/api/v1/accounts/{a_acc['id']}", headers=alice["headers"]
    ).json()
    b_final = http_client.get(
        f"/api/v1/accounts/{b_acc['id']}", headers=bob["headers"]
    ).json()
    assert_money_str(a_final["balance"], "90.00")
    assert_money_str(b_final["balance"], "110.00")
    assert Decimal(a_final["balance"]) + Decimal(b_final["balance"]) == Decimal(
        "200.00"
    )


def test_us_04_1_ac9_transfers_involving_current_accounts_and_guards(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-04.1 AC-9: Transfers to/from current accounts (own & cross-customer), linked ledger, idempotency, and guards."""
    alice = make_customer("Alice CurrentTransfer")
    bob = make_customer("Bob CurrentTransfer")
    a_cur = open_account(http_client, alice["token"], "current")
    a_sav = open_account(http_client, alice["token"], "savings")
    b_cur = open_account(http_client, bob["token"], "current")

    deposit_funds(http_client, alice["token"], a_cur["id"], "300.00")
    deposit_funds(http_client, alice["token"], a_sav["id"], "100.00")
    deposit_funds(http_client, bob["token"], b_cur["id"], "50.00")

    # Same-customer transfer: current -> savings (by ID)
    k1 = unique_key("cur-own")
    t1 = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a_cur["id"],
        destination_account_id=a_sav["id"],
        amount="120.00",
        description="Current to savings",
        idempotency_key=k1,
    )
    assert t1["idempotent_replay"] is False
    assert_money_str(t1["transfer"]["source_balance_after"], "180.00")

    # Idempotent replay on current transfer does not double-debit
    t1_replay = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a_cur["id"],
        destination_account_id=a_sav["id"],
        amount="120.00",
        description="Current to savings",
        idempotency_key=k1,
    )
    assert t1_replay["idempotent_replay"] is True
    assert t1_replay["transfer"]["id"] == t1["transfer"]["id"]

    # Cross-customer transfer: Alice current -> Bob current (by account number)
    k2 = unique_key("cur-p2p")
    t2 = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=a_cur["id"],
        destination_account_number=b_cur["account_number"],
        amount="80.00",
        description="Pay Bob current",
        idempotency_key=k2,
    )
    assert t2["transfer"]["destination_account_id"] == b_cur["id"]

    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{a_cur['id']}", headers=alice["headers"]
        ).json()["balance"],
        "100.00",
    )
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{a_sav['id']}", headers=alice["headers"]
        ).json()["balance"],
        "220.00",
    )
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{b_cur['id']}", headers=bob["headers"]
        ).json()["balance"],
        "130.00",
    )

    # Verify linked ledger records on Alice's current and Bob's current
    a_cur_txs = http_client.get(
        f"/api/v1/accounts/{a_cur['id']}/transactions", headers=alice["headers"]
    ).json()["items"]
    b_cur_txs = http_client.get(
        f"/api/v1/accounts/{b_cur['id']}/transactions", headers=bob["headers"]
    ).json()["items"]
    out_tx = next(t for t in a_cur_txs if t["transfer_id"] == t2["transfer"]["id"])
    in_tx = next(t for t in b_cur_txs if t["transfer_id"] == t2["transfer"]["id"])
    assert out_tx["transaction_type"] == "transfer_out"
    assert_money_str(out_tx["balance_after"], "100.00")
    assert in_tx["transaction_type"] == "transfer_in"
    assert_money_str(in_tx["balance_after"], "130.00")

    # Overdraw guard on current account
    overdraw = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_cur["id"],
            "destination_account_id": b_cur["id"],
            "amount": "100.01",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("cur-over")},
    )
    assert_error_envelope(overdraw, 409, "INSUFFICIENT_FUNDS")

    # Ownership guard on current account
    foreign = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_cur["id"],
            "destination_account_id": b_cur["id"],
            "amount": "10.00",
        },
        headers={**bob["headers"], "Idempotency-Key": unique_key("cur-own-err")},
    )
    assert_error_envelope(foreign, 403, "ACCOUNT_OWNERSHIP_REQUIRED")

    # Frozen current account blocks both outgoing and incoming transfers
    freeze_account_as_admin(
        http_client, admin_token, b_cur["id"], "Freeze Bob current check"
    )
    frozen_in = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": a_cur["id"],
            "destination_account_id": b_cur["id"],
            "amount": "10.00",
        },
        headers={**alice["headers"], "Idempotency-Key": unique_key("cur-fin")},
    )
    assert_error_envelope(frozen_in, 409, "ACCOUNT_FROZEN")

    frozen_out = http_client.post(
        "/api/v1/transfers",
        json={
            "source_account_id": b_cur["id"],
            "destination_account_id": a_cur["id"],
            "amount": "10.00",
        },
        headers={**bob["headers"], "Idempotency-Key": unique_key("cur-fout")},
    )
    assert_error_envelope(frozen_out, 409, "ACCOUNT_FROZEN")

    # Balances unchanged after rejected transfers
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{a_cur['id']}", headers=alice["headers"]
        ).json()["balance"],
        "100.00",
    )
    assert_money_str(
        http_client.get(
            f"/api/v1/accounts/{b_cur['id']}", headers=bob["headers"]
        ).json()["balance"],
        "130.00",
    )

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="transfer_succeeded",
        actor_id=alice["user"]["id"],
    )
    target_ids = {item["target_id"] for item in logs["items"]}
    assert t1["transfer"]["id"] in target_ids
    assert t2["transfer"]["id"] in target_ids
