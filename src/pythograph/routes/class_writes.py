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
        flow = _ArgumentFlow(symbols)
        for path in symbols.project.python_files():
            text = None if is_test_path(path) else symbols.project.read_text(path)
            index = symbols.index(path) if text is not None and name in text else None
            if index is not None:
                _Scanner(symbols, path, name, found, flow).scan(index.module.tree)
    return scans[name]


#: 함수 범위를 여는 노드다(매개변수와 지역 이름이 모듈 수준 이름을 가린다).
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)

#: 반복 변수가 자기 범위를 갖는 내포 식이다.
_COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


def _parent_map(tree: ast.AST) -> dict[int, ast.AST]:
    """구문 트리의 (자식 정체 → 부모) 표를 만든다.

    Args:
        tree: 구문 트리.

    Returns:
        부모 표.
    """
    parents: dict[int, ast.AST] = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[id(child)] = node
    return parents


def _parameters(function: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> list[str]:
    """함수의 모든 매개변수 이름을 돌려준다.

    Args:
        function: 함수 정의나 람다.

    Returns:
        이름 목록(`*args`·`**kwargs` 포함).
    """
    arguments = function.args
    named = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    return [item.arg for item in (*named, arguments.vararg, arguments.kwarg) if item is not None]


def _binds_locally(function: ast.AST, name: str) -> bool:
    """함수가 이름을 지역으로 묶는지 본다(대입·반복 변수·import·중첩 정의). `global` 선언이 있으면 지역이 아니다.

    중첩 함수 안의 묶음까지 세는 넓은 판정이다. 지역으로 잘못 보면 수신자를 풀지 못한 쓰기가 될 뿐이다.

    Args:
        function: 함수 정의나 람다.
        name: 이름.

    Returns:
        지역으로 묶으면 True.
    """
    bound = False
    for node in ast.walk(function):
        if isinstance(node, (ast.Global, ast.Nonlocal)) and name in node.names:
            return False
        if node is function:
            continue
        stored = isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, (ast.Store, ast.Del))
        defined = isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name
        imported = isinstance(node, ast.alias) and (node.asname or node.name.split(".")[0]) == name
        bound = bound or stored or defined or imported
    return bound


def _local_owner(node: ast.AST, name: str, parents: dict[int, ast.AST]) -> ast.AST | None:
    """이름을 쓰는 자리에서 그 이름을 모듈 수준이 아니라 지역으로 묶는 가장 안쪽 범위를 찾는다.

    `def narrow(Other): Other.http_method_names.remove("post")`의 `Other`는 매개변수이지 모듈의 클래스 `Other`가
    아니다. 내포 식의 반복 변수(`for Other in classes`)도 같다.

    Args:
        node: 이름을 쓰는 노드.
        name: 이름.
        parents: 부모 표.

    Returns:
        이름을 묶는 함수·람다·내포 식, 모듈 수준 이름이면 None.
    """
    current = parents.get(id(node))
    while current is not None:
        if isinstance(current, _FUNCTIONS) and (name in _parameters(current) or _binds_locally(current, name)):
            return current
        if isinstance(current, _COMPREHENSIONS) and any(
            isinstance(target, ast.Name) and target.id == name
            for generator in current.generators
            for target in ast.walk(generator.target)
        ):
            return current
        current = parents.get(id(current))
    return None


class _ArgumentFlow:
    """모듈 수준 함수의 매개변수에 호출 지점이 넘기는 프로젝트 클래스를 찾는다.

    `narrow(Custom)`이 `def narrow(Other)`의 `Other`에 `Custom`을 넘기면 `Other.http_method_names`의 변경은
    `Custom`의 변경이다. 함수가 호출 말고 다른 식으로 쓰이거나(값으로 넘기기), 인자를 프로젝트 클래스로 풀지 못하면
    무엇을 넘기는지 모른다. 호출 지점은 철자가 아니라 풀린 함수로 찾는다: `from hooks import narrow as restrict`의
    `restrict(Custom)`도 그 함수의 호출이다.
    """

    def __init__(self, symbols: SymbolTable) -> None:
        """흐름 찾기를 만든다.

        Args:
            symbols: 이름 해석기.
        """
        self.symbols = symbols
        self._parents: dict[str, dict[int, ast.AST]] = {}
        self._found: dict[tuple[int, str], list[ProjectSymbol] | None] = {}
        # `from x import A as B`의 A → {B}다(테스트 경로 제외). 처음 쓸 때 프로젝트 전체에서 한 번 모은다.
        self._renames: dict[str, set[str]] | None = None

    def parents(self, path: str, tree: ast.AST) -> dict[int, ast.AST]:
        """모듈의 부모 표를 돌려준다(모듈마다 한 번 만든다).

        Args:
            path: 모듈 경로.
            tree: 모듈 구문 트리.

        Returns:
            부모 표.
        """
        if path not in self._parents:
            self._parents[path] = _parent_map(tree)
        return self._parents[path]

    def classes(self, function: ast.AST, parameter: str, module: ast.AST | None) -> list[ProjectSymbol] | None:
        """매개변수에 넘기는 프로젝트 클래스를 모은다.

        Args:
            function: 매개변수를 가진 범위(함수 정의여야 따라간다).
            parameter: 매개변수 이름.
            module: 그 범위의 부모 노드(모듈 수준 함수인지 본다).

        Returns:
            클래스 목록, 넘기는 값을 모두 풀지 못했거나 호출 지점을 하나도 찾지 못했으면 None.
        """
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) or not isinstance(module, ast.Module):
            return None
        if function.decorator_list or _binds_locally(function, parameter):
            # 장식한 함수는 장식자가 돌려준 객체가 불린다(프레임워크가 부르는 수신자 등). 본문이 매개변수를 다시
            # 묶으면 수신자는 넘긴 클래스가 아닐 수 있다.
            return None
        key = (id(function), parameter)
        if key not in self._found:
            self._found[key] = None  # 재귀 호출로 다시 들어오면 모르는 것으로 둔다.
            self._found[key] = self._collect(function, parameter)
        return self._found[key]

    def _collect(self, function: ast.FunctionDef | ast.AsyncFunctionDef, parameter: str) -> list[ProjectSymbol] | None:
        """프로젝트 전체에서 함수의 쓰임을 찾아 매개변수에 넘긴 클래스를 모은다.

        Args:
            function: 모듈 수준 함수 정의.
            parameter: 매개변수 이름.

        Returns:
            클래스 목록, 하나라도 풀지 못했거나 호출 지점이 없으면 None. 호출 지점을 찾지 못한 함수도 프로젝트 밖
            코드·점 경로 문자열 설정·동적 조회로 불릴 수 있으므로, 영향받는 클래스가 없다고 확정하지 않는다.
        """
        positional = [item.arg for item in (*function.args.posonlyargs, *function.args.args)]
        position = positional.index(parameter) if parameter in positional else None
        keyword = parameter if parameter not in [item.arg for item in function.args.posonlyargs] else None
        if parameter in (getattr(function.args.vararg, "arg", None), getattr(function.args.kwarg, "arg", None)):
            return None
        spellings = self._spellings(function.name)
        found: list[ProjectSymbol] = []
        for path in self.symbols.project.python_files():
            text = None if is_test_path(path) else self.symbols.project.read_text(path)
            index = self.symbols.index(path) if text is not None and any(name in text for name in spellings) else None
            if index is None:
                continue
            parents = self.parents(path, index.module.tree)
            for node in ast.walk(index.module.tree):
                if not self._refers(path, node, function, spellings):
                    continue
                call = parents.get(id(node))
                if not (isinstance(call, ast.Call) and call.func is node):
                    return None
                passed = self._passed(path, call, position, keyword, parents)
                if passed is None:
                    return None
                found.append(passed)
        return found or None

    def _spellings(self, name: str) -> frozenset[str]:
        """함수를 가리킬 수 있는 이름 철자를 모은다(정의 이름과 import 별칭 사슬).

        `from site_pkg.hooks import narrow as restrict`는 같은 함수를 `restrict`로 부르고, 그 이름을 다시
        `from … import restrict as again`으로 가져올 수도 있다. 철자는 훑을 자리를 줄이는 거름일 뿐이고, 그 함수인지는
        `_refers`가 이름 해석으로 정한다.

        Args:
            name: 함수 정의 이름.

        Returns:
            철자 집합.
        """
        if self._renames is None:
            self._renames = self._import_renames()
        names = {name}
        pending = [name]
        while pending:
            for alias in self._renames.get(pending.pop(), ()):
                if alias not in names:
                    names.add(alias)
                    pending.append(alias)
        return frozenset(names)

    def _import_renames(self) -> dict[str, set[str]]:
        """프로젝트(테스트 경로 제외)의 `from … import A as B`를 A → {B}로 모은다.

        Returns:
            가져온 이름 → 별칭 집합.
        """
        renames: dict[str, set[str]] = {}
        for path in self.symbols.project.python_files():
            text = None if is_test_path(path) else self.symbols.project.read_text(path)
            index = self.symbols.index(path) if text is not None and " as " in text else None
            for node in ast.walk(index.module.tree) if index is not None else ():
                for alias in node.names if isinstance(node, ast.ImportFrom) else ():
                    if alias.asname is not None and alias.asname != alias.name:
                        renames.setdefault(alias.name, set()).add(alias.asname)
        return renames

    def _refers(self, path: str, node: ast.AST, function: ast.AST, spellings: frozenset[str]) -> bool:
        """노드가 그 함수를 가리키는 이름·속성 읽기인지 본다(철자가 아니라 풀린 심볼로 정한다).

        Args:
            path: 모듈 경로.
            node: 구문 노드.
            function: 함수 정의.
            spellings: 그 함수를 가리킬 수 있는 이름 철자(`_spellings`).

        Returns:
            가리키면 True.
        """
        name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
        if name not in spellings or not isinstance(getattr(node, "ctx", None), ast.Load):
            return False
        assert isinstance(node, (ast.Name, ast.Attribute))
        resolved = self.symbols.resolve_expr(path, node)
        return isinstance(resolved, ProjectSymbol) and resolved.node is function

    def _passed(
        self, path: str, call: ast.Call, position: int | None, keyword: str | None, parents: dict[int, ast.AST]
    ) -> ProjectSymbol | None:
        """호출이 매개변수 자리에 넘기는 프로젝트 클래스를 푼다.

        Args:
            path: 호출이 있는 모듈 경로.
            call: 호출 식.
            position: 매개변수의 위치(키워드 전용이면 None).
            keyword: 매개변수의 키워드 이름(위치 전용이면 None).
            parents: 부모 표.

        Returns:
            프로젝트 클래스, 풀기 인자·지역 이름·클래스가 아닌 값이면 None.
        """
        argument: ast.expr | None = None
        if position is not None and position < len(call.args):
            if any(isinstance(item, ast.Starred) for item in call.args[: position + 1]):
                return None
            argument = call.args[position]
        elif keyword is not None:
            argument = next((item.value for item in call.keywords if item.arg == keyword), None)
        if not isinstance(argument, (ast.Name, ast.Attribute)):
            return None
        root: ast.expr = argument
        while isinstance(root, ast.Attribute):
            root = root.value
        if not isinstance(root, ast.Name) or _local_owner(root, root.id, parents) is not None:
            return None
        resolved = self.symbols.resolve_expr(path, argument)
        named = isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef)
        return resolved if named and isinstance(resolved, ProjectSymbol) else None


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

    def __init__(self, symbols: SymbolTable, path: str, name: str, found: OutsideWrites, flow: _ArgumentFlow) -> None:
        """스캐너를 만든다.

        Args:
            symbols: 이름 해석기.
            path: 모듈 경로.
            name: 속성 이름.
            found: 채울 요약.
            flow: 함수 매개변수에 넘기는 클래스를 찾는 도우미.
        """
        self.symbols = symbols
        self.path = path
        self.name = name
        self.found = found
        self.flow = flow
        self.parents: dict[int, ast.AST] = {}

    def scan(self, tree: ast.Module) -> None:
        """모듈을 훑는다. 메서드 안에서는 첫 매개변수(`self`·`cls`)가 그 클래스를 가리킨다고 본다.

        Args:
            tree: 모듈 구문 트리.
        """
        self.parents = self.flow.parents(self.path, tree)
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
        symbols = self._receivers(receiver, owner, first)
        if symbols is None:
            self.found.wild = True
            return
        for symbol in symbols:
            self._record_class(symbol, use)

    def _record_class(self, symbol: ProjectSymbol, use: str) -> None:
        """수신자로 푼 클래스 하나의 쓰기·제자리 변경을 요약에 더한다.

        Args:
            symbol: 수신자 클래스.
            use: 쓰임 분류(`assign` 또는 `mutate`).
        """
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

    def _receivers(self, value: ast.expr, owner: ast.ClassDef | None, first: str | None) -> list[ProjectSymbol] | None:
        """수신자 식이 가리킬 수 있는 프로젝트 클래스를 모두 푼다.

        수신자가 모듈 수준 함수의 매개변수면(`def narrow(Other): Other.http_method_names.remove("post")`) 철자가 같은
        모듈의 클래스 `Other`가 아니라 호출 지점이 넘기는 클래스들이다(`narrow(Custom)`). 지역 이름·내포 식의 반복
        변수, 넘기는 값을 풀지 못한 매개변수는 무엇을 가리키는지 모른다.

        Args:
            value: 수신자 식.
            owner: 둘러싼 클래스.
            first: 둘러싼 메서드의 첫 매개변수 이름.

        Returns:
            프로젝트 클래스 목록, 풀지 못하면 None.
        """
        root = value
        while isinstance(root, ast.Attribute):
            root = root.value
        if isinstance(root, ast.Name) and not (owner is not None and root.id == first):
            scope = _local_owner(root, root.id, self.parents)
            if scope is not None:
                if value is root and isinstance(scope, _FUNCTIONS) and root.id in _parameters(scope):
                    return self.flow.classes(scope, root.id, self.parents.get(id(scope)))
                return None
        symbol = self._receiver(value, owner, first)
        return None if symbol is None else [symbol]

    def _receiver(self, value: ast.expr, owner: ast.ClassDef | None, first: str | None) -> ProjectSymbol | None:
        """수신자 식이 가리키는 프로젝트 클래스를 푼다.

        클래스 이름(`Custom`, `views.Custom`), 메서드의 첫 매개변수(`self`·`cls`), 그 클래스(`type(self)`,
        `self.__class__`)를 받는다. 지역 이름이 가린 철자는 `_receivers`가 먼저 가린다.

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
