"""PR #38 4차 재검토 회귀(H07, H04 Flask): `builtins.setattr`도 그 자리의 범위에서 내장임을 증명해야 쓰기다.

매개변수·지역 이름·모듈 재대입이 가린 `builtins`, 별칭으로 가져온 내장 `setattr`, import 별칭으로 부른 도우미가 바꾸는
`MethodView.methods`를 합성 프로젝트로 고정한다. 틀린 정적 사실이 없다는 것과 가려지지 않은 대조 사례가 그대로
확정된다는 것을 함께 본다.
"""

from __future__ import annotations

import pytest

from tests.conftest import routes_document
from tests.test_rereview3_flask_routes import static_channels, unproven
from tests.test_review_flask_routes import BASE, MakeProject

#: `setattr`가 아무 일도 하지 않는 가짜 이름공간이다.
FAKE = "class Fake:\n    setattr = staticmethod(lambda *args: None)\n    delattr = staticmethod(lambda *args: None)\n"

#: 앱 팩토리의 몸통이다. `merge_slashes`를 끄고 `{call}`을 실행한 뒤 이중 슬래시 규칙을 등록한다.
FACTORY_BODY = """    app = Flask(__name__)
    app.url_map.merge_slashes = False
    {call}

    @app.route("/a//b")
    def view():
        return ""

    return app
"""


def factory(head: str, signature: str, call: str, local: str = "") -> str:
    """앱 팩토리 모듈 소스를 만든다.

    Args:
        head: `from flask import Flask` 뒤에 둘 모듈 수준 문장.
        signature: 팩토리의 매개변수 목록.
        call: `merge_slashes = False` 뒤에 실행할 문장.
        local: 팩토리 본문 맨 앞에 둘 문장(4칸 들여쓰기, 줄바꿈 포함).

    Returns:
        모듈 소스.
    """
    body = FACTORY_BODY.format(call=call)
    return f"from flask import Flask\n{head}\n\ndef create_app({signature}):\n{local}{body}"


SET_TRUE = 'builtins.setattr(app.url_map, "merge_slashes", True)'


@pytest.mark.parametrize(
    "source",
    [
        factory("import builtins\n" + FAKE, "builtins", SET_TRUE) + "\napp = create_app(Fake)\n",
        factory("import builtins\n" + FAKE, "", SET_TRUE, "    builtins = Fake\n"),
        factory("import builtins\n" + FAKE + "builtins = Fake\n", "", SET_TRUE),
        factory("import builtins\n" + FAKE, "", SET_TRUE) + "\n\ndef other(builtins):\n    return builtins\n",
        factory("import builtins\nfrom helpers import *\n", "", SET_TRUE),
        factory(FAKE, "", 'Fake.setattr(app.url_map, "merge_slashes", True)'),
        factory(
            "from builtins import setattr as put\n",
            "put",
            'put(app.url_map, "merge_slashes", True)',
        ),
    ],
    ids=[
        "parameter",
        "local-assignment",
        "module-reassignment",
        "parameter-elsewhere",
        "star-import",
        "other-namespace",
        "aliased-setter-parameter",
    ],
)
def test_shadowed_builtins_module_does_not_confirm_the_setting(make_project: MakeProject, source: str) -> None:
    """`builtins`가 내장 모듈임을 증명하지 못하면 `builtins.setattr(...)`가 쓴 값을 확정하지 않는다.

    `def create_app(builtins)`를 `create_app(Fake)`로 부르면 `builtins.setattr(app.url_map, "merge_slashes", True)`는
    아무것도 바꾸지 않아 실제 규칙은 `/a//b`다. 모듈의 `import builtins`로 풀어 `/a/b`를 정적으로 내면 틀린 사실이다.
    무엇이 실행되는지 따라가지 않으므로 `/a//b`도 확정하지 않는다.
    """
    files = {**BASE, "helpers.py": "def builtins():\n    pass\n", "app.py": source}
    document = routes_document(make_project(files))
    assert static_channels(document) == set()
    assert unproven(document)


@pytest.mark.parametrize(
    "source",
    [
        factory("import builtins\n", "", SET_TRUE),
        factory("", "", SET_TRUE, "    import builtins\n"),
        factory("import builtins as b\n", "", 'b.setattr(app.url_map, "merge_slashes", True)'),
        factory("from builtins import setattr as put\n", "", 'put(app.url_map, "merge_slashes", True)'),
        factory("", "", 'setattr(app.url_map, "merge_slashes", True)'),
    ],
    ids=["module-import", "local-import", "module-alias", "aliased-setter", "bare-name"],
)
def test_proven_builtins_setattr_is_still_a_write(make_project: MakeProject, source: str) -> None:
    """가려지지 않은 `builtins.setattr`·별칭으로 가져온 내장 `setattr`는 설정 쓰기로 읽는다(대조 사례)."""
    document = routes_document(make_project({**BASE, "app.py": source}))
    assert static_channels(document) == {"/a/b"}
    assert not unproven(document)


# ------------------------------------------------------------------ H04 (Flask): 별칭으로 부른 도우미

#: `methods`가 같은 두 `MethodView`와 `{setup}` 자리의 도우미 호출이다.
VIEWS = """
from flask import Flask
from flask.views import MethodView
{setup}

app = Flask(__name__)


class Item(MethodView):
    methods = ["GET", "POST"]

    def get(self): ...
    def post(self): ...


class Other(MethodView):
    methods = ["GET", "POST"]

    def get(self): ...
    def post(self): ...


{call}
app.add_url_rule("/i", view_func=Item.as_view("i"))
app.add_url_rule("/o", view_func=Other.as_view("o"))
"""


def view_methods(document: dict[str, object], channel: str) -> set[str]:
    """한 경로의 route-decl 동사 집합을 돌려준다.

    Args:
        document: 문서.
        channel: 경로.

    Returns:
        동사 집합.
    """
    facts = document["facts"]
    assert isinstance(facts, list)
    return {str(item["method"]) for item in facts if item["channel"] == channel}


@pytest.mark.parametrize(
    ("setup", "call"),
    [
        ("from hooks import narrow", "narrow(Item)"),
        ("from hooks import narrow as restrict", "restrict(Item)"),
        ("import hooks as h", "h.narrow(Item)"),
    ],
    ids=["plain-name", "import-alias", "module-alias"],
)
def test_flask_helper_called_through_an_alias_marks_its_argument(
    make_project: MakeProject, setup: str, call: str
) -> None:
    """별칭으로 부른 도우미가 `Item.methods`에서 POST를 빼면 `Item`의 동사는 확정하지 않는다(`Other`는 그대로다)."""
    hooks = 'def narrow(view):\n    view.methods.remove("POST")\n'
    source = VIEWS.format(setup=setup, call=call)
    document = routes_document(make_project({**BASE, "hooks.py": hooks, "app.py": source}))
    assert view_methods(document, "/i") == {"ANY"}
    assert view_methods(document, "/o") == {"GET", "POST"}
