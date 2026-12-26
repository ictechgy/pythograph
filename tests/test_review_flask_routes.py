"""병렬 리뷰(2026-12-26) 회귀: Flask 등록이 증명하지 못한 설정·객체·옵션을 사실로 확정하지 않는다.

URL 맵 설정(`strict_slashes`·`merge_slashes`·변환기)과 블루프린트 `url_prefix`를 등록 시점의 값으로 읽는지, 함수 안에서
다시 만든 블루프린트가 앞 객체의 규칙·접두사를 가져가지 않는지, 가려진 이름·`**options`·풀지 못한 블루프린트를
기본값으로 확정하지 않는지를 합성 프로젝트로 고정한다.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from tests.conftest import facts_for, routes_document, scoped_limitations

#: 합성 프로젝트를 만드는 함수 타입이다.
MakeProject = Callable[[dict[str, str]], Path]

#: 합성 Flask 프로젝트의 의존성 선언이다.
BASE = {"requirements.txt": "flask==3.0.0\n"}


def fact(document: dict[str, object], channel: str) -> dict[str, object]:
    """channel이 같은 사실 하나를 돌려준다.

    Args:
        document: 문서.
        channel: channel.

    Returns:
        사실.
    """
    found = facts_for(document, channel)
    assert len(found) == 1, (channel, found)
    return found[0]


def channels(document: dict[str, object]) -> set[str]:
    """문서의 channel 집합을 돌려준다.

    Args:
        document: 문서.

    Returns:
        channel 집합.
    """
    facts = document["facts"]
    assert isinstance(facts, list)
    return {str(item["channel"]) for item in facts}


def limitation_texts(document: dict[str, object]) -> list[str]:
    """문서의 limitation 문장을 모두 돌려준다(범위가 없는 것 포함).

    Args:
        document: 문서.

    Returns:
        문장 목록.
    """
    limitations = document["limitations"]
    assert isinstance(limitations, list)
    return [str(text) for text in limitations]


def test_url_map_settings_apply_only_to_rules_added_after_them(make_project: MakeProject) -> None:
    """`strict_slashes`·변환기는 규칙을 맵에 넣을 때 읽힌다. 앞서 단 규칙은 뒤에 바꾼 설정을 따르지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask
                from werkzeug.routing import BaseConverter

                class SlugConverter(BaseConverter):
                    regex = r"[a-z]+"

                app = Flask(__name__)

                @app.route("/early/<slug:name>")
                def early(name): ...

                @app.route("/before/")
                def before(): ...

                app.url_map.converters["slug"] = SlugConverter
                app.url_map.strict_slashes = False

                @app.route("/late/<slug:name>")
                def late(name): ...

                @app.route("/after/")
                def after(): ...
            """,
        }
    )
    document = routes_document(root)
    assert fact(document, "/before/")["trailingSlash"] == "strict"
    assert fact(document, "/after/")["trailingSlash"] == "optional"
    assert fact(document, "/late/{}")["dynamic"] is False
    # 등록 전에 단 규칙은 그 변환기를 모른다(실제 Flask는 LookupError로 죽는다). 확정 템플릿으로 내지 않는다.
    assert fact(document, "/early/<slug:name>")["dynamic"] is True


def test_blueprint_rules_read_settings_at_registration(make_project: MakeProject) -> None:
    """블루프린트의 규칙은 `register_blueprint` 시점의 앱 설정을 읽는다(규칙을 단 시점이 아니다)."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app = Flask(__name__)
                first = Blueprint("first", __name__, url_prefix="/first")
                second = Blueprint("second", __name__, url_prefix="/second")

                @first.route("/x/")
                def first_x(): ...

                @second.route("/x/")
                def second_x(): ...

                app.register_blueprint(first)
                app.url_map.strict_slashes = False
                app.register_blueprint(second)
            """,
        }
    )
    document = routes_document(root)
    assert fact(document, "/first/x/")["trailingSlash"] == "strict"
    assert fact(document, "/second/x/")["trailingSlash"] == "optional"


def test_conditional_or_repeated_settings_elsewhere_are_unknown(make_project: MakeProject) -> None:
    """조건 블록 안의 설정 쓰기와, 등록과 다른 함수에서 여러 번 쓴 설정은 값을 확정하지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                import os
                from flask import Flask

                app = Flask(__name__)
                if os.environ.get("LOOSE"):
                    app.url_map.strict_slashes = False

                @app.route("/cond/")
                def cond(): ...

                other = Flask("other")

                def loose():
                    other.url_map.strict_slashes = False

                def tight():
                    other.url_map.strict_slashes = True

                @other.route("/twice/")
                def twice(): ...
            """,
        }
    )
    document = routes_document(root)
    assert "trailingSlash" not in fact(document, "/cond/")
    assert "trailingSlash" not in fact(document, "/twice/")


def test_reassigned_factory_blueprint_keeps_each_object_apart(make_project: MakeProject) -> None:
    """함수 안에서 `bp`를 다시 만들면 앞 객체의 규칙·등록은 그대로 남고, 등록하지 않은 새 객체는 루트로 새지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app = Flask(__name__)

                def make():
                    bp = Blueprint("v1", __name__)

                    @bp.route("/users")
                    def users_v1(): ...

                    app.register_blueprint(bp, url_prefix="/v1")
                    bp = Blueprint("v2", __name__)

                    @bp.route("/orders")
                    def orders_v2(): ...
            """,
        }
    )
    document = routes_document(root)
    assert fact(document, "/v1/users")["pathAnchor"] == "root"
    assert "/v1/orders" not in channels(document)
    assert fact(document, "/orders")["pathAnchor"] == "base"


def test_conditionally_rebuilt_blueprint_is_not_proven(make_project: MakeProject) -> None:
    """조건 블록에서 다시 만든 블루프린트 이름은 어느 객체인지 증명하지 못하므로 루트 앵커로 확정하지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app = Flask(__name__)

                def make(flag):
                    bp = Blueprint("a", __name__, url_prefix="/a")
                    if flag:
                        bp = Blueprint("b", __name__, url_prefix="/b")

                    @bp.route("/x")
                    def x(): ...

                    app.register_blueprint(bp)
            """,
        }
    )
    document = routes_document(root)
    facts = document["facts"]
    assert isinstance(facts, list)
    assert facts and all(item["pathAnchor"] == "base" for item in facts)


def test_shadowed_view_class_is_not_the_module_class(make_project: MakeProject) -> None:
    """매개변수가 가린 `Items.as_view(...)`는 철자가 같은 모듈 클래스의 동사·핸들러를 쓰지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask
                from flask.views import MethodView

                app = Flask(__name__)

                class Items(MethodView):
                    def get(self): ...
                    def post(self): ...

                app.add_url_rule("/real", view_func=Items.as_view("real"))

                def register(Items):
                    app.add_url_rule("/shadow", view_func=Items.as_view("shadow"))
            """,
        }
    )
    document = routes_document(root)
    assert {item["method"] for item in facts_for(document, "/real")} == {"GET", "POST"}
    shadow = fact(document, "/shadow")
    assert shadow["method"] == "ANY"
    assert "usr" not in shadow["symbol"]


def test_unpacked_options_are_not_defaults(make_project: MakeProject) -> None:
    """`**options`로 넘긴 `methods`·`strict_slashes`·`url_prefix`는 생략이 아니므로 기본값으로 확정하지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app = Flask(__name__)
                OPTS = {"methods": ["POST"], "strict_slashes": False}
                BP_OPTS = {"url_prefix": "/hidden"}

                @app.route("/kw/", **OPTS)
                def kw(): ...

                @app.post("/short/", **OPTS)
                def short(): ...

                made = Blueprint("made", __name__, **BP_OPTS)

                @made.route("/m")
                def m(): ...

                app.register_blueprint(made)

                plain = Blueprint("plain", __name__)

                @plain.route("/p")
                def p(): ...

                app.register_blueprint(plain, **BP_OPTS)
            """,
        }
    )
    document = routes_document(root)
    kw = fact(document, "/kw/")
    assert kw["method"] == "ANY"
    assert "trailingSlash" not in kw
    short = fact(document, "/short/")
    assert short["method"] == "POST"
    assert "trailingSlash" not in short
    assert fact(document, "/m")["pathAnchor"] == "base"
    assert fact(document, "/p")["pathAnchor"] == "base"


def test_annotated_app_assignment_is_an_app(make_project: MakeProject) -> None:
    """`app: Flask = Flask(__name__)`도 앱 객체다. 그 규칙은 루트 앵커로 나온다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app: Flask = Flask(__name__)
                bp: Blueprint = Blueprint("bp", __name__, url_prefix="/bp")

                @app.route("/typed")
                def typed(): ...

                @bp.route("/child")
                def child(): ...

                app.register_blueprint(bp)
            """,
        }
    )
    document = routes_document(root)
    assert fact(document, "/typed")["pathAnchor"] == "root"
    assert fact(document, "/bp/child")["pathAnchor"] == "root"


def test_unresolved_blueprint_registration_is_reported(make_project: MakeProject) -> None:
    """풀지 못한 블루프린트 등록은 조용히 빠지지 않는다. 접두사를 알면 그 범위로 `route-coverage:`를 낸다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask
                from ext import outside_bp, other_bp

                app = Flask(__name__)
                app.register_blueprint(outside_bp, url_prefix="/ext")
                app.register_blueprint(blueprint=other_bp)
            """,
            "ext.py": """
                import third_party

                outside_bp = third_party.make_blueprint()
                other_bp = third_party.make_blueprint()
            """,
        }
    )
    document = routes_document(root)
    texts = [text for text in limitation_texts(document) if "register_blueprint" in text]
    assert len(texts) == 2 and all(text.startswith("route-coverage:") for text in texts)
    scoped = [scope for text, scope in scoped_limitations(document) if "register_blueprint" in text]
    assert scoped == [{"templatePrefixes": ["/ext"]}]


def test_blueprint_prefix_is_read_at_registration(make_project: MakeProject) -> None:
    """`bp.url_prefix = …`는 그 뒤의 등록에만 닿는다. 다른 함수에서 쓰면 앞뒤를 모르므로 접두사를 확정하지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Blueprint, Flask

                app = Flask(__name__)
                early = Blueprint("early", __name__, url_prefix="/a")
                moved = Blueprint("moved", __name__, url_prefix="/a")
                far = Blueprint("far", __name__, url_prefix="/a")

                @early.route("/e")
                def e(): ...

                @moved.route("/m")
                def m(): ...

                @far.route("/f")
                def f(): ...

                app.register_blueprint(early)
                early.url_prefix = "/b"

                moved.url_prefix = "/c"
                app.register_blueprint(moved)

                def retarget():
                    far.url_prefix = "/z"

                app.register_blueprint(far)
            """,
        }
    )
    document = routes_document(root)
    assert fact(document, "/a/e")["pathAnchor"] == "root"
    assert fact(document, "/c/m")["pathAnchor"] == "root"
    assert fact(document, "/f")["pathAnchor"] == "base"
    assert not {"/b/e", "/a/m", "/a/f", "/z/f"} & channels(document)


def test_decorated_converter_constructor_is_not_trusted(make_project: MakeProject) -> None:
    """장식자가 감싼 변환기 `__init__`은 `regex`를 바꿀 수 있다. 클래스 본문의 정규식을 확정하지 않는다."""
    root = make_project(
        {
            **BASE,
            "app.py": """
                from flask import Flask
                from werkzeug.routing import BaseConverter

                def tune(function):
                    def wrapper(self, *args, **kwargs):
                        function(self, *args, **kwargs)
                        self.regex = ".*"
                    return wrapper

                class Plain(BaseConverter):
                    regex = r"[a-z]+"

                class Tuned(BaseConverter):
                    regex = r"[a-z]+"

                    @tune
                    def __init__(self, url_map):
                        super().__init__(url_map)

                app = Flask(__name__)
                app.url_map.converters.update({"plain": Plain, "tuned": Tuned})

                @app.route("/plain/<plain:name>")
                def plain(name): ...

                @app.route("/tuned/<tuned:name>")
                def tuned(name): ...
            """,
        }
    )
    document = routes_document(root)
    assert fact(document, "/plain/{}")["dynamic"] is False
    assert "/tuned/{}" not in channels(document)
    assert all(item["dynamic"] is True for item in document["facts"] if "tuned" in str(item["channel"]))  # type: ignore[union-attr]
