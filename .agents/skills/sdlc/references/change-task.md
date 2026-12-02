# SDLC Task, Git Branch & PR/MR Delivery Workflow

Use this workflow for **both**:
- Any change (feature, enhancement, or bugfix) on an existing project, **and**
- Git bootstrap + initial MR/PR delivery (`TASK-001-initial-mvp`) on a greenfield project when a Git repository is configured in `AGENTS.md`.

Role playbooks live in this same `references/` directory and should be read on demand per stage.

---

## Step 0: Detect Git Config, Create Task Record & Isolated Branch

1. **Detect Git Repository Configuration:**
   - Check `AGENTS.md` (and user instructions) for a Git `Repository` / `git_repo` URL and optional `Base Branch` (default: `main`), **or** check existing `git remote get-url origin`.
   - Set mode:
     - **Mode A (`REMOTE_PR`):** A repository URL is provided in `AGENTS.md` / prompt, or an `origin` remote already exists.
     - **Mode B (`LOCAL_GIT_ONLY`):** `.git` exists locally with no `origin` remote (and none in `AGENTS.md`).
     - **Mode C (`NO_GIT`):** Neither `AGENTS.md` nor `.git` has a repository configured. **Work normally without failing or blocking on Git/MR steps.**

2. **Git Bootstrap & Branch Setup:**
   - **Mode A (`REMOTE_PR`) on a brand-new/uninitialized project:**
     1. If `.git` does not exist yet: run `git init -b <base-branch>` and `git remote add origin <repo-url>`. (If `.git` exists without `origin`, run `git remote add origin <repo-url>`.)
     2. Check remote base branch via `git ls-remote --heads origin <base-branch>`:
        - If `<base-branch>` already exists on `origin`: `git fetch origin <base-branch>` and `git checkout -B <base-branch> origin/<base-branch>`.
        - If `origin` is completely empty (no `<base-branch>` yet): create `.gitignore` + `AGENTS.md` as the initial base commit on `<base-branch>` and push `git push -u origin <base-branch>` (so PR/MR diffs against `<base-branch>` work cleanly). If push fails due to offline/auth, still keep `<base-branch>` locally and warn clearly at handoff.
     3. Create and switch to `feat/TASK-001-initial-mvp` from `<base-branch>`.
   - **Mode A (`REMOTE_PR`) or Mode B (`LOCAL_GIT_ONLY`) on an existing repository:**
     1. Assign next sequential Task ID (`TASK-001`, `TASK-002`, ...) from `docs/tasks/` + short kebab-case slug.
     2. Ensure working tree is clean (or stash/warn if unrelated uncommitted work exists), then create & switch to `feat/TASK-XXX-<slug>` (or `fix/TASK-XXX-<slug>`) from `<base-branch>`. Never implement changes directly on `<base-branch>`.
   - **Mode C (`NO_GIT`):**
     - Assign next Task ID (`TASK-001`, `TASK-002`, ...) in `docs/tasks/` and proceed directly in the workspace without running branch/push/PR commands.

3. **Create Task File (`docs/tasks/TASK-XXX-<slug>.md`):**
   - Record: Task ID, Title, Type (`initial` | `feature` | `bugfix`), Git Mode (`REMOTE_PR` | `LOCAL_GIT_ONLY` | `NO_GIT`), Branch (if Git active), Base (`main`), Repository URL (if configured), Status (`IN_PROGRESS`), Request Summary, and an SDLC Gate Checklist (`BA`, `Architect`, `Dev`, `Formatter`, `Code Review`, `QA`, `Delivery / Merge Ready`).

---

## Step 1: Incremental BA ([ba-agent.md](./ba-agent.md))
- Update or add stories (`US-XX.Y` + Business Rules + `Given / When / Then` ACs) under `docs/requirements/` for the requested change.
- Update `docs/requirements/README.md` story map if new stories were added.

## Step 2: Incremental Architecture ([architect-agent.md](./architect-agent.md))
- Update `docs/architecture/` (`01-database-schema.md`, `02-api-contracts.md`, `03-security-and-concurrency.md`, `04-project-structure-and-frontend.md`, `README.md`) to reflect any new tables/migrations, API endpoints, error codes, or UI routes.

## Step 3: Parallel Implementation ([backend-dev-agent.md](./backend-dev-agent.md) + [frontend-dev-agent.md](./frontend-dev-agent.md))
- Implement backend & frontend changes on the active branch strictly matching the updated architecture contracts.
- Add/update developer unit tests for all new logic and edge cases.

## Step 4: Formatter & Code/Security Reviewer Gates
1. **Formatter ([code-formatter-agent.md](./code-formatter-agent.md)):** Format & lint all changed files, then re-run backend unit tests and frontend build/typecheck.
2. **Code Reviewer ([code-reviewer-agent.md](./code-reviewer-agent.md)):** Audit `git diff <base-branch>...HEAD` (or changed files in `NO_GIT` mode) — including **Secret-Scanner & Credential Hygiene**, contracts, concurrency, security — and update `docs/review/code_review.md`.
   - Must reach **`APPROVED`** (0 `BLOCKING` findings) before proceeding.

## Step 5: Runtime & Independent QA ([qa-agent.md](./qa-agent.md))
- Rebuild/restart the runtime stack (e.g., `docker compose up -d --build --wait`).
- Add independent black-box E2E tests in `tests/` covering every new/changed `US-XX.Y` Acceptance Criterion and run the **full** QA regression suite against the live app.
- Update `docs/qa/test_report.md` with exact observed counts and pass/fail traceability.

## Step 6: Commit, Push & Raise / Mark PR/MR as Merge Ready (Conditional)
1. **Update `docs/tasks/TASK-XXX-<slug>.md`:**
   - Check off every completed SDLC gate, link all updated artifacts (`docs/requirements/`, `docs/architecture/`, `docs/review/code_review.md`, `docs/qa/test_report.md`), paste exact observed test counts, and include a copy-ready **PR/MR Title & Summary** section.
   - Set Status:
     - `MERGE_READY` in `REMOTE_PR` mode
     - `DONE` in `LOCAL_GIT_ONLY` or `NO_GIT` mode
2. **Branch Commit (`REMOTE_PR` or `LOCAL_GIT_ONLY`):**
   - Run a final secret check on staged files (`git grep --cached ...`), ensure `.env` / build caches are gitignored, and commit cleanly on the task branch (`feat(TASK-XXX): ...` or `fix(TASK-XXX): ...`).
3. **Push & Raise PR/MR (`REMOTE_PR` Mode Only):**
   - Push the branch: `git push -u origin <branch>`.
   - **If `gh` (GitHub) or `glab` (GitLab) CLI is installed and authenticated** (`command -v gh >/dev/null && gh auth status`):
     - Create/update a non-draft PR/MR targeting `<base-branch>` (`gh pr create --base <base-branch> --head <branch> --title "TASK-XXX: <title>" --body-file docs/tasks/TASK-XXX-<slug>.md` or `glab mr create ...`), and ensure it is marked ready for review (`gh pr ready`) with a `merge-ready` label if available.
   - **If `gh`/`glab` is not installed or not authenticated (normal fallback — never fail or block):**
     - Complete normally: keep `docs/tasks/TASK-XXX-<slug>.md` marked `MERGE_READY` and output the direct 1-click compare URL (e.g., `https://github.com/<owner>/<repo>/compare/<base-branch>...<branch>?expand=1`).
4. **Never auto-merge into `<base-branch>`** unless the user explicitly instructs you to merge.
5. **In `LOCAL_GIT_ONLY` or `NO_GIT` mode:** Skip remote push and PR/MR creation cleanly without any error or warning that blocks completion.
