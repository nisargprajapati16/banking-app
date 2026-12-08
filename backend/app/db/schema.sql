-- ============================================================================
-- 1. USERS
-- ============================================================================
CREATE TABLE IF NOT EXISTS users (
    id              TEXT PRIMARY KEY,
    email           TEXT NOT NULL UNIQUE,
    full_name       TEXT NOT NULL CHECK (length(trim(full_name)) >= 1 AND length(full_name) <= 120),
    date_of_birth   TEXT NULL CHECK (
                        date_of_birth IS NULL
                        OR (
                            length(date_of_birth) = 10
                            AND date_of_birth GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                        )
                    ),
    password_hash   TEXT NOT NULL,
    role            TEXT NOT NULL CHECK (role IN ('customer', 'admin')),
    created_at      TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users (email);

-- ============================================================================
-- 2. SESSIONS (JWT Revocation & Lifecycle Tracking)
-- ============================================================================
CREATE TABLE IF NOT EXISTS sessions (
    id              TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at      TEXT NOT NULL,
    revoked_at      TEXT NULL,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires_at ON sessions (expires_at);

-- ============================================================================
-- 3. ACCOUNTS
-- ============================================================================
CREATE TABLE IF NOT EXISTS accounts (
    id              TEXT PRIMARY KEY,
    user_id         TEXT NOT NULL REFERENCES users(id),
    account_number  TEXT NOT NULL UNIQUE,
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

CREATE TABLE IF NOT EXISTS account_number_seq (
    id              INTEGER PRIMARY KEY CHECK (id = 1),
    next_value      INTEGER NOT NULL
);
INSERT OR IGNORE INTO account_number_seq (id, next_value) VALUES (1, 10000001);

-- ============================================================================
-- 4. TRANSFERS
-- ============================================================================
CREATE TABLE IF NOT EXISTS transfers (
    id                      TEXT PRIMARY KEY,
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
-- 5. LEDGER TRANSACTIONS (Append-Only Financial Ledger)
-- ============================================================================
CREATE TABLE IF NOT EXISTS ledger_transactions (
    seq                     INTEGER PRIMARY KEY AUTOINCREMENT,
    id                      TEXT NOT NULL UNIQUE,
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
-- 6. IDEMPOTENCY KEYS
-- ============================================================================
CREATE TABLE IF NOT EXISTS idempotency_keys (
    id                  TEXT PRIMARY KEY,
    user_id             TEXT NOT NULL REFERENCES users(id),
    idempotency_key     TEXT NOT NULL CHECK (length(trim(idempotency_key)) >= 1 AND length(idempotency_key) <= 128),
    request_hash        TEXT NOT NULL,
    transfer_id         TEXT NOT NULL REFERENCES transfers(id),
    response_status     INTEGER NOT NULL,
    response_body       TEXT NOT NULL,
    created_at          TEXT NOT NULL,
    UNIQUE (user_id, idempotency_key)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_idempotency_user_key
    ON idempotency_keys (user_id, idempotency_key);

-- ============================================================================
-- 7. AUDIT LOGS (Append-Only Compliance Trail)
-- ============================================================================
CREATE TABLE IF NOT EXISTS audit_logs (
    seq                 INTEGER PRIMARY KEY AUTOINCREMENT,
    id                  TEXT NOT NULL UNIQUE,
    actor_user_id       TEXT NULL REFERENCES users(id),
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
    target_id           TEXT NULL,
    metadata_json       TEXT NOT NULL DEFAULT '{}',
    created_at          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_audit_created_at ON audit_logs (created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_logs (action, created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_outcome ON audit_logs (outcome, created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_logs (actor_user_id, created_at DESC, seq DESC);
CREATE INDEX IF NOT EXISTS idx_audit_target ON audit_logs (target_id, created_at DESC, seq DESC);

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
