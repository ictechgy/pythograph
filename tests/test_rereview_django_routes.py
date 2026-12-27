"""PR #38 1차 재검토 회귀(H04–H06, M04): Django·DRF가 실제로 받는 동사·경로만 사실로 낸다.

금지된 동사의 부재, `http_method_names`가 남긴 HEAD·OPTIONS, 목록 전체 교체와 include 뒤 변경, 라우터 `urls`의 첫
조회 기억, include 펼침 예산의 걸음 수를 합성 프로젝트로 고정한다.
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from pythograph.routes.django.extract import MAX_REPEATED_ENTRIES, _flatten, _FlattenBudget
from pythograph.routes.django.urlconf import Endpoint, Entry, Include, Piece
from pythograph.routes.model import Location
from tests.conftest import fact_rows, routes_document
from tests.test_review_django_routes import BASE, MakeProject, coverage, limitation_texts, rows

#: 여러 테스트가 쓰는 뷰 모듈이다.
VIEWS = """
    from django.views import View
    from rest_framework.viewsets import ViewSet

    def plain(request): ...

    class Notes(ViewSet):
        def list(self, request): ...
        def create(self, request): ...
"""


def methods(root: Path, channel: str) -> set[object]:
    """한 경로의 route-decl 동사 집합을 돌려준다.

    Args:
        root: 프로젝트 루트.
        channel: 경로 템플릿.

    Returns:
        동사 집합.
    """
    return {method for method, found in rows(root) if found == channel}


def undetermined(root: Path) -> list[object]:
    """동사를 확정하지 못했다는 한계의 범위 템플릿을 모은다.

    Args:
        root: 프로젝트 루트.

    Returns:
        템플릿 목록의 목록.
    """
    return [scope.get("templates") for text, scope in coverage(root) if "could not be determined" in text]


def urls(body: str) -> dict[str, str]:
    """URLconf 본문 하나로 합성 Django 프로젝트 파일을 만든다.

    Args:
        body: `site_pkg/urls.py` 본문.

    Returns:
        파일 사전.
    """
    return {**BASE, "site_pkg/views.py": VIEWS, "site_pkg/urls.py": body}


# ------------------------------------------------------------------ H04


def test_unreadable_method_names_never_leave_a_static_forbidden_verb(make_project: MakeProject) -> None:
    """`http_method_names`를 읽지 못하면 연결한 동사를 사실로 남기지 않고 `ANY`와 한계로 내린다(POST는 실제 405)."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from rest_framework.routers import SimpleRouter
                from site_pkg import views

                OPTIONS = {"http_method_names": ["get"]}
                router = SimpleRouter()
                router.register("mut", views.Mutated, basename="mut")
                router.register("ali", views.Aliased, basename="ali")
                urlpatterns = [
                    path("star/", views.Open.as_view({"get": "list", "post": "create"}, **OPTIONS)),
                    path("manual-mut/", views.Mutated.as_view({"get": "list", "post": "create"})),
                    path("manual-ali/", views.Aliased.as_view({"get": "list", "post": "create"})),
                    path("plain-ali/", views.PlainAliased.as_view()),
                    path("", include(router.urls)),
                ]
            """,
            "site_pkg/views.py": """
                from django.views import View
                from rest_framework.viewsets import ViewSet

                class Open(ViewSet):
                    def list(self, request): ...
                    def create(self, request): ...

                class Mutated(ViewSet):
                    http_method_names = ["get", "post"]
                    http_method_names.remove("post")

                    def list(self, request): ...
                    def create(self, request): ...

                class Aliased(ViewSet):
                    http_method_names = alias = ["get", "post"]
                    alias.remove("post")

                    def list(self, request): ...
                    def create(self, request): ...

                class PlainAliased(View):
                    http_method_names = alias = ["get", "post"]
                    alias.remove("post")

                    def get(self, request): ...
                    def post(self, request): ...
            """,
        }
    )
    unknown = undetermined(root)
    for channel in ("/star/", "/manual-mut/", "/manual-ali/", "/plain-ali/", "/mut/", "/ali/"):
        assert methods(root, channel) == {"ANY"}, channel
        assert [channel] in unknown, channel
    assert not any(method == "POST" for method, _ in rows(root))


def test_head_and_options_survive_a_list_without_get(make_project: MakeProject) -> None:
    """`http_method_names = ["head", "options"]`면 GET은 405이고 HEAD(암시적)와 사용자 OPTIONS만 받는다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from rest_framework.routers import SimpleRouter
                from site_pkg import views

                router = SimpleRouter()
                router.register("routed", views.HeadOptions, basename="routed")
                urlpatterns = [
                    path("manual/", views.HeadOptions.as_view({"get": "list", "head": "list"})),
                    path("implicit/", views.HeadOptions.as_view({"get": "list"})),
                    path("plain/", views.PlainHeadOptions.as_view()),
                    path("both/", views.Both.as_view({"get": "list"})),
                    path("plain-both/", views.PlainBoth.as_view()),
                    path("", include(router.urls)),
                ]
            """,
            "site_pkg/views.py": """
                from django.views import View
                from rest_framework.viewsets import ViewSet

                class HeadOptions(ViewSet):
                    http_method_names = ["head", "options"]

                    def list(self, request): ...
                    def options(self, request, *args, **kwargs): ...

                class PlainHeadOptions(View):
                    http_method_names = ["head", "options"]

                    def get(self, request): ...
                    def options(self, request, *args, **kwargs): ...

                class Both(ViewSet):
                    http_method_names = ["get", "head", "options"]

                    def list(self, request): ...

                class PlainBoth(View):
                    http_method_names = ["get", "head", "options"]

                    def get(self, request): ...
            """,
        }
    )
    for channel in ("/manual/", "/implicit/", "/plain/", "/routed/"):
        assert methods(root, channel) == {"HEAD", "OPTIONS"}, channel
    # GET이 남으면 HEAD는 GET으로 줄이고, 프레임워크가 주는 자동 OPTIONS는 내지 않는다.
    assert methods(root, "/both/") == {"GET"}
    assert methods(root, "/plain-both/") == {"GET"}
    assert undetermined(root) == []
    handlers = {(row[0], row[3]) for row in _fact_rows(root) if row[1] == "/plain/"}
    assert handlers == {
        ("HEAD", "site_pkg/views.py#PlainHeadOptions.get"),
        ("OPTIONS", "site_pkg/views.py#PlainHeadOptions.options"),
    }


def _fact_rows(root: Path) -> set[tuple[object, object, object, object]]:
    """route-decl을 (method, channel, dynamic, usr) 집합으로 돌려준다.

    Args:
        root: 프로젝트 루트.

    Returns:
        사실 요약 집합.
    """
    return fact_rows(routes_document(root))


# ------------------------------------------------------------------ H05


def test_full_slice_assignment_replaces_the_list(make_project: MakeProject) -> None:
    """`urlpatterns[:] = [...]`는 목록 내용을 통째로 바꾼다. 사라진 `/old/`를 사실로 남기지 않는다."""
    root = make_project(
        urls(
            """
            from django.urls import path
            from site_pkg.views import plain

            urlpatterns = [path("old/", plain)]
            alias = urlpatterns
            urlpatterns[:] = [path("new/", plain)]
            alias.append(path("more/", plain))
            """
        )
    )
    assert {channel for _, channel in rows(root)} == {"/new/", "/more/"}
    assert limitation_texts(root) == []


def test_conditional_or_unresolved_removal_retracts_earlier_facts(make_project: MakeProject) -> None:
    """조건부 전체 교체·모르는 자리의 삭제·`remove`는 기존 경로를 조건부 한계로 내린다(정적 사실로 남기지 않는다)."""
    root = make_project(
        {
            **urls(
                """
                from django.urls import include, path
                from site_pkg.views import plain
                from site_pkg import cut, swapped

                urlpatterns = [path("cut/", include(cut)), path("swapped/", include(swapped))]
                """
            ),
            "site_pkg/swapped.py": """
                from django.urls import path
                from site_pkg.views import plain

                urlpatterns = [path("old/", plain)]
                if plain:
                    urlpatterns[:] = [path("new/", plain)]
            """,
            "site_pkg/cut.py": """
                from django.urls import path
                from site_pkg.views import plain

                KEEP = 1
                first = path("first/", plain)
                urlpatterns = [first, path("second/", plain), path("third/", plain)]
                del urlpatterns[KEEP + len("x") :]
                urlpatterns.remove(first)
            """,
        }
    )
    assert rows(root) == set()
    conditional = sorted(
        str(scope.get("templates")) for text, scope in coverage(root) if "registered under a condition" in text
    )
    assert conditional == sorted(
        str([channel]) for channel in ("/cut/first/", "/cut/second/", "/cut/third/", "/swapped/old/", "/swapped/new/")
    )


def test_pop_removes_exactly_the_tail(make_project: MakeProject) -> None:
    """인자 없는 `pop()`은 마지막 원소만 뺀다. 꼬리가 조건부면 그 앞의 무조건 패턴까지만 조건부로 내린다."""
    root = make_project(
        urls(
            """
            from django.urls import path
            from site_pkg.views import plain

            exact = [path("a/", plain), path("b/", plain)]
            exact.pop()
            exact.pop(0)
            exact.append(path("c/", plain))
            tail = [path("d/", plain), path("e/", plain)]
            if plain:
                tail.append(path("f/", plain))
            tail.pop()
            urlpatterns = exact + tail
            """
        )
    )
    assert {channel for _, channel in rows(root)} == {"/c/", "/d/"}
    conditional = [scope.get("templates") for text, scope in coverage(root) if "registered under a condition" in text]
    assert sorted(map(str, conditional)) == ["['/e/']", "['/f/']"]


def test_included_list_is_read_after_the_module_finishes(make_project: MakeProject) -> None:
    """`include(children)`는 목록 객체를 물고 있다. 뒤의 `insert`·`clear`·전체 교체가 include 아래 경로를 바꾼다."""
    root = make_project(
        urls(
            """
            from django.urls import include, path
            from site_pkg.views import plain

            children = []
            emptied = [path("gone/", plain)]
            replaced = [path("old/", plain)]
            named = [path("n/", plain)]
            urlpatterns = [
                path("api/", include(children)),
                path("emptied/", include(emptied)),
                path("replaced/", include((replaced, "app"))),
                path("named/", (named, "app", "ns")),
            ]
            children.insert(0, path("x/", plain))
            children.append(path("y/", plain))
            emptied.clear()
            replaced[:] = [path("new/", plain)]
            named.extend([path("m/", plain)])
            """
        )
    )
    assert {channel for _, channel in rows(root)} == {
        "/api/x/",
        "/api/y/",
        "/replaced/new/",
        "/named/n/",
        "/named/m/",
    }
    assert limitation_texts(root) == []


def test_suffix_clone_of_a_late_changed_include_keeps_a_limitation(make_project: MakeProject) -> None:
    """`format_suffix_patterns`가 복제한 include는 다시 만들 수 없다. 뒤에 바뀐 목록은 모듈 범위 한계로 남긴다."""
    root = make_project(
        urls(
            """
            from django.urls import include, path
            from rest_framework.urlpatterns import format_suffix_patterns
            from site_pkg.views import plain

            children = []
            urlpatterns = format_suffix_patterns([path("api/", include(children))])
            children.append(path("x/", plain))
            """
        )
    )
    assert any("changed after they were passed to include()" in text for text in limitation_texts(root))


# ------------------------------------------------------------------ H06


def test_router_urls_are_remembered_until_the_next_register(make_project: MakeProject) -> None:
    """`BaseRouter.urls`는 처음 읽은 결과를 기억한다. 뒤의 속성 대입은 `register` 전까지 보이지 않는다."""
    root = make_project(
        urls(
            """
            from django.urls import include, path
            from rest_framework.routers import SimpleRouter
            from site_pkg.views import Notes

            kept = SimpleRouter()
            kept.register("x", Notes, basename="x")
            first = kept.urls
            kept.trailing_slash = ""

            renewed = SimpleRouter()
            renewed.register("y", Notes, basename="y")
            before = renewed.urls
            renewed.trailing_slash = ""
            renewed.register("z", Notes, basename="z")

            unread = SimpleRouter()
            unread.register("w", Notes, basename="w")
            unread.trailing_slash = ""

            urlpatterns = [
                path("kept/", include(kept.urls)),
                path("renewed/", include(renewed.urls)),
                path("unread/", include(unread.urls)),
            ]
            """
        )
    )
    channels = {channel for _, channel in rows(root)}
    assert channels == {"/kept/x/", "/renewed/y", "/renewed/z", "/unread/w"}
    assert "/kept/x" not in channels
    assert limitation_texts(root) == []


def test_conditionally_read_router_urls_do_not_settle_later_writes(make_project: MakeProject) -> None:
    """조건문 안에서 처음 읽은 `urls`는 기억했는지 모른다. 그 뒤의 속성 대입이 보이는지 확정하지 않는다."""
    root = make_project(
        urls(
            """
            from rest_framework.routers import SimpleRouter
            from site_pkg.views import Notes

            router = SimpleRouter()
            router.register("x", Notes, basename="x")
            if Notes:
                first = router.urls
            router.trailing_slash = ""
            urlpatterns = router.urls
            """
        )
    )
    assert rows(root) == set()
    assert any("changed by statements that are not modeled" in text for text in limitation_texts(root))


# ------------------------------------------------------------------ M04


def _diamond(depth: int, leaf: tuple[Entry, ...]) -> tuple[Entry, ...]:
    """같은 하위 목록을 두 번씩 include한 깊이 `depth` 트리를 만든다(모듈 캐시처럼 항목 객체를 함께 쓴다).

    Args:
        depth: include 깊이.
        leaf: 말단 목록.

    Returns:
        맨 위 목록.
    """
    level = leaf
    for _ in range(depth):
        level = (Include(Piece("route", "a/", False), level), Include(Piece("route", "b/", False), level))
    return level


@pytest.mark.parametrize("leaf_size", [0, 1], ids=["empty-leaf", "one-endpoint"])
def test_flatten_budget_counts_every_repeated_step(leaf_size: int) -> None:
    """빈 말단 다이아몬드도 다시 들어간 include를 예산에서 빼, 걸음 수가 깊이의 지수로 늘지 않는다."""
    endpoint = Endpoint(Piece("route", "leaf/", True), "u.py", None, Location("u.py", 1, 1))
    tree = _diamond(13, (endpoint,) * leaf_size)
    budget = _FlattenBudget()
    produced = sum(1 for _ in _flatten(tree, (), False, budget))
    assert budget.capped
    # 처음 펴는 걸음은 깊이에 선형이고(깊이마다 include 둘과 말단), 그 밖은 모두 예산 안이다.
    assert budget.visited <= MAX_REPEATED_ENTRIES + 2 * 13 + 2
    assert produced <= budget.visited


def test_empty_leaf_diamond_stops_at_the_budget(make_project: MakeProject) -> None:
    """빈 `urlpatterns`를 말단에 둔 깊이 22 이중 include도 예산에서 멈추고 한계를 남긴다(전에는 400만 걸음)."""
    depth = 22
    files = {**BASE, "site_pkg/settings.py": 'ROOT_URLCONF = "site_pkg.u0"\n'}
    for level in range(depth):
        files[f"site_pkg/u{level}.py"] = (
            "from django.urls import include, path\n"
            f'urlpatterns = [path("a/", include("site_pkg.u{level + 1}")), '
            f'path("b/", include("site_pkg.u{level + 1}"))]\n'
        )
    files[f"site_pkg/u{depth}.py"] = "urlpatterns = []\n"
    root = make_project(files)
    started = time.monotonic()
    document = routes_document(root)
    assert time.monotonic() - started < 20
    assert document["facts"] == []
    assert any("exceeds the expansion budget" in text for text in document["limitations"])  # type: ignore[union-attr]


def test_format_suffix_conversion_shares_repeated_includes(make_project: MakeProject) -> None:
    """`format_suffix_patterns`는 같은 include를 한 번만 변환한다(깊이 22 다이아몬드를 통째로 복제하지 않는다)."""
    depth = 22
    files = {**BASE, "site_pkg/settings.py": 'ROOT_URLCONF = "site_pkg.root"\n'}
    files["site_pkg/root.py"] = (
        "from django.urls import include, path\n"
        "from rest_framework.urlpatterns import format_suffix_patterns\n"
        'urlpatterns = format_suffix_patterns([path("s/", include("site_pkg.u0"))])\n'
    )
    for level in range(depth):
        files[f"site_pkg/u{level}.py"] = (
            "from django.urls import include, path\n"
            f'urlpatterns = [path("a/", include("site_pkg.u{level + 1}")), '
            f'path("b/", include("site_pkg.u{level + 1}"))]\n'
        )
    files[f"site_pkg/u{depth}.py"] = (
        'from django.urls import path\n\ndef leaf(request): ...\n\nurlpatterns = [path("leaf/", leaf)]\n'
    )
    root = make_project(files)
    started = time.monotonic()
    document = routes_document(root)
    assert time.monotonic() - started < 20
    assert 0 < len(document["facts"]) < 5_000  # type: ignore[arg-type]
    assert any("exceeds the expansion budget" in text for text in document["limitations"])  # type: ignore[union-attr]
