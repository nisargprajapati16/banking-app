"""Shared configuration, HTTP client helpers, and fixtures for black-box QA tests."""

from __future__ import annotations

import base64
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest

DEFAULT_BASE_URL = "http://localhost:3000"
DEFAULT_DOB = "1995-05-15"
OMIT_FIELD = object()
ISO_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")
MONEY_2DP_RE = re.compile(r"^\d+\.\d{2}$")


def _read_dotenv_fallback() -> dict[str, str]:
    env_file = Path(__file__).resolve().parent.parent / ".env"
    values: dict[str, str] = {}
    if not env_file.is_file():
        return values
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def get_base_url() -> str:
    return os.environ.get("QA_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def get_admin_credentials() -> tuple[str, str]:
    dotenv_vals = _read_dotenv_fallback()
    email = os.environ.get("QA_ADMIN_EMAIL") or dotenv_vals.get(
        "BOOTSTRAP_ADMIN_EMAIL", ""
    )
    password = os.environ.get("QA_ADMIN_PASSWORD") or dotenv_vals.get(
        "BOOTSTRAP_ADMIN_PASSWORD", ""
    )
    if not email or not password:
        raise RuntimeError(
            "QA_ADMIN_EMAIL and QA_ADMIN_PASSWORD must be set in environment or root .env"
        )
    return email, password


def unique_email(prefix: str = "qa.user") -> str:
    return f"{prefix}.{uuid.uuid4().hex[:12]}@example.com"


def unique_key(prefix: str = "qa-idem") -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


def new_http_client(timeout: float = 15.0) -> httpx.Client:
    return httpx.Client(
        base_url=get_base_url(), timeout=timeout, follow_redirects=False
    )


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def assert_utc_timestamp(value: Any) -> None:
    assert isinstance(value, str), (
        f"Expected timestamp string, got {type(value)}: {value!r}"
    )
    assert ISO_UTC_RE.match(value), f"Expected UTC ISO-8601 ending in Z, got {value!r}"


def assert_money_str(value: Any, expected: str | None = None) -> None:
    assert isinstance(value, str), (
        f"Expected 2-decimal money string, got {type(value)}: {value!r}"
    )
    assert MONEY_2DP_RE.match(value), f"Expected exact 2-decimal string, got {value!r}"
    if expected is not None:
        assert value == expected, f"Expected amount {expected!r}, got {value!r}"


def assert_error_envelope(
    response: httpx.Response,
    expected_status: int,
    expected_codes: str | set[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    assert response.status_code == expected_status, (
        f"Expected HTTP {expected_status}, got {response.status_code}: {response.text}"
    )
    body = response.json()
    assert isinstance(body, dict) and "error" in body, (
        f"Missing 'error' envelope in {body!r}"
    )
    err = body["error"]
    assert isinstance(err, dict), f"Expected 'error' object, got {err!r}"
    assert isinstance(err.get("code"), str) and err["code"], (
        f"Missing error.code in {err!r}"
    )
    assert isinstance(err.get("message"), str) and err["message"], (
        f"Missing error.message in {err!r}"
    )
    assert isinstance(err.get("details"), list), (
        f"Expected error.details list in {err!r}"
    )
    if expected_codes is not None:
        codes = (
            {expected_codes} if isinstance(expected_codes, str) else set(expected_codes)
        )
        assert err["code"] in codes, (
            f"Expected error code in {codes}, got {err['code']!r} ({err})"
        )
    return err


def decode_jwt_payload(token: str) -> dict[str, Any]:
    """Decode JWT payload claims without verifying signature (black-box inspection only)."""
    parts = token.split(".")
    assert len(parts) == 3, f"Expected 3-part JWT, got {len(parts)} parts"
    payload_b64 = parts[1] + "=" * (-len(parts[1]) % 4)
    decoded = base64.urlsafe_b64decode(payload_b64).decode("utf-8")
    payload = json.loads(decoded)
    assert isinstance(payload, dict), f"Expected JWT JSON object, got {type(payload)}"
    return payload


def assert_field_error(
    err: dict[str, Any],
    field: str,
    *,
    expected_reason: str | None = None,
    reason_substring: str | None = None,
) -> dict[str, Any]:
    """Assert that a validation error envelope includes a detail matching the target field."""
    matching = [
        detail
        for detail in err.get("details", [])
        if isinstance(detail, dict) and detail.get("field") == field
    ]
    assert matching, f"Expected validation detail for field {field!r}, got {err!r}"
    if expected_reason is not None:
        assert any(d.get("reason") == expected_reason for d in matching), (
            f"Expected field {field!r} reason {expected_reason!r}, got {matching!r}"
        )
    if reason_substring is not None:
        assert any(
            reason_substring.lower() in str(d.get("reason", "")).lower()
            for d in matching
        ), (
            f"Expected field {field!r} reason containing {reason_substring!r}, got {matching!r}"
        )
    return matching[0]


def post_register(
    client: httpx.Client,
    *,
    full_name: Any = "QA Customer",
    email: Any = None,
    password: Any = "SecurePass123",
    date_of_birth: Any = DEFAULT_DOB,
    extra_fields: dict[str, Any] | None = None,
) -> httpx.Response:
    """Submit a raw POST /api/v1/auth/register request with optional field overrides/omissions."""
    payload: dict[str, Any] = {}
    if full_name is not OMIT_FIELD:
        payload["full_name"] = full_name
    if email is not OMIT_FIELD:
        payload["email"] = email if email is not None else unique_email()
    if date_of_birth is not OMIT_FIELD:
        payload["date_of_birth"] = date_of_birth
    if password is not OMIT_FIELD:
        payload["password"] = password
    if extra_fields:
        payload.update(extra_fields)
    return client.post("/api/v1/auth/register", json=payload)


def register_customer(
    client: httpx.Client,
    *,
    full_name: str = "QA Customer",
    email: str | None = None,
    password: str = "SecurePass123",
    date_of_birth: Any = DEFAULT_DOB,
) -> dict[str, Any]:
    target_email = email or unique_email()
    resp = post_register(
        client,
        full_name=full_name,
        email=target_email,
        password=password,
        date_of_birth=date_of_birth,
    )
    assert resp.status_code == 201, (
        f"Registration failed: {resp.status_code} {resp.text}"
    )
    return resp.json()["user"]


def login_user(client: httpx.Client, email: str, password: str) -> dict[str, Any]:
    resp = client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert resp.status_code == 200, (
        f"Login failed for {email}: {resp.status_code} {resp.text}"
    )
    return resp.json()


def open_account(
    client: httpx.Client,
    token: str,
    account_type: str = "checking",
    nickname: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"account_type": account_type}
    if nickname is not None:
        payload["nickname"] = nickname
    resp = client.post("/api/v1/accounts", json=payload, headers=auth_headers(token))
    assert resp.status_code == 201, (
        f"Open account failed: {resp.status_code} {resp.text}"
    )
    return resp.json()


def deposit_funds(
    client: httpx.Client,
    token: str,
    account_id: str,
    amount: str | float,
    description: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"amount": amount}
    if description is not None:
        payload["description"] = description
    resp = client.post(
        f"/api/v1/accounts/{account_id}/deposit",
        json=payload,
        headers=auth_headers(token),
    )
    assert resp.status_code == 201, f"Deposit failed: {resp.status_code} {resp.text}"
    return resp.json()


def withdraw_funds(
    client: httpx.Client,
    token: str,
    account_id: str,
    amount: str | float,
    description: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {"amount": amount}
    if description is not None:
        payload["description"] = description
    resp = client.post(
        f"/api/v1/accounts/{account_id}/withdraw",
        json=payload,
        headers=auth_headers(token),
    )
    assert resp.status_code == 201, f"Withdraw failed: {resp.status_code} {resp.text}"
    return resp.json()


def execute_transfer(
    client: httpx.Client,
    token: str,
    *,
    source_account_id: str,
    amount: str | float,
    idempotency_key: str,
    destination_account_id: str | None = None,
    destination_account_number: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "source_account_id": source_account_id,
        "amount": amount,
    }
    if destination_account_id is not None:
        payload["destination_account_id"] = destination_account_id
    if destination_account_number is not None:
        payload["destination_account_number"] = destination_account_number
    if description is not None:
        payload["description"] = description

    headers = {**auth_headers(token), "Idempotency-Key": idempotency_key}
    resp = client.post("/api/v1/transfers", json=payload, headers=headers)
    assert resp.status_code == 201, f"Transfer failed: {resp.status_code} {resp.text}"
    return resp.json()


def freeze_account_as_admin(
    client: httpx.Client,
    admin_token: str,
    account_id: str,
    reason: str = "QA compliance freeze",
) -> dict[str, Any]:
    resp = client.post(
        f"/api/v1/admin/accounts/{account_id}/freeze",
        json={"reason": reason},
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 200, f"Freeze failed: {resp.status_code} {resp.text}"
    return resp.json()


def unfreeze_account_as_admin(
    client: httpx.Client,
    admin_token: str,
    account_id: str,
    reason: str = "QA verification complete",
) -> dict[str, Any]:
    resp = client.post(
        f"/api/v1/admin/accounts/{account_id}/unfreeze",
        json={"reason": reason},
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 200, f"Unfreeze failed: {resp.status_code} {resp.text}"
    return resp.json()


def fetch_audit_logs(
    client: httpx.Client,
    admin_token: str,
    **params: Any,
) -> dict[str, Any]:
    resp = client.get(
        "/api/v1/admin/audit-logs",
        params=params,
        headers=auth_headers(admin_token),
    )
    assert resp.status_code == 200, (
        f"Audit log fetch failed: {resp.status_code} {resp.text}"
    )
    return resp.json()


@pytest.fixture(scope="session")
def base_url() -> str:
    return get_base_url()


@pytest.fixture
def http_client() -> httpx.Client:
    with new_http_client() as client:
        yield client


@pytest.fixture(scope="session")
def admin_session() -> dict[str, Any]:
    email, password = get_admin_credentials()
    with new_http_client() as client:
        data = login_user(client, email, password)
        assert data["user"]["role"] == "admin"
        return data


@pytest.fixture
def admin_token(admin_session: dict[str, Any]) -> str:
    return admin_session["access_token"]


@pytest.fixture
def make_customer(http_client: httpx.Client):
    """Factory creating a freshly registered, logged-in customer with unique email."""

    def _factory(
        full_name: str = "QA Customer",
        password: str = "SecurePass123",
        date_of_birth: str = DEFAULT_DOB,
    ) -> dict[str, Any]:
        email = unique_email()
        user = register_customer(
            http_client,
            full_name=full_name,
            email=email,
            password=password,
            date_of_birth=date_of_birth,
        )
        login_data = login_user(http_client, email, password)
        return {
            "email": email,
            "password": password,
            "date_of_birth": user["date_of_birth"],
            "user": user,
            "token": login_data["access_token"],
            "headers": auth_headers(login_data["access_token"]),
        }

    return _factory
