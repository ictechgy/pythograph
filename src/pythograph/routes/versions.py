"""프레임워크 버전 선언 확인.

pythograph의 라우팅 규칙은 특정 메이저 버전의 소스로 확인했다(Django 5, DRF 3, Flask 3 — `docs/HTTP-ROUTES.md`).
프로젝트가 그 메이저로 제한된 버전을 선언했는지 잠금·요구 파일에서 정적으로 읽는다. 확인하지 못하면
`route-framework-version-unknown:` 한계를 낸다(규칙이 다른 버전에서 다를 수 있다는 공백 신고).

읽는 파일(프로젝트 루트와 모듈 루트): `uv.lock`·`poetry.lock`·`pdm.lock`(정확한 버전), `Pipfile.lock`,
`requirements*.txt`·`requirements/*.txt`, `pyproject.toml`, `setup.cfg`, `Pipfile`. 파일은 실행하지 않는다.

요구 문자열은 의존성을 선언하는 자리에서만 읽는다(`_declaration_text`). 주석(`# TODO aiohttp>=3.12`)이나 패키지 설명
(`description = "requires aiohttp>=3.13"`)에 적힌 버전은 설치되는 버전을 정하지 않으므로 증거가 아니다. 인라인 표
(`project = {description = "…", dependencies = […]}`)는 값을 TOML로 읽어(3.11 이상은 표준 라이브러리 `tomllib`, 3.10은
같은 결과를 내는 작은 읽개) 의존성 키의 값만 남긴다.
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass
from itertools import islice
from pathlib import PurePosixPath

from pythograph.source.project import MAX_SCANNED_ENTRIES, Project

if sys.version_info >= (3, 11):
    import tomllib

#: 읽을 선언 파일의 최대 크기다.
MAX_MANIFEST_BYTES = 2 * 1024 * 1024

# 아래 정규식은 선언 파일(최대 2 MiB, 저장소가 정한 내용)을 훑으므로 일치하지 않는 입력에서도 선형이어야 한다. 같은
# 공백을 나눠 가질 수 있는 수량자를 붙여 두거나 줄을 넘는 무한 문자 클래스를 시작 위치마다 끝까지 훑게 두면, 긴 공백·빈
# 줄·닫히지 않은 괄호 하나로 입력 길이의 제곱만큼 역추적한다. 그래서 공백은 한 가지 방법으로만 나뉘게 쓰고 괄호 안은
# 다음 괄호까지만 훑는다. PEP 508·TOML에 맞는 선언은 전과 같은 결과를 낸다.

#: 잠금 파일의 패키지 블록에서 (이름, 버전)을 읽는 정규식이다. 두 줄 사이 공백은 첫 줄바꿈의 앞과 뒤로만 나눈다(빈 줄을
#: 사이에 둔 블록도 전처럼 읽는다).
_LOCK_PACKAGE = re.compile(r'name\s*=\s*"(?P<name>[^"]+)"[^\S\n]*\n\s*version\s*=\s*"(?P<version>[^"]+)"')

#: 요구 문자열(`django>=5.2,<6`)을 찾는 정규식이다. extras 뒤 공백은 extras 묶음 안에 두고, extras는 대괄호 없는 이름
#: 목록만 받는다(PEP 508). 그래야 `[a[a…`처럼 열린 괄호가 이어져도 시작 위치마다 다음 괄호까지만 훑는다.
_REQUIREMENT = re.compile(
    r"(?im)(?:^|[\"'\s,\[])(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\[\]]*\]\s*)?"
    r"(?P<spec>(?:(?:===|==|~=|!=|<=|>=|<|>)\s*[0-9][0-9A-Za-z.*+!-]*\s*,?\s*)+)"
)

#: poetry 표기(`django = "^5.2"`)를 찾는 정규식이다. 줄 머리 공백은 줄바꿈을 넘지 않고(빈 줄 다음 이름은 그 줄의 `^`에서
#: 찾는다), 쉼표 앞뒤 공백은 한 가지로만 맞추고, 인라인 표는 다음 중괄호까지만 훑는다(`version` 앞 값에 `{`가 든 표는
#: 읽지 않는다).
_POETRY = re.compile(
    r"(?im)^[^\S\n]*(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*=\s*(?:\{[^{}]*version\s*=\s*)?"
    r'"(?P<spec>(?:[\^~]?[0-9][0-9A-Za-z.*]*|(?:(?:===|==|~=|!=|<=|>=|<|>)\s*[0-9][0-9A-Za-z.*]*\s*(?:,\s*)?)+))"'
)


#: TOML 한 줄을 문자열·주석·그 밖의 조각으로 나누는 정규식이다(조각의 첫 글자가 서로 달라 입력 길이에 선형이다).
#: 닫히지 않은 문자열은 줄 끝까지를 문자열로 본다.
_TOML_TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"?|\'[^\']*\'?|#.*|[^"\'#]+')


def normalize_name(name: str) -> str:
    """패키지 이름을 PEP 503 규칙으로 정규화한다.

    Args:
        name: 패키지 이름.

    Returns:
        소문자, `-`·`_`·`.` 연속을 `-` 하나로 바꾼 이름.
    """
    return re.sub(r"[-_.]+", "-", name).lower()


def declared_majors(project: Project) -> dict[str, set[int | None]]:
    """선언 파일에서 패키지별로 제한된 메이저 버전을 모은다.

    Args:
        project: 분석 대상 프로젝트.

    Returns:
        정규화한 패키지 이름 → 메이저 집합(범위가 한 메이저로 제한되지 않으면 None 원소).
    """
    majors: dict[str, set[int | None]] = {}
    for path in _manifest_files(project):
        text = project.read_text(path, MAX_MANIFEST_BYTES)
        if text is None:
            continue
        for name, major in _manifest_majors(path, text):
            majors.setdefault(normalize_name(name), set()).add(major)
    return majors


def _manifest_files(project: Project) -> list[str]:
    """읽을 선언 파일 경로를 모은다.

    Args:
        project: 프로젝트.

    Returns:
        프로젝트 상대 경로 목록.
    """
    roots = list(dict.fromkeys(["", *project.module_roots]))
    names = ("uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock", "pyproject.toml", "setup.cfg", "Pipfile")
    files: list[str] = []
    for root in roots:
        base = f"{root}/" if root else ""
        files.extend(f"{base}{name}" for name in names)
        files.extend(_requirement_files(project, root))
    return [path for path in dict.fromkeys(files) if project.is_file(path)]


def _requirement_files(project: Project, root: str) -> list[str]:
    """`requirements*.txt`와 `requirements/*.txt`를 찾는다.

    Args:
        project: 프로젝트.
        root: 프로젝트 상대 디렉터리.

    Returns:
        경로 목록.
    """
    found: list[str] = []
    for name in _directory_names(project, root):
        relative = PurePosixPath(root, name).as_posix() if root else name
        if name.startswith("requirements") and name.endswith(".txt"):
            found.append(relative)
        elif name == "requirements" and project.is_directory(relative):
            found.extend(
                f"{relative}/{child}" for child in _directory_names(project, relative) if child.endswith(".txt")
            )
    return found


def _directory_names(project: Project, relative: str) -> list[str]:
    """디렉터리 항목 이름을 정렬해 돌려준다. 열거는 소스 순회와 같은 항목 상한보다 하나 더 꺼내면 멈춘다.

    상한을 넘으면 파일시스템 열거 순서에 따른 일부를 고르지 않고 아무것도 돌려주지 않는다. 그런 디렉터리는 소스
    순회에서도 항목 상한을 넘겨 한계(`Project.scan_capped`)로 남으므로, 요구 파일을 읽지 않은 공백이 조용히 숨지 않는다.

    Args:
        project: 프로젝트.
        relative: 프로젝트 상대 디렉터리.

    Returns:
        항목 이름(정렬), 읽지 못하거나 상한을 넘으면 빈 목록.
    """
    try:
        with project.scan_directory(relative) as iterator:
            names = [entry.name for entry in islice(iterator, MAX_SCANNED_ENTRIES + 1)]
    except OSError:
        return []
    return sorted(names) if len(names) <= MAX_SCANNED_ENTRIES else []


def _manifest_majors(path: str, text: str) -> list[tuple[str, int | None]]:
    """선언 파일 하나에서 (패키지, 메이저)를 읽는다.

    Args:
        path: 파일 경로.
        text: 내용.

    Returns:
        (이름, 메이저 또는 None) 목록.
    """
    return [(name, spec_major(spec)) for name, spec in _manifest_specs(path, text)]


def _manifest_specs(path: str, text: str) -> list[tuple[str, str]]:
    """선언 파일 하나에서 (패키지, 버전 지정자)를 읽는다. 잠금 파일의 정확한 버전은 `==버전`이다.

    Args:
        path: 파일 경로.
        text: 내용.

    Returns:
        (이름, 지정자) 목록.
    """
    name = PurePosixPath(path).name
    if name in ("uv.lock", "poetry.lock", "pdm.lock"):
        return [(match["name"], "==" + match["version"]) for match in _LOCK_PACKAGE.finditer(text)]
    if name == "Pipfile.lock":
        return _pipfile_lock(text)
    text = _declaration_text(name, text)
    results = [(match["name"], match["spec"]) for match in _REQUIREMENT.finditer(text)]
    if name in ("pyproject.toml", "Pipfile"):
        results.extend((match["name"], match["spec"]) for match in _POETRY.finditer(text))
    return results


def _declaration_text(name: str, text: str) -> str:
    """선언 파일에서 의존성을 선언하는 줄만 남긴다(줄 수와 줄 순서는 그대로 둔다).

    Args:
        name: 파일 이름.
        text: 내용.

    Returns:
        주석과 의존성 선언이 아닌 줄을 빈 줄로 바꾼 내용.
    """
    if name in ("pyproject.toml", "Pipfile"):
        return _toml_declarations(text)
    if name == "setup.cfg":
        return _cfg_declarations(text)
    return _requirement_lines(text)


def _requirement_lines(text: str) -> str:
    """요구 파일에서 주석과 옵션 줄(`-r other.txt`, `--hash=…`)을 지운다.

    pip는 줄 머리의 `#`와 공백 뒤의 `#`부터 줄 끝까지를 주석으로 본다(`#egg=` 같은 URL 조각은 주석이 아니다).

    Args:
        text: 내용.

    Returns:
        요구 줄만 남긴 내용.
    """
    lines: list[str] = []
    for line, ending in _split_lines(text):
        # 주석 내용만 지우고 `#`는 남긴다. 지정자 정규식이 줄 끝 공백을 넘어 다음 줄까지 잡지 않게 하는 경계다.
        kept = re.sub(r"(?:^|(?<=\s))#.*", "#", line)
        lines.append(("" if kept.lstrip().startswith("-") else kept) + ending)
    return "".join(lines)


def _split_lines(text: str) -> list[tuple[str, str]]:
    """내용을 (줄 본문, 줄 끝 문자)로 나눈다. 줄 끝을 그대로 붙여 되돌리면 지우지 않은 줄은 바이트 단위로 같다.

    Args:
        text: 내용.

    Returns:
        (본문, `\\n`·`\\r\\n` 등 줄 끝) 목록.
    """
    pairs: list[tuple[str, str]] = []
    for raw in text.splitlines(keepends=True):
        body = raw.rstrip("\r\n")
        pairs.append((body, raw[len(body) :]))
    return pairs


def _toml_code(line: str) -> tuple[str, str]:
    """TOML 한 줄에서 주석을 지운 원문과, 문자열 내용까지 지운 구조(대괄호·등호만 남긴 것)를 돌려준다.

    Args:
        line: 한 줄.

    Returns:
        (주석 없는 원문, 문자열 내용을 지운 구조 문자열).
    """
    kept: list[str] = []
    shape: list[str] = []
    for token in _TOML_TOKEN.finditer(line):
        text = token.group()
        if text.startswith("#"):
            break
        kept.append(text)
        if text[0] not in "\"'":
            shape.append(text)
    return "".join(kept), "".join(shape)


#: 의존성을 선언하는 도구의 `[tool.<이름>]` 표다. 이 표와 그 하위 표에서만 `…dependencies` 키·표를 선언으로 읽는다.
_DEPENDENCY_TOOLS = frozenset({"poetry", "uv", "pdm", "hatch", "rye"})

#: 표 전체가 의존성 선언인 최상위 표다(`[dependency-groups]`, Pipfile의 `[packages]`·`[dev-packages]`).
_DEPENDENCY_ROOT_TABLES = frozenset({"dependency-groups", "packages", "dev-packages"})


#: TOML 키 조각 하나(맨 키, 큰따옴표·작은따옴표 키)다. 조각의 첫 글자가 서로 달라 입력 길이에 선형이다.
_TOML_KEY_PART = re.compile(r"[A-Za-z0-9_-]+|\"[^\"]*\"|'[^']*'")

#: 키 줄(`a.b = …`)의 등호 앞 부분이다. 점 앞뒤 공백은 TOML이 허용한다.
_TOML_KEY = re.compile(
    r"\s*((?:[A-Za-z0-9_-]+|\"[^\"]*\"|'[^']*')(?:[^\S\n]*\.[^\S\n]*(?:[A-Za-z0-9_-]+|\"[^\"]*\"|'[^']*'))*)[^\S\n]*="
)


def _table_parts(table: str) -> tuple[str, ...]:
    """점으로 이은 TOML 표 이름·키를 조각으로 나눈다(따옴표·공백 제거, 따옴표 안의 점은 나누지 않는다).

    Args:
        table: 표 이름 또는 점 키.

    Returns:
        조각 튜플.
    """
    return tuple(part.strip("\"'") if part[0] in "\"'" else part for part in _TOML_KEY_PART.findall(table))


def _declaring_table(parts: tuple[str, ...]) -> bool:
    """표가 의존성을 선언할 수 있는 자리(`[project…]`, 아는 도구의 `[tool.<이름>…]`)인지 본다.

    `[tool.mytool.packages]`처럼 이름만 비슷한 임의 도구의 표는 선언이 아니다. 그런 표의
    `description = "TODO aiohttp>=3.12"`를 선언으로 읽으면 하한 없는 실제 선언보다 높은 버전을 증명한 것이 된다.

    Args:
        parts: 표 이름 조각.

    Returns:
        그렇다면 True.
    """
    if parts[:1] == ("project",):
        return True
    return parts[:1] == ("tool",) and len(parts) >= 2 and parts[1] in _DEPENDENCY_TOOLS


def _dependency_prefix(path: tuple[str, ...]) -> int | None:
    """TOML 경로에서 의존성 선언 표에 해당하는 가장 짧은 앞부분의 길이를 돌려준다.

    선언 표는 `project.optional-dependencies`, `dependency-groups`, `tool.poetry.dependencies`,
    `tool.poetry.group.dev.dependencies`, `tool.pdm.dev-dependencies`, Pipfile의 `packages`·`dev-packages`와
    `project.dependencies`·`tool.uv.dev-dependencies` 같은 키다. 경로는 표 머리와 점 키를 이은 것이므로
    `[project]`의 `dependencies`와 루트의 `project.dependencies`는 같은 경로다.

    Args:
        path: 표 이름 조각과 키 조각을 이은 경로.

    Returns:
        앞부분 길이, 선언 경로가 아니면 None.
    """
    for size in range(1, len(path) + 1):
        prefix = path[:size]
        if size == 1 and prefix[0] in _DEPENDENCY_ROOT_TABLES:
            return size
        if size >= 2 and _declaring_table(prefix) and prefix[-1].endswith("dependencies"):
            return size
    return None


#: 지정자 하나(`>=3.12`, poetry `^3.12`)다. 읽지 못한 인라인 표에서 버전 증거를 지울 때 쓴다.
_SPEC = re.compile(r"(?:===|==|~=|!=|<=|>=|<|>|\^|~)\s*[0-9][0-9A-Za-z.*+!-]*")

#: 인라인 표를 읽을 때 따라 들어가는 중첩 깊이의 상한이다.
_MAX_INLINE_DEPTH = 32

#: 인라인 표 하나가 차지할 수 있는 줄 수의 상한이다(닫히지 않은 괄호가 파일 끝까지 모으지 않게 한다).
_MAX_INLINE_LINES = 2000


@dataclass
class _Inline:
    """선언 표를 품을 수 있는 인라인 표 값(`project = {…}`)을 모으는 상태.

    Attributes:
        index: 값이 시작한 줄의 번호(남길 글을 이 줄에 쓴다).
        path: 키의 전체 경로.
        parts: 값의 줄들(주석 없는 원문). 인라인 표 안의 배열은 여러 줄에 걸칠 수 있다.
        balance: 아직 닫히지 않은 괄호 수.
        opaque: 값 안에 여러 줄 문자열이 있어 읽지 않기로 했는지.
    """

    index: int
    path: tuple[str, ...]
    parts: list[str]
    balance: int
    opaque: bool = False


def _balance(shape: str) -> int:
    """문자열 내용을 지운 줄 구조에서 열린 괄호 수에서 닫힌 괄호 수를 뺀다.

    Args:
        shape: 줄 구조.

    Returns:
        괄호 차이.
    """
    return sum(shape.count(mark) for mark in "{[") - sum(shape.count(mark) for mark in "}]")


def _inline_start(line: str, table: tuple[str, ...], shape: str, index: int) -> _Inline | None:
    """키 줄이 선언 표를 품을 수 있는 인라인 표(`project = {dependencies = […]}`)를 시작하는지 본다.

    선언 경로 자체의 값(`dependencies = {…}`)은 값 전체가 선언이라 여기서 다루지 않는다. 선언 경로가 아닌
    `project`·`tool`·`tool.poetry` 같은 키의 인라인 표는 `description`처럼 선언이 아닌 문자열도 품으므로 값을 읽어
    의존성 키의 값만 남겨야 한다.

    Args:
        line: 주석 없는 줄.
        table: 지금 표의 이름 조각.
        shape: 문자열 내용을 지운 줄 구조.
        index: 줄 번호.

    Returns:
        모으기 상태, 그런 줄이 아니면 None.
    """
    key = _TOML_KEY.match(line)
    if key is None:
        return None
    path = table + _table_parts(key.group(1))
    value = line[key.end() :]
    capable = path == ("tool",) or _declaring_table(path)
    if not capable or _dependency_prefix(path) is not None or not value.lstrip().startswith("{"):
        return None
    return _Inline(index, path, [value], _balance(shape))


def _inline_text(inline: _Inline) -> str:
    """모은 인라인 표에서 선언으로 남길 글(한 줄)을 만든다.

    값을 TOML로 읽어 의존성 경로의 값만 남긴다. 읽지 못한 값은 버전 지정자를 모두 지우고 남긴다. 그러면 그 안의
    패키지 이름은 하한 없는 선언으로 세어져, 가려진 선언보다 높은 버전을 증명하지 않는다.

    Args:
        inline: 모으기 상태.

    Returns:
        남길 글.
    """
    text = "\n".join(inline.parts)
    value = _parse_inline(text) if inline.balance <= 0 and not inline.opaque else None
    if not isinstance(value, dict):
        return " ".join(_SPEC.sub("", text).split())
    found: list[str] = []
    _collect_declared(inline.path, value, found, 0)
    return ", ".join('"' + " ".join(item.replace('"', "'").split()) + '"' for item in found)


def _collect_declared(path: tuple[str, ...], value: object, found: list[str], depth: int) -> None:
    """읽은 TOML 값에서 의존성 선언 경로의 요구 문자열을 모은다.

    Args:
        path: 값의 전체 경로.
        value: 읽은 값.
        found: 채울 목록.
        depth: 따라 들어간 깊이.
    """
    if depth > _MAX_INLINE_DEPTH:
        return
    if _dependency_prefix(path) is not None:
        _declared_values(value, found, depth)
    elif isinstance(value, dict):
        for key, inner in value.items():
            _collect_declared((*path, str(key)), inner, found, depth + 1)


def _declared_values(value: object, found: list[str], depth: int) -> None:
    """의존성 선언 값 하나에서 요구 문자열과 패키지 이름을 모은다.

    목록의 문자열은 요구 문자열(`"aiohttp>=3.12"`)이다. 표는 두 모양이 있다: 묶음 이름 → 요구 목록
    (`optional-dependencies = {dev = […]}`)이면 목록을 읽고, 패키지 이름 → 버전(`dependencies = {aiohttp = "^3.12"}`)
    이면 이름만 남긴다. 한 줄 안에서는 poetry 표기를 요구 정규식이 읽는 모양으로 남길 수 없으므로 그 패키지는 하한 없는
    선언으로 센다(틀린 하한을 증명하지 않는다).

    Args:
        value: 선언 값.
        found: 채울 목록.
        depth: 따라 들어간 깊이.
    """
    if depth > _MAX_INLINE_DEPTH:
        return
    if isinstance(value, str):
        found.append(value)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, (str, list)):
                _declared_values(item, found, depth + 1)
    elif isinstance(value, dict):
        for key, inner in value.items():
            if isinstance(inner, list):
                _declared_values(inner, found, depth + 1)
                if all(isinstance(item, str) for item in inner):
                    continue
            # 패키지 이름 → 버전(문자열·표·여러 제약 목록)이면 이름만 남긴다.
            found.append(str(key))


def _parse_inline(text: str) -> object:
    """TOML 값 하나(인라인 표)를 읽는다.

    3.11 이상은 표준 라이브러리 `tomllib`으로, 3.10은 `_InlineReader`로 읽는다(`tomllib`은 3.11에 들어왔고 pythograph는
    런타임 의존성을 두지 않는다).

    Args:
        text: 값의 원문(주석 없음).

    Returns:
        읽은 값(표는 dict, 배열은 list, 문자열은 str), 읽지 못하면 None.
    """
    if sys.version_info >= (3, 11):
        try:
            return tomllib.loads("value = " + text).get("value")
        except (tomllib.TOMLDecodeError, RecursionError):
            return None
    return _InlineReader(text).parse()


#: TOML 기본 문자열의 한 글자 이스케이프다.
_TOML_ESCAPES = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}

#: 맨 키 하나다.
_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")

#: 문자열·배열·표가 아닌 값(숫자·불·날짜)이다. 다음 구분자 앞까지다.
_BARE_VALUE = re.compile(r"[^,\]}\s\[{\"'=]+(?:[^\S\n]+[^,\]}\s\[{\"'=]+)*")


class _InlineReader:
    """TOML 인라인 값 읽개(`tomllib`이 없는 3.10용).

    인라인 표·배열·한 줄 문자열·맨 값만 읽는다. 여러 줄 문자열과 읽지 못한 문법은 실패로 돌려주고, 호출자는 그 값의
    버전 증거를 쓰지 않는다.
    """

    def __init__(self, text: str) -> None:
        """읽개를 만든다.

        Args:
            text: 값의 원문(주석 없음).
        """
        self.text = text
        self.at = 0

    def parse(self) -> object:
        """값 하나를 끝까지 읽는다.

        Returns:
            읽은 값, 문법을 읽지 못했거나 값 뒤에 글이 남으면 None.
        """
        try:
            self._skip(False)
            value = self._value(0)
            self._skip(True)
        except ValueError:
            return None
        return value if self.at == len(self.text) else None

    def _skip(self, newlines: bool) -> None:
        """공백을 건너뛴다.

        Args:
            newlines: 줄바꿈도 건너뛰는지(배열 안과 값 끝에서만 허용된다).
        """
        blank = " \t\r\n" if newlines else " \t"
        while self.at < len(self.text) and self.text[self.at] in blank:
            self.at += 1

    def _peek(self) -> str:
        """지금 글자를 돌려준다.

        Returns:
            글자, 끝이면 빈 문자열.
        """
        return self.text[self.at : self.at + 1]

    def _expect(self, mark: str) -> None:
        """지금 글자가 `mark`이면 넘어가고 아니면 실패한다.

        Args:
            mark: 기대하는 글자.
        """
        if self._peek() != mark:
            raise ValueError(mark)
        self.at += 1

    def _value(self, depth: int) -> object:
        """값 하나를 읽는다.

        Args:
            depth: 중첩 깊이.

        Returns:
            표는 dict, 배열은 list, 문자열은 str, 그 밖의 값은 None.
        """
        if depth > _MAX_INLINE_DEPTH:
            raise ValueError("depth")
        mark = self._peek()
        if mark == "{":
            return self._table(depth)
        if mark == "[":
            return self._array(depth)
        if mark in ('"', "'"):
            return self._string()
        bare = _BARE_VALUE.match(self.text, self.at)
        if bare is None:
            raise ValueError("value")
        self.at = bare.end()
        return None

    def _table(self, depth: int) -> dict[str, object]:
        """인라인 표를 읽는다.

        Args:
            depth: 중첩 깊이.

        Returns:
            키 → 값(점 키는 중첩 표로 편다).
        """
        self._expect("{")
        table: dict[str, object] = {}
        self._skip(False)
        while self._peek() != "}":
            parts = self._key()
            self._expect("=")
            self._skip(False)
            _nest(table, parts, self._value(depth + 1))
            self._skip(False)
            if self._peek() == ",":
                self.at += 1
                self._skip(False)
                if self._peek() == "}":
                    raise ValueError("comma")  # TOML 1.0의 인라인 표는 마지막 쉼표를 허용하지 않는다.
            elif self._peek() != "}":
                raise ValueError("table")
        self.at += 1
        return table

    def _key(self) -> list[str]:
        """점으로 이은 키를 읽는다(등호 앞까지).

        Returns:
            키 조각 목록.
        """
        parts: list[str] = []
        while True:
            self._skip(False)
            if self._peek() in ('"', "'"):
                parts.append(self._string())
            else:
                bare = _BARE_KEY.match(self.text, self.at)
                if bare is None:
                    raise ValueError("key")
                parts.append(bare.group())
                self.at = bare.end()
            self._skip(False)
            if self._peek() != ".":
                return parts
            self.at += 1

    def _array(self, depth: int) -> list[object]:
        """배열을 읽는다(원소 사이의 줄바꿈과 마지막 쉼표를 허용한다).

        Args:
            depth: 중첩 깊이.

        Returns:
            원소 목록.
        """
        self._expect("[")
        items: list[object] = []
        self._skip(True)
        while self._peek() != "]":
            items.append(self._value(depth + 1))
            self._skip(True)
            if self._peek() == ",":
                self.at += 1
                self._skip(True)
            elif self._peek() != "]":
                raise ValueError("array")
        self.at += 1
        return items

    def _string(self) -> str:
        """한 줄 안에서 끝나는 문자열(기본 `"…"`, 리터럴 `'…'`, 같은 줄에서 닫는 세 겹 따옴표)을 읽는다.

        Returns:
            문자열 값.
        """
        quote = self._peek()
        closing = quote * 3 if self.text.startswith(quote * 3, self.at) else quote
        end = self.at + len(closing)
        chars: list[str] = []
        while end < len(self.text) and not self.text.startswith(closing, end):
            char = self.text[end]
            if char == "\n":
                raise ValueError("newline")
            if quote == '"' and char == "\\":
                char, end = _unescape(self.text, end)
            chars.append(char)
            end += 1
        if end >= len(self.text):
            raise ValueError("unterminated")
        self.at = end + len(closing)
        return "".join(chars)


def _unescape(text: str, at: int) -> tuple[str, int]:
    """TOML 기본 문자열의 이스케이프 하나를 푼다.

    Args:
        text: 원문.
        at: 역슬래시 위치.

    Returns:
        (푼 글자, 이스케이프의 마지막 글자 위치).
    """
    mark = text[at + 1 : at + 2]
    if mark in _TOML_ESCAPES:
        return _TOML_ESCAPES[mark], at + 1
    size = {"u": 4, "U": 8}.get(mark)
    digits = text[at + 2 : at + 2 + size] if size else ""
    if not size or len(digits) != size or re.fullmatch(r"[0-9A-Fa-f]+", digits) is None:
        raise ValueError("escape")
    code = int(digits, 16)
    if code > 0x10FFFF or 0xD800 <= code <= 0xDFFF:
        raise ValueError("escape")
    return chr(code), at + 1 + size


def _nest(table: dict[str, object], parts: list[str], value: object) -> None:
    """점 키를 중첩 표로 펴서 값을 넣는다. 같은 키를 두 번 정의하면 실패한다(TOML 오류).

    Args:
        table: 표.
        parts: 키 조각.
        value: 값.
    """
    current = table
    for part in parts[:-1]:
        inner = current.setdefault(part, {})
        if not isinstance(inner, dict):
            raise ValueError("key")
        current = inner
    if parts[-1] in current:
        raise ValueError("duplicate")
    current[parts[-1]] = value


def _declaration_line(line: str, table: tuple[str, ...], shape: str) -> str | None:
    """표 `table` 안의 한 줄(깊이 0)에서 선언으로 남길 글을 돌려준다.

    표 머리와 점 키를 하나의 경로로 이어서 판정한다. TOML에서 `[project]`의 `dependencies = […]`와 루트의
    `project.dependencies = […]`는 같은 값이므로, 한쪽만 읽으면 낮은 하한 선언이 숨어 더 높은 버전을 증명한 것이
    된다. 선언 표 아래로 두 단계 넘게 들어간 키(`[tool.poetry.dependencies]`의 `aiohttp.version = "^3.12"`,
    `[tool.poetry.dependencies.aiohttp]`의 `version`)는 요구 정규식이 읽는 모양이 아니므로 패키지 이름만 남긴다.
    그러면 그 패키지는 하한 없는 선언으로 세어진다(틀린 하한을 증명하지 않는다).

    Args:
        line: 주석 없는 줄.
        table: 지금 표의 이름 조각.
        shape: 문자열 내용을 지운 줄 구조.

    Returns:
        남길 글, 선언이 아니면 None.
    """
    key = _TOML_KEY.match(line)
    path = table + (_table_parts(key.group(1)) if key is not None else ())
    size = _dependency_prefix(path)
    if size is None:
        return None
    below = path[size:]
    if len(below) >= 2:
        return f'"{below[0]}"'
    if key is not None and len(below) == 1 and len(path) - len(table) > 1:
        # 점 키(`dependencies.aiohttp = "^3.9"`)는 표 안의 키와 같은 모양(`aiohttp = "^3.9"`)으로 바꿔 남긴다.
        return f"{below[0]} ={line[key.end() :]}"
    return line


def _toml_declarations(text: str) -> str:
    """`pyproject.toml`·`Pipfile`에서 의존성 선언 값만 남긴다.

    남기는 것: 표 머리와 점 키를 이은 경로가 의존성 선언 표(`_dependency_prefix`)에 드는 줄과 그 값의 이어지는 줄
    (여러 줄 배열)이다. `[project]`의 `dependencies`·`optional-dependencies`, 루트의 `project.dependencies`,
    `[project.optional-dependencies]`, `[dependency-groups]`, `[tool.poetry.dependencies]`, `[tool.uv]`의
    `dev-dependencies`, Pipfile의 `[packages]`·`[dev-packages]`가 그렇다. 그 밖의 표와 키는 이름이 비슷해도 선언이
    아니다. 여러 줄 문자열(`description = \"\"\"…\"\"\"`) 안의 줄도 선언이 아니다.

    Args:
        text: 내용.

    Returns:
        선언 줄만 남긴 내용.
    """
    lines: list[str] = []
    table: tuple[str, ...] = ()
    depth = 0
    multiline = False
    inline: _Inline | None = None
    for raw, ending in _split_lines(text):
        if multiline or raw.count('"""') % 2 or raw.count("'''") % 2:
            multiline = multiline != bool((raw.count('"""') + raw.count("'''")) % 2)
            if inline is not None:
                # 여러 줄 문자열이 낀 인라인 표는 읽지 않는다(그 값의 버전 증거를 쓰지 않는다).
                inline.parts.append(raw)
                inline.opaque = True
            lines.append(ending)
            continue
        line, shape = _toml_code(raw)
        if inline is not None:
            inline.parts.append(line)
            inline.balance += _balance(shape)
            lines.append(ending)
            inline = _settle_inline(lines, inline)
            continue
        header = re.match(r"\s*\[\[?([^\[\]]+)\]\]?\s*$", line) if depth == 0 else None
        if header is not None:
            # 읽지 못한 표 이름은 루트로 치지 않는다(루트 키로 판정하면 그 표의 키가 선언이 된다).
            table = _table_parts(header.group(1)) or ("",)
            lines.append(ending)
            continue
        inline = _inline_start(line, table, shape, len(lines)) if depth == 0 else None
        if inline is not None:
            lines.append(ending)
            inline = _settle_inline(lines, inline)
            continue
        kept = line if depth > 0 else _declaration_line(line, table, shape)
        if kept is not None:
            depth = max(depth + shape.count("[") - shape.count("]"), 0)
        lines.append((kept or "") + ending)
    if inline is not None:
        lines[inline.index] = _inline_text(inline) + lines[inline.index]
    return "".join(lines)


def _settle_inline(lines: list[str], inline: _Inline) -> _Inline | None:
    """모으던 인라인 표가 닫혔으면(또는 줄 상한을 넘었으면) 남길 글을 시작 줄에 쓴다.

    Args:
        lines: 지금까지 만든 줄(시작 줄에는 줄 끝 문자만 있다).
        inline: 모으기 상태.

    Returns:
        아직 닫히지 않았으면 그 상태, 끝났으면 None.
    """
    if inline.balance > 0 and len(inline.parts) < _MAX_INLINE_LINES:
        return inline
    lines[inline.index] = _inline_text(inline) + lines[inline.index]
    return None


def _cfg_declarations(text: str) -> str:
    """`setup.cfg`에서 `[options]`의 `install_requires`·`tests_require`·`setup_requires`와
    `[options.extras_require]`의 값만 남긴다(`[metadata]`의 설명과 주석은 선언이 아니다).

    Args:
        text: 내용.

    Returns:
        선언 줄만 남긴 내용.
    """
    lines: list[str] = []
    section = ""
    kept = False
    for raw, ending in _split_lines(text):
        line = re.sub(r"(?:^|(?<=\s))[#;].*", "#", raw)
        header = re.match(r"\[([^\]]+)\]\s*$", line)
        if header is not None:
            section, kept = header.group(1).strip(), False
            lines.append(ending)
            continue
        key = re.match(r"([A-Za-z0-9_.-]+)\s*[=:]", line)
        if key is not None:
            requires = key.group(1) in ("install_requires", "tests_require", "setup_requires")
            kept = section == "options.extras_require" or (section == "options" and requires)
        lines.append((line if kept else "") + ending)
    return "".join(lines)


def _pipfile_lock(text: str) -> list[tuple[str, str]]:
    """`Pipfile.lock`(JSON)의 정확한 버전을 읽는다.

    Args:
        text: 내용.

    Returns:
        (이름, 지정자) 목록.
    """
    try:
        document = json.loads(text)
    except ValueError:
        return []
    results: list[tuple[str, str]] = []
    for section in ("default", "develop"):
        packages = document.get(section, {}) if isinstance(document, dict) else {}
        for package, info in packages.items() if isinstance(packages, dict) else []:
            version = info.get("version") if isinstance(info, dict) else None
            if isinstance(version, str):
                results.append((package, version))
    return results


def declared_minimum(project: Project, package: str) -> tuple[int, int] | None:
    """선언 파일이 증명하는 패키지의 최소 (메이저, 마이너)를 돌려준다.

    선언이 모두 하한을 가질 때만 그 하한 중 가장 낮은 것을 쓴다(`==3.14.3`, `~=3.11`, `>=3.12,<4`, poetry `^3.11`).
    선언이 없거나 하나라도 하한이 없으면 None이다.

    Args:
        project: 분석 대상 프로젝트.
        package: 정규화한 패키지 이름.

    Returns:
        (메이저, 마이너) 또는 None.
    """
    minimums: list[tuple[int, int] | None] = []
    for path in _manifest_files(project):
        text = project.read_text(path, MAX_MANIFEST_BYTES)
        if text is None:
            continue
        minimums.extend(
            spec_minimum(spec) for name, spec in _manifest_specs(path, text) if normalize_name(name) == package
        )
        if _unconstrained(path, text, package):
            # 지정자 없는 선언(`dependencies = ["aiohttp"]`, `aiohttp = "*"`, URL 참조)은 어떤 버전이든 받는다.
            minimums.append(None)
    if not minimums or any(item is None for item in minimums):
        return None
    return min(item for item in minimums if item is not None)


def _unconstrained(path: str, text: str, package: str) -> bool:
    """선언 파일에 패키지를 버전 지정자 없이 적은 자리가 있는지 본다.

    지정자 정규식은 지정자가 붙은 선언만 찾으므로, 지정자 없는 선언(`"aiohttp"`, `aiohttp[speedups]`,
    `aiohttp = "*"`, `aiohttp @ git+…`)은 목록에 나오지 않는다. 그런 선언을 빼고 남은 하한만 보면 증명하지 못한 버전을
    증명한 것이 된다. 선언 줄(`_declaration_text`)에서 패키지 이름이 요구 이름 자리에 나왔는데 그 자리에서 시작하는
    지정자 일치가 없으면 지정자 없는 선언으로 센다. 잠금 파일은 항목마다 정확한 버전이 있어 보지 않는다.

    Args:
        path: 파일 경로.
        text: 내용.
        package: 정규화한 패키지 이름.

    Returns:
        있으면 True.
    """
    name = PurePosixPath(path).name
    if name.endswith(".lock"):
        return False
    declarations = _declaration_text(name, text)
    patterns = [_REQUIREMENT, _POETRY] if name in ("pyproject.toml", "Pipfile") else [_REQUIREMENT]
    constrained = {match.start("name") for pattern in patterns for match in pattern.finditer(declarations)}
    spelled = "[-_.]+".join(re.escape(part) for part in package.split("-"))
    mention = re.compile(rf"(?im)(?:^|(?<=[\"'\s,\[]))(?P<name>{spelled})(?![A-Za-z0-9._-])")
    return any(match.start("name") not in constrained for match in mention.finditer(declarations))


def _compact(spec: str) -> str:
    """지정자에서 공백 문자(공백·탭·CR·LF)를 모두 지운다.

    요구 정규식은 지정자 앞뒤와 절 사이의 공백을 줄바꿈까지 함께 잡는다. 공백(` `)만 지우면 CRLF 선언 파일(Windows
    체크아웃의 Git 기본값)의 줄 끝 `\\r`이나 탭이 버전 조각에 남아 `<6\\r`의 메이저와 `>=3.11\\r`의 마이너를
    읽지 못했다.

    Args:
        spec: 지정자 원문.

    Returns:
        공백 없는 지정자.
    """
    return "".join(spec.split())


def spec_minimum(spec: str) -> tuple[int, int] | None:
    """버전 지정자의 하한 (메이저, 마이너)를 돌려준다.

    Args:
        spec: 지정자(`==3.14.3`, `>=3.11`, `~=3.12.1`, `^3.11`, `~3.11`).

    Returns:
        하한, 없으면 None.
    """
    text = _compact(spec)
    if text[:1] in "^~" and text[1:2].isdigit():
        return _major_minor(text[1:])
    lowers = []
    for clause in filter(None, text.split(",")):
        match = re.match(r"(===|==|~=|>=|>)(.+)", clause)
        if match is not None:
            lowers.append(_major_minor(match.group(2)))
    found = [item for item in lowers if item is not None]
    return max(found) if found else None


def _major_minor(version: str) -> tuple[int, int] | None:
    """버전 문자열의 (메이저, 마이너)를 구한다(마이너가 없거나 `*`면 0).

    Args:
        version: 버전 문자열.

    Returns:
        (메이저, 마이너) 또는 None.
    """
    parts = version.split(".")
    if not parts[0].isdigit():
        return None
    minor = parts[1] if len(parts) > 1 else "0"
    return int(parts[0]), int(minor) if minor.isdigit() else 0


def _major(version: str) -> int | None:
    """정확한 버전 문자열의 메이저를 구한다.

    Args:
        version: 버전(`5.2.17`).

    Returns:
        메이저 또는 None.
    """
    head = version.strip().split(".")[0]
    return int(head) if head.isdigit() else None


def spec_major(spec: str) -> int | None:
    """버전 지정자가 한 메이저로 제한되면 그 메이저를 돌려준다.

    `==5.2.1`, `==5.*`, `~=5.2`, `>=5.2,<6`, `>=5.2,<5.3`, poetry `^5.2`·`~5.2`는 5다. 하한이나 상한이
    없거나 두 메이저에 걸치면 None이다.

    Args:
        spec: 지정자 문자열.

    Returns:
        메이저 또는 None.
    """
    text = _compact(spec)
    if text[:1] in "^~" and text[1:2].isdigit():
        return _major(text[1:])
    lower: int | None = None
    upper: int | None = None
    for clause in filter(None, text.split(",")):
        match = re.match(r"(===|==|~=|!=|<=|>=|<|>)(.+)", clause)
        if match is None:
            continue
        operator, version = match.groups()
        parts = version.split(".")
        major = int(parts[0]) if parts[0].isdigit() else None
        if major is None:
            return None
        if operator in ("==", "==="):
            return major
        if operator == "~=" and len(parts) >= 2:
            return major
        if operator in (">=", ">"):
            lower = major
        elif operator == "<=":
            upper = major
        elif operator == "<":
            upper = major - 1 if all(part in ("0", "*") for part in parts[1:]) else major
    return lower if lower is not None and lower == upper else None


def version_gap(majors: dict[str, set[int | None]], package: str, expected: int, label: str) -> str | None:
    """패키지가 기대한 메이저로 제한되지 않았으면 한계 문장을 돌려준다.

    Args:
        majors: 선언한 메이저.
        package: 정규화한 패키지 이름.
        expected: 확인한 메이저.
        label: 사람이 읽을 이름.

    Returns:
        한계 문장(접두사 제외) 또는 None.
    """
    found = majors.get(package)
    if found and found == {expected}:
        return None
    return (
        f"the project does not declare {label} limited to major version {expected}, the version whose routing "
        "rules pythograph verified"
    )
