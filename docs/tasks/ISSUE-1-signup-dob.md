# ISSUE-1: Add Date of Birth (DOB) to Sign-Up Page and Store on User Record

- **Issue:** [#1](https://github.com/nisargprajapati16/banking-app/issues/1)
- **Repository:** `nisargprajapati16/banking-app`
- **Branch:** `feat/ISSUE-1-signup-dob`
- **Base Branch:** `main`
- **Status:** `MERGE_READY`

## Request Summary
Update the sign-up page to include a Date of Birth (DOB) input field and persist the user's DOB on the user record in the backend database.

## SDLC Gate Checklist
- [x] **BA:** Requirements & Given/When/Then Acceptance Criteria (`docs/requirements/01-auth-and-users.md`, `docs/requirements/README.md`, `docs/requirements/05-transactions-and-audit.md` — `US-01.1` AC-1..AC-10, `US-01.3` AC-1..AC-5, `US-05.3` AC-3)
- [x] **Architect:** DB schema, API contracts, and security/frontend design (`docs/architecture/README.md` ADR-007, `docs/architecture/01-database-schema.md`, `docs/architecture/02-api-contracts.md`, `docs/architecture/03-security-and-concurrency.md`, `docs/architecture/04-project-structure-and-frontend.md`)
- [x] **Backend Developer:** Nullable `users.date_of_birth` with `CHECK` constraint & idempotent startup migration, strict UTC DOB validation on `POST /api/v1/auth/register`, `date_of_birth` returned on `/auth/register`, `/auth/login`, `/auth/me`, and strict PII exclusion from JWT, audit logs, and admin accounts (`backend/`)
- [x] **Frontend Developer:** Added `date_of_birth` types (`frontend/src/types/api.ts`), UTC validation helper (`frontend/src/utils/dob.ts`), Date of Birth input & inline validation (`frontend/src/pages/RegisterPage.tsx`), and read-only Profile Details display (`frontend/src/pages/DashboardPage.tsx`)
- [x] **Code Formatter & Hygiene:** Verified changed/added files (`py_compile`, AST unused-import check, `git diff --check`), re-ran backend unit tests & frontend build
- [x] **Code Reviewer:** Review verdict **`APPROVED`** (0 `BLOCKING`, 2 `WARNING`, 3 `NIT`) — [`docs/review/code_review.md`](../review/code_review.md)
- [x] **QA Agent:** Automated black-box E2E verification verdict **`PASS`** (0 defects found) — [`docs/qa/test_report.md`](../qa/test_report.md)
- [x] **Git & PR Delivery (Mode B):** Task marked `MERGE_READY`, committed, pushed, and PR opened ready for merge

## Verification & Test Evidence
- **Backend Unit & API Tests (`cd backend && .venv/bin/pytest -v`):** **98 passed, 0 failed** (+29 new tests) in `1.20s`
- **Frontend Typecheck & Production Build (`npx tsc --noEmit && npm run build`):** **PASS** (0 errors, 58 modules transformed in `533ms`)
- **QA Black-Box E2E Suite (`tests/` against `http://127.0.0.1:3000` Vite SPA + `/api` proxy -> `http://127.0.0.1:8000` FastAPI + SQLite):** **79 passed, 0 failed in 30.21s** (+20 new black-box E2E tests; Docker Desktop daemon not running on host)
- **Code & Security Review:** `APPROVED` (0 `BLOCKING`, 2 `WARNING`, 3 `NIT`) in `docs/review/code_review.md`

## PR / MR Title & Summary
- **Title:** `feat(#1): add date of birth to sign-up page and user record`
- **Summary:**
  - Adds required Date of Birth (`date_of_birth`, `YYYY-MM-DD`, UTC 18+ / 120-year bounds) to user registration (`POST /api/v1/auth/register`) and persists it on `users.date_of_birth` with DB `CHECK` constraint and idempotent startup migration.
  - Exposes `date_of_birth` on `/auth/register`, `/auth/login`, and `/auth/me` while strictly excluding DOB PII from JWT claims, audit log payloads, and admin account listings.
  - Updates the React sign-up page (`RegisterPage.tsx`) with a DOB date picker & inline UTC validation, and displays read-only DOB on `DashboardPage.tsx`.
  - Closes #1
