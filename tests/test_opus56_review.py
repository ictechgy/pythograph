"""Opus 5.6 리뷰(2026-12-28) 회귀: H-1~H-3, M-1~M-5.

흔한 관용구가 한계 없이 거짓 사실을 내거나 사실을 빠뜨리던 사례와, 바뀌면 안 되는 대조 사례를 함께 고정한다. Django
사례의 기대 동사는 Django 5.2 테스트 클라이언트, SQLAlchemy 사례의 기대 테이블은 SQLAlchemy 2가 만든 SQL과 맞췄다.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path

import pytest

from pythograph.persistence.scope import _in_body
from pythograph.persistence.sql import sql_relations
from pythograph.routes.flask.extract import _Moment, _Object
from pythograph.source.evaluate import UNKNOWN
from tests.conftest import relation_rows, routes_document, schema_document
from tests.test_graph_redefinition import direct_edges, direct_reasons, graph_for

#: 합성 프로젝트 도우미 타입이다.
MakeProject = Callable[[dict[str, str]], Path]


def relations(sql: str, strict: bool = False) -> tuple[list[str], int]:
    """관계 이름 목록과 미해석 수를 돌려준다.

    Args:
        sql: SQL 텍스트.
        strict: 대문자 게이트 여부.

    Returns:
        (이름 목록, 미해석 수).
    """
    result = sql_relations(sql, strict)
    return [relation.name for relation in result.relations], result.unresolved


def limitations(document: dict[str, object], prefix: str) -> list[str]:
    """접두사가 같은 한계 문구를 돌려준다.

    Args:
        document: 교환 문서.
        prefix: 한계 접두사.

    Returns:
        문구 목록.
    """
    texts = document["limitations"]
    assert isinstance(texts, list)
    return [str(text) for text in texts if str(text).startswith(prefix)]


# ------------------------------------------------------------------ H-1: 플레이스홀더가 붙은 테이블 이름


def sql_facts(make_project: MakeProject, expression: str) -> tuple[set[object], set[object]]:
    """`text(<식>)`을 실행하는 모듈의 정적·dynamic channel을 돌려준다.

    Args:
        make_project: 합성 프로젝트 도우미.
        expression: `text()`의 인자.

    Returns:
        (정적 channel, dynamic channel).
    """
    source = f"from sqlalchemy import text\n\n\ndef run(s, year, table, x):\n    s.execute(text({expression}))\n"
    facts = schema_document(make_project({"app.py": source}))["facts"]
    assert isinstance(facts, list)
    return (
        {fact["channel"] for fact in facts if not fact["dynamic"]},
        {fact["channel"] for fact in facts if fact["dynamic"]},
    )


@pytest.mark.parametrize(
    "expression",
    [
        'f"SELECT * FROM orders_{year}"',
        '"SELECT * FROM orders_%s" % year',
        '"SELECT * FROM orders_" + year',
        '"SELECT * FROM orders_{}".format(year)',
        '"SELECT * FROM orders_{y}".format(y=year)',
        'f"SELECT * FROM sales.{table}"',
        "f'SELECT * FROM \"orders_{year}\"'",
        "'SELECT * FROM \"orders_%s\"' % year",
        "f'SELECT * FROM `orders_{year}`'",
        "f'SELECT * FROM \"sales\".{table}'",
        'f"DELETE FROM a_{x}_b WHERE id = 1"',
        'f"SELECT * FROM {x}_orders"',
        'f"INSERT INTO orders_{year} (id) VALUES (1)"',
        'f"UPDATE orders_{year} SET id = 1"',
    ],
)
def test_name_touching_a_placeholder_is_dynamic(make_project: MakeProject, expression: str) -> None:
    """이름의 일부가 비었으면 앞부분을 테이블로 확정하지 않고 dynamic 사실 하나로 낸다."""
    static, dynamic = sql_facts(make_project, expression)
    assert static == set()
    assert len(dynamic) == 1


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ('f"SELECT * FROM orders WHERE year = {year}"', "orders"),
        ('f"SELECT * FROM orders {x}"', "orders"),
        ('"SELECT * FROM orders WHERE year = %s" % year', "orders"),
        ('"SELECT * FROM orders WHERE id=:id"', "orders"),
        ('f"SELECT * FROM sales.orders o WHERE o.y = {year}"', "sales.orders"),
        ("'SELECT * FROM \"order items\"'", "order items"),
    ],
)
def test_placeholder_away_from_the_name_keeps_the_table(
    make_project: MakeProject, expression: str, expected: str
) -> None:
    """이름과 떨어진 플레이스홀더는 이름을 바꾸지 않는다."""
    assert sql_facts(make_project, expression) == ({expected}, set())


# ------------------------------------------------------------------ M-2: 읽지 않는 관계 자리


@pytest.mark.parametrize("strict", [False, True], ids=["plain", "strict"])
@pytest.mark.parametrize(
    ("sql", "names"),
    [
        ("DELETE FROM t3 USING t4 WHERE t3.id = t4.id", ["t3"]),
        ("MERGE INTO t7 USING t8 ON a = b WHEN MATCHED THEN UPDATE SET x = 1, y = 2", ["t7"]),
        ("WITH c AS (SELECT 1) DELETE FROM t3 USING t4", ["t3"]),
        ("SELECT * FROM (t18 JOIN t19 USING (id))", ["t19"]),
        ("SELECT * FROM ((t1 JOIN t2 USING (id)) JOIN t3 USING (id))", ["t2", "t3"]),
        ("SELECT * FROM ({} JOIN t2 USING (id))", ["t2"]),
        ("SELECT * FROM t1 a JOIN t2 b ON a.x = b.x, t3", ["t1", "t2"]),
        ("SELECT * FROM t1 a JOIN t2 b ON a.x = b.x, LATERAL t3", ["t1", "t2"]),
        ("SELECT * FROM t1 STRAIGHT_JOIN t2", ["t1"]),
        ("COPY t15 FROM STDIN", []),
        ("COPY t15 (a, b) FROM STDIN WITH (FORMAT csv)", []),
        ("COPY t15 TO STDOUT", []),
    ],
)
def test_unread_relation_positions_are_counted(sql: str, names: list[str], strict: bool) -> None:
    """공유 벡터가 이름을 정하지 않은 관계 자리는 미해석 하나로 남기고 거짓 이름을 내지 않는다."""
    assert relations(sql, strict) == (names, 1)


@pytest.mark.parametrize(
    ("sql", "names"),
    [
        # 하위 질의와 CTE는 잃는 이름이 없다.
        ("MERGE INTO t7 USING (SELECT * FROM t8) s ON a = b", ["t7", "t8"]),
        ("WITH s AS (SELECT * FROM q) MERGE INTO t7 USING s ON a = b", ["q", "t7"]),
        ("SELECT * FROM t1 JOIN t2 ON a = b, (SELECT * FROM t3) x", ["t1", "t2", "t3"]),
        ("SELECT * FROM (SELECT * FROM a) x JOIN (SELECT * FROM b) y ON true", ["a", "b"]),
        ("COPY (SELECT * FROM t) TO STDOUT", ["t"]),
        # 관계 자리가 아닌 USING·쉼표·STRAIGHT_JOIN이다.
        ("SELECT * FROM t1 JOIN t2 USING (id) WHERE x IN (1, 2) ORDER BY a, b", ["t1", "t2"]),
        ("SELECT * FROM t1 JOIN t2 ON f(a, b) = 1 GROUP BY a, b", ["t1", "t2"]),
        ("SELECT * FROM t1 JOIN t2, t3", ["t1", "t2", "t3"]),
        ("UPDATE t1 JOIN t2 ON a = b SET x = 1, y = 2", ["t1", "t2"]),
        ("CREATE INDEX i ON t USING btree (x)", ["t"]),
        ("CREATE POLICY p ON t FOR DELETE USING (owner = me)", ["t"]),
        ("ALTER TABLE t ALTER COLUMN c TYPE int USING c::int", ["t"]),
        ("SELECT CONVERT(x USING utf8) FROM t", ["t"]),
        ("SELECT STRAIGHT_JOIN a, b FROM t1", ["t1"]),
    ],
)
def test_positions_without_a_lost_name_are_not_counted(sql: str, names: list[str]) -> None:
    """잃는 이름이 없는 비슷한 모양은 미해석으로 세지 않는다."""
    assert relations(sql) == (names, 0)


def test_dollar_quoted_text_is_a_literal_unless_it_is_code() -> None:
    """달러 인용 문자열의 FROM은 관계가 아니고, 함수·DO 본문의 관계는 계속 읽는다."""
    assert relations("SELECT $$ FROM no $$ FROM t1") == (["t1"], 0)
    assert relations("SELECT $a$ FROM no $$ $a$ FROM t1") == (["t1"], 0)
    body = "CREATE FUNCTION f() RETURNS int LANGUAGE sql AS $$SELECT 1 FROM a$$; SELECT * FROM b"
    assert relations(body) == (["a", "b"], 0)
    assert relations("DO $x$ BEGIN DELETE FROM a; END $x$; SELECT $$ FROM no $$ FROM b") == (["a", "b"], 0)
    assert relations("SELECT $1 FROM t WHERE x = $2") == (["t"], 0)
    assert relations("SELECT $$ unclosed FROM t") == (["t"], 0)


# ------------------------------------------------------------------ H-2: 주석에서 읽는 SQLAlchemy 관계 대상

#: `{annotation}`을 관계 주석으로 가진 모델과 그 관계를 쓰는 함수다.
RELATIONSHIP = """
from __future__ import annotations
from typing import Dict, List, Optional, Union
from sqlalchemy import ForeignKey, select
from sqlalchemy.orm import DeclarativeBase, DynamicMapped, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    posts{annotation} = relationship({arguments})


class Admin(User):
    pass


class Post(Base):
    __tablename__ = "posts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class Other(Base):
    __tablename__ = "others"
    id: Mapped[int] = mapped_column(primary_key=True)


def use(s):
    return {owner}.posts
"""


def relationship_facts(
    make_project: MakeProject, annotation: str, arguments: str = "", owner: str = "User"
) -> tuple[set[object], int]:
    """`use` 함수의 정적 테이블과 dynamic 사실 수를 돌려준다.

    Args:
        make_project: 합성 프로젝트 도우미.
        annotation: 관계 속성의 주석(콜론 포함, 없으면 빈 문자열).
        arguments: `relationship()` 인자.
        owner: 관계를 읽는 클래스.

    Returns:
        (정적 channel, dynamic 사실 수).
    """
    source = RELATIONSHIP.format(annotation=annotation, arguments=arguments, owner=owner)
    facts = schema_document(make_project({"models.py": source}))["facts"]
    assert isinstance(facts, list)
    used = [fact for fact in facts if str(fact.get("symbol", {}).get("usr", "")).endswith("#use")]
    return {fact["channel"] for fact in used if not fact["dynamic"]}, sum(bool(fact["dynamic"]) for fact in used)


@pytest.mark.parametrize(
    "annotation",
    [
        ': Mapped[list["Post"]]',
        ": Mapped[List[Post]]",
        ': Mapped[set["Post"]]',
        ': Mapped["Post"]',
        ': Mapped[Optional["Post"]]',
        ': Mapped["Post | None"]',
        ": Mapped[Post | None]",
        ": Mapped[Union[Post, None]]",
        ': Mapped[Dict[str, "Post"]]',
        ': "Mapped[list[Post]]"',
        ': DynamicMapped["Post"]',
    ],
)
def test_relationship_target_comes_from_the_annotation(make_project: MakeProject, annotation: str) -> None:
    """`relationship()`에 대상 인자가 없으면 `Mapped[…]` 주석의 클래스가 대상이다."""
    assert relationship_facts(make_project, annotation) == ({"posts"}, 0)
    assert relationship_facts(make_project, annotation, 'back_populates="user"') == ({"posts"}, 0)


def test_explicit_relationship_argument_wins_over_the_annotation(make_project: MakeProject) -> None:
    """대상 인자가 있으면 주석보다 앞선다(지금까지의 동작)."""
    assert relationship_facts(make_project, ': Mapped[list["Post"]]', '"Other"') == ({"others"}, 0)
    assert relationship_facts(make_project, "", '"Post"') == ({"posts"}, 0)


def test_inherited_relationship_keeps_its_target(make_project: MakeProject) -> None:
    """단일 테이블 상속 자식이 물려받은 관계도 같은 대상이다."""
    assert relationship_facts(make_project, ': Mapped[list["Post"]]', owner="Admin") == ({"posts"}, 0)


@pytest.mark.parametrize("annotation", ["", ': Mapped[list["Missing"]]', ': Mapped[Union["Post", "Other"]]'])
def test_unresolved_relationship_target_is_dynamic(make_project: MakeProject, annotation: str) -> None:
    """대상을 풀지 못한 관계를 쓰면 조용히 버리지 않고 dynamic 사실을 남긴다."""
    assert relationship_facts(make_project, annotation) == (set(), 1)


def test_type_checking_import_resolves_by_class_name(make_project: MakeProject) -> None:
    """`TYPE_CHECKING` 아래에서만 import한 대상도 SQLAlchemy 등록 이름으로 풀린다."""
    project = make_project(
        {
            "shop/__init__.py": "",
            "shop/base.py": "from sqlalchemy.orm import DeclarativeBase\n\n\nclass Base(DeclarativeBase): ...\n",
            "shop/post.py": """
                from sqlalchemy.orm import Mapped, mapped_column
                from shop.base import Base


                class Post(Base):
                    __tablename__ = "posts"
                    id: Mapped[int] = mapped_column(primary_key=True)
            """,
            "shop/user.py": """
                from __future__ import annotations
                from typing import TYPE_CHECKING
                from sqlalchemy.orm import Mapped, mapped_column, relationship
                from shop.base import Base

                if TYPE_CHECKING:
                    from shop.post import Post


                class User(Base):
                    __tablename__ = "users"
                    id: Mapped[int] = mapped_column(primary_key=True)
                    posts: Mapped[list[Post]] = relationship()


                def use():
                    return User.posts
            """,
        }
    )
    rows = {row for row in relation_rows(schema_document(project)) if "shop/user.py#use" in map(str, row)}
    assert any("posts" in row for row in rows)


# ------------------------------------------------------------------ H-3·M-3·M-4: Django 뷰의 동사

#: 뷰 모듈 머리다.
VIEW_HEAD = """from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

ok = lambda *a: HttpResponse("ok")
FLAG = True


def compose(*decorators):
    return lambda view: view


"""

#: GET·POST 핸들러 본문이다.
BOTH = "    def get(self, r): return ok()\n    def post(self, r): return ok()\n"


def view_methods(make_project: MakeProject, views: str, view: str = "V.as_view()") -> tuple[set[object], bool]:
    """`/v/`에 단 뷰의 동사와 동사를 확정하지 못했다는 한계가 있는지를 돌려준다.

    Args:
        make_project: 합성 프로젝트 도우미.
        views: 뷰 모듈 본문(머리 제외).
        view: `path()`의 뷰 식.

    Returns:
        (동사 집합, 한계 여부).
    """
    project = make_project(
        {
            "manage.py": 'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", "site_.settings")\n',
            "site_/__init__.py": "",
            "site_/settings.py": 'ROOT_URLCONF = "site_.urls"\n',
            "site_/views.py": VIEW_HEAD + views,
            "site_/urls.py": f"from django.urls import path\nfrom site_.views import *\n\n"
            f'urlpatterns = [path("v/", {view})]\n',
        }
    )
    document = routes_document(project)
    facts = document["facts"]
    assert isinstance(facts, list)
    return {fact["method"] for fact in facts}, bool(limitations(document, "route-coverage:"))


@pytest.mark.parametrize(
    ("views", "expected"),
    [
        ('@method_decorator(require_POST, name="dispatch")\nclass V(View):\n' + BOTH, {"POST"}),
        ('@method_decorator(require_POST, "dispatch")\nclass V(View):\n' + BOTH, {"POST"}),
        ('@method_decorator([csrf_exempt, require_GET], name="dispatch")\nclass V(View):\n' + BOTH, {"GET"}),
        (
            'guards = [csrf_exempt, require_POST]\n\n\n@method_decorator(guards, name="dispatch")\nclass V(View):\n'
            + BOTH,
            {"POST"},
        ),
        (
            'post_only = method_decorator(require_POST, name="dispatch")\n\n\n@post_only\nclass V(View):\n' + BOTH,
            {"POST"},
        ),
        (
            "class V(View):\n    @method_decorator(require_GET)\n    def dispatch(self, *a, **k):\n"
            "        return super().dispatch(*a, **k)\n" + BOTH,
            {"GET"},
        ),
        (
            '@method_decorator(require_POST, name="dispatch")\nclass B(View):\n    pass\n\n\nclass V(B):\n' + BOTH,
            {"POST"},
        ),
        (
            '@method_decorator(require_POST, name="dispatch")\nclass V(View):\n    def get(self, r): return ok()\n',
            set(),
        ),
        (
            '@method_decorator(require_http_methods(["HEAD", "POST"]), name="dispatch")\nclass V(View):\n' + BOTH,
            {"HEAD", "POST"},
        ),
    ],
    ids=["name", "positional", "list", "list-variable", "alias", "dispatch", "inherited", "nothing-left", "head"],
)
def test_dispatch_decorator_restricts_class_views(make_project: MakeProject, views: str, expected: set[object]) -> None:
    """`dispatch`에 단 동사 제한이 405로 막는 동사를 확정하지 않는다."""
    assert view_methods(make_project, views) == (expected, False)


@pytest.mark.parametrize(
    "views",
    [
        '@method_decorator(csrf_exempt, name="dispatch")\nclass V(View):\n' + BOTH,
        '@method_decorator(require_POST, name="post")\nclass V(View):\n' + BOTH,
        "class V(View):\n    @method_decorator(csrf_exempt)\n    def dispatch(self, *a, **k):\n"
        "        return super().dispatch(*a, **k)\n" + BOTH,
        '@method_decorator(require_POST, name="dispatch")\nclass B(View):\n    pass\n\n\nclass V(B):\n'
        "    def dispatch(self, r):\n        return View.dispatch(self, r)\n" + BOTH,
    ],
    ids=["unrelated", "other-method", "unrelated-on-dispatch", "overridden-without-super"],
)
def test_other_method_decorators_stay_transparent(make_project: MakeProject, views: str) -> None:
    """동사와 무관하거나 `dispatch`에 닿지 않는 장식자는 지금처럼 동사를 바꾸지 않는다."""
    assert view_methods(make_project, views) == ({"GET", "POST"}, False)


def test_unreadable_dispatch_restriction_is_reported(make_project: MakeProject) -> None:
    """제한 인자나 메서드 이름을 읽지 못하면 아는 동사를 내되 한계를 남긴다."""
    unread = '@method_decorator(require_http_methods(load()), name="dispatch")\nclass V(View):\n' + BOTH
    assert view_methods(make_project, unread) == ({"GET", "POST"}, True)
    unnamed = "@method_decorator(require_POST, name=load())\nclass V(View):\n" + BOTH
    assert view_methods(make_project, unnamed) == ({"GET", "POST"}, True)


def test_dispatch_decorator_restricts_viewsets(make_project: MakeProject) -> None:
    """DRF viewset의 `dispatch`에 단 제한도 연결한 동사에서 뺀다."""
    views = (
        "from rest_framework.viewsets import ViewSet\n\n\n"
        '@method_decorator(require_GET, name="dispatch")\nclass V(ViewSet):\n'
        "    def list(self, r): ...\n    def create(self, r): ...\n"
    )
    view = 'V.as_view({"get": "list", "post": "create"})'
    assert view_methods(make_project, views, view) == ({"GET"}, False)
    plain = views.replace("require_GET, name", "csrf_exempt, name")
    assert view_methods(make_project, plain, view) == ({"GET", "POST"}, False)


@pytest.mark.parametrize(
    "block",
    [
        "    if FLAG:\n        def post(self, r): return ok()\n",
        "    try:\n        import missing\n    except ImportError:\n        def post(self, r): return ok()\n",
        "    with open('x'):\n        post = ok\n",
    ],
    ids=["if", "try", "with"],
)
def test_handler_bound_in_a_block_is_reported(make_project: MakeProject, block: str) -> None:
    """클래스 본문 블록에서 묶은 핸들러는 확정하지 않되 조용히 빠뜨리지 않는다."""
    get = "class V(View):\n    def get(self, r): return ok()\n"
    assert view_methods(make_project, get + block) == ({"GET"}, True)


@pytest.mark.parametrize(
    "block",
    [
        "    if FLAG:\n        def helper(self): ...\n",
        "    if FLAG:\n        def get(self, r): return ok()\n",
        '    http_method_names = ["get"]\n    if FLAG:\n        def post(self, r): return ok()\n',
        "    def post(self, r): return ok()\n    del post\n",
        "    def helper(self):\n        post = 1\n        return post\n",
    ],
    ids=["other-name", "already-known", "not-allowed", "deleted", "method-local"],
)
def test_harmless_blocks_add_no_limitation(make_project: MakeProject, block: str) -> None:
    """핸들러 집합을 바꾸지 않는 블록은 한계를 만들지 않는다."""
    get = "class V(View):\n    def get(self, r): return ok()\n"
    assert view_methods(make_project, get + block) == ({"GET"}, False)


@pytest.mark.parametrize(
    ("alias", "decorator", "expected"),
    [
        ('only = require_http_methods(["POST"])', "only", ({"POST"}, False)),
        ("only = require_POST", "only", ({"POST"}, False)),
        ("first = require_POST\nonly = first", "only", ({"POST"}, False)),
        ("only = require_http_methods", 'only(["PUT"])', ({"PUT"}, False)),
        ("only = compose(require_POST, csrf_exempt)", "only", ({"ANY"}, True)),
        ("only = require_GET\nonly = require_POST", "only", ({"ANY"}, True)),
        # 제한 장식자가 없는 값은 지금처럼 투명하다.
        ("only = csrf_exempt", "only", ({"ANY"}, False)),
        ("only = compose(csrf_exempt)", "only", ({"ANY"}, False)),
    ],
)
def test_aliased_method_restriction_is_followed(
    make_project: MakeProject, alias: str, decorator: str, expected: tuple[set[object], bool]
) -> None:
    """모듈 변수에 담은 제한 장식자는 풀어서 읽고, 풀지 못하면 `ANY`를 확정된 것처럼 내지 않는다."""
    views = f"{alias}\n\n\n@{decorator}\ndef v(r): return ok()\n"
    assert view_methods(make_project, views, "v") == expected
    wrapped = f"{alias}\n\n\ndef v(r): return ok()\n"
    assert view_methods(make_project, wrapped, f"{decorator}(v)") == expected


# ------------------------------------------------------------------ M-5: 본문에서 다시 묶은 메서드

#: `{rebind}`를 `m` 정의 뒤에 둔 클래스다.
REBOUND = """
from functools import cache


def other():
    return "other"


class P:
    def m(self):
        return "m"

{rebind}

    def n(self):
        return self.m()
"""


def rebound_call(make_project: MakeProject, rebind: str) -> tuple[bool, dict[str, int]]:
    """`P.n → P.m` direct 간선이 있는지와 `P.n`의 미해석 이유를 돌려준다.

    Args:
        make_project: 합성 프로젝트 도우미.
        rebind: `m` 정의 뒤 클래스 본문 문장(들여쓰기 없이).

    Returns:
        (간선 여부, 이유별 수).
    """
    body = "\n".join("    " + line for line in rebind.splitlines())
    graph = graph_for(make_project, {"p.py": REBOUND.format(rebind=body)})
    return ("p.py#P.n", "p.py#P.m") in direct_edges(graph), direct_reasons(graph, "p.py#P.n")


@pytest.mark.parametrize(
    "rebind",
    [
        "m = staticmethod(other)",
        "del m",
        "from b import m",
        "if other:\n    m = other",
        "m, k = other, other",
        "for m in (other,):\n    pass",
        "m = other\nm = cache(m)",
    ],
)
def test_method_rebound_in_the_body_is_not_a_direct_target(make_project: MakeProject, rebind: str) -> None:
    """정의 뒤에 본문이 다시 묶거나 지운 메서드는 옛 정의로 잇지 않고 `dynamic-attribute`로 남긴다."""
    assert rebound_call(make_project, rebind) == (False, {"dynamic-attribute": 1})


@pytest.mark.parametrize(
    "rebind",
    [
        "m = cache(m)",
        "m = m",
        "m.note = other",
        "m: object",
        "k = [m for m in (1, 2)]",
        "k = lambda m: m",
        "m = other\ndef m(self): ...",
    ],
)
def test_method_still_bound_to_its_definition_stays_direct(make_project: MakeProject, rebind: str) -> None:
    """자기 자신을 감싼 대입, 이름을 묶지 않는 문장, 뒤에 다시 정의한 메서드는 `direct`를 지킨다."""
    assert rebound_call(make_project, rebind) == (True, {})


def test_rebound_constructor_is_not_a_direct_target(make_project: MakeProject) -> None:
    """다시 묶은 `__init__`도 옛 정의로 잇지 않는다."""
    source = (
        "def other(self): ...\n\n\nclass P:\n    def __init__(self): ...\n    __init__ = other\n\n\n"
        "def make():\n    P()\n"
    )
    graph = graph_for(make_project, {"p.py": source})
    assert ("p.py#make", "p.py#P.__init__") not in direct_edges(graph)
    assert direct_reasons(graph, "p.py#make") == {"dynamic-attribute": 1}


# ------------------------------------------------------------------ M-1: 폭이 넓은 입력의 비용


class _Unreadable(list[ast.stmt]):
    """훑으면 실패하는 본문이다."""

    def __iter__(self) -> object:  # type: ignore[override]
        """본문 순회를 막는다."""
        raise AssertionError("body scanned")


def test_body_membership_does_not_scan_the_body() -> None:
    """문장이 본문에 속하는지는 본문을 훑지 않고 정한다(문장 N개 함수에서 N² 비교가 들던 회귀)."""
    source = "@d\ndef f(a=x):\n    y\n    z\n\n\nclass C(B, k=v):\n    y\n\n\ng = lambda a=x: a\n"
    function, class_, assignment = ast.parse(source).body
    assert isinstance(function, ast.FunctionDef)
    assert isinstance(class_, ast.ClassDef)
    assert isinstance(assignment, ast.Assign)
    first, second = function.body
    function.body = _Unreadable(function.body)
    assert _in_body(function, first)
    assert _in_body(function, second)
    assert not _in_body(function, function.args)
    assert not _in_body(function, function.decorator_list[0])
    assert _in_body(class_, class_.body[0])
    assert not _in_body(class_, class_.bases[0])
    assert not _in_body(class_, class_.keywords[0])
    assert isinstance(assignment.value, ast.Lambda)
    assert _in_body(assignment.value, assignment.value.body)
    assert not _in_body(assignment.value, assignment.value.args)


class _CountingList(list[int]):
    """위치 읽기를 세고 순회를 막는 목록이다."""

    reads = 0

    def __getitem__(self, key: object) -> object:  # type: ignore[override]
        """읽기를 센다."""
        self.reads += 1
        return super().__getitem__(key)  # type: ignore[call-overload]

    def __iter__(self) -> object:  # type: ignore[override]
        """기록 순회를 막는다."""
        raise AssertionError("history scanned")


def test_url_map_setting_reads_history_in_logarithmic_steps() -> None:
    """설정 쓰기가 많아도 규칙마다 기록 전체를 훑지 않고, 등록 앞의 마지막 쓰기를 고른다."""
    site = ("app.py", "")
    app = _Object("app", ("app.py", "", "app"))
    for number in range(4096):
        app.write("strict_slashes", site, 2 * number + 1, number)
    sequences = _CountingList(app.history["strict_slashes"].sequences)
    app.history["strict_slashes"].sequences = sequences
    assert app.setting("strict_slashes", "default", _Moment(site, 0)) == "default"
    assert app.setting("strict_slashes", "default", _Moment(site, 2)) == 0
    assert app.setting("strict_slashes", "default", _Moment(site, 5001)) == 2499
    assert app.setting("strict_slashes", "default", _Moment(site, 9999)) == 4095
    assert sequences.reads <= 4 * 14
    assert app.setting("strict_slashes", "default", _Moment(("app.py", "f"), 9999)) is UNKNOWN
    app.write("strict_slashes", ("app.py", "f"), 10_000, True)
    app.write("strict_slashes", site, 10_001, True)
    assert app.setting("strict_slashes", "default", _Moment(site, 10_002)) is UNKNOWN
