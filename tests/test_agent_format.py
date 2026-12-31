"""`reach`·`impact`의 `--format agent` 압축 출력: 줄 형식, 표시 상한, 생략·한계 고지, JSON 기본값 유지."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

import pytest

from pythograph.graph.agent_format import MAX_AGENT_LINES, MAX_PREVIEW_LENGTH, format_agent_traversal
from pythograph.graph.document import GraphHeader, TraversalInput
from pythograph.graph.model import CallGraph, GraphNode, NodeLocation
from pythograph.graph.traversal import ReachedSymbol, TraversalResult
from tests.conftest import GENERATED_AT, run_cli

#: 결정적 출력을 위한 공통 인자다.
COMMON = ["--generated-at", GENERATED_AT, "--revision", "rev-1"]

#: 합성 그래프의 root다.
ROOT = "app/target.py#Target.run"


def traversal_input(
    count: int, *, missing: tuple[str, ...] = (), limitations: tuple[str, ...] = (), direction: str = "dependents"
) -> TraversalInput:
    """root 하나에 `count`개 호출자가 닿은 조립 입력을 만든다.

    Args:
        count: 도달 정점 수.
        missing: 정점이 아닌 root.
        limitations: 그래프 한계.
        direction: 순회 방향.

    Returns:
        조립 입력.
    """
    callers = [
        GraphNode(f"app/c{index:03}.py#call", "function", NodeLocation(f"app/c{index:03}.py", 2, 1))
        for index in range(count)
    ]
    root = GraphNode(ROOT, "method", NodeLocation("app/target.py", 5, 5))
    return TraversalInput(
        header=GraphHeader("0.0.0", datetime(2026, 1, 1, tzinfo=timezone.utc), "/work/demo", None),
        graph=CallGraph([*callers, root], [], {"direct": list(limitations)}, {}),
        direction=direction,
        dispatch="direct",
        requested=(ROOT, *missing),
        missing=frozenset(missing),
        result=TraversalResult(
            tuple(
                ReachedSymbol(
                    id=node.id, via=ROOT, depth=1 if index < 2 else 2, roots=(0,), relationships=(), evidence="direct"
                )
                for index, node in enumerate(callers)
            ),
            (),
            False,
            False,
        ),
    )


def test_packet_has_one_line_per_symbol() -> None:
    """머리 줄과 심볼당 한 줄을 쓰고, 한계가 없으면 `unknown:` 줄이 없다."""
    text = format_agent_traversal(traversal_input(3), lambda path: f"# {path}\n    Target().run()\n")
    assert text.splitlines() == [
        "[IMPACT] Target.run (app/target.py:5) | reached:3 | depth:2 | dispatch:direct",
        "  d1 app/c000.py:2 call [direct] | Target().run()",
        "  d1 app/c001.py:2 call [direct] | Target().run()",
        "  d2 app/c002.py:2 call [direct] | Target().run()",
    ]


@pytest.mark.parametrize("count", [MAX_AGENT_LINES, MAX_AGENT_LINES + 1, MAX_AGENT_LINES + 30])
def test_symbol_lines_are_capped_with_the_omitted_count(count: int) -> None:
    """상한까지만 보여 주고 생략한 수를 밝힌다. 보여 주지 않는 심볼의 소스는 읽지 않는다."""
    read: list[str] = []
    text = format_agent_traversal(traversal_input(count), lambda path: read.append(path))
    lines = text.splitlines()
    assert len(read) == len([line for line in lines if line.startswith("  d")]) == MAX_AGENT_LINES
    assert f"reached:{count} " in lines[0]
    omitted = [f"  ... +{count - MAX_AGENT_LINES} more (re-run with --format json for full list)"]
    assert lines[MAX_AGENT_LINES + 1 :] == (omitted if count > MAX_AGENT_LINES else [])


def test_missing_roots_and_limitations_are_summarized() -> None:
    """정점이 아닌 root와 한계 수를 한 줄씩 싣는다. 긴 root 목록은 수로 줄인다."""
    missing = tuple(f"no{index}#x" for index in range(7))
    data = traversal_input(0, missing=missing, limitations=("a: 1", "b: 2"), direction="dependencies")
    lines = format_agent_traversal(data, lambda path: None).splitlines()
    assert lines == [
        "[REACH] Target.run (app/target.py:5), no0#x (not-found) +6 | reached:0 | depth:0 | dispatch:direct "
        "| truncated:root-not-found",
        "not-found: no0#x, no1#x, no2#x, no3#x, no4#x +2",
        "unknown: 3 repo-wide limitation(s) (see --format json)",
    ]


@pytest.mark.parametrize(
    ("source", "preview"),
    [
        (None, ""),
        ("only one line", ""),
        ("first\n\n", ""),
        ("first\n" + "x" * 200, "x" * MAX_PREVIEW_LENGTH),
        ("first\r\n  second\r\n", "second"),
        ("first\rsecond\r", "second"),
        ("fir\x0cst\nsecond\n", "second"),
        ("first\n  a\x1b[31mb\tc\n", "a [31mb c"),
    ],
)
def test_preview_is_bounded_and_follows_ast_lines(source: str | None, preview: str) -> None:
    """미리보기는 ast와 같은 줄을 상한까지 싣고 제어 문자를 넘기지 않으며, 읽을 수 없으면 생략한다."""
    line = format_agent_traversal(traversal_input(1), lambda path: source).splitlines()[1]
    assert line == "  d1 app/c000.py:2 call [direct]" + (f" | {preview}" if preview else "")


@pytest.fixture
def many_callers(make_project: Callable[[dict[str, str]], Path]) -> Path:
    """`helper`를 부르는 함수 25개와 모듈 수준 호출, 한계로 남는 매개변수 호출이 있는 프로젝트다."""
    callers = "\n\n".join(f"def caller_{index:02}():\n    return helper()" for index in range(25))
    return make_project(
        {
            "pkg/__init__.py": "",
            "pkg/core.py": "def helper():\n    return 1\n",
            "pkg/use.py": f"from pkg.core import helper\n\n{callers}\n\nhelper()\n",
            "pkg/opaque.py": "def opaque(call):\n    return call()\n",
        }
    )


def test_cli_agent_output_is_much_smaller_than_json(many_callers: Path) -> None:
    """agent 출력은 JSON보다 크게 작고, 같은 도달 수·생략 수·한계 수를 알린다."""
    arguments = ["impact", "--project", str(many_callers), *COMMON, "pkg/core.py#helper"]
    code, full, _ = run_cli(arguments)
    assert code == 0
    document = json.loads(full)
    assert document["limitations"]
    code, text, err = run_cli([*arguments, "--format", "agent"])
    assert (code, err) == (0, "")
    assert len(text) * 4 < len(full)
    lines = text.splitlines()
    assert lines[0] == "[IMPACT] helper (pkg/core.py:1) | reached:26 | depth:1 | dispatch:direct"
    # 모듈 정점은 줄 번호를 지어내지 않고 미리보기도 없다.
    assert lines[1] == "  d1 pkg/use.py <module> [direct]"
    assert re.fullmatch(r"  d1 pkg/use\.py:\d+ caller_00 \[direct\] \| def caller_00\(\):", lines[2])
    assert lines[MAX_AGENT_LINES + 1] == "  ... +6 more (re-run with --format json for full list)"
    assert lines[-1] == f"unknown: {len(document['limitations'])} repo-wide limitation(s) (see --format json)"


def test_cli_json_stays_the_default(many_callers: Path) -> None:
    """옵션이 없으면 `--format json`과 바이트가 같은 language-traversal 문서다."""
    for command, root in (("impact", "pkg/core.py#helper"), ("reach", "pkg/use.py#caller_00")):
        arguments = [command, "--project", str(many_callers), *COMMON, root]
        default = run_cli(arguments)
        assert default == run_cli([*arguments, "--format", "json"])
        assert json.loads(default[1])["format"] == "language-traversal"


def test_cli_agent_keeps_root_not_found_exit(many_callers: Path) -> None:
    """정점이 아닌 root가 섞이면 나머지 결과를 쓰고 64로 끝난다."""
    arguments = ["reach", "--project", str(many_callers), *COMMON, "--format=agent", "nope#x", "pkg/use.py#caller_00"]
    code, text, err = run_cli(arguments)
    assert code == 64
    assert "not graph nodes" in err
    assert text.startswith("[REACH] nope#x (not-found), caller_00 (pkg/use.py:3) | reached:1 | depth:1 ")
    assert "\n  d1 pkg/core.py:1 helper [direct] | def helper():\n" in text
    assert "\nnot-found: nope#x\n" in text


def test_only_traversals_accept_agent(many_callers: Path) -> None:
    """graph는 agent를, 순회 명령은 모르는 형식을 사용법 오류로 거부한다."""
    project = ["--project", str(many_callers)]
    assert run_cli(["graph", *project, "--format", "agent"])[:2] == (64, "")
    assert run_cli(["impact", *project, "--format", "yaml", "pkg/core.py#helper"])[:2] == (64, "")
