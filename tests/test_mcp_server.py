"""`pythograph mcp` v1 MCP 서버 테스트."""

from __future__ import annotations

import io
import json
from pathlib import Path

from pythograph.cli.main import main
from pythograph.cli.mcp_server import (
    MAX_MCP_LINE_BYTES,
    SUPPORTED_PROTOCOL_VERSIONS,
    McpServerConfig,
    handle_mcp_message,
    parse_mcp_arguments,
    run_mcp_stdio,
)


def _make_sample_project(tmp_path: Path) -> Path:
    (tmp_path / "app.py").write_text(
        "def leaf() -> int:\n    return 1\n\ndef caller() -> int:\n    return leaf() + 1\n",
        encoding="utf-8",
    )
    return tmp_path


def test_parse_mcp_arguments(tmp_path: Path) -> None:
    assert parse_mcp_arguments(["--help"], tmp_path) == ("help", None)
    kind, cfg = parse_mcp_arguments([], tmp_path)
    assert kind == "ok"
    assert cfg == McpServerConfig(project=str(tmp_path.resolve()))
    kind2, cfg2 = parse_mcp_arguments(["--dir", "."], tmp_path)
    assert kind2 == "ok"
    assert cfg2 == McpServerConfig(project=str(tmp_path.resolve()))
    assert parse_mcp_arguments(["--unknown"], tmp_path)[0] == "error"
    assert parse_mcp_arguments(["--project", ".", "--project", "."], tmp_path)[0] == "error"


def test_initialize_versions_and_invalid_params(tmp_path: Path) -> None:
    cfg = McpServerConfig(project=str(tmp_path))

    for version in SUPPORTED_PROTOCOL_VERSIONS:
        raw = handle_mcp_message(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": version,
                        "capabilities": {},
                        "clientInfo": {"name": "t", "version": "1"},
                    },
                }
            ),
            cfg,
            lambda argv, out, err: main(argv, out, err),
        )
        assert raw is not None
        parsed = json.loads(raw)
        assert parsed["result"]["protocolVersion"] == version
        assert parsed["result"]["serverInfo"]["name"] == "pythograph"

    fallback = json.loads(
        handle_mcp_message(
            json.dumps(
                {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}}
            ),
            cfg,
            lambda argv, out, err: main(argv, out, err),
        )
        or ""
    )
    assert fallback["result"]["protocolVersion"] == "2025-11-25"

    invalid = json.loads(
        handle_mcp_message(
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "initialize", "params": {"protocolVersion": 123}}),
            cfg,
            lambda argv, out, err: main(argv, out, err),
        )
        or ""
    )
    assert invalid["error"]["code"] == -32602


def test_tools_call_summary_query_impact_and_guards(tmp_path: Path) -> None:
    project = _make_sample_project(tmp_path)
    cfg = McpServerConfig(project=str(project))
    invoker = lambda argv, out, err: main(argv, out, err)  # noqa: E731

    summary_res = json.loads(
        handle_mcp_message(
            json.dumps(
                {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "summary", "arguments": {}}}
            ),
            cfg,
            invoker,
        )
        or ""
    )
    assert summary_res["result"]["isError"] is False
    assert summary_res["result"]["structuredContent"] == json.loads(summary_res["result"]["content"][0]["text"])
    assert summary_res["result"]["structuredContent"]["tool"] == "pythograph"
    assert summary_res["result"]["structuredContent"]["nodeCount"] >= 2

    impact_res = json.loads(
        handle_mcp_message(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": "impact", "arguments": {"symbols": ["py:app.py#leaf"]}},
                }
            ),
            cfg,
            invoker,
        )
        or ""
    )
    assert impact_res["result"]["isError"] is False
    assert impact_res["result"]["structuredContent"] == json.loads(impact_res["result"]["content"][0]["text"])

    flag_guard = json.loads(
        handle_mcp_message(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 3,
                    "method": "tools/call",
                    "params": {"name": "change_impact", "arguments": {"base": "--evil"}},
                }
            ),
            cfg,
            invoker,
        )
        or ""
    )
    assert flag_guard["result"]["isError"] is True


def test_stdio_oversized_and_notification_silence(tmp_path: Path) -> None:
    cfg = McpServerConfig(project=str(tmp_path))
    oversized = '{"jsonrpc":"2.0","id":1,"method":"ping","pad":"' + ("x" * (MAX_MCP_LINE_BYTES + 32)) + '"}\n'
    stdin = io.StringIO(
        '{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
        "{bad\n"
        + oversized
        + '{"jsonrpc":"2.0","id":2,"method":"ping"}\n'
    )
    stdout = io.StringIO()

    code = run_mcp_stdio(cfg, lambda argv, out, err: main(argv, out, err), stdin, stdout)
    assert code == 0
    lines = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
    assert len(lines) == 3
    assert lines[0]["error"]["code"] == -32700
    assert lines[1]["error"]["code"] == -32700
    assert lines[2]["id"] == 2
    assert lines[2]["result"] == {}
