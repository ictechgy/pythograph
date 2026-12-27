"""PR #38 2차 재검토 회귀(H07, H04 Flask): 규칙별 옵션과 모든 모양의 설정 쓰기를 Flask가 읽는 대로 반영한다.

규칙에 직접 준 `merge_slashes`, 값 있는 주석 대입·누적 대입·`setattr`로 쓴 URL 맵 설정과 블루프린트 접두사, 클래스 본문
밖에서 바꾼 `MethodView.methods`를 합성 프로젝트로 고정한다.
"""

from __future__ import annotations

import pytest

from tests.conftest import routes_document
from tests.test_review_flask_routes import BASE, MakeProject, channels, fact, limitation_texts


def test_rule_merge_slashes_overrides_the_map_default(make_project: MakeProject) -> None:
    """규칙의 `merge_slashes` 옵션은 맵 기본값보다 앞선다(`/a//b`는 200, `/a/b`는 404)."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask

                app = Flask(__name__)
                OPTIONS = {"merge_slashes": False}

                @app.get("/a//b", merge_slashes=False)
                def decorated(): ...

                @app.route("/c//d")
                def merged(): ...

                def added(): ...
                app.add_url_rule("/e//f", view_func=added, merge_slashes=False)

                @app.route("/g//h", **OPTIONS)
                def unpacked(): ...

                app.url_map.merge_slashes = False

                @app.get("/i//j", merge_slashes=True)
                def forced(): ...

                @app.get("/k//l", merge_slashes=None)
                def inherited(): ...
            """,
        }
    )
    document = routes_document(root)
    found = {str(item["channel"]) for item in document["facts"] if not item.get("dynamic")}  # type: ignore[union-attr]
    assert found == {"/a//b", "/c/d", "/e//f", "/i/j", "/k//l"}
    # `**OPTIONS`로 넘긴 옵션은 모르는 값이다: 합친 경로도 그대로인 경로도 확정하지 않는다.
    unknown = [item for item in document["facts"] if item.get("dynamic")]  # type: ignore[union-attr]
    assert len(unknown) == 1
    assert any("merge_slashes is not proven" in text for text in limitation_texts(document))


def test_annotated_map_settings_are_writes(make_project: MakeProject) -> None:
    """값 있는 주석 대입(`app.url_map.merge_slashes: bool = False`)은 보통 대입과 같은 쓰기다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask

                app = Flask(__name__)

                @app.get("/before//x/")
                def before(): ...

                app.url_map.merge_slashes: bool = False
                app.url_map.strict_slashes: bool = False

                @app.get("/after//x/")
                def after(): ...

                app.url_map.merge_slashes: bool

                @app.get("/bare//x")
                def bare(): ...
            """,
        }
    )
    document = routes_document(root)
    assert channels(document) == {"/before/x/", "/after//x/", "/bare//x"}
    assert fact(document, "/before/x/")["trailingSlash"] == "strict"
    assert fact(document, "/after//x/")["trailingSlash"] == "optional"


def test_annotated_blueprint_prefix_is_a_write(make_project: MakeProject) -> None:
    """중첩 자식의 `child.url_prefix: str = "/new"`도 부모를 앱에 올릴 때 읽히는 접두사다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app = Flask(__name__)
                parent = Blueprint("parent", __name__, url_prefix="/p")
                child = Blueprint("child", __name__, url_prefix="/old")

                @child.route("/x")
                def x(): ...

                parent.register_blueprint(child)
                child.url_prefix: str = "/new"
                app.register_blueprint(parent)
            """,
        }
    )
    document = routes_document(root)
    assert channels(document) == {"/p/new/x"}
    assert fact(document, "/p/new/x")["pathAnchor"] == "root"


@pytest.mark.parametrize(
    "write",
    [
        'setattr(app.url_map, "merge_slashes", False)',
        "app.url_map.merge_slashes, other = False, 1",
        "app.url_map.merge_slashes |= False",
        "setattr(app.url_map, NAME, False)",
        "app.url_map = Map(merge_slashes=False)",
    ],
    ids=["setattr", "tuple-target", "augmented", "setattr-dynamic-name", "map-replaced"],
)
def test_other_shapes_of_map_setting_writes_never_keep_the_default(make_project: MakeProject, write: str) -> None:
    """`setattr`·묶음 대상·누적 대입·맵 교체로 쓴 설정을 기본값(합치기)으로 확정하지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": f"""
                from flask import Flask
                from werkzeug.routing import Map

                import os

                NAME = os.environ["SETTING"]
                app = Flask(__name__)
                {write}

                @app.get("/a//b")
                def a(): ...
            """,
        }
    )
    document = routes_document(root)
    # 맵 기본값으로 합친 `/a/b`는 `merge_slashes`를 끈 앱에서 404다.
    assert "/a/b" not in channels(document)
    if write.startswith('setattr(app.url_map, "merge'):
        assert channels(document) == {"/a//b"}
    else:
        assert any("merge_slashes is not proven" in text for text in limitation_texts(document))


def test_augmented_or_setattr_blueprint_prefix_is_not_the_declared_one(make_project: MakeProject) -> None:
    """`bp.url_prefix += "/v2"`·`setattr(bp, "url_prefix", …)` 뒤에는 생성자의 접두사를 쓰지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app = Flask(__name__)
                grown = Blueprint("grown", __name__, url_prefix="/old")
                moved = Blueprint("moved", __name__, url_prefix="/old")

                @grown.get("/x")
                def x(): ...

                @moved.get("/y")
                def y(): ...

                grown.url_prefix += "/v2"
                setattr(moved, "url_prefix", "/new")
                app.register_blueprint(grown)
                app.register_blueprint(moved)
            """,
        }
    )
    document = routes_document(root)
    assert "/old/x" not in channels(document) and "/old/y" not in channels(document)
    assert fact(document, "/new/y")["pathAnchor"] == "root"
    assert any(text.startswith("unresolved-route-prefix:") for text in limitation_texts(document))


def test_method_view_methods_changed_outside_the_class_body(make_project: MakeProject) -> None:
    """클래스 본문 밖에서 `Item.methods`를 바꾸면 본문에 적힌 목록으로 동사를 확정하지 않는다(POST는 405)."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask
                from flask.views import MethodView

                app = Flask(__name__)

                class Item(MethodView):
                    methods = ["GET", "POST"]

                    def get(self): ...
                    def post(self): ...

                class Kept(MethodView):
                    methods = ["GET", "POST"]

                    def get(self): ...
                    def post(self): ...

                Item.methods.remove("POST")
                READABLE = sorted(Kept.methods)
                app.add_url_rule("/item", view_func=Item.as_view("item"))
                app.add_url_rule("/kept", view_func=Kept.as_view("kept"))
            """,
        }
    )
    document = routes_document(root)
    methods = {(item["method"], item["channel"]) for item in document["facts"]}  # type: ignore[union-attr]
    assert ("POST", "/item") not in methods and ("ANY", "/item") in methods
    assert {("GET", "/kept"), ("POST", "/kept")} <= methods
    assert any("could not be determined statically" in text for text in limitation_texts(document))
