from __future__ import annotations

import sqlite3


def get_by_user_and_key(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    idempotency_key: str,
) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT id, user_id, idempotency_key, request_hash, transfer_id,
               response_status, response_body, created_at
        FROM idempotency_keys
        WHERE user_id = ? AND idempotency_key = ?
        """,
        (user_id, idempotency_key),
    ).fetchone()


def create_record(
    conn: sqlite3.Connection,
    *,
    record_id: str,
    user_id: str,
    idempotency_key: str,
    request_hash: str,
    transfer_id: str,
    response_status: int,
    response_body: str,
    created_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO idempotency_keys (
            id, user_id, idempotency_key, request_hash, transfer_id,
            response_status, response_body, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            record_id,
            user_id,
            idempotency_key,
            request_hash,
            transfer_id,
            response_status,
            response_body,
            created_at,
        ),
    )
