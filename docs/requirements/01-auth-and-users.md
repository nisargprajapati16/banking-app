# Module 01: Authentication & Users

## Module Scope
Covers user registration, credential-based authentication, retrieving the authenticated user's profile, session termination, and strict role-based access control (`customer` vs `admin`).

---

## US-01.1: Customer Registration
**User Story:**  
As an unauthenticated visitor, I want to register for a banking account with my name, email, and password, so that I can securely access customer banking features.

### Business Rules & Constraints
- Registration requires a non-empty full name, a valid email address, and a password meeting minimum complexity rules (at least 8 characters, including at least one letter and one number).
- Email addresses must be treated case-insensitively and normalized (trimmed and lowercased) for uniqueness checks.
- Duplicate email registration must be rejected.
- All self-registered users are assigned the `customer` role exclusively. Any attempt by a caller to supply or escalate to `admin` during registration must be ignored or rejected—never granted.
- Passwords must never be stored or returned in plaintext in any response or log.
- A successful registration must generate an immutable audit log entry.

### Acceptance Criteria
- **AC-1 (Happy Path — Valid Registration):**  
  **Given** an unauthenticated visitor provides a unique email `"Alice@Example.com"`, full name `"Alice Morgan"`, and a valid password `"SecurePass123"`,  
  **When** the visitor submits a registration request,  
  **Then** the user account is created with normalized email `"alice@example.com"`, assigned the `customer` role, the response omits any password or secret hash, and an audit log entry is recorded for user registration.

- **AC-2 (Validation Error — Duplicate Email):**  
  **Given** a user already exists with email `"alice@example.com"`,  
  **When** a visitor attempts to register with `"ALICE@example.com"`,  
  **Then** the system rejects the request with a duplicate-email conflict error and does not create a new user.

- **AC-3 (Validation Error — Invalid Email or Weak Password):**  
  **Given** a visitor submits an invalid email format (e.g., `"not-an-email"`) or a password shorter than 8 characters or missing a letter/number (e.g., `"1234567"` or `"abcdefgh"`),  
  **When** the visitor submits the registration request,  
  **Then** the system rejects the request with a validation error describing the invalid field(s) and creates no user record.

- **AC-4 (Security Boundary — Role Escalation Prevention):**  
  **Given** a visitor includes a role field such as `"admin"` in the registration payload,  
  **When** the visitor submits the registration request,  
  **Then** the system either rejects the unauthorized field or ignores it so the resulting user has role `customer` and never `admin`.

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
As an authenticated user, I want to retrieve my own user profile and role, so that the client application knows who is logged in and which capabilities to present.

### Business Rules & Constraints
- Only requests presenting a valid, unexpired, non-revoked session credential may retrieve the current user profile.
- The profile response includes user identifier, full name, email, role (`customer` or `admin`), and creation timestamp, and must never expose password hashes or internal secrets.

### Acceptance Criteria
- **AC-1 (Happy Path — Valid Session):**  
  **Given** an authenticated `customer` or `admin` with a valid session credential,  
  **When** the user requests their own profile,  
  **Then** the system returns the user's ID, full name, email, role, and creation timestamp without any password hash.

- **AC-2 (Authorization Error — Unauthenticated Request):**  
  **Given** a request with no session credential,  
  **When** the caller requests the current user profile,  
  **Then** the system rejects the request as unauthenticated.

- **AC-3 (Authorization Error — Invalid or Expired Credential):**  
  **Given** a request with a malformed, tampered, or expired session credential,  
  **When** the caller requests the current user profile,  
  **Then** the system rejects the request as unauthenticated.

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
