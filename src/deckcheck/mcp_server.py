"""Minimal MCP server over stdio.

Speaks the content-length framing used by MCP clients. Tools call the same
Python functions as the CLI. No extra server framework: the ``mcp`` package
arrives via slop-guard, but this module stays on the standard library so the
tool contract is obvious.
"""

from __future__ import annotations

import json
import sys
from typing import Any

from deckcheck.models import DeckcheckError
from deckcheck.pipeline import build, lint_target, validate_target
from deckcheck.report import to_json
from deckcheck.spec import DeckSpec
from deckcheck.store import BenchmarkStore
from deckcheck.version import __version__

_PROTOCOL = "2024-11-05"


def main() -> int:
    while True:
        message = _read()
        if message is None:
            return 0
        response = _handle(message)
        if response is not None:
            _write(response)
    return 0


def _handle(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}
    if method == "notifications/initialized" or (msg_id is None and str(method).startswith("notifications/")):
        return None
    if msg_id is None:
        return None
    try:
        if method == "initialize":
            result = {
                "protocolVersion": _PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "deckcheck", "version": __version__},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": _tools()}
        elif method == "tools/call":
            result = _call(str(params.get("name", "")), dict(params.get("arguments") or {}))
        else:
            return _error(msg_id, -32601, f"unknown method {method}")
    except DeckcheckError as exc:
        return _result(msg_id, {"content": [{"type": "text", "text": str(exc)}], "isError": True})
    except Exception as exc:  # surface tool bugs to the client instead of killing the loop
        return _result(msg_id, {"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True})
    return _result(msg_id, result)


def _tools() -> list[dict[str, Any]]:
    path = {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}
    return [
        {
            "name": "deckcheck_lint",
            "description": "Lint a deck spec or pptx. Returns failures and warnings, plus pass counts.",
            "inputSchema": path,
        },
        {
            "name": "deckcheck_validate",
            "description": "Validate benchmarks, priors, bridges, the WWHTBT ledger, and input tables.",
            "inputSchema": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "db": {"type": "string"}},
                "required": ["path"],
            },
        },
        {
            "name": "deckcheck_build",
            "description": "Render a pptx and return the validation report. Pass full=true to include passes.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "out_dir": {"type": "string"},
                    "full": {"type": "boolean"},
                },
                "required": ["path"],
            },
        },
        {
            "name": "deckcheck_benchmarks_list",
            "description": "List benchmark ranges in a SQLite store.",
            "inputSchema": {
                "type": "object",
                "properties": {"db": {"type": "string"}, "metric": {"type": "string"}},
                "required": ["db"],
            },
        },
        {
            "name": "deckcheck_spec_schema",
            "description": "Return the JSON schema for a deck spec.",
            "inputSchema": {"type": "object", "properties": {}},
        },
    ]


def _call(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "deckcheck_lint":
        result = lint_target(arguments["path"])
        text = json.dumps(to_json(result.report, full=False), indent=2)
    elif name == "deckcheck_validate":
        result = validate_target(arguments["path"], db_path=arguments.get("db"))
        text = json.dumps(to_json(result.report, full=False), indent=2)
    elif name == "deckcheck_build":
        result = build(arguments["path"], out_dir=arguments.get("out_dir"))
        text = json.dumps(to_json(result.report, full=bool(arguments.get("full"))), indent=2)
    elif name == "deckcheck_benchmarks_list":
        store = BenchmarkStore(arguments["db"])
        try:
            rows = [item.__dict__ for item in store.list(arguments.get("metric"))]
        finally:
            store.close()
        text = json.dumps(rows, indent=2)
    elif name == "deckcheck_spec_schema":
        text = json.dumps(DeckSpec.model_json_schema())
    else:
        return {"content": [{"type": "text", "text": f"unknown tool {name}"}], "isError": True}
    return {"content": [{"type": "text", "text": text}], "isError": False}


def _result(msg_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _read() -> dict[str, Any] | None:
    headers: dict[str, str] = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        key, _, value = line.decode("utf-8").partition(":")
        headers[key.strip().lower()] = value.strip()
    length = int(headers.get("content-length", "0"))
    if length <= 0:
        return None
    body = sys.stdin.buffer.read(length)
    payload = json.loads(body)
    if not isinstance(payload, dict):
        raise DeckcheckError("MCP message must be a JSON object")
    return payload


def _write(payload: dict[str, Any]) -> None:
    data = json.dumps(payload).encode("utf-8")
    sys.stdout.buffer.write(f"Content-Length: {len(data)}\r\n\r\n".encode("ascii"))
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    raise SystemExit(main())
