"""`reach`·`impact`의 `--format agent` 압축 텍스트를 만든다.

language-traversal 문서와 같은 조립 입력(`TraversalInput`)을 받아 에이전트가 읽을 양만 남긴다: 심볼마다 한 줄(깊이·위치·
짧은 이름·근거 등급·소스 줄 미리보기), 표시 상한, 문서 한계의 개수 한 줄. 줄인 것은 생략 수·잘림 이유·`not-found:`·
`unknown:`으로 알려 조용히 빠지지 않는다. 형식은 tsograph의 `--format agent`와 같다. isthmus 입력이 아니다.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from pythograph.graph.document import TraversalInput, traversal_limitations, truncation_reasons
from pythograph.graph.model import GraphNode, NodeLocation
from pythograph.graph.traversal import ReachedSymbol
from pythograph.source.text import FORBIDDEN_CHARACTERS

#: 도달 심볼을 보여 주는 최대 줄 수다.
MAX_AGENT_LINES = 20

#: 소스 줄 미리보기의 최대 문자 수다.
MAX_PREVIEW_LENGTH = 72

#: 머리 줄에 이름을 싣는 최대 root 수다.
MAX_HEADER_ROOTS = 2

#: `not-found:` 줄에 싣는 최대 id 수다.
MAX_MISSING_ROOTS = 5

#: 파이썬 토크나이저가 줄로 세는 줄바꿈이다. `str.splitlines`는 폼 피드 등에서도 나눠 `ast`의 줄 번호와 어긋난다.
_NEWLINE = re.compile(r"\r\n|\r|\n")


def format_agent_traversal(data: TraversalInput, read_text: Callable[[str], str | None]) -> str:
    """순회 결과를 압축 텍스트로 쓴다.

    Args:
        data: 순회 문서와 같은 조립 입력.
        read_text: 프로젝트 상대 경로의 소스를 읽는 함수(읽을 수 없으면 None, 미리보기를 생략한다).

    Returns:
        줄바꿈으로 끝나는 텍스트.
    """
    nodes = data.graph.node_map()
    reached = data.result.reached
    lines = [_header(data, nodes)]
    lines.extend(_reached_line(entry, nodes[entry.id], read_text) for entry in reached[:MAX_AGENT_LINES])
    if len(reached) > MAX_AGENT_LINES:
        lines.append(f"  ... +{len(reached) - MAX_AGENT_LINES} more (re-run with --format json for full list)")
    missing = [root for root in data.requested if root in data.missing]
    if missing:
        lines.append(f"not-found: {_joined(missing, MAX_MISSING_ROOTS)}")
    limitations = traversal_limitations(data, nodes)
    if limitations:
        lines.append(f"unknown: {len(limitations)} repo-wide limitation(s) (see --format json)")
    return "\n".join(lines) + "\n"


def _header(data: TraversalInput, nodes: dict[str, GraphNode]) -> str:
    """root·도달 수·관찰한 최대 깊이·디스패치 모드·잘림 이유를 싣는 머리 줄이다.

    Args:
        data: 조립 입력.
        nodes: 정점 사전.

    Returns:
        머리 줄.
    """
    label = "REACH" if data.direction == "dependencies" else "IMPACT"
    roots = [
        f"{root} (not-found)" if root in data.missing else f"{_short_name(root)} ({_place(nodes[root].location)})"
        for root in data.requested
    ]
    depth = max((entry.depth for entry in data.result.reached), default=0)
    line = (
        f"[{label}] {_joined(roots, MAX_HEADER_ROOTS)} | reached:{len(data.result.reached)} | depth:{depth} "
        f"| dispatch:{data.dispatch}"
    )
    reasons = truncation_reasons(data)
    return f"{line} | truncated:{','.join(reasons)}" if reasons else line


def _reached_line(entry: ReachedSymbol, node: GraphNode, read_text: Callable[[str], str | None]) -> str:
    """도달 심볼 한 줄이다.

    Args:
        entry: 도달 정점.
        node: 정점.
        read_text: 소스를 읽는 함수.

    Returns:
        들여쓴 한 줄.
    """
    line = f"  d{entry.depth} {_place(node.location)} {_short_name(node.id)} [{entry.evidence}]"
    preview = _preview(node.location, read_text)
    return f"{line} | {preview}" if preview else line


def _preview(location: NodeLocation, read_text: Callable[[str], str | None]) -> str:
    """위치의 소스 줄을 앞뒤 공백 없이 상한까지 자른다. 터미널 제어 문자는 공백으로 바꾼다.

    Args:
        location: 위치.
        read_text: 소스를 읽는 함수.

    Returns:
        미리보기(줄이 없거나 읽을 수 없으면 빈 문자열).
    """
    if location.line is None:
        return ""
    source = _NEWLINE.split(read_text(location.path) or "")
    if location.line > len(source):
        return ""
    return FORBIDDEN_CHARACTERS.sub(" ", source[location.line - 1]).strip()[:MAX_PREVIEW_LENGTH].rstrip()


def _place(location: NodeLocation) -> str:
    """`경로:줄` 표기다. 줄이 없는 모듈 정점은 줄을 지어내지 않고 경로만 쓴다.

    Args:
        location: 위치.

    Returns:
        표기.
    """
    return location.path if location.line is None else f"{location.path}:{location.line}"


def _short_name(symbol: str) -> str:
    """심볼 id에서 경로를 뺀 점 경로다.

    Args:
        symbol: 심볼 id(`<경로>#<점 경로>`).

    Returns:
        점 경로.
    """
    return symbol.rpartition("#")[2]


def _joined(items: list[str], limit: int) -> str:
    """앞 항목을 쉼표로 잇고 나머지는 수로 줄인다.

    Args:
        items: 항목.
        limit: 그대로 싣는 최대 수.

    Returns:
        이은 문자열.
    """
    text = ", ".join(items[:limit])
    return f"{text} +{len(items) - limit}" if len(items) > limit else text
