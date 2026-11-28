from __future__ import annotations

import sqlite3


def create_entry(
    conn: sqlite3.Connection,
    *,
    tx_id: str,
    account_id: str,
    transaction_type: str,
    amount_cents: int,
    balance_after_cents: int,
    transfer_id: str | None,
    counterparty_account_id: str | None,
    description: str | None,
    created_at: str,
) -> sqlite3.Row:
    conn.execute(
        """
        INSERT INTO ledger_transactions (
            id, account_id, transaction_type, amount_cents, balance_after_cents,
            currency, transfer_id, counterparty_account_id, description, created_at
        )
        VALUES (?, ?, ?, ?, ?, 'USD', ?, ?, ?, ?)
        """,
        (
            tx_id,
            account_id,
            transaction_type,
            amount_cents,
            balance_after_cents,
            transfer_id,
            counterparty_account_id,
            description,
            created_at,
        ),
    )
    row = conn.execute(
        """
        SELECT
            seq, id, account_id, transaction_type, amount_cents, balance_after_cents,
            currency, transfer_id, counterparty_account_id, description, created_at
        FROM ledger_transactions
        WHERE id = ?
        """,
        (tx_id,),
    ).fetchone()
    assert row is not None
    return row


def list_account_transactions(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    transaction_type: str | None,
    start_date: str | None,
    end_date: str | None,
    page: int,
    page_size: int,
) -> tuple[list[sqlite3.Row], int]:
    clauses: list[str] = ["lt.account_id = ?"]
    params: list[object] = [account_id]

    if transaction_type is not None:
        if transaction_type == "transfer":
            clauses.append("lt.transaction_type IN ('transfer_out', 'transfer_in')")
        else:
            clauses.append("lt.transaction_type = ?")
            params.append(transaction_type)

    if start_date is not None:
        clauses.append("lt.created_at >= ?")
        params.append(start_date)

    if end_date is not None:
        clauses.append("lt.created_at <= ?")
        params.append(end_date)

    where_sql = f"WHERE {' AND '.join(clauses)}"

    count_row = conn.execute(
        f"""
        SELECT COUNT(*) AS total_count
        FROM ledger_transactions lt
        {where_sql}
        """,
        tuple(params),
    ).fetchone()
    total_count = int(count_row["total_count"]) if count_row is not None else 0

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"""
        SELECT
            lt.seq,
            lt.id,
            lt.account_id,
            lt.transaction_type,
            lt.amount_cents,
            lt.balance_after_cents,
            lt.currency,
            lt.transfer_id,
            lt.counterparty_account_id,
            cp.account_number AS counterparty_account_number,
            lt.description,
            lt.created_at
        FROM ledger_transactions lt
        LEFT JOIN accounts cp ON cp.id = lt.counterparty_account_id
        {where_sql}
        ORDER BY lt.created_at DESC, lt.seq DESC
        LIMIT ? OFFSET ?
        """,
        (*params, page_size, offset),
    ).fetchall()

    return rows, total_count
