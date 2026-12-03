# 04 — Project Structure, Frontend Architecture & Dev Setup

## 1. Repository Directory Layout

```text
banking_app_agents/
├── AGENTS.md
├── docker-compose.yml                 # Orchestrates backend (:8000) + frontend (:3000/:80) + SQLite volume
├── .env.example                       # Optional root compose env overrides
├── docs/
│   ├── requirements/                  # Upstream BA specs (already complete)
│   └── architecture/                  # This architecture suite
├── backend/
│   ├── Dockerfile                     # Python 3.12-slim + FastAPI + init-db/seed-admin entrypoint
│   ├── pyproject.toml                 # Dependencies & pytest config (or requirements.txt)
│   ├── .env.example                   # Sample env vars (NO real secrets)
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                    # FastAPI app factory, CORS, lifespan, exception handlers
│   │   ├── cli.py                     # CLI entrypoints (init-db, seed-admin)
│   │   ├── core/
│   │   │   ├── config.py              # Pydantic Settings (JWT_SECRET_KEY, DB_PATH, etc.)
│   │   │   ├── security.py            # bcrypt hashing, JWT encode/decode
│   │   │   ├── money.py               # Decimal <-> int cents parsing & formatting ("150.25")
│   │   │   └── exceptions.py          # Typed domain exceptions mapped to standard error JSON
│   │   ├── db/
│   │   │   ├── connection.py          # sqlite3 connection factory (WAL, busy_timeout, BEGIN IMMEDIATE)
│   │   │   └── schema.sql             # Authoritative SQLite DDL & immutability triggers
│   │   ├── repositories/
│   │   │   ├── user_repo.py
│   │   │   ├── session_repo.py
│   │   │   ├── account_repo.py
│   │   │   ├── ledger_repo.py
│   │   │   ├── transfer_repo.py
│   │   │   ├── idempotency_repo.py
│   │   │   └── audit_repo.py
│   │   ├── services/
│   │   │   ├── auth_service.py        # Register, login, logout, session validation
│   │   │   ├── account_service.py     # Open account, list, get details
│   │   │   ├── ledger_service.py      # Deposit, withdraw, paginated/filtered history
│   │   │   ├── transfer_service.py    # Atomic & idempotent internal transfers
│   │   │   ├── admin_service.py       # Admin overview, freeze/unfreeze, audit inspection
│   │   │   └── audit_service.py       # In-tx & standalone failure-safe audit writer
│   │   ├── schemas/
│   │   │   ├── common.py              # PaginationMeta, ErrorResponse, MoneyAmount validator
│   │   │   ├── auth.py
│   │   │   ├── account.py
│   │   │   ├── transaction.py
│   │   │   ├── transfer.py
│   │   │   └── admin.py
│   │   └── api/
│   │       ├── deps.py                # get_current_user, require_customer, require_admin
│   │       └── v1/
│   │           ├── router.py          # Aggregates all v1 routers
│   │           ├── health.py
│   │           ├── auth.py
│   │           ├── accounts.py
│   │           ├── transfers.py
│   │           └── admin.py
│   └── tests/                         # Developer unit & integration tests
│       ├── conftest.py
│       ├── test_money.py
│       ├── test_auth.py
│       ├── test_accounts_and_ledger.py
│       ├── test_transfers_and_concurrency.py
│       └── test_admin_and_audit.py
└── frontend/
    ├── Dockerfile                     # Multi-stage Node build -> Nginx serving SPA + /api reverse proxy
    ├── nginx.conf                       # SPA fallback + proxy_pass /api/ -> http://backend:8000/api/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts                 # Dev proxy /api -> http://localhost:8000
    ├── tailwind.config.js
    ├── postcss.config.js
    ├── index.html
    └── src/
        ├── main.tsx
        ├── App.tsx                    # React Router routes + AuthProvider
        ├── index.css                  # Tailwind directives
        ├── types/
        │   └── api.ts                 # TypeScript interfaces matching 02-api-contracts.md
        ├── api/
        │   ├── client.ts              # Typed fetch wrapper, Bearer token, standard error parser
        │   ├── auth.ts
        │   ├── accounts.ts
        │   ├── transfers.ts
        │   └── admin.ts
        ├── context/
        │   └── AuthContext.tsx        # User session state, login, logout, bootstrap via /auth/me
        ├── components/
        │   ├── Layout.tsx             # Clean top navbar, role-aware links, logout button
        │   ├── ProtectedRoute.tsx     # Redirects unauthenticated to /login; enforces role
        │   ├── StatusBadge.tsx        # active (green) / frozen (amber/red) badge
        │   ├── ErrorBanner.tsx        # Displays API error.message + field details
        │   ├── Pagination.tsx         # Page controls + total_count / total_pages
        │   ├── OpenAccountModal.tsx   # Create checking/savings/current account form
        │   ├── DepositWithdrawForm.tsx
        │   ├── TransactionTable.tsx
        │   └── FreezeActionModal.tsx  # Admin freeze/unfreeze reason modal
        └── pages/
            ├── LoginPage.tsx          # /login (US-01.2)
            ├── RegisterPage.tsx       # /register (US-01.1)
            ├── DashboardPage.tsx      # /dashboard (US-02.1, US-02.2)
            ├── AccountDetailPage.tsx  # /accounts/:accountId (US-02.3, US-03.*, US-05.1, US-05.2)
            ├── TransferPage.tsx       # /transfers (US-04.1, US-04.2)
            ├── AdminAccountsPage.tsx  # /admin (US-06.1, US-06.2, US-06.3)
            └── AdminAuditLogsPage.tsx # /admin/audit-logs (US-06.4)
```

---

## 2. Backend Layering Rules

1. **`api/v1/*` (Routers):**
   - Strictly synchronous `def` handlers for all SQLite-backed endpoints so FastAPI executes them in worker threads.
   - Parse request models/query params, inject `current_user` via `deps.py`, delegate to `services/*`, return Pydantic response models. No raw SQL in routers.
2. **`services/*` (Business Logic & Transaction Boundaries):**
   - Own all `BEGIN IMMEDIATE` transaction boundaries (`with db.write_transaction() as conn:`).
   - Enforce invariants (positive cents, non-negative balance, active account status, ownership, idempotency hash matching) and orchestrate repositories + `AuditService`.
3. **`repositories/*` (SQL Persistence):**
   - Pure parameterized SQL queries receiving an open `sqlite3.Connection`. Never call `commit()` or `rollback()` inside a repository method—transaction control belongs solely to the service layer.
4. **`core/money.py`:**
   - Single authoritative helper module:
     - `parse_usd_to_cents(raw: str | int | float | Decimal) -> int`
     - `format_cents_to_usd(cents: int) -> str` (e.g., `15025` -> `"150.25"`)

---

## 3. Frontend Architecture (`React + TypeScript + Tailwind CSS`)

### 3.1 Routing & Role Guards
| Path | Access | Page Component | Primary Capabilities |
| :--- | :--- | :--- | :--- |
| `/login` | Public (redirects logged-in user to `/dashboard` or `/admin`) | `LoginPage` | Email/password login (`US-01.2`) |
| `/register` | Public | `RegisterPage` | Customer registration with password complexity hints (`US-01.1`) |
| `/dashboard` | `customer` | `DashboardPage` | Account summary cards, open checking/savings/current modal (`US-02.1`, `US-02.2`) |
| `/accounts/:accountId` | `customer` | `AccountDetailPage` | Balance & status banner, Deposit/Withdraw tabs (disabled with clear message if `frozen`), paginated & filterable transaction history (`US-02.3`, `US-03.*`, `US-05.*`) |
| `/transfers` | `customer` | `TransferPage` | Select owned source account, destination (`own account` selector OR `account number` input), amount, description, stable `Idempotency-Key` per submission attempt (`US-04.1`, `US-04.2`) |
| `/admin` | `admin` | `AdminAccountsPage` | System-wide account table, status/type/search filters, Freeze/Unfreeze modals requiring reason (`US-06.1` – `US-06.3`) |
| `/admin/audit-logs` | `admin` | `AdminAuditLogsPage` | Paginated audit table with action, outcome, actor, target, and date-range filters (`US-06.4`) |
| `*` | Any | Redirect | Redirects to `/dashboard` (customer), `/admin` (admin), or `/login` (anonymous) |

### 3.2 Frontend Banking & UX Guardrails
1. **Idempotency Key Lifecycle in `TransferPage`:**
   - Generate a `crypto.randomUUID()` `idempotencyKey` when the user initiates a transfer submission, and **reuse that same key** if the user clicks "Retry" after a transient network error. Regenerate a new key only when the user edits transfer parameters or starts a new transfer after success.
2. **Exact Monetary Formatting:**
   - Display backend-returned `"balance"`, `"amount"`, and `"balance_after"` strings directly (prefixed with `$`, e.g., `$150.25`) without converting through JS `Number` for arithmetic.
3. **Token Lifecycle:**
   - Store `access_token` in `localStorage` (or `sessionStorage`), hydrate `AuthContext` via `GET /api/v1/auth/me` on mount, call `POST /api/v1/auth/logout` on logout click before clearing local token state, and automatically clear + redirect to `/login` on `401` responses.
4. **Clean Default Tailwind Design:**
   - Neutral slate/gray background (`bg-slate-50`), crisp white cards (`bg-white border border-slate-200 rounded-lg shadow-sm`), clear tabular numeric alignment (`tabular-nums`) for balances and ledger columns, and accessible status badges (`active` emerald, `frozen` rose/amber).
5. **Account Type Contracts, Selectors & Label Formatting (`checking`, `savings`, `current`):**
   - `frontend/src/types/api.ts`: Define `export type AccountType = "checking" | "savings" | "current";`.
   - `frontend/src/utils/format.ts`: Export a single shared helper `formatAccountTypeLabel(accountType: AccountType): string` using an explicit lookup map (`{ checking: "Checking", savings: "Savings", current: "Current" }`). Never use binary `accountType === "checking" ? "Checking" : "Savings"` ternaries in UI components (`DashboardPage`, `AccountDetailPage`, `TransferPage`, `AdminAccountsPage`), as binary ternaries mislabel `"current"` accounts as `"Savings"`.
   - `frontend/src/components/OpenAccountModal.tsx`: Account Type `<select>` must offer all three supported options:
     - `checking` → `"Checking Account"`
     - `savings` → `"Savings Account"`
     - `current` → `"Current Account"`
   - `frontend/src/pages/AdminAccountsPage.tsx`: Account Type filter `<select>` must offer:
     - `""` → `"All Types"`
     - `checking` → `"Checking"`
     - `savings` → `"Savings"`
     - `current` → `"Current"`
   - `frontend/src/pages/DashboardPage.tsx` & `frontend/src/pages/AccountDetailPage.tsx`: Display `account.nickname || "${formatAccountTypeLabel(account.account_type)} Account"` (using template string interpolation) as the card/header title so `"current"` accounts without a nickname render as `"Current Account"`.

---

## 4. Local Development & Testing Setup

### 4.1 Environment Variables (`backend/.env.example`)
```dotenv
APP_ENV=development
DATABASE_PATH=./banking.db
JWT_SECRET_KEY=<generate-32-plus-char-random-secret>
JWT_ACCESS_TOKEN_EXPIRE_SECONDS=3600
BCRYPT_ROUNDS=12
CORS_ORIGINS=http://localhost:5173
# Optional out-of-band admin bootstrap:
BOOTSTRAP_ADMIN_EMAIL=<optional-admin-email>
BOOTSTRAP_ADMIN_PASSWORD=<optional-admin-password>
BOOTSTRAP_ADMIN_NAME=System Administrator
```

### 4.2 Running Locally
- **Backend:**
  ```bash
  cd backend
  python -m venv .venv && source .venv/bin/activate
  pip install -e ".[dev]"
  cp .env.example .env   # set real JWT_SECRET_KEY
  python -m app.cli init-db
  python -m app.cli seed-admin
  uvicorn app.main:app --reload --port 8000
  ```
- **Frontend:**
  ```bash
  cd frontend
  npm install
  npm run dev   # Vite dev server on :5173 with /api proxy to :8000
  ```
- **Backend Automated Tests:**
  ```bash
  cd backend
  pytest -v
  ```
  - `tests/conftest.py` creates an isolated temporary SQLite database file per test (using `tmp_path` so WAL + multi-threaded concurrency tests work identically to production) and injects a test `JWT_SECRET_KEY` dynamically.

### 4.3 Running with Docker Compose (Primary Runtime)
- **`docker-compose.yml`** defines two services:
  - **`backend` (`./backend/Dockerfile`):**
    - Exposes `8000:8000`.
    - Mounts a persistent named volume (`banking_data:/data`) with `DATABASE_PATH=/data/banking.db`.
    - Reads `JWT_SECRET_KEY`, `CORS_ORIGINS` (including `http://localhost:3000` and `http://localhost:5173`), and optional `BOOTSTRAP_ADMIN_*` from environment variables (with safe dev defaults only in compose env / `.env`, never hardcoded in Python source).
    - Entrypoint runs `python -m app.cli init-db` and `python -m app.cli seed-admin` (if bootstrap admin env vars are set) before starting `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
    - Includes a Docker `healthcheck` polling `GET /api/v1/health`.
  - **`frontend` (`./frontend/Dockerfile`):**
    - Multi-stage build (`node:20-alpine` runs `npm ci && npm run build`, served by `nginx:alpine`).
    - Exposes `3000:80` so the app is reachable at `http://localhost:3000`.
    - `frontend/nginx.conf` proxies `/api/` to `http://backend:8000/api/` (passing `Host`, `X-Real-IP`, `Authorization`, and `Idempotency-Key` headers) and falls back to `/index.html` for React Router client routes.
    - `depends_on: backend: condition: service_healthy`.
- **Commands:**
  ```bash
  docker compose up --build
  ```
