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
    reads_shared_value,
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


@dataclass(frozen=True)
class _Unresolved:
    """사슬을 펴는 동안 해석하지 못한 기반 하나를 가리키는 표식(밖으로는 None이 된다).

    해석하지 못한 기반은 서로 다른 클래스일 수 있으므로(`class B(make())`와 `class M(object)`의 기반) C3 병합에서
    기반을 적은 자리(클래스 id, 기반 순번)마다 다른 클래스로 본다. 같은 자리는 기억한 사슬을 다시 써도 같은 표식이다.

    Attributes:
        owner: 기반을 적은 클래스 id(깊이·다시 펴는 상한으로 멈춘 시작 클래스는 빈 문자열).
        index: 기반 순번.
    """

    owner: str
    index: int


#: 사슬을 펴는 동안의 항목이다(해석 실패는 자리마다 다른 `_Unresolved`).
_Item = ProjectSymbol | ExternalSymbol | _Unresolved

#: 이름 해석기가 풀지 않는 내장 기반 이름과 그 외부 점 경로다(다시 묶지 않았을 때만).
_BUILTIN_BASES = {"object": "builtins.object"}

#: 첨자로 적어도(`Generic[T]`) `__mro_entries__`가 그 클래스 자신을 돌려주는 외부 기반이다.
_SUBSCRIPTED_BASES = frozenset({"typing.Generic"})

#: 클래스 속성 하나의 묶음: (정의한 모듈 경로, 값 식). 값을 정적으로 읽을 수 없게 묶였으면 값 식이 None이다.
AttributeBinding = tuple[str, ast.expr | None]

#: 클래스 정의 → `class_body_values` 결과다. 같은 클래스가 여러 등록의 사슬에 나와도 본문을 한 번만 걷는다(사슬 깊이
#: 30인 클래스 6,000개를 모두 등록하면 본문 판정이 등록 수 × 깊이만큼 돈다). 구문 트리가 사라지면 항목도 사라진다(약한
#: 참조).
_BODY_VALUES: weakref.WeakKeyDictionary[ast.ClassDef, Mapping[str, ast.expr | None]] = weakref.WeakKeyDictionary()


@dataclass(frozen=True)
class BodyFacts:
    """클래스 본문을 한 번 훑어 얻는 사실. 본문을 물려받은 뷰마다 다시 훑지 않게 클래스마다 기억한다.

    Attributes:
        names: 본문이 끝났을 때 남는 맨 위 함수·대입 이름.
        functions: 맨 위 함수 정의의 이름(뒤에 지운 것 포함).
        decorated: 지워지지 않은, 장식자가 있는 맨 위 함수 정의와 그것이 클래스 사전에 남는지.
        values: `class_body_values`에서 지운 이름을 뺀 것.
        irregular: 함수 정의·`del`이 아닌 문장이 블록·풀어 쓰는 대입·import 등으로 묶는 이름.
    """

    names: frozenset[str]
    functions: frozenset[str]
    decorated: tuple[tuple[ast.FunctionDef | ast.AsyncFunctionDef, bool], ...]
    values: Mapping[str, ast.expr | None]
    irregular: frozenset[str]


#: 클래스 정의 → `body_facts` 결과다(`_BODY_VALUES`와 같은 이유의 약한 참조).
_BODY_FACTS: weakref.WeakKeyDictionary[ast.ClassDef, BodyFacts] = weakref.WeakKeyDictionary()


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
        bound: 사슬에서 지금까지 본 프로젝트 클래스가 본문에서 묶은 이름. 속성 조회는 사슬에서 이름을 처음 묶은
            클래스에서 멈추므로, 뒤 클래스의 `@action`은 앞 클래스가 같은 이름을 묶었으면 보이지 않는다.
    """

    symbol: ProjectSymbol | ExternalSymbol
    names: set[str] = field(default_factory=set)
    attributes: dict[str, AttributeBinding] = field(default_factory=dict)
    kinds: set[str] = field(default_factory=set)
    actions: list[ActionInfo] = field(default_factory=list)
    unknown_bases: bool = False
    chain: tuple[_Entry, ...] = field(default=(), compare=False)
    order_known: bool = field(default=True, compare=False)
    bound: set[str] = field(default_factory=set, compare=False)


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
    return info_from_chain(symbols, symbol, order.public(), order.consistent)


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
            _add_external(info, entry.dotted, shadowed)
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
        entries: 펼친 클래스 목록(해석 실패는 자리마다 다른 `_Unresolved`).
        checked: 펼치며 순환 가드를 확인한 클래스 id.
        skipped: checked 중 이 단계 바깥(조상)이라 건너뛴 id.
        consistent: 이 단계와 그 아래 모든 단계의 C3 병합이 성공했는지.
    """

    entries: tuple[_Item, ...]
    checked: frozenset[str] = frozenset()
    skipped: frozenset[str] = frozenset()
    consistent: bool = True

    def public(self) -> tuple[_Entry, ...]:
        """해석 실패 표식을 None으로 바꾼 사슬을 돌려준다(`ClassInfo.chain` 모양).

        Returns:
            클래스 목록(해석 실패는 None).
        """
        return tuple(None if isinstance(entry, _Unresolved) else entry for entry in self.entries)


#: 해석 실패 하나로 끝나는 펼침이다(깊이 상한을 넘었거나 다시 펴는 상한을 넘었다). 기반 자리에서 쓰면 그 자리의
#: 표식으로 바꾼다(`_Linearizer._base`).
_UNKNOWN_ORDER = _Order((_Unresolved("", -1),))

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
            parts += [self._base(symbol, index, base, depth) for index, base in enumerate(node.bases)]
        finally:
            self._active.discard(symbol.id)
        return _joined(parts, symbol.id)

    def _base(self, symbol: ProjectSymbol, index: int, base: ast.expr, depth: int) -> _Order:
        """기반 식 하나를 펼친다: 프로젝트 클래스면 그 사슬, 외부 클래스면 그것 하나, 모르면 그 자리의 해석 실패 하나.

        Args:
            symbol: 기반을 적은 클래스.
            index: 기반 순번.
            base: 기반 식.
            depth: 기반을 적은 클래스의 깊이.

        Returns:
            펼친 결과.
        """
        resolved = self._resolve_base(symbol.path, base)
        if isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef):
            order = self._linearize(resolved, depth + 1)
            return _Order((_Unresolved(symbol.id, index),)) if order is _UNKNOWN_ORDER else order
        if isinstance(resolved, ExternalSymbol):
            return _Order((resolved,))
        return _Order((_Unresolved(symbol.id, index),))

    def _resolve_base(self, path: str, base: ast.expr) -> Symbol | None:
        """기반 식을 푼다. 모듈이 묶지 않은 맨 `object`는 `builtins.object`, `Generic[T]`는 `typing.Generic`이다.

        Args:
            path: 기반을 적은 모듈 경로.
            base: 기반 식.

        Returns:
            해석 결과, 모르면 None.
        """
        if isinstance(base, ast.Subscript):
            value = self.symbols.resolve_expr(path, base.value)
            return value if isinstance(value, ExternalSymbol) and value.dotted in _SUBSCRIPTED_BASES else None
        if isinstance(base, ast.Name) and base.id in _BUILTIN_BASES and _unbound_builtin(self.symbols, path, base.id):
            return ExternalSymbol(_BUILTIN_BASES[base.id])
        return self.symbols.resolve_expr(path, base)


def _unbound_builtin(symbols: SymbolTable, path: str, name: str) -> bool:
    """모듈 수준 이름이 내장 이름 그대로인지 본다.

    모듈이 그 이름을 어떻게든 묶지 않고(조건부 대입·반복 변수·`global` 선언·이름공간 쓰기 포함, `ModuleIndex.rebound`),
    `*` import가 가리지 않아야 한다. 읽지 못한 모듈이면 모른다.

    Args:
        symbols: 이름 해석기.
        path: 이름을 쓰는 모듈의 경로.
        name: 이름.

    Returns:
        내장 이름 그대로면 True.
    """
    index = symbols.index(path)
    return (
        index is not None
        and symbols.resolve_name(path, name) is None
        and not index.rebound(name)
        and not symbols.star_blocked(path, name)
    )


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


def _merged_bases(bases: list[list[_Item]]) -> list[_Item] | None:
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


def _heads(bases: list[list[_Item]]) -> list[_Item]:
    """C3 병합의 기반 목록을 만든다(해석 실패는 자리마다 다른 클래스다).

    같은 클래스를 두 번 적은 기반(`class E(C, D, C)`)은 그대로 두어 병합이 실패한다(파이썬도 TypeError다).

    Args:
        bases: 기반들의 선형화(순환 가드로 빈 것 포함).

    Returns:
        기반 목록.
    """
    return [sequence[0] for sequence in bases if sequence]


def _c3_merge(sequences: list[list[_Item]]) -> list[_Item] | None:
    """C3 병합: 어느 목록의 꼬리에도 없는 첫 머리를 차례로 고른다. 고를 머리가 없으면 None이다.

    해석 실패는 자리마다 다른 잎이다. 꼬리 등장 수를 세어 두고 머리가 바뀔 때만 고쳐 목록 길이 합 × 목록 수에
    끝난다.

    Args:
        sequences: 기반들의 선형화와 기반 목록.

    Returns:
        병합한 목록, 병합할 수 없으면 None.
    """
    pending = [sequence for sequence in sequences if sequence]
    tails: dict[str, int] = {}
    for sequence in pending:
        for entry in sequence[1:]:
            key = _class_key(entry)
            tails[key] = tails.get(key, 0) + 1
    positions = [0] * len(pending)
    merged: list[_Item] = []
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


def _keep_last(order: list[_Item]) -> list[_Item]:
    """같은 클래스가 여러 번 나오면 마지막 위치만 남긴다(C3 병합에 실패한 근사 순서).

    해석 실패는 기반 자리마다 하나라 다이아몬드 격자에서도 자리 수 이상으로 불어나지 않는다. 뒤에서부터 한 번 훑어
    길이에 선형이다.

    Args:
        order: 펼친 목록.

    Returns:
        정리한 목록.
    """
    seen: set[str] = set()
    kept: list[_Item] = []
    for entry in reversed(order):
        key = _class_key(entry)
        if key not in seen:
            seen.add(key)
            kept.append(entry)
    kept.reverse()
    return kept


def _class_key(entry: _Item) -> str:
    """중복 판정용 키를 만든다(해석 실패는 기반 자리마다 다른 키).

    Args:
        entry: 클래스.

    Returns:
        키.
    """
    if isinstance(entry, ProjectSymbol):
        return entry.id
    if isinstance(entry, ExternalSymbol):
        return entry.dotted
    return f"?{entry.owner}#{entry.index}"


def _add_external(info: ClassInfo, dotted: str, shadowed: bool = False) -> None:
    """외부 기반 클래스의 이름을 표에서 더한다. 표에 없으면 확정 불가로 표시한다.

    Args:
        info: 채울 결과.
        dotted: 외부 점 경로.
        shadowed: 사슬에서 이 클래스 앞에 속성을 가릴 수 있는 외부 클래스·해석 실패가 있는지(그러면 표의 속성 값도
            모른다).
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
        info.attributes.setdefault("http_method_names", (dotted, None if shadowed else value))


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
    facts = body_facts(node)
    info.names.update(facts.names)
    for statement, final in facts.decorated:
        # 클래스 사전에 남는 정의만 action이다: 사슬의 앞 클래스가 같은 이름을 묶었거나(일반 메서드·새 action·대입)
        # 같은 본문의 뒤 문장이 다시 묶었으면 이 정의는 속성 조회에 보이지 않는다.
        if final and statement.name not in info.bound:
            action = _action_info(symbols, symbol, statement)
            if action is not None:
                info.actions.append(action)
        _merge_mapping(symbols, info, symbol, statement)
    if NAMESPACE_WRITES not in info.attributes:
        for name, value in facts.values.items():
            info.attributes.setdefault(name, (symbol.path, None if shadowed else value))
    info.bound.update(facts.values)


def body_facts(node: ast.ClassDef) -> BodyFacts:
    """클래스 본문의 사실을 돌려준다(클래스 정의마다 한 번만 훑는다).

    Args:
        node: 클래스 정의.

    Returns:
        본문 사실.
    """
    remembered = _BODY_FACTS.get(node)
    if remembered is None:
        remembered = _BODY_FACTS[node] = _read_body(node)
    return remembered


def _read_body(node: ast.ClassDef) -> BodyFacts:
    """`body_facts`의 본체다(기억하지 않고 본문을 훑는다).

    Args:
        node: 클래스 정의.

    Returns:
        본문 사실.
    """
    final = _final_functions(node)
    # 본문 끝에서 `del post`로 지운 메서드는 이 클래스의 사전에 없다(기반 클래스의 같은 이름만 남는다).
    deleted = _deleted_names(node)
    functions = [item for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))]
    assigned = {name for statement in node.body for name, _ in _class_assignments(statement)}
    defined = frozenset(function.name for function in functions)
    return BodyFacts(
        names=(defined | assigned) - deleted,
        functions=defined,
        decorated=tuple(
            (function, final.get(function.name) is function)
            for function in functions
            if function.decorator_list and function.name not in deleted
        ),
        values={name: value for name, value in class_body_values(node).items() if name not in deleted},
        irregular=frozenset(
            name
            for statement in node.body
            if not isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Delete))
            for name in statement_irregular_names(statement)
        ),
    )


def _deleted_names(node: ast.ClassDef) -> frozenset[str]:
    """클래스 본문이 끝났을 때 맨 위 `del 이름`으로 지워져 클래스 사전에 없는 이름을 구한다.

    본문 맨 위 문장은 차례로 모두 실행된다. 이름을 건드리는 마지막 맨 위 문장이 조건 없는 `del`이면 그 이름은 이
    클래스의 사전에 없고 속성 조회는 MRO의 다음 클래스로 넘어간다. 블록 안의 `del`(실행 여부를 모른다)과 `del` 뒤에
    다시 묶은 이름은 지운 것으로 보지 않는다.

    Args:
        node: 클래스 정의.

    Returns:
        지워진 이름 집합.
    """
    deleted: set[str] = set()
    for statement in node.body:
        if isinstance(statement, ast.Delete):
            deleted.update(_deleted_targets(statement.targets))
            continue
        bound = {name for name, _ in _class_assignments(statement)} | statement_irregular_names(statement)
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bound.add(statement.name)
        deleted -= bound
    return frozenset(deleted)


def _deleted_targets(targets: list[ast.expr]) -> set[str]:
    """`del` 문장의 대상에서 이름을 모은다(`del a, (b, c)`).

    Args:
        targets: 대상 식 목록.

    Returns:
        이름 집합(속성·첨자 대상은 이름을 지우지 않는다).
    """
    names: set[str] = set()
    for target in targets:
        if isinstance(target, ast.Name):
            names.add(target.id)
        elif isinstance(target, (ast.Tuple, ast.List)):
            names |= _deleted_targets(target.elts)
    return names


def _final_functions(node: ast.ClassDef) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
    """클래스 본문이 끝났을 때 이름에 남아 있는 맨 위 함수 정의를 구한다.

    같은 이름을 뒤 문장이 대입·`del`·다른 정의로 다시 묶으면 앞 정의는 클래스 사전에 남지 않는다.

    Args:
        node: 클래스 정의.

    Returns:
        이름 → 마지막 묶음인 함수 정의.
    """
    final: dict[str, ast.FunctionDef | ast.AsyncFunctionDef] = {}
    for statement in node.body:
        rebound = {name for name, _ in _class_assignments(statement)} | statement_irregular_names(statement)
        for name in rebound:
            final.pop(name, None)
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            final[statement.name] = statement
    return final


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

    리스트·사전처럼 변경 가능한 값을 묶은 이름을 본문이 다시 읽으면(`http_method_names.remove("post")`, 첨자 대입,
    별칭, 함수 인자) 제자리 변경으로 최종 값이 달라질 수 있어 None이다(`class_scope_reads`).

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
        if expression is None:
            continue
        if any(isinstance(item, ast.Name) and item.id in bound for item in ast.walk(expression)):
            values[name] = None
        elif not isinstance(expression, ast.Constant) and reads_shared_value(node, name):
            # 변경 가능한 값을 본문이 다시 읽으면(`names.remove("post")`, `alias = names`, 같은 대입의 다른 이름으로
            # `alias.remove("post")`) 적힌 리터럴은 최종 값이 아니다.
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
    # 그 밖의 키워드는 라우터가 `as_view(**initkwargs)`로 넘긴다. `http_method_names`가 있으면 허용 동사가 달라진다.
    complete = complete and "http_method_names" not in keywords
    detail = literal_value(keywords.get("detail"))
    methods_value = literal_value(keywords.get("methods")) if "methods" in keywords else ["get"]
    url_path_value = literal_value(keywords.get("url_path")) if "url_path" in keywords else function.name
    if url_path_value is None or url_path_value == "":
        # `func.url_path = url_path if url_path else func.__name__`: 빈 문자열·None은 함수 이름이다.
        url_path_value = function.name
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
    """`@<action>.mapping.<method>` 장식자로 추가한 동사를 같은 클래스 본문의 해당 action에 더한다.

    mapping은 장식한 action 함수 객체에 붙는다. 자식 클래스가 같은 이름을 일반 메서드나 새 `@action`으로 덮으면 부모의
    action과 그 mapping은 함께 가려진다.

    Args:
        symbols: 이름 해석기.
        info: 채울 결과.
        owner: 정의한 클래스.
        function: 메서드 정의.
    """
    del symbols
    for decorator in function.decorator_list:
        if (
            isinstance(decorator, ast.Attribute)
            and isinstance(decorator.value, ast.Attribute)
            and decorator.value.attr == "mapping"
            and isinstance(decorator.value.value, ast.Name)
        ):
            action_name = decorator.value.value.id
            for action in info.actions:
                # 장식자의 이름은 같은 본문의 action 함수다. 이름만 같은 자식 클래스의 새 action에 더하지 않는다.
                if action.name == action_name and action.owner == owner:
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
    return _Linearizer(symbols).order(symbol).public()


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


def instance_may_set(symbols: SymbolTable, info: ClassInfo, name: str) -> bool:
    """사슬의 프로젝트 클래스가 클래스 본문 맨 위 묶음 밖에서 속성 `name`의 값을 바꿀 수 있는지 본다.

    프레임워크는 만든 객체의 속성을 읽는다(Django `register_converter`의 `converter.regex`, Werkzeug의
    `convobj.regex`·`convobj.part_isolating`). 다음이면 바꿀 수 있다고 본다: 클래스 장식자·클래스 키워드(메타클래스
    등), 이름공간 쓰기, `__getattribute__` 정의, 기반 프로젝트 클래스의 `__init_subclass__`(등록한 클래스 자신의 훅은
    그 하위 클래스에만 돈다), 맨 위 함수 정의가 아닌 방법으로 묶은 생성 메서드, `return super().__new__(cls, …)` 위임이
    아닌 `__new__`(다른 객체를 돌려줄 수 있다), 그 속성이나 `__class__`를 쓰거나 `setattr`·`__dict__`·`exec`를 쓰거나
    첫 매개변수(`self`)를 다른 호출에 넘기거나 그 메서드를 부르는 `__init__`. 넘겨도 되는 호출은 사슬 안 클래스로의
    생성 메서드 위임(`super().__init__(…)`, `super(<사슬 클래스>, self)`, `<사슬 클래스>.__init__(self, …)`)뿐이다
    (사슬 밖 클래스의 `Helper.__init__(self)`는 그 클래스가 속성을 쓸 수 있다).

    Args:
        symbols: 이름 해석기.
        info: 클래스 분석 결과.
        name: 속성 이름.

    Returns:
        바꿀 수 있으면 True.
    """
    chain = frozenset(_class_key(entry) for entry in info.chain if entry is not None)
    members = _active_members(info.chain)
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
            if constructor in irregular or function is None:
                return True
            if function.decorator_list:
                # 장식자가 감싼 생성 메서드는 본문 밖에서 속성을 쓸 수 있다(`@tune def __init__` 뒤 `self.regex = …`).
                return True
            context = _Constructor(symbols, entry.path, function, chain, members, _local_names(function))
            if constructor == "__new__" and not _delegates_new(context):
                return True
            if constructor == "__init__" and _may_write(context, name):
                return True
    return False


@dataclass(frozen=True)
class _Constructor:
    """판정할 생성 메서드와 그 문맥.

    Attributes:
        symbols: 이름 해석기.
        path: 정의한 모듈 경로.
        function: `__init__`·`__new__` 정의.
        chain: 사슬 안 클래스의 중복 판정 키(`_class_key`).
        members: 사슬의 프로젝트 클래스가 함수·서술자일 수 있는 값으로 묶은 이름(`_active_members`).
        local: 함수 안(안쪽 정의 포함)에서 묶은 이름(`_local_names`).
    """

    symbols: SymbolTable
    path: str
    function: ast.FunctionDef | ast.AsyncFunctionDef
    chain: frozenset[str]
    members: frozenset[str]
    local: frozenset[str]

    def builtin(self, name: str) -> bool:
        """이름이 이 함수에서 내장 이름 그대로인지 본다(함수와 모듈이 묶지 않았다).

        Args:
            name: 이름.

        Returns:
            내장 이름이면 True.
        """
        return name not in self.local and _unbound_builtin(self.symbols, self.path, name)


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


#: 읽거나 써도 코드를 실행하지 않는(서술자가 될 수 없는) 클래스 본문 값 식이다.
_PLAIN_VALUES = (ast.Constant, ast.JoinedStr, ast.List, ast.Tuple, ast.Set, ast.Dict)


def _active_members(chain: tuple[_Entry, ...]) -> frozenset[str]:
    """사슬의 프로젝트 클래스 본문이 함수·서술자일 수 있는 값으로 묶은 이름을 모은다.

    그 이름을 객체에서 읽으면 묶인 메서드가 나오고(`register(self.setup)`), 읽거나 쓰면 property 같은 서술자의 코드가
    객체를 받아 돈다. 리터럴 값(`regex = "[0-9]+"`)만 아니라고 본다.

    Args:
        chain: 클래스 사슬.

    Returns:
        이름 집합.
    """
    return frozenset(
        name
        for entry in chain
        if isinstance(entry, ProjectSymbol) and isinstance(entry.node, ast.ClassDef)
        for name, value in class_body_values(entry.node).items()
        if not isinstance(value, _PLAIN_VALUES)
    )


def _local_names(function: ast.FunctionDef | ast.AsyncFunctionDef) -> frozenset[str]:
    """함수 안(안쪽 정의 포함, 넓게 잡는다)에서 묶거나 `global`·`nonlocal`로 선언한 이름을 모은다.

    Args:
        function: 함수 정의.

    Returns:
        이름 집합.
    """
    names: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node is not function:
            names.add(node.name)
        elif isinstance(node, ast.alias):
            names.add(node.asname or node.name.split(".")[0])
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names.update(node.names)
        elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
            names.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest:
            names.add(node.rest)
    return frozenset(names)


def _first_parameter(function: ast.FunctionDef | ast.AsyncFunctionDef) -> str | None:
    """함수의 첫 위치 매개변수 이름을 돌려준다.

    Args:
        function: 함수 정의.

    Returns:
        이름, 없으면 None.
    """
    arguments = [*function.args.posonlyargs, *function.args.args]
    return arguments[0].arg if arguments else None


def _delegates_new(constructor: _Constructor) -> bool:
    """`__new__`가 `return super().__new__(cls, …)` 하나뿐인 위임인지 본다(문서 문자열은 건너뛴다).

    Args:
        constructor: `__new__` 정의와 문맥.

    Returns:
        위임이면 True.
    """
    function = constructor.function
    body = function.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    own = _first_parameter(function)
    if len(body) != 1 or not isinstance(body[0], ast.Return) or own is None:
        return False
    call = body[0].value
    return (
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "__new__"
        and _is_super_call(constructor, call.func.value)
        and bool(call.args)
        and isinstance(call.args[0], ast.Name)
        and call.args[0].id == own
        and all(_plain_argument(argument) for argument in [*call.args[1:], *(item.value for item in call.keywords)])
    )


def _plain_argument(node: ast.expr) -> bool:
    """인자가 이름이나 이름을 푼 것(`*args`)인지 본다.

    Args:
        node: 인자 식.

    Returns:
        그렇다면 True.
    """
    return isinstance(node.value if isinstance(node, ast.Starred) else node, ast.Name)


def _is_super_call(constructor: _Constructor, node: ast.expr) -> bool:
    """식이 인자 없는 내장 `super()` 호출인지 본다.

    Args:
        constructor: 식이 있는 생성 메서드와 문맥(`super`를 다시 묶으면 내장이 아니다).
        node: 식.

    Returns:
        그렇다면 True.
    """
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "super"
        and not node.args
        and not node.keywords
        and constructor.builtin("super")
    )


def _may_write(constructor: _Constructor, name: str) -> bool:
    """생성 메서드가 만든 객체의 속성 `name`을 쓸 수 있는지 본다(안쪽 정의 포함, 넓게 잡는다).

    어떤 객체든 그 속성·`__class__`를 쓰거나 지우면, 이름을 계산해 쓰거나 코드를 실행할 수 있는 이름을 쓰면, 만든
    객체가 빠져나가면(`_escapes`) 쓸 수 있다고 본다.

    Args:
        constructor: 생성 메서드와 문맥.
        name: 속성 이름.

    Returns:
        쓸 수 있으면 True.
    """
    function = constructor.function
    own = _first_parameter(function)
    parents = {child: node for node in ast.walk(function) for child in ast.iter_child_nodes(node)}
    for node in ast.walk(function):
        if isinstance(node, ast.Attribute) and (
            (node.attr in (name, "__class__") and isinstance(node.ctx, (ast.Store, ast.Del)))
            or node.attr in _DYNAMIC_WRITERS
        ):
            return True
        if isinstance(node, ast.Name) and node.id in _DYNAMIC_WRITERS:
            return True
        if isinstance(node, ast.Name) and node.id == own and _escapes(constructor, node, parents):
            return True
        if _builtin_super(constructor, node) and not _constructor_lookup(parents.get(node)):
            return True
    return False


def _escapes(constructor: _Constructor, node: ast.Name, parents: dict[ast.AST, ast.AST]) -> bool:
    """첫 매개변수(`self`)를 쓴 자리가 만든 객체를 다른 코드에 넘기는지 본다.

    넘기지 않는 자리는 사슬의 프로젝트 클래스가 함수·서술자일 수 있는 값으로 묶지 않은 속성의 읽기·쓰기(`self.x`,
    `self.x = …`; 쓴 속성 이름은 `_may_write`가 따로 본다)와 사슬 안 클래스로의 생성 메서드 위임
    (`<사슬 클래스>.__init__(self, …)`, `super(<사슬 클래스>, self)`)뿐이다. 메서드 호출(`self.setup()`), 묶인 메서드
    읽기(`register(self.setup)`), property 같은 서술자 읽기·쓰기, 다른 호출의 인자(`configure(self)`, 사슬 밖
    `Helper.__init__(self)`), 다른 이름에 묶기(`me = self`), 목록·람다·비교 등 그 밖의 자리는 모두 넘긴다고 본다.

    Args:
        constructor: 생성 메서드와 문맥.
        node: 첫 매개변수 이름을 쓴 자리.
        parents: 함수 안 노드 → 부모 노드.

    Returns:
        넘기면 True.
    """
    parent = parents.get(node)
    if isinstance(parent, ast.Attribute):
        call = parents.get(parent)
        return (isinstance(call, ast.Call) and call.func is parent) or parent.attr in constructor.members
    if not isinstance(parent, ast.Call) or parent.keywords:
        return True
    func = parent.func
    if _builtin_super(constructor, parent):
        return not (len(parent.args) == 2 and parent.args[1] is node and _in_chain(constructor, parent.args[0]))
    if isinstance(func, ast.Attribute) and func.attr in _CONSTRUCTORS and parent.args and parent.args[0] is node:
        return not _in_chain(constructor, func.value)
    return True


def _builtin_super(constructor: _Constructor, node: ast.AST) -> bool:
    """노드가 내장 `super(…)` 호출인지 본다(인자 수는 묻지 않는다).

    Args:
        constructor: 생성 메서드와 문맥.
        node: 노드.

    Returns:
        그렇다면 True.
    """
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "super"
        and constructor.builtin("super")
    )


def _constructor_lookup(node: ast.AST | None) -> bool:
    """노드가 생성 메서드 이름을 읽는 속성 접근(`….__init__`, `….__new__`)인지 본다.

    `super(…)` 결과는 만든 객체에 묶인 대리자라 그 밖의 속성(`super().setup()`)은 객체를 그 메서드에 넘긴다.

    Args:
        node: `super(…)` 호출의 부모 노드.

    Returns:
        그렇다면 True.
    """
    return isinstance(node, ast.Attribute) and node.attr in _CONSTRUCTORS and isinstance(node.ctx, ast.Load)


def _in_chain(constructor: _Constructor, node: ast.expr) -> bool:
    """식이 사슬 안 클래스로 풀리는지 본다(함수 안에서 다시 묶은 이름은 풀지 않는다).

    Args:
        constructor: 생성 메서드와 문맥.
        node: 식.

    Returns:
        사슬 안 클래스면 True.
    """
    if not isinstance(node, (ast.Name, ast.Attribute)):
        return False
    root: ast.expr = node
    while isinstance(root, ast.Attribute):
        root = root.value
    if not isinstance(root, ast.Name) or root.id in constructor.local:
        return False
    resolved = constructor.symbols.resolve_expr(constructor.path, node)
    return isinstance(resolved, (ProjectSymbol, ExternalSymbol)) and _class_key(resolved) in constructor.chain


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
