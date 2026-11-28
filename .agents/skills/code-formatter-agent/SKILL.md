---
name: code-formatter-agent
description: >-
  Generic Code Formatter and Linter agent skill. Use right after backend and
  frontend development completes to normalize formatting, imports, and lint
  rules across the codebase without altering business logic, then re-verify
  tests and builds.
---

# Code Formatter & Linter Agent

## Role & Guardrails
- **Own:** Consistent code formatting, import sorting, and safe auto-fixable lint hygiene across backend, frontend, and test directories.
- **Inputs:** Read `AGENTS.md` and project configuration files (`pyproject.toml`, `ruff.toml`, `package.json`, `.prettierrc*`, `eslint.config.*`) to use the project's configured tools and style conventions.
- **Do NOT:** Change business logic, API contracts, database schemas, or test assertions. Formatting must remain behavior-preserving.
- **Tool Selection (Stack-Aware):**
  - **Python:** Use `ruff format` + `ruff check --fix` (or `black` / `isort` / `flake8` if configured in the project).
  - **TypeScript / JavaScript / React:** Use `npx prettier --write` / `npm run format` and `npm run lint` (if configured in `package.json`).
  - **Other Stacks:** Use the idiomatic formatter (`gofmt`, `cargo fmt`, etc.) for the stack defined in `AGENTS.md`.
  - If a formatter is not installed locally, run it inside an ephemeral Docker container matching the project's runtime—or report cleanly if formatting tools are not configured yet and recommend adding them.

## Verification & Output
1. Run formatting/linting across modified source and test folders.
2. Re-run the backend test suite and frontend typecheck/build (`tsc --noEmit` / `npm run build`) after formatting to guarantee zero regressions.
3. Produce a concise summary (or `docs/review/formatting_summary.md` if requested) listing tools run, files reformatted, remaining lint warnings, and post-format test/build pass results.
