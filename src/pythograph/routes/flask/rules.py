"""Werkzeug 규칙 문자열(`/items/<int:id>`)을 경로 골격으로 바꾼다.

Werkzeug 3.1.9 `werkzeug/routing/rules.py`(`_part_re`, `parse_converter_args`, `Rule.compile`)와
`werkzeug/routing/converters.py`(기본 변환기)를 옮긴 규칙이다:

- `merge_slashes`(기본 True)면 규칙의 연속 `/`를 하나로 합친다.
- 변환기: `default`·`string`(`[^/]{minlength,maxlength}`, 기본 minlength 1), `int`(`\\d+`, signed면 `-?`),
  `float`(`\\d+\\.\\d+`), `uuid`, `path`(`[^/].*?`, `/`를 넘음), `any(a, b)`(대안), 그리고
  `url_map.converters`에 등록한 사용자 변환기(클래스 `regex`).
- 규칙은 `/`마다 부분으로 나뉘고, `part_isolating`인 변환기만 있는 부분은 요청 경로의 세그먼트 하나에 맞춘다(`/`를 넘지
  못한다). `part_isolating`이 아닌 변환기(`path`, `/`를 담은 정규식의 사용자 변환기 등)를 만나면 그 부분부터 끝까지가
  남은 경로 전체에 맞추는 정규식 하나다(`Rule._parse_rule`의 `final`, `matcher.py` `StateMachineMatcher.match`).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pythograph.exchange.template import MAX_TEMPLATE_LENGTH
from pythograph.routes.pattern import (
    MAX_EXPANSIONS,
    ExpansionCapped,
    Literal,
    Param,
    Skeleton,
    Token,
    Unconvertible,
    check_literal_floor,
    check_source_length,
    regex_param,
    unconstrained_param,
)

#: 규칙 문자열 토큰 정규식이다(`werkzeug/routing/rules.py` `_part_re`).
_PART = re.compile(
    r"""
    (?:
        (?P<slash>/)
      |
        (?P<static>[^</]+)
      |
        (?:
          <
            (?:
              (?P<converter>[a-zA-Z_][a-zA-Z0-9_]*)
              (?:\((?P<arguments>.*?)\))?
              :
            )?
            (?P<variable>[a-zA-Z_][a-zA-Z0-9_]*)
          >
        )
    )
    """,
    re.VERBOSE,
)

#: 변환기 인자 정규식이다(`_converter_args_re`).
_ARGUMENT = re.compile(
    r"""
    \s*
    ((?P<name>\w+)\s*=\s*)?
    (?P<value>
        True|False|
        \d+.\d+|
        \d+.|
        \d+|
        [\w\d_.]+|
        [urUR]?(?P<stringval>"[^"]*?"|'[^']*')
    )\s*,
    """,
    re.VERBOSE | re.UNICODE,
)


@dataclass(frozen=True)
class ConverterArguments:
    """변환기 인자."""

    positional: tuple[object, ...]
    keywords: dict[str, object]


@dataclass(frozen=True)
class CustomConverter:
    """`url_map.converters`에 등록한 사용자 변환기 클래스의 속성.

    Attributes:
        regex: 클래스 `regex`(리터럴이 아니거나 모르면 None).
        part_isolating: 클래스 `part_isolating`(`BaseConverter.__init_subclass__`가 정한 값 포함, 모르면 None).
    """

    regex: str | None
    part_isolating: bool | None


#: 기본 변환기 중 `part_isolating`이 아닌 것이다(Werkzeug 3.1.9 `PathConverter.part_isolating = False`, 나머지는
#: `BaseConverter`의 True를 물려받는다).
_CROSSING_DEFAULTS = frozenset({"path"})


def rule_alternatives(rule: str, merge_slashes: bool, custom: dict[str, CustomConverter]) -> list[Skeleton]:
    """Werkzeug 규칙 문자열을 토큰열 대안으로 바꾼다.

    Args:
        rule: 접두사를 합친 전체 규칙(`/`로 시작).
        merge_slashes: 연속 `/`를 합칠지.
        custom: 사용자 변환기 이름 → 클래스 속성.

    Returns:
        토큰열 대안(`any` 변환기를 펼친 결과).

    Raises:
        Unconvertible: Werkzeug가 거부하거나 확정할 수 없는 규칙, 슬래시를 합친 규칙이
            `MAX_ROUTE_SOURCE_LENGTH`보다 길거나 변환기 밖 글자가 템플릿 상한보다 많은 규칙(템플릿 상한 초과).
    """
    if not rule.startswith("/"):
        raise Unconvertible("a Flask rule does not start with /, which Werkzeug rejects")
    text = re.sub("/{2,}", "/", rule) if merge_slashes else rule
    check_source_length(text)
    check_literal_floor(_static_length(text))
    matches: list[re.Match[str]] = []
    position = 0
    while position < len(text):
        match = _PART.match(text, position)
        if match is None:
            raise Unconvertible("a Flask rule is malformed, which Werkzeug rejects")
        matches.append(match)
        position = match.end()
    alternatives: list[list[Token]] = [[]]
    for match, isolated in zip(matches, _isolation(matches, custom), strict=True):
        alternatives = _extend(alternatives, _part_options(match, custom, isolated))
    return [tuple(alternative) for alternative in alternatives]


def _isolation(matches: list[re.Match[str]], custom: dict[str, CustomConverter]) -> list[bool | None]:
    """토큰마다 그 자리의 변환기가 세그먼트 하나에만 맞는지 정한다(Werkzeug `Rule._parse_rule`의 `final`).

    `/`로 나뉜 부분(세그먼트) 하나에 `part_isolating`이 아닌 변환기가 있으면 그 부분과 뒤의 모든 부분은 남은 경로
    전체에 맞춘다. 같은 부분의 앞쪽 변환기도 그렇다. `part_isolating`을 모르는 변환기가 있는 부분부터는 모른다(그
    뒤에서 `part_isolating`이 아닌 변환기를 만나면 다시 확정이다).

    Args:
        matches: 규칙 토큰 매치(순서대로).
        custom: 사용자 변환기.

    Returns:
        토큰마다 세그먼트 하나에 맞추면 True, 남은 경로 전체에 맞추면 False, 모르면 None(변환기가 아닌 토큰은 그
        부분의 값).
    """
    states: list[bool | None] = []
    isolated: bool | None = True
    start = 0
    for index, match in enumerate([*matches, None]):
        if match is not None and match.group("slash") is None:
            continue
        part = matches[start:index]
        isolated = _part_isolation(part, custom, isolated)
        states.extend([isolated] * (len(part) + (match is not None)))
        start = index + 1
    return states


def _part_isolation(
    part: list[re.Match[str]], custom: dict[str, CustomConverter], previous: bool | None
) -> bool | None:
    """규칙 부분(세그먼트) 하나가 세그먼트 하나에만 맞는지 정한다.

    Args:
        part: 부분의 토큰 매치(`/` 제외).
        custom: 사용자 변환기.
        previous: 앞 부분의 판정.

    Returns:
        세그먼트 하나면 True, 남은 경로 전체면 False, 모르면 None.
    """
    own = [_converter_isolating(match, custom) for match in part if match.group("variable") is not None]
    if previous is False or False in own:
        return False
    if previous is None or None in own:
        return None
    return True


def _converter_isolating(match: re.Match[str], custom: dict[str, CustomConverter]) -> bool | None:
    """변환기 토큰의 `part_isolating`을 돌려준다. 사용자 변환기가 같은 이름의 기본 변환기를 가린다.

    Args:
        match: 변환기 토큰 매치.
        custom: 사용자 변환기.

    Returns:
        `part_isolating` 값, 모르면 None. 등록되지 않은 이름은 True다(변환이 그 규칙을 거부한다).
    """
    name = match.group("converter") or "default"
    if name in custom:
        return custom[name].part_isolating
    return name not in _CROSSING_DEFAULTS


def _static_length(text: str) -> int:
    """규칙에서 변환기 밖 글자(정적 부분과 `/`) 수를 센다. 변환기 자리만 하나씩 맞춰 보고 정적 부분은 건너뛴다.

    정적 부분과 `/`는 펼친 모든 대안의 템플릿에 한 글자 이상으로 들어가므로 이 수는 템플릿 길이의 하한이다(변환기는 빈
    값 변형에서 빠질 수 있어 세지 않는다). 토큰을 만들지 않으므로 긴 리터럴 규칙도 변환기 수만큼만 돈다. 정적 부분은
    `<`를 담을 수 없어 `<`마다 변환기가 시작한다. Werkzeug가 거부할 `<`를 만나면 거기까지만 센다(변환이 같은 규칙을
    거부한다).

    Args:
        text: 슬래시를 합친 규칙.

    Returns:
        변환기 밖 글자 수(템플릿 상한을 넘으면 거기서 멈춘 수).
    """
    length = position = 0
    while (start := text.find("<", position)) >= 0:
        length += start - position
        match = _PART.match(text, start)
        if match is None or length > MAX_TEMPLATE_LENGTH:
            return length
        position = match.end()
    return length + len(text) - position


def _extend(alternatives: list[list[Token]], options: list[Skeleton]) -> list[list[Token]]:
    """대안에 토큰 선택지를 잇는다.

    선택지가 하나면 대안마다 제자리로 붙인다. 토큰마다 대안을 새 튜플로 복사하면 규칙 길이의 제곱 시간이 들기
    때문이다. 선택지가 여럿(`any()`)일 때만 새 목록을 만든다(16개 상한이라 몇 번뿐이다).

    Args:
        alternatives: 지금까지의 대안(선택지가 하나면 고쳐서 돌려준다).
        options: 이을 선택지.

    Returns:
        이은 대안(순서는 대안마다 선택지 순).

    Raises:
        ExpansionCapped: 16개를 넘을 때.
    """
    if len(alternatives) * len(options) > MAX_EXPANSIONS:
        raise ExpansionCapped("any() converters expand to more than 16 templates")
    if len(options) == 1:
        for alternative in alternatives:
            alternative.extend(options[0])
        return alternatives
    return [[*first, *second] for first in alternatives for second in options]


def _part_options(match: re.Match[str], custom: dict[str, CustomConverter], isolated: bool | None) -> list[Skeleton]:
    """규칙 토큰 하나의 선택지를 만든다.

    Args:
        match: `_PART` 매치.
        custom: 사용자 변환기.
        isolated: 토큰이 있는 부분이 세그먼트 하나에만 맞는지(`_isolation`).

    Returns:
        선택지 목록.
    """
    if match.group("slash") is not None:
        return [(Literal("/"),)]
    if match.group("static") is not None:
        return [(Literal(match.group("static")),)]
    name = match.group("converter") or "default"
    arguments = parse_converter_arguments(match.group("arguments") or "")
    return converter_options(name, arguments, custom, isolated)


def parse_converter_arguments(text: str) -> ConverterArguments:
    """변환기 인자 문자열을 파이썬 값으로 바꾼다(`parse_converter_args`).

    Args:
        text: 괄호 안 문자열.

    Returns:
        위치·키워드 인자.

    Raises:
        Unconvertible: Werkzeug가 읽지 못하는 인자.
    """
    source = text + ","
    positional: list[object] = []
    keywords: dict[str, object] = {}
    position = 0
    # Werkzeug는 finditer로 훑다가 앞 매치에 바로 이어지지 않는 매치를 만나면 거부한다. 이어지는 매치만 쓰므로 그
    # 자리에서 match로 찾아도 결과가 같다(못 찾으면 아래 끝 검사가 같은 이유로 거부한다). 이어지지 않는 매치를 찾느라
    # 남은 문자열을 자리마다 끝까지 훑는 제곱 시간을 피한다.
    while (item := _ARGUMENT.match(source, position)) is not None:
        value = _pythonize(item.group("stringval") or item.group("value"))
        if item.group("name"):
            keywords[item.group("name")] = value
        else:
            positional.append(value)
        position = item.end()
    if text.strip() and position != len(source):
        raise Unconvertible("a Flask converter argument cannot be parsed, which Werkzeug rejects")
    return ConverterArguments(tuple(positional), keywords)


def _pythonize(value: str) -> object:
    """인자 토큰을 값으로 바꾼다(Werkzeug `_pythonize`와 같다: 상수·정수·실수·따옴표 문자열·그 밖은 문자열).

    Args:
        value: 토큰.

    Returns:
        값.
    """
    constants: dict[str, object] = {"None": None, "True": True, "False": False}
    if value in constants:
        return constants[value]
    for convert in (int, float):
        try:
            return convert(value)
        except ValueError:
            continue
    if value[:1] == value[-1:] and value[:1] in ('"', "'"):
        value = value[1:-1]
    return str(value)


def converter_options(
    name: str, arguments: ConverterArguments, custom: dict[str, CustomConverter], isolated: bool | None
) -> list[Skeleton]:
    """변환기 하나를 토큰 선택지로 바꾼다.

    Args:
        name: 변환기 이름.
        arguments: 변환기 인자.
        custom: 사용자 변환기.
        isolated: 변환기가 있는 부분이 세그먼트 하나에만 맞는지(모르면 None). 기본 변환기의 정규식은 `path`만 `/`와
            맞으므로 사용자 변환기만 이 값을 쓴다.

    Returns:
        선택지 목록.

    Raises:
        Unconvertible: 알 수 없는 변환기·인자.
    """
    if name in custom:
        return [(_custom_param(custom[name], isolated),)]
    if name in ("default", "string"):
        return [(_string_param(arguments),)]
    if name == "int":
        return [(Param(kind="int", pattern=None, may_be_empty=False, crosses_slash=False),)]
    if name == "float":
        signed = bool(arguments.keywords.get("signed", False))
        pattern = r"-?\d+\.\d+" if signed else r"\d+\.\d+"
        return [(Param(kind="regex", pattern=pattern, may_be_empty=False, crosses_slash=False),)]
    if name == "uuid":
        return [(Param(kind="uuid", pattern=None, may_be_empty=False, crosses_slash=False),)]
    if name == "path":
        return [(Param(kind="path", pattern=None, may_be_empty=False, crosses_slash=True),)]
    if name == "any":
        items = [str(item) for item in arguments.positional]
        if not items or len(items) > MAX_EXPANSIONS:
            raise ExpansionCapped("an any() converter expands to more than 16 templates")
        return [(Literal(item),) for item in items]
    raise Unconvertible("a Flask rule uses a converter that is not registered statically")


def _custom_param(converter: CustomConverter, isolated: bool | None) -> Param:
    """사용자 변환기 하나를 파라미터로 바꾼다.

    정규식이 `/`와 맞을 수 있어도 세그먼트 하나에만 맞추는 부분이면 Werkzeug는 `/`가 없는 세그먼트에 그 정규식을
    맞추므로(`regex = ".+"`인 `BaseConverter` 하위 클래스) `/`를 넘지 않는 `regex` 파라미터다. 정규식 원문에 `/`가
    있으면 세그먼트가 담을 수 없는 글자를 요구할 수 있어 확정하지 않는다. 그런 부분인지 모르면 확정하지 않는다.

    Args:
        converter: 사용자 변환기 클래스 속성.
        isolated: 변환기가 있는 부분이 세그먼트 하나에만 맞는지(모르면 None).

    Returns:
        파라미터.

    Raises:
        Unconvertible: 정규식이 리터럴이 아니거나 `/`를 넘는지 정할 수 없을 때.
    """
    if converter.regex is None:
        raise Unconvertible("a custom Flask converter has a regex that is not a literal")
    param = regex_param(converter.regex)
    if not param.crosses_slash or isolated is False:
        return param
    if isolated is None:
        raise Unconvertible("a custom Flask converter regex can match / and its part_isolating is not known")
    if "/" in converter.regex:
        raise Unconvertible("a part-isolating custom Flask converter regex contains /")
    return Param(kind="regex", pattern=converter.regex, may_be_empty=param.may_be_empty, crosses_slash=False)


def _string_param(arguments: ConverterArguments) -> Param:
    """`string`(`UnicodeConverter`) 인자로 파라미터를 만든다.

    Args:
        arguments: 변환기 인자(`minlength=1`, `maxlength=None`, `length=None`).

    Returns:
        파라미터.

    Raises:
        Unconvertible: 인자가 숫자가 아닐 때.
    """
    names = ("minlength", "maxlength", "length")
    values = dict(zip(names, arguments.positional, strict=False))
    values.update({key: value for key, value in arguments.keywords.items() if key in names})
    minimum, maximum, length = values.get("minlength", 1), values.get("maxlength"), values.get("length")
    for value in (minimum, maximum, length):
        if value is not None and (not isinstance(value, int) or isinstance(value, bool)):
            raise Unconvertible("a string converter length is not an integer")
    if length is None and minimum == 1 and maximum is None:
        return unconstrained_param()
    quantifier = f"{{{length}}}" if length is not None else f"{{{minimum},{'' if maximum is None else maximum}}}"
    empty = (length == 0) if length is not None else minimum == 0
    return Param(kind="regex", pattern=f"[^/]{quantifier}", may_be_empty=bool(empty), crosses_slash=False)
