from __future__ import annotations

import sqlite3


def get_by_id(conn: sqlite3.Connection, user_id: str) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT id, email, full_name, date_of_birth, password_hash, role, created_at
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()


def get_by_email(conn: sqlite3.Connection, email_normalized: str) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT id, email, full_name, date_of_birth, password_hash, role, created_at
        FROM users
        WHERE email = ?
        """,
        (email_normalized,),
    ).fetchone()


def create_user(
    conn: sqlite3.Connection,
    *,
    user_id: str,
    email: str,
    full_name: str,
    date_of_birth: str | None = None,
    password_hash: str,
    role: str,
    created_at: str,
) -> sqlite3.Row:
    conn.execute(
        """
        INSERT INTO users (id, email, full_name, date_of_birth, password_hash, role, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, email, full_name, date_of_birth, password_hash, role, created_at),
    )
    row = get_by_id(conn, user_id)
    assert row is not None
    return row
