"""PR #38 4차 재검토 회귀(H01 후보 중복): 여러 번 묶인 별칭의 후보는 대상 수만큼만, 단계 수에 비례한 일로 구한다.

함수 안에서 단계마다 `if`/`else`가 앞 단계의 GET·POST 별칭 두 개를 그대로 넘기거나 맞바꾸면, 마지막 이름에서 첫 이름으로
가는 길이 2^k개다. 길마다 후보를 복제하지 않고 같은 범위·이름의 계산을 공유하는지 합성 프로젝트로 고정한다.
"""

from __future__ import annotations

import ast

import pytest

from pythograph.graph.index import DefinitionIndex
from pythograph.graph.scope import Resolver
from pythograph.graph.values import ExternalValue
from pythograph.source.project import Project
from pythograph.source.symbols import SymbolTable
from tests.test_review_client_scope import MakeProject, document


def staged_aliases(stages: int) -> str:
    """GET·POST 별칭 두 개를 `stages`번 넘기거나 맞바꾼 뒤 마지막 별칭을 부르는 모듈 소스를 만든다.

    Args:
        stages: `if`/`else` 단계 수.

    Returns:
        모듈 소스.
    """
    lines = ["from requests import get, post", "", "", "def call(flag):", "    a0 = get", "    b0 = post"]
    for stage in range(1, stages + 1):
        before = stage - 1
        lines += [
            "    if flag:",
            f"        a{stage} = a{before}",
            f"        b{stage} = b{before}",
            "    else:",
            f"        a{stage} = b{before}",
            f"        b{stage} = a{before}",
        ]
    lines.append(f'    return a{stages}("https://api.test/x")')
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("stages", [1, 2, 4, 6, 8, 16, 30])
def test_staged_alias_candidates_stay_distinct_and_linear(make_project: MakeProject, stages: int) -> None:
    """서로 다른 대상이 둘이면 후보도 둘이고, 묶음을 따라간 횟수는 단계 수에 비례한다.

    길마다 후보를 복제하면 2·4·6·8단계의 목록이 4·16·64·256개로 늘고, 30단계는 끝나지 않는다.
    """
    root = make_project({"requirements.txt": "requests==2.32.3\n", "m.py": staged_aliases(stages)})
    project = Project.open(root)
    symbols = SymbolTable(project)
    index = DefinitionIndex(project, symbols, include_tests=False)
    resolver = Resolver(index, symbols)
    scope = index.definitions["m.py#call"]
    call = next(node for node in ast.walk(scope.node) if isinstance(node, ast.Call))
    followed = 0
    original = resolver._followed_candidates

    def counted(*args: object, **kwargs: object) -> object:
        """묶음을 따라간 횟수를 센다."""
        nonlocal followed
        followed += 1
        return original(*args, **kwargs)  # type: ignore[arg-type]

    resolver._followed_candidates = counted  # type: ignore[method-assign, assignment]
    found = resolver.callee_candidates(scope, call.func)
    assert found is not None
    assert len(found) == 2
    assert {value.dotted for value in found if isinstance(value, ExternalValue)} == {"requests.get", "requests.post"}
    assert followed <= 8 * stages + 8
    # 같은 질문을 다시 해도 같은 목록이다(순서 포함).
    assert resolver.callee_candidates(scope, call.func) == found


@pytest.mark.parametrize("stages", [2, 8, 30])
def test_staged_alias_call_keeps_the_method_unproven(make_project: MakeProject, stages: int) -> None:
    """후보를 줄여도 판정은 같다: 요청은 사실이고 동사는 GET·POST 가운데 무엇인지 모른다(`methodDynamic`)."""
    root = make_project({"requirements.txt": "requests==2.32.3\n", "m.py": staged_aliases(stages)})
    facts = document(["routes", "--role", "client"], root)["facts"]
    assert [(fact["channel"], fact["dynamic"], fact.get("methodDynamic")) for fact in facts] == [("/x", False, True)]
    assert all("method" not in fact or fact["method"] in (None, "ANY") for fact in facts)
