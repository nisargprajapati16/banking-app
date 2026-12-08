from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")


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

    def _run_migrations(self, conn: sqlite3.Connection) -> None:
        """Apply idempotent schema migrations for pre-existing SQLite databases."""
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("BEGIN IMMEDIATE")
        try:
            user_columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(users)").fetchall()
            }
            if "date_of_birth" not in user_columns:
                conn.execute(
                    """
                    ALTER TABLE users ADD COLUMN date_of_birth TEXT NULL CHECK (
                        date_of_birth IS NULL
                        OR (
                            length(date_of_birth) = 10
                            AND date_of_birth GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                        )
                    );
                    """
                )
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise

    def init_db(self) -> None:
        """Initialize database file, WAL mode, tables, indexes, immutability triggers, and migrations."""
        self._ensure_parent_dir()
        schema_sql = _SCHEMA_PATH.read_text(encoding="utf-8")
        conn = self.connect(enable_wal=True)
        try:
            conn.executescript(schema_sql)
            # Ensure foreign_keys remains ON after executescript
            conn.execute("PRAGMA foreign_keys = ON;")
            self._run_migrations(conn)
        finally:
            conn.close()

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
