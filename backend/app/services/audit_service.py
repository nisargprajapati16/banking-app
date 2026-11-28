from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from app.core.security import utc_now_iso
from app.db.connection import DatabaseManager
from app.repositories import audit_repo


def record_in_tx(
    conn: sqlite3.Connection,
    *,
    actor_user_id: str | None,
    actor_role: str,
    action: str,
    outcome: str,
    target_type: str | None,
    target_id: str | None,
    metadata: dict[str, Any] | None = None,
    created_at: str | None = None,
) -> None:
    """Insert an immutable audit_logs record inside an existing write transaction."""
    audit_repo.create_entry(
        conn,
        audit_id=str(uuid.uuid4()),
        actor_user_id=actor_user_id,
        actor_role=actor_role,
        action=action,
        outcome=outcome,
        target_type=target_type,
        target_id=target_id,
        metadata_json=json.dumps(metadata or {}, separators=(",", ":"), sort_keys=True),
        created_at=created_at or utc_now_iso(),
    )


def record_standalone(
    db: DatabaseManager,
    *,
    actor_user_id: str | None,
    actor_role: str,
    action: str,
    outcome: str,
    target_type: str | None,
    target_id: str | None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist an audit_logs entry in its own committed BEGIN IMMEDIATE transaction."""
    with db.write_transaction() as conn:
        record_in_tx(
            conn,
            actor_user_id=actor_user_id,
            actor_role=actor_role,
            action=action,
            outcome=outcome,
            target_type=target_type,
            target_id=target_id,
            metadata=metadata,
        )
