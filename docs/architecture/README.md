# Banking Application MVP — System Architecture Overview

## 1. Purpose & Document Map

This directory defines the complete, implementation-ready technical architecture for the **Banking Application MVP**, derived directly from [AGENTS.md](../../AGENTS.md) and all modular specifications in [docs/requirements/](../requirements/README.md).

| Document | Scope |
| :--- | :--- |
| [README.md](./README.md) | High-level system architecture, component diagram, Architecture Decision Records (ADRs), and end-to-end story traceability matrix (`US-01.1` – `US-07.1`). |
| [01-database-schema.md](./01-database-schema.md) | SQLite WAL configuration, full DDL (`CREATE TABLE`, `CHECK`, `FOREIGN KEY`, `UNIQUE`), idempotent schema migrations, integer-cent monetary columns, append-only immutability triggers, indexes, and admin bootstrap strategy. |
| [02-api-contracts.md](./02-api-contracts.md) | RESTful `/api/v1` endpoint specifications, authentication & `Idempotency-Key` headers, exact decimal string payloads, DOB validation rules, pagination/filter contracts, standard error envelope, and HTTP status codes. |
| [03-security-and-concurrency.md](./03-security-and-concurrency.md) | Password hashing, PII isolation (`date_of_birth`), JWT + session revocation lifecycle, RBAC & ownership guards, SQLite `BEGIN IMMEDIATE` serialization, deadlock-free transfers, idempotency race safety, and failure-safe audit logging. |
| [04-project-structure-and-frontend.md](./04-project-structure-and-frontend.md) | `backend/` and `frontend/` directory layouts, backend layered architecture, React + TypeScript + Tailwind CSS routing/component/theming architecture, and local dev/test configuration. |

---

## 2. High-Level System Architecture

```mermaid
flowchart LR
    Browser["React + TypeScript + Tailwind SPA\n(Vite Dev / Static Bundle)"]
    API["FastAPI Application\n(/api/v1 Routers + Pydantic v2)"]
    Auth["Auth & RBAC Layer\n(JWT + Sessions + Ownership Guards)"]
    Services["Domain Services\n(Accounts, Ledger, Transfers, Admin, Audit)"]
    DB[("SQLite Database\nWAL Mode + busy_timeout=5000\nBEGIN IMMEDIATE Serialization")]

    Browser -->|"HTTPS / JSON + Bearer JWT\n+ Idempotency-Key"| API
    API --> Auth
    Auth --> Services
    Services -->|"Explicit SQL + Parameterized Queries\n(Integer Cents)"| DB
```

### Architectural Principles
1. **Strict Single-Source-of-Truth Monetary Arithmetic:** All money is validated into integer cents (`INTEGER`) at the API boundary, persisted and computed exclusively in integer cents in SQLite, and serialized back to JSON as exact 2-decimal USD strings (e.g., `"150.25"`). Binary floating-point types (`float`) are never used in monetary calculations or storage.
2. **Database-Backed Write Serialization:** SQLite runs in `WAL` mode with `busy_timeout = 5000` ms, `foreign_keys = ON`, and `isolation_level = None` (explicit transaction control). Every balance-mutating or state-mutating operation acquires `BEGIN IMMEDIATE` up front so concurrent readers/writers cannot observe stale balances.
3. **Failure-Resilient Compliance Auditing:** Successful financial/admin mutations write their `audit_logs` record inside the same atomic `BEGIN IMMEDIATE` transaction. Rejected or rolled-back attempts (insufficient funds, frozen account, RBAC denial, invalid login) record their `audit_logs` entry in a separate committed transaction after rollback so compliance evidence is never lost.
4. **Synchronous Route Handlers for SQLite:** FastAPI endpoints interacting with `sqlite3` are declared as synchronous `def` functions (not `async def`) so FastAPI executes them in its AnyIO worker threadpool. This ensures concurrent HTTP requests execute across threads and exercise SQLite's `busy_timeout` lock queue without blocking the asyncio event loop.

---

## 3. Architecture Decision Records (ADRs)

### ADR-001: Direct `sqlite3` with Explicit `BEGIN IMMEDIATE` Transactions
- **Decision:** Use Python standard library `sqlite3` with `isolation_level=None` and a lightweight typed connection/transaction manager instead of an ORM session layer.
- **Rationale:** ORMs frequently issue implicit `BEGIN` (deferred) transactions that upgrade mid-transaction from read to write locks, causing `SQLITE_BUSY` failures that ignore `busy_timeout` during concurrent double-spend tests (`US-03.2 AC-7`, `US-04.3`). Explicit `BEGIN IMMEDIATE` on `isolation_level=None` acquires the write lock deterministically at transaction start and respects `busy_timeout`.
- **Consequences:** All queries are parameterized explicit SQL in dedicated repository modules; zero N+1 ORM surprises and 100% deterministic locking.

### ADR-002: Integer Cents in SQLite + Exact 2-Decimal Strings in JSON Responses
- **Decision:** Store all monetary amounts and balances as signed 64-bit `INTEGER` cents (`*_cents`). Accept JSON strings (preferred, e.g., `"50.25"`) or finite JSON numbers (`50.25`, `100`) on input, validate with `decimal.Decimal` (`<= 2` decimal places, strictly `> 0.00`), and serialize monetary fields in responses as exact 2-decimal strings (e.g., `"50.25"`).
- **Rationale:** Satisfies Core Invariant #2 across Python, SQLite, and JavaScript without binary floating-point rounding drift.

### ADR-003: JWT Access Tokens Backed by Server-Side `sessions` Table
- **Decision:** Issue signed `HS256` JWTs containing `jti` (session UUID), `sub` (user ID), `role`, `iat`, and `exp`, paired with a `sessions` table keyed by `id = jti`.
- **Rationale:** Pure stateless JWTs cannot satisfy `US-01.4 AC-1` (invalidating a token immediately upon logout). Checking `sessions.revoked_at IS NULL AND expires_at > CURRENT_TIMESTAMP` on an indexed primary key lookup takes sub-millisecond time in SQLite while guaranteeing immediate token invalidation on logout.

### ADR-004: Dedicated `transfers` Header + Paired `ledger_transactions` Rows
- **Decision:** Model each internal transfer with a parent `transfers` record (holding `id`, `source_account_id`, `destination_account_id`, `amount_cents`, `initiated_by_user_id`, `description`, `created_at`) and two linked `ledger_transactions` rows (`transfer_out` on source, `transfer_in` on destination) referencing `transfer_id`.
- **Rationale:** Guarantees conservation of funds, deterministic per-account pagination (`US-05.1`), and clean idempotent response reconstruction (`US-04.2`).

### ADR-005: `idempotency_keys` Scoped by `(user_id, idempotency_key)` Persisted Atomically on Execution
- **Decision:** Store idempotency records in `idempotency_keys` with a composite `UNIQUE(user_id, idempotency_key)` constraint, canonical `request_hash` (SHA-256), `transfer_id`, `response_status`, and `response_body`.
- **Rationale:** Within `BEGIN IMMEDIATE`, checking and inserting the idempotency record alongside the transfer debit/credit makes duplicate concurrent submissions (`US-04.3 AC-2`) atomic. Reusing the key with different parameters triggers `409 Conflict`; keys across different users remain isolated (`US-04.2 AC-3`).

### ADR-006: Environment-Driven Secrets & Idempotent Admin Bootstrap
- **Decision:** Read `JWT_SECRET_KEY` and optional `BOOTSTRAP_ADMIN_*` credentials from environment variables. Never hardcode static secret strings or default admin passwords in source code.
- **Rationale:** Satisfies security best practices while providing deterministic admin provisioning for local development (`seed-admin` CLI / optional startup hook) and automated QA tests (`tests/conftest.py`).

### ADR-007: Nullable ISO-8601 Date-Only Storage (`YYYY-MM-DD`) & Idempotent Startup Migration for `users.date_of_birth`
- **Decision:** Store customer Date of Birth on `users.date_of_birth` as `TEXT NULL` in strict ISO-8601 calendar date format (`YYYY-MM-DD`, no time or timezone component), enforced as mandatory and validated (18+ UTC age eligibility, non-future, `>= 1900-01-01` and `<= 120` years) on `POST /api/v1/auth/register`. Apply an idempotent startup schema migration (`PRAGMA table_info(users)` + `ALTER TABLE users ADD COLUMN date_of_birth TEXT NULL ...`) inside `DatabaseManager.init_db()`.
- **Rationale:** Storing a timezone-free calendar date prevents off-by-one-day timezone shifts; keeping the column nullable preserves zero-downtime backward compatibility for existing persisted SQLite volumes and out-of-band seeded `admin` users (`US-01.3 AC-2`); excluding `date_of_birth` from JWT claims, `audit_logs.metadata_json`, and cross-customer/bulk-admin responses enforces PII isolation (`US-01.3 AC-5`, `US-05.3 AC-3`).

### ADR-008: Client-Side Class-Based Dark/Light Theme Architecture (`darkMode: 'class'`) with Anti-FOUC Boot Script
- **Decision:** Implement Light and Dark theme support (`US-07.1`) strictly on the client side using Tailwind CSS class-based dark mode (`darkMode: 'class'` in `frontend/tailwind.config.js`), an inline pre-paint boot script in `frontend/index.html`, a resilient pure utility module (`frontend/src/utils/theme.ts`), a top-level `ThemeProvider` (`frontend/src/context/ThemeContext.tsx`) wrapping `AuthProvider`, and a shared accessible `ThemeToggle` component (`frontend/src/components/ThemeToggle.tsx`) mounted across all unauthenticated and authenticated views. Persist only `'light' | 'dark'` under the isolated `localStorage` key `banking_theme`, decoupled from authentication token storage (`banking_access_token`).
- **Rationale:**
  - Satisfies the BA domain boundary that appearance theme is a per-browser/device visual preference requiring **zero backend database schema, API, or security changes** (`01-database-schema.md`, `02-api-contracts.md`, and `03-security-and-concurrency.md` remain completely unaffected).
  - Running a tiny, XSS-free inline script in `<head>` toggles `<html class="dark">`, `data-theme`, and `color-scheme` synchronously before first paint, preventing Flash of Unstyled Content (FOUC) on reload (`AC-3`, `AC-4`, `AC-6`).
  - Wrapping `localStorage` and `matchMedia` reads/writes in isolated `try/catch` guards with strict `'light' | 'dark'` validation satisfies corrupted-value recovery (`AC-9`) and restricted-storage graceful degradation (`AC-10`).
  - Mounting `ThemeProvider` above `AuthProvider` and keeping `banking_theme` separate from `banking_access_token` guarantees login, logout, `401` forced sign-out, and Customer ↔ Admin session switches never corrupt theme state or leak protected access (`AC-11`).

---

## 4. End-to-End Traceability Matrix (`US-01.1` – `US-07.1`)

| Story ID | Story Name | Primary DB Tables | API Endpoint(s) | Frontend Route / View |
| :--- | :--- | :--- | :--- | :--- |
| **US-01.1** | Customer Registration (with DOB) | `users` (`date_of_birth`), `audit_logs` | `POST /api/v1/auth/register` | `/register` (`RegisterPage` + DOB input & validation) |
| **US-01.2** | User Login & Credential Verification | `users`, `sessions`, `audit_logs` | `POST /api/v1/auth/login` | `/login` (`LoginPage`) |
| **US-01.3** | View Authenticated User Profile (with DOB) | `users` (`date_of_birth`), `sessions` | `GET /api/v1/auth/me` | App Shell (`AuthContext`) + `/dashboard` Profile Summary |
| **US-01.4** | Logout & Role Boundary Enforcement | `sessions`, `audit_logs` | `POST /api/v1/auth/logout` + all protected endpoints | Navbar Logout + `ProtectedRoute` / `AdminRoute` |
| **US-02.1** | Open a New Bank Account | `accounts`, `audit_logs` | `POST /api/v1/accounts` | `/dashboard` (`OpenAccountModal` / form) |
| **US-02.2** | List Owned Bank Accounts | `accounts` | `GET /api/v1/accounts` | `/dashboard` (`CustomerDashboardPage`) |
| **US-02.3** | View Single Account Details & Balance | `accounts`, `audit_logs` (on denied) | `GET /api/v1/accounts/{account_id}` | `/accounts/:accountId` (`AccountDetailPage`) |
| **US-03.1** | Deposit Funds into an Active Account | `accounts`, `ledger_transactions`, `audit_logs` | `POST /api/v1/accounts/{account_id}/deposit` | `/accounts/:accountId` (`DepositWithdrawPanel`) |
| **US-03.2** | Withdraw Funds from an Active Account | `accounts`, `ledger_transactions`, `audit_logs` | `POST /api/v1/accounts/{account_id}/withdraw` | `/accounts/:accountId` (`DepositWithdrawPanel`) |
| **US-04.1** | Internal Account-to-Account Transfer | `accounts`, `transfers`, `ledger_transactions`, `audit_logs` | `POST /api/v1/transfers` | `/transfers` (`TransferPage`) |
| **US-04.2** | Idempotent Transfer Execution | `idempotency_keys`, `transfers` | `POST /api/v1/transfers` (`Idempotency-Key` header) | `/transfers` (`TransferPage` key lifecycle) |
| **US-04.3** | Concurrent Transfer & Double-Spend Protection | `accounts`, `transfers`, `ledger_transactions`, `idempotency_keys` | `POST /api/v1/transfers` (with `BEGIN IMMEDIATE`) | `/transfers` (submit lock + safe retry) |
| **US-05.1** | View Paginated Account Transaction History | `ledger_transactions`, `accounts` | `GET /api/v1/accounts/{account_id}/transactions` | `/accounts/:accountId` (`TransactionHistoryTable`) |
| **US-05.2** | Filter Transactions by Type and Date Range | `ledger_transactions`, `accounts` | `GET /api/v1/accounts/{account_id}/transactions?type=&start_date=&end_date=` | `/accounts/:accountId` (`TransactionFilters`) |
| **US-05.3** | Immutable Audit Log Recording | `audit_logs` (+ append-only triggers) | Triggered internally by all auth, account, ledger, transfer & admin endpoints | N/A (system-wide) / viewed in `US-06.4` |
| **US-06.1** | Admin Customer & Account Overview | `accounts`, `users`, `audit_logs` (on denied) | `GET /api/v1/admin/accounts` | `/admin` (`AdminAccountsPage`) |
| **US-06.2** | Admin Freeze Account | `accounts`, `audit_logs` | `POST /api/v1/admin/accounts/{account_id}/freeze` | `/admin` (`FreezeAccountModal`) |
| **US-06.3** | Admin Unfreeze Account | `accounts`, `audit_logs` | `POST /api/v1/admin/accounts/{account_id}/unfreeze` | `/admin` (`UnfreezeAccountModal`) |
| **US-06.4** | Admin Audit Log Inspection | `audit_logs` | `GET /api/v1/admin/audit-logs` | `/admin/audit-logs` (`AdminAuditLogsPage`) |
| **US-07.1** | Dark and Light Theme Support | None (client-side `localStorage['banking_theme']`) | None (zero backend API changes) | All routes (`/login`, `/register`, `/dashboard`, `/accounts/:accountId`, `/transfers`, `/admin`, `/admin/audit-logs`) via `ThemeProvider` + `ThemeToggle` + `dark:` Tailwind classes |
