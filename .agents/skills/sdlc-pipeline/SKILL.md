---
name: sdlc-pipeline
description: >-
  Multi-agent SDLC orchestrator skill (BA -> Architect -> Backend & Frontend
  Developers -> Code Formatter -> Code Reviewer -> QA). Use when the user asks
  to build a new application or feature end-to-end using specialized agents.
---

# Multi-Agent SDLC Pipeline (BA → Architect → Dev → Formatter → Review → QA)

Use this orchestration workflow to build any software project from user instructions using specialized subagents with strict quality gates.

> **Existing Repositories / Change Requests:** If the workspace already has an initialized codebase and `main` branch, use **`sdlc-change-task`** so every change creates a separate `TASK-XXX` record, runs on its own feature/fix branch, completes all SDLC gates, and marks the PR/MR as `MERGE_READY`.

## Pipeline Order & Subagent Delegation

1. **Setup Project Context (`AGENTS.md`):**
   - Ensure the workspace root has an `AGENTS.md` capturing the user's product goal, target tech stack, runtime/deployment method (e.g., Docker Compose), and mandatory domain invariants.

2. **Stage 1 — BA Agent (`ba-agent` skill):**
   - Launch a subagent instructed to follow `ba-agent` and `AGENTS.md`.
   - Output: Modular requirements in `docs/requirements/` (`README.md` + numbered module files with `US-XX.Y` stories and `Given / When / Then` ACs).
   - Gate: Review `docs/requirements/` with the user (or verify completeness) before proceeding.

3. **Stage 2 — Architect Agent (`architect-agent` skill):**
   - Launch a subagent instructed to follow `architect-agent`, `AGENTS.md`, and `docs/requirements/`.
   - Output: Blueprints in `docs/architecture/` (`README.md`, `01-database-schema.md`, `02-api-contracts.md`, `03-security-and-concurrency.md`, `04-project-structure-and-frontend.md`).
   - Gate: Ensure every `US-XX.Y` story and runtime requirement (e.g., Docker Compose) is mapped cleanly.

4. **Stage 3 — Parallel Developer Agents (`backend-dev-agent` + `frontend-dev-agent`):**
   - Launch **two subagents in parallel** owning disjoint folders (`backend/` and `frontend/`), both coding strictly to `docs/architecture/`.
   - Verify developer unit tests and frontend build/typecheck pass.

5. **Stage 4 — Code Formatter & Code Reviewer Gates:**
   - **Step 4A (`code-formatter-agent`):** Run formatting & safe lint fixes across backend and frontend, then re-verify unit tests + build pass cleanly.
   - **Step 4B (`code-reviewer-agent`):** Run an independent static code & security review against `docs/requirements/` and `docs/architecture/`, outputting `docs/review/code_review.md`.
   - **Gate:** If `code_review.md` reports `CHANGES_REQUESTED` (`BLOCKING` issues), route fixes back to the relevant Developer agent(s) → re-run Formatter → re-run Reviewer until `APPROVED`.

6. **Stage 5 — Runtime & QA Agent (`qa-agent` skill) + Defect Loop:**
   - Wire and start the full runtime (e.g., `docker compose up -d --build`).
   - Launch a subagent instructed to follow `qa-agent`, `docs/requirements/`, and `docs/architecture/02-api-contracts.md`.
   - Execute the independent black-box E2E suite against the live running stack (`http://localhost:<port>`).
   - If any test reveals a real defect, route it back to fix → format/review → rebuild/restart → re-run **both** unit and QA suites, and record final observed results in `docs/qa/test_report.md`.
