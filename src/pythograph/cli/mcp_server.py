"""`pythograph mcp` — 9개 그래프 도구 공통 MCP 규격(v1) stdio 서버.

stdio 위에서 newline-delimited JSON-RPC 2.0을 말한다. 각 도구는 기존 CLI
실행 경로(`main`)를 그대로 호출하는 읽기 전용 트랜스포트이며, 성공 응답은
`content[0].text`와 `structuredContent`를 함께 반환한다.
"""

from __future__ import annotations

import io
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, TextIO

from pythograph import __version__
from pythograph.graph.model import DISPATCH_MODES

#: 공통 MCP 규격 v1 지원 프로토콜 버전 목록이다.
SUPPORTED_PROTOCOL_VERSIONS: tuple[str, ...] = (
    "2025-11-25",
    "2025-06-18",
    "2025-03-26",
    "2024-11-05",
)

#: JSON-RPC 한 줄 최대 크기(LF 제외 원시 UTF-8 1 MiB)다.
MAX_MCP_LINE_BYTES = 1024 * 1024

_PARSE_ERROR = -32700
_INVALID_REQUEST = -32600
_METHOD_NOT_FOUND = -32601
_INVALID_PARAMS = -32602

MCP_USAGE = """Usage: pythograph mcp [--project <root>]

Serve pythograph analysis tools over MCP stdio (newline-delimited JSON-RPC 2.0, v1 standard).
Defaults to --project . when --project is omitted.

Options:
  --project <root>   Project root to analyze on demand (live harvest mode)
  --help             Show this help

Exit codes: 0 clean EOF shutdown, 64 usage error.
"""

CliInvoker = Callable[[Sequence[str], TextIO, TextIO], int]


@dataclass(frozen=True)
class McpServerConfig:
    """MCP 서버 시작 설정이다."""

    project: str


_DISPATCH_SCHEMA: dict[str, Any] = {
    "type": "string",
    "enum": list(DISPATCH_MODES),
    "description": "Edge evidence scope: direct (default), bound, or candidates.",
}
_DEPTH_SCHEMA: dict[str, Any] = {
    "type": "integer",
    "minimum": 1,
    "maximum": 128,
    "description": "Maximum traversal depth.",
}
_LIMIT_SCHEMA: dict[str, Any] = {
    "type": "integer",
    "minimum": 1,
    "maximum": 100_000,
    "description": "Maximum reached symbols.",
}

_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "summary",
        "description": "Summarize the configured Python project call graph (node/edge counts, limitations).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "query",
        "description": "Find symbols reachable from a target symbol ID (forward dependencies via pythograph reach).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "target": {"type": "string", "minLength": 1, "description": "Graph symbol ID to inspect."},
                "depth": _DEPTH_SCHEMA,
                "limit": _LIMIT_SCHEMA,
                "dispatch": _DISPATCH_SCHEMA,
            },
            "required": ["target"],
            "additionalProperties": False,
        },
    },
    {
        "name": "impact",
        "description": "Find symbols that reach the given symbol IDs (reverse dependents via pythograph impact).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "symbols": {
                    "type": "array",
                    "items": {"type": "string", "minLength": 1},
                    "minItems": 1,
                    "description": "Graph symbol IDs to compute reverse impact for.",
                },
                "depth": _DEPTH_SCHEMA,
                "limit": _LIMIT_SCHEMA,
                "dispatch": _DISPATCH_SCHEMA,
            },
            "required": ["symbols"],
            "additionalProperties": False,
        },
    },
    {
        "name": "change_impact",
        "description": "Compare Git base/head or working-tree changes (pythograph change-impact).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "base": {"type": "string", "minLength": 1, "description": "Git base revision."},
                "head": {"type": "string", "minLength": 1, "description": "Optional Git head revision."},
                "depth": _DEPTH_SCHEMA,
                "limit": _LIMIT_SCHEMA,
                "dispatch": _DISPATCH_SCHEMA,
            },
            "required": ["base"],
            "additionalProperties": False,
        },
    },
    {
        "name": "routes",
        "description": "Extract HTTP server route-decl or client route-call facts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "role": {"type": "string", "enum": ["server", "client"], "description": "Server or client side."},
                "service": {"type": "string", "minLength": 1, "description": "Optional service identifier."},
            },
            "required": ["role"],
            "additionalProperties": False,
        },
    },
    {
        "name": "schema",
        "description": "Extract persistence relation-use facts (Django/SQLAlchemy/SQL).",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
]


def parse_mcp_arguments(args: Sequence[str], cwd: Path | None = None) -> tuple[str, McpServerConfig | str | None]:
    """`pythograph mcp` CLI 인자를 파싱한다.

    Returns:
        ("help", None), ("error", message), 또는 ("ok", McpServerConfig).
    """
    base_dir = cwd or Path.cwd()
    project: str | None = None
    index = 0
    while index < len(args):
        token = args[index]
        if token in ("--help", "-h"):
            return ("help", None)
        if token in ("--project", "--dir"):
            if project is not None:
                return ("error", f"duplicate {token} option.\n{MCP_USAGE}")
            if index + 1 >= len(args) or not args[index + 1] or args[index + 1].startswith("-"):
                return ("error", f"{token} requires a directory path.\n{MCP_USAGE}")
            project = str((base_dir / args[index + 1]).resolve())
            index += 2
            continue
        return ("error", f"unknown option {token!r}.\n{MCP_USAGE}")
    return ("ok", McpServerConfig(project=project or str(base_dir.resolve())))


def _json_result(request_id: Any, result: dict[str, Any]) -> str:
    return json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}, ensure_ascii=False) + "\n"


def _json_error(request_id: Any, code: int, message: str) -> str:
    payload = {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}
    return json.dumps(payload, ensure_ascii=False) + "\n"


def _tool_error(message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": message}], "isError": True}


def _tool_success(envelope: dict[str, Any]) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(envelope, ensure_ascii=False)}],
        "structuredContent": envelope,
        "isError": False,
    }


def _check_allowed_keys(arguments: dict[str, Any], allowed: set[str]) -> str | None:
    for key in arguments:
        if key not in allowed:
            return f"unknown argument {key!r}"
    return None


def _read_optional_int(
    arguments: dict[str, Any], key: str, minimum: int, maximum: int
) -> tuple[int | None, str | None]:
    if key not in arguments:
        return (None, None)
    value = arguments[key]
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        return (None, f"{key} must be an integer in {minimum}..{maximum}")
    return (value, None)


def _read_optional_dispatch(arguments: dict[str, Any]) -> tuple[str | None, str | None]:
    if "dispatch" not in arguments:
        return (None, None)
    value = arguments["dispatch"]
    if not isinstance(value, str) or value not in DISPATCH_MODES:
        return (None, f"dispatch must be one of: {', '.join(DISPATCH_MODES)}")
    return (value, None)


def _invoke_cli(argv: Sequence[str], invoker: CliInvoker) -> tuple[int, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    code = invoker(argv, out, err)
    return (code, out.getvalue(), err.getvalue())


def _wrap_cli_json(code: int, stdout: str, stderr: str) -> dict[str, Any]:
    if stdout.startswith("{"):
        try:
            data = json.loads(stdout)
        except json.JSONDecodeError:
            return _tool_error("internal error: CLI produced invalid JSON")
        if not isinstance(data, dict):
            return _tool_error("internal error: CLI JSON root is not an object")
        summary_block = data.get("summary")
        truncated = bool(
            data.get("truncated", summary_block.get("truncated", False) if isinstance(summary_block, dict) else False)
        )
        raw_limitations = data.get("limitations")
        limitations = raw_limitations if isinstance(raw_limitations, list) else []
        return _tool_success(
            {
                "tool": "pythograph",
                "version": __version__,
                "status": "not_found" if code == 64 else "ok",
                "mode": "harvest",
                "truncated": truncated,
                "limitations": limitations,
                "data": data,
            }
        )
    return _tool_error(stderr.strip() or f"pythograph failed with exit code {code}")


def handle_mcp_message(raw_text: str, config: McpServerConfig, invoker: CliInvoker) -> str | None:
    """단일 JSON-RPC 요청 문자열을 처리한다. 알림이면 None을 반환한다."""
    try:
        parsed: Any = json.loads(raw_text)
    except json.JSONDecodeError:
        return _json_error(None, _PARSE_ERROR, "Parse error: invalid JSON")

    if isinstance(parsed, list):
        return _json_error(None, _INVALID_REQUEST, "Batch requests are not supported")
    if not isinstance(parsed, dict) or parsed.get("jsonrpc") != "2.0" or not isinstance(parsed.get("method"), str):
        req_id = parsed.get("id") if isinstance(parsed, dict) else None
        return _json_error(req_id, _INVALID_REQUEST, "Invalid JSON-RPC 2.0 request")

    method: str = parsed["method"]
    if method.startswith("notifications/") or "id" not in parsed:
        return None

    req_id = parsed["id"]
    if method == "initialize":
        return _handle_initialize(req_id, parsed.get("params"))
    if method == "ping":
        return _json_result(req_id, {})
    if method == "tools/list":
        return _json_result(req_id, {"tools": _TOOL_DEFINITIONS})
    if method == "tools/call":
        return _json_result(req_id, _handle_tool_call(parsed.get("params"), config, invoker))
    return _json_error(req_id, _METHOD_NOT_FOUND, f"Method not found: {method}")


def _handle_initialize(req_id: Any, params: Any) -> str:
    if not isinstance(params, dict):
        return _json_error(req_id, _INVALID_PARAMS, "initialize params must be an object")
    requested = params.get("protocolVersion")
    if not isinstance(requested, str) or not requested:
        return _json_error(req_id, _INVALID_PARAMS, "initialize.params.protocolVersion must be a non-empty string")
    if "capabilities" in params and not isinstance(params["capabilities"], dict):
        return _json_error(req_id, _INVALID_PARAMS, "initialize.params.capabilities must be an object")
    if "clientInfo" in params and not isinstance(params["clientInfo"], dict):
        return _json_error(req_id, _INVALID_PARAMS, "initialize.params.clientInfo must be an object")

    negotiated = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else SUPPORTED_PROTOCOL_VERSIONS[0]
    return _json_result(
        req_id,
        {
            "protocolVersion": negotiated,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "pythograph", "version": __version__},
        },
    )


def _handle_tool_call(params: Any, config: McpServerConfig, invoker: CliInvoker) -> dict[str, Any]:
    if not isinstance(params, dict) or not isinstance(params.get("name"), str) or not params["name"]:
        return _tool_error("tools/call requires a non-empty tool name")
    arguments = params.get("arguments", {})
    if not isinstance(arguments, dict):
        return _tool_error("tools/call arguments must be an object")

    name: str = params["name"]
    if name == "summary":
        return _run_summary(arguments, config, invoker)
    if name == "query":
        return _run_traversal("reach", arguments, config, invoker)
    if name == "impact":
        return _run_traversal("impact", arguments, config, invoker)
    if name == "change_impact":
        return _run_change_impact(arguments, config, invoker)
    if name == "routes":
        return _run_routes(arguments, config, invoker)
    if name == "schema":
        return _run_schema(arguments, config, invoker)
    return _tool_error(f"Unknown tool {name!r}; call tools/list for supported tools.")


def _run_summary(arguments: dict[str, Any], config: McpServerConfig, invoker: CliInvoker) -> dict[str, Any]:
    key_err = _check_allowed_keys(arguments, set())
    if key_err:
        return _tool_error(key_err)
    code, stdout, stderr = _invoke_cli(["graph", "--project", config.project, "--format", "json"], invoker)
    if code != 0 or not stdout.startswith("{"):
        return _tool_error(stderr.strip() or f"graph summary failed (exit {code})")
    doc = json.loads(stdout)
    nodes = doc.get("nodes")
    edges = doc.get("edges")
    limitations = doc.get("limitations")
    return _tool_success(
        {
            "tool": "pythograph",
            "version": __version__,
            "status": "ok",
            "mode": "harvest",
            "nodeCount": len(nodes) if isinstance(nodes, list) else 0,
            "edgeCount": len(edges) if isinstance(edges, list) else 0,
            "truncated": False,
            "limitations": limitations if isinstance(limitations, list) else [],
        }
    )


def _run_traversal(
    command: str, arguments: dict[str, Any], config: McpServerConfig, invoker: CliInvoker
) -> dict[str, Any]:
    allowed = (
        {"target", "depth", "limit", "dispatch"}
        if command == "reach"
        else {"symbols", "depth", "limit", "dispatch"}
    )
    key_err = _check_allowed_keys(arguments, allowed)
    if key_err:
        return _tool_error(key_err)

    ids: list[str]
    if command == "reach":
        target = arguments.get("target")
        if not isinstance(target, str) or not target:
            return _tool_error("target must be a non-empty string")
        ids = [target]
    else:
        symbols = arguments.get("symbols")
        if not isinstance(symbols, list) or not symbols or not all(isinstance(s, str) and s for s in symbols):
            return _tool_error("symbols must be a non-empty array of strings")
        ids = list(symbols)

    depth, depth_err = _read_optional_int(arguments, "depth", 1, 128)
    if depth_err:
        return _tool_error(depth_err)
    limit, limit_err = _read_optional_int(arguments, "limit", 1, 100_000)
    if limit_err:
        return _tool_error(limit_err)
    dispatch, dispatch_err = _read_optional_dispatch(arguments)
    if dispatch_err:
        return _tool_error(dispatch_err)

    argv = [command, "--project", config.project, "--format", "json"]
    if depth is not None:
        argv.extend(["--max-depth", str(depth)])
    if limit is not None:
        argv.extend(["--max-reached", str(limit)])
    if dispatch is not None:
        argv.extend(["--dispatch", dispatch])
    argv.extend(["--", *ids])

    code, stdout, stderr = _invoke_cli(argv, invoker)
    return _wrap_cli_json(code, stdout, stderr)


def _run_change_impact(arguments: dict[str, Any], config: McpServerConfig, invoker: CliInvoker) -> dict[str, Any]:
    key_err = _check_allowed_keys(arguments, {"base", "head", "depth", "limit", "dispatch"})
    if key_err:
        return _tool_error(key_err)
    base = arguments.get("base")
    if not isinstance(base, str) or not base or base.startswith("-"):
        return _tool_error("base must be a non-empty string not starting with '-'")
    head = arguments.get("head")
    if head is not None and (not isinstance(head, str) or not head or head.startswith("-")):
        return _tool_error("head must be a non-empty string not starting with '-'")

    depth, depth_err = _read_optional_int(arguments, "depth", 1, 128)
    if depth_err:
        return _tool_error(depth_err)
    limit, limit_err = _read_optional_int(arguments, "limit", 1, 100_000)
    if limit_err:
        return _tool_error(limit_err)
    dispatch, dispatch_err = _read_optional_dispatch(arguments)
    if dispatch_err:
        return _tool_error(dispatch_err)

    argv = ["change-impact", "--project", config.project, "--base", base]
    if head is not None:
        argv.extend(["--head", head])
    if depth is not None:
        argv.extend(["--max-depth", str(depth)])
    if limit is not None:
        argv.extend(["--max-reached", str(limit)])
    if dispatch is not None:
        argv.extend(["--dispatch", dispatch])

    code, stdout, stderr = _invoke_cli(argv, invoker)
    return _wrap_cli_json(code, stdout, stderr)


def _run_routes(arguments: dict[str, Any], config: McpServerConfig, invoker: CliInvoker) -> dict[str, Any]:
    key_err = _check_allowed_keys(arguments, {"role", "service"})
    if key_err:
        return _tool_error(key_err)
    role = arguments.get("role")
    if role not in ("server", "client"):
        return _tool_error("role must be 'server' or 'client'")
    argv = ["routes", "--role", role, "--project", config.project, "--format", "json"]
    if "service" in arguments:
        service = arguments["service"]
        if not isinstance(service, str) or not service or service.startswith("-"):
            return _tool_error("service must be a non-empty string not starting with '-'")
        argv.extend(["--service", service])
    code, stdout, stderr = _invoke_cli(argv, invoker)
    return _wrap_cli_json(code, stdout, stderr)


def _run_schema(arguments: dict[str, Any], config: McpServerConfig, invoker: CliInvoker) -> dict[str, Any]:
    key_err = _check_allowed_keys(arguments, set())
    if key_err:
        return _tool_error(key_err)
    code, stdout, stderr = _invoke_cli(["schema", "--project", config.project, "--format", "json"], invoker)
    return _wrap_cli_json(code, stdout, stderr)


def run_mcp_stdio(
    config: McpServerConfig,
    invoker: CliInvoker,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """stdio 스트림 위에서 MCP 세션을 EOF까지 실행한다."""
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout

    def emit(text: str) -> None:
        out_stream.write(text)
        out_stream.flush()

    raw_in: BinaryIO | None = getattr(in_stream, "buffer", None)
    if raw_in is not None:
        _serve_binary_stream(raw_in, config, invoker, emit)
    else:
        _serve_text_stream(in_stream, config, invoker, emit)
    return 0


def _serve_binary_stream(
    raw_in: BinaryIO,
    config: McpServerConfig,
    invoker: CliInvoker,
    emit: Callable[[str], None],
) -> None:
    while True:
        chunk = raw_in.readline(MAX_MCP_LINE_BYTES + 1)
        if not chunk:
            break
        if len(chunk) > MAX_MCP_LINE_BYTES and not chunk.endswith(b"\n"):
            # 다음 LF까지 나머지 바이트를 폐기한다.
            while True:
                discard = raw_in.readline(65536)
                if not discard or discard.endswith(b"\n"):
                    break
            emit(_json_error(None, _PARSE_ERROR, f"Frame exceeds {MAX_MCP_LINE_BYTES} byte limit"))
            continue
        stripped = chunk.rstrip(b"\n")
        if len(stripped) > MAX_MCP_LINE_BYTES:
            emit(_json_error(None, _PARSE_ERROR, f"Frame exceeds {MAX_MCP_LINE_BYTES} byte limit"))
            continue
        try:
            line = stripped.decode("utf-8").removesuffix("\r")
        except UnicodeDecodeError:
            emit(_json_error(None, _PARSE_ERROR, "Parse error: invalid UTF-8"))
            continue
        if not line:
            continue
        response = handle_mcp_message(line, config, invoker)
        if response is not None:
            emit(response)


def _serve_text_stream(
    text_in: TextIO,
    config: McpServerConfig,
    invoker: CliInvoker,
    emit: Callable[[str], None],
) -> None:
    while True:
        line = text_in.readline(MAX_MCP_LINE_BYTES + 1)
        if not line:
            break
        if len(line.encode("utf-8")) > MAX_MCP_LINE_BYTES and not line.endswith("\n"):
            while True:
                discard = text_in.readline(65536)
                if not discard or discard.endswith("\n"):
                    break
            emit(_json_error(None, _PARSE_ERROR, f"Frame exceeds {MAX_MCP_LINE_BYTES} byte limit"))
            continue
        stripped = line.rstrip("\n")
        if len(stripped.encode("utf-8")) > MAX_MCP_LINE_BYTES:
            emit(_json_error(None, _PARSE_ERROR, f"Frame exceeds {MAX_MCP_LINE_BYTES} byte limit"))
            continue
        cleaned = stripped.removesuffix("\r")
        if not cleaned:
            continue
        response = handle_mcp_message(cleaned, config, invoker)
        if response is not None:
            emit(response)
