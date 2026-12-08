# Code & Security Review Report

**Project:** Banking Application MVP (`banking_app_agents`)  
**Reviewer:** Independent Code & Security Reviewer Agent  
**Latest Review Scope:** Issue #3 — Dark and Light Theme Support (`feat/ISSUE-3-dark-light-theme` vs `main`)  
**Review Verdict:** **`APPROVED`** (0 `BLOCKING` findings; 1 `WARNING`, 3 `NIT`s)

---

## Issue #3 Review: Dark and Light Theme Support (`feat/ISSUE-3-dark-light-theme`)

- **Branch / Base:** `feat/ISSUE-3-dark-light-theme` relative to `main`
- **Tracked Task:** `docs/tasks/ISSUE-3-dark-light-theme.md`
- **Upstream Contracts:** `docs/requirements/07-ui-appearance-and-theming.md` (`US-07.1` `AC-1`–`AC-12`), `docs/architecture/README.md` (`ADR-008`), `docs/architecture/04-project-structure-and-frontend.md` (§3.4)
- **Issue #3 Verdict:** **`APPROVED`** (0 `BLOCKING` findings; 1 `WARNING`, 3 `NIT`s)

### 1. Diff Scope Audited

Audited strictly the 23 modified files and 5 newly added files relative to `main` (verified zero changes under `backend/`, `docker-compose.yml`, `frontend/src/api/`, `frontend/src/types/`, `frontend/src/utils/format.ts`, `frontend/src/utils/dob.ts`, or `frontend/src/context/AuthContext.tsx`):
- **Requirements, Architecture & Task Docs:** `docs/requirements/README.md`, `docs/requirements/07-ui-appearance-and-theming.md` *(new)*, `docs/architecture/README.md` (`ADR-008`), `docs/architecture/04-project-structure-and-frontend.md` (§3.4), `docs/tasks/ISSUE-3-dark-light-theme.md` *(new)*
- **Frontend Config & Theme Core:** `frontend/tailwind.config.js`, `frontend/index.html`, `frontend/src/index.css`, `frontend/src/App.tsx`, `frontend/src/utils/theme.ts` *(new)*, `frontend/src/context/ThemeContext.tsx` *(new)*, `frontend/src/components/ThemeToggle.tsx` *(new)*
- **Frontend Shared Components & Pages:** `frontend/src/components/Layout.tsx`, `frontend/src/components/ProtectedRoute.tsx`, `frontend/src/components/ErrorBanner.tsx`, `frontend/src/components/StatusBadge.tsx`, `frontend/src/components/Pagination.tsx`, `frontend/src/components/OpenAccountModal.tsx`, `frontend/src/components/FreezeActionModal.tsx`, `frontend/src/components/DepositWithdrawForm.tsx`, `frontend/src/components/TransactionTable.tsx`, `frontend/src/pages/LoginPage.tsx`, `frontend/src/pages/RegisterPage.tsx`, `frontend/src/pages/DashboardPage.tsx`, `frontend/src/pages/AccountDetailPage.tsx`, `frontend/src/pages/TransferPage.tsx`, `frontend/src/pages/AdminAccountsPage.tsx`, `frontend/src/pages/AdminAuditLogsPage.tsx`

*(Static verification: read-only `frontend/node_modules/.bin/tsc --noEmit` passed with 0 errors; custom secret/sink scan and TSX dark-utility completeness audit passed with 0 hits.)*

### 2. Audit Summary by Checklist Area

| Checklist Area | Status | Verification Notes |
| :--- | :--- | :--- |
| **Secret-Scanner & Credential Hygiene** | **Pass** | Scanned all 28 modified/added files relative to `main`. Zero `eyJ...` JWT literals, zero private keys/provider tokens, zero fallback secrets, and zero hardcoded credentials. No backend, `.env*`, or container manifests were modified. |
| **Inline `<script>` Security (`frontend/index.html`)** | **Pass** | Pre-paint boot script (lines 7–35) has zero `innerHTML`/`outerHTML`/`document.write`/`eval` sinks, isolates `window.localStorage.getItem("banking_theme")` and `window.matchMedia("(prefers-color-scheme: dark)")` in separate `try/catch` blocks (`AC-10`), and enforces a strict `"light" \| "dark"` allowlist (`AC-9`) before writing only `classList.toggle("dark", ...)`, `dataset.theme`, and `style.colorScheme`. Matches `theme.ts` resolution logic verbatim. |
| **Architecture & Requirements Alignment (`US-07.1`, `ADR-008`, §3.4)** | **Pass** | `frontend/tailwind.config.js` enables `darkMode: 'class'`. `frontend/src/index.css` declares `@layer base` `html` / `html.dark` `color-scheme` rules for native date pickers/selects/scrollbars. `ThemeProvider` wraps `AuthProvider` as the outermost provider in `frontend/src/App.tsx`. `ThemeContext.tsx` initializes lazily via `resolveInitialTheme()`, uses `themeRef` for deterministic rapid toggling (`AC-12`), and gates `matchMedia` `"change"` events behind `hasExplicitSelectionRef.current \|\| readStoredTheme() !== null` so explicit user choices are never overridden (`AC-6`, `AC-10`). |
| **Accessibility & Full-App Dark Coverage (`AC-1`, `AC-2`, `AC-7`, `AC-8`)** | **Pass** | `ThemeToggle.tsx` uses a native `<button type="button">` with `data-testid="theme-toggle"`, `aria-pressed={isDark}`, dynamic `aria-label`/`title` (`"Switch to light mode"` / `"Switch to dark mode"`), decorative `<svg aria-hidden="true">`, visible text (`"Light"` / `"Dark"`), and high-contrast `focus-visible` ring in both modes. Mounted on `/login` and `/register` via dedicated top `<header>` flex bar and on all authenticated customer/admin routes via `Layout.tsx`. Automated scan confirmed every light-mode surface, text, border, table, modal, banner, badge, and input across all 21 `.tsx` files has paired `dark:` classes. |
| **Session Isolation & Banking Invariant Safety (`AC-11`)** | **Pass** | `THEME_STORAGE_KEY = "banking_theme"` is isolated from `TOKEN_STORAGE_KEY = "banking_access_token"` in `frontend/src/api/client.ts`; `clearStoredToken()` removes only `banking_access_token` (never `localStorage.clear()`). All component/page diffs are strictly presentational/styling + `<ThemeToggle />` placement (plus `aria-label="Close modal"` on modal close buttons); zero changes to API calls, monetary formatting, `Idempotency-Key` lifecycle, frozen-account guards, DOB validation, PII isolation (`Layout.tsx` still excludes DOB), or RBAC routes. |

### 3. Issue #3 Findings

#### `BLOCKING` Findings
*None.*

#### `WARNING` Findings

##### W-ISSUE3-1: No Automated Frontend Unit Tests for `frontend/src/utils/theme.ts` and `ThemeContext.tsx`
- **Location:** `frontend/src/utils/theme.ts`, `frontend/src/context/ThemeContext.tsx`, `frontend/package.json`
- **Observation:** `theme.ts` implements pure, deterministic theme validation and storage/media-query resilience (`isValidTheme`, `readStoredTheme`, `writeStoredTheme`, `getSystemPreferredTheme`, `resolveInitialTheme`, `applyThemeToDocument` covering `AC-4`, `AC-5`, `AC-6`, `AC-9`, `AC-10`), and `ThemeContext.tsx` implements synchronous ref-backed rapid toggle state (`AC-12`) and OS change-listener gating, but no automated frontend unit test suite currently exercises these modules (`frontend/package.json` has no Vitest/Jest test runner, consistent with `W-ISSUE1-1` and baseline `W-5`).
- **Recommendation:** Add lightweight unit tests for `frontend/src/utils/theme.ts` and `ThemeProvider` (e.g., via Vitest) in a follow-up, and ensure Stage 5 QA Playwright E2E tests exercise `AC-1`–`AC-12` directly in a real browser (including corrupted `localStorage` values, throwing storage mocks, OS `prefers-color-scheme` emulation, keyboard `Enter`/`Space` toggling, rapid odd/even toggles, and Customer ↔ Admin session switches).

#### `NIT` Findings

1. **Per-Render `readStoredTheme()` Evaluation in `useRef` Initializer (`frontend/src/context/ThemeContext.tsx`, line 31):**  
   `const hasExplicitSelectionRef = useRef<boolean>(readStoredTheme() !== null);` invokes `readStoredTheme()` (reading `window.localStorage`) on every render of `ThemeProvider`, even though React discards the initial value after mount. Storing a sentinel `null` ref or initializing inside a one-time initializer avoids redundant `localStorage.getItem` calls on re-renders.
2. **Optional Chaining on `mediaQuery.addEventListener` (`frontend/src/context/ThemeContext.tsx`, lines 44 & 59):**  
   While `window.matchMedia(...)` is guarded by `try/catch`, line 59 accesses `mediaQuery.addEventListener` without checking that `mediaQuery` is truthy. Using `if (mediaQuery && typeof mediaQuery.addEventListener === "function")` adds extra resilience against minimal/mocked environments where `matchMedia` may return `undefined`.
3. **Future Strict-CSP Hash Note for Inline Anti-FOUC Script (`frontend/index.html`, lines 7–35):**  
   The inline pre-paint script is completely XSS-safe and adheres to `ADR-008` / §3.4.3. If a strict `Content-Security-Policy` header without `'unsafe-inline'` is later introduced in `frontend/nginx.conf` (see baseline `W-2`), include the script's SHA-256 digest in `script-src` (or serve it as a tiny synchronous static script) so CSP does not block pre-paint theme initialization.

### 4. Issue #3 Verdict

**Verdict: `APPROVED`**

Zero `BLOCKING` findings were identified for Issue #3 (`feat/ISSUE-3-dark-light-theme`). Secret hygiene, inline pre-paint script safety, `US-07.1` (`AC-1`–`AC-12`) & `ADR-008` compliance, keyboard accessibility, full-app dark mode styling, and strict isolation from authentication tokens and core banking invariants are all verified. The branch is approved to proceed to Stage 5 (QA Agent verification).

---

## Issue #1 Review: Sign-Up Date of Birth (`feat/ISSUE-1-signup-dob`)

- **Branch / Base:** `feat/ISSUE-1-signup-dob` relative to `main`
- **Tracked Task:** `docs/tasks/ISSUE-1-signup-dob.md`
- **Issue #1 Verdict:** **`APPROVED`** (0 `BLOCKING` findings; 2 `WARNING`s, 3 `NIT`s)

### 1. Diff Scope Audited

Audited exclusively the 20 modified files and 2 newly added files relative to `main`:
- **Requirements & Architecture Contracts:** `docs/requirements/01-auth-and-users.md`, `docs/requirements/05-transactions-and-audit.md`, `docs/requirements/README.md`, `docs/architecture/01-database-schema.md`, `docs/architecture/02-api-contracts.md`, `docs/architecture/03-security-and-concurrency.md`, `docs/architecture/04-project-structure-and-frontend.md`, `docs/architecture/README.md`, `docs/tasks/ISSUE-1-signup-dob.md`
- **Backend:** `backend/app/db/schema.sql`, `backend/app/db/connection.py`, `backend/app/repositories/user_repo.py`, `backend/app/repositories/session_repo.py`, `backend/app/schemas/auth.py`, `backend/app/services/auth_service.py`, `backend/app/api/v1/auth.py`, `backend/tests/conftest.py`, `backend/tests/test_auth.py`
- **Frontend:** `frontend/src/types/api.ts`, `frontend/src/utils/dob.ts` *(new)*, `frontend/src/pages/RegisterPage.tsx`, `frontend/src/pages/DashboardPage.tsx`

### 2. Audit Summary by Checklist Area

| Checklist Area | Status | Verification Notes |
| :--- | :--- | :--- |
| **Secret-Scanner & Credential Hygiene** | **Pass** | Scanned all added/modified lines in `git diff main` and untracked files. Zero `eyJ...` JWT literals, zero private keys/provider tokens, zero fallback secrets, and zero hardcoded credentials added. New backend tests in `backend/tests/test_auth.py` dynamically generate ephemeral credentials via `_ephemeral_password()` (`secrets.token_urlsafe(10)`) and `secrets.token_urlsafe(32)`. |
| **Backend Schema & Idempotent Migration** | **Pass** | `users.date_of_birth TEXT NULL` matches `01-database-schema.md` verbatim with the `length(date_of_birth) = 10 AND date_of_birth GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'` `CHECK` constraint and no PII index. `DatabaseManager._run_migrations()` executes inside `BEGIN IMMEDIATE ... COMMIT` (with `ROLLBACK` on error and connection closure in `init_db()`'s `finally:`), checks `PRAGMA table_info(users)`, and applies `ALTER TABLE users ADD COLUMN date_of_birth ...` idempotently. |
| **Backend & Frontend Contract Alignment** | **Pass** | `validate_date_of_birth` in `backend/app/schemas/auth.py` and `frontend/src/utils/dob.ts` follow the exact 5-step UTC check order (presence/type -> strict `YYYY-MM-DD` & Gregorian calendar validity -> non-future UTC -> 18+ age with Feb 29 -> Mar 1 leap-year rule -> `max(1900-01-01, today_utc - 120y)` lower bound) with identical error strings. Backend uses `\Z` and ASCII `[0-9]` to reject trailing newlines and Unicode digits; frontend uses `setUTCFullYear` to avoid JS `0000–0099` year coercion. `422 VALIDATION_ERROR` envelope and `date_of_birth: str | None` on `POST /auth/register`, `POST /auth/login`, and `GET /auth/me` match `02-api-contracts.md`. |
| **PII Isolation & Security** | **Pass** | `date_of_birth` is excluded from JWT claims (`backend/app/core/security.py`), `audit_logs.metadata_json` (`user_registered`, `login_*`, `logout`, `seed_admin`), customer account/transaction/transfer responses, admin bulk account listings, and `Layout.tsx` navbar. All modified SQL queries use `?` parameterization. `ConfigDict(extra="forbid")` remains enforced on `RegisterRequest`, and no self-service DOB mutation endpoint exists. |
| **Edge Cases, Legacy Compatibility & UX** | **Pass (with Warnings/Nits)** | Legacy/seeded `NULL` DOB records authenticate and return `"date_of_birth": null` cleanly, rendered as `"Not provided"` in `DashboardPage.tsx`. `RegisterPage.tsx` exposes accessible `<input type="date">` controls (`htmlFor`, `autoComplete="bday"`, `min`/`max`, `aria-invalid`, `aria-describedby`), handles backend `422` `details` for `date_of_birth`, and has thorough backend unit/integration coverage in `backend/tests/test_auth.py`. |

### 3. Issue #1 Findings

#### `BLOCKING` Findings
*None.*

#### `WARNING` Findings

##### W-ISSUE1-1: No Automated Unit Tests for `frontend/src/utils/dob.ts`
- **Location:** `frontend/src/utils/dob.ts` (`getDobBounds`, `validateDateOfBirth`)
- **Observation:** `dob.ts` implements pure, deterministic UTC calendar boundary logic (exact 18th birthday, Feb 29 -> Mar 1 leap-year transition, `1900-01-01` floor, rolling 120-year leap-day boundary, and `setUTCFullYear` round-trip validation) with an injectable `now: Date` parameter, but no automated frontend unit test file exercises these branches yet (`frontend/package.json` currently has no Vitest/Jest test runner, consistent with baseline `W-5`).
- **Recommendation:** Add lightweight automated unit tests for `frontend/src/utils/dob.ts` (e.g., via Vitest or Node's built-in test runner) verifying parity with `backend/tests/test_auth.py`, and ensure downstream QA Playwright E2E tests exercise client-side and server-side DOB validation paths.

##### W-ISSUE1-2: Stale Top-Level `ErrorBanner` & Duplicate `role="alert"` Announcement on Client-Side DOB Error
- **Location:** `frontend/src/pages/RegisterPage.tsx` (`handleSubmit` lines 45–50; DOB `onChange` lines 169–174; `<p id="reg-dob-error" role="alert">` line 188) and `frontend/src/components/ErrorBanner.tsx` (line 20)
- **Observation:**
  1. When client-side DOB validation fails, `handleSubmit` assigns the exact same error string to both `dobError` (inline under the DOB field) and `error` (`<ErrorBanner>`). When the user edits the DOB field, `onChange` clears `dobError` (`setDobError(null)`) but leaves the stale DOB message visible in `<ErrorBanner>` until dismissed or resubmitted.
  2. Rendering both `<ErrorBanner role="alert">` and `<p id="reg-dob-error" role="alert">` simultaneously with identical text causes screen readers to announce the same error message twice.
- **Recommendation:** Clear `error` in the DOB `onChange` handler when `error === dobError`, and consider keeping `role="alert"` on only one region (or using a concise summary in `<ErrorBanner>` while keeping the field-specific message in `reg-dob-error`).

#### `NIT` Findings

1. **Broad `sqlite3.IntegrityError` Mapping in `register_customer` (`backend/app/services/auth_service.py`, lines 99–100):**  
   `except sqlite3.IntegrityError as exc: raise EmailAlreadyExistsError() from exc` maps any integrity error on `users` insertion to `409 EMAIL_ALREADY_EXISTS`. Because `RegisterRequest` validates `date_of_birth` beforehand, a `CHECK` constraint violation is unreachable through the API, but checking `"UNIQUE constraint failed: users.email"` in `str(exc)` makes the handler more resilient to future table constraints.
2. **Redundant `PRAGMA foreign_keys = ON;` in `_run_migrations` (`backend/app/db/connection.py`, lines 41 & 76):**  
   `init_db()` enables `PRAGMA foreign_keys = ON;` right before invoking `_run_migrations(conn)`, which executes the same pragma again (properly before `BEGIN IMMEDIATE`). Harmless and defensively safe if `_run_migrations` is invoked standalone.
3. **Sequential Client-Side Validation Short-Circuit (`frontend/src/pages/RegisterPage.tsx`, lines 36–50):**  
   Submitting a completely empty sign-up form stops at the Full Name check before evaluating DOB, so the DOB inline error only appears after Full Name and Email are filled. Matches existing form behavior; collecting all field validation errors in one pass would further improve usability.

### 4. Issue #1 Verdict

**Verdict: `APPROVED`**

Zero `BLOCKING` findings were identified for Issue #1 (`feat/ISSUE-1-signup-dob`). Secret hygiene, UTC validation parity, idempotent SQLite migration, legacy `NULL` DOB backward compatibility, and PII isolation all satisfy the requirement and architecture contracts. The branch is approved to proceed to Stage 5 (QA Agent verification).

---

## Baseline Review History: Initial Banking Application MVP

**Baseline Verdict:** **`APPROVED`** (0 `BLOCKING` findings; 5 `WARNING`s, 4 `NIT`s)

### 1. Executive Summary & Scope Audited

An independent static code and security audit was performed against:
- Product Requirements: `docs/requirements/*.md` (`US-01.1` through `US-06.4`)
- Architecture & API Contracts: `docs/architecture/*.md` (`01-database-schema.md`, `02-api-contracts.md`, `03-security-and-concurrency.md`, `04-project-structure-and-frontend.md`)
- Implementation & Infrastructure:
  - `backend/app/` (`main.py`, `cli.py`, `core/*`, `db/*`, `repositories/*`, `schemas/*`, `services/*`, `api/*`)
  - `backend/tests/` (`conftest.py`, `test_money.py`, `test_auth.py`, `test_accounts_and_ledger.py`, `test_transfers_and_concurrency.py`, `test_admin_and_audit.py`)
  - `frontend/src/` (`App.tsx`, `main.tsx`, `types/api.ts`, `utils/format.ts`, `api/*`, `context/AuthContext.tsx`, `components/*`, `pages/*`)
  - Container & Proxy Configuration (`backend/Dockerfile`, `backend/entrypoint.sh`, `backend/.env.example`, `frontend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yml`)

### Audit Summary by Pillar

| Pillar | Status | Notes |
| :--- | :--- | :--- |
| **API Contract Alignment (`02-api-contracts.md`)** | **Pass** | All 15 `/api/v1` endpoints, request/response schemas, `ConfigDict(extra="forbid")`, `Idempotency-Key` header rules, pagination metadata, and canonical error envelope (`error.code`, `error.message`, `error.details`) align with specification. |
| **Monetary Precision & Invariants** | **Pass** | `parse_usd_to_cents` (`Decimal` -> `int` cents, `> 0.00`, `<= 2` decimals, max `$1,000,000,000.00`) and `format_cents_to_usd` enforce exact cent arithmetic. SQLite enforces `CHECK (balance_cents >= 0)` and `CHECK (amount_cents > 0)`. Frontend `formatUsd` displays backend strings directly with zero `Number`/`parseFloat` arithmetic. |
| **Concurrency, Atomicity & Audit Trail** | **Pass** | `DatabaseManager` uses `WAL`, `busy_timeout = 5000`, `foreign_keys = ON`, `isolation_level = None`, and `BEGIN IMMEDIATE` across all writes. Transfers load accounts in ascending ID order, guard `status = 'active' AND balance_cents >= ?`, enforce `(user_id, idempotency_key)` + SHA-256 `request_hash` atomically, and record failure audits via `audit_service.record_standalone` after rollback. `ledger_transactions` and `audit_logs` have `BEFORE UPDATE`/`BEFORE DELETE` immutability triggers. |
| **Security, Auth & RBAC** | **Pass (with Warnings)** | `JWT_SECRET_KEY` is required from environment in `Settings` (no hardcoded secret in Python). All SQL queries are parameterized `?` statements (including escaped `LIKE` search). `bcrypt` runs outside SQLite write locks. `sessions` table enforces immediate logout revocation. Strict `require_customer` / `require_admin` RBAC and resource ownership checks are in place. Container/Nginx hardening items are noted as `WARNING`s below. |
| **Code Quality & Frontend UX** | **Pass (with Warnings/Nits)** | Clean layered architecture, explicit error banners, disabled frozen-account controls, and proper `Idempotency-Key` reuse/invalidation lifecycle in `TransferPage.tsx`. |

*(Note: Local `pytest` and `tsc` binaries were not installed in the host shell during this static review; test execution results of `69 passed` and healthy Docker Compose build were recorded in `docs/review/formatting_summary.md`.)*

---

## 2. Findings

### `BLOCKING` Findings
*None.*

---

### `WARNING` Findings

#### W-1: `BEGIN IMMEDIATE` Executed Outside `try ... finally` Connection Cleanup
- **Location:** `backend/app/db/connection.py` — `DatabaseManager.write_transaction` (lines 60–75)
- **Observation:**
  ```python
  conn = self.connect(enable_wal=False)
  conn.execute("BEGIN IMMEDIATE")
  try:
      yield conn
      conn.execute("COMMIT")
  ...
  finally:
      conn.close()
  ```
  `conn.execute("BEGIN IMMEDIATE")` at line 64 runs before entering the `try:` block at line 65. If `BEGIN IMMEDIATE` raises `sqlite3.OperationalError` (for example, if `busy_timeout` is exhausted under extreme write contention), `conn.close()` in `finally:` will not execute, leaking an open connection.
- **Recommendation:** Move `conn.execute("BEGIN IMMEDIATE")` inside the `try:` block (handling rollback only if a transaction was started, or closing `conn` in an outer `try ... finally`).

#### W-2: Missing HTTP Security Headers & Root Container User in Frontend Nginx Setup
- **Location:** `frontend/nginx.conf` (lines 1–23) and `frontend/Dockerfile` (lines 11–18)
- **Observation:**
  1. `frontend/nginx.conf` does not disable `server_tokens off;` or set defensive HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Content-Security-Policy`).
  2. Unlike `backend/Dockerfile` (which creates and switches to `USER appuser`), `frontend/Dockerfile` uses `nginx:alpine` listening on port `80` with the master process running as `root`.
- **Recommendation:** Add standard security response headers and `server_tokens off;` to `frontend/nginx.conf`, and consider running an unprivileged Nginx image/user (e.g., `nginxinc/nginx-unprivileged:alpine` on port `8080` with `3000:8080` in `docker-compose.yml`).

#### W-3: CLI Commands Ignore `.env` File When Run Locally Outside Docker
- **Location:** `backend/app/cli.py` — `cmd_init_db` (lines 11–16) and `cmd_seed_admin` (lines 19–52)
- **Observation:** `cli.py` reads `DATABASE_PATH`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD`, `BOOTSTRAP_ADMIN_NAME`, and `BCRYPT_ROUNDS` via `os.getenv(...)` instead of `pydantic-settings` (`Settings`). When following the local dev instructions in `docs/architecture/04-project-structure-and-frontend.md` (`cp .env.example .env && python -m app.cli seed-admin`), `.env` variables are not loaded into `os.environ` by the CLI (though `uvicorn` startup `lifespan` does load `.env` via `get_settings()`).
- **Recommendation:** Load `.env` (or use `Settings` / `python-dotenv` fallback in `cli.py` without requiring `JWT_SECRET_KEY` for `init-db`/`seed-admin`) so local CLI execution behaves identically to Docker Compose.

#### W-4: Login Timing Side-Channel on Unknown Email
- **Location:** `backend/app/services/auth_service.py` — `login` (line 110)
- **Observation:**
  ```python
  if user_row is None or not verify_password(req.password, user_row["password_hash"]):
  ```
  When `user_row is None`, short-circuit evaluation skips `bcrypt.checkpw`, returning `401 INVALID_CREDENTIALS` almost instantaneously compared to ~250ms (`BCRYPT_ROUNDS=12`) when an email exists. While the HTTP status and JSON body are identical, response timing differs.
- **Recommendation:** Perform a dummy `verify_password` check against a precomputed dummy bcrypt hash when `user_row is None` to equalize response latency.

#### W-5: Edge-Case Automated Test Coverage Gaps
- **Location:** `backend/tests/` and `frontend/`
- **Observation:**
  - `backend/tests/` thoroughly covers monetary parsing, auth, concurrency double-spend, idempotency races, bidirectional deadlock safety, and immutability triggers, but lacks explicit assertions for:
    - `404 ACCOUNT_NOT_FOUND` on `POST /accounts/{id}/deposit`, `POST /accounts/{id}/withdraw`, and `POST /transfers` (source and destination not found), plus verifying their `*_failed` audit entries.
    - Explicit verification of `access_denied`, `login_succeeded`, and `logout` rows in `audit_logs`, and `401 TOKEN_REVOKED` when calling `POST /auth/logout` twice with the same token.
  - `frontend/` has no automated unit/component test suite (relies on `tsc --noEmit`, `vite build`, and downstream QA E2E testing).
- **Recommendation:** Add the missing backend edge-case assertions in `backend/tests/` and consider lightweight Vitest tests for `utils/format.ts` and `TransferPage` idempotency state transitions.

---

### `NIT` Findings

1. **Duplicate Unauthorized Request on Invalid/Foreign Account Page (`frontend/src/pages/AccountDetailPage.tsx`, lines 98–104):**  
   `fetchAccount` and `fetchTransactions` execute in parallel on mount. Navigating to a non-existent or another customer's `/accounts/:accountId` triggers both `GET /api/v1/accounts/{id}` and `GET /api/v1/accounts/{id}/transactions`, emitting two `403`/`404` responses (and two `access_denied` audit log entries). Gating `fetchTransactions` on `account !== null` avoids the redundant call.
2. **Locale-Dependent Date Truncation (`frontend/src/pages/DashboardPage.tsx`, line 138):**  
   `Opened {formatDateTime(acc.created_at).split(",")[0]}` truncates `"Nov 28, 2026, ..."` to `"Nov 28"` (dropping the year) and assumes a comma separator. A dedicated `formatDate()` helper in `frontend/src/utils/format.ts` would be cleaner.
3. **Non-Crypto Fallback in Idempotency Key Helper (`frontend/src/utils/format.ts`, lines 59–63):**  
   If `crypto.randomUUID` is unavailable (e.g., older non-HTTPS browsers), `generateIdempotencyKey()` falls back to `Math.random()`. Using `crypto.getRandomValues` when available is preferable even for non-secret deduplication tokens.
4. **Defensive Unreachable Fallback Branches Without `pending_audit` (`backend/app/services/ledger_service.py` lines 96–99, 256–257; `backend/app/services/transfer_service.py` lines 244–256):**  
   The defense-in-depth checks after `credit_active_account` / `debit_active_account` return `False` raise `AccountFrozenError` / `InsufficientFundsError` without populating `pending_audit`. While unreachable inside `BEGIN IMMEDIATE` after the preceding status/balance checks, keeping audit behavior uniform or adding a brief comment clarifies the invariant.

---

## 3. Contract & Invariant Verification Checklist

- **Endpoints Verified (`backend/app/api/v1/`):**
  - `GET /api/v1/health` (`health.py`)
  - `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `POST /api/v1/auth/logout` (`auth.py`)
  - `POST /api/v1/accounts`, `GET /api/v1/accounts`, `GET /api/v1/accounts/{account_id}`, `POST /api/v1/accounts/{account_id}/deposit`, `POST /api/v1/accounts/{account_id}/withdraw`, `GET /api/v1/accounts/{account_id}/transactions` (`accounts.py`)
  - `POST /api/v1/transfers` (`transfers.py`)
  - `GET /api/v1/admin/accounts`, `POST /api/v1/admin/accounts/{account_id}/freeze`, `POST /api/v1/admin/accounts/{account_id}/unfreeze`, `GET /api/v1/admin/audit-logs` (`admin.py`)
- **Frontend Alignment (`frontend/src/`):**
  - `api/client.ts` injects `Authorization: Bearer <token>`, handles `401` session clearing/redirect, and parses `{ error: { code, message, details } }`.
  - `pages/TransferPage.tsx` sends `Idempotency-Key`, reuses the key on retry, and clears it on input change or `201` success.
  - `components/DepositWithdrawForm.tsx` disables inputs and displays clear messaging when `account.status === "frozen"`.
  - `components/ProtectedRoute.tsx` and `components/Layout.tsx` isolate `customer` and `admin` navigation and routes.

---

## 4. Final Verdict

**Verdict: `APPROVED`**

No `BLOCKING` security vulnerabilities, monetary precision bugs, concurrency flaws, or API contract mismatches were found. The codebase is ready to proceed to QA verification. Addressing the `WARNING` items (particularly `W-1` connection cleanup in `write_transaction` and `W-2` Nginx security headers) is recommended as follow-up hardening.
