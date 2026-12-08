# Banking Application — QA Verification Report

## 1. Latest Verification Summary — Issue #1 (`feat/ISSUE-1-signup-dob`: Signup Date of Birth)

| Metric | Result |
| :--- | :--- |
| **Branch / Scope** | `feat/ISSUE-1-signup-dob` (Mandatory Signup Date of Birth, UTC 18+ eligibility & range validation, profile/legacy `null` DOB support, strict PII isolation) |
| **Target Environment** | Local live full-stack server: Vite dev server on `http://127.0.0.1:3000` (SPA + `/api` reverse proxy) → FastAPI (`uvicorn`) on `http://127.0.0.1:8000` with SQLite DB `/tmp/banking_qa_issue1.db` and `.env` bootstrap admin configured *(Docker Desktop daemon was not running on the host during this verification run)* |
| **QA Execution Target** | `QA_BASE_URL=http://127.0.0.1:3000` (Black-box HTTP API + SPA routing via `/api` reverse proxy) |
| **Live Black-Box QA Suite (`tests/`)** | **79 passed, 0 failed** in `30.21s` (+20 new E2E tests over 59 MVP baseline) |
| **Backend Unit & Integration Suite (`backend/tests/`)** | **98 passed, 0 failed** in `1.20s` (1 existing Starlette deprecation warning) |
| **Frontend Typecheck & Production Build (`frontend/`)** | **PASS** — `tsc --noEmit && npm run build` (0 errors, 58 modules transformed in `533ms`) |
| **Defects Found During Issue #1 QA** | **0 defects found** (79/79 passed on first live run) |
| **QA Verdict** | **PASS — Approved for Issue #1 (`feat/ISSUE-1-signup-dob`)** |

---

## 2. Execution Commands & Observed Output

1. **Live Black-Box QA Suite (`tests/`):**
   ```bash
   QA_BASE_URL=http://127.0.0.1:3000 backend/.venv/bin/pytest tests -v
   ```
   - Observed result: `collected 79 items` → **`79 passed, 0 failed in 30.21s`**
   - File-by-file breakdown:
     - `tests/test_qa_accounts.py`: `9 passed`
     - `tests/test_qa_admin.py`: `3 passed`
     - `tests/test_qa_auth.py`: `36 passed`
     - `tests/test_qa_deposits_withdrawals.py`: `16 passed`
     - `tests/test_qa_proxy_and_spa.py`: `5 passed`
     - `tests/test_qa_transactions_and_audit.py`: `3 passed`
     - `tests/test_qa_transfers.py`: `7 passed`

2. **Backend Unit & Integration Suite (`backend/tests/`):**
   ```bash
   cd backend && .venv/bin/pytest -v
   ```
   - Observed result: **`98 passed, 0 failed in 1.20s`** (1 existing Starlette deprecation warning)

3. **Frontend TypeScript Typecheck & Production Build (`frontend/`):**
   ```bash
   cd frontend && npx tsc --noEmit && npm run build
   ```
   - Observed result: **`PASS`** (0 TypeScript errors, 58 modules transformed in `533ms`)

---

## 3. Defects Found & Resolution Status

### Issue #1 (`feat/ISSUE-1-signup-dob`)
- **Defects Found:** None (`0` defects). All 79 black-box E2E tests passed on the first run against the live full-stack server.

### Historical MVP Baseline (Resolved Prior to Issue #1)
- **`DEF-001` — `/api/v1/health` Database Field Contract Mismatch (Minor, Resolved):**
  - Found during initial MVP QA (`test_qa_proxy_and_spa.py::test_health_endpoint_via_nginx_proxy`): returned `"database": "ok"` instead of `"database": "connected"` per [02-api-contracts.md](../architecture/02-api-contracts.md). Fixed and verified in MVP baseline (`59/59` QA, `69/69` backend) and remains passing in Issue #1 (`79/79` QA, `98/98` backend).

---

## 4. Story-by-Story Traceability (`US-01.1` – `US-06.4`)

| Story / AC | Requirement Summary | Automated QA Test(s) | Status |
| :--- | :--- | :--- | :--- |
| **Infra / SPA** | SPA HTML shell (`/`, `/login`, `/register`, `/dashboard`) & `/api/v1/health` proxy | `test_qa_proxy_and_spa.py::test_spa_html_routes_served`, `test_health_endpoint_via_nginx_proxy` | **PASS** |
| **US-01.1 AC-1** | Valid registration with DOB (`1995-05-15`), normalized email, customer role, DOB persisted across `/auth/register`, `/auth/login`, `/auth/me`, secrets & raw DOB excluded from audit logs | `test_qa_auth.py::test_us_01_1_ac1_valid_registration_with_dob_persists_and_audits` | **PASS** |
| **US-01.1 AC-2** | Case-insensitive duplicate email rejected (`409 EMAIL_ALREADY_EXISTS`) | `test_qa_auth.py::test_us_01_1_ac2_duplicate_email_case_insensitive_rejected` | **PASS** |
| **US-01.1 AC-3** | Invalid email, blank full name, or weak password rejected (`422 VALIDATION_ERROR`) | `test_qa_auth.py::test_us_01_1_ac3_invalid_email_or_weak_password_rejected` (5 params) | **PASS** |
| **US-01.1 AC-4** | Role escalation (`role: "admin"`) prevented | `test_qa_auth.py::test_us_01_1_ac4_role_escalation_prevented` | **PASS** |
| **US-01.1 AC-5** | Missing, `null`, empty `""`, or whitespace `"   "` `date_of_birth` rejected (`422 VALIDATION_ERROR`, `field: "date_of_birth"`), no user created | `test_qa_auth.py::test_us_01_1_ac5_missing_null_or_blank_dob_rejected` (4 params) | **PASS** |
| **US-01.1 AC-6** | Malformed formats (`05/15/1995`, `1995-5-15`, `not-a-date`, ISO datetime, padded whitespace), non-string types, and impossible calendar dates (`2020-02-30`, `2023-02-29`, `1995-13-01`) rejected (`422`), no user created | `test_qa_auth.py::test_us_01_1_ac6_invalid_format_or_impossible_calendar_date_rejected` (10 params) | **PASS** |
| **US-01.1 AC-7** | Future UTC date (tomorrow UTC, `2099-01-01`) rejected with exact future-date reason (`422`), no user created | `test_qa_auth.py::test_us_01_1_ac7_future_utc_dob_rejected` | **PASS** |
| **US-01.1 AC-8** | Underage (< 18 years old, including turning 18 tomorrow UTC, age 17, and today UTC) rejected with exact age reason (`422`), no user created | `test_qa_auth.py::test_us_01_1_ac8_underage_dob_rejected` | **PASS** |
| **US-01.1 AC-9** | Exact 18th birthday on current UTC date accepted (`201 Created`) and persisted across `/auth/register`, `/auth/login`, `/auth/me` | `test_qa_auth.py::test_us_01_1_ac9_exact_18th_birthday_utc_accepted` | **PASS** |
| **US-01.1 AC-10** | Unrealistically ancient DOB (`1899-12-31`, > 120 years before current UTC date, `1800-01-01`) rejected with exact range reason (`422`), no user created | `test_qa_auth.py::test_us_01_1_ac10_ancient_dob_rejected` | **PASS** |
| **US-01.2** | Customer/admin login, non-enumerating `401` failures, validation, audit logging | `test_qa_auth.py::test_us_01_2_ac1_*` .. `test_us_01_2_ac4_*` | **PASS** |
| **US-01.3 AC-1..4** | `/auth/me` returns customer's own DOB, legacy/seeded admin `date_of_birth: null`, read-only MVP (`PATCH`/`PUT` rejected), unauthenticated & malformed/tampered token `401` without DOB leak | `test_qa_auth.py::test_us_01_3_ac1_to_ac4_auth_me_profile_legacy_null_dob_and_invalid_tokens`, `test_us_01_2_ac2_admin_login_succeeds` | **PASS** |
| **US-01.3 AC-5** | Cross-customer DOB PII isolation across `/auth/me`, JWT claims, `/accounts`, `/transfers`, `/transactions`, `403` denials, `/api/v1/admin/accounts`, and `/api/v1/admin/audit-logs` | `test_qa_auth.py::test_us_01_3_ac5_cross_customer_dob_pii_isolation` | **PASS** |
| **US-01.4** | Logout immediate token revocation & RBAC boundaries | `test_qa_auth.py::test_us_01_4_*` | **PASS** |
| **US-02.1** | Open checking/savings account (`0.00`) | `test_qa_accounts.py::test_us_02_1_*` | **PASS** |
| **US-02.2** | List owned accounts only | `test_qa_accounts.py::test_us_02_2_ac1_ac2_ac3_list_owned_accounts_isolation` | **PASS** |
| **US-02.3** | Single account details & ownership isolation | `test_qa_accounts.py::test_us_02_3_ac1_to_ac4_single_account_details_and_isolation` | **PASS** |
| **US-03.1** | Deposits (2-decimal precision, frozen guard) | `test_qa_deposits_withdrawals.py::test_us_03_1_*` | **PASS** |
| **US-03.2** | Withdrawals & concurrent double-spend guard | `test_qa_deposits_withdrawals.py::test_us_03_2_*` | **PASS** |
| **US-04.1** | Internal transfers & atomicity | `test_qa_transfers.py::test_us_04_1_*` | **PASS** |
| **US-04.2** | Idempotent transfers (replay, `409` conflict, isolation, required key) | `test_qa_transfers.py::test_us_04_2_ac1_to_ac4_idempotency_replay_conflict_isolation_and_missing_key` | **PASS** |
| **US-04.3** | Concurrent transfers & deadlock safety | `test_qa_transfers.py::test_us_04_3_*` | **PASS** |
| **US-05.1** | Paginated transaction history (newest-first & guards) | `test_qa_transactions_and_audit.py::test_us_05_1_ac1_to_ac5_paginated_history_newest_first_and_guards` | **PASS** |
| **US-05.2** | Type & inclusive date-range transaction filtering | `test_qa_transactions_and_audit.py::test_us_05_2_ac1_to_ac4_filter_by_type_and_date_range` | **PASS** |
| **US-05.3 (incl. AC-3)** | Immutable & failure-safe audit logging; secrets & raw DOB PII excluded from all audit entries | `test_qa_transactions_and_audit.py::test_us_05_3_ac1_to_ac4_audit_trail_completeness_security_and_immutability`, `test_qa_auth.py::test_us_01_1_ac1_valid_registration_with_dob_persists_and_audits` | **PASS** |
| **US-06.1** | Admin customer & account overview, filters, RBAC, and owner PII minimization (no `date_of_birth`) | `test_qa_admin.py::test_us_06_1_ac1_to_ac4_admin_accounts_overview_filters_and_rbac`, `test_qa_auth.py::test_us_01_3_ac5_cross_customer_dob_pii_isolation` | **PASS** |
| **US-06.2** | Admin freeze account lifecycle & guards | `test_qa_admin.py::test_us_06_2_and_06_3_freeze_unfreeze_lifecycle_and_guards` | **PASS** |
| **US-06.3** | Admin unfreeze account lifecycle & guards | `test_qa_admin.py::test_us_06_2_and_06_3_freeze_unfreeze_lifecycle_and_guards` | **PASS** |
| **US-06.4** | Admin audit log pagination, filtering & RBAC | `test_qa_admin.py::test_us_06_4_ac1_to_ac4_admin_audit_logs_pagination_filtering_and_rbac` | **PASS** |

---

## 5. Banking Invariants & PII Controls Verified Under Live Load
- **Date of Birth Eligibility & Validation Order:** Verified strict `YYYY-MM-DD` regex & calendar date validation, non-future UTC check preceding minimum-age check, exact 18th UTC birthday boundary acceptance (`201`) vs. turning-18-tomorrow rejection (`422`), and lower-bound enforcement (`>= max(1900-01-01, today_utc - 120y)`).
- **Backward Compatibility & Read-Only Scope:** Verified seeded/legacy accounts without stored DOB authenticate and return `"date_of_birth": null` cleanly on `/auth/login` and `/auth/me`, and verified `PATCH`/`PUT /api/v1/auth/me` are rejected.
- **Strict PII Isolation:** Verified `date_of_birth` is exposed exclusively on self-scoped auth responses (`/auth/register`, `/auth/login`, `/auth/me`) and never leaked in JWT payload claims, `/accounts`, `/transfers`, `/transactions`, `403` responses, `/api/v1/admin/accounts`, or `/api/v1/admin/audit-logs`.
- **No Negative Balances:** Verified against sequential and multi-threaded parallel HTTP withdrawals (`US-03.2 AC-7`) and parallel transfers (`US-04.3 AC-1`).
- **Exact Cent Precision:** Rejected `0`, `0.00`, `-10.00`, `12.345`, `10.999`, `10.500`, `abc`, `True`, `None`; verified exact 2-decimal USD string outputs.
- **Idempotency & Race Safety:** Verified replay (`idempotent_replay: true`) without double debit, `409 IDEMPOTENCY_KEY_CONFLICT` on parameter mismatch, per-user key isolation, and concurrent identical-key race safety (`US-04.3 AC-2`).
- **Deadlock-Free Bidirectional Transfers:** Concurrent `A -> B` and `B -> A` transfers completed cleanly with conservation of total balance (`US-04.3 AC-3`).
- **Security & Immutability:** Verified immediate token revocation on logout, strict cross-customer ownership isolation, admin-only RBAC boundaries, and immutable audit trail recording across successes and rejected attempts.
