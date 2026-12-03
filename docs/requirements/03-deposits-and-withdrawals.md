# Module 03: Deposits & Withdrawals

## Module Scope
Covers depositing funds into an owned active account and withdrawing funds from an owned active account, enforcing monetary precision, non-negative balance invariants, frozen-account rules, and concurrency protection.

---

## US-03.1: Deposit Funds into an Active Account
**User Story:**  
As an authenticated customer, I want to deposit funds into one of my active bank accounts, so that I can increase my available balance.

### Business Rules & Constraints
- Only the owner of the target account may deposit into it (in MVP customer self-service).
- Target account must exist and have status `active`. Deposits into a `frozen` account must be rejected.
- Monetary Amount rules:
  - Must be a finite positive number strictly greater than `0.00` (minimum `0.01`).
  - Must have at most **2 decimal places** (exact cents precision; e.g., `100`, `100.5`, `100.50` are valid; `100.555` is invalid).
  - Zero (`0.00`), negative amounts (`-25.00`), and non-numeric inputs must be rejected.
- Balance update and ledger transaction creation (`deposit`) must occur atomically together, recording the amount and resulting `balance_after` snapshot.
- An optional description/memo (if provided) must be trimmed and bounded in length (e.g., max 255 characters).
- Every successful deposit (and rejected frozen/unauthorized attempt) must produce an immutable audit log entry.

### Acceptance Criteria
- **AC-1 (Happy Path — Valid Deposit):**  
  **Given** customer Alice owns active account `ACC-101` with balance `100.00`,  
  **When** Alice deposits `50.25` into `ACC-101` with description `"Paycheck"`,  
  **Then** `ACC-101`'s balance increases atomically to `150.25`, a `deposit` ledger transaction for `50.25` with `balance_after = 150.25` is created, and an audit log entry is recorded.

- **AC-2 (Validation Error — Non-Positive or Excessive Precision Amount):**  
  **Given** customer Alice owns active account `ACC-101`,  
  **When** Alice attempts to deposit `0.00`, `-10.00`, or `12.345`,  
  **Then** the system rejects the request with a validation error, leaves `ACC-101`'s balance unchanged, and creates no ledger transaction.

- **AC-3 (Frozen Account Rule — Deposit Blocked):**  
  **Given** customer Alice owns account `ACC-101` whose status is `frozen` with balance `100.00`,  
  **When** Alice attempts to deposit `50.00` into `ACC-101`,  
  **Then** the system rejects the deposit indicating the account is frozen, leaves the balance at `100.00`, creates no ledger transaction, and logs the blocked attempt in the audit log.

- **AC-4 (Authorization Boundary — Cannot Deposit into Another User's Account):**  
  **Given** customer Alice is authenticated and account `ACC-202` belongs to customer Bob,  
  **When** Alice attempts to deposit `50.00` into `ACC-202`,  
  **Then** the system rejects the request as unauthorized/forbidden, leaves `ACC-202`'s balance unchanged, and logs the unauthorized attempt.

- **AC-5 (Error Handling — Non-Existent Account or Unauthenticated):**  
  **Given** an unauthenticated caller or an authenticated customer targeting a non-existent account,  
  **When** a deposit is attempted,  
  **Then** the system rejects the request with the appropriate unauthenticated or not-found error and mutates no balances.

- **AC-6 (Happy Path — Deposit into Active Current Account):**  
  **Given** customer Alice owns an active `current` account `ACC-103` with balance `100.00`,  
  **When** Alice deposits `75.50` into `ACC-103` with description `"Client retainer"`,  
  **Then** `ACC-103`'s balance increases atomically to `175.50`, a `deposit` ledger transaction for `75.50` with `balance_after = 175.50` is created, and an audit log entry is recorded (while `frozen`, precision, and ownership guards apply identically to `current` accounts).

---

## US-03.2: Withdraw Funds from an Active Account
**User Story:**  
As an authenticated customer, I want to withdraw funds from one of my active bank accounts, so that I can take money out up to my available balance without ever overdrawing the account.

### Business Rules & Constraints
- Only the owner of the account may withdraw from it.
- Target account must exist and have status `active`. Withdrawals from a `frozen` account must be rejected.
- Monetary Amount rules:
  - Must be strictly positive (`>= 0.01`) with at most **2 decimal places**.
  - Zero, negative, non-numeric, or >2-decimal-place amounts must be rejected.
- **No Negative Balance Invariant:** If the withdrawal amount exceeds the account's current available balance, the withdrawal must be rejected as insufficient funds and the balance must remain unchanged.
- **Concurrency / Double-Spend Protection:** Simultaneous withdrawal requests against the same account must be serialized/guarded so that two concurrent withdrawals cannot both pass the balance check and push the balance below `0.00`.
- Balance deduction and `withdrawal` ledger transaction creation must occur atomically together with a `balance_after` snapshot.
- Every successful withdrawal and rejected insufficient-funds/frozen/unauthorized attempt must be recorded in the audit log.

### Acceptance Criteria
- **AC-1 (Happy Path — Partial Withdrawal):**  
  **Given** customer Alice owns active account `ACC-101` with balance `150.25`,  
  **When** Alice withdraws `50.25` from `ACC-101`,  
  **Then** `ACC-101`'s balance decreases atomically to `100.00`, a `withdrawal` ledger transaction for `50.25` with `balance_after = 100.00` is created, and an audit log entry is recorded.

- **AC-2 (Happy Path — Exact Full-Balance Withdrawal):**  
  **Given** customer Alice owns active account `ACC-101` with balance `100.00`,  
  **When** Alice withdraws `100.00` from `ACC-101`,  
  **Then** `ACC-101`'s balance decreases to `0.00` and the withdrawal succeeds with a ledger transaction recorded.

- **AC-3 (Invariant Violation — Insufficient Funds):**  
  **Given** customer Alice owns active account `ACC-101` with balance `99.99`,  
  **When** Alice attempts to withdraw `100.00`,  
  **Then** the system rejects the withdrawal with an insufficient-funds error, leaves the balance at `99.99`, creates no ledger transaction, and records the failed attempt in the audit log.

- **AC-4 (Validation Error — Invalid Amount):**  
  **Given** customer Alice owns active account `ACC-101` with balance `100.00`,  
  **When** Alice attempts to withdraw `0.00`, `-20.00`, or `10.999`,  
  **Then** the system rejects the request with a validation error and leaves the balance unchanged.

- **AC-5 (Frozen Account Rule — Withdrawal Blocked):**  
  **Given** customer Alice owns account `ACC-101` with status `frozen` and balance `100.00`,  
  **When** Alice attempts to withdraw `25.00`,  
  **Then** the system rejects the withdrawal indicating the account is frozen, leaves the balance at `100.00`, and records the blocked attempt in the audit log.

- **AC-6 (Authorization Boundary — Cannot Withdraw from Another User's Account):**  
  **Given** customer Alice is authenticated and account `ACC-202` belongs to customer Bob with balance `500.00`,  
  **When** Alice attempts to withdraw `10.00` from `ACC-202`,  
  **Then** the system rejects the request as unauthorized/forbidden, leaves Bob's balance at `500.00`, and logs the unauthorized attempt.

- **AC-7 (Concurrency — Simultaneous Withdrawals Do Not Overdraw):**  
  **Given** customer Alice owns active account `ACC-101` with balance `100.00`,  
  **When** two concurrent withdrawal requests of `80.00` each are submitted simultaneously against `ACC-101`,  
  **Then** at most one withdrawal succeeds (bringing balance to `20.00`), the second fails with an insufficient-funds error, and the final balance is never negative (`20.00`).

- **AC-8 (Happy Path & Invariant — Withdraw from Active Current Account):**  
  **Given** customer Alice owns an active `current` account `ACC-103` with balance `175.50`,  
  **When** Alice withdraws `75.50` from `ACC-103` and subsequently attempts to withdraw `100.01`,  
  **Then** the valid `75.50` withdrawal decreases `ACC-103`'s balance atomically to `100.00` with a `withdrawal` ledger transaction and audit log entry, and the `100.01` overdraw attempt is rejected with an insufficient-funds error leaving the balance at `100.00` (with frozen, ownership, and concurrency guards enforced identically).
