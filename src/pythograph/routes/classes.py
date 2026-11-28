"""클래스 기반 뷰의 정적 분석: 상속 사슬, 정의된 메서드, 클래스 속성, 알려진 프레임워크 기반 클래스.

프로젝트 클래스는 소스에서, 알려진 프레임워크 클래스(Django generic view·`django.contrib.auth.views`, DRF generic
view·viewset·mixin, Flask `View`·`MethodView`)는 아래 표에서 메서드를 얻는다. 표의 값은 설치한 패키지를
직접 조사해 확인했다(Django 5.2.17, djangorestframework 3.18.1, Flask 3.1.3 — `docs/HTTP-ROUTES.md`).
표에 없는 외부 기반 클래스가 있으면 메서드 집합을 확정할 수 없다(`unknown_bases`).

클래스 속성 값(`ClassInfo.attributes`)은 파이썬이 클래스 사전을 만드는 대로 읽는다: 본문 맨 위 문장은 차례로 모두
실행되므로 같은 이름을 묶는 마지막 맨 위 문장이 값을 정하고, 사슬에서는 먼저 나오는 클래스가 이긴다. 그 문장이 블록 안
대입·누적 대입·`del` 같은 다른 묶음이거나 이름을 `global`로 선언했거나 이름공간 쓰기가 있으면 값을 모른다고 본다
(`class_body_values`).
"""

from __future__ import annotations

import ast
import weakref
from collections.abc import Mapping
from dataclasses import dataclass, field

from pythograph.routes.class_body import (
    NAMESPACE_WRITES,
    irregular_names,
    scope_declarations,
    statement_irregular_names,
)
from pythograph.source.evaluate import literal_value
from pythograph.source.symbols import ExternalSymbol, ProjectSymbol, Symbol, SymbolTable

#: 상속 사슬을 따라가는 최대 깊이다.
MAX_CLASS_DEPTH = 32

#: 클래스 하나를 분석하며 같은 (클래스, 깊이)를 다시 펴는 횟수의 상한이다. 정적 상속 순환이 있으면 같은 클래스·깊이도
#: 지나온 경로에 따라 순환 가드가 다른 결과를 내 기억한 결과를 쓸 수 없고 다시 편다. 경로 수만큼 다시 펴는 순환 격자를
#: 막는 상한이며, 넘으면 남은 기반을 해석 실패로 둔다. 실제 계층의 순환은 이름을 가린 기반(`class View(View)`, 자기
#: 자신으로 풀린다) 정도라 다시 펴는 일이 거의 없다.
MAX_RELINEARIZATIONS = 1024

#: 프레임워크 클래스 표의 항목: (종류, 정의한 이름).
_FrameworkClass = tuple[str, frozenset[str]]

#: 펼친 상속 사슬의 항목: 프로젝트 클래스, 외부 클래스, 해석 실패(None).
_Entry = ProjectSymbol | ExternalSymbol | None

#: 클래스 속성 하나의 묶음: (정의한 모듈 경로, 값 식). 값을 정적으로 읽을 수 없게 묶였으면 값 식이 None이다.
AttributeBinding = tuple[str, ast.expr | None]

#: 클래스 정의 → `class_body_values` 결과다. 같은 클래스가 여러 등록의 사슬에 나와도 본문을 한 번만 걷는다(사슬 깊이
#: 30인 클래스 6,000개를 모두 등록하면 본문 판정이 등록 수 × 깊이만큼 돈다). 구문 트리가 사라지면 항목도 사라진다(약한
#: 참조).
_BODY_VALUES: weakref.WeakKeyDictionary[ast.ClassDef, Mapping[str, ast.expr | None]] = weakref.WeakKeyDictionary()


def _entry(kind: str, *names: str) -> _FrameworkClass:
    """표 항목을 만든다.

    Args:
        kind: 뷰 종류(`django-view`·`drf-apiview`·`drf-viewset`·`drf-mixin`·`flask-view`·
            `flask-methodview`·`mixin`).
        names: 클래스가 정의한 메서드 이름.

    Returns:
        표 항목.
    """
    return kind, frozenset(names)


#: Django `django.views.generic` 계열 클래스(마지막 이름 기준)와 정의한 핸들러다.
DJANGO_VIEW_CLASSES: dict[str, _FrameworkClass] = {
    "View": _entry("django-view", "options"),
    "TemplateView": _entry("django-view", "get", "options"),
    "RedirectView": _entry("django-view", "get", "head", "post", "options", "delete", "put", "patch"),
    "ListView": _entry("django-view", "get", "options"),
    "DetailView": _entry("django-view", "get", "options"),
    "FormView": _entry("django-view", "get", "post", "put", "options"),
    "CreateView": _entry("django-view", "get", "post", "put", "options"),
    "UpdateView": _entry("django-view", "get", "post", "put", "options"),
    "DeleteView": _entry("django-view", "get", "post", "delete", "options"),
    "ArchiveIndexView": _entry("django-view", "get", "options"),
    "YearArchiveView": _entry("django-view", "get", "options"),
    "MonthArchiveView": _entry("django-view", "get", "options"),
    "WeekArchiveView": _entry("django-view", "get", "options"),
    "DayArchiveView": _entry("django-view", "get", "options"),
    "TodayArchiveView": _entry("django-view", "get", "options"),
    "DateDetailView": _entry("django-view", "get", "options"),
    "BaseDetailView": _entry("django-view", "get", "options"),
    "BaseListView": _entry("django-view", "get", "options"),
    "ProcessFormView": _entry("django-view", "get", "post", "put", "options"),
    "BaseFormView": _entry("django-view", "get", "post", "put", "options"),
    "BaseCreateView": _entry("django-view", "get", "post", "put", "options"),
    "BaseUpdateView": _entry("django-view", "get", "post", "put", "options"),
    "BaseDeleteView": _entry("django-view", "get", "post", "delete", "options"),
    "BaseDateListView": _entry("django-view", "get", "options"),
    "BaseArchiveIndexView": _entry("django-view", "get", "options"),
    "BaseYearArchiveView": _entry("django-view", "get", "options"),
    "BaseMonthArchiveView": _entry("django-view", "get", "options"),
    "BaseWeekArchiveView": _entry("django-view", "get", "options"),
    "BaseDayArchiveView": _entry("django-view", "get", "options"),
    "BaseTodayArchiveView": _entry("django-view", "get", "options"),
    "BaseDateDetailView": _entry("django-view", "get", "options"),
    "DeletionMixin": _entry("mixin", "post", "delete"),
}

#: Django `django.contrib.auth.views` 클래스와 정의한(물려받은) 핸들러다. Django 5.2.17 설치본에서 `hasattr`로 조사했다.
DJANGO_AUTH_VIEW_CLASSES: dict[str, _FrameworkClass] = {
    "LoginView": _entry("django-view", "get", "post", "put", "options"),
    "LogoutView": _entry("django-view", "get", "post", "options"),
    "PasswordChangeView": _entry("django-view", "get", "post", "put", "options"),
    "PasswordChangeDoneView": _entry("django-view", "get", "options"),
    "PasswordResetView": _entry("django-view", "get", "post", "put", "options"),
    "PasswordResetDoneView": _entry("django-view", "get", "options"),
    "PasswordResetConfirmView": _entry("django-view", "get", "post", "put", "options"),
    "PasswordResetCompleteView": _entry("django-view", "get", "options"),
}

#: 프레임워크 클래스가 선언한 `http_method_names`(외부 점 경로 → 소문자 동사)다. 사슬 앞의 프로젝트 선언이 이긴다.
#: Django 5.2.17 `LogoutView.http_method_names = ["post", "options"]`(GET 로그아웃 제거).
FRAMEWORK_HTTP_METHOD_NAMES: dict[str, tuple[str, ...]] = {
    "django.contrib.auth.views.LogoutView": ("post", "options"),
}

#: 핸들러를 정의하지 않고 dispatch 등만 바꾸는 알려진 믹스인(외부 점 경로)이다.
TRANSPARENT_MIXINS = frozenset(
    {
        "builtins.object",
        "object",
        "abc.ABC",
        "typing.Generic",
        "django.contrib.auth.mixins.LoginRequiredMixin",
        "django.contrib.auth.mixins.PermissionRequiredMixin",
        "django.contrib.auth.mixins.UserPassesTestMixin",
        "django.contrib.auth.mixins.AccessMixin",
        "django.contrib.auth.views.RedirectURLMixin",
        "django.contrib.auth.views.PasswordContextMixin",
        "django.contrib.messages.views.SuccessMessageMixin",
        "django.views.generic.base.ContextMixin",
        "django.views.generic.base.TemplateResponseMixin",
        "django.views.generic.detail.SingleObjectMixin",
        "django.views.generic.list.MultipleObjectMixin",
        "django.views.generic.edit.FormMixin",
        "django.views.generic.edit.ModelFormMixin",
        "django.views.generic.detail.SingleObjectTemplateResponseMixin",
        "django.views.generic.list.MultipleObjectTemplateResponseMixin",
        "django.views.generic.dates.YearMixin",
        "django.views.generic.dates.MonthMixin",
        "django.views.generic.dates.WeekMixin",
        "django.views.generic.dates.DayMixin",
        "django.views.generic.dates.DateMixin",
    }
)

#: DRF 클래스(마지막 이름 기준)와 정의한 핸들러·action이다.
DRF_CLASSES: dict[str, _FrameworkClass] = {
    "APIView": _entry("drf-apiview", "options"),
    "GenericAPIView": _entry("drf-apiview", "options"),
    "CreateAPIView": _entry("drf-apiview", "post", "options"),
    "ListAPIView": _entry("drf-apiview", "get", "options"),
    "RetrieveAPIView": _entry("drf-apiview", "get", "options"),
    "DestroyAPIView": _entry("drf-apiview", "delete", "options"),
    "UpdateAPIView": _entry("drf-apiview", "put", "patch", "options"),
    "ListCreateAPIView": _entry("drf-apiview", "get", "post", "options"),
    "RetrieveUpdateAPIView": _entry("drf-apiview", "get", "put", "patch", "options"),
    "RetrieveDestroyAPIView": _entry("drf-apiview", "get", "delete", "options"),
    "RetrieveUpdateDestroyAPIView": _entry("drf-apiview", "get", "put", "patch", "delete", "options"),
    "ViewSetMixin": _entry("drf-viewset"),
    "ViewSet": _entry("drf-viewset", "options"),
    "GenericViewSet": _entry("drf-viewset", "options"),
    "ModelViewSet": _entry(
        "drf-viewset", "list", "create", "retrieve", "update", "partial_update", "destroy", "options"
    ),
    "ReadOnlyModelViewSet": _entry("drf-viewset", "list", "retrieve", "options"),
    "ListModelMixin": _entry("mixin", "list"),
    "CreateModelMixin": _entry("mixin", "create"),
    "RetrieveModelMixin": _entry("mixin", "retrieve"),
    "UpdateModelMixin": _entry("mixin", "update", "partial_update"),
    "DestroyModelMixin": _entry("mixin", "destroy"),
}

#: Flask 클래스 기반 뷰다.
FLASK_CLASSES: dict[str, _FrameworkClass] = {
    "View": _entry("flask-view"),
    "MethodView": _entry("flask-methodview"),
}

#: 알려진 프레임워크 클래스를 찾을 때 허용하는 모듈 접두사다.
_FRAMEWORK_MODULES = (
    ("django.views", DJANGO_VIEW_CLASSES),
    ("django.contrib.auth.views", DJANGO_AUTH_VIEW_CLASSES),
    ("rest_framework", DRF_CLASSES),
    ("flask.views", FLASK_CLASSES),
    ("flask.sansio.views", FLASK_CLASSES),
)


@dataclass(frozen=True)
class ActionInfo:
    """DRF `@action`으로 표시한 viewset 메서드.

    Attributes:
        name: 메서드 이름(action 이름).
        detail: 상세 경로인지. 확정하지 못하면 None.
        methods: 소문자 HTTP 동사 → 처리 함수 이름(`mapping`).
        url_path: 경로 조각(기본은 메서드 이름).
        location_node: 위치로 쓸 노드(`@action` 장식자).
        owner: 메서드를 정의한 프로젝트 클래스.
        complete: 인자를 모두 정적으로 읽었는지.
    """

    name: str
    detail: bool | None
    methods: dict[str, str]
    url_path: str | None
    location_node: ast.AST
    owner: ProjectSymbol
    complete: bool


@dataclass
class ClassInfo:
    """클래스 하나의 분석 결과.

    Attributes:
        symbol: 분석한 클래스(프로젝트 또는 외부).
        names: 상속 사슬 전체에서 정의한 메서드·속성 이름.
        attributes: 속성 이름 → (정의한 모듈 경로, 값 식). 사슬에서 먼저 나오는 클래스가 이기고 한 본문에서는
            마지막 맨 위 묶음이 이긴다(`class_body_values`). 값을 읽을 수 없게 묶였으면 값 식이 None이다. 이름공간
            전체를 바꿀 수 있는 클래스(`NAMESPACE_WRITES` 키)부터는 더 넣지 않는다(`class_attribute`가 그 뒤 이름을
            모른다고 본다).
        kinds: 사슬에서 만난 프레임워크 뷰 종류.
        actions: DRF extra action 목록(사슬 순서).
        unknown_bases: 표에 없는 외부 기반 클래스나 해석하지 못한 기반이 있는지.
        chain: 프로젝트 클래스의 펼친 상속 사슬(첫 항목이 클래스 자신, 외부 클래스는 `ExternalSymbol`, 해석 실패는
            None, 외부 클래스를 분석하면 빈 튜플). 속성 조회 순서를 따지는 호출자가 사슬을 다시 펴지 않도록 남긴다. 위
            결과를 만든 부산물이라 비교에 넣지 않는다.
        order_known: 사슬 순서를 C3 선형화로 정했는지(병합에 실패한 모순 계층이면 False, 속성은 모두 모른다).
    """

    symbol: ProjectSymbol | ExternalSymbol
    names: set[str] = field(default_factory=set)
    attributes: dict[str, AttributeBinding] = field(default_factory=dict)
    kinds: set[str] = field(default_factory=set)
    actions: list[ActionInfo] = field(default_factory=list)
    unknown_bases: bool = False
    chain: tuple[_Entry, ...] = field(default=(), compare=False)
    order_known: bool = field(default=True, compare=False)


def framework_class(dotted: str) -> _FrameworkClass | None:
    """외부 점 경로가 알려진 프레임워크 클래스면 표 항목을 돌려준다.

    Args:
        dotted: 외부 점 경로(`rest_framework.generics.ListAPIView` 등 재수출 표기 포함).

    Returns:
        표 항목 또는 None.
    """
    name = dotted.rsplit(".", 1)[-1]
    for prefix, table in _FRAMEWORK_MODULES:
        if (dotted == prefix or dotted.startswith(prefix + ".")) and name in table:
            return table[name]
    return None


def analyze_class(symbols: SymbolTable, symbol: Symbol | None) -> ClassInfo | None:
    """클래스의 상속 사슬을 따라 메서드·속성·action을 모은다.

    Args:
        symbols: 이름 해석기.
        symbol: 클래스 해석 결과.

    Returns:
        분석 결과, 클래스가 아니면 None.
    """
    if isinstance(symbol, ExternalSymbol):
        info = ClassInfo(symbol=symbol)
        _add_external(info, symbol.dotted)
        return info
    if not isinstance(symbol, ProjectSymbol) or not isinstance(symbol.node, ast.ClassDef):
        return None
    order = _Linearizer(symbols).order(symbol)
    return info_from_chain(symbols, symbol, order.entries, order.consistent)


def info_from_chain(
    symbols: SymbolTable, symbol: ProjectSymbol, chain: tuple[_Entry, ...], consistent: bool
) -> ClassInfo:
    """펼친 사슬에서 분석 결과를 만든다.

    사슬 순서를 정하지 못했으면(C3 병합 실패) 속성 조회가 어느 클래스에서 멈출지 모르므로 모든 속성을 모른다고 둔다
    (`NAMESPACE_WRITES` 키). 투명하지 않은 외부 클래스나 해석하지 못한 기반을 지나면 그 뒤 프로젝트 클래스가 묶은
    속성은 그 외부 클래스(또는 그 기반)가 먼저 정의할 수 있어 모른다(Django `View.http_method_names`, DRF
    `GenericAPIView`의 lookup 속성, Werkzeug 변환기의 `regex`). 외부 클래스의 기반은 그 외부 클래스보다 뒤에 오므로 그
    앞의 프로젝트 클래스는 가리지 않는다.

    Args:
        symbols: 이름 해석기.
        symbol: 분석한 프로젝트 클래스.
        chain: 펼친 상속 사슬(첫 항목이 클래스 자신).
        consistent: 사슬 순서를 C3로 정했는지.

    Returns:
        분석 결과.
    """
    info = ClassInfo(symbol=symbol, chain=chain, order_known=consistent)
    if not consistent:
        info.attributes[NAMESPACE_WRITES] = (symbol.path, None)
    shadowed = False
    for entry in chain:
        if isinstance(entry, ProjectSymbol):
            _add_project(symbols, info, entry, shadowed)
        elif isinstance(entry, ExternalSymbol):
            _add_external(info, entry.dotted)
            shadowed = shadowed or shadows_attributes(entry.dotted)
        else:
            info.unknown_bases = True
            shadowed = True
    return info


def shadows_attributes(dotted: str) -> bool:
    """외부 클래스가 뒤 프로젝트 클래스의 속성을 가릴 수 있는지 본다.

    투명한 믹스인(`TRANSPARENT_MIXINS`)과 표의 `mixin` 종류(`DeletionMixin`, DRF `ListModelMixin` 등), `ViewSetMixin`은
    `http_method_names`·lookup 속성·`regex`를 정의하지 않는다(설치본 조사). 그 밖의 외부 클래스는 정의할 수 있다고 본다.

    Args:
        dotted: 외부 점 경로.

    Returns:
        가릴 수 있으면 True.
    """
    if dotted in TRANSPARENT_MIXINS:
        return False
    known = framework_class(dotted)
    return known is None or (known[0] != "mixin" and dotted.rsplit(".", 1)[-1] != "ViewSetMixin")


@dataclass(frozen=True)
class _Order:
    """상속 사슬 한 단계를 펼친 결과와 그 결과가 기댄 순환 가드 판정.

    순환 가드는 지금 펴는 경로의 조상을 건너뛰므로, 같은 클래스·깊이라도 정적 상속 순환이 있으면 지나온 경로에 따라
    결과가 다르다. 펼치며 가드를 확인한 클래스 id와 그중 조상이라 건너뛴 id를 함께 남겨, 다른 경로에서도 판정이 같을
    때만 결과를 다시 쓴다.

    Attributes:
        entries: 펼친 클래스 목록(해석 실패는 None).
        checked: 펼치며 순환 가드를 확인한 클래스 id.
        skipped: checked 중 이 단계 바깥(조상)이라 건너뛴 id.
        consistent: 이 단계와 그 아래 모든 단계의 C3 병합이 성공했는지.
    """

    entries: tuple[_Entry, ...]
    checked: frozenset[str] = frozenset()
    skipped: frozenset[str] = frozenset()
    consistent: bool = True


#: 해석 실패 하나로 끝나는 펼침이다(깊이 상한을 넘었거나 다시 펴는 상한을 넘었다).
_UNKNOWN_ORDER = _Order((None,))

#: 이름 해석기 → (클래스, 깊이) → 펼친 결과다. 한 추출의 여러 `analyze_class` 호출이 함께 쓴다(약한 참조).
_ORDERS: weakref.WeakKeyDictionary[SymbolTable, dict[tuple[ProjectSymbol, int], _Order]] = weakref.WeakKeyDictionary()


class _Linearizer:
    """상속 사슬을 파이썬처럼 C3 선형화로 편다(외부 클래스와 해석 실패는 기반을 모르는 잎 하나로 본다).

    병합에 실패하면(파이썬은 클래스를 만들 때 TypeError를 낸다) 왼쪽 우선 깊이 우선으로 펴고 뒤에 다시 나오는 클래스는
    뒤쪽 위치만 남긴 근사 순서를 쓰고 순서를 모른다고 표시한다. 기반마다 사슬을 다시 펴면 같은 두 부모를 물려받는
    다이아몬드 격자가 깊이 d에서 2^d번 재귀하므로 (클래스, 깊이)마다 결과를 기억한다. 깊이가 키에 있는 이유는
    MAX_CLASS_DEPTH 절단이 깊이에 따라 다른 결과를 내기 때문이다. 계산기는 `analyze_class` 호출 하나 동안 쓰고, 기반이
    둘 이상인 클래스(C3 병합이 드는 곳)의 결과는 같은 이름 해석기의 호출들이 함께 쓴다(`_ORDERS`, 다이아몬드 격자의 모든
    클래스를 등록해도 병합을 다시 하지 않는다). 기억한 결과는 순환 가드 판정이 지금 경로와 같을 때만 다시 쓰므로 다른
    클래스에서 시작한 경로에서도 맞다. 단일 상속 사슬은 함께 쓰지 않는다(깊이마다 다른 키가 쌓이기만 한다).
    """

    def __init__(self, symbols: SymbolTable) -> None:
        """계산기를 만든다.

        Args:
            symbols: 이름 해석기.
        """
        self.symbols = symbols
        self._memo: dict[tuple[ProjectSymbol, int], _Order] = {}
        self._shared = _ORDERS.setdefault(symbols, {})
        self._active: set[str] = set()
        self._relinearized = 0
        self._exhausted = False

    def order(self, symbol: ProjectSymbol) -> _Order:
        """클래스의 상속 사슬을 펼친다.

        Args:
            symbol: 시작 클래스.

        Returns:
            펼친 결과(클래스 목록과 C3로 정했는지).
        """
        return self._linearize(symbol, 0)

    def _linearize(self, symbol: ProjectSymbol, depth: int) -> _Order:
        """클래스 하나의 사슬을 편다. 같은 클래스·깊이를 순환 가드 판정이 같은 경로에서 다시 만나면 기억한 결과를 쓴다.

        Args:
            symbol: 클래스.
            depth: 현재 깊이.

        Returns:
            펼친 결과. 깊이 상한을 넘으면 해석 실패 하나, 지금 경로의 조상이면 빈 결과다(순환 방지).
        """
        if depth > MAX_CLASS_DEPTH:
            return _UNKNOWN_ORDER
        if symbol.id in self._active:
            return _Order((), frozenset({symbol.id}), frozenset({symbol.id}))
        key = (symbol, depth)
        remembered = self._memo.get(key) or self._shared.get(key)
        if remembered is not None and self._still_applies(remembered):
            return remembered
        if not self._may_expand(again=remembered is not None):
            return _UNKNOWN_ORDER
        order = self._expand(symbol, depth)
        if not self._exhausted:
            self._memo[key] = order
            if isinstance(symbol.node, ast.ClassDef) and len(symbol.node.bases) > 1:
                self._shared[key] = order
        return order

    def _still_applies(self, remembered: _Order) -> bool:
        """기억한 결과가 지금 경로에서도 같은지 본다(가드를 확인한 클래스 중 지금 조상인 것이 그때와 같은지).

        Args:
            remembered: 기억한 결과.

        Returns:
            같으면 True.
        """
        return {name for name in self._active if name in remembered.checked} == remembered.skipped

    def _may_expand(self, again: bool) -> bool:
        """한 번 더 펼쳐도 되는지 정한다. 다시 펴는 횟수가 상한을 넘으면 그 뒤로는 어떤 클래스도 펴지 않는다.

        Args:
            again: 같은 클래스·깊이를 다시 펴는지.

        Returns:
            펼쳐도 되면 True.
        """
        if again and not self._exhausted:
            self._relinearized += 1
            self._exhausted = self._relinearized > MAX_RELINEARIZATIONS
        return not self._exhausted

    def _expand(self, symbol: ProjectSymbol, depth: int) -> _Order:
        """클래스 본문의 기반을 차례로 펼쳐 잇는다.

        Args:
            symbol: 클래스.
            depth: 현재 깊이.

        Returns:
            펼친 결과.
        """
        node = symbol.node
        assert isinstance(node, ast.ClassDef)
        parts = [_Order((symbol,), frozenset({symbol.id}))]
        self._active.add(symbol.id)
        try:
            parts += [self._base(symbol, base, depth) for base in node.bases]
        finally:
            self._active.discard(symbol.id)
        return _joined(parts, symbol.id)

    def _base(self, symbol: ProjectSymbol, base: ast.expr, depth: int) -> _Order:
        """기반 식 하나를 펼친다: 프로젝트 클래스면 그 사슬, 외부 클래스면 그것 하나, 모르면 해석 실패 하나.

        Args:
            symbol: 기반을 적은 클래스.
            base: 기반 식.
            depth: 기반을 적은 클래스의 깊이.

        Returns:
            펼친 결과.
        """
        resolved = self.symbols.resolve_expr(symbol.path, base)
        if isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef):
            return self._linearize(resolved, depth + 1)
        return _Order((resolved if isinstance(resolved, ExternalSymbol) else None,))


def _joined(parts: list[_Order], own: str) -> _Order:
    """클래스 자신과 기반들의 펼친 결과를 C3로 잇는다(`L[C] = C + merge(L[B1], …, L[Bn], [B1, …, Bn])`).

    자기 id에서 걸린 가드는 그 클래스 안쪽 순환이라 바깥 경로 판정(`skipped`)에서 뺀다. 병합에 실패하면 근사 순서
    (`_keep_last`)와 순서를 모른다는 표시를 남긴다.

    Args:
        parts: 자신, 기반 순서의 펼친 결과.
        own: 클래스 id.

    Returns:
        이은 결과.
    """
    bases = [list(part.entries) for part in parts[1:]]
    merged = _merged_bases(bases)
    consistent = merged is not None and all(part.consistent for part in parts)
    if merged is None:
        entries = _keep_last([entry for part in parts for entry in part.entries])
    else:
        entries = [*parts[0].entries, *merged]
    checked = frozenset(name for part in parts for name in part.checked)
    skipped = frozenset(name for part in parts for name in part.skipped if name != own)
    return _Order(tuple(entries), checked, skipped, consistent)


def _merged_bases(bases: list[list[_Entry]]) -> list[_Entry] | None:
    """기반 사슬들을 C3로 병합한다. 기반이 하나이거나 기반 사슬끼리 겹치는 클래스가 없으면 차례로 이은 것과 같다.

    Args:
        bases: 기반들의 선형화.

    Returns:
        병합 결과, 병합할 수 없으면 None.
    """
    if len(bases) <= 1:
        return bases[0] if bases else []
    flat = [entry for sequence in bases for entry in sequence]
    keys = [_class_key(entry) for entry in flat]
    return flat if len(set(keys)) == len(keys) else _c3_merge([*bases, _heads(bases)])


def _heads(bases: list[list[_Entry]]) -> list[_Entry]:
    """C3 병합의 기반 목록을 만든다. 해석 실패는 서로 다른 모르는 클래스일 수 있어 마지막 하나만 남긴다.

    같은 클래스를 두 번 적은 기반(`class E(C, D, C)`)은 그대로 두어 병합이 실패한다(파이썬도 TypeError다).

    Args:
        bases: 기반들의 선형화(순환 가드로 빈 것 포함).

    Returns:
        기반 목록.
    """
    heads = [sequence[0] for sequence in bases if sequence]
    last_unknown = max((index for index, head in enumerate(heads) if head is None), default=-1)
    return [head for index, head in enumerate(heads) if head is not None or index == last_unknown]


def _c3_merge(sequences: list[list[_Entry]]) -> list[_Entry] | None:
    """C3 병합: 어느 목록의 꼬리에도 없는 첫 머리를 차례로 고른다. 고를 머리가 없으면 None이다.

    해석 실패(None)는 하나의 잎으로 본다. 꼬리 등장 수를 세어 두고 머리가 바뀔 때만 고쳐 목록 길이 합 × 목록 수에
    끝난다.

    Args:
        sequences: 기반들의 선형화와 기반 목록.

    Returns:
        병합한 목록, 병합할 수 없으면 None.
    """
    pending = [sequence for sequence in sequences if sequence]
    tails: dict[str | None, int] = {}
    for sequence in pending:
        for entry in sequence[1:]:
            key = _class_key(entry)
            tails[key] = tails.get(key, 0) + 1
    positions = [0] * len(pending)
    merged: list[_Entry] = []
    while True:
        alive = [index for index, sequence in enumerate(pending) if positions[index] < len(sequence)]
        if not alive:
            return merged
        free = [index for index in alive if not tails.get(_class_key(pending[index][positions[index]]))]
        if not free:
            return None
        chosen = pending[free[0]][positions[free[0]]]
        merged.append(chosen)
        key = _class_key(chosen)
        for index in alive:
            sequence = pending[index]
            if _class_key(sequence[positions[index]]) == key:
                positions[index] += 1
                if positions[index] < len(sequence):
                    tails[_class_key(sequence[positions[index]])] -= 1


def _keep_last(order: list[_Entry]) -> list[_Entry]:
    """같은 클래스가 여러 번 나오면 마지막 위치만 남긴다. 해석 실패(None)도 마지막 하나만 남긴다.

    `analyze_class`는 None을 만나면 표식(`unknown_bases`)만 켜므로 None의 개수·위치는 결과를 바꾸지 않는다. None을 모두
    남기면 해석 실패가 있는 다이아몬드 격자에서 단계마다 두 배로 불어난다. 뒤에서부터 한 번 훑어 길이에 선형이다.

    Args:
        order: 펼친 목록.

    Returns:
        정리한 목록.
    """
    seen: set[str | None] = set()
    kept: list[_Entry] = []
    for entry in reversed(order):
        key = _class_key(entry)
        if key not in seen:
            seen.add(key)
            kept.append(entry)
    kept.reverse()
    return kept


def _class_key(entry: ProjectSymbol | ExternalSymbol | None) -> str | None:
    """중복 판정용 키를 만든다.

    Args:
        entry: 클래스.

    Returns:
        키 또는 None.
    """
    if isinstance(entry, ProjectSymbol):
        return entry.id
    if isinstance(entry, ExternalSymbol):
        return entry.dotted
    return None


def _add_external(info: ClassInfo, dotted: str) -> None:
    """외부 기반 클래스의 이름을 표에서 더한다. 표에 없으면 확정 불가로 표시한다.

    Args:
        info: 채울 결과.
        dotted: 외부 점 경로.
    """
    if dotted in TRANSPARENT_MIXINS:
        return
    known = framework_class(dotted)
    if known is None:
        info.unknown_bases = True
        return
    kind, names = known
    info.kinds.add(kind)
    info.names.update(names)
    methods = FRAMEWORK_HTTP_METHOD_NAMES.get(dotted)
    if methods is not None and NAMESPACE_WRITES not in info.attributes:
        value = ast.List(elts=[ast.Constant(method) for method in methods], ctx=ast.Load())
        info.attributes.setdefault("http_method_names", (dotted, value))


def _add_project(symbols: SymbolTable, info: ClassInfo, symbol: ProjectSymbol, shadowed: bool = False) -> None:
    """프로젝트 클래스 본문의 메서드·속성·action을 더한다.

    Args:
        symbols: 이름 해석기.
        info: 채울 결과.
        symbol: 프로젝트 클래스.
        shadowed: 사슬에서 이 클래스 앞에 속성을 가릴 수 있는 외부 클래스·해석 실패가 있는지(그러면 이 클래스가 처음
            묶는 속성의 값을 모른다).
    """
    node = symbol.node
    assert isinstance(node, ast.ClassDef)
    for statement in node.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            info.names.add(statement.name)
            action = _action_info(symbols, symbol, statement)
            if action is not None and all(existing.name != action.name for existing in info.actions):
                info.actions.append(action)
            _merge_mapping(symbols, info, symbol, statement)
        for name, _ in _class_assignments(statement):
            info.names.add(name)
    if NAMESPACE_WRITES not in info.attributes:
        for name, value in class_body_values(node).items():
            info.attributes.setdefault(name, (symbol.path, None if shadowed else value))


def class_body_values(node: ast.ClassDef) -> Mapping[str, ast.expr | None]:
    """클래스 본문이 클래스 사전에 남기는 이름과 그 값 식을 구한다(파이썬이 본문을 실행한 뒤의 사전).

    본문 맨 위 문장은 차례로 모두 실행되므로 이름마다 그 이름을 묶는 마지막 맨 위 문장이 값을 정한다: 이름 대입(값 있는
    주석 대입 포함)이면 그 값 식, 함수·클래스 정의면 리터럴이 아닌 값(None)이다. 그 문장이 블록 안 대입·누적 대입·`del`·
    풀어 쓰는 대입·바다코끼리·import 같은 다른 묶음(`statement_irregular_names`)이면 실행 경로에 따라 남는 값이 달라
    None이다. 앞 문장의 다른 묶음은 뒤의 맨 위 대입이 덮는다. `global`·`nonlocal`로 선언한 이름은 묶음이 클래스 사전에
    가지 않으므로 위치와 무관하게 None이고, 이름공간 전체를 바꿀 수 있는 호출(`vars()`·`locals()`·`exec`)이 있으면 그
    결과를 붙잡아 뒤에 쓸 수 있으므로 모든 이름이 None이고 `NAMESPACE_WRITES` 키도 넣는다(어떤 이름이든 모른다). 값 식이
    본문이 묶는 이름을 읽으면(`P = "…"; regex = P`) 클래스 사전의 그 이름이 모듈 이름을 가리므로 모듈 수준에서 평가하는
    상수 평가기가 다른 값을 읽을 수 있어 None이다.

    결과는 클래스 정의마다 기억하므로 고치지 않는다.

    Args:
        node: 클래스 정의.

    Returns:
        이름 → 값 식(정적으로 읽을 수 없으면 None).
    """
    remembered = _BODY_VALUES.get(node)
    if remembered is None:
        remembered = _BODY_VALUES[node] = _body_values(node)
    return remembered


def _body_values(node: ast.ClassDef) -> dict[str, ast.expr | None]:
    """`class_body_values`의 본체다(기억하지 않고 본문을 걷는다).

    Args:
        node: 클래스 정의.

    Returns:
        이름 → 값 식(정적으로 읽을 수 없으면 None).
    """
    values: dict[str, ast.expr | None] = {}
    for statement in node.body:
        for name, value in _class_assignments(statement):
            values[name] = value
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            values[statement.name] = None
        for name in statement_irregular_names(statement):
            values[name] = None
    if NAMESPACE_WRITES in values:
        return dict.fromkeys(values)
    for name in scope_declarations(node):
        values[name] = None
    bound = frozenset(values)
    for name, expression in values.items():
        if expression is not None and any(
            isinstance(item, ast.Name) and item.id in bound for item in ast.walk(expression)
        ):
            values[name] = None
    return values


def _class_assignments(statement: ast.stmt) -> list[tuple[str, ast.expr]]:
    """클래스 본문 대입문의 (이름, 값)을 돌려준다.

    Args:
        statement: 클래스 본문 문장.

    Returns:
        (이름, 값 식) 목록.
    """
    if isinstance(statement, ast.Assign):
        return [(target.id, statement.value) for target in statement.targets if isinstance(target, ast.Name)]
    if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name) and statement.value:
        return [(statement.target.id, statement.value)]
    return []


def _action_info(
    symbols: SymbolTable, owner: ProjectSymbol, function: ast.FunctionDef | ast.AsyncFunctionDef
) -> ActionInfo | None:
    """`@action(...)` 장식자를 읽는다.

    DRF `rest_framework/decorators.py` `action`: `methods` 기본 `["get"]`, `url_path` 기본 함수 이름,
    `detail`은 필수다. 동사는 소문자로 `mapping`에 들어간다.

    Args:
        symbols: 이름 해석기.
        owner: 메서드를 정의한 클래스.
        function: 메서드 정의.

    Returns:
        action 정보, `@action`이 아니면 None.
    """
    for decorator in function.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        target = call.func if call is not None else decorator
        resolved = symbols.resolve_expr(owner.path, target)
        if not isinstance(resolved, ExternalSymbol) or resolved.dotted not in (
            "rest_framework.decorators.action",
            "rest_framework.decorators.detail_route",
        ):
            continue
        return _read_action(owner, function, decorator, call)
    return None


def _read_action(
    owner: ProjectSymbol, function: ast.FunctionDef | ast.AsyncFunctionDef, decorator: ast.expr, call: ast.Call | None
) -> ActionInfo:
    """`@action` 호출 인자를 정적으로 읽는다.

    Args:
        owner: 메서드를 정의한 클래스.
        function: 메서드 정의.
        decorator: 장식자 식.
        call: 장식자 호출(인자 없는 장식자면 None).

    Returns:
        action 정보.
    """
    keywords = {keyword.arg: keyword.value for keyword in (call.keywords if call else []) if keyword.arg}
    complete = call is not None and not call.args and all(keyword.arg for keyword in call.keywords)
    detail = literal_value(keywords.get("detail"))
    methods_value = literal_value(keywords.get("methods")) if "methods" in keywords else ["get"]
    url_path_value = literal_value(keywords.get("url_path")) if "url_path" in keywords else function.name
    if not isinstance(detail, bool):
        complete = False
    methods: dict[str, str] = {}
    if isinstance(methods_value, list) and all(isinstance(method, str) for method in methods_value):
        methods = {str(method).lower(): function.name for method in methods_value}
    else:
        complete = False
    if not isinstance(url_path_value, str):
        complete = False
    return ActionInfo(
        name=function.name,
        detail=detail if isinstance(detail, bool) else None,
        methods=methods,
        url_path=url_path_value if isinstance(url_path_value, str) else None,
        location_node=decorator,
        owner=owner,
        complete=complete,
    )


def _merge_mapping(
    symbols: SymbolTable, info: ClassInfo, owner: ProjectSymbol, function: ast.FunctionDef | ast.AsyncFunctionDef
) -> None:
    """`@<action>.mapping.<method>` 장식자로 추가한 동사를 해당 action에 더한다.

    Args:
        symbols: 이름 해석기.
        info: 채울 결과.
        owner: 정의한 클래스.
        function: 메서드 정의.
    """
    del symbols, owner
    for decorator in function.decorator_list:
        if (
            isinstance(decorator, ast.Attribute)
            and isinstance(decorator.value, ast.Attribute)
            and decorator.value.attr == "mapping"
            and isinstance(decorator.value.value, ast.Name)
        ):
            action_name = decorator.value.value.id
            for action in info.actions:
                if action.name == action_name:
                    action.methods[decorator.attr.lower()] = function.name


def class_chain(symbols: SymbolTable, symbol: ProjectSymbol) -> tuple[_Entry, ...]:
    """프로젝트 클래스의 상속 사슬을 `analyze_class`와 같은 순서로 돌려준다(첫 항목이 클래스 자신이다).

    속성 조회가 어느 클래스에서 멈추는지(외부 기반 클래스가 프로젝트 기반보다 앞서는지) 순서로 따져야 하는
    호출자가 쓴다.

    Args:
        symbols: 이름 해석기.
        symbol: 프로젝트 클래스(`ast.ClassDef` 노드).

    Returns:
        클래스 목록(외부 클래스는 `ExternalSymbol`, 해석 실패는 None).
    """
    return _Linearizer(symbols).order(symbol).entries


def own_assignment(node: ast.ClassDef, name: str) -> ast.expr | None:
    """클래스 본문이 직접 대입한 속성의 값 식을 돌려준다.

    본문은 위에서 아래로 실행되므로 같은 이름을 여러 번 대입하면 마지막 값이 클래스 사전에 남는다. 블록(`if`·`try`)
    안의 대입은 `analyze_class`처럼 보지 않는다.

    Args:
        node: 클래스 정의.
        name: 속성 이름.

    Returns:
        마지막 대입의 값 식, 본문이 대입하지 않으면 None.
    """
    found: ast.expr | None = None
    for statement in node.body:
        for target, value in _class_assignments(statement):
            if target == name:
                found = value
    return found


#: 만든 객체의 속성을 클래스 값과 다르게 둘 수 있는 생성 메서드다.
_CONSTRUCTORS = ("__init__", "__new__")

#: 이름을 계산해 속성을 쓰거나 코드를 실행할 수 있는 이름(함수 이름·속성 이름)이다.
_DYNAMIC_WRITERS = frozenset(
    {"setattr", "delattr", "__setattr__", "__delattr__", "__dict__", "vars", "exec", "eval", "__getattribute__"}
)


def instance_may_set(info: ClassInfo, name: str) -> bool:
    """사슬의 프로젝트 클래스가 클래스 본문 맨 위 묶음 밖에서 속성 `name`의 값을 바꿀 수 있는지 본다.

    프레임워크는 만든 객체의 속성을 읽는다(Django `register_converter`의 `converter.regex`, Werkzeug의
    `convobj.regex`·`convobj.part_isolating`). 다음이면 바꿀 수 있다고 본다: 클래스 장식자·클래스 키워드(메타클래스
    등), 이름공간 쓰기, `__getattribute__` 정의, 기반 프로젝트 클래스의 `__init_subclass__`(등록한 클래스 자신의 훅은
    그 하위 클래스에만 돈다), 그 속성을 쓰거나 `setattr`·`__dict__`·`exec`를 쓰거나 첫 매개변수(`self`)를 다른 호출에
    넘기거나 그 메서드를 부르는(`super().__init__`·`Base.__init__(self, …)` 위임은 제외) `__init__`·`__new__`, 맨 위
    함수 정의가 아닌 방법으로 묶은 생성 메서드.

    Args:
        info: 클래스 분석 결과.
        name: 속성 이름.

    Returns:
        바꿀 수 있으면 True.
    """
    for position, entry in enumerate(info.chain):
        if not isinstance(entry, ProjectSymbol) or not isinstance(entry.node, ast.ClassDef):
            continue
        node = entry.node
        values = class_body_values(node)
        if node.decorator_list or node.keywords or NAMESPACE_WRITES in values or "__getattribute__" in values:
            return True
        if position > 0 and "__init_subclass__" in values:
            return True
        irregular = irregular_names(node)
        for constructor in _CONSTRUCTORS:
            if constructor not in values:
                continue
            function = _own_function(node, constructor)
            if constructor in irregular or function is None or _may_write(function, name):
                return True
    return False


def _own_function(node: ast.ClassDef, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    """클래스 본문 맨 위의 마지막 함수 정의 `name`을 돌려준다.

    Args:
        node: 클래스 정의.
        name: 함수 이름.

    Returns:
        함수 정의, 없으면 None.
    """
    found: ast.FunctionDef | ast.AsyncFunctionDef | None = None
    for statement in node.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)) and statement.name == name:
            found = statement
    return found


def _may_write(function: ast.FunctionDef | ast.AsyncFunctionDef, name: str) -> bool:
    """생성 메서드가 만든 객체의 속성 `name`을 쓸 수 있는지 본다(안쪽 정의 포함, 넓게 잡는다).

    Args:
        function: `__init__`·`__new__` 정의.
        name: 속성 이름.

    Returns:
        쓸 수 있으면 True.
    """
    arguments = [*function.args.posonlyargs, *function.args.args]
    own = arguments[0].arg if arguments else None
    for node in ast.walk(function):
        if isinstance(node, ast.Attribute) and (
            (node.attr == name and isinstance(node.ctx, (ast.Store, ast.Del))) or node.attr in _DYNAMIC_WRITERS
        ):
            return True
        if isinstance(node, ast.Name) and node.id in _DYNAMIC_WRITERS:
            return True
        if isinstance(node, ast.Call) and own is not None and _passes_instance(node, own):
            return True
    return False


def _passes_instance(call: ast.Call, own: str) -> bool:
    """호출이 만든 객체를 다른 코드에 넘기는지 본다(`self.setup()`, `configure(self)`).

    `super().__init__(…)`·`Base.__init__(self, …)` 같은 생성 메서드 위임은 넘기지 않는 것으로 본다(사슬의 프로젝트
    생성 메서드는 따로 보고, Werkzeug 기반의 생성 메서드는 호출자가 따로 본다).

    Args:
        call: 호출 식.
        own: 첫 매개변수 이름.

    Returns:
        넘기면 True.
    """
    func = call.func
    if isinstance(func, ast.Attribute) and func.attr in _CONSTRUCTORS:
        return False
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == own:
        return True
    values = [*call.args, *(keyword.value for keyword in call.keywords)]
    values = [value.value if isinstance(value, ast.Starred) else value for value in values]
    return any(isinstance(value, ast.Name) and value.id == own for value in values)


def class_attribute(info: ClassInfo, name: str) -> AttributeBinding | None:
    """클래스 속성 조회가 찾는 묶음을 돌려준다.

    사슬에서 이름을 묶은 첫 클래스의 묶음이다. 그 전에 이름공간 전체를 바꿀 수 있는 클래스가 있으면 그 이름도 그
    클래스가 묶었을 수 있어 값 식이 None인 묶음이다.

    Args:
        info: 클래스 분석 결과.
        name: 속성 이름.

    Returns:
        (정의한 모듈 경로, 값 식 또는 None), 사슬의 어느 프로젝트 클래스도 묶지 않으면 None.
    """
    return info.attributes.get(name) or info.attributes.get(NAMESPACE_WRITES)


def attribute_literal(info: ClassInfo, name: str) -> object:
    """클래스 속성 값을 리터럴로 읽는다.

    Args:
        info: 클래스 분석 결과.
        name: 속성 이름.

    Returns:
        값, 없으면 None, 리터럴이 아니거나 값을 읽을 수 없게 묶였으면 `...`.
    """
    found = class_attribute(info, name)
    if found is None:
        return None
    return ... if found[1] is None else literal_value(found[1])
