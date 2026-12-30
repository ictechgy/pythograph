"""Django·DRF 뷰 참조를 (method, 핸들러 id) 목록으로 푼다.

규칙(설치한 Django 5.2.17·DRF 3.18.1 소스로 확인, `docs/HTTP-ROUTES.md`):

- 함수 뷰는 모든 method를 받는다(`ANY`). `require_http_methods`·`require_GET`·`require_POST`·
  `require_safe`(`django/views/decorators/http.py`)와 DRF `api_view`(`rest_framework/decorators.py`,
  인자 없으면 `["GET"]`)가 받는 method를 좁힌다. 여러 개가 겹치면 교집합이다. 그 밖의 장식자는 투명하다.
- 클래스 뷰(`X.as_view()`)는 `http_method_names`(기본 get·post·put·patch·delete·head·options·trace) 중
  클래스 사슬에 핸들러가 있는 이름이다(`View.dispatch`). `dispatch`에 단 `method_decorator(require_POST)`(클래스
  장식자의 `name="dispatch"` 포함)도 동사를 좁힌다. 본문 블록 안에서 묶은 핸들러는 실행 여부를 몰라 불확실로 둔다.
- 제한 장식자를 담은 모듈 변수(`only = require_http_methods(["POST"])`)는 증명된 대입을 따라가 읽고, 값에 제한 장식자가
  있는데 풀지 못하면 불확실로 둔다. `head`는 `get`이 있으면 자동이고(`View.setup`),
  `options`는 `View.options`가 항상 받으므로 둘 다 decl로 내지 않는다(isthmus `head-as-get`·`options-any`).
- 핸들러 id는 등록한 클래스 기준 `<파일>#<클래스>.<메서드>`다. 상속한 메서드도 같다(다음 단계 그래프가
  상속 멤버 정점으로 잇는다).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from pythograph.routes.class_writes import changed_outside_body
from pythograph.routes.classes import ClassInfo, analyze_class, attribute_literal, body_facts
from pythograph.routes.django.dispatch import (
    ALWAYS,
    NEVER,
    UNKNOWN_REACH,
    ClassScope,
    DispatchFacts,
    Place,
    Restriction,
    dispatch_reach,
)
from pythograph.source.evaluate import Evaluator
from pythograph.source.symbols import (
    ExternalSymbol,
    MemberSymbol,
    ProjectSymbol,
    Symbol,
    SymbolTable,
    ValueSymbol,
    is_external,
)

#: 허용 동사를 정하지 못했을 때의 사유 문구다.
_NAMES_UNKNOWN = "http_method_names is not a literal list or is changed outside the class body"

#: Django `View.http_method_names`와 DRF `APIView.http_method_names`의 기본값이다.
DEFAULT_HTTP_METHOD_NAMES = ("get", "post", "put", "patch", "delete", "head", "options", "trace")

#: 방법을 좁히는 Django 장식자다(외부 점 경로 → 허용 동사, None이면 인자에서 읽음).
_RESTRICTING_DECORATORS: dict[str, tuple[str, ...] | None] = {
    "django.views.decorators.http.require_http_methods": None,
    "django.views.decorators.http.require_GET": ("GET",),
    "django.views.decorators.http.require_POST": ("POST",),
    "django.views.decorators.http.require_safe": ("GET", "HEAD"),
    "rest_framework.decorators.api_view": None,
}

#: 함수 장식자를 메서드에 다는 Django 장식자다.
_METHOD_DECORATOR = "django.utils.decorators.method_decorator"

#: 함수 정의 노드다.
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)

#: 접은 장식자 항목의 키다: (식 id, 평가하는 자리).
_WrappedKey = tuple[int, Place]


@dataclass(frozen=True)
class _Wrapped:
    """`method_decorator`가 감싸는 장식자 목록의 항목.

    Attributes:
        place: 항목(목록이면 그 원소)을 평가하는 자리.
        node: 목록 리터럴이나 장식자 식.
        elements: 목록이면 원소 식, 장식자 하나면 None.
    """

    place: Place
    node: ast.expr
    elements: tuple[ast.expr, ...] | None

    @property
    def key(self) -> _WrappedKey:
        """접은 결과를 기억할 키다.

        Returns:
            키.
        """
        return id(self.node), self.place


@dataclass(frozen=True)
class Handler:
    """method 하나의 핸들러.

    Attributes:
        method: 대문자 HTTP 동사 또는 `ANY`.
        usr: 핸들러의 pythograph id(프로젝트 밖이면 None).
        qualified_name: 사람이 읽을 이름.
    """

    method: str
    usr: str | None
    qualified_name: str


@dataclass(frozen=True)
class ViewResolution:
    """뷰 참조를 푼 결과.

    Attributes:
        handlers: method별 핸들러.
        uncertain: 받는 method 집합을 확정하지 못했는지(알 수 없는 기반 클래스·장식자 인자 등).
    """

    handlers: tuple[Handler, ...]
    uncertain: bool


class ViewResolver:
    """Django·DRF 뷰 참조 해석기."""

    def __init__(self, symbols: SymbolTable, evaluator: Evaluator) -> None:
        """해석기를 만든다.

        Args:
            symbols: 이름 해석기.
            evaluator: 상수 평가기.
        """
        self.symbols = symbols
        self.evaluator = evaluator
        # 모듈 변수 (경로, 이름) → 별칭을 끝까지 벗긴 값 식이다.
        self._aliases: dict[tuple[str, str], tuple[Place, ast.expr]] = {}
        # (값 식 id, 자리) → 그 안에 동사 제한 장식자가 있는지다. 같은 별칭을 단 뷰마다 값을 다시 훑지 않는다.
        self._hidden: dict[tuple[int, Place], bool] = {}
        # `method_decorator` 인자의 목록·장식자 → 접은 제한이다.
        self._folded: dict[_WrappedKey, Restriction] = {}
        # 클래스 정의 id → `dispatch`에 더하는 것이다.
        self._dispatches: dict[int, DispatchFacts] = {}
        # 위 표의 키로 쓴 id가 다른 노드에 다시 쓰이지 않게 붙잡아 두는 노드다.
        self._kept: list[ast.expr] = []

    def resolve(self, path: str, expr: ast.expr) -> ViewResolution:
        """URLconf의 뷰 인자를 푼다.

        Args:
            path: URLconf 모듈 경로.
            expr: `path()`의 두 번째 인자.

        Returns:
            해석 결과. 풀지 못하면 `ANY` 하나와 uncertain.
        """
        return _head_as_get(self._view(path, expr))

    def _view(self, path: str, expr: ast.expr) -> ViewResolution:
        """`resolve`의 본체다. 바깥 제한이 GET만 뺄 수 있어 HEAD를 GET으로 줄이지 않은 결과를 돌려준다.

        Args:
            path: 모듈 경로.
            expr: 뷰 식.

        Returns:
            HEAD를 남긴 해석 결과.
        """
        if isinstance(expr, ast.Call):
            return self._call_view(path, expr)
        symbol = self.symbols.resolve_expr(path, expr)
        if isinstance(symbol, ProjectSymbol) and isinstance(symbol.node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return self._function_view(symbol)
        return _unknown(_describe(symbol))

    def _function_view(self, symbol: ProjectSymbol) -> ViewResolution:
        """함수 뷰의 method를 장식자로 정한다.

        Args:
            symbol: 함수 정의.

        Returns:
            HEAD를 남긴 해석 결과.
        """
        node = symbol.node
        assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        restriction = Restriction()
        for decorator in node.decorator_list:
            restriction = restriction.and_(self._decorator(Place(symbol.path), decorator))
        return ViewResolution(_function_handlers(symbol, restriction.allowed), restriction.uncertain)

    def _decorator(self, place: Place, decorator: ast.expr) -> Restriction:
        """장식자 하나가 좁히는 동사를 구한다.

        Args:
            place: 장식자 식을 평가하는 자리.
            decorator: 장식자 식.

        Returns:
            제한. 좁히지만 인자를 읽지 못하거나 클래스 본문이 값을 모르게 묶은 이름이면 uncertain.
        """
        found = self._direct(*self._unaliased(place, decorator))
        if found.narrows() or not self._hides_restriction(place, decorator):
            return found
        return Restriction(uncertain=True)

    def _unaliased(self, place: Place, expr: ast.expr) -> tuple[Place, ast.expr]:
        """변수 이름을 정적 값 하나로 증명된 대입의 값 식으로 바꾼다(`only = require_POST`).

        클래스 본문에서 평가하는 식은 본문이 앞서 묶은 이름을 먼저 읽는다. 끝까지 따라간 모듈 변수는 그 답을 기억해
        긴 별칭 사슬을 뷰마다 다시 걷지 않는다.

        Args:
            place: 식을 평가하는 자리.
            expr: 식.

        Returns:
            (값 식의 자리, 값 식). 변수가 아니거나 증명되지 않으면 받은 그대로.
        """
        followed: dict[tuple[str, str], None] = {}
        while isinstance(expr, (ast.Name, ast.Attribute)):
            local = place.local(expr)
            if local is not None:
                if not isinstance(expr, ast.Name) or local.value is None:
                    break
                place, expr = Place(place.path, place.scope, local.position), local.value
                continue
            symbol = self.symbols.resolve_expr(place.path, expr)
            if not isinstance(symbol, ValueSymbol) or not self.symbols.proven(symbol):
                break
            key = (symbol.path, symbol.name)
            if key in self._aliases:
                place, expr = self._aliases[key]
                break
            if key in followed:
                break  # 서로를 가리키는 대입이다.
            followed[key] = None
            place, expr = Place(symbol.path), symbol.node
        for key in followed:
            self._aliases[key] = (place, expr)
        return place, expr

    def _external_name(self, place: Place, expr: ast.expr) -> str | None:
        """식이 (별칭을 거쳐) 가리키는 외부 점 경로를 구한다.

        Args:
            place: 식을 평가하는 자리.
            expr: 식.

        Returns:
            점 경로, 외부 이름이 아니면 None.
        """
        place, expr = self._unaliased(place, expr)
        if place.local(expr) is not None:
            return None
        resolved = self.symbols.resolve_expr(place.path, expr)
        return resolved.dotted if isinstance(resolved, ExternalSymbol) else None

    def _hides_restriction(self, place: Place, decorator: ast.expr) -> bool:
        """좁히지 않는다고 읽은 장식자가 변수이고 그 값 안에 동사 제한 장식자가 있을 수 있는지 본다.

        두 번 묶인 이름이나 `compose(require_POST, …)`처럼 풀지 못한 값을 투명하다고 보면 405인 동사가 사실이 된다.
        클래스 본문이 값을 모르게 묶은 이름은 같은 이름의 모듈 변수로 대신하지 않고 숨긴다고 본다.

        Args:
            place: 식을 평가하는 자리.
            decorator: 장식자 식.

        Returns:
            있을 수 있으면 True.
        """
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        value_place, value = self._unaliased(place, target)
        local = value_place.local(value)
        if local is not None:
            # 본문이 정의한 함수·클래스는 모듈의 프로젝트 함수처럼 투명하게 본다.
            return local.definition is None or not isinstance(value, ast.Name)
        symbol = self.symbols.resolve_expr(value_place.path, value)
        if isinstance(symbol, ValueSymbol):
            value_place, value = Place(symbol.path), symbol.node
        elif value is target:
            return False
        key = (id(value), value_place)
        if key not in self._hidden:
            self._hidden[key] = any(
                isinstance(item, (ast.Name, ast.Attribute))
                and self._external_name(value_place, item) in _RESTRICTING_DECORATORS
                for item in ast.walk(value)
            )
            self._kept.append(value)
        return self._hidden[key]

    def _direct(self, place: Place, decorator: ast.expr) -> Restriction:
        """별칭을 벗긴 장식자 식이 좁히는 동사를 구한다.

        Args:
            place: 식을 평가하는 자리.
            decorator: 장식자 식.

        Returns:
            제한.
        """
        call = decorator if isinstance(decorator, ast.Call) else None
        dotted = self._external_name(place, call.func if call else decorator)
        if dotted not in _RESTRICTING_DECORATORS:
            return Restriction()
        fixed = _RESTRICTING_DECORATORS[dotted]
        if fixed is not None:
            return Restriction(fixed) if call is None else Restriction(uncertain=True)
        if call is None:
            return Restriction(uncertain=True)
        if dotted == "rest_framework.decorators.api_view" and not call.args and not call.keywords:
            return Restriction(("GET",))
        argument = call.args[0] if call.args else (call.keywords[0].value if call.keywords else None)
        methods = self._methods_argument(place, argument) if argument is not None else None
        if methods is None:
            return Restriction(uncertain=True)
        return Restriction(tuple(dict.fromkeys(method.upper() for method in methods)))

    def _methods_argument(self, place: Place, argument: ast.expr) -> list[str] | None:
        """`require_http_methods(…)`의 동사 목록 인자를 읽는다.

        Args:
            place: 식을 평가하는 자리.
            argument: 인자 식.

        Returns:
            동사 목록, 읽지 못하거나 클래스 본문의 이름을 품은 식이면 None.
        """
        place, argument = self._unaliased(place, argument)
        if any(isinstance(item, ast.Name) and place.local(item) is not None for item in ast.walk(argument)):
            return None
        return self.evaluator.string_list(place.path, argument)

    def _call_view(self, path: str, call: ast.Call) -> ViewResolution:
        """호출 식 뷰(`X.as_view()`, `csrf_exempt(view)`)를 푼다.

        Args:
            path: 모듈 경로.
            call: 호출 식.

        Returns:
            HEAD를 남긴 해석 결과.
        """
        if isinstance(call.func, ast.Attribute) and call.func.attr == "as_view":
            owner = self.symbols.resolve_expr(path, call.func.value)
            return self._class_view(owner, path, call)
        if len(call.args) == 1 and not call.keywords:
            return _restrict(self._view(path, call.args[0]), self._decorator(Place(path), call.func))
        return _unknown("an unrecognized call")

    def _class_view(self, owner: Symbol | None, path: str, call: ast.Call) -> ViewResolution:
        """클래스 뷰(`X.as_view(...)`)의 method와 핸들러를 정한다.

        Args:
            owner: 클래스 해석 결과.
            path: URLconf 모듈 경로(`as_view` 인자 평가용).
            call: `as_view` 호출.

        Returns:
            HEAD를 남긴 해석 결과.
        """
        info = analyze_class(self.symbols, owner)
        if info is None:
            return _unknown(_describe(owner))
        if "drf-viewset" in info.kinds:
            return self._manual_viewset(info, path, call)
        names = self._method_names(info, path, call)
        if names is None:
            return _unknown(_NAMES_UNKNOWN)
        restriction = self._dispatch_restriction(info)
        uncertain = restriction.uncertain or info.unknown_bases or _binds_in_block(info, names)
        if not _bound_members(info, names):
            return _restrict(_unknown("the class defines no handler"), restriction)
        bound = _bound_members(info, _allowed_names(names, restriction.allowed))
        return ViewResolution(tuple(_class_handler(info, member, verb.upper()) for verb, member in bound), uncertain)

    def viewset_view(
        self, info: ClassInfo, mapping: tuple[tuple[str, str], ...], names: list[str] | None
    ) -> ViewResolution:
        """동사 → action 연결을 푼다. `dispatch` 장식자가 좁힌 동사를 허용 동사에서 뺀다.

        Args:
            info: viewset 분석 결과.
            mapping: (소문자 동사, action 이름) 목록.
            names: 허용 동사(소문자), 모르면 None.

        Returns:
            해석 결과.
        """
        return _head_as_get(self._viewset(info, mapping, names))

    def _viewset(
        self, info: ClassInfo, mapping: tuple[tuple[str, str], ...], names: list[str] | None
    ) -> ViewResolution:
        """`viewset_view`의 본체다.

        Args:
            info: viewset 분석 결과.
            mapping: (소문자 동사, action 이름) 목록.
            names: 허용 동사(소문자), 모르면 None.

        Returns:
            HEAD를 남긴 해석 결과.
        """
        restriction = self._dispatch_restriction(info)
        if names is None:
            return _restrict(viewset_resolution(info, mapping, None), restriction)
        mapped = {method for method, _ in mapping}
        hidden = _binds_in_block(info, [name for name in names if name not in mapped])
        resolution = viewset_resolution(info, mapping, _allowed_names(names, restriction.allowed))
        return ViewResolution(resolution.handlers, resolution.uncertain or restriction.uncertain or hidden)

    def _dispatch_restriction(self, info: ClassInfo) -> Restriction:
        """클래스 뷰의 `dispatch`에 단 장식자가 좁히는 동사를 구한다.

        `@method_decorator(X, name="dispatch")`는 그 클래스가 보는 `dispatch`를 감싼 새 속성을 만들고, 하위 클래스는 그
        속성을 물려받는다. 그래서 사슬 앞에서부터 클래스 장식자와 본문 `dispatch`의 장식자를 모은다. 본문 `dispatch`가
        부모의 `dispatch`를 부르지 않으면 멈추고, 일부 요청만 부모로 보낼 수 있으면 부모의 제한으로 동사를 빼지 않고
        불확실로 둔다.

        Args:
            info: 클래스 분석 결과.

        Returns:
            제한.
        """
        total = Restriction()
        certain = True
        for entry in info.chain:
            if not isinstance(entry, ProjectSymbol) or not isinstance(entry.node, ast.ClassDef):
                continue
            facts = self._dispatch_facts(entry, entry.node)
            if certain:
                total = total.and_(facts.restriction)
            elif facts.restriction.narrows():
                return Restriction(total.allowed, True)
            if facts.reach == NEVER:
                break
            certain = certain and facts.reach == ALWAYS
        return total

    def _dispatch_facts(self, owner: ProjectSymbol, node: ast.ClassDef) -> DispatchFacts:
        """클래스 하나가 `dispatch`에 더하는 제한과 부모에 이르는 정도를 구한다(클래스마다 기억한다).

        Args:
            owner: 클래스.
            node: 클래스 정의.

        Returns:
            제한과 도달 정도.
        """
        remembered = self._dispatches.get(id(node))
        if remembered is None:
            restriction, reach = self._own_dispatch(owner, node)
            for decorator in node.decorator_list:
                # 클래스 장식자는 클래스를 만든 뒤 바깥 범위에서 평가한다.
                restriction = self._method_decorator(Place(owner.path), decorator, on_class=True).and_(restriction)
            remembered = self._dispatches[id(node)] = DispatchFacts(restriction, reach, node)
        return remembered

    def _own_dispatch(self, owner: ProjectSymbol, node: ast.ClassDef) -> tuple[Restriction, str]:
        """클래스 본문이 묶은 `dispatch`의 제한과 부모에 이르는 정도를 구한다.

        Args:
            owner: 클래스.
            node: 클래스 정의.

        Returns:
            (장식자가 좁히는 동사, 도달 정도). 본문이 `dispatch`를 묶지 않으면 (제한 없음, `ALWAYS`)다.
        """
        scope = ClassScope(node)
        binding = scope.read("dispatch", len(node.body))
        if binding is None:
            return Restriction(), ALWAYS
        own = [item for item in node.body if isinstance(item, _FUNCTIONS) and item.name == "dispatch"]
        restriction = Restriction()
        for decorator in own[-1].decorator_list if own else ():
            place = Place(owner.path, scope, node.body.index(own[-1]))
            restriction = restriction.and_(self._method_decorator(place, decorator, on_class=False))
        if not isinstance(binding.definition, _FUNCTIONS):
            # 정의 뒤에 다시 묶었거나 블록 안에서 묶었다: 어느 `dispatch`가 남는지 모른다.
            return Restriction(uncertain=restriction.narrows()), UNKNOWN_REACH
        reach = dispatch_reach(
            binding.definition,
            node.name,
            lambda expr: isinstance(self.symbols.resolve_expr(owner.path, expr), ExternalSymbol),
        )
        return restriction, reach

    def _method_decorator(self, place: Place, decorator: ast.expr, on_class: bool) -> Restriction:
        """`method_decorator(X, …)` 하나가 `dispatch`에서 좁히는 동사를 구한다.

        Args:
            place: 장식자 식을 평가하는 자리.
            decorator: 장식자 식.
            on_class: 클래스 장식자인지(그러면 `name`이 `dispatch`일 때만 본다).

        Returns:
            감싼 장식자들의 제한.
        """
        place, call = self._unaliased(place, decorator)
        target_place, target = self._unaliased(place, call.func if isinstance(call, ast.Call) else call)
        if not isinstance(call, ast.Call) or self._external_name(target_place, target) != _METHOD_DECORATOR:
            # 클래스 본문이 값을 모르게 묶은 이름은 무엇을 감싸는지 모른다. 그 밖의 장식자는 투명하다.
            local = target_place.local(target)
            return Restriction(uncertain=local is not None and local.definition is None)
        options = {keyword.arg: keyword.value for keyword in call.keywords}
        wrapped = call.args[0] if call.args else options.get("decorator")
        if wrapped is None:
            return Restriction()
        found = self._wrapped(place, wrapped)
        if not on_class or not found.narrows():
            return found
        name = self.evaluator.string(place.path, call.args[1] if len(call.args) > 1 else options.get("name"))
        if name is None:
            return Restriction(uncertain=True)
        return found if name == "dispatch" else Restriction()

    def _wrapped(self, place: Place, expr: ast.expr) -> Restriction:
        """`method_decorator`의 첫 인자(장식자 하나나 그 목록)가 좁히는 동사를 구한다.

        목록은 항목을 펼치지 않고 접은 제한 하나로 바꿔 기억한다. 같은 목록을 여러 목록이나 여러 뷰가 거듭 참조해도
        목록마다 한 번만 접으므로 소스에 적힌 항목 수에 비례해 끝난다. 재귀 대신 스택을 쓰므로 중첩 깊이에도 상한이
        없다.

        Args:
            place: 인자 식을 평가하는 자리.
            expr: 인자 식.

        Returns:
            합친 제한. 서로를 담은 목록이면 uncertain.
        """
        root = self._wrapped_item(place, expr)
        pending = [root]
        opened: set[_WrappedKey] = set()
        while pending:
            item = pending[-1]
            if item.key in self._folded:
                pending.pop()
                continue
            children = [self._wrapped_item(item.place, child) for child in item.elements or ()]
            waiting = [child for child in children if child.key not in self._folded]
            if waiting and item.key not in opened:
                opened.add(item.key)
                pending.extend(waiting)
                continue
            self._folded[item.key] = self._fold(item, children)
            self._kept.append(item.node)
            pending.pop()
        return self._folded[root.key]

    def _wrapped_item(self, place: Place, expr: ast.expr) -> _Wrapped:
        """장식자 목록의 항목 하나를 별칭을 벗긴 목록이나 장식자 하나로 읽는다.

        Args:
            place: 항목 식을 평가하는 자리.
            expr: 항목 식(`*목록` 포함).

        Returns:
            항목.
        """
        value_place, value = self._unaliased(place, expr.value if isinstance(expr, ast.Starred) else expr)
        if isinstance(value, (ast.List, ast.Tuple)):
            return _Wrapped(value_place, value, tuple(value.elts))
        return _Wrapped(place, expr, None)

    def _fold(self, item: _Wrapped, children: list[_Wrapped]) -> Restriction:
        """항목 하나의 제한을 구한다.

        Args:
            item: 항목.
            children: 목록이면 그 안의 항목(제한을 이미 구했거나 서로를 담아 구할 수 없다).

        Returns:
            제한.
        """
        if item.elements is None:
            if isinstance(item.node, ast.Starred):
                return Restriction(uncertain=True)  # 무엇이 들었는지 모르는 목록을 풀어 넣었다.
            return self._decorator(item.place, item.node)
        total = Restriction()
        for key in dict.fromkeys(child.key for child in children):
            total = total.and_(self._folded.get(key, Restriction(uncertain=True)))
        return total

    def _method_names(self, info: ClassInfo, path: str, call: ast.Call) -> list[str] | None:
        """`http_method_names`를 정한다. `as_view(http_method_names=…)`가 클래스 속성보다 앞선다.

        Args:
            info: 클래스 분석 결과.
            path: URLconf 모듈 경로.
            call: `as_view` 호출.

        Returns:
            소문자 동사 목록, 읽지 못하면 None.
        """
        for keyword in call.keywords:
            if keyword.arg == "http_method_names":
                return self.evaluator.string_list(path, keyword.value)
        if any(keyword.arg is None for keyword in call.keywords):
            return None  # `as_view(**options)`에 `http_method_names`가 들어 있을 수 있다.
        return class_method_names(info, self.symbols)

    def _manual_viewset(self, info: ClassInfo, path: str, call: ast.Call) -> ViewResolution:
        """`ViewSet.as_view({"get": "list"})`처럼 직접 연결한 viewset을 푼다.

        Args:
            info: viewset 분석 결과.
            path: URLconf 모듈 경로.
            call: `as_view` 호출.

        Returns:
            해석 결과.
        """
        mapping_node = (
            call.args[0]
            if call.args
            else next((keyword.value for keyword in call.keywords if keyword.arg == "actions"), None)
        )
        if not isinstance(mapping_node, ast.Dict):
            return _unknown("the viewset action mapping is not a literal dict")
        mapping: list[tuple[str, str]] = []
        for key_node, value_node in zip(mapping_node.keys, mapping_node.values, strict=False):
            method = self.evaluator.string(path, key_node) if key_node is not None else None
            action = self.evaluator.string(path, value_node)
            if method is None or action is None:
                return _unknown("the viewset action mapping is not literal")
            mapping.append((method.lower(), action))
        return self._viewset(info, tuple(mapping), self._method_names(info, path, call))


def _allowed_names(names: list[str], allowed: tuple[str, ...] | None) -> list[str]:
    """허용 동사를 `dispatch` 장식자가 좁힌 동사로 거른다.

    Args:
        names: 허용 동사(소문자).
        allowed: 장식자가 좁힌 동사(대문자), 좁히지 않으면 None.

    Returns:
        남은 동사(순서 유지).
    """
    return names if allowed is None else [name for name in names if name.upper() in allowed]


def _binds_in_block(info: ClassInfo, names: list[str]) -> bool:
    """사슬의 프로젝트 클래스가 핸들러로 읽지 않은 허용 동사를 블록 안에서나 풀어 쓰는 대입·import로 묶는지 본다.

    `if FLAG: def post(…)`의 `post`는 요청을 받을 수 있는데 `ClassInfo.names`에 없다. 사실로 확정하지 않되 조용히
    넘기지도 않는다.

    Args:
        info: 클래스 분석 결과.
        names: 허용 동사(소문자).

    Returns:
        묶으면 True.
    """
    missing = {name for name in names if name not in info.names}
    return any(
        not missing.isdisjoint(body_facts(entry.node).irregular)
        for entry in info.chain
        if isinstance(entry, ProjectSymbol) and isinstance(entry.node, ast.ClassDef)
    )


def _bound_members(info: ClassInfo, names: list[str]) -> list[tuple[str, str]]:
    """허용 동사마다 요청을 받는 클래스 멤버를 정한다(`View.setup`·`View.dispatch`).

    `View.setup`은 `get`이 있고 `head`가 없으면 `self.head = self.get`으로 묶는다. 그래서 `http_method_names`가 `get`을
    빼고 `head`만 남겨도 HEAD는 `get` 멤버가 받는다(GET은 405). 프레임워크가 주는 자동 OPTIONS는 내지 않고, 프로젝트
    클래스가 직접 정의한 `options`만 핸들러다. HEAD를 GET으로 줄일지는 허용 동사로 거른 뒤에 부르는 쪽이 정한다.

    Args:
        info: 클래스 분석 결과.
        names: 허용 동사(소문자).

    Returns:
        (동사, 멤버 이름) 목록(허용 동사 순서).
    """
    bound: list[tuple[str, str]] = []
    for name in names:
        if name == "options" and not defines_method(info, "options"):
            continue
        if name in info.names:
            bound.append((name, name))
        elif name == "head" and "get" in info.names:
            bound.append((name, "get"))
    return bound


def class_method_names(info: ClassInfo, symbols: SymbolTable) -> list[str] | None:
    """클래스 속성 `http_method_names`를 읽는다(사슬에서 처음 묶은 클래스의 값).

    본문의 리터럴은 본문 밖에서 그 값을 바꾸지 않을 때만 최종 값이다. 모듈·함수 수준의
    `Custom.http_method_names.remove("post")`·`Custom.http_method_names = […]`, 메서드 안의
    `self.http_method_names = […]`가 있으면 읽지 않는다(`class_writes`).

    Args:
        info: 클래스 분석 결과.
        symbols: 이름 해석기(본문 밖 쓰기를 프로젝트 전체에서 찾는다).

    Returns:
        소문자 동사 목록, 리터럴 목록이 아니거나 본문 안팎에서 값을 바꿀 수 있으면 None.
    """
    if changed_outside_body(symbols, info, "http_method_names"):
        return None
    value = attribute_literal(info, "http_method_names")
    if value is None:
        return list(DEFAULT_HTTP_METHOD_NAMES)
    if isinstance(value, (list, tuple)) and all(isinstance(item, str) for item in value):
        return [str(item) for item in value]
    return None


def defines_method(info: ClassInfo, name: str) -> bool:
    """사슬의 프로젝트 클래스가 그 이름의 메서드를 본문에 직접 정의했는지 본다.

    Args:
        info: 클래스 분석 결과.
        name: 메서드 이름.

    Returns:
        정의했으면 True(프레임워크 클래스가 주는 기본 구현만 있으면 False).
    """
    return any(
        isinstance(entry, ProjectSymbol)
        and isinstance(entry.node, ast.ClassDef)
        and name in body_facts(entry.node).functions
        for entry in info.chain
    )


def viewset_resolution(
    info: ClassInfo, mapping: tuple[tuple[str, str], ...], allowed: list[str] | None
) -> ViewResolution:
    """viewset의 동사 → action 연결을 핸들러로 바꾼다(라우터 등록과 수동 `as_view({...})`가 함께 쓴다).

    DRF `APIView.dispatch`는 요청 동사가 `http_method_names`에 없으면 연결한 action이 있어도 405다. 그래서 연결과
    허용 동사의 교집합만 낸다. 허용 동사를 읽지 못하면(본문이 목록을 바꾸거나 `as_view(**options)`) 연결한 동사 중
    어느 것이 405인지 모르므로 동사를 확정하지 않고 `ANY` 하나와 불확실로 낸다(금지된 동사를 정적 사실로 남기지
    않는다).

    연결은 `ViewSetMixin.as_view`가 실제로 묶는 모양으로 먼저 채운다: `get`을 연결하고 `head`를 연결하지 않았으면
    `head`도 같은 action이고(`actions["head"] = actions["get"]`), 프로젝트 클래스가 직접 정의한 `options`는 연결에
    없어도 `dispatch`가 부른다. 연결이 덮지 않은 허용 동사도 클래스가 그 이름의 메서드를 갖고 있으면 `dispatch`의
    `getattr(self, request.method.lower())`가 그 메서드를 부른다(`list`와 `post`만 구현한 viewset을
    `as_view({"get": "list"})`로 연결해도 POST는 200이다). `as_view`는 `View.setup`을 부르지 않으므로 `get` 메서드가
    HEAD를 대신 받지는 않는다. 그 다음 허용 동사로 거르고, 남은 것에 GET이 있을 때만 부르는 쪽이 HEAD를 줄인다
    (`_head_as_get`).
    GET이 걸러졌거나 HEAD만 연결한 action은 GET으로 대신 맞출 수 없으므로 HEAD를 남긴다. 사전의 키 순서와 무관하다.

    Args:
        info: viewset 분석 결과.
        mapping: (소문자 동사, action 이름) 목록.
        allowed: 허용 동사(소문자), 모르면 None.

    Returns:
        해석 결과.
    """
    if allowed is None:
        return _unknown(_NAMES_UNKNOWN)
    bound = dict(mapping)
    if "get" in bound:
        bound.setdefault("head", bound["get"])
    if defines_method(info, "options"):
        bound.setdefault("options", "options")
    for verb in allowed:
        if verb != "options" and verb in info.names:
            bound.setdefault(verb, verb)
    kept = {method: action for method, action in bound.items() if method in allowed}
    handlers = tuple(_class_handler(info, action, method.upper()) for method, action in kept.items())
    return ViewResolution(handlers, info.unknown_bases)


def _class_handler(info: ClassInfo, member: str, method: str) -> Handler:
    """클래스 멤버 핸들러를 만든다. 프로젝트 클래스면 등록한 클래스 기준 id를 싣는다.

    Args:
        info: 클래스 분석 결과.
        member: 메서드 이름.
        method: 대문자 HTTP 동사.

    Returns:
        핸들러.
    """
    symbol = info.symbol
    if isinstance(symbol, ProjectSymbol):
        usr = f"{symbol.id}.{member}"
        return Handler(method, usr, usr)
    return Handler(method, None, f"{symbol.dotted}.{member}")


def _function_handlers(symbol: ProjectSymbol, allowed: tuple[str, ...] | None) -> tuple[Handler, ...]:
    """함수 뷰의 핸들러 목록을 만든다(HEAD를 남긴다).

    Args:
        symbol: 함수 정의.
        allowed: 허용 동사(None이면 모두).

    Returns:
        핸들러 목록.
    """
    if allowed is None:
        return (Handler("ANY", symbol.id, symbol.id),)
    return tuple(Handler(method, symbol.id, symbol.id) for method in allowed)


def emitted_methods(methods: tuple[str, ...] | list[str]) -> list[str]:
    """허용 동사에서 decl로 낼 동사를 고른다.

    HEAD는 GET이 있으면 프레임워크가 GET 핸들러로 처리하고 소비자의 `head-as-get`이 맞추므로 뺀다.
    명시한 OPTIONS는 그대로 둔다(자동 OPTIONS는 애초에 목록에 없다). 순서를 지키고 중복을 없앤다.

    Args:
        methods: 대문자 동사 목록.

    Returns:
        낼 동사 목록.
    """
    unique = list(dict.fromkeys(method.upper() for method in methods))
    if "GET" in unique and "HEAD" in unique:
        unique.remove("HEAD")
    return unique


def _head_as_get(resolution: ViewResolution) -> ViewResolution:
    """GET을 받는 뷰에서 HEAD를 뺀다. 모든 제한을 적용한 뒤에 부른다.

    먼저 줄이면 HEAD만 허용하는 바깥 제한(`require_http_methods(["HEAD"])(V.as_view())`)이 남은 GET까지 걸러 유효한
    경로가 사라진다.

    Args:
        resolution: HEAD를 남긴 해석 결과.

    Returns:
        낼 해석 결과.
    """
    if not any(handler.method == "GET" for handler in resolution.handlers):
        return resolution
    return ViewResolution(tuple(item for item in resolution.handlers if item.method != "HEAD"), resolution.uncertain)


def _restrict(inner: ViewResolution, restriction: Restriction) -> ViewResolution:
    """호출로 감싼 뷰에 감싸기 함수의 동사 제한을 적용한다.

    Args:
        inner: 감싼 뷰의 해석 결과.
        restriction: 감싸기 함수의 제한.

    Returns:
        제한을 적용한 결과(HEAD를 남긴다).
    """
    allowed = restriction.allowed
    handlers = inner.handlers
    if allowed is not None:
        handlers = tuple(
            Handler(method, handler.usr, handler.qualified_name) if handler.method == "ANY" else handler
            for handler in inner.handlers
            for method in (allowed if handler.method == "ANY" else (handler.method,))
            if method in allowed
        )
    return ViewResolution(handlers, inner.uncertain or restriction.uncertain)


def _unknown(reason: str) -> ViewResolution:
    """풀지 못한 뷰를 `ANY` 하나로 낸다(거짓 error를 만들지 않는 쪽).

    Args:
        reason: 이유(사람이 읽는 설명, 현재는 쓰지 않는다).

    Returns:
        uncertain 결과.
    """
    del reason
    return ViewResolution((Handler("ANY", None, "unresolved-view"),), True)


def _describe(symbol: Symbol | None) -> str:
    """해석 결과를 이유 문구로 바꾼다.

    Args:
        symbol: 해석 결과.

    Returns:
        설명.
    """
    if isinstance(symbol, ExternalSymbol):
        return "a view outside the project"
    if isinstance(symbol, MemberSymbol):
        return "a class attribute"
    return "an unresolved view"


def is_django_path_function(symbol: Symbol | None) -> str | None:
    """`path`·`re_path`(+ 옛 `url`) 함수면 패턴 종류를 돌려준다.

    Args:
        symbol: 호출 대상 해석 결과.

    Returns:
        `route`·`regex` 또는 None.
    """
    if is_external(symbol, "django.urls.path", "django.urls.conf.path"):
        return "route"
    if is_external(symbol, "django.urls.re_path", "django.urls.conf.re_path", "django.conf.urls.url"):
        return "regex"
    return None
