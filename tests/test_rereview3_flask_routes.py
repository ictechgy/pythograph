"""PR #38 3차 재검토 회귀(H07, H04 Flask): 내장 함수임을 증명한 `setattr`·`delattr`만 설정 쓰기로 읽는다.

모듈이 다시 정의·import·대입한 `setattr`·`delattr`, `builtins.setattr` 명시 호출, 클래스 이름을 가리는 매개변수로 한
`MethodView.methods` 변경을 합성 프로젝트로 고정한다. 틀린 정적 사실이 없다는 것과 가려지지 않은 대조 사례가 그대로
확정된다는 것을 함께 본다.
"""

from __future__ import annotations

import pytest

from tests.conftest import routes_document
from tests.test_review_flask_routes import BASE, MakeProject, limitation_texts

#: 이중 슬래시 규칙 하나다. `merge_slashes`가 참이면 `/a/b`, 거짓이면 `/a//b`로 등록된다.
RULE = """
@app.get("/a//b")
def view(): ...
"""

HEAD = "from flask import Flask\n\napp = Flask(__name__)\n"


def static_channels(document: dict[str, object]) -> set[str]:
    """dynamic이 아닌 사실의 channel 집합을 돌려준다.

    Args:
        document: 문서.

    Returns:
        channel 집합.
    """
    facts = document["facts"]
    assert isinstance(facts, list)
    return {str(item["channel"]) for item in facts if not item.get("dynamic")}


def unproven(document: dict[str, object]) -> bool:
    """`merge_slashes`를 증명하지 못했다는 한계가 있는지 본다.

    Args:
        document: 문서.

    Returns:
        있으면 True.
    """
    return any("merge_slashes is not proven" in text for text in limitation_texts(document))


@pytest.mark.parametrize(
    "shadow",
    [
        "def setattr(*args):\n    pass\n",
        "import os\nif os.environ.get('X'):\n    def setattr(*args):\n        pass\n",
        "from helpers import setattr\n",
        "from helpers import *\n",
        "setattr = print\n",
        "def configure(setattr):\n    return setattr\n",
    ],
    ids=["definition", "conditional-definition", "import", "star-import", "assignment", "parameter"],
)
def test_shadowed_setattr_does_not_confirm_the_setting(make_project: MakeProject, shadow: str) -> None:
    """모듈이 `setattr`를 다시 묶으면 그 호출은 내장 함수가 아닐 수 있다(쓴 값을 확정하지 않는다).

    `def setattr(*args): pass` 뒤의 `setattr(app.url_map, "merge_slashes", True)`는 아무것도 바꾸지 않아 실제 규칙은
    `/a//b`다. 내장 함수로 읽어 `/a/b`를 정적으로 내면 틀린 사실이고, 사용자 함수가 무엇을 하는지는 따라가지 않으므로
    `/a//b`도 확정하지 않는다.
    """
    source = HEAD + "app.url_map.merge_slashes = False\n" + shadow
    source += 'setattr(app.url_map, "merge_slashes", True)\n' + RULE
    root = make_project({**BASE, "helpers.py": "def setattr(*args):\n    pass\n", "app.py": source})
    document = routes_document(root)
    assert static_channels(document) == set()
    assert unproven(document)


def test_shadowed_delattr_does_not_restore_the_default(make_project: MakeProject) -> None:
    """다시 정의한 `delattr`도 같다: 설정을 지웠다고(기본값 `merge_slashes=True`로 돌아갔다고) 보지 않는다."""
    source = HEAD + "def delattr(*args):\n    pass\n\napp.url_map.merge_slashes = False\n"
    source += 'delattr(app.url_map, "merge_slashes")\n' + RULE
    document = routes_document(make_project({**BASE, "app.py": source}))
    assert static_channels(document) == set()
    assert unproven(document)


@pytest.mark.parametrize(
    ("setup", "expected"),
    [
        ('app.url_map.merge_slashes = False\nsetattr(app.url_map, "merge_slashes", True)\n', "/a/b"),
        ('setattr(app.url_map, "merge_slashes", False)\n', "/a//b"),
        (
            "import builtins\n\ndef setattr(*args):\n    pass\n\n"
            'app.url_map.merge_slashes = False\nbuiltins.setattr(app.url_map, "merge_slashes", True)\n',
            "/a/b",
        ),
        (
            'import builtins as b\n\nb.setattr(app.url_map, "merge_slashes", False)\n',
            "/a//b",
        ),
    ],
    ids=["builtin-true", "builtin-false", "explicit-builtins", "aliased-builtins"],
)
def test_proven_builtin_setattr_is_a_write(make_project: MakeProject, setup: str, expected: str) -> None:
    """가려지지 않은 `setattr`와 `builtins.setattr`는 전처럼 설정 쓰기로 읽는다."""
    document = routes_document(make_project({**BASE, "app.py": HEAD + setup + RULE}))
    assert static_channels(document) == {expected}
    assert not unproven(document)


def test_unrelated_names_do_not_shadow_setattr(make_project: MakeProject) -> None:
    """다른 객체의 `setattr` 속성이나 비슷한 이름은 내장 `setattr`를 가리지 않는다."""
    source = HEAD + "class Box:\n    def setattr(self, *args):\n        pass\n\nsetattrs = []\n"
    source += 'Box().setattr(app.url_map, "merge_slashes", True)\n'
    source += 'setattr(app.url_map, "merge_slashes", False)\n' + RULE
    document = routes_document(make_project({**BASE, "app.py": source}))
    # 메서드 정의 `Box.setattr`는 같은 이름을 묶는 정의로 세어 보수적으로 확정하지 않는다(틀린 사실은 없다).
    assert "/a/b" not in static_channels(document)


# ------------------------------------------------------------------ H04 (Flask)


def test_parameter_named_like_a_view_class_is_the_passed_class(make_project: MakeProject) -> None:
    """`def narrow(Other): Other.methods.remove("POST")`의 `Other`는 인자로 넘긴 `Custom`이다.

    매개변수 이름을 모듈의 클래스 `Other`로 풀면 실제로 바뀐 `Custom`에 정적 POST를 내고 `Other`의 동사를 지운다.
    """
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask
                from flask.views import MethodView

                app = Flask(__name__)

                class Other(MethodView):
                    methods = ["GET", "POST"]

                    def get(self): ...
                    def post(self): ...

                class Custom(MethodView):
                    methods = ["GET", "POST"]

                    def get(self): ...
                    def post(self): ...

                def narrow(Other):
                    Other.methods.remove("POST")

                narrow(Custom)
                app.add_url_rule("/custom", view_func=Custom.as_view("custom"))
                app.add_url_rule("/other", view_func=Other.as_view("other"))
            """,
        }
    )
    document = routes_document(root)
    methods = {(item["method"], item["channel"]) for item in document["facts"]}  # type: ignore[union-attr]
    assert ("POST", "/custom") not in methods and ("ANY", "/custom") in methods
    assert {("GET", "/other"), ("POST", "/other")} <= methods and ("ANY", "/other") not in methods
    assert any("could not be determined statically" in text for text in limitation_texts(document))
