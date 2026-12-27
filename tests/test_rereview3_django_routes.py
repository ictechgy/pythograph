"""PR #38 3차 재검토 회귀(H04–H06): Django·DRF 클래스 사전과 URL 목록을 파이썬이 실행하는 대로 읽는다.

클래스 본문의 `del post`, 클래스 이름을 가리는 함수 매개변수로 한 `http_method_names` 변경, `urlpatterns *= 0` 같은
누적 대입, 연쇄 비교의 건너뛰는 피연산자·함수 기본값·함수 인자로 읽는 라우터 `urls`를 합성 프로젝트로 고정한다. 틀린
정적 사실이 없다는 것과 유효한 핸들러가 남는다는 것을 함께 본다.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.test_rereview_django_routes import methods, undetermined
from tests.test_review_django_routes import BASE, MakeProject, limitation_texts, rows


def project(urls: str, views: str) -> dict[str, str]:
    """URLconf와 뷰 모듈로 합성 Django 프로젝트 파일을 만든다.

    Args:
        urls: `site_pkg/urls.py` 내용.
        views: `site_pkg/views.py` 내용.

    Returns:
        파일 사전.
    """
    return {**BASE, "site_pkg/views.py": views, "site_pkg/urls.py": urls}


def coverage_texts(root: Path) -> list[str]:
    """`route-coverage:` 한계 문장만 돌려준다.

    Args:
        root: 프로젝트 루트.

    Returns:
        문장 목록.
    """
    return [text for text in limitation_texts(root) if text.startswith("route-coverage:")]


# ------------------------------------------------------------------ H04: 클래스 본문의 del


def test_deleted_viewset_method_is_not_a_handler(make_project: MakeProject) -> None:
    """본문 끝의 `del post`로 지운 메서드는 클래스 사전에 없다(직접 연결도 라우터도 POST를 받지 않는다)."""
    root = make_project(
        project(
            """
            from django.urls import path
            from rest_framework.routers import SimpleRouter
            from site_pkg.views import Items

            r = SimpleRouter()
            r.register("x", Items, basename="x")
            urlpatterns = [path("manual/", Items.as_view({"get": "list"})), *r.urls]
            """,
            """
            from rest_framework.viewsets import ViewSet

            class Items(ViewSet):
                def list(self, request): ...
                def post(self, request): ...

                del post
            """,
        )
    )
    assert rows(root) == {("GET", "/manual/"), ("GET", "/x/")}
    assert undetermined(root) == []


def test_deleted_method_falls_back_to_the_base_class(make_project: MakeProject) -> None:
    """`del post`는 이 클래스의 정의만 지운다. 기반 클래스의 `post`는 그대로 응답한다."""
    root = make_project(
        project(
            """
            from django.urls import path
            from site_pkg.views import Items

            urlpatterns = [path("manual/", Items.as_view({"get": "list"}))]
            """,
            """
            from rest_framework.viewsets import ViewSet

            class Base(ViewSet):
                def post(self, request): ...

            class Items(Base):
                def list(self, request): ...
                def post(self, request): ...

                del post
            """,
        )
    )
    assert methods(root, "/manual/") == {"GET", "POST"}


def test_deleted_view_method_and_redefinition(make_project: MakeProject) -> None:
    """일반 `View`도 같다: 지운 `post`는 없고, 지운 뒤 다시 정의한 `put`은 있다."""
    root = make_project(
        project(
            """
            from django.urls import path
            from site_pkg.views import Plain

            urlpatterns = [path("plain/", Plain.as_view())]
            """,
            """
            from django.views import View

            class Plain(View):
                def get(self, request): ...
                def post(self, request): ...
                def put(self, request): ...

                del post, put

                def put(self, request): ...
            """,
        )
    )
    assert methods(root, "/plain/") == {"GET", "PUT"}


# ------------------------------------------------------------------ H04: 매개변수가 가리는 클래스 이름

#: 같은 모양의 viewset 둘과, 매개변수 이름이 `Other`인 함수다.
SHADOWED = """
    from rest_framework.viewsets import ViewSet

    class Other(ViewSet):
        http_method_names = ["get", "post"]

        def list(self, request): ...
        def create(self, request): ...

    class Custom(ViewSet):
        http_method_names = ["get", "post"]

        def list(self, request): ...
        def create(self, request): ...
"""

#: 두 viewset을 직접 연결한 URLconf다.
SHADOWED_URLS = """
    from django.urls import path
    from site_pkg.views import Custom, Other

    urlpatterns = [
        path("custom/", Custom.as_view({"get": "list", "post": "create"})),
        path("other/", Other.as_view({"get": "list", "post": "create"})),
    ]
"""


def test_parameter_named_like_a_class_is_the_passed_class(make_project: MakeProject) -> None:
    """`def narrow(Other): Other.http_method_names.remove("post")`의 `Other`는 인자로 넘긴 `Custom`이다.

    매개변수 이름을 모듈의 클래스 `Other`로 풀면 실제로 바뀐 `Custom`에 정적 POST를 내고, 바뀌지 않은 `Other`의
    동사를 지운다.
    """
    root = make_project(
        project(
            SHADOWED_URLS,
            SHADOWED
            + """
    def narrow(Other):
        Other.http_method_names.remove("post")

    narrow(Custom)
            """,
        )
    )
    assert methods(root, "/custom/") == {"ANY"}
    assert methods(root, "/other/") == {"GET", "POST"}
    assert undetermined(root) == [["/custom/"]]


@pytest.mark.parametrize(
    "change",
    [
        """
    def narrow(Other):
        Other.http_method_names.remove("post")

    for item in (Custom,):
        narrow(item)
        """,
        """
    def narrow():
        Other = Custom
        Other.http_method_names.remove("post")

    narrow()
        """,
        """
    def narrow(Other):
        Other.http_method_names.remove("post")

    apply = narrow
    apply(Custom)
        """,
    ],
    ids=["unknown-argument", "local-rebinding", "function-alias"],
)
def test_unresolved_receiver_withholds_every_view(make_project: MakeProject, change: str) -> None:
    """수신자가 어느 클래스인지 풀지 못하면(모르는 인자·지역 재묶음·함수 별칭) 어느 뷰의 동사도 확정하지 않는다."""
    root = make_project(project(SHADOWED_URLS, SHADOWED + change))
    assert methods(root, "/custom/") == {"ANY"}
    assert methods(root, "/other/") == {"ANY"}


# ------------------------------------------------------------------ H05: 목록의 누적 대입

#: 함수 뷰 하나를 가진 뷰 모듈이다.
PLAIN_VIEW = "def v(request): ...\n"

URL_HEAD = """
import os
from django.urls import include, path
from site_pkg.views import v
"""


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ('base = [path("old/", v)]\nurlpatterns = base[:]\nurlpatterns *= 0\n', set()),
        ('urlpatterns = [path("old/", v)]\nurlpatterns *= False\n', set()),
        (
            'child = [path("old/", v)]\nurlpatterns = [path("api/", include(child)), path("keep/", v)]\nchild *= 0\n',
            {"/keep/"},
        ),
        ('urlpatterns = [path("old/", v)]\nurlpatterns *= 2\n', {"/old/"}),
        ('urlpatterns = [path("old/", v)]\nurlpatterns += [path("new/", v)]\n', {"/old/", "/new/"}),
    ],
    ids=["times-zero", "times-false", "included-child-cleared", "times-two", "plus-equals"],
)
def test_list_repetition_follows_python(make_project: MakeProject, body: str, expected: set[str]) -> None:
    """`urlpatterns *= 0`은 목록을 제자리에서 비운다(include한 같은 목록도 빈다). `*= 2`와 `+=`는 항목을 남긴다."""
    root = make_project(project(URL_HEAD + body, PLAIN_VIEW))
    assert {channel for _, channel in rows(root)} == expected
    assert coverage_texts(root) == []


@pytest.mark.parametrize(
    "body",
    [
        'urlpatterns = [path("old/", v)]\nurlpatterns *= int(os.environ["N"])\n',
        'urlpatterns = [path("old/", v)]\nif os.environ.get("N"):\n    urlpatterns *= 0\n',
        'urlpatterns = [path("old/", v)]\nurlpatterns @= 0\n',
        'urlpatterns = [path("old/", v)]\nurlpatterns *= -1\n',
    ],
    ids=["unknown-count", "conditional", "other-operator", "unread-count"],
)
def test_unproven_list_augmentation_withholds_the_patterns(make_project: MakeProject, body: str) -> None:
    """횟수를 읽지 못하거나(환경 변수, `-1` 같은 식) 조건 아래이거나 모델링하지 않은 연산자면 그 목록의 경로를
    확정하지 않고 한계를 낸다."""
    root = make_project(project(URL_HEAD + body, PLAIN_VIEW))
    assert rows(root) == set()
    assert any("not modeled" in text for text in coverage_texts(root))


# ------------------------------------------------------------------ H06: 라우터 urls를 읽는 자리

#: `list`만 구현한 viewset과 함수 뷰다.
ROUTED_VIEWS = """
    from rest_framework.viewsets import ViewSet

    def v(request): ...

    class Items(ViewSet):
        def list(self, request): ...
"""

ROUTER_HEAD = """
from django.urls import path
from rest_framework.routers import SimpleRouter
from site_pkg.views import Items, v

r = SimpleRouter()
r.register("x", Items, basename="x")
"""

#: 라우터 설정을 바꾼 뒤 `urls`를 싣는 꼬리다. 앞에서 `urls`를 읽었으면 캐시된 예전 목록(`/x/`)이 실린다.
ROUTER_TAIL = 'r.trailing_slash = ""\nurlpatterns = r.urls\n'


@pytest.mark.parametrize(
    "reading",
    [
        "n = len(r.urls)\n",
        "skip = len(r.urls) > 1 > 0\n",
        "def f(a=r.urls):\n    pass\n",
        "def f(*, a=r.urls):\n    pass\n",
        "@len(r.urls).__class__\ndef f():\n    pass\n",
    ],
    ids=["plain", "first-comparand", "default", "keyword-default", "decorator"],
)
def test_certain_reads_cache_the_router_urls(make_project: MakeProject, reading: str) -> None:
    """반드시 평가되는 자리(연쇄 비교의 앞 두 피연산자, 함수 기본값·장식자)의 `r.urls`는 목록을 캐시한다.

    캐시된 뒤의 `trailing_slash` 변경은 이미 만든 목록에 닿지 않으므로 `/x/`가 맞다.
    """
    root = make_project(project(ROUTER_HEAD + reading + ROUTER_TAIL, ROUTED_VIEWS))
    assert rows(root) == {("GET", "/x/")}
    assert coverage_texts(root) == []


@pytest.mark.parametrize(
    "reading",
    ["skip = 0 > 1 > len(r.urls)\n", "class Holder:\n    urls = r.urls\n", "def f(a: len(r.urls) = 1):\n    pass\n"],
    ids=["skipped-comparand", "class-body", "annotation"],
)
def test_uncertain_reads_do_not_prove_the_cache(make_project: MakeProject, reading: str) -> None:
    """평가되지 않을 수 있는 자리(연쇄 비교의 뒤 피연산자 등)의 `r.urls`로는 캐시를 증명하지 못한다.

    `0 > 1 > len(r.urls)`는 `0 > 1`이 거짓이라 `r.urls`를 읽지 않는다. 그 뒤 설정 변경이 적용된 실제 경로는 `/x`인데
    `/x/`를 정적으로 내면 틀린 사실이다.
    """
    root = make_project(project(ROUTER_HEAD + reading + ROUTER_TAIL, ROUTED_VIEWS))
    assert ("GET", "/x/") not in rows(root)
    assert any("routers are changed by statements that are not modeled" in text for text in coverage_texts(root))


def test_router_urls_passed_to_a_function_is_the_live_list(make_project: MakeProject) -> None:
    """`reset(r.urls)`는 캐시된 목록 객체 자체를 넘긴다. 함수가 비우면 실린 목록도 빈다."""
    root = make_project(
        project(
            ROUTER_HEAD + "def reset(xs):\n    xs.clear()\n\nreset(r.urls)\nurlpatterns = r.urls\n",
            ROUTED_VIEWS,
        )
    )
    assert rows(root) == set()
    assert any("not modeled" in text for text in coverage_texts(root))


def test_router_urls_passed_to_an_appending_function_keeps_its_routes(make_project: MakeProject) -> None:
    """항목을 더하기만 하는 함수에 넘긴 목록은 원래 경로를 잃지 않는다(더한 항목은 한계로 알린다)."""
    root = make_project(
        project(
            ROUTER_HEAD + 'def more(xs):\n    xs.append(path("extra/", v))\n\nmore(r.urls)\nurlpatterns = r.urls\n',
            ROUTED_VIEWS,
        )
    )
    assert ("GET", "/x/") in rows(root)
    assert any("not modeled" in text for text in coverage_texts(root))
