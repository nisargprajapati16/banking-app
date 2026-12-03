# Code & Security Review Report

**Project:** Banking Application MVP (`banking_app_agents`)  
**Scope:** `TASK-001` — Add `current` Account Type Support (`feat/TASK-001-current-account` vs `main`)  
**Reviewer:** Independent Code & Security Reviewer Agent  
**Review Verdict:** **`APPROVED`** (0 `BLOCKING` findings; 0 `TASK-001` `WARNING`s / 5 baseline `WARNING`s on `main`; 0 `TASK-001` `NIT`s / 4 baseline `NIT`s on `main`)

---

## 1. Executive Summary & Scope Audited (`TASK-001`)

An independent static code, security, and contract re-audit was performed on `feat/TASK-001-current-account` (`git diff main` plus untracked files `backend/tests/test_db_migration.py` and `docs/tasks/TASK-001-current-account.md`) after remediation of `B-1`, `W-6`, and `N-5`:
- Product Requirements: `docs/requirements/*.md` (`US-02.1`–`US-02.3`, `US-03.1`–`US-03.2`, `US-04.1`, `US-06.1`)
- Architecture, Migration & API Contracts: `docs/architecture/*.md` (`01-database-schema.md`, `02-api-contracts.md`, `03-security-and-concurrency.md`, `04-project-structure-and-frontend.md`)
- Changed & Added Files:
  - Backend: `backend/app/db/schema.sql`, `backend/app/db/connection.py`, `backend/app/schemas/account.py`, `backend/app/schemas/admin.py`, `backend/app/api/v1/admin.py`
  - Backend Tests: `backend/tests/test_db_migration.py`, `backend/tests/test_accounts_and_ledger.py`, `backend/tests/test_admin_and_audit.py`, `backend/tests/test_transfers_and_concurrency.py`
  - Frontend: `frontend/src/types/api.ts`, `frontend/src/utils/format.ts`, `frontend/src/components/OpenAccountModal.tsx`, `frontend/src/pages/AdminAccountsPage.tsx`, `frontend/src/pages/DashboardPage.tsx`, `frontend/src/pages/AccountDetailPage.tsx`, `frontend/src/pages/TransferPage.tsx`
  - Docs: `docs/tasks/TASK-001-current-account.md`, `docs/review/formatting_summary.md`, `docs/requirements/*.md`, `docs/architecture/*.md`

### `TASK-001` Audit Summary by Pillar

| Pillar | Status | Notes |
| :--- | :--- | :--- |
| **1. Secret-Scanner & Credential Hygiene** | **Pass** | Verified zero secret literals, `${SECRET:-literal}` fallbacks, hardcoded test passwords, private keys, or provider tokens across all modified/added files. `backend/tests/test_db_migration.py` now generates ephemeral per-test passwords via `secrets.token_urlsafe(12)` (`B-1` resolved). |
| **2. SQLite Migration Safety (`connection.py` & `schema.sql`)** | **Pass** | `_migrate_accounts_add_current_type` executes `PRAGMA foreign_keys = OFF` outside the transaction, acquires `BEGIN IMMEDIATE`, re-checks `sqlite_master` inside the write lock (`N-5` resolved), creates `accounts_new` matching `schema.sql` 100% across all 10 columns/constraints, copies rows via explicit column list, drops `accounts` and renames `accounts_new` → `accounts` (avoiding child FK rewrite to `accounts_old`), recreates all 3 indexes, checks `PRAGMA foreign_key_check`, rolls back on error, and restores `PRAGMA foreign_keys = ON` in `finally`. |
| **3. API & Frontend Contract Alignment** | **Pass** | `AccountType` (`"checking" \| "savings" \| "current"`) is consistent across `backend/app/schemas/account.py`, `backend/app/schemas/admin.py`, `backend/app/api/v1/admin.py`, `frontend/src/types/api.ts`, `frontend/src/utils/format.ts` (`formatAccountTypeLabel`), `OpenAccountModal.tsx`, `AdminAccountsPage.tsx`, `DashboardPage.tsx`, `AccountDetailPage.tsx`, and `TransferPage.tsx`. No binary `checking`/`savings` UI ternaries remain. |
| **4. Automated Tests & Verification** | **Pass** | Independently executed `cd backend && .venv/bin/pytest -v` → **74 passed, 1 warning in 1.07s** (including idempotent legacy migration, FK-violation rollback + pragma restoration in `test_db_migration.py` resolving `W-6`, and `current`-account lifecycle/transfer/admin tests). Host lacks `frontend/node_modules`; `docs/review/formatting_summary.md` records Docker build (`tsc --noEmit && vite build`) passing cleanly. |

---

## 2. `TASK-001` Findings & Resolutions

### `BLOCKING` Findings
*None.*

#### Resolved Since Previous Review
- **`B-1` (Resolved):** `backend/tests/test_db_migration.py` — `_create_legacy_db(db_path, *, password=...)` now accepts an injected password, and both migration tests generate ephemeral per-test passwords dynamically (`ephemeral_pw = f"Test1-{secrets.token_urlsafe(12)}"`, lines 134 & 240).
- **`W-6` (Resolved):** `backend/tests/test_db_migration.py` — Added `test_init_db_rolls_back_and_restores_foreign_keys_on_fk_violation` (lines 236–307) verifying `PRAGMA foreign_key_check` failure triggers `ROLLBACK`, leaves the pre-migration schema and rows intact without leaving `accounts_new`, clears `in_transaction`, and restores `PRAGMA foreign_keys = ON` in `finally`.
- **`N-5` (Resolved):** `backend/app/db/connection.py` — `_migrate_accounts_add_current_type` (lines 72–82) now re-checks `sqlite_master` (`locked_row`) after acquiring `BEGIN IMMEDIATE;` and rolls back cleanly if another process already completed the migration.

---

## 3. `TASK-001` Detailed Verification Checklist

### 3.1 SQLite Schema & Migration Parity (`backend/app/db/schema.sql` vs `connection.py`)
- **Columns Verified (10/10 exact match):** `id`, `user_id`, `account_number`, `account_type`, `nickname`, `status`, `balance_cents`, `currency`, `created_at`, `updated_at`.
- **Constraints Verified:**
  - `account_type TEXT NOT NULL CHECK (account_type IN ('checking', 'savings', 'current'))`
  - `nickname TEXT NULL CHECK (nickname IS NULL OR (length(trim(nickname)) >= 1 AND length(nickname) <= 64))`
  - `status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'frozen'))`
  - `balance_cents INTEGER NOT NULL DEFAULT 0 CHECK (balance_cents >= 0)`
  - `currency TEXT NOT NULL DEFAULT 'USD' CHECK (currency = 'USD')`
- **Indexes Recreated (3/3 exact match):**
  - `idx_accounts_user_id ON accounts (user_id, created_at DESC)`
  - `idx_accounts_number ON accounts (account_number)` (`UNIQUE`)
  - `idx_accounts_status_type ON accounts (status, account_type)`
- **FK & Transaction Safety:**
  - `PRAGMA foreign_keys = OFF;` runs outside `BEGIN IMMEDIATE;`.
  - Re-checks `sqlite_master` inside `BEGIN IMMEDIATE;` before rebuilding.
  - Uses `CREATE TABLE accounts_new` → `INSERT INTO accounts_new (...) SELECT ... FROM accounts` → `DROP TABLE accounts;` → `ALTER TABLE accounts_new RENAME TO accounts;` (avoids SQLite 3.26+ child FK rewrite to `accounts_old`).
  - Runs `PRAGMA foreign_key_check;` before `COMMIT;`, rolls back on exception, and restores `PRAGMA foreign_keys = ON;` in `finally:`.

### 3.2 API & Frontend Contract Alignment
- `backend/app/schemas/account.py`: `AccountType = Literal["checking", "savings", "current"]` applied to `CreateAccountRequest` and `AccountResponse`.
- `backend/app/schemas/admin.py`: `AdminAccountResponse.account_type: AccountType`.
- `backend/app/api/v1/admin.py`: `list_all_accounts` accepts `account_type: AccountType | None = Query(default=None)`.
- `frontend/src/types/api.ts`: `export type AccountType = "checking" | "savings" | "current";`.
- `frontend/src/utils/format.ts`: `formatAccountTypeLabel` maps `checking` → `"Checking"`, `savings` → `"Savings"`, `current` → `"Current"`.
- `frontend/src/components/OpenAccountModal.tsx`: `<select>` exposes `checking`, `savings`, and `current`.
- `frontend/src/pages/AdminAccountsPage.tsx`: Filter `<select>` exposes `""`, `checking`, `savings`, `current`, and table cells render `formatAccountTypeLabel(acc.account_type)`.
- `frontend/src/pages/DashboardPage.tsx`, `frontend/src/pages/AccountDetailPage.tsx`, `frontend/src/pages/TransferPage.tsx`: All account-type badges, fallback titles, and `<option>` labels use `formatAccountTypeLabel`.

---

## 4. Baseline MVP Findings Carried Forward (from `main`)

Non-blocking baseline items from the initial MVP review remain open on `main` (none were introduced or regressed by `TASK-001`):
- **`W-1`:** `DatabaseManager.write_transaction` (`backend/app/db/connection.py`, lines 148–162) executes `conn.execute("BEGIN IMMEDIATE")` before `try:` (risk of connection leak if `BEGIN IMMEDIATE` raises `OperationalError`).
- **`W-2`:** `frontend/nginx.conf` lacks `server_tokens off;` / defensive security headers, and `frontend/Dockerfile` runs Nginx as `root`.
- **`W-3`:** `backend/app/cli.py` reads `os.getenv(...)` directly without loading `.env` for local CLI invocations.
- **`W-4`:** `backend/app/services/auth_service.py` (`login`, line 110) short-circuits `verify_password` when `user_row is None`.
- **`W-5`:** Edge-case test coverage gaps for `404 ACCOUNT_NOT_FOUND` on deposit/withdraw/transfer, double-logout `401 TOKEN_REVOKED`, and frontend Vitest tests (plus cleaning up pre-existing hardcoded default test passwords in `backend/tests/conftest.py`).
- **`NIT` 1–4:** Duplicate parallel request on invalid/foreign `AccountDetailPage.tsx`, locale-dependent `.split(",")[0]` date display in `DashboardPage.tsx`, `Math.random()` fallback in `generateIdempotencyKey()`, and unreachable defensive fallback branches in `ledger_service.py` / `transfer_service.py`.

---

## 5. Final Verdict

**Verdict: `APPROVED`**

All `TASK-001` findings (`B-1`, `W-6`, `N-5`) have been verified resolved, zero `BLOCKING` issues remain, secret-scanner hygiene passes across all modified/added files, SQLite migration safety and `schema.sql` parity are verified, API/frontend contracts align, and all 74 backend tests pass. `TASK-001` is approved to proceed to QA verification.
