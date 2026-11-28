# Banking Application MVP — QA Verification Report

## 1. Test Summary

| Metric | Result |
| :--- | :--- |
| **Target Environment** | Live Docker Compose Stack (`banking-frontend` Nginx on `:3000` → `banking-backend` FastAPI + SQLite on `:8000`) |
| **QA Execution Target** | `QA_BASE_URL=http://host.docker.internal:3000` (Black-box HTTP + SPA routing via Nginx reverse proxy) |
| **Live Black-Box QA Suite (`tests/`)** | **59 passed, 0 failed** in `50.11s` |
| **Backend Unit & Concurrency Suite (`backend/tests/`)** | **69 passed, 0 failed** in `1.89s` |
| **Defects Found & Resolved During QA** | 1 contract defect (`DEF-001`, fixed & re-verified) |
| **QA Verdict** | **PASS — Approved for MVP Release** |

---

## 2. Execution Commands & Observed Output

1. **Live Black-Box QA Suite:**
   ```bash
   docker run --rm -v /Users/montu/Downloads/banking_app_agents/tests:/qa -w /qa \
     -e QA_BASE_URL=http://host.docker.internal:3000 python:3.12-slim \
     sh -c "pip install -q -r requirements.txt && pytest -v"
   ```
   - Observed result: `59 passed in 50.11s`

2. **Backend Developer Unit & Concurrency Suite (Post-Fix Verification):**
   ```bash
   docker run --rm -v /Users/montu/Downloads/banking_app_agents/backend:/work -w /work \
     python:3.12-slim sh -c "pip install -q -e '.[dev]' && pytest -v"
   ```
   - Observed result: `69 passed, 1 warning in 1.89s`

---

## 3. Defects Found & Resolved

### `DEF-001` — `/api/v1/health` Database Field Contract Mismatch
- **Severity:** Minor (API Contract Compliance)
- **Found By:** `tests/test_qa_proxy_and_spa.py::test_health_endpoint_via_nginx_proxy`
- **Observed Before Fix:** `GET /api/v1/health` returned `{"status": "ok", "database": "ok"}`, whereas [02-api-contracts.md](../architecture/02-api-contracts.md) specifies `{"status": "ok", "database": "connected"}`.
- **Resolution:** Updated `backend/app/api/v1/health.py` and `backend/tests/test_auth.py` to return/assert `"database": "connected"`, rebuilt `banking-backend` (`docker compose up -d --build --wait backend`), and verified both suites passed (`59/59` QA, `69/69` backend).

*(Note: During initial QA execution, `test_qa_transfers.py` also attempted to transmit raw whitespace `"   "` in the `Idempotency-Key` header, which `httpx`/`h11` blocked client-side per RFC 9110; updated the test case to send an empty header `""` alongside an omitted header to exercise the backend's `422 IDEMPOTENCY_KEY_REQUIRED` guard over valid HTTP wire syntax.)*

---

## 4. Story-by-Story Traceability (`US-01.1` – `US-06.4`)

| Story ID | Requirement Summary | Automated QA Test(s) | Status |
| :--- | :--- | :--- | :--- |
| **Infra / SPA** | Nginx SPA fallback & `/api/v1/health` proxy | `test_qa_proxy_and_spa.py::test_spa_html_routes_served`, `test_health_endpoint_via_nginx_proxy` | **PASS** |
| **US-01.1** | Customer Registration & role lock | `test_qa_auth.py::test_us_01_1_*` | **PASS** |
| **US-01.2** | Login & non-enumerating failures | `test_qa_auth.py::test_us_01_2_*` | **PASS** |
| **US-01.3** | Authenticated user profile (`/auth/me`) | `test_qa_auth.py::test_us_01_3_ac1_ac2_ac3_auth_me_profile_and_invalid_tokens` | **PASS** |
| **US-01.4** | Logout token revocation & RBAC | `test_qa_auth.py::test_us_01_4_*` | **PASS** |
| **US-02.1** | Open checking/savings account (`0.00`) | `test_qa_accounts.py::test_us_02_1_*` | **PASS** |
| **US-02.2** | List owned accounts only | `test_qa_accounts.py::test_us_02_2_ac1_ac2_ac3_list_owned_accounts_isolation` | **PASS** |
| **US-02.3** | Single account details & isolation | `test_qa_accounts.py::test_us_02_3_ac1_to_ac4_single_account_details_and_isolation` | **PASS** |
| **US-03.1** | Deposits (2-decimal precision, frozen guard) | `test_qa_deposits_withdrawals.py::test_us_03_1_*` | **PASS** |
| **US-03.2** | Withdrawals & concurrent double-spend guard | `test_qa_deposits_withdrawals.py::test_us_03_2_*` | **PASS** |
| **US-04.1** | Internal transfers & atomicity | `test_qa_transfers.py::test_us_04_1_*` | **PASS** |
| **US-04.2** | Idempotent transfers (replay, 409 conflict, isolation) | `test_qa_transfers.py::test_us_04_2_ac1_to_ac4_idempotency_replay_conflict_isolation_and_missing_key` | **PASS** |
| **US-04.3** | Concurrent transfers & deadlock safety | `test_qa_transfers.py::test_us_04_3_*` | **PASS** |
| **US-05.1** | Paginated transaction history | `test_qa_transactions_and_audit.py::test_us_05_1_ac1_to_ac5_paginated_history_newest_first_and_guards` | **PASS** |
| **US-05.2** | Type & date-range transaction filtering | `test_qa_transactions_and_audit.py::test_us_05_2_ac1_to_ac4_filter_by_type_and_date_range` | **PASS** |
| **US-05.3** | Immutable & failure-safe audit logging | `test_qa_transactions_and_audit.py::test_us_05_3_ac1_to_ac4_audit_trail_completeness_security_and_immutability` | **PASS** |
| **US-06.1** | Admin customer & account overview | `test_qa_admin.py::test_us_06_1_ac1_to_ac4_admin_accounts_overview_filters_and_rbac` | **PASS** |
| **US-06.2** | Admin freeze account | `test_qa_admin.py::test_us_06_2_and_06_3_freeze_unfreeze_lifecycle_and_guards` | **PASS** |
| **US-06.3** | Admin unfreeze account | `test_qa_admin.py::test_us_06_2_and_06_3_freeze_unfreeze_lifecycle_and_guards` | **PASS** |
| **US-06.4** | Admin audit log inspection | `test_qa_admin.py::test_us_06_4_ac1_to_ac4_admin_audit_logs_pagination_filtering_and_rbac` | **PASS** |

---

## 5. Banking Invariants Verified Under Live Load
- **No Negative Balances:** Verified against sequential and multi-threaded parallel HTTP withdrawals (`US-03.2 AC-7`) and parallel transfers (`US-04.3 AC-1`).
- **Exact Cent Precision:** Rejected `0`, `0.00`, `-10.00`, `12.345`, `10.999`, `10.500`, `abc`, `True`, `None`; verified exact 2-decimal USD string outputs.
- **Idempotency & Race Safety:** Verified replay (`idempotent_replay: true`) without double debit, `409 IDEMPOTENCY_KEY_CONFLICT` on parameter mismatch, per-user key isolation, and concurrent identical-key race safety (`US-04.3 AC-2`).
- **Deadlock-Free Bidirectional Transfers:** Concurrent `A -> B` and `B -> A` transfers completed cleanly with conservation of total balance (`US-04.3 AC-3`).
- **Security & Immutability:** Verified immediate token revocation on logout, strict cross-customer ownership isolation, admin-only RBAC boundaries, and audit trail recording across successes and rejected attempts.
