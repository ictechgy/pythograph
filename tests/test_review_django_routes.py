"""병렬 리뷰(2026-12-26) 회귀: Django URLconf·DRF 라우터가 증명하지 못한 경로·동사를 사실로 내지 않는다.

DRF의 허용 동사(`http_method_names`), action 덮어쓰기, HEAD·OPTIONS, 불투명 등록의 범위, URLconf의 별칭·원소 교체·
반복문·헬퍼 호출·라우터 속성 대입, include 다이아몬드의 펼침 예산을 합성 프로젝트로 고정한다.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from pythograph.exchange.scope import scope_applies
from tests.conftest import fact_rows, routes_document, scoped_limitations

#: 합성 프로젝트를 만드는 함수 타입이다.
MakeProject = Callable[[dict[str, str]], Path]

#: 합성 Django 프로젝트의 기본 파일이다.
BASE = {
    "manage.py": 'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", "site_pkg.settings")\n',
    "site_pkg/__init__.py": "",
    "requirements.txt": "Django==5.2.17\ndjangorestframework==3.18.1\n",
    "site_pkg/settings.py": 'ROOT_URLCONF = "site_pkg.urls"\nINSTALLED_APPS = ["rest_framework"]\nDEBUG = True\n',
}

#: 여러 테스트가 쓰는 viewset 모듈이다.
VIEWS = """
    from django.views import View
    from rest_framework.decorators import action
    from rest_framework.viewsets import ViewSet

    METHODS = ["post"]

    def plain(request): ...

    class Notes(ViewSet):
        def list(self, request): ...
"""


def rows(root: Path) -> set[tuple[object, object]]:
    """route-decl을 (method, channel) 집합으로 요약한다.

    Args:
        root: 프로젝트 루트.

    Returns:
        (method, channel) 집합.
    """
    return {(method, channel) for method, channel, _, _ in fact_rows(routes_document(root))}


def coverage(root: Path) -> list[tuple[str, dict[str, object]]]:
    """`route-coverage:` 한계와 그 범위를 돌려준다.

    Args:
        root: 프로젝트 루트.

    Returns:
        (문장, 범위) 목록.
    """
    document = routes_document(root)
    return [(text, scope) for text, scope in scoped_limitations(document) if text.startswith("route-coverage:")]


def limitation_texts(root: Path) -> list[str]:
    """문서의 limitation 문장을 모두 돌려준다(범위가 없는 것 포함).

    Args:
        root: 프로젝트 루트.

    Returns:
        문장 목록.
    """
    limitations = routes_document(root)["limitations"]
    assert isinstance(limitations, list)
    return [str(text) for text in limitations]


def test_drf_http_method_names_filter_router_and_manual_mappings(make_project: MakeProject) -> None:
    """viewset의 `http_method_names`에 없는 동사는 라우터 등록·수동 `as_view({...})` 모두에서 내지 않는다(DRF는 405)."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from rest_framework.routers import SimpleRouter
                from site_pkg import views

                OPTIONS = {"http_method_names": ["get"]}
                router = SimpleRouter()
                router.register("read", views.Read, basename="read")
                router.register("mut", views.Mutated, basename="mut")
                urlpatterns = [
                    path("manual/", views.Read.as_view({"get": "list", "post": "create"})),
                    path("init/", views.Open.as_view({"get": "list", "post": "create"}, http_method_names=["post"])),
                    path("star/", views.Open.as_view({"get": "list", "post": "create"}, **OPTIONS)),
                    path("head-first/", views.Open.as_view({"head": "list", "get": "list"})),
                    path("", include(router.urls)),
                ]
            """,
            "site_pkg/views.py": """
                from rest_framework.decorators import action
                from rest_framework.viewsets import ViewSet

                class Read(ViewSet):
                    http_method_names = ["get"]

                    def list(self, request): ...
                    def create(self, request): ...

                    @action(detail=False, methods=["put"])
                    def push(self, request): ...

                class Open(ViewSet):
                    def list(self, request): ...
                    def create(self, request): ...

                class Mutated(ViewSet):
                    http_method_names = ["get", "post"]
                    http_method_names.remove("post")

                    def list(self, request): ...
                    def create(self, request): ...
            """,
        }
    )
    found = rows(root)
    assert ("GET", "/read/") in found and ("POST", "/read/") not in found
    assert not any(channel == "/read/push/" for _, channel in found)
    assert ("GET", "/manual/") in found and ("POST", "/manual/") not in found
    assert ("POST", "/init/") in found and ("GET", "/init/") not in found
    assert {method for method, channel in found if channel == "/head-first/"} == {"GET"}
    undetermined = [scope.get("templates") for text, scope in coverage(root) if "could not be determined" in text]
    assert ["/mut/"] in undetermined and ["/star/"] in undetermined


def test_drf_action_overrides_follow_the_mro(make_project: MakeProject) -> None:
    """자식의 일반 메서드·새 `@action`은 부모 action과 그 `.mapping`을 가린다. 빈 `url_path`는 함수 이름이다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from rest_framework.routers import SimpleRouter
                from site_pkg import views

                router = SimpleRouter()
                router.register("base", views.Base, basename="base")
                router.register("plain", views.Plain, basename="plain")
                router.register("again", views.Again, basename="again")
                router.register("same", views.SameBody, basename="same")
                urlpatterns = [path("", include(router.urls))]
            """,
            "site_pkg/views.py": """
                from rest_framework.decorators import action
                from rest_framework.viewsets import ViewSet

                class Base(ViewSet):
                    @action(detail=False, methods=["post"])
                    def old(self, request): ...

                    @old.mapping.delete
                    def reset(self, request): ...

                    @action(detail=False, url_path="")
                    def named(self, request): ...

                class Plain(Base):
                    def old(self, request): ...

                class Again(Base):
                    @action(detail=False, methods=["get"])
                    def old(self, request): ...

                class SameBody(ViewSet):
                    @action(detail=False, methods=["post"])
                    def gone(self, request): ...

                    gone = None
            """,
        }
    )
    found = rows(root)
    assert {method for method, channel in found if channel == "/base/old/"} == {"POST", "DELETE"}
    assert not any(channel == "/plain/old/" for _, channel in found)
    assert {method for method, channel in found if channel == "/again/old/"} == {"GET"}
    assert ("GET", "/base/named/") in found and ("GET", "/plain/named/") in found
    assert not any(channel == "/same/gone/" for _, channel in found)


def test_head_only_actions_and_custom_options_are_kept(make_project: MakeProject) -> None:
    """HEAD만 연결한 action과 직접 구현한 `options`는 선언으로 남는다(GET이 있을 때만 HEAD를 줄인다)."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from rest_framework.routers import SimpleRouter
                from site_pkg import views

                router = SimpleRouter()
                router.register("probe", views.Probe, basename="probe")
                urlpatterns = [
                    path("meta/", views.Meta.as_view()),
                    path("auto/", views.Auto.as_view()),
                    path("", include(router.urls)),
                ]
            """,
            "site_pkg/views.py": """
                from django.views import View
                from rest_framework.decorators import action
                from rest_framework.viewsets import ViewSet

                class Probe(ViewSet):
                    @action(detail=False, methods=["head"])
                    def check(self, request): ...

                    @action(detail=False, methods=["get", "head"])
                    def both(self, request): ...

                class Meta(View):
                    def get(self, request): ...
                    def options(self, request): ...

                class Auto(View):
                    def get(self, request): ...
            """,
        }
    )
    found = rows(root)
    assert ("HEAD", "/probe/check/") in found
    assert {method for method, channel in found if channel == "/probe/both/"} == {"GET"}
    assert {method for method, channel in found if channel == "/meta/"} == {"GET", "OPTIONS"}
    assert {method for method, channel in found if channel == "/auto/"} == {"GET"}


def test_class_body_list_mutation_withdraws_the_method_proof(make_project: MakeProject) -> None:
    """클래스 본문이 `http_method_names` 목록을 제자리에서 바꾸면 처음 적은 리터럴로 동사를 확정하지 않는다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import path
                from site_pkg import views

                urlpatterns = [path("dj/", views.Dj.as_view()), path("ok/", views.Ok.as_view())]
            """,
            "site_pkg/views.py": """
                from django.views import View

                class Dj(View):
                    http_method_names = ["get", "post"]
                    http_method_names.remove("post")

                    def get(self, request): ...
                    def post(self, request): ...

                class Ok(View):
                    http_method_names = ["get"]

                    def get(self, request): ...
                    def post(self, request): ...
            """,
        }
    )
    found = rows(root)
    assert ("POST", "/dj/") not in found and ("ANY", "/dj/") in found
    assert {method for method, channel in found if channel == "/ok/"} == {"GET"}
    assert any(
        "could not be determined" in text and scope.get("templates") == ["/dj/"] for text, scope in coverage(root)
    )


def test_opaque_default_router_scope_covers_format_suffix_requests(make_project: MakeProject) -> None:
    """`DefaultRouter`의 풀지 못한 등록 범위는 `.json` 접미사 요청도 덮는다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from rest_framework.routers import DefaultRouter
                from site_pkg import views

                router = DefaultRouter()
                router.register("notes", views.Work, basename="n")
                urlpatterns = [path("api/", include(router.urls))]
            """,
            "site_pkg/views.py": """
                from rest_framework.decorators import action
                from rest_framework.viewsets import ViewSet

                METHODS = ["post"]

                class Work(ViewSet):
                    def list(self, request, **kwargs): ...

                    @action(detail=False, methods=METHODS)
                    def work(self, request): ...
            """,
        }
    )
    scopes = [scope for text, scope in coverage(root) if "router registrations could not be resolved" in text]
    assert len(scopes) == 1
    for request in ("/api/notes/", "/api/notes.json", "/api/notes.json/"):
        probe = {"template": request, "pathAnchor": "root", "side": "call", "method": "GET"}
        assert scope_applies(scopes[0], probe), request


def test_urlconf_aliases_and_element_writes(make_project: MakeProject) -> None:
    """목록 별칭은 같은 객체이고, 리터럴 자리의 원소 교체·삭제와 include 뒤에 더한 항목을 반영한다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from site_pkg.views import plain

                urlpatterns = [path("old/", plain), path("gone/", plain), path("kept/", plain)]
                alias = urlpatterns
                alias.append(path("extra/", plain))
                urlpatterns[0] = path("new/", plain)
                del urlpatterns[1]
                late = []
                urlpatterns.append(path("include/", include(late)))
                late.append(path("late/", plain))
            """,
            "site_pkg/views.py": VIEWS,
        }
    )
    found = rows(root)
    # `include(late)`는 목록 객체를 물고 있어 뒤에 더한 `late/`도 include 아래의 경로다(Django는 첫 요청 때 읽는다).
    assert {channel for _, channel in found} == {"/new/", "/kept/", "/extra/", "/include/late/"}
    assert limitation_texts(root) == []


def test_urlconf_unmodeled_statements_leave_a_limitation(make_project: MakeProject) -> None:
    """슬라이스 대입·`match`·반복문 재대입·`i18n_patterns(*목록)`은 조용히 사라지지 않는다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.conf import settings
                from django.conf.urls.i18n import i18n_patterns
                from django.urls import path
                from site_pkg.views import plain

                sliced = [path("a/", plain)]
                sliced[0:0] = [path("front/", plain)]
                looped = [path("b/", plain)]
                for name in ("x", "y"):
                    looped = looped + [path(name + "/", plain)]
                localized = [path("loc/", plain)]
                urlpatterns = []
                urlpatterns += sliced
                urlpatterns += looped
                urlpatterns += i18n_patterns(*localized)
                match settings.DEBUG:
                    case True:
                        urlpatterns += [path("matched/", plain)]
            """,
            "site_pkg/views.py": VIEWS,
        }
    )
    document = routes_document(root)
    found = {(fact["channel"], fact["pathAnchor"]) for fact in document["facts"]}  # type: ignore[union-attr, index]
    assert ("/loc/", "base") in found
    texts = limitation_texts(root)
    assert any("changed by a statement that is not modeled" in text for text in texts)
    assert any("built in a loop" in text for text in texts)
    assert any("registered under a condition" in text for text in texts)


def test_router_changes_outside_the_model_become_opaque(make_project: MakeProject) -> None:
    """반복문 등록, 함수로 넘긴 라우터, 전역을 쓰는 헬퍼, `registry` 직접 변경, `**kwargs` 생성은 불투명이다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/common.py": """
                from rest_framework.routers import SimpleRouter

                shared = SimpleRouter()
            """,
            "site_pkg/third.py": """
                from site_pkg import views
                from site_pkg.common import shared

                shared.register("third", views.Notes, basename="t")
            """,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from rest_framework.routers import SimpleRouter
                from site_pkg import views
                from site_pkg.common import shared

                looped = SimpleRouter()
                for prefix, viewset in [("a", views.Notes)]:
                    looped.register(prefix, viewset)

                def reg(router):
                    router.register("x", views.Notes, basename="x")

                passed = SimpleRouter()
                reg(passed)
                by_global = SimpleRouter()

                def setup():
                    by_global.register("g", views.Notes, basename="g")

                setup()
                cleared = SimpleRouter()
                cleared.register("c", views.Notes, basename="c")
                cleared.registry.clear()
                starred = SimpleRouter(**{"trailing_slash": False})
                starred.register("k", views.Notes, basename="k")
                plain = SimpleRouter()
                plain.register("ok", views.Notes, basename="ok")
                urlpatterns = [
                    path("r1/", include(looped.urls)),
                    path("r2/", include(passed.urls)),
                    path("r3/", include(by_global.urls)),
                    path("r4/", include(cleared.urls)),
                    path("r5/", include(starred.urls)),
                    path("r6/", include(shared.urls)),
                    path("r7/", include(plain.urls)),
                ]
            """,
            "site_pkg/views.py": VIEWS,
        }
    )
    assert rows(root) == {("GET", "/r7/ok/")}
    prefixes = sorted(
        prefix
        for _, scope in coverage(root)
        for prefix in scope.get("templatePrefixes", [])  # type: ignore[union-attr]
    )
    assert prefixes == ["/r1", "/r2", "/r3", "/r4", "/r5", "/r6"]


def test_router_attribute_writes_after_creation(make_project: MakeProject) -> None:
    """생성 뒤 `include_root_view`·`include_format_suffixes`·`trailing_slash` 대입을 반영한다(그 밖은 불투명)."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path
                from rest_framework.routers import DefaultRouter
                from site_pkg import views

                attrs = DefaultRouter()
                attrs.register("attr", views.Notes, basename="attr")
                attrs.include_root_view = False
                attrs.include_format_suffixes = False
                attrs.trailing_slash = "/?"
                odd = DefaultRouter()
                odd.register("odd", views.Notes, basename="odd")
                odd.routes = []
                urlpatterns = [path("r6/", include(attrs.urls)), path("r8/", include(odd.urls))]
            """,
            "site_pkg/views.py": VIEWS,
        }
    )
    document = routes_document(root)
    facts = {(fact["channel"], fact["trailingSlash"]) for fact in document["facts"]}  # type: ignore[union-attr, index]
    assert facts == {("/r6/attr", "optional")}
    assert any(scope.get("templatePrefixes") == ["/r8"] for _, scope in coverage(root))


def test_conditional_prepend_keeps_existing_routes_unconditional(make_project: MakeProject) -> None:
    """`if DEBUG: urlpatterns = [debug] + urlpatterns`는 새로 더한 항목만 조건부다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.conf import settings
                from django.urls import path
                from site_pkg.views import plain

                urlpatterns = [path("a/", plain), path("b/", plain)]
                if settings.DEBUG:
                    urlpatterns = [path("__debug__/", plain)] + urlpatterns
            """,
            "site_pkg/views.py": VIEWS,
        }
    )
    assert {channel for _, channel in rows(root)} == {"/a/", "/b/"}
    conditional = [scope.get("templates") for text, scope in coverage(root) if "registered under a condition" in text]
    assert conditional == [["/__debug__/"]]


def test_diamond_includes_stop_at_the_expansion_budget(make_project: MakeProject) -> None:
    """같은 모듈을 두 번씩 include한 깊이 22 다이아몬드(400만 경로)는 예산에서 멈추고 한계를 남긴다."""
    depth = 22
    files = {**BASE, "site_pkg/settings.py": 'ROOT_URLCONF = "site_pkg.u0"\n'}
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


def test_module_reuse_under_two_prefixes_stays_within_budget(make_project: MakeProject) -> None:
    """같은 모듈을 `/v1`·`/v2` 아래에 두는 보통의 재사용은 예산에 닿지 않는다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/urls.py": """
                from django.urls import include, path

                urlpatterns = [path("v1/", include("site_pkg.api")), path("v2/", include("site_pkg.api"))]
            """,
            "site_pkg/api.py": """
                from django.urls import path
                from site_pkg.views import plain

                urlpatterns = [path("items/", plain)]
            """,
            "site_pkg/views.py": VIEWS,
        }
    )
    assert {channel for _, channel in rows(root)} == {"/v1/items/", "/v2/items/"}
    assert not any("expansion budget" in text for text in limitation_texts(root))
