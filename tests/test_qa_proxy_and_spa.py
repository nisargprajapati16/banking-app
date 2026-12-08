"""Black-box QA tests for Nginx reverse proxy and React SPA HTML routes."""

from __future__ import annotations

import httpx
import pytest


@pytest.mark.parametrize("spa_path", ["/", "/login", "/register", "/dashboard"])
def test_spa_html_routes_served(http_client: httpx.Client, spa_path: str) -> None:
    """Verify SPA routes return 200 HTML shell containing React root mount."""
    resp = http_client.get(spa_path)
    assert resp.status_code == 200, (
        f"Expected 200 for {spa_path}, got {resp.status_code}"
    )
    content_type = resp.headers.get("content-type", "")
    assert "text/html" in content_type.lower(), (
        f"Expected text/html for {spa_path}, got {content_type!r}"
    )
    assert '<div id="root">' in resp.text or "<div id='root'>" in resp.text, (
        f"Expected React root element in {spa_path} HTML body"
    )


def test_health_endpoint_via_nginx_proxy(http_client: httpx.Client) -> None:
    """Verify /api/v1/health is proxied cleanly to backend and reports database connected."""
    resp = http_client.get("/api/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data == {"status": "ok", "database": "connected"}
