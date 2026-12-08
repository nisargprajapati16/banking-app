# 03 — Security, Authorization, Concurrency & Audit Architecture

## 1. Password Security & Secrets Management

### 1.1 Password Hashing
- Use `bcrypt` directly (`bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=settings.bcrypt_rounds))` and `bcrypt.checkpw(...)`).
- Default `BCRYPT_ROUNDS = 12` (configurable via environment variable `BCRYPT_ROUNDS`, minimum 4 for fast unit tests, >= 10 in dev/prod).
- Passwords and password hashes are **never** included in API responses, application logs, exception tracebacks, or `audit_logs.metadata_json`.

### 1.2 Environment-Driven Secrets (Zero Hardcoded Secrets)
- `JWT_SECRET_KEY`: Must be provided via environment variable (minimum 32 characters recommended).
  - If `JWT_SECRET_KEY` is missing at application startup, `Settings` MUST raise a configuration error and refuse to boot (no fallback static string in Python source).
  - Local development uses `.env` (git-ignored, documented in `.env.example`).
  - Automated `pytest` suites generate or inject a fresh test secret in `tests/conftest.py`.

---

## 2. Authentication, JWT Lifecycle & Logout Invalidation (`US-01.2` – `US-01.4`)

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI Auth Dependency
    participant DB as SQLite (sessions + users)

    C->>API: Request with Authorization: Bearer <jwt>
    API->>API: Decode & verify HS256 signature + exp
    API->>DB: SELECT session + user WHERE sessions.id = jti
    alt Session missing, expired, or revoked_at IS NOT NULL
        API-->>C: 401 Unauthorized (TOKEN_REVOKED / UNAUTHENTICATED)
    else Session active
        API->>API: Check RBAC role & resource ownership
        alt Unauthorized role or non-owner
            API->>DB: Commit audit_logs (access_denied)
            API-->>C: 403 Forbidden
        else Authorized
            API-->>C: Execute handler
        end
    end
```

### 2.1 Token Claims (`HS256`)
- `sub`: `user.id` (UUIDv4)
- `jti`: `session.id` (UUIDv4)
- `role`: `"customer"` | `"admin"`
- `iat`: issued-at Unix timestamp (UTC)
- `exp`: expiration Unix timestamp (`iat + JWT_ACCESS_TOKEN_EXPIRE_SECONDS`, default `3600`)
- **No PII in JWT Payload:** User PII such as `date_of_birth` MUST NOT be embedded in JWT claims; `sessions JOIN users` is the sole authoritative source for `GET /api/v1/auth/me`.

### 2.2 Server-Side Session Revocation (`US-01.4 AC-1`)
1. **On `POST /api/v1/auth/login`:**
   - Look up user by `email = email.strip().lower()`.
   - Verify password with `bcrypt.checkpw`; if user missing or password wrong, record `login_failed` audit event (with `actor_user_id = user.id` if email matched, else `null`, `actor_role = user.role` or `'anonymous'`, and `metadata = {"reason": "invalid_credentials"}` — never logging password) and return `401 INVALID_CREDENTIALS`.
   - On success, insert row into `sessions (id=jti, user_id, expires_at, revoked_at=NULL, created_at)` and `login_succeeded` into `audit_logs` atomically.
2. **On every protected request (`get_current_user` dependency):**
   - Require `Authorization: Bearer <token>`. Missing/malformed header returns `401 UNAUTHENTICATED`.
   - Verify JWT signature and `exp`.
   - Query `sessions JOIN users` by `jti`: reject with `401 TOKEN_REVOKED` if `revoked_at IS NOT NULL`, or `401 TOKEN_EXPIRED` if `expires_at <= now`.
3. **On `POST /api/v1/auth/logout`:**
   - Inside `BEGIN IMMEDIATE`, `UPDATE sessions SET revoked_at = :now WHERE id = :jti AND revoked_at IS NULL` and insert `logout` into `audit_logs`.
   - Any subsequent API call using that token immediately fails at step 2 with `401 TOKEN_REVOKED`.

---

## 3. RBAC & Ownership Isolation (`US-01.4`, `US-02.3`, `US-06.*`)

### 3.1 Role Guard Dependencies
- `require_customer(current_user)`: Allows `current_user.role == "customer"`. If `admin` attempts customer-only banking actions, records `access_denied` audit log and raises `403 FORBIDDEN`.
- `require_admin(current_user)`: Allows `current_user.role == "admin"`. If `customer` attempts any `/api/v1/admin/*` endpoint, records `access_denied` audit log (`actor_user_id=current_user.id`, `actor_role="customer"`, `target_type="system"`, `metadata={"path": request.url.path}`) and raises `403 FORBIDDEN`.

### 3.2 Ownership Check Order (404 vs 403)
For `/api/v1/accounts/{account_id}*` and transfer `source_account_id`:
1. Look up account by ID.
2. If not found -> return `404 ACCOUNT_NOT_FOUND` (matches `US-02.3 AC-3`, `US-03.1 AC-5`, `US-05.1 AC-5`).
3. If `account.user_id != current_user.id` -> record `access_denied` audit log (`target_type="account"`, `target_id=account.id`) and return `403 ACCOUNT_OWNERSHIP_REQUIRED` (matches `US-02.3 AC-2`, `US-03.1 AC-4`, `US-03.2 AC-6`, `US-04.1 AC-6`, `US-05.1 AC-4`).

### 3.3 PII Protection & Data Minimization (`date_of_birth` — `US-01.1`, `US-01.3`, `US-05.3`)
- **Classification:** `users.date_of_birth` is Personally Identifiable Information (PII).
- **Strict Self-Scoped Disclosure:**
  - `date_of_birth` is returned **only** for the owning/authenticated user in `POST /api/v1/auth/register` (`response.user`), `POST /api/v1/auth/login` (`response.user`), and `GET /api/v1/auth/me`.
  - Unauthenticated requests or requests with malformed/expired/revoked tokens to `GET /api/v1/auth/me` fail with `401` before any profile or DOB data is loaded or returned (`US-01.3 AC-3`, `AC-4`).
  - Customer banking endpoints (`/api/v1/accounts*`, `/api/v1/transfers`, `/api/v1/accounts/{id}/transactions`) MUST NEVER return any user's `date_of_birth`, including counterparty owner data (`US-01.3 AC-5`).
  - Admin bulk account overview endpoints (`GET /api/v1/admin/accounts`, freeze/unfreeze responses) expose only `{id, full_name, email}` on `owner` and omit `date_of_birth` per data minimization.
- **Audit Log & Log Redaction (`US-01.1`, `US-05.3 AC-3`):**
  - `audit_logs.metadata_json` MUST NEVER contain `date_of_birth` (raw or derived), plaintext passwords, password hashes, or session secret tokens.
  - On `user_registered`, write only minimal non-secret/non-DOB metadata (e.g., `{"email": req.email, "role": "customer"}`).
  - Application logs and exception payloads must likewise never log raw `date_of_birth` values or passwords.
- **Immutability in MVP:** No self-service endpoint may modify `users.date_of_birth` after registration.

---

## 4. Concurrency, Atomicity & Deadlock Prevention (`US-03.2`, `US-04.1`, `US-04.3`)

### 4.1 SQLite Write Serialization Pattern
Every mutating service method uses a central context manager `db.write_transaction()` backed by `isolation_level=None`:

```python
# Blueprint (not full application code)
conn = get_connection()  # WAL=ON, busy_timeout=5000, foreign_keys=ON, isolation_level=None
conn.execute("BEGIN IMMEDIATE")
try:
    result = execute_business_logic(conn)
    conn.execute("COMMIT")
    return result
except Exception:
    conn.execute("ROLLBACK")
    raise
```

**Why this eliminates double-spending (`US-03.2 AC-7`, `US-04.3 AC-1`):**
1. Suppose `ACC-101` has `100.00` (`10000` cents), and two concurrent requests (`T1` and `T2`) both withdraw/transfer `80.00` (`8000` cents).
2. `T1` executes `BEGIN IMMEDIATE` and acquires SQLite's single writer lock **before** reading `ACC-101`'s balance.
3. `T2` attempts `BEGIN IMMEDIATE` and waits inside SQLite's `busy_timeout = 5000` ms queue.
4. `T1` reads `balance_cents = 10000`, verifies `10000 >= 8000`, executes `UPDATE accounts SET balance_cents = balance_cents - 8000 WHERE id = ? AND balance_cents >= 8000` (defense-in-depth guarded update!), writes ledger/transfer/audit rows, and executes `COMMIT`.
5. `T2` immediately wakes up with the writer lock, reads the **fresh** committed `balance_cents = 2000`, sees `2000 < 8000`, rolls back, records a `withdrawal_failed` / `transfer_failed` audit entry, and returns `409 INSUFFICIENT_FUNDS`.
6. Final balance is `20.00` (`2000` cents); negative balance is impossible.

### 4.2 Deadlock-Free Bidirectional Transfers (`US-04.3 AC-3`)
- Because SQLite `BEGIN IMMEDIATE` acquires the database write lock atomically before touching any row, lock-order inversion deadlocks between `ACC-101 -> ACC-202` and `ACC-202 -> ACC-101` cannot occur.
- Additionally, inside the transaction, the transfer service loads both accounts in deterministic ascending UUID order (`SELECT * FROM accounts WHERE id IN (?, ?) ORDER BY id ASC`) and checks both `status == 'active'` before mutating balances.

### 4.3 Concurrent Same-Idempotency-Key Race Safety (`US-04.2`, `US-04.3 AC-2`)
Trace when Request A and Request B arrive simultaneously with the same `user_id` and `Idempotency-Key = "race-key"`:
1. Both serialize at `BEGIN IMMEDIATE`.
2. **Winner (Request A):**
   - Queries `SELECT * FROM idempotency_keys WHERE user_id = ? AND idempotency_key = ?` -> none.
   - Computes `request_hash = sha256(canonical_json({source_account_id, destination_account_id_or_number, amount_cents, description}))`.
   - Validates ownership, active statuses, distinct accounts, and sufficient balance.
   - Debits source, credits destination, inserts `transfers` row, inserts `transfer_out` + `transfer_in` into `ledger_transactions`, inserts `transfer_succeeded` into `audit_logs`.
   - Inserts `(user_id, idempotency_key, request_hash, transfer_id, response_status=201, response_body=json_str)` into `idempotency_keys`.
   - `COMMIT`.
3. **Follower (Request B):**
   - Acquires `BEGIN IMMEDIATE` immediately after Request A commits.
   - Queries `idempotency_keys` -> **found!**
   - Compares `existing.request_hash == incoming.request_hash`:
     - **Match:** Rolls back/ends read-only without mutating any balance or ledger row, parses `existing.response_body` (optionally setting `idempotent_replay: true`), and returns `existing.response_status` (`201`).
     - **Mismatch:** Rolls back, records `transfer_failed` audit entry (`reason: "idempotency_key_conflict"`), and returns `409 IDEMPOTENCY_KEY_CONFLICT`.
4. **Failed/Rejected Initial Attempt Semantics:**
   - If Request A fails validation (`422`), authorization (`403`), or business state (`409` insufficient funds / frozen account), the `BEGIN IMMEDIATE` transaction rolls back and **no row is inserted into `idempotency_keys`**.
   - Therefore, no phantom debit/credit occurs, and the caller can safely fix the issue (e.g., deposit funds or unfreeze account) and retry with the same key cleanly without corrupting conservation of funds (`US-04.2`).

---

## 5. Failure-Safe Audit Logging Pattern (`US-05.3`)

To guarantee that audit logs are **atomic with success** AND **never lost on rollback**:

1. **Success Path:**
   ```text
   BEGIN IMMEDIATE
     -> mutate accounts / transfers / ledger_transactions / sessions
     -> INSERT INTO audit_logs (outcome='success', ...)
   COMMIT
   ```
2. **Rejection / Rollback Path:**
   ```text
   BEGIN IMMEDIATE
     -> detect frozen account / insufficient funds / idempotency conflict
   ROLLBACK   <-- ensures zero domain/ledger state changes persist
   
   BEGIN IMMEDIATE
     -> INSERT INTO audit_logs (outcome='failure', metadata={reason: ...})
   COMMIT     <-- persists audit record in an independent transaction
   raise DomainError(...)
   ```
3. **Auth / RBAC Denial Path:**
   - Before raising `401` (on `login_failed`) or `403` (on `access_denied`), call `audit_service.record_standalone(...)` which opens and commits its own `BEGIN IMMEDIATE ... INSERT INTO audit_logs ... COMMIT`.

### 5.1 Audited Events Matrix
| Event Action | Trigger | Outcome | Actor | Target |
| :--- | :--- | :--- | :--- | :--- |
| `user_registered` | `POST /auth/register` success (or admin seed) | `success` | new user / `system` | `user:<id>` (metadata excludes password & raw `date_of_birth`) |
| `login_succeeded` | `POST /auth/login` valid credentials | `success` | user | `session:<jti>` |
| `login_failed` | `POST /auth/login` wrong password or unknown email | `failure` | user or `null` (`anonymous`) | `user:<id>` or `null` |
| `logout` | `POST /auth/logout` | `success` | user | `session:<jti>` |
| `account_created` | `POST /accounts` | `success` | customer | `account:<id>` |
| `deposit_succeeded` | `POST /accounts/{id}/deposit` | `success` | customer | `account:<id>` |
| `deposit_failed` | Deposit rejected (frozen/not found) | `failure` | customer | `account:<id>` |
| `withdrawal_succeeded` | `POST /accounts/{id}/withdraw` | `success` | customer | `account:<id>` |
| `withdrawal_failed` | Withdrawal rejected (insufficient funds/frozen) | `failure` | customer | `account:<id>` |
| `transfer_succeeded` | `POST /transfers` | `success` | customer | `transfer:<id>` |
| `transfer_failed` | Transfer rejected (insufficient funds/frozen/conflict) | `failure` | customer | `account:<src_id>` |
| `account_frozen` | `POST /admin/accounts/{id}/freeze` | `success` | admin | `account:<id>` |
| `account_unfrozen` | `POST /admin/accounts/{id}/unfreeze` | `success` | admin | `account:<id>` |
| `access_denied` | Non-owner access or `customer` calling `/admin/*` | `failure` | authenticated user | `account:<id>` or `system` |
