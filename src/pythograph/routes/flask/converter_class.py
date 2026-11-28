"""Flask `url_map.converters`에 등록한 사용자 변환기 클래스의 `regex`·`part_isolating`을 정적으로 읽는다.

Werkzeug 3.1.9 `werkzeug/routing/converters.py`: `BaseConverter`는 `regex = "[^/]+"`·`part_isolating = True`를
정의하고, `__init_subclass__`는 하위 클래스 본문이 `regex`를 정의하고 `part_isolating`을 정의하지 않으면
`cls.part_isolating = "/" not in cls.regex`를 그 클래스 사전에 둔다. 그래서 `PathConverter`(False)와 자기 `regex`가 있는
`IntegerConverter`·`FloatConverter`·`UUIDConverter`(True)는 사전에 값이 있고, `UnicodeConverter`·`AnyConverter`·
`NumberConverter`는 `BaseConverter`에서 물려받는다. 값은 사슬(C3 MRO)에서 처음으로 사전에 값을 둔 클래스가 정한다:
`part_isolating`을 본문에 묶은 프로젝트 클래스, Werkzeug 변환기의 하위 클래스로서 `regex`를 본문에 묶은 프로젝트 클래스
(그 정규식에 `/`가 없는지, Werkzeug 변환기를 상속하지 않는 믹스인의 `regex`에는 훅이 돌지 않는다), 사전에 값이 있는
Werkzeug 변환기. 물려받는 Werkzeug 변환기를 만나면 그 뒤에 다른 클래스가 없을 때만 `BaseConverter`의 True다(그
`BaseConverter`보다 뒤 클래스가 C3에서 앞설 수 있다).

다음이면 값을 모른다(None): 사슬 순서를 C3로 정하지 못했다, 사슬에 해석하지 못한 기반이나 Werkzeug 변환기·`object`가
아닌 외부 기반이 있거나 Werkzeug 변환기가 없다, 사슬의 프로젝트 클래스가 클래스 속성 규칙 밖에서 값을 바꿀 수 있다
(`classes.instance_may_set`: 장식자·클래스 키워드·이름공간 쓰기·`__getattribute__`·기반 `__init_subclass__`·그 속성을
쓸 수 있는 생성 메서드), 값이 리터럴이 아니다, 클래스 본문 밖에서 `part_isolating`을 쓸 수 있는 코드가 있다
(`scan_part_isolating_writes`). `regex`는 `django.urlconf.class_regex`(속성 조회, 앞선 외부 클래스가 가리면
모름)로 읽되, 사슬에 Werkzeug 밖 외부 기반·해석하지 못한 기반이나 인스턴스를 만들 때 `self.regex`를 정할 수 있는
Werkzeug 변환기(`UnicodeConverter`·`AnyConverter`·`NumberConverter`·`IntegerConverter`·`FloatConverter`)가 있으면
모른다.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from pythograph.routes.classes import ClassInfo, analyze_class, class_body_values, class_chain, instance_may_set
from pythograph.routes.django.urlconf import class_regex
from pythograph.routes.flask.rules import CustomConverter
from pythograph.source.evaluate import Evaluator
from pythograph.source.symbols import ExternalSymbol, ProjectSymbol, SymbolTable

#: Werkzeug 기본 변환기 클래스(마지막 이름) → 클래스 사전에 직접 둔 `part_isolating`이다(None이면 `BaseConverter`에서
#: 물려받는다). Werkzeug 3.1.9 설치본의 `__dict__`로 확인했다.
WERKZEUG_OWN_PART_ISOLATING: dict[str, bool | None] = {
    "BaseConverter": True,
    "PathConverter": False,
    "IntegerConverter": True,
    "FloatConverter": True,
    "UUIDConverter": True,
    "UnicodeConverter": None,
    "AnyConverter": None,
    "NumberConverter": None,
}

#: 인스턴스를 만들 때 `self.regex`를 정할 수 있는 Werkzeug 변환기다(`__init__`이 길이·항목·`signed` 인자로 정한다).
_INSTANCE_REGEX = frozenset(
    {"UnicodeConverter", "AnyConverter", "NumberConverter", "IntegerConverter", "FloatConverter"}
)

#: Werkzeug 변환기를 찾을 때 허용하는 모듈 접두사다(`werkzeug.routing`의 재수출과 `werkzeug.routing.converters`).
_WERKZEUG_MODULE = "werkzeug.routing"

#: 사슬에 있어도 값을 바꾸지 않는 외부 기반 클래스다.
_TRANSPARENT_BASES = frozenset({"builtins.object", "object", "typing.Generic"})

#: 클래스 본문 밖에서 쓰는지 찾는 속성 이름이다.
_PART_ISOLATING = "part_isolating"

#: 속성을 쓰거나 지우는 내장 함수 이름(`setattr(…)`·`builtins.setattr(…)`)과 그 특수 메서드 이름이다.
_SETTERS = frozenset({"setattr", "delattr"})
_SETTER_METHODS = frozenset({"__setattr__", "__delattr__"})

#: 문자열 코드를 실행해 무엇이든 쓸 수 있는 내장 함수다.
_CODE_RUNNERS = frozenset({"exec", "eval"})

#: 안쪽 범위를 만드는 노드다(그 안의 이름은 모듈 수준 이름이 아닐 수 있다).
_SCOPES = (
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.Lambda,
    ast.ClassDef,
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


@dataclass(frozen=True)
class PartIsolatingWrites:
    """프로젝트(볼 파일) 전체에서 클래스 본문 밖에 `part_isolating`을 쓸 수 있는 코드의 요약.

    Attributes:
        anywhere: 모든 사용자 변환기에 닿을 수 있는 쓰기가 있다: `X.part_isolating = …`(누적·주석 대입·`del` 포함),
            리터럴 이름의 `setattr`·`delattr`(`builtins.setattr` 포함)·`__setattr__`, 대상을 정하지 못한 계산한 이름의
            쓰기(함수 안·매개변수·`cls`·호출 결과 대상, 별 인자, 계산한 이름의 `__setattr__`), 값으로 넘긴 `setattr`,
            `exec`·`eval`.
        classes: 모듈 맨 위의 계산한 이름 `setattr(X, name, …)`에서 `X`가 모듈 수준 프로젝트 클래스로 풀린 그 클래스
            이름(별칭은 풀린 클래스 이름).
    """

    anywhere: bool
    classes: frozenset[str]


def scan_part_isolating_writes(symbols: SymbolTable, paths: Iterable[str]) -> PartIsolatingWrites:
    """모듈들에서 클래스 본문 밖의 `part_isolating` 쓰기를 모은다(사용자 변환기를 처음 읽을 때 한 번 부른다).

    클래스 본문 맨 위의 `part_isolating = …`는 `ast.Name` 묶음이라 여기에 걸리지 않는다(`class_body_values`가 읽는다).
    클래스 사전(`__dict__`·`vars(cls)`)은 쓸 수 없는 mappingproxy라 보지 않는다. 프로젝트 밖 코드의 쓰기는 보지 않는다.

    Args:
        symbols: 이름 해석기.
        paths: 볼 모듈 경로.

    Returns:
        쓰기 요약.
    """
    anywhere = False
    classes: set[str] = set()
    for path in paths:
        index = symbols.index(path)
        if index is None:
            continue
        tree = index.module.tree
        callees = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
        for node, top in _nodes(tree):
            target = _write_target(node, callees)
            if target is _NO_WRITE:
                continue
            tied = _tied_class(symbols, path, target) if top and isinstance(target, ast.expr) else None
            if tied is None:
                anywhere = True
            else:
                classes.add(tied)
    return PartIsolatingWrites(anywhere, frozenset(classes))


#: `_write_target`가 쓰기가 아님을 알리는 표식이다(대상을 정하지 못한 쓰기 None과 구별한다).
_NO_WRITE = object()


def _nodes(tree: ast.Module) -> Iterator[tuple[ast.AST, bool]]:
    """모듈의 노드를 (노드, 모듈 맨 위 범위인지)로 차례로 낸다(재귀 없이).

    Args:
        tree: 모듈 구문 트리.

    Returns:
        (노드, 맨 위 범위) 반복자.
    """
    pending: list[tuple[ast.AST, bool]] = [(tree, True)]
    while pending:
        node, top = pending.pop()
        yield node, top
        inner = top and not isinstance(node, _SCOPES)
        pending.extend((child, inner) for child in ast.iter_child_nodes(node))


def _write_target(node: ast.AST, callees: set[int]) -> object:
    """노드가 `part_isolating`을 쓸 수 있는 코드면 계산한 이름 쓰기의 대상 식을, 대상과 무관하게 모든 변환기에 닿으면
    None을, 쓰기가 아니면 `_NO_WRITE`를 돌려준다.

    `setattr`·`delattr`는 이름(`setattr(…)`)과 속성(`builtins.setattr(…)`) 모양을 모두 보고, 호출하지 않고 값으로 넘긴
    것(`map(setattr, …)`)도 센다. `exec`·`eval`은 이름이나 `builtins.` 모양만 본다(`model.eval()` 같은 메서드는 아니다).

    Args:
        node: 구문 노드.
        callees: 이 모듈에서 호출의 함수 식으로 쓰인 노드 id.

    Returns:
        대상 식, None, 또는 `_NO_WRITE`.
    """
    if isinstance(node, ast.Attribute) and node.attr == _PART_ISOLATING and isinstance(node.ctx, (ast.Store, ast.Del)):
        return None
    if isinstance(node, (ast.Name, ast.Attribute)) and id(node) not in callees:
        return None if _builtin_name(node) in _SETTERS | _CODE_RUNNERS else _NO_WRITE
    if not isinstance(node, ast.Call) or not isinstance(node.func, (ast.Name, ast.Attribute)):
        return _NO_WRITE
    func = node.func
    name = func.id if isinstance(func, ast.Name) else func.attr
    if _builtin_name(func) in _CODE_RUNNERS:
        return None
    if name in _SETTER_METHODS:
        return _setter_method_target(node)
    if name in _SETTERS:
        return _setter_target(node)
    return _NO_WRITE


def _builtin_name(node: ast.Name | ast.Attribute) -> str | None:
    """노드가 이름(`setattr`)이거나 `builtins.` 속성이거나 `setattr`·`delattr` 속성이면 그 이름을 돌려준다.

    Args:
        node: 이름·속성 노드.

    Returns:
        이름, 아니면 None.
    """
    if isinstance(node, ast.Name):
        return node.id
    if node.attr in _SETTERS or (isinstance(node.value, ast.Name) and node.value.id == "builtins"):
        return node.attr
    return None


def _setter_target(call: ast.Call) -> object:
    """`setattr(X, name, …)`·`delattr(X, name)`의 쓰기 대상을 정한다.

    Args:
        call: 호출 식.

    Returns:
        리터럴 `part_isolating`이나 정하지 못한 모양이면 None, 다른 리터럴 이름이면 `_NO_WRITE`, 계산한 이름이면 `X`.
    """
    arguments = call.args
    if call.keywords or len(arguments) < 2 or any(isinstance(argument, ast.Starred) for argument in arguments[:2]):
        return None
    name = arguments[1]
    if isinstance(name, ast.Constant):
        return None if name.value == _PART_ISOLATING else _NO_WRITE
    return arguments[0]


def _setter_method_target(call: ast.Call) -> object:
    """`type.__setattr__(X, name, …)`·`X.__setattr__(name, …)`의 쓰기를 정한다(대상을 정하지 않는다).

    Args:
        call: 호출 식.

    Returns:
        다른 리터럴 이름만 주면 `_NO_WRITE`, 그 밖(리터럴 `part_isolating`, 계산한 이름, 별 인자)은 None.
    """
    constants = [argument.value for argument in call.args if isinstance(argument, ast.Constant)]
    if _PART_ISOLATING in constants or any(isinstance(argument, ast.Starred) for argument in call.args):
        return None
    return _NO_WRITE if any(isinstance(value, str) for value in constants) else None


def _tied_class(symbols: SymbolTable, path: str, target: ast.expr) -> str | None:
    """모듈 맨 위의 쓰기 대상이 모듈 수준 프로젝트 클래스로 풀리면 그 클래스 이름을 돌려준다.

    Args:
        symbols: 이름 해석기.
        path: 쓰기가 있는 모듈 경로.
        target: 대상 식.

    Returns:
        클래스 이름, 풀리지 않으면 None.
    """
    if not isinstance(target, (ast.Name, ast.Attribute)):
        return None
    symbol = symbols.resolve_expr(path, target)
    if isinstance(symbol, ProjectSymbol) and isinstance(symbol.node, ast.ClassDef) and "." not in symbol.qualname:
        return symbol.node.name
    return None


def custom_converter(
    symbols: SymbolTable, evaluator: Evaluator, path: str, node: ast.expr, writes: PartIsolatingWrites
) -> CustomConverter:
    """`url_map.converters`에 넣은 변환기 클래스 식을 읽는다.

    Args:
        symbols: 이름 해석기.
        evaluator: 상수 평가기.
        path: 식이 있는 모듈 경로.
        node: 변환기 클래스 식.
        writes: 프로젝트의 클래스 본문 밖 `part_isolating` 쓰기 요약.

    Returns:
        클래스의 `regex`·`part_isolating`(모르면 각각 None).
    """
    symbol = symbols.resolve_expr(path, node) if isinstance(node, (ast.Name, ast.Attribute)) else None
    info = analyze_class(symbols, symbol)
    if info is None:
        return CustomConverter(regex=None, part_isolating=None)
    part_isolating = None if _written(info, writes) else _part_isolating(symbols, evaluator, info)
    regex = class_regex(evaluator, info) if _regex_readable(info) else None
    return CustomConverter(regex=regex, part_isolating=part_isolating)


def _written(info: ClassInfo, writes: PartIsolatingWrites) -> bool:
    """클래스 본문 밖의 쓰기가 이 변환기의 `part_isolating`에 닿을 수 있는지 본다.

    Args:
        info: 변환기 클래스 분석 결과.
        writes: 프로젝트의 쓰기 요약.

    Returns:
        닿을 수 있으면 True.
    """
    if writes.anywhere:
        return True
    names = {
        entry.node.name
        for entry in info.chain
        if isinstance(entry, ProjectSymbol) and isinstance(entry.node, ast.ClassDef)
    }
    return bool(names & writes.classes)


def werkzeug_name(dotted: str) -> str | None:
    """외부 점 경로가 Werkzeug 기본 변환기 클래스면 그 클래스 이름을 돌려준다.

    Args:
        dotted: 외부 점 경로.

    Returns:
        클래스 이름, Werkzeug 변환기가 아니면 None.
    """
    module, _, name = dotted.rpartition(".")
    if (
        module == _WERKZEUG_MODULE or module.startswith(_WERKZEUG_MODULE + ".")
    ) and name in WERKZEUG_OWN_PART_ISOLATING:
        return name
    return None


def werkzeug_part_isolating(dotted: str) -> bool | None:
    """외부 점 경로가 Werkzeug 기본 변환기 클래스면 그 클래스의 `part_isolating`(물려받은 값 포함)을 돌려준다.

    Args:
        dotted: 외부 점 경로.

    Returns:
        값, Werkzeug 변환기가 아니면 None.
    """
    name = werkzeug_name(dotted)
    if name is None:
        return None
    own = WERKZEUG_OWN_PART_ISOLATING[name]
    return True if own is None else own


def _part_isolating(symbols: SymbolTable, evaluator: Evaluator, info: ClassInfo) -> bool | None:
    """분석한 변환기 클래스의 `part_isolating`을 Werkzeug가 정하는 대로 구한다.

    Args:
        symbols: 이름 해석기.
        evaluator: 상수 평가기.
        info: 변환기 클래스 분석 결과.

    Returns:
        값, 모르면 None.
    """
    if isinstance(info.symbol, ExternalSymbol):
        return werkzeug_part_isolating(info.symbol.dotted)
    if not info.order_known or not _plain_chain(info) or instance_may_set(symbols, info, _PART_ISOLATING):
        return None
    for position, entry in enumerate(info.chain):
        if isinstance(entry, ExternalSymbol):
            if entry.dotted in _TRANSPARENT_BASES:
                continue
            return _external_part_isolating(entry.dotted, info.chain[position + 1 :])
        assert isinstance(entry, ProjectSymbol) and isinstance(entry.node, ast.ClassDef)
        values = class_body_values(entry.node)
        if _PART_ISOLATING in values:
            value = evaluator.value(entry.path, values[_PART_ISOLATING])
            return value if isinstance(value, bool) else None
        if "regex" in values and (position == 0 or _converter_subclass(symbols, entry)):
            regex = evaluator.string(entry.path, values["regex"])
            return None if regex is None else "/" not in regex
    return None


def _external_part_isolating(dotted: str, rest: tuple[ProjectSymbol | ExternalSymbol | None, ...]) -> bool | None:
    """사슬에서 처음 만난 Werkzeug 변환기의 `part_isolating`을 정한다.

    클래스 사전에 값이 있으면 그 값이다. 물려받는 변환기(`UnicodeConverter` 등)는 그 뒤에 `object` 말고 다른 클래스가
    없을 때만 `BaseConverter`의 True다. 뒤의 클래스가 `BaseConverter`의 하위 클래스면 C3에서 `BaseConverter`보다 앞서
    값을 정할 수 있다.

    Args:
        dotted: Werkzeug 변환기 점 경로.
        rest: 사슬에서 그 뒤 항목.

    Returns:
        값, 모르면 None.
    """
    name = werkzeug_name(dotted)
    own = WERKZEUG_OWN_PART_ISOLATING[name] if name is not None else None
    if own is not None:
        return own
    later = [entry for entry in rest if not (isinstance(entry, ExternalSymbol) and entry.dotted in _TRANSPARENT_BASES)]
    return True if name is not None and not later else None


def _converter_subclass(symbols: SymbolTable, symbol: ProjectSymbol) -> bool:
    """프로젝트 클래스가 Werkzeug 변환기의 하위 클래스인지(만들 때 `BaseConverter.__init_subclass__`가 도는지) 본다.

    Args:
        symbols: 이름 해석기.
        symbol: 프로젝트 클래스.

    Returns:
        하위 클래스면 True.
    """
    return any(
        isinstance(entry, ExternalSymbol) and werkzeug_name(entry.dotted) is not None
        for entry in class_chain(symbols, symbol)
    )


def _plain_chain(info: ClassInfo) -> bool:
    """사슬이 프로젝트 클래스와 Werkzeug 변환기(와 `object`·`Generic`)로만 되어 있고 Werkzeug 변환기가 있는지 본다.

    Args:
        info: 프로젝트 변환기 클래스 분석 결과.

    Returns:
        그렇다면 True.
    """
    werkzeug = False
    for entry in info.chain:
        if isinstance(entry, ExternalSymbol):
            if entry.dotted in _TRANSPARENT_BASES:
                continue
            if werkzeug_name(entry.dotted) is None:
                return False
            werkzeug = True
        elif not isinstance(entry, ProjectSymbol):
            return False
    return werkzeug


def _regex_readable(info: ClassInfo) -> bool:
    """만든 변환기 객체의 `regex`가 클래스 속성 조회 값과 같다고 볼 수 있는지 본다.

    사슬 순서를 C3로 정했고, 사슬의 외부 클래스가 Werkzeug 변환기(인스턴스의 `regex`를 정하지 않는 것)나 `object`·
    `Generic`뿐이며 해석하지 못한 기반이 없을 때다. 프로젝트 클래스의 장식자·생성 메서드 등은 `class_regex`가 본다.

    Args:
        info: 변환기 클래스 분석 결과.

    Returns:
        그렇다면 True.
    """
    if isinstance(info.symbol, ExternalSymbol) or not info.order_known:
        return False
    for entry in info.chain:
        if isinstance(entry, ExternalSymbol):
            name = werkzeug_name(entry.dotted)
            if entry.dotted not in _TRANSPARENT_BASES and (name is None or name in _INSTANCE_REGEX):
                return False
        elif entry is None:
            return False
    return True
