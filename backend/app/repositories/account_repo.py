from __future__ import annotations

import sqlite3


def allocate_next_account_number(conn: sqlite3.Connection) -> str:
    row = conn.execute(
        "SELECT next_value FROM account_number_seq WHERE id = 1"
    ).fetchone()
    if row is None:
        conn.execute(
            "INSERT INTO account_number_seq (id, next_value) VALUES (1, 10000002)"
        )
        return "ACC-10000001"
    next_val = int(row["next_value"])
    conn.execute(
        "UPDATE account_number_seq SET next_value = next_value + 1 WHERE id = 1"
    )
    return f"ACC-{next_val}"


def create_account(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    user_id: str,
    account_number: str,
    account_type: str,
    nickname: str | None,
    created_at: str,
) -> sqlite3.Row:
    conn.execute(
        """
        INSERT INTO accounts (
            id, user_id, account_number, account_type, nickname,
            status, balance_cents, currency, created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?, 'active', 0, 'USD', ?, ?)
        """,
        (
            account_id,
            user_id,
            account_number,
            account_type,
            nickname,
            created_at,
            created_at,
        ),
    )
    row = get_by_id(conn, account_id)
    assert row is not None
    return row


def list_by_user(conn: sqlite3.Connection, user_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, user_id, account_number, account_type, nickname,
               status, balance_cents, currency, created_at, updated_at
        FROM accounts
        WHERE user_id = ?
        ORDER BY created_at DESC, id ASC
        """,
        (user_id,),
    ).fetchall()


def get_by_id(conn: sqlite3.Connection, account_id: str) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT id, user_id, account_number, account_type, nickname,
               status, balance_cents, currency, created_at, updated_at
        FROM accounts
        WHERE id = ?
        """,
        (account_id,),
    ).fetchone()


def get_by_account_number(
    conn: sqlite3.Connection, account_number: str
) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT id, user_id, account_number, account_type, nickname,
               status, balance_cents, currency, created_at, updated_at
        FROM accounts
        WHERE UPPER(account_number) = UPPER(?)
        """,
        (account_number,),
    ).fetchone()


def get_many_ordered(
    conn: sqlite3.Connection, account_ids: list[str]
) -> list[sqlite3.Row]:
    if not account_ids:
        return []
    placeholders = ", ".join("?" for _ in account_ids)
    return conn.execute(
        f"""
        SELECT id, user_id, account_number, account_type, nickname,
               status, balance_cents, currency, created_at, updated_at
        FROM accounts
        WHERE id IN ({placeholders})
        ORDER BY id ASC
        """,
        tuple(account_ids),
    ).fetchall()


def credit_active_account(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    amount_cents: int,
    updated_at: str,
) -> bool:
    cursor = conn.execute(
        """
        UPDATE accounts
        SET balance_cents = balance_cents + ?, updated_at = ?
        WHERE id = ? AND status = 'active'
        """,
        (amount_cents, updated_at, account_id),
    )
    return cursor.rowcount == 1


def debit_active_account(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    amount_cents: int,
    updated_at: str,
) -> bool:
    cursor = conn.execute(
        """
        UPDATE accounts
        SET balance_cents = balance_cents - ?, updated_at = ?
        WHERE id = ? AND status = 'active' AND balance_cents >= ?
        """,
        (amount_cents, updated_at, account_id, amount_cents),
    )
    return cursor.rowcount == 1


def update_status(
    conn: sqlite3.Connection,
    *,
    account_id: str,
    expected_status: str,
    new_status: str,
    updated_at: str,
) -> bool:
    cursor = conn.execute(
        """
        UPDATE accounts
        SET status = ?, updated_at = ?
        WHERE id = ? AND status = ?
        """,
        (new_status, updated_at, account_id, expected_status),
    )
    return cursor.rowcount == 1


def get_admin_account_by_id(
    conn: sqlite3.Connection, account_id: str
) -> sqlite3.Row | None:
    return conn.execute(
        """
        SELECT
            a.id,
            a.account_number,
            a.account_type,
            a.nickname,
            a.status,
            a.balance_cents,
            a.currency,
            a.created_at,
            a.updated_at,
            u.id AS owner_id,
            u.full_name AS owner_full_name,
            u.email AS owner_email
        FROM accounts a
        JOIN users u ON u.id = a.user_id
        WHERE a.id = ?
        """,
        (account_id,),
    ).fetchone()


def list_admin_accounts(
    conn: sqlite3.Connection,
    *,
    status: str | None,
    account_type: str | None,
    search: str | None,
    page: int,
    page_size: int,
) -> tuple[list[sqlite3.Row], int]:
    clauses: list[str] = []
    params: list[object] = []

    if status is not None:
        clauses.append("a.status = ?")
        params.append(status)

    if account_type is not None:
        clauses.append("a.account_type = ?")
        params.append(account_type)

    if search is not None:
        escaped = (
            search.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )
        pattern = f"%{escaped}%"
        clauses.append(
            "(LOWER(a.account_number) LIKE LOWER(?) ESCAPE '\\' "
            "OR LOWER(u.full_name) LIKE LOWER(?) ESCAPE '\\' "
            "OR LOWER(u.email) LIKE LOWER(?) ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    count_row = conn.execute(
        f"""
        SELECT COUNT(*) AS total_count
        FROM accounts a
        JOIN users u ON u.id = a.user_id
        {where_sql}
        """,
        tuple(params),
    ).fetchone()
    total_count = int(count_row["total_count"]) if count_row is not None else 0

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"""
        SELECT
            a.id,
            a.account_number,
            a.account_type,
            a.nickname,
            a.status,
            a.balance_cents,
            a.currency,
            a.created_at,
            a.updated_at,
            u.id AS owner_id,
            u.full_name AS owner_full_name,
            u.email AS owner_email
        FROM accounts a
        JOIN users u ON u.id = a.user_id
        {where_sql}
        ORDER BY a.created_at DESC, a.id ASC
        LIMIT ? OFFSET ?
        """,
        (*params, page_size, offset),
    ).fetchall()

    return rows, total_count
