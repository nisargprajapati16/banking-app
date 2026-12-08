# Module 01: Authentication & Users

## Module Scope
Covers user registration, credential-based authentication, retrieving the authenticated user's profile, session termination, and strict role-based access control (`customer` vs `admin`).

---

## US-01.1: Customer Registration
**User Story:**  
As an unauthenticated visitor, I want to register for a banking account with my name, email, date of birth, and password, so that I can verify my eligibility and securely access customer banking features.

### Business Rules & Constraints
- Registration requires a non-empty full name, a valid email address, a valid **Date of Birth (DOB)**, and a password meeting minimum complexity rules (at least 8 characters, including at least one letter and one number).
- **Date of Birth (DOB) Rules:**
  - Mandatory for all self-service registrations; omitted, null, or blank values must be rejected.
  - Must be provided as a valid calendar date in strict ISO 8601 date-only format (`YYYY-MM-DD`, with no time-of-day or timezone component). Malformed strings (e.g., `"05/15/1995"`, `"1995-5-15"`, `"not-a-date"`, datetime values) and impossible calendar dates (e.g., `"2020-02-30"`, `"2023-02-29"`, `"1995-13-01"`) must be rejected.
  - Must not be a future date (later than the current UTC calendar date).
  - **Banking Age Eligibility:** The registrant must be at least **18 years old** on the current UTC calendar date (having reached their 18th birthday on or before today; for a February 29 birth date in a non-leap year, eligibility begins on March 1 of the 18th year).
  - **Reasonable Lower Bound:** Unrealistically ancient dates must be rejected—specifically any date earlier than `1900-01-01` or more than **120 years** before the current UTC calendar date.
  - The validated Date of Birth is persisted on the user record as a calendar date (`YYYY-MM-DD`) and included in the registration response for the newly created user.
- Email addresses must be treated case-insensitively and normalized (trimmed and lowercased) for uniqueness checks.
- Duplicate email registration must be rejected.
- All self-registered users are assigned the `customer` role exclusively. Any attempt by a caller to supply or escalate to `admin` during registration must be ignored or rejected—never granted.
- Passwords must never be stored or returned in plaintext in any response or log.
- A successful registration must generate an immutable audit log entry; audit log entries must never contain plaintext passwords, password hashes, or raw Date of Birth PII.

### Acceptance Criteria
- **AC-1 (Happy Path — Valid Registration with Date of Birth):**  
  **Given** an unauthenticated visitor provides a unique email `"Alice@Example.com"`, full name `"Alice Morgan"`, valid Date of Birth `"1995-05-15"` (at least 18 years old and within acceptable bounds), and a valid password `"SecurePass123"`,  
  **When** the visitor submits a registration request,  
  **Then** the user account is created with normalized email `"alice@example.com"`, stored Date of Birth `"1995-05-15"`, and role `customer`; the response includes the user's Date of Birth `"1995-05-15"` and omits any password or secret hash; and an audit log entry is recorded for user registration without exposing passwords or raw Date of Birth PII.

- **AC-2 (Validation Error — Duplicate Email):**  
  **Given** a user already exists with email `"alice@example.com"`,  
  **When** a visitor attempts to register with `"ALICE@example.com"` and otherwise valid details (including a valid Date of Birth),  
  **Then** the system rejects the request with a duplicate-email conflict error and does not create a new user.

- **AC-3 (Validation Error — Invalid Email or Weak Password):**  
  **Given** a visitor submits an invalid email format (e.g., `"not-an-email"`) or a password shorter than 8 characters or missing a letter/number (e.g., `"1234567"` or `"abcdefgh"`) along with a valid Date of Birth,  
  **When** the visitor submits the registration request,  
  **Then** the system rejects the request with a validation error describing the invalid field(s) and creates no user record.

- **AC-4 (Security Boundary — Role Escalation Prevention):**  
  **Given** a visitor includes a role field such as `"admin"` in the registration payload along with valid name, email, Date of Birth, and password,  
  **When** the visitor submits the registration request,  
  **Then** the system either rejects the unauthorized field or ignores it so the resulting user has role `customer` and never `admin`.

- **AC-5 (Validation Error — Missing or Blank Date of Birth):**  
  **Given** an unauthenticated visitor submits a registration request that omits Date of Birth or supplies a null or blank value,  
  **When** the visitor submits the registration request,  
  **Then** the system rejects the request with a validation error stating that Date of Birth is required and creates no user record.

- **AC-6 (Validation Error — Invalid Date Format or Impossible Calendar Date):**  
  **Given** an unauthenticated visitor submits a malformed Date of Birth (e.g., `"05/15/1995"`, `"1995-5-15"`, `"not-a-date"`, or `"1995-05-15T00:00:00Z"`) or an impossible calendar date (e.g., `"2020-02-30"`, `"2023-02-29"`, `"1995-13-01"`),  
  **When** the visitor submits the registration request,  
  **Then** the system rejects the request with a validation error describing the invalid Date of Birth and creates no user record.

- **AC-7 (Validation Error — Future Date of Birth):**  
  **Given** an unauthenticated visitor submits a Date of Birth later than the current UTC calendar date (e.g., tomorrow or `"2099-01-01"`),  
  **When** the visitor submits the registration request,  
  **Then** the system rejects the request with a validation error stating that Date of Birth cannot be in the future and creates no user record.

- **AC-8 (Validation Error — Under Minimum Banking Age):**  
  **Given** an unauthenticated visitor submits a Date of Birth indicating an age younger than 18 years on the current UTC calendar date (including someone turning 18 tomorrow),  
  **When** the visitor submits the registration request,  
  **Then** the system rejects the request with a validation error stating that registrants must be at least 18 years old and creates no user record.

- **AC-9 (Boundary Happy Path — Exact 18th Birthday Eligible):**  
  **Given** an unauthenticated visitor submits a Date of Birth corresponding to exactly 18 years before the current UTC calendar date (turning 18 today) along with otherwise valid registration inputs,  
  **When** the visitor submits the registration request,  
  **Then** the registration succeeds and persists the Date of Birth on the newly created user record.

- **AC-10 (Validation Error — Unrealistically Ancient Date of Birth):**  
  **Given** an unauthenticated visitor submits a Date of Birth earlier than `1900-01-01` (e.g., `"1899-12-31"`) or more than 120 years before the current UTC calendar date,  
  **When** the visitor submits the registration request,  
  **Then** the system rejects the request with a validation error indicating the Date of Birth is outside the acceptable range and creates no user record.

---

## US-01.2: User Login & Credential Verification
**User Story:**  
As a registered user (`customer` or `admin`), I want to log in using my email and password, so that I receive an authenticated session credential for accessing protected features.

### Business Rules & Constraints
- Login accepts an email (matched case-insensitively after trimming) and a password.
- Successful authentication issues a signed/verifiable session credential (e.g., access token) bound to the user's identity and role (`customer` or `admin`).
- Failed authentication (wrong password or non-existent email) must return a generic authentication failure message so attackers cannot enumerate whether an email is registered.
- Both successful and failed login attempts must be recorded in the immutable audit log (without logging the submitted password).

### Acceptance Criteria
- **AC-1 (Happy Path — Customer Login):**  
  **Given** a registered `customer` user with email `"alice@example.com"` and valid password `"SecurePass123"`,  
  **When** the user submits valid login credentials,  
  **Then** the system authenticates the user, issues a valid session credential containing/resolving to the user's identity and `customer` role, and records a `login` success audit event.

- **AC-2 (Happy Path — Admin Login):**  
  **Given** a provisioned `admin` user with valid credentials,  
  **When** the admin logs in with matching email and password,  
  **Then** the system issues a valid session credential reflecting the `admin` role and records a `login` success audit event.

- **AC-3 (Invalid Credentials — Wrong Password or Unknown Email):**  
  **Given** a login request with either an unregistered email or an incorrect password for an existing email,  
  **When** the user submits the login request,  
  **Then** the system rejects the request with an authentication error that does not distinguish between "unknown email" and "wrong password", issues no session credential, and records a `login` failure audit event.

- **AC-4 (Validation Error — Missing Fields):**  
  **Given** a login request with an empty email or empty password,  
  **When** the user submits the request,  
  **Then** the system rejects the request with a validation error before issuing any session credential.

---

## US-01.3: View Authenticated User Profile
**User Story:**  
As an authenticated user, I want to retrieve my own user profile (including my stored date of birth) and role, so that the client application knows who is logged in, reflects my personal details accurately, and presents the right capabilities.

### Business Rules & Constraints
- Only requests presenting a valid, unexpired, non-revoked session credential may retrieve the current user profile.
- The profile response includes user identifier, full name, email, **Date of Birth (`YYYY-MM-DD`, or unset/null for legacy or seeded accounts without a stored DOB)**, role (`customer` or `admin`), and creation timestamp, and must never expose password hashes or internal secrets.
- **Backward Compatibility (Legacy & Seeded Users):** Existing or seeded user records created prior to the introduction of Date of Birth (including seeded administrative or demo accounts without a stored DOB) must continue to authenticate and return their profile cleanly with Date of Birth represented as unset/null rather than failing.
- **PII & Authorization Boundary:** Date of Birth is Personally Identifiable Information (PII) accessible only to the authenticated user themselves via their own profile retrieval (and to authorized `admin` operators only where administrative user inspection exists). Other customers and unauthenticated callers must never be able to view or infer another user's Date of Birth.
- Date of Birth is read-only after registration in the MVP.

### Acceptance Criteria
- **AC-1 (Happy Path — Valid Session for User with Stored DOB):**  
  **Given** an authenticated `customer` who registered with Date of Birth `"1995-05-15"` holds a valid session credential,  
  **When** the user requests their own profile,  
  **Then** the system returns the user's ID, full name, email, Date of Birth `"1995-05-15"`, role, and creation timestamp without any password hash.

- **AC-2 (Happy Path — Backward Compatibility for Legacy or Seeded User Without DOB):**  
  **Given** an authenticated legacy or seeded user (such as a pre-existing `admin` or migrated `customer` account) whose user record has no Date of Birth stored,  
  **When** the user requests their own profile,  
  **Then** the system succeeds and returns the user's profile with Date of Birth represented as unset/null rather than failing.

- **AC-3 (Authorization Error — Unauthenticated Request):**  
  **Given** a request with no session credential,  
  **When** the caller requests the current user profile,  
  **Then** the system rejects the request as unauthenticated and discloses no profile or Date of Birth data.

- **AC-4 (Authorization Error — Invalid or Expired Credential):**  
  **Given** a request with a malformed, tampered, or expired session credential,  
  **When** the caller requests the current user profile,  
  **Then** the system rejects the request as unauthenticated and discloses no profile or Date of Birth data.

- **AC-5 (Security / PII Boundary — Cross-Customer DOB Isolation):**  
  **Given** customer Alice (with stored Date of Birth `"1995-05-15"`) and customer Bob (with stored Date of Birth `"1990-08-20"`) are both registered,  
  **When** Alice retrieves her profile or uses any customer-facing banking capability (such as viewing accounts, viewing transactions, or transferring to Bob's account),  
  **Then** Alice only ever sees her own Date of Birth (`"1995-05-15"`) and Bob's Date of Birth is never disclosed to Alice.

---

## US-01.4: Logout & Role Boundary Enforcement
**User Story:**  
As an authenticated user, I want to log out of my session and have role boundaries strictly enforced, so that my session cannot be misused after logout and customers cannot access admin capabilities.

### Business Rules & Constraints
- Logging out ends the active session; if server-side session revocation/denylist is used, any subsequent request with the logged-out credential must be rejected as unauthenticated.
- Role boundaries are enforced on every protected operation:
  - `customer` users can access customer operations on their own resources only and must be denied access to all `admin` operations.
  - `admin` users can access administrative operations.
- Unauthorized role attempts must produce an audit log entry.

### Acceptance Criteria
- **AC-1 (Happy Path — Logout):**  
  **Given** an authenticated user with an active session credential,  
  **When** the user performs a logout action,  
  **Then** the session is terminated, a logout audit event is recorded, and subsequent protected requests using that terminated credential are rejected as unauthenticated (or client credential is cleared and invalidated).

- **AC-2 (Authorization Boundary — Customer Denied Admin Action):**  
  **Given** an authenticated user with role `customer`,  
  **When** the customer attempts any administrative operation (such as viewing all customer accounts, freezing/unfreezing an account, or inspecting system audit logs),  
  **Then** the system rejects the request as forbidden due to insufficient permissions and records an unauthorized-access audit event.

- **AC-3 (Authorization Boundary — Unauthenticated Caller Denied Protected Action):**  
  **Given** an unauthenticated caller without a valid session credential,  
  **When** the caller attempts any customer or admin operation,  
  **Then** the system rejects the request as unauthenticated before executing any business logic.
