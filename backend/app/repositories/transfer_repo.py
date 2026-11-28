from __future__ import annotations

import sqlite3


def create_transfer(
    conn: sqlite3.Connection,
    *,
    transfer_id: str,
    source_account_id: str,
    destination_account_id: str,
    initiated_by_user_id: str,
    amount_cents: int,
    description: str | None,
    created_at: str,
) -> sqlite3.Row:
    conn.execute(
        """
        INSERT INTO transfers (
            id, source_account_id, destination_account_id, initiated_by_user_id,
            amount_cents, currency, description, created_at
        )
        VALUES (?, ?, ?, ?, ?, 'USD', ?, ?)
        """,
        (
            transfer_id,
            source_account_id,
            destination_account_id,
            initiated_by_user_id,
            amount_cents,
            description,
            created_at,
        ),
    )
    row = conn.execute(
        """
        SELECT id, source_account_id, destination_account_id, initiated_by_user_id,
               amount_cents, currency, description, created_at
        FROM transfers
        WHERE id = ?
        """,
        (transfer_id,),
    ).fetchone()
    assert row is not None
    return row
