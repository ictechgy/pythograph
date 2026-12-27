"""PR #38 1차 재검토 회귀(H04 Flask, H07): Flask가 값을 읽는 시점과 증명하지 못한 설정을 사실과 섞지 않는다.

중첩 블루프린트의 `url_prefix`를 앱에 올리는 시점에 읽는지, 모르는 `merge_slashes`로 경로를 합치지 않는지, 다른 범위의
`strict_slashes` 쓰기를 먼저 단 규칙에 소급하지 않는지, 본문이 바꾼 `MethodView.methods`를 사실로 남기지 않는지를 합성
프로젝트로 고정한다.
"""

from __future__ import annotations

from tests.conftest import routes_document
from tests.test_review_flask_routes import BASE, MakeProject, channels, fact, limitation_texts


def test_nested_blueprint_prefix_is_read_when_the_parent_is_mounted(make_project: MakeProject) -> None:
    """중첩 블루프린트의 `url_prefix`는 부모를 앱에 등록할 때 읽힌다(`parent.register_blueprint(child)` 때가 아니다)."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app = Flask(__name__)
                parent = Blueprint("parent", __name__, url_prefix="/p")
                child = Blueprint("child", __name__, url_prefix="/old")
                fixed = Blueprint("fixed", __name__, url_prefix="/old")
                late = Blueprint("late", __name__, url_prefix="/before")

                @child.route("/x")
                def x(): ...

                @fixed.route("/y")
                def y(): ...

                @late.route("/z")
                def z(): ...

                parent.register_blueprint(child)
                parent.register_blueprint(fixed, url_prefix="/override")
                parent.register_blueprint(late)
                child.url_prefix = "/new"
                fixed.url_prefix = "/ignored"
                app.register_blueprint(parent)
                late.url_prefix = "/after"
            """,
        }
    )
    document = routes_document(root)
    # 런타임 200은 `/p/new/x`다. 등록 문장 시점의 `/p/old/x`는 404다.
    assert channels(document) == {"/p/new/x", "/p/override/y", "/p/before/z"}
    assert all(item["pathAnchor"] == "root" for item in document["facts"])  # type: ignore[union-attr]


def test_blueprint_prefix_written_elsewhere_is_not_ordered(make_project: MakeProject) -> None:
    """앱에 올리는 등록과 다른 범위에서 쓴 `url_prefix`는 앞뒤를 증명하지 못한다. 접두사를 확정하지 않는다."""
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

                def retarget():
                    child.url_prefix = "/new"

                parent.register_blueprint(child)
                app.register_blueprint(parent)
            """,
        }
    )
    document = routes_document(root)
    assert fact(document, "/x")["pathAnchor"] == "base"
    assert any(text.startswith("unresolved-route-prefix:") for text in limitation_texts(document))


def test_unknown_merge_slashes_does_not_collapse_the_rule(make_project: MakeProject) -> None:
    """`merge_slashes`를 모르면 `/a//b`를 `/a/b`로 합쳐 내지 않는다(끈 앱에서는 `/a/b`가 404다)."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask

                app = Flask(__name__)
                if app:
                    app.url_map.merge_slashes = False

                @app.route("/a//b")
                def doubled(): ...

                @app.route("/plain")
                def plain(): ...
            """,
            "kept.py": """
                from flask import Flask

                kept = Flask(__name__)

                @kept.route("/c//d")
                def merged(): ...

                off = Flask(__name__)
                off.url_map.merge_slashes = False

                @off.route("/e//f")
                def separate(): ...
            """,
        }
    )
    document = routes_document(root)
    assert "/a/b" not in channels(document)
    assert fact(document, "/a//b")["dynamic"] is True
    assert any(
        text.startswith("route-coverage:") and "merge_slashes is not proven" in text
        for text in limitation_texts(document)
    )
    # 연속 슬래시가 없는 규칙은 설정과 무관하고, 증명한 설정은 그대로 따른다.
    assert fact(document, "/plain")["dynamic"] is False
    assert fact(document, "/c/d")["dynamic"] is False
    assert fact(document, "/e//f")["dynamic"] is False


def test_setting_written_in_another_scope_is_not_applied_retroactively(make_project: MakeProject) -> None:
    """별도 함수에서 한 번 쓴 `strict_slashes = False`를 먼저 단 `/strict`에 소급하지 않는다(판정을 보류한다)."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask

                app = Flask(__name__)

                @app.route("/strict")
                def strict(): ...

                def relax():
                    app.url_map.strict_slashes = False

                relax()

                @app.route("/after/")
                def after(): ...
            """,
            "plain.py": """
                from flask import Flask

                plain = Flask(__name__)

                @plain.route("/kept")
                def kept(): ...
            """,
        }
    )
    document = routes_document(root)
    # 실제 `/strict/`는 404다. `optional`로 확정하면 거짓이고, `strict`인지도 증명하지 못했으므로 싣지 않는다.
    assert "trailingSlash" not in fact(document, "/strict")
    assert "trailingSlash" not in fact(document, "/after/")
    assert fact(document, "/kept")["trailingSlash"] == "strict"


def test_method_view_methods_changed_in_the_body_are_not_facts(make_project: MakeProject) -> None:
    """`methods`를 본문이 바꾸면(별칭으로 바꿔도) 적힌 목록의 동사를 사실로 남기지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask
                from flask.views import MethodView

                app = Flask(__name__)

                class Mutated(MethodView):
                    methods = ["GET", "POST"]
                    methods.remove("POST")

                    def get(self): ...
                    def post(self): ...

                class Aliased(MethodView):
                    methods = alias = ["GET", "POST"]
                    alias.remove("POST")

                    def get(self): ...
                    def post(self): ...

                class Plain(MethodView):
                    methods = ["GET"]

                    def get(self): ...
                    def post(self): ...

                app.add_url_rule("/mutated", view_func=Mutated.as_view("mutated"))
                app.add_url_rule("/aliased", view_func=Aliased.as_view("aliased"))
                app.add_url_rule("/plain", view_func=Plain.as_view("plain"))
            """,
        }
    )
    document = routes_document(root)
    facts = document["facts"]
    assert isinstance(facts, list)
    by_channel: dict[str, set[str]] = {}
    for item in facts:
        by_channel.setdefault(str(item["channel"]), set()).add(str(item["method"]))
    assert by_channel == {"/mutated": {"ANY"}, "/aliased": {"ANY"}, "/plain": {"GET"}}
    undetermined = [text for text in limitation_texts(document) if "could not be determined" in text]
    assert len(undetermined) == 2
