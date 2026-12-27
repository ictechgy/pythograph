"""Django(+DRF) 프로젝트에서 route-decl을 추출한다.

흐름: 설정 모듈 → `ROOT_URLCONF` → URLconf 트리(`urlconf.py`, DRF 라우터는 `drf.py`) → 깊이 우선으로
펴서 등록 순서를 매김 → 각 endpoint의 경로 조각을 정규 템플릿으로(`pattern.py`), 뷰를 (method, 핸들러)로
(`views.py`) 바꿈 → 선언과 공백.

Django는 URL 패턴을 목록 순서대로 시도하고 처음 맞는 것을 쓴다(`URLResolver.resolve`). 그래서 문서는
`dispatch: "registration-order"`이고, 사실마다 `order: {group: "django:<ROOT_URLCONF>", index: <깊이 우선 순번>}`을
싣는다. 한 패턴에서 나온 사실(method·펼친 템플릿)은 같은 순번을 공유한다.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from pythograph.routes.classes import analyze_class
from pythograph.routes.django.drf import DrfRouterBuilder
from pythograph.routes.django.settings import DjangoSettings, load_settings
from pythograph.routes.django.urlconf import DrfBinding, Endpoint, Entry, Include, Opaque, Piece, UrlconfReader
from pythograph.routes.django.views import (
    Handler,
    ViewResolution,
    ViewResolver,
    class_method_names,
    viewset_resolution,
)
from pythograph.routes.model import Extraction, RouteDecl, RouteOrder, RouteShape, ScopeRange
from pythograph.routes.pattern import (
    ExpansionCapped,
    Literal,
    Skeleton,
    Unconvertible,
    check_literal_floor,
    check_source_length,
    convert_regex,
    dynamic_gap_prefix,
    regex_literal_floor,
    skeleton_shapes,
    unconvertible_shape,
)
from pythograph.source.evaluate import UNKNOWN, Evaluator
from pythograph.source.project import is_test_path
from pythograph.source.symbols import SymbolTable

#: Django 기본 경로 변환기의 정규식이다(`django/urls/converters.py` `DEFAULT_CONVERTERS`).
DEFAULT_CONVERTERS: dict[str, str | None] = {
    "int": "[0-9]+",
    "path": ".+",
    "slug": "[-a-zA-Z0-9_]+",
    "str": "[^/]+",
    "uuid": "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
}

#: `path()` 문자열의 변환기 자리 정규식이다(`django/urls/resolvers.py` `_PATH_PARAMETER_COMPONENT_RE`).
_PARAMETER_COMPONENT = re.compile(r"<(?:(?P<converter>[^>:]+):)?(?P<parameter>[^>]+)>")


@dataclass(frozen=True)
class DjangoOptions:
    """Django 추출 옵션.

    Attributes:
        settings_module: `--settings` 값(없으면 진입 파일에서 찾는다).
        include_tests: 테스트 소스의 선언도 낼지.
        dispatch: 문서 dispatch(`registration-order` 또는 근사용 `specificity`).
    """

    settings_module: str | None
    include_tests: bool
    dispatch: str


#: 편 URL 패턴 항목 수의 절대 상한이다(반복 예산이 잡지 못한 경우의 마지막 방어선).
MAX_FLAT_ENTRIES = 20_000

#: 이미 한 번 편 하위 목록을 다시 펴면서 낼 수 있는 항목 수다. 같은 모듈을 두 번씩 include한 깊이 22 다이아몬드는
#: 400만 항목으로 펴진다. 같은 모듈을 `/v1`·`/v2` 아래에 두는 보통의 재사용은 이 예산 안이다.
MAX_REPEATED_ENTRIES = 2_000


@dataclass
class _FlattenBudget:
    """URL 패턴 트리를 펼 때 같은 하위 목록의 반복 펼침을 세는 예산.

    Attributes:
        seen: 이미 편 하위 목록의 열쇠(첫 항목의 정체와 길이).
        repeated: 반복 펼침으로 지난 걸음 수(낸 항목과 다시 들어간 include).
        visited: 펴면서 지난 모든 걸음 수(처음 펴는 것 포함, 검증용).
        capped: 예산이 떨어져 펼침을 멈췄는지.
        keys: 항목의 내용 번호표(한 목록 안의 같은 패턴을 한 번만 펴는 데 쓴다).
    """

    seen: set[tuple[int, int]] = field(default_factory=set)
    repeated: int = 0
    visited: int = 0
    capped: bool = False
    keys: _EntryKeys = field(default_factory=lambda: _EntryKeys())

    def seen_before(self, include: Include) -> bool:
        """include의 하위 목록을 전에 편 적이 있는지 보고 기록한다.

        include마다 하위 튜플은 새로 만들지만 그 안의 항목 객체는 모듈 캐시가 공유한다. 첫 항목의 정체와 길이로 같은
        목록인지 본다.

        Args:
            include: include 항목.

        Returns:
            전에 폈으면 True.
        """
        if not include.children:
            return False
        key = (id(include.children[0]), len(include.children))
        if key in self.seen:
            return True
        self.seen.add(key)
        return False

    def spend(self) -> bool:
        """반복 펼침의 걸음 하나(낸 항목이나 다시 들어간 include)를 예산에서 뺀다.

        Returns:
            예산이 남았으면 True, 떨어졌으면 False(`capped`를 켠다).
        """
        self.repeated += 1
        if self.repeated > MAX_REPEATED_ENTRIES:
            self.capped = True
            return False
        return True


@dataclass(frozen=True)
class _Flat:
    """깊이 우선으로 편 항목 하나."""

    pieces: tuple[Piece, ...]
    entry: Endpoint | Opaque
    conditional: bool


def extract_django(symbols: SymbolTable, options: DjangoOptions) -> Extraction:
    """Django 프로젝트의 route-decl을 추출한다.

    Args:
        symbols: 이름 해석기.
        options: 추출 옵션.

    Returns:
        추출 결과.
    """
    extraction = Extraction(dispatch=options.dispatch, framework="django")
    settings = load_settings(symbols, options.settings_module)
    root = settings.get("ROOT_URLCONF")
    root_path = symbols.project.resolve_module(root) if isinstance(root, str) else None
    if root_path is None:
        extraction.add_gap(
            "route-coverage:",
            "the Django ROOT_URLCONF could not be resolved statically, so no "
            "routes were extracted; pass --settings <module>",
        )
        return extraction
    apps = settings.get("INSTALLED_APPS")
    if isinstance(apps, list) and "rest_framework" in apps:
        extraction.packages.add("djangorestframework")
    evaluator = Evaluator(symbols, settings.values)
    converters = dict(DEFAULT_CONVERTERS)
    builder = DrfRouterBuilder(symbols, evaluator, converters)
    reader = UrlconfReader(symbols, evaluator, builder)
    patterns = reader.module_patterns(root_path)
    converters.update(reader.converters.regexes)
    if patterns is None:
        extraction.add_gap(
            "route-coverage:", "the Django ROOT_URLCONF module could not be read or defines no urlpatterns"
        )
        return extraction
    context = _Context(
        symbols, evaluator, converters, options, extraction, _anchor(settings, extraction), f"django:{root}"
    )
    budget = _FlattenBudget()
    for index, flat in enumerate(_flatten(patterns, (), False, budget)):
        if index >= MAX_FLAT_ENTRIES:
            budget.capped = True
            break
        context.emit(flat, index)
    if budget.capped:
        extraction.add_gap(
            "route-coverage:",
            "the URL pattern tree includes the same pattern lists so many times that expanding every path exceeds "
            "the expansion budget; patterns past that budget were not extracted",
        )
    _settings_gaps(settings, extraction)
    return extraction


def _anchor(settings: DjangoSettings, extraction: Extraction) -> str:
    """경로 앵커를 정한다. `FORCE_SCRIPT_NAME`이 있으면 접두사를 확정하지 못한 것으로 본다.

    Args:
        settings: 읽은 설정.
        extraction: 공백을 더할 결과.

    Returns:
        `root` 또는 `base`.
    """
    value = settings.get("FORCE_SCRIPT_NAME")
    if value is None or (value is UNKNOWN and "FORCE_SCRIPT_NAME" not in settings.values):
        return "root"
    extraction.add_gap("unresolved-route-prefix:", "FORCE_SCRIPT_NAME sets a script prefix that is not modeled")
    return "base"


def _settings_gaps(settings: DjangoSettings, extraction: Extraction) -> None:
    """설정에서 알 수 있는 framework 제공 경로를 공백으로 더한다.

    `django.contrib.staticfiles`는 `DEBUG`의 `runserver`에서 `STATIC_URL` 아래 파일을 제공한다
    (`django/contrib/staticfiles/handlers.py`). 상대 `STATIC_URL`은 스크립트 접두사 기준이다.

    Args:
        settings: 읽은 설정.
        extraction: 공백을 더할 결과.
    """
    apps = settings.get("INSTALLED_APPS")
    if not isinstance(apps, list) or "django.contrib.staticfiles" not in apps:
        if not isinstance(apps, list):
            extraction.add_gap(
                "framework-provided-routes:",
                "INSTALLED_APPS could not be read, so apps that serve their own routes are unknown",
            )
        return
    static_url = settings.get("STATIC_URL")
    message = "django.contrib.staticfiles serves STATIC_URL files in DEBUG"
    if not isinstance(static_url, str):
        extraction.add_gap("framework-provided-routes:", message)
        return
    if "://" in static_url or static_url.startswith("//"):
        return
    prefix = "/" + static_url.strip("/")
    extraction.add_gap("framework-provided-routes:", message, ScopeRange(template_prefixes=(prefix,)))


class _Context:
    """편 항목을 선언·공백으로 바꾸는 공유 상태."""

    def __init__(
        self,
        symbols: SymbolTable,
        evaluator: Evaluator,
        converters: dict[str, str | None],
        options: DjangoOptions,
        extraction: Extraction,
        anchor: str,
        group: str,
    ) -> None:
        """상태를 만든다.

        Args:
            symbols: 이름 해석기.
            evaluator: 상수 평가기.
            converters: 변환기 이름 → 정규식.
            options: 추출 옵션.
            extraction: 채울 결과.
            anchor: 기본 경로 앵커.
            group: 등록 순서 그룹 이름.
        """
        self.symbols = symbols
        self.views = ViewResolver(symbols, evaluator)
        self.converters = converters
        self.options = options
        self.extraction = extraction
        self.anchor = anchor
        self.group = group

    def emit(self, flat: _Flat, index: int) -> None:
        """편 항목 하나를 처리한다.

        Args:
            flat: 편 항목.
            index: 깊이 우선 순번.
        """
        if isinstance(flat.entry, Opaque):
            self._opaque(flat)
            return
        endpoint = flat.entry
        test_source = is_test_path(endpoint.location.path)
        if test_source and not self.options.include_tests:
            return
        pieces, based = strip_leading_dynamic_prefix(flat.pieces)
        localized = any(piece.kind == "locale" for piece in pieces)
        anchor = "base" if localized or based else self.anchor
        if localized:
            self.extraction.add_gap(
                "unresolved-route-prefix:",
                "{count} URL patterns are under i18n_patterns, whose language prefixes are not modeled",
            )
        if based:
            self.extraction.add_gap(
                "unresolved-route-prefix:",
                "{count} URL patterns are under a leading include whose route prefix is not a literal (for example "
                "a settings value), so they are emitted with a base anchor",
            )
        shapes = self._shapes(pieces)
        resolution = self._resolve(endpoint)
        if flat.conditional:
            self._gap_for("route-coverage:", "{count} URL patterns are registered under a condition", shapes, anchor)
            return
        self._record_shape_gaps(shapes, anchor)
        if resolution.uncertain:
            self._gap_for(
                "route-coverage:",
                "{count} views accept methods that could not be determined "
                "statically and were emitted as ANY or as their known methods",
                shapes,
                anchor,
            )
        order = RouteOrder(self.group, index) if self.options.dispatch == "registration-order" else None
        for shape in shapes:
            for handler in resolution.handlers:
                self._add_decl(handler, shape, anchor, endpoint, test_source, order)

    def _add_decl(
        self,
        handler: Handler,
        shape: RouteShape,
        anchor: str,
        endpoint: Endpoint,
        test_source: bool,
        order: RouteOrder | None,
    ) -> None:
        """선언 하나를 더한다. usr가 없으면 체인 전용 한계를 센다.

        Args:
            handler: 핸들러.
            shape: 경로 판정.
            anchor: 경로 앵커.
            endpoint: 원본 endpoint.
            test_source: 테스트 소스 여부.
            order: 등록 순서.
        """
        if handler.usr is None:
            self.extraction.add_gap(
                "missing-route-usrs:", "{count} route handlers are outside the project and have no pythograph symbol id"
            )
        self.extraction.decls.append(
            RouteDecl(
                method=handler.method,
                shape=shape,
                path_anchor=anchor,
                location=endpoint.location,
                qualified_name=handler.qualified_name,
                usr=handler.usr,
                test_source=test_source,
                order=order,
            )
        )

    def _resolve(self, endpoint: Endpoint) -> ViewResolution:
        """endpoint의 뷰를 (method, 핸들러)로 푼다.

        Args:
            endpoint: endpoint.

        Returns:
            해석 결과.
        """
        if endpoint.drf is not None:
            return self._drf_handlers(endpoint.drf)
        if endpoint.view is None:
            return ViewResolution((Handler("ANY", None, "unresolved-view"),), True)
        return self.views.resolve(endpoint.module, endpoint.view)

    def _drf_handlers(self, binding: DrfBinding) -> ViewResolution:
        """라우터가 연결한 viewset action의 핸들러를 만든다.

        Args:
            binding: 라우터 연결.

        Returns:
            해석 결과.
        """
        if binding.framework_view is not None:
            return ViewResolution((Handler("GET", None, f"{binding.framework_view}.get"),), False)
        info = analyze_class(
            self.symbols,
            self.symbols.resolve_expr(binding.viewset_path, binding.viewset) if binding.viewset is not None else None,
        )
        if info is None:
            return ViewResolution((Handler("ANY", None, "unresolved-view"),), True)
        return viewset_resolution(info, binding.mapping, class_method_names(info, self.symbols))

    def _shapes(self, pieces: tuple[Piece, ...]) -> list[RouteShape]:
        """경로 조각을 정규 템플릿 판정으로 바꾼다.

        Args:
            pieces: 루트부터의 조각.

        Returns:
            판정 목록. include 접두사까지 이은 원문이 `MAX_ROUTE_SOURCE_LENGTH`보다 길거나, 앞 조각부터 센 리터럴 글자
            하한이 템플릿 상한을 넘으면 (남은) 조각을 변환하지 않고 템플릿 상한 초과 dynamic이다(같은 긴 상수·include
            접두사를 endpoint마다 다시 바꾸지 않게).
        """
        raw = "/" + "".join(piece.text or "<dynamic>" for piece in pieces if piece.kind != "locale")
        try:
            check_source_length(raw)
            alternatives: list[Skeleton] = [(Literal("/"),)]
            floor = 1  # 루트 `/`
            for piece in pieces:
                regex = self._piece_regex(piece)
                if regex is None:
                    continue
                floor += regex_literal_floor(regex)
                check_literal_floor(floor)
                alternatives = _cross(alternatives, _regex_alternatives(piece, regex))
        except Unconvertible as error:
            return [unconvertible_shape(raw, error)]
        return skeleton_shapes(alternatives, raw=raw, trailing_policy="strict")

    def _piece_regex(self, piece: Piece) -> str | None:
        """조각 하나를 Django가 맞추는 정규식으로 바꾼다(`path()`는 변환기 자리를 정규식으로).

        Args:
            piece: 경로 조각.

        Returns:
            정규식, 언어 접두사 조각이면 None(템플릿에 들어가지 않는다).

        Raises:
            Unconvertible: 리터럴이 아니거나 Django가 거부하는 `path()` 문자열일 때.
        """
        if piece.kind == "locale":
            return None
        if piece.text is None:
            raise Unconvertible("a URL pattern string is not a literal")
        if piece.kind == "route":
            return route_to_regex(piece.text, piece.endpoint, self.converters)
        return piece.text

    def _record_shape_gaps(self, shapes: list[RouteShape], anchor: str) -> None:
        """dynamic 판정의 공백을 센다. 접두사는 펼침 상한 표식으로 고른다(`dynamic_gap_prefix`).

        Args:
            shapes: 판정 목록.
            anchor: 경로 앵커.
        """
        del anchor
        for shape in shapes:
            if shape.dynamic:
                self.extraction.add_gap(
                    dynamic_gap_prefix(shape),
                    "{count} URL patterns are emitted as dynamic: " + str(shape.coverage_reason),
                )

    def _gap_for(self, prefix: str, message: str, shapes: list[RouteShape], anchor: str) -> None:
        """판정 템플릿으로 스코프를 만들 수 있으면 스코프 있는 공백을, 아니면 전체 공백을 더한다.

        Args:
            prefix: limitation 접두사.
            message: 문장 틀.
            shapes: 판정 목록.
            anchor: 경로 앵커.
        """
        templates = tuple(shape.channel for shape in shapes if not shape.dynamic and shape.channel)
        if anchor == "root" and templates and len(templates) == len(shapes):
            self.extraction.add_gap(prefix, message, ScopeRange(templates=templates))
        else:
            self.extraction.add_gap(prefix, message)

    def _opaque(self, flat: _Flat) -> None:
        """불투명 항목을 공백으로 바꾼다. 접두사가 정적이면 세그먼트 경계 접두사로 스코프를 둔다.

        Args:
            flat: 편 불투명 항목.
        """
        opaque = flat.entry
        assert isinstance(opaque, Opaque)
        prefixes = self._prefix_scope(flat.pieces)
        # 루트 접두사만이고 method 제한도 없으면 문서 전체 효과와 같으므로 스코프를 싣지 않는다.
        useful = prefixes and (prefixes != ("/",) or opaque.methods)
        scope = ScopeRange(template_prefixes=prefixes, methods=opaque.methods) if useful else None
        self.extraction.add_gap(opaque.prefix, opaque.reason, scope)

    def _prefix_scope(self, pieces: tuple[Piece, ...]) -> tuple[str, ...]:
        """include 접두사 조각을 세그먼트 경계 템플릿 접두사로 바꾼다.

        Args:
            pieces: 루트부터의 include 조각.

        Returns:
            접두사 목록, 확정할 수 없거나 base 앵커면 빈 튜플.
        """
        if self.anchor != "root" or any(piece.kind == "locale" for piece in pieces):
            return ()
        shapes = self._shapes(pieces)
        if any(shape.dynamic or shape.channel is None for shape in shapes):
            return ()
        return tuple(dict.fromkeys(_boundary_prefix(str(shape.channel)) for shape in shapes))


def route_to_regex(route: str, endpoint: bool, converters: dict[str, str | None]) -> str:
    """`path()` 문자열을 Django와 같은 규칙으로 정규식으로 바꾼다(`_route_to_regex`).

    Args:
        route: 경로 문자열.
        endpoint: 뷰에 닿는 패턴인지(끝에 `\\Z`).
        converters: 변환기 이름 → 정규식.

    Returns:
        정규식.

    Raises:
        Unconvertible: Django가 거부하는 문자열이거나 변환기를 알 수 없을 때.
    """
    parts = ["^"]
    previous = 0
    # 변환기 자리는 `<`에서 그 뒤 첫 `>`까지라, 마지막 `>` 뒤에서는 맞는 자리가 없다. 거기까지만 찾아도 찾는 자리는
    # Django와 같고, `>` 없이 `<`만 이어진 꼬리에서 정규식이 자리마다 끝까지 훑는 제곱 시간을 피한다.
    for match in _PARAMETER_COMPONENT.finditer(route, 0, route.rfind(">") + 1):
        if any(character.isspace() for character in match.group(0)):
            raise Unconvertible("a path() route has whitespace inside <…>, which Django rejects")
        converter = match.group("converter") or "str"
        parameter = match.group("parameter")
        if not parameter.isidentifier():
            raise Unconvertible("a path() parameter name is not an identifier, which Django rejects")
        if converter not in converters:
            raise Unconvertible("a path() route uses a converter that is not registered statically")
        regex = converters[converter]
        if regex is None:
            raise Unconvertible("a registered path converter has a regex that is not a literal")
        parts.append(re.escape(route[previous : match.start()]))
        parts.append(f"(?P<{parameter}>{regex})")
        previous = match.end()
    parts.append(re.escape(route[previous:]))
    if endpoint:
        parts.append(r"\Z")
    return "".join(parts)


def strip_leading_dynamic_prefix(pieces: tuple[Piece, ...]) -> tuple[tuple[Piece, ...], bool]:
    """맨 앞 include 접두사가 리터럴이 아니면 떼어 내고 base 앵커로 표시한다.

    `path(settings.BASE_PATH, include(...))`처럼 배포 설정이 정하는 접두사는 그 뒤 템플릿이 "알 수 없는 base 뒤"라는
    뜻이다(isthmus `pathAnchor: "base"`와 `unresolved-route-prefix:`). 그 앞 조각은 빈 리터럴(`""`, `re_path`의
    `"^"`)이나 언어 접두사만 허용한다. 앞에 리터럴 경로가 있으면 중간의 알 수 없는 조각은 base로 표현할 수
    없어 그대로 둔다(dynamic).

    Args:
        pieces: 루트부터의 조각.

    Returns:
        (정리한 조각, base 앵커인지).
    """
    for position, piece in enumerate(pieces):
        if piece.kind == "locale" or piece.text == "" or (piece.kind == "regex" and piece.text == "^"):
            continue
        if piece.text is None and not piece.endpoint:
            return (*pieces[:position], *pieces[position + 1 :]), True
        break
    return pieces, False


class _EntryKeys:
    """패턴 항목에 내용이 같으면 같은 번호를 매긴다.

    `urlpatterns *= 64`는 목록의 자리마다 다른 사본을 둔다(`urlconf._repeated`). 사본은 뷰 식·DRF 연결을 함께 쓰지만
    include의 하위 튜플은 나중에 바뀐 목록을 다시 실으면서(`_IncludeSwapper`) 사본마다 새로 만들어진다. 객체의
    정체로는 같은 선언인지 알 수 없으므로 내용으로 가린다: 끝점은 조각·모듈·뷰 식·위치·조건부 여부·DRF 연결,
    include는 조각·조건부 여부·하위 항목의 번호열이다. 하위 목록을 값으로 비교하지 않고 번호로 줄여 두므로
    다이아몬드 include에서도 항목마다 한 번만 계산한다. 번호를 매긴 항목은 붙잡아 두어 `id`가 다시 쓰이지 않게 한다.
    """

    def __init__(self) -> None:
        """빈 번호표를 만든다."""
        self._numbers: dict[object, int] = {}
        self._known: dict[int, tuple[Entry, int]] = {}

    def number(self, entry: Entry) -> int:
        """항목의 내용 번호를 돌려준다. 깊은 include에서도 스택이 넘치지 않게 명시적 스택으로 내려간다.

        Args:
            entry: 항목.

        Returns:
            내용이 같은 항목끼리 같은 번호.
        """
        pending = [entry]
        while pending:
            current = pending[-1]
            if id(current) in self._known:
                pending.pop()
                continue
            content: object = current
            if isinstance(current, Include):
                missing = [child for child in current.children if id(child) not in self._known]
                if missing:
                    pending.extend(missing)
                    continue
                children = tuple(self._known[id(child)][1] for child in current.children)
                content = ("include", current.piece, current.conditional, children)
            elif isinstance(current, Endpoint):
                view, drf = id(current.view), id(current.drf)
                content = ("endpoint", current.piece, current.module, view, current.location, current.conditional, drf)
            self._known[id(current)] = (current, self._numbers.setdefault(content, len(self._numbers)))
            pending.pop()
        return self._known[id(entry)][1]

    def distinct(self, entries: tuple[Entry, ...]) -> Iterator[Entry]:
        """한 목록 안에서 내용이 같은 항목을 처음 한 번만 낸다.

        Django는 먼저 맞는 패턴을 쓰므로 뒤의 같은 패턴은 닿지 않는다. 되풀이한 만큼 같은 사실·한계를 거듭 내지
        않는다.

        Args:
            entries: 항목 목록.

        Yields:
            처음 나온 항목.
        """
        seen: set[int] = set()
        for entry in entries:
            number = self.number(entry)
            if number not in seen:
                seen.add(number)
                yield entry


def _flatten(
    entries: tuple[Entry, ...], pieces: tuple[Piece, ...], conditional: bool, budget: _FlattenBudget
) -> Iterator[_Flat]:
    """URL 패턴 트리를 깊이 우선(등록 순서)으로 편다.

    같은 모듈을 여러 경로로 include하면(다이아몬드) 걷는 걸음 수가 include 깊이의 지수로 늘 수 있다. 같은 하위 목록을
    두 번째부터 펴는 동안 지난 걸음은 낸 항목뿐 아니라 다시 들어간 include까지 예산(`_FlattenBudget`)에서 빼고, 예산이
    떨어지면 멈춘다(호출자가 한계를 낸다). 낸 항목만 세면 말단이 빈 목록인 다이아몬드는 아무것도 내지 않으면서 2^깊이
    걸음을 걷는다. 재귀 대신 명시적 스택을 써 깊은 include에서도 스택이 넘치지 않는다. 한 목록에 내용이 같은 항목이
    여러 번 들어 있으면(`urlpatterns *= 2`) 한 번만 편다(`_EntryKeys.distinct`).

    Args:
        entries: 항목 목록.
        pieces: 지금까지의 접두사 조각.
        conditional: 상위가 조건부인지.
        budget: 반복 펼침 예산.

    Yields:
        편 항목.
    """
    pending: list[tuple[Iterator[Entry], tuple[Piece, ...], bool, bool]] = [
        (budget.keys.distinct(entries), pieces, conditional, False)
    ]
    while pending:
        iterator, prefix, outer, repeated = pending[-1]
        entry = next(iterator, None)
        if entry is None:
            pending.pop()
            continue
        budget.visited += 1
        is_conditional = outer or entry.conditional
        if isinstance(entry, Include):
            again = repeated or budget.seen_before(entry)
            if again and not budget.spend():
                return
            pending.append((budget.keys.distinct(entry.children), (*prefix, entry.piece), is_conditional, again))
            continue
        if repeated and not budget.spend():
            return
        if isinstance(entry, Endpoint):
            yield _Flat((*prefix, entry.piece), entry, is_conditional)
        else:
            yield _Flat(prefix, entry, is_conditional)


def _regex_alternatives(piece: Piece, regex: str) -> list[Skeleton]:
    """조각의 정규식을 토큰열 대안으로 바꾼다.

    `path()`는 `search`로 맞추고, `re_path()` endpoint는 원문이 `$`로 끝나면 `fullmatch`로 맞춘다
    (`RegexPattern.match`).

    Args:
        piece: 경로 조각.
        regex: 조각의 정규식(`_Context._piece_regex`).

    Returns:
        토큰열 대안.

    Raises:
        Unconvertible: 확정할 수 없을 때.
    """
    fullmatch = piece.kind != "route" and piece.endpoint and regex.endswith("$")
    return list(convert_regex(regex, endpoint=piece.endpoint, anchored_by_fullmatch=fullmatch).alternatives)


def _cross(left: list[Skeleton], right: list[Skeleton]) -> list[Skeleton]:
    """두 조각의 토큰열 대안을 모두 잇는다.

    Args:
        left: 앞 대안.
        right: 뒤 대안.

    Returns:
        이은 대안.

    Raises:
        ExpansionCapped: 16개를 넘을 때.
    """
    if len(left) * len(right) > 16:
        raise ExpansionCapped("URL pattern alternatives expand to more than 16 templates")
    return [first + second for first in left for second in right]


def _boundary_prefix(template: str) -> str:
    """템플릿을 세그먼트 경계 접두사로 자른다(`/admin/` → `/admin`, `/api` 뒤 이어 붙는 조각이면 `/`).

    Args:
        template: include 접두사 템플릿.

    Returns:
        `/`로 끝나지 않는 접두사(루트는 `/`).
    """
    trimmed = template[:-1] if template.endswith("/") else template[: template.rfind("/")]
    return trimmed or "/"
