"""구문 트리의 URL 식을 조각(리터럴·값·query 꼬리)으로 바꾼다.

분석 대상 코드를 실행하지 않고 다음만 따라간다(나머지는 값 조각이다):

- 문자열 리터럴, f-string(형식 지정자 없는 보간), `+` 연결.
- 한 범위에서 한 번만 묶인 지역 이름(바깥 함수 포함), 모듈 수준 상수(`source.evaluate`), 다른 모듈의 상수.
- 클래스 속성과 인스턴스 필드(`self.BASE_URL`, `cls.BASE_URL`, `ApiClient.BASE_URL`, `self.base = "…"`): 그 이름을
  쓰는 모든 대입(수신자 클래스의 프로젝트 MRO와, 하위 클래스일 수 있는 수신자면 프로젝트 하위 클래스의 클래스 본문·
  메서드 안 `self.X = …`)이 같은 리터럴이면 그 값이다. 수신자 밖에서 그 이름을 쓰는 속성 대입(`api.base = …`,
  리터럴 `setattr`)이 그 클래스들이나 타입 모르는 객체에 있으면 값을 모른다. 계산된 이름의 `setattr`은 따라가지 않는다.

끝 지역 변수가 query 꼬리임을 증명하면(`compose.suffix`: 초기식의 비어 있지 않은 값이 모두 `?`로 시작하고 나머지
가지는 빈 문자열) query 꼬리 조각이다.

같은 상수를 여러 번 참조하는 사슬(`B = f"{A}{A}…"`)은 짧은 소스로도 조각 수가 단계마다 곱으로 늘어난다. 그래서
f-string·`+`·서식으로 모은 조각이 `MAX_URL_PARTS`개나 리터럴 `MAX_EVALUATED_LENGTH`자를 넘으면 값 조각 하나로 보고,
같은 (범위, 식, 깊이)의 작은 결과는 메모해 다시 펼치지 않는다.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from pythograph.graph.index import Definition, body_statements
from pythograph.graph.scope import Binding, Resolver
from pythograph.graph.values import ClassValue, InstanceValue, ModuleValue
from pythograph.routes.client.compose import Literal, Part, QueryTail, Value
from pythograph.routes.client.constants import ModuleConstants
from pythograph.routes.client.formats import Field, Piece, format_pieces, percent_pieces
from pythograph.source.cancel import raise_if_cancelled
from pythograph.source.evaluate import MAX_EVALUATED_LENGTH, MAX_MEMO_LENGTH
from pythograph.source.symbols import ValueSymbol

#: 조각을 따라가는 최대 깊이다(순환·과도한 재귀 방지).
MAX_PART_DEPTH = 16

#: f-string·`+`·서식으로 모은 URL 조각의 최대 개수다. 넘으면(리터럴 문자 수가 `MAX_EVALUATED_LENGTH`를 넘어도) 식
#: 전체를 값 조각 하나로 본다. 실제 URL 식은 조각 수십 개 안이다.
MAX_URL_PARTS = 4096

#: 값을 알 수 없는 대입(누적 대입·풀기·반복 변수)의 자리 표식이다. 문자열이 아니라 값 조각으로 읽힌다.
UNKNOWN_EXPR = ast.Constant(value=Ellipsis)


@dataclass(frozen=True)
class LocalBinding:
    """지역 이름 하나의 유일한 묶음.

    Attributes:
        kind: `assign`(값 식), `with`(문맥 관리자 식), `param`(매개변수), `other`(모르는 묶음).
        scope: 묶음이 있는 범위.
        value: 대입 값·문맥 관리자 식·매개변수 주석(없으면 None).
        name: 이름.
    """

    kind: str
    scope: Definition
    value: ast.expr | None
    name: str


@dataclass
class AttributeWrites:
    """프로젝트 전체의 바깥 속성 대입 색인(수신자가 `self`·`cls`가 아닌 대입과 리터럴 `setattr`).

    Attributes:
        untyped: 수신자 타입을 모르는 대입의 속성 이름. 어느 클래스의 속성이든, 모듈 상수든
            (`sys.modules[__name__].X = …`) 바꿀 수 있어 값을 모른다.
        typed: (프로젝트 클래스 id, 속성 이름) — 그 클래스(또는 하위 클래스) 객체에 쓴 대입.
        module: (모듈 경로, 이름) — 모듈 속성 대입(`constants.API_ROOT = …`). 그 이름은 상수가 아니다.
    """

    untyped: set[str] = field(default_factory=set)
    typed: set[tuple[str, str]] = field(default_factory=set)
    module: set[tuple[str, str]] = field(default_factory=set)

    def touches(self, resolver: Resolver, owner: Definition, name: str) -> bool:
        """클래스 속성을 바깥에서 쓸 수 있는지 본다.

        Args:
            resolver: 값 해석기.
            owner: 수신자의 정적 클래스.
            name: 속성 이름.

        Returns:
            바깥 대입이 있으면 True.
        """
        if name in self.untyped:
            return True
        return any((related.id, name) in self.typed for related in related_classes(resolver, owner, exact=False))


def collect_attribute_writes(resolver: Resolver) -> AttributeWrites:
    """프로젝트의 바깥 속성 대입을 모은다. 계산된 이름의 `setattr`은 모델링하지 않는다(문서의 한계).

    Args:
        resolver: 값 해석기.

    Returns:
        색인.
    """
    writes = AttributeWrites()
    receivers: _ReceiverWrites = {}
    definitions = sorted(resolver.index.definitions.values(), key=lambda item: item.id)
    for definition in definitions:
        raise_if_cancelled()  # 정의마다 Ctrl+C로 멈출 수 있는 자리(`source.cancel`).
        for node in own_nodes(definition):
            target = _written_attribute(node)
            if target is not None:
                raise_if_cancelled()  # 큰 모듈 본문도 속성 쓰기마다 멈출 수 있다(해석이 비싸다).
                _record_write(resolver, definition, target[0], target[1], writes, receivers)
    if receivers:
        _record_unbound_uses(resolver, definitions, receivers, writes)
    return writes


#: 메서드 이름 → (메서드 정의, 첫 매개변수에 쓴 속성 이름) 목록이다. 그 메서드를 클래스로 직접 꺼내 쓰면
#: (`Setup.change(helper)`) 첫 매개변수는 수신자가 아니라 호출자가 넘긴 값이다.
_ReceiverWrites = dict[str, list[tuple[Definition, str]]]


def _record_unbound_uses(
    resolver: Resolver, definitions: list[Definition], receivers: _ReceiverWrites, writes: AttributeWrites
) -> None:
    """첫 매개변수에 속성을 쓰는 보통 메서드를 클래스에서 직접 꺼낸 자리를 찾아, 넘긴 첫 인자를 수신자로 기록한다.

    `class Setup: def change(cfg): cfg.BASE = …`는 `Setup().change()`면 `cfg`가 인스턴스지만 `Setup.change(helper)`면
    모듈 `helper`다(묶이지 않은 함수라 인자 0이 매개변수 0이다). `@classmethod`는 클래스로 불러도 첫 매개변수가
    클래스이므로 해당하지 않는다. 부르지 않고 꺼내기만 한 자리(`f = Setup.change`)는 무엇을 넘길지 모른다.

    Args:
        resolver: 값 해석기.
        definitions: 프로젝트 정의(정렬된 순서).
        receivers: 메서드 이름 → 첫 매개변수 쓰기.
        writes: 채울 색인.
    """
    for definition in definitions:
        raise_if_cancelled()
        called: set[int] = set()
        for node in own_nodes(definition):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in receivers:
                called.add(id(node.func))
                _record_unbound_use(resolver, definition, node.func, node, receivers, writes)
            elif (
                isinstance(node, ast.Attribute)
                and isinstance(node.ctx, ast.Load)
                and node.attr in receivers
                and id(node) not in called
            ):
                _record_unbound_use(resolver, definition, node, None, receivers, writes)


def _record_unbound_use(
    resolver: Resolver,
    scope: Definition,
    access: ast.Attribute,
    call: ast.Call | None,
    receivers: _ReceiverWrites,
    writes: AttributeWrites,
) -> None:
    """`Cls.method` 접근 하나를 본다. 수신자가 프로젝트 클래스이고 그 계층의 메서드가 첫 매개변수에 쓰면 기록한다.

    Args:
        resolver: 값 해석기.
        scope: 접근을 담은 범위.
        access: `Cls.method` 속성 식.
        call: 그 속성을 바로 부른 호출식(꺼내기만 했으면 None).
        receivers: 메서드 이름 → 첫 매개변수 쓰기.
        writes: 채울 색인.
    """
    owner = resolver.value(scope, access.value)
    if not isinstance(owner, ClassValue):
        return
    related = {item.id for item in related_classes(resolver, owner.definition, exact=False)}
    names = [
        name for method, name in receivers[access.attr] if method.parent is not None and method.parent.id in related
    ]
    if not names:
        return
    passed = _first_argument(call, receivers[access.attr][0][0]) if call is not None else None
    value = resolver.value(scope, passed) if passed is not None else None
    if isinstance(value, (ClassValue, InstanceValue)) and value.definition.id in related:
        return  # `Base.__init__(self)`처럼 그 계층의 객체를 넘기면 메서드 안 `self.X = …`와 같은 쓰기다.
    for name in names:
        if isinstance(value, ModuleValue):
            writes.module.add((value.path, name))
        elif isinstance(value, (ClassValue, InstanceValue)):
            writes.typed.add((value.definition.id, name))
        else:
            writes.untyped.add(name)


def _first_argument(call: ast.Call, method: Definition) -> ast.expr | None:
    """묶이지 않은 메서드 호출이 첫 매개변수에 넘기는 식을 찾는다.

    Args:
        call: `Cls.method(...)` 호출식.
        method: 그 이름의 메서드 정의(첫 매개변수 이름을 읽는다).

    Returns:
        첫 위치 인자 또는 첫 매개변수 이름의 키워드 인자, 풀기(`*args`·`**kwargs`)에 가려 알 수 없으면 None.
    """
    if call.args:
        return None if isinstance(call.args[0], ast.Starred) else call.args[0]
    first = _first_parameter(method)
    return next((keyword.value for keyword in call.keywords if first is not None and keyword.arg == first), None)


def _written_attribute(node: ast.AST) -> tuple[ast.expr, str] | None:
    """노드가 바깥 속성 대입이면 (수신자 식, 속성 이름)을 돌려준다.

    Args:
        node: 구문 노드.

    Returns:
        (수신자, 이름) 또는 None.
    """
    if isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
        return node.value, node.attr
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "setattr":
        name = node.args[1] if len(node.args) >= 2 else None
        if isinstance(name, ast.Constant) and isinstance(name.value, str):
            return node.args[0], name.value
    return None


def _record_write(
    resolver: Resolver,
    scope: Definition,
    receiver: ast.expr,
    name: str,
    writes: AttributeWrites,
    receivers: _ReceiverWrites,
) -> None:
    """바깥 대입 하나를 기록한다.

    메서드 자신의 첫 매개변수(`self`·`cls`) 대입은 클래스 대입 수집(`self_assignments`)이 따로 보므로 뺀다. 이름만으로
    빼지 않는다 — 모듈 함수의 `self` 매개변수나 메서드 안 중첩 함수의 `self`(바깥 메서드의 수신자) 대입은 그 수집이 보지
    못하므로 여기서 기록해야 한다. `@staticmethod`의 첫 매개변수는 수신자가 아니라 보통 인자라 빼지 않는다. 뺀 쓰기는
    `receivers`에 남겨, 그 메서드를 클래스로 직접 부르는 자리(`Setup.change(helper)`)가 있는지 따로 본다.

    Args:
        resolver: 값 해석기.
        scope: 대입을 담은 범위.
        receiver: 수신자 식.
        name: 속성 이름.
        writes: 채울 색인.
        receivers: 메서드 이름 → 첫 매개변수 쓰기(채운다).
    """
    if isinstance(receiver, ast.Name) and receiver.id == _first_parameter(scope) and not _is_static(resolver, scope):
        if not _binds_class(resolver, scope):
            receivers.setdefault(_method_name(scope), []).append((scope, name))
        return
    value = resolver.value(scope, receiver)
    if isinstance(value, (ClassValue, InstanceValue)):
        writes.typed.add((value.definition.id, name))
    elif isinstance(value, ModuleValue):
        writes.module.add((value.path, name))
    else:
        writes.untyped.add(name)


def _method_name(scope: Definition) -> str:
    """메서드 정의의 이름을 돌려준다.

    Args:
        scope: 메서드 범위.

    Returns:
        이름(함수 정의가 아니면 빈 문자열).
    """
    node = scope.node
    return node.name if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else ""


def _method_decorators(resolver: Resolver, scope: Definition) -> set[str]:
    """메서드의 종류 장식자 이름(`staticmethod`·`classmethod` 등)을 돌려준다.

    Args:
        resolver: 값 해석기.
        scope: 메서드 범위.

    Returns:
        장식자 이름 집합(메서드가 아니면 빈 집합).
    """
    if scope.kind != "method" or scope.parent is None:
        return set()
    return resolver.index.class_members(scope.parent).decorators.get(_method_name(scope), set())


def _is_static(resolver: Resolver, scope: Definition) -> bool:
    """메서드가 `@staticmethod`인지 본다(첫 매개변수가 수신자가 아니다).

    Args:
        resolver: 값 해석기.
        scope: 메서드 범위.

    Returns:
        정적 메서드면 True.
    """
    return "staticmethod" in _method_decorators(resolver, scope)


def _binds_class(resolver: Resolver, scope: Definition) -> bool:
    """클래스로 불러도 첫 매개변수가 클래스로 묶이는 메서드인지 본다(`@classmethod`, 암묵적 클래스 메서드).

    Args:
        resolver: 값 해석기.
        scope: 메서드 범위.

    Returns:
        그렇다면 True.
    """
    implicit = _method_name(scope) in ("__init_subclass__", "__class_getitem__")
    return implicit or "classmethod" in _method_decorators(resolver, scope)


def _first_parameter(scope: Definition) -> str | None:
    """메서드 범위면 첫 위치 매개변수 이름을 돌려준다.

    Args:
        scope: 범위.

    Returns:
        이름, 메서드가 아니거나 매개변수가 없으면 None.
    """
    node = scope.node
    if scope.kind != "method" or not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return None
    positional = node.args.posonlyargs + node.args.args
    return positional[0].arg if positional else None


class PartBuilder:
    """URL 식을 조각으로 바꾸는 도우미."""

    def __init__(self, resolver: Resolver, writes: AttributeWrites) -> None:
        """도우미를 만든다.

        Args:
            resolver: 정적 값 해석기.
            writes: 속성 대입 색인.
        """
        self.resolver = resolver
        self.writes = writes
        self.constants = ModuleConstants(resolver.symbols, writes.module, writes.untyped)
        self._with_items: dict[str, dict[str, list[ast.expr]]] = {}
        self._attribute_cache: dict[tuple[str, str, bool], str | None] = {}
        # (범위 id, 식 id, 깊이) → (식, 조각). 키의 id는 값에 함께 담은 노드가 살아 있는 동안 다시 쓰이지 않는다.
        self._parts: dict[tuple[str, int, int], tuple[ast.expr, tuple[Part, ...]]] = {}

    def parts(self, scope: Definition, expr: ast.expr, depth: int = 0) -> tuple[Part, ...]:
        """식을 조각으로 바꾼다.

        (범위, 식, 깊이)마다 작은 결과(`parts_size`가 `MAX_MEMO_LENGTH` 이하)를 메모한다. 깊이를 키에 넣어 깊이
        상한에서 잘린 결과를 메모 없는 결과와 같게 둔다. 클래스 속성 순환 가드(`class_attribute`의 자리 표시)를 거친
        결과도 같다: 가드에 걸린 값 조각은 그 속성 계산까지 올라가 속성 값을 None으로 만들므로 자리 표시와 최종 값이
        같다.

        Args:
            scope: 식을 담은 범위.
            expr: 식.
            depth: 재귀 깊이.

        Returns:
            조각 튜플.
        """
        if depth > MAX_PART_DEPTH:
            return (Value(),)
        key = (scope.id, id(expr), depth)
        cached = self._parts.get(key)
        if cached is not None and cached[0] is expr:
            return cached[1]
        result = self._expression_parts(scope, expr, depth)
        if parts_size(result) <= MAX_MEMO_LENGTH:
            self._parts[key] = (expr, result)
        return result

    def _expression_parts(self, scope: Definition, expr: ast.expr, depth: int) -> tuple[Part, ...]:
        """`parts`의 계산이다(메모 없이 식 하나를 바꾼다).

        Args:
            scope: 식을 담은 범위.
            expr: 식.
            depth: 재귀 깊이.

        Returns:
            조각 튜플.
        """
        if isinstance(expr, ast.Constant):
            return (Literal(expr.value),) if isinstance(expr.value, str) else (Value(),)
        if isinstance(expr, ast.JoinedStr):
            return self._joined(scope, expr, depth)
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
            return _bounded(self.parts(scope, expr.left, depth + 1) + self.parts(scope, expr.right, depth + 1))
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Mod):
            return self._percent(scope, expr, depth)
        if isinstance(expr, ast.Call):
            return self._format(scope, expr, depth)
        if isinstance(expr, ast.Name):
            # 람다 매개변수·컴프리헨션 변수는 철자가 같은 바깥 지역 변수·모듈 상수가 아니다.
            if self.resolver.inline_binding(scope, expr) is not None:
                return (Value(),)
            return self._name(self.resolver.reading_scope(scope, expr), expr.id, depth)
        if isinstance(expr, ast.Attribute):
            text = self.attribute_string(scope, expr, depth)
            return (Literal(text),) if text is not None else (Value(),)
        return (Value(),)

    def string(self, scope: Definition, expr: ast.expr) -> str | None:
        """식이 리터럴 문자열로 확정되면 그 값을 돌려준다.

        Args:
            scope: 범위.
            expr: 식.

        Returns:
            문자열 또는 None.
        """
        parts = self.parts(scope, expr)
        if all(isinstance(part, Literal) for part in parts):
            return "".join(part.text for part in parts if isinstance(part, Literal))
        return None

    def _joined(self, scope: Definition, expr: ast.JoinedStr, depth: int) -> tuple[Part, ...]:
        """f-string을 조각으로 바꾼다. 형식 지정자·`!r`·`!a` 변환이 붙은 보간은 값이다.

        모은 조각이 상한(`MAX_URL_PARTS`, 리터럴 `MAX_EVALUATED_LENGTH`자)을 넘는 순간 나머지를 보지 않고 값 조각
        하나를 돌려준다.

        Args:
            scope: 범위.
            expr: f-string.
            depth: 재귀 깊이.

        Returns:
            조각 튜플.
        """
        result = _PartsAccumulator()
        for value in expr.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                added: tuple[Part, ...] = (Literal(value.value),)
            elif isinstance(value, ast.FormattedValue) and value.format_spec is None and value.conversion in (-1, 115):
                added = self.parts(scope, value.value, depth + 1)
            else:
                added = (Value(),)
            if not result.add(added):
                return (Value(),)
        return result.parts()

    def _name(self, scope: Definition, name: str, depth: int) -> tuple[Part, ...]:
        """이름을 조각으로 바꾼다.

        Args:
            scope: 범위.
            name: 이름.
            depth: 재귀 깊이.

        Returns:
            조각 튜플.
        """
        binding = self.local_binding(scope, name)
        if binding is None:
            return self.module_constant(scope.path, name, depth)
        if binding.kind == "param":
            return (Value(parameter=name),)
        if binding.kind != "assign" or binding.value is None:
            return (Value(),)
        if proves_query_tail(binding.value):
            return (QueryTail(),)
        return self.parts(binding.scope, binding.value, depth + 1)

    def local_binding(self, scope: Definition, name: str) -> LocalBinding | None:
        """이름의 지역 묶음을 어휘 범위대로 찾는다(클래스 범위는 건너뛴다).

        Args:
            scope: 이름을 쓰는 범위.
            name: 이름.

        Returns:
            함수 범위의 유일한 묶음(두 번 이상이면 `other`), 모듈 전역이면 None.
        """
        current: Definition | None = scope
        first = True
        while current is not None and current.kind != "module":
            if first or current.kind != "class":
                bindings = self.resolver.bindings(current)
                if name in bindings.globals:
                    return None
                if name in bindings.names and name not in bindings.nonlocals:
                    return self._single(current, name, bindings.names[name])
            first = False
            current = current.parent
        return None

    def _single(self, scope: Definition, name: str, bindings: list[Binding]) -> LocalBinding:
        """묶음 목록을 유일한 묶음으로 바꾼다.

        Args:
            scope: 범위.
            name: 이름.
            bindings: 묶음 목록.

        Returns:
            유일한 묶음(아니면 `other`).
        """
        if len(bindings) != 1:
            return LocalBinding("other", scope, None, name)
        binding = bindings[0]
        if binding.kind in ("assign", "param"):
            return LocalBinding(binding.kind, scope, binding.value, name)
        if binding.reason == "context-manager":
            items = self.with_items(scope).get(name, [])
            if len(items) == 1:
                return LocalBinding("with", scope, items[0], name)
        return LocalBinding("other", scope, None, name)

    def with_items(self, scope: Definition) -> dict[str, list[ast.expr]]:
        """범위의 `with … as 이름` 문맥 관리자 식을 모은다(캐시).

        Args:
            scope: 함수 범위.

        Returns:
            이름 → 문맥 관리자 식 목록.
        """
        cached = self._with_items.get(scope.id)
        if cached is None:
            cached = {}
            for node in own_nodes(scope):
                if isinstance(node, ast.withitem) and isinstance(node.optional_vars, ast.Name):
                    cached.setdefault(node.optional_vars.id, []).append(node.context_expr)
            self._with_items[scope.id] = cached
        return cached

    def attribute_string(self, scope: Definition, expr: ast.Attribute, depth: int = 0) -> str | None:
        """속성 접근의 문자열 값을 찾는다(모듈 상수, 클래스 속성·인스턴스 필드).

        Args:
            scope: 범위.
            expr: 속성 접근 식.
            depth: 재귀 깊이.

        Returns:
            문자열 또는 None.
        """
        receiver = self.resolver.value(scope, expr.value)
        if isinstance(receiver, (ClassValue, InstanceValue)):
            return self.class_attribute(receiver.definition, expr.attr, receiver.exact, depth)
        local = self._locally_bound(scope, expr)
        if not isinstance(receiver, ModuleValue) and local:
            # 수신자 이름을 매개변수·지역 변수·람다·컴프리헨션이 가리면(`def run(cfg): cfg.BASE`) 같은 철자의 모듈이
            # 아니다.
            return None
        if isinstance(receiver, ModuleValue) and local:
            # 지역에서 묶은 모듈(`import cfg2 as cfg`)이다. 속성은 수신자가 가리키는 모듈에서 찾는다. 식의 철자로
            # 찾으면 모듈 수준의 같은 이름(`import cfg`)이 가리키는 다른 모듈의 상수를 읽는다.
            symbol = self.resolver.symbols.resolve_name(receiver.path, expr.attr)
        else:
            symbol = self.resolver.symbols.resolve_expr(scope.path, expr)
        if isinstance(symbol, ValueSymbol) and self.constants.proven_symbol(symbol):
            return _joined_literal(self._symbol_parts(symbol, depth))
        return None

    def _locally_bound(self, scope: Definition, expr: ast.expr) -> bool:
        """식의 뿌리 이름(`a.b.c`의 `a`)이 모듈 전역이 아닌 지역 묶음인지 본다.

        Args:
            scope: 범위.
            expr: 속성 접근 식.

        Returns:
            함수 지역 이름·람다 매개변수·컴프리헨션 변수면 True.
        """
        root = expr
        while isinstance(root, ast.Attribute):
            root = root.value
        if not isinstance(root, ast.Name):
            return False
        if self.resolver.inline_binding(scope, root) is not None:
            return True
        return self.local_binding(self.resolver.reading_scope(scope, root), root.id) is not None

    def module_constant(self, path: str, name: str, depth: int) -> tuple[Part, ...]:
        """모듈 전역 이름을 증명한 상수면 그 값 조각으로 바꾼다.

        쓰는 모듈에서 그 이름이 한 번만 묶이고(import 포함), 정의한 모듈에서도 한 번만 묶인 상수여야 한다.

        Args:
            path: 이름을 쓰는 모듈 경로.
            name: 이름.
            depth: 재귀 깊이.

        Returns:
            조각 튜플(상수가 아니면 값 조각).
        """
        symbol = self.resolver.symbols.resolve_name(path, name)
        if not isinstance(symbol, ValueSymbol) or not self.constants.proven(path, name):
            return (Value(),)
        if not self.constants.proven_symbol(symbol):
            return (Value(),)
        return self._symbol_parts(symbol, depth)

    def _symbol_parts(self, symbol: ValueSymbol, depth: int) -> tuple[Part, ...]:
        """모듈 변수의 값 식을 그 모듈 범위에서 조각으로 바꾼다.

        Args:
            symbol: 모듈 변수.
            depth: 재귀 깊이.

        Returns:
            조각 튜플.
        """
        module = self.resolver.index.definitions.get(f"{symbol.path}#<module>")
        return self.parts(module, symbol.node, depth + 1) if module is not None else (Value(),)

    def _percent(self, scope: Definition, expr: ast.BinOp, depth: int) -> tuple[Part, ...]:
        """`"…%s…" % 값` 서식을 조각으로 바꾼다.

        Args:
            scope: 범위.
            expr: `%` 식.
            depth: 재귀 깊이.

        Returns:
            조각 튜플(확정하지 못하면 값 조각 하나).
        """
        template = expr.left.value if isinstance(expr.left, ast.Constant) else None
        if not isinstance(template, str):
            return (Value(),)
        right = expr.right
        keyed = isinstance(right, ast.Dict)
        pieces = percent_pieces(template, keyed)
        if pieces is None:
            return (Value(),)
        if isinstance(right, ast.Dict):
            if any(key is None for key in right.keys):
                return (Value(),)
            named = {
                key.value: value
                for key, value in zip(right.keys, right.values, strict=True)
                if isinstance(key, ast.Constant) and isinstance(key.value, str)
            }
            return self._fill(scope, pieces, [], named, depth)
        values = list(right.elts) if isinstance(right, ast.Tuple) else [right]
        return self._fill(scope, pieces, values, {}, depth)

    def _format(self, scope: Definition, call: ast.Call, depth: int) -> tuple[Part, ...]:
        """`"…{}…".format(값)`을 조각으로 바꾼다. 그 밖의 호출은 값 조각이다.

        Args:
            scope: 범위.
            call: 호출식.
            depth: 재귀 깊이.

        Returns:
            조각 튜플.
        """
        func = call.func
        template = None
        if isinstance(func, ast.Attribute) and func.attr == "format" and isinstance(func.value, ast.Constant):
            template = func.value.value
        if not isinstance(template, str) or any(isinstance(item, ast.Starred) for item in call.args):
            return (Value(),)
        if any(keyword.arg is None for keyword in call.keywords):
            return (Value(),)
        pieces = format_pieces(template)
        if pieces is None:
            return (Value(),)
        named = {str(keyword.arg): keyword.value for keyword in call.keywords}
        return self._fill(scope, pieces, list(call.args), named, depth)

    def _fill(
        self,
        scope: Definition,
        pieces: list[Piece],
        positional: list[ast.expr],
        named: dict[str, ast.expr],
        depth: int,
    ) -> tuple[Part, ...]:
        """서식 조각의 값 자리를 인자 조각으로 채운다.

        값을 그대로 넣는 자리의 인자는 따라간 조각(상수면 리터럴), 형식 지정자가 있는 자리는 값 조각이다. 인자를
        찾지 못하면(서식 오류) 식 전체를 값 조각으로 본다.

        Args:
            scope: 범위.
            pieces: 서식 조각.
            positional: 위치 인자.
            named: 키워드 인자.
            depth: 재귀 깊이.

        Returns:
            조각 튜플(모은 조각이 상한을 넘으면 값 조각 하나).
        """
        result = _PartsAccumulator()
        for piece in pieces:
            if isinstance(piece, str):
                added: tuple[Part, ...] = (Literal(piece),)
            else:
                argument = _field_argument(piece, positional, named)
                if argument is None:
                    return (Value(),)
                added = self.parts(scope, argument, depth + 1) if piece.plain else self._opaque(scope, argument)
            if not result.add(added):
                return (Value(),)
        return result.parts()

    def _opaque(self, scope: Definition, argument: ast.expr) -> tuple[Part, ...]:
        """모양이 바뀔 수 있는 값 자리를 값 조각으로 만든다(매개변수면 이름을 남긴다).

        Args:
            scope: 범위.
            argument: 인자 식.

        Returns:
            값 조각 하나.
        """
        if isinstance(argument, ast.Name) and self.resolver.inline_binding(scope, argument) is None:
            binding = self.local_binding(self.resolver.reading_scope(scope, argument), argument.id)
            if binding is not None and binding.kind == "param":
                return (Value(parameter=argument.id),)
        return (Value(),)

    def class_attribute(self, owner: Definition, name: str, exact: bool, depth: int = 0) -> str | None:
        """클래스 속성·인스턴스 필드가 모든 대입에서 같은 리터럴이면 그 값을 돌려준다(캐시).

        Args:
            owner: 수신자의 정적 클래스.
            name: 속성 이름.
            exact: 수신자 클래스가 정확한지(아니면 하위 클래스의 대입도 본다).
            depth: 재귀 깊이.

        Returns:
            문자열 또는 None.
        """
        key = (owner.id, name, exact)
        if key not in self._attribute_cache:
            self._attribute_cache[key] = None
            self._attribute_cache[key] = self._class_attribute(owner, name, exact, depth)
        return self._attribute_cache[key]

    def _class_attribute(self, owner: Definition, name: str, exact: bool, depth: int) -> str | None:
        """`class_attribute`의 계산이다.

        Args:
            owner: 수신자의 정적 클래스.
            name: 속성 이름.
            exact: 수신자 클래스가 정확한지.
            depth: 재귀 깊이.

        Returns:
            문자열 또는 None.
        """
        if self.writes.touches(self.resolver, owner, name):
            return None
        values: set[str] = set()
        assignments = attribute_assignments(self.resolver, owner, name, exact)
        if not assignments:
            return None
        for scope, value in assignments:
            parts = self.parts(scope, value, depth + 1)
            if not all(isinstance(part, Literal) for part in parts):
                return None
            values.add("".join(part.text for part in parts if isinstance(part, Literal)))
        return values.pop() if len(values) == 1 else None


def parts_size(parts: tuple[Part, ...]) -> int:
    """조각 크기(조각 수 + 리터럴 문자 수)를 잰다. 메모 여부를 정할 때 쓴다.

    Args:
        parts: 조각.

    Returns:
        크기.
    """
    return len(parts) + _literal_length(parts)


def _literal_length(parts: tuple[Part, ...]) -> int:
    """리터럴 조각의 문자 수 합을 잰다.

    Args:
        parts: 조각.

    Returns:
        문자 수.
    """
    return sum(len(part.text) for part in parts if isinstance(part, Literal))


def _bounded(parts: tuple[Part, ...]) -> tuple[Part, ...]:
    """모은 조각이 상한(`MAX_URL_PARTS`, 리터럴 `MAX_EVALUATED_LENGTH`자) 안이면 그대로, 넘으면 값 조각 하나다.

    Args:
        parts: 조각.

    Returns:
        조각 튜플.
    """
    within = len(parts) <= MAX_URL_PARTS and _literal_length(parts) <= MAX_EVALUATED_LENGTH
    return parts if within else (Value(),)


class _PartsAccumulator:
    """조각을 모으며 개수와 리터럴 문자 수가 상한을 넘는지 센다."""

    def __init__(self) -> None:
        """빈 누적기를 만든다."""
        self._parts: list[Part] = []
        self._length = 0

    def add(self, parts: tuple[Part, ...]) -> bool:
        """조각을 더한다.

        Args:
            parts: 더할 조각.

        Returns:
            상한 안이면 True, 넘으면 False(그 뒤에는 더 쓰지 않는다).
        """
        self._parts.extend(parts)
        self._length += _literal_length(parts)
        return len(self._parts) <= MAX_URL_PARTS and self._length <= MAX_EVALUATED_LENGTH

    def parts(self) -> tuple[Part, ...]:
        """모은 조각을 돌려준다.

        Returns:
            조각 튜플.
        """
        return tuple(self._parts)


def _joined_literal(parts: tuple[Part, ...]) -> str | None:
    """조각이 모두 리터럴이면 이어 붙인 문자열을 돌려준다.

    Args:
        parts: 조각.

    Returns:
        문자열 또는 None.
    """
    if all(isinstance(part, Literal) for part in parts):
        return "".join(part.text for part in parts if isinstance(part, Literal))
    return None


def _field_argument(field: Field, positional: list[ast.expr], named: dict[str, ast.expr]) -> ast.expr | None:
    """서식 값 자리에 들어갈 인자를 찾는다.

    Args:
        field: 값 자리.
        positional: 위치 인자.
        named: 키워드 인자.

    Returns:
        인자 식 또는 None.
    """
    if isinstance(field.key, int):
        return positional[field.key] if field.key < len(positional) else None
    return named.get(field.key)


def related_classes(resolver: Resolver, owner: Definition, exact: bool) -> list[Definition]:
    """속성 값을 정할 수 있는 프로젝트 클래스: 수신자 MRO의 프로젝트 클래스와, 하위 클래스일 수 있으면 하위 클래스다.

    Args:
        resolver: 값 해석기.
        owner: 수신자의 정적 클래스.
        exact: 수신자 클래스가 정확한지.

    Returns:
        클래스 정의 목록(중복 없음).
    """
    found: dict[str, Definition] = {owner.id: owner}
    for entry in resolver.linearizer.mro(owner):
        definition = resolver.index.definitions.get(entry.key) if entry.kind == "project" else None
        if definition is not None:
            found.setdefault(definition.id, definition)
    if not exact:
        for subclass in resolver.linearizer.subclasses(owner):
            found.setdefault(subclass.id, subclass)
    return list(found.values())


def attribute_assignments(
    resolver: Resolver, owner: Definition, name: str, exact: bool
) -> list[tuple[Definition, ast.expr]]:
    """속성 이름의 모든 대입(클래스 본문과 메서드 안 `self.X = …`)을 모은다.

    Args:
        resolver: 값 해석기.
        owner: 수신자의 정적 클래스.
        name: 속성 이름.
        exact: 수신자 클래스가 정확한지.

    Returns:
        (값을 풀 범위, 값 식) 목록.
    """
    result: list[tuple[Definition, ast.expr]] = []
    for definition in related_classes(resolver, owner, exact):
        members = resolver.index.class_members(definition)
        result.extend((definition, value) for value in class_body_values(resolver, definition, name))
        for method in members.methods.values():
            result.extend((method, value) for value in self_assignments(method, name))
    return result


def class_body_values(resolver: Resolver, definition: Definition, name: str) -> list[ast.expr]:
    """클래스 본문(조건문·반복문 안 포함, 메서드·중첩 정의 본문 제외)이 이름에 대입하는 모든 값 식을 모은다.

    클래스 멤버 표는 단순 대입의 마지막 값 하나만 가진다. 조건부로 다시 대입하거나(`if DEBUG: BASE = …`) 누적 대입·
    풀기·반복 변수로 묶은 이름을 마지막 값으로 확정하면 거짓 증명이 되므로, 단순 대입은 값마다, 그 밖의 묶음은
    `UNKNOWN_EXPR`로 돌려준다. 생성자를 필드에서 만드는 클래스(`@dataclass`·attrs·pydantic 등)의 주석 달린 기본값은
    생성자 인자가 덮어쓸 수 있어 값을 모른다.

    Args:
        resolver: 값 해석기.
        definition: 클래스 정의.
        name: 속성 이름.

    Returns:
        값 식 목록(값을 모르는 묶음은 `UNKNOWN_EXPR`).
    """
    values: list[ast.expr] = []
    fields = _synthesizes_init(resolver, definition)
    pending: list[ast.AST] = list(reversed(body_statements(definition)))
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == name:
                values.append(UNKNOWN_EXPR)
            continue
        if isinstance(node, ast.Lambda):
            continue
        if isinstance(node, ast.Assign):
            values.extend(node.value for target in node.targets if _is_name(target, name))
        elif isinstance(node, ast.AnnAssign) and _is_name(node.target, name):
            # 값 없는 주석(`http: httpx.Client`)은 대입이 아니다. 형은 주석 쪽 해석이 따로 읽는다.
            if node.value is not None:
                values.append(UNKNOWN_EXPR if fields and not _is_class_variable(node.annotation) else node.value)
            continue
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            values.extend(UNKNOWN_EXPR for alias in node.names if (alias.asname or alias.name.split(".")[0]) == name)
        elif isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, (ast.Store, ast.Del)):
            values.append(UNKNOWN_EXPR)
        pending.extend(
            reversed([child for child in ast.iter_child_nodes(node) if not _simple_target(node, child, name)])
        )
    return values


def _is_name(node: ast.AST, name: str) -> bool:
    """노드가 그 이름의 이름 노드인지 본다.

    Args:
        node: 구문 노드.
        name: 이름.

    Returns:
        그렇다면 True.
    """
    return isinstance(node, ast.Name) and node.id == name


def _simple_target(statement: ast.AST, child: ast.AST, name: str) -> bool:
    """자식이 단순 대입문의 그 이름 대상인지 본다(값 식으로 이미 셌으므로 다시 세지 않는다).

    Args:
        statement: 문장.
        child: 문장의 자식 노드.
        name: 이름.

    Returns:
        그렇다면 True.
    """
    return isinstance(statement, ast.Assign) and _is_name(child, name) and child in statement.targets


def _is_class_variable(annotation: ast.expr) -> bool:
    """주석이 `ClassVar[…]`인지 본다(데이터 클래스 필드가 아니라 생성자 인자가 되지 않는다).

    Args:
        annotation: 주석 식.

    Returns:
        `ClassVar`면 True.
    """
    target = annotation.value if isinstance(annotation, ast.Subscript) else annotation
    if isinstance(target, ast.Attribute):
        return target.attr == "ClassVar"
    return isinstance(target, ast.Name) and target.id == "ClassVar"


def _synthesizes_init(resolver: Resolver, definition: Definition) -> bool:
    """클래스가 주석 달린 본문 이름으로 생성자를 만들 수 있는지 본다.

    `@dataclass`·`@attrs.define`처럼 장식한 클래스(프로젝트 기반 클래스 포함)나 프로젝트 밖 기반(pydantic `BaseModel`,
    `NamedTuple` 등)을 가진 클래스다. 어떤 장식자·기반인지 따로 증명하지 않는다 — 생성자를 만들지 않는 장식자여도
    값을 모른다고 보는 쪽이 안전하다(주석 없는 `BASE = "…"`는 필드가 아니라 영향받지 않는다).

    Args:
        resolver: 값 해석기.
        definition: 클래스 정의.

    Returns:
        만들 수 있으면 True.
    """
    for entry in resolver.linearizer.mro(definition):
        if entry.definition is None:
            return True
        nodes = entry.definition.nodes
        if any(isinstance(node, ast.ClassDef) and (node.decorator_list or node.keywords) for node in nodes):
            return True
    return False


def self_assignments(method: Definition, name: str) -> list[ast.expr]:
    """메서드 본문의 `self.<name> = 값` 대입 값을 모은다(첫 매개변수 기준, 주석 대입 포함).

    값을 알 수 없는 대입(누적 대입·풀기·반복 변수·`with … as self.x`)은 `UNKNOWN_EXPR`로 둔다. 빼면 남은 대입만으로
    값을 확정하는 거짓 증명이 되기 때문이다.

    Args:
        method: 메서드 정의.
        name: 속성 이름.

    Returns:
        값 식 목록.
    """
    node = method.node
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return []
    positional = node.args.posonlyargs + node.args.args
    if not positional:
        return []
    receiver = positional[0].arg
    values: list[ast.expr] = []
    for child in own_nodes(method):
        values.extend(_assigned_values(child, receiver, name))
    return values


def _assigned_values(node: ast.AST, receiver: str, name: str) -> list[ast.expr]:
    """노드가 `receiver.name`에 대입하면 값 식을 돌려준다.

    Args:
        node: 구문 노드.
        receiver: 첫 매개변수 이름.
        name: 속성 이름.

    Returns:
        값 식 목록(값을 모르는 대입은 `UNKNOWN_EXPR`).
    """

    def targets_attribute(target: ast.expr) -> bool:
        return (
            isinstance(target, ast.Attribute)
            and target.attr == name
            and isinstance(target.value, ast.Name)
            and target.value.id == receiver
        )

    def unpacks_attribute(target: ast.expr) -> bool:
        """풀기 대상(`a, self.x = …`, `[*self.x, b]`, 중첩 포함) 안에 그 속성이 있는지 본다."""
        pending: list[ast.expr] = [target]
        while pending:
            current = pending.pop()
            if targets_attribute(current):
                return True
            if isinstance(current, (ast.Tuple, ast.List)):
                pending.extend(current.elts)
            elif isinstance(current, ast.Starred):
                pending.append(current.value)
        return False

    if isinstance(node, ast.Assign):
        values: list[ast.expr] = []
        for target in node.targets:
            if targets_attribute(target):
                values.append(node.value)
            elif unpacks_attribute(target):
                values.append(UNKNOWN_EXPR)
        return values
    if isinstance(node, ast.AnnAssign) and targets_attribute(node.target):
        return [node.value] if node.value is not None else []
    if isinstance(node, (ast.AugAssign, ast.For, ast.AsyncFor, ast.comprehension)) and unpacks_attribute(node.target):
        return [UNKNOWN_EXPR]
    if isinstance(node, ast.withitem) and node.optional_vars is not None and unpacks_attribute(node.optional_vars):
        return [UNKNOWN_EXPR]
    if isinstance(node, ast.Delete) and any(unpacks_attribute(target) for target in node.targets):
        return [UNKNOWN_EXPR]
    if _literal_setattr(node, receiver, name):
        return [UNKNOWN_EXPR]
    return []


def _literal_setattr(node: ast.AST, receiver: str, name: str) -> bool:
    """노드가 수신자의 그 속성을 리터럴 이름으로 쓰거나 지우는 `setattr`·`delattr` 호출인지 본다.

    메서드 안 `setattr(self, "base", value)`는 바깥 속성 대입 색인이 첫 매개변수라 빼므로 여기서 값을 모르는 대입으로
    센다.

    Args:
        node: 구문 노드.
        receiver: 첫 매개변수 이름.
        name: 속성 이름.

    Returns:
        그렇다면 True.
    """
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("setattr", "delattr")):
        return False
    if len(node.args) < 2 or not (isinstance(node.args[0], ast.Name) and node.args[0].id == receiver):
        return False
    literal = node.args[1]
    return isinstance(literal, ast.Constant) and literal.value == name


def own_nodes(definition: Definition) -> list[ast.AST]:
    """정의의 자기 범위 노드를 모두 돌려준다(중첩 정의 본문 제외, 장식자·기본값 포함).

    Args:
        definition: 정의.

    Returns:
        노드 목록(소스 순서).
    """
    result: list[ast.AST] = []
    # 같은 점 경로의 모든 정의 본문을 본다. `@overload` 스텁 뒤의 실제 구현(`body_nodes`)을 첫 정의 노드만 보고
    # 놓치지 않는다.
    pending: list[ast.AST] = list(reversed(body_statements(definition)))
    while pending:
        current = pending.pop()
        result.append(current)
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            inner: list[ast.AST] = list(current.decorator_list)
            if not isinstance(current, ast.ClassDef):
                inner.extend(current.args.defaults)
                inner.extend(item for item in current.args.kw_defaults if item is not None)
            else:
                inner.extend(current.bases)
                inner.extend(keyword.value for keyword in current.keywords)
            pending.extend(reversed(inner))
            continue
        pending.extend(reversed(list(ast.iter_child_nodes(current))))
    return result


def proves_query_tail(value: ast.expr) -> bool:
    """지역 변수 초기식이 query 꼬리임을 증명하는지 판정한다(`compose.suffix`).

    비어 있지 않은 모든 값이 `?` 리터럴로 시작하고(`"?" + urlencode(q)`, `f"?page={n}"`) 나머지 가지가 빈 문자열
    (조건식 `a if c else ""`)이어야 한다.

    Args:
        value: 초기식.

    Returns:
        증명하면 True.
    """
    branches = _branches(value)
    non_empty = [branch for branch in branches if not _is_empty_string(branch)]
    return bool(non_empty) and all(_starts_with_question(branch) for branch in non_empty)


def _branches(value: ast.expr) -> list[ast.expr]:
    """조건식 가지를 펼친다.

    Args:
        value: 식.

    Returns:
        가지 목록.
    """
    if isinstance(value, ast.IfExp):
        return _branches(value.body) + _branches(value.orelse)
    return [value]


def _is_empty_string(value: ast.expr) -> bool:
    """빈 문자열 리터럴인지 본다.

    Args:
        value: 식.

    Returns:
        빈 문자열이면 True.
    """
    return isinstance(value, ast.Constant) and value.value == ""


def _starts_with_question(value: ast.expr) -> bool:
    """식이 `?` 리터럴로 시작하는지 본다.

    Args:
        value: 식.

    Returns:
        `?`로 시작하면 True.
    """
    if isinstance(value, ast.Constant):
        return isinstance(value.value, str) and value.value.startswith("?")
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
        return _starts_with_question(value.left)
    if isinstance(value, ast.JoinedStr) and value.values:
        return _starts_with_question(value.values[0]) if isinstance(value.values[0], ast.Constant) else False
    return False
