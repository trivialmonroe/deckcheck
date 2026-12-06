from __future__ import annotations

import io
import json
import sys

from deckcheck.cli import main
from deckcheck.layout import write_layout_fixture
from deckcheck.mcp_server import main as mcp_main
from tests.conftest import base_spec, write_spec


def test_cli_json_omits_passes_and_benchmarks_roundtrip(tmp_path, capsys):
    spec = write_spec(tmp_path / "deck.yaml", base_spec())
    assert main(["lint", str(spec), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "passes" not in payload
    assert payload["counts"]["pass"] >= 1
    assert "failures" in payload and "warnings" in payload

    assert main(["lint", str(spec), "--json", "--full"]) == 0
    assert "passes" in json.loads(capsys.readouterr().out)

    db = tmp_path / "bench.sqlite"
    benches = tmp_path / "benchmarks.yaml"
    benches.write_text(
        "\n".join(
            [
                "benchmarks:",
                "  - metric: sample",
                "    unit: USD",
                "    low: 1",
                "    high: 20",
                "    source: Unit source",
                '    date_captured: "2026-01-01"',
            ]
        ),
        encoding="utf-8",
    )
    assert main(["benchmarks", "import", str(benches), "--db", str(db)]) == 0
    capsys.readouterr()
    assert main(["benchmarks", "list", "--db", str(db), "--metric", "sample", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert rows[0]["high"] == 20

    assert main(["draft", "peer gap is $18 per line"]) == 0
    assert capsys.readouterr().out.strip().endswith(".")

    assert main(["spec", "schema"]) == 0
    assert "action_title" in capsys.readouterr().out

    report = tmp_path / "lint.md"
    assert main(["validate", str(spec), "--report", str(report), "--json-file", str(tmp_path / "lint.json")]) in {0, 1}
    assert report.exists()


def test_cli_lint_pptx_fixture_fails(tmp_path, capsys):
    bad = tmp_path / "bad.pptx"
    write_layout_fixture(bad)
    assert main(["lint", str(bad), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    ids = {item["check_id"] for item in payload["failures"]}
    assert "LAYOUT-COLLISION" in ids
    assert "LAYOUT-OFFSLIDE" in ids


def test_cli_build_writes_reports(tmp_path, capsys):
    spec = write_spec(tmp_path / "deck.yaml", base_spec())
    out = tmp_path / "out"
    code = main(["build", str(spec), "--out-dir", str(out), "--json"])
    assert code in {0, 1}
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert "passes" not in payload
    assert (out / "report.md").exists()
    assert (out / "report.json").exists()
    assert any(path.suffix == ".pptx" for path in out.iterdir())


def test_mcp_stdio_roundtrip(tmp_path, monkeypatch):
    spec = write_spec(tmp_path / "deck.yaml", base_spec())
    messages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}},
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "deckcheck_lint", "arguments": {"path": str(spec)}},
        },
        {"jsonrpc": "2.0", "id": 4, "method": "ping"},
    ]
    raw = b"".join(_frame(message) for message in messages)
    monkeypatch.setattr(sys, "stdin", _Stdin(raw))
    stdout = _Stdout()
    monkeypatch.setattr(sys, "stdout", stdout)
    assert mcp_main() == 0
    replies = _frames(stdout.buffer.getvalue())
    assert replies[0]["result"]["serverInfo"]["name"] == "deckcheck"
    names = {tool["name"] for tool in replies[1]["result"]["tools"]}
    assert "deckcheck_validate" in names
    assert "deckcheck_build" in names
    report = json.loads(replies[2]["result"]["content"][0]["text"])
    assert "passes" not in report
    assert replies[3]["result"] == {}


def _frame(message: dict) -> bytes:
    body = json.dumps(message).encode()
    return f"Content-Length: {len(body)}\r\n\r\n".encode() + body


def _frames(data: bytes) -> list[dict]:
    view = io.BytesIO(data)
    found = []
    while True:
        headers: dict[str, str] = {}
        line = view.readline()
        if not line:
            break
        while line not in (b"\r\n", b"\n"):
            key, _, value = line.decode().partition(":")
            headers[key.strip().lower()] = value.strip()
            line = view.readline()
        length = int(headers["content-length"])
        found.append(json.loads(view.read(length)))
    return found


class _Stdin:
    def __init__(self, data: bytes) -> None:
        self.buffer = io.BytesIO(data)


class _Stdout:
    def __init__(self) -> None:
        self.buffer = io.BytesIO()
