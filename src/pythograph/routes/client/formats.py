"""`%` 서식과 `str.format` 템플릿을 리터럴과 값 자리로 나눈다(계약 `compose.interpolation`의 Python 보간).

분석 대상 코드를 실행하지 않는다. `str.format` 템플릿은 표준 라이브러리 `string.Formatter.parse`로 문법만 읽는다
(`{{`·`}}`는 리터럴이다). `%` 서식은 `%%`를 리터럴 `%`로, 나머지 변환(`%s`·`%d`·`%(name)s` 등, 플래그·폭·정밀도
포함)을 값 자리로 읽는다. 문법을 확정하지 못하면 None을 돌려주고 호출자는 식 전체를 값으로 본다.
"""

from __future__ import annotations

import re
import string
from dataclasses import dataclass

#: `%` 서식 변환 하나(`%%` 포함)를 찾는 정규식이다.
_PERCENT = re.compile(
    r"%(?:(?P<escape>%)|(?:\((?P<key>[^)]*)\))?(?P<flags>[-#0 +]*)(?P<width>\*|\d+)?"
    r"(?:\.(?P<precision>\*|\d+))?[hlL]?(?P<conversion>[diouxXeEfFgGcrsa]))"
)

#: 필드 이름에서 속성·첨자 접근이 시작하는 자리(`0.width`의 `.`, `0[0]`의 `[`)다.
_FIELD_ACCESS = re.compile(r"[.\[]")


@dataclass(frozen=True)
class Field:
    """서식 템플릿의 값 자리 하나.

    Attributes:
        key: 인자 자리(정수 위치 또는 이름).
        plain: 값을 그대로 문자열로 넣는 자리인지(`%s`, `{}`·`{0}`·`{name}`에 형식 지정자·`!r` 없음). 아니면 값이
            문자열 상수여도 모양이 바뀔 수 있어 값 자리로만 본다.
    """

    key: int | str
    plain: bool


#: 템플릿 조각: 리터럴 문자열 또는 값 자리다.
Piece = str | Field


def percent_pieces(template: str, keyed: bool) -> list[Piece] | None:
    """`%` 서식 템플릿을 조각으로 나눈다.

    Args:
        template: 서식 문자열.
        keyed: 오른쪽이 사전 리터럴인지(`%(name)s`만 받는다).

    Returns:
        조각 목록, 확정하지 못하면(`*` 폭, 이름·위치 섞임, 짝 없는 `%`) None.
    """
    pieces: list[Piece] = []
    position = 0
    index = 0
    for match in _PERCENT.finditer(template):
        pieces.append(template[position : match.start()])
        position = match.end()
        if match["escape"]:
            pieces.append("%")
            continue
        if "*" in (match["width"] or "", match["precision"] or "") or (match["key"] is not None) != keyed:
            return None
        plain = match["conversion"] == "s" and not (match["flags"] or match["width"] or match["precision"])
        pieces.append(Field(match["key"] if keyed else index, plain))
        index += 1
    pieces.append(template[position:])
    return None if _stray(template) else pieces


def _stray(template: str) -> bool:
    """변환으로 읽히지 않은 `%`가 남았는지 본다(`TypeError`를 낼 서식).

    Args:
        template: 서식 문자열.

    Returns:
        남았으면 True.
    """
    return "%" in _PERCENT.sub("", template)


def format_pieces(template: str) -> list[Piece] | None:
    """`str.format` 템플릿을 조각으로 나눈다.

    위치 번호는 ASCII 10진 숫자만 받는다. 보수적인 정책이다: `str.isdigit`은 위첨자(`²`)에도 참이지만 그 이름은
    `int()`로 바꿀 수 없고, CPython은 다른 문자 체계의 10진 숫자(`"{٠}".format("abc")`는 `"abc"`)를 위치로 받지만
    여기서는 그런 이름을 위치로 바꾸지 않고 키워드 이름으로 둔다. 그 이름의 키워드 인자는 없으므로 그 자리는 값을
    모르는 조각이 되고, 틀린 인자를 끼워 넣는 일은 없다.

    자동 번호(`{}`)와 수동 번호(`{0}`)를 섞은 템플릿은 실행하면 `ValueError`이므로 확정하지 않는다. 번호 상태는 형식
    지정자 안의 중첩 필드와 함께 센다: `"{0:{}}"`는 섞은 것이고(`ValueError`), `"{:{}}/{}"`의 마지막 `{}`는 세 번째
    인자다.

    Args:
        template: 템플릿 문자열.

    Returns:
        조각 목록, 문법 오류·속성·첨자 접근(`{0.x}`, `{a[0]}`)·자동과 수동 번호 섞임·ASCII가 아닌 십진 숫자
        번호(`{٠}`)가 있으면 None.
    """
    try:
        parsed = list(string.Formatter().parse(template))
    except ValueError:
        return None
    pieces: list[Piece] = []
    automatic = 0
    manual = False
    for literal, name, spec, conversion in parsed:
        pieces.append(literal)
        if name is None:
            continue
        if "." in name or "[" in name:
            return None
        key: int | str
        if name == "":
            key = automatic
            automatic += 1
        elif name.isascii() and name.isdigit():
            key = int(name)
            manual = True
        elif name.isdecimal():
            # CPython은 ASCII가 아닌 십진 숫자(`{٠}`)도 인자 번호로 읽는다. 키워드 이름으로 보지 않고 보류한다.
            return None
        else:
            key = name
        nested = _nested_numbering(spec or "")
        if nested is None:
            return None
        automatic += nested[0]
        manual = manual or nested[1]
        if manual and automatic:
            return None
        pieces.append(Field(key, not spec and conversion in (None, "s")))
    return pieces


def _nested_numbering(spec: str) -> tuple[int, bool] | None:
    """형식 지정자 안의 중첩 필드(`{0:{width}}`의 `{width}`)가 쓰는 번호를 센다.

    CPython은 필드 이름 다음에 그 지정자의 중첩 필드를 같은 번호 상태로 처리한다. 번호를 정하는 것은 필드 이름의
    첫 부분뿐이다: `{0.width}`·`{0[0]}`는 수동 번호 `0`이고 `{.real}`·`{[0]}`는 자동 번호다. 그래서 속성·첨자 접근을
    떼어 낸 뒤에 센다(`"{:{0.width}}"`는 자동과 수동을 섞은 `ValueError`다).

    Args:
        spec: 형식 지정자.

    Returns:
        (자동 번호 필드 수, 수동 번호 필드가 있는지), 지정자를 읽지 못하거나 ASCII가 아닌 십진 숫자 번호가 있으면
        None.
    """
    if "{" not in spec:
        return 0, False
    try:
        parsed = list(string.Formatter().parse(spec))
    except ValueError:
        return None
    names = [_FIELD_ACCESS.split(name, maxsplit=1)[0] for _, name, _, _ in parsed if name is not None]
    if any(name.isdecimal() and not name.isascii() for name in names):
        # `{٠.real}`의 `٠`처럼 ASCII가 아닌 십진 숫자도 CPython에서는 수동 번호다. 번호 상태를 확정하지 않는다.
        return None
    return sum(1 for name in names if name == ""), any(name.isascii() and name.isdigit() for name in names)
