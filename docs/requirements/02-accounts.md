# Module 02: Bank Accounts

## Module Scope
Covers opening bank accounts (`checking`, `savings`, and `current`), listing a customer's own accounts, and viewing single account details and balances under strict ownership isolation.

---

## US-02.1: Open a New Bank Account
**User Story:**  
As an authenticated customer, I want to open a new `checking`, `savings`, or `current` bank account, so that I can hold funds and perform banking transactions.

### Business Rules & Constraints
- Only authenticated users may open an account for themselves; the newly created account is permanently owned by the authenticated user.
- Supported account types in MVP are strictly `checking`, `savings`, and `current`. Any other account type must be rejected.
- Every newly opened account starts with a balance of exactly `0.00` (0 cents) and status `active`.
- Initial funding cannot be supplied during account creation; funds must enter via a deposit or transfer.
- Each account is assigned a unique, system-generated account identifier and unique human-readable account number (so transfers can target accounts unambiguously).
- An optional account nickname/label (if provided) must be trimmed and within a reasonable length (e.g., max 64 characters).
- Opening an account must be recorded in the immutable audit log.

### Acceptance Criteria
- **AC-1 (Happy Path — Open Checking Account):**  
  **Given** an authenticated `customer` user,  
  **When** the customer requests to open a new account with type `checking`,  
  **Then** a new account is created owned by that customer with type `checking`, status `active`, balance `0.00`, and a unique account number, and an audit log entry is recorded.

- **AC-2 (Happy Path — Open Savings Account with Nickname):**  
  **Given** an authenticated `customer` user,  
  **When** the customer requests to open a new account with type `savings` and nickname `"Emergency Fund"`,  
  **Then** a new `savings` account is created with nickname `"Emergency Fund"`, status `active`, and balance `0.00`.

- **AC-3 (Validation Error — Unsupported Account Type):**  
  **Given** an authenticated `customer` user,  
  **When** the customer attempts to open an account with an unsupported type such as `"credit"` or `"loan"` or an empty value,  
  **Then** the system rejects the request with a validation error and creates no account.

- **AC-4 (Business Rule — Initial Balance Always Zero):**  
  **Given** an authenticated `customer` submits an account creation request attempting to pass a non-zero starting balance (e.g., `1000.00`),  
  **When** the request is processed,  
  **Then** the system either rejects the invalid initial-balance field or ignores it so the created account always starts with a balance of `0.00`.

- **AC-5 (Authorization Error — Unauthenticated User):**  
  **Given** an unauthenticated caller,  
  **When** the caller attempts to open a bank account,  
  **Then** the system rejects the request as unauthenticated.

- **AC-6 (Happy Path — Open Current Account):**  
  **Given** an authenticated `customer` user,  
  **When** the customer requests to open a new account with type `current` (with or without a valid optional nickname such as `"Main Current"`),  
  **Then** a new account is created owned by that customer with type `current`, status `active`, balance `0.00`, trimmed nickname (if provided), and a unique account number, and an audit log entry is recorded.

---

## US-02.2: List Owned Bank Accounts
**User Story:**  
As an authenticated customer, I want to view a list of all bank accounts I own, so that I can see my account numbers, types, statuses, and current balances at a glance.

### Business Rules & Constraints
- The list returns **only** accounts owned by the currently authenticated customer. Accounts belonging to other customers must never appear.
- Each returned item includes account ID, account number, account type (`checking`, `savings`, or `current`), nickname (if any), status (`active` or `frozen`), current balance formatted/represented to 2 decimal places, and creation timestamp.
- If the customer has no accounts yet, an empty list is returned (not an error).

### Acceptance Criteria
- **AC-1 (Happy Path — Multiple Accounts Owned):**  
  **Given** customer Alice owns two accounts (a `checking` account with balance `250.00` and status `active`, and a `savings` account with balance `1000.50` and status `frozen`) and customer Bob owns one account,  
  **When** Alice requests her account list,  
  **Then** the system returns only Alice's two accounts with accurate types, statuses, account numbers, and balances (`250.00` and `1000.50`), and excludes Bob's account.

- **AC-2 (Happy Path — Customer with No Accounts):**  
  **Given** an authenticated customer who has not opened any accounts yet,  
  **When** the customer requests their account list,  
  **Then** the system returns an empty list successfully.

- **AC-3 (Authorization Error — Unauthenticated Caller):**  
  **Given** an unauthenticated caller,  
  **When** the caller requests the account list,  
  **Then** the system rejects the request as unauthenticated.

- **AC-4 (Happy Path — List Owned Accounts Including Current Account):**  
  **Given** customer Alice owns a `checking` account (`250.00`, `active`), a `savings` account (`1000.50`, `frozen`), and a `current` account (`425.75`, `active`), while customer Bob owns a `current` account,  
  **When** Alice requests her account list,  
  **Then** the system returns all three of Alice's accounts—including the `current` account with type `current`, status `active`, account number, and balance `425.75`—and excludes Bob's account.

---

## US-02.3: View Single Account Details & Balance
**User Story:**  
As an authenticated customer, I want to view the details and current balance of a specific account I own, so that I can verify its status and available funds before transacting.

### Business Rules & Constraints
- A customer may view details for an account only if they are the owner of that account.
- Attempting to view another customer's account must be rejected with a forbidden/access-denied or non-disclosing not-found authorization error—never returning the other customer's balance or metadata.
- Frozen accounts remain readable by their owner (with status clearly shown as `frozen`).

### Acceptance Criteria
- **AC-1 (Happy Path — View Own Active or Frozen Account):**  
  **Given** customer Alice owns account `ACC-101` (status `frozen`, balance `500.00`),  
  **When** Alice requests the details of `ACC-101`,  
  **Then** the system returns `ACC-101`'s full details including status `frozen` and balance `500.00`.

- **AC-2 (Authorization Boundary — Cross-Customer Access Denied):**  
  **Given** customer Alice is authenticated and account `ACC-202` belongs to customer Bob,  
  **When** Alice requests the details of `ACC-202`,  
  **Then** the system rejects the request and does not expose Bob's account details or balance.

- **AC-3 (Error Handling — Non-Existent Account):**  
  **Given** an authenticated customer requests details for an account identifier that does not exist,  
  **When** the request is processed,  
  **Then** the system returns a not-found error.

- **AC-4 (Authorization Error — Unauthenticated Caller):**  
  **Given** an unauthenticated caller requests details of any account,  
  **When** the request is processed,  
  **Then** the system rejects the request as unauthenticated.

- **AC-5 (Happy Path — View Own Current Account Details):**  
  **Given** customer Alice owns a `current` account `ACC-103` (status `active` or `frozen`, balance `425.75`),  
  **When** Alice requests the details of `ACC-103`,  
  **Then** the system returns `ACC-103`'s full details including account type `current`, current status, and balance `425.75`.
