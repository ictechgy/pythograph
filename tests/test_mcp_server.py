"""`pythograph mcp` v1 MCP 서버 테스트."""

from __future__ import annotations

import io
import json
from collections.abc import Sequence
from pathlib import Path
from typing import TextIO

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


def _cli_invoker(argv: Sequence[str], out: TextIO, err: TextIO) -> int:
    return main(argv, out, err)


def _call(msg: dict[str, object], cfg: McpServerConfig, invoker=_cli_invoker) -> dict[str, object]:
    raw = handle_mcp_message(json.dumps(msg), cfg, invoker)
    assert raw is not None
    return json.loads(raw)  # type: ignore[no-any-return]


def test_parse_mcp_arguments_and_help(tmp_path: Path) -> None:
    assert parse_mcp_arguments(["--help"], tmp_path) == ("help", None)
    assert parse_mcp_arguments(["-h"], tmp_path) == ("help", None)
    kind, cfg = parse_mcp_arguments([], tmp_path)
    assert kind == "ok"
    assert cfg == McpServerConfig(project=str(tmp_path.resolve()))
    kind2, cfg2 = parse_mcp_arguments(["--dir", "."], tmp_path)
    assert kind2 == "ok"
    assert cfg2 == McpServerConfig(project=str(tmp_path.resolve()))
    assert parse_mcp_arguments(["--unknown"], tmp_path)[0] == "error"
    assert parse_mcp_arguments(["--project"], tmp_path)[0] == "error"
    assert parse_mcp_arguments(["--project", "-bad"], tmp_path)[0] == "error"
    assert parse_mcp_arguments(["--project", ".", "--project", "."], tmp_path)[0] == "error"

    out, err = io.StringIO(), io.StringIO()
    assert main(["mcp", "--help"], out, err) == 0
    assert "Usage: pythograph mcp" in out.getvalue()
    assert main(["help", "mcp"], io.StringIO(), io.StringIO()) == 0
    assert main(["mcp", "--unknown"], io.StringIO(), io.StringIO()) == 64


def test_protocol_methods_and_errors(tmp_path: Path) -> None:
    cfg = McpServerConfig(project=str(tmp_path))

    for version in SUPPORTED_PROTOCOL_VERSIONS:
        parsed = _call(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": version, "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
            },
            cfg,
        )
        result = parsed["result"]
        assert isinstance(result, dict)
        assert result["protocolVersion"] == version
        assert result["serverInfo"]["name"] == "pythograph"

    fallback = _call({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "1999"}}, cfg)
    assert fallback["result"]["protocolVersion"] == "2025-11-25"  # type: ignore[index]

    for bad_params in (
        "not-dict",
        {"protocolVersion": 123},
        {"protocolVersion": "2025-11-25", "capabilities": "bad"},
        {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": "bad"},
    ):
        err_res = _call({"jsonrpc": "2.0", "id": 3, "method": "initialize", "params": bad_params}, cfg)
        assert err_res["error"]["code"] == -32602  # type: ignore[index]

    assert handle_mcp_message('[{"jsonrpc":"2.0","id":1,"method":"ping"}]', cfg, _cli_invoker) is not None
    batch = json.loads(handle_mcp_message('[{"jsonrpc":"2.0","id":1,"method":"ping"}]', cfg, _cli_invoker) or "")
    assert batch["error"]["code"] == -32600

    bad_req = json.loads(handle_mcp_message('{"jsonrpc":"1.0","id":1,"method":"ping"}', cfg, _cli_invoker) or "")
    assert bad_req["error"]["code"] == -32600

    assert handle_mcp_message('{"jsonrpc":"2.0","method":"notifications/initialized"}', cfg, _cli_invoker) is None
    assert _call({"jsonrpc": "2.0", "id": 4, "method": "ping"}, cfg)["result"] == {}
    tools_res = _call({"jsonrpc": "2.0", "id": 5, "method": "tools/list"}, cfg)
    assert len(tools_res["result"]["tools"]) == 6  # type: ignore[index]
    unknown_method = _call({"jsonrpc": "2.0", "id": 6, "method": "unknown/method"}, cfg)
    assert unknown_method["error"]["code"] == -32601  # type: ignore[index]


def test_tools_call_all_tools_and_validation(tmp_path: Path) -> None:
    project = _make_sample_project(tmp_path)
    cfg = McpServerConfig(project=str(project))

    # summary + error on extra args
    summary_res = _call({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "summary"}}, cfg)
    assert summary_res["result"]["isError"] is False  # type: ignore[index]
    assert summary_res["result"]["structuredContent"] == json.loads(  # type: ignore[index]
        summary_res["result"]["content"][0]["text"]  # type: ignore[index]
    )
    assert (
        _call(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "summary", "arguments": {"x": 1}}},
            cfg,
        )["result"]["isError"]  # type: ignore[index]
        is True
    )

    # query & impact
    q_res = _call(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "query",
                "arguments": {"target": "py:app.py#caller", "depth": 2, "limit": 50, "dispatch": "direct"},
            },
        },
        cfg,
    )
    assert q_res["result"]["isError"] is False  # type: ignore[index]

    imp_res = _call(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "impact", "arguments": {"symbols": ["py:app.py#leaf"], "depth": 2, "limit": 50}},
        },
        cfg,
    )
    assert imp_res["result"]["isError"] is False  # type: ignore[index]

    # routes & schema
    routes_res = _call(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "routes", "arguments": {"role": "client", "service": "svc"}},
        },
        cfg,
    )
    assert routes_res["result"]["isError"] is False  # type: ignore[index]

    schema_res = _call({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "schema"}}, cfg)
    assert schema_res["result"]["isError"] is False  # type: ignore[index]

    # change_impact via fake invoker to cover argv construction
    seen: list[list[str]] = []

    def fake_ok(argv: Sequence[str], out: TextIO, _err: TextIO) -> int:
        seen.append(list(argv))
        out.write('{"limitations":[],"truncated":false}')
        return 0

    ci_res = _call(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "change_impact",
                "arguments": {"base": "HEAD~1", "head": "HEAD", "depth": 3, "limit": 10, "dispatch": "bound"},
            },
        },
        cfg,
        invoker=fake_ok,
    )
    assert ci_res["result"]["isError"] is False  # type: ignore[index]
    assert "--head" in seen[0] and "--dispatch" in seen[0]

    # Validation / error branches
    for bad_params in (
        "bad",
        {"name": "summary", "arguments": "bad"},
        {"name": "no_such_tool"},
        {"name": "query", "arguments": {"target": ""}},
        {"name": "query", "arguments": {"target": "x", "depth": True}},
        {"name": "query", "arguments": {"target": "x", "limit": 0}},
        {"name": "query", "arguments": {"target": "x", "dispatch": "invalid"}},
        {"name": "query", "arguments": {"target": "x", "extra": 1}},
        {"name": "impact", "arguments": {"symbols": []}},
        {"name": "change_impact", "arguments": {"base": "--evil"}},
        {"name": "change_impact", "arguments": {"base": "HEAD", "head": "--evil"}},
        {"name": "change_impact", "arguments": {"base": "HEAD", "depth": 0}},
        {"name": "change_impact", "arguments": {"base": "HEAD", "limit": 0}},
        {"name": "change_impact", "arguments": {"base": "HEAD", "dispatch": "bad"}},
        {"name": "change_impact", "arguments": {"base": "HEAD", "extra": 1}},
        {"name": "routes", "arguments": {"role": "invalid"}},
        {"name": "routes", "arguments": {"role": "client", "service": "--bad"}},
        {"name": "routes", "arguments": {"role": "client", "extra": 1}},
        {"name": "schema", "arguments": {"extra": 1}},
    ):
        res = _call({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": bad_params}, cfg)
        assert res["result"]["isError"] is True, bad_params  # type: ignore[index]

    # Non-JSON / failure CLI output
    def fake_fail(_argv: Sequence[str], _out: TextIO, err: TextIO) -> int:
        err.write("boom\n")
        return 2

    def fake_bad_json(_argv: Sequence[str], out: TextIO, _err: TextIO) -> int:
        out.write("{not-json")
        return 0

    assert (
        _call({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "summary"}}, cfg, fake_fail)[
            "result"
        ]["isError"]
        is True
    )  # type: ignore[index]
    assert (
        _call({"jsonrpc": "2.0", "id": 11, "method": "tools/call", "params": {"name": "schema"}}, cfg, fake_fail)[
            "result"
        ]["isError"]
        is True
    )  # type: ignore[index]
    assert (
        _call({"jsonrpc": "2.0", "id": 12, "method": "tools/call", "params": {"name": "schema"}}, cfg, fake_bad_json)[
            "result"
        ]["isError"]
        is True
    )  # type: ignore[index]


def test_stdio_text_and_binary_streams(tmp_path: Path) -> None:
    cfg = McpServerConfig(project=str(tmp_path))
    oversized = '{"jsonrpc":"2.0","id":1,"method":"ping","pad":"' + ("x" * (MAX_MCP_LINE_BYTES + 32)) + '"}\n'

    # Text stream path
    stdin_text = io.StringIO(
        '\n{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
        "{bad\n" + oversized + '{"jsonrpc":"2.0","id":2,"method":"ping"}\n'
    )
    stdout_text = io.StringIO()
    assert run_mcp_stdio(cfg, _cli_invoker, stdin_text, stdout_text) == 0
    lines = [json.loads(line) for line in stdout_text.getvalue().strip().splitlines()]
    assert [lines[0]["error"]["code"], lines[1]["error"]["code"], lines[2]["id"]] == [-32700, -32700, 2]

    # Binary buffer path (including invalid UTF-8 and >1 MiB line)
    raw_bytes = (
        b'\n{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
        b"\xff\xfe\n" + oversized.encode("utf-8") + b'{"jsonrpc":"2.0","id":3,"method":"ping"}\n'
    )
    stdin_bin = io.TextIOWrapper(io.BytesIO(raw_bytes), encoding="utf-8")
    stdout_bin = io.StringIO()
    assert run_mcp_stdio(cfg, _cli_invoker, stdin_bin, stdout_bin) == 0
    bin_lines = [json.loads(line) for line in stdout_bin.getvalue().strip().splitlines()]
    assert [bin_lines[0]["error"]["code"], bin_lines[1]["error"]["code"], bin_lines[2]["id"]] == [-32700, -32700, 3]
