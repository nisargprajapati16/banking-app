# Banking App — Multi-Agent SDLC Project

A full-stack **Banking Application MVP** built and verified using a structured **BA → Architect → Developer → Formatter → Code Review → QA** multi-agent workflow.

---

## Tech Stack

- **Backend:** Python 3.12, FastAPI, SQLite (`WAL` mode, `BEGIN IMMEDIATE`, integer-cent precision)
- **Frontend:** React, TypeScript, Tailwind CSS, Vite
- **Runtime:** Docker & Docker Compose (`banking-frontend` Nginx on `:3000` with `/api/` reverse proxy → `banking-backend` on `:8000` + persisted SQLite volume `banking_data`)

---

## Prerequisites

- **Required:** [Docker & Docker Compose](https://docs.docker.com/get-docker/), [Git](https://git-scm.com/)
- **Optional (for automatic GitHub PR creation in `sdlc-change-task`):** [GitHub CLI (`gh`)](https://cli.github.com/)
  ```bash
  brew install gh
  gh auth login
  ```
  > If `gh` is not installed or not signed in, the SDLC workflow still works normally — it creates the task record and branch, runs all SDLC gates, pushes the branch, marks the task `MERGE_READY`, and provides a 1-click GitHub PR link.

---

## Quick Start (Docker Compose)

1. Create your local `.env` file and set `JWT_SECRET_KEY` (plus optional `BOOTSTRAP_ADMIN_EMAIL` and `BOOTSTRAP_ADMIN_PASSWORD`):
   ```bash
   cp .env.example .env
   ```
2. Build and start the stack:
   ```bash
   docker compose up -d --build
   ```
3. Open the app:
   - **Web UI:** http://localhost:3000
   - **API Docs (Swagger):** http://localhost:8000/docs
   - **Health Check:** http://localhost:3000/api/v1/health
4. **Sign in or Register:**
   - Register a new customer on `/register`, **or**
   - Sign in with the bootstrap admin credentials you configured in `.env`.
5. Stop the stack when done (`-v` also resets the SQLite volume):
   ```bash
   docker compose down
   ```

---

## Core Features & Banking Invariants

- **Auth & RBAC:** Customer registration, login, `GET /api/v1/auth/me`, server-side session revocation on logout, and strict `customer` vs `admin` boundaries.
- **Accounts & Ledger:** Checking & savings accounts, deposits, withdrawals, and paginated/filterable transaction history (`deposit`, `withdrawal`, `transfer_out`, `transfer_in`).
- **Atomic & Idempotent Transfers:** All-or-nothing internal transfers (`Idempotency-Key` replay & `409` conflict checks), deadlock-free ordering, and serialized `BEGIN IMMEDIATE` concurrency guards (zero double-spend / negative balances).
- **Exact Money Precision:** Validated via `Decimal` (`<= 2` decimal places), stored as integer cents (`*_cents`), and returned as exact 2-decimal USD strings.
- **Admin & Immutable Audit Trail:** Admin account overview, freeze/unfreeze with mandatory reason, and append-only `audit_logs` capturing both successes and rejected attempts.

---

## Multi-Agent Pipeline & Project Layout

| Stage | Agent Skill | Output / Artifact |
| :--- | :--- | :--- |
| **Rules** | — | [`AGENTS.md`](./AGENTS.md) (project stack, invariants, pipeline rules) |
| **1. BA** | [`.agents/skills/ba-agent/SKILL.md`](./.agents/skills/ba-agent/SKILL.md) | [`docs/requirements/`](./docs/requirements/README.md) (6 modules, 19 stories `US-01.1` – `US-06.4`) |
| **2. Architect** | [`.agents/skills/architect-agent/SKILL.md`](./.agents/skills/architect-agent/SKILL.md) | [`docs/architecture/`](./docs/architecture/README.md) (SQLite DDL, `/api/v1` contracts, security/concurrency, UI plan) |
| **3. Backend Dev** | [`.agents/skills/backend-dev-agent/SKILL.md`](./.agents/skills/backend-dev-agent/SKILL.md) | [`backend/`](./backend/) (FastAPI app, CLI `init-db`/`seed-admin`, `Dockerfile`, 69 unit/concurrency tests) |
| **3. Frontend Dev** | [`.agents/skills/frontend-dev-agent/SKILL.md`](./.agents/skills/frontend-dev-agent/SKILL.md) | [`frontend/`](./frontend/) (React + TS + Tailwind SPA, `Dockerfile`, `nginx.conf`) |
| **4. Code Formatter** | [`.agents/skills/code-formatter-agent/SKILL.md`](./.agents/skills/code-formatter-agent/SKILL.md) | Normalized formatting/linting + post-format test/build check |
| **4. Code Reviewer** | [`.agents/skills/code-reviewer-agent/SKILL.md`](./.agents/skills/code-reviewer-agent/SKILL.md) | `docs/review/code_review.md` (security, secret-scan, contract audit gate) |
| **5. QA** | [`.agents/skills/qa-agent/SKILL.md`](./.agents/skills/qa-agent/SKILL.md) | [`tests/`](./tests/) (59 live E2E tests) & [`docs/qa/test_report.md`](./docs/qa/test_report.md) |
| **Change Delivery** | [`.agents/skills/sdlc-change-task/SKILL.md`](./.agents/skills/sdlc-change-task/SKILL.md) | `docs/tasks/TASK-XXX-*.md`, feature branch, & Merge-Ready PR/MR checklist |

*(The agent skills under `.agents/skills/` — including [`sdlc-pipeline`](./.agents/skills/sdlc-pipeline/SKILL.md) — are stack-agnostic and can be reused in any new project simply by providing new instructions or an `AGENTS.md`.)*

---

## Running Automated Tests

- **Backend unit & concurrency tests (`backend/tests/` — 69 tests):**
  ```bash
  docker run --rm -v "$(pwd)/backend:/work" -w /work python:3.12-slim \
    sh -c "pip install -q -e '.[dev]' && pytest -v"
  ```
- **Live black-box QA E2E suite (`tests/` — 59 tests against running Docker Compose):**
  ```bash
  docker run --rm -v "$(pwd)/tests:/qa" -w /qa \
    -e QA_BASE_URL=http://host.docker.internal:3000 python:3.12-slim \
    sh -c "pip install -q -r requirements.txt && pytest -v"
  ```
