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
    account_type    TEXT NOT NULL CHECK (account_type IN ('checking', 'savings', 'current')),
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
    metadata_json       TEXT NOT NULL DEFAULT '{}',        -- Structured JSON (NO secrets/passwords/tokens)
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

### 4.5 Idempotent Schema Migration for Existing SQLite Databases (`accounts.account_type`)
- **Why Required:** SQLite does not support `ALTER TABLE ... MODIFY/DROP CONSTRAINT` for `CHECK` constraints, and `CREATE TABLE IF NOT EXISTS accounts (...)` is a no-op on already-initialized databases (such as a persisted Docker named volume `banking_data` at `/data/banking.db`). Without a migration, inserting `account_type = 'current'` into a pre-existing database fails with `sqlite3.IntegrityError: CHECK constraint failed`.
- **Execution Point:** Run automatically and idempotently inside `DatabaseManager.init_db()` immediately after `executescript(schema_sql)`.
- **Detection Logic:**
  1. Query `sqlite_master` for the existing `accounts` table DDL:
     ```sql
     SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'accounts';
     ```
  2. Check whether `'current'` is already present in the `account_type` `CHECK` constraint of `accounts.sql` (e.g., match `re.search(r"account_type\s+text\s+not\s+null\s+check\s*\([^)]*'current'", accounts_sql, re.IGNORECASE)`).
  3. If `'current'` is already present, do nothing (safe, idempotent no-op for fresh and already-migrated databases).
- **Safe Transactional Table-Rebuild Steps (when `'current'` is missing):**
  1. **Disable foreign keys outside the transaction** (SQLite ignores `PRAGMA foreign_keys` changes made inside an active transaction):
     ```sql
     PRAGMA foreign_keys = OFF;
     ```
  2. **Acquire exclusive write lock:**
     ```sql
     BEGIN IMMEDIATE;
     ```
  3. **Create `accounts_new`** with the updated DDL (`CHECK (account_type IN ('checking', 'savings', 'current'))`) and identical columns/constraints.
  4. **Copy all existing rows verbatim** using an explicit column list:
     ```sql
     INSERT INTO accounts_new (
         id, user_id, account_number, account_type, nickname,
         status, balance_cents, currency, created_at, updated_at
     )
     SELECT
         id, user_id, account_number, account_type, nickname,
         status, balance_cents, currency, created_at, updated_at
     FROM accounts;
     ```
  5. **Drop old `accounts` and rename `accounts_new` -> `accounts`:**
     ```sql
     DROP TABLE accounts;
     ALTER TABLE accounts_new RENAME TO accounts;
     ```
     > **Critical SQLite Pitfall Avoided:** Do **not** rename `accounts` to `accounts_old` before dropping it; SQLite 3.26+ automatically rewrites `REFERENCES accounts(id)` in child tables (`transfers`, `ledger_transactions`) to `REFERENCES accounts_old(id)` when `accounts` is renamed. Creating `accounts_new`, copying rows, executing `DROP TABLE accounts`, and then `ALTER TABLE accounts_new RENAME TO accounts` preserves all child `FOREIGN KEY` declarations pointing to `accounts(id)` untouched.
  6. **Recreate all indexes on `accounts`** (which were dropped with the old `accounts` table):
     ```sql
     CREATE INDEX IF NOT EXISTS idx_accounts_user_id ON accounts (user_id, created_at DESC);
     CREATE UNIQUE INDEX IF NOT EXISTS idx_accounts_number ON accounts (account_number);
     CREATE INDEX IF NOT EXISTS idx_accounts_status_type ON accounts (status, account_type);
     ```
  7. **Verify referential integrity before committing:**
     ```sql
     PRAGMA foreign_key_check;
     ```
     If `PRAGMA foreign_key_check` returns any violation rows, execute `ROLLBACK` and raise an exception so a corrupted database state can never be committed.
  8. **Commit and restore connection pragmas:**
     Execute `COMMIT`, and in a `finally` block always restore `PRAGMA foreign_keys = ON;`.

---

## 5. Admin Bootstrap / Seed Strategy (`US-01.2`, `US-06.*`)

Self-registration (`POST /api/v1/auth/register`) unconditionally assigns `role = 'customer'`. Privileged `admin` users are provisioned exclusively out-of-band via environment configuration:

- **Environment Variables (optional):**
  - `BOOTSTRAP_ADMIN_EMAIL` (e.g., `admin@bank.local`)
  - `BOOTSTRAP_ADMIN_PASSWORD` (must satisfy password complexity rules)
  - `BOOTSTRAP_ADMIN_NAME` (default `"System Administrator"`)
- **Execution Paths:**
  1. **CLI Command:** `python -m app.cli seed-admin` reads the env vars, normalizes email (`strip().lower()`), hashes the password with `bcrypt`, and within `BEGIN IMMEDIATE` inserts into `users (role='admin')` if the email does not already exist (idempotent). Records an `audit_logs` entry (`actor_role='system'`, `action='user_registered'`, `outcome='success'`, `target_type='user'`).
  2. **App Lifespan Startup (when all 3 or email+password env vars are set):** Runs the same idempotent `seed_admin_if_configured()` helper during FastAPI startup so local Docker/dev servers work out of the box once `.env` is configured.
  3. **Test Fixtures (`pytest`):** Tests inject test admin accounts directly via `seed_admin(...)` with ephemeral/test-local credentials defined in `tests/conftest.py`, keeping source code free of hardcoded credentials.
