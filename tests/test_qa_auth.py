"""Black-box QA tests for Module 01: Authentication & Users (US-01.1 through US-01.4)."""

from __future__ import annotations

import httpx
import pytest

from conftest import (
    assert_error_envelope,
    assert_utc_timestamp,
    auth_headers,
    fetch_audit_logs,
    get_admin_credentials,
    login_user,
    open_account,
    register_customer,
    unique_email,
)


def test_us_01_1_ac1_valid_registration_normalizes_email_and_audits(
    http_client: httpx.Client,
    admin_token: str,
) -> None:
    """US-01.1 AC-1: Registration normalizes email, assigns customer role, omits password, writes audit."""
    raw_email = f"  Alice.{unique_email().split('@')[0].split('.')[-1]}@Example.COM  "
    expected_email = raw_email.strip().lower()
    password = "SecurePass123"

    resp = http_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "  Alice Morgan  ",
            "email": raw_email,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    user = body["user"]
    assert user["email"] == expected_email
    assert user["full_name"] == "Alice Morgan"
    assert user["role"] == "customer"
    assert user["id"]
    assert_utc_timestamp(user["created_at"])

    # Passwords/hashes must never be returned
    serialized = resp.text.lower()
    assert password.lower() not in serialized
    assert "password_hash" not in serialized

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="user_registered",
        target_id=user["id"],
    )
    assert any(
        item["action"] == "user_registered"
        and item["outcome"] == "success"
        and item["target_id"] == user["id"]
        for item in logs["items"]
    )


def test_us_01_1_ac2_duplicate_email_case_insensitive_rejected(
    http_client: httpx.Client,
) -> None:
    """US-01.1 AC-2: Duplicate email differing only by case/whitespace is rejected with 409."""
    email = unique_email("alice")
    register_customer(http_client, full_name="Alice One", email=email)

    resp = http_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alice Two",
            "email": email.upper(),
            "password": "SecurePass123",
        },
    )
    assert_error_envelope(resp, 409, "EMAIL_ALREADY_EXISTS")


@pytest.mark.parametrize(
    "payload",
    [
        {
            "full_name": "Bad Email",
            "email": "not-an-email",
            "password": "SecurePass123",
        },
        {
            "full_name": "Short Pass",
            "email": "short@example.com",
            "password": "abc1234",
        },
        {
            "full_name": "No Digit",
            "email": "nodigit@example.com",
            "password": "abcdefgh",
        },
        {
            "full_name": "No Letter",
            "email": "noletter@example.com",
            "password": "12345678",
        },
        {
            "full_name": "   ",
            "email": "blankname@example.com",
            "password": "SecurePass123",
        },
    ],
)
def test_us_01_1_ac3_invalid_email_or_weak_password_rejected(
    http_client: httpx.Client,
    payload: dict[str, str],
) -> None:
    """US-01.1 AC-3: Invalid email, blank name, or weak password fails with 422 validation error."""
    resp = http_client.post("/api/v1/auth/register", json=payload)
    assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_us_01_1_ac4_role_escalation_prevented(http_client: httpx.Client) -> None:
    """US-01.1 AC-4: Supplying role='admin' during registration is rejected or forced to customer."""
    email = unique_email("escalate")
    resp = http_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Escalation Attacker",
            "email": email,
            "password": "SecurePass123",
            "role": "admin",
        },
    )
    if resp.status_code == 201:
        assert resp.json()["user"]["role"] == "customer"
    else:
        assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_us_01_2_ac1_customer_login_case_insensitive_and_audited(
    http_client: httpx.Client,
    admin_token: str,
) -> None:
    """US-01.2 AC-1: Customer logs in with mixed-case email, gets JWT, audit log recorded."""
    email = unique_email("login")
    password = "SecurePass123"
    user = register_customer(
        http_client, full_name="Login User", email=email, password=password
    )

    resp = http_client.post(
        "/api/v1/auth/login",
        json={"email": f"  {email.upper()}  ", "password": password},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert isinstance(data["access_token"], str) and data["access_token"]
    assert data["token_type"].lower() == "bearer"
    assert isinstance(data["expires_in"], int) and data["expires_in"] > 0
    assert data["user"]["id"] == user["id"]
    assert data["user"]["role"] == "customer"
    assert password not in resp.text

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="login_succeeded",
        actor_id=user["id"],
    )
    assert any(item["outcome"] == "success" for item in logs["items"])


def test_us_01_2_ac2_admin_login_succeeds(http_client: httpx.Client) -> None:
    """US-01.2 AC-2: Seeded admin can log in and receives admin role session."""
    admin_email, admin_password = get_admin_credentials()
    data = login_user(http_client, admin_email, admin_password)
    assert data["access_token"]
    assert data["user"]["role"] == "admin"


def test_us_01_2_ac3_invalid_credentials_non_enumerating_and_audited(
    http_client: httpx.Client,
    admin_token: str,
) -> None:
    """US-01.2 AC-3: Unknown email and wrong password return identical 401 and audit login_failed."""
    existing_email = unique_email("wrongpass")
    wrong_secret = "WrongSecret999!"
    register_customer(http_client, email=existing_email, password="CorrectPass123")

    resp_wrong_pw = http_client.post(
        "/api/v1/auth/login",
        json={"email": existing_email, "password": wrong_secret},
    )
    resp_unknown = http_client.post(
        "/api/v1/auth/login",
        json={"email": unique_email("nonexistent"), "password": wrong_secret},
    )

    err1 = assert_error_envelope(resp_wrong_pw, 401, "INVALID_CREDENTIALS")
    err2 = assert_error_envelope(resp_unknown, 401, "INVALID_CREDENTIALS")
    assert err1["code"] == err2["code"]
    assert err1["message"] == err2["message"]

    logs = fetch_audit_logs(
        http_client, admin_token, action="login_failed", page_size=20
    )
    assert len(logs["items"]) >= 2
    for item in logs["items"][:5]:
        assert item["outcome"] == "failure"
        assert wrong_secret not in str(item)


@pytest.mark.parametrize(
    "payload",
    [
        {"email": "", "password": "SecurePass123"},
        {"email": "user@example.com", "password": ""},
        {"email": "   ", "password": "   "},
    ],
)
def test_us_01_2_ac4_login_missing_or_blank_fields_rejected(
    http_client: httpx.Client,
    payload: dict[str, str],
) -> None:
    """US-01.2 AC-4: Empty/blank login fields return 422 validation error."""
    resp = http_client.post("/api/v1/auth/login", json=payload)
    assert_error_envelope(resp, 422, "VALIDATION_ERROR")


def test_us_01_3_ac1_ac2_ac3_auth_me_profile_and_invalid_tokens(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-01.3 AC-1..3: /auth/me returns profile for customer/admin and rejects missing/tampered tokens."""
    cust = make_customer("Profile Holder")

    resp_cust = http_client.get("/api/v1/auth/me", headers=cust["headers"])
    assert resp_cust.status_code == 200
    profile = resp_cust.json()
    assert profile["id"] == cust["user"]["id"]
    assert profile["email"] == cust["email"]
    assert profile["full_name"] == "Profile Holder"
    assert profile["role"] == "customer"
    assert_utc_timestamp(profile["created_at"])
    assert "password" not in resp_cust.text.lower()

    resp_admin = http_client.get("/api/v1/auth/me", headers=auth_headers(admin_token))
    assert resp_admin.status_code == 200
    assert resp_admin.json()["role"] == "admin"

    # AC-2: Unauthenticated
    assert_error_envelope(http_client.get("/api/v1/auth/me"), 401, "UNAUTHENTICATED")

    # AC-3: Malformed and tampered token
    assert_error_envelope(
        http_client.get(
            "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
        ),
        401,
        {"INVALID_TOKEN", "UNAUTHENTICATED"},
    )
    tampered = cust["token"][:-4] + "XXXX"
    assert_error_envelope(
        http_client.get("/api/v1/auth/me", headers=auth_headers(tampered)),
        401,
        {"INVALID_TOKEN", "UNAUTHENTICATED"},
    )


def test_us_01_4_ac1_logout_revokes_token_immediately_and_audits(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-01.4 AC-1: Logout invalidates token immediately for all subsequent protected requests."""
    cust = make_customer("Logout Tester")
    logout_resp = http_client.post("/api/v1/auth/logout", headers=cust["headers"])
    assert logout_resp.status_code == 200
    assert logout_resp.json()["message"]

    # Revoked token must fail on /auth/me, /accounts, and second logout
    assert_error_envelope(
        http_client.get("/api/v1/auth/me", headers=cust["headers"]),
        401,
        {"TOKEN_REVOKED", "UNAUTHENTICATED"},
    )
    assert_error_envelope(
        http_client.get("/api/v1/accounts", headers=cust["headers"]),
        401,
        {"TOKEN_REVOKED", "UNAUTHENTICATED"},
    )
    assert_error_envelope(
        http_client.post("/api/v1/auth/logout", headers=cust["headers"]),
        401,
        {"TOKEN_REVOKED", "UNAUTHENTICATED"},
    )

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="logout",
        actor_id=cust["user"]["id"],
    )
    assert any(item["outcome"] == "success" for item in logs["items"])


def test_us_01_4_ac2_ac3_rbac_boundaries_and_unauthenticated_rejections(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-01.4 AC-2 & AC-3: Customer denied admin endpoints (with audit), admin denied customer open, anon gets 401."""
    cust = make_customer("RBAC Customer")
    acc = open_account(http_client, cust["token"], "checking")

    # Customer attempting admin endpoints -> 403 + access_denied audit
    for method, path, kwargs in [
        ("GET", "/api/v1/admin/accounts", {}),
        (
            "POST",
            f"/api/v1/admin/accounts/{acc['id']}/freeze",
            {"json": {"reason": "Unauthorized"}},
        ),
        (
            "POST",
            f"/api/v1/admin/accounts/{acc['id']}/unfreeze",
            {"json": {"reason": "Unauthorized"}},
        ),
        ("GET", "/api/v1/admin/audit-logs", {}),
    ]:
        resp = http_client.request(method, path, headers=cust["headers"], **kwargs)
        assert_error_envelope(resp, 403, "FORBIDDEN")

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="access_denied",
        actor_id=cust["user"]["id"],
    )
    assert len(logs["items"]) >= 4

    # Admin attempting customer-only account opening -> 403
    admin_open_resp = http_client.post(
        "/api/v1/accounts",
        json={"account_type": "checking"},
        headers=auth_headers(admin_token),
    )
    assert_error_envelope(admin_open_resp, 403, "FORBIDDEN")

    # Unauthenticated caller denied protected customer & admin endpoints -> 401
    for method, path, kwargs in [
        ("GET", "/api/v1/accounts", {}),
        ("POST", "/api/v1/accounts", {"json": {"account_type": "checking"}}),
        ("POST", "/api/v1/transfers", {"json": {}}),
        ("GET", "/api/v1/admin/accounts", {}),
        ("GET", "/api/v1/admin/audit-logs", {}),
    ]:
        resp = http_client.request(method, path, **kwargs)
        assert_error_envelope(resp, 401, "UNAUTHENTICATED")
