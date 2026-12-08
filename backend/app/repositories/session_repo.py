from __future__ import annotations

import sqlite3


def create_session(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    user_id: str,
    expires_at: str,
    created_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO sessions (id, user_id, expires_at, revoked_at, created_at)
        VALUES (?, ?, ?, NULL, ?)
        """,
        (session_id, user_id, expires_at, created_at),
    )


def get_session_with_user(
    conn: sqlite3.Connection, session_id: str
) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT
            s.id AS session_id,
            s.user_id AS session_user_id,
            s.expires_at AS session_expires_at,
            s.revoked_at AS session_revoked_at,
            u.id AS user_id,
            u.email AS email,
            u.full_name AS full_name,
            u.date_of_birth AS date_of_birth,
            u.role AS role,
            u.created_at AS user_created_at
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.id = ?
        """,
        (session_id,),
    ).fetchone()


def revoke_session(
    conn: sqlite3.Connection,
    *,
    session_id: str,
    revoked_at: str,
) -> bool:
    cursor = conn.execute(
        """
        UPDATE sessions
        SET revoked_at = ?
        WHERE id = ? AND revoked_at IS NULL
        """,
        (revoked_at, session_id),
    )
    return cursor.rowcount == 1
