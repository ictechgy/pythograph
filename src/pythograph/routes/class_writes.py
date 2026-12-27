"""클래스 본문 밖에서 클래스 속성을 쓰거나 제자리에서 바꾸는 자리 찾기.

`analyze_class`는 클래스 본문의 묶음만 읽는다. 그런데 프레임워크가 읽는 속성(Django `http_method_names`, Flask
`View.methods`)은 본문 밖에서도 바뀐다.

```python
class Custom(ViewSet):
    http_method_names = ["get", "post"]

Custom.http_method_names.remove("post")   # 이제 POST는 405다
```

본문의 리터럴만 믿으면 금지된 동사가 정적 사실로 남는다. 이 모듈은 프로젝트 전체에서 `<수신자>.<속성>` 접근을 찾아,
읽기만 하는 쓰임이 아니면 그 수신자 클래스를 "본문 밖에서 바뀔 수 있음"으로 기록한다. 분석 대상 코드는 실행하지
않는다. 테스트 소스의 쓰기는 배포한 앱의 동작을 바꾸지 않으므로 보지 않는다.
"""

from __future__ import annotations

import ast
import weakref
from dataclasses import dataclass, field

from pythograph.routes.classes import ClassInfo, analyze_class, class_body_values
from pythograph.source.project import is_test_path
from pythograph.source.symbols import ProjectSymbol, SymbolTable

#: 인자를 바꾸지 않고 새 값을 만드는 내장 함수 이름이다.
_READERS = frozenset(
    {"all", "any", "bool", "enumerate", "frozenset", "len", "list", "print", "repr", "set", "sorted", "str", "tuple"}
)

#: 수신자를 바꾸지 않는 리스트·튜플 메서드 이름이다.
_READ_METHODS = frozenset({"copy", "count", "index"})

#: 속성을 이름으로 쓰는 내장 함수(`setattr(Custom, "http_method_names", […])`)다.
_SETTERS = frozenset({"setattr", "delattr"})


@dataclass
class OutsideWrites:
    """속성 하나를 클래스 본문 밖에서 쓰거나 바꿀 수 있는 자리의 요약.

    Attributes:
        classes: 그 속성이 본문 밖에서 바뀔 수 있는 클래스 정의의 정체(`id(ClassDef)`).
        wild: 수신자를 풀지 못한 쓰기나, 프레임워크 기본값(모든 클래스가 함께 쓰는 리스트)을 제자리에서 바꾸는 자리가
            있는지. 그러면 어느 클래스의 값도 본문만으로 정해지지 않는다.
        nodes: `classes`의 정의 노드(정체가 재사용되지 않게 붙잡아 둔다).
    """

    classes: set[int] = field(default_factory=set)
    wild: bool = False
    nodes: list[ast.ClassDef] = field(default_factory=list)

    def add(self, node: ast.ClassDef) -> None:
        """클래스 정의를 기록한다.

        Args:
            node: 클래스 정의.
        """
        if id(node) not in self.classes:
            self.classes.add(id(node))
            self.nodes.append(node)


#: 이름 해석기별 (속성 이름 → 요약)이다. 프로젝트 전체를 속성마다 한 번만 훑는다.
_SCANS: weakref.WeakKeyDictionary[SymbolTable, dict[str, OutsideWrites]] = weakref.WeakKeyDictionary()


def outside_writes(symbols: SymbolTable, name: str) -> OutsideWrites:
    """프로젝트 전체에서 속성 `name`을 클래스 본문 밖에서 쓰거나 바꾸는 자리를 모은다(기억한다).

    Args:
        symbols: 이름 해석기.
        name: 속성 이름.

    Returns:
        요약.
    """
    scans = _SCANS.setdefault(symbols, {})
    if name not in scans:
        found = scans[name] = OutsideWrites()
        for path in symbols.project.python_files():
            text = None if is_test_path(path) else symbols.project.read_text(path)
            index = symbols.index(path) if text is not None and name in text else None
            if index is not None:
                _Scanner(symbols, path, name, found).scan(index.module.tree)
    return scans[name]


def changed_outside_body(symbols: SymbolTable, info: ClassInfo, name: str, wild: bool = True) -> bool:
    """클래스(와 그 기반)의 속성 `name`이 클래스 본문 밖에서 바뀔 수 있는지 본다.

    Args:
        symbols: 이름 해석기.
        info: 클래스 분석 결과.
        name: 속성 이름.
        wild: 수신자를 풀지 못한 쓰기도 이 클래스의 변경으로 볼지. 속성 이름이 흔해서(`methods`) 다른 객체의 속성일
            가능성이 크면 False로 둔다.

    Returns:
        바뀔 수 있으면 True.
    """
    writes = outside_writes(symbols, name)
    if wild and writes.wild:
        return True
    return any(isinstance(entry, ProjectSymbol) and id(entry.node) in writes.classes for entry in info.chain)


class _Scanner:
    """모듈 하나에서 `<수신자>.<속성>` 접근을 분류해 요약에 더한다."""

    def __init__(self, symbols: SymbolTable, path: str, name: str, found: OutsideWrites) -> None:
        """스캐너를 만든다.

        Args:
            symbols: 이름 해석기.
            path: 모듈 경로.
            name: 속성 이름.
            found: 채울 요약.
        """
        self.symbols = symbols
        self.path = path
        self.name = name
        self.found = found
        self.parents: dict[int, ast.AST] = {}

    def scan(self, tree: ast.Module) -> None:
        """모듈을 훑는다. 메서드 안에서는 첫 매개변수(`self`·`cls`)가 그 클래스를 가리킨다고 본다.

        Args:
            tree: 모듈 구문 트리.
        """
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                self.parents[id(child)] = node
        pending: list[tuple[ast.AST, ast.ClassDef | None, str | None]] = [(tree, None, None)]
        while pending:
            node, owner, first = pending.pop()
            if isinstance(node, ast.ClassDef):
                owner, first = node, None
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and self.parents.get(id(node)) is owner:
                positional = [*node.args.posonlyargs, *node.args.args]
                first = positional[0].arg if positional else None
            if isinstance(node, ast.Attribute) and node.attr == self.name:
                self._record(node.value, self._use(node), owner, first)
            elif isinstance(node, ast.Call):
                self._setter(node, owner, first)
            pending.extend((child, owner, first) for child in ast.iter_child_nodes(node))

    def _setter(self, call: ast.Call, owner: ast.ClassDef | None, first: str | None) -> None:
        """`setattr(X, "<속성>", …)`·`delattr(X, "<속성>")`를 쓰기로 기록한다.

        Args:
            call: 호출 식.
            owner: 둘러싼 클래스.
            first: 둘러싼 메서드의 첫 매개변수 이름.
        """
        if not isinstance(call.func, ast.Name) or call.func.id not in _SETTERS or len(call.args) < 2:
            return
        named = call.args[1]
        if isinstance(named, ast.Constant) and named.value == self.name:
            self._record(call.args[0], "assign", owner, first)

    def _use(self, node: ast.expr) -> str:
        """식(속성 접근이나 그 값을 묶은 이름)의 쓰임을 분류한다.

        Args:
            node: 식 노드.

        Returns:
            `read`(값을 바꾸지 않는다), `assign`(다른 값으로 바꾼다), `mutate`(리스트를 제자리에서 바꿀 수 있다).
        """
        parent = self.parents.get(id(node))
        if isinstance(getattr(node, "ctx", None), (ast.Store, ast.Del)):
            return "mutate" if isinstance(parent, ast.AugAssign) else "assign"
        if isinstance(parent, (ast.Compare, ast.BinOp, ast.UnaryOp, ast.Starred, ast.FormattedValue, ast.Expr)):
            return "read"
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
            return "read" if parent.iter is node else "mutate"
        if isinstance(parent, (ast.If, ast.While, ast.IfExp, ast.Assert)):
            return "read" if parent.test is node else "mutate"
        if isinstance(parent, ast.Subscript):
            return "read" if parent.value is node and isinstance(parent.ctx, ast.Load) else "mutate"
        if isinstance(parent, ast.Attribute):
            call = self.parents.get(id(parent))
            called = isinstance(call, ast.Call) and call.func is parent
            return "read" if called and parent.attr in _READ_METHODS else "mutate"
        if isinstance(parent, ast.Call):
            reader = isinstance(parent.func, ast.Name) and parent.func.id in _READERS
            return "read" if reader and parent.func is not node else "mutate"
        if isinstance(parent, ast.Assign) and parent.value is node:
            return self._alias_use(parent)
        return "mutate"

    def _alias_use(self, assignment: ast.Assign) -> str:
        """`names = X.<속성>`으로 묶은 이름의 쓰임을 본다. 그 이름을 읽기만 하면 읽기다.

        Args:
            assignment: 대입문.

        Returns:
            `read` 또는 `mutate`.
        """
        if len(assignment.targets) != 1 or not isinstance(assignment.targets[0], ast.Name):
            return "mutate"
        alias = assignment.targets[0].id
        scope: ast.AST = assignment
        while not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Module)):
            parent = self.parents.get(id(scope))
            if parent is None:
                break
            scope = parent
        uses = [
            node
            for node in ast.walk(scope)
            if isinstance(node, ast.Name) and node.id == alias and node is not assignment.targets[0]
        ]
        return (
            "read" if all(isinstance(node.ctx, ast.Load) and self._use(node) == "read" for node in uses) else "mutate"
        )

    def _record(self, receiver: ast.expr, use: str, owner: ast.ClassDef | None, first: str | None) -> None:
        """쓰기·제자리 변경 하나를 요약에 더한다.

        대입은 수신자 클래스(와 그것을 물려받는 하위 클래스)의 값만 바꾼다. 제자리 변경은 그 리스트를 처음 묶은
        기반 클래스까지의 모든 클래스가 함께 쓰는 값을 바꾼다. 프로젝트 클래스가 묶은 적 없는 속성이면 프레임워크
        기본 리스트를 바꾸는 것이므로 어느 클래스도 확정하지 못한다.

        Args:
            receiver: 속성 접근의 수신자 식.
            use: 쓰임 분류.
            owner: 둘러싼 클래스.
            first: 둘러싼 메서드의 첫 매개변수 이름.
        """
        if use == "read":
            return
        symbol = self._receiver(receiver, owner, first)
        if symbol is None:
            self.found.wild = True
            return
        assert isinstance(symbol.node, ast.ClassDef)
        self.found.add(symbol.node)
        if use != "mutate":
            return
        info = analyze_class(self.symbols, symbol)
        chain = info.chain if info is not None else ()
        for entry in chain:
            if isinstance(entry, ProjectSymbol) and isinstance(entry.node, ast.ClassDef):
                self.found.add(entry.node)
                if self.name in class_body_values(entry.node):
                    return
        self.found.wild = True

    def _receiver(self, value: ast.expr, owner: ast.ClassDef | None, first: str | None) -> ProjectSymbol | None:
        """수신자 식이 가리키는 프로젝트 클래스를 푼다.

        클래스 이름(`Custom`, `views.Custom`), 메서드의 첫 매개변수(`self`·`cls`), 그 클래스(`type(self)`,
        `self.__class__`)를 받는다.

        Args:
            value: 수신자 식.
            owner: 둘러싼 클래스.
            first: 둘러싼 메서드의 첫 매개변수 이름.

        Returns:
            프로젝트 클래스, 풀지 못하면 None.
        """
        inner = value
        if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Name) and inner.func.id == "type":
            inner = inner.args[0] if len(inner.args) == 1 else inner
        elif isinstance(inner, ast.Attribute) and inner.attr == "__class__":
            inner = inner.value
        if owner is not None and first is not None and isinstance(inner, ast.Name) and inner.id == first:
            resolved = self.symbols.resolve_name(self.path, owner.name)
            return resolved if isinstance(resolved, ProjectSymbol) and resolved.node is owner else None
        if not isinstance(value, (ast.Name, ast.Attribute)):
            return None
        resolved = self.symbols.resolve_expr(self.path, value)
        named = isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef)
        return resolved if named and isinstance(resolved, ProjectSymbol) else None
