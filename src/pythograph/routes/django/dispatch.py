"""클래스 뷰의 `dispatch`에 걸린 동사 제한을 읽는 데 쓰는 클래스 본문 범위와 부모 위임 판정.

메서드 장식자는 클래스 본문을 실행하는 도중에 평가되므로 본문이 앞서 묶은 이름이 같은 이름의 모듈 변수를 가린다
(`ClassScope`). 재정의한 `dispatch`는 부모의 `dispatch`를 부를 때만 부모에 단 제한을 받는데, 일부 요청만 부모로 보내면
나머지 요청은 제한을 받지 않는다(`dispatch_reach`).
"""

from __future__ import annotations

import ast
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from pythograph.routes.class_body import (
    NAMESPACE_WRITES,
    own_bindings,
    statement_irregular_names,
    undecorated_scope_reads,
)

#: 정의한 함수·클래스다.
_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

#: 부모 `dispatch`에 이르는 정도다: 응답이 언제나 부모의 것, 전혀 부르지 않음, 알 수 없음(일부 요청만 부르거나 모양을
#: 모름).
ALWAYS, NEVER, UNKNOWN_REACH = "always", "never", "unknown"


@dataclass(frozen=True)
class ClassBinding:
    """클래스 본문이 이름 하나를 묶은 자리.

    Attributes:
        position: 묶은 본문 문장의 순번.
        value: 값 식. 정의이거나 값을 증명하지 못하면 None.
        definition: 본문 맨 위 함수·클래스 정의. 아니면 None.
    """

    position: int
    value: ast.expr | None = None
    definition: ast.stmt | None = None


class ClassScope:
    """클래스 본문의 이름 묶음을 문장 순서대로 조회한다."""

    def __init__(self, node: ast.ClassDef) -> None:
        """본문을 한 번 훑어 이름마다 묶은 자리를 모은다.

        Args:
            node: 클래스 정의.
        """
        self._found: dict[str, list[ClassBinding]] = {}
        shared = undecorated_scope_reads(node)
        for position, statement in enumerate(node.body):
            for name, value in _assigned(statement):
                # 본문이 다시 읽는 리스트는 제자리에서 바뀔 수 있어(`guards.append(…)`) 적힌 값을 믿지 않는다.
                proven = not (isinstance(value, ast.List) and name in shared)
                self._bind(name, ClassBinding(position, value if proven else None))
            for name in statement_irregular_names(statement):
                self._bind(name, ClassBinding(position))
            if isinstance(statement, _DEFINITIONS):
                self._bind(statement.name, ClassBinding(position, definition=statement))

    def _bind(self, name: str, binding: ClassBinding) -> None:
        """이름의 묶음을 더한다. 같은 문장이 다시 묶으면 뒤 판정이 앞 판정을 바꾼다.

        Args:
            name: 이름.
            binding: 묶음.
        """
        found = self._found.setdefault(name, [])
        if found and found[-1].position == binding.position:
            found.pop()
        found.append(binding)

    def read(self, name: str, position: int) -> ClassBinding | None:
        """본문의 `position`번째 문장을 실행하기 직전에 이름이 가리키는 묶음을 구한다.

        Args:
            name: 이름.
            position: 읽는 문장의 순번(본문 길이면 본문이 끝난 뒤).

        Returns:
            묶음, 본문이 그때까지 묶지 않았으면 None(바깥 범위의 이름이다).
        """
        found = self._last(name, position)
        wild = self._last(NAMESPACE_WRITES, position)
        if wild is not None and (found is None or found.position <= wild.position):
            return ClassBinding(wild.position)  # `vars()`·`exec(…)`가 어떤 이름이든 바꿀 수 있다.
        return found

    def _last(self, name: str, position: int) -> ClassBinding | None:
        """`position` 앞의 마지막 묶음을 이분 탐색으로 찾는다.

        Args:
            name: 이름.
            position: 문장 순번.

        Returns:
            묶음 또는 None.
        """
        found = self._found.get(name, [])
        index = bisect_left(found, position, key=lambda binding: binding.position)
        return found[index - 1] if index else None


@dataclass(frozen=True)
class Place:
    """식을 평가하는 자리.

    Attributes:
        path: 모듈 경로.
        scope: 클래스 본문에서 평가하면 그 본문의 범위, 모듈 범위면 None.
        position: 평가하는 본문 문장의 순번.
    """

    path: str
    scope: ClassScope | None = None
    position: int = 0

    def local(self, expr: ast.expr) -> ClassBinding | None:
        """이름·속성 식의 뿌리 이름을 클래스 본문이 묶었으면 그 묶음을 돌려준다.

        Args:
            expr: 식.

        Returns:
            묶음, 클래스 본문의 이름이 아니면 None.
        """
        while isinstance(expr, ast.Attribute):
            expr = expr.value
        if self.scope is None or not isinstance(expr, ast.Name):
            return None
        return self.scope.read(expr.id, self.position)


@dataclass(frozen=True)
class Restriction:
    """장식자들이 함께 좁히는 동사.

    Attributes:
        allowed: 허용 동사(대문자), 좁히지 않으면 None.
        uncertain: 좁히지만 읽지 못한 장식자가 있는지.
    """

    allowed: tuple[str, ...] | None = None
    uncertain: bool = False

    def narrows(self) -> bool:
        """동사를 좁히거나 좁힐 수 있는지 본다.

        Returns:
            그렇다면 True.
        """
        return self.uncertain or self.allowed is not None

    def and_(self, other: Restriction) -> Restriction:
        """두 제한을 모두 지난 동사(교집합)를 구한다.

        Args:
            other: 다른 제한.

        Returns:
            합친 제한(앞 제한의 동사 순서).
        """
        if self.allowed is None or other.allowed is None:
            allowed = other.allowed if self.allowed is None else self.allowed
        else:
            kept = frozenset(other.allowed)
            allowed = tuple(method for method in self.allowed if method in kept)
        return Restriction(allowed, self.uncertain or other.uncertain)


@dataclass(frozen=True)
class DispatchFacts:
    """클래스 하나가 `dispatch`에 더하는 것.

    Attributes:
        restriction: 클래스 장식자와 본문 `dispatch`의 장식자가 좁히는 동사.
        reach: 부모의 `dispatch`에 이르는 정도(`ALWAYS`·`NEVER`·`UNKNOWN_REACH`).
        node: 클래스 정의(기억한 결과의 키가 재사용되지 않게 붙잡는다).
    """

    restriction: Restriction
    reach: str
    node: ast.ClassDef = field(repr=False)


def _assigned(statement: ast.stmt) -> list[tuple[str, ast.expr]]:
    """본문 문장이 맨 위에서 이름에 대입하는 (이름, 값 식)을 돌려준다.

    Args:
        statement: 본문 문장.

    Returns:
        (이름, 값 식) 목록.
    """
    if isinstance(statement, ast.Assign):
        return [(target.id, statement.value) for target in statement.targets if isinstance(target, ast.Name)]
    if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.value is not None:
        return [(statement.target.id, statement.value)]
    return []


def dispatch_reach(
    function: ast.FunctionDef | ast.AsyncFunctionDef, owner: str, is_external: Callable[[ast.expr], bool]
) -> str:
    """재정의한 `dispatch`가 부모의 `dispatch`에 이르는 정도를 정한다.

    값을 돌려주는 모든 `return`이 받은 요청을 그대로 넘긴 `super().dispatch(request, …)`의 응답이면 `ALWAYS`다. 예외로
    끝나거나 값 없이 끝나는 경로는 정상 응답이 아니라 따지지 않는다. 부모의 `dispatch`를 가리키지 않으면
    (`super().setup(…)`만 부르거나 `View.dispatch(self, …)`처럼 프레임워크 구현으로 바로 가면) `NEVER`다. 조건부로 다른
    응답을 돌려주거나 요청의 동사를 바꾸거나 모양을 모르면 `UNKNOWN_REACH`다.

    Args:
        function: `dispatch` 정의.
        owner: 정의한 클래스 이름.
        is_external: 식이 프로젝트 밖 이름인지 보는 함수.

    Returns:
        `ALWAYS`·`NEVER`·`UNKNOWN_REACH`.
    """
    nodes = [node for statement in function.body for node in ast.walk(statement)]
    if not _mentions_parent(nodes, owner, is_external):
        return NEVER
    own = list(_own_nodes(function))
    if any(isinstance(node, (ast.Yield, ast.YieldFrom)) or _changes_method(node) for node in own):
        return UNKNOWN_REACH
    bound = Counter(
        name for node in own for name in ([node.name] if isinstance(node, _DEFINITIONS) else own_bindings(node))
    )
    returns = [node.value for node in own if isinstance(node, ast.Return) and node.value is not None]
    responses = Counter(
        node.targets[0].id
        for node in own
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and _delegates(node.value, function, owner, bound)
    )
    always = bool(returns) and all(
        _delegates(value, function, owner, bound)
        or (isinstance(value, ast.Name) and 0 < bound[value.id] == responses[value.id])
        for value in returns
    )
    return ALWAYS if always else UNKNOWN_REACH


def _own_nodes(function: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[ast.AST]:
    """함수 본문의 노드를 낸다. 안쪽 정의·람다는 그 노드만 내고 본문으로 들어가지 않는다.

    Args:
        function: 함수 정의.

    Returns:
        노드 반복자.
    """
    pending: list[ast.AST] = list(function.body)
    while pending:
        current = pending.pop()
        yield current
        if not isinstance(current, (*_DEFINITIONS, ast.Lambda)):
            pending.extend(ast.iter_child_nodes(current))


def _mentions_parent(nodes: list[ast.AST], owner: str, is_external: Callable[[ast.expr], bool]) -> bool:
    """함수가 부모의 `dispatch`를 부를 수 있는지 본다.

    `super()`는 `dispatch` 아닌 속성을 읽을 때만 무관하다. 그 밖의 쓰임(`parent = super()`, `getattr(super(), name)`)은
    부모의 `dispatch`에 이를 수 있다.

    Args:
        nodes: 본문의 모든 노드.
        owner: 정의한 클래스 이름.
        is_external: 식이 프로젝트 밖 이름인지 보는 함수.

    Returns:
        부를 수 있으면 True.
    """
    unrelated: set[int] = set()
    for node in nodes:
        if not isinstance(node, ast.Attribute):
            continue
        if node.attr == "dispatch":
            if not is_external(node.value):
                return True
        elif _is_super(node.value, owner) and isinstance(node.value, ast.Call):
            unrelated.add(id(node.value.func))
    return any(
        (isinstance(node, ast.Name) and node.id == "super" and id(node) not in unrelated)
        or (isinstance(node, ast.Constant) and node.value == "dispatch")
        for node in nodes
    )


def _is_super(node: ast.expr, owner: str) -> bool:
    """식이 다음 클래스를 가리키는 `super()`나 `super(<정의한 클래스>, self)`인지 본다.

    Args:
        node: 식.
        owner: 정의한 클래스 이름.

    Returns:
        맞으면 True.
    """
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "super"):
        return False
    return not node.args or (isinstance(node.args[0], ast.Name) and node.args[0].id == owner)


def _changes_method(node: ast.AST) -> bool:
    """노드가 요청의 동사를 바꿀 수 있는지 본다(`request.method = "POST"`, `setattr(…)`).

    Args:
        node: 구문 노드.

    Returns:
        그렇다면 True.
    """
    if isinstance(node, ast.Attribute):
        return node.attr == "method" and not isinstance(node.ctx, ast.Load)
    return isinstance(node, ast.Name) and node.id == "setattr"


def _delegates(
    value: ast.expr, function: ast.FunctionDef | ast.AsyncFunctionDef, owner: str, bound: Counter[str]
) -> bool:
    """식이 받은 요청을 그대로 넘긴 `super().dispatch(request, …)` 호출인지 본다.

    Args:
        value: 식.
        function: `dispatch` 정의.
        owner: 정의한 클래스 이름.
        bound: 함수가 다시 묶는 이름의 수.

    Returns:
        맞으면 True.
    """
    call = value.value if isinstance(value, ast.Await) else value
    if not (
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "dispatch"
        and _is_super(call.func.value, owner)
        and call.args
    ):
        return False
    first = call.args[0]
    positional = [*function.args.posonlyargs, *function.args.args]
    if isinstance(first, ast.Starred):
        rest = function.args.vararg
        name = rest.arg if rest is not None and len(positional) == 1 else None
        first = first.value
    else:
        name = positional[1].arg if len(positional) > 1 else None
    return isinstance(first, ast.Name) and first.id == name and not bound[first.id]
