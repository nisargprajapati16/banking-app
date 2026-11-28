# Banking App Multi-Agent Project

This project builds a Banking Application using a specialized **BA → Architect → Developer → QA** multi-agent pipeline.

## Target Tech Stack
- **Backend:** Python, FastAPI, SQLite (SQLAlchemy / standard sqlite3 with atomic transactions)
- **Frontend:** React, TypeScript, Tailwind CSS (default clean design)
- **Runtime / Orchestration:** Docker & Docker Compose (`docker-compose.yml` running `backend` on `:8000` + `frontend` on `:3000` with persisted SQLite volume and `/api/` reverse proxy)

## Domain Scope (Banking MVP)
- Modules: `01-auth-and-users`, `02-accounts`, `03-deposits-and-withdrawals`, `04-transfers`, `05-transactions-and-audit`, `06-admin-controls`
- Currency: Single currency (`USD`), exact 2-decimal / integer-cent precision.

## Agent Pipeline & Handoff Artifacts
1. **BA Agent** → `docs/requirements/` (Epics/modules + detailed User Stories with Given/When/Then Acceptance Criteria)
2. **Architect Agent** → `docs/architecture/` (DB schema, API contracts, folder structure, security rules)
3. **Developer Agent(s)** → `backend/` and `frontend/` (Implementation + unit tests)
4. **Code Formatter & Reviewer Agents** → Formatted/linted code + `docs/review/code_review.md` (`APPROVED` gate before QA)
5. **QA Agent** → `tests/` and `docs/qa/` (Automated verification against BA Acceptance Criteria + test report)

## Rules for All Agents
- Never skip your upstream artifact: Architect reads BA specs, Dev reads Architecture + BA specs, QA verifies against BA Acceptance Criteria.
- Banking invariants are mandatory: no negative balances, atomic transfers, idempotency, strict authorization, and audit logging.
