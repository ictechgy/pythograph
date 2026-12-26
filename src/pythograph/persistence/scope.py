"""함수 범위 도우미: 감싸는 선언의 심볼 id와 함수 안 지역 이름 묶음.

사실의 `symbol`은 사실을 담은 가장 안쪽 함수·클래스 선언이며 routes와 같은 id 규칙
(`<경로>#<어휘적 점 경로>`, `<locals>` 없음)을 쓴다. 람다·컴프리헨션은 투명하다. 모듈 수준 문장에는 symbol이
없다.

지역 이름 묶음은 흐름을 따지지 않는 근사다. 한 함수 안에서 이름이 서로 다른 값으로 두 번 이상 묶이면 모르는
값으로 본다(추측하지 않는다).

이름의 소유 범위는 파이썬 규칙을 따른다. 중첩 함수·클래스·람다의 본문은 바깥 함수의 묶음이 아니고, 람다 매개변수와
바깥 함수의 지역 이름·매개변수(클로저)는 철자가 같은 모듈 이름을 가린다. 가려진 이름은 값을 모르는 묶음으로 돌려줘서
호출자가 모듈 상수·모듈 모델로 바꿔 읽지 않게 한다.

두 가지는 범위 경계를 넘는다. 중첩 함수가 `nonlocal`로 선언한 이름의 쓰기는 그 이름을 가진 바깥 함수의 묶음이다
(`def reset(): nonlocal SQL; SQL = …`은 바깥 `SQL`을 바꾼다). 컴프리헨션·생성식의 반복 대상은 그 식 안에서만 보이는
이름이라 모듈·클래스 수준의 식에서도 철자가 같은 바깥 이름을 가린다(첫 반복 대상 식만 바깥 범위에서 평가된다).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from functools import cached_property

from pythograph.source.symbols import ModuleIndex, symbol_id

#: 함수 정의 노드 타입이다.
FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef

#: 컴프리헨션·생성식 노드 타입이다. 반복 대상을 자기 범위에 묶는다.
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

#: 이름을 묶는 범위 노드 타입이다(함수 정의, 람다, 컴프리헨션·생성식).
ScopeNode = (
    ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda | ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp
)

#: 바깥 범위의 묶음을 그대로 읽는 범위다(정의된 자리에서 바로 평가되는 일이 많다).
_TRANSPARENT = (ast.Lambda, *_COMPREHENSIONS)


@dataclass(frozen=True)
class Binding:
    """지역 이름 하나의 묶음.

    Attributes:
        kind: `assign`(대입 값), `with`(문맥 관리자 식), `for`(반복 대상 식), `param`(매개변수).
        value: 값 식(`param`이면 주석 식이나 None).
        is_self: 메서드의 첫 매개변수(`self`)인지.
    """

    kind: str
    value: ast.expr | None
    is_self: bool = False


#: 바깥 함수·람다가 묶어 클로저로 읽는 이름의 묶음이다. 값은 호출 시점에 달려 있어 모른다.
_CAPTURED = Binding("param", None)


class ModuleScopes:
    """모듈 하나의 감싸는 선언과 지역 이름 묶음을 계산한다."""

    def __init__(self, index: ModuleIndex) -> None:
        """도우미를 만든다.

        Args:
            index: 모듈 색인(부모 관계 포함).
        """
        self.index = index
        self._locals: dict[ast.AST, dict[str, list[Binding]]] = {}

    @cached_property
    def nodes(self) -> tuple[ast.AST, ...]:
        """모듈 전체 노드를 `ast.walk` 순서로 한 번만 펼쳐 둔다.

        ORM 사용·SQL 텍스트·import 판독이 모듈마다 각자 `ast.walk`를 돌면 같은 트리를 여러 번 순회한다(대형 프로젝트
        schema 실행 시간의 큰 몫). 순서가 같으므로 사실과 출력 바이트는 바뀌지 않는다. 모듈 하나를 다 읽으면 이
        도우미와 함께 버려져 메모리가 실행 동안 쌓이지 않는다.

        Returns:
            너비 우선 순서의 노드.
        """
        return tuple(ast.walk(self.index.module.tree))

    @property
    def path(self) -> str:
        """모듈 경로를 돌려준다.

        Returns:
            프로젝트 상대 경로.
        """
        return self.index.module.path

    def enclosing_definition(self, node: ast.AST) -> ast.AST | None:
        """노드를 담은 가장 안쪽 함수·클래스 정의를 돌려준다(노드 자신은 제외).

        Args:
            node: 구문 노드.

        Returns:
            정의 노드 또는 None(모듈 수준).
        """
        current = self.index.parents.get(node)
        while current is not None:
            if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                return current
            current = self.index.parents.get(current)
        return None

    def enclosing_function(self, node: ast.AST) -> ScopeNode | None:
        """노드를 담은 가장 안쪽 이름 범위(함수·람다·컴프리헨션)를 돌려준다. 사이에 클래스가 있으면 None이다.

        람다와 컴프리헨션은 선언 심볼에는 투명하지만(`symbol_for`) 이름 범위다. 람다 매개변수와 컴프리헨션의 반복
        대상은 바깥 이름을 가린다.

        Args:
            node: 구문 노드.

        Returns:
            범위 노드 또는 None.
        """
        return self._climb(node, stop_at_class=True)

    def _outer_scope(self, scope: ast.AST) -> ScopeNode | None:
        """범위를 감싸는 다음 이름 범위를 돌려준다. 클래스 본문은 안쪽 함수의 이름 범위가 아니므로 건너뛴다.

        Args:
            scope: 범위 노드.

        Returns:
            바깥 범위 노드 또는 None(모듈까지 없다).
        """
        return self._climb(scope, stop_at_class=False)

    def _climb(self, node: ast.AST, stop_at_class: bool) -> ScopeNode | None:
        """부모를 따라 올라가며 처음 만나는 이름 범위를 찾는다.

        컴프리헨션의 첫 반복 대상 식(`[… for x in FIRST]`의 `FIRST`)은 컴프리헨션 범위가 아니라 바깥 범위에서
        평가되므로, 그 자리에서 올라온 노드에는 그 컴프리헨션을 범위로 치지 않는다.

        Args:
            node: 시작 노드(자신은 제외).
            stop_at_class: 클래스 정의를 만나면 None으로 끝낼지(아니면 건너뛴다).

        Returns:
            범위 노드 또는 None.
        """
        below: ast.AST | None = None
        child = node
        current = self.index.parents.get(node)
        while current is not None:
            if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                return current
            if isinstance(current, _COMPREHENSIONS):
                first = current.generators[0]
                if not (child is first and below is first.iter):
                    return current
            elif stop_at_class and isinstance(current, ast.ClassDef):
                return None
            below, child = child, current
            current = self.index.parents.get(current)
        return None

    def symbol_for(self, node: ast.AST) -> str | None:
        """사실을 담은 선언의 심볼 id를 돌려준다.

        Args:
            node: 사실 근거 노드.

        Returns:
            `<경로>#<점 경로>` 또는 None.
        """
        definition = self.enclosing_definition(node)
        if definition is None:
            return None
        return symbol_id(self.path, self.index.qualname(definition))

    def owner_class(self, function: ScopeNode) -> ast.ClassDef | None:
        """메서드를 정의한 클래스를 돌려준다.

        Args:
            function: 함수 정의.

        Returns:
            바로 바깥 클래스 또는 None.
        """
        parent = self.index.parents.get(function)
        return parent if isinstance(parent, ast.ClassDef) else None

    def _own(self, scope: ScopeNode) -> dict[str, list[Binding]]:
        """범위 하나가 직접 묶는 이름을 돌려준다(캐시).

        Args:
            scope: 함수 정의·람다.

        Returns:
            이름 → 묶음 목록.
        """
        if scope not in self._locals:
            self._locals[scope] = _collect_locals(scope, self.owner_class(scope) is not None)
        return self._locals[scope]

    def bindings(self, function: ScopeNode, name: str) -> list[Binding]:
        """범위에서 보이는 지역 이름의 모든 묶음을 돌려준다.

        범위가 직접 묶지 않은 이름은 바깥 범위를 따라간다. 람다 본문은 정의된 자리에서 바로 읽는 경우가 많아 감싸는
        함수의 묶음을 그대로 돌려주고(람다 매개변수가 가리면 그 묶음), 중첩 함수가 바깥 함수의 이름을 읽으면(클로저)
        호출 시점의 값을 모르므로 값 없는 묶음을 돌려준다. 어느 쪽이든 모듈 이름으로 넘어가지 않는다.

        Args:
            function: 함수 정의·람다.
            name: 이름.

        Returns:
            묶음 목록(모듈까지 묶이지 않으면 빈 목록).
        """
        own = self._own(function).get(name)
        if own:
            return own
        outer = self._outer_scope(function)
        if isinstance(function, _TRANSPARENT):
            return self.bindings(outer, name) if outer is not None else []
        while outer is not None:
            if self._own(outer).get(name):
                return [_CAPTURED]
            outer = self._outer_scope(outer)
        return []

    def local(self, function: ScopeNode, name: str) -> Binding | None:
        """함수 안 지역 이름의 유일한 묶음을 돌려준다.

        Args:
            function: 함수 정의.
            name: 이름.

        Returns:
            묶음, 없거나 여러 개면 None.
        """
        found = self.bindings(function, name)
        return found[0] if len(found) == 1 else None

    def binds_locally(self, function: ScopeNode, name: str) -> bool:
        """이름이 함수나 그 바깥 함수에서 묶이는지(유일하든 아니든) 돌려준다. 모듈 이름을 가리는지 판정용이다.

        Args:
            function: 함수 정의.
            name: 이름.

        Returns:
            묶이면 True.
        """
        return bool(self.bindings(function, name))


def _collect_locals(function: ScopeNode, is_method: bool) -> dict[str, list[Binding]]:
    """함수·람다의 매개변수와 본문(중첩 함수·클래스·람다 제외)의 이름 묶음을 모은다.

    Args:
        function: 함수 정의·람다.
        is_method: 클래스 본문의 메서드인지(첫 매개변수가 `self`).

    Returns:
        이름 → 묶음 목록.
    """
    found: dict[str, list[Binding]] = {}
    if isinstance(function, _COMPREHENSIONS):
        for generator in function.generators:
            for name, binding in _target_bindings(generator.target, Binding("for", generator.iter)):
                _bind(found, name, binding)
        return found
    arguments = [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]
    decorators = [] if isinstance(function, ast.Lambda) else function.decorator_list
    static = any(isinstance(item, ast.Name) and item.id == "staticmethod" for item in decorators)
    plain = not isinstance(function, ast.Lambda) and not static and not _is_classmethod(function)
    for position, argument in enumerate(arguments):
        is_self = is_method and plain and position == 0
        _bind(found, argument.arg, Binding("param", argument.annotation, is_self))
    for variadic in (function.args.vararg, function.args.kwarg):
        if variadic is not None:
            _bind(found, variadic.arg, Binding("param", None))
    own = _body_nodes(function)
    for node in own:
        for name, binding in _node_bindings(node):
            _bind(found, name, binding)
    for name in _nonlocal_writes(function, own):
        if name in found:
            _bind(found, name, Binding("assign", None))
    return found


def _nonlocal_writes(function: FunctionNode | ast.Lambda, own: list[ast.AST]) -> set[str]:
    """중첩 함수가 `nonlocal`로 선언한 이름을 모은다.

    `nonlocal NAME`을 선언한 안쪽 함수의 대입은 그 이름을 가진 바깥 함수의 지역 변수를 바꾼다. 안쪽 함수가 언제
    몇 번 불리는지 모르므로, 그 이름을 직접 묶는 바깥 함수에서는 값을 모르는 묶음을 하나 더한다(유일한 대입으로
    읽히지 않는다). 사이에 같은 이름을 묶는 함수가 더 있으면 실제 소유자는 그 함수지만, 더 바깥 함수에도 모르는
    묶음을 더하는 쪽은 사실을 줄일 뿐 거짓 사실을 만들지 않는다.

    Args:
        function: 함수 정의·람다.
        own: 이 범위가 직접 가진 노드(`_body_nodes`). 여기의 `nonlocal`은 이 함수가 더 바깥 이름을 쓰는 선언이다.

    Returns:
        이름 집합.
    """
    direct = {id(node) for node in own}
    names: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Nonlocal) and id(node) not in direct:
            names.update(node.names)
    return names


def _is_classmethod(function: FunctionNode) -> bool:
    """`@classmethod` 장식자가 있는지 본다.

    Args:
        function: 함수 정의.

    Returns:
        있으면 True.
    """
    return any(isinstance(item, ast.Name) and item.id == "classmethod" for item in function.decorator_list)


def _bind(found: dict[str, list[Binding]], name: str, binding: Binding) -> None:
    """묶음을 더한다.

    Args:
        found: 이름 → 묶음 목록.
        name: 이름.
        binding: 새 묶음.
    """
    found.setdefault(name, []).append(binding)


def _body_nodes(function: FunctionNode | ast.Lambda) -> list[ast.AST]:
    """함수·람다 본문의 노드를 모은다. 중첩 함수·클래스·람다는 노드 자신만 담고 그 안은 보지 않는다.

    중첩 정의의 본문은 다른 이름 범위다. 본문 첫 단계의 문장이 중첩 정의여도 같다(안쪽 함수의 `SQL = …`이 바깥 함수의
    지역 이름이 되지 않는다). 정의 노드 자신은 담아서 `def name`·`class name`이 묶는 이름을 읽게 한다.

    Args:
        function: 함수 정의·람다.

    Returns:
        노드 목록.
    """
    nodes: list[ast.AST] = []
    pending: list[ast.AST] = [function.body] if isinstance(function, ast.Lambda) else list(function.body)
    while pending:
        node = pending.pop()
        nodes.append(node)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        pending.extend(ast.iter_child_nodes(node))
    return nodes


def _node_bindings(node: ast.AST) -> list[tuple[str, Binding]]:
    """노드 하나가 만드는 이름 묶음을 돌려준다.

    Args:
        node: 구문 노드.

    Returns:
        (이름, 묶음) 목록. 구조 분해·속성 대상은 모르는 값으로 묶는다.
    """
    if isinstance(node, ast.Assign):
        return [pair for target in node.targets for pair in _target_bindings(target, Binding("assign", node.value))]
    if isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
        value = node.value if not isinstance(node, ast.AugAssign) else None
        return _target_bindings(node.target, Binding("assign", value))
    if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
        return _target_bindings(node.target, Binding("for", node.iter))
    if isinstance(node, ast.withitem) and node.optional_vars is not None:
        return _target_bindings(node.optional_vars, Binding("with", node.context_expr))
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return [((alias.asname or alias.name).split(".")[0], Binding("assign", None)) for alias in node.names]
    if isinstance(node, ast.ExceptHandler) and node.name:
        return [(node.name, Binding("assign", None))]
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        return [(name, Binding("assign", None)) for name in node.names]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        # 함수 안의 `def name`·`class name`도 지역 이름이다(값은 따라가지 않는다).
        return [(node.name, Binding("assign", None))]
    return []


def conditional_names(body: list[ast.stmt]) -> set[str]:
    """클래스 본문에서 직접 대입이 아닌 문장이 묶거나 지우는 이름을 모은다.

    `if`·`try`·`for`·`with`·`match` 블록 안의 대입, `+=`, `del`, import가 묶는 이름은 실행 경로에 따라 값이 달라진다.
    본문 첫 단계의 단순 대입만 읽는 판독(`__tablename__`·`Meta.db_table`)이 이런 이름을 확정 값으로 쓰지 않게 한다.
    중첩 함수·클래스·람다의 본문은 다른 범위라 보지 않는다(정의 이름 자체는 묶인다).

    Args:
        body: 클래스 본문 문장.

    Returns:
        이름 집합.
    """
    names: set[str] = set()
    direct = (ast.Assign, ast.AnnAssign, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Expr, ast.Pass)
    pending: list[ast.AST] = [statement for statement in body if not isinstance(statement, direct)]
    while pending:
        node = pending.pop()
        if isinstance(node, ast.Lambda):
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        pending.extend(ast.iter_child_nodes(node))
    return names


def _target_bindings(target: ast.expr, binding: Binding) -> list[tuple[str, Binding]]:
    """대입 대상의 이름 묶음을 만든다. 튜플 구조 분해 원소는 값을 모르는 묶음이다.

    Args:
        target: 대입 대상 식.
        binding: 단일 이름일 때의 묶음.

    Returns:
        (이름, 묶음) 목록.
    """
    if isinstance(target, ast.Name):
        return [(target.id, binding)]
    if isinstance(target, (ast.Tuple, ast.List)):
        unknown = Binding(binding.kind, None)
        return [pair for element in target.elts for pair in _target_bindings(element, unknown)]
    if isinstance(target, ast.Starred):
        return _target_bindings(target.value, Binding(binding.kind, None))
    return []
