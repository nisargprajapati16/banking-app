# TASK-001: Add Current Account Type Support

- **Task ID:** `TASK-001`
- **Type:** `feature`
- **Branch:** `feat/TASK-001-current-account`
- **Base Branch:** `main`
- **Repository:** `https://github.com/nisargprajapati16/banking-app.git`
- **Status:** `MERGE_READY`

## Request Summary
Add support for a new **`current`** (`Current`) bank account type alongside `checking` and `savings` across requirements, architecture (including safe SQLite migration for existing databases), FastAPI backend, React + TypeScript + Tailwind frontend, code review, and QA E2E verification.

## SDLC Gate Checklist
- [x] **BA:** Modular requirements & `Given / When / Then` Acceptance Criteria updated (`docs/requirements/README.md`, `02-accounts.md`, `03-deposits-and-withdrawals.md`, `04-transfers.md`, `06-admin-controls.md`)
- [x] **Architect:** SQLite schema + idempotent migration (`01-database-schema.md` Section 4.5), API contracts (`02-api-contracts.md`), and UI label map (`04-project-structure-and-frontend.md`)
- [x] **Backend & Frontend Dev:** Implemented `current` account type, SQLite `accounts_new` migration, `formatAccountTypeLabel` UI mapping, `OpenAccountModal` & `AdminAccountsPage` options, and unit/migration tests
- [x] **Code Formatter:** Ruff (`57 files left unchanged`, `All checks passed!`) + Prettier (`unchanged`) + Docker `tsc --noEmit && vite build` clean
- [x] **Code & Security Reviewer:** `APPROVED` in `docs/review/code_review.md` (`B-1`, `W-6`, `N-5` resolved & verified)
- [x] **QA:** Live Docker Compose verification (`66 passed` in `36.28s` E2E + `74 passed` in `1.15s` backend unit/migration suite) recorded in `docs/qa/test_report.md`
- [x] **PR / MR Delivery:** Committed, pushed, and marked `MERGE_READY`

## PR / MR Title & Summary
**Title:** `feat(TASK-001): add Current account type support`

### Summary
- **BA & Architecture:** Added `current` account type specs (`US-02.1 AC-6`, `US-02.2 AC-4`, `US-02.3 AC-5`, `US-03.1 AC-6`, `US-03.2 AC-8`, `US-04.1 AC-9`, `US-06.1 AC-5`) and Section 4.5 idempotent SQLite table-rebuild migration (`accounts_new` -> copy -> `DROP TABLE accounts` -> `ALTER TABLE accounts_new RENAME TO accounts` + `PRAGMA foreign_key_check`).
- **Backend:** Updated `schema.sql`, `DatabaseManager._migrate_accounts_add_current_type`, `AccountType` schemas, and `/api/v1/admin/accounts` type filter, plus migration + rollback + `current` lifecycle unit tests (`74 passed`).
- **Frontend:** Updated `AccountType`, added `formatAccountTypeLabel` in `src/utils/format.ts`, updated `OpenAccountModal`, `AdminAccountsPage`, `DashboardPage`, `AccountDetailPage`, and `TransferPage` (verified via `tsc --noEmit && vite build`).
- **Verification:** `74 passed` backend pytest (`1.15s`), Code Review `APPROVED`, and `66 passed` live black-box QA E2E (`36.28s`) against migrated Docker Compose stack.
