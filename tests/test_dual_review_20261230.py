"""Opus 5.6·Astra 6.3 이중 리뷰(2026-12-30) 회귀: 0.4.0 뒤에 생긴 결함과 바뀌면 안 되는 대조 사례.

테스트 구역 제목에 두 보고서의 ID를 적는다(`O-`는 Opus, `A-`는 Astra). Django 사례의 기대 동사는 Django 5.2
`RequestFactory`, SQLAlchemy 사례의 기대 테이블은 SQLAlchemy 2.0 매퍼, SQLite 사례는 메모리 DB의 결과와 맞췄다.
"""

from __future__ import annotations

import ast
import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from pythograph.graph.exposure import _ProgramVisitor
from pythograph.persistence.sql import sql_relations
from pythograph.routes import classes
from pythograph.routes.django.views import ViewResolver
from pythograph.source.evaluate import Evaluator
from pythograph.source.project import Project
from pythograph.source.symbols import SymbolTable
from tests.conftest import run_cli, schema_document
from tests.test_graph_redefinition import direct_edges, direct_reasons, graph_for
from tests.test_opus56_review import BOTH, limitations, relations, view_methods

#: 합성 프로젝트 도우미 타입이다.
MakeProject = Callable[[dict[str, str]], Path]

# ------------------------------------------------------------------ O-M-1 / A-H-01: 다시 묶은 핸들러의 정점

#: 핸들러를 다시 묶은 기반 뷰와 그것을 물려받아 등록한 뷰다.
REBOUND_VIEW = {
    "manage.py": 'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", "settings")\n',
    "settings.py": 'ROOT_URLCONF = "urls"\nINSTALLED_APPS = []\n',
    "urls.py": """
        from django.http import HttpResponse
        from django.urls import path
        from django.views import View

        def audit(): ...
        def actual(self, request): return HttpResponse("actual")

        class Base(View):
            def dispatch(self, request, *a, **k):
                audit()
                return super().dispatch(request, *a, **k)
            def get(self, request): return HttpResponse("old")
            get = actual

        class Child(Base): pass

        class Plain(View):
            def get(self, request): return HttpResponse("plain")

        class Heir(Plain): pass

        urlpatterns = [path("x/", Child.as_view()), path("b/", Base.as_view()), path("h/", Heir.as_view())]
    """,
}


@pytest.mark.parametrize("command", ["reach", "impact"])
def test_every_routed_handler_is_a_traversal_root(make_project: MakeProject, tmp_path: Path, command: str) -> None:
    """`routes` 문서를 그대로 넘긴 순회가 모든 핸들러 id를 정점으로 찾는다."""
    project = str(make_project(REBOUND_VIEW))
    code, document, error = run_cli(["routes", "--role", "server", "--project", project])
    assert code == 0, error
    handlers = {fact["symbol"]["usr"] for fact in json.loads(document)["facts"]}
    assert handlers == {"urls.py#Child.get", "urls.py#Base.get", "urls.py#Heir.get"}
    roots = tmp_path / "routes.json"
    roots.write_text(document, encoding="utf-8")
    code, out, error = run_cli([command, "--project", project, "--roots-from", str(roots), "--revision", "r"])
    assert code == 0, error
    assert "root-not-found" not in out


def test_rebound_handler_keeps_dispatch_and_reports_the_unknown_body(make_project: MakeProject) -> None:
    """다시 묶은 핸들러는 `dispatch` 경로를 지키고, 옛 정의로 잇는 대신 구현을 모른다고 센다."""
    graph = graph_for(make_project, REBOUND_VIEW)
    edges = direct_edges(graph)
    assert ("urls.py#Base.get", "urls.py#Base.dispatch") in edges
    assert ("urls.py#Child.get", "urls.py#Child.dispatch") in edges
    assert ("urls.py#Child.get", "urls.py#Base.get") not in edges
    assert direct_reasons(graph, "urls.py#Child.get")["dynamic-attribute"] == 1
    assert direct_reasons(graph, "urls.py#Base.get")["dynamic-attribute"] == 1
    # 다시 묶지 않은 상속 핸들러는 지금처럼 정의로 잇고 미해석이 없다.
    assert ("urls.py#Heir.get", "urls.py#Plain.get") in edges
    assert "dynamic-attribute" not in direct_reasons(graph, "urls.py#Heir.get")


@pytest.mark.parametrize(("rebind", "unknown"), [("hook = other", True), ("", False)])
def test_rebound_hook_and_self_call_are_counted(make_project: MakeProject, rebind: str, unknown: bool) -> None:
    """프레임워크가 부르는 훅과 물려받은 본문의 `self.X()`가 다시 묶인 메서드면 조용히 빠뜨리지 않는다."""
    source = f"""
        from django.views import View

        def other(self, *a, **k): ...

        class Hooked(View):
            def setup(self, request, *a, **k): ...
            {rebind.replace("hook", "setup") or "pass"}
            def get(self, request): ...

        class Runner:
            def step(self): ...
            {rebind.replace("hook", "step") or "pass"}
            def run(self): return self.step()

        class Child(Runner): pass

        def main(): return Child().run()
    """
    graph = graph_for(make_project, {"v.py": source})
    edges = direct_edges(graph)
    assert (("v.py#Hooked.get", "v.py#Hooked.setup") in edges) is not unknown
    assert (("v.py#Child.run", "v.py#Child.step") in edges) is not unknown
    assert direct_reasons(graph, "v.py#Hooked.get").get("dynamic-attribute", 0) == unknown
    assert direct_reasons(graph, "v.py#Child.run").get("dynamic-attribute", 0) == unknown


def test_rebound_constructor_still_receives_the_call_site(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    """다시 묶은 `__init__`의 생성 지점도 값 흐름에 넣는다(빼면 매개변수로 오는 값을 놓친 채 `bound`를 낸다)."""
    seen: list[str] = []
    original = _ProgramVisitor._construct_site

    def record(self: _ProgramVisitor, node: ast.Call, definition: object) -> None:
        """생성 지점을 더하기 전후의 호출 지점 수를 견준다."""
        before = sum(map(len, self.facts.sites.values()))
        original(self, node, definition)  # type: ignore[arg-type]
        if sum(map(len, self.facts.sites.values())) > before:
            seen.append(ast.unparse(node))

    monkeypatch.setattr(_ProgramVisitor, "_construct_site", record)
    source = "def other(self, x): ...\n\n\nclass P:\n    def __init__(self, x): ...\n    __init__ = other\n\n\nP(1)\n"
    graph_for(make_project, {"p.py": source})
    assert seen == ["P(1)"]


# ------------------------------------------------------------------ A-H-02: 일부 요청만 부모로 보내는 dispatch

#: POST만 받는 부모와 `{body}`로 `dispatch`를 재정의한 자식이다.
DELEGATING = (
    '@method_decorator(require_POST, name="dispatch")\nclass B(View):\n' + BOTH + "\n\nclass V(B):\n"
    "    def dispatch(self, request, *args, **kwargs):\n{body}"
)

PARENT = "super().dispatch(request, *args, **kwargs)"


@pytest.mark.parametrize(
    "body",
    [
        f'        if request.method == "GET":\n            return self.get(request)\n        return {PARENT}\n',
        f"        return {PARENT} if request.POST else self.get(request)\n",
        f'        request.method = "POST"\n        return {PARENT}\n',
        f"        {PARENT}\n        return self.get(request)\n",
        "        parent = super()\n        return parent.dispatch(request, *args, **kwargs)\n",
        "        return B.dispatch(self, request, *args, **kwargs)\n",
        f"        response = self.get(request)\n        if request.POST:\n            response = {PARENT}\n"
        "        return response\n",
        f"        request = self.wrap(request)\n        return {PARENT}\n",
    ],
    ids=["branch", "ternary", "method-write", "ignored", "variable", "named-parent", "reassigned", "new-request"],
)
def test_partial_delegation_does_not_apply_the_parent_restriction(make_project: MakeProject, body: str) -> None:
    """요청마다 부모 `dispatch`를 거친다고 증명하지 못하면 부모의 제한으로 동사를 빼지 않고 한계를 남긴다."""
    assert view_methods(make_project, DELEGATING.format(body=body)) == ({"GET", "POST"}, True)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (f"        return {PARENT}\n", {"POST"}),
        (f"        response = {PARENT}\n        response['X'] = '1'\n        return response\n", {"POST"}),
        (f"        if not request.user:\n            raise PermissionError\n        return {PARENT}\n", {"POST"}),
        ("        return super(V, self).dispatch(request, *args, **kwargs)\n", {"POST"}),
        (
            "        super().setup(request, *args, **kwargs)\n"
            "        return View.dispatch(self, request, *args, **kwargs)\n",
            {"GET", "POST"},
        ),
        ("        return self.get(request)\n", {"GET", "POST"}),
    ],
    ids=["plain", "variable", "raise", "explicit-super", "setup-only", "no-parent"],
)
def test_decided_delegation_stays_certain(make_project: MakeProject, body: str, expected: set[object]) -> None:
    """언제나 부모로 보내거나 전혀 보내지 않는 `dispatch`는 한계 없이 확정한다."""
    assert view_methods(make_project, DELEGATING.format(body=body)) == (expected, False)


def test_partial_delegation_without_a_parent_restriction_is_certain(make_project: MakeProject) -> None:
    """부모가 동사를 좁히지 않으면 조건부 위임은 동사를 바꾸지 않는다."""
    body = f"        if request.GET:\n            return self.get(request)\n        return {PARENT}\n"
    views = DELEGATING.format(body=body).replace("require_POST", "csrf_exempt")
    assert view_methods(make_project, views) == ({"GET", "POST"}, False)


# ------------------------------------------------------------------ A-H-03: 클래스 본문의 장식자 이름

#: 모듈의 `guard`를 `{local}`로 가린 클래스다.
LOCAL_GUARD = (
    "guard = require_POST\nMETHODS = ['POST']\n\n\nclass V(View):\n{local}    @method_decorator({decorator})\n"
    "    def dispatch(self, request, *args, **kwargs):\n"
    "        return super().dispatch(request, *args, **kwargs)\n{after}" + BOTH
)


@pytest.mark.parametrize(
    ("local", "decorator", "after", "expected"),
    [
        ("    guard = require_GET\n", "guard", "", ({"GET"}, False)),
        ("    first = require_GET\n    guard = first\n", "guard", "", ({"GET"}, False)),
        ("    guards = [csrf_exempt, require_GET]\n", "guards", "", ({"GET"}, False)),
        ("    METHODS = ['GET']\n", "require_http_methods(METHODS)", "", ({"GET"}, False)),
        # 장식자를 평가한 뒤의 묶음은 가리지 않는다.
        ("", "guard", "    guard = require_GET\n", ({"POST"}, False)),
        ("", "require_http_methods(METHODS)", "    METHODS = ['GET']\n", ({"POST"}, False)),
        ("    other = require_GET\n", "guard", "", ({"POST"}, False)),
        # 가렸지만 값을 모르면 모듈 변수로 대신하지 않는다.
        ("    if FLAG:\n        guard = require_GET\n", "guard", "", ({"GET", "POST"}, True)),
        ("    guard, other = require_GET, 1\n", "guard", "", ({"GET", "POST"}, True)),
        ("    guards = [require_GET]\n    guards.append(csrf_exempt)\n", "guards", "", ({"GET", "POST"}, True)),
        ("    guard = compose(require_GET)\n", "guard", "", ({"GET", "POST"}, True)),
        # 본문이 정의한 장식자는 프로젝트 함수처럼 투명하다.
        ("    def guard(view): return view\n", "guard", "", ({"GET", "POST"}, False)),
    ],
    ids=[
        "local", "local-alias", "local-list", "local-methods", "bound-later", "methods-later", "unrelated",
        "conditional", "unpacked", "mutated-list", "opaque-call", "function",
    ],
)  # fmt: skip
def test_method_decorator_reads_the_class_scope(
    make_project: MakeProject, local: str, decorator: str, after: str, expected: tuple[set[object], bool]
) -> None:
    """`dispatch`에 단 장식자 식은 그 문장까지 클래스 본문이 묶은 이름을 먼저 읽는다."""
    views = LOCAL_GUARD.format(local=local, decorator=decorator, after=after)
    assert view_methods(make_project, views) == expected


def test_class_decorator_reads_the_outer_scope(make_project: MakeProject) -> None:
    """클래스에 단 장식자는 본문이 묶은 이름을 보지 않는다."""
    views = 'guard = require_POST\n\n\n@method_decorator(guard, name="dispatch")\nclass V(View):\n'
    assert view_methods(make_project, views + "    guard = require_GET\n" + BOTH) == ({"POST"}, False)


# ------------------------------------------------------------------ O-H-1 / A-H-05: 장식자 목록을 펼치는 비용


def nested_guards(depth: int, width: int) -> str:
    """앞 목록을 `width`번 담는 목록을 `depth`단 쌓은 모듈 소스를 만든다.

    Args:
        depth: 단 수.
        width: 단마다 앞 목록을 담는 횟수.

    Returns:
        소스(마지막 목록은 `g<depth>`).
    """
    lines = ["g0 = [require_POST]"]
    lines += [f"g{level} = [{', '.join([f'g{level - 1}'] * width)}]" for level in range(1, depth + 1)]
    return "\n".join(lines) + "\n\n\n"


def counted_decorators(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """장식자 하나를 읽을 때마다 그 식을 적는 목록을 단다.

    Args:
        monkeypatch: pytest 대체 도구.

    Returns:
        읽은 장식자 식 목록.
    """
    reads: list[str] = []
    original = ViewResolver._decorator

    def record(self: ViewResolver, place: object, decorator: ast.expr) -> object:
        """식을 적고 원래 판정을 부른다."""
        reads.append(ast.unparse(decorator))
        return original(self, place, decorator)  # type: ignore[arg-type]

    monkeypatch.setattr(ViewResolver, "_decorator", record)
    return reads


@pytest.mark.parametrize("starred", [False, True])
def test_nested_decorator_lists_are_folded_once(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch, starred: bool
) -> None:
    """폭 10, 깊이 12로 겹친 목록(펼치면 10¹²개)도 적힌 장식자 하나만 읽고, 깊은 곳의 제한을 잃지 않는다."""
    reads = counted_decorators(monkeypatch)
    guards = nested_guards(12, 10)
    if starred:
        guards = guards.replace("= [g", "= [*g").replace(", g", ", *g")
    views = guards + '@method_decorator(g12, name="dispatch")\nclass V(View):\n' + BOTH
    assert view_methods(make_project, views) == ({"POST"}, False)
    assert reads == ["require_POST"]


def test_long_alias_chain_keeps_the_restriction(make_project: MakeProject) -> None:
    """별칭 사슬이 길어도(예전 깊이 상한 8) 제한을 조용히 잃지 않는다."""
    chain = "a0 = require_POST\n" + "".join(f"a{index} = a{index - 1}\n" for index in range(1, 40))
    views = chain + '\n\n@method_decorator(a39, name="dispatch")\nclass V(View):\n' + BOTH
    assert view_methods(make_project, views) == ({"POST"}, False)


@pytest.mark.parametrize("guards", ["a = [b]\nb = [a]\n", "a = [*load()]\n"], ids=["cycle", "unknown-star"])
def test_unreadable_decorator_list_is_reported(make_project: MakeProject, guards: str) -> None:
    """서로를 담은 목록이나 모르는 목록을 풀어 넣은 목록은 끝나고, 불확실로 남는다."""
    views = guards + '\n\n@method_decorator(a, name="dispatch")\nclass V(View):\n' + BOTH
    assert view_methods(make_project, views) == ({"GET", "POST"}, True)


def test_shared_decorator_list_is_read_once_for_all_views(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    """항목 N개인 목록을 뷰 N개가 함께 써도 항목마다 한 번만 읽는다(N²이던 회귀)."""
    reads = counted_decorators(monkeypatch)
    count = 60
    views = f"guards = [{', '.join(['csrf_exempt'] * count)}, require_POST]\n\n\n" + "".join(
        f'@method_decorator(guards, name="dispatch")\nclass V{index}(View):\n{BOTH}\n\n' for index in range(count)
    )
    calls = ", ".join(f'path("v{index}/", V{index}.as_view())' for index in range(1, count))
    # `view_methods`가 만드는 `path("v/", …)` 뒤에 나머지 뷰를 이어 단다.
    methods, uncertain = view_methods(make_project, views, f"V0.as_view()), {calls}, path('last/', V0.as_view()")
    assert (methods, uncertain) == ({"POST"}, False)
    assert len(reads) == count + 1


# ------------------------------------------------------------------ O-L-1: 물려받은 본문을 뷰마다 다시 훑는 비용


def test_inherited_body_is_scanned_once(make_project: MakeProject, monkeypatch: pytest.MonkeyPatch) -> None:
    """뷰 N개가 물려받은 기반 클래스의 본문을 클래스마다 한 번만 훑는다."""
    scanned: list[str] = []
    original = classes._read_body

    def record(node: ast.ClassDef) -> classes.BodyFacts:
        """훑은 클래스 이름을 적는다."""
        scanned.append(node.name)
        return original(node)

    monkeypatch.setattr(classes, "_read_body", record)
    views = "class B(View):\n" + BOTH + "\n\n" + "".join(f"class V{index}(B): pass\n" for index in range(40))
    calls = ", ".join(f'path("v{index}/", V{index}.as_view())' for index in range(1, 40))
    methods, uncertain = view_methods(make_project, views, f"V0.as_view()), {calls}, path('last/', V0.as_view()")
    assert (methods, uncertain) == ({"GET", "POST"}, False)
    assert scanned.count("B") == 1
    assert len(scanned) == len(set(scanned))


# ------------------------------------------------------------------ A-M-02: HEAD만 허용하는 바깥 제한


@pytest.mark.parametrize(
    ("views", "view", "expected"),
    [
        ('only = require_http_methods(["HEAD"])', "only(V.as_view())", {"HEAD"}),
        ("", 'require_http_methods(["HEAD"])(V.as_view())', {"HEAD"}),
        ('only = require_http_methods(["HEAD", "POST"])', "only(V.as_view())", {"HEAD", "POST"}),
        ('only = require_http_methods(["HEAD"])', "only(f)", {"HEAD"}),
        ('only = require_http_methods(["HEAD"])', "only(require_http_methods(['GET', 'HEAD'])(g))", {"HEAD"}),
        ('only = require_http_methods(["HEAD"])', "only(require_GET(g))", set()),
        ('only = require_http_methods(["GET", "HEAD"])', "only(V.as_view())", {"GET"}),
        ('only = require_http_methods(["POST"])', "only(V.as_view())", {"POST"}),
        ("", "V.as_view()", {"GET", "POST"}),
    ],
    ids=["alias", "direct", "head-post", "function", "nested", "never", "get-head", "post", "bare"],
)
def test_outer_restriction_applies_before_head_is_folded(
    make_project: MakeProject, views: str, view: str, expected: set[object]
) -> None:
    """HEAD를 GET으로 줄이는 일은 바깥 제한을 모두 적용한 뒤에 한다."""
    source = (
        f"{views}\n\n\nclass V(View):\n{BOTH}\n\n@require_http_methods(['GET', 'HEAD'])\ndef f(r): return ok()\n\n\n"
        "def g(r): return ok()\n"
    )
    assert view_methods(make_project, source, view) == (expected, False)


def test_head_only_route_keeps_the_get_handler_id(make_project: MakeProject) -> None:
    """HEAD만 남은 경로의 핸들러는 실제로 부르는 `get`이다."""
    project = make_project(
        {
            "v.py": """
                from django.views import View
                from django.views.decorators.http import require_http_methods

                class V(View):
                    def get(self, r): ...

                view = require_http_methods(["HEAD"])(V.as_view())
            """
        }
    )
    symbols = SymbolTable(Project.open(project))
    index = symbols.index("v.py")
    assert index is not None
    resolution = ViewResolver(symbols, Evaluator(symbols)).resolve("v.py", index.values["view"])
    assert [(handler.method, handler.usr) for handler in resolution.handlers] == [("HEAD", "v.py#V.get")]


# ------------------------------------------------------------------ A-H-04·A-M-01: SQLAlchemy 관계 대상

#: 관계 대상을 고르는 네 모델이다. `{head}`는 모듈 맨 앞, `{module}`·`{body}`는 관계 앞의 모듈·클래스 문장이다.
MODELS = """{head}
from sqlalchemy import Column, ForeignKey, Integer, Table
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    uid: Mapped[int] = mapped_column(ForeignKey("users.id"))


class Other(Base):
    __tablename__ = "others"
    id: Mapped[int] = mapped_column(primary_key=True)
    uid: Mapped[int] = mapped_column(ForeignKey("users.id"))


links = Table(
    "links", Base.metadata, Column("u", ForeignKey("users.id")), Column("o", ForeignKey("others.id"))
)
{module}


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
{body}
    posts: {annotation} = relationship({arguments})


def use():
    return User.posts
"""

#: (모듈 문장, 클래스 본문 문장, 주석, 관계 인자, 정적 테이블, dynamic 사실 수)다.
LIST = 'Mapped[list["Post"]]'
RELATIONSHIPS = {
    "spread-variable": ('opts = {"argument": "Other"}', "", LIST, "**opts", {"others"}, 0),
    "spread-literal": ("", "", LIST, '**{"argument": "Other"}', {"others"}, 0),
    "spread-class": ('opts = {"argument": Other, "lazy": "select"}', "", LIST, "**opts", {"others"}, 0),
    "spread-lambda": ('opts = {"argument": lambda: Other}', "", LIST, "**opts", {"others"}, 0),
    "spread-secondary": (
        'opts = {"argument": "Other", "secondary": links}',
        "",
        LIST,
        "**opts",
        {"others", "links"},
        0,
    ),
    "explicit": ("", "", LIST, '"Other"', {"others"}, 0),
    "spread-other-keys": ('opts = {"lazy": "select"}', "", LIST, "**opts", {"posts"}, 0),
    "spread-with-explicit": ('opts = {"lazy": "select"}', "", LIST, '"Other", **opts', {"others"}, 0),
    "spread-unknown": ("opts = dict(argument='Other')", "", LIST, "**opts", set(), 1),
    "spread-mutated": ('opts = {}\nopts["argument"] = "Other"', "", LIST, "**opts", set(), 1),
    "spread-class-local": ("", '    opts = {"argument": "Other"}', LIST, "**opts", set(), 1),
    "forward-string": ("", "    Post = Other", LIST, "", {"posts"}, 0),
    "forward-whole-string": ("", "    Post = Other", '"Mapped[list[Post]]"', "", {"posts"}, 0),
    "forward-single": ("", "    Post = Other", 'Mapped["Post"]', "uselist=False", {"posts"}, 0),
    "local-argument": ("", "    Target = Other", LIST, "Target", {"others"}, 0),
    "string-argument": ("", "    Post = Other", LIST, '"Post"', {"posts"}, 0),
}  # fmt: skip


def relationship_use(make_project: MakeProject, source: str) -> tuple[set[object], int]:
    """`use` 함수의 정적 테이블과 dynamic 사실 수를 돌려준다.

    Args:
        make_project: 합성 프로젝트 도우미.
        source: 모델 모듈.

    Returns:
        (정적 channel, dynamic 사실 수).
    """
    facts = schema_document(make_project({"models.py": source}))["facts"]
    assert isinstance(facts, list)
    used = [fact for fact in facts if fact.get("symbol", {}).get("usr") == "models.py#use"]
    return {fact["channel"] for fact in used if not fact["dynamic"]}, sum(bool(fact["dynamic"]) for fact in used)


@pytest.mark.parametrize("head", ["", '"""설명."""\nfrom __future__ import annotations'], ids=["eager", "future"])
@pytest.mark.parametrize("name", RELATIONSHIPS)
def test_relationship_target_follows_sqlalchemy(make_project: MakeProject, name: str, head: str) -> None:
    """`**사전`의 `argument`가 주석보다 앞서고, 문자열 전방 참조는 클래스 본문의 별칭을 보지 않는다."""
    module, body, annotation, arguments, tables, dynamic = RELATIONSHIPS[name]
    if head and annotation.startswith('"'):
        pytest.skip("SQLAlchemy 2.0은 두 번 문자열이 된 주석을 거부한다")
    source = MODELS.format(head=head, module=module, body=body, annotation=annotation, arguments=arguments)
    assert relationship_use(make_project, source) == (tables, dynamic)


def test_postponed_annotation_name_is_a_forward_reference(make_project: MakeProject) -> None:
    """`from __future__ import annotations`의 맨 이름도 문자열이라 클래스 본문의 별칭을 보지 않는다."""
    parts = {"module": "", "body": "    Post = Other", "annotation": "Mapped[list[Post]]", "arguments": ""}
    postponed = MODELS.format(head="from __future__ import annotations", **parts)
    assert relationship_use(make_project, postponed) == ({"posts"}, 0)
    assert relationship_use(make_project, MODELS.format(head="", **parts)) == ({"others"}, 0)


# ------------------------------------------------------------------ A-M-04: SQLite 바인딩과 달러 인용

#: 양쪽 구분자가 독립된 바인딩으로도 읽히는 SQL이다.
BINDING = "SELECT $p$ FROM orders WHERE id = $p$"


def executed(make_project: MakeProject, imports: str, sql: str) -> tuple[list[object], int]:
    """`c.execute(<sql>)`를 부르는 모듈의 정적 테이블과 dynamic 사실 수를 돌려준다.

    Args:
        make_project: 합성 프로젝트 도우미.
        imports: import 문.
        sql: 인자 식 소스.

    Returns:
        (정적 channel 목록, dynamic 사실 수).
    """
    source = f"{imports}\n\n\ndef run(c, year, p):\n    c.execute({sql}, p)\n"
    facts = schema_document(make_project({"app.py": source}))["facts"]
    assert isinstance(facts, list)
    return [fact["channel"] for fact in facts if not fact["dynamic"]], sum(bool(fact["dynamic"]) for fact in facts)


def test_dollar_text_follows_the_imported_driver(make_project: MakeProject) -> None:
    """SQLite에서는 `$p$`가 바인딩이고 PostgreSQL에서는 문자열이다. 방언을 모르면 숨은 관계를 센다."""
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE orders (id)")
    connection.execute("INSERT INTO orders VALUES (33)")
    assert connection.execute(BINDING, {"p$": 33}).fetchall() == [(33,)]
    connection.close()
    assert executed(make_project, "import sqlite3", repr(BINDING)) == (["orders"], 0)
    assert executed(make_project, "import aiosqlite", repr(BINDING)) == (["orders"], 0)
    assert executed(make_project, "import psycopg", repr(BINDING + " FROM t")) == (["t"], 0)
    for unknown in ("import sqlite3, psycopg", "import sqlite3, sqlalchemy", "import pyodbc"):
        assert executed(make_project, unknown, repr(BINDING)) == ([], 1)


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ("SELECT $$it's FROM no$$ FROM t", (["t"], 0)),
        ("SELECT $a$FROM no$a$ FROM t", (["t"], 0)),
        ("SELECT $$ plain $$ FROM t", (["t"], 0)),
        ("CREATE FUNCTION f() RETURNS int AS $$ SELECT 1 FROM a $$ LANGUAGE sql", (["a"], 0)),
        ("SELECT $1 FROM t WHERE x = $2", (["t"], 0)),
        ("SELECT $$ FROM no $$ FROM t", (["t"], 1)),
    ],
    ids=["attached", "attached-tag", "no-relation", "code", "numbered", "ambiguous"],
)
def test_unknown_dialect_counts_only_ambiguous_dollar_text(sql: str, expected: tuple[list[str], int]) -> None:
    """방언을 몰라도 바인딩으로 읽을 수 없거나 관계가 달라지지 않는 달러 인용은 미해석으로 세지 않는다."""
    result = sql_relations(sql, dollar_strings=None)
    assert ([relation.name for relation in result.relations], result.unresolved) == expected


# ------------------------------------------------------------------ A-M-05: 소문자 SQL의 누락 표시


@pytest.mark.parametrize(
    ("expression", "skipped"),
    [
        ('f"select * from orders_{year}"', 1),
        ('f"select * from {year}"', 1),
        ('"select * from orders"', 1),
        ('"select an option below"', 0),
        ('"orders of the day"', 0),
    ],
)
def test_lowercase_sql_with_an_unresolved_relation_is_reported(
    make_project: MakeProject, expression: str, skipped: int
) -> None:
    """읽지 않은 소문자 SQL의 관계가 미해석이어도 누락을 남기고, 관계가 없는 산문은 세지 않는다."""
    document = schema_document(make_project({"app.py": f"def query(year):\n    return {expression}\n"}))
    assert document["facts"] == []
    assert len(limitations(document, "skipped-sql-literals:")) == skipped


# ------------------------------------------------------------------ A-M-06: 동적 이름 뒤의 테이블 목록


@pytest.mark.parametrize(
    ("sql", "expected"),
    [
        ('SELECT * FROM "orders_{}", customers', (["customers"], 1)),
        ('SELECT * FROM "orders_{}" o, customers c, items', (["customers", "items"], 1)),
        ('SELECT * FROM "orders_{}" AS o, customers', (["customers"], 1)),
        ('SELECT * FROM a, "s_{}".orders, customers', (["a", "customers"], 1)),
        ('SELECT * FROM "a_{}", "b_{}", customers', (["customers"], 2)),
        ('INSERT INTO "orders_{}" (id, customers) VALUES (1, 2)', ([], 1)),
        # 이름이 어디서 끝나는지 모르면 목록을 더 읽지 않는다(0.4.0과 같다).
        ('SELECT * FROM "orders"{}, customers', ([], 1)),
        ("SELECT * FROM orders_{}, customers", ([], 1)),
        ('SELECT * FROM "orders", customers', (["orders", "customers"], 0)),
    ],
)
def test_list_continues_after_a_quoted_dynamic_name(sql: str, expected: tuple[list[str], int]) -> None:
    """인용 부호 안만 빈 이름은 끝이 분명하므로 뒤의 정적 테이블을 계속 읽는다."""
    assert relations(sql) == expected


def test_static_table_after_a_dynamic_name_reaches_the_document(make_project: MakeProject) -> None:
    """f-string의 인용된 동적 이름과 뒤의 정적 테이블이 모두 문서에 남는다."""
    sql = "f'SELECT * FROM \"orders_{year}\", customers'"
    assert executed(make_project, "import sqlite3", sql) == (["customers"], 1)
