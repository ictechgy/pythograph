"""`routes --role client`: 프로젝트의 HTTP 요청 호출을 route-call로 추출한다.

순서: 선언 색인(그래프와 같은 id) → 정의마다 자기 범위의 호출식 → (1) 선언된 래퍼 호출, (2) 알려진 라이브러리의
요청 함수·클라이언트 메서드, (3) 모델링하지 않은 요청 API·타입 모르는 수신자의 URL 리터럴 호출(한계로 센다).
`symbol.usr`는 호출을 감싸는 선언(함수·메서드·클래스 본문·모듈)의 pythograph id라 `pythograph graph`·`reach`·
`impact`의 정점과 같다.
"""

from __future__ import annotations

import ast
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from pythograph.exchange.methods import HTTP_METHODS
from pythograph.graph.index import Definition, DefinitionIndex, body_statements
from pythograph.graph.scope import Resolver
from pythograph.graph.values import (
    ClassValue,
    ExternalValue,
    FunctionValue,
    InstanceValue,
    MethodValue,
    UnknownValue,
)
from pythograph.graph.values import (
    Value as ResolvedValue,
)
from pythograph.routes.client.compose import (
    DYNAMIC_URL,
    UNKNOWN_BASE,
    ComposedUrl,
    Joined,
    Literal,
    Part,
    PathResult,
    Value,
    compose_path,
    finish,
    join_path,
    merge_literals,
    split_url,
    with_prefix,
)
from pythograph.routes.client.libraries import (
    CLIENT_CLASSES,
    CLIENT_METHODS,
    MODULE_FUNCTIONS,
    REMOVES_DOTS,
    UNMODELED_CLIENT_METHODS,
    UPPERCASES_METHOD,
    ClientKind,
    ClientTracker,
    is_unmodeled_call,
    module_client,
)
from pythograph.routes.client.model import ClientExtraction, RouteCall
from pythograph.routes.client.parts import PartBuilder, collect_attribute_writes, own_nodes
from pythograph.routes.client.wrappers import (
    CallArgument,
    MethodToken,
    WrapperDecl,
    bind_method,
    find_argument,
)
from pythograph.routes.django.urlconf import node_location
from pythograph.routes.versions import declared_minimum
from pythograph.source.cancel import raise_if_cancelled
from pythograph.source.project import (
    Project,
    ReadFailure,
    is_test_path,
    skipped_directories_reason,
    skipped_roots_reason,
)
from pythograph.source.symbols import SymbolTable

#: 호출 측 커버리지 접두사다.
COVERAGE = "route-call-coverage:"


@dataclass(frozen=True)
class ClientOptions:
    """클라이언트 추출 옵션.

    Attributes:
        include_tests: 테스트 소스도 스캔할지.
        wrappers: `language: "python"` 래퍼 선언.
    """

    include_tests: bool
    wrappers: tuple[WrapperDecl, ...] = ()


@dataclass
class _Counters:
    """한계 문구용 계수."""

    unmodeled: Counter[str] = field(default_factory=Counter)
    untyped_receivers: int = 0
    ambiguous: int = 0
    sinks: set[str] = field(default_factory=set)
    wrapper_calls: Counter[int] = field(default_factory=Counter)
    requests_built: dict[int, bool] = field(default_factory=dict)
    rebound: int = 0
    mutated_requests: int = 0


#: `urlopen`에 넘기기 전에 불러도 URL·동사를 바꾸지 않는 `urllib.request.Request` 메서드다.
_REQUEST_READ_METHODS = frozenset(
    {
        "add_header",
        "add_unredirected_header",
        "has_header",
        "get_header",
        "header_items",
        "remove_header",
        "get_full_url",
        "get_method",
    }
)

#: 대입하면 요청 동사가 바뀌는 `Request` 속성이다(`get_method`는 `method`·`data`를 읽는다).
_REQUEST_METHOD_ATTRIBUTES = frozenset({"method", "data", "get_method"})

#: 대입해도 URL·동사와 무관한 `Request` 속성이다.
_REQUEST_NEUTRAL_ATTRIBUTES = frozenset({"headers", "unredirected_hdrs", "timeout", "unverifiable", "origin_req_host"})

#: `Request` 객체를 받아 그대로 보내는 urllib 호출의 점 경로다. 호출 식의 철자가 아니라 풀린 대상으로 비교한다.
_REQUEST_SENDERS = frozenset({"urllib.request.urlopen", "urllib.request.OpenerDirector.open"})

#: 돌려준 객체의 `.open(req)`가 urllib 전송인 생성 호출이다(`OpenerDirector`).
_OPENER_MAKERS = frozenset({"urllib.request.build_opener", "urllib.request.OpenerDirector"})


@dataclass(frozen=True)
class _BuiltRequest:
    """`urlopen`에 넘긴 `urllib.request.Request` 객체의 생성 호출과 그 뒤의 변경 판정.

    Attributes:
        call: `Request(...)` 생성 호출식.
        scope: 생성 호출식이 있는 범위. 인자 식은 `urlopen`을 부른 범위가 아니라 이 범위에서 푼다.
        url_known: 생성 뒤 URL이 바뀌지 않는다고 증명했는지.
        method_known: 생성 뒤 동사가 바뀌지 않는다고 증명했는지.
        data_kept: 같은 객체를 `data`와 함께 보내는 호출이 없는지. `OpenerDirector.open(req, data)`는 `data`가 None이
            아니면 `req.data = data`를 쓰므로, 그런 호출이 하나라도 있으면 `data` 없이 보내는 호출의 동사를 모른다.
    """

    call: ast.Call
    scope: Definition
    url_known: bool = True
    method_known: bool = True
    data_kept: bool = True


def extract_client_calls(project: Project, options: ClientOptions) -> ClientExtraction:
    """프로젝트의 HTTP 요청 호출을 추출한다.

    Args:
        project: 분석 대상 프로젝트.
        options: 옵션.

    Returns:
        추출 결과.
    """
    symbols = SymbolTable(project)
    index = DefinitionIndex(project, symbols, options.include_tests)
    resolver = Resolver(index, symbols)
    writes = collect_attribute_writes(resolver)
    builder = PartBuilder(resolver, writes)
    rewritten = "base_url" in writes.untyped or any(name == "base_url" for _, name in writes.typed)
    tracker = ClientTracker(resolver, builder, rewritten, declared_minimum(project, "aiohttp"))
    scanner = _Scanner(resolver, builder, tracker, options.wrappers)
    for definition in sorted(index.definitions.values(), key=lambda item: item.id):
        raise_if_cancelled()  # 정의마다 Ctrl+C로 멈출 수 있는 자리(`source.cancel`).
        scanner.scan(definition)
    scanner.report(index)
    _project_gaps(project, scanner.extraction)
    return scanner.extraction


class _Scanner:
    """정의마다 호출식을 판정해 사실과 계수를 모은다."""

    def __init__(
        self, resolver: Resolver, builder: PartBuilder, tracker: ClientTracker, wrappers: tuple[WrapperDecl, ...]
    ) -> None:
        """스캐너를 만든다.

        Args:
            resolver: 정적 값 해석기.
            builder: URL 조각 도우미.
            tracker: 클라이언트 객체 추적기.
            wrappers: 파이썬 래퍼 선언.
        """
        self.resolver = resolver
        self.builder = builder
        self.tracker = tracker
        self.wrappers = wrappers
        self.wrappers_by_id: dict[str, list[WrapperDecl]] = {}
        for wrapper in wrappers:
            # 대상이 선언한 모양(클래스의 메서드·모듈 함수)이 아닌 선언은 적용하지 않고 `http-wrapper-unresolved:`로
            # 낸다.
            if _wrapper_exists(resolver.index, wrapper):
                self.wrappers_by_id.setdefault(wrapper.target_id, []).append(wrapper)
        self.extraction = ClientExtraction()
        self.counters = _Counters()
        self.scope: Definition | None = None

    def scan(self, definition: Definition) -> None:
        """정의 하나의 자기 범위 호출식을 판정한다.

        Args:
            definition: 정의(모듈·클래스·함수).
        """
        self.scope = definition
        for node in own_nodes(definition):
            if isinstance(node, ast.Call):
                self._call(definition, node)

    def _call(self, scope: Definition, call: ast.Call) -> None:
        """호출식 하나를 판정한다.

        Args:
            scope: 범위.
            call: 호출식.
        """
        if self._wrapper_call(scope, call) or self._rebound_call(scope, call):
            return
        callee = self.resolver.value(scope, call.func)
        if isinstance(callee, ExternalValue):
            self._external_call(scope, call, callee.dotted)
        elif isinstance(call.func, ast.Attribute) and not isinstance(callee, (FunctionValue, MethodValue)):
            self._method_call(scope, call, call.func)

    def _rebound_call(self, scope: Definition, call: ast.Call) -> bool:
        """피호출 식의 뿌리 이름이 여러 대상으로 묶였고 그중 HTTP 요청 함수·선언된 래퍼가 있으면 여기서 판정한다.

        `from requests import get as go` 뒤 `from requests import post as go`(조건부 import 포함)의 `go(url)`은 사용
        지점에서 어느 함수인지 증명하지 못한다. 이름 해석기가 고른 하나로 동사를 확정하지 않는다:

        - 후보가 모두 같은 라이브러리의 URL이 첫 인자인 요청 함수면 사실을 내되 동사가 갈리면 `methodDynamic`이다.
        - 그 밖에는(래퍼와 다른 함수, 요청 함수와 모르는 값이 섞임) 사실을 내지 않고 `route-call-coverage:`로 센다.

        Args:
            scope: 범위.
            call: 호출식.

        Returns:
            여기서 판정을 끝냈으면 True, 다시 묶인 이름이 아니거나 HTTP와 무관하면 False.
        """
        candidates = self.resolver.callee_candidates(scope, call.func)
        if candidates is None:
            return False
        reached_values: list[ResolvedValue] = list(candidates)
        # `import urllib.parse` 뒤 `import urllib.request`처럼 묶음은 여럿이어도 닿는 대상이 같으면 다시 묶인 것이
        # 아니다.
        if all(value == reached_values[0] for value in reached_values[1:]):
            return False
        targets = [self._http_target(value) for value in reached_values]
        if not any(target is not None for target in targets):
            return False
        functions = [target for target in targets if isinstance(target, tuple)]
        verbs = {verb for _, verb in functions}
        if len(functions) == len(targets) and len({library for library, _ in functions}) == 1 and None not in verbs:
            verb = verbs.pop() if len(verbs) == 1 else None
            self._request(scope, call, module_client(functions[0][0]), verb, dynamic_method=verb is None)
            return True
        self.counters.rebound += 1
        return True

    def _http_target(self, value: ResolvedValue) -> object:
        """값이 HTTP 요청 대상인지 분류한다(`_rebound_call`의 후보 판정).

        Args:
            value: 후보 값.

        Returns:
            모듈 요청 함수면 (라이브러리, 고정 동사 또는 None), 그 밖의 요청 API·클라이언트 생성자·선언된 래퍼면
            `"http"`, 무관하면 None.
        """
        if isinstance(value, ExternalValue):
            dotted = value.dotted
            if dotted in MODULE_FUNCTIONS:
                return MODULE_FUNCTIONS[dotted]
            known = dotted in CLIENT_CLASSES or dotted in ("urllib.request.urlopen", "urllib.request.Request")
            return "http" if known or is_unmodeled_call(dotted) else None
        if isinstance(value, FunctionValue):
            return "http" if value.definition.id in self.wrappers_by_id else None
        if isinstance(value, MethodValue):
            return "http" if value.member.id in self.wrappers_by_id else None
        if isinstance(value, ClassValue):
            return "http" if f"{value.definition.id}.__init__" in self.wrappers_by_id else None
        return None

    def _external_call(self, scope: Definition, call: ast.Call, dotted: str) -> None:
        """외부 이름으로 푼 호출을 판정한다.

        Args:
            scope: 범위.
            call: 호출식.
            dotted: 외부 점 경로.
        """
        if dotted in MODULE_FUNCTIONS:
            library, verb = MODULE_FUNCTIONS[dotted]
            self._request(scope, call, module_client(library), verb)
        elif dotted == "urllib.request.urlopen":
            self._urlopen(scope, call)
        elif dotted == "urllib.request.Request":
            self.counters.requests_built.setdefault(id(call), False)
        elif dotted.startswith("external.") and isinstance(call.func, ast.Attribute):
            self._inherited_client_method(scope, call, call.func)
        elif is_unmodeled_call(dotted):
            self.counters.unmodeled[dotted.split(".")[0]] += 1

    def _inherited_client_method(self, scope: Definition, call: ast.Call, func: ast.Attribute) -> None:
        """프로젝트 하위 클래스가 물려받은 클라이언트 메서드 호출(`class Api(httpx.Client)`)을 판정한다.

        수신자 클래스 MRO의 첫 외부 기반이 클라이언트 클래스일 때만이다. base는 하위 클래스의 `__init__`이 정할 수
        있어 모른다고 본다.

        Args:
            scope: 범위.
            call: 호출식.
            func: 피호출 속성 식.
        """
        receiver = self.resolver.value(scope, func.value)
        if not isinstance(receiver, (ClassValue, InstanceValue)):
            return
        externals = [entry for entry in self.resolver.linearizer.mro(receiver.definition) if entry.kind == "external"]
        library = CLIENT_CLASSES.get(externals[0].key) if externals else None
        name = func.attr
        if library is None:
            return
        if name in UNMODELED_CLIENT_METHODS:
            self.counters.unmodeled[library] += 1
        elif name in CLIENT_METHODS and (name != "stream" or library == "httpx"):
            kind = self.tracker.kind(library, None if library == "requests" else UNKNOWN_BASE)
            self._request(scope, call, kind, CLIENT_METHODS[name])

    def _method_call(self, scope: Definition, call: ast.Call, func: ast.Attribute) -> None:
        """수신자 객체의 메서드 호출을 판정한다.

        Args:
            scope: 범위.
            call: 호출식.
            func: 피호출 속성 식.
        """
        name = func.attr
        if name not in CLIENT_METHODS and name not in UNMODELED_CLIENT_METHODS:
            return
        kind = self.tracker.client_of(scope, func.value)
        if kind is None:
            if (
                name in CLIENT_METHODS
                and not self._unmodeled_receiver(scope, func.value)
                and self._looks_like_url_call(scope, call, CLIENT_METHODS[name])
            ):
                self.counters.untyped_receivers += 1
            return
        if name in UNMODELED_CLIENT_METHODS:
            self.counters.unmodeled[kind.library] += 1
        elif name != "stream" or kind.library == "httpx":
            self._request(scope, call, kind, CLIENT_METHODS[name])

    def _unmodeled_receiver(self, scope: Definition, expr: ast.expr) -> bool:
        """수신자가 모델링하지 않는 요청 API가 만든 객체(`urllib3.PoolManager()`)인지 본다(이중 계수 방지).

        Args:
            scope: 범위.
            expr: 수신자 식.

        Returns:
            그런 객체면 True.
        """
        found = self._single_call(scope, expr)
        if found is None:
            return False
        callee = self.resolver.value(found[1], found[0].func)
        return isinstance(callee, ExternalValue) and is_unmodeled_call(callee.dotted)

    def _looks_like_url_call(self, scope: Definition, call: ast.Call, verb: str | None) -> bool:
        """타입 모르는 수신자의 호출이 URL 리터럴을 넘기는지 본다(한계 계수용).

        Args:
            scope: 범위.
            call: 호출식.
            verb: 고정 동사(None이면 URL은 두 번째 인자).

        Returns:
            첫 조각이 `/`·`http://`·`https://`로 시작하는 리터럴이면 True.
        """
        expr = _argument(call, 0 if verb else 1, "url")
        if expr is None:
            return False
        parts = self.builder.parts(scope, expr)
        head = parts[0] if parts else None
        return isinstance(head, Literal) and head.text.startswith(("/", "http://", "https://"))

    def _request(
        self, scope: Definition, call: ast.Call, kind: ClientKind, verb: str | None, dynamic_method: bool = False
    ) -> None:
        """라이브러리 요청 호출 하나를 사실로 만든다.

        Args:
            scope: 범위.
            call: 호출식.
            kind: 클라이언트 판정.
            verb: 고정 동사(None이면 첫 인자가 동사).
            dynamic_method: 고정 동사 함수지만 어느 동사인지 증명하지 못했는지(URL은 첫 인자, `methodDynamic`).
        """
        url_expr = _argument(call, 0 if verb or dynamic_method else 1, "url")
        if dynamic_method:
            method = None
        else:
            method = verb if verb is not None else self._method_value(scope, _argument(call, 0, "method"), kind.library)
        parts = self.builder.parts(scope, url_expr) if url_expr is not None else (Value(),)
        url = self._url(scope, url_expr, parts, kind) if url_expr is not None else DYNAMIC_URL
        self._emit(scope, call, method, url, parts)

    def _method_value(self, scope: Definition, expr: ast.expr | None, library: str) -> str | None:
        """동사 인자 값을 정한다. 라이브러리가 대문자로 바꾸면 바꾼 값이 계약 동사일 때만 동사다.

        Args:
            scope: 범위.
            expr: 동사 인자 식.
            library: 라이브러리 이름.

        Returns:
            동사 또는 None.
        """
        text = self.builder.string(scope, expr) if expr is not None else None
        if text is None:
            return None
        verb = text.upper() if UPPERCASES_METHOD[library] else text
        return verb if verb in HTTP_METHODS else None

    def _url(self, scope: Definition, expr: ast.expr, parts: tuple[Part, ...], kind: ClientKind) -> ComposedUrl:
        """URL 식을 사실 필드로 만든다. `urllib.parse.urljoin(base, path)`는 결합 결과를 주장하지 않는다(`urljoin_url`).

        Args:
            scope: 범위.
            expr: URL 식.
            parts: URL 식의 조각.
            kind: 클라이언트 판정.

        Returns:
            경로 필드.
        """
        joined = self._urljoin(scope, expr)
        if joined is not None:
            return joined
        return url_from_parts(kind, parts)

    def _urljoin(self, scope: Definition, expr: ast.expr) -> ComposedUrl | None:
        """`urljoin(base, path)` 식(또는 한 번 묶인 지역 이름)이면 경로 인자만으로 사실 필드를 만든다.

        Args:
            scope: 범위.
            expr: URL 식.

        Returns:
            경로 필드, urljoin이 아니면 None.
        """
        found = self._single_call(scope, expr)
        if found is None or len(found[0].args) != 2 or found[0].keywords:
            return None
        call, owner = found
        if any(isinstance(argument, ast.Starred) for argument in call.args):
            return None
        callee = self.resolver.value(owner, call.func)
        if not (isinstance(callee, ExternalValue) and callee.dotted in ("urllib.parse.urljoin", "urlparse.urljoin")):
            return None
        return urljoin_url(self.builder.parts(owner, call.args[1]))

    def _single_call(self, scope: Definition, expr: ast.expr) -> tuple[ast.Call, Definition] | None:
        """식이 호출식이거나 호출식에 한 번 묶인 지역 이름이면 그 호출식과 호출식이 있는 범위를 돌려준다.

        이름으로 닿은 호출식의 인자는 이름을 쓴 범위가 아니라 대입한 범위에서 평가된다(바깥 함수가 만든 객체를 안쪽
        함수가 쓰면 두 범위의 지역 이름이 다르다). 람다 매개변수·컴프리헨션 변수는 바깥 묶음이 아니다.

        Args:
            scope: 범위.
            expr: 식.

        Returns:
            (호출식, 그 호출식의 범위) 또는 None.
        """
        if isinstance(expr, ast.Call):
            return expr, scope
        if isinstance(expr, ast.Name) and self.resolver.inline_binding(scope, expr) is None:
            binding = self.builder.local_binding(self.resolver.reading_scope(scope, expr), expr.id)
            if binding is not None and binding.kind == "assign" and isinstance(binding.value, ast.Call):
                return binding.value, binding.scope
        return None

    def _urlopen(self, scope: Definition, call: ast.Call) -> None:
        """`urllib.request.urlopen(url 또는 Request, data)`를 사실로 만든다.

        동사: `Request(method=…)`가 리터럴이면 그 값(urllib는 대문자로 바꾸지 않는다), 없으면 보낼 데이터(`urlopen`의
        `data`가 None이 아니면 그것, 아니면 `Request`의 `data`)가 없거나 None 리터럴이면 GET, None이 아닌 리터럴이면
        POST, 모르면 methodDynamic(`Request.get_method`, `OpenerDirector.open`). `*args`·`**kwargs`에 들어 있을 수 있는
        인자는 생략한 인자가 아니라 모르는 인자다. `Request` 객체를 만든 뒤 URL·동사를 바꾸거나(`req.method = …`,
        `req.full_url = …`) 다른 함수에 넘겼으면 생성 호출의 값으로 확정하지 않는다(`_request_uses`).

        Args:
            scope: 범위.
            call: 호출식.
        """
        target, _ = _argument_state(call, 0, "url")
        data, data_unknown = _argument_state(call, 1, "data")
        request = self._request_object(scope, target)
        kind = module_client("urllib")
        if request is None:
            parts = self.builder.parts(scope, target) if target is not None else (Value(),)
            single_value = len(parts) == 1 and isinstance(parts[0], Value)
            opaque = target is None or (single_value and self._urljoin(scope, target) is None)
            method = None if opaque or data_unknown else _method_from_data(data)
            url = self._url(scope, target, parts, kind) if target is not None else DYNAMIC_URL
            self._emit(scope, call, method, url, parts)
            return
        self.counters.requests_built[id(request.call)] = True
        method = None if data_unknown else self._urllib_method(request, data)
        if not (request.url_known and request.method_known) or (method is None and not request.data_kept):
            self.counters.mutated_requests += 1
        url_expr, _ = _argument_state(request.call, 0, "url")
        built: tuple[Part, ...] = (Value(),)
        url = DYNAMIC_URL
        if url_expr is not None and request.url_known:
            built = self.builder.parts(request.scope, url_expr)
            url = self._url(request.scope, url_expr, built, kind)
        self._emit(scope, call, method, url, built)

    def _request_uses(self, owner: Definition, name: str) -> tuple[bool, bool, bool]:
        """`Request` 객체에 묶인 지역 이름이 생성 뒤에 어떻게 쓰이는지 보고 (URL을 아는지, 동사를 아는지, 보내는 호출이
        `data`를 쓰지 않는지)를 돌려준다.

        이름을 대입한 정의의 본문 전체(중첩 정의 포함 — 클로저가 바꿀 수 있다)에서 그 이름의 읽기를 모두 본다:

        - urllib가 보내는 호출의 첫 인자(`urlopen(req)`, `opener.open(req)`), 속성 읽기, URL·동사를 바꾸지 않는 메서드
          호출(`add_header` 등)은 그대로 둔다. 보내는 호출인지는 호출 식의 철자가 아니라 풀린 대상으로 정한다
          (`_sends_request`). 사용자 함수 `def open(r): r.method = "POST"`는 이름이 같아도 보내는 호출이 아니고,
          `from urllib.request import urlopen as send`의 `send(req)`는 이름이 달라도 보내는 호출이다.
        - 보내는 호출이 None이 아닌(또는 모르는) `data`를 함께 넘기면(`urlopen(req, data=b"X")`,
          `opener.open(req, b"X")`) urllib가 `req.data`에 그 값을 쓴다. 그 호출 자신은 넘긴 `data`로 동사가 정해지지만,
          같은 객체를 `data` 없이 보내는 다른 호출은 앞뒤를 증명하지 않으므로 동사를 모른다(세 번째 값이 False).
        - `req.method`·`req.data`·`req.get_method` 대입은 동사를, 그 밖의 속성 대입(`req.full_url = …`)과 다른 메서드
          호출(`set_proxy`)은 URL과 동사를 모르게 한다.
        - 그 밖의 읽기(다른 함수 인자, 별칭 대입, 반환, `setattr`)는 객체가 어디서 바뀌는지 따라가지 않으므로 둘 다
          모른다.

        Args:
            owner: 이름을 대입한 정의.
            name: 이름.

        Returns:
            (URL을 아는지, 동사를 아는지, `data`와 함께 보내는 호출이 없는지).
        """
        url_known = method_known = data_kept = True
        accounted: set[int] = set()
        called: set[int] = set()
        scoped = self._scoped_nodes(owner)
        for node, scope in scoped:
            if not isinstance(node, ast.Call):
                continue
            called.add(id(node.func))
            if self._sends_request(scope, node):
                sent = [*node.args[:1], *(item.value for item in node.keywords if item.arg in ("url", "fullurl"))]
                named = [item for item in sent if isinstance(item, ast.Name) and item.id == name]
                accounted.update(id(item) for item in named)
                if named and _passes_data(node):
                    data_kept = False
        for node, _ in scoped:
            if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == name):
                continue
            accounted.add(id(node.value))
            if isinstance(node.ctx, ast.Load):
                if id(node) in called and node.attr not in _REQUEST_READ_METHODS:
                    url_known = method_known = False
            elif node.attr in _REQUEST_METHOD_ATTRIBUTES:
                method_known = False
            elif node.attr not in _REQUEST_NEUTRAL_ATTRIBUTES:
                url_known = method_known = False
        for node, _ in scoped:
            escaped = isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)
            if escaped and id(node) not in accounted:
                return False, False, data_kept
        return url_known, method_known, data_kept

    def _scoped_nodes(self, owner: Definition) -> list[tuple[ast.AST, Definition]]:
        """정의 본문의 모든 노드를 그 노드를 평가하는 정의와 함께 돌려준다.

        중첩 정의의 본문은 그 정의에 속하지만 머리(장식자, 매개변수 기본값·주석, 반환 주석, 클래스의 기반·키워드)는
        `def`·`class` 문장을 실행하는 바깥 정의에서 평가된다. `def inner(arg=patch(req)):` 안에서 `patch`를 다시
        묶어도 기본값의 `patch`는 바깥의 `patch`다.

        Args:
            owner: 정의.

        Returns:
            (노드, 범위) 목록.
        """
        found: list[tuple[ast.AST, Definition]] = []
        pending: list[tuple[ast.AST, Definition]] = [(statement, owner) for statement in body_statements(owner)]
        while pending:
            node, scope = pending.pop()
            found.append((node, scope))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = self.resolver.index.by_node.get(node, scope)
                body = {id(statement) for statement in node.body}
                pending.extend((child, inner if id(child) in body else scope) for child in ast.iter_child_nodes(node))
            else:
                pending.extend((child, scope) for child in ast.iter_child_nodes(node))
        return found

    def _sends_request(self, scope: Definition, call: ast.Call) -> bool:
        """호출이 `Request` 객체를 바꾸지 않고 보내는 urllib 호출인지 풀린 대상으로 판정한다.

        `urllib.request.urlopen`(어떤 이름으로 가져왔든)과 `OpenerDirector.open`만 인정한다. `opener.open(req)`는
        수신자가 urllib의 opener임을 증명했을 때만 인정한다(`_is_opener`). 다른 외부 호출의 결과
        (`SimpleNamespace(open=patch).open(req)`는 `patch(req)`다), 프로젝트 함수·메서드, 무엇인지 모르는 수신자의
        `open`은 객체를 바꿀 수 있는 전달로 본다.

        Args:
            scope: 호출이 속한 정의.
            call: 호출식.

        Returns:
            보내는 호출이면 True.
        """
        callee = self.resolver.value(scope, call.func)
        if isinstance(callee, ExternalValue):
            return callee.dotted in _REQUEST_SENDERS
        func = call.func
        if isinstance(func, ast.Attribute) and func.attr == "open":
            return self._is_opener(scope, func.value)
        return False

    def _is_opener(self, scope: Definition, expr: ast.expr) -> bool:
        """식이 urllib의 `OpenerDirector`임을 증명한다.

        `build_opener(...)`·`OpenerDirector()` 호출식이거나 그 호출에 한 번만 묶인 지역 이름이어야 한다. 외부 호출의
        결과라는 것만으로는 모자란다: `types.SimpleNamespace(open=patch)`도 외부 호출의 결과다. 핸들러는 요청 객체를
        바꿀 수 있으므로(`http_request` 전처리) 인자는 `urllib.request`의 핸들러만 받고, 이름에 묶은 opener는
        `.open(...)`의 수신자로만 쓰여야 한다(`op.add_handler(Custom())`, 다른 함수로 넘기기는 증명을 깬다).

        Args:
            scope: 식을 쓰는 범위.
            expr: `.open`의 수신자 식.

        Returns:
            증명하면 True.
        """
        found = self._single_call(scope, expr)
        if found is None:
            return False
        made, owner = found
        maker = self.resolver.value(owner, made.func)
        if not (isinstance(maker, ExternalValue) and maker.dotted in _OPENER_MAKERS):
            return False
        if made.keywords or not all(self._stock_handler(owner, argument) for argument in made.args):
            return False
        return not isinstance(expr, ast.Name) or self._only_opens(owner, expr.id)

    def _stock_handler(self, scope: Definition, expr: ast.expr) -> bool:
        """`build_opener` 인자가 `urllib.request`의 핸들러 클래스나 그 인스턴스 생성식인지 본다.

        Args:
            scope: 인자를 평가하는 범위.
            expr: 인자 식.

        Returns:
            그렇다면 True(프로젝트 핸들러·모르는 값·`*args`는 False).
        """
        target = expr.func if isinstance(expr, ast.Call) else expr
        value = self.resolver.value(scope, target)
        return isinstance(value, ExternalValue) and value.dotted.startswith("urllib.request.")

    def _only_opens(self, owner: Definition, name: str) -> bool:
        """이름에 묶은 opener가 `.open` 속성 읽기로만 쓰이는지 본다.

        Args:
            owner: 이름을 묶은 정의.
            name: opener 이름.

        Returns:
            다른 쓰임(핸들러 추가, 속성 대입, 인자로 넘기기)이 없으면 True.
        """
        scoped = self._scoped_nodes(owner)
        opened = {
            id(node.value)
            for node, _ in scoped
            if isinstance(node, ast.Attribute) and node.attr == "open" and isinstance(node.ctx, ast.Load)
        }
        return all(
            id(node) in opened
            for node, _ in scoped
            if isinstance(node, ast.Name) and node.id == name and isinstance(node.ctx, ast.Load)
        )

    def _request_object(self, scope: Definition, target: ast.expr | None) -> _BuiltRequest | None:
        """`urlopen` 인자가 `urllib.request.Request(...)`(또는 그 호출에 한 번 묶인 이름)면 생성 호출을 돌려준다.

        Args:
            scope: 범위.
            target: `urlopen` 첫 인자.

        Returns:
            생성 호출과 변경 판정, Request가 아니면 None.
        """
        found = self._single_call(scope, target) if target is not None else None
        if found is None:
            return None
        call, owner = found
        callee = self.resolver.value(owner, call.func)
        if not (isinstance(callee, ExternalValue) and callee.dotted == "urllib.request.Request"):
            return None
        if isinstance(target, ast.Name):
            url_known, method_known, data_kept = self._request_uses(owner, target.id)
            return _BuiltRequest(call, owner, url_known, method_known, data_kept)
        return _BuiltRequest(call, owner)

    def _urllib_method(self, request: _BuiltRequest, data: ast.expr | None) -> str | None:
        """Request 객체 요청의 동사를 정한다.

        Args:
            request: Request 생성 호출과 변경 판정.
            data: `urlopen`의 `data` 인자.

        Returns:
            동사 또는 None.
        """
        if not request.method_known:
            return None
        method, method_unknown = _argument_state(request.call, 5, "method")
        if method_unknown:
            return None
        if method is not None and not (isinstance(method, ast.Constant) and method.value is None):
            return self._method_value(request.scope, method, "urllib")
        if data is not None and not (isinstance(data, ast.Constant) and data.value is None):
            return _method_from_data(data)
        if not request.data_kept:
            # 같은 객체를 `data`와 함께 보낸 다른 호출이 `req.data`를 바꿨을 수 있다(앞뒤는 증명하지 않는다).
            return None
        own_data, own_unknown = _argument_state(request.call, 1, "data")
        return None if own_unknown else _method_from_data(own_data)

    def _wrapper_call(self, scope: Definition, call: ast.Call) -> bool:
        """선언된 래퍼 호출이면 사실을 만든다.

        Args:
            scope: 범위.
            call: 호출식.

        Returns:
            래퍼 호출이었으면 True.
        """
        if not self.wrappers:
            return False
        declaration = self._wrapper_for(scope, call)
        if declaration is None:
            self._count_rebound_wrapper(scope, call)
            return False
        self.counters.wrapper_calls[declaration.position] += 1
        arguments = _call_arguments(call)
        path = find_argument(declaration.path_arg, arguments)
        parts: tuple[Part, ...] = (Value(),)
        url = DYNAMIC_URL
        if isinstance(path, CallArgument) and isinstance(path.value, ast.expr):
            parts = self.builder.parts(scope, path.value)
            url = wrapper_url(declaration.path_anchor, parts)
        method = bind_method(declaration, arguments, lambda value: self._method_token(scope, declaration, value))
        self._emit(scope, call, method, url, parts, declaration.service)
        return True

    def _wrapper_for(self, scope: Definition, call: ast.Call) -> WrapperDecl | None:
        """호출이 가리키는 래퍼 선언을 찾는다.

        Args:
            scope: 범위.
            call: 호출식.

        Returns:
            선언 또는 None.
        """
        callee = self.resolver.value(scope, call.func)
        candidates: list[str] = []
        if isinstance(callee, FunctionValue):
            candidates.append(callee.definition.id)
        elif isinstance(callee, MethodValue):
            candidates.append(callee.member.id)
        elif isinstance(callee, ClassValue):
            candidates.append(f"{callee.definition.id}.__init__")
            member = self.resolver.linearizer.lookup(callee.definition, "__init__")
            if member.kind == "method" and member.definition is not None:
                candidates.append(member.definition.id)
        for candidate in candidates:
            for declaration in self.wrappers_by_id.get(candidate, []):
                if declaration.kind == ("constructor" if isinstance(callee, ClassValue) else "function"):
                    return declaration
        return None

    def _count_rebound_wrapper(self, scope: Definition, call: ast.Call) -> None:
        """선언된 래퍼 이름을 부르지만 그 이름이 다시 묶여(`api.send = other`, `Gate.call = Other.call`) 대상을 모르는
        호출을 센다. 원래 래퍼 호출로 확정하지 않고, 사실 없이 조용히 빠지지도 않게 한다.

        Args:
            scope: 범위.
            call: 호출식.
        """
        func = call.func
        name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
        if name is None or not any(declaration.name == name for declaration in self.wrappers):
            return
        callee = self.resolver.value(scope, func)
        if isinstance(callee, UnknownValue) and callee.reason in ("rebound-global", "rebound-attribute"):
            self.counters.rebound += 1

    def _method_token(self, scope: Definition, declaration: WrapperDecl, value: object) -> MethodToken:
        """래퍼 동사 인자 값을 토큰으로 바꾼다.

        이름·속성(`HttpMethod.GET`, `GET`)은 마지막 이름이 `methodEnum`에 있으면 enum case다. 없으면 상수 문자열로
        확정될 때 리터럴이다. 문자열 리터럴은 리터럴이다.

        Args:
            scope: 범위.
            declaration: 래퍼 선언.
            value: 인자 식.

        Returns:
            토큰.
        """
        if not isinstance(value, ast.expr):
            return MethodToken("value")
        if isinstance(value, ast.Constant):
            return MethodToken("literal", value.value) if isinstance(value.value, str) else MethodToken("value")
        name = value.attr if isinstance(value, ast.Attribute) else value.id if isinstance(value, ast.Name) else None
        if name is not None and name in declaration.method_enum:
            return MethodToken("enum", name)
        text = self.builder.string(scope, value)
        return MethodToken("literal", text) if text is not None else MethodToken("value")

    def _emit(
        self,
        scope: Definition,
        call: ast.Call,
        method: str | None,
        url: ComposedUrl,
        parts: tuple[Part, ...],
        service: str | None = None,
    ) -> None:
        """사실 하나를 더한다. 선언된 래퍼 본문의 dynamic 호출은 래퍼 호출 사실이 대신하므로 내지 않는다.

        Args:
            scope: 범위.
            call: 호출식.
            method: 동사(None이면 methodDynamic).
            url: 경로 필드.
            parts: URL 조각(래퍼 싱크 판정용).
            service: 래퍼 선언의 service.
        """
        if url.dynamic and self._inside_wrapper(scope):
            return
        if url.dynamic and passes_parameter(parts):
            self.counters.sinks.add(scope.id)
        if url.ambiguous:
            self.counters.ambiguous += 1
        module = scope.module.module
        self.extraction.calls.append(
            RouteCall(
                method=method,
                url=url,
                location=node_location(scope.path, call, module.has_bom),
                usr=scope.id,
                service=service,
                test_source=is_test_path(scope.path),
            )
        )

    def _inside_wrapper(self, scope: Definition) -> bool:
        """범위가 선언된 래퍼 본문(또는 그 안의 중첩 정의)인지 본다.

        Args:
            scope: 범위.

        Returns:
            래퍼 본문이면 True.
        """
        return any(scope.id == target or scope.id.startswith(target + ".") for target in self.wrappers_by_id)

    def report(self, index: DefinitionIndex) -> None:
        """계수를 한계 문구로 바꾼다.

        Args:
            index: 선언 색인(래퍼 대상 존재 확인용).
        """
        gaps = self.extraction
        for family, count in sorted(self.counters.unmodeled.items()):
            gaps.add_gap(COVERAGE, f"{count} calls use {family} request APIs that pythograph does not model")
        unsent = sum(1 for consumed in self.counters.requests_built.values() if not consumed)
        if unsent:
            gaps.add_gap(COVERAGE, f"{unsent} urllib.request.Request objects are not passed directly to urlopen")
        if self.counters.mutated_requests:
            gaps.add_gap(
                COVERAGE,
                f"{self.counters.mutated_requests} urlopen calls send a urllib.request.Request object that is changed "
                "or passed elsewhere after it is built, so its URL or method is not taken from the constructor call",
            )
        if self.counters.rebound:
            gaps.add_gap(
                COVERAGE,
                f"{self.counters.rebound} calls go through a name that is bound to more than one target or reassigned "
                "(import alias reuse, conditional import, monkeypatch), so the HTTP function or declared wrapper they "
                "reach could not be determined",
            )
        if self.counters.untyped_receivers:
            gaps.add_gap(
                COVERAGE,
                f"{self.counters.untyped_receivers} get/post/request-style calls pass a URL literal to a receiver "
                "whose HTTP client type could not be determined",
            )
        if self.counters.ambiguous:
            gaps.add_gap(
                "ambiguous-base-join:",
                f"{self.counters.ambiguous} calls join a path to a base URL in a way whose result cannot be proven "
                "(unknown base, '..', '//', urljoin, or an unproven library version)",
            )
        if self.counters.sinks:
            gaps.add_gap(
                "http-wrapper-undeclared:",
                f"{len(self.counters.sinks)} functions pass a parameter into an HTTP request URL; declare them in an "
                "http-wrappers file to resolve their callers",
            )
        self._wrapper_gaps(index)

    def _wrapper_gaps(self, index: DefinitionIndex) -> None:
        """대상이 없거나 호출이 0건인 래퍼 선언을 한계로 낸다.

        Args:
            index: 선언 색인.
        """
        for declaration in self.wrappers:
            where = f"wrappers[{declaration.position}]"
            if not _wrapper_exists(index, declaration):
                self.extraction.add_gap(
                    "http-wrapper-unresolved:", f"{where} names no Python definition in the scanned sources"
                )
            elif not self.counters.wrapper_calls[declaration.position]:
                self.extraction.add_gap("http-wrapper-unresolved:", f"{where} matched no calls")


def url_from_parts(kind: ClientKind, parts: tuple[Part, ...], remove_dots: bool | None = None) -> ComposedUrl:
    """URL 조각을 클라이언트 결합 규칙으로 사실 필드로 만든다.

    Args:
        kind: 클라이언트 판정.
        parts: URL 조각.
        remove_dots: 점 세그먼트를 지우는지(None이면 라이브러리 기본).

    Returns:
        경로 필드.
    """
    dots = REMOVES_DOTS[kind.library] if remove_dots is None else remove_dots
    split = split_url(parts)
    if split.kind in ("absolute", "dynamic-host"):
        if not kind.absolute_allowed():
            return DYNAMIC_URL
        anchor = "root" if split.kind == "absolute" else "base"
        authority = split.authority if split.kind == "absolute" else None
        return _compose(compose_path(split.path), lambda raw: Joined(raw, anchor, authority, remove_dots=dots))
    if split.kind == "base-value":
        return _compose(compose_path(split.path), _after_value)
    if split.kind == "relative" and kind.base is not None:
        base = kind.base
        return _compose(compose_path(split.path), lambda raw: join_path(kind.style, base, raw, kind.version))
    return DYNAMIC_URL


def urljoin_url(parts: tuple[Part, ...]) -> ComposedUrl:
    """`urllib.parse.urljoin(base, path)`의 경로 인자로 사실 필드를 만든다.

    계약(HTTP-WRAPPERS "그 밖")은 벡터가 없는 결합의 결과를 주장하지 않는다: 절대 URL 인자는 그대로 요청 URL이라
    `compose.strip`, `/`로 시작하는 리터럴은 base 앵커 꼬리(urljoin이 점 세그먼트를 지운 경로), 그 밖은 dynamic +
    `ambiguous-base-join:`이다. (모의 서버 오라클은 CPython `urljoin`이 RFC 3986처럼 동작함을 확인했지만 벡터가 생길
    때까지 root로 올리지 않는다.)

    Args:
        parts: urljoin 두 번째 인자의 조각.

    Returns:
        경로 필드.
    """
    split = split_url(parts)
    if split.kind in ("absolute", "dynamic-host"):
        return url_from_parts(module_client("urllib"), parts)
    if split.kind == "relative" and isinstance(split.path[0], Literal) and split.path[0].text.startswith("/"):
        return _compose(compose_path(split.path), lambda raw: Joined(raw, "base", remove_dots=True))
    return ComposedUrl(None, "base", ambiguous=True)


def wrapper_url(anchor: str, parts: tuple[Part, ...]) -> ComposedUrl:
    """래퍼 경로 인자를 선언의 `pathAnchor`로 사실 필드로 만든다.

    전체 URL 리터럴은 host 뒤 경로를 root로 쓴다. `/`로 시작하는 경로는 선언 앵커, 앞 값 뒤 `/` 경로는 base다.
    `/` 없이 시작하는 상대 경로는 래퍼 내부 결합을 몰라 dynamic과 `ambiguous-base-join:`이다.

    Args:
        anchor: 선언의 `pathAnchor`.
        parts: 경로 인자 조각.

    Returns:
        경로 필드.
    """
    split = split_url(parts)
    if split.kind in ("absolute", "dynamic-host"):
        root = split.kind == "absolute"
        authority = split.authority if root else None
        return _compose(compose_path(split.path), lambda raw: Joined(raw, "root" if root else "base", authority))
    if split.kind == "base-value":
        return _compose(compose_path(split.path), _after_value)
    if split.kind == "relative":
        return _compose(
            compose_path(split.path),
            lambda raw: Joined(raw, anchor) if raw.startswith("/") else Joined(None, "base", ambiguous=True),
        )
    return DYNAMIC_URL


def passes_parameter(parts: tuple[Part, ...]) -> bool:
    """URL이 감싼 함수의 매개변수를 URL 전체·앞머리(base)나 base 뒤 경로로 그대로 쓰는지 본다(래퍼 싱크).

    매개변수 조각이 첫 조각이거나, `/`로 끝나지 않는 리터럴 바로 뒤의 마지막 조각(`BASE + path`)이면 싱크다.
    세그먼트 하나를 채우는 매개변수(`/files/{name}.json`)는 경로를 흘려보내는 것이 아니라 싱크가 아니다.

    Args:
        parts: URL 조각.

    Returns:
        싱크면 True.
    """
    merged = merge_literals(parts)
    for index, part in enumerate(merged):
        if not (isinstance(part, Value) and part.parameter):
            continue
        if index == 0:
            return True
        previous = merged[index - 1]
        if index == len(merged) - 1 and isinstance(previous, Literal) and not previous.text.endswith("/"):
            return True
    return False


def _after_value(raw: str) -> Joined:
    """앞 값(모르는 base 식) 뒤 경로를 잇는다: `/`로 시작하면 base, 아니면 모호한 문자열 연결이다.

    점 세그먼트는 모르는 base 경로로 올라갈 수 있어 dynamic이다.

    Args:
        raw: 앞 값 뒤 원문 경로.

    Returns:
        결합 결과.
    """
    if not raw.startswith("/"):
        return Joined(None, "base", ambiguous=True)
    if any(segment in (".", "..") for segment in raw.split("/")):
        return Joined(None, "base")
    return Joined(raw, "base")


def _compose(path: PathResult, joiner: Callable[[str], Joined]) -> ComposedUrl:
    """조립한 경로를 결합·정규화한다. dynamic이면 접두사만 같은 규칙으로 잇는다.

    Args:
        path: 조립한 원문 경로.
        joiner: 원문 경로 → 결합 결과 함수.

    Returns:
        경로 필드.
    """
    if path.raw is not None:
        return finish(joiner(path.raw), path.query_tail_stripped)
    prefix = finish(joiner(path.prefix), False) if path.prefix else None
    return with_prefix(DYNAMIC_URL, prefix)


def _argument(call: ast.Call, position: int, keyword: str) -> ast.expr | None:
    """호출의 인자 하나를 위치나 키워드로 찾는다. 그 자리 앞에 `*args`가 있으면 모른다.

    Args:
        call: 호출식.
        position: 위치 인자 자리.
        keyword: 키워드 이름.

    Returns:
        인자 식 또는 None.
    """
    for item in call.keywords:
        if item.arg == keyword:
            return item.value
    if any(isinstance(argument, ast.Starred) for argument in call.args[: position + 1]):
        return None
    return call.args[position] if position < len(call.args) else None


def _passes_data(call: ast.Call) -> bool:
    """urllib의 보내는 호출(`urlopen`·`OpenerDirector.open`)이 None이 아닐 수 있는 `data`를 넘기는지 본다.

    Args:
        call: 보내는 호출식.

    Returns:
        둘째 위치 인자나 `data=`가 None 리터럴이 아니거나, 풀기 인자에 들어 있을 수 있으면 True.
    """
    data, unknown = _argument_state(call, 1, "data")
    return unknown or (data is not None and not (isinstance(data, ast.Constant) and data.value is None))


def _argument_state(call: ast.Call, position: int, keyword: str) -> tuple[ast.expr | None, bool]:
    """호출의 인자 하나와, 찾지 못했을 때 그 인자가 `*args`·`**kwargs`에 들어 있을 수 있는지를 돌려준다.

    `_argument`는 생략한 인자와 모르는 인자를 모두 None으로 돌려준다. 기본값이 사실을 정하는 인자(urllib의 `data`·
    `method`)는 둘을 갈라야 한다 — `urlopen(url, *[b"x"])`·`Request(url, **{"method": "PUT"})`의 동사는 GET이 아니다.

    Args:
        call: 호출식.
        position: 위치 인자 자리.
        keyword: 키워드 이름.

    Returns:
        (인자 식 또는 None, 식을 찾지 못했지만 풀기 인자에 들어 있을 수 있으면 True).
    """
    for item in call.keywords:
        if item.arg == keyword:
            return item.value, False
    if any(isinstance(argument, ast.Starred) for argument in call.args[: position + 1]):
        return None, True
    if position < len(call.args):
        return call.args[position], False
    return None, any(item.arg is None for item in call.keywords)


def _call_arguments(call: ast.Call) -> list[CallArgument]:
    """호출 인자를 쓴 순서(위치 인자 → 키워드 인자)로 바꾼다.

    Args:
        call: 호출식.

    Returns:
        인자 목록.
    """
    arguments = [
        CallArgument(
            None, argument.value if isinstance(argument, ast.Starred) else argument, isinstance(argument, ast.Starred)
        )
        for argument in call.args
    ]
    arguments.extend(CallArgument(item.arg, item.value, item.arg is None) for item in call.keywords)
    return arguments


def _method_from_data(data: ast.expr | None) -> str | None:
    """urllib 요청 데이터로 동사를 정한다.

    Args:
        data: 보낼 데이터 식.

    Returns:
        없거나 None 리터럴이면 GET, None이 아닌 리터럴이면 POST, 모르면 None.
    """
    if data is None or (isinstance(data, ast.Constant) and data.value is None):
        return "GET"
    literal = (ast.Constant, ast.Dict, ast.List, ast.Tuple, ast.JoinedStr, ast.Set)
    return "POST" if isinstance(data, literal) else None


def _wrapper_exists(index: DefinitionIndex, declaration: WrapperDecl) -> bool:
    """래퍼 선언의 대상이 스캔한 정의에 있는지 본다.

    Args:
        index: 선언 색인.
        declaration: 래퍼 선언.

    Returns:
        있으면 True.
    """
    owner = index.definitions.get(declaration.owner) if "#" in declaration.owner else None
    if declaration.kind == "constructor":
        return owner is not None and owner.kind == "class"
    target = index.definitions.get(declaration.target_id)
    if target is None or target.parent is None:
        return False
    if "#" in declaration.owner:
        # `owner`가 `경로#이름`이면 그 이름은 클래스여야 한다. 함수 안 지역 함수(`a.py#outer` + `send`)는 id 모양이
        # 같아도 선언 대상(클래스의 메서드)이 아니다.
        return owner is not None and owner.kind == "class" and target.kind == "method" and target.parent is owner
    return target.kind == "function" and target.parent.kind == "module"


def _project_gaps(project: Project, extraction: ClientExtraction) -> None:
    """순회 상한·링크·파싱 실패처럼 스캔 공백을 호출 측 커버리지로 더한다.

    Args:
        project: 프로젝트.
        extraction: 채울 결과.
    """
    if project.scan_capped:
        extraction.add_gap(COVERAGE, "the project scan stopped at its entry or depth limit")
    if project.scan_errors:
        extraction.add_gap(
            COVERAGE, f"{project.scan_errors} directory entries could not be read; the project scan is incomplete"
        )
    if project.unencodable_names:
        extraction.add_gap(
            COVERAGE,
            f"{project.unencodable_names} Python files have names that are not valid UTF-8 and were not analyzed",
        )
    if project.forbidden_names:
        extraction.add_gap(
            COVERAGE,
            f"{project.forbidden_names} Python files have names with characters the exchange format forbids "
            "and were not analyzed",
        )
    if project.skipped_links:
        extraction.add_gap(COVERAGE, f"{project.skipped_links} symbolic links were not followed")
    if project.skipped_module_roots:
        extraction.add_gap(COVERAGE, skipped_roots_reason(project.skipped_module_roots))
    if project.skipped_source_directories:
        extraction.add_gap(COVERAGE, skipped_directories_reason(project.skipped_source_directories))
    for _, module in sorted(project.parsed_modules().items()):
        if isinstance(module, ReadFailure):
            extraction.add_gap(COVERAGE, "{count} Python files could not be analyzed: " + module.reason)
