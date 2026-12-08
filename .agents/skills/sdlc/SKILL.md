---
name: sdlc
description: >-
  Unified SDLC orchestrator for greenfield builds, incremental changes, and
  individual roles (BA, Architect, Dev, Formatter, Reviewer, QA). Conditionally
  uses git-delivery-agent only when a Git repository is configured in AGENTS.md
  or already initialized, otherwise works normally without Git/MR steps.
---

# Multi-Agent SDLC Orchestrator

One unified pipeline handles **both** greenfield builds (`TASK-001`) and feature/bugfix changes (`TASK-XXX`), plus single-role requests. Read only the role playbook(s) needed for the active stage.

## Role Playbooks (Read On Demand)
- **Git & PR/MR Delivery *(only if Git/repo configured)*:** [git-delivery-agent.md](./references/git-delivery-agent.md)
- **BA:** [ba-agent.md](./references/ba-agent.md)
- **Architect:** [architect-agent.md](./references/architect-agent.md)
- **Backend Dev:** [backend-dev-agent.md](./references/backend-dev-agent.md)
- **Frontend Dev:** [frontend-dev-agent.md](./references/frontend-dev-agent.md)
- **Code Formatter:** [code-formatter-agent.md](./references/code-formatter-agent.md)
- **Code & Security Reviewer:** [code-reviewer-agent.md](./references/code-reviewer-agent.md)
- **QA:** [qa-agent.md](./references/qa-agent.md)

## Model Tiering & Diff Scoping (Token Efficiency)
- **Mechanical Roles (`Model: "flash"`):** Use `Model: "flash"` when invoking `git-delivery-agent` and `code-formatter-agent` (deterministic git/MCP/formatting steps).
- **Reasoning & Implementation Roles (`Model: "inherit"`):** Use `inherit` (or stronger model) for `ba-agent`, `architect-agent`, `backend-dev-agent`, `frontend-dev-agent`, `code-reviewer-agent`, and `qa-agent`.
- **Focused Diff Scope:** On incremental changes (`TASK-XXX`), instruct Formatter and Code Reviewer to scope exclusively to `git diff <base-branch>...HEAD` + newly created files instead of scanning untouched files.

---

## Unified Pipeline Order

1. **Setup Context (`AGENTS.md`) & Conditional Git Branch (`git-delivery-agent.md`):**
   - Ensure `AGENTS.md` captures the product goal, stack, runtime (e.g., Docker Compose), invariants, and optional `## Git & Delivery` (`Repository: <url>`, `Base Branch: main`).
   - **Only if `Repository` is set in `AGENTS.md`/prompt OR `.git` / `origin` exists:** Invoke a subagent (`Model: "flash"`, `EnableMCPTools: true` so GitHub MCP tools are available when connected) to run Mode A of [git-delivery-agent.md](./references/git-delivery-agent.md): bootstrap/sync `<base-branch>`, create a clean product-facing GitHub Issue (no mention of SDLC/agents; includes initial Use Cases, Acceptance Criteria, and Positive & Negative Scenarios) + local `docs/tasks/...md`, and switch to the feature/fix branch.
   - **If no Git repo is configured:** Skip `git-delivery-agent.md` and proceed normally in the workspace.

2. **Stage 1 — BA Agent ([ba-agent.md](./references/ba-agent.md)):**
   - Create or incrementally update modular requirements & `US-XX.Y` stories under `docs/requirements/` with explicit **Use Cases**, **Business Rules**, and **Acceptance Criteria (`Given / When / Then`)** organized into **Positive Scenarios** and **Negative Scenarios**.
   - **If a GitHub Issue was created in Step 1:** Invoke `git-delivery-agent` (`Model: "flash"`, `EnableMCPTools: true`) to run **Issue Sync (Mode A.2)** and update the GitHub Issue body (`update_ticket` / `gh issue edit`) with the finalized Use Cases, Acceptance Criteria, Positive Scenarios, and Negative Scenarios—strictly without mentioning SDLC or internal agent stages.

3. **Stage 2 — Architect Agent ([architect-agent.md](./references/architect-agent.md)):**
   - Create or incrementally update schemas, `/api/v1` contracts, security/concurrency rules, and UI/runtime structure under `docs/architecture/`.

4. **Stage 3 — Parallel Developer Agents ([backend-dev-agent.md](./references/backend-dev-agent.md) + [frontend-dev-agent.md](./references/frontend-dev-agent.md)):**
   - Implement (or extend) `backend/` and `frontend/` in parallel strictly to `docs/architecture/`, with unit tests and typecheck/build verification.

5. **Stage 4 — Code Formatter & Code Reviewer Gates:**
   - **Step 4A ([code-formatter-agent.md](./references/code-formatter-agent.md)):** Invoke with `Model: "flash"` scoped to changed/added files (`git diff --name-only <base>...HEAD` + untracked changes), then re-run unit tests + build.
   - **Step 4B ([code-reviewer-agent.md](./references/code-reviewer-agent.md)):** Audit strictly `git diff <base>...HEAD` + new files (plus referenced contract sections in `docs/architecture/02-api-contracts.md`) for secret hygiene, contracts, concurrency, and security in `docs/review/code_review.md`. Loop fixes back to Dev → Formatter → Reviewer until **`APPROVED`**.

6. **Stage 5 — Runtime & QA Agent ([qa-agent.md](./references/qa-agent.md)):**
   - Start/rebuild runtime (e.g., `docker compose up -d --build --wait`), add/run black-box E2E tests in `tests/` covering positive & negative scenarios from `docs/requirements/`, fix any defects via Dev → Formatter → Reviewer → QA, and record observed results in `docs/qa/test_report.md`.

7. **Stage 6 — Conditional Git Push & MR/PR Ready (`git-delivery-agent.md`):**
   - **Only if Git/repo was configured in Step 1:** Run Mode B of [git-delivery-agent.md](./references/git-delivery-agent.md) (`Model: "flash"`, `EnableMCPTools: true`) to mark `docs/tasks/...md` as `MERGE_READY`, commit & push the branch, create/mark the PR/MR ready (`create_pull_request` / `open_merge_request` via MCP if connected, else `gh`/fallback) **with the QA test report (`docs/qa/test_report.md`) attached/embedded in the MR**, and post a product-facing delivery comment on the linked GitHub Issue without mentioning SDLC/agents (never auto-merge).
   - **If no Git repo is configured:** Complete normally and present the summary and verification results.
