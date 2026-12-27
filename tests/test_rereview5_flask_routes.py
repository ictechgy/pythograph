"""PR #38 5차 재검토 회귀(H07): 이름을 문자열로 담는 묶음도 내장 `setattr`를 가린다.

`match` 패턴 캡처(`case {"handler": put}`, `case [*put]`, `case {**put}`, `case put`), `except … as put`, `global put`,
`globals()["put"] = …`는 `ast.Name` 대입이 아니어도 이름을 다시 묶는다. 그렇게 가려진 `put(app.url_map, …)`이 쓴 값을
확정하지 않는다는 것과, 가려지지 않은 대조 사례가 그대로 확정된다는 것을 함께 고정한다.
"""

from __future__ import annotations

import pytest

from tests.conftest import routes_document
from tests.test_rereview3_flask_routes import static_channels, unproven
from tests.test_review_flask_routes import BASE, MakeProject

#: `merge_slashes`를 끄고 `{call}`로 다시 켠 뒤 이중 슬래시 규칙을 등록하는 모듈이다. `{shadow}`가 그 사이에 실행된다.
MODULE = """from flask import Flask
{head}
app = Flask(__name__)


def noop(*args):
    pass


options = {{"handler": noop}}
{shadow}
app.url_map.merge_slashes = False
{call}


@app.get("/a//b")
def view(): ...
"""

#: 내장 `setattr`를 `put`이라는 이름으로 가져오는 머리와 그 이름으로 하는 쓰기다.
ALIASED = "from builtins import setattr as put"
PUT = 'put(app.url_map, "merge_slashes", True)'


def module(shadow: str, head: str = ALIASED, call: str = PUT) -> str:
    """`MODULE`을 채운 앱 모듈 소스를 만든다.

    Args:
        shadow: 앱 생성과 쓰기 사이에 둘 모듈 수준 문장.
        head: `from flask import Flask` 뒤에 둘 import.
        call: `merge_slashes = False` 뒤의 쓰기 문장.

    Returns:
        모듈 소스.
    """
    return MODULE.format(head=head, shadow=shadow, call=call)


@pytest.mark.parametrize(
    "source",
    [
        module('match options:\n    case {"handler": put}:\n        pass\n'),
        module("match [noop]:\n    case [*put]:\n        pass\n"),
        module("match options:\n    case {**put}:\n        pass\n"),
        module("match noop:\n    case put:\n        pass\n"),
        module('match options:\n    case {"handler": noop as put}:\n        pass\n'),
        module("try:\n    raise ValueError\nexcept ValueError as put:\n    pass\n"),
        module("def swap():\n    global put\n    put = noop\n\n\nswap()\n"),
        module('globals()["put"] = noop\n'),
        module(
            'match options:\n    case {"handler": builtins}:\n        pass\n',
            "import builtins",
            'builtins.setattr(app.url_map, "merge_slashes", True)',
        ),
        module(
            'match options:\n    case {"handler": setattr}:\n        pass\n',
            "",
            'setattr(app.url_map, "merge_slashes", True)',
        ),
        module('globals()["setattr"] = noop\n', "", 'setattr(app.url_map, "merge_slashes", True)'),
    ],
    ids=[
        "mapping-capture",
        "star-capture",
        "mapping-rest",
        "bare-capture",
        "as-capture",
        "except-name",
        "global-declaration",
        "globals-item",
        "captured-module",
        "captured-builtin-name",
        "globals-item-builtin-name",
    ],
)
def test_string_named_binding_shadows_the_setter(make_project: MakeProject, source: str) -> None:
    """이름을 문자열로 담는 묶음이 가린 `setattr`는 쓰기로 확정하지 않는다.

    `case {"handler": put}`은 `put`을 `noop`으로 다시 묶는다. 그 뒤의 `put(app.url_map, "merge_slashes", True)`는
    아무것도 바꾸지 않아 실제 규칙은 `/a//b`다. `ast.Name` 대입만 세면 `put`이 한 번 묶인 내장 `setattr`로 읽혀
    `/a/b`가 틀린 정적 사실로 나온다. 무엇이 실행되는지 따라가지 않으므로 `/a//b`도 확정하지 않는다.
    """
    document = routes_document(make_project({**BASE, "app.py": source}))
    assert static_channels(document) == set()
    assert unproven(document)


@pytest.mark.parametrize(
    "source",
    [
        module(""),
        module('match options:\n    case {"handler": other}:\n        pass\n'),
        module("try:\n    raise ValueError\nexcept ValueError as error:\n    pass\n"),
        module("def swap():\n    global options\n    options = {}\n\n\nswap()\n"),
    ],
    ids=["no-shadow", "capture-of-another-name", "except-another-name", "global-another-name"],
)
def test_binding_of_another_name_leaves_the_setter_proven(make_project: MakeProject, source: str) -> None:
    """다른 이름을 묶는 캡처·예외 이름·`global` 선언은 `put`을 가리지 않는다(대조 사례)."""
    document = routes_document(make_project({**BASE, "app.py": source}))
    assert static_channels(document) == {"/a/b"}
    assert not unproven(document)
