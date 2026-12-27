"""PR #38 2차 재검토 회귀(H04–H06): Django·DRF가 실제로 응답하는 동사·경로만 사실로 낸다.

클래스 본문 밖의 `http_method_names` 변경, 연결이 덮지 않은 viewset의 직접 동사 메서드, 중첩 include의 원본 목록,
조건부 교체와 반복문·헬퍼의 항목 제거, 라우터 `urls`가 기억하는 목록 객체를 합성 프로젝트로 고정한다. 틀린 정적 사실이
없다는 것과 유효한 핸들러가 남는다는 것을 함께 본다.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_rereview_django_routes import methods, undetermined
from tests.test_review_django_routes import BASE, MakeProject, limitation_texts, rows

#: 함수 뷰 하나와 `list`만 구현한 viewset을 가진 뷰 모듈이다.
VIEWS = """
    from django.views import View
    from rest_framework.viewsets import ViewSet

    def plain(request): ...

    class Notes(ViewSet):
        def list(self, request): ...
"""

#: URLconf 본문 머리(뷰와 라우터 import)다.
HEAD = """
from django.urls import include, path
from rest_framework.routers import SimpleRouter
from site_pkg.views import Notes, plain
"""


def site(body: str, views: str = VIEWS) -> dict[str, str]:
    """URLconf 본문 하나로 합성 Django 프로젝트 파일을 만든다.

    Args:
        body: `site_pkg/urls.py`의 머리 뒤 본문.
        views: `site_pkg/views.py` 내용.

    Returns:
        파일 사전.
    """
    return {**BASE, "site_pkg/views.py": views, "site_pkg/urls.py": HEAD + body}


def channels(root: Path) -> set[object]:
    """route-decl의 경로 템플릿 집합을 돌려준다.

    Args:
        root: 프로젝트 루트.

    Returns:
        템플릿 집합.
    """
    return {channel for _, channel in rows(root)}


# ------------------------------------------------------------------ H04

#: `list`·`create`를 구현하고 GET·POST를 허용한 viewset과 일반 뷰다.
GUARDED = """
    from django.views import View
    from rest_framework.viewsets import ViewSet

    class Custom(ViewSet):
        http_method_names = ["get", "post"]

        def list(self, request): ...
        def create(self, request): ...

    class Other(ViewSet):
        http_method_names = ["get", "post"]

        def list(self, request): ...
        def create(self, request): ...

    class Page(View):
        http_method_names = ["get", "post"]

        def get(self, request): ...
        def post(self, request): ...
"""

#: `Custom`·`Other`를 라우터와 수동 연결로, `Page`를 `as_view()`로 등록하는 URLconf다.
GUARDED_URLS = """
from django.urls import include, path
from rest_framework.routers import SimpleRouter
from site_pkg import views

{change}
router = SimpleRouter()
router.register("custom", views.Custom, basename="custom")
router.register("other", views.Other, basename="other")
urlpatterns = [
    path("manual/", views.Custom.as_view({{"get": "list", "post": "create"}})),
    path("page/", views.Page.as_view()),
    path("", include(router.urls)),
]
"""


@pytest.mark.parametrize(
    "change",
    [
        'views.Custom.http_method_names.remove("post")',
        'views.Custom.http_method_names = ["get"]',
        'views.Custom.http_method_names += ["purge"]',
        "del views.Custom.http_method_names[1]",
        'setattr(views.Custom, "http_method_names", ["get"])',
        'def lock():\n    views.Custom.http_method_names.remove("post")\nlock()',
        'names = views.Custom.http_method_names\nnames.remove("post")',
    ],
    ids=["remove", "assign", "augment", "delete-item", "setattr", "function", "alias"],
)
def test_method_names_changed_outside_the_class_body_are_not_static(make_project: MakeProject, change: str) -> None:
    """모듈·함수 수준에서 `Custom.http_method_names`를 바꾸면 본문의 리터럴로 동사를 확정하지 않는다(POST는 405)."""
    root = make_project({**BASE, "site_pkg/views.py": GUARDED, "site_pkg/urls.py": GUARDED_URLS.format(change=change)})
    assert methods(root, "/custom/") == {"ANY"}
    assert methods(root, "/manual/") == {"ANY"}
    assert ["/custom/"] in undetermined(root) and ["/manual/"] in undetermined(root)
    # 바꾸지 않은 클래스는 그대로 확정한다.
    assert methods(root, "/other/") == {"GET", "POST"}
    assert methods(root, "/page/") == {"GET", "POST"}


def test_reading_method_names_outside_the_class_body_keeps_the_proof(make_project: MakeProject) -> None:
    """읽기만 하는 쓰임(`in`, 순회, `sorted`, 읽기만 하는 별칭)은 값을 바꾸지 않으므로 동사를 그대로 확정한다."""
    change = (
        'ALLOWS_POST = "post" in views.Custom.http_method_names\n'
        "UPPER = [name.upper() for name in views.Custom.http_method_names]\n"
        "ORDERED = sorted(views.Custom.http_method_names)\n"
        "names = views.Custom.http_method_names\n"
        "COUNT = len(names)\n"
    )
    root = make_project({**BASE, "site_pkg/views.py": GUARDED, "site_pkg/urls.py": GUARDED_URLS.format(change=change)})
    assert methods(root, "/custom/") == {"GET", "POST"}
    assert methods(root, "/manual/") == {"GET", "POST"}
    assert undetermined(root) == []


def test_method_names_written_through_self_or_an_unknown_receiver(make_project: MakeProject) -> None:
    """메서드 안의 `self.http_method_names = …`는 그 클래스만, 풀지 못한 수신자의 쓰기는 모든 클래스를 미확정으로 둔다.

    `View.setup`에서 인스턴스 속성으로 좁히면 POST는 405다. `for view in (A, B): view.http_method_names = …`는 어느
    클래스를 바꾸는지 정적으로 풀지 못한다.
    """
    instance = GUARDED.replace(
        'class Page(View):\n        http_method_names = ["get", "post"]\n',
        'class Page(View):\n        http_method_names = ["get", "post"]\n\n'
        "        def setup(self, request, *args, **kwargs):\n"
        '            self.http_method_names = ["get"]\n',
    )
    assert "def setup" in instance
    root = make_project({**BASE, "site_pkg/views.py": instance, "site_pkg/urls.py": GUARDED_URLS.format(change="")})
    assert methods(root, "/page/") == {"ANY"}
    assert methods(root, "/custom/") == {"GET", "POST"}
    wild = 'for view in (views.Custom, views.Page):\n    view.http_method_names = ["get"]'
    root = make_project({**BASE, "site_pkg/views.py": GUARDED, "site_pkg/urls.py": GUARDED_URLS.format(change=wild)})
    assert methods(root, "/page/") == {"ANY"}
    assert methods(root, "/custom/") == {"ANY"}
    assert methods(root, "/other/") == {"ANY"}


def test_test_sources_do_not_change_the_deployed_method_names(make_project: MakeProject) -> None:
    """테스트 소스의 쓰기는 배포한 앱의 `http_method_names`를 바꾸지 않는다."""
    root = make_project(
        {
            **BASE,
            "site_pkg/views.py": GUARDED,
            "site_pkg/urls.py": GUARDED_URLS.format(change=""),
            "tests/test_views.py": 'from site_pkg import views\n\nviews.Custom.http_method_names = ["get"]\n',
        }
    )
    assert methods(root, "/custom/") == {"GET", "POST"}


def test_viewset_verb_methods_outside_the_action_map_are_handlers(make_project: MakeProject) -> None:
    """연결이 덮지 않은 허용 동사도 viewset이 그 이름의 메서드를 가지면 `dispatch`가 부른다(POST 200)."""
    views = """
        from rest_framework.viewsets import ViewSet

        class Direct(ViewSet):
            def list(self, request): ...
            def post(self, request): ...

        class Shadowed(ViewSet):
            def list(self, request): ...
            def create(self, request): ...
            def post(self, request): ...

        class Blocked(ViewSet):
            http_method_names = ["get"]

            def list(self, request): ...
            def post(self, request): ...

        class PlainGet(ViewSet):
            def list(self, request): ...
            def get(self, request): ...
    """
    urls = """
        from django.urls import include, path
        from rest_framework.routers import SimpleRouter
        from site_pkg import views

        router = SimpleRouter()
        router.register("direct", views.Direct, basename="direct")
        router.register("blocked", views.Blocked, basename="blocked")
        urlpatterns = [
            path("manual/", views.Direct.as_view({"get": "list"})),
            path("shadowed/", views.Shadowed.as_view({"get": "list", "post": "create"})),
            path("post-only/", views.PlainGet.as_view({"post": "list"})),
            path("", include(router.urls)),
        ]
    """
    root = make_project({**BASE, "site_pkg/views.py": views, "site_pkg/urls.py": urls})
    document_rows = rows(root)
    assert methods(root, "/manual/") == {"GET", "POST"}
    assert methods(root, "/direct/") == {"GET", "POST"}
    # 허용 동사에 없는 POST는 메서드가 있어도 405다.
    assert methods(root, "/blocked/") == {"GET"}
    # 연결한 동사는 연결한 action이 받는다(직접 메서드가 가려진다). `get` 메서드는 HEAD를 대신 받지 않는다.
    assert methods(root, "/shadowed/") == {"GET", "POST"}
    assert methods(root, "/post-only/") == {"GET", "POST"}
    assert ("HEAD", "/post-only/") not in document_rows
    assert undetermined(root) == []


# ------------------------------------------------------------------ H05


def test_nested_include_keeps_its_own_prefix_and_live_list(make_project: MakeProject) -> None:
    """안쪽 include의 원본 목록을 바깥 include가 가로채지 않는다. 뒤에 더한 항목도 제 접두사 아래에 나온다."""
    root = make_project(
        site(
            """
children = [path("initial/", plain)]
urlpatterns = [path("outer/", include([path("inner/", include(children))]))]
children.append(path("x/", plain))
"""
        )
    )
    assert channels(root) == {"/outer/inner/initial/", "/outer/inner/x/"}
    assert limitation_texts(root) == []


def test_deeper_and_shared_includes_follow_later_changes(make_project: MakeProject) -> None:
    """세 단계 include와 두 자리에서 함께 쓰는 목록도 모듈이 끝난 시점의 내용을 각자의 접두사 아래에 싣는다."""
    root = make_project(
        site(
            """
leaf = [path("leaf/", plain)]
mid = [path("mid/", include(leaf))]
shared = [path("s/", plain)]
urlpatterns = [
    path("top/", include([path("in/", include((mid, "app")))])),
    path("a/", include(shared)),
    path("b/", include([path("c/", include(shared))])),
]
leaf.append(path("late/", plain))
mid.insert(0, path("first/", plain))
shared.clear()
shared.append(path("t/", plain))
"""
        )
    )
    assert channels(root) == {"/top/in/first/", "/top/in/mid/leaf/", "/top/in/mid/late/", "/a/t/", "/b/c/t/"}
    assert limitation_texts(root) == []


@pytest.mark.parametrize(
    "change",
    [
        'if FLAG:\n    urlpatterns = [path("new/", plain)]',
        'if FLAG:\n    urlpatterns = [path("new/", plain)]\nelse:\n    pass',
        'try:\n    urlpatterns = [path("new/", plain)]\nexcept ImportError:\n    pass',
        "if FLAG:\n    urlpatterns = None",
        "for _ in range(1):\n    urlpatterns.clear()",
        "while urlpatterns:\n    urlpatterns.pop()",
        'for _ in range(1):\n    urlpatterns = [path("new/", plain)]',
        "def reset():\n    urlpatterns.clear()\nreset()",
        "def reset():\n    global urlpatterns\n    urlpatterns = []\nreset()",
        "def reset(patterns):\n    patterns.clear()\nreset(urlpatterns)",
        "if FLAG:\n    def reset():\n        urlpatterns.clear()\nreset()",
        "class Helper:\n    @staticmethod\n    def reset():\n        urlpatterns.clear()\nHelper.reset()",
        "reset = lambda: urlpatterns.clear()\nreset()",
        "from site_pkg.views import mutate\nmutate(urlpatterns)",
    ],
    ids=[
        "conditional-replace",
        "conditional-replace-else",
        "try-replace",
        "conditional-none",
        "loop-clear",
        "while-pop",
        "loop-replace",
        "helper-clear",
        "helper-global",
        "helper-argument",
        "nested-helper",
        "method-helper",
        "lambda-helper",
        "imported-helper",
    ],
)
def test_entries_that_may_be_removed_are_not_static(make_project: MakeProject, change: str) -> None:
    """조건부 교체, 반복문·헬퍼의 항목 제거가 있을 수 있으면 기존 `/old/`를 무조건 등록한 사실로 남기지 않는다."""
    views = VIEWS + "\n    def mutate(patterns): ...\n"
    root = make_project(site(f'FLAG = True\nurlpatterns = [path("old/", plain)]\n{change}\n', views))
    assert channels(root) == set()
    assert any(text.startswith("route-coverage:") for text in limitation_texts(root))


@pytest.mark.parametrize(
    ("change", "kept"),
    [
        ('if FLAG:\n    urlpatterns = [path("debug/", plain)] + urlpatterns', {"/old/", "/keep/"}),
        ('if FLAG:\n    urlpatterns = [*urlpatterns, path("debug/", plain)]', {"/old/", "/keep/"}),
        ('if FLAG:\n    urlpatterns = list(urlpatterns) + [path("debug/", plain)]', {"/old/", "/keep/"}),
        ('if FLAG:\n    urlpatterns = urlpatterns.copy() + [path("debug/", plain)]', {"/old/", "/keep/"}),
        ('if FLAG:\n    urlpatterns = [path("new/", plain)] + urlpatterns[1:]', {"/keep/"}),
        ('for name in ("a", "b"):\n    urlpatterns.append(path(name + "/", plain))', {"/old/", "/keep/"}),
        ('for name in ("a", "b"):\n    urlpatterns += [path(name + "/", plain)]', {"/old/", "/keep/"}),
        ('def more():\n    urlpatterns.append(path("more/", plain))\nmore()', {"/old/", "/keep/"}),
        ('def more(patterns):\n    patterns.append(path("more/", plain))\nmore(urlpatterns)', {"/old/", "/keep/"}),
    ],
    ids=[
        "prepend",
        "starred",
        "list-copy",
        "copy-method",
        "slice",
        "loop-append",
        "loop-augment",
        "helper-append",
        "helper-argument-append",
    ],
)
def test_entries_kept_on_every_branch_stay_static(make_project: MakeProject, change: str, kept: set[str]) -> None:
    """두 가지 모두에 남는 항목과, 더하기만 하는 반복문·헬퍼를 지난 항목은 그대로 사실이다."""
    body = f'FLAG = True\nurlpatterns = [path("old/", plain), path("keep/", plain)]\n{change}\n'
    root = make_project(site(body))
    assert channels(root) == kept
    assert any(text.startswith("route-coverage:") for text in limitation_texts(root))


def test_conditional_rebinding_of_an_included_list_is_not_reloaded_as_fact(make_project: MakeProject) -> None:
    """include에 넘긴 이름을 조건문 안에서 다른 목록에 묶으면, 뒤의 변경이 include가 문 목록에 닿았는지 모른다."""
    root = make_project(
        site(
            """
FLAG = True
late = [path("x/", plain)]
urlpatterns = [path("api/", include(late))]
if FLAG:
    late = [path("n/", plain)]
late.append(path("z/", plain))
"""
        )
    )
    assert "/api/z/" not in channels(root) and "/api/n/" not in channels(root)
    assert any(text.startswith("route-coverage:") for text in limitation_texts(root))


# ------------------------------------------------------------------ H06

#: `x`를 등록한 SimpleRouter다.
ROUTER = """
r = SimpleRouter()
r.register("x", Notes, basename="x")
"""


def test_router_urls_is_one_remembered_list(make_project: MakeProject) -> None:
    """`first = r.urls`는 라우터가 기억한 목록 객체다. 비우거나 더하면 다음 `r.urls`에 그대로 보인다."""
    root = make_project(site(ROUTER + "first = r.urls\nfirst.clear()\nurlpatterns = r.urls\n"))
    assert rows(root) == set()
    root = make_project(site(ROUTER + 'first = r.urls\nfirst.append(path("extra/", plain))\nurlpatterns = r.urls\n'))
    assert rows(root) == {("GET", "/x/"), ("ANY", "/extra/")}
    root = make_project(
        site(ROUTER + 'first = second = r.urls\nsecond += [path("more/", plain)]\nurlpatterns = first\n')
    )
    assert rows(root) == {("GET", "/x/"), ("ANY", "/more/")}
    assert limitation_texts(root) == []


def test_any_read_of_router_urls_creates_the_memo(make_project: MakeProject) -> None:
    """`len(r.urls)`처럼 값을 묶지 않는 읽기도 기억을 만든다. 그 뒤의 속성 대입은 다음 조회에 보이지 않는다."""
    for read in ("n = len(r.urls)", "print(r.urls)", "assert r.urls", "if r.urls:\n    pass", "r.urls"):
        root = make_project(site(ROUTER + f'{read}\nr.trailing_slash = ""\nurlpatterns = r.urls\n'))
        assert rows(root) == {("GET", "/x/")}, read
    # 읽기 전에 바꾼 속성은 반영된다.
    root = make_project(site(ROUTER + 'r.trailing_slash = ""\nn = len(r.urls)\nurlpatterns = r.urls\n'))
    assert rows(root) == {("GET", "/x")}


def test_register_starts_a_new_memo(make_project: MakeProject) -> None:
    """`register`는 기억을 지운다. 앞서 묶은 이름은 옛 목록을, 다음 `r.urls`는 새 목록을 가리킨다."""
    body = ROUTER + 'first = r.urls\nfirst.clear()\nr.register("y", Notes, basename="y")\n'
    root = make_project(site(body + "urlpatterns = r.urls\n"))
    assert rows(root) == {("GET", "/x/"), ("GET", "/y/")}
    root = make_project(site(body + "urlpatterns = first\n"))
    assert rows(root) == set()


def test_included_router_urls_follow_later_changes(make_project: MakeProject) -> None:
    """`include(r.urls)`도 기억한 목록 객체를 문다. 뒤의 `r.urls.append(…)`는 include 아래의 경로다."""
    body = ROUTER + 'urlpatterns = [path("api/", include(r.urls))]\nr.urls.append(path("late/", plain))\n'
    root = make_project(site(body))
    assert rows(root) == {("GET", "/api/x/"), ("ANY", "/api/late/")}
    root = make_project(site(ROUTER + 'urlpatterns = [path("api/", include(r.urls))]\ndel r.urls[0]\n'))
    assert rows(root) == set()
    assert any(text.startswith("route-coverage:") for text in limitation_texts(root))


def test_copies_and_conditional_aliases_of_router_urls(make_project: MakeProject) -> None:
    """사본을 바꿔도 기억한 목록은 그대로이고, 조건문 안에서 묶은 이름으로 바꾸면 기억한 목록을 확정하지 않는다."""
    root = make_project(site(ROUTER + "first = list(r.urls)\nfirst.clear()\nurlpatterns = r.urls\n"))
    assert rows(root) == {("GET", "/x/")}
    root = make_project(
        site(ROUTER + "FLAG = True\nif FLAG:\n    extra = r.urls\nextra.clear()\nurlpatterns = r.urls\n")
    )
    assert rows(root) == set()
    assert any("bound under a condition" in text for text in limitation_texts(root))
    root = make_project(
        site(ROUTER + "FLAG = True\nurlpatterns = r.urls\nif FLAG:\n    extra = r.urls\n    extra.clear()\n")
    )
    assert rows(root) == set()
    assert any(text.startswith("route-coverage:") for text in limitation_texts(root))
