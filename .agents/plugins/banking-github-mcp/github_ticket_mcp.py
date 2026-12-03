#!/usr/bin/env python3
"""Minimal zero-dependency Python stdio MCP server for GitHub Issues & PRs.

Speaks JSON-RPC 2.0 over newline-delimited stdin/stdout per the Model Context
Protocol (MCP) specification and calls GitHub's REST API using GITHUB_TOKEN.
"""

from __future__ import annotations

import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SERVER_INFO = {"name": "github-tickets", "version": "1.0.0"}
DEFAULT_PROTOCOL_VERSION = "2024-11-05"
GITHUB_API_BASE = "https://api.github.com"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_tickets",
        "description": "List GitHub issues in a repository.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner"},
                "repo": {"type": "string", "description": "Repository name"},
                "state": {
                    "type": "string",
                    "enum": ["open", "closed", "all"],
                    "default": "open",
                },
                "per_page": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 20,
                },
            },
            "required": ["owner", "repo"],
        },
    },
    {
        "name": "create_ticket",
        "description": "Create a new GitHub Issue (ticket) in a repository.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner"},
                "repo": {"type": "string", "description": "Repository name"},
                "title": {"type": "string", "description": "Issue title"},
                "body": {"type": "string", "description": "Markdown issue body"},
                "labels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional labels to apply",
                },
            },
            "required": ["owner", "repo", "title"],
        },
    },
    {
        "name": "comment_ticket",
        "description": "Add a comment to a GitHub Issue or Pull Request.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner"},
                "repo": {"type": "string", "description": "Repository name"},
                "issue_number": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Issue or PR number",
                },
                "body": {"type": "string", "description": "Markdown comment body"},
            },
            "required": ["owner", "repo", "issue_number", "body"],
        },
    },
    {
        "name": "update_ticket",
        "description": "Update an existing GitHub Issue (state, title, body, labels).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner"},
                "repo": {"type": "string", "description": "Repository name"},
                "issue_number": {"type": "integer", "minimum": 1},
                "state": {"type": "string", "enum": ["open", "closed"]},
                "title": {"type": "string"},
                "body": {"type": "string"},
                "labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["owner", "repo", "issue_number"],
        },
    },
    {
        "name": "open_merge_request",
        "description": "Create a GitHub Pull Request (MR) from head branch into base branch.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "owner": {"type": "string", "description": "Repository owner"},
                "repo": {"type": "string", "description": "Repository name"},
                "title": {"type": "string", "description": "Pull Request title"},
                "head": {"type": "string", "description": "Source feature branch"},
                "base": {
                    "type": "string",
                    "default": "main",
                    "description": "Target base branch",
                },
                "body": {"type": "string", "description": "Pull Request description"},
                "draft": {"type": "boolean", "default": False},
            },
            "required": ["owner", "repo", "title", "head"],
        },
    },
]


def _ssl_context() -> ssl.SSLContext:
    macos_ca = Path("/etc/ssl/cert.pem")
    if macos_ca.is_file():
        return ssl.create_default_context(cafile=str(macos_ca))
    return ssl.create_default_context()


def _get_token() -> str:
    raw = (
        os.environ.get("GITHUB_TOKEN")
        or os.environ.get("GITHUB_PERSONAL_ACCESS_TOKEN")
        or ""
    ).strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    if not raw or "<" in raw:
        raise RuntimeError(
            "GITHUB_TOKEN is not configured in mcp_config.json env."
        )
    return raw


def _github_request(
    method: str, path: str, payload: dict[str, Any] | None = None
) -> Any:
    token = _get_token()
    url = f"{GITHUB_API_BASE}{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "banking-github-tickets-mcp/1.0")
    if data is not None:
        req.add_header("Content-Type", "application/json; charset=utf-8")

    try:
        with urllib.request.urlopen(req, context=_ssl_context(), timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub API HTTP {exc.code}: {err_body}") from exc


def _seg(val: Any, name: str) -> str:
    s = str(val or "").strip()
    if not s or "/" in s or ".." in s:
        raise ValueError(f"Invalid {name}: {val!r}")
    return urllib.parse.quote(s, safe="")


def _call_tool(name: str, args: dict[str, Any]) -> Any:
    owner = _seg(args.get("owner"), "owner")
    repo = _seg(args.get("repo"), "repo")

    if name == "list_tickets":
        state = urllib.parse.quote(str(args.get("state", "open")), safe="")
        per_page = int(args.get("per_page", 20))
        items = _github_request(
            "GET",
            f"/repos/{owner}/{repo}/issues?state={state}&per_page={per_page}",
        )
        return [
            {
                "number": it["number"],
                "title": it["title"],
                "state": it["state"],
                "html_url": it["html_url"],
                "is_pull_request": "pull_request" in it,
            }
            for it in items
        ]

    if name == "create_ticket":
        title = str(args.get("title") or "").strip()
        if not title:
            raise ValueError("title is required")
        payload: dict[str, Any] = {"title": title}
        if args.get("body"):
            payload["body"] = str(args["body"])
        if args.get("labels"):
            payload["labels"] = [str(x) for x in args["labels"] if str(x).strip()]
        res = _github_request("POST", f"/repos/{owner}/{repo}/issues", payload)
        return {
            "number": res["number"],
            "title": res["title"],
            "state": res["state"],
            "html_url": res["html_url"],
        }

    if name == "comment_ticket":
        num = int(args["issue_number"])
        body = str(args.get("body") or "").strip()
        if not body:
            raise ValueError("body is required")
        res = _github_request(
            "POST",
            f"/repos/{owner}/{repo}/issues/{num}/comments",
            {"body": body},
        )
        return {"id": res["id"], "html_url": res["html_url"]}

    if name == "update_ticket":
        num = int(args["issue_number"])
        payload = {}
        for field in ("state", "title", "body", "labels"):
            if field in args and args[field] is not None:
                payload[field] = args[field]
        res = _github_request(
            "PATCH", f"/repos/{owner}/{repo}/issues/{num}", payload
        )
        return {
            "number": res["number"],
            "title": res["title"],
            "state": res["state"],
            "html_url": res["html_url"],
        }

    if name == "open_merge_request":
        title = str(args.get("title") or "").strip()
        head = str(args.get("head") or "").strip()
        base = str(args.get("base") or "main").strip()
        if not title or not head:
            raise ValueError("title and head are required")
        payload = {
            "title": title,
            "head": head,
            "base": base,
            "body": str(args.get("body") or ""),
            "draft": bool(args.get("draft", False)),
        }
        res = _github_request("POST", f"/repos/{owner}/{repo}/pulls", payload)
        return {
            "number": res["number"],
            "title": res["title"],
            "state": res["state"],
            "draft": res["draft"],
            "html_url": res["html_url"],
        }

    raise ValueError(f"Unknown tool: {name}")


def _send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def _handle_request(req: dict[str, Any]) -> None:
    req_id = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    # Notifications have no 'id' and must not receive a response
    if req_id is None:
        return

    try:
        if method == "initialize":
            proto = params.get("protocolVersion") or DEFAULT_PROTOCOL_VERSION
            _send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": proto,
                        "capabilities": {"tools": {}},
                        "serverInfo": SERVER_INFO,
                    },
                }
            )
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {}})
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            try:
                result = _call_tool(tool_name, tool_args)
                _send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [
                                {"type": "text", "text": json.dumps(result, indent=2)}
                            ],
                            "isError": False,
                        },
                    }
                )
            except Exception as tool_exc:
                _send(
                    {
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "content": [{"type": "text", "text": str(tool_exc)}],
                            "isError": True,
                        },
                    }
                )
        else:
            _send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": -32601,
                        "message": f"Method not found: {method}",
                    },
                }
            )
    except Exception as exc:
        print(f"[github-tickets-mcp] internal error: {exc}", file=sys.stderr)
        _send(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": str(exc)},
            }
        )


def main() -> None:
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        stripped = line.strip()
        if not stripped:
            continue
        try:
            msg = json.loads(stripped)
        except json.JSONDecodeError as exc:
            print(f"[github-tickets-mcp] invalid JSON: {exc}", file=sys.stderr)
            continue
        if isinstance(msg, dict):
            _handle_request(msg)


if __name__ == "__main__":
    main()
