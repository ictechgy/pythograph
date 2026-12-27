"""PR #38 5차 재검토 회귀(H05, H06): 되풀이한 목록의 조건부 재대입, 별칭으로 부른 지연 호출.

`urlpatterns *= 2` 뒤 조건 블록이 목록을 다시 묶으면 길이를 모른다. 그 뒤의 `pop()`·`del`이 무엇을 빼는지도 모른다.
람다·지역 함수를 다른 이름·컨테이너·속성에 옮겨 부르면 본문의 `r.urls` 읽기와 `urlpatterns.clear()`가 실행된다. 틀린
정적 사실이 없다는 것, 유효한 경로가 한계 없이 사라지지 않는다는 것, 바뀌지 않은 대조 사례가 그대로 확정된다는 것을 함께
고정한다.
"""

from __future__ import annotations

import pytest

from tests.test_rereview4_django_routes import pattern_rows, router_rows
from tests.test_review_django_routes import MakeProject

#: 정적으로 참인 조건이다. 분석기는 `if` 조건의 참·거짓을 확정하지 않는다.
DEBUG = "DEBUG = True\nif DEBUG:\n"

# ------------------------------------------------------------------ H05: 되풀이 뒤의 조건부 재대입


@pytest.mark.parametrize(
    "body",
    [
        'urlpatterns = [path("old/", old)]\nurlpatterns *= 2\n' + DEBUG + "    urlpatterns = urlpatterns[:1]\n"
        "urlpatterns.pop()\n",
        'urlpatterns = [path("old/", old)]\nurlpatterns *= 2\n' + DEBUG + "    urlpatterns = urlpatterns[:1]\n"
        "del urlpatterns[0]\n",
        'urlpatterns = [path("old/", old)]\nurlpatterns = urlpatterns + urlpatterns\n'
        + DEBUG
        + "    urlpatterns = urlpatterns[:1]\nurlpatterns.pop()\n",
        'urlpatterns = [path("old/", old)]\nurlpatterns *= 2\ntry:\n    urlpatterns = urlpatterns[:1]\n'
        "except Exception:\n    pass\nurlpatterns.pop()\n",
        'urlpatterns = [path("old/", old)]\n' + DEBUG + "    urlpatterns = urlpatterns + urlpatterns\n"
        "urlpatterns.pop()\n",
    ],
    ids=["slice-then-pop", "slice-then-del", "concatenated", "try-block", "conditional-doubling"],
)
def test_conditional_rebinding_of_a_repeated_list_is_not_settled(make_project: MakeProject, body: str) -> None:
    """되풀이한 목록을 조건 블록이 잘라 다시 묶으면 남은 개수를 모른다. 그 뒤에 뺀 경로를 확정하지 않는다.

    `[path("old/", old)] * 2`를 `if DEBUG: urlpatterns = urlpatterns[:1]`로 줄이고 `pop()`하면 실제 목록은 비어
    `/old/`는 404다. 되풀이한 항목이 같은 객체면 조건부 재대입이 "하나도 빠지지 않았다"고 읽혀 `ANY /old/`가 정적
    사실로 남는다.
    """
    found, texts = pattern_rows(make_project, body)
    assert found == set()
    assert any("under a condition" in text or "URL pattern lists are changed" in text for text in texts)


@pytest.mark.parametrize(
    "body",
    [
        'urlpatterns = [path("old/", old), path("new/", new)]\n' + DEBUG + "    urlpatterns = urlpatterns[::-1]\n"
        "urlpatterns.pop()\n",
        'urlpatterns = [path("old/", old), path("new/", new)]\n' + DEBUG + "    urlpatterns = urlpatterns[:1]\n"
        "urlpatterns.pop(0)\n",
    ],
    ids=["reversed-then-pop", "sliced-then-pop-first"],
)
def test_removal_after_a_conditional_reorder_is_not_settled(make_project: MakeProject, body: str) -> None:
    """조건 블록이 순서나 길이를 바꾼 목록에서는 `pop()`이 어느 항목을 빼는지 모른다.

    `[old, new]`를 조건부로 뒤집으면 `pop()`은 `old`를 뺀다. 뒤집기 전 순서로 읽어 `new`만 빼면 `/old/`가 틀린 정적
    사실로 남는다.
    """
    found, texts = pattern_rows(make_project, body)
    assert found == set()
    assert texts


def test_conditional_slice_keeps_the_entry_that_always_survives(make_project: MakeProject) -> None:
    """순서를 지킨 조건부 잘라 내기는 남는 항목을 그대로 확정하고 빠질 수 있는 항목만 조건부로 둔다(대조 사례)."""
    body = 'urlpatterns = [path("old/", old), path("new/", new)]\n' + DEBUG + "    urlpatterns = urlpatterns[:1]\n"
    found, texts = pattern_rows(make_project, body)
    assert found == {("ANY", "/old/")}
    assert any("under a condition" in text for text in texts)


def test_repeated_include_is_reported_once(make_project: MakeProject) -> None:
    """`include`가 든 목록을 되풀이해도 경로는 한 번씩만 나오고 한계는 없다(대조 사례)."""
    body = (
        "from django.urls import include\n"
        'inner = [path("a/", new)]\n'
        'urlpatterns = [path("p/", include(inner)), path("old/", old)]\n'
        "urlpatterns *= 2\n"
    )
    found, texts = pattern_rows(make_project, body)
    assert found == {("ANY", "/p/a/"), ("ANY", "/old/")}
    assert texts == []


# ------------------------------------------------------------------ H06: 별칭으로 부른 지연 호출


@pytest.mark.parametrize(
    "read",
    [
        "lazy = lambda: inspect_urls(r.urls)\nprobe = lazy\nprobe()\n",
        "lazy = lambda: len(r.urls)\nfns = [lazy]\nfns[0]()\n",
        "class Holder: ...\n\nholder = Holder()\nholder.cb = lambda: len(r.urls)\nholder.cb()\n",
        "lazy = lambda: len(r.urls)\nfirst, second = lazy, 1\nfirst()\n",
        "def peek():\n    return len(r.urls)\n\nprobe = peek\nprobe()\n",
        "lazy = lambda: len(r.urls)\nouter = lambda: lazy()\nouter()\n",
        "lazy = lambda: len(r.urls)\nfns = []\nfns.append(lazy)\nfor fn in fns:\n    fn()\n",
        "lazy = lambda: len(r.urls)\ninspect_urls([lazy])\n",
        "lazy = lambda: len(r.urls)\nfirst = lazy\nsecond = first\nsecond()\n",
        "lazy = lambda: len(r.urls)\ntable = {'probe': lazy}\ntable['probe']()\n",
    ],
    ids=[
        "name-alias",
        "list-item",
        "attribute",
        "tuple-unpacking",
        "function-alias",
        "lambda-calling-lambda",
        "appended-then-looped",
        "passed-inside-a-list",
        "alias-chain",
        "dict-item",
    ],
)
def test_router_read_called_through_an_alias_is_not_settled(make_project: MakeProject, read: str) -> None:
    """람다·지역 함수를 어떤 이름으로 옮겨 부르든 본문의 `r.urls` 읽기는 실행된 것으로 본다.

    `lazy = lambda: inspect_urls(r.urls); probe = lazy; probe()`는 목록을 기억시키므로 뒤의 `trailing_slash = ""`는
    보이지 않는다(실제 `/x/`). 철자 `lazy`의 호출만 찾으면 `/x`가 틀린 정적 사실로 나온다. 무엇이 실행되는지 따라가지
    않으므로 `/x/`도 확정하지 않는다.
    """
    found, texts = router_rows(make_project, read)
    assert found == set()
    assert texts


@pytest.mark.parametrize(
    "read",
    [
        "lazy = lambda: inspect_urls(r.urls)\nprobe = lazy\n",
        "lazy = lambda: len(r.urls)\nfns = [lazy]\n",
        "def peek():\n    return len(r.urls)\n\nprobe = peek\n",
    ],
    ids=["name-alias", "list-item", "function-alias"],
)
def test_alias_that_is_never_called_does_not_freeze_the_urls(make_project: MakeProject, read: str) -> None:
    """옮기기만 하고 부르지 않은 지연 호출은 `r.urls`를 읽지 않는다(대조 사례)."""
    found, texts = router_rows(make_project, read)
    assert found == {("GET", "/x")}
    assert texts == []


#: `urlpatterns`를 비우는 지역 함수다.
RESET = 'urlpatterns = [path("old/", old)]\n\n\ndef reset():\n    urlpatterns.clear()\n\n\n'


@pytest.mark.parametrize(
    "body",
    [
        'urlpatterns = [path("old/", old)]\nreset = lambda: urlpatterns.clear()\nrun = reset\nrun()\n',
        RESET + "run = reset\nrun()\n",
        RESET + 'table = {"reset": reset}\ntable["reset"]()\n',
        RESET + "def relay():\n    reset()\n\n\nrelay()\n",
        RESET + "steps = (reset,)\nfor step in steps:\n    step()\n",
    ],
    ids=["lambda-alias", "function-alias", "dict-item", "called-by-another-function", "tuple-loop"],
)
def test_list_change_called_through_an_alias_is_not_settled(make_project: MakeProject, body: str) -> None:
    """`urlpatterns.clear()`를 담은 함수를 별칭으로 부르면 목록이 비었을 수 있다. `/old/`를 확정하지 않는다.

    `reset = lambda: urlpatterns.clear(); run = reset; run()`의 실제 목록은 `[]`다.
    """
    found, texts = pattern_rows(make_project, body)
    assert found == set()
    assert texts


def test_entries_added_after_an_aliased_call_are_static(make_project: MakeProject) -> None:
    """별칭 호출이 끝난 뒤에 더한 경로는 그 호출의 영향을 받지 않는다."""
    found, texts = pattern_rows(make_project, RESET + 'run = reset\nrun()\nurlpatterns += [path("new/", new)]\n')
    assert found == {("ANY", "/new/")}
    assert texts


def test_function_kept_for_later_marks_entries_added_afterwards(make_project: MakeProject) -> None:
    """다른 곳에 넘긴 함수는 나중에도 불릴 수 있다. 그 뒤에 더한 경로도 확정하지 않는다."""
    body = RESET + 'import atexit\n\natexit.register(reset)\nurlpatterns += [path("new/", new)]\n'
    found, texts = pattern_rows(make_project, body)
    assert found == set()
    assert texts


@pytest.mark.parametrize(
    "body",
    [
        'urlpatterns = [path("old/", old)]\nreset = lambda: urlpatterns.clear()\nrun = reset\n',
        'urlpatterns = [path("old/", old)]\n\n\ndef health(request): ...\n\n\n'
        'urlpatterns += [path("health/", health)]\nurlpatterns.pop(0)\n',
    ],
    ids=["alias-never-called", "local-view-function"],
)
def test_uncalled_function_does_not_change_the_list(make_project: MakeProject, body: str) -> None:
    """부르지 않은 별칭과 `path()`에 뷰로 넘긴 지역 함수는 목록을 바꾸지 않는다(대조 사례)."""
    found, texts = pattern_rows(make_project, body)
    assert found == {("ANY", "/health/" if "health" in body else "/old/")}
    assert texts == []
