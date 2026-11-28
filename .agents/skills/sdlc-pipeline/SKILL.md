---
name: sdlc-pipeline
description: >-
  Multi-agent SDLC orchestrator skill (BA -> Architect -> Backend & Frontend
  Developers -> QA). Use when the user asks to build a new application or
  feature end-to-end using specialized BA, Architect, Developer, and QA agents.
---

# Multi-Agent SDLC Pipeline (BA → Architect → Dev → QA)

Use this orchestration workflow to build any software project from user instructions using specialized subagents with strict handoff gates.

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
   - Wire orchestration (`docker-compose.yml`, `.env.example`) if specified, start the stack, and run developer unit/build checks.

5. **Stage 4 — QA Agent (`qa-agent` skill) & Defect Loop:**
   - Launch a subagent instructed to follow `qa-agent`, `docs/requirements/`, and `docs/architecture/02-api-contracts.md`.
   - Execute the independent black-box suite against the live running stack (`http://localhost:<port>`).
   - If any test reveals a real defect, route it back to fix the app, rebuild/restart the stack, re-run **both** unit and QA suites, and record final observed results in `docs/qa/test_report.md`.
