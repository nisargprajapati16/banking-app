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
        ├── utils/
        │   ├── format.ts              # Currency & UTC date/time formatting helpers
        │   └── dob.ts                 # UTC DOB bounds & client-side validation matching backend rules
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
        │   ├── OpenAccountModal.tsx   # Create checking/savings account form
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
5. **User Date of Birth (`date_of_birth`) Backend Alignment:**
   - `db/schema.sql` & `db/connection.py`: Define `users.date_of_birth TEXT NULL CHECK (...)` in `schema.sql` and run idempotent `PRAGMA table_info(users)` -> `ALTER TABLE users ADD COLUMN date_of_birth ...` inside `DatabaseManager.init_db()`.
   - `schemas/auth.py`: Add `validate_date_of_birth(...)` helper (strict `YYYY-MM-DD`, valid calendar date, non-future UTC, `>= 18` years with Feb 29 -> Mar 1 rule, `>= max(1900-01-01, today_utc - 120y)`); add required `date_of_birth: str` to `RegisterRequest` and `date_of_birth: str | None` to `UserResponse`.
   - `repositories/user_repo.py` & `repositories/session_repo.py`: Include `date_of_birth` in `create_user(..., date_of_birth: str | None = None)`, `get_by_id`, `get_by_email`, and `get_session_with_user`.
   - `services/auth_service.py` & `api/v1/auth.py`: Add `date_of_birth: str | None` to `AuthenticatedUser`, map it in `_row_to_user_response` and `GET /api/v1/auth/me`, pass `req.date_of_birth` in `register_customer`, pass `date_of_birth=None` in `seed_admin`, and ensure `user_registered` audit metadata excludes `date_of_birth`.

---

## 3. Frontend Architecture (`React + TypeScript + Tailwind CSS`)

### 3.1 Routing & Role Guards
| Path | Access | Page Component | Primary Capabilities |
| :--- | :--- | :--- | :--- |
| `/login` | Public (redirects logged-in user to `/dashboard` or `/admin`) | `LoginPage` | Email/password login (`US-01.2`) |
| `/register` | Public | `RegisterPage` | Customer registration with full name, email, Date of Birth (`<input type="date">`), and password complexity/age eligibility hints (`US-01.1`) |
| `/dashboard` | `customer` | `DashboardPage` | Read-only customer profile summary (including stored DOB or `"Not provided"`), account summary cards, open checking/savings modal (`US-01.3`, `US-02.1`, `US-02.2`) |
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

### 3.3 Sign-Up Date of Birth (`RegisterPage`), Types & Profile Display (`US-01.1`, `US-01.3`)
1. **TypeScript Contracts (`frontend/src/types/api.ts`):**
   - `User`:
     ```ts
     export interface User {
       id: string;
       full_name: string;
       email: string;
       date_of_birth: string | null;
       role: UserRole;
       created_at: string;
     }
     ```
   - `RegisterRequest`:
     ```ts
     export interface RegisterRequest {
       full_name: string;
       email: string;
       date_of_birth: string;
       password: string;
     }
     ```
2. **UTC Date-of-Birth Helper (`frontend/src/utils/dob.ts`):**
   - Pure, unit-testable functions accepting an optional `now: Date = new Date()` parameter for deterministic tests:
     - `getUtcTodayDateString(now?: Date): string` -> returns current UTC calendar date `"YYYY-MM-DD"`.
     - `getDobBounds(now?: Date): { minDob: string; maxDob: string; todayUtc: string }`:
       - `minDob`: `max("1900-01-01", todayUtc - 120 years)` (mapping Feb 29 -> Mar 1 if `year - 120` is non-leap).
       - `maxDob`: latest 18+ eligible DOB relative to `todayUtc` (e.g., on `2026-03-01` -> `"2008-03-01"`; on `2026-02-28` -> `"2008-02-28"`).
     - `validateDateOfBirth(value: string, now?: Date): string | null`: mirrors backend check order identically and returns `null` if valid or a human-readable error message:
       1. Blank/whitespace -> `"Date of birth is required."`
       2. Not strict `YYYY-MM-DD` or impossible calendar date (verify round-trip `year`/`month`/`day` on UTC `Date` so JS does not silently roll `"2020-02-30"` to March!) -> `"Date of birth must be a valid calendar date in YYYY-MM-DD format."`
       3. Future date (`value > todayUtc`) -> `"Date of birth cannot be in the future."`
       4. Under 18 on `todayUtc` (computing 18th birthday with Feb 29 -> Mar 1 in non-leap years) -> `"Registrants must be at least 18 years old."`
       5. Earlier than `minDob` (`< 1900-01-01` or `> 120` years ago) -> `"Date of birth is outside the acceptable range (must be on or after 1900-01-01 and within the last 120 years)."`
3. **Register Form (`frontend/src/pages/RegisterPage.tsx`):**
   - Place the **Date of Birth** field between Email Address and Password:
     - `<label htmlFor="reg-dob">Date of Birth</label>`
     - `<input id="reg-dob" name="date_of_birth" type="date" autoComplete="bday" required min={minDob} max={maxDob} value={dateOfBirth} onChange={...} aria-invalid={Boolean(dobError)} aria-describedby={dobError ? "reg-dob-error reg-dob-help" : "reg-dob-help"} />`
     - Helper text (`id="reg-dob-help"`): `"You must be at least 18 years old to register."`
     - Inline field error (`id="reg-dob-error"`, `role="alert"`, rose-600 text) rendered directly beneath the DOB input whenever client-side DOB validation fails OR the backend returns a `422` `ApiClientError` whose `details` contain `field === "date_of_birth"`.
   - Add `noValidate` on `<form onSubmit={handleSubmit} noValidate>` while keeping semantic `required`, `min`, and `max` attributes on the `<input type="date">` so browser date pickers enforce visual bounds AND submitting invalid/empty/underage/future values deterministically triggers inline + `<ErrorBanner>` validation messages rather than inconsistent native browser popups.
   - Submit `{ full_name: trimmedName, email: trimmedEmail, date_of_birth: dateOfBirth, password }` via `register(...)` from `AuthContext`.
4. **Profile Display & PII Hygiene (`DashboardPage.tsx` & `Layout.tsx`):**
   - `Layout.tsx`: Keep the global header minimal (`full_name`, `email`, `role`, `Logout`) — do **not** display `date_of_birth` in the persistent top navbar.
   - `DashboardPage.tsx`: Render a compact, read-only customer profile summary card/row sourced from `useAuth().user` displaying Full Name, Email, and Date of Birth (`user.date_of_birth ?? "Not provided"`), clearly reflecting the authenticated user's persisted DOB (`US-01.3 AC-1`) while gracefully rendering legacy/migrated accounts with `date_of_birth: null` (`US-01.3 AC-2`).
   - No customer view ever displays another customer's DOB (`US-01.3 AC-5`), and no edit-DOB control is exposed in MVP.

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
