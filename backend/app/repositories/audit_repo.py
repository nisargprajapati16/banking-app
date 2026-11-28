from __future__ import annotations

import sqlite3


def create_entry(
    conn: sqlite3.Connection,
    *,
    audit_id: str,
    actor_user_id: str | None,
    actor_role: str,
    action: str,
    outcome: str,
    target_type: str | None,
    target_id: str | None,
    metadata_json: str,
    created_at: str,
) -> None:
    conn.execute(
        """
        INSERT INTO audit_logs (
            id, actor_user_id, actor_role, action, outcome,
            target_type, target_id, metadata_json, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            audit_id,
            actor_user_id,
            actor_role,
            action,
            outcome,
            target_type,
            target_id,
            metadata_json,
            created_at,
        ),
    )


def list_audit_logs(
    conn: sqlite3.Connection,
    *,
    action: str | None,
    outcome: str | None,
    actor_id: str | None,
    target_id: str | None,
    start_date: str | None,
    end_date: str | None,
    page: int,
    page_size: int,
) -> tuple[list[sqlite3.Row], int]:
    clauses: list[str] = []
    params: list[object] = []

    if action is not None:
        clauses.append("action = ?")
        params.append(action)

    if outcome is not None:
        clauses.append("outcome = ?")
        params.append(outcome)

    if actor_id is not None:
        clauses.append("actor_user_id = ?")
        params.append(actor_id)

    if target_id is not None:
        clauses.append("target_id = ?")
        params.append(target_id)

    if start_date is not None:
        clauses.append("created_at >= ?")
        params.append(start_date)

    if end_date is not None:
        clauses.append("created_at <= ?")
        params.append(end_date)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    count_row = conn.execute(
        f"SELECT COUNT(*) AS total_count FROM audit_logs {where_sql}",
        tuple(params),
    ).fetchone()
    total_count = int(count_row["total_count"]) if count_row is not None else 0

    offset = (page - 1) * page_size
    rows = conn.execute(
        f"""
        SELECT
            seq, id, actor_user_id, actor_role, action, outcome,
            target_type, target_id, metadata_json, created_at
        FROM audit_logs
        {where_sql}
        ORDER BY created_at DESC, seq DESC
        LIMIT ? OFFSET ?
        """,
        (*params, page_size, offset),
    ).fetchall()

    return rows, total_count
