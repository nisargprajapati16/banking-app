# Banking Application MVP — Product Requirements Overview

## 1. Overview & MVP Scope
This document suite defines the business requirements, domain rules, and testable Acceptance Criteria for the **Banking Application MVP**.

The MVP enables individual banking customers to register, authenticate, open `checking` and `savings` accounts, deposit and withdraw funds, execute atomic internal transfers to other accounts, and review paginated transaction histories. Administrative users (`admin` role) can inspect all customer accounts, freeze or unfreeze accounts for compliance or fraud prevention, and audit all security- and ledger-relevant events. All unauthenticated and authenticated web views also support switching between Light and Dark appearance themes persisted locally per browser/device.

### Out of Scope for MVP
- Multi-currency accounts and foreign exchange (MVP operates in a single currency: **USD**).
- External wire / ACH / card network integrations.
- Interest accrual, scheduled recurring transfers, overdraft lines of credit, and fee schedules.
- Self-service password reset via email/SMS or multi-factor authentication (MFA).
- Self-service editing of Date of Birth (DOB) after initial registration (requires formal KYC re-verification outside MVP).
- Server-side/cross-device theme synchronization or custom multi-palette branding themes (only client-side `Light` and `Dark` modes are supported).

---

## 2. Actors & Roles

| Actor | Role Identifier | Description |
| :--- | :--- | :--- |
| **Unauthenticated Visitor** | `anonymous` | A user without a valid session credential; may only register or log in. |
| **Customer** | `customer` | An authenticated end user who owns bank accounts, performs deposits, withdrawals, and transfers, and views their own transaction history. |
| **Administrator** | `admin` | An authenticated privileged operator who oversees all customer accounts, freezes/unfreezes accounts, and inspects system-wide audit logs. |
| **System** | `system` | Automated enforcement of monetary invariants, atomic ledger posting, idempotency, concurrency guards, and immutable audit logging. |

---

## 3. Domain Glossary

- **Account:** A customer-owned financial container of type `checking` or `savings` with a unique human-readable account number, a monetary balance, and a lifecycle status (`active` or `frozen`).
- **Monetary Amount:** A USD value represented with at most **2 decimal places** (exact cent precision, e.g., `100.50` = `10050` cents). Floating-point rounding drift is strictly prohibited.
- **Ledger Transaction:** An immutable record of a balance-affecting operation (`deposit`, `withdrawal`, `transfer_out`, `transfer_in`) tied to an account, recording the amount and resulting balance snapshot.
- **Internal Transfer:** An atomic movement of funds from a source account to a distinct destination account within the banking system.
- **Idempotency Key:** A client-supplied unique token accompanying a transfer request so that network retries return the original outcome without executing a duplicate debit/credit.
- **Frozen Account:** An account placed into `frozen` status by an administrator; all balance-mutating operations (deposits, withdrawals, incoming/outgoing transfers) are blocked while read access remains permitted.
- **Date of Birth (DOB):** A customer's calendar birth date represented as an ISO 8601 calendar date (`YYYY-MM-DD`, without time-of-day or timezone offset), collected during self-service registration for identity verification and banking age eligibility (minimum 18 years old). Treated as Personally Identifiable Information (PII).
- **Audit Log Entry:** An append-only, immutable record capturing who performed or attempted a sensitive action, what target entity was affected, the outcome (`success` or `failure`), timestamp, and contextual metadata.
- **Appearance Theme:** A client-side visual presentation mode (`Light` or `Dark`) selected by the user or detected from the browser/operating system preference, persisted locally per browser/device without affecting banking invariants or server-side account state.

---

## 4. Core Banking Invariants (Mandatory Across All Modules)

1. **No Negative Balances:** An account balance must never drop below `0.00`. Any withdrawal or transfer exceeding the available balance must be rejected before mutating state.
2. **Exact Monetary Precision (2 Decimal Places / Cents):** All monetary amounts must be strictly positive (`> 0.00`), finite, and have at most 2 decimal places (`0.01` minimum unit). Amounts with 3+ decimal places (e.g., `10.125`), zero (`0.00`), negative values (`-5.00`), or non-numeric values must be rejected.
3. **Atomicity & Conservation of Funds:** Every internal transfer must execute as an indivisible all-or-nothing operation. Either both the source debit and destination credit (plus their ledger records) succeed together, or neither takes effect.
4. **Idempotent Transfers:** Repeating a transfer request with the same Idempotency Key and identical payload must never double-debit or double-credit; it must return the original transfer outcome. Reusing an Idempotency Key with mismatched parameters must be rejected as a conflict.
5. **Concurrency & Double-Spend Protection:** Concurrent withdrawals or transfers from the same account must be serialized/guarded at the business-state boundary so that simultaneous requests cannot read a stale balance and overdraw the account.
6. **Strict Authorization, Ownership & PII Isolation:**
   - Unauthenticated requests to protected capabilities must be rejected.
   - Customers may only view, deposit into, withdraw from, transfer *from*, and inspect transactions of accounts they own.
   - Only `admin` users may access administrative endpoints/capabilities (all-account overview, freeze/unfreeze, audit log inspection).
   - User PII (such as Date of Birth) is accessible only to the owning authenticated user (and authorized `admin` operators where user inspection exists) and must never be disclosed to other customers or unauthenticated callers.
7. **Frozen Account Enforcement:** Any balance-changing operation (deposit, withdrawal, transfer as source, or transfer as destination) involving a `frozen` account must be rejected.
8. **Immutable Ledger & Audit Trail:** Ledger transactions and audit log entries are append-only; they must never be edited or deleted once recorded.

---

## 5. Module & Story Map

| Module | File | User Stories |
| :--- | :--- | :--- |
| **01. Auth & Users** | [01-auth-and-users.md](./01-auth-and-users.md) | `US-01.1` Customer Registration<br>`US-01.2` User Login & Credential Verification<br>`US-01.3` View Authenticated User Profile<br>`US-01.4` Logout & Role Boundary Enforcement |
| **02. Accounts** | [02-accounts.md](./02-accounts.md) | `US-02.1` Open a New Bank Account<br>`US-02.2` List Owned Bank Accounts<br>`US-02.3` View Single Account Details & Balance |
| **03. Deposits & Withdrawals** | [03-deposits-and-withdrawals.md](./03-deposits-and-withdrawals.md) | `US-03.1` Deposit Funds into an Active Account<br>`US-03.2` Withdraw Funds from an Active Account |
| **04. Transfers** | [04-transfers.md](./04-transfers.md) | `US-04.1` Internal Account-to-Account Transfer<br>`US-04.2` Idempotent Transfer Execution<br>`US-04.3` Concurrent Transfer & Double-Spend Protection |
| **05. Transactions & Audit** | [05-transactions-and-audit.md](./05-transactions-and-audit.md) | `US-05.1` View Paginated Account Transaction History<br>`US-05.2` Filter Transactions by Type and Date Range<br>`US-05.3` Immutable Audit Log Recording |
| **06. Admin Controls** | [06-admin-controls.md](./06-admin-controls.md) | `US-06.1` Admin Customer & Account Overview<br>`US-06.2` Admin Freeze Account<br>`US-06.3` Admin Unfreeze Account<br>`US-06.4` Admin Audit Log Inspection |
| **07. UI Appearance & Theming** | [07-ui-appearance-and-theming.md](./07-ui-appearance-and-theming.md) | `US-07.1` Dark and Light Theme Support |

---

## 6. Recommended Build & Dependency Order

Implementation and verification should proceed incrementally in the following dependency order:

1. **Phase 1 — Foundation (`01-auth-and-users` + `US-05.3` Audit Foundation):**
   - `US-01.1` → `US-01.2` → `US-01.3` → `US-01.4` → `US-05.3`
   - Establishes identity, roles (`customer`, `admin`), authentication boundaries, and audit recording.
2. **Phase 2 — Account Lifecycle (`02-accounts`):**
   - `US-02.1` → `US-02.2` → `US-02.3`
   - Enables customers to open `checking`/`savings` accounts and view balances under ownership isolation.
3. **Phase 3 — Single-Account Money Movement (`03-deposits-and-withdrawals`):**
   - `US-03.1` → `US-03.2`
   - Enforces positive 2-decimal amounts, non-negative balance invariants, concurrency protection on withdrawals, and frozen-account guards.
4. **Phase 4 — Atomic & Idempotent Transfers (`04-transfers`):**
   - `US-04.1` → `US-04.2` → `US-04.3`
   - Adds cross-account transfers with all-or-nothing atomicity, idempotency key handling, and double-spend protection.
5. **Phase 5 — History & Reporting (`05-transactions-and-audit`):**
   - `US-05.1` → `US-05.2`
   - Exposes paginated, filterable, read-only transaction history for account owners.
6. **Phase 6 — Administration & Oversight (`06-admin-controls`):**
   - `US-06.1` → `US-06.2` → `US-06.3` → `US-06.4`
   - Enables admins to view all accounts, freeze/unfreeze accounts, and inspect audit logs.
7. **Phase 7 — UI Appearance & Theming (`07-ui-appearance-and-theming`):**
   - `US-07.1`
   - Adds client-side Light and Dark theme detection, toggling, browser persistence, keyboard accessibility, and consistent readability across all unauthenticated and authenticated banking views.
