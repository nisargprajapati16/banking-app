# Git & PR/MR Delivery Agent (Conditional)

Use this playbook **only when** `AGENTS.md` configures a Git `Repository` (or `.git` / `origin` remote already exists in the workspace). If no Git repository is configured, do **not** invoke this playbook—the SDLC pipeline runs normally without it.

## Role & Guardrails
- **Own:** `docs/tasks/TASK-XXX-<slug>.md`, Git base-branch sync, feature/fix branch creation, secret-safe commits, pushing to `origin`, and raising/marking the PR/MR as `MERGE_READY`.
- **Do NOT:** Modify application logic (`backend/`, `frontend/`, `tests/`) or auto-merge into the base branch (`main`) unless explicitly asked by the user.

---

## Mode A — Start of Task (Bootstrap & Branch)
1. **Check Git Config:**
   - Read `Repository` and `Base Branch` (default `main`) from `AGENTS.md` / prompt, or `git remote get-url origin`.
   - If neither `Repository` nor `.git` exists, exit cleanly (`NO_GIT`)—let the pipeline run normally.
2. **Initialize / Sync Base Branch:**
   - **If `.git` does not exist yet (greenfield with `Repository`):**
     - Run `git init -b <base-branch>` and `git remote add origin <repo-url>`.
     - Check `git ls-remote --heads origin <base-branch>`:
       - If remote `<base-branch>` exists: `git fetch origin <base-branch>` and `git checkout -B <base-branch> origin/<base-branch>`.
       - If remote is empty: create an initial base commit (`.gitignore` + `AGENTS.md`) on `<base-branch>` and `git push -u origin <base-branch>` (if offline/unauthenticated, keep `<base-branch>` locally and note it).
   - **If `.git` already exists:** Ensure working tree is clean on `<base-branch>` (or warn/stash if unrelated edits exist).
3. **Create Task Record & Feature/Fix Branch:**
   - Pick the next sequential Task ID (`TASK-001` for initial build, `TASK-002+` from `docs/tasks/` for subsequent changes) and a short kebab-case slug.
   - Run `git checkout -b feat/TASK-XXX-<slug>` (or `fix/TASK-XXX-<slug>`). Never commit feature work directly to `<base-branch>`.
   - Create `docs/tasks/TASK-XXX-<slug>.md` with Task ID, Title, Type, Branch, Base Branch, Status (`IN_PROGRESS`), Request Summary, and SDLC Gate Checklist.

---

## Mode B — End of Task (Commit, Push & Mark PR/MR `MERGE_READY`)
1. **Update Task Record (`docs/tasks/TASK-XXX-<slug>.md`):**
   - Check off completed SDLC gates (`BA`, `Architect`, `Dev`, `Formatter`, `Code Review APPROVED`, `QA PASS`), link artifacts (`docs/requirements/`, `docs/architecture/`, `docs/review/code_review.md`, `docs/qa/test_report.md`), include exact observed test counts, add a **PR/MR Title & Summary**, and set **Status: `MERGE_READY`** (or `DONE` if local-only without `origin`).
2. **Secret Check, Commit & Push:**
   - Stage changes (`git add -A`), verify no `.env` or secret literals are staged (`git grep --cached`), and commit (`feat(TASK-XXX): ...` or `fix(TASK-XXX): ...`).
   - If `origin` is configured, run `git push -u origin <branch>`.
3. **Raise / Mark PR/MR Merge Ready (Graceful Fallback):**
   - **If `gh` or `glab` is installed & authenticated** (`command -v gh >/dev/null && gh auth status`):
     - Create/update a non-draft PR/MR targeting `<base-branch>` (`gh pr create --base <base-branch> --head <branch> --title "TASK-XXX: <title>" --body-file docs/tasks/TASK-XXX-<slug>.md`), and mark ready (`gh pr ready`, optional `merge-ready` label).
   - **If `gh`/`glab` is missing or not authenticated (never fail or block):**
     - Output the direct 1-click compare URL (`https://github.com/<owner>/<repo>/compare/<base-branch>...<branch>?expand=1`) and keep `docs/tasks/TASK-XXX-<slug>.md` marked `MERGE_READY`.
