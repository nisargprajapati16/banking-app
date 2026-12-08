"""Black-box QA tests for Module 07 — UI Appearance & Theming (US-07.1).

Strictly black-box HTTP checks against QA_BASE_URL plus isolated Node ``vm``
execution of the exact inline anti-FOUC boot script served by the live app.
Zero imports from ``backend/`` or ``frontend/`` source trees.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from html.parser import HTMLParser
from typing import Any

import httpx
import pytest

from conftest import (
    assert_error_envelope,
    auth_headers,
    get_admin_credentials,
    login_user,
    open_account,
)

SPA_ROUTES = [
    "/",
    "/login",
    "/register",
    "/dashboard",
    "/transfers",
    "/admin/accounts",
    "/admin/audit-logs",
]

CORRUPTED_THEME_VALUES = [
    "sepia",
    "",
    "DARK",
    "null",
    "{}",
    "   ",
    "system",
]


class _SpaHtmlInspector(HTMLParser):
    """Lightweight stdlib HTML parser for served SPA shell inspection."""

    def __init__(self) -> None:
        super().__init__()
        self.body_classes: list[str] = []
        self.stylesheet_hrefs: list[str] = []
        self.module_script_srcs: list[str] = []
        self.inline_head_scripts: list[str] = []
        self.has_root_div: bool = False
        self._in_head: bool = False
        self._in_inline_head_script: bool = False
        self._current_script_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        tag_lower = tag.lower()

        if tag_lower == "head":
            self._in_head = True
        elif tag_lower == "body":
            self.body_classes = attr_map.get("class", "").split()
        elif tag_lower == "div" and attr_map.get("id") == "root":
            self.has_root_div = True
        elif tag_lower == "link":
            rel_tokens = attr_map.get("rel", "").lower().split()
            href = attr_map.get("href", "")
            if "stylesheet" in rel_tokens and href:
                self.stylesheet_hrefs.append(href)
        elif tag_lower == "script":
            src = attr_map.get("src", "")
            script_type = attr_map.get("type", "").lower()
            if src:
                if script_type == "module":
                    self.module_script_srcs.append(src)
            elif self._in_head and script_type in ("", "text/javascript"):
                self._in_inline_head_script = True
                self._current_script_chunks = []

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower == "head":
            self._in_head = False
        elif tag_lower == "script" and self._in_inline_head_script:
            self.inline_head_scripts.append("".join(self._current_script_chunks))
            self._in_inline_head_script = False
            self._current_script_chunks = []

    def handle_data(self, data: str) -> None:
        if self._in_inline_head_script:
            self._current_script_chunks.append(data)


def _parse_spa_html(html: str) -> _SpaHtmlInspector:
    parser = _SpaHtmlInspector()
    parser.feed(html)
    parser.close()
    return parser


def _extract_theme_boot_script(html: str) -> tuple[str, _SpaHtmlInspector]:
    parsed = _parse_spa_html(html)
    matching = [s for s in parsed.inline_head_scripts if "banking_theme" in s]
    assert len(matching) == 1, (
        "Expected exactly 1 inline pre-paint theme boot <script> in <head> "
        f"referencing 'banking_theme', found {len(matching)}"
    )
    return matching[0], parsed


def _run_boot_script_in_node_vm(
    script: str,
    *,
    stored_value: str | None = None,
    storage_mode: str = "normal",
    match_media_mode: str = "light",
) -> dict[str, Any]:
    """Execute the live-served inline boot script inside an isolated Node vm sandbox."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("node CLI not available on PATH for black-box inline script execution")

    runner_js = r"""
const fs = require("fs");
const vm = require("vm");

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const classes = new Set();
const accessedKeys = [];

const classList = {
  toggle(name, force) {
    if (force === undefined) {
      if (classes.has(name)) {
        classes.delete(name);
        return false;
      }
      classes.add(name);
      return true;
    }
    if (force) {
      classes.add(name);
      return true;
    }
    classes.delete(name);
    return false;
  },
  add(name) {
    classes.add(name);
  },
  remove(name) {
    classes.delete(name);
  },
  contains(name) {
    return classes.has(name);
  },
};

const root = {
  classList,
  dataset: {},
  style: {},
};

const win = {
  document: { documentElement: root },
};
win.window = win;
win.self = win;
win.globalThis = win;

if (payload.storageMode === "normal") {
  win.localStorage = {
    getItem(key) {
      accessedKeys.push(key);
      return key === "banking_theme" ? payload.storedValue : null;
    },
  };
} else if (payload.storageMode === "throw_get") {
  win.localStorage = {
    getItem(key) {
      accessedKeys.push(key);
      const err = new Error("Storage access blocked");
      err.name = "SecurityError";
      throw err;
    },
  };
} else if (payload.storageMode === "throw_property") {
  Object.defineProperty(win, "localStorage", {
    configurable: true,
    enumerable: true,
    get() {
      const err = new Error("localStorage unavailable in strict privacy mode");
      err.name = "SecurityError";
      throw err;
    },
  });
} else if (payload.storageMode === "undefined") {
  win.localStorage = undefined;
}

if (payload.matchMediaMode === "dark") {
  win.matchMedia = (query) => ({
    matches: query === "(prefers-color-scheme: dark)",
    media: query,
  });
} else if (payload.matchMediaMode === "light") {
  win.matchMedia = (query) => ({
    matches: false,
    media: query,
  });
} else if (payload.matchMediaMode === "undefined") {
  win.matchMedia = undefined;
} else if (payload.matchMediaMode === "throw") {
  win.matchMedia = () => {
    throw new Error("matchMedia threw unexpectedly");
  };
} else if (payload.matchMediaMode === "returns_null") {
  win.matchMedia = () => null;
}

let threw = false;
let errorMessage = null;
try {
  const ctx = vm.createContext(win);
  vm.runInContext(payload.script, ctx, { timeout: 2000 });
} catch (err) {
  threw = true;
  errorMessage = err && err.stack ? String(err.stack) : String(err);
}

process.stdout.write(
  JSON.stringify({
    threw,
    errorMessage,
    hasDarkClass: classes.has("dark"),
    classes: Array.from(classes),
    datasetTheme: root.dataset.theme ?? null,
    colorScheme: root.style.colorScheme ?? null,
    accessedKeys,
  })
);
"""
    proc = subprocess.run(
        [node_bin, "-e", runner_js],
        input=json.dumps(
            {
                "script": script,
                "storedValue": stored_value,
                "storageMode": storage_mode,
                "matchMediaMode": match_media_mode,
            }
        ),
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert proc.returncode == 0, (
        f"Node vm runner failed (rc={proc.returncode}): {proc.stderr}"
    )
    return json.loads(proc.stdout)


# ---------------------------------------------------------------------------
# Positive Scenarios (US-07.1)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("spa_path", SPA_ROUTES)
def test_us_07_1_positive_spa_routes_serve_antifouc_boot_script_and_dark_body(
    http_client: httpx.Client,
    spa_path: str,
) -> None:
    """All SPA routes serve 200 HTML with pre-paint anti-FOUC script & dark body tokens."""
    resp = http_client.get(spa_path)
    assert resp.status_code == 200, f"Expected 200 for {spa_path}, got {resp.status_code}"
    content_type = resp.headers.get("content-type", "")
    assert "text/html" in content_type.lower(), (
        f"Expected text/html for {spa_path}, got {content_type!r}"
    )

    boot_script, parsed = _extract_theme_boot_script(resp.text)
    assert parsed.has_root_div, f"Missing <div id='root'> on {spa_path}"

    # Verify required anti-FOUC theme boot script markers
    assert "banking_theme" in boot_script
    assert "prefers-color-scheme: dark" in boot_script
    assert (
        'classList.toggle("dark"' in boot_script
        or "classList.toggle('dark'" in boot_script
    ), f"Expected classList.toggle('dark', ...) in boot script on {spa_path}"
    assert "dataset.theme" in boot_script
    assert "colorScheme" in boot_script

    # Verify pre-paint ordering (inline boot script appears before #root mount)
    assert resp.text.index("banking_theme") < resp.text.index('id="root"'), (
        f"Anti-FOUC boot script must appear before #root on {spa_path}"
    )

    # Verify dark-mode body utility classes
    assert "dark:bg-slate-950" in parsed.body_classes, (
        f"Expected 'dark:bg-slate-950' on <body> for {spa_path}, got {parsed.body_classes}"
    )
    assert "dark:text-slate-100" in parsed.body_classes, (
        f"Expected 'dark:text-slate-100' on <body> for {spa_path}, got {parsed.body_classes}"
    )


def test_us_07_1_ac4_positive_boot_script_respects_os_dark_preference(
    http_client: httpx.Client,
) -> None:
    """AC-4: No stored preference + OS dark -> dark class, dataset.theme='dark', colorScheme='dark'."""
    resp = http_client.get("/login")
    assert resp.status_code == 200
    boot_script, _ = _extract_theme_boot_script(resp.text)

    result = _run_boot_script_in_node_vm(
        boot_script,
        stored_value=None,
        storage_mode="normal",
        match_media_mode="dark",
    )
    assert not result["threw"], f"Boot script threw unexpectedly: {result['errorMessage']}"
    assert result["hasDarkClass"] is True
    assert result["datasetTheme"] == "dark"
    assert result["colorScheme"] == "dark"
    assert "banking_theme" in result["accessedKeys"]


@pytest.mark.parametrize("match_media_mode", ["light", "undefined"])
def test_us_07_1_ac5_positive_boot_script_defaults_to_light_when_os_light_or_unspecified(
    http_client: httpx.Client,
    match_media_mode: str,
) -> None:
    """AC-5: No stored preference + OS light/unspecified -> light mode without 'dark' class."""
    resp = http_client.get("/login")
    assert resp.status_code == 200
    boot_script, _ = _extract_theme_boot_script(resp.text)

    result = _run_boot_script_in_node_vm(
        boot_script,
        stored_value=None,
        storage_mode="normal",
        match_media_mode=match_media_mode,
    )
    assert not result["threw"], f"Boot script threw unexpectedly: {result['errorMessage']}"
    assert result["hasDarkClass"] is False
    assert result["datasetTheme"] == "light"
    assert result["colorScheme"] == "light"


@pytest.mark.parametrize(
    ("stored_value", "match_media_mode", "expected_dark", "expected_theme"),
    [
        ("light", "dark", False, "light"),
        ("dark", "light", True, "dark"),
    ],
)
def test_us_07_1_ac6_positive_explicit_stored_preference_overrides_os_preference(
    http_client: httpx.Client,
    stored_value: str,
    match_media_mode: str,
    expected_dark: bool,
    expected_theme: str,
) -> None:
    """AC-6: Explicit stored 'light' overrides OS dark; explicit stored 'dark' overrides OS light."""
    resp = http_client.get("/login")
    assert resp.status_code == 200
    boot_script, _ = _extract_theme_boot_script(resp.text)

    result = _run_boot_script_in_node_vm(
        boot_script,
        stored_value=stored_value,
        storage_mode="normal",
        match_media_mode=match_media_mode,
    )
    assert not result["threw"], f"Boot script threw unexpectedly: {result['errorMessage']}"
    assert result["hasDarkClass"] is expected_dark
    assert result["datasetTheme"] == expected_theme
    assert result["colorScheme"] == expected_theme


def test_us_07_1_ac1_ac2_ac7_ac8_positive_served_css_and_bundle_support_dark_mode_and_toggle(
    http_client: httpx.Client,
) -> None:
    """AC-1/AC-2/AC-7/AC-8: Live served CSS & JS bundle load cleanly with dark styles and accessible theme toggle."""
    root_resp = http_client.get("/")
    assert root_resp.status_code == 200
    parsed = _parse_spa_html(root_resp.text)

    if parsed.stylesheet_hrefs:
        # Production build served via Nginx (/assets/*.css & /assets/*.js)
        css_chunks: list[str] = []
        for href in parsed.stylesheet_hrefs:
            css_resp = http_client.get(href)
            assert css_resp.status_code == 200, (
                f"Expected 200 for stylesheet {href}, got {css_resp.status_code}"
            )
            assert "text/css" in css_resp.headers.get("content-type", "").lower(), (
                f"Expected text/css for {href}, got {css_resp.headers.get('content-type')!r}"
            )
            css_chunks.append(css_resp.text)
        combined_css = "\n".join(css_chunks)

        assert parsed.module_script_srcs, (
            "Expected at least one module script asset in production index.html"
        )
        js_chunks: list[str] = []
        for src in parsed.module_script_srcs:
            js_resp = http_client.get(src)
            assert js_resp.status_code == 200, (
                f"Expected 200 for bundle {src}, got {js_resp.status_code}"
            )
            js_chunks.append(js_resp.text)
        combined_js = "\n".join(js_chunks)
    else:
        # Vite dev server mode (/src/index.css & ES module graph)
        assert any("/src/main.tsx" in src for src in parsed.module_script_srcs), (
            "Expected either production /assets/*.css or Vite dev /src/main.tsx in HTML"
        )
        css_resp = http_client.get("/src/index.css")
        assert css_resp.status_code == 200, (
            f"Expected 200 for Vite /src/index.css, got {css_resp.status_code}"
        )
        combined_css = css_resp.text

        vite_module_paths = [
            "/src/main.tsx",
            "/src/App.tsx",
            "/src/utils/theme.ts",
            "/src/context/ThemeContext.tsx",
            "/src/components/ThemeToggle.tsx",
            "/src/components/Layout.tsx",
            "/src/pages/LoginPage.tsx",
            "/src/pages/RegisterPage.tsx",
        ]
        js_chunks = []
        for mod_path in vite_module_paths:
            mod_resp = http_client.get(mod_path)
            assert mod_resp.status_code == 200, (
                f"Expected 200 for served module {mod_path}, got {mod_resp.status_code}"
            )
            js_chunks.append(mod_resp.text)
        combined_js = "\n".join(js_chunks)

    # Verify dark-mode CSS rules & native color-scheme support (AC-8)
    assert re.search(r"color-scheme\s*:\s*light", combined_css), (
        "Expected light color-scheme CSS rule in served stylesheet"
    )
    assert re.search(r"color-scheme\s*:\s*dark", combined_css), (
        "Expected dark color-scheme CSS rule in served stylesheet"
    )
    assert re.search(r"\.dark\b", combined_css), (
        "Expected class-based .dark selectors in served stylesheet"
    )
    assert "bg-slate-950" in combined_css and "bg-slate-900" in combined_css, (
        "Expected Tailwind dark slate canvas/surface utilities in served stylesheet"
    )

    # Verify accessible theme toggle & persistence markers in served JS bundle (AC-1, AC-2, AC-7)
    assert "theme-toggle" in combined_js, (
        "Expected data-testid='theme-toggle' in served frontend bundle"
    )
    assert "banking_theme" in combined_js, (
        "Expected 'banking_theme' storage key in served frontend bundle"
    )
    assert "aria-pressed" in combined_js, (
        "Expected aria-pressed accessibility attribute in served frontend bundle"
    )
    assert "Switch to light mode" in combined_js and "Switch to dark mode" in combined_js, (
        "Expected accessible light/dark toggle labels in served frontend bundle"
    )


# ---------------------------------------------------------------------------
# Negative Scenarios (US-07.1)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("corrupted_value", CORRUPTED_THEME_VALUES)
@pytest.mark.parametrize(
    ("match_media_mode", "expected_dark", "expected_theme"),
    [
        ("dark", True, "dark"),
        ("light", False, "light"),
    ],
)
def test_us_07_1_ac9_negative_corrupted_stored_theme_ignored_and_falls_back(
    http_client: httpx.Client,
    corrupted_value: str,
    match_media_mode: str,
    expected_dark: bool,
    expected_theme: str,
) -> None:
    """AC-9: Unsupported/corrupted localStorage['banking_theme'] values are ignored cleanly."""
    resp = http_client.get("/login")
    assert resp.status_code == 200
    boot_script, _ = _extract_theme_boot_script(resp.text)

    result = _run_boot_script_in_node_vm(
        boot_script,
        stored_value=corrupted_value,
        storage_mode="normal",
        match_media_mode=match_media_mode,
    )
    assert not result["threw"], (
        f"Boot script threw for corrupted stored value {corrupted_value!r}: "
        f"{result['errorMessage']}"
    )
    assert result["hasDarkClass"] is expected_dark
    assert result["datasetTheme"] == expected_theme
    assert result["colorScheme"] == expected_theme


@pytest.mark.parametrize(
    ("storage_mode", "match_media_mode", "expected_dark", "expected_theme"),
    [
        ("throw_get", "dark", True, "dark"),
        ("throw_get", "light", False, "light"),
        ("throw_property", "dark", True, "dark"),
        ("throw_property", "light", False, "light"),
        ("undefined", "dark", True, "dark"),
        ("throw_get", "throw", False, "light"),
        ("throw_property", "undefined", False, "light"),
        ("throw_get", "returns_null", False, "light"),
    ],
)
def test_us_07_1_ac10_negative_blocked_storage_or_missing_matchmedia_does_not_throw(
    http_client: httpx.Client,
    storage_mode: str,
    match_media_mode: str,
    expected_dark: bool,
    expected_theme: str,
) -> None:
    """AC-10: Blocked localStorage (SecurityError) and/or unavailable matchMedia degrade safely."""
    resp = http_client.get("/login")
    assert resp.status_code == 200
    boot_script, _ = _extract_theme_boot_script(resp.text)

    result = _run_boot_script_in_node_vm(
        boot_script,
        stored_value=None,
        storage_mode=storage_mode,
        match_media_mode=match_media_mode,
    )
    assert not result["threw"], (
        f"Boot script threw under storage={storage_mode!r}, matchMedia={match_media_mode!r}: "
        f"{result['errorMessage']}"
    )
    assert result["hasDarkClass"] is expected_dark
    assert result["datasetTheme"] == expected_theme
    assert result["colorScheme"] == expected_theme


def test_us_07_1_ac11_negative_theme_isolation_preserves_auth_rbac_and_health(
    http_client: httpx.Client,
    make_customer,
) -> None:
    """AC-11: Customer -> logout -> Admin -> logout transitions enforce strict auth/RBAC isolation."""
    # 1. Verify health endpoint unaffected
    health_before = http_client.get("/api/v1/health")
    assert health_before.status_code == 200
    assert health_before.json() == {"status": "ok", "database": "connected"}

    # 2. Customer session active: allowed on customer routes, denied on admin routes, no theme field stored server-side
    customer = make_customer(full_name="Theme Isolation Customer")
    cust_headers = customer["headers"]

    me_cust = http_client.get("/api/v1/auth/me", headers=cust_headers)
    assert me_cust.status_code == 200
    me_cust_body = me_cust.json()
    assert me_cust_body["role"] == "customer"
    assert "theme" not in me_cust_body

    account = open_account(http_client, customer["token"], account_type="checking")
    assert account["status"] == "active"

    cust_admin_attempt = http_client.get("/api/v1/admin/accounts", headers=cust_headers)
    assert_error_envelope(cust_admin_attempt, 403)

    cust_audit_attempt = http_client.get("/api/v1/admin/audit-logs", headers=cust_headers)
    assert_error_envelope(cust_audit_attempt, 403)

    # 3. Customer logout immediately revokes token (no residual session access)
    logout_cust = http_client.post("/api/v1/auth/logout", headers=cust_headers)
    assert logout_cust.status_code == 200

    revoked_me = http_client.get("/api/v1/auth/me", headers=cust_headers)
    assert_error_envelope(revoked_me, 401)

    revoked_accounts = http_client.get("/api/v1/accounts", headers=cust_headers)
    assert_error_envelope(revoked_accounts, 401)

    # 4. Separate Admin login (dedicated session so shared admin_session fixture remains valid)
    admin_email, admin_password = get_admin_credentials()
    dedicated_admin = login_user(http_client, admin_email, admin_password)
    dedicated_admin_headers = auth_headers(dedicated_admin["access_token"])

    me_admin = http_client.get("/api/v1/auth/me", headers=dedicated_admin_headers)
    assert me_admin.status_code == 200
    me_admin_body = me_admin.json()
    assert me_admin_body["role"] == "admin"
    assert "theme" not in me_admin_body

    admin_accounts = http_client.get(
        "/api/v1/admin/accounts", headers=dedicated_admin_headers
    )
    assert admin_accounts.status_code == 200

    # Admin still blocked from customer-only /api/v1/accounts
    admin_customer_route = http_client.get(
        "/api/v1/accounts", headers=dedicated_admin_headers
    )
    assert_error_envelope(admin_customer_route, 403)

    # 5. Admin logout immediately revokes admin token
    logout_admin = http_client.post(
        "/api/v1/auth/logout", headers=dedicated_admin_headers
    )
    assert logout_admin.status_code == 200

    revoked_admin_accounts = http_client.get(
        "/api/v1/admin/accounts", headers=dedicated_admin_headers
    )
    assert_error_envelope(revoked_admin_accounts, 401)

    # 6. Customer can re-login cleanly and SPA + health remain healthy
    relogin_cust = login_user(http_client, customer["email"], customer["password"])
    assert relogin_cust["user"]["role"] == "customer"
    relogin_me = http_client.get(
        "/api/v1/auth/me", headers=auth_headers(relogin_cust["access_token"])
    )
    assert relogin_me.status_code == 200

    health_after = http_client.get("/api/v1/health")
    assert health_after.status_code == 200
    assert health_after.json() == {"status": "ok", "database": "connected"}
