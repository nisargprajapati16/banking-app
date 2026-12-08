# ISSUE-3: Add Dark and Light Theme Support

- **Issue:** [#3](https://github.com/nisargprajapati16/banking-app/issues/3)
- **Repository:** `nisargprajapati16/banking-app`
- **Branch:** `feat/ISSUE-3-dark-light-theme`
- **Base Branch:** `main`
- **Status:** `MERGE_READY`

## Request Summary
Add dark and light theme support across public (login/register) and authenticated views, with browser persistence across reloads, system color preference detection (`prefers-color-scheme`), keyboard accessibility, and graceful fallback on invalid or unavailable storage.

## SDLC Gate Checklist
- [x] **BA:** Requirements & Given/When/Then Acceptance Criteria ([`docs/requirements/07-ui-appearance-and-theming.md`](../requirements/07-ui-appearance-and-theming.md), [`docs/requirements/README.md`](../requirements/README.md) — `US-07.1` with `UC-1`–`UC-4`, Positive Scenarios `AC-1`–`AC-8`, Negative Scenarios `AC-9`–`AC-12`, synced to Issue #3)
- [x] **Architect:** Frontend architecture, theme tokens, anti-FOUC pre-paint boot, persistence & contrast rules ([`docs/architecture/README.md`](../architecture/README.md) ADR-008, [`docs/architecture/04-project-structure-and-frontend.md`](../architecture/04-project-structure-and-frontend.md) §3.4; zero backend changes required)
- [x] **Developer:** Frontend implementation (`frontend/tailwind.config.js` `darkMode: 'class'`, anti-FOUC inline script in `frontend/index.html`, `frontend/src/index.css`, `frontend/src/utils/theme.ts`, `frontend/src/context/ThemeContext.tsx`, accessible `frontend/src/components/ThemeToggle.tsx`, and dark styling across all 21 `.tsx` components/pages) + unit assertions
- [x] **Code Formatter & Hygiene:** `git diff --check` PASS (0 whitespace/CRLF issues), TypeScript & Vite production build PASS, backend regression suite PASS
- [x] **Code Reviewer:** Review verdict **`APPROVED`** (0 `BLOCKING`, 1 `WARNING`, 3 `NIT`) — [`docs/review/code_review.md`](../review/code_review.md)
- [x] **QA Agent:** Automated black-box E2E + live Chromium interactive verification verdict **`PASS`** (0 defects found) — [`docs/qa/test_report.md`](../qa/test_report.md)
- [x] **Git & PR Delivery (Mode B):** Task marked `MERGE_READY`, committed on `feat/ISSUE-3-dark-light-theme`, ready for push and PR creation

## Verification & Test Evidence
- **Frontend Typecheck & Production Build (`cd frontend && npx tsc --noEmit && npm run build`):** **PASS** (0 errors, 61 modules transformed in `631ms`)
- **Frontend Theme Unit Assertions (`node --experimental-strip-types` + Node `vm` on `theme.ts` & anti-FOUC script):** **PASS** (0 failures)
- **Backend Regression Suite (`cd backend && .venv/bin/pytest -v`):** **98 passed, 0 failed** in `1.35s`
- **QA Black-Box E2E Suite (`QA_BASE_URL=http://127.0.0.1:3000 backend/.venv/bin/pytest tests -v`):** **115 passed, 0 failed in 35.03s** (+36 new positive & negative `US-07.1` tests in `tests/test_qa_theme.py`)
- **Live Interactive Browser Verification (`http://127.0.0.1:3000` Chromium):** **PASS** (`AC-1`, `AC-2`, `AC-3`, `AC-6`, `AC-7`, `AC-8`, `AC-11`, `AC-12`, 0 console/page errors), **0 defects found**
- **Code & Security Review:** `APPROVED` (0 `BLOCKING`, 1 `WARNING`, 3 `NIT`) in [`docs/review/code_review.md`](../review/code_review.md)

## PR / MR Title & Summary
- **Title:** `feat(#3): add dark and light theme support across frontend`
- **Summary:**
  - Enables class-based Light and Dark theming (`tailwind.config.js` `darkMode: 'class'`, `index.css` `color-scheme` base rules) with a safe pre-paint anti-FOUC boot script in `frontend/index.html`.
  - Adds resilient client-side theme resolution and persistence (`frontend/src/utils/theme.ts`, `frontend/src/context/ThemeContext.tsx`) supporting `prefers-color-scheme`, explicit override persistence (`localStorage` key `banking_theme`), graceful fallback on invalid/blocked storage, and deterministic rapid toggling.
  - Adds an accessible, keyboard-operable `<ThemeToggle />` (`frontend/src/components/ThemeToggle.tsx`) across public (`/login`, `/register`) and authenticated (`Layout.tsx`) views, with full dark-mode styling across all 21 `.tsx` pages and components.
  - Adds 36 black-box E2E theme tests in `tests/test_qa_theme.py` alongside live Chromium verification (`115 passed, 0 failed`), backend regression (`98 passed, 0 failed`), and frontend build checks.
  - Closes #3
