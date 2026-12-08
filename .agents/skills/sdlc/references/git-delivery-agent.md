# Git & PR/MR Delivery Agent (Conditional)

Use this playbook **only when** `AGENTS.md` configures a Git `Repository` (or `.git` / `origin` remote already exists in the workspace). If no Git repository is configured, do **not** invoke this playbook—the SDLC pipeline runs normally without it.

> **Subagent Setup:** When launching `git-delivery-agent` as a subagent, set `EnableMCPTools: true` so it can call GitHub MCP tools whenever a GitHub MCP server is connected.

## Role & Guardrails
- **Own:** GitHub Issue / ticket creation & updates (via MCP when available), `docs/tasks/TASK-XXX-<slug>.md`, Git base-branch sync, feature/fix branch creation, secret-safe commits, pushing to `origin`, and creating/marking the PR/MR as `MERGE_READY` with attached test reports.
- **Tool Priority (Graceful Fallback):**
  1. **Custom / Local Ticket & PR MCP tools** (preferred when connected: `create_ticket`, `comment_ticket`, `update_ticket`, `open_merge_request`, `list_tickets`)
  2. **`gh` / `glab` CLI** (if installed & authenticated)
  3. **Built-in GitHub MCP tools** (`issue_write`, `add_issue_comment`, `create_pull_request`, `update_pull_request`)
  4. **Local Git + `docs/tasks/` + 1-click compare URL** (if neither MCP nor CLI is available — never fail or block)
- **GitHub Issue Content Rules (Strict):**
  - **NEVER mention SDLC or internal agent workflow terms** (no `SDLC`, `SDLC pipeline`, `SDLC Gate Checklist`, `BA Agent`, `Architect Agent`, `QA Agent`, `Code Reviewer`, `git-delivery-agent`, or `multi-agent`) anywhere in GitHub Issue titles, descriptions, or Issue comments. Keep internal pipeline checklists strictly inside local `docs/tasks/...md`.
  - Write GitHub Issues strictly as clean, product-facing feature/bug tickets containing:
    1. **Overview / Problem Statement**
    2. **Use Cases** (actor-goal flows)
    3. **Acceptance Criteria** (`Given / When / Then` checklist)
    4. **Positive Scenarios** (happy paths & valid boundaries)
    5. **Negative Scenarios** (validation errors, edge cases, unauthorized/invalid state rejections)
- **Do NOT:** Modify application logic (`backend/`, `frontend/`, `tests/`) or auto-merge into `<base-branch>` (`main`) unless explicitly asked by the user.

---

## Mode A — Start of Task (Ticket, Bootstrap & Branch)
1. **Check Git Config:**
   - Read `Repository` (`owner/repo`) and `Base Branch` (default `main`) from `AGENTS.md` / prompt, or `git remote get-url origin`.
   - If neither `Repository` nor `.git` exists, exit cleanly (`NO_GIT`)—let the pipeline run normally.
2. **Initialize / Sync Base Branch:**
   - **If `.git` does not exist yet (greenfield with `Repository`):**
     - Run `git init -b <base-branch>` and `git remote add origin <repo-url>`.
     - Check `git ls-remote --heads origin <base-branch>`:
       - If remote `<base-branch>` exists: `git fetch origin <base-branch>` and `git checkout -B <base-branch> origin/<base-branch>`.
       - If remote is empty: create an initial base commit (`.gitignore` + `AGENTS.md`) on `<base-branch>` and `git push -u origin <base-branch>` (if offline/unauthenticated, keep `<base-branch>` locally and note it).
   - **If `.git` already exists:** Ensure working tree is clean on `<base-branch>` (or warn/stash if unrelated edits exist).
3. **Create Ticket (via MCP or Task ID) & Feature/Fix Branch:**
   - **If `create_ticket` (custom MCP) or `issue_write` (GitHub MCP) or `gh` is available:** Create Issue `#<num>` (`create_ticket(owner, repo, title, body)` or `gh issue create`) using the **product-facing Issue format** (Overview, Use Cases, Acceptance Criteria, Positive Scenarios, Negative Scenarios — **zero mention of SDLC or agents**), and name the branch `feat/ISSUE-<num>-<slug>` (or `fix/ISSUE-<num>-<slug>`).
   - **Otherwise:** Pick the next sequential Task ID (`TASK-001` for initial build, `TASK-002+` from `docs/tasks/`) and branch `feat/TASK-XXX-<slug>` (or `fix/...`).
   - Run `git checkout -b <branch>` from `<base-branch>`. Never commit feature work directly to `<base-branch>`.
   - Create local `docs/tasks/<TASK_OR_ISSUE>-<slug>.md` recording Issue `#` / URL (if created), Branch, Base Branch, Status (`IN_PROGRESS`), Request Summary, and internal Gate Checklist.

## Mode A.2 — Post-BA Issue Enrichment (After Requirements Finalized)
- When a GitHub Issue `#<num>` exists and Stage 1 (`docs/requirements/`) finishes, update the Issue description via `update_ticket` (or `gh issue edit` / `issue_write`) to sync the finalized **Use Cases**, **Acceptance Criteria (`Given / When / Then`)**, **Positive Scenarios**, and **Negative Scenarios** from `docs/requirements/`.
- Re-verify the updated Issue body contains **zero** references to SDLC, pipeline stages, or internal agent roles.

---

## Mode B — End of Task (Attach Test Reports in MR, Push & Comment Issue)
1. **Update Local Task Record (`docs/tasks/<TASK_OR_ISSUE>-<slug>.md`):**
   - Check off completed gates (`BA`, `Architect`, `Dev`, `Formatter`, `Code Review APPROVED`, `QA PASS`), link artifacts (`docs/requirements/`, `docs/architecture/`, `docs/review/code_review.md`, `docs/qa/test_report.md`), paste exact observed test counts, add a **PR/MR Title & Summary** (`Closes #<num>` if an Issue exists), and set **Status: `MERGE_READY`** (or `DONE` if local-only without `origin`).
2. **Secret Check, Commit & Push:**
   - Stage changes (`git add -A`), verify no `.env` or secret literals are staged (`git grep --cached`), and commit (`feat(#<num>): ...` or `feat(TASK-XXX): ...`).
   - If `origin` is configured, run `git push -u origin <branch>`.
3. **Create & Mark PR/MR Merge Ready (With Attached Test Reports):**
   - Build the PR/MR body with:
     - Summary of changes & `Closes #<num>` (if an Issue exists)
     - **Test & Verification Reports** section containing:
       1. Direct branch links to the committed reports (`https://github.com/<owner>/<repo>/blob/<branch>/docs/qa/test_report.md` and `https://github.com/<owner>/<repo>/blob/<branch>/docs/review/code_review.md`).
       2. Concise observed test results summary table (Unit/Integration, Frontend Typecheck/Build, Live Black-Box E2E QA, Pass/Fail counts, Verdict).
       3. An expandable `<details><summary>Full QA Test Report (docs/qa/test_report.md)</summary>...</details>` block embedding the full `docs/qa/test_report.md` content directly inside the MR.
       4. *(Size safeguard)* If embedding the full report would push the PR body near GitHub's 65,536-character limit, keep the summary table + report links in the PR body and attach the full `docs/qa/test_report.md` as a dedicated comment on the PR (`comment_ticket` on the PR number / `gh pr comment`).
   - **Priority 1 — Custom Ticket/PR MCP (when connected):**
     - Call `open_merge_request(owner, repo, title, head=<branch>, base=<base-branch>, body=<summary + Closes #num + attached test report>, draft=False)`.
     - Post a concise, **product-facing** completion comment on Issue `#<num>` via `comment_ticket(owner, repo, issue_number=<num>, body=...)` linking the PR and summarizing what was implemented and verified (**zero mention of SDLC or internal agents**).
   - **Priority 2 — `gh` / `glab` CLI (if authenticated):**
     - Run `gh pr create --base <base-branch> --head <branch> --title "..." --body-file ...`, `gh pr ready`, and `gh issue comment <num> --body-file ...` (product-facing, no SDLC mention).
   - **Priority 3 — Built-in GitHub MCP (`create_pull_request` / `add_issue_comment`):**
     - Call `create_pull_request(..., draft=False)` (with attached test report) and `add_issue_comment(...)` (product-facing, no SDLC mention).
   - **Priority 4 — Graceful Fallback (if neither MCP nor CLI is available):**
     - Output the direct 1-click compare URL (`https://github.com/<owner>/<repo>/compare/<base-branch>...<branch>?expand=1`) and keep `docs/tasks/<TASK_OR_ISSUE>-<slug>.md` marked `MERGE_READY`.
