# 01 — SQLite Database Schema & Persistence Design

## 1. SQLite Connection & Engine Configuration

Every SQLite connection opened by the backend MUST execute the following configuration immediately upon connect:

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA busy_timeout = 5000;
PRAGMA foreign_keys = ON;
```

- **Driver Setting:** `sqlite3.connect(db_path, timeout=5.0, isolation_level=None, check_same_thread=False)` with `conn.row_factory = sqlite3.Row`.
- **Why `isolation_level=None`:** Disables Python `sqlite3`'s implicit transaction management so the application controls transaction boundaries explicitly via `BEGIN IMMEDIATE`, `COMMIT`, and `ROLLBACK`.
- **WAL Mode:** Enables concurrent readers alongside serialized writers (`US-03.2 AC-7`, `US-04.3`).
- **Timestamps:** Stored as ISO-8601 UTC text strings with microsecond precision and trailing `Z`, e.g., `2026-11-28T05:45:12.123456Z`, generated in Python via `datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")`. Using fixed-width 27-character UTC ISO-8601 strings guarantees exact lexicographical ordering in SQLite `ORDER BY` and date-range `>=` / `<=` filters.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ sessions : "authenticates"
    users ||--o{ accounts : "owns"
    users ||--o{ transfers : "initiates"
    users ||--o{ idempotency_keys : "scopes"
    users ||--o{ audit_logs : "acts_as"
    accounts ||--o{ ledger_transactions : "records"
    accounts ||--o{ transfers : "source_for"
    accounts ||--o{ transfers : "destination_for"
    transfers ||--o{ ledger_transactions : "links"
    transfers ||--o| idempotency_keys : "produces"
```

---

## 3. Complete SQLite DDL

```sql
-- ============================================================================
-- 1. USERS
-- ============================================================================
CREATE TABLE IF NOT EXISTS users (
    id              TEXT PRIMARY KEY,                  -- UUIDv4 string
    email           TEXT NOT NULL UNIQUE,              -- Trimmed & lowercased
    full_name       TEXT NOT NULL CHECK (length(trim(full_name)) >= 1 AND length(full_name) <= 120),
    date_of_birth   TEXT NULL CHECK (                  -- ISO-8601 date-only 'YYYY-MM-DD'; NULL for legacy/seeded accounts
                        date_of_birth IS NULL
                        OR (
                            length(date_of_birth) = 10
                            AND date_of_birth GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                        )
                    ),
    password_hash   TEXT NOT NULL,                     -- bcrypt hash ($2b$...)
    role            TEXT NOT NULL CHECK (role IN ('customer', 'admin')),
    created_at      TEXT NOT NULL                      -- UTC ISO-8601 e.g. 2026-11-28T05:45:12.123456Z
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users (email);

-- ============================================================================
-- 2. SESSIONS (JWT Revocation & Lifecycle Tracking for US-01.3 / US-01.4)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sessions (
    id              TEXT PRIMARY KEY,                  -- Matches JWT 'jti' claim (UUIDv4)
    user_id         TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at      TEXT NOT NULL,                     -- UTC ISO-8601
    revoked_at      TEXT NULL,                         -- NULL while active; timestamp on logout
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions (expires_at);

-- ============================================================================
-- 3. ACCOUNTS (US-02.1, US-02.2, US-02.3, US-06.1, US-06.2, US-06.3)
-- ============================================================================
CREATE TABLE IF NOT EXISTS accounts (
    id              TEXT PRIMARY KEY,                  -- UUIDv4 string
    user_id         TEXT NOT NULL REFERENCES users(id),
    account_number  TEXT NOT NULL UNIQUE,              -- Human-readable e.g. 'ACC-10000001'
    account_type    TEXT NOT NULL CHECK (account_type IN ('checking', 'savings')),
    nickname        TEXT NULL CHECK (nickname IS NULL OR (length(trim(nickname)) >= 1 AND length(nickname) <= 64)),
    status          TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'frozen')),
    balance_cents   INTEGER NOT NULL DEFAULT 0 CHECK (balance_cents >= 0),
    currency        TEXT NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_accounts_user_id ON accounts (user_id, created_at DESC);
CREATE UNIQUE INDEX IF NOT EXISTS idx_accounts_number ON accounts (account_number);
CREATE INDEX IF NOT EXISTS idx_accounts_status_type ON accounts (status, account_type);

-- Sequence table for deterministic human-readable account numbers (ACC-10000001+)
CREATE TABLE IF NOT EXISTS account_number_seq (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    next_value      INTEGER NOT NULL
);
INSERT OR IGNORE INTO account_number_seq (id, next_value) VALUES (1, 10000001);

-- ============================================================================
-- 4. TRANSFERS (US-04.1, US-04.2, US-04.3)
-- ============================================================================
CREATE TABLE IF NOT EXISTS transfers (
    id                      TEXT PRIMARY KEY,          -- UUIDv4 string
    source_account_id       TEXT NOT NULL REFERENCES accounts(id),
    destination_account_id  TEXT NOT NULL REFERENCES accounts(id),
    initiated_by_user_id    TEXT NOT NULL REFERENCES users(id),
    amount_cents            INTEGER NOT NULL CHECK (amount_cents > 0),
    currency                TEXT NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
    description             TEXT NULL CHECK (description IS NULL OR length(description) <= 255),
    created_at              TEXT NOT NULL,
    CHECK (source_account_id <> destination_account_id)
);

CREATE INDEX IF NOT EXISTS idx_transfers_source ON transfers (source_account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_transfers_dest ON transfers (destination_account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_transfers_user ON transfers (initiated_by_user_id, created_at DESC);

-- ============================================================================
-- 5. LEDGER TRANSACTIONS (Append-Only Financial Ledger: US-03.*, US-04.*, US-05.1, US-05.2)
-- ============================================================================
CREATE TABLE IF NOT EXISTS ledger_transactions (
    seq                     INTEGER PRIMARY KEY AUTOINCREMENT, -- Deterministic tie-breaker
    id                      TEXT NOT NULL UNIQUE,              -- UUIDv4 string
    account_id              TEXT NOT NULL REFERENCES accounts(id),
    transaction_type        TEXT NOT NULL CHECK (
                                transaction_type IN ('deposit', 'withdrawal', 'transfer_out', 'transfer_in')
                            ),
    amount_cents            INTEGER NOT NULL CHECK (amount_cents > 0),
    balance_after_cents     INTEGER NOT NULL CHECK (balance_after_cents >= 0),
    currency                TEXT NOT NULL DEFAULT 'USD' CHECK (currency = 'USD'),
    transfer_id             TEXT NULL REFERENCES transfers(id),
    counterparty_account_id TEXT NULL REFERENCES accounts(id),
    description             TEXT NULL CHECK (description IS NULL OR length(description) <= 255),
    created_at              TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ledger_account_history
    ON ledger_transactions (account_id, created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_ledger_account_type_date
    ON ledger_transactions (account_id, transaction_type, created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_ledger_transfer_id
    ON ledger_transactions (transfer_id);

-- Enforce strict immutability on ledger_transactions at DB level
CREATE TRIGGER IF NOT EXISTS trg_ledger_no_update
BEFORE UPDATE ON ledger_transactions
BEGIN
    SELECT RAISE(ABORT, 'ledger_transactions is immutable: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_ledger_no_delete
BEFORE DELETE ON ledger_transactions
BEGIN
    SELECT RAISE(ABORT, 'ledger_transactions is immutable: deletes are forbidden');
END;

-- ============================================================================
-- 6. IDEMPOTENCY KEYS (Scoped by user_id + idempotency_key: US-04.2, US-04.3)
-- ============================================================================
CREATE TABLE IF NOT EXISTS idempotency_keys (
    id                  TEXT PRIMARY KEY,              -- UUIDv4 string
    user_id             TEXT NOT NULL REFERENCES users(id),
    idempotency_key     TEXT NOT NULL CHECK (length(trim(idempotency_key)) >= 1 AND length(idempotency_key) <= 128),
    request_hash        TEXT NOT NULL,                 -- SHA-256 hex digest of canonical transfer payload
    transfer_id         TEXT NOT NULL REFERENCES transfers(id),
    response_status     INTEGER NOT NULL,              -- e.g. 201
    response_body       TEXT NOT NULL,                 -- Exact serialized JSON response payload
    created_at          TEXT NOT NULL,
    UNIQUE (user_id, idempotency_key)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_idempotency_user_key
    ON idempotency_keys (user_id, idempotency_key);

-- ============================================================================
-- 7. AUDIT LOGS (Append-Only Compliance Trail: US-05.3, US-06.4)
-- ============================================================================
CREATE TABLE IF NOT EXISTS audit_logs (
    seq                 INTEGER PRIMARY KEY AUTOINCREMENT, -- Deterministic ordering tie-breaker
    id                  TEXT NOT NULL UNIQUE,              -- UUIDv4 string
    actor_user_id       TEXT NULL REFERENCES users(id),    -- Nullable for anonymous failed login
    actor_role          TEXT NOT NULL CHECK (actor_role IN ('anonymous', 'customer', 'admin', 'system')),
    action              TEXT NOT NULL CHECK (action IN (
                            'user_registered',
                            'login_succeeded',
                            'login_failed',
                            'logout',
                            'account_created',
                            'deposit_succeeded',
                            'deposit_failed',
                            'withdrawal_succeeded',
                            'withdrawal_failed',
                            'transfer_succeeded',
                            'transfer_failed',
                            'account_frozen',
                            'account_unfrozen',
                            'access_denied'
                        )),
    outcome             TEXT NOT NULL CHECK (outcome IN ('success', 'failure')),
    target_type         TEXT NULL CHECK (target_type IN ('user', 'account', 'transfer', 'session', 'system')),
    target_id           TEXT NULL,                         -- User ID, Account ID, Transfer ID, etc.
    metadata_json       TEXT NOT NULL DEFAULT '{}',        -- Structured JSON (NO secrets/passwords/tokens/raw DOB PII)
    created_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_logs (created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs (action, created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_outcome ON audit_logs (outcome, created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_logs (actor_user_id, created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_target ON audit_logs (target_id, created_at DESC, seq DESC);

-- Enforce strict immutability on audit_logs at DB level (US-05.3 AC-4)
CREATE TRIGGER IF NOT EXISTS trg_audit_no_update
BEFORE UPDATE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'audit_logs is immutable: updates are forbidden');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete
BEFORE DELETE ON audit_logs
BEGIN
    SELECT RAISE(ABORT, 'audit_logs is immutable: deletes are forbidden');
END;
```

---

## 4. Schema Design Notes & Invariants

### 4.1 Monetary Integer Cents (`*_cents`)
- Every balance (`accounts.balance_cents`) and movement (`ledger_transactions.amount_cents`, `ledger_transactions.balance_after_cents`, `transfers.amount_cents`) is stored in integer cents (`100` = `$1.00`).
- `CHECK (balance_cents >= 0)` acts as a database-level backstop guaranteeing a balance can never go negative even if a future code change introduces a bug.
- `CHECK (amount_cents > 0)` prevents zero or negative ledger entries.
- Transfer rows also enforce `CHECK (source_account_id <> destination_account_id)`.

### 4.2 Deterministic Ordering (`seq` + `created_at`)
- Both `ledger_transactions` and `audit_logs` include `seq INTEGER PRIMARY KEY AUTOINCREMENT` alongside `created_at`.
- Within the same microsecond (common in automated test loops or concurrent bursts), `ORDER BY created_at DESC, seq DESC` guarantees strictly deterministic newest-first pagination (`US-05.1`, `US-06.4`).

### 4.3 Human-Readable Account Number Generation
- Inside `BEGIN IMMEDIATE` when opening an account (`US-02.1`):
  1. Read `next_value` from `account_number_seq WHERE id = 1`.
  2. Format `account_number = f"ACC-{next_value}"` (e.g., `ACC-10000001`).
  3. Execute `UPDATE account_number_seq SET next_value = next_value + 1 WHERE id = 1`.
- Because `BEGIN IMMEDIATE` serializes writers, account numbers are guaranteed unique, sequential, and collision-free without retry loops.

### 4.4 Ledger-to-Transfer Integrity
- For every transfer row in `transfers`, **exactly two** rows are written into `ledger_transactions` in the same `BEGIN IMMEDIATE` transaction:
  1. Source row: `account_id = source_account_id`, `transaction_type = 'transfer_out'`, `amount_cents = amount_cents`, `balance_after_cents = new_src_balance`, `transfer_id = transfer.id`, `counterparty_account_id = destination_account_id`.
  2. Destination row: `account_id = destination_account_id`, `transaction_type = 'transfer_in'`, `amount_cents = amount_cents`, `balance_after_cents = new_dst_balance`, `transfer_id = transfer.id`, `counterparty_account_id = source_account_id`.

### 4.5 User `date_of_birth` Column Semantics (`US-01.1`, `US-01.3`)
- **Column Name & SQLite Type:** `users.date_of_birth TEXT NULL`.
- **Format:** Calendar date-only ISO-8601 string `YYYY-MM-DD` (exact 10 characters, no time-of-day or timezone offset). Storing a date-only string eliminates timezone-shift bugs where a birth date shifts by ±1 day between UTC and local timezones.
- **Nullability Rationale:** Kept `NULL`-able at the database schema level to preserve backward compatibility with:
  1. Pre-existing customer records in persisted SQLite volumes migrated from earlier versions.
  2. Out-of-band seeded `admin` accounts (`seed-admin` CLI / `BOOTSTRAP_ADMIN_*`), which do not supply a DOB (`US-01.3 AC-2`).
- **Validation Split (DB vs Application):**
  - **SQLite `CHECK` Constraint (syntactic backstop):** Ensures any non-null value has exact length 10 and matches `GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'`.
  - **Application / Pydantic Layer (authoritative domain rules):** Enforces required presence on self-service registration (`POST /api/v1/auth/register`), valid calendar date (rejecting impossible dates like `2020-02-30` or `2023-02-29`), non-future UTC date, minimum 18-year age eligibility (including Feb 29 -> Mar 1 in non-leap years), and lower bound (`>= 1900-01-01` and `<= 120` years before current UTC date).
- **No Index Required:** `date_of_birth` is not a lookup/filter key; keeping it unindexed avoids unnecessary PII duplication in secondary B-tree structures.

### 4.6 Idempotent Startup Schema Migrations (Persisted SQLite Volumes)
Because `CREATE TABLE IF NOT EXISTS users (...)` does not alter an already-existing `users` table on persisted SQLite files (such as Docker Compose's `banking_data:/data/banking.db` volume), `DatabaseManager.init_db()` MUST run an idempotent migration routine immediately after executing `schema.sql`:

1. Ensure `PRAGMA foreign_keys = ON;` is active.
2. Within an explicit `BEGIN IMMEDIATE ... COMMIT` transaction (rolling back on error):
   - Inspect existing columns of `users` via `PRAGMA table_info(users)`.
   - Collect the set of column names: `{row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}`.
   - If `"date_of_birth"` is **not** present in `users`, execute:
     ```sql
     ALTER TABLE users ADD COLUMN date_of_birth TEXT NULL CHECK (
         date_of_birth IS NULL
         OR (
             length(date_of_birth) = 10
             AND date_of_birth GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
         )
     );
     ```
3. **Idempotency Guarantees:**
   - **Fresh database:** `schema.sql` creates `users` with `date_of_birth`; `PRAGMA table_info(users)` already contains `"date_of_birth"` -> migration is a clean no-op.
   - **Existing pre-DOB database:** `ALTER TABLE` appends `date_of_birth` with value `NULL` for all existing rows (satisfying the `CHECK` constraint without touching existing rows or breaking foreign keys).
   - **Repeated invocations:** Both `python -m app.cli init-db` (`entrypoint.sh`) and FastAPI lifespan startup (`app.main`) call `DatabaseManager.init_db()` safely on every boot.

---

## 5. Admin Bootstrap / Seed Strategy (`US-01.2`, `US-06.*`)

Self-registration (`POST /api/v1/auth/register`) unconditionally assigns `role = 'customer'` and requires a valid `date_of_birth`. Privileged `admin` users are provisioned exclusively out-of-band via environment configuration with `date_of_birth = NULL`:

- **Environment Variables (optional):**
  - `BOOTSTRAP_ADMIN_EMAIL` (e.g., `admin@bank.local`)
  - `BOOTSTRAP_ADMIN_PASSWORD` (must satisfy password complexity rules)
  - `BOOTSTRAP_ADMIN_NAME` (default `"System Administrator"`)
- **Execution Paths:**
  1. **CLI Command:** `python -m app.cli seed-admin` reads the env vars, normalizes email (`strip().lower()`), hashes the password with `bcrypt`, and within `BEGIN IMMEDIATE` inserts into `users (role='admin', date_of_birth=NULL)` if the email does not already exist (idempotent). Records an `audit_logs` entry (`actor_role='system'`, `action='user_registered'`, `outcome='success'`, `target_type='user'`).
  2. **App Lifespan Startup (when all 3 or email+password env vars are set):** Runs the same idempotent `seed_admin_if_configured()` helper during FastAPI startup so local Docker/dev servers work out of the box once `.env` is configured.
  3. **Test Fixtures (`pytest`):** Tests inject test admin accounts directly via `seed_admin(...)` with ephemeral/test-local credentials defined in `tests/conftest.py`, keeping source code free of hardcoded credentials.
