from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")
_ACCOUNT_TYPE_CURRENT_RE = re.compile(
    r"account_type\s+text\s+not\s+null\s+check\s*\([^)]*'current'",
    re.IGNORECASE,
)


class DatabaseManager:
    """Manages SQLite connections, WAL configuration, and explicit BEGIN IMMEDIATE transactions."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    def _ensure_parent_dir(self) -> None:
        if self.db_path == ":memory:":
            return
        parent = Path(self.db_path).expanduser().resolve().parent
        parent.mkdir(parents=True, exist_ok=True)

    def connect(self, *, enable_wal: bool = False) -> sqlite3.Connection:
        """Open a configured sqlite3 connection with isolation_level=None."""
        conn = sqlite3.connect(
            self.db_path,
            timeout=5.0,
            isolation_level=None,
            check_same_thread=False,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 5000;")
        if enable_wal:
            conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_db(self) -> None:
        """Initialize database file, WAL mode, tables, indexes, and immutability triggers."""
        self._ensure_parent_dir()
        schema_sql = _SCHEMA_PATH.read_text(encoding="utf-8")
        conn = self.connect(enable_wal=True)
        try:
            conn.executescript(schema_sql)
            # Ensure foreign_keys remains ON after executescript
            conn.execute("PRAGMA foreign_keys = ON;")
            self._migrate_accounts_add_current_type(conn)
        finally:
            conn.close()

    def _migrate_accounts_add_current_type(self, conn: sqlite3.Connection) -> None:
        """Idempotently migrate pre-existing accounts table to allow 'current' account_type."""
        row = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'accounts';"
        ).fetchone()
        if row is None or not row["sql"]:
            return
        if _ACCOUNT_TYPE_CURRENT_RE.search(row["sql"]):
            return

        # Disable foreign_keys outside transaction (SQLite ignores PRAGMA inside active tx)
        conn.execute("PRAGMA foreign_keys = OFF;")
        try:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                # Re-check after acquiring write lock in case another process migrated first
                locked_row = conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'accounts';"
                ).fetchone()
                if (
                    locked_row is None
                    or not locked_row["sql"]
                    or _ACCOUNT_TYPE_CURRENT_RE.search(locked_row["sql"])
                ):
                    conn.execute("ROLLBACK;")
                    return
                conn.execute(
                    """
                    CREATE TABLE accounts_new (
                        id              TEXT PRIMARY KEY,
                        user_id         TEXT NOT NULL REFERENCES users(id),
                        account_number  TEXT NOT NULL UNIQUE,
                        account_type    TEXT NOT NULL CHECK (account_type IN ('checking', 'savings', 'current')),
                        nickname        TEXT NULL CHECK (nickname IS NULL OR (length(trim(nickname)) >= 1 AND length(nickname) <= 64)),
                        status          TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'frozen')),
                        balance_cents   INTEGER NOT NULL DEFAULT 0 CHECK (balance_cents >= 0),
                        currency        TEXT NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
                        created_at      TEXT NOT NULL,
                        updated_at      TEXT NOT NULL
                    );
                    """
                )
                conn.execute(
                    """
                    INSERT INTO accounts_new (
                        id, user_id, account_number, account_type, nickname,
                        status, balance_cents, currency, created_at, updated_at
                    )
                    SELECT
                        id, user_id, account_number, account_type, nickname,
                        status, balance_cents, currency, created_at, updated_at
                    FROM accounts;
                    """
                )
                conn.execute("DROP TABLE accounts;")
                conn.execute("ALTER TABLE accounts_new RENAME TO accounts;")
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_accounts_user_id ON accounts (user_id, created_at DESC);"
                )
                conn.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_accounts_number ON accounts (account_number);"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_accounts_status_type ON accounts (status, account_type);"
                )
                fk_violations = conn.execute("PRAGMA foreign_key_check;").fetchall()
                if fk_violations:
                    raise RuntimeError(
                        "Foreign key check failed during accounts migration: "
                        f"{[dict(v) for v in fk_violations]}"
                    )
                conn.execute("COMMIT;")
            except Exception:
                try:
                    conn.execute("ROLLBACK;")
                except sqlite3.Error:
                    pass
                raise
        finally:
            conn.execute("PRAGMA foreign_keys = ON;")

    @contextmanager
    def read_connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a read-only configured connection and close it on exit."""
        conn = self.connect(enable_wal=False)
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def write_transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute a block inside an explicit BEGIN IMMEDIATE ... COMMIT/ROLLBACK transaction."""
        conn = self.connect(enable_wal=False)
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def ping(self) -> bool:
        """Verify database connectivity."""
        with self.read_connection() as conn:
            row = conn.execute("SELECT 1 AS ok").fetchone()
            return row is not None and row["ok"] == 1
