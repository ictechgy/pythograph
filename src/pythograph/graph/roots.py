"""reach·impact의 root id 입력: 위치 인자와 `--roots-from <file|->`.

`--roots-from`은 JSON 문자열 배열 또는 bridge-facts 문서(사실의 `symbol.usr`)를 받는다(cartograph·kartograph와 같은
입력). 위치 인자 다음에 파일의 id를 잇고, 중복은 처음 나온 순서로 하나만 남긴다(그 순서가 `reached[].roots` 인덱스의
뜻이다). 제어 문자가 든 id, 빈 id, 10,000개를 넘는 root는 사용법 오류다.
"""

from __future__ import annotations

import contextlib
import json
from functools import partial
from pathlib import Path
from typing import BinaryIO, TextIO, cast

from pythograph.source.cancel import call_interruptibly
from pythograph.source.inputs import open_input_file, read_bounded
from pythograph.source.text import FORBIDDEN_CHARACTERS

#: 계약의 root 상한이다.
MAX_ROOTS = 10_000

#: `--roots-from` 입력의 최대 크기(UTF-8 바이트)다. 파일과 표준 입력 모두 디코딩하기 전의 바이트로 잰다(한글 한 자는
#: 3바이트다. 문자 수로 재면 같은 16 MiB 문구 아래 세 배까지 받는다).
MAX_ROOTS_INPUT = 16 * 1024 * 1024


class RootsError(Exception):
    """root 입력 오류(사용법 오류 64). 메시지는 원인과 해결 방향을 담고 입력 원문은 싣지 않는다."""


def collect_roots(positional: list[str], roots_from: str | None, stdin: TextIO | None) -> tuple[str, ...]:
    """root id를 모아 검증한다.

    Args:
        positional: 위치 인자 id.
        roots_from: `--roots-from` 값(없으면 None).
        stdin: 표준 입력(`-`, 닫고 실행하면 None).

    Returns:
        중복 없는 id(처음 나온 순서).

    Raises:
        RootsError: 입력이 잘못됐을 때.
    """
    ids = list(positional)
    if roots_from is not None:
        ids.extend(parse_roots_text(_read(roots_from, stdin)))
    unique = tuple(dict.fromkeys(ids))
    if not unique:
        raise RootsError("give at least one symbol id as an argument or through --roots-from.")
    if any(not item or FORBIDDEN_CHARACTERS.search(item) for item in unique):
        raise RootsError("symbol ids must be non-empty and free of control characters.")
    if len(unique) > MAX_ROOTS:
        raise RootsError(f"at most {MAX_ROOTS} roots are allowed per run; split the roots into several runs.")
    return unique


def _read(argument: str, stdin: TextIO | None) -> str:
    """`--roots-from` 입력을 읽는다.

    파일은 일반 파일과 파이프(프로세스 치환 `<(…)` 포함)만 연다(마지막 링크는 따라간다). 장치는 끝이 없고 디렉터리는
    읽을 내용이 없다. 쓰는 쪽이 없는 FIFO는 기다리지 않고 빈 입력으로 읽는다. 열기와 읽기는 모두 데몬 스레드에서 하고
    부른 스레드는 나눠 기다린다(`call_interruptibly`): 쓰는 쪽이 열어 둔 채 쓰지 않는 파이프·FIFO·`/dev/stdin`의 C
    읽기는 취소 표시를 볼 수 없어, 명령 스레드에서 읽으면 Ctrl+C 뒤 20초를 기다렸다(4차 리뷰 I-S2). 닫힌 표준 입력은
    읽기 전에 따로 알린다. 전에는 읽기 실패와 같은 "UTF-8 text로 읽지 못했다" 문구라 원인을 가렸다.

    Args:
        argument: 파일 경로 또는 `-`.
        stdin: 표준 입력.

    Returns:
        텍스트.

    Raises:
        RootsError: 표준 입력이 닫혔거나, 읽지 못하거나, 일반 파일·파이프가 아니거나, 너무 클 때.
    """
    if argument == "-":
        if stdin is None or _stdin_closed(stdin):  # 표준 입력을 닫고 실행하면 `sys.stdin`이 None이다.
            raise RootsError(
                "--roots-from - reads standard input, but standard input is closed; pipe the roots in or pass a file."
            )
        read = partial(_read_stdin, stdin)
    else:
        read = partial(_read_file, argument)
    unreadable = "--roots-from could not be read as UTF-8 text; pass a readable regular file or pipe, or - for stdin."
    try:
        data = call_interruptibly(read, "pythograph-roots")
    except (OSError, UnicodeError, ValueError) as error:
        raise RootsError(unreadable) from error
    if len(data) > MAX_ROOTS_INPUT:
        raise RootsError("--roots-from is larger than 16 MiB; split the roots into several runs.")
    try:
        return data.decode("utf-8")
    except UnicodeError as error:
        raise RootsError(unreadable) from error


def _stdin_closed(stdin: TextIO) -> bool:
    """표준 입력이 닫혔는지 본다.

    떼어 낸(`detach`) 텍스트 핸들은 `closed`를 읽기만 해도 ValueError라(라이브러리로 부른 경우) 닫힌 것으로 본다(3차
    리뷰 2: 전에는 내부 오류 2였다).

    Args:
        stdin: 표준 입력.

    Returns:
        읽을 수 없으면 True.
    """
    try:
        return stdin.closed
    except ValueError:
        return True


def _read_file(argument: str) -> bytes:
    """`--roots-from` 파일을 열고 상한 + 1바이트까지 읽는다(`_read`가 데몬 스레드에서 부른다).

    상한(16 MiB)만큼 버퍼를 미리 잡지 않도록 조각으로 읽는다(`read_bounded`). 디코딩은 크기를 확인한 `_read`가 한다.

    Args:
        argument: 파일 경로.

    Returns:
        읽은 바이트.

    Raises:
        OSError: 열지 못하거나 일반 파일·파이프가 아닐 때.
    """
    with open_input_file(Path(argument)) as raw:
        return read_bounded(raw, MAX_ROOTS_INPUT)


def _read_stdin(stdin: TextIO) -> bytes:
    """표준 입력을 파일 입력과 같은 바이트 상한으로 읽는다(상한 + 1까지). 디코딩은 `_read`가 엄격한 UTF-8로 한다.

    파이썬은 파이프로 받은 표준 입력을 로캘 인코딩(Windows의 ANSI 코드 페이지 등)으로, C·C.UTF-8 로캘과 UTF-8
    모드에서는 surrogateescape로 연다. 텍스트 층으로 읽으면 한글 id가 깨지거나 UTF-8이 아닌 바이트가 서러게이트로
    지나가고, 상한도 바이트가 아니라 문자로 재게 된다. 그래서 프로세스 표준 입력을 이 명령이 실제로 읽을 때만 엄격한
    UTF-8로 다시 설정하고(다른 명령은 건드리지 않는다) 바이트 층(`buffer`)을 직접 읽는다. 바이트 층이 없는 대역
    (`StringIO`)은 텍스트를 읽어 UTF-8로 되돌린 바이트로 잰다(닫힌 스트림은 `_read`가 읽기 전에 거부한다).

    Args:
        stdin: 표준 입력.

    Returns:
        읽은 바이트.
    """
    reconfigure = getattr(stdin, "reconfigure", None)
    if reconfigure is not None:
        with contextlib.suppress(OSError, ValueError):
            reconfigure(encoding="utf-8", errors="strict")
    buffer = getattr(stdin, "buffer", None)
    if buffer is not None:
        return read_bounded(cast(BinaryIO, buffer), MAX_ROOTS_INPUT)
    return read_bounded(stdin, MAX_ROOTS_INPUT).encode("utf-8")


def parse_roots_text(text: str) -> list[str]:
    """JSON 문자열 배열 또는 bridge-facts 문서에서 id를 꺼낸다.

    Args:
        text: JSON 텍스트.

    Returns:
        id 목록.

    Raises:
        RootsError: 형식이 맞지 않을 때.
    """
    try:
        value = json.loads(text)
    except (ValueError, RecursionError) as error:
        raise RootsError("--roots-from must be a JSON array of strings or a bridge-facts document.") from error
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return list(value)
    if isinstance(value, dict) and value.get("format") == "bridge-facts" and isinstance(value.get("facts"), list):
        return _fact_usrs(value["facts"])
    raise RootsError("--roots-from must be a JSON array of strings or a bridge-facts document.")


def _fact_usrs(facts: list[object]) -> list[str]:
    """bridge-facts 사실의 `symbol.usr`를 모은다(없는 사실은 건너뛴다).

    Args:
        facts: 사실 목록.

    Returns:
        usr 목록.
    """
    usrs: list[str] = []
    for fact in facts:
        symbol = fact.get("symbol") if isinstance(fact, dict) else None
        usr = symbol.get("usr") if isinstance(symbol, dict) else None
        if isinstance(usr, str):
            usrs.append(usr)
    return usrs
