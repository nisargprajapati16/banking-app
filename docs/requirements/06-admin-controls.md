# Module 06: Administrative Controls

## Module Scope
Covers privileged administrative operations: viewing all customer accounts across the platform, freezing and unfreezing accounts, and inspecting immutable system audit logs. All capabilities in this module require the `admin` role.

---

## US-06.1: Admin Customer & Account Overview
**User Story:**  
As an administrator, I want to view a paginated list of all customer accounts across the system (with optional filters), so that I can monitor account statuses, balances, and customer holdings.

### Business Rules & Constraints
- Strictly restricted to authenticated users with role `admin`. Any `customer` or unauthenticated caller must be rejected.
- Returns account ID, account number, account type (`checking`, `savings`, or `current`), status (`active` or `frozen`), balance (2 decimal places), owner user ID, owner name/email, and creation timestamp.
- Supports pagination (`page`, `page_size`) and optional filtering by `status` (`active`, `frozen`), `account_type` (`checking`, `savings`, `current`), or owner/account search query.
- Read-only overview; viewing accounts does not alter any account state.

### Acceptance Criteria
- **AC-1 (Happy Path — Admin Lists All Accounts):**  
  **Given** customers Alice and Bob collectively own 3 accounts (`active` and `frozen`),  
  **When** an authenticated `admin` requests the system-wide account overview,  
  **Then** the system returns all 3 accounts with owner details, account numbers, types, statuses, and accurate balances along with pagination metadata.

- **AC-2 (Happy Path — Admin Filters by Status):**  
  **Given** the system has 2 `active` accounts and 1 `frozen` account,  
  **When** an authenticated `admin` filters the account overview by `status=frozen`,  
  **Then** only the 1 `frozen` account is returned.

- **AC-3 (Authorization Boundary — Customer Denied Access):**  
  **Given** an authenticated user with role `customer`,  
  **When** the customer attempts to access the admin account overview,  
  **Then** the system rejects the request as forbidden and records an `access_denied` audit log entry.

- **AC-4 (Authorization Boundary — Unauthenticated Caller Denied):**  
  **Given** an unauthenticated caller,  
  **When** the caller attempts to access the admin account overview,  
  **Then** the system rejects the request as unauthenticated.

- **AC-5 (Happy Path & Validation — Admin Filters by Account Type including Current):**  
  **Given** the system has `checking`, `savings`, and `current` accounts across customers,  
  **When** an authenticated `admin` filters the account overview by `account_type=current`,  
  **Then** only accounts with type `current` are returned with accurate owner details, statuses, balances, and pagination metadata (and filtering by an unsupported `account_type` outside `checking`, `savings`, `current` is rejected with a validation error).

---

## US-06.2: Admin Freeze Account
**User Story:**  
As an administrator, I want to freeze an active customer account with a documented reason, so that suspicious or non-compliant accounts are immediately blocked from all balance-changing activity.

### Business Rules & Constraints
- Strictly restricted to authenticated users with role `admin`.
- A non-empty `reason` string (trimmed, bounded e.g. 3–255 characters) is required when freezing an account for compliance traceability.
- Only an `active` account can be transitioned to `frozen`. Attempting to freeze an already `frozen` account must be rejected with a conflict/invalid-state error (or clearly reported without duplicating freeze events).
- Once `frozen`, the account immediately blocks:
  - Deposits (`US-03.1`)
  - Withdrawals (`US-03.2`)
  - Outgoing transfers (`US-04.1`)
  - Incoming transfers (`US-04.1`)
- The account owner can still log in and read the account details and transaction history (seeing its `frozen` status).
- Freezing an account must record an immutable audit log entry containing the admin's user ID, target account ID, previous/new status, and reason.

### Acceptance Criteria
- **AC-1 (Happy Path — Freeze Active Account):**  
  **Given** customer Alice owns an `active` account `ACC-101` with balance `500.00`,  
  **When** an authenticated `admin` freezes `ACC-101` with reason `"Suspected unauthorized activity"`,  
  **Then** `ACC-101`'s status becomes `frozen`, its balance remains `500.00`, an `account_frozen` audit log entry is recorded with the admin ID and reason, and subsequent deposits, withdrawals, or transfers involving `ACC-101` are blocked.

- **AC-2 (Validation Error — Missing Freeze Reason):**  
  **Given** an authenticated `admin` targets active account `ACC-101`,  
  **When** the admin attempts to freeze `ACC-101` without a reason or with a blank whitespace reason,  
  **Then** the system rejects the request with a validation error and `ACC-101` remains `active`.

- **AC-3 (State Conflict — Account Already Frozen):**  
  **Given** account `ACC-101` already has status `frozen`,  
  **When** an authenticated `admin` attempts to freeze `ACC-101` again,  
  **Then** the system rejects the request with a state-conflict error and leaves the account `frozen`.

- **AC-4 (Error Handling — Non-Existent Account):**  
  **Given** an authenticated `admin` targets a non-existent account ID,  
  **When** the admin attempts to freeze it,  
  **Then** the system returns a not-found error.

- **AC-5 (Authorization Boundary — Customer Cannot Freeze Accounts):**  
  **Given** an authenticated `customer` (even the owner of `ACC-101`),  
  **When** the customer attempts to freeze `ACC-101`,  
  **Then** the system rejects the request as forbidden, `ACC-101` remains `active`, and an `access_denied` audit log entry is recorded.

---

## US-06.3: Admin Unfreeze Account
**User Story:**  
As an administrator, I want to unfreeze a frozen customer account with a documented reason, so that verified customers can resume normal deposits, withdrawals, and transfers.

### Business Rules & Constraints
- Strictly restricted to authenticated users with role `admin`.
- A non-empty `reason` string (trimmed, bounded e.g. 3–255 characters) is required when unfreezing an account.
- Only a `frozen` account can be transitioned back to `active`. Attempting to unfreeze an already `active` account must be rejected with a state-conflict error.
- Once unfrozen, deposits, withdrawals, and transfers involving the account are permitted again immediately.
- Unfreezing an account must record an immutable `account_unfrozen` audit log entry containing the admin's user ID, target account ID, and reason.

### Acceptance Criteria
- **AC-1 (Happy Path — Unfreeze Frozen Account):**  
  **Given** customer Alice owns `frozen` account `ACC-101` with balance `500.00`,  
  **When** an authenticated `admin` unfreezes `ACC-101` with reason `"Customer identity verified"`,  
  **Then** `ACC-101`'s status becomes `active`, its balance remains `500.00`, an `account_unfrozen` audit log entry is recorded with the admin ID and reason, and Alice can immediately perform deposits, withdrawals, and transfers on `ACC-101`.

- **AC-2 (Validation Error — Missing Unfreeze Reason):**  
  **Given** account `ACC-101` has status `frozen`,  
  **When** an authenticated `admin` attempts to unfreeze `ACC-101` without a reason or with a blank reason,  
  **Then** the system rejects the request with a validation error and `ACC-101` remains `frozen`.

- **AC-3 (State Conflict — Account Already Active):**  
  **Given** account `ACC-101` already has status `active`,  
  **When** an authenticated `admin` attempts to unfreeze `ACC-101`,  
  **Then** the system rejects the request with a state-conflict error and leaves `ACC-101` `active`.

- **AC-4 (Authorization Boundary — Customer Cannot Unfreeze Accounts):**  
  **Given** an authenticated `customer` (even the owner of frozen `ACC-101`),  
  **When** the customer attempts to unfreeze `ACC-101`,  
  **Then** the system rejects the request as forbidden, `ACC-101` remains `frozen`, and an `access_denied` audit log entry is recorded.

---

## US-06.4: Admin Audit Log Inspection
**User Story:**  
As an administrator, I want to view and filter the system-wide immutable audit log, so that I can investigate financial operations, freeze events, and unauthorized access attempts.

### Business Rules & Constraints
- Strictly restricted to authenticated users with role `admin`.
- Audit logs are returned newest-first with pagination (`page`, `page_size` up to 100, and `total_count`/`total_pages`).
- Supports optional filtering by:
  - `action` (e.g., `transfer_succeeded`, `account_frozen`, `login_failed`, `access_denied`)
  - `outcome` (`success` or `failure`)
  - `actor_id` (user ID)
  - `target_id` (account or user identifier)
  - `start_date` and `end_date` (inclusive, rejecting `start_date > end_date`)
- Audit log entries are strictly read-only.

### Acceptance Criteria
- **AC-1 (Happy Path — Paginated Audit Log Inspection):**  
  **Given** 35 audit log events exist across registrations, transfers, and freeze actions,  
  **When** an authenticated `admin` requests audit logs with `page=1` and `page_size=20`,  
  **Then** the system returns the 20 most recent audit log entries ordered newest-first with `total_count = 35` and `total_pages = 2`.

- **AC-2 (Happy Path — Filter by Action, Outcome, and Date Range):**  
  **Given** audit logs contain both `success` and `failure` events across multiple action types,  
  **When** an authenticated `admin` filters by `action=account_frozen` and `start_date=2026-11-01` to `end_date=2026-11-30`,  
  **Then** only matching `account_frozen` audit log entries within that date range are returned.

- **AC-3 (Validation Error — Invalid Pagination or Date Range):**  
  **Given** an authenticated `admin` requests audit logs with `page=0`, `page_size=250`, or `start_date > end_date`,  
  **When** the request is validated,  
  **Then** the system rejects the request with a validation error.

- **AC-4 (Authorization Boundary — Customer Denied Audit Log Inspection):**  
  **Given** an authenticated `customer`,  
  **When** the customer attempts to inspect system audit logs,  
  **Then** the system rejects the request as forbidden and records an `access_denied` audit log entry.
