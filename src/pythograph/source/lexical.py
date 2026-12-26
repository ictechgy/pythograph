"""어휘 범위 색인: 모듈 구문 트리의 이름 읽기마다 그 이름을 묶은 범위를 파이썬 규칙대로 정한다.

상수 평가(`source.evaluate`)와 값 해석기(`graph.scope`)는 모듈 수준 이름을 따라간다. 식이 함수·클래스 본문·람다·
컴프리헨션 안에 있으면 같은 철자의 이름이 모듈 전역이 아닐 수 있다(매개변수, 지역 대입, 반복 변수, 람다 매개변수,
컴프리헨션 대상). 이 색인은 이름 노드 하나가 어느 범위의 묶음을 읽는지 답해, 가려진 이름을 모듈 값으로 읽지 않게 한다.

규칙(실행하지 않고 구문만 본다):

- 함수·람다: 매개변수와 본문이 묶는 이름(대입·누적·반복 변수·`with … as`·import·중첩 정의·예외 이름·바다코끼리·
  match 캡처·`del`)이 그 범위의 지역 이름이다. `global`로 선언한 이름은 모듈 이름이고, `nonlocal`로 선언한 이름은
  바깥 함수의 이름이다(안쪽 함수의 `nonlocal` 쓰기는 그 바깥 묶음을 한 번 더 묶은 것으로 센다).
- 클래스 본문: 본문이 묶는 이름은 본문 바로 아래 식에서만 보인다(메서드·컴프리헨션 안에서는 보이지 않는다).
- 컴프리헨션: 대상 이름은 컴프리헨션 범위의 이름이다. 맨 바깥 `for`의 반복 대상 식만 바깥 범위에서 평가된다.
- 장식자·기본값·주석·클래스 기반 식은 정의를 감싼 범위에서 평가된다.

값은 흐름을 따지지 않는다. 함수 범위에서 단순 대입 한 번으로만 묶이고 제자리에서 바뀌지 않는 이름만 그 값 식을
돌려준다(읽기가 성공했다면 그 값이다). 클래스 본문 이름은 묶이기 전이면 모듈 이름을 읽으므로, 본문 맨 위 수준에서
읽기보다 앞서 한 번 대입된 경우만 값 식을 돌려준다. 그 밖의 지역 이름은 값을 모른다.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from pythograph.source.bindings import BLOCK_STATEMENTS, MUTATING_METHODS

#: 범위 종류다.
FUNCTION = "function"
CLASS = "class"
LAMBDA = "lambda"
COMPREHENSION = "comprehension"

#: 자기 범위를 만드는 컴프리헨션 노드다.
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)

#: 매개변수를 담는 인자 필드다.
_PARAMETER_FIELDS = ("posonlyargs", "args", "kwonlyargs")


@dataclass(frozen=True)
class LexicalBinding:
    """범위가 이름을 한 번 묶은 자리.

    Attributes:
        value: 단순 이름 대입(`NAME = 값`, `NAME: T = 값`)의 값 식. 그 밖의 묶음(매개변수·반복 변수·누적·풀기·import·
            정의·`nonlocal` 쓰기 등)은 None이다.
        site: 묶음 노드(위치 비교용, `nonlocal` 쓰기는 None).
        conditional: 범위 안 조건·반복·예외·`with`·`match` 블록에서 묶였는지.
    """

    value: ast.expr | None
    site: ast.AST | None
    conditional: bool


@dataclass(eq=False)
class LexicalScope:
    """함수·클래스·람다·컴프리헨션 범위 하나.

    Attributes:
        node: 범위를 만든 노드.
        kind: `function`·`class`·`lambda`·`comprehension`.
        parent: 바깥 범위(모듈 바로 아래면 None).
        bound: 이름 → 묶음 목록.
        declared_global: `global`로 선언한 이름.
        declared_nonlocal: `nonlocal`로 선언한 이름.
        mutated: 제자리에서 바뀌는 이름(`NAME.append(…)`, `NAME[k] = …`, `del NAME[k]`).
    """

    node: ast.AST
    kind: str
    parent: LexicalScope | None
    bound: dict[str, list[LexicalBinding]] = field(default_factory=dict)
    declared_global: set[str] = field(default_factory=set)
    declared_nonlocal: set[str] = field(default_factory=set)
    mutated: set[str] = field(default_factory=set)

    def bind(self, name: str, value: ast.expr | None, site: ast.AST | None, conditional: bool) -> None:
        """이름 묶음 하나를 더한다.

        Args:
            name: 이름.
            value: 단순 대입의 값 식(아니면 None).
            site: 묶음 노드.
            conditional: 블록 안 묶음인지.
        """
        self.bound.setdefault(name, []).append(LexicalBinding(value, site, conditional))


#: 순회 대기 항목 (노드, 범위, 블록 안인지)다.
_Pending = tuple[ast.AST, "LexicalScope | None", bool]


class LexicalIndex:
    """모듈 하나의 어휘 범위 색인."""

    def __init__(self, tree: ast.Module) -> None:
        """모듈 트리를 한 번 훑어 범위와 이름 읽기를 모은다(재귀 없이 돈다).

        Args:
            tree: 모듈 구문 트리.
        """
        self._uses: dict[ast.Name, LexicalScope] = {}
        self._scopes: list[LexicalScope] = []
        self._by_node: dict[ast.AST, LexicalScope] = {}
        self._mutations: list[ast.Name] = []
        pending: list[_Pending] = [(statement, None, False) for statement in tree.body]
        while pending:
            node, scope, conditional = pending.pop()
            self._visit(node, scope, conditional, pending)
        self._apply_nonlocal_writes()
        self._apply_mutations()

    def scope_of(self, node: ast.AST) -> LexicalScope | None:
        """범위를 만든 노드(함수·클래스·람다·컴프리헨션)의 범위를 돌려준다.

        Args:
            node: 범위 노드.

        Returns:
            범위, 범위 노드가 아니면 None.
        """
        return self._by_node.get(node)

    def use_scope(self, node: ast.Name) -> LexicalScope | None:
        """이름 읽기가 평가되는 범위를 돌려준다.

        Args:
            node: 이름 노드(읽기).

        Returns:
            범위, 모듈 수준 읽기이거나 이 모듈의 노드가 아니면 None.
        """
        return self._uses.get(node)

    def owner(self, node: ast.Name) -> LexicalScope | None:
        """이름 읽기가 가리키는 묶음의 범위를 돌려준다.

        Args:
            node: 이름 노드(읽기).

        Returns:
            그 이름을 묶은 함수·클래스·람다·컴프리헨션 범위, 모듈 전역(또는 내장) 이름이면 None.
        """
        scope = self._uses.get(node)
        return None if scope is None else lookup(scope, node.id)

    def single_value(self, node: ast.Name, owner: LexicalScope) -> ast.expr | None:
        """지역 이름이 값 식 하나로 증명되면 그 식을 돌려준다.

        Args:
            node: 이름 노드(읽기).
            owner: `owner(node)`가 돌려준 범위.

        Returns:
            값 식(그 범위에서 평가한다), 증명하지 못하면 None.
        """
        bindings = owner.bound.get(node.id, [])
        if len(bindings) != 1 or node.id in owner.mutated or owner.kind not in (FUNCTION, CLASS):
            return None
        binding = bindings[0]
        if binding.value is None:
            return None
        if owner.kind == CLASS and (binding.conditional or not _precedes(binding.site, node)):
            return None
        return binding.value

    def _visit(self, node: ast.AST, scope: LexicalScope | None, conditional: bool, pending: list[_Pending]) -> None:
        """노드 하나를 반영하고 자식을 대기 목록에 넣는다.

        Args:
            node: 구문 노드.
            scope: 노드가 평가되는 범위(모듈 수준이면 None).
            conditional: 범위 안 블록 문장 아래인지.
            pending: 대기 목록.
        """
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._function(node, scope, conditional, pending)
        elif isinstance(node, ast.Lambda):
            inner = self._open(node, LAMBDA, scope)
            _bind_parameters(node.args, inner)
            pending.extend((item, scope, conditional) for item in _defaults(node.args))
            pending.append((node.body, inner, False))
        elif isinstance(node, ast.ClassDef):
            _bind(scope, node.name, None, node, conditional)
            inner = self._open(node, CLASS, scope)
            outer: list[ast.AST] = [*node.decorator_list, *node.bases, *(item.value for item in node.keywords)]
            pending.extend((item, scope, conditional) for item in outer)
            pending.extend((item, inner, False) for item in node.body)
        elif isinstance(node, COMPREHENSIONS):
            self._comprehension(node, scope, conditional, pending)
        else:
            self._plain(node, scope, conditional, pending)

    def _open(self, node: ast.AST, kind: str, parent: LexicalScope | None) -> LexicalScope:
        """새 범위를 만든다.

        Args:
            node: 범위 노드.
            kind: 범위 종류.
            parent: 바깥 범위.

        Returns:
            만든 범위.
        """
        scope = LexicalScope(node, kind, parent)
        self._scopes.append(scope)
        self._by_node[node] = scope
        return scope

    def _function(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        scope: LexicalScope | None,
        conditional: bool,
        pending: list[_Pending],
    ) -> None:
        """함수 정의: 이름은 바깥에 묶고, 장식자·기본값·주석은 바깥에서, 본문은 새 범위에서 본다.

        Args:
            node: 함수 정의.
            scope: 바깥 범위.
            conditional: 블록 안인지.
            pending: 대기 목록.
        """
        _bind(scope, node.name, None, node, conditional)
        inner = self._open(node, FUNCTION, scope)
        _bind_parameters(node.args, inner)
        outer: list[ast.AST] = [*node.decorator_list, *_defaults(node.args), *_annotations(node)]
        pending.extend((item, scope, conditional) for item in outer)
        pending.extend((item, inner, False) for item in node.body)

    def _comprehension(
        self,
        node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
        scope: LexicalScope | None,
        conditional: bool,
        pending: list[_Pending],
    ) -> None:
        """컴프리헨션: 맨 바깥 반복 대상 식만 바깥 범위에서, 나머지는 컴프리헨션 범위에서 본다.

        Args:
            node: 컴프리헨션.
            scope: 바깥 범위.
            conditional: 블록 안인지.
            pending: 대기 목록.
        """
        inner = self._open(node, COMPREHENSION, scope)
        for position, generator in enumerate(node.generators):
            pending.append((generator.iter, scope if position == 0 else inner, conditional and position == 0))
            pending.append((generator.target, inner, False))
            pending.extend((condition, inner, False) for condition in generator.ifs)
        elements = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
        pending.extend((element, inner, False) for element in elements)

    def _plain(self, node: ast.AST, scope: LexicalScope | None, conditional: bool, pending: list[_Pending]) -> None:
        """범위를 만들지 않는 노드: 묶음·선언·읽기·제자리 변경을 기록하고 자식을 넣는다.

        Args:
            node: 구문 노드.
            scope: 노드가 평가되는 범위.
            conditional: 블록 안인지.
            pending: 대기 목록.
        """
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load):
                if scope is not None:
                    self._uses[node] = scope
            else:
                _bind(scope, node.id, None, node, conditional)
            return
        skipped: set[int] = set()
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    _bind(scope, target.id, node.value, node, conditional)
                    skipped.add(id(target))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            _bind(scope, node.target.id, node.value, node, conditional)
            skipped.add(id(node.target))
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            holder = scope
            while holder is not None and holder.kind == COMPREHENSION:
                holder = holder.parent
            _bind(holder, node.target.id, node.value if holder is scope else None, node, conditional)
            skipped.add(id(node.target))
        elif isinstance(node, ast.Global) and scope is not None:
            scope.declared_global.update(node.names)
        elif isinstance(node, ast.Nonlocal) and scope is not None:
            scope.declared_nonlocal.update(node.names)
        else:
            for name in _statement_names(node):
                _bind(scope, name, None, node, conditional)
            root = _mutated_root(node)
            if root is not None:
                self._mutations.append(root)
        block = conditional or isinstance(node, BLOCK_STATEMENTS)
        pending.extend((child, scope, block) for child in ast.iter_child_nodes(node) if id(child) not in skipped)

    def _apply_nonlocal_writes(self) -> None:
        """안쪽 함수의 `nonlocal` 쓰기를 그 이름을 가진 바깥 함수 범위의 묶음으로 더한다."""
        for scope in self._scopes:
            for name in sorted(scope.declared_nonlocal & set(scope.bound)):
                # `nonlocal`은 함수 범위의 이름만 가리킨다. 사이의 클래스 본문이 같은 철자를 묶어도 건너뛴다.
                holder = scope.parent
                while holder is not None and (holder.kind == CLASS or not _owns(holder, name)):
                    holder = holder.parent
                if holder is not None:
                    holder.bind(name, None, None, True)

    def _apply_mutations(self) -> None:
        """제자리 변경을 그 이름을 묶은 범위에 표시한다."""
        for node in self._mutations:
            holder = self.owner(node)
            if holder is not None:
                holder.mutated.add(node.id)


def lookup(scope: LexicalScope, name: str) -> LexicalScope | None:
    """범위에서 읽은 이름의 묶음 범위를 LEGB대로 찾는다(클래스 범위는 자기 본문 읽기에서만 보인다).

    Args:
        scope: 이름을 읽는 범위.
        name: 이름.

    Returns:
        묶음 범위, 모듈 전역(또는 내장)이면 None.
    """
    current: LexicalScope | None = scope
    first = True
    while current is not None:
        if first or current.kind != CLASS:
            if name in current.declared_global:
                return None
            if _owns(current, name):
                return current
        first = False
        current = current.parent
    return None


def _owns(scope: LexicalScope, name: str) -> bool:
    """범위가 이름을 자기 지역 이름으로 가졌는지 본다(`nonlocal`로 선언한 이름은 바깥 것이다).

    Args:
        scope: 범위.
        name: 이름.

    Returns:
        가졌으면 True.
    """
    return name in scope.bound and name not in scope.declared_nonlocal and name not in scope.declared_global


def _bind(scope: LexicalScope | None, name: str, value: ast.expr | None, site: ast.AST, conditional: bool) -> None:
    """범위가 있으면(모듈 수준이 아니면) 묶음을 더한다.

    Args:
        scope: 범위.
        name: 이름.
        value: 단순 대입의 값 식.
        site: 묶음 노드.
        conditional: 블록 안인지.
    """
    if scope is not None:
        scope.bind(name, value, site, conditional)


def _bind_parameters(arguments: ast.arguments, scope: LexicalScope) -> None:
    """매개변수를 범위에 묶는다(값을 모르는 묶음).

    Args:
        arguments: 인자 정의.
        scope: 함수·람다 범위.
    """
    for field_name in _PARAMETER_FIELDS:
        for argument in getattr(arguments, field_name):
            scope.bind(argument.arg, None, argument, False)
    for argument in (arguments.vararg, arguments.kwarg):
        if argument is not None:
            scope.bind(argument.arg, None, argument, False)


def _defaults(arguments: ast.arguments) -> list[ast.expr]:
    """기본값 식을 돌려준다(정의를 감싼 범위에서 평가된다).

    Args:
        arguments: 인자 정의.

    Returns:
        식 목록.
    """
    return [*arguments.defaults, *(item for item in arguments.kw_defaults if item is not None)]


def _annotations(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[ast.expr]:
    """매개변수·반환 주석 식을 돌려준다(정의를 감싼 범위에서 평가된다).

    Args:
        node: 함수 정의.

    Returns:
        식 목록.
    """
    arguments = node.args
    every = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
    found = [item.annotation for item in every if item is not None and item.annotation is not None]
    if node.returns is not None:
        found.append(node.returns)
    return found


def _statement_names(node: ast.AST) -> list[str]:
    """이름 노드 없이 이름을 묶는 구문(import, 예외 이름, match 캡처)의 이름을 돌려준다.

    Args:
        node: 구문 노드.

    Returns:
        이름 목록.
    """
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        return [alias.asname or alias.name.split(".")[0] for alias in node.names if alias.name != "*"]
    if isinstance(node, ast.ExceptHandler) and node.name:
        return [node.name]
    if isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name:
        return [node.name]
    if isinstance(node, ast.MatchMapping) and node.rest:
        return [node.rest]
    return []


def _mutated_root(node: ast.AST) -> ast.Name | None:
    """노드가 제자리에서 바꾸는 이름 노드를 돌려준다(`NAME.append(…)`, `NAME[k] = …`, `del NAME[k]`).

    Args:
        node: 구문 노드.

    Returns:
        이름 노드, 아니면 None.
    """
    target: ast.expr | None = None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in MUTATING_METHODS:
        target = node.func.value
    elif isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)):
        target = node.value
    while isinstance(target, ast.Subscript):
        target = target.value
    return target if isinstance(target, ast.Name) else None


def _precedes(site: ast.AST | None, use: ast.AST) -> bool:
    """묶음 문장이 읽기보다 소스에서 앞서는지 본다.

    Args:
        site: 묶음 노드.
        use: 읽기 노드.

    Returns:
        앞서면 True.
    """
    if site is None:
        return False
    end = (getattr(site, "end_lineno", None) or getattr(site, "lineno", 0), getattr(site, "end_col_offset", None) or 0)
    return end <= (getattr(use, "lineno", 0), getattr(use, "col_offset", 0))
