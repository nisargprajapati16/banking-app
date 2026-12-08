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
    ├── tailwind.config.js             # Enables darkMode: 'class' for Light/Dark theming
    ├── postcss.config.js
    ├── index.html                     # Inline anti-FOUC theme boot script + dark-aware <body>
    └── src/
        ├── main.tsx
        ├── App.tsx                    # ThemeProvider -> AuthProvider -> React Router routes
        ├── index.css                  # Tailwind directives + html/html.dark color-scheme base
        ├── types/
        │   └── api.ts                 # TypeScript interfaces matching 02-api-contracts.md
        ├── utils/
        │   ├── format.ts              # Currency & UTC date/time formatting helpers
        │   ├── dob.ts                 # UTC DOB bounds & client-side validation matching backend rules
        │   └── theme.ts               # Safe theme storage, OS preference detection & DOM sync
        ├── api/
        │   ├── client.ts              # Typed fetch wrapper, Bearer token, standard error parser
        │   ├── auth.ts
        │   ├── accounts.ts
        │   ├── transfers.ts
        │   └── admin.ts
        ├── context/
        │   ├── AuthContext.tsx        # User session state, login, logout, bootstrap via /auth/me
        │   └── ThemeContext.tsx       # App-wide Light/Dark theme state & deterministic toggle
        ├── components/
        │   ├── Layout.tsx             # Clean top navbar, ThemeToggle, role-aware links, logout button
        │   ├── ThemeToggle.tsx        # Accessible Light/Dark mode button (data-testid="theme-toggle")
        │   ├── ProtectedRoute.tsx     # Redirects unauthenticated to /login; enforces role
        │   ├── StatusBadge.tsx        # active (emerald) / frozen (rose) badge (light & dark)
        │   ├── ErrorBanner.tsx        # Displays API error.message + field details (light & dark)
        │   ├── Pagination.tsx         # Page controls + total_count / total_pages
        │   ├── OpenAccountModal.tsx   # Create checking/savings account form
        │   ├── DepositWithdrawForm.tsx
        │   ├── TransactionTable.tsx
        │   └── FreezeActionModal.tsx  # Admin freeze/unfreeze reason modal
        └── pages/
            ├── LoginPage.tsx          # /login (US-01.2, includes ThemeToggle)
            ├── RegisterPage.tsx       # /register (US-01.1, includes ThemeToggle)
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
4. **Clean Default Tailwind Design (Light & Dark Modes):**
   - Neutral slate canvas (`bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100`), crisp cards (`bg-white border-slate-200 dark:bg-slate-900 dark:border-slate-800 rounded-lg shadow-sm`), clear tabular numeric alignment (`tabular-nums`) for balances and ledger columns, and accessible high-contrast status badges (`active` emerald, `frozen` rose) across both themes (detailed in Section 3.4).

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

### 3.4 Dark & Light Theme Architecture (`US-07.1`)

#### 3.4.1 Backend Impact Assessment (Zero Backend Changes)
- **No backend changes are required.** Appearance theming is strictly a client-side browser/device presentation preference:
  - [01-database-schema.md](./01-database-schema.md): Unchanged (no theme column added to `users` or any table).
  - [02-api-contracts.md](./02-api-contracts.md): Unchanged (no new endpoints or request/response fields).
  - [03-security-and-concurrency.md](./03-security-and-concurrency.md): Unchanged (JWT/session revocation, RBAC, ownership checks, PII isolation, `BEGIN IMMEDIATE` serialization, idempotency, and audit logging remain untouched).

#### 3.4.2 Tailwind Configuration & Base Styles
1. **`frontend/tailwind.config.js`:**
   - Enable class-based dark mode explicitly:
     ```js
     /** @type {import('tailwindcss').Config} */
     export default {
       darkMode: 'class',
       content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
       theme: {
         extend: {},
       },
       plugins: [],
     };
     ```
2. **`frontend/src/index.css`:**
   - Declare native `color-scheme` rules inside `@layer base` so browser-rendered widgets—`<input type="date">` calendars (`RegisterPage`, `AccountDetailPage`, `AdminAuditLogsPage`), `<select>` popups, and scrollbars—automatically match the active theme:
     ```css
     @tailwind base;
     @tailwind components;
     @tailwind utilities;

     @layer base {
       html {
         color-scheme: light;
       }

       html.dark {
         color-scheme: dark;
       }
     }
     ```

#### 3.4.3 Anti-FOUC Pre-Paint Initialization (`frontend/index.html`)
- Place a self-contained, synchronous inline `<script>` inside `<head>` **before** stylesheets/body paint so Dark Mode renders immediately on reload or OS-dark first load without Flash of Unstyled Content (`AC-3`, `AC-4`, `AC-6`).
- Security & resilience rules:
  - Zero user-supplied HTML, zero `innerHTML`, zero `eval`.
  - Isolate `localStorage.getItem('banking_theme')` and `window.matchMedia('(prefers-color-scheme: dark)')` in **separate** `try/catch` blocks so a `SecurityError` from blocked `localStorage` (`AC-10`) still allows OS preference detection to work cleanly, and any unsupported stored value (e.g., `"sepia"`, `""`, malformed text) is ignored (`AC-9`).
  - Update `<body>` default classes to include dark mode tokens:
    ```html
    <!doctype html>
    <html lang="en">
      <head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>Apex Bank — Digital Banking Portal</title>
        <script>
          (function () {
            var stored = null;
            try {
              stored = window.localStorage.getItem("banking_theme");
            } catch (e) {
              stored = null;
            }
            var prefersDark = false;
            try {
              prefersDark = Boolean(
                window.matchMedia &&
                  window.matchMedia("(prefers-color-scheme: dark)").matches
              );
            } catch (e) {
              prefersDark = false;
            }
            var theme =
              stored === "light" || stored === "dark"
                ? stored
                : prefersDark
                  ? "dark"
                  : "light";
            var root = document.documentElement;
            root.classList.toggle("dark", theme === "dark");
            root.dataset.theme = theme;
            root.style.colorScheme = theme;
          })();
        </script>
      </head>
      <body class="bg-slate-50 text-slate-900 antialiased dark:bg-slate-950 dark:text-slate-100">
        <div id="root"></div>
        <script type="module" src="/src/main.tsx"></script>
      </body>
    </html>
    ```

#### 3.4.4 Theme Utility Module (`frontend/src/utils/theme.ts`)
Pure, unit-testable helper module implementing exact resolution precedence and safe browser API access:
- **Types & Constants:**
  - `export type Theme = "light" | "dark";`
  - `export const THEME_STORAGE_KEY = "banking_theme";`
- **Functions:**
  1. `isValidTheme(value: unknown): value is Theme` — returns `value === "light" || value === "dark"`. Rejects `""`, `"sepia"`, `"DARK"`, `"system"`, malformed JSON, `null`, and `undefined` (`AC-9`).
  2. `readStoredTheme(): Theme | null` — wraps `window.localStorage.getItem(THEME_STORAGE_KEY)` in `try/catch`; returns the string only if `isValidTheme(raw)`, else `null` (`AC-9`, `AC-10`).
  3. `writeStoredTheme(theme: Theme): void` — wraps `window.localStorage.setItem(THEME_STORAGE_KEY, theme)` in `try/catch`; silently absorbs `SecurityError`, `QuotaExceededError`, or unavailable storage without throwing (`AC-10`).
  4. `getSystemPreferredTheme(): Theme` — wraps `Boolean(window.matchMedia?.("(prefers-color-scheme: dark)")?.matches)` in `try/catch`; returns `"dark"` if `true`, else `"light"` (`AC-4`, `AC-5`).
  5. `resolveInitialTheme(): Theme` — enforces strict BA precedence: `return readStoredTheme() ?? getSystemPreferredTheme();` (valid saved preference > OS preference > `"light"` default; satisfies `AC-4`, `AC-5`, `AC-6`, `AC-9`).
  6. `applyThemeToDocument(theme: Theme): void` — guards `typeof document !== "undefined"`, then synchronously updates:
     - `document.documentElement.classList.toggle("dark", theme === "dark");`
     - `document.documentElement.dataset.theme = theme;`
     - `document.documentElement.style.colorScheme = theme;`

#### 3.4.5 Theme Context, Deterministic Toggle & Session Isolation (`frontend/src/context/ThemeContext.tsx`, `frontend/src/App.tsx`)
1. **Context Contract (`ThemeContext.tsx`):**
   ```ts
   export interface ThemeContextValue {
     theme: Theme;
     setTheme: (next: Theme) => void;
     toggleTheme: () => void;
   }
   ```
   - Initialize React state lazily via `useState<Theme>(() => resolveInitialTheme())`.
   - Maintain a synchronous ref (`const themeRef = useRef<Theme>(theme); themeRef.current = theme;`) so rapid consecutive `toggleTheme()` invocations (even within the same event loop tick or React 18 batch) read the latest committed/pending theme rather than a stale render closure, keeping visual DOM classes, `localStorage['banking_theme']`, React state, and button `aria-label`/`aria-pressed` deterministically synchronized for both odd and even toggle counts (`AC-12`):
     - `setTheme(next)`: updates `themeRef.current = next`, calls `applyThemeToDocument(next)`, calls `writeStoredTheme(next)`, and calls `setThemeState(next)`.
     - `toggleTheme()`: computes `const next: Theme = themeRef.current === "dark" ? "light" : "dark";` and delegates to `setTheme(next)`.
   - Run `useEffect(() => { applyThemeToDocument(theme); }, [theme]);` to guarantee initial mount parity.
   - **OS Override Rule (`AC-6`):** Do **not** override an explicitly saved user preference on OS theme change events; if a `matchMedia` `"change"` listener is registered at all, it must early-return whenever `readStoredTheme() !== null`.
   - Export `useTheme(): ThemeContextValue` throwing a descriptive error if called outside `ThemeProvider`.
2. **Provider Nesting & Session Isolation (`App.tsx` & `api/client.ts`):**
   - Wrap `<ThemeProvider>` as the **outermost** provider in `frontend/src/App.tsx`:
     ```tsx
     <ThemeProvider>
       <AuthProvider>
         <BrowserRouter>
           <Routes>...</Routes>
         </BrowserRouter>
       </AuthProvider>
     </ThemeProvider>
     ```
   - `frontend/src/api/client.ts` stores auth tokens under `banking_access_token` and removes only that key via `localStorage.removeItem(TOKEN_STORAGE_KEY)` in `clearStoredToken()` (never `localStorage.clear()`). Consequently, login, logout, `401` forced logout, and switching between Customer and Admin accounts never reset, corrupt, or clear `banking_theme`, and theme state never exposes or retains protected auth credentials (`AC-11`).

#### 3.4.6 Accessible Theme Toggle Control (`frontend/src/components/ThemeToggle.tsx`) & Placement
1. **Component Contract (`ThemeToggle.tsx`):**
   - Props: `{ className?: string }` (optional layout spacing override).
   - Native `<button type="button">` element (guarantees built-in `Tab` focusability and `Enter`/`Space` keyboard activation per `AC-7`).
   - Required attributes:
     - `data-testid="theme-toggle"` (stable QA/E2E hook)
     - `aria-pressed={theme === "dark"}`
     - `aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}`
     - `title={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}`
   - Visual content: Crisp inline SVG icon (`aria-hidden="true"`, Sun icon in Dark mode / Moon icon in Light mode) paired with a short visible text label (`"Light"` when Dark is active, `"Dark"` when Light is active) so sighted and assistive-technology users immediately understand the action.
   - Styling: High-contrast border/surface and explicit keyboard focus ring in both modes:
     - `inline-flex items-center gap-1.5 rounded-md border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-900 focus-visible:ring-offset-2 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700 dark:focus-visible:ring-slate-100 dark:focus-visible:ring-offset-slate-900`
2. **Universal Placement (`AC-1`, `AC-2`):**
   - **Authenticated Views (`Layout.tsx`):** Render `<ThemeToggle />` in the right-side header action group (visible for both `customer` and `admin` roles across `/dashboard`, `/accounts/:accountId`, `/transfers`, `/admin`, and `/admin/audit-logs`), positioned alongside user info, role pill, and the `Logout` button so it remains accessible on both mobile and desktop viewports.
   - **Unauthenticated Views (`LoginPage.tsx` & `RegisterPage.tsx`):** Wrap each auth page in a `flex min-h-screen flex-col bg-slate-50 dark:bg-slate-950` container with a dedicated top bar `<header className="flex justify-end px-4 pt-4 sm:px-6"><ThemeToggle /></header>` above the centered `<div className="flex flex-1 items-center justify-center px-4 py-8">` auth card. Using a top flex bar guarantees the toggle never overlaps the card on short or narrow viewports.

#### 3.4.7 Full-App Dark Mode Styling Token Map & File-by-File Checklist (`AC-8`)
Apply coherent `dark:` Tailwind utility classes consistently across the entire SPA using this standardized Slate palette (ensuring WCAG AA legibility for text, balances, badges, inputs, and dialogs in both modes):

| UI Surface / Element | Light Mode Classes | Dark Mode Classes |
| :--- | :--- | :--- |
| **Page Canvas / Root** | `bg-slate-50 text-slate-900` | `dark:bg-slate-950 dark:text-slate-100` |
| **Top Navbar / Cards / Modals** | `border-slate-200 bg-white` | `dark:border-slate-800 dark:bg-slate-900` |
| **Modal Backdrop** | `bg-slate-900/50` | `dark:bg-black/70` |
| **Inset Panels / Code / `<pre>` / Segmented Track** | `bg-slate-50` or `bg-slate-100` | `dark:bg-slate-800/60` or `dark:bg-slate-800` |
| **Borders & Dividers** | `border-slate-200` / `divide-slate-200` | `dark:border-slate-800` / `dark:divide-slate-800` |
| **Primary Headings / Balances** | `text-slate-900` | `dark:text-slate-100` |
| **Secondary Text / Labels** | `text-slate-700` / `text-slate-600` | `dark:text-slate-300` / `dark:text-slate-400` |
| **Muted / Helper / Timestamps** | `text-slate-500` / `text-slate-400` | `dark:text-slate-400` / `dark:text-slate-500` |
| **Inputs / Selects / Textareas** | `border-slate-300 bg-white text-slate-900 placeholder:text-slate-400 focus:border-slate-900 focus:ring-slate-900` | `dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:border-slate-300 dark:focus:ring-slate-300` |
| **Disabled Inputs** | `disabled:bg-slate-100 disabled:text-slate-500` | `dark:disabled:bg-slate-800 dark:disabled:text-slate-500` |
| **Primary Buttons / Active Nav / Brand Mark** | `bg-slate-900 text-white hover:bg-slate-800` | `dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white` |
| **Secondary / Outline Buttons** | `border-slate-300 bg-white text-slate-700 hover:bg-slate-50` | `dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700` |
| **Table Header / Row Hover** | `bg-slate-50 text-slate-500` / `hover:bg-slate-50/70` | `dark:bg-slate-800/70 dark:text-slate-400` / `dark:hover:bg-slate-800/50` |
| **Active / Success / Deposit Badge** | `border-emerald-200 bg-emerald-50 text-emerald-700` | `dark:border-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300` |
| **Frozen / Failure / Withdrawal Badge** | `border-rose-200 bg-rose-50 text-rose-700` | `dark:border-rose-800 dark:bg-rose-950/60 dark:text-rose-300` |
| **Transfer In / Transfer Out Badges** | `sky-50/700` / `amber-50/800` | `dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300` / `dark:border-amber-800 dark:bg-amber-950/60 dark:text-amber-300` |
| **Credit Amount (`+`)** | `text-emerald-700` | `dark:text-emerald-400` |
| **ErrorBanner / Field Error** | `border-rose-200 bg-rose-50 text-rose-900` / `text-rose-600` | `dark:border-rose-800/80 dark:bg-rose-950/50 dark:text-rose-200` / `dark:text-rose-400` |
| **Success Banner / Receipt** | `border-emerald-200 bg-emerald-50 text-emerald-900` | `dark:border-emerald-800/80 dark:bg-emerald-950/50 dark:text-emerald-200` |
| **Warning / Frozen / Safe Retry Banner** | `border-amber-200 bg-amber-50 text-amber-900` | `dark:border-amber-800/80 dark:bg-amber-950/50 dark:text-amber-200` |

**Complete Frontend File Update Checklist (Every Existing Component & Page):**
- **Config & Shell:**
  - `frontend/tailwind.config.js` — add `darkMode: 'class'`.
  - `frontend/index.html` — add anti-FOUC `<script>` in `<head>` and dark `<body>` classes.
  - `frontend/src/index.css` — add `@layer base` `color-scheme` rules.
  - `frontend/src/App.tsx` — wrap `AuthProvider` with `ThemeProvider`; style `FallbackRedirect` loading screen (`dark:bg-slate-950 dark:text-slate-400`).
- **New Theme Modules:**
  - `frontend/src/utils/theme.ts` — pure theme validation, safe storage, OS detection, DOM sync.
  - `frontend/src/context/ThemeContext.tsx` — `ThemeProvider` & `useTheme`.
  - `frontend/src/components/ThemeToggle.tsx` — accessible toggle button (`data-testid="theme-toggle"`).
- **Shared Components:**
  - `frontend/src/components/Layout.tsx` — mount `<ThemeToggle />` in navbar; apply dark styles to header, brand mark, nav links, user info, customer/admin role pills, and logout button.
  - `frontend/src/components/ProtectedRoute.tsx` — dark styles for `"Verifying session..."` full-screen loading view.
  - `frontend/src/components/ErrorBanner.tsx` — dark rose surface, heading, error code pill, detail list, and dismiss button.
  - `frontend/src/components/StatusBadge.tsx` — dark emerald (`active`) and dark rose (`frozen`) pill + indicator dot colors.
  - `frontend/src/components/Pagination.tsx` — dark border, summary counters, and Previous/Next buttons.
  - `frontend/src/components/OpenAccountModal.tsx` — dark backdrop, dialog card, close button, select/input controls, helper text, and footer actions.
  - `frontend/src/components/FreezeActionModal.tsx` — dark backdrop, dialog card, account summary inset box, reason textarea, and Confirm Freeze/Unfreeze actions.
  - `frontend/src/components/DepositWithdrawForm.tsx` — dark card, segmented Deposit/Withdraw toggle, frozen account amber warning banner, emerald success banner, `$` prefix & disabled inputs, and submit button.
  - `frontend/src/components/TransactionTable.tsx` — dark empty state, table header/body/dividers/row hover, all 4 transaction type badges (`deposit`, `withdrawal`, `transfer_in`, `transfer_out`), counterparty monospace text, credit (`dark:text-emerald-400`) & debit/balance columns.
- **Pages (Unauthenticated & Authenticated):**
  - `frontend/src/pages/LoginPage.tsx` — top-right `<ThemeToggle />`, dark canvas, brand mark, registration success banner, card, inputs, primary submit button, and register link.
  - `frontend/src/pages/RegisterPage.tsx` — top-right `<ThemeToggle />`, dark canvas, brand mark, card, inputs (including `<input type="date">` DOB field with dark validation error/helper text), submit button, and sign-in link.
  - `frontend/src/pages/DashboardPage.tsx` — dark headings, Profile Details card (including DOB), loading skeleton cards, empty-state dashed card, account cards, monetary balances, and action buttons/links.
  - `frontend/src/pages/AccountDetailPage.tsx` — dark navigation links, loading skeleton, account summary card, account-type chip, balance display, filter form (`<select>` + `<input type="date">` controls + buttons), and transaction card wrapper.
  - `frontend/src/pages/TransferPage.tsx` — dark headings, Transfer Completed emerald receipt card (including `Idempotent Replay` pill), Safe Retry amber banner, loading skeleton, empty-state card, form inputs/selects, destination mode toggle buttons, frozen warning text, and active Idempotency-Key inset box.
  - `frontend/src/pages/AdminAccountsPage.tsx` — dark headings, filter bar, loading/empty states, accounts table, monospace account numbers, balances, and Freeze/Unfreeze action buttons.
  - `frontend/src/pages/AdminAuditLogsPage.tsx` — dark headings, multi-filter bar (selects, UUID inputs, `<input type="date">` fields), loading/empty states, audit log table, `success`/`failure` outcome pills, actor/target cells, and monospace `<pre>` JSON metadata blocks.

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
