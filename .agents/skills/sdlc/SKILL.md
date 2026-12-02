---
name: sdlc
description: >-
  SDLC orchestrator for greenfield builds, branch-based feature/bugfix PR tasks,
  and individual roles (BA, Architect, Dev, Formatter, Reviewer, QA). Supports
  optional Git repository config in AGENTS.md to branch and raise MRs/PRs from
  initial build onward, or works normally without Git if none is configured.
---

# Multi-Agent SDLC Orchestrator

Choose the workflow based on repository state, and read only the role playbook(s) needed for the active stage:

- **Existing Repository / Feature, Enhancement, or Bugfix:** Read and follow [change-task.md](./references/change-task.md) (creates a `TASK-XXX` record and isolated branch when Git/repo is configured, runs incremental SDLC gates, and raises/marks the PR/MR `MERGE_READY`; works normally without remote/PR if no Git repo is available).
- **Greenfield / End-to-End Build:** Follow the pipeline below.
- **Single Role Request:** Read only the matching playbook below.

## Role Playbooks (Read On Demand)
Pass the playbook path to delegated subagents:
- **Change & Git/PR Delivery:** [change-task.md](./references/change-task.md)
- **BA:** [ba-agent.md](./references/ba-agent.md)
- **Architect:** [architect-agent.md](./references/architect-agent.md)
- **Backend Dev:** [backend-dev-agent.md](./references/backend-dev-agent.md)
- **Frontend Dev:** [frontend-dev-agent.md](./references/frontend-dev-agent.md)
- **Code Formatter:** [code-formatter-agent.md](./references/code-formatter-agent.md)
- **Code & Security Reviewer:** [code-reviewer-agent.md](./references/code-reviewer-agent.md)
- **QA:** [qa-agent.md](./references/qa-agent.md)

## Greenfield Pipeline Order & Subagent Delegation

1. **Setup Project Context (`AGENTS.md`) & Optional Git/Task Bootstrap:**
   - Ensure the workspace root has an `AGENTS.md` capturing the user's product goal, target tech stack, runtime/deployment method (e.g., Docker Compose), mandatory domain invariants, and optional `## Git & Delivery` config (`Repository: <git-url>`, `Base Branch: main`).
   - Check whether a Git repository is configured in `AGENTS.md` (`Repository` / `git_repo`) or already initialized with an `origin` remote (`git remote get-url origin`):
     - **If a Git repository is available:** Follow **Git Bootstrap & Branch Setup** in [change-task.md](./references/change-task.md) to initialize/sync `<base-branch>` (`main`), create `docs/tasks/TASK-001-initial-mvp.md`, and switch to `feat/TASK-001-initial-mvp` before writing code so the initial MVP is delivered via a clean PR/MR.
     - **If NO Git repository is configured:** Proceed normally! Skip remote/PR steps without error (you may still keep deliverables cleanly organized in the workspace).

2. **Stage 1 — BA Agent ([ba-agent.md](./references/ba-agent.md)):**
   - Launch a subagent instructed to read and follow `./references/ba-agent.md` and `AGENTS.md`.
   - Output: Modular requirements in `docs/requirements/` (`README.md` + numbered module files with `US-XX.Y` stories and `Given / When / Then` ACs).
   - Gate: Review `docs/requirements/` with the user (or verify completeness) before proceeding.

3. **Stage 2 — Architect Agent ([architect-agent.md](./references/architect-agent.md)):**
   - Launch a subagent instructed to read and follow `./references/architect-agent.md`, `AGENTS.md`, and `docs/requirements/`.
   - Output: Blueprints in `docs/architecture/` (`README.md`, `01-database-schema.md`, `02-api-contracts.md`, `03-security-and-concurrency.md`, `04-project-structure-and-frontend.md`).
   - Gate: Ensure every `US-XX.Y` story and runtime requirement (e.g., Docker Compose) is mapped cleanly.

4. **Stage 3 — Parallel Developer Agents ([backend-dev-agent.md](./references/backend-dev-agent.md) + [frontend-dev-agent.md](./references/frontend-dev-agent.md)):**
   - Launch **two subagents in parallel** owning disjoint folders (`backend/` and `frontend/`), each reading its respective playbook and coding strictly to `docs/architecture/`.
   - Verify developer unit tests and frontend build/typecheck pass.

5. **Stage 4 — Code Formatter & Code Reviewer Gates:**
   - **Step 4A ([code-formatter-agent.md](./references/code-formatter-agent.md)):** Run formatting & safe lint fixes across backend and frontend, then re-verify unit tests + build pass cleanly.
   - **Step 4B ([code-reviewer-agent.md](./references/code-reviewer-agent.md)):** Run an independent static code & security review against `docs/requirements/` and `docs/architecture/`, outputting `docs/review/code_review.md`.
   - **Gate:** If `code_review.md` reports `CHANGES_REQUESTED` (`BLOCKING` issues), route fixes back to the relevant Developer agent(s) → re-run Formatter → re-run Reviewer until `APPROVED`.

6. **Stage 5 — Runtime & QA Agent ([qa-agent.md](./references/qa-agent.md)) + Defect Loop:**
   - Wire and start the full runtime (e.g., `docker compose up -d --build`).
   - Launch a subagent instructed to read and follow `./references/qa-agent.md`, `docs/requirements/`, and `docs/architecture/02-api-contracts.md`.
   - Execute the independent black-box E2E suite against the live running stack (`http://localhost:<port>`).
   - If any test reveals a real defect, route it back to fix → format/review → rebuild/restart → re-run **both** unit and QA suites, and record final observed results in `docs/qa/test_report.md`.

7. **Stage 6 — Git Delivery & Initial MR/PR (If Git Repo Configured):**
   - **If a Git repository/remote is configured:** Follow **Step 6 (Commit, Push & Raise/Mark MR/PR Merge Ready)** in [change-task.md](./references/change-task.md) on `feat/TASK-001-initial-mvp` so the initial codebase is raised as a clean PR/MR targeting `<base-branch>` (`main`) and marked `MERGE_READY` (never auto-merged).
   - **If NO Git repository is configured:** Complete normally and summarize all generated artifacts and verification results.
