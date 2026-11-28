---
name: sdlc-change-task
description: >-
  Branch-based SDLC Change & PR/MR Delivery skill. Use whenever the user asks
  for a new feature, enhancement, or bugfix on an existing project: creates a
  separate task record (docs/tasks/), creates a dedicated feature/fix Git branch,
  runs incremental BA -> Architect -> Dev -> Formatter -> Code Reviewer -> QA,
  and prepares/marks the PR/MR as Merge Ready.
---

# SDLC Change & PR/MR Delivery Workflow

Use this workflow whenever a change (feature, enhancement, or fix) is requested on an existing codebase.

## Step 0: Create Task Record & Isolated Git Branch
1. **Assign Next Task ID:** Check `docs/tasks/` (if present) and pick the next sequential ID (`TASK-001`, `TASK-002`, ...) plus a short kebab-case slug.
2. **Create Separate Branch from `main`:**
   - Ensure working tree is clean (or stash/warn if unrelated uncommitted work exists).
   - Create & switch to `feat/TASK-XXX-<slug>` (or `fix/TASK-XXX-<slug>` for bugfixes).
   - Never implement feature/fix changes directly on `main`.
3. **Create Task File (`docs/tasks/TASK-XXX-<slug>.md`):**
   - Record: Task ID, Title, Type (`feature` | `bugfix`), Branch (`feat/TASK-XXX-<slug>`), Base (`main`), Status (`IN_PROGRESS`), Request Summary, and an SDLC Gate Checklist (`BA`, `Architect`, `Dev`, `Formatter`, `Code Review`, `QA`, `Merge Ready`).

## Step 1: Incremental BA (`ba-agent`)
- Update or add stories (`US-XX.Y` + Business Rules + `Given / When / Then` ACs) under `docs/requirements/` for the requested change.
- Update `docs/requirements/README.md` story map if new stories were added.

## Step 2: Incremental Architecture (`architect-agent`)
- Update `docs/architecture/` (`01-database-schema.md`, `02-api-contracts.md`, `03-security-and-concurrency.md`, `04-project-structure-and-frontend.md`, `README.md`) to reflect any new tables/migrations, API endpoints, error codes, or UI routes.

## Step 3: Parallel Implementation (`backend-dev-agent` + `frontend-dev-agent`)
- Implement backend & frontend changes on the feature branch strictly matching the updated architecture contracts.
- Add/update developer unit tests for all new logic and edge cases.

## Step 4: Formatter & Code/Security Reviewer Gates
1. **`code-formatter-agent`:** Format & lint all changed files, then re-run backend unit tests and frontend build/typecheck.
2. **`code-reviewer-agent`:** Audit `git diff main...HEAD` (including **Secret-Scanner & Credential Hygiene**, contracts, concurrency, security) and update `docs/review/code_review.md`.
   - Must reach **`APPROVED`** (0 `BLOCKING` findings) before proceeding.

## Step 5: Runtime & Independent QA (`qa-agent`)
- Rebuild/restart the runtime stack (e.g., `docker compose up -d --build --wait`).
- Add independent black-box E2E tests in `tests/` covering every new/changed `US-XX.Y` Acceptance Criterion and run the **full** QA regression suite against the live app.
- Update `docs/qa/test_report.md` with exact observed counts and pass/fail traceability.

## Step 6: Commit, Push & Mark PR/MR as Merge Ready
1. **Update `docs/tasks/TASK-XXX-<slug>.md`:**
   - Check off every completed SDLC gate, link all updated artifacts (`docs/requirements/`, `docs/architecture/`, `docs/review/code_review.md`, `docs/qa/test_report.md`), paste exact observed test counts, and set **Status: `MERGE_READY`**.
   - Include a copy-ready **PR/MR Title & Summary** section inside the task file.
2. **Commit & Push Branch:**
   - Verify no secrets or untracked runtime artifacts are staged, commit on `feat/TASK-XXX-<slug>`, and push `git push -u origin feat/TASK-XXX-<slug>`.
3. **Create / Mark MR/PR as Ready for Merge (Graceful Fallback):**
   - **If `gh` (GitHub) or `glab` (GitLab) CLI is installed and authenticated** (`command -v gh >/dev/null && gh auth status`):
     - Create/update a non-draft PR/MR targeting `main` (`gh pr create --base main --head <branch> --title "TASK-XXX: <title>" --body-file docs/tasks/TASK-XXX-<slug>.md` or `glab mr create ...`), and mark it ready (`gh pr ready` / remove Draft) with a `merge-ready` label if available.
   - **If `gh`/`glab` is not installed or not authenticated (normal fallback — never fail or block):**
     - Complete the workflow normally: ensure `docs/tasks/TASK-XXX-<slug>.md` is marked `MERGE_READY` with the ready-to-paste PR/MR title & summary, push the branch (`git push -u origin <branch>`), and output the direct 1-click compare URL (e.g., `https://github.com/<owner>/<repo>/compare/main...<branch>?expand=1`).
4. **Never auto-merge into `main`** unless the user explicitly instructs you to merge.
