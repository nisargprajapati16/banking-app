# Module 05: Transaction History & Audit Trail

## Module Scope
Covers customer-facing paginated transaction history, filtering transactions by type and date range, and system-wide immutable audit logging for security and compliance.

---

## US-05.1: View Paginated Account Transaction History
**User Story:**  
As an authenticated customer, I want to view a paginated transaction history for any of my accounts, so that I can track deposits, withdrawals, and transfers over time.

### Business Rules & Constraints
- Only the owner of the account may view its transaction history (admins inspect accounts/audit logs via Module 06).
- Transactions are ordered deterministically newest-first (descending by creation timestamp, with deterministic tie-breaking by sequence/ID).
- Each transaction record exposes: transaction ID, account ID, transaction type (`deposit`, `withdrawal`, `transfer_out`, `transfer_in`), positive amount (2 decimal places), `balance_after` snapshot, timestamp, description/memo, and counterparty/transfer reference if applicable.
- Pagination parameters:
  - `page` (integer >= 1, default `1`) and `page_size` / `limit` (integer >= 1 and <= 100, default `20`).
  - Response includes the items for the requested page plus pagination metadata (`page`, `page_size`, `total_count`, `total_pages`).
- Ledger transactions are read-only and immutable; customers cannot edit or delete historical transactions.

### Acceptance Criteria
- **AC-1 (Happy Path — Paginated History Returned Newest-First):**  
  **Given** customer Alice owns `ACC-101` which has 25 recorded transactions,  
  **When** Alice requests transaction history for `ACC-101` with `page=1` and `page_size=10`,  
  **Then** the system returns the 10 most recent transactions ordered newest-first, along with `total_count = 25` and `total_pages = 3`, and each item includes type, amount, `balance_after`, and timestamp.

- **AC-2 (Happy Path — Subsequent Page & Empty Beyond End):**  
  **Given** `ACC-101` has 25 transactions,  
  **When** Alice requests `page=3` with `page_size=10`,  
  **Then** the system returns the oldest 5 transactions; and if she requests `page=4`, it returns an empty item list with `total_count = 25`.

- **AC-3 (Validation Error — Invalid Pagination Parameters):**  
  **Given** customer Alice requests transaction history for `ACC-101`,  
  **When** Alice supplies `page=0`, `page=-1`, `page_size=0`, or `page_size=500` (above max 100),  
  **Then** the system rejects the request with a validation error.

- **AC-4 (Authorization Boundary — Cross-Customer History Denied):**  
  **Given** customer Alice is authenticated and `ACC-202` belongs to customer Bob,  
  **When** Alice requests the transaction history of `ACC-202`,  
  **Then** the system rejects the request as unauthorized/forbidden and discloses no transaction records.

- **AC-5 (Error Handling — Non-Existent Account or Unauthenticated):**  
  **Given** an unauthenticated caller or a request for a non-existent account,  
  **When** transaction history is requested,  
  **Then** the system rejects the request with the appropriate unauthenticated or not-found error.

---

## US-05.2: Filter Account Transactions by Type and Date Range
**User Story:**  
As an authenticated customer, I want to filter an account's transaction history by transaction type and date range, so that I can quickly locate specific deposits, withdrawals, or transfers.

### Business Rules & Constraints
- Supported filter values for `type`: `deposit`, `withdrawal`, `transfer_out`, `transfer_in` (and optionally a convenience filter `transfer` matching both `transfer_out` and `transfer_in`, if supported—must be explicitly validated). Any unknown type value must be rejected.
- Date range filters (`start_date` and `end_date`) are inclusive of the specified boundary dates/timestamps.
  - When calendar dates are provided without time (e.g., `2026-11-01` to `2026-11-30`), `start_date` covers from the beginning of that day (`00:00:00`) and `end_date` covers through the end of that day (`23:59:59.999...`).
- If both `start_date` and `end_date` are provided and `start_date > end_date`, the request must be rejected as a validation error.
- Filters compose cleanly with pagination (`total_count` reflects the filtered subset).

### Acceptance Criteria
- **AC-1 (Happy Path — Filter by Transaction Type):**  
  **Given** `ACC-101` has 3 `deposit`, 2 `withdrawal`, and 4 `transfer_out` transactions,  
  **When** Alice filters `ACC-101` history by `type=deposit`,  
  **Then** the system returns only the 3 `deposit` transactions with `total_count = 3`.

- **AC-2 (Happy Path — Filter by Date Range & Combined Filters):**  
  **Given** `ACC-101` has transactions across October and November 2026,  
  **When** Alice filters with `type=withdrawal`, `start_date=2026-11-01`, and `end_date=2026-11-15`,  
  **Then** only `withdrawal` transactions occurring inclusively within `2026-11-01` through `2026-11-15` are returned.

- **AC-3 (Validation Error — Inverted Date Range or Invalid Date Format):**  
  **Given** customer Alice supplies `start_date=2026-11-20` and `end_date=2026-11-01` (or a malformed date `"2026-99-99"`),  
  **When** Alice requests filtered transaction history,  
  **Then** the system rejects the request with a validation error.

- **AC-4 (Validation Error — Unsupported Transaction Type):**  
  **Given** customer Alice supplies `type=wire_transfer`,  
  **When** Alice requests filtered transaction history,  
  **Then** the system rejects the request with a validation error listing or enforcing valid transaction types.

---

## US-05.3: Immutable Audit Log Recording
**User Story:**  
As a compliance officer / system administrator, I want every security-sensitive and balance-affecting action (both successes and critical rejections) to be recorded in an immutable audit trail, so that all account activity can be investigated reliably.

### Business Rules & Constraints
- **Mandatory Audited Events:**
  - User registration (`user_registered`)
  - Login attempts (`login_succeeded`, `login_failed`) and logout (`logout`)
  - Account creation (`account_created`)
  - Deposits (`deposit_succeeded`, `deposit_failed`)
  - Withdrawals (`withdrawal_succeeded`, `withdrawal_failed`)
  - Transfers (`transfer_succeeded`, `transfer_failed`)
  - Admin freeze / unfreeze (`account_frozen`, `account_unfrozen`)
  - Authorization / RBAC denials (`access_denied`)
- Each audit log entry must capture:
  - Unique audit entry ID
  - Timestamp (UTC)
  - Actor user ID (nullable only for unauthenticated events like failed login with unknown email) and actor role
  - Action type and outcome (`success` or `failure`)
  - Target resource type & identifier (e.g., `account:ACC-101`, `user:USR-12`)
  - Structured metadata/context (e.g., amount, reason, failure reason, idempotency key—**never** passwords, password hashes, secret tokens, or raw sensitive PII such as Date of Birth)
- **Immutability:** No user—including `admin`—may update or delete audit log entries through any application capability.

### Acceptance Criteria
- **AC-1 (Happy Path — Successful Financial Event Audited):**  
  **Given** customer Alice executes a successful transfer of `50.00` from `ACC-101` to `ACC-102`,  
  **When** the transfer completes,  
  **Then** an immutable audit log entry is stored recording Alice's user ID, action `transfer_succeeded`, outcome `success`, target accounts, amount `50.00`, and UTC timestamp.

- **AC-2 (Compliance — Failed & Blocked Attempts Audited):**  
  **Given** customer Alice attempts a withdrawal from a `frozen` account or attempts to access Bob's account,  
  **When** the system rejects the request,  
  **Then** an audit log entry is stored with outcome `failure` (or `access_denied`), Alice's actor ID, the target account ID, and the rejection reason.

- **AC-3 (Security — Sensitive Secrets & Raw PII Excluded from Audit Logs):**  
  **Given** a user registers or attempts to log in (success or failure),  
  **When** the audit log entry is written,  
  **Then** the entry never contains plaintext passwords, password hashes, session secret tokens, or raw Date of Birth PII.

- **AC-4 (Immutability — Audit Logs Cannot Be Modified or Deleted):**  
  **Given** audit log entries exist in the system,  
  **When** any actor (`customer` or `admin`) attempts to modify or delete an audit log entry,  
  **Then** no update/delete capability exists or any such attempt is strictly rejected, preserving the original audit record intact.
