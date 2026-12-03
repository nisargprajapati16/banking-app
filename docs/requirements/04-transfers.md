# Module 04: Internal Transfers

## Module Scope
Covers internal transfers from an owned active source account to another active account (either another account owned by the same customer or an account owned by another customer), guaranteeing all-or-nothing atomicity, idempotency, and double-spend protection.

---

## US-04.1: Internal Account-to-Account Transfer
**User Story:**  
As an authenticated customer, I want to transfer funds from one of my active accounts to another active account, so that I can move money between my own accounts or pay another customer safely.

### Business Rules & Constraints
- **Ownership Rule:** The authenticated customer must own the **source** account. The **destination** account may belong either to the same customer or to a different customer in the system.
- **Same-Account Guard:** The source account and destination account must be distinct; transferring from an account to itself must be rejected.
- **Status Guard:** Both the source account and the destination account must be in `active` status. If either account is `frozen`, the transfer must be rejected without modifying either balance.
- **Monetary Amount Rules:**
  - Must be strictly positive (`>= 0.01`) with at most **2 decimal places** (exact cents precision).
  - Zero, negative, non-numeric, or >2-decimal-place amounts must be rejected.
- **No Negative Balance Invariant:** Source account balance must be `>=` transfer amount.
- **All-or-Nothing Atomicity:** Debiting the source account, crediting the destination account, creating the source `transfer_out` ledger record, and creating the destination `transfer_in` ledger record (linked by a shared transfer reference) must all succeed together or all fail/roll back together. Partial transfers are strictly forbidden.
- **Audit Logging:** Every completed transfer and every rejected transfer attempt (e.g., insufficient funds, frozen account, unauthorized source) must be recorded in the immutable audit log.

### Acceptance Criteria
- **AC-1 (Happy Path — Transfer Between Own Accounts):**  
  **Given** customer Alice owns active checking account `ACC-101` (balance `300.00`) and active savings account `ACC-102` (balance `100.00`),  
  **When** Alice transfers `125.50` from `ACC-101` to `ACC-102`,  
  **Then** `ACC-101`'s balance becomes `174.50`, `ACC-102`'s balance becomes `225.50`, linked `transfer_out` and `transfer_in` ledger transactions for `125.50` are recorded with accurate `balance_after` snapshots, and an audit log entry is written.

- **AC-2 (Happy Path — Transfer to Another Customer's Active Account):**  
  **Given** customer Alice owns active `ACC-101` (balance `200.00`) and customer Bob owns active `ACC-202` (balance `50.00`),  
  **When** Alice transfers `75.00` from `ACC-101` to `ACC-202`,  
  **Then** `ACC-101` becomes `125.00`, `ACC-202` becomes `125.00`, and both accounts receive linked ledger transactions.

- **AC-3 (Validation Error — Same Source and Destination Account):**  
  **Given** customer Alice owns active `ACC-101` (balance `200.00`),  
  **When** Alice attempts to transfer `50.00` from `ACC-101` to `ACC-101`,  
  **Then** the system rejects the request with a validation error, leaves `ACC-101`'s balance at `200.00`, and creates no ledger transactions.

- **AC-4 (Invariant Violation — Insufficient Funds):**  
  **Given** customer Alice owns active `ACC-101` (balance `40.00`) and active `ACC-102` (balance `100.00`),  
  **When** Alice attempts to transfer `40.01` from `ACC-101` to `ACC-102`,  
  **Then** the system rejects the transfer with an insufficient-funds error, leaves `ACC-101` at `40.00` and `ACC-102` at `100.00`, and logs the failed attempt.

- **AC-5 (Frozen Account Guard — Source or Destination Frozen):**  
  **Given** `ACC-101` (balance `200.00`) is `frozen` and `ACC-102` (balance `100.00`) is `active` (or vice versa, where `ACC-102` is `frozen`),  
  **When** Alice attempts to transfer `50.00` from `ACC-101` to `ACC-102`,  
  **Then** the system rejects the transfer indicating an account is frozen, leaves both balances unchanged, creates no ledger transactions, and records an audit log entry.

- **AC-6 (Authorization Boundary — Source Account Owned by Another User):**  
  **Given** customer Alice is authenticated and `ACC-202` belongs to customer Bob (balance `500.00`),  
  **When** Alice attempts to initiate a transfer *from* `ACC-202` to Alice's `ACC-101`,  
  **Then** the system rejects the request as unauthorized/forbidden, leaves both balances unchanged, and logs the unauthorized attempt.

- **AC-7 (Validation & Existence Errors):**  
  **Given** an authenticated customer submits a transfer with an amount `<= 0.00`, >2 decimal places (e.g., `10.123`), or a non-existent source/destination account,  
  **When** the transfer is requested,  
  **Then** the system rejects the request with the appropriate validation or not-found error and mutates no balances.

- **AC-8 (Atomicity on Failure):**  
  **Given** a valid transfer passes initial checks and begins execution,  
  **When** an unexpected failure occurs after debiting the source or before completing the credit/ledger write,  
  **Then** the entire operation rolls back atomically so neither the source balance nor the destination balance is altered and no partial ledger records remain.

- **AC-9 (Happy Path & Guards — Transfers Involving Current Accounts):**  
  **Given** customer Alice owns an active `current` account `ACC-103` (balance `300.00`) and an active `savings` account `ACC-102` (balance `100.00`), and customer Bob owns an active `current` account `ACC-203` (balance `50.00`),  
  **When** Alice transfers `120.00` from `ACC-103` to `ACC-102` and `80.00` from `ACC-103` to `ACC-203` (each with a valid Idempotency Key),  
  **Then** both transfers execute atomically so `ACC-103` becomes `100.00`, `ACC-102` becomes `220.00`, `ACC-203` becomes `130.00`, linked `transfer_out`/`transfer_in` ledger records and audit log entries are recorded, and all transfer invariants (no negative balance, 2-decimal precision, idempotency, concurrency protection, ownership isolation, and frozen-account guards) apply identically to `current` accounts.

---

## US-04.2: Idempotent Transfer Execution
**User Story:**  
As an authenticated customer (and client application), I want transfer requests to support an Idempotency Key, so that retrying a timed-out or interrupted transfer never debits my account twice.

### Business Rules & Constraints
- Transfer requests require (or accept and enforce when provided—MVP should require an `Idempotency-Key` on transfer submission) a non-empty string Idempotency Key bounded in length (e.g., 1 to 128 characters).
- Idempotency scope is isolated per initiating user (user A's key `"k1"` never collides with user B's key `"k1"`).
- **Safe Replay:** When a user retries a transfer with the same Idempotency Key and the **exact same transfer parameters** (source account, destination account, amount, and description/currency), the system must not execute a second debit or credit; instead, it must return the original transfer result.
- **Parameter Mismatch Conflict:** When a user reuses an existing Idempotency Key with **different parameters** (e.g., a different amount, source account, or destination account), the system must reject the request with a conflict error to prevent silent misapplication.
- If the original attempt with that key failed validation before mutating balances (or rolled back), a retry must not produce phantom balance changes; conflict rules or clean retry semantics must preserve conservation of funds.

### Acceptance Criteria
- **AC-1 (Happy Path — Duplicate Request Replay Returns Original Result Without Double-Debit):**  
  **Given** customer Alice owns `ACC-101` (`200.00`) and `ACC-102` (`50.00`), and submits a transfer of `60.00` from `ACC-101` to `ACC-102` with Idempotency Key `"tx-abc-123"`,  
  **When** Alice (or her client retrying after a network timeout) submits the exact same transfer request again with Idempotency Key `"tx-abc-123"`,  
  **Then** the system returns the original successful transfer result (`transfer_id`, amount `60.00`), `ACC-101`'s balance remains `140.00` (not `80.00`), `ACC-102`'s balance remains `110.00` (not `170.00`), and only one pair of ledger transactions exists.

- **AC-2 (Conflict Error — Idempotency Key Reused with Different Parameters):**  
  **Given** customer Alice previously completed a transfer of `60.00` from `ACC-101` to `ACC-102` using Idempotency Key `"tx-abc-123"`,  
  **When** Alice submits a transfer request with the same key `"tx-abc-123"` but a different amount (`70.00`) or different destination account (`ACC-103`),  
  **Then** the system rejects the request with an idempotency-conflict error and performs no balance mutation.

- **AC-3 (Isolation — Same Idempotency Key Across Different Users):**  
  **Given** customer Alice completed a transfer using Idempotency Key `"retry-001"`,  
  **When** customer Bob submits a valid transfer from his own account using the same string `"retry-001"`,  
  **Then** Bob's transfer executes normally as a distinct transfer scoped to Bob's user identity.

- **AC-4 (Validation Error — Missing or Blank Idempotency Key):**  
  **Given** customer Alice submits a transfer request without an Idempotency Key or with a blank whitespace key,  
  **When** the request is validated,  
  **Then** the system rejects the request with a validation error requiring a valid Idempotency Key.

---

## US-04.3: Concurrent Transfer & Double-Spend Protection
**User Story:**  
As the banking system, I want concurrent transfers from the same source account to be serialized and guarded against stale balance reads, so that double-spending and negative balances are impossible under parallel requests.

### Business Rules & Constraints
- When multiple transfer requests (with distinct Idempotency Keys) or a transfer and a withdrawal target the same source account simultaneously, balance verification and deduction must be serialized atomically.
- **Total Conservation:** Across all accounts involved in concurrent transfers, the sum of balances after all concurrent operations settle must equal the sum of balances before the operations (no money created or destroyed).
- **No Deadlocks on Bidirectional Transfers:** If Alice transfers to Bob at the exact same moment Bob transfers to Alice, both transfers must complete cleanly (assuming sufficient funds) or fail cleanly without deadlocking.

### Acceptance Criteria
- **AC-1 (Concurrency — Double-Spend Prevention on Parallel Transfers):**  
  **Given** customer Alice owns active `ACC-101` with balance `100.00`,  
  **When** two concurrent transfer requests with distinct Idempotency Keys (`"k-1"` and `"k-2"`) each attempt to transfer `75.00` from `ACC-101` to `ACC-102` and `ACC-202` simultaneously,  
  **Then** exactly one transfer succeeds (leaving `ACC-101` at `25.00`), the other fails with an insufficient-funds error, the destination of the failed transfer is not credited, and `ACC-101`'s balance is never negative.

- **AC-2 (Concurrency — Same Idempotency Key Racing Simultaneously):**  
  **Given** customer Alice owns active `ACC-101` with balance `100.00`,  
  **When** two identical concurrent transfer requests sharing the same Idempotency Key `"race-key"` arrive simultaneously for `60.00` from `ACC-101` to `ACC-102`,  
  **Then** the transfer is executed at most once (`ACC-101` ends at `40.00`, `ACC-102` increases by `60.00`) and no duplicate ledger entries are created.

- **AC-3 (Concurrency — Bidirectional Simultaneous Transfers Without Deadlock):**  
  **Given** active `ACC-101` (Alice) has `100.00` and active `ACC-202` (Bob) has `100.00`,  
  **When** Alice initiates a `30.00` transfer from `ACC-101` to `ACC-202` concurrently with Bob initiating a `20.00` transfer from `ACC-202` to `ACC-101`,  
  **Then** both transfers succeed cleanly without deadlock, `ACC-101` finishes with `90.00`, `ACC-202` finishes with `110.00`, and total combined balance remains `200.00`.
