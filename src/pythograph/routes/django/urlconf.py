"""Django URLconf 모듈을 실행 없이 해석해 URL 패턴 트리를 만든다.

모듈 수준 문장을 순서대로 읽는 작은 추상 해석기다. `urlpatterns = [...]`, `+=`, `.append`·`.extend`·
`.insert`, 목록 변수, `include()`(모듈 문자열·목록·`(목록, app_name)`·모듈 객체), DRF `router.urls`,
`admin.site.urls`, `static()`, `i18n_patterns()`, `format_suffix_patterns()`, `register_converter()`를
다룬다. Django의 패턴 해석 순서(`URLResolver.resolve`는 목록 순서대로 시도하고 중첩 include 안에서
맞는 것이 없으면 다음 패턴으로 넘어간다)대로 트리를 보존해, 깊이 우선 순서가 곧 등록 순서가 된다.

조건문(`if`·`try`) 안에서 더한 패턴은 조건부로 표시한다. 확정할 수 없는 식은 그 자리에 불투명 항목을
남겨, 현재 접두사로 상한을 증명할 수 있으면 스코프 있는 한계가 되게 한다.
"""

from __future__ import annotations

import ast
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from pythograph.routes.classes import ClassInfo, analyze_class, class_attribute, instance_may_set
from pythograph.routes.model import Location
from pythograph.source.evaluate import UNKNOWN, Evaluator
from pythograph.source.symbols import (
    ExternalSymbol,
    ModuleSymbol,
    Symbol,
    SymbolTable,
    ValueSymbol,
    is_external,
)

#: include를 따라가는 최대 중첩 깊이다.
MAX_INCLUDE_DEPTH = 32
# `urlpatterns *= n`으로 되풀이해 둘 항목 수의 상한. 넘으면 항목 수를 모르는 목록으로 둔다.
_MAX_REPEATED_ENTRIES = 256


@dataclass(frozen=True)
class Piece:
    """URL 패턴 한 단계의 경로 조각.

    Attributes:
        kind: `route`(`path()`), `regex`(`re_path()`), `locale`(`i18n_patterns` 언어 접두사).
        text: 조각 문자열(리터럴이 아니면 None).
        endpoint: 뷰에 닿는 패턴인지(include 접두사는 False).
    """

    kind: str
    text: str | None
    endpoint: bool


@dataclass(frozen=True)
class DrfBinding:
    """DRF 라우터가 연결한 viewset action.

    Attributes:
        viewset_path: viewset 식이 있는 모듈 경로.
        viewset: viewset 식.
        mapping: 소문자 HTTP 동사 → action 이름.
        framework_view: 프레임워크 뷰(API 루트)면 그 점 경로.
    """

    viewset_path: str
    viewset: ast.expr | None
    mapping: tuple[tuple[str, str], ...]
    framework_view: str | None = None


@dataclass(frozen=True)
class Endpoint:
    """뷰에 닿는 패턴."""

    piece: Piece
    module: str
    view: ast.expr | None
    location: Location
    conditional: bool = False
    drf: DrfBinding | None = None


@dataclass(frozen=True)
class Opaque:
    """확정할 수 없는 패턴 자리. 현재 접두사 아래의 알 수 없는 경로를 뜻한다.

    Attributes:
        reason: limitation 문장 틀.
        prefix: `route-coverage:` 또는 `framework-provided-routes:`.
        location: 원인 위치(없을 수 있음).
        conditional: 조건부 등록인지.
        methods: 받을 수 있는 동사 상한(모르면 빈 튜플).
    """

    reason: str
    prefix: str
    location: Location | None
    conditional: bool = False
    methods: tuple[str, ...] = ()


@dataclass(frozen=True)
class Include:
    """접두사와 하위 패턴 목록.

    Attributes:
        piece: 접두사 조각.
        children: include를 만든 시점의 하위 패턴.
        conditional: 조건부 등록인지.
        source: `include(<이 모듈의 목록 이름>)`이면 그 목록 객체다. Django는 첫 요청 때 목록을 읽으므로 모듈 해석이
            끝난 뒤 그 목록의 마지막 내용으로 `children`을 바꿔 끼운다. 사본(`replace`)도 같은 목록을 가리킨다.
    """

    piece: Piece
    children: tuple[Entry, ...]
    conditional: bool = False
    source: list[object] | None = field(default=None, compare=False, repr=False)


#: URL 패턴 트리 항목이다.
Entry = Endpoint | Opaque | Include
#: 이 모듈에서 이름으로 부를 수 있는 함수 정의다(이름에 바로 묶은 람다 포함).
_Function = ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda

#: include 대상 해석 결과다: (하위 패턴 목록, 그 대상이 가리키는 살아 있는 목록 객체 또는 None).
_Included = tuple[list[Entry], list[object] | None]


@dataclass
class RouterState:
    """DRF 라우터 객체의 정적 상태.

    Attributes:
        kind: `default`·`simple` 또는 None(모르는 라우터).
        trailing_slash: `/` 또는 빈 문자열, 모르면 None.
        use_regex: `use_regex_path` 값, 모르면 None.
        registrations: (prefix, viewset 모듈, viewset 식, 위치) 목록.
        location: 라우터를 만든 위치.
        conditional: 생성·등록이 조건부여서 확정할 수 없는지.
        include_root_view: `DefaultRouter.include_root_view`(생성 뒤 대입을 반영한다).
        include_format_suffixes: `DefaultRouter.include_format_suffixes`(생성 뒤 대입을 반영한다).
        unknown: 모델링하지 않은 문장(반복문 안 등록, 함수로 전달, `registry` 직접 변경, 모르는 속성 대입)이 상태를
            바꿨을 수 있는지. 그러면 `router.urls`는 불투명 항목이다.
        cached: 처음 읽은 `router.urls`의 패턴 목록(`BaseRouter.urls`는 `_urls`에 기억한다). `urls`는 읽을 때마다
            이 목록 객체 자체를 돌려주므로 `first = r.urls; first.clear()`는 기억한 목록을 비운다. `register`가 지운다.
        read_conditionally: 조건문 안에서 처음 `router.urls`를 읽었는지(기억했는지 모른다).
    """

    kind: str | None
    trailing_slash: str | None
    use_regex: bool | None
    location: Location
    registrations: list[tuple[str | None, str, ast.expr | None, Location]] = field(default_factory=list)
    conditional: bool = False
    include_root_view: bool = True
    include_format_suffixes: bool = True
    unknown: bool = False
    cached: list[object] | None = None
    read_conditionally: bool = False


@dataclass
class ConverterRegistry:
    """`register_converter`로 등록한 변환기 이름 → 정규식(모르면 None)."""

    regexes: dict[str, str | None] = field(default_factory=dict)


#: 수신자를 바꾸지 않는 메서드 이름이다(추적하는 목록·라우터에 걸어도 상태가 그대로다).
_READ_ONLY_METHODS = frozenset({"copy", "count", "index", "get_urls", "get_routes", "get_default_basename"})

#: 목록에 항목을 더하기만 하는 메서드 이름이다(기존 항목은 그대로 남는다).
_ADDING_METHODS = frozenset({"append", "extend", "insert"})

#: 인자를 바꾸지 않는 내장 함수 이름이다(다시 묶지 않았을 때만).
_READ_ONLY_BUILTINS = frozenset(
    {
        "all",
        "any",
        "bool",
        "enumerate",
        "frozenset",
        "id",
        "isinstance",
        "iter",
        "len",
        "list",
        "max",
        "min",
        "print",
        "repr",
        "reversed",
        "set",
        "sorted",
        "str",
        "sum",
        "tuple",
        "type",
        "zip",
    }
)


class UrlconfReader:
    """URLconf 모듈 해석기. 모듈별 결과를 캐시하고 include 순환을 막는다."""

    def __init__(self, symbols: SymbolTable, evaluator: Evaluator, router_builder: RouterBuilder) -> None:
        """해석기를 만든다.

        Args:
            symbols: 이름 해석기.
            evaluator: 상수 평가기(설정값 포함).
            router_builder: DRF 라우터 패턴 생성기.
        """
        self.symbols = symbols
        self.evaluator = evaluator
        self.router_builder = router_builder
        self.converters = ConverterRegistry()
        self._namespaces: dict[str, dict[str, object]] = {}
        self._active: list[str] = []
        self._external_writes: dict[tuple[str, str], set[str]] | None = None

    def module_patterns(self, path: str) -> tuple[Entry, ...] | None:
        """모듈의 `urlpatterns`를 해석한다.

        Args:
            path: URLconf 모듈 경로.

        Returns:
            패턴 목록, 모듈을 읽지 못하거나 `urlpatterns`가 없으면 None.
        """
        namespace = self.namespace(path)
        if namespace is None:
            return None
        value = namespace.get("urlpatterns")
        return tuple(value) if isinstance(value, list) else None

    def namespace(self, path: str) -> dict[str, object] | None:
        """모듈 수준 문장을 해석해 이름 → 값 사전을 만든다(캐시, 순환이면 None).

        Args:
            path: 모듈 경로.

        Returns:
            이름 공간 또는 None.
        """
        if path in self._namespaces:
            return self._namespaces[path]
        if path in self._active or len(self._active) > MAX_INCLUDE_DEPTH:
            return None
        index = self.symbols.index(path)
        if index is None:
            return None
        self._active.append(path)
        try:
            namespace: dict[str, object] = {}
            interpreter = _ModuleInterpreter(self, path, namespace, index.module.has_bom)
            interpreter.run(index.module.tree.body, False)
            interpreter.finish()
        finally:
            self._active.pop()
        self._namespaces[path] = namespace
        return namespace

    def changed_elsewhere(self, symbol: ValueSymbol, consumer: str) -> bool:
        """다른 모듈의 라우터를 정의 모듈·소비 모듈이 아닌 제3 모듈이 바꾸는지 본다(`router.register`, `registry`).

        import 순서에 따라 그 등록이 `router.urls`를 읽기 전에 실행될 수 있으므로 정의 모듈의 등록만으로 확정하지
        않는다.
        프로젝트 전체를 한 번 훑고(해당 표기가 든 파일만 파싱한다) 결과를 기억한다.

        Args:
            symbol: 라우터 변수.
            consumer: `router.urls`를 읽는 모듈(그 모듈의 변경은 문장 순서대로 따로 본다).

        Returns:
            제3 모듈이 바꾸면 True.
        """
        if self._external_writes is None:
            self._external_writes = self._scan_external_writes()
        writers = self._external_writes.get((symbol.path, symbol.name), set())
        return bool(writers - {symbol.path, consumer})

    def _scan_external_writes(self) -> dict[tuple[str, str], set[str]]:
        """모듈 변수(다른 모듈에서 import한 것)의 `.register`·`.registry` 접근을 프로젝트 전체에서 모은다.

        Returns:
            (정의 모듈 경로, 이름) → 접근한 모듈 경로 집합.
        """
        found: dict[tuple[str, str], set[str]] = {}
        for path in self.symbols.project.python_files():
            text = self.symbols.project.read_text(path)
            if text is None or (".register(" not in text and ".registry" not in text):
                continue
            index = self.symbols.index(path)
            if index is None:
                continue
            for node in ast.walk(index.module.tree):
                if not isinstance(node, ast.Attribute) or node.attr not in ("register", "registry"):
                    continue
                if not isinstance(node.value, (ast.Name, ast.Attribute)):
                    continue
                symbol = self.symbols.resolve_expr(path, node.value)
                if isinstance(symbol, ValueSymbol) and symbol.path != path:
                    found.setdefault((symbol.path, symbol.name), set()).add(path)
        return found


class RouterBuilder:
    """DRF 라우터 상태에서 URL 패턴을 만드는 인터페이스(구현은 `drf.py`)."""

    def expand(self, router: RouterState, conditional: bool) -> list[Entry]:  # pragma: no cover - 인터페이스
        """라우터의 현재 등록으로 패턴 목록을 만든다.

        Args:
            router: 라우터 상태.
            conditional: 조건부 등록인지.

        Returns:
            패턴 목록.
        """
        raise NotImplementedError

    def suffix(self, entries: list[Entry], call: ast.Call, path: str) -> list[Entry] | None:  # pragma: no cover
        """`format_suffix_patterns`를 적용한다.

        Args:
            entries: 패턴 목록.
            call: 호출 식(인자 확인용).
            path: 모듈 경로.

        Returns:
            변환한 목록, 인자를 확정하지 못하면 None.
        """
        raise NotImplementedError


def node_location(path: str, node: ast.AST, has_bom: bool) -> Location:
    """구문 노드의 위치를 계약 형식(1부터 줄, UTF-8 바이트 1부터 열)으로 만든다.

    `ast`의 `col_offset`은 UTF-8 바이트 오프셋이다. 파일이 BOM으로 시작하면 첫 줄 열에 3바이트를 더한다.

    Args:
        path: 프로젝트 상대 경로.
        node: 구문 노드.
        has_bom: BOM 여부.

    Returns:
        위치.
    """
    line = int(getattr(node, "lineno", 1))
    column = int(getattr(node, "col_offset", 0)) + 1
    if has_bom and line == 1:
        column += 3
    return Location(path, line, column)


@dataclass
class _ConditionalCopy:
    """조건문 안에서 살아 있는 목록(`router.urls`)으로부터 이름에 묶은 사본.

    Attributes:
        bound: 이름에 묶은 사본(항목이 조건부다).
        live: 조건이 참이면 그 이름이 실제로 가리키는 목록.
        reported: 사본이 바뀌어 원래 목록을 이미 내렸는지.
    """

    bound: list[Entry]
    live: list[object]
    reported: bool = False


class _ModuleInterpreter:
    """한 모듈의 모듈 수준 문장 해석기."""

    def __init__(self, reader: UrlconfReader, path: str, namespace: dict[str, object], has_bom: bool) -> None:
        """해석기를 만든다.

        Args:
            reader: 상위 해석기.
            path: 모듈 경로.
            namespace: 채울 이름 공간.
            has_bom: 파일 BOM 여부(위치 보정).
        """
        self.reader = reader
        self.path = path
        self.namespace = namespace
        self.has_bom = has_bom
        self._changed_imported_routers: set[tuple[str, str]] = set()
        self._included: list[list[object]] = []
        self._rebound: set[int] = set()
        self._copies: list[_ConditionalCopy] = []
        self._foreign: dict[int, list[object]] = {}
        self._cloned = False
        self._late: list[tuple[list[object], Opaque]] = []
        self._functions: dict[str, list[_Function]] | None = None
        # 이름에 바로 붙은 정의만 담는다(별칭으로 옮긴 것은 뺀다). `_sole_function`이 호출 대상을 증명할 때 쓴다.
        self._defined: dict[str, list[_Function]] = {}
        # 다른 코드에 넘겨 언제든 불릴 수 있는 함수가 항목을 뺄 수 있는 목록 이름 → 넘긴 자리(`_poison_function_body`).
        self._volatile: dict[str, ast.AST] = {}

    def run(self, statements: list[ast.stmt], conditional: bool) -> None:
        """문장 목록을 순서대로 해석한다.

        Args:
            statements: 문장 목록.
            conditional: 조건문 안인지.
        """
        for statement in statements:
            self._statement(statement, conditional)

    def _statement(self, statement: ast.stmt, conditional: bool) -> None:
        """문장 하나를 해석한다.

        Args:
            statement: 문장.
            conditional: 조건문 안인지.
        """
        if isinstance(statement, ast.Assign):
            self._escapes(statement.value, conditional)
            value = self._value(statement.value, conditional)
            for target in statement.targets:
                if isinstance(target, ast.Name):
                    bound = self._transformed(target.id, statement.value, value, conditional)
                    self._assign(target.id, bound, conditional, statement)
                else:
                    self._write_target(target, statement.value, statement, conditional)
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            self._escapes(statement.value, conditional)
            if isinstance(statement.target, ast.Name):
                self._assign(statement.target.id, self._value(statement.value, conditional), conditional, statement)
            else:
                self._write_target(statement.target, statement.value, statement, conditional)
        elif isinstance(statement, ast.AugAssign):
            self._escapes(statement.value, conditional)
            self._augmented(statement, conditional)
        elif isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
            self._call_statement(statement.value, conditional)
        elif isinstance(statement, ast.Expr):
            self._escapes(statement.value, conditional)
        elif isinstance(statement, ast.If):
            self._escapes(statement.test, conditional)
            self.run(statement.body, True)
            self.run(statement.orelse, True)
        elif _try_blocks(statement) is not None:
            for block in _try_blocks(statement) or []:
                self.run(block, True)
        elif isinstance(statement, ast.Match):
            self._escapes(statement.subject, conditional)
            for case in statement.cases:
                self.run(case.body, True)
        elif isinstance(statement, (ast.With, ast.AsyncWith)):
            for item in statement.items:
                self._escapes(item.context_expr, conditional)
            self.run(statement.body, conditional)
        elif isinstance(statement, (ast.For, ast.AsyncFor, ast.While)):
            self._loop(statement, conditional)
        elif isinstance(statement, ast.Delete):
            for target in statement.targets:
                self._write_target(target, None, statement, conditional)
        elif isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            self._definition(statement, conditional)
        else:
            # `assert r.urls`처럼 문장을 실행하면서 평가하는 식도 읽기와 호출을 일으킨다.
            for child in ast.iter_child_nodes(statement):
                if isinstance(child, ast.expr):
                    self._escapes(child, conditional)

    def _definition(self, statement: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, conditional: bool) -> None:
        """`def`·`class` 문장을 실행할 때 평가되는 식을 반영한다.

        장식자, 매개변수 기본값(`def f(a=r.urls): …`), 클래스의 기반·키워드는 정의 문장을 실행하는 그 자리에서
        평가된다. `r.urls`를 기본값으로 읽으면 그때 라우터가 목록을 기억한다. 주석은 평가 시점이 설정에 따라 다르고
        (`from __future__ import annotations`, 3.14의 지연 평가) 클래스 본문은 자기 이름공간에서 실행되므로, 둘의 읽기와
        호출은 실행 여부를 모르는 것으로 본다(이 모듈 이름을 다시 묶는 문장으로 해석하지 않는다). 함수 본문은 호출할
        때 실행된다(`_poison_function_globals`).

        Args:
            statement: 정의 문장.
            conditional: 조건문 안인지.
        """
        eager: list[ast.expr] = list(statement.decorator_list)
        lazy: list[ast.AST] = []
        if isinstance(statement, ast.ClassDef):
            eager.extend([*statement.bases, *(keyword.value for keyword in statement.keywords)])
            lazy.extend(statement.body)
        else:
            arguments = statement.args
            eager.extend([*arguments.defaults, *(item for item in arguments.kw_defaults if item is not None)])
            named = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, arguments.vararg, arguments.kwarg]
            lazy.extend(item.annotation for item in named if item is not None and item.annotation is not None)
            if statement.returns is not None:
                lazy.append(statement.returns)
        for expression in eager:
            self._escapes(expression, conditional)
        pending = lazy
        while pending:
            current = pending.pop()
            if isinstance(current, ast.expr):
                self._escapes(current, True)
            elif not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
                pending.extend(ast.iter_child_nodes(current))
            else:
                self._definition(current, True)

    def _augmented(self, statement: ast.AugAssign, conditional: bool) -> None:
        """누적 대입을 연산자에 따라 해석한다.

        `+=`만 항목을 더한다. `urlpatterns *= 0`은 같은 목록 객체를 비우고(별칭과 `include`가 문 목록에도 보인다),
        `*= n`(n ≥ 2)은 같은 목록에 항목을 n번 되풀이해 둔다. 되풀이한 개수를 지켜야 뒤의 `pop()`·`del urlpatterns[0]`이
        남기는 항목이 맞는다(`[path("old/", v)] * 2`에서 하나를 빼도 `/old/`는 남는다). 되풀이한 항목은 자리마다 다른
        객체로 둔다(`_repeated`). 같은 객체를 두 번 담으면 정체로 항목을 세는 조건부 병합(`_assign`)이 `[e, e]`와
        `[e]`를 같은 목록으로 본다. 횟수를 모르거나 되풀이한
        항목 수가 상한(`_MAX_REPEATED_ENTRIES`)을 넘는 `*=`와 그 밖의 연산자는 항목 수를 모르므로 기존 항목을 확정하지
        않는다(그 뒤의 `pop()`·`del`도 한계를 남긴다).

        Args:
            statement: 누적 대입 문장.
            conditional: 조건문 안인지.
        """
        target = statement.target
        if isinstance(statement.op, ast.Add):
            if isinstance(target, ast.Name):
                self._augment(target.id, statement.value, conditional)
            else:
                self._write_target(target, None, statement, conditional)
            return
        root: ast.expr = target
        while isinstance(root, (ast.Attribute, ast.Subscript, ast.Starred)):
            root = root.value
        if not isinstance(root, ast.Name):
            return
        patterns = self.namespace.get(root.id) if root is target else None
        count = self.reader.evaluator.value(self.path, statement.value) if isinstance(statement.op, ast.Mult) else None
        if isinstance(patterns, list) and isinstance(count, int) and not conditional:
            if count <= 0:
                patterns.clear()
                self._late_change(patterns, statement)
                return
            if not patterns:
                # 빈 목록은 몇 번을 되풀이해도 비어 있다(`[] * 4096`).
                return
            if len(patterns) * count <= _MAX_REPEATED_ENTRIES:
                original = list(patterns)
                for _ in range(count - 1):
                    patterns.extend(_repeated(entry) for entry in original)
                return
        self._poison(root.id, statement, True)

    def finish(self) -> None:
        """모듈 해석이 끝난 뒤, include한 뒤에 바뀐 목록을 include 자리에 다시 싣는다.

        `include(late)`는 목록 객체를 그대로 물고 있고 Django는 첫 요청 때 그 목록을 읽는다. 그래서 뒤의
        `late.insert(0, …)`·`late.clear()`·`late[:] = […]`는 include 자리의 하위 패턴을 바꾼다. include를 만들 때 굳힌
        하위 패턴을 모듈이 끝난 시점의 목록으로 바꿔 끼운다(더한 경로는 사실이 되고 뺀 경로는 사라진다).
        `format_suffix_patterns`가 include를 변환해 복제한 모듈은 복제본의 하위 패턴을 다시 만들 수 없으므로 모듈 패턴
        전체 범위의 불투명 항목도 남긴다.
        """
        for name, node in self._volatile.items():
            # 넘긴 함수는 넘긴 뒤에 더한 항목도 뺄 수 있다(`atexit.register(reset)` 뒤의 `urlpatterns += […]`).
            value = self.namespace.get(name)
            settled = isinstance(value, list) and any(
                isinstance(entry, (Endpoint, Include)) and not entry.conditional for entry in value
            )
            if isinstance(value, list) and settled:
                self._poison_list(value, node, True)
        changed = {id(target) for target, _ in self._late}
        if not changed:
            return
        swapper = _IncludeSwapper(changed, self._rebound)
        walked: set[int] = set()
        for name, value in list(self.namespace.items()):
            if isinstance(value, list):
                if id(value) not in walked:
                    walked.add(id(value))
                    value[:] = [swapper.swap(entry) for entry in value]
            elif isinstance(value, Include):
                self.namespace[name] = swapper.swap(value)
        patterns = self.namespace.get("urlpatterns")
        if self._cloned and isinstance(patterns, list):
            patterns.extend(opaque for _, opaque in self._late)

    def _write_target(self, target: ast.expr, value: ast.expr | None, statement: ast.stmt, conditional: bool) -> None:
        """이름이 아닌 대입·삭제 대상(`urlpatterns[0] = …`, `del urlpatterns[0]`, `router.trailing_slash = …`,
        `a, urlpatterns = …`)을 해석한다.

        라우터의 알려진 속성에 리터럴을 무조건 대입하면 상태에 반영하고(`_router_attribute`), 그 밖에는 대상의 뿌리
        이름이 가리키는 목록·라우터를 모르는 상태로 바꾼다(`_poison`).

        Args:
            target: 대상 식.
            value: 대입한 값 식(누적 대입·삭제면 None).
            statement: 문장(위치용).
            conditional: 조건문 안인지.
        """
        if isinstance(target, (ast.Tuple, ast.List)):
            for element in target.elts:
                self._write_target(element, None, statement, conditional)
            return
        if not conditional and self._element_write(target, value, statement):
            return
        if self._slice_write(target, value, statement, conditional):
            return
        removes = isinstance(target, ast.Subscript) or isinstance(statement, ast.Delete)
        root = target.value if isinstance(target, ast.Starred) else target
        direct = isinstance(root, ast.Attribute) and isinstance(root.value, ast.Name)
        while isinstance(root, (ast.Attribute, ast.Subscript)):
            root = root.value
        if not isinstance(root, ast.Name):
            return
        router = self.namespace.get(root.id)
        if direct and isinstance(target, ast.Attribute) and isinstance(router, RouterState) and value is not None:
            if conditional or not self._router_attribute(router, target.attr, value) or router.read_conditionally:
                # 조건문 안에서 처음 읽은 `urls`는 기억됐는지 모른다. 그 뒤의 속성 대입이 다음 조회에 보이는지도 모른다.
                router.unknown = True
            return
        self._poison(root.id, statement, removes)

    def _element_write(self, target: ast.expr, value: ast.expr | None, statement: ast.stmt) -> bool:
        """`urlpatterns[0] = path(...)`·`del urlpatterns[0]`처럼 리터럴 정수 자리의 원소 교체·삭제를 목록에 반영한다.

        목록의 모든 항목이 무조건 등록한 패턴일 때만 자리 번호가 실제 목록과 같다(조건부·불투명 항목이 섞이면 실제
        길이를 모른다).

        Args:
            target: 대상 식.
            value: 대입한 값 식(삭제면 None).
            statement: 문장.

        Returns:
            반영했으면 True.
        """
        if not isinstance(target, ast.Subscript) or not isinstance(target.value, ast.Name):
            return False
        if not isinstance(statement, (ast.Assign, ast.Delete)):
            return False
        entries = self.namespace.get(target.value.id)
        position = self.reader.evaluator.value(self.path, target.slice)
        if not isinstance(entries, list) or not isinstance(position, int) or isinstance(position, bool):
            return False
        exact = all(isinstance(entry, (Endpoint, Include)) and not entry.conditional for entry in entries)
        if not exact or not -len(entries) <= position < len(entries):
            return False
        if value is None:
            del entries[position]
        else:
            entries[position] = self._entry(value, False)
        self._late_change(entries, statement)
        return True

    def _slice_write(self, target: ast.expr, value: ast.expr | None, statement: ast.stmt, conditional: bool) -> bool:
        """`urlpatterns[:] = [...]`처럼 목록 전체를 바꾸는 조각 대입을 목록에 반영한다.

        전체 조각 대입은 목록 객체를 그대로 두고 내용만 바꾼다. 기존 항목은 사라지므로 남기지 않는다(남기면 404인
        경로가 정적 사실이 된다). 조건문 안이면 기존 항목이 남는지 모르므로 기존·새 항목을 모두 조건부로 둔다.

        Args:
            target: 대상 식.
            value: 대입한 값 식(누적 대입·삭제면 None).
            statement: 문장.
            conditional: 조건문 안인지.

        Returns:
            반영했으면 True.
        """
        if not isinstance(target, ast.Subscript) or not isinstance(target.value, ast.Name):
            return False
        if not isinstance(statement, (ast.Assign, ast.AnnAssign)) or value is None:
            return False
        whole = target.slice
        if not isinstance(whole, ast.Slice) or whole.lower or whole.upper or whole.step:
            return False
        entries = self.namespace.get(target.value.id)
        if not isinstance(entries, list):
            return False
        replacement = self._entries(value, conditional)
        if conditional:
            entries[:] = [*_mark_conditional(entries), *_mark_conditional(replacement)]
        else:
            entries[:] = replacement
        self._late_change(entries, statement)
        return True

    def _router_attribute(self, router: RouterState, name: str, value: ast.expr) -> bool:
        """라우터 속성 대입(`router.include_root_view = False`)을 상태에 반영한다.

        `DefaultRouter`의 `include_root_view`·`include_format_suffixes`와 정규식 모드의 `trailing_slash` 문자열(생성자를
        거치지 않으므로 적은 문자열이 그대로 정규식 조각이 된다)만 모델링한다.

        Args:
            router: 라우터 상태.
            name: 속성 이름.
            value: 값 식.

        Returns:
            반영했으면 True, 모르는 속성이나 값이면 False.
        """
        literal = self.reader.evaluator.value(self.path, value)
        if name == "include_root_view" and isinstance(literal, bool):
            router.include_root_view = literal
        elif name == "include_format_suffixes" and isinstance(literal, bool):
            router.include_format_suffixes = literal
        elif name == "trailing_slash" and isinstance(literal, str) and router.use_regex:
            router.trailing_slash = literal
        else:
            return False
        return True

    def _poison(self, name: str, node: ast.AST, removes: bool = False) -> None:
        """이름이 가리키는 패턴 목록·라우터를 "모델링하지 않은 문장이 바꿨을 수 있음"으로 표시한다.

        목록에는 불투명 항목을 더하고, 라우터는 `unknown`으로 두며, 다른 모듈에서 import한 라우터는 이 모듈이 바꾼
        것으로 기록한다. 조용히 무시하면 더해진 경로가 사실도 한계도 없이 사라진다. 문장이 항목을 뺄 수 있으면
        (`del urlpatterns[i:]`, `urlpatterns[x] = …`, `.pop()`·`.remove(…)`) 기존 항목도 조건부로 내린다(빠진 경로를
        정적 사실로 남기지 않는다). 인자로 넘기기만 한 목록은 기존 항목을 남긴다.

        Args:
            name: 이름.
            node: 위치 노드.
            removes: 문장이 기존 항목을 빼거나 바꿀 수 있는지.
        """
        target = self.namespace.get(name)
        if isinstance(target, list):
            self._poison_list(target, node, removes)
        elif isinstance(target, RouterState):
            target.unknown = True
            if target.cached is not None:
                # 이미 읽은 `router.urls` 목록은 다른 이름·include가 함께 물고 있다. 그 목록도 모르는 상태로 바꾼다.
                self._poison_list(target.cached, node, removes)
        elif name not in self.namespace:
            symbol = self.reader.symbols.resolve_name(self.path, name)
            if isinstance(symbol, ValueSymbol) and symbol.path != self.path:
                self._changed_imported_routers.add((symbol.path, symbol.name))

    def _poison_list(self, target: list[object], node: ast.AST, removes: bool) -> None:
        """패턴 목록에 "모델링하지 않은 문장이 바꿨을 수 있음" 불투명 항목을 더한다.

        Args:
            target: 목록.
            node: 위치 노드.
            removes: 문장이 기존 항목을 빼거나 바꿀 수 있는지(그러면 기존 항목을 조건부로 내린다).
        """
        if removes:
            target[:] = _mark_conditional(target)
        target.append(
            self._opaque("{count} URL pattern lists are changed by a statement that is not modeled", node, False)
        )
        self._late_change(target, node)

    def _late_change(self, target: list[object], node: ast.AST) -> None:
        """목록이 바뀐 뒤에 할 일을 한다: include에 넘긴 목록이면 다시 싣기를 예약하고(`finish`), 조건문 안에서 다른
        목록으로부터 묶은 사본이면 원래 목록을 확정하지 않는다.

        `if c: extra = router.urls` 뒤의 `extra.clear()`는 조건이 참이면 라우터가 기억한 목록 자체를 비운다. 사본만
        바꾸고 원래 목록을 그대로 두면 사라진 경로가 정적 사실로 남는다.

        Args:
            target: 바뀐 목록.
            node: 위치 노드.
        """
        for copy in self._copies:
            if copy.bound is target and not copy.reported:
                copy.reported = True
                reason = "{count} URL pattern lists may be changed through a name bound under a condition"
                copy.live[:] = _mark_conditional(copy.live)
                copy.live.append(self._opaque(reason, node, True))
                self._late_change(copy.live, node)
        if any(target is included for included in self._included):
            reason = "{count} URL pattern lists are changed after they were passed to include()"
            self._late.append((target, self._opaque(reason, node, False)))

    def _escapes(self, node: ast.expr, conditional: bool = False) -> None:
        """식을 실행하면서 생기는 일을 반영한다: `router.urls` 읽기는 기억을 만들고, 모르는 호출이 패턴 목록·라우터를
        받거나 바꿀 수 있으면 그 객체를 모르는 상태로 바꾼다.

        - 모르는 함수의 인자로 넘긴 이름(`reg(router)`, `helper(urlpatterns)`). 받은 쪽이 항목을 뺄 수 있으므로 기존
          항목을 조건부로 내린다. 이 모듈의 함수면 그 매개변수를 더하기만 하는지 본문에서 확인한다.
        - 추적하는 이름에 건 모르는 메서드 호출(`router.registry.extend(…)`, `urlpatterns.pop()`).
        - 이 모듈의 함수 호출이면 그 함수 본문이 읽는 전역 이름(`def setup(): router.register(…)` 뒤 `setup()`).
        - 모르는 함수에 넘긴 이 모듈의 함수(`atexit.register(peek)`, `run_all([lazy])`, 그 자리의 람다). 받은 쪽이 그
          함수를 언제든 부를 수 있다(`_poison_passed_functions`).

        식을 실행해도 평가되지 않는 자리는 보지 않는다(`_evaluated_nodes`): 이름에 바로 묶은 람다의 본문
        (`lazy = lambda: inspect_urls(r.urls)`는 `lazy()`를 부를 때 실행된다), 정적으로 거짓인 `DEBUG and …`의 뒤쪽.
        평가되는지 모르는 자리(`cond and inspect_urls(r.urls)`)의 `r.urls`는 조건부 읽기다. 무조건 읽기로 굳히면 그
        뒤의 `r.trailing_slash = ""`가 무시되어 `/x`가 `/x/`로 나온다.

        Args:
            node: 식.
            conditional: 조건문 안인지.
        """
        evaluated = _evaluated_nodes(node, self._static_truth)
        certainty = {id(item): certain for item, certain in evaluated}
        self._read_routers(evaluated, conditional)
        for call, certain in evaluated:
            if not isinstance(call, ast.Call) or self._known_call(call):
                continue
            for position, argument in enumerate([*call.args, *(keyword.value for keyword in call.keywords)]):
                for inner in _passed_objects(argument):
                    if id(inner) not in certainty:
                        continue
                    if isinstance(inner, ast.Name):
                        self._poison(inner.id, call, self._argument_may_remove(call, position))
                        continue
                    # `reset(r.urls)`는 라우터가 기억한 목록 객체 자체를 넘긴다. 받은 쪽의 `xs.clear()`는 다음
                    # `r.urls`에도 보인다.
                    live = self._live_list(inner, conditional or not certain or not certainty[id(inner)])
                    if live is not None:
                        self._poison_list(live, call, self._argument_may_remove(call, position))
                self._poison_passed_functions(argument, call)
            root: ast.expr = call.func
            while isinstance(root, (ast.Attribute, ast.Subscript)):
                root = root.value
            method = call.func.attr if isinstance(call.func, ast.Attribute) else None
            if isinstance(root, ast.Name) and method is not None and method not in _READ_ONLY_METHODS:
                self._poison(root.id, call, method not in _ADDING_METHODS)
            self._poison_function_globals(call, call)

    def _known_call(self, call: ast.Call) -> bool:
        """호출이 패턴·라우터를 바꾸지 않는다고 아는 함수인지 본다(`path`·`include`·목록 함수·라우터 생성자·내장 읽기).

        Args:
            call: 호출 식.

        Returns:
            아는 함수면 True.
        """
        func = call.func
        if not isinstance(func, (ast.Name, ast.Attribute)):
            return False
        resolved = self.reader.symbols.resolve_expr(self.path, func)
        if isinstance(func, ast.Name) and resolved is None and func.id in _READ_ONLY_BUILTINS:
            return True
        if self._pattern_kind(call) is not None or _list_function(resolved) is not None:
            return True
        return is_external(
            resolved,
            "django.urls.include",
            "django.urls.conf.include",
            "django.conf.urls.include",
            "django.urls.register_converter",
            "django.urls.converters.register_converter",
            "rest_framework.routers.DefaultRouter",
            "rest_framework.routers.SimpleRouter",
        )

    def _read_routers(self, evaluated: list[tuple[ast.AST, bool]], conditional: bool) -> None:
        """식이 실행하면서 읽는 이 모듈 라우터의 `urls`를 기억시킨다.

        DRF `BaseRouter.urls`는 어떤 쓰임이든 처음 읽을 때 `_urls`를 만든다. `n = len(r.urls)`도 기억을 만들므로 그
        뒤의 `r.trailing_slash = ""`는 다음 `r.urls`에 보이지 않는다. 조건식의 가지·단락 평가·인자로 넘긴 람다의
        본문처럼 실행되는지 모르는 자리의 읽기는 조건부 읽기다.

        Args:
            evaluated: 식을 실행할 때 평가되는 노드와 확실성(`_evaluated_nodes`).
            conditional: 조건문 안인지.
        """
        for attribute, certain in evaluated:
            if not isinstance(attribute, ast.Attribute):
                continue
            if attribute.attr == "urls" and isinstance(attribute.value, ast.Name):
                router = self.namespace.get(attribute.value.id)
                if isinstance(router, RouterState):
                    self._router_cache(router, attribute, conditional or not certain)

    def _static_truth(self, node: ast.expr) -> bool | None:
        """단락 평가·조건식의 피연산자가 정적으로 참인지 거짓인지 본다.

        상수와 정적 값으로 증명된 이름(`DEBUG = False`), 그 `not`만 판정한다. 그 밖은 모른다.

        Args:
            node: 피연산자 식.

        Returns:
            참·거짓, 모르면 None.
        """
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            inner = self._static_truth(node.operand)
            return None if inner is None else not inner
        if not isinstance(node, (ast.Name, ast.Constant)):
            return None
        value = self.reader.evaluator.value(self.path, node)
        return None if value is UNKNOWN else bool(value)

    def _local_functions(self, call: ast.Call) -> list[_Function]:
        """호출이 실행할 수 있는 이 모듈의 함수 정의를 피호출 식의 이름으로 찾는다.

        맨 이름(`reset()`, 별칭 `run()`), 속성 이름(`Helper.reset()`, `holder.cb()`), 뿌리 이름(`fns[0]()`,
        `holder.cb()`, `table["reset"]()`)을 모두 본다.

        Args:
            call: 호출 식.

        Returns:
            함수 정의 목록(이 모듈에 그런 이름의 정의가 없으면 빈 목록).
        """
        func = call.func
        names = [func.attr] if isinstance(func, ast.Attribute) else []
        root: ast.expr = func
        while isinstance(root, (ast.Attribute, ast.Subscript, ast.Call)):
            root = root.func if isinstance(root, ast.Call) else root.value
        if isinstance(root, ast.Name):
            names.append(root.id)
        found: list[_Function] = []
        for name in names:
            found.extend(item for item in self._functions_named(name) if all(item is not known for known in found))
        return found

    def _functions_named(self, name: str) -> list[_Function]:
        """이 모듈에서 그 이름으로 부를 수 있는 함수 정의를 찾는다.

        모듈 맨 위뿐 아니라 `if`·`try` 블록과 클래스 안의 정의도 모은다(`Helper.reset()`, `if DEBUG: def reset(): …`).
        클래스 이름을 부르면 그 클래스의 `__init__`·`__new__`가 돈다. 이름에 바로 묶은 람다(`lazy = lambda: …`)도
        함수다. 이름만 맞추므로 같은 이름의 다른 정의도 들어온다(더 넓게 의심하는 쪽이다).

        함수를 다른 이름에 담으면 그 이름으로도 부를 수 있다. `probe = lazy` 뒤의 `probe()`, `fns = [lazy]` 뒤의
        `fns[0]()`, `holder.cb = lazy` 뒤의 `holder.cb()`, `fns.append(lazy)`, `for f in fns: f()`가 모두 `lazy`의
        본문을 실행한다. 값 식에 이름이 나오면 대상 이름이 그 이름의 함수를 물려받는 것으로 보고(문장 순서는 보지
        않는다) 닿는 이름마다 한 번씩 싣는다(`_alias_edges`, `_spread_aliases`). 후보를 넓게 모으는 판정이라, 여기서
        찾은 후보가 하나라고 그 함수만 실행된다고 보지는 않는다(`_sole_function`).

        Args:
            name: 이름.

        Returns:
            함수 정의 목록(이 모듈에 그런 이름의 정의가 없으면 빈 목록).
        """
        if self._functions is None:
            index = self.reader.symbols.index(self.path)
            functions: dict[str, list[_Function]] = {}
            tree = index.module.tree if index is not None else None
            for node in ast.walk(tree) if tree is not None else []:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    functions.setdefault(node.name, []).append(node)
                elif isinstance(node, ast.ClassDef):
                    functions.setdefault(node.name, []).extend(
                        item
                        for item in node.body
                        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                        and item.name in ("__init__", "__new__")
                    )
                else:
                    for bound, function in _named_lambdas(node):
                        functions.setdefault(bound, []).append(function)
            self._defined = {bound: list(items) for bound, items in functions.items()}
            if tree is not None and functions:
                _spread_aliases(functions, _alias_edges(tree))
            self._functions = functions
        return self._functions.get(name, [])

    def _sole_function(self, callee: ast.Name) -> _Function | None:
        """그 이름의 호출이 이 모듈의 함수 정의 하나만 실행한다고 증명되면 그 정의를 돌려준다.

        이름에 바로 붙은 정의(`def keep(…)`, `keep = lambda …`)가 하나뿐이고, 모듈이 그 이름을 다시 묶지 않고
        (`ModuleIndex.rebound`: 재대입, 조건 블록, `global`, `globals()`), 다른 함수가 그 이름으로 옮겨 오지도 않아야
        한다. `run = keep` 뒤 `run = list.clear`의 `run`은 별칭 전파로 `keep` 하나만 후보로 보여도 실제 호출 대상은
        `list.clear`다. 후보가 하나라는 것만으로는 증명이 아니다. 한 번만 묶은 별칭(`run = keep`)은 같은 조건으로
        값의 이름을 따라간다. 컴프리헨션·람다가 그 이름을 지역으로 묶은 자리의 호출
        (`[keep(urlpatterns) for keep in (list.clear,)]`)은 모듈의 함수가 아니다.

        Args:
            callee: 호출한 이름 식.

        Returns:
            증명한 함수 정의, 증명하지 못하면 None.
        """
        index = self.reader.symbols.index(self.path)
        if index is None or index.shadowed(callee):
            return None
        name = callee.id
        followed: set[str] = set()
        while name not in followed and not index.rebound(name) and len(self._functions_named(name)) == 1:
            followed.add(name)
            defined = self._defined.get(name, [])
            value = index.values.get(name)
            if len(defined) == 1:
                return defined[0]
            if defined or not isinstance(value, ast.Name):
                return None
            name = value.id
        return None

    def _poison_passed_functions(self, argument: ast.expr, call: ast.Call) -> None:
        """모르는 함수에 넘긴 인자 안의 이 모듈 함수·람다가 닿는 목록·라우터를 모르는 상태로 바꾼다.

        인자 식 어디에 있든 본다(`run_all([lazy])`, `partial(reset)`, `register(key=lambda: urlpatterns.clear())`).
        받은 쪽은 그 함수를 지금 부를 수도, 나중에 부를 수도 있다(`lasting`).

        Args:
            argument: 인자 식.
            call: 호출 식(위치용).
        """
        for inner in ast.walk(argument):
            if isinstance(inner, ast.Lambda):
                self._poison_function_body(inner, call, True)
            elif isinstance(inner, ast.Name):
                for function in self._functions_named(inner.id):
                    self._poison_function_body(function, call, True)

    def _argument_may_remove(self, call: ast.Call, position: int) -> bool:
        """호출이 인자로 받은 목록의 기존 항목을 빼거나 바꿀 수 있는지 본다.

        이 모듈의 함수에 평범한 위치·키워드 인자로 넘겼고 그 매개변수를 본문이 더하기만 하면 False다. 다른 모듈·외부
        함수, `*args`로 받는 자리, 풀어서 넘긴 인자는 알 수 없으므로 True다. 호출한 이름이 그 함수 하나만 가리킨다고
        증명하지 못해도(`run = keep` 뒤 `run = list.clear`, `run = keep if DEBUG else list.clear`) True다.

        Args:
            call: 호출 식.
            position: 위치 인자와 키워드 인자를 이은 목록에서의 자리.

        Returns:
            뺄 수 있으면 True.
        """
        function = self._sole_function(call.func) if isinstance(call.func, ast.Name) else None
        if function is None or any(isinstance(argument, ast.Starred) for argument in call.args):
            return True
        if not isinstance(function, ast.Lambda) and function.name in ("__init__", "__new__"):
            return True
        positional = [*function.args.posonlyargs, *function.args.args]
        if position < len(call.args):
            parameter = positional[position].arg if position < len(positional) else None
        else:
            parameter = call.keywords[position - len(call.args)].arg
            named = {item.arg for item in [*function.args.args, *function.args.kwonlyargs]}
            parameter = parameter if parameter in named else None
        return parameter is None or self._may_remove(function, parameter)

    def _may_remove(self, scope: ast.AST, name: str) -> bool:
        """반복문·함수 본문 안에서 `name`이 가리키는 목록의 기존 항목이 빠지거나 바뀔 수 있는지 본다.

        더하기(`append`·`extend`·`insert`, `+=`, `name = name + […]`)와 읽기(순회, `+`의 피연산자, 아는 함수의 인자)만
        있으면 기존 항목은 남는다. 그 밖의 쓰임(`clear`·`pop`·`remove`, 다른 값 대입, `del`, 모르는 함수로 넘기기)은
        기존 항목을 뺄 수 있다.

        Args:
            scope: 반복문 또는 함수 정의.
            name: 목록 이름(함수면 전역 이름이나 매개변수 이름).

        Returns:
            뺄 수 있으면 True.
        """
        parents: dict[int, ast.AST] = {}
        for node in ast.walk(scope):
            for child in ast.iter_child_nodes(node):
                parents[id(child)] = node
        return any(
            isinstance(node, ast.Name) and node.id == name and not self._keeps_entries(node, parents)
            for node in ast.walk(scope)
        )

    def _keeps_entries(self, node: ast.Name, parents: dict[int, ast.AST]) -> bool:
        """이름의 쓰임 하나가 목록의 기존 항목을 그대로 두는지 본다(`_may_remove`의 판정 단위).

        Args:
            node: 이름 노드.
            parents: 노드 정체 → 부모 노드.

        Returns:
            기존 항목이 남는 쓰임이면 True.
        """
        parent = parents.get(id(node))
        if isinstance(node.ctx, ast.Store):
            if isinstance(parent, ast.AugAssign):
                return isinstance(parent.op, ast.Add)
            return isinstance(parent, ast.Assign) and len(parent.targets) == 1 and _concatenates(parent.value, node.id)
        if isinstance(node.ctx, ast.Del):
            return False
        if isinstance(parent, ast.Attribute):
            call = parents.get(id(parent))
            called = isinstance(call, ast.Call) and call.func is parent
            return called and parent.attr in _ADDING_METHODS | _READ_ONLY_METHODS | {"register"}
        if isinstance(parent, ast.Starred):
            return isinstance(parents.get(id(parent)), (ast.List, ast.Tuple))
        if isinstance(parent, ast.BinOp):
            return isinstance(parent.op, ast.Add)
        if isinstance(parent, (ast.For, ast.AsyncFor, ast.comprehension)):
            return parent.iter is node
        if isinstance(parent, (ast.While, ast.If, ast.IfExp)):
            return parent.test is node
        if isinstance(parent, ast.Call):
            return parent.func is not node and self._known_call(parent)
        return isinstance(parent, (ast.UnaryOp, ast.Compare, ast.BoolOp, ast.Expr, ast.Return))

    def _poison_function_globals(self, call: ast.Call, node: ast.AST) -> None:
        """이 모듈의 함수를 부르면 그 함수 본문이 읽는 이름 가운데 추적하는 목록·라우터를 모르는 상태로 바꾼다.

        본문이 목록을 더하기만 하면 기존 항목은 남기고, 뺄 수 있으면(`urlpatterns.clear()`, `global urlpatterns` 뒤
        재대입) 조건부로 내린다.

        Args:
            call: 호출 식.
            node: 위치 노드.
        """
        for function in self._local_functions(call):
            self._poison_function_body(function, node)

    def _poison_function_body(self, function: _Function, node: ast.AST, lasting: bool = False) -> None:
        """함수 본문이 읽는 이름 가운데 추적하는 목록·라우터를 모르는 상태로 바꾼다.

        본문에 나오는 이름이 이 모듈의 다른 함수면 그 본문도 실행될 수 있으므로 따라간다(`def a(): b()`,
        `g = lambda: lazy()`).

        Args:
            function: 실행될 수 있는 함수 정의(람다 포함).
            node: 위치 노드.
            lasting: 다른 코드에 넘겨 나중에도 불릴 수 있는지. 그러면 항목을 뺄 수 있는 목록 이름을 적어 두고 모듈이
                끝날 때 그 뒤에 더한 항목도 조건부로 내린다(`finish`).
        """
        seen: set[int] = set()
        pending: list[_Function] = [function]
        while pending:
            current = pending.pop()
            if id(current) in seen:
                continue
            seen.add(id(current))
            for used in sorted({item.id for item in ast.walk(current) if isinstance(item, ast.Name)}):
                value = self.namespace.get(used)
                if isinstance(value, (list, RouterState)):
                    removes = self._may_remove(current, used)
                    self._poison(used, node, removes)
                    if lasting and removes and isinstance(value, list):
                        self._volatile.setdefault(used, node)
                pending.extend(self._functions_named(used))

    def _transformed(self, name: str, node: ast.expr, value: object, conditional: bool) -> object:
        """알 수 없는 호출로 목록을 바꾸면(`urlpatterns = helper(urlpatterns)`) 기존 항목과 불투명 항목을 남긴다.

        호출이 패턴을 더하거나 뺄 수 있으므로 기존 항목은 유지하고(빠졌을 수 있는 선언은 거짓 match 쪽이라
        안전하다) 더했을 수 있는 경로는 불투명 항목으로 공백에 싣는다.

        Args:
            name: 대입 대상 이름.
            node: 오른쪽 식.
            value: 해석한 값.
            conditional: 조건문 안인지.

        Returns:
            대입할 값.
        """
        if value is not None or not isinstance(node, ast.Call):
            return value
        existing = self.namespace.get(name)
        referenced = any(isinstance(child, ast.Name) and child.id == name for child in ast.walk(node))
        kept: list[object] = list(existing) if isinstance(existing, list) and referenced else []
        reason = "{count} URL pattern lists are transformed by a call that is not modeled"
        kept.append(self._opaque(reason, node, conditional))
        return kept

    def _assign(self, name: str, value: object, conditional: bool, node: ast.AST) -> None:
        """이름에 값을 묶는다. 조건부 대입은 두 가지(대입한 경우와 하지 않은 경우)에 공통인 항목만 그대로 둔다.

        `if DEBUG: urlpatterns = [debug] + urlpatterns`: 새 목록에도 든 기존 항목은 조건과 무관하게 남으므로 그대로
        두고 새로 더한 항목만 조건부로 덧붙인다. `if cond: urlpatterns = [path("new/", v)]`: 새 목록에 없는 기존 항목은
        조건이 참이면 사라지므로 조건부로 내린다(남기면 404인 경로가 정적 사실이 된다). `if cond: urlpatterns =
        urlpatterns[:1]`처럼 길이가 달라지면 빠진 자리의 항목이 조건부라, 뒤의 `pop()`은 꼬리의 조건부 항목을 지나 처음
        만나는 항목도 조건부로 내린다(`_pop`). 남은 항목의 순서나 횟수까지 다르면 기존 항목을 모두 조건부로 내린다.
        목록이 아닌 값으로 바꾸면 기존 항목을 모두 조건부로 내리고 불투명 항목을 더한다.

        Args:
            name: 이름.
            value: 값.
            conditional: 조건문 안인지.
            node: 대입 문장(위치용).
        """
        if conditional and isinstance(value, RouterState):
            value.conditional = True
        existing = self.namespace.get(name)
        if not conditional or not isinstance(existing, list) or existing is value:
            self.namespace[name] = value
            return
        if isinstance(value, list):
            kept = {id(entry) for entry in value}
            known = {id(entry) for entry in existing}
            added = _mark_conditional([entry for entry in value if id(entry) not in known])
            carried = [id(entry) for entry in value if id(entry) in known]
            survivors = [id(entry) for entry in existing if id(entry) in kept]
            if carried == survivors:
                existing[:] = [entry if id(entry) in kept else _conditional_item(entry) for entry in existing] + added
            else:
                # 남은 항목의 순서나 횟수가 두 가지에서 다르다(`urlpatterns[::-1]`, 같은 항목을 거듭 담은 목록). 어느
                # 자리에 무엇이 있는지 모르므로 뒤의 `pop()`·`del urlpatterns[i]`가 무엇을 빼는지도 모른다.
                existing[:] = [_conditional_item(entry) for entry in existing] + added
        else:
            existing[:] = _mark_conditional(existing)
            existing.append(self._opaque("{count} URL pattern lists are rebound under a condition", node, True))
        if any(existing is included for included in self._included):
            # include가 문 목록과 이 이름의 목록이 같은지 이제 모른다. 뒤의 변경을 다시 실을 때 확정하지 않는다.
            self._rebound.add(id(existing))

    def _augment(self, name: str, node: ast.expr, conditional: bool) -> None:
        """`name += expr`를 해석한다.

        Args:
            name: 대상 이름.
            node: 더할 식.
            conditional: 조건문 안인지.
        """
        target = self.namespace.get(name)
        if not isinstance(target, list):
            return
        entries = self._entries(node, conditional)
        target.extend(_mark_conditional(entries) if conditional else entries)
        self._late_change(target, node)

    def _call_statement(self, call: ast.Call, conditional: bool) -> None:
        """식 문장 호출(`.append`·`.extend`·`.insert`·`router.register`·`register_converter`)을 해석한다.

        Args:
            call: 호출 식.
            conditional: 조건문 안인지.
        """
        func = call.func
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            target = self.namespace.get(func.value.id)
            if isinstance(target, list):
                self._list_method(target, func.attr, call, conditional)
                return
            if isinstance(target, RouterState) and func.attr == "register":
                target.conditional |= conditional
                self._register(target, call)
                return
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Attribute) and func.value.attr == "urls":
            # `router.urls.append(…)`는 라우터가 기억한 목록 자체를 바꾼다(그 목록을 문 이름·include에도 보인다).
            live = self._live_list(func.value, conditional)
            if live is not None:
                for argument in call.args:
                    self._escapes(argument, conditional)
                self._list_method(live, func.attr, call, conditional)
                return
        if isinstance(func, ast.Attribute) and func.attr == "register":
            imported = self._imported_router(func.value)
            if imported is not None:
                symbol, _ = imported
                self._changed_imported_routers.add((symbol.path, symbol.name))
                return
        resolved = (
            self.reader.symbols.resolve_expr(self.path, func) if isinstance(func, (ast.Name, ast.Attribute)) else None
        )
        if is_external(resolved, "django.urls.register_converter", "django.urls.converters.register_converter"):
            self._register_converter(call)
            return
        self._escapes(call, conditional)

    def _list_method(self, target: list[object], method: str, call: ast.Call, conditional: bool) -> None:
        """목록 메서드 호출을 해석한다.

        Args:
            target: 대상 목록.
            method: 메서드 이름.
            call: 호출 식.
            conditional: 조건문 안인지.
        """
        if method == "append" and len(call.args) == 1:
            added: list[Entry] = [self._entry(call.args[0], conditional)]
        elif method == "extend" and len(call.args) == 1:
            added = self._entries(call.args[0], conditional)
        elif method == "insert" and len(call.args) == 2:
            position = self.reader.evaluator.value(self.path, call.args[0])
            entry = self._entry(call.args[1], conditional)
            if isinstance(position, int) and not isinstance(position, bool) and not conditional:
                target.insert(position, entry)
                self._late_change(target, call)
                return
            added = [entry]
        elif method == "clear" and not call.args and not call.keywords and not conditional:
            target.clear()
            self._late_change(target, call)
            return
        elif method == "pop" and not conditional and self._pop(target, call):
            self._late_change(target, call)
            return
        elif method in _READ_ONLY_METHODS:
            return
        else:
            # `.pop()`·`.remove(…)`·조건부 `.clear()`·`.sort()`는 항목을 빼거나 옮긴다. 남은 항목을 확정하지 않는다.
            target[:] = _mark_conditional(target)
            added = [
                self._opaque("{count} URL pattern lists are changed by a call that is not modeled", call, conditional)
            ]
            # 모르는 호출의 결과를 담은 이름도 목록일 수 있다고 본다(`holder = Holder()`). 그 이름의 메서드 호출은
            # 담아 둔 함수를 부를 수 있다(`holder.cb = lambda: len(r.urls)` 뒤의 `holder.cb()`).
            self._poison_function_globals(call, call)
            for argument in [*call.args, *(keyword.value for keyword in call.keywords)]:
                self._poison_passed_functions(argument, call)
        target.extend(_mark_conditional(added) if conditional else added)
        self._late_change(target, call)

    def _pop(self, target: list[object], call: ast.Call) -> bool:
        """무조건 실행되는 `urlpatterns.pop()`·`urlpatterns.pop(<정수 리터럴>)`을 목록에 반영한다.

        자리 번호를 적은 `pop(i)`는 목록의 모든 항목이 무조건 등록한 패턴일 때만 반영한다(`_element_write`와 같은
        이유). 인자 없는 `pop()`은 실행 시점 목록의 마지막 원소를 뺀다. 꼬리의 조건부·불투명 항목은 원소가 없을 수
        있으므로, 꼬리에서 거슬러 처음 만나는 무조건 패턴까지가 빠질 수 있는 후보다. 그 패턴이 맨 끝이면 정확히
        빼고, 아니면 조건부로 내린다(그 앞의 항목은 그대로 사실이다).

        Args:
            target: 대상 목록.
            call: 호출 식.

        Returns:
            반영했으면 True.
        """
        if call.keywords or len(call.args) > 1:
            return False
        if call.args:
            position = self.reader.evaluator.value(self.path, call.args[0])
            exact = all(isinstance(entry, (Endpoint, Include)) and not entry.conditional for entry in target)
            if not exact or not isinstance(position, int) or isinstance(position, bool):
                return False
            if -len(target) <= position < len(target):
                del target[position]
            return True
        for index in range(len(target) - 1, -1, -1):
            entry = target[index]
            if isinstance(entry, (Endpoint, Include)) and not entry.conditional:
                if index == len(target) - 1:
                    del target[index]
                else:
                    target[index] = _with_conditional(entry, True)
                break
        return True

    def _loop(self, statement: ast.For | ast.AsyncFor | ast.While, conditional: bool) -> None:
        """반복문이 건드리는 목록에는 불투명 항목을 남기고 라우터는 모르는 상태로 바꾼다.

        반복문 안에 이름이 나오는 목록·라우터를 모두 본다(`urlpatterns = urlpatterns + [...]`, `router.register(p, v)`,
        이 모듈의 함수 호출이 읽는 전역 포함).

        Args:
            statement: 반복문.
            conditional: 조건문 안인지.
        """
        del conditional
        touched = {node.id for node in ast.walk(statement) if isinstance(node, ast.Name)}
        for call in ast.walk(statement):
            if isinstance(call, ast.Call):
                self._poison_function_globals(call, call)
        for name in sorted(touched):
            target = self.namespace.get(name)
            if isinstance(target, list):
                if self._may_remove(statement, name):
                    # 반복문이 항목을 빼거나 바꿔 끼울 수 있으면(`urlpatterns.clear()`) 기존 항목도 확정하지 않는다.
                    target[:] = _mark_conditional(target)
                target.append(self._opaque("{count} URL pattern lists are built in a loop", statement, True))
                self._late_change(target, statement)
            else:
                # 반복문 안의 `router.register(...)`·재대입은 몇 번 실행되는지 모른다.
                self._poison(name, statement, self._may_remove(statement, name))

    def _register(self, router: RouterState, call: ast.Call) -> None:
        """`router.register(prefix, viewset, basename=None)`를 기록한다.

        Args:
            router: 라우터 상태.
            call: 호출 식.
        """
        prefix_node = call.args[0] if call.args else _keyword(call, "prefix")
        viewset_node = call.args[1] if len(call.args) > 1 else _keyword(call, "viewset")
        prefix = self.reader.evaluator.string(self.path, prefix_node)
        location = self._location(prefix_node if prefix_node is not None else call)
        router.registrations.append((prefix, self.path, viewset_node, location))
        # `BaseRouter.register`는 기억한 `_urls`를 지운다. 다음 조회는 그때의 등록·속성으로 다시 만든다.
        router.cached = None
        router.read_conditionally = False

    def _register_converter(self, call: ast.Call) -> None:
        """`register_converter(Class, "name")`를 기록한다. 클래스의 `regex`를 정적으로 읽는다.

        Args:
            call: 호출 식.
        """
        if len(call.args) != 2:
            return
        name = self.reader.evaluator.string(self.path, call.args[1])
        if name is None:
            return
        self.reader.converters.regexes[name] = converter_regex(
            self.reader.symbols, self.reader.evaluator, self.path, call.args[0]
        )

    def _value(self, node: ast.expr, conditional: bool) -> object:
        """대입 오른쪽 식의 값을 구한다(패턴 목록, 패턴, 라우터, 그 밖은 None).

        Args:
            node: 식.
            conditional: 조건문 안인지.

        Returns:
            값.
        """
        router = self._router(node)
        if router is not None:
            return router
        if isinstance(node, (ast.List, ast.Tuple, ast.BinOp)) or self._is_list_call(node):
            return self._entries(node, conditional)
        if self._copied_list(node) is not None or self._sliced_list(node) is not None:
            return self._entries(node, conditional)
        if isinstance(node, ast.Call) and self._pattern_kind(node) is not None:
            return self._entry(node, conditional)
        if isinstance(node, ast.Name):
            # 이름 대입은 같은 목록 객체를 가리킨다(`extra = urlpatterns; extra.append(...)`). 복사하지 않는다.
            return self.namespace.get(node.id)
        if isinstance(node, ast.Attribute) and node.attr == "urls":
            # `first = r.urls`는 라우터가 기억한 목록 객체 자체다(`first.clear()`는 다음 `r.urls`도 비운다).
            live = self._live_list(node, conditional)
            if live is not None and not conditional:
                return live
            entries = self._entries(node, conditional)
            if live is not None:
                self._copies.append(_ConditionalCopy(entries, live))
            return entries
        return None

    def _live_list(self, node: ast.expr, conditional: bool) -> list[object] | None:
        """식이 가리키는 살아 있는 목록 객체를 돌려준다(이 모듈의 목록 이름, 라우터가 기억한 `urls`).

        Args:
            node: 식.
            conditional: 조건문 안인지(라우터의 첫 읽기가 조건부인지 기록한다).

        Returns:
            목록 객체, 그런 식이 아니거나 라우터 상태를 모르면 None.
        """
        if isinstance(node, ast.Name):
            value = self.namespace.get(node.id)
            return value if isinstance(value, list) else None
        if not isinstance(node, ast.Attribute) or node.attr != "urls":
            return None
        router = self.namespace.get(node.value.id) if isinstance(node.value, ast.Name) else None
        if isinstance(router, RouterState):
            return self._router_cache(router, node, conditional)
        imported = self._imported_router(node.value)
        if imported is None or self._imported_changed(imported[0]):
            return None
        return self._foreign_cache(imported[1], node)

    def _is_list_call(self, node: ast.expr) -> bool:
        """패턴 목록을 돌려주는 알려진 호출인지 확인한다.

        Args:
            node: 식.

        Returns:
            `static`·`i18n_patterns`·`format_suffix_patterns`·`staticfiles_urlpatterns`면 True.
        """
        if not isinstance(node, ast.Call) or not isinstance(node.func, (ast.Name, ast.Attribute)):
            return False
        resolved = self.reader.symbols.resolve_expr(self.path, node.func)
        return _list_function(resolved) is not None

    def _router(self, node: ast.expr) -> RouterState | None:
        """DRF 라우터 생성식이면 상태를 만든다.

        Args:
            node: 식.

        Returns:
            라우터 상태 또는 None.
        """
        if not isinstance(node, ast.Call) or not isinstance(node.func, (ast.Name, ast.Attribute)):
            return None
        resolved = self.reader.symbols.resolve_expr(self.path, node.func)
        if is_external(resolved, "rest_framework.routers.DefaultRouter"):
            kind: str | None = "default"
        elif is_external(resolved, "rest_framework.routers.SimpleRouter"):
            kind = "simple"
        else:
            return None
        trailing = _keyword(node, "trailing_slash")
        use_regex = _keyword(node, "use_regex_path")
        trailing_value = self.reader.evaluator.value(self.path, trailing) if trailing is not None else True
        regex_value = self.reader.evaluator.value(self.path, use_regex) if use_regex is not None else True
        if any(keyword.arg is None for keyword in node.keywords):
            kind = None  # `DefaultRouter(**options)`: `trailing_slash`·`use_regex_path`가 들어 있을 수 있다.
        return RouterState(
            kind=kind if not node.args else None,
            trailing_slash=None if not isinstance(trailing_value, (bool, str)) else ("/" if trailing_value else ""),
            use_regex=regex_value if isinstance(regex_value, bool) else None,
            location=self._location(node),
        )

    def _entries(self, node: ast.expr, conditional: bool) -> list[Entry]:
        """패턴 목록 식을 해석한다.

        Args:
            node: 식.
            conditional: 조건문 안인지.

        Returns:
            패턴 목록(확정할 수 없으면 불투명 항목 하나).
        """
        if isinstance(node, (ast.List, ast.Tuple)):
            result: list[Entry] = []
            for element in node.elts:
                if isinstance(element, ast.Starred):
                    result.extend(self._entries(element.value, conditional))
                else:
                    result.append(self._entry(element, conditional))
            return result
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return self._entries(node.left, conditional) + self._entries(node.right, conditional)
        if isinstance(node, ast.Name) and isinstance(self.namespace.get(node.id), list):
            value = self.namespace[node.id]
            assert isinstance(value, list)
            return _entries_of(value)
        copied = self._copied_list(node)
        if copied is not None:
            return self._entries(copied, conditional)
        sliced = self._sliced_list(node)
        if sliced is not None:
            return sliced
        if isinstance(node, ast.Attribute) and node.attr == "urls":
            router = self.namespace.get(node.value.id) if isinstance(node.value, ast.Name) else None
            if isinstance(router, RouterState):
                return self._router_entries(router, node, conditional, own=True)
            imported = self._imported_router(node.value)
            if imported is not None:
                symbol, router = imported
                if self._imported_changed(symbol):
                    return [
                        self._opaque(
                            "{count} imported Django REST framework routers are changed outside their defining module",
                            node,
                            conditional,
                        )
                    ]
                return self._router_entries(router, node, conditional)
        if isinstance(node, ast.Call):
            listed = self._list_call(node, conditional)
            if listed is not None:
                return listed
        imported_list = self._imported_list(node)
        if imported_list is not None:
            return imported_list
        return [self._opaque("{count} URL pattern lists could not be resolved statically", node, conditional)]

    def _copied_list(self, node: ast.expr) -> ast.expr | None:
        """목록을 그대로 복사하는 식(`list(p)`, `p.copy()`, `p[:]`)이면 원본 식을 돌려준다.

        복사본의 항목은 원본의 항목과 같으므로 `if DEBUG: urlpatterns = list(urlpatterns) + [debug]`의 기존 항목은
        조건과 무관하게 남는다.

        Args:
            node: 식.

        Returns:
            원본 목록 식, 복사 식이 아니면 None.
        """
        if isinstance(node, ast.Subscript):
            whole = node.slice
            entire = isinstance(whole, ast.Slice) and not (whole.lower or whole.upper or whole.step)
            return node.value if entire and self._live_list(node.value, True) is not None else None
        if not isinstance(node, ast.Call) or node.keywords:
            return None
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr == "copy" and not node.args:
            return func.value if self._live_list(func.value, True) is not None else None
        if isinstance(func, ast.Name) and func.id in ("list", "tuple") and len(node.args) == 1:
            unbound = self.reader.symbols.resolve_expr(self.path, func) is None
            return node.args[0] if unbound and not isinstance(node.args[0], ast.Starred) else None
        return None

    def _sliced_list(self, node: ast.expr) -> list[Entry] | None:
        """이 모듈 목록의 리터럴 조각(`urlpatterns[1:]`)을 읽는다.

        목록의 모든 항목이 무조건 등록한 패턴일 때만 자리 번호가 실제 목록과 같다(`_element_write`와 같은 이유).

        Args:
            node: 식.

        Returns:
            조각의 항목(원본과 같은 객체), 읽지 못하면 None.
        """
        if not isinstance(node, ast.Subscript) or not isinstance(node.slice, ast.Slice):
            return None
        source = self.namespace.get(node.value.id) if isinstance(node.value, ast.Name) else None
        if not isinstance(source, list):
            return None
        bounds: list[int | None] = []
        for part in (node.slice.lower, node.slice.upper, node.slice.step):
            bound = None if part is None else self.reader.evaluator.value(self.path, part)
            if part is not None and (not isinstance(bound, int) or isinstance(bound, bool)):
                return None
            bounds.append(bound if isinstance(bound, int) else None)
        exact = all(isinstance(entry, (Endpoint, Include)) and not entry.conditional for entry in source)
        if not exact or bounds[2] == 0:
            return None
        return _entries_of(source)[bounds[0] : bounds[1] : bounds[2]]

    def _imported_changed(self, symbol: ValueSymbol) -> bool:
        """가져온 라우터를 이 모듈이나 제3 모듈이 바꾸는지 본다.

        Args:
            symbol: 라우터 변수.

        Returns:
            바꾸면 True.
        """
        changed = (symbol.path, symbol.name) in self._changed_imported_routers
        return changed or self.reader.changed_elsewhere(symbol, self.path)

    def _imported_router(self, node: ast.expr) -> tuple[ValueSymbol, RouterState] | None:
        """import가 끝난 모듈의 라우터를 읽되 공유 상태를 소비 모듈에서 변경하지 않는다."""
        symbol = self.reader.symbols.resolve_expr(self.path, node)
        if not isinstance(symbol, ValueSymbol) or symbol.path == self.path or not self.reader.symbols.proven(symbol):
            return None
        namespace = self.reader.namespace(symbol.path)
        value = namespace.get(symbol.name) if namespace is not None else None
        return (symbol, value) if isinstance(value, RouterState) else None

    def _router_entries(self, router: RouterState, node: ast.expr, conditional: bool, own: bool = False) -> list[Entry]:
        """라우터의 `urls`를 읽는다. 처음 읽을 때의 등록·속성으로 만든 패턴을 기억하고 `register` 전까지 그대로 낸다.

        DRF `BaseRouter.urls`는 `_urls`가 없을 때만 `get_urls()`를 부르고 `register`만 `_urls`를 지운다. 그래서
        `first = r.urls` 뒤의 `r.trailing_slash = ""`는 다음 `r.urls`에 보이지 않는다(런타임은 여전히 `/x/`).

        Args:
            router: 라우터 상태.
            node: `router.urls` 식.
            conditional: 조건문 안인지.
            own: 이 모듈이 만든 라우터인지(다른 모듈의 라우터 상태에는 기억을 쓰지 않는다. 가져온 뒤에는 정의 모듈의
                상태가 더 바뀌지 않으므로 결과는 같다).

        Returns:
            패턴 목록.
        """
        if router.conditional:
            return [self._opaque("{count} Django REST framework routers have conditional state", node, True)]
        if router.unknown:
            reason = "{count} Django REST framework routers are changed by statements that are not modeled"
            return [self._opaque(reason, node, conditional)]
        entries = self._router_cache(router, node, conditional) if own else self._foreign_cache(router, node)
        if entries is None:  # pragma: no cover - 위에서 거른 상태다
            entries = list(self._built_router(router, node))
        return _mark_conditional(entries) if conditional else _entries_of(entries)

    def _router_cache(self, router: RouterState, node: ast.expr, conditional: bool) -> list[object] | None:
        """이 모듈 라우터가 기억한 `urls` 목록 객체를 돌려준다. 처음 읽으면 지금의 등록·속성으로 만든다.

        조건문 안의 첫 읽기도 목록을 만든다(조건이 참이면 그때 만들어지고, 거짓이면 다음 읽기가 같은 내용으로 만든다).
        다만 기억했는지 모르므로 `read_conditionally`를 세워 두고, 그 뒤의 속성 대입은 라우터를 모르는 상태로 바꾼다.
        무조건 읽기가 한 번 있으면 기억은 확정이다.

        Args:
            router: 라우터 상태.
            node: `router.urls` 식.
            conditional: 조건부 읽기인지.

        Returns:
            목록 객체, 라우터 상태가 조건부이거나 모르면 None.
        """
        if router.conditional or router.unknown:
            return None
        if router.cached is None:
            router.cached = list(self._built_router(router, node))
            router.read_conditionally = conditional
        elif not conditional:
            router.read_conditionally = False
        return router.cached

    def _foreign_cache(self, router: RouterState, node: ast.expr) -> list[object] | None:
        """다른 모듈 라우터의 `urls` 목록을 이 모듈 안에서 하나의 객체로 돌려준다.

        정의 모듈의 상태에는 쓰지 않는다. 이 모듈 안의 `first = api.router.urls; first.clear()`가 다음 읽기에 보이도록
        모듈마다 목록 하나를 둔다.

        Args:
            router: 라우터 상태.
            node: `router.urls` 식.

        Returns:
            목록 객체, 라우터 상태가 조건부이거나 모르면 None.
        """
        if router.conditional or router.unknown:
            return None
        known = self._foreign.get(id(router))
        if known is None:
            source = router.cached if router.cached is not None else self._built_router(router, node)
            known = self._foreign[id(router)] = list(source)
        return known

    def _built_router(self, router: RouterState, node: ast.expr) -> list[Entry]:
        """라우터의 지금 등록·속성으로 패턴을 만든다(`get_urls()`).

        Args:
            router: 라우터 상태.
            node: `router.urls` 식.

        Returns:
            패턴 목록(모델링하지 않은 옵션이면 불투명 항목 하나).
        """
        if router.kind is None or router.trailing_slash is None or router.use_regex is None:
            return [self._opaque("{count} Django REST framework routers use options that are not modeled", node, False)]
        return self.reader.router_builder.expand(router, False)

    def _imported_list(self, node: ast.expr) -> list[Entry] | None:
        """다른 모듈에서 import한 패턴 목록(`from x.urls import urlpatterns as p`, `module.urlpatterns`)을 푼다.

        Args:
            node: 이름·속성 식.

        Returns:
            패턴 목록 또는 None.
        """
        if not isinstance(node, (ast.Name, ast.Attribute)):
            return None
        symbol = self.reader.symbols.resolve_expr(self.path, node)
        if isinstance(symbol, ValueSymbol):
            namespace = self.reader.namespace(symbol.path)
            value = namespace.get(symbol.name) if namespace is not None else None
            return list(value) if isinstance(value, list) else None
        return None

    def _list_call(self, call: ast.Call, conditional: bool) -> list[Entry] | None:
        """패턴 목록을 돌려주는 알려진 함수 호출을 해석한다.

        Args:
            call: 호출 식.
            conditional: 조건문 안인지.

        Returns:
            패턴 목록, 알려진 함수가 아니면 None.
        """
        if not isinstance(call.func, (ast.Name, ast.Attribute)):
            return None
        kind = _list_function(self.reader.symbols.resolve_expr(self.path, call.func))
        if kind == "static":
            return [self._static_entry(call, conditional)]
        if kind == "staticfiles":
            return [
                self._framework("Django staticfiles serves STATIC_URL in DEBUG", call, conditional, ("GET", "HEAD"))
            ]
        if kind == "i18n":
            children: list[Entry] = []
            for argument in call.args:
                if isinstance(argument, ast.Starred):
                    children.extend(self._entries(argument.value, conditional))
                else:
                    children.append(self._entry(argument, conditional))
            return [Include(Piece("locale", None, False), tuple(children), conditional)]
        if kind == "suffix" and call.args:
            self._cloned = True
            converted = self.reader.router_builder.suffix(self._entries(call.args[0], conditional), call, self.path)
            if converted is not None:
                return converted
            return [
                self._opaque(
                    "{count} format_suffix_patterns calls use arguments that are not modeled", call, conditional
                )
            ]
        return None

    def _static_entry(self, call: ast.Call, conditional: bool) -> Entry:
        """`django.conf.urls.static.static(prefix, ...)`를 framework 제공 경로로 만든다.

        Django는 `DEBUG`이고 prefix에 host가 없을 때만 `re_path(r"^<prefix>(?P<path>.*)$", serve)`를 더한다
        (`django/conf/urls/static.py`). 설정에 따라 달라지므로 decl을 내지 않고 접두사로 상한을 둔다.

        Args:
            call: 호출 식.
            conditional: 조건문 안인지.

        Returns:
            접두사 조각과 불투명 항목을 담은 include.
        """
        prefix = self.reader.evaluator.string(self.path, call.args[0]) if call.args else None
        opaque = self._framework(
            "django.conf.urls.static serves files under a URL prefix in DEBUG", call, conditional, ()
        )
        if prefix is None or "://" in prefix or prefix.startswith("//"):
            return replace(opaque, reason="django.conf.urls.static serves files under an unresolved URL prefix")
        return Include(Piece("route", prefix.lstrip("/"), False), (opaque,), conditional)

    def _entry(self, node: ast.expr, conditional: bool) -> Entry:
        """패턴 하나를 해석한다.

        Args:
            node: 식.
            conditional: 조건문 안인지.

        Returns:
            패턴 항목.
        """
        if isinstance(node, ast.Name):
            value = self.namespace.get(node.id)
            if isinstance(value, (Endpoint, Include, Opaque)):
                return _with_conditional(value, conditional) if conditional else value
        if isinstance(node, ast.Call):
            kind = self._pattern_kind(node)
            if kind is not None:
                return self._pattern(kind, node, conditional)
        return self._opaque("{count} URL patterns could not be resolved statically", node, conditional)

    def _pattern_kind(self, call: ast.Call) -> str | None:
        """`path`·`re_path` 호출이면 종류를 돌려준다.

        Args:
            call: 호출 식.

        Returns:
            `route`·`regex` 또는 None.
        """
        if not isinstance(call.func, (ast.Name, ast.Attribute)):
            return None
        resolved = self.reader.symbols.resolve_expr(self.path, call.func)
        if is_external(resolved, "django.urls.path", "django.urls.conf.path"):
            return "route"
        if is_external(resolved, "django.urls.re_path", "django.urls.conf.re_path", "django.conf.urls.url"):
            return "regex"
        return None

    def _pattern(self, kind: str, call: ast.Call, conditional: bool) -> Entry:
        """`path(route, view)`·`re_path(regex, view)`를 해석한다.

        Args:
            kind: `route` 또는 `regex`.
            call: 호출 식.
            conditional: 조건문 안인지.

        Returns:
            endpoint 또는 include.
        """
        route_node = call.args[0] if call.args else _keyword(call, "route")
        view_node = call.args[1] if len(call.args) > 1 else _keyword(call, "view")
        text = self.reader.evaluator.string(self.path, route_node)
        location = self._location(route_node if route_node is not None else call)
        found = self._include_children(view_node, conditional) if view_node is not None else None
        if found is not None:
            children, source = found
            return Include(Piece(kind, text, False), tuple(children), conditional, source)
        return Endpoint(Piece(kind, text, True), self.path, view_node, location, conditional)

    def _include_children(self, node: ast.expr, conditional: bool) -> _Included | None:
        """뷰 인자가 include 대상이면 하위 패턴과 그 원본 목록을 함께 돌려준다.

        원본 목록은 호출마다 반환값으로 넘긴다. 해석기의 공유 필드에 적어 두면 하위 패턴을 해석하는 재귀
        (`include([path("inner/", include(children))])`)가 그 값을 덮어써 바깥 include가 안쪽 목록을 원본으로 잡는다.

        Args:
            node: 뷰 인자 식.
            conditional: 조건문 안인지.

        Returns:
            (하위 패턴 목록, 원본 목록 객체 또는 None), 뷰면 None.
        """
        if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
            resolved = self.reader.symbols.resolve_expr(self.path, node.func)
            if is_external(resolved, "django.urls.include", "django.urls.conf.include", "django.conf.urls.include"):
                target = node.args[0] if node.args else _keyword(node, "arg")
                return self._include_target(target, node, conditional)
        if isinstance(node, ast.Tuple) and len(node.elts) == 3:
            return self._listed(node.elts[0], conditional)
        if isinstance(node, ast.Attribute) and node.attr == "urls":
            return self._urls_attribute(node, conditional)
        return None

    def _listed(self, node: ast.expr, conditional: bool) -> _Included:
        """include 대상 식의 하위 패턴과, 그 식이 가리키는 살아 있는 목록 객체를 돌려준다.

        대상이 이 모듈의 목록 이름이나 라우터가 기억한 `urls`면 그 목록 객체를 기록한다(뒤의 변경을 include 자리에
        반영하려고).

        Args:
            node: include 대상 식.
            conditional: 조건문 안인지.

        Returns:
            (하위 패턴 목록, 원본 목록 객체 또는 None).
        """
        source = self._live_list(node, conditional)
        if source is not None and not any(source is included for included in self._included):
            self._included.append(source)
        return self._entries(node, conditional), source

    def _urls_attribute(self, node: ast.Attribute, conditional: bool) -> _Included:
        """`X.urls` 뷰 인자(`admin.site.urls`, DRF 라우터, 제3자 API 객체)를 해석한다.

        Args:
            node: 속성 식.
            conditional: 조건문 안인지.

        Returns:
            (하위 패턴 목록, 원본 목록 객체 또는 None).
        """
        if isinstance(node.value, ast.Name) and isinstance(self.namespace.get(node.value.id), RouterState):
            return self._listed(node, conditional)
        resolved = self.reader.symbols.resolve_expr(self.path, node)
        if is_external(resolved, "django.contrib.admin.site.urls", "django.contrib.admin.sites.site.urls"):
            reason = "the Django admin site serves routes under its URL prefix"
            return [self._framework(reason, node, conditional, ())], None
        reason = "{count} included URL modules outside the project are not scanned"
        return [self._opaque(reason, node, conditional)], None

    def _include_target(self, node: ast.expr | None, call: ast.Call, conditional: bool) -> _Included:
        """`include()`의 대상을 해석한다.

        Args:
            node: 첫 인자.
            call: include 호출(위치용).
            conditional: 조건문 안인지.

        Returns:
            (하위 패턴 목록, 원본 목록 객체 또는 None).
        """
        if isinstance(node, ast.Tuple) and len(node.elts) == 2:
            node = node.elts[0]
        if node is None:
            return [self._opaque("{count} include() calls could not be resolved statically", call, conditional)], None
        module_name = self.reader.evaluator.string(self.path, node)
        if module_name is not None:
            return self._include_module(module_name, call, conditional), None
        symbol = (
            self.reader.symbols.resolve_expr(self.path, node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        )
        if isinstance(symbol, ModuleSymbol):
            return self._module_entries(symbol.path, call, conditional), None
        if isinstance(symbol, ExternalSymbol):
            return [self._external_include(symbol.dotted, call, conditional)], None
        return self._listed(node, conditional)

    def _include_module(self, module_name: str, call: ast.Call, conditional: bool) -> list[Entry]:
        """모듈 이름 문자열 include를 해석한다.

        Args:
            module_name: 모듈 이름.
            call: include 호출.
            conditional: 조건문 안인지.

        Returns:
            하위 패턴 목록.
        """
        path = self.reader.symbols.project.resolve_module(module_name)
        if path is None:
            return [self._external_include(module_name, call, conditional)]
        return self._module_entries(path, call, conditional)

    def _module_entries(self, path: str, call: ast.Call, conditional: bool) -> list[Entry]:
        """프로젝트 모듈의 `urlpatterns`를 하위 패턴으로 가져온다.

        Args:
            path: 모듈 경로.
            call: include 호출.
            conditional: 조건문 안인지.

        Returns:
            하위 패턴 목록.
        """
        patterns = self.reader.module_patterns(path)
        if patterns is None:
            return [
                self._opaque(
                    "{count} included URL modules could not be read or define no urlpatterns", call, conditional
                )
            ]
        return _mark_conditional(list(patterns)) if conditional else list(patterns)

    def _external_include(self, module_name: str, call: ast.AST, conditional: bool) -> Entry:
        """프로젝트 밖 모듈 include를 불투명 항목으로 만든다. 알려진 프레임워크 모듈은 framework 제공 경로다.

        Args:
            module_name: 모듈 이름.
            call: 위치 노드.
            conditional: 조건문 안인지.

        Returns:
            불투명 항목.
        """
        if module_name.startswith(("django.", "rest_framework.")):
            return self._framework(
                "framework URL modules included from Django or Django REST framework serve routes under their prefix",
                call,
                conditional,
                (),
            )
        return self._opaque("{count} included URL modules outside the project are not scanned", call, conditional)

    def _opaque(self, reason: str, node: ast.AST, conditional: bool) -> Opaque:
        """`route-coverage:` 불투명 항목을 만든다.

        Args:
            reason: 문장 틀.
            node: 위치 노드.
            conditional: 조건문 안인지.

        Returns:
            불투명 항목.
        """
        return Opaque(reason, "route-coverage:", self._location(node), conditional)

    def _framework(self, reason: str, node: ast.AST, conditional: bool, methods: tuple[str, ...]) -> Opaque:
        """`framework-provided-routes:` 불투명 항목을 만든다.

        Args:
            reason: 문장.
            node: 위치 노드.
            conditional: 조건문 안인지.
            methods: 받을 수 있는 동사 상한(모르면 빈 튜플).

        Returns:
            불투명 항목.
        """
        return Opaque(reason, "framework-provided-routes:", self._location(node), conditional, methods)

    def _location(self, node: ast.AST) -> Location:
        """노드 위치를 만든다.

        Args:
            node: 구문 노드.

        Returns:
            위치.
        """
        return node_location(self.path, node, self.has_bom)


class _IncludeSwapper:
    """패턴 트리에서 바뀐 목록을 물고 있는 include의 하위 패턴을 그 목록의 지금 내용으로 바꿔 끼운다.

    항목마다 한 번만 계산한다(같은 항목을 여러 목록이 함께 쓴다).
    """

    def __init__(self, changed: set[int], ambiguous: set[int]) -> None:
        """바뀐 목록을 받는다.

        Args:
            changed: include에 넘긴 뒤 바뀐 목록 객체의 정체(`id`) 집합.
            ambiguous: include에 넘긴 뒤 그 이름을 조건문 안에서 다른 목록에 다시 묶은 목록의 정체 집합. 뒤의 변경이
                include가 문 목록에 닿았는지 모르므로 다시 싣는 항목을 조건부로 둔다.
        """
        self._changed = changed
        self._ambiguous = ambiguous
        self._done: dict[int, tuple[Include, Include]] = {}

    def swap(self, entry: object) -> object:
        """항목 하나를 바꿔 끼운다. include면 하위 항목도 따라 내려간다.

        자기 자신을 include한 목록(`late.append(path("x/", include(late)))`)은 안쪽 참조를 옛 항목으로 남겨 재귀를
        끊는다.

        Args:
            entry: 항목(목록에 든 값).

        Returns:
            바꿔 끼운 항목(바뀐 것이 없으면 받은 객체 그대로).
        """
        if not isinstance(entry, Include):
            return entry
        known = self._done.get(id(entry))
        if known is not None:
            return known[1]
        self._done[id(entry)] = (entry, entry)
        children = entry.children
        if entry.source is not None and id(entry.source) in self._changed:
            current = _entries_of(entry.source)
            children = tuple(_mark_conditional(current) if id(entry.source) in self._ambiguous else current)
        swapped = tuple(self._child(child) for child in children)
        same = len(swapped) == len(entry.children) and all(
            new is old for new, old in zip(swapped, entry.children, strict=True)
        )
        result = entry if same else replace(entry, children=swapped)
        self._done[id(entry)] = (entry, result)
        return result

    def _child(self, entry: Entry) -> Entry:
        """하위 항목 하나를 바꿔 끼운다(형을 좁힌 `swap`).

        Args:
            entry: 하위 항목.

        Returns:
            바꿔 끼운 항목.
        """
        swapped = self.swap(entry)
        assert isinstance(swapped, (Endpoint, Include, Opaque))
        return swapped


def converter_regex(symbols: SymbolTable, evaluator: Evaluator, path: str, node: ast.expr) -> str | None:
    """변환기 클래스의 `regex` 클래스 속성을 정적으로 읽는다(프로젝트 기반 클래스 포함, `class_attribute` 조회).

    Args:
        symbols: 이름 해석기.
        evaluator: 상수 평가기.
        path: 모듈 경로.
        node: 변환기 클래스 식.

    Returns:
        정규식 문자열, 읽지 못하면 None.
    """
    info = analyze_class(
        symbols, symbols.resolve_expr(path, node) if isinstance(node, (ast.Name, ast.Attribute)) else None
    )
    return None if info is None else class_regex(evaluator, info)


def class_regex(evaluator: Evaluator, info: ClassInfo) -> str | None:
    """분석한 변환기 클래스의 `regex`를 문자열로 평가한다.

    프레임워크는 만든 변환기 객체의 `regex`를 읽으므로 사슬의 프로젝트 클래스가 본문 밖에서 그 값을 바꿀 수 있으면
    (`instance_may_set`: 생성 메서드의 `self.regex = …`, 장식자, 기반 훅 등) 읽지 않는다. 사슬에 해석하지 못한 기반이
    있어도 읽지 않는다(그 기반은 프로젝트 클래스의 하위 클래스일 수 있어 C3에서 어디에 오는지 모른다).

    Args:
        evaluator: 상수 평가기.
        info: 변환기 클래스 분석 결과.

    Returns:
        정규식 문자열, 묶지 않았거나 읽지 못하면 None.
    """
    found = class_attribute(info, "regex")
    if found is None or found[1] is None or None in info.chain or instance_may_set(evaluator.symbols, info, "regex"):
        return None
    module_path, value = found
    return evaluator.string(module_path, value)


def _try_blocks(statement: ast.stmt) -> list[list[ast.stmt]] | None:
    """`try` 문장(`except*`를 쓰는 `TryStar` 포함)의 블록들을 돌려준다.

    `ast.TryStar`는 Python 3.11부터 있으므로 클래스 이름으로 판정한다(3.10의 형 검사와 실행 모두에서 안전하다).

    Args:
        statement: 문장.

    Returns:
        본문·핸들러·else·finally 블록 목록, `try` 문장이 아니면 None.
    """
    if not isinstance(statement, ast.Try) and type(statement).__name__ != "TryStar":
        return None
    handlers: list[ast.ExceptHandler] = getattr(statement, "handlers", [])
    blocks: list[list[ast.stmt]] = [getattr(statement, "body", [])]
    blocks.extend(handler.body for handler in handlers)
    blocks.extend([getattr(statement, "orelse", []), getattr(statement, "finalbody", [])])
    return blocks


def _list_function(symbol: Symbol | None) -> str | None:
    """패턴 목록을 돌려주는 알려진 함수면 종류를 돌려준다.

    Args:
        symbol: 호출 대상 해석 결과.

    Returns:
        `static`·`staticfiles`·`i18n`·`suffix` 또는 None.
    """
    if is_external(symbol, "django.conf.urls.static.static"):
        return "static"
    if is_external(symbol, "django.contrib.staticfiles.urls.staticfiles_urlpatterns"):
        return "staticfiles"
    if is_external(symbol, "django.conf.urls.i18n.i18n_patterns"):
        return "i18n"
    if is_external(symbol, "rest_framework.urlpatterns.format_suffix_patterns"):
        return "suffix"
    return None


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    """호출의 키워드 인자 값을 찾는다.

    Args:
        call: 호출 식.
        name: 키워드 이름.

    Returns:
        값 식 또는 None.
    """
    return next((keyword.value for keyword in call.keywords if keyword.arg == name), None)


def _entries_of(items: list[object]) -> list[Entry]:
    """이름 공간 목록의 항목을 패턴 항목 목록으로 복사한다(형을 좁힌 사본).

    Args:
        items: 목록 객체.

    Returns:
        같은 항목 객체를 담은 새 목록.
    """
    return [item for item in items if isinstance(item, (Endpoint, Include, Opaque))]


def _repeated(item: object) -> object:
    """`urlpatterns *= n`이 되풀이해 담는 항목의 사본을 만든다(패턴 항목이 아니면 그대로 둔다).

    내용이 같은 다른 객체다. 목록의 자리마다 객체가 달라야 정체로 항목을 세는 판정이 되풀이한 횟수를 지킨다. 자리의
    정체는 목록을 바꾸는 연산(`pop()`·`del`·조각)에만 쓰고, 펼 때는 내용이 같은 항목을 한 번만 낸다
    (`extract._EntryKeys`).

    Args:
        item: 목록에 든 값.

    Returns:
        사본.
    """
    return replace(item) if isinstance(item, (Endpoint, Include, Opaque)) else item


def _conditional_item(item: object) -> object:
    """목록 항목 하나를 조건부로 표시한다(패턴 항목이 아니면 그대로 둔다).

    Args:
        item: 목록에 든 값.

    Returns:
        조건부로 표시한 사본.
    """
    return _with_conditional(item, True) if isinstance(item, (Endpoint, Include, Opaque)) else item


def _concatenates(value: ast.expr, name: str) -> bool:
    """식이 `name`을 피연산자로 둔 `+` 이어 붙이기(`name + […]`, `[…] + name`)인지 본다.

    Args:
        value: 대입 오른쪽 식.
        name: 목록 이름.

    Returns:
        그렇다면 True.
    """
    if not (isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add)):
        return False
    pending: list[ast.expr] = [value]
    while pending:
        node = pending.pop()
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            pending.extend((node.left, node.right))
        elif isinstance(node, ast.Name) and node.id == name:
            return True
    return False


def _passed_objects(argument: ast.expr) -> list[ast.Name | ast.Attribute]:
    """호출 인자 식이 객체 그대로 넘길 수 있는 이름·`<x>.urls` 속성 식을 모은다.

    `helper(urlpatterns)`·`reset(r.urls)`뿐 아니라 `reset(*lists)`, `reset(r.urls or [])`,
    `reset(a if c else b)`, `reset(x := urlpatterns)`도 같은 객체를 넘긴다. 복사하는 식(`list(p)`, `[*p]`)은 새
    객체라 넣지 않는다.

    Args:
        argument: 인자 식.

    Returns:
        이름·속성 식 목록.
    """
    found: list[ast.Name | ast.Attribute] = []
    pending: list[ast.expr] = [argument]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Name) or (isinstance(current, ast.Attribute) and current.attr == "urls"):
            found.append(current)
        elif isinstance(current, (ast.Starred, ast.NamedExpr)):
            pending.append(current.value)
        elif isinstance(current, ast.BoolOp):
            pending.extend(current.values)
        elif isinstance(current, ast.IfExp):
            pending.extend([current.body, current.orelse])
    return found


def _evaluated_nodes(node: ast.expr, truth: Callable[[ast.expr], bool | None]) -> list[tuple[ast.AST, bool]]:
    """식을 실행할 때 평가되는 하위 노드를 (노드, 반드시 평가되는지)로 모은다.

    조건식의 가지, 단락 평가의 둘째 이후 피연산자, 연쇄 비교의 셋째 이후 피연산자(`0 > 1 > len(r.urls)`는 앞 비교가
    거짓이면 `len(r.urls)`를 평가하지 않는다), 내포식의 첫 iterable 밖 부분은 평가되는지 모른다. 앞 피연산자가 정적으로
    판정되면(`DEBUG = False` 뒤의 `DEBUG and inspect_urls(r.urls)`) 평가되지 않는 쪽은 아예 넣지 않는다.

    람다 본문은 정의할 때 평가되지 않는다(기본값만 평가된다). 식 자체가 람다면(`lazy = lambda: …`) 본문을 넣지
    않는다. 그 이름을 부르는 자리에서 따로 본다(`_functions_named`). 다른 식 안에 든 람다
    (`sorted(xs, key=lambda x: len(r.urls))`)는 받은 쪽이 부를 수 있으므로 본문을 평가되는지 모르는 자리로 넣는다.

    Args:
        node: 식.
        truth: 피연산자가 정적으로 참·거짓인지 알려 주는 함수(모르면 None).

    Returns:
        (노드, 반드시 평가되면 True) 목록.
    """
    found: list[tuple[ast.AST, bool]] = []
    pending: list[tuple[ast.AST, bool]] = [(node, True)]
    while pending:
        current, certain = pending.pop()
        found.append((current, certain))
        if isinstance(current, ast.Lambda):
            defaults = [*current.args.defaults, *(item for item in current.args.kw_defaults if item is not None)]
            pending.extend((item, certain) for item in defaults)
            if current is not node:
                pending.append((current.body, False))
        elif isinstance(current, ast.IfExp):
            verdict = truth(current.test)
            pending.append((current.test, certain))
            if verdict is not False:
                pending.append((current.body, certain and verdict is True))
            if verdict is not True:
                pending.append((current.orelse, certain and verdict is False))
        elif isinstance(current, ast.BoolOp):
            pending.extend(_short_circuit(current, certain, truth))
        elif isinstance(current, ast.Compare):
            pending.extend([(current.left, certain), (current.comparators[0], certain)])
            pending.extend((item, False) for item in current.comparators[1:])
        elif isinstance(current, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            first = current.generators[0].iter
            pending.append((first, certain))
            pending.extend(
                (item, False)
                for child in ast.iter_child_nodes(current)
                for item in ([child] if not isinstance(child, ast.comprehension) else ast.iter_child_nodes(child))
                if item is not first
            )
        else:
            pending.extend((child, certain) for child in ast.iter_child_nodes(current))
    return found


def _short_circuit(
    node: ast.BoolOp, certain: bool, truth: Callable[[ast.expr], bool | None]
) -> list[tuple[ast.AST, bool]]:
    """`and`·`or`의 피연산자 가운데 평가될 수 있는 것을 (노드, 반드시 평가되는지)로 돌려준다.

    첫 피연산자는 언제나 평가된다. 앞 피연산자가 단락을 정적으로 확정하면(`False and …`, `True or …`) 뒤는 평가되지
    않고, 정적으로 통과하면(`True and …`) 다음 피연산자도 같은 확실성으로 평가된다. 모르면 뒤는 평가되는지 모른다.

    Args:
        node: 불 연산 식.
        certain: 이 식이 반드시 평가되는지.
        truth: 피연산자가 정적으로 참·거짓인지 알려 주는 함수(모르면 None).

    Returns:
        (피연산자, 반드시 평가되면 True) 목록.
    """
    reached: list[tuple[ast.AST, bool]] = []
    stops_on = isinstance(node.op, ast.Or)
    for operand in node.values:
        reached.append((operand, certain))
        verdict = truth(operand)
        if verdict is stops_on:
            break
        if verdict is None:
            certain = False
    return reached


def _alias_edges(tree: ast.Module) -> dict[str, list[str]]:
    """모듈에서 값을 이름에 담는 자리를 모아, 값 식의 이름 → 그 값을 받을 수 있는 이름 목록으로 돌려준다.

    대입·주석 대입·누적 대입·바다코끼리(`probe = lazy`, `fns = [lazy]`, `holder.cb = lazy`), 반복 변수
    (`for f in fns`, 컴프리헨션), `with … as`, 메서드 호출의 수신자(`fns.append(lazy)`,
    `table.setdefault("k", lazy)`)를 본다. 받는 쪽은 대상 식에 나오는 이름과 속성 이름이다(`holder.cb`는 `holder`와
    `cb`). 함수를 값으로 옮기는 길을 넓게 잡는 판정이다(실제로 옮기는지는 따지지 않는다). 길이가 같은 튜플·목록
    풀기(`a, b = b, a`)는 자리끼리만 잇는다(`_paired`). 모든 쌍을 이으면 이름 N개의 재배치 하나가 간선 N²개가 된다.

    Args:
        tree: 모듈 AST.

    Returns:
        값 식의 이름 → 받는 이름 목록(정렬).
    """
    edges: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        targets: list[ast.expr] = []
        values: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets, values = list(node.targets), [node.value]
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
            targets, values = [node.target], [node.value]
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            targets, values = [node.target], [node.iter]
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            targets, values = [node.optional_vars], [node.context_expr]
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            targets = [node.func.value]
            values = [*node.args, *(keyword.value for keyword in node.keywords)]
        for left, right in [pair for target in targets for value in values for pair in _paired(target, value)]:
            bound = _target_names([left])
            for item in ast.walk(right) if bound else ():
                if isinstance(item, ast.Name):
                    edges.setdefault(item.id, set()).update(bound)
    return {name: sorted(bound) for name, bound in edges.items()}


def _paired(target: ast.expr, value: ast.expr) -> list[tuple[ast.expr, ast.expr]]:
    """대입 대상과 값을 짝짓는다. 길이가 같은 튜플·목록 풀기는 자리끼리 나눈다(`a, b = b, a`는 `a ← b`, `b ← a`).

    별표가 끼었거나 길이가 다르거나 값이 튜플·목록 리터럴이 아니면 어느 자리로 가는지 모르므로 통째로 짝짓는다.

    Args:
        target: 대상 식.
        value: 값 식.

    Returns:
        (대상 식, 값 식) 목록.
    """
    pairs: list[tuple[ast.expr, ast.expr]] = []
    pending = [(target, value)]
    while pending:
        left, right = pending.pop()
        split = (
            isinstance(left, (ast.Tuple, ast.List))
            and isinstance(right, (ast.Tuple, ast.List))
            and len(left.elts) == len(right.elts)
            and not any(isinstance(item, ast.Starred) for item in (*left.elts, *right.elts))
        )
        if split and isinstance(left, (ast.Tuple, ast.List)) and isinstance(right, (ast.Tuple, ast.List)):
            pending.extend(zip(left.elts, right.elts, strict=True))
        else:
            pairs.append((left, right))
    return pairs


def _spread_aliases(functions: dict[str, list[_Function]], edges: dict[str, list[str]]) -> None:
    """함수를 담을 수 있는 이름마다 그 함수 정의를 더한다.

    함수마다 지금 붙은 이름에서 출발해 간선을 따라 닿는 이름을 한 번씩만 찾는다(너비 우선, 방문한 이름은 집합으로
    거른다). 일은 함수 수 × (이름 수 + 간선 수)에 비례한다.

    Args:
        functions: 이름 → 함수 정의 목록(제자리에서 늘린다).
        edges: 값 식의 이름 → 받는 이름 목록(`_alias_edges`).
    """
    holders: dict[int, tuple[_Function, list[str]]] = {}
    for name, items in functions.items():
        for function in items:
            holders.setdefault(id(function), (function, []))[1].append(name)
    for function, names in holders.values():
        reached = set(names)
        pending = deque(names)
        while pending:
            for bound in edges.get(pending.popleft(), ()):
                if bound not in reached:
                    reached.add(bound)
                    pending.append(bound)
                    functions.setdefault(bound, []).append(function)


def _named_lambdas(node: ast.AST) -> list[tuple[str, ast.Lambda]]:
    """문장·식이 람다를 바로 대입하면 그 람다를 부를 수 있는 이름마다 (이름, 람다)를 돌려준다.

    `lazy = lambda: …`, `lazy: F = lambda: …`, `(lazy := lambda: …)`의 `lazy`, `holder.cb = lambda: …`의 `holder`와
    `cb`, `table["k"] = lambda: …`의 `table`이다. 이렇게 바로 대입한 람다의 본문은 정의할 때 보지 않으므로
    (`_evaluated_nodes`) 대상이 이름이 아니어도 빠뜨리지 않는다.

    Args:
        node: AST 노드.

    Returns:
        (이름, 람다) 목록(그런 대입이 아니면 빈 목록).
    """
    if not isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)):
        return []
    if not isinstance(node.value, ast.Lambda):
        return []
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return [(name, node.value) for name in sorted(_target_names(targets))]


def _target_names(targets: list[ast.expr]) -> set[str]:
    """대입 대상 식에 나오는 이름과 속성 이름을 모은다(`holder.cb`는 `holder`와 `cb`, `fns[0]`은 `fns`).

    Args:
        targets: 대상 식 목록.

    Returns:
        이름 집합.
    """
    names: set[str] = set()
    for target in targets:
        for item in ast.walk(target):
            if isinstance(item, ast.Name):
                names.add(item.id)
            elif isinstance(item, ast.Attribute):
                names.add(item.attr)
    return names


def _mark_conditional(entries: list[Entry] | list[object]) -> list[Entry]:
    """항목들을 조건부로 표시한다.

    Args:
        entries: 항목 목록.

    Returns:
        조건부로 표시한 목록.
    """
    return [_with_conditional(entry, True) for entry in entries if isinstance(entry, (Endpoint, Include, Opaque))]


def _with_conditional(entry: Entry, conditional: bool) -> Entry:
    """항목의 조건부 표시를 바꾼 사본을 만든다.

    Args:
        entry: 항목.
        conditional: 조건부 여부.

    Returns:
        사본.
    """
    return replace(entry, conditional=entry.conditional or conditional)
