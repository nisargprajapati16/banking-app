# 02 — REST API Contracts (`/api/v1`)

## 1. Global API Conventions

- **Base URL Prefix:** `/api/v1`
- **Content-Type:** `application/json; charset=utf-8`
- **Authentication Header:** `Authorization: Bearer <access_token>`
- **Strict Payload Validation:** All Pydantic v2 request models use `ConfigDict(extra="forbid")` so unknown fields (such as `role` on registration or `balance` on account creation) are rejected with `422 Unprocessable Entity`.
- **Timestamps:** All response timestamps are UTC ISO-8601 strings ending in `Z` (e.g., `"2026-11-28T05:45:12.123456Z"`).

### 1.1 Monetary Representation & Parsing Rules
- **Request Input (`amount`):**
  - Accepts either a decimal string (canonical, e.g., `"50.25"`, `"100"`, `"100.5"`) or a finite JSON number (`50.25`, `100`).
  - **Reject (`422`):** Booleans (`true`/`false`), `null`, empty/whitespace strings, non-numeric strings, `NaN`/`Infinity`, values `<= 0` (`"0"`, `"0.00"`, `"-10.00"`), values with more than 2 decimal places (`"12.345"`, `10.999`, `"10.500"`), and values exceeding `$1,000,000,000.00`.
  - Parsed via `decimal.Decimal` (converting JSON floats via `Decimal(str(val))` after `math.isfinite` check) and scaled to integer cents (`int(dec * 100)`).
- **Response Output (`amount`, `balance`, `balance_after`):**
  - Always serialized as an **exact 2-decimal USD string** (e.g., `"0.00"`, `"150.25"`, `"1000.00"`), alongside `"currency": "USD"`.

### 1.2 Standard Error Response Envelope
Every `4xx`/`5xx` error (including FastAPI validation errors via a custom `RequestValidationError` handler) MUST return the following unified JSON format:

```json
{
  "error": {
    "code": "INSUFFICIENT_FUNDS",
    "message": "Insufficient funds in source account.",
    "details": [
      {
        "field": "amount",
        "reason": "Requested withdrawal of 100.00 exceeds available balance of 99.99."
      }
    ]
  }
}
```

- `details` is always a JSON array (empty `[]` when not field-specific).
- **Canonical Error Codes & HTTP Statuses:**
  - `401 Unauthorized`: `UNAUTHENTICATED`, `INVALID_CREDENTIALS`, `INVALID_TOKEN`, `TOKEN_EXPIRED`, `TOKEN_REVOKED`
  - `403 Forbidden`: `FORBIDDEN`, `ACCOUNT_OWNERSHIP_REQUIRED`
  - `404 Not Found`: `ACCOUNT_NOT_FOUND`, `USER_NOT_FOUND`
  - `409 Conflict`: `EMAIL_ALREADY_EXISTS`, `ACCOUNT_FROZEN`, `INSUFFICIENT_FUNDS`, `INVALID_ACCOUNT_STATE`, `IDEMPOTENCY_KEY_CONFLICT`
  - `422 Unprocessable Entity`: `VALIDATION_ERROR`, `INVALID_AMOUNT`, `INVALID_DATE_RANGE`, `SAME_ACCOUNT_TRANSFER`, `IDEMPOTENCY_KEY_REQUIRED`
  - `500 Internal Server Error`: `INTERNAL_ERROR`

---

## 2. Health Endpoint

### `GET /api/v1/health`
- **Auth:** Public
- **Response `200 OK`:**
```json
{
  "status": "ok",
  "database": "connected"
}
```

---

## 3. Auth & Users Endpoints (`01-auth-and-users`)

### 3.1 `POST /api/v1/auth/register` (`US-01.1`)
- **Auth:** Public (`anonymous`)
- **Request Body:**
```json
{
  "full_name": "Alice Morgan",
  "email": "Alice@Example.com",
  "date_of_birth": "1995-05-15",
  "password": "SecurePass123"
}
```
- **Validation Rules (all failures return `422 Unprocessable Entity` with `error.code = "VALIDATION_ERROR"` and unified `error.details` items):**
  - `full_name`: required string, trimmed, 1–120 chars.
  - `email`: required string, valid email format, trimmed & lowercased before uniqueness check and persistence.
  - `date_of_birth`: required string, validated in the following strict order (using current UTC calendar date `today_utc = datetime.now(UTC).date()`):
    1. **Presence & Type (`US-01.1 AC-5`):** Field is required. Omitted field returns `422 VALIDATION_ERROR` (`field: "date_of_birth"`, `reason: "Field required"`). `null` or blank/whitespace-only string (`""`, `"   "`) returns `422 VALIDATION_ERROR` (`field: "date_of_birth"`, `reason: "Date of birth is required."`). Non-string JSON types (integer, boolean, array, object) return `422 VALIDATION_ERROR` (`field: "date_of_birth"`, `reason: "Date of birth must be a valid calendar date in YYYY-MM-DD format."`).
    2. **Strict Format & Calendar Validity (`US-01.1 AC-6`):** Must strictly match `^\d{4}-\d{2}-\d{2}$` (no leading/trailing whitespace, no single-digit month/day like `"1995-5-15"`, no slash format like `"05/15/1995"`, and no time-of-day/timezone component like `"1995-05-15T00:00:00Z"`) AND resolve to an actual Gregorian calendar date via `date(year, month, day)` (rejecting impossible dates such as `"2020-02-30"`, `"2023-02-29"`, `"1995-13-01"`). Failure returns `422 VALIDATION_ERROR` (`field: "date_of_birth"`, `reason: "Date of birth must be a valid calendar date in YYYY-MM-DD format."`).
    3. **Non-Future Check (`US-01.1 AC-7`):** Checked *before* the minimum-age check so future dates receive the specific future-date error. If `dob > today_utc`, reject with `422 VALIDATION_ERROR` (`field: "date_of_birth"`, `reason: "Date of birth cannot be in the future."`).
    4. **Minimum Banking Age — 18+ Years Old (`US-01.1 AC-8`, `AC-9`):** Compute `eighteenth_birthday`:
       - If `dob.month == 2 and dob.day == 29` and not `calendar.isleap(dob.year + 18)`: `eighteenth_birthday = date(dob.year + 18, 3, 1)` (March 1 of the 18th year).
       - Otherwise: `eighteenth_birthday = date(dob.year + 18, dob.month, dob.day)`.
       - If `today_utc < eighteenth_birthday`, reject with `422 VALIDATION_ERROR` (`field: "date_of_birth"`, `reason: "Registrants must be at least 18 years old."`).
       - If `today_utc == eighteenth_birthday` (exact 18th birthday today, or March 1 of the 18th year for Feb 29 DOB), registration is eligible and accepted.
    5. **Lower Bound — Not Unrealistically Ancient (`US-01.1 AC-10`):** Compute `rolling_min_dob`:
       - If `today_utc.month == 2 and today_utc.day == 29` and not `calendar.isleap(today_utc.year - 120)`: `rolling_min_dob = date(today_utc.year - 120, 3, 1)`.
       - Otherwise: `rolling_min_dob = date(today_utc.year - 120, today_utc.month, today_utc.day)`.
       - `min_allowed_dob = max(date(1900, 1, 1), rolling_min_dob)`.
       - If `dob < min_allowed_dob`, reject with `422 VALIDATION_ERROR` (`field: "date_of_birth"`, `reason: "Date of birth is outside the acceptable range (must be on or after 1900-01-01 and within the last 120 years)."`).
  - `password`: required string, 8–128 chars, must contain at least one ASCII letter (`[A-Za-z]`) and at least one digit (`[0-9]`).
  - Role is **always** assigned as `"customer"`; any unknown field (including `role`) is rejected with `422 VALIDATION_ERROR` via `ConfigDict(extra="forbid")`.
- **Response `201 Created`:**
```json
{
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "full_name": "Alice Morgan",
    "email": "alice@example.com",
    "date_of_birth": "1995-05-15",
    "role": "customer",
    "created_at": "2026-11-28T05:45:12.123456Z"
  }
}
```
- **Example `422 Unprocessable Entity` (Invalid DOB):**
```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "details": [
      {
        "field": "date_of_birth",
        "reason": "Registrants must be at least 18 years old."
      }
    ]
  }
}
```
- **Errors:** `409 EMAIL_ALREADY_EXISTS`, `422 VALIDATION_ERROR`.

---

### 3.2 `POST /api/v1/auth/login` (`US-01.2`)
- **Auth:** Public (`anonymous`)
- **Request Body:**
```json
{
  "email": "Alice@Example.com",
  "password": "SecurePass123"
}
```
- **Validation Rules:** Both `email` (non-empty after trim, valid syntax or non-blank string) and `password` (non-empty string) required (`422` if blank/missing).
- **Behavior:** Generic `401 INVALID_CREDENTIALS` (`"Invalid email or password."`) on both unknown email and wrong password. Records `login_succeeded` or `login_failed` in `audit_logs`.
- **Response `200 OK`:**
```json
{
  "access_token": "<jwt_access_token>",
  "token_type": "bearer",
  "expires_in": 3600,
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "full_name": "Alice Morgan",
    "email": "alice@example.com",
    "date_of_birth": "1995-05-15",
    "role": "customer",
    "created_at": "2026-11-28T05:45:12.123456Z"
  }
}
```
  - Note: `user` uses the shared `UserResponse` schema; `date_of_birth` is `"YYYY-MM-DD"` when stored, or `null` for legacy/seeded accounts (such as seeded `admin` users) created without a DOB.
- **Errors:** `401 INVALID_CREDENTIALS`, `422 VALIDATION_ERROR`.

---

### 3.3 `GET /api/v1/auth/me` (`US-01.3`)
- **Auth:** Authenticated (`customer` or `admin`)
- **Response `200 OK`:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "full_name": "Alice Morgan",
  "email": "alice@example.com",
  "date_of_birth": "1995-05-15",
  "role": "customer",
  "created_at": "2026-11-28T05:45:12.123456Z"
}
```
  - **Backward Compatibility (`US-01.3 AC-2`):** For pre-existing migrated users or seeded `admin` accounts whose `users.date_of_birth` is `NULL`, returns `200 OK` with `"date_of_birth": null`.
  - **Read-Only in MVP:** No `PATCH`/`PUT /api/v1/auth/me` mutation endpoint exists in MVP; `date_of_birth` is immutable via self-service after registration.
  - **PII Scoping (`US-01.3 AC-5`):** `date_of_birth` is returned *only* on self-scoped auth responses (`POST /auth/register`, `POST /auth/login`, `GET /auth/me`) and is never included on any account, transfer, transaction, counterparty, or audit-log response.
- **Errors:** `401 UNAUTHENTICATED` / `TOKEN_REVOKED` / `TOKEN_EXPIRED` / `INVALID_TOKEN`.

---

### 3.4 `POST /api/v1/auth/logout` (`US-01.4`)
- **Auth:** Authenticated (`customer` or `admin`)
- **Request Body:** None (empty body)
- **Behavior:** Marks `sessions.revoked_at` for current JWT `jti` and records `logout` audit log entry.
- **Response `200 OK`:**
```json
{
  "message": "Logged out successfully."
}
```
- **Errors:** `401 UNAUTHENTICATED` / `TOKEN_REVOKED`.

---

## 4. Customer Bank Accounts Endpoints (`02-accounts`)

> **Role Rule:** Account creation, listing, details, deposits, withdrawals, transfers, and customer transaction history require an authenticated user. Customer self-service endpoints enforce strict ownership (`account.user_id == current_user.id`) unless otherwise specified. (If an `admin` calls customer-only account opening or customer endpoints, they are subject to the same ownership rules or denied if `customer` role is enforced; for clarity, `US-02.1`–`US-05.2` allow `customer` on owned accounts and reject `admin` with `403 FORBIDDEN` when opening/transacting on customer accounts so roles remain cleanly separated, OR allow any authenticated user to own accounts—Wait: per `01-auth-and-users.md` & `02-accounts.md`: "As an authenticated customer, I want to open a new checking or savings bank account". Restricting `/api/v1/accounts*` and `/api/v1/transfers` to `role == 'customer'` ensures clean RBAC isolation between `customer` and `admin`!)

### 4.1 `POST /api/v1/accounts` (`US-02.1`)
- **Auth:** Authenticated `customer`
- **Request Body:**
```json
{
  "account_type": "savings",
  "nickname": "Emergency Fund"
}
```
  - `account_type`: `"checking"` or `"savings"` (required).
  - `nickname`: optional string; trimmed, if empty after trim treated as `null`; max 64 chars.
  - Extra fields (such as `balance`) rejected with `422`.
- **Response `201 Created`:**
```json
{
  "id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "account_number": "ACC-10000001",
  "account_type": "savings",
  "nickname": "Emergency Fund",
  "status": "active",
  "balance": "0.00",
  "currency": "USD",
  "created_at": "2026-11-28T05:46:00.000000Z",
  "updated_at": "2026-11-28T05:46:00.000000Z"
}
```
- **Errors:** `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `422 VALIDATION_ERROR`.

---

### 4.2 `GET /api/v1/accounts` (`US-02.2`)
- **Auth:** Authenticated `customer`
- **Response `200 OK`:**
```json
{
  "items": [
    {
      "id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
      "user_id": "550e8400-e29b-41d4-a716-446655440000",
      "account_number": "ACC-10000001",
      "account_type": "checking",
      "nickname": null,
      "status": "active",
      "balance": "250.00",
      "currency": "USD",
      "created_at": "2026-11-28T05:46:00.000000Z",
      "updated_at": "2026-11-28T05:48:00.000000Z"
    }
  ]
}
```
- **Errors:** `401 UNAUTHENTICATED`, `403 FORBIDDEN`.

---

### 4.3 `GET /api/v1/accounts/{account_id}` (`US-02.3`)
- **Auth:** Authenticated `customer` (must own `account_id`)
- **Path Parameter:** `account_id` (UUID string)
- **Response `200 OK`:** Single account object (same schema as item in `4.2`).
- **Errors:**
  - `401 UNAUTHENTICATED`
  - `403 ACCOUNT_OWNERSHIP_REQUIRED` (if account exists and belongs to another user; records `access_denied` audit log)
  - `404 ACCOUNT_NOT_FOUND` (if `account_id` does not exist)

---

## 5. Deposits & Withdrawals Endpoints (`03-deposits-and-withdrawals`)

### 5.1 `POST /api/v1/accounts/{account_id}/deposit` (`US-03.1`)
- **Auth:** Authenticated `customer` (must own `account_id`)
- **Request Body:**
```json
{
  "amount": "50.25",
  "description": "Paycheck"
}
```
  - `amount`: positive decimal (`>= 0.01`, max 2 decimal places).
  - `description`: optional string, trimmed, max 255 chars.
- **Response `201 Created`:**
```json
{
  "transaction": {
    "id": "tx-uuid-0001",
    "account_id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
    "transaction_type": "deposit",
    "amount": "50.25",
    "balance_after": "150.25",
    "currency": "USD",
    "transfer_id": null,
    "counterparty_account_id": null,
    "description": "Paycheck",
    "created_at": "2026-11-28T05:50:00.000000Z"
  },
  "account": {
    "id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
    "account_number": "ACC-10000001",
    "status": "active",
    "balance": "150.25",
    "currency": "USD"
  }
}
```
- **Errors (all business rejections logged in `audit_logs`):**
  - `401 UNAUTHENTICATED`
  - `403 ACCOUNT_OWNERSHIP_REQUIRED`
  - `404 ACCOUNT_NOT_FOUND`
  - `409 ACCOUNT_FROZEN`
  - `422 INVALID_AMOUNT` / `VALIDATION_ERROR`

---

### 5.2 `POST /api/v1/accounts/{account_id}/withdraw` (`US-03.2`)
- **Auth:** Authenticated `customer` (must own `account_id`)
- **Request Body:**
```json
{
  "amount": "50.25",
  "description": "ATM Withdrawal"
}
```
- **Response `201 Created`:** Same envelope as `5.1` with `"transaction_type": "withdrawal"`.
- **Errors (all business rejections logged in `audit_logs`):**
  - `401 UNAUTHENTICATED`
  - `403 ACCOUNT_OWNERSHIP_REQUIRED`
  - `404 ACCOUNT_NOT_FOUND`
  - `409 ACCOUNT_FROZEN`
  - `409 INSUFFICIENT_FUNDS`
  - `422 INVALID_AMOUNT` / `VALIDATION_ERROR`

---

## 6. Internal Transfers Endpoints (`04-transfers`)

### 6.1 `POST /api/v1/transfers` (`US-04.1`, `US-04.2`, `US-04.3`)
- **Auth:** Authenticated `customer` (must own `source_account_id`)
- **Required Header:**
  - `Idempotency-Key`: Non-empty string after trimming, 1–128 characters. Missing or whitespace-only returns `422 IDEMPOTENCY_KEY_REQUIRED`.
- **Request Body:**
```json
{
  "source_account_id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
  "destination_account_id": "b2c3d4e5-f6a7-4890-bcde-000000000002",
  "amount": "125.50",
  "description": "Monthly savings transfer"
}
```
  - **Destination Addressing Rule:** Caller must provide **exactly one** of `destination_account_id` (UUID) or `destination_account_number` (e.g., `"ACC-10000002"`). Providing neither or both returns `422 VALIDATION_ERROR`.
  - `amount`: positive decimal (`>= 0.01`, max 2 decimal places).
  - `description`: optional string, trimmed, max 255 chars.
- **Response `201 Created`** (also returned verbatim on idempotent replay):
```json
{
  "transfer": {
    "id": "tr-uuid-0001",
    "source_account_id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
    "source_account_number": "ACC-10000001",
    "destination_account_id": "b2c3d4e5-f6a7-4890-bcde-000000000002",
    "destination_account_number": "ACC-10000002",
    "amount": "125.50",
    "currency": "USD",
    "description": "Monthly savings transfer",
    "source_balance_after": "174.50",
    "created_at": "2026-11-28T05:55:00.000000Z"
  },
  "idempotency_key": "tx-abc-123",
  "idempotent_replay": false
}
```
  - Note on `idempotent_replay`: On the first execution, `"idempotent_replay": false` is stored and returned; on subsequent replays, the stored JSON response may be returned directly (with `"idempotent_replay": true` or identical original body—both satisfy `US-04.2 AC-1` because `transfer.id`, `amount`, and account balances are identical and no duplicate ledger rows exist; returning `idempotent_replay: true` in the response wrapper while keeping `transfer` identical is helpful for clients).
- **Errors:**
  - `401 UNAUTHENTICATED`
  - `403 ACCOUNT_OWNERSHIP_REQUIRED` (source account belongs to another user)
  - `404 ACCOUNT_NOT_FOUND` (source or destination account not found)
  - `409 IDEMPOTENCY_KEY_CONFLICT` (same user + key reused with mismatched payload parameters)
  - `409 ACCOUNT_FROZEN` (source OR destination account is `frozen`)
  - `409 INSUFFICIENT_FUNDS` (source balance `< amount`)
  - `422 SAME_ACCOUNT_TRANSFER` (source and destination resolve to the same account)
  - `422 IDEMPOTENCY_KEY_REQUIRED` / `INVALID_AMOUNT` / `VALIDATION_ERROR`

---

## 7. Customer Transaction History Endpoints (`05-transactions-and-audit`)

### 7.1 `GET /api/v1/accounts/{account_id}/transactions` (`US-05.1`, `US-05.2`)
- **Auth:** Authenticated `customer` (must own `account_id`)
- **Query Parameters:**
  - `page`: integer `>= 1`, default `1`
  - `page_size`: integer `1..100`, default `20`
  - `type` (optional): one of `deposit`, `withdrawal`, `transfer_out`, `transfer_in`, or `transfer` (matches both `transfer_out` and `transfer_in`). Any other value returns `422 VALIDATION_ERROR`.
  - `start_date` (optional): ISO date `YYYY-MM-DD` (interpreted inclusively as `YYYY-MM-DDT00:00:00.000000Z`) or full ISO-8601 UTC datetime.
  - `end_date` (optional): ISO date `YYYY-MM-DD` (interpreted inclusively as `YYYY-MM-DDT23:59:59.999999Z`) or full ISO-8601 UTC datetime.
  - Validation: If both `start_date` and `end_date` are provided and resolved `start_date > end_date`, return `422 INVALID_DATE_RANGE`. Malformed dates return `422 VALIDATION_ERROR`.
- **Ordering:** `created_at DESC, seq DESC` (newest-first, deterministic).
- **Response `200 OK`:**
```json
{
  "items": [
    {
      "id": "tx-uuid-0002",
      "account_id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
      "transaction_type": "transfer_out",
      "amount": "125.50",
      "balance_after": "174.50",
      "currency": "USD",
      "transfer_id": "tr-uuid-0001",
      "counterparty_account_id": "b2c3d4e5-f6a7-4890-bcde-000000000002",
      "counterparty_account_number": "ACC-10000002",
      "description": "Monthly savings transfer",
      "created_at": "2026-11-28T05:55:00.000000Z"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_count": 1,
    "total_pages": 1
  }
}
```
  - Note: `total_pages = math.ceil(total_count / page_size)` (`0` when `total_count == 0`).
- **Errors:** `401 UNAUTHENTICATED`, `403 ACCOUNT_OWNERSHIP_REQUIRED`, `404 ACCOUNT_NOT_FOUND`, `422 VALIDATION_ERROR` / `INVALID_DATE_RANGE`.

---

## 8. Admin Controls Endpoints (`06-admin-controls`)

> **Role Rule:** Every `/api/v1/admin/*` endpoint strictly requires `role == "admin"`. Any authenticated `customer` attempting these endpoints receives `403 FORBIDDEN` and triggers an `access_denied` entry in `audit_logs`.

### 8.1 `GET /api/v1/admin/accounts` (`US-06.1`)
- **Auth:** Authenticated `admin`
- **Query Parameters:**
  - `page`: integer `>= 1`, default `1`
  - `page_size`: integer `1..100`, default `20`
  - `status` (optional): `active` or `frozen`
  - `account_type` (optional): `checking` or `savings`
  - `search` (optional): trimmed substring (max 100 chars) matching `account_number`, owner `full_name`, or owner `email` (case-insensitive)
- **Response `200 OK`:**
```json
{
  "items": [
    {
      "id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
      "account_number": "ACC-10000001",
      "account_type": "checking",
      "nickname": "Primary",
      "status": "active",
      "balance": "174.50",
      "currency": "USD",
      "owner": {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "full_name": "Alice Morgan",
        "email": "alice@example.com"
      },
      "created_at": "2026-11-28T05:46:00.000000Z",
      "updated_at": "2026-11-28T05:55:00.000000Z"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_count": 1,
    "total_pages": 1
  }
}
```
- **PII Minimization Note:** `owner` intentionally exposes only `{id, full_name, email}` (matching `US-06.1`) and does **not** include `date_of_birth` in bulk account listings or search filters.
- **Errors:** `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `422 VALIDATION_ERROR`.

---

### 8.2 `POST /api/v1/admin/accounts/{account_id}/freeze` (`US-06.2`)
- **Auth:** Authenticated `admin`
- **Request Body:**
```json
{
  "reason": "Suspected unauthorized activity"
}
```
  - `reason`: required, trimmed length 3–255 characters.
- **Behavior:** Only transitions `active` -> `frozen`. If already `frozen`, returns `409 INVALID_ACCOUNT_STATE`. Writes `account_frozen` audit log with `previous_status`, `new_status`, and `reason`.
- **Response `200 OK`:** Updated admin account object (`status: "frozen"`).
- **Errors:** `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `404 ACCOUNT_NOT_FOUND`, `409 INVALID_ACCOUNT_STATE`, `422 VALIDATION_ERROR`.

---

### 8.3 `POST /api/v1/admin/accounts/{account_id}/unfreeze` (`US-06.3`)
- **Auth:** Authenticated `admin`
- **Request Body:**
```json
{
  "reason": "Customer identity verified"
}
```
  - `reason`: required, trimmed length 3–255 characters.
- **Behavior:** Only transitions `frozen` -> `active`. If already `active`, returns `409 INVALID_ACCOUNT_STATE`. Writes `account_unfrozen` audit log with `previous_status`, `new_status`, and `reason`.
- **Response `200 OK`:** Updated admin account object (`status: "active"`).
- **Errors:** `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `404 ACCOUNT_NOT_FOUND`, `409 INVALID_ACCOUNT_STATE`, `422 VALIDATION_ERROR`.

---

### 8.4 `GET /api/v1/admin/audit-logs` (`US-06.4`)
- **Auth:** Authenticated `admin`
- **Query Parameters:**
  - `page`: integer `>= 1`, default `1`
  - `page_size`: integer `1..100`, default `20`
  - `action` (optional): valid audit action enum (`user_registered`, `login_succeeded`, `login_failed`, `logout`, `account_created`, `deposit_succeeded`, `deposit_failed`, `withdrawal_succeeded`, `withdrawal_failed`, `transfer_succeeded`, `transfer_failed`, `account_frozen`, `account_unfrozen`, `access_denied`)
  - `outcome` (optional): `success` or `failure`
  - `actor_id` (optional): user ID string
  - `target_id` (optional): target entity ID string
  - `start_date`, `end_date` (optional): inclusive ISO date (`YYYY-MM-DD`) or UTC ISO-8601 datetime (`start_date > end_date` -> `422 INVALID_DATE_RANGE`)
- **Ordering:** `created_at DESC, seq DESC` (newest-first).
- **Response `200 OK`:**
```json
{
  "items": [
    {
      "id": "aud-uuid-0001",
      "actor_user_id": "admin-uuid-0001",
      "actor_role": "admin",
      "action": "account_frozen",
      "outcome": "success",
      "target_type": "account",
      "target_id": "a1b2c3d4-e5f6-4789-abcd-000000000001",
      "metadata": {
        "previous_status": "active",
        "new_status": "frozen",
        "reason": "Suspected unauthorized activity"
      },
      "created_at": "2026-11-28T06:00:00.000000Z"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_count": 1,
    "total_pages": 1
  }
}
```
- **Errors:** `401 UNAUTHENTICATED`, `403 FORBIDDEN`, `422 VALIDATION_ERROR` / `INVALID_DATE_RANGE`.
