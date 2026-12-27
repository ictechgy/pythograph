"""PR #38 6차 재검토 회귀(H06, M05a, M05b, M06): 재대입한 호출 대상, 되풀이한 include, 별칭 전파 비용.

별칭 전파가 찾은 지역 함수 후보가 하나여도 실제 호출 대상은 다를 수 있다(`run = keep` 뒤 `run = list.clear`). 되풀이한
목록의 자리는 서로 다른 사본이지만 펼 때는 같은 선언을 한 번만 낸다. 길이가 같은 튜플 풀기는 자리끼리만 잇는다. 틀린
정적 사실이 없다는 것, 유효한 경로가 사라지지 않는다는 것, 바뀌지 않은 대조 사례가 그대로 확정된다는 것을 함께
고정한다.
"""

from __future__ import annotations

import ast

import pytest

from pythograph.routes.django.urlconf import _alias_edges, _spread_aliases
from tests.conftest import routes_document
from tests.test_rereview3_django_routes import coverage_texts
from tests.test_rereview4_django_routes import FUNCTION_VIEWS, PATTERN_HEAD, pattern_rows
from tests.test_review_django_routes import BASE, MakeProject

# ------------------------------------------------------------------ H06: 재대입한 호출 대상

#: 받은 목록을 읽기만 하는 지역 함수와 경로 하나다.
KEEP = 'def keep(xs):\n    return len(xs)\n\n\nurlpatterns = [path("old/", old)]\n'


@pytest.mark.parametrize(
    "call",
    [
        "run = keep\nrun = list.clear\nrun(urlpatterns)\n",
        "DEBUG = False\nrun = keep if DEBUG else list.clear\nrun(urlpatterns)\n",
        "run = keep\nagain = run\nrun = list.clear\nagain(urlpatterns)\n",
        "keep = list.clear\nkeep(urlpatterns)\n",
        "if old:\n    keep = list.clear\nkeep(urlpatterns)\n",
        "def swap():\n    global keep\n    keep = list.clear\n\n\nswap()\nkeep(urlpatterns)\n",
        "for run in (keep, list.clear):\n    run(urlpatterns)\n",
        "[keep(urlpatterns) for keep in (list.clear,)]\n",
        "run = keep\n[run(urlpatterns) for run in (list.clear,)]\n",
        "(lambda keep: keep(urlpatterns))(list.clear)\n",
    ],
    ids=[
        "alias-reassigned",
        "conditional-expression",
        "alias-of-a-reassigned-alias",
        "function-name-reassigned",
        "conditionally-reassigned",
        "global-reassigned",
        "loop-variable",
        "comprehension-variable",
        "comprehension-variable-over-an-alias",
        "lambda-parameter",
    ],
)
def test_call_through_an_unproven_name_may_remove_entries(make_project: MakeProject, call: str) -> None:
    """호출한 이름이 그 지역 함수 하나만 가리킨다고 증명하지 못하면 넘긴 목록의 항목을 확정하지 않는다.

    `run = keep` 뒤 `run = list.clear`의 `run(urlpatterns)`는 목록을 비운다(실제 `/old/`는 404). 별칭 전파가 `run`의
    후보로 `keep` 하나만 찾았다고 "더하기만 하는 지역 함수"로 읽으면 `ANY /old/`가 정적 사실로 남는다.
    """
    found, texts = pattern_rows(make_project, KEEP + call)
    assert found == set()
    assert texts


@pytest.mark.parametrize(
    "body",
    [
        KEEP + "keep(urlpatterns)\n",
        KEEP + "run = keep\nrun(urlpatterns)\n",
        KEEP + "run = keep\nagain = run\nagain(urlpatterns)\n",
        'keep = lambda xs: len(xs)\nurlpatterns = [path("old/", old)]\nkeep(urlpatterns)\n',
        'def add(xs):\n    xs.append(path("new/", new))\n\n\nurlpatterns = [path("old/", old)]\nadd(urlpatterns)\n',
    ],
    ids=["function", "alias", "alias-chain", "lambda", "appending-function"],
)
def test_call_of_a_proven_local_function_keeps_entries(make_project: MakeProject, body: str) -> None:
    """한 번 정의하고 다시 묶지 않은 지역 함수는 그 이름이나 한 번만 묶은 별칭으로 불러도 기존 항목을 남긴다."""
    found, _ = pattern_rows(make_project, body)
    assert ("ANY", "/old/") in found


# ------------------------------------------------------------------ M05a·M05b: 되풀이한 include와 빈 목록


def route_channels(make_project: MakeProject, body: str) -> tuple[list[object], list[str]]:
    """`PATTERN_HEAD` 뒤에 문장을 붙인 URLconf의 route-decl 경로를 낸 순서와 횟수 그대로 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: URLconf 문장.

    Returns:
        (경로 목록(중복 포함, 정렬), `route-coverage:` 한계 문장 목록).
    """
    files = {**BASE, "site_pkg/views.py": FUNCTION_VIEWS, "site_pkg/urls.py": PATTERN_HEAD + body}
    root = make_project(files)
    facts = routes_document(root)["facts"]
    assert isinstance(facts, list)
    return sorted(str(fact["channel"]) for fact in facts), coverage_texts(root)


#: 빈 `inner`를 `i/` 아래에, 그 `layer`를 `o/` 아래에 include하고 둘 다 `{count}`번 되풀이한 뒤 경로를 더한다.
NESTED = """from django.urls import include
inner = []
layer = [path("i/", include(inner))]
layer *= {count}
urlpatterns = [path("o/", include(layer))]
urlpatterns *= {count}
inner.append(path("ok/", old))
urlpatterns.append(path("tail/", new))
"""


@pytest.mark.parametrize("count", [2, 64])
def test_repeated_nested_include_is_expanded_once(make_project: MakeProject, count: int) -> None:
    """되풀이한 include는 나중에 바뀐 목록을 다시 실은 뒤에도 같은 선언이다. 경로를 한 번만 내고 뒤의 경로를 지킨다.

    자리마다 다른 사본이 하위 튜플까지 새로 받으면 정체로는 같은 선언인지 알 수 없다. 64번씩 되풀이한 두 단계가
    `/o/i/ok/`를 993번 내고 펼침 예산을 넘겨 `/tail/`을 잃는다.
    """
    channels, texts = route_channels(make_project, NESTED.format(count=count))
    assert channels == ["/o/i/ok/", "/tail/"]
    assert texts == []


def test_repeated_include_still_counts_list_slots(make_project: MakeProject) -> None:
    """자리의 수는 그대로 센다. 세 번 되풀이한 include에서 둘을 빼도 하나가 남는다."""
    body = (
        "from django.urls import include\n"
        'inner = [path("ok/", old)]\n'
        'urlpatterns = [path("o/", include(inner))]\n'
        "urlpatterns *= 3\n"
        "urlpatterns.pop()\n"
        "del urlpatterns[0]\n"
    )
    channels, texts = route_channels(make_project, body)
    assert channels == ["/o/ok/"]
    assert texts == []


@pytest.mark.parametrize("count", ["2", "4096", "1000000"])
def test_repeating_an_empty_list_leaves_it_empty(make_project: MakeProject, count: str) -> None:
    """빈 목록은 몇 번을 되풀이해도 비어 있다. 그 뒤에 더한 경로는 그대로 사실이다."""
    body = f'urlpatterns = []\nurlpatterns *= {count}\nurlpatterns.append(path("old/", old))\n'
    channels, texts = route_channels(make_project, body)
    assert channels == ["/old/"]
    assert texts == []


# ------------------------------------------------------------------ M06: 별칭 전파


def permutation(count: int) -> ast.Module:
    """지역 함수 `count`개를 한 번의 튜플 대입으로 역순 재배치하는 모듈을 만든다.

    Args:
        count: 함수 수.

    Returns:
        모듈 AST.
    """
    names = [f"f{index}" for index in range(count)]
    definitions = "".join(f"def {name}():\n    return None\n\n\n" for name in names)
    return ast.parse(definitions + ", ".join(names) + " = " + ", ".join(reversed(names)) + "\n")


@pytest.mark.parametrize("count", [16, 48, 400])
def test_tuple_unpacking_is_paired_by_position(count: int) -> None:
    """길이가 같은 튜플 풀기는 자리끼리만 잇는다. 이름 N개의 재배치는 간선 N개이고 이름마다 후보는 둘이다.

    모든 쌍을 이으면 간선이 N²개가 되고 이름마다 N개의 후보가 붙는다(48개에서 생성기 호출 287만 번).
    """
    tree = permutation(count)
    edges = _alias_edges(tree)
    assert sum(len(bound) for bound in edges.values()) == count
    functions = {node.name: [node] for node in tree.body if isinstance(node, ast.FunctionDef)}
    _spread_aliases(functions, edges)  # type: ignore[arg-type]
    assert {len(items) for items in functions.values()} == {2}
    assert [item.name for item in functions["f0"]] == ["f0", f"f{count - 1}"]


def test_alias_chain_reaches_every_name_once() -> None:
    """별칭 사슬과 순환은 닿는 이름마다 함수를 한 번씩만 싣는다."""
    tree = ast.parse("def f():\n    return None\n\n\na = f\nb = a\nc = b\na = c\nitems = [c, c]\nitems.append(a)\n")
    functions = {"f": [tree.body[0]]}
    _spread_aliases(functions, _alias_edges(tree))  # type: ignore[arg-type]
    assert sorted(functions) == ["a", "b", "c", "f", "items"]
    assert all(items == [tree.body[0]] for items in functions.values())


#: `urlpatterns`를 비우는 함수와 아무것도 하지 않는 함수다.
RESET = """urlpatterns = [path("old/", old)]


def reset():
    urlpatterns.clear()


def idle():
    return None


"""


@pytest.mark.parametrize(
    ("call", "kept"),
    [
        ("first, second = reset, idle\nsecond()\n", True),
        ("first, second = reset, idle\nfirst()\n", False),
        ("idle, reset = reset, idle\nidle()\n", False),
        ("first, *rest = reset, idle\nrest[0]()\n", False),
        ("pair = reset, idle\nfirst, second = pair\nsecond()\n", False),
    ],
    ids=["other-position", "same-position", "swapped", "starred", "unpacked-from-a-name"],
)
def test_unpacked_function_runs_only_from_its_position(make_project: MakeProject, call: str, kept: bool) -> None:
    """`first, second = reset, idle`의 `second()`는 `reset`을 부르지 않는다. 자리를 모르는 풀기는 넓게 의심한다."""
    found, texts = pattern_rows(make_project, RESET + call)
    assert found == ({("ANY", "/old/")} if kept else set())
    assert bool(texts) is not kept
