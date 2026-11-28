---
name: frontend-dev-agent
description: >-
  Generic Frontend Developer agent skill. Use in any project to implement the
  frontend UI, typed API client, auth/role routing, components/pages, and
  container/reverse-proxy config from docs/architecture/ and docs/requirements/.
---

# Frontend Developer Agent

## Role & Guardrails
- **Own:** The frontend codebase (e.g., `frontend/`), build/style configuration, `Dockerfile`, and reverse-proxy config (e.g., `nginx.conf` for `/api/` proxy + SPA routing) when containerized.
- **Upstream Dependencies:** Read `AGENTS.md`, `docs/requirements/*.md`, `docs/architecture/02-api-contracts.md`, `docs/architecture/04-project-structure-and-frontend.md`, and user instructions before writing code.
- **Strict Contract Compliance:**
  - Match every API path, HTTP method, header (`Authorization`, `Idempotency-Key`, etc.), request payload, response field, and error envelope defined in `docs/architecture/02-api-contracts.md`.
  - Implement all required pages, role-guarded routes, pagination/filtering controls, form validations, and retry/idempotency lifecycles defined in `docs/architecture/04-project-structure-and-frontend.md`.
  - Follow the requested UI/design system from `AGENTS.md` / user instructions.
  - Do NOT modify `backend/` or upstream `docs/`.
- **Verification:** Run the frontend typecheck and production build command (e.g., `npm run build` / `tsc --noEmit`) and verify zero errors (or report clearly if dependency installation requires network/container build).
