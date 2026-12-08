"""Black-box QA tests for Module 01: Authentication & Users (US-01.1 through US-01.4)."""

from __future__ import annotations

import calendar
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from conftest import (
    DEFAULT_DOB,
    OMIT_FIELD,
    assert_error_envelope,
    assert_field_error,
    assert_utc_timestamp,
    auth_headers,
    decode_jwt_payload,
    deposit_funds,
    execute_transfer,
    fetch_audit_logs,
    get_admin_credentials,
    login_user,
    open_account,
    post_register,
    register_customer,
    unique_email,
    unique_key,
)


def _today_utc() -> date:
    return datetime.now(UTC).date()


def _exact_18_dob(today: date) -> date:
    if today.month == 2 and today.day == 29:
        return date(today.year - 18, 2, 28)
    return date(today.year - 18, today.month, today.day)


def _turns_18_tomorrow_dob(today: date) -> date:
    tomorrow = today + timedelta(days=1)
    if tomorrow.month == 2 and tomorrow.day == 29:
        return date(tomorrow.year - 18, 3, 1)
    return date(tomorrow.year - 18, tomorrow.month, tomorrow.day)


def _over_120_years_dob(today: date) -> date:
    if today.month == 2 and today.day == 29 and not calendar.isleap(today.year - 120):
        rolling_min = date(today.year - 120, 3, 1)
    else:
        rolling_min = date(today.year - 120, today.month, today.day)
    min_allowed = max(date(1900, 1, 1), rolling_min)
    return min_allowed - timedelta(days=1)


def _assert_not_registered(client: httpx.Client, email: str, password: str) -> None:
    """Confirm no user record was persisted by verifying login fails with 401."""
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert_error_envelope(login_resp, 401, "INVALID_CREDENTIALS")


def test_us_01_1_ac1_valid_registration_with_dob_persists_and_audits(
    http_client: httpx.Client,
    admin_token: str,
) -> None:
    """US-01.1 AC-1 & US-05.3 AC-3: Valid registration persists DOB across auth endpoints, excludes secrets & DOB from audit logs."""
    raw_email = f"  Alice.{unique_email().split('@')[0].split('.')[-1]}@Example.COM  "
    expected_email = raw_email.strip().lower()
    password = "SecurePass123"
    dob = "1995-05-15"

    resp = http_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "  Alice Morgan  ",
            "email": raw_email,
            "date_of_birth": dob,
            "password": password,
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    user = body["user"]
    assert user["email"] == expected_email
    assert user["full_name"] == "Alice Morgan"
    assert user["date_of_birth"] == dob
    assert user["role"] == "customer"
    assert user["id"]
    assert_utc_timestamp(user["created_at"])

    # Passwords/hashes must never be returned
    serialized = resp.text.lower()
    assert password.lower() not in serialized
    assert "password_hash" not in serialized

    # Persisted DOB must also be returned on /auth/login and /auth/me
    login_data = login_user(http_client, expected_email, password)
    assert login_data["user"]["date_of_birth"] == dob
    assert password not in str(login_data)
    assert "password_hash" not in str(login_data).lower()

    me_resp = http_client.get(
        "/api/v1/auth/me", headers=auth_headers(login_data["access_token"])
    )
    assert me_resp.status_code == 200, me_resp.text
    me_data = me_resp.json()
    assert me_data["id"] == user["id"]
    assert me_data["date_of_birth"] == dob
    assert "password" not in me_resp.text.lower()

    # Registration audit log exists and excludes plaintext passwords, hashes, and raw DOB PII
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
    audit_serialized = str(logs).lower()
    assert dob not in audit_serialized
    assert "date_of_birth" not in audit_serialized
    assert password.lower() not in audit_serialized
    assert "password_hash" not in audit_serialized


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
            "date_of_birth": DEFAULT_DOB,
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
            "date_of_birth": DEFAULT_DOB,
            "password": "SecurePass123",
        },
        {
            "full_name": "Short Pass",
            "email": "short@example.com",
            "date_of_birth": DEFAULT_DOB,
            "password": "abc1234",
        },
        {
            "full_name": "No Digit",
            "email": "nodigit@example.com",
            "date_of_birth": DEFAULT_DOB,
            "password": "abcdefgh",
        },
        {
            "full_name": "No Letter",
            "email": "noletter@example.com",
            "date_of_birth": DEFAULT_DOB,
            "password": "12345678",
        },
        {
            "full_name": "   ",
            "email": "blankname@example.com",
            "date_of_birth": DEFAULT_DOB,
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
            "date_of_birth": DEFAULT_DOB,
            "password": "SecurePass123",
            "role": "admin",
        },
    )
    if resp.status_code == 201:
        assert resp.json()["user"]["role"] == "customer"
    else:
        assert_error_envelope(resp, 422, "VALIDATION_ERROR")


@pytest.mark.parametrize(
    ("dob_value", "expected_reason", "reason_substring"),
    [
        (OMIT_FIELD, None, "required"),
        (None, "Date of birth is required.", None),
        ("", "Date of birth is required.", None),
        ("   ", "Date of birth is required.", None),
    ],
    ids=["omitted", "null", "empty", "whitespace"],
)
def test_us_01_1_ac5_missing_null_or_blank_dob_rejected(
    http_client: httpx.Client,
    dob_value: Any,
    expected_reason: str | None,
    reason_substring: str | None,
) -> None:
    """US-01.1 AC-5: Missing, null, empty, or whitespace-only date_of_birth returns 422 and creates no user."""
    email = unique_email("dob.missing")
    password = "SecurePass123"
    resp = post_register(
        http_client,
        full_name="Missing DOB User",
        email=email,
        password=password,
        date_of_birth=dob_value,
    )
    err = assert_error_envelope(resp, 422, "VALIDATION_ERROR")
    assert_field_error(
        err,
        "date_of_birth",
        expected_reason=expected_reason,
        reason_substring=reason_substring,
    )
    _assert_not_registered(http_client, email, password)


@pytest.mark.parametrize(
    "bad_dob",
    [
        "05/15/1995",
        "1995-5-15",
        "not-a-date",
        "1995-05-15T00:00:00Z",
        " 1995-05-15 ",
        "2020-02-30",
        "2023-02-29",
        "1995-13-01",
        19950515,
        True,
    ],
    ids=[
        "slash_format",
        "single_digit_month",
        "non_date_text",
        "iso_datetime",
        "padded_whitespace",
        "feb_30_leap_year",
        "feb_29_non_leap_year",
        "month_13",
        "integer_type",
        "boolean_type",
    ],
)
def test_us_01_1_ac6_invalid_format_or_impossible_calendar_date_rejected(
    http_client: httpx.Client,
    bad_dob: Any,
) -> None:
    """US-01.1 AC-6: Malformed formats, non-strings, and impossible calendar dates return 422 and create no user."""
    email = unique_email("dob.format")
    password = "SecurePass123"
    resp = post_register(
        http_client,
        full_name="Bad Format DOB User",
        email=email,
        password=password,
        date_of_birth=bad_dob,
    )
    err = assert_error_envelope(resp, 422, "VALIDATION_ERROR")
    assert_field_error(
        err,
        "date_of_birth",
        expected_reason="Date of birth must be a valid calendar date in YYYY-MM-DD format.",
    )
    _assert_not_registered(http_client, email, password)


def test_us_01_1_ac7_future_utc_dob_rejected(http_client: httpx.Client) -> None:
    """US-01.1 AC-7: Future UTC date (tomorrow and far-future) returns 422 with exact future-date reason."""
    today_utc = _today_utc()
    tomorrow_utc = (today_utc + timedelta(days=1)).isoformat()

    for future_dob in [tomorrow_utc, "2099-01-01"]:
        email = unique_email("dob.future")
        password = "SecurePass123"
        resp = post_register(
            http_client,
            full_name="Future DOB User",
            email=email,
            password=password,
            date_of_birth=future_dob,
        )
        err = assert_error_envelope(resp, 422, "VALIDATION_ERROR")
        assert_field_error(
            err,
            "date_of_birth",
            expected_reason="Date of birth cannot be in the future.",
        )
        _assert_not_registered(http_client, email, password)


def test_us_01_1_ac8_underage_dob_rejected(http_client: httpx.Client) -> None:
    """US-01.1 AC-8: Under-18 DOBs (including turning 18 tomorrow UTC and today's date) return 422 with exact age reason."""
    today_utc = _today_utc()
    turns_18_tomorrow = _turns_18_tomorrow_dob(today_utc).isoformat()
    age_17_dob = (
        date(today_utc.year - 17, 2, 28)
        if (today_utc.month == 2 and today_utc.day == 29)
        else date(today_utc.year - 17, today_utc.month, today_utc.day)
    ).isoformat()

    for underage_dob in [turns_18_tomorrow, age_17_dob, today_utc.isoformat()]:
        email = unique_email("dob.underage")
        password = "SecurePass123"
        resp = post_register(
            http_client,
            full_name="Underage DOB User",
            email=email,
            password=password,
            date_of_birth=underage_dob,
        )
        err = assert_error_envelope(resp, 422, "VALIDATION_ERROR")
        assert_field_error(
            err,
            "date_of_birth",
            expected_reason="Registrants must be at least 18 years old.",
        )
        _assert_not_registered(http_client, email, password)


def test_us_01_1_ac9_exact_18th_birthday_utc_accepted(
    http_client: httpx.Client,
) -> None:
    """US-01.1 AC-9: Exact 18th birthday on current UTC date is eligible and accepted with 201."""
    exact_18_dob = _exact_18_dob(_today_utc()).isoformat()
    email = unique_email("dob.exact18")
    password = "SecurePass123"

    resp = post_register(
        http_client,
        full_name="Exact Eighteen User",
        email=email,
        password=password,
        date_of_birth=exact_18_dob,
    )
    assert resp.status_code == 201, resp.text
    user = resp.json()["user"]
    assert user["date_of_birth"] == exact_18_dob
    assert user["role"] == "customer"

    login_data = login_user(http_client, email, password)
    assert login_data["user"]["date_of_birth"] == exact_18_dob

    me_resp = http_client.get(
        "/api/v1/auth/me", headers=auth_headers(login_data["access_token"])
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["date_of_birth"] == exact_18_dob


def test_us_01_1_ac10_ancient_dob_rejected(http_client: httpx.Client) -> None:
    """US-01.1 AC-10: DOB earlier than 1900-01-01 or > 120 years before UTC today returns 422 and creates no user."""
    over_120_dob = _over_120_years_dob(_today_utc()).isoformat()

    for ancient_dob in ["1899-12-31", over_120_dob, "1800-01-01"]:
        email = unique_email("dob.ancient")
        password = "SecurePass123"
        resp = post_register(
            http_client,
            full_name="Ancient DOB User",
            email=email,
            password=password,
            date_of_birth=ancient_dob,
        )
        err = assert_error_envelope(resp, 422, "VALIDATION_ERROR")
        assert_field_error(
            err,
            "date_of_birth",
            expected_reason=(
                "Date of birth is outside the acceptable range "
                "(must be on or after 1900-01-01 and within the last 120 years)."
            ),
        )
        _assert_not_registered(http_client, email, password)


def test_us_01_2_ac1_customer_login_case_insensitive_and_audited(
    http_client: httpx.Client,
    admin_token: str,
) -> None:
    """US-01.2 AC-1: Customer logs in with mixed-case email, gets JWT and DOB, audit log recorded."""
    email = unique_email("login")
    password = "SecurePass123"
    dob = "1992-03-14"
    user = register_customer(
        http_client,
        full_name="Login User",
        email=email,
        password=password,
        date_of_birth=dob,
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
    assert data["user"]["date_of_birth"] == dob
    assert password not in resp.text

    logs = fetch_audit_logs(
        http_client,
        admin_token,
        action="login_succeeded",
        actor_id=user["id"],
    )
    assert any(item["outcome"] == "success" for item in logs["items"])
    assert dob not in str(logs)


def test_us_01_2_ac2_admin_login_succeeds(http_client: httpx.Client) -> None:
    """US-01.2 AC-2 & US-01.3 AC-2: Seeded admin logs in cleanly with role admin and date_of_birth null."""
    admin_email, admin_password = get_admin_credentials()
    data = login_user(http_client, admin_email, admin_password)
    assert data["access_token"]
    assert data["user"]["role"] == "admin"
    assert "date_of_birth" in data["user"]
    assert data["user"]["date_of_birth"] is None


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


def test_us_01_3_ac1_to_ac4_auth_me_profile_legacy_null_dob_and_invalid_tokens(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-01.3 AC-1..4: /auth/me returns customer DOB and legacy admin null DOB, blocks mutations and invalid tokens."""
    cust_dob = "1995-05-15"
    cust = make_customer("Profile Holder", date_of_birth=cust_dob)

    # AC-1: Authenticated customer profile includes own date_of_birth and omits password hashes
    resp_cust = http_client.get("/api/v1/auth/me", headers=cust["headers"])
    assert resp_cust.status_code == 200
    profile = resp_cust.json()
    assert profile["id"] == cust["user"]["id"]
    assert profile["email"] == cust["email"]
    assert profile["full_name"] == "Profile Holder"
    assert profile["date_of_birth"] == cust_dob
    assert profile["role"] == "customer"
    assert_utc_timestamp(profile["created_at"])
    assert "password" not in resp_cust.text.lower()

    # Read-only DOB in MVP: self-service mutation endpoints must not exist
    for method in ("PATCH", "PUT"):
        mut_resp = http_client.request(
            method,
            "/api/v1/auth/me",
            headers=cust["headers"],
            json={"date_of_birth": "1990-01-01"},
        )
        assert mut_resp.status_code in {404, 405}, (
            f"Expected {method} /api/v1/auth/me to be rejected, got {mut_resp.status_code}"
        )

    # AC-2: Seeded admin (legacy account without stored DOB) returns date_of_birth: null cleanly
    resp_admin = http_client.get("/api/v1/auth/me", headers=auth_headers(admin_token))
    assert resp_admin.status_code == 200
    admin_profile = resp_admin.json()
    assert admin_profile["role"] == "admin"
    assert "date_of_birth" in admin_profile
    assert admin_profile["date_of_birth"] is None

    # AC-3: Unauthenticated caller gets 401 and no profile/DOB data
    unauth_resp = http_client.get("/api/v1/auth/me")
    assert_error_envelope(unauth_resp, 401, "UNAUTHENTICATED")
    assert "date_of_birth" not in unauth_resp.text
    assert cust_dob not in unauth_resp.text

    # AC-4: Malformed and tampered tokens get 401 and no profile/DOB data
    malformed_resp = http_client.get(
        "/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
    )
    assert_error_envelope(malformed_resp, 401, {"INVALID_TOKEN", "UNAUTHENTICATED"})
    assert cust_dob not in malformed_resp.text

    tampered = cust["token"][:-4] + "XXXX"
    tampered_resp = http_client.get("/api/v1/auth/me", headers=auth_headers(tampered))
    assert_error_envelope(tampered_resp, 401, {"INVALID_TOKEN", "UNAUTHENTICATED"})
    assert cust_dob not in tampered_resp.text


def test_us_01_3_ac5_cross_customer_dob_pii_isolation(
    http_client: httpx.Client,
    make_customer,
    admin_token: str,
) -> None:
    """US-01.3 AC-5: Alice only sees own DOB on /auth/me; Bob's DOB never leaks in API responses, JWTs, admin accounts, or audit logs."""
    alice_dob = "1995-05-15"
    bob_dob = "1990-08-20"
    alice = make_customer("Alice Isolation", date_of_birth=alice_dob)
    bob = make_customer("Bob Isolation", date_of_birth=bob_dob)

    # JWT payloads must not carry date_of_birth PII
    alice_claims = decode_jwt_payload(alice["token"])
    bob_claims = decode_jwt_payload(bob["token"])
    assert "date_of_birth" not in alice_claims
    assert alice_dob not in str(alice_claims)
    assert "date_of_birth" not in bob_claims
    assert bob_dob not in str(bob_claims)

    # Set up accounts and a cross-customer transfer Alice -> Bob
    alice_acc = open_account(http_client, alice["token"], "checking")
    bob_acc = open_account(http_client, bob["token"], "checking")
    deposit_funds(http_client, alice["token"], alice_acc["id"], "100.00")
    transfer_data = execute_transfer(
        http_client,
        alice["token"],
        source_account_id=alice_acc["id"],
        destination_account_number=bob_acc["account_number"],
        amount="25.00",
        idempotency_key=unique_key("pii-iso"),
        description="Transfer to Bob",
    )

    # Transfer response must never expose either customer's DOB
    transfer_text = str(transfer_data)
    assert "date_of_birth" not in transfer_text
    assert alice_dob not in transfer_text
    assert bob_dob not in transfer_text

    # Alice's /auth/me shows only Alice's DOB, never Bob's
    alice_me = http_client.get("/api/v1/auth/me", headers=alice["headers"])
    assert alice_me.status_code == 200
    assert alice_me.json()["date_of_birth"] == alice_dob
    assert bob_dob not in alice_me.text

    # Alice's customer-facing banking responses must never include date_of_birth or Bob's DOB
    for resp in [
        http_client.get("/api/v1/accounts", headers=alice["headers"]),
        http_client.get(f"/api/v1/accounts/{alice_acc['id']}", headers=alice["headers"]),
        http_client.get(
            f"/api/v1/accounts/{alice_acc['id']}/transactions", headers=alice["headers"]
        ),
    ]:
        assert resp.status_code == 200, resp.text
        assert "date_of_birth" not in resp.text
        assert alice_dob not in resp.text
        assert bob_dob not in resp.text

    # Cross-customer denied endpoints must not leak Bob's DOB
    for denied_resp in [
        http_client.get(f"/api/v1/accounts/{bob_acc['id']}", headers=alice["headers"]),
        http_client.get(
            f"/api/v1/accounts/{bob_acc['id']}/transactions", headers=alice["headers"]
        ),
    ]:
        assert_error_envelope(denied_resp, 403, "ACCOUNT_OWNERSHIP_REQUIRED")
        assert "date_of_birth" not in denied_resp.text
        assert bob_dob not in denied_resp.text

    # Admin /api/v1/admin/accounts must also minimize PII (no date_of_birth in owner object)
    for acc_num, forbidden_dob in [
        (alice_acc["account_number"], alice_dob),
        (bob_acc["account_number"], bob_dob),
    ]:
        admin_acc_resp = http_client.get(
            "/api/v1/admin/accounts",
            params={"search": acc_num},
            headers=auth_headers(admin_token),
        )
        assert admin_acc_resp.status_code == 200, admin_acc_resp.text
        items = admin_acc_resp.json()["items"]
        assert len(items) == 1
        assert "date_of_birth" not in items[0]["owner"]
        assert "date_of_birth" not in admin_acc_resp.text
        assert forbidden_dob not in admin_acc_resp.text

    # Admin audit logs for Alice and Bob must never contain raw DOB PII
    for user_id in (alice["user"]["id"], bob["user"]["id"]):
        actor_logs = fetch_audit_logs(
            http_client, admin_token, actor_id=user_id, page_size=50
        )
        target_logs = fetch_audit_logs(
            http_client, admin_token, target_id=user_id, page_size=50
        )
        combined_text = f"{actor_logs} {target_logs}".lower()
        assert "date_of_birth" not in combined_text
        assert alice_dob not in combined_text
        assert bob_dob not in combined_text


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
