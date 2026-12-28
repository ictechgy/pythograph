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

식을 평가하는 범위는 식이 적힌 자리가 아니라 실행되는 자리다. 정의의 머리(매개변수 기본값·주석, 장식자, 클래스의
기반·키워드)는 `def`·`class` 문장을 실행하는 바깥 범위에서 평가된다: `def inner(d=cur.execute(SQL)): SQL = "…"`의
기본값은 `inner`의 지역 `SQL`이 아니라 바깥의 `SQL`을 읽고, 그 사실의 선언도 바깥 함수다. 클래스 본문은 이름 범위다:
본문 문장과 본문 컴프리헨션의 첫 반복 대상 식은 클래스가 묶은 이름을 먼저 읽는다(그 밖의 컴프리헨션 부분과 메서드
본문은 클래스 이름을 보지 못한다).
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

#: 이름을 묶는 범위 노드 타입이다(함수 정의, 람다, 컴프리헨션·생성식, 클래스 본문).
ScopeNode = (
    ast.FunctionDef
    | ast.AsyncFunctionDef
    | ast.Lambda
    | ast.ListComp
    | ast.SetComp
    | ast.DictComp
    | ast.GeneratorExp
    | ast.ClassDef
)

#: 바깥 범위의 묶음을 그대로 읽는 범위다(정의된 자리에서 바로 평가되는 일이 많다). 클래스 본문은 `class` 문장을
#: 실행할 때 바로 평가되므로 자기가 묶지 않은 이름은 그때의 바깥 값을 읽는다.
_TRANSPARENT = (ast.Lambda, ast.ClassDef, *_COMPREHENSIONS)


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
        child = node
        current = self.index.parents.get(node)
        while current is not None:
            if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and _in_body(current, child):
                return current
            child, current = current, self.index.parents.get(current)
        return None

    def enclosing_function(self, node: ast.AST) -> ScopeNode | None:
        """노드를 평가하는 가장 안쪽 이름 범위(함수·람다·컴프리헨션·클래스 본문)를 돌려준다.

        람다와 컴프리헨션은 선언 심볼에는 투명하지만(`symbol_for`) 이름 범위다. 람다 매개변수와 컴프리헨션의 반복
        대상은 바깥 이름을 가린다. 클래스 본문에 바로 놓인 식은 그 클래스가 범위다(클래스가 묶은 이름이 모듈 이름을
        가린다). 정의의 머리에 놓인 식은 그 정의가 아니라 바깥 범위에서 평가된다.

        Args:
            node: 구문 노드.

        Returns:
            범위 노드 또는 None(모듈 수준).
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

        정의의 머리(기본값·주석·장식자·기반)에서 올라온 노드에도 그 정의를 범위로 치지 않는다(`_in_body`).

        Args:
            node: 시작 노드(자신은 제외).
            stop_at_class: 클래스 본문에서 올라왔을 때 그 클래스를 범위로 돌려줄지(아니면 건너뛴다. 클래스 본문은
                안쪽 함수의 이름 범위가 아니다).

        Returns:
            범위 노드 또는 None.
        """
        below: ast.AST | None = None
        child = node
        current = self.index.parents.get(node)
        while current is not None:
            if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                if _in_body(current, child):
                    return current
            elif isinstance(current, _COMPREHENSIONS):
                first = current.generators[0]
                if not (child is first and below is first.iter):
                    return current
            elif stop_at_class and isinstance(current, ast.ClassDef) and _in_body(current, child):
                return current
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

        클래스 본문이 한 번이라도 묶는 이름은 다르다. 그 이름의 읽기는 클래스 이름공간에 없으면 감싸는 함수를 거치지
        않고 모듈 전역으로 간다. 그래서 묶었다가 지운 이름(`_class_locals`가 빈 목록으로 남긴다)은 바깥 함수의 묶음을
        따라가지 않고 빈 목록을 돌려준다(호출자가 모듈 이름으로 읽는다).

        Returns:
            묶음 목록(모듈까지 묶이지 않으면 빈 목록).
        """
        own = self._own(function).get(name)
        if own:
            return own
        if own is not None:
            # 클래스 본문이 묶었다가 `del`로 지운 이름이다. 클래스 본문의 이름 읽기(`LOAD_NAME`)는 클래스 이름공간에
            # 없으면 감싸는 함수의 지역을 건너뛰고 곧바로 모듈 전역을 읽는다.
            return []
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
    if isinstance(function, ast.ClassDef):
        return _class_locals(function)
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


#: 클래스 본문 첫 단계에 있으면 반드시 실행되어 이름을 묶는 문장이다(`for`·`with`·`try`는 실행 경로에 따라 다르다).
_UNCONDITIONAL = (
    ast.Assign,
    ast.AnnAssign,
    ast.AugAssign,
    ast.Import,
    ast.ImportFrom,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
)


def _in_body(definition: ast.AST, child: ast.AST) -> bool:
    """정의의 직계 자식이 본문에 속하는지 본다(머리의 식은 정의를 실행하는 바깥 범위에서 평가된다).

    Args:
        definition: 함수·클래스 정의 또는 람다.
        child: 정의의 직계 자식 노드.

    Returns:
        본문 문장(람다면 본문 식)이면 True, 매개변수 기본값·주석·장식자·기반·키워드면 False.
    """
    # 함수·클래스 정의의 직계 자식 가운데 문장은 본문뿐이다. 본문을 훑으면 문장 수의 제곱이 든다.
    return child is definition.body if isinstance(definition, ast.Lambda) else isinstance(child, ast.stmt)


def _class_locals(node: ast.ClassDef) -> dict[str, list[Binding]]:
    """클래스 본문이 묶는 이름을 모은다.

    클래스 본문은 위에서 아래로 한 번 실행되고, 아직 묶지 않은 이름은 바깥(모듈) 값을 읽는다. 그래서 이름을 처음 묶는
    문장보다 앞에서 그 이름을 읽는 자리가 있으면 그 읽기가 클래스 값인지 바깥 값인지 흐름 없이는 정하지 못한다. 그런
    이름에는 값을 모르는 묶음을 하나 더해 유일한 대입으로 읽히지 않게 한다.

    함수와 달리 클래스 본문은 실행되지 않은 대입의 이름도 바깥에서 읽는다(`if False: SQL = …` 뒤의 `SQL`은 모듈
    값이다). 그래서 본문 첫 단계의 문장이 아닌 자리(`if`·`try`·반복·`with` 블록, 식 안의 `:=`)에서 묶은 이름과
    `del`로 지운 이름도 값을 모르는 묶음을 더한다. 본문 첫 단계의 `del`이 그 이름의 마지막 묶음보다 뒤에 있고 모든
    읽기가 그 뒤에 있을 때만 클래스 값이 없다고 보고 묶음을 비운다. 반대로 본문 첫 단계의 대입이 그 이름의 마지막
    묶음이고 모든 읽기가 그 문장 뒤에 있으면, 앞선 조건부 묶음·패턴 캡처·대입은 덮어쓰였으므로 그 대입 하나만 남긴다
    (`match cfg: case {"sql": SQL}: pass` 뒤의 `SQL = "select …"`). 이름은 빈 목록으로 남긴다. 클래스 본문이 한 번이라도
    묶은 이름은 지운 뒤에도 감싸는 함수의 지역이 아니라 모듈 전역을 읽기 때문이다(`ModuleScopes.bindings`). 본문이 한
    번도 묶지 않은 이름만 감싸는 함수의 묶음을 따라간다.

    Args:
        node: 클래스 정의.

    Returns:
        이름 → 묶음 목록(묶었다가 지워 클래스 값이 없는 이름은 빈 목록).
    """
    found: dict[str, list[Binding]] = {}
    first_bound: dict[str, tuple[int, int]] = {}
    last_bound: dict[str, tuple[int, int]] = {}
    uncertain: set[str] = set()
    own = _body_nodes(node)
    direct = {id(statement) for statement in node.body if isinstance(statement, _UNCONDITIONAL)}
    for item in own:
        for name, binding in _node_bindings(item):
            _bind(found, name, binding)
            position = _position(item)
            first_bound[name] = min(first_bound.get(name, position), position)
            last_bound[name] = max(last_bound.get(name, position), position)
            if id(item) not in direct:
                uncertain.add(name)
    loads = [
        item for item in [*own, *_header_nodes(own)] if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Load)
    ]
    for name, deleted in _class_deletions(node, own).items():
        if name not in found:
            continue
        reads = [_position(item) for item in loads if item.id == name]
        if (
            deleted is not None
            and name not in uncertain
            and deleted > last_bound[name]
            and min(reads, default=deleted) >= deleted
        ):
            found[name] = []
            first_bound.pop(name, None)
        else:
            uncertain.add(name)
    for item in loads:
        if item.id in first_bound and _position(item) < first_bound[item.id]:
            uncertain.add(item.id)
    deletions = _class_deletions(node, own)
    for statement in node.body:
        for name, binding in _node_bindings(statement) if isinstance(statement, (ast.Assign, ast.AnnAssign)) else ():
            start, end = _position(statement), _end_position(statement)
            # 조건 블록 안의 `del`은 위치가 None이다(지웠는지 모른다).
            deleted = deletions.get(name, start)
            reads = [_position(item) for item in loads if item.id == name]
            if (
                found.get(name)
                and last_bound.get(name) == start
                and deleted is not None
                and deleted <= start
                and min(reads, default=end) >= end
            ):
                # 본문 첫 단계의 마지막 대입이 앞선 조건부 묶음·패턴 캡처·대입을 덮어쓰고 모든 읽기가 그 뒤에 있다.
                found[name] = [binding]
                uncertain.discard(name)
    for name in sorted(uncertain & set(found)):
        _bind(found, name, Binding("assign", None))
    return found


def _position(node: ast.AST) -> tuple[int, int]:
    """노드의 소스 위치(줄, 열)를 돌려준다.

    Args:
        node: 구문 노드.

    Returns:
        (줄, 열). 위치가 없는 노드는 (0, 0).
    """
    return getattr(node, "lineno", 0), getattr(node, "col_offset", 0)


def _end_position(node: ast.AST) -> tuple[int, int]:
    """노드가 끝나는 소스 위치(줄, 열)를 돌려준다.

    Args:
        node: 구문 노드.

    Returns:
        (끝 줄, 끝 열). 위치가 없는 노드는 시작 위치(`_position`).
    """
    line, column = getattr(node, "end_lineno", None), getattr(node, "end_col_offset", None)
    return (line, column) if isinstance(line, int) and isinstance(column, int) else _position(node)


def _class_deletions(node: ast.ClassDef, own: list[ast.AST]) -> dict[str, tuple[int, int] | None]:
    """클래스 본문이 `del`로 지우는 이름과 그 위치를 모은다.

    Args:
        node: 클래스 정의.
        own: 클래스 본문이 직접 가진 노드(`_body_nodes`).

    Returns:
        이름 → 본문 첫 단계의 `del` 한 번뿐이면 그 문장의 위치, 조건 블록 안이거나 여러 번이면 None.
    """
    direct = {id(statement) for statement in node.body}
    found: dict[str, tuple[int, int] | None] = {}
    for item in own:
        if not isinstance(item, ast.Delete):
            continue
        for target in item.targets:
            for name in (
                inner for inner in ast.walk(target) if isinstance(inner, ast.Name) and isinstance(inner.ctx, ast.Del)
            ):
                certain = id(item) in direct and name.id not in found
                found[name.id] = _position(item) if certain else None
    return found


def _header_nodes(own: list[ast.AST]) -> list[ast.AST]:
    """범위가 직접 가진 중첩 정의의 머리(기본값·주석·장식자·기반) 안의 노드를 모은다.

    머리의 식은 그 정의를 실행하는 이 범위에서 평가되므로 이 범위의 이름을 읽는다.

    Args:
        own: 범위가 직접 가진 노드(`_body_nodes`).

    Returns:
        머리 식 안의 노드 목록.
    """
    nodes: list[ast.AST] = []
    for item in own:
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            for child in ast.iter_child_nodes(item):
                if not _in_body(item, child):
                    nodes.extend(ast.walk(child))
    return nodes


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


def _body_nodes(function: FunctionNode | ast.Lambda | ast.ClassDef) -> list[ast.AST]:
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
        (이름, 묶음) 목록. 구조 분해·속성 대상, 예외 이름, `match` 패턴 캡처는 모르는 값으로 묶는다.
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
    if isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
        # 예외 이름과 `match` 패턴 캡처(`case {"sql": sql}`, `case [*rest]`)는 이름을 문자열로 담는다.
        return [(node.name, Binding("assign", None))]
    if isinstance(node, ast.MatchMapping) and node.rest:
        return [(node.rest, Binding("assign", None))]
    if isinstance(node, (ast.Global, ast.Nonlocal)):
        return [(name, Binding("assign", None)) for name in node.names]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        # 함수 안의 `def name`·`class name`도 지역 이름이다(값은 따라가지 않는다).
        return [(node.name, Binding("assign", None))]
    return []


def conditional_names(body: list[ast.stmt]) -> set[str]:
    """클래스 본문에서 직접 대입이 아닌 문장이 묶거나 지우는 이름을 모은다.

    `if`·`try`·`for`·`with`·`match` 블록 안의 대입, `+=`, `del`, import, 예외 이름, `match` 패턴 캡처가 묶는 이름은 실행
    경로에 따라 값이 달라진다.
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
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            names.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            names.add(node.rest)
        pending.extend(ast.iter_child_nodes(node))
    return names


def unsettled_names(body: list[ast.stmt]) -> set[str]:
    """클래스 본문이 끝났을 때 값이 실행 경로에 따라 달라지는 이름을 모은다.

    본문은 위에서 아래로 실행되므로 조건 블록·패턴 캡처가 묶은 이름(`conditional_names`)도 그 뒤의 본문 첫 단계 대입·
    정의가 덮어쓰면 값이 하나다(`match cfg: case {"proxy": proxy}: pass` 뒤의 `proxy = True`). 그 뒤에 다시 조건
    블록이 건드리면 다시 모른다.

    Args:
        body: 클래스 본문 문장.

    Returns:
        마지막 묶음이 조건부인 이름 집합.
    """
    names: set[str] = set()
    for statement in body:
        names |= conditional_names([statement]) | inline_names(statement)
        names -= settled_names(statement)
    return names


def inline_names(statement: ast.stmt) -> set[str]:
    """문장 안의 대입 표현식(`:=`)이 이 범위에 묶는 이름을 모은다.

    `flag = (proxy := True)`는 `flag`와 함께 `proxy`도 클래스 이름공간에 묶는다. 대입 대상만 보는 판독은 이 이름을
    놓치므로 값을 모르는 묶음으로 따로 센다. 중첩 함수·람다의 본문은 다른 범위라 보지 않고, 정의할 때 이 범위에서
    평가되는 데코레이터·기본값·기반 클래스 식은 본다.

    Args:
        statement: 문장.

    Returns:
        `:=`가 묶는 이름 집합.
    """
    names: set[str] = set()
    pending: list[ast.AST] = [statement]
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            defaults = [*node.args.defaults, *(item for item in node.args.kw_defaults if item is not None)]
            pending.extend([*defaults, *(() if isinstance(node, ast.Lambda) else node.decorator_list)])
            continue
        if isinstance(node, ast.ClassDef):
            pending.extend([*node.decorator_list, *node.bases, *(keyword.value for keyword in node.keywords)])
            continue
        if isinstance(node, ast.NamedExpr):
            names.add(node.target.id)
        pending.extend(ast.iter_child_nodes(node))
    return names


def settled_names(statement: ast.stmt) -> set[str]:
    """본문 첫 단계 문장이 반드시 다시 묶는 이름을 모은다.

    Args:
        statement: 클래스 본문 첫 단계 문장.

    Returns:
        대입(구조 분해 포함)·값 있는 주석 대입·함수·클래스 정의가 묶는 이름 집합. 그 밖의 문장은 빈 집합.
    """
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {statement.name}
    targets: list[ast.expr] = []
    if isinstance(statement, ast.Assign):
        targets = list(statement.targets)
    elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
        targets = [statement.target]
    return {
        node.id
        for target in targets
        for node in ast.walk(target)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    }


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
