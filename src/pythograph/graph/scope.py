"""어휘 범위를 따르는 정적 값 해석기.

파이썬 이름 규칙(LEGB)대로 푼다: 함수 지역 → 바깥 함수(클래스 범위는 건너뛴다) → 모듈 전역(import·정의·대입,
`from x import *`) → 내장 이름. 클래스 본문은 자기 본문 이름을 먼저 본다. 지역 이름은 흐름을 따지지 않는 근사다 —
한 범위에서 두 번 이상 묶인 이름은 모르는 값이다(추측하지 않는다). 매개변수는 첫 매개변수(`self`·`cls`)와
프로젝트 클래스 주석만 값을 안다.

속성은 모듈 속성·재수출(`__init__`), 프로젝트 클래스의 MRO(메서드·중첩 클래스·클래스 속성·프레임워크 멤버),
외부 이름의 점 경로로 푼다. 호출 결과는 생성자(정확한 인스턴스)와 프로젝트 클래스 반환 주석(하위 클래스 가능)만
안다.

모듈 전역과 클래스 본문 속성의 값은 다시 쓰이지 않을 때만 안다: 모듈 수준 묶음이 둘 이상(조건부 대입 포함)이거나 함수가
`global`로 다시 묶거나, 프로젝트 어딘가에 같은 이름의 속성 쓰기(`mod.repo = …`, `obj.repo = …`, 리터럴 `setattr`)가
있으면 모른다. 클래스 본문 값이 서술자(`__get__`을 정의한 프로젝트 클래스 인스턴스)여도 모른다. 모르는 수신자의
호출은 `bound` 값 흐름(`flow.py`)이 모든 쓰기를 합쳐 다시 본다.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass

from pythograph.graph.framework_table import FRAMEWORK_CLASSES
from pythograph.graph.index import MODULE_NAME, Definition, DefinitionIndex, body_nodes, body_statements
from pythograph.graph.mro import Linearizer, Member
from pythograph.graph.values import (
    AttributeValue,
    ClassValue,
    ExternalResult,
    ExternalValue,
    FrameworkMethodValue,
    FunctionValue,
    InstanceValue,
    MethodValue,
    ModuleValue,
    SuperValue,
    UnknownValue,
    Value,
)
from pythograph.source.lexical import COMPREHENSION, LAMBDA
from pythograph.source.symbols import (
    ExternalSymbol,
    ImportBinding,
    MemberSymbol,
    ModuleSymbol,
    ProjectSymbol,
    Symbol,
    SymbolTable,
    ValueSymbol,
    absolute_module,
    symbol_id,
    uses_namespace,
)
from pythograph.source.syntax import parse_annotation

#: 값을 따라가는 최대 깊이다(순환·과도한 재귀 방지).
MAX_VALUE_DEPTH = 32

#: 내장 이름(CPython 3.13 `dir(builtins)`의 공개 이름). 실행 중인 인터프리터와 무관하게 같은 결과를 내려고 고정한다.
BUILTIN_NAMES = frozenset(
    """ArithmeticError AssertionError AttributeError BaseException BaseExceptionGroup BlockingIOError BrokenPipeError
    BufferError BytesWarning ChildProcessError ConnectionAbortedError ConnectionError ConnectionRefusedError
    ConnectionResetError DeprecationWarning EOFError Ellipsis EncodingWarning EnvironmentError Exception
    ExceptionGroup False FileExistsError FileNotFoundError FloatingPointError FutureWarning GeneratorExit IOError
    ImportError ImportWarning IndentationError IndexError InterruptedError IsADirectoryError KeyError
    KeyboardInterrupt LookupError MemoryError ModuleNotFoundError NameError None NotADirectoryError NotImplemented
    NotImplementedError OSError OverflowError PendingDeprecationWarning PermissionError ProcessLookupError
    PythonFinalizationError RecursionError ReferenceError ResourceWarning RuntimeError RuntimeWarning
    StopAsyncIteration StopIteration SyntaxError SyntaxWarning SystemError SystemExit TabError TimeoutError True
    TypeError UnboundLocalError UnicodeDecodeError UnicodeEncodeError UnicodeError UnicodeTranslateError
    UnicodeWarning UserWarning ValueError Warning ZeroDivisionError abs aiter all anext any ascii bin bool breakpoint
    bytearray bytes callable chr classmethod compile complex copyright credits delattr dict dir divmod enumerate eval
    exec exit filter float format frozenset getattr globals hasattr hash help hex id input int isinstance issubclass
    iter len license list locals map max memoryview min next object oct open ord pow print property quit range repr
    reversed round set setattr slice sorted staticmethod str sum super tuple type vars zip __import__ __name__
    __file__ __doc__ __package__ __spec__ __loader__ __build_class__ __debug__""".split()  # noqa: SIM905 — 긴 고정 목록
)

#: 매개변수 이름 수집 대상 인자 필드다.
_PARAMETER_FIELDS = ("posonlyargs", "args", "kwonlyargs")

#: 감싼 정의의 범위 안에 있지만 자기 이름을 묶는 범위 종류 → 그 이름을 모르는 이유다.
_INLINE_REASONS = {LAMBDA: "lambda-parameter", COMPREHENSION: "comprehension-variable"}


@dataclass(frozen=True)
class Binding:
    """지역 이름 묶음 하나.

    Attributes:
        kind: `param`·`assign`·`def`·`import`·`opaque`.
        value: 대입 값 식(`assign`), 주석 식(`param`).
        position: 매개변수 순번(`param`, 가변 인자는 -1).
        definition: 중첩 정의(`def`).
        binding: import 묶음(`import`).
        reason: 모르는 값의 이유(`opaque`).
    """

    kind: str
    value: ast.expr | None = None
    position: int = 0
    definition: Definition | None = None
    binding: ImportBinding | None = None
    reason: str = ""


@dataclass
class ScopeBindings:
    """한 함수·클래스 범위의 이름 묶음.

    Attributes:
        names: 이름 → 묶음 목록.
        globals: `global` 선언 이름.
        nonlocals: `nonlocal` 선언 이름.
    """

    names: dict[str, list[Binding]]
    globals: set[str]
    nonlocals: set[str]


class Resolver:
    """프로젝트 전체의 정적 값 해석기."""

    def __init__(self, index: DefinitionIndex, symbols: SymbolTable) -> None:
        """해석기를 만든다.

        Args:
            index: 선언 색인.
            symbols: 모듈 색인·이름 해석기.
        """
        self.index = index
        self.symbols = symbols
        self.linearizer = Linearizer(index, self._base_value)
        self._bindings: dict[str, ScopeBindings] = {}
        # (범위 id, 식 id) → (식, 값). 식을 값과 함께 담아, 임시로 파싱한 식(문자열 주석)이 해제된 뒤 같은 id를 받은
        # 다른 식이 이 값을 가져가지 못하게 한다.
        self._memo: dict[tuple[str, int], tuple[ast.expr, Value]] = {}
        self._active: set[tuple[str, str]] = set()
        self._annotations: dict[int, tuple[ast.Constant, ast.expr | None]] = {}
        # 다시 쓰기 규칙의 입력(`build.scan_modules`가 넣는다, None이면 모든 모듈을 본다).
        self.written_attributes: frozenset[str] = frozenset()
        self.global_paths: frozenset[str] | None = None
        self.namespace_paths: frozenset[str] | None = None
        self._global_writers: dict[str, set[str]] | None = None
        self._attribute_writes: dict[str, list[tuple[Definition, ast.expr]]] | None = None
        self._rewritten: dict[tuple[str, str], bool] = {}
        # (범위 id, 이름, 별칭 깊이) → 여러 번 묶인 이름의 후보 값(`_candidate_values`).
        self._candidates: dict[tuple[str, str, int], list[Value] | None] = {}

    def _base_value(self, definition: Definition, expr: ast.expr) -> Value:
        """클래스 기반 식을 클래스를 감싼 범위에서 푼다.

        Args:
            definition: 클래스 정의.
            expr: 기반 식.

        Returns:
            값.
        """
        assert definition.parent is not None
        return self.value(definition.parent, expr)

    def value(self, scope: Definition, expr: ast.expr, depth: int = 0) -> Value:
        """식의 값을 푼다(메모).

        Args:
            scope: 식을 담은 범위(모듈·클래스·함수 정의).
            expr: 식.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        key = (scope.id, id(expr))
        cached = self._memo.get(key)
        if cached is not None and cached[0] is expr:
            return cached[1]
        if depth > MAX_VALUE_DEPTH:
            return UnknownValue("depth-limit")
        result = self._compute(scope, expr, depth)
        self._memo[key] = (expr, result)
        return result

    def known_value(self, scope: Definition, expr: ast.expr) -> Value | None:
        """이미 푼 식의 값을 돌려준다(메모에 없으면 None이고 새로 풀지 않는다).

        식을 새로 풀면 MRO·값 메모가 채워지는 순서가 바뀐다. 깊은 상속 사슬·순환의 근사는 처음 계산한 순서를 따르므로,
        판정 순서를 지켜야 하는 호출자(값 흐름의 쓰기 색인)는 이미 푼 값만 미리 쓰고 나머지는 원래 판정할 때 푼다.

        Args:
            scope: 식을 담은 범위.
            expr: 식.

        Returns:
            값, 아직 풀지 않았으면 None.
        """
        cached = self._memo.get((scope.id, id(expr)))
        return cached[1] if cached is not None and cached[0] is expr else None

    def _compute(self, scope: Definition, expr: ast.expr, depth: int) -> Value:
        """식 종류별로 값을 계산한다.

        Args:
            scope: 범위.
            expr: 식.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        if isinstance(expr, ast.Name):
            inline = self.inline_binding(scope, expr)
            if inline is not None:
                return UnknownValue(inline)
            return self.name_value(self.reading_scope(scope, expr), expr.id, depth + 1)
        if isinstance(expr, ast.Attribute):
            return self.member_value(scope, self.value(scope, expr.value, depth + 1), expr.attr, depth + 1)
        if isinstance(expr, ast.Call):
            return self.call_value(scope, expr, depth + 1)
        if isinstance(expr, ast.NamedExpr):
            return self.value(scope, expr.value, depth + 1)
        if isinstance(expr, ast.Await):
            return UnknownValue("call-result")
        return UnknownValue("dynamic-expression")

    def inline_binding(self, scope: Definition, node: ast.Name) -> str | None:
        """이름 읽기가 람다 매개변수나 컴프리헨션 변수를 읽는지 본다.

        람다 본문과 컴프리헨션은 감싼 정의의 범위 안에서 방문하지만 자기 이름을 따로 묶는다. 그 이름은 바깥 지역
        변수·모듈 전역과 철자가 같아도 다른 값이다. 판정은 모듈의 어휘 범위 색인(`source.lexical`)이 한다: 맨 바깥
        `for`의 반복 대상 식과 람다 기본값은 바깥 범위에서 평가되므로 가려지지 않는다.

        Args:
            scope: 이름을 담은 정의.
            node: 이름 노드.

        Returns:
            가려졌으면 모르는 값의 이유(`lambda-parameter`·`comprehension-variable`), 아니면 None.
        """
        owner = scope.module.lexical().owner(node)
        if owner is None:
            return None
        return _INLINE_REASONS.get(owner.kind)

    def reading_scope(self, scope: Definition, node: ast.Name) -> Definition:
        """이름 읽기를 풀기 시작할 정의를 돌려준다.

        람다 본문과 컴프리헨션은 감싼 정의의 범위 안에서 방문하지만, 클래스 본문 안에 있으면 클래스 이름공간을 보지
        못한다(파이썬에서 클래스 본문의 이름은 본문 바로 아래 식에서만 보인다). `class C: load = …;
        rows = [load() for _ in [1]]`의 `load`와 `class C: URL = …; send = lambda: get(URL)`의 `URL`은 모듈 이름이다.
        그런 읽기는 클래스를 건너뛴 바깥 정의에서 풀기 시작한다. 컴프리헨션의 첫 반복 대상 식처럼 클래스 본문에서
        바로 평가되는 읽기는 그대로다.

        Args:
            scope: 이름을 담은 정의.
            node: 이름 노드(읽기).

        Returns:
            이름을 찾기 시작할 정의.
        """
        if scope.kind != "class":
            return scope
        use = scope.module.lexical().use_scope(node)
        if use is None or use.kind not in (LAMBDA, COMPREHENSION):
            return scope
        current = scope
        while current.kind == "class" and current.parent is not None:
            current = current.parent
        return current

    def name_value(self, scope: Definition, name: str, depth: int) -> Value:
        """이름을 어휘 범위 규칙대로 푼다.

        Args:
            scope: 이름을 쓰는 범위.
            name: 이름.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        current: Definition | None = scope
        first = True
        while current is not None:
            if current.kind == "module":
                return self.module_name_value(current.path, name, depth)
            if first or current.kind != "class":
                bindings = self.bindings(current)
                if name in bindings.globals:
                    return self.module_name_value(current.path, name, depth)
                if name in bindings.names and name not in bindings.nonlocals:
                    return self._binding_value(current, name, bindings.names[name], depth)
            first = False
            current = current.parent
        return UnknownValue("unresolved-name")

    def binding_candidates(self, scope: Definition, node: ast.Name, depth: int = 0) -> list[Value] | None:
        """이름이 그 범위에서 둘 이상의 서로 다른 묶음을 가지면 묶음마다의 값을 돌려준다.

        값 해석은 여러 번 묶인 이름을 모르는 값으로 두거나(지역, 프로젝트 대상이 섞인 전역) 외부 값끼리면 이름
        해석기가 고른 하나를 쓴다(`_rebound_module_name`). 어느 외부 함수인지가 사실을 바꾸는 소비자(HTTP 클라이언트의
        `get`·`post`)는 이 후보들로 다시 판정한다.

        한 번만 묶인 이름이 다른 이름의 별칭이면(`send = go`) 그 이름의 후보를 그대로 물려받는다. 별칭을 하나 거쳤다고
        `go`의 여러 묶음 가운데 이름 해석기가 고른 하나가 확정되지는 않는다.

        Args:
            scope: 이름을 쓰는 범위.
            node: 이름 노드.
            depth: 별칭을 따라간 깊이.

        Returns:
            묶음별 값 목록, 한 번만 묶였거나 람다·컴프리헨션 이름이면 None.
        """
        if self.inline_binding(scope, node) is not None:
            return None
        current: Definition | None = self.reading_scope(scope, node)
        first = True
        while current is not None and current.kind != "module":
            if first or current.kind != "class":
                bindings = self.bindings(current)
                if node.id in bindings.globals:
                    break
                if node.id in bindings.names and node.id not in bindings.nonlocals:
                    return self._alias_candidates(current, node.id, bindings.names[node.id], depth)
            first = False
            current = current.parent
        module = self.index.definitions.get(symbol_id(scope.path, MODULE_NAME))
        if module is None:
            return None
        found = self._alias_candidates(module, node.id, self.bindings(module).names.get(node.id, []), depth)
        return self._with_rewrite(found, self._module_name_rewritten(module.path, node.id))

    def _alias_candidates(
        self, scope: Definition, name: str, bindings: list[Binding], depth: int
    ) -> list[Value] | None:
        """묶음 목록의 후보 값을 구한다. 유일한 묶음이 이름 별칭이면 그 이름의 후보를 따라간다.

        Args:
            scope: 묶음이 있는 범위.
            name: 묶인 이름.
            bindings: 묶음 목록.
            depth: 별칭을 따라간 깊이.

        Returns:
            값 목록, 후보가 하나뿐이면 None.
        """
        found = self._candidate_values(scope, name, bindings, depth)
        if found is not None:
            return found
        distinct = distinct_bindings(bindings)
        if len(distinct) != 1:
            return None
        return self._followed_candidates(scope, distinct[0], depth)

    def _followed_candidates(self, scope: Definition, binding: Binding, depth: int) -> list[Value] | None:
        """묶음 하나가 이름 별칭(`send = go`)이나 import면 그것이 가리키는 이름의 후보를 따라간다.

        Args:
            scope: 묶음이 있는 범위.
            binding: 묶음.
            depth: 별칭을 따라간 깊이.

        Returns:
            값 목록, 가리키는 이름의 후보가 하나뿐이거나 따라갈 수 없는 묶음이면 None.
        """
        if depth >= MAX_VALUE_DEPTH:
            return None
        if binding.kind == "assign" and isinstance(binding.value, (ast.Name, ast.Attribute)):
            return self.callee_candidates(scope, binding.value, depth + 1)
        if binding.kind == "import" and binding.binding is not None:
            return self._route_candidates(self.symbols.resolve_binding(binding.binding), depth + 1)
        return None

    @staticmethod
    def _with_rewrite(found: list[Value] | None, rewritten: bool) -> list[Value] | None:
        """후보를 모은 이름을 다른 곳에서 다시 쓰면(`helper.go = local`) 모르는 값을 후보에 더한다.

        속성 쓰기가 어느 호출보다 먼저 실행되는지는 증명하지 않는다. 후보가 모두 HTTP 함수여도 실제로 불리는 것은
        덮어쓴 값일 수 있으므로, 소비자가 후보만 보고 호출을 사실로 내지 않게 한다.

        Args:
            found: 후보 값 목록 또는 None.
            rewritten: 그 이름을 모듈 본문 밖에서 다시 쓰는지.

        Returns:
            다시 쓰면 모르는 값을 더한 목록, 아니면 그대로.
        """
        if found is None or not rewritten:
            return found
        return _distinct_values([*found, UnknownValue("rebound-global")])

    def _route_candidates(self, symbol: Symbol | None, depth: int) -> list[Value] | None:
        """import로 닿은 이름이 거쳐 온 모듈 가운데 그 이름을 여러 대상으로 묶은 곳이 있으면 그 후보를 돌려준다.

        `helper.py`가 `from requests import get as go` 뒤 `if False: from requests import post as go`를 두면
        `from helper import go`로 가져온 쪽에서도 `go`는 두 후보다. 가져온 모듈에서 한 번만 묶였다고 이름 해석기가 고른
        하나가 확정되지는 않는다. 쓰는 쪽에 가까운 묶음부터 본다.

        Args:
            symbol: import 묶음의 해석 결과.
            depth: 별칭을 따라간 깊이.

        Returns:
            값 목록, 거친 묶음이 모두 대상 하나면 None.
        """
        route = list(getattr(symbol, "via", ()))
        if isinstance(symbol, ValueSymbol):
            route.append((symbol.path, symbol.name))
        rewritten = False
        for path, name in route:
            module = self.index.definitions.get(symbol_id(path, MODULE_NAME))
            if module is None:
                continue
            # 후보를 찾은 경유지와 그보다 쓰는 쪽에 가까운 경유지의 이름을 다시 쓰면 후보가 아닌 값이 불릴 수 있다.
            rewritten = rewritten or self._module_name_rewritten(path, name)
            bindings = self.bindings(module).names.get(name, [])
            found = self._candidate_values(module, name, bindings, depth)
            if found is not None:
                return self._with_rewrite(found, rewritten)
            distinct = distinct_bindings(bindings)
            if len(distinct) == 1 and distinct[0].kind == "assign" and depth < MAX_VALUE_DEPTH:
                value = distinct[0].value
                if isinstance(value, (ast.Name, ast.Attribute)):
                    return self._with_rewrite(self.callee_candidates(module, value, depth + 1), rewritten)
        return None

    def callee_candidates(self, scope: Definition, expr: ast.expr, depth: int = 0) -> list[Value] | None:
        """이름·속성 사슬(`go`, `helper.go`, `pkg.helper.go`)이 가리킬 수 있는 값이 둘 이상이면 그 후보를 돌려준다.

        뿌리 이름의 후보(`binding_candidates`)에 속성을 차례로 적용하고, 수신자가 모듈 하나로 풀리면 그 모듈에서 속성
        이름의 후보를 본다(`import helper` 뒤 `helper.go`).

        Args:
            scope: 식을 쓰는 범위.
            expr: 이름 또는 속성 식.
            depth: 별칭을 따라간 깊이.

        Returns:
            값 목록, 후보가 하나뿐이거나 이름·속성 사슬이 아니면 None.
        """
        if isinstance(expr, ast.Name):
            return self.binding_candidates(scope, expr, depth)
        if not isinstance(expr, ast.Attribute):
            return None
        base = self.callee_candidates(scope, expr.value, depth)
        if base is not None:
            return _distinct_values([self.member_value(scope, value, expr.attr, 0) for value in base])
        receiver = self.value(scope, expr.value)
        module = (
            self.index.definitions.get(symbol_id(receiver.path, MODULE_NAME))
            if isinstance(receiver, ModuleValue)
            else None
        )
        if module is None:
            return None
        found = self._alias_candidates(module, expr.attr, self.bindings(module).names.get(expr.attr, []), depth + 1)
        return self._with_rewrite(found, self._module_name_rewritten(module.path, expr.attr))

    def _candidate_values(
        self, scope: Definition, name: str, bindings: list[Binding], depth: int = 0
    ) -> list[Value] | None:
        """묶음 목록이 둘 이상이면 묶음마다 값을 풀고, 묶음이 가리키는 이름도 여러 후보면 그 후보를 모두 합친다.

        `from helper import go` 뒤 `if False: from requests import post as go`에서 첫 묶음은 `helper.go`의 후보
        (`get`·`post`)를 모두 물려받는다. 묶음마다 이름 해석기가 고른 값 하나만 쓰면, `helper`의 마지막 묶음(`post`)과
        두 번째 묶음(`post`)이 같아 보여 실제로 불리는 `get`이 후보에서 사라진다.

        같은 값은 한 번만 담고(처음 나온 순서), 같은 범위·이름·깊이의 계산은 한 번만 한다. `if c: a2, b2 = a1, b1` /
        `else: a2, b2 = b1, a1` 같은 단계를 k번 거치면 마지막 이름에서 앞 단계 이름으로 가는 길이 2^k개다. 길마다 다시
        계산하고 후보를 복제하면 서로 다른 대상이 둘뿐이어도 목록과 시간이 단계 수의 지수로 는다.

        Args:
            scope: 묶음이 있는 범위.
            name: 묶인 이름.
            bindings: 그 범위에서 `name`의 묶음 목록.
            depth: 별칭을 따라간 깊이.

        Returns:
            중복 없는 값 목록, 서로 다른 묶음이 둘 미만이면 None. 호출자는 돌려받은 목록을 바꾸지 않는다.
        """
        key = (scope.id, name, depth)
        if key in self._candidates:
            return self._candidates[key]
        distinct = distinct_bindings(bindings)
        values: list[Value] | None = None
        if len(distinct) >= 2:
            values = []
            for binding in distinct:
                nested = self._followed_candidates(scope, binding, depth)
                values.extend(nested if nested is not None else [self._single_binding(scope, binding, 0)])
            values = _distinct_values(values)
        self._candidates[key] = values
        return values

    def _binding_value(self, scope: Definition, name: str, bindings: list[Binding], depth: int) -> Value:
        """지역 묶음의 값을 푼다. 두 번 이상 묶였으면 모른다.

        Args:
            scope: 묶음이 있는 범위.
            name: 이름.
            bindings: 묶음 목록.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        bindings = distinct_bindings(bindings)
        if len(bindings) != 1:
            return UnknownValue("rebound-local")
        key = (scope.id, name)
        if key in self._active:
            return UnknownValue("recursive-binding")
        self._active.add(key)
        try:
            return self._single_binding(scope, bindings[0], depth)
        finally:
            self._active.discard(key)

    def _single_binding(self, scope: Definition, binding: Binding, depth: int) -> Value:
        """묶음 하나의 값을 푼다.

        Args:
            scope: 범위.
            binding: 묶음.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        if binding.kind == "def" and binding.definition is not None:
            return _definition_value(binding.definition)
        if binding.kind == "assign" and binding.value is not None:
            return self.value(scope, binding.value, depth + 1)
        if binding.kind == "import" and binding.binding is not None:
            return self.symbol_value(self.symbols.resolve_binding(binding.binding), depth, scope.path)
        if binding.kind == "param":
            return self._parameter_value(scope, binding, depth)
        return UnknownValue(binding.reason or "opaque-local")

    def _parameter_value(self, scope: Definition, binding: Binding, depth: int) -> Value:
        """매개변수의 값을 푼다: 메서드 첫 매개변수, 프로젝트 클래스 주석, 그 밖은 모름.

        Args:
            scope: 함수 정의.
            binding: 매개변수 묶음.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        if binding.position == 0 and scope.kind == "method" and scope.parent is not None:
            decorators = self.index.class_members(scope.parent).decorators.get(_node_name(scope.node), set())
            if "staticmethod" not in decorators:
                is_class = "classmethod" in decorators or _node_name(scope.node) == "__new__"
                return ClassValue(scope.parent, exact=False) if is_class else InstanceValue(scope.parent, exact=False)
        if binding.value is not None and scope.parent is not None:
            return self.annotation_value(scope.parent, binding.value, depth)
        return UnknownValue("parameter")

    def annotation_value(self, scope: Definition, annotation: ast.expr, depth: int) -> Value:
        """타입 주석을 인스턴스 값으로 푼다(`Optional[X]`·`X | None`·문자열 주석 포함).

        Args:
            scope: 주석을 푸는 범위.
            annotation: 주석 식.
            depth: 재귀 깊이.

        Returns:
            프로젝트 클래스면 하위 클래스 가능 인스턴스, 외부 타입이면 외부 결과, 아니면 모름.
        """
        target = _annotation_target(annotation, self._parse_annotation)
        if target is None:
            return UnknownValue("parameter")
        resolved = self.value(scope, target, depth + 1)
        if isinstance(resolved, ClassValue):
            return InstanceValue(resolved.definition, exact=False)
        if isinstance(resolved, ExternalValue):
            return ExternalResult()
        return UnknownValue("parameter")

    def _parse_annotation(self, constant: ast.Constant) -> ast.expr | None:
        """문자열 주석을 파싱한다(캐시). 상수 노드와 파싱 결과를 함께 보관해 노드 id가 재사용되지 않게 한다.

        Args:
            constant: 문자열 상수 노드.

        Returns:
            파싱한 식, 파싱할 수 없거나 너무 깊으면 None(`parse_annotation`).
        """
        cached = self._annotations.get(id(constant))
        if cached is None:
            cached = (constant, parse_annotation(str(constant.value)))
            self._annotations[id(constant)] = cached
        return cached[1]

    def module_name_value(self, path: str, name: str, depth: int) -> Value:
        """모듈 전역 이름을 푼다: 정의·import·대입 → 프로젝트 `*` import → 내장 이름.

        Args:
            path: 모듈 경로.
            name: 이름.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        rebound = self._rebound_module_name(path, name, depth)
        if rebound is not None:
            return rebound
        symbol = self.symbols.resolve_name(path, name)
        if symbol is not None:
            return self.symbol_value(symbol, depth, path)
        # 프로젝트 `*` import는 이름 해석기가 따라간다. 외부·`__all__` 미확정 모듈의 `*`를 만나면 그 이름(내장 이름
        # 포함)을 그 모듈이 가릴 수 있어 모른다.
        if self.symbols.star_blocked(path, name):
            return UnknownValue("star-import")
        return ExternalValue(f"builtins.{name}") if name in BUILTIN_NAMES else UnknownValue("unresolved-name")

    def _rebound_module_name(self, path: str, name: str, depth: int) -> Value | None:
        """모듈 수준에서 같은 이름을 두 번 이상 묶었으면(정의·import·대입이 섞임) 그 값을 정한다.

        이름 해석기(`resolve_name`)는 문장 순서와 무관하게 정의 → import → 대입 순으로 하나를 고른다. `def fast` 뒤
        `from x import run as fast`나 `try: import … except ImportError: import …`의 실행 대상은 그 선택과 다를 수 있다.
        정의·import 묶음만 있고 다른 곳에서 다시 쓰지 않으며 모두 같은 대상을 가리키면 그 값, 모두 외부 값이면(프로젝트
        대상이 없어 간선도 없다) 평소 해석, 그 밖에는 추측하지 않고 모르는 값(`rebound-global`)이다. 대입 묶음은 같은
        식이라도 새 객체이고 다른 곳의 쓰기를 따져야 하므로 값을 합치지 않는다. 같은 정의를 조건부로 다시 정의한 것은
        한 묶음이다. 다른 모듈이 이 이름을 import하거나 모듈 속성으로 읽을 때도 같은 판정을 쓴다(`_rebound_route`).

        Args:
            path: 모듈 경로.
            name: 이름.
            depth: 재귀 깊이.

        Returns:
            값, 한 번만 묶였거나 모두 외부 값이면 None(평소 해석).
        """
        module = self.index.definitions.get(symbol_id(path, MODULE_NAME))
        if module is None:
            return None
        bindings = distinct_bindings(self.bindings(module).names.get(name, []))
        if len(bindings) < 2:
            return None
        if depth > MAX_VALUE_DEPTH:
            return UnknownValue("depth-limit")
        # 재수출 사슬이 서로를 가리키면(`a.f`가 `b.f`를, `b.f`가 `a.f`를 다시 묶음) 판정이 돌기만 하므로 모른다.
        key = (symbol_id(path, "<rebound>"), name)
        if key in self._active:
            return UnknownValue("recursive-binding")
        self._active.add(key)
        try:
            values = [self._single_binding(module, binding, depth + 1) for binding in bindings]
        finally:
            self._active.discard(key)
        same = all(value == values[0] for value in values[1:]) and not isinstance(values[0], UnknownValue)
        named = all(binding.kind in ("def", "import") for binding in bindings)
        if same and named and self._unwritten_global(module, name):
            return values[0]
        if all(isinstance(value, (ExternalValue, ExternalResult)) for value in values):
            # 프로젝트 대상이 없어 간선은 어느 쪽이든 없다. 평소 해석(정의 → import → 대입)을 그대로 써서 외부 기반
            # 클래스(`try: from django.views.generic import ListView / except: ListView = object`)의 프레임워크
            # 정점과 routes usr를 지킨다.
            return None
        return UnknownValue("rebound-global")

    def _rebound_route(self, symbol: Symbol | None, depth: int) -> Value | None:
        """해석 결과가 거쳐 온 모듈 수준 묶음 중 다시 묶인 이름이 있으면 그 값을 정한다.

        다른 모듈에서 `from pkg import parse`·`pkg.parse`로 닿은 이름도 `pkg`가 `parse`를 섞어 묶었으면
        (`try: from pkg._speedups import parse / except ImportError: from pkg._pure import parse`) 같은 모듈 안 참조와
        똑같이 확정하지 않는다. 쓰는 쪽에 가까운 묶음부터 본다.

        Args:
            symbol: 해석 결과.
            depth: 재귀 깊이.

        Returns:
            다시 묶인 묶음의 값, 거친 묶음이 모두 한 번씩만 묶였으면 None.
        """
        for path, name in getattr(symbol, "via", ()):
            rebound = self._rebound_module_name(path, name, depth + 1)
            if rebound is not None:
                return rebound
            # 경유지의 이름을 다른 곳에서 다시 쓰면(`helper.target = other`, 그 모듈 함수의 `global target` 대입)
            # 그 이름을 거친 읽기는 원래 정의에 닿지 않을 수 있다. 정의를 가진 모듈의 쓰기만 보면 재수출을 한 번
            # 거친 것만으로 원래 대상이 되살아난다.
            if self._module_name_rewritten(path, name):
                return UnknownValue("rebound-global")
        return None

    def symbol_value(self, symbol: Symbol | None, depth: int, origin: str | None = None) -> Value:
        """모듈 색인의 해석 결과를 값으로 바꾼다.

        Args:
            symbol: 해석 결과.
            depth: 재귀 깊이.
            origin: 이름을 묶은 모듈 경로(외부 판정의 암묵 루트용, 모르면 None).

        Returns:
            값.
        """
        rebound = self._rebound_route(symbol, depth)
        if rebound is not None:
            return rebound
        if isinstance(symbol, ProjectSymbol):
            definition = self.index.by_node.get(symbol.node)
            if definition is None:
                return UnknownValue("excluded-source")
            if self.definition_rebound(definition):
                return UnknownValue("rebound-global")
            return _definition_value(definition)
        if isinstance(symbol, ModuleSymbol):
            return ModuleValue(symbol.path, symbol.dotted)
        if isinstance(symbol, ExternalSymbol):
            return self._external_value(symbol.dotted, origin)
        if isinstance(symbol, ValueSymbol):
            module = self.index.definitions.get(f"{symbol.path}#<module>")
            if module is None:
                return UnknownValue("excluded-source")
            if not self._stable_global(module, symbol.name):
                return UnknownValue("rebound-global")
            return self.value(module, symbol.node, depth + 1)
        if isinstance(symbol, MemberSymbol):
            owner = self.index.by_node.get(symbol.owner.node)
            if owner is None:
                return UnknownValue("excluded-source")
            return self._class_member(ClassValue(owner), symbol.name)
        return UnknownValue("unresolved-name")

    def _external_value(self, dotted: str, origin: str | None = None) -> Value:
        """외부 점 경로를 값으로 바꾼다. 최상위 패키지가 프로젝트에 있으면 풀지 못한 import다.

        `origin`(그 이름을 묶은 모듈)이 있으면 모듈 루트 밖 암묵 루트(`Project.unrooted_module`)도 본다 — `manage.py`
        없는 `backend/app/api.py`의 `from app.models import load`는 외부가 아니다.

        Args:
            dotted: 점 경로.
            origin: 이름을 묶은 모듈 경로(모르면 None).

        Returns:
            외부 값 또는 모름.
        """
        top = dotted.split(".")[0]
        project = self.symbols.project
        if project.resolve_module(top) is not None:
            return UnknownValue("unresolved-import")
        if origin is not None and project.unrooted_module(origin, top):
            return UnknownValue("unresolved-import")
        return ExternalValue(dotted)

    def member_value(self, scope: Definition, base: Value, name: str, depth: int) -> Value:
        """값의 속성을 푼다.

        Args:
            scope: 식을 담은 범위.
            base: 속성을 가진 값.
            name: 속성 이름.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        if isinstance(base, ModuleValue):
            return self.symbol_value(self.symbols.member(ModuleSymbol(base.path, base.dotted), name), depth, base.path)
        if isinstance(base, ExternalValue):
            return ExternalValue(f"{base.dotted}.{name}")
        if isinstance(base, (ClassValue, InstanceValue)):
            return self._class_member(base, name)
        if isinstance(base, SuperValue):
            return self._super_member(base, name)
        if isinstance(base, AttributeValue):
            return self.member_value(scope, self.attribute_target(base, depth), name, depth + 1)
        if isinstance(base, MethodValue) and base.is_property:
            return self.member_value(scope, self._return_value(base.member, depth), name, depth + 1)
        if isinstance(base, FrameworkMethodValue) and base.is_property:
            return UnknownValue("untyped-receiver")
        if isinstance(base, (FunctionValue, MethodValue, FrameworkMethodValue)):
            return UnknownValue("function-attribute")
        return UnknownValue("untyped-receiver")

    def attribute_target(self, attribute: AttributeValue, depth: int) -> Value:
        """클래스 속성 값 식을 그 클래스 본문 범위에서 푼다.

        Args:
            attribute: 클래스 속성.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        if attribute.name in self.written_attributes or class_bindings(attribute.owner, attribute.name) > 1:
            return UnknownValue("rebound-attribute")
        value = self.value(attribute.owner, attribute.expr, depth + 1)
        if isinstance(value, InstanceValue) and self._is_descriptor(value.definition):
            return UnknownValue("descriptor")
        return value

    def _stable_global(self, module: Definition, name: str) -> bool:
        """모듈 전역이 한 번만 묶이고 다른 곳에서 다시 쓰이지 않는지 본다.

        Args:
            module: 모듈 정의.
            name: 이름.

        Returns:
            그렇다면 True.
        """
        if len(self.bindings(module).names.get(name, [])) > 1:
            return False
        return self._unwritten_global(module, name)

    def _unwritten_global(self, module: Definition, name: str) -> bool:
        """모듈 전역을 다른 곳(속성 쓰기·`global` 대입·이름공간 사전)에서 다시 쓰지 않는지 본다.

        Args:
            module: 모듈 정의.
            name: 이름.

        Returns:
            그렇다면 True.
        """
        if name in self.written_attributes:
            return False
        writers = self._global_writer_names().get(module.path, set())
        return name not in writers and _NAMESPACE_WRITE not in writers

    def _global_writer_names(self) -> dict[str, set[str]]:
        """모듈 경로 → 그 모듈 함수가 `global`로 선언하고 다시 묶는 이름이다(한 번 계산한다).

        Returns:
            사전.
        """
        if self._global_writers is None:
            table: dict[str, set[str]] = {}
            for definition in self.index.definitions.values():
                paths = self.global_paths
                if definition.kind in ("function", "method") and (paths is None or definition.path in paths):
                    bindings = self.bindings(definition)
                    table.setdefault(definition.path, set()).update(bindings.globals & set(bindings.names))
            for module in self.index.modules:
                candidates = self.namespace_paths
                if (candidates is None or module.path in candidates) and uses_namespace(module.module.module.tree):
                    table.setdefault(module.path, set()).add(_NAMESPACE_WRITE)
            self._global_writers = table
        return self._global_writers

    def definition_rebound(self, definition: Definition) -> bool:
        """모듈 수준 함수·클래스 이름을 다른 곳에서 다시 묶는지 본다.

        `def target` 뒤에 어느 함수가 `global target; target = other`로 다시 묶거나, 프로젝트 어디서든 그 모듈의
        속성으로 쓰면(`mod.target = other`, 리터럴 `setattr(mod, "target", other)`) 이름이 가리키는 대상은 그 정의가
        아닐 수 있다. 수신자가 그 모듈로 풀리는 쓰기만 센다. 타입 모르는 수신자의 같은 이름 쓰기(`request.user = …`)는
        데이터 속성이 대부분이라 정의 이름을 가리지 않는 것으로 본다(대입 값 전역은 `_unwritten_global`이 넓게 본다).

        Args:
            definition: 함수·클래스 정의.

        Returns:
            다시 묶으면 True.
        """
        parent = definition.parent
        name = _node_name(definition.node)
        if parent is None or parent.kind != "module" or not name:
            return False
        return self._module_name_rewritten(parent.path, name)

    def _module_name_rewritten(self, path: str, name: str) -> bool:
        """모듈 수준 이름을 모듈 본문 밖에서 다시 쓰는지 본다(`global` 대입, 그 모듈로 풀리는 수신자의 속성 쓰기).

        정의한 모듈의 이름(`definition_rebound`)과 그 정의에 닿기까지 거친 import 묶음(`_rebound_route`)이 같은
        판정을 쓴다.

        Args:
            path: 모듈 경로.
            name: 이름.

        Returns:
            다시 쓰면 True.
        """
        key = (symbol_id(path, MODULE_NAME), name)
        cached = self._rewritten.get(key)
        if cached is None:
            # 판정 중 다시 들어오면(수신자 식이 이 이름을 거친다) 추측하지 않고 다시 묶인 것으로 둔다.
            self._rewritten[key] = True
            cached = name in self._global_writer_names().get(path, set()) or any(
                isinstance(receiver, ModuleValue) and receiver.path == path for receiver in self._write_receivers(name)
            )
            self._rewritten[key] = cached
        return cached

    def method_rebound(self, receiver: Definition, name: str) -> bool:
        """수신자 클래스의 메서드 이름을 속성 쓰기로 다시 묶는지 본다.

        `Gate.call = other`·`setattr(Gate, "call", other)`(클래스 속성 덮어쓰기)나 `self.call = other`·
        `gate.call = other`(인스턴스 속성이 메서드를 가린다)가 수신자와 상속으로 이어진 프로젝트 클래스에 있으면
        `gate.call()`의 대상은 그 메서드 정의가 아닐 수 있다. property setter를 거치는 쓰기는 호출자가 뺀다.

        Args:
            receiver: 수신자의 정적 클래스.
            name: 메서드 이름.

        Returns:
            다시 묶으면 True.
        """
        key = (receiver.id, name)
        cached = self._rewritten.get(key)
        if cached is None:
            self._rewritten[key] = True
            cached = any(
                isinstance(value, (ClassValue, InstanceValue)) and self._related(receiver, value.definition)
                for value in self._write_receivers(name)
            )
            self._rewritten[key] = cached
        return cached

    def _related(self, first: Definition, second: Definition) -> bool:
        """두 프로젝트 클래스가 같거나 상속으로 이어졌는지 본다(한쪽 객체가 다른 쪽 타입일 수 있다).

        Args:
            first: 클래스 정의.
            second: 클래스 정의.

        Returns:
            그렇다면 True.
        """
        if first is second:
            return True
        return any(entry.definition is second for entry in self.linearizer.mro(first)) or any(
            entry.definition is first for entry in self.linearizer.mro(second)
        )

    def _write_receivers(self, name: str) -> list[Value]:
        """그 이름을 속성으로 쓰는 모든 자리의 수신자 값을 푼다.

        Args:
            name: 속성 이름.

        Returns:
            수신자 값 목록(쓰기가 없으면 빈 목록).
        """
        if self._attribute_writes is None:
            self._attribute_writes = _collect_attribute_writes(self.index)
        return [self.value(scope, receiver) for scope, receiver in self._attribute_writes.get(name, ())]

    def _is_descriptor(self, definition: Definition) -> bool:
        """프로젝트 클래스가 `__get__`을 정의(또는 물려받음)하는지 본다(클래스 속성 읽기가 그 반환 값이 된다).

        Args:
            definition: 클래스 정의.

        Returns:
            그렇다면 True.
        """
        return any(
            entry.definition is not None and "__get__" in self.index.class_members(entry.definition).methods
            for entry in self.linearizer.mro(definition)
        )

    def _class_member(self, base: ClassValue | InstanceValue, name: str) -> Value:
        """프로젝트 클래스·인스턴스의 멤버를 MRO로 푼다.

        Args:
            base: 클래스 또는 인스턴스 값.
            name: 멤버 이름.

        Returns:
            값.
        """
        member = self.linearizer.lookup(base.definition, name)
        return self._member_to_value(base, member)

    def _super_member(self, base: SuperValue, name: str) -> Value:
        """`super().name`을 푼다.

        Args:
            base: super 값.
            name: 멤버 이름.

        Returns:
            값.
        """
        member = self.linearizer.lookup(base.receiver, name, after=base.owner.id)
        return self._member_to_value(InstanceValue(base.receiver, exact=False), member, super_owner=base.owner.id)

    def _member_to_value(
        self, base: ClassValue | InstanceValue, member: Member, super_owner: str | None = None
    ) -> Value:
        """MRO 조회 결과를 값으로 바꾼다.

        Args:
            base: 수신자.
            member: 조회 결과.
            super_owner: `super()` 조회면 호출한 클래스 id.

        Returns:
            값.
        """
        if member.kind == "method" and member.definition is not None and member.definition.parent is not None:
            decorators = self.index.class_members(member.definition.parent).decorators.get(member.name, set())
            is_property = bool(decorators & {"property", "cached_property"})
            described = bool(decorators & {"property", "cached_property", "setter", "getter"})
            if super_owner is None and not described and self.method_rebound(base.definition, member.name):
                return UnknownValue("rebound-attribute")
            return MethodValue(base.definition, member.definition, base.exact, super_owner is not None, is_property)
        if member.kind == "class" and member.definition is not None:
            return ClassValue(member.definition)
        if member.kind == "attribute" and member.owner is not None and member.owner.definition is not None:
            assert member.expr is not None
            return AttributeValue(member.owner.definition, member.name, member.expr)
        if member.kind == "framework-method" and member.owner is not None:
            entry = FRAMEWORK_CLASSES[member.owner.key]["methods"][member.name]
            is_property = bool(entry.get("property"))
            return FrameworkMethodValue(base.definition, member.name, base.exact, is_property, super_owner)
        if member.kind in ("framework-attribute", "external"):
            return ExternalValue(f"{member.owner.key if member.owner else 'external'}.{member.name}")
        if member.kind == "unknown":
            return UnknownValue("unknown-base")
        if member.kind == "rebound":
            return UnknownValue("rebound-attribute")
        return UnknownValue("instance-attribute" if isinstance(base, InstanceValue) else "dynamic-attribute")

    def call_value(self, scope: Definition, call: ast.Call, depth: int) -> Value:
        """호출 결과 값을 푼다: 생성자, 반환 주석, `super()`·`type()`·리터럴 `getattr()`.

        Args:
            scope: 범위.
            call: 호출 식.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        callee = self.value(scope, call.func, depth + 1)
        if isinstance(callee, ClassValue):
            return InstanceValue(callee.definition, callee.exact)
        if isinstance(callee, AttributeValue):
            target = self.attribute_target(callee, depth)
            return (
                InstanceValue(target.definition, exact=False)
                if isinstance(target, ClassValue)
                else UnknownValue("call-result")
            )
        if isinstance(callee, (FunctionValue, MethodValue)):
            definition = callee.definition if isinstance(callee, FunctionValue) else callee.member
            return self._return_value(definition, depth)
        if isinstance(callee, ExternalValue):
            return self._builtin_call(scope, callee.dotted, call, depth)
        return UnknownValue("call-result")

    def _return_value(self, definition: Definition, depth: int) -> Value:
        """함수 반환 주석을 인스턴스 값으로 푼다.

        Args:
            definition: 함수 정의.
            depth: 재귀 깊이.

        Returns:
            값.
        """
        node = definition.node
        returns = node.returns if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else None
        if returns is not None and definition.parent is not None:
            resolved = self.annotation_value(definition.parent, returns, depth)
            if isinstance(resolved, InstanceValue):
                return resolved
        return UnknownValue("call-result")

    def _builtin_call(self, scope: Definition, dotted: str, call: ast.Call, depth: int) -> Value:
        """값을 아는 내장 호출(`super()`, `type(x)`, `getattr(x, "리터럴")`)을 푼다.

        Args:
            scope: 범위.
            dotted: 외부 점 경로.
            call: 호출 식.
            depth: 재귀 깊이.

        Returns:
            값, 그 밖의 외부 호출은 외부 결과.
        """
        if dotted == "builtins.super":
            return self._super_value(scope)
        if dotted == "builtins.type" and len(call.args) == 1 and not call.keywords:
            inner = self.value(scope, call.args[0], depth + 1)
            return ClassValue(inner.definition, inner.exact) if isinstance(inner, InstanceValue) else ExternalResult()
        if dotted == "builtins.getattr" and len(call.args) == 2:
            name = call.args[1]
            if isinstance(name, ast.Constant) and isinstance(name.value, str):
                base = self.value(scope, call.args[0], depth + 1)
                return self.member_value(scope, base, name.value, depth + 1)
            return UnknownValue("getattr")
        return ExternalResult()

    def _super_value(self, scope: Definition) -> Value:
        """인자 없는 `super()`를 감싼 메서드의 클래스로 푼다.

        Args:
            scope: 호출을 담은 범위.

        Returns:
            super 값 또는 모름.
        """
        current: Definition | None = scope
        while current is not None and current.kind != "method":
            current = current.parent
        if current is None or current.parent is None:
            return UnknownValue("dynamic-super")
        return SuperValue(current.parent, current.parent)

    def bindings(self, scope: Definition) -> ScopeBindings:
        """함수·클래스 범위의 이름 묶음을 모은다(캐시).

        Args:
            scope: 함수 또는 클래스 정의.

        Returns:
            묶음.
        """
        cached = self._bindings.get(scope.id)
        if cached is None:
            cached = collect_bindings(self.index, scope)
            _add_nonlocal_writes(scope, cached)
            self._bindings[scope.id] = cached
        return cached


def _collect_attribute_writes(index: DefinitionIndex) -> dict[str, list[tuple[Definition, ast.expr]]]:
    """프로젝트의 속성 쓰기(`x.name = …`, `del x.name`, 리터럴 `setattr`·`delattr`)를 이름별로 모은다.

    Args:
        index: 선언 색인.

    Returns:
        속성 이름 → (쓰기를 담은 정의, 수신자 식) 목록(정의 id 순, 소스 순).
    """
    writes: dict[str, list[tuple[Definition, ast.expr]]] = {}
    for definition in sorted(index.definitions.values(), key=lambda item: item.id):
        pending: list[ast.AST] = list(reversed(body_statements(definition)))
        while pending:
            node = pending.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            written = _written_attribute(node)
            if written is not None:
                writes.setdefault(written[1], []).append((definition, written[0]))
            pending.extend(reversed(list(ast.iter_child_nodes(node))))
    return writes


def _written_attribute(node: ast.AST) -> tuple[ast.expr, str] | None:
    """노드가 속성 쓰기면 (수신자 식, 속성 이름)을 돌려준다.

    Args:
        node: 구문 노드.

    Returns:
        (수신자, 이름), 속성 쓰기가 아니면 None.
    """
    if isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
        return node.value, node.attr
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("setattr", "delattr"):
        name = node.args[1] if len(node.args) >= 2 else None
        if isinstance(name, ast.Constant) and isinstance(name.value, str):
            return node.args[0], name.value
    return None


def _add_nonlocal_writes(scope: Definition, bindings: ScopeBindings) -> None:
    """안쪽 함수가 `nonlocal`로 다시 묶는 이름에 모르는 묶음을 하나 더한다.

    `def outer(): repo = Sql(); def reset(): nonlocal repo; repo = Mem()`의 `repo`는 `outer`에서 한 번만 대입되지만
    `reset`을 부른 뒤에는 다른 값이다. 호출 순서를 증명하지 않으므로 안쪽 쓰기가 있으면 그 이름은 두 번 묶인 이름과
    같이 값을 모른다(`rebound-local`). 읽기만 하는 클로저는 묶음을 더하지 않는다.

    Args:
        scope: 함수·클래스 정의.
        bindings: 그 범위의 묶음(고친다).
    """
    if scope.kind not in ("function", "method"):
        return
    lexical = scope.module.lexical()
    for node in body_nodes(scope):
        inner = lexical.scope_of(node)
        if inner is None:
            continue
        for name, items in inner.bound.items():
            if name in bindings.names and any(item.site is None for item in items):
                bindings.names[name].append(Binding("opaque", reason="rebound-local"))


def _distinct_values(values: list[Value]) -> list[Value]:
    """같은 값을 한 번만 남긴다(처음 나온 순서 유지).

    Args:
        values: 후보 값 목록.

    Returns:
        중복을 뺀 새 목록.
    """
    unique: list[Value] = []
    for value in values:
        if value not in unique:
            unique.append(value)
    return unique


def distinct_bindings(bindings: list[Binding]) -> list[Binding]:
    """같은 정의를 가리키는 `def` 묶음을 하나로 센다(조건부로 다시 정의한 함수·클래스는 한 정점이다).

    Args:
        bindings: 묶음 목록.

    Returns:
        중복을 뺀 목록(순서 유지).
    """
    result: list[Binding] = []
    seen: set[int] = set()
    for binding in bindings:
        if binding.kind == "def" and binding.definition is not None:
            if id(binding.definition) in seen:
                continue
            seen.add(id(binding.definition))
        result.append(binding)
    return result


def _definition_value(definition: Definition) -> Value:
    """정의를 값으로 바꾼다.

    Args:
        definition: 정의.

    Returns:
        클래스 값 또는 함수 값.
    """
    return ClassValue(definition) if definition.kind == "class" else FunctionValue(definition)


#: 모듈 이름공간을 사전으로 다루는 모듈의 표식이다(`globals()[k] = v`로 어떤 전역이든 다시 쓸 수 있다).
#: 판정(`source.symbols.uses_namespace`)은 client 모듈 상수 증명과 함께 쓴다.
_NAMESPACE_WRITE = "<namespace>"


def class_bindings(owner: Definition, name: str) -> int:
    """클래스 본문(조건문·반복문 안 포함, 메서드·중첩 정의 본문 제외)에서 이름을 묶은 횟수다.

    대입·누적·반복 변수·`with … as`·바다코끼리 대상과 import 별칭을 센다. 클래스 멤버 표(`class_members`)는 단순
    대입의 마지막 값만 가지므로, 둘 이상이거나 멤버 표에 없는 묶음이 있으면 그 속성 값을 모른다.

    Args:
        owner: 클래스 정의.
        name: 이름.

    Returns:
        횟수.
    """
    count = 0
    pending: list[ast.AST] = list(body_statements(owner))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Store):
            count += 1
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            count += sum(1 for alias in node.names if (alias.asname or alias.name.split(".")[0]) == name)
        pending.extend(ast.iter_child_nodes(node))
    return count


def _node_name(node: ast.AST) -> str:
    """정의 노드의 이름을 돌려준다.

    Args:
        node: 정의 노드.

    Returns:
        이름(없으면 빈 문자열).
    """
    return getattr(node, "name", "")


#: 문자열 주석을 파싱하는 함수 타입이다(같은 상수 노드면 같은 파싱 결과를 돌려준다).
AnnotationParser = Callable[[ast.Constant], "ast.expr | None"]


def _annotation_target(annotation: ast.expr, parse: AnnotationParser) -> ast.expr | None:
    """주석에서 클래스 이름 식을 꺼낸다.

    Args:
        annotation: 주석 식.
        parse: 문자열 주석 파서(파싱한 노드를 살려 두어 메모 키가 재사용되지 않게 한다).

    Returns:
        이름·속성 식, 모르면 None.
    """
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        parsed = parse(annotation)
        return None if parsed is None else _annotation_target(parsed, parse)
    if isinstance(annotation, (ast.Name, ast.Attribute)):
        return annotation
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return _optional_side(annotation.left, annotation.right, parse)
    if isinstance(annotation, ast.Subscript) and _subscript_name(annotation.value) in ("Optional", "Annotated"):
        inner = annotation.slice
        return _annotation_target(inner.elts[0] if isinstance(inner, ast.Tuple) and inner.elts else inner, parse)
    return None


def _optional_side(left: ast.expr, right: ast.expr, parse: AnnotationParser) -> ast.expr | None:
    """`X | None`에서 X를 꺼낸다.

    Args:
        left: 왼쪽.
        right: 오른쪽.
        parse: 문자열 주석 파서.

    Returns:
        X의 이름 식 또는 None.
    """
    if isinstance(right, ast.Constant) and right.value is None:
        return _annotation_target(left, parse)
    if isinstance(left, ast.Constant) and left.value is None:
        return _annotation_target(right, parse)
    return None


def _subscript_name(node: ast.expr) -> str:
    """첨자 식의 마지막 이름(`typing.Optional` → `Optional`)을 돌려준다.

    Args:
        node: 식.

    Returns:
        이름.
    """
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def collect_bindings(index: DefinitionIndex, scope: Definition) -> ScopeBindings:
    """범위 하나의 이름 묶음을 모은다. 중첩 정의 본문·람다·컴프리헨션 안은 들어가지 않는다.

    Args:
        index: 선언 색인.
        scope: 함수 또는 클래스 정의.

    Returns:
        묶음.
    """
    nodes = body_nodes(scope)
    if len(nodes) == 1:
        return _node_bindings(index, scope, nodes[0])
    per_node = [_node_bindings(index, scope, node) for node in nodes]
    result = ScopeBindings({}, set(), set())
    for bindings in per_node:
        for name, items in bindings.names.items():
            result.names.setdefault(name, []).extend(items)
        result.globals |= bindings.globals
        result.nonlocals |= bindings.nonlocals
    _merge_parameters(result)
    _mark_partial_names(result, per_node)
    return result


def _node_bindings(index: DefinitionIndex, scope: Definition, node: ast.AST) -> ScopeBindings:
    """정의 노드 하나(재정의 중 하나)의 매개변수와 본문 묶음을 모은다.

    Args:
        index: 선언 색인.
        scope: 노드가 속한 정의.
        node: 정의 노드(모듈·클래스·함수).

    Returns:
        묶음.
    """
    result = ScopeBindings({}, set(), set())
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        _collect_parameters(node.args, result)
    collector = _BindingCollector(index, scope, result)
    body = getattr(node, "body", [])
    for statement in body if isinstance(body, list) else []:
        collector.visit(statement)
    return result


def _mark_partial_names(result: ScopeBindings, per_node: list[ScopeBindings]) -> None:
    """재정의 중 일부에서만 묶이거나 `global`·`nonlocal`로 선언된 이름을 모르는 값으로 표시한다.

    간선은 정의별로 나누지 않고 한 정점에 모으므로, 한 정의의 지역 이름(`helper = Alt`)을 합친 묶음에 그대로 두면
    다른 정의의 같은 이름 참조(전역 `helper()`)가 그 지역 값으로 풀려 거짓 간선이 생기고 진짜 간선은 사라진다.
    어느 정의의 참조인지 모르므로 추측하지 않고 `rebound-local`(출력 `local-value`)로 센다. 모든 정의에서 같은 쪽으로
    묶인 이름은 기존 규칙(같은 매개변수는 합치고 그 밖에 둘 이상이면 모름)을 그대로 따른다.

    Args:
        result: 합친 묶음(고친다).
        per_node: 정의 노드별 묶음.
    """
    partial: set[str] = set()
    for sets in (
        [set(bindings.names) for bindings in per_node],
        [bindings.globals for bindings in per_node],
        [bindings.nonlocals for bindings in per_node],
    ):
        anywhere: set[str] = set()
        for names in sets:
            anywhere |= names
        partial |= anywhere - set(sets[0]).intersection(*sets[1:])
    for name in sorted(partial):
        result.globals.discard(name)
        result.nonlocals.discard(name)
        result.names.setdefault(name, []).append(Binding("opaque", reason="rebound-local"))


def _merge_parameters(result: ScopeBindings) -> None:
    """재정의한 함수의 같은 위치·같은 주석 매개변수 묶음을 하나로 합친다.

    property getter/setter의 `self`처럼 정의마다 같은 매개변수는 값이 하나다. 위치나 주석이 다르면 어느 정의가
    실행되는지 모르므로 묶음을 그대로 두어 값을 모르게 한다(`_binding_value`).

    Args:
        result: 채운 묶음.
    """
    for name, bindings in result.names.items():
        if len(bindings) > 1 and all(binding.kind == "param" for binding in bindings):
            first = bindings[0]
            if all(_same_parameter(first, binding) for binding in bindings[1:]):
                result.names[name] = [first]


def _same_parameter(first: Binding, other: Binding) -> bool:
    """두 매개변수 묶음의 위치와 주석이 같은지 본다.

    Args:
        first: 묶음.
        other: 묶음.

    Returns:
        같으면 True.
    """
    if first.position != other.position:
        return False
    if first.value is None or other.value is None:
        return first.value is None and other.value is None
    return ast.dump(first.value) == ast.dump(other.value)


def _collect_parameters(arguments: ast.arguments, result: ScopeBindings) -> None:
    """매개변수를 묶음으로 더한다.

    Args:
        arguments: 인자 정의.
        result: 채울 묶음.
    """
    position = 0
    for field_name in _PARAMETER_FIELDS:
        for argument in getattr(arguments, field_name):
            binding = Binding("param", argument.annotation, position if field_name != "kwonlyargs" else -2)
            result.names.setdefault(argument.arg, []).append(binding)
            position += 1
    for argument in (arguments.vararg, arguments.kwarg):
        if argument is not None:
            result.names.setdefault(argument.arg, []).append(Binding("param", None, -1))


class _BindingCollector(ast.NodeVisitor):
    """범위 본문에서 이름 묶음을 모으는 방문자."""

    def __init__(self, index: DefinitionIndex, scope: Definition, result: ScopeBindings) -> None:
        """방문자를 만든다.

        Args:
            index: 선언 색인.
            scope: 범위 정의.
            result: 채울 묶음.
        """
        self.index = index
        self.scope = scope
        self.result = result

    def _add(self, name: str, binding: Binding) -> None:
        """묶음을 더한다.

        Args:
            name: 이름.
            binding: 묶음.
        """
        self.result.names.setdefault(name, []).append(binding)

    def _definition(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> None:
        """중첩 정의 이름을 묶는다(본문은 들어가지 않는다). 장식한 정의도 모듈 수준과 같이 정의로 푼다
        (장식자 경유는 정의 → 장식자 간선이 맡는다).

        Args:
            node: 정의 노드.
        """
        definition = self.index.by_node.get(node)
        if definition is None:
            self._add(node.name, Binding("opaque", reason="excluded-source"))
        else:
            self._add(node.name, Binding("def", definition=definition))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        """함수 정의."""
        self._definition(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        """비동기 함수 정의."""
        self._definition(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        """클래스 정의."""
        self._definition(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        """람다 본문은 별도 범위다."""

    def visit_ListComp(self, node: ast.ListComp) -> None:
        """컴프리헨션은 별도 범위다(바다코끼리 대입만 새지만 모르는 값으로 둔다)."""
        self._walrus(node)

    def visit_SetComp(self, node: ast.SetComp) -> None:
        """컴프리헨션."""
        self._walrus(node)

    def visit_DictComp(self, node: ast.DictComp) -> None:
        """컴프리헨션."""
        self._walrus(node)

    def visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        """제너레이터 식."""
        self._walrus(node)

    def _walrus(self, node: ast.AST) -> None:
        """컴프리헨션 안 바다코끼리 대입 이름을 모르는 값으로 묶는다.

        Args:
            node: 컴프리헨션 노드.
        """
        for child in ast.walk(node):
            if isinstance(child, ast.NamedExpr) and isinstance(child.target, ast.Name):
                self._add(child.target.id, Binding("opaque", reason="comprehension-binding"))

    def visit_Global(self, node: ast.Global) -> None:
        """global 선언."""
        self.result.globals.update(node.names)

    def visit_Nonlocal(self, node: ast.Nonlocal) -> None:
        """nonlocal 선언."""
        self.result.nonlocals.update(node.names)

    def visit_Assign(self, node: ast.Assign) -> None:
        """대입문."""
        for target in node.targets:
            self._target(target, node.value)
        self.visit(node.value)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        """주석 대입문(값이 없으면 묶지 않는다)."""
        if node.value is not None:
            self._target(node.target, node.value)
            self.visit(node.value)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        """누적 대입은 값을 모른다."""
        self._target(node.target, None)
        self.visit(node.value)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        """바다코끼리 대입."""
        self._target(node.target, node.value)
        self.visit(node.value)

    def visit_For(self, node: ast.For) -> None:
        """반복 변수는 값을 모른다."""
        self._target(node.target, None, "loop-variable")
        self.generic_visit(node)

    def visit_AsyncFor(self, node: ast.AsyncFor) -> None:
        """비동기 반복 변수."""
        self._target(node.target, None, "loop-variable")
        self.generic_visit(node)

    def visit_withitem(self, node: ast.withitem) -> None:
        """`with … as x`는 `__enter__` 결과라 값을 모른다."""
        if node.optional_vars is not None:
            self._target(node.optional_vars, None, "context-manager")
        self.visit(node.context_expr)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        """예외 이름."""
        if node.name:
            self._add(node.name, Binding("opaque", reason="exception"))
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        """함수 안 import."""
        for alias in node.names:
            name = alias.asname or alias.name.split(".")[0]
            module = alias.name if alias.asname else alias.name.split(".")[0]
            self._add(name, Binding("import", binding=ImportBinding(module, None)))

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        """함수 안 from import."""
        base = absolute_module(self.scope.module.module, node.module, node.level)
        for alias in node.names:
            if alias.name == "*":
                continue
            if base is None:
                self._add(alias.asname or alias.name, Binding("opaque", reason="unresolved-import"))
            else:
                self._add(alias.asname or alias.name, Binding("import", binding=ImportBinding(base, alias.name)))

    def visit_MatchAs(self, node: ast.MatchAs) -> None:
        """match 캡처."""
        if node.name:
            self._add(node.name, Binding("opaque", reason="match-capture"))
        self.generic_visit(node)

    def visit_MatchStar(self, node: ast.MatchStar) -> None:
        """match 별 캡처."""
        if node.name:
            self._add(node.name, Binding("opaque", reason="match-capture"))

    def visit_MatchMapping(self, node: ast.MatchMapping) -> None:
        """match 사전 나머지 캡처."""
        if node.rest:
            self._add(node.rest, Binding("opaque", reason="match-capture"))
        self.generic_visit(node)

    def _target(self, target: ast.expr, value: ast.expr | None, reason: str = "unpacked") -> None:
        """대입 대상을 묶는다. 이름 하나에 값이 있으면 값 묶음, 풀기·누적은 모르는 값이다.

        Args:
            target: 대입 대상.
            value: 대입 값.
            reason: 모르는 값의 이유.
        """
        if isinstance(target, ast.Name):
            binding = Binding("assign", value) if value is not None else Binding("opaque", reason=reason)
            self._add(target.id, binding)
        elif isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                self._target(element, None, "unpacked")
        elif isinstance(target, ast.Starred):
            self._target(target.value, None, "unpacked")
