"""PR #38 4차 재검토 회귀(H04–H06): 별칭으로 부른 도우미, 되풀이한 URL 목록, 실행되지 않는 `r.urls` 읽기.

import 별칭으로 부른 도우미가 바꾸는 `http_method_names`, `urlpatterns *= 2` 뒤의 `pop()`·`del`, 이름에 묶기만 한 람다
본문과 정적으로 거짓인 `DEBUG and …` 안의 라우터 `urls` 읽기를 합성 프로젝트로 고정한다. 틀린 정적 사실이 없다는 것,
유효한 경로가 한계 없이 사라지지 않는다는 것, 바뀌지 않은 대조 사례가 그대로 확정된다는 것을 함께 본다.
"""

from __future__ import annotations

import pytest

from tests.test_rereview3_django_routes import coverage_texts, project
from tests.test_rereview_django_routes import methods
from tests.test_review_django_routes import BASE, MakeProject, rows

#: `http_method_names`가 같은 두 viewset이다. 도우미가 `Custom`만 바꾼다.
VIEWSETS = """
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

#: 받은 클래스의 `http_method_names`에서 `post`를 빼는 도우미 모듈이다.
NARROW = 'def narrow(view):\n    view.http_method_names.remove("post")\n'

#: `{setup}` 자리에서 도우미를 부르는 URLconf다. 두 viewset을 직접 연결하고 `Custom`은 라우터에도 등록한다.
NARROWED_URLS = """
from django.urls import path
from rest_framework.routers import SimpleRouter
from site_pkg.views import Custom, Other
{setup}
r = SimpleRouter()
r.register("x", Custom, basename="x")
urlpatterns = [
    path("custom/", Custom.as_view({{"get": "list", "post": "create"}})),
    path("other/", Other.as_view({{"get": "list", "post": "create"}})),
    *r.urls,
]
"""

# ------------------------------------------------------------------ H04: 별칭으로 부른 도우미


@pytest.mark.parametrize(
    ("setup", "extra"),
    [
        ("from site_pkg.hooks import narrow\nnarrow(Custom)", {}),
        ("from site_pkg.hooks import narrow as restrict\nrestrict(Custom)", {}),
        ("from site_pkg import hooks as h\nh.narrow(Custom)", {}),
        (
            "from site_pkg.relay import forward as restrict\nrestrict(Custom)",
            {"site_pkg/relay.py": "from site_pkg.hooks import narrow as forward\n"},
        ),
    ],
    ids=["plain-name", "import-alias", "module-alias", "alias-chain"],
)
def test_helper_called_through_an_alias_marks_its_argument(
    make_project: MakeProject, setup: str, extra: dict[str, str]
) -> None:
    """도우미를 어떤 철자로 부르든 넘긴 클래스의 동사는 확정하지 않는다(다른 클래스는 그대로 확정한다).

    `from site_pkg.hooks import narrow as restrict` 뒤의 `restrict(Custom)`은 `Custom.http_method_names`에서 `post`를
    뺀다. 호출을 철자 `narrow`로만 찾으면 이 호출을 놓쳐 `POST /custom/`이 정적 사실로 남는다.
    """
    files = project(NARROWED_URLS.format(setup=setup), VIEWSETS)
    root = make_project({**files, "site_pkg/hooks.py": NARROW, **extra})
    assert methods(root, "/custom/") == {"ANY"}
    assert methods(root, "/x/") == {"ANY"}
    assert methods(root, "/other/") == {"GET", "POST"}
    assert any("could not be determined" in text for text in coverage_texts(root))


@pytest.mark.parametrize(
    ("helper", "setup"),
    [
        (
            'def narrow(view):\n    view = view or object\n    view.http_method_names.remove("post")\n',
            "from site_pkg.hooks import narrow as restrict\nrestrict(Custom)",
        ),
        (NARROW, "import site_pkg.hooks"),
        (
            "import functools\n\n@functools.cache\n" + NARROW,
            "from site_pkg.hooks import narrow as restrict\nrestrict(Custom)",
        ),
    ],
    ids=["parameter-reassigned", "no-call-site", "decorated"],
)
def test_helper_with_an_unknown_receiver_marks_every_view(make_project: MakeProject, helper: str, setup: str) -> None:
    """도우미가 어느 클래스를 바꾸는지 증명하지 못하면 영향 받는 클래스가 없다고 보지 않는다.

    매개변수를 다시 대입하는 도우미, 프로젝트 안에서 호출을 찾지 못한 도우미(설정의 점 경로 문자열·프로젝트 밖에서
    불릴 수 있다), 장식한 도우미는 모든 뷰의 동사를 확정하지 않는다.
    """
    files = project(NARROWED_URLS.format(setup=setup), VIEWSETS)
    root = make_project({**files, "site_pkg/hooks.py": helper})
    assert methods(root, "/custom/") == {"ANY"}
    assert methods(root, "/other/") == {"ANY"}
    assert any("could not be determined" in text for text in coverage_texts(root))


# ------------------------------------------------------------------ H05: `*= n` 뒤의 삭제

#: 함수 뷰 둘을 가져오는 URLconf 머리다.
PATTERN_HEAD = "from django.urls import path\nfrom site_pkg.views import old, new\n"

#: 함수 뷰 둘이다.
FUNCTION_VIEWS = "def old(request): ...\n\n\ndef new(request): ...\n"


def pattern_rows(make_project: MakeProject, body: str) -> tuple[set[tuple[object, object]], list[str]]:
    """`PATTERN_HEAD` 뒤에 문장을 붙인 URLconf의 route-decl과 `route-coverage:` 한계를 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: URLconf 문장.

    Returns:
        ((method, channel) 집합, 한계 문장 목록).
    """
    files = {**BASE, "site_pkg/views.py": FUNCTION_VIEWS, "site_pkg/urls.py": PATTERN_HEAD + body}
    root = make_project(files)
    return rows(root), coverage_texts(root)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ('urlpatterns = [path("old/", old)]\nurlpatterns *= 2\nurlpatterns.pop()\n', {"/old/"}),
        ('urlpatterns = [path("old/", old)]\nurlpatterns *= 2\ndel urlpatterns[0]\n', {"/old/"}),
        ('urlpatterns = [path("old/", old)]\nurlpatterns *= 2\nurlpatterns.pop(0)\n', {"/old/"}),
        ('urlpatterns = [path("old/", old)]\nurlpatterns *= 3\nurlpatterns.pop()\nurlpatterns.pop()\n', {"/old/"}),
        (
            'urlpatterns = [path("old/", old), path("new/", new)]\nurlpatterns *= 2\n'
            "urlpatterns.pop()\nurlpatterns.pop()\nurlpatterns.pop()\n",
            {"/old/"},
        ),
        ('urlpatterns = [path("old/", old), path("new/", new)]\nurlpatterns *= 2\n', {"/old/", "/new/"}),
        ('urlpatterns = [path("old/", old)]\nurlpatterns *= 2\nurlpatterns.pop()\nurlpatterns.pop()\n', set()),
        ('urlpatterns = [path("old/", old)]\nurlpatterns *= True\nurlpatterns.pop()\n', set()),
    ],
    ids=["pop", "del-first", "pop-first", "times-three", "two-entries", "no-removal", "emptied", "times-one"],
)
def test_repeated_list_keeps_the_entries_left_after_removal(
    make_project: MakeProject, body: str, expected: set[str]
) -> None:
    """`urlpatterns *= n`은 항목을 n번 되풀이한다. 그 뒤에 뺀 만큼만 줄고 남은 경로는 그대로 사실이다.

    `[path("old/", old)] * 2`에서 하나를 빼도 `/old/`는 응답한다. 되풀이한 개수를 버리면 `pop()` 한 번에 목록이 비어
    경로가 사실도 한계도 없이 사라진다. 같은 패턴을 되풀이한 만큼 사실을 거듭 내지도 않는다.
    """
    found, texts = pattern_rows(make_project, body)
    assert found == {("ANY", channel) for channel in expected}
    assert texts == []


@pytest.mark.parametrize(
    "body",
    [
        'urlpatterns = [path("old/", old)]\nurlpatterns *= 1000\nurlpatterns.pop()\n',
        'urlpatterns = [path("old/", old)]\nurlpatterns *= 1000\ndel urlpatterns[0]\nurlpatterns[0:1] = []\n',
        'import os\nurlpatterns = [path("old/", old)]\nurlpatterns *= int(os.environ["N"])\nurlpatterns.pop()\n',
        'import os\nurlpatterns = [path("old/", old)]\nif os.environ.get("N"):\n    urlpatterns *= 2\n'
        "urlpatterns.pop()\n",
    ],
    ids=["over-the-cap", "over-the-cap-del-and-slice", "unknown-count", "conditional-repeat"],
)
def test_repeat_of_unknown_length_keeps_a_limitation(make_project: MakeProject, body: str) -> None:
    """되풀이 횟수를 모르거나 상한을 넘으면 항목 수를 모른다. 그 뒤의 `pop()`·`del`·조각 대입도 한계를 지우지 않는다."""
    found, texts = pattern_rows(make_project, body)
    assert found == set()
    assert any("URL pattern lists are changed" in text or "under a condition" in text for text in texts)


# ------------------------------------------------------------------ H06: 실행되지 않는 `r.urls` 읽기

#: 라우터에 viewset 하나를 등록한 URLconf 머리와, 읽기 뒤에 `trailing_slash`를 바꾸는 꼬리다.
ROUTER_HEAD = """
from rest_framework.routers import SimpleRouter
from site_pkg.tools import inspect_urls
from site_pkg.views import Items

r = SimpleRouter()
r.register("x", Items, basename="x")
"""
ROUTER_TAIL = '\nr.trailing_slash = ""\nurlpatterns = r.urls\n'

ITEMS = "from rest_framework.viewsets import ViewSet\n\n\nclass Items(ViewSet):\n    def list(self, request): ...\n"


def router_rows(make_project: MakeProject, read: str) -> tuple[set[tuple[object, object]], list[str]]:
    """라우터 등록과 `trailing_slash` 대입 사이에 문장을 둔 URLconf의 route-decl과 한계를 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        read: `r.urls`를 읽거나 읽지 않는 문장.

    Returns:
        ((method, channel) 집합, `route-coverage:` 한계 문장 목록).
    """
    files = project(ROUTER_HEAD + read + ROUTER_TAIL, ITEMS)
    root = make_project({**files, "site_pkg/tools.py": "def inspect_urls(urls):\n    return len(urls)\n"})
    return rows(root), coverage_texts(root)


@pytest.mark.parametrize(
    "read",
    [
        "lazy = lambda: inspect_urls(r.urls)\n",
        "lazy = lambda: len(r.urls)\n",
        "DEBUG = False\nDEBUG and inspect_urls(r.urls)\n",
        "DEBUG = False\nDEBUG and len(r.urls)\n",
        "DEBUG = True\nDEBUG or inspect_urls(r.urls)\n",
        "DEBUG = False\ninspect_urls(DEBUG and r.urls)\n",
        "DEBUG = False\ncount = len(r.urls) if DEBUG else 0\n",
        "DEBUG = False\nnot DEBUG or len(r.urls)\n",
    ],
    ids=[
        "lambda-argument",
        "lambda-read",
        "false-and-argument",
        "false-and-read",
        "true-or",
        "false-and-inside-argument",
        "false-conditional-expression",
        "not-false-or",
    ],
)
def test_unevaluated_router_read_does_not_freeze_the_urls(make_project: MakeProject, read: str) -> None:
    """실행되지 않는 자리의 `r.urls`는 목록을 기억시키지 않는다. 뒤의 `trailing_slash = ""`가 그대로 반영된다.

    `lazy = lambda: inspect_urls(r.urls)`는 람다를 정의할 뿐이고, `DEBUG = False` 뒤의
    `DEBUG and inspect_urls(r.urls)`는 뒤쪽을 평가하지 않는다. 읽은 것으로 굳히면 실제 경로 `/x`가 `/x/`로 나온다.
    """
    found, texts = router_rows(make_project, read)
    assert found == {("GET", "/x")}
    assert texts == []


@pytest.mark.parametrize(
    "read",
    [
        "len(r.urls)\n",
        "DEBUG = True\nDEBUG and len(r.urls)\n",
        "DEBUG = False\nDEBUG or len(r.urls)\n",
        "lazy = lambda count=len(r.urls): count\n",
        "DEBUG = True\ncount = len(r.urls) if DEBUG else 0\n",
    ],
    ids=["plain-read", "true-and", "false-or", "lambda-default", "true-conditional-expression"],
)
def test_evaluated_router_read_freezes_the_urls(make_project: MakeProject, read: str) -> None:
    """반드시 실행되는 읽기는 목록을 기억시킨다. 뒤의 `trailing_slash = ""`는 보이지 않는다(대조 사례)."""
    found, texts = router_rows(make_project, read)
    assert found == {("GET", "/x/")}
    assert texts == []


@pytest.mark.parametrize(
    "read",
    [
        'import os\ncond = os.environ.get("C")\ncond and inspect_urls(r.urls)\n',
        'import os\ncond = os.environ.get("C")\ncond and len(r.urls)\n',
        "lazy = lambda: inspect_urls(r.urls)\nlazy()\n",
        "lazy = lambda: len(r.urls)\nlazy()\n",
        "inspect_urls(lambda: len(r.urls))\n",
        "def peek():\n    return len(r.urls)\n\nimport atexit\natexit.register(peek)\n",
        "lazy = lambda: len(r.urls)\nimport atexit\natexit.register(lazy)\n",
    ],
    ids=[
        "unknown-and-argument",
        "unknown-and-read",
        "called-lambda-argument",
        "called-lambda-read",
        "lambda-passed-inline",
        "function-passed",
        "lambda-passed-by-name",
    ],
)
def test_maybe_evaluated_router_read_is_not_settled(make_project: MakeProject, read: str) -> None:
    """실행되는지 모르는 읽기 뒤에는 `/x`도 `/x/`도 정적으로 내지 않는다(한계로 남긴다).

    `cond and inspect_urls(r.urls)`는 조건부 읽기다. 이름에 묶은 람다를 부르거나 다른 함수에 넘기면 본문의 읽기가 실행될
    수 있다.
    """
    found, texts = router_rows(make_project, read)
    assert found == set()
    assert texts
