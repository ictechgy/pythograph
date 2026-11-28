"""Flask `url_map.converters`에 등록한 사용자 변환기 클래스의 `regex`·`part_isolating`을 정적으로 읽는다.

Werkzeug 3.1.9 `werkzeug/routing/converters.py`: `BaseConverter`는 `regex = "[^/]+"`·`part_isolating = True`를
정의하고, `__init_subclass__`는 하위 클래스 본문이 `regex`를 정의하고 `part_isolating`을 정의하지 않으면
`cls.part_isolating = "/" not in cls.regex`로 둔다. `PathConverter`만 `part_isolating = False`이고 나머지 기본 변환기는
True를 물려받는다. 그래서 값은 사슬(MRO)에서 `part_isolating`을 본문에 묶었거나, Werkzeug 변환기의 하위 클래스로서
`regex`를 본문에 묶은 첫 클래스가 정한다: 앞의 것이면 그 값, 뒤의 것이면 그 정규식에 `/`가 없는지다(Werkzeug
변환기를 상속하지 않는 믹스인의 `regex`에는 훅이 돌지 않는다). 그런 프로젝트 클래스가 없으면 처음 만나는 Werkzeug
변환기의 값이다.

다음이면 값을 모른다(None): 사슬에 해석하지 못한 기반이나 Werkzeug 변환기·`object`가 아닌 외부 기반이 있거나
Werkzeug 변환기가 없다, 사슬의 프로젝트 클래스가 장식자·클래스 키워드(메타클래스 등)를 쓰거나 이름공간 전체를 바꿀 수
있다, 인스턴스 속성을 바꿀 수 있는 `__init__`·`__new__`·`__getattribute__`를 정의한다(Werkzeug는 만든 변환기 객체의
속성을 읽는다), 기반 프로젝트 클래스가 `__init_subclass__`를 정의한다(등록한 클래스 자신의 훅은 그 하위 클래스에만
돈다), 값이 리터럴이 아니다. 클래스 본문 밖에서 `part_isolating`을 쓸 수 있는 코드도 값을 모르게 한다
(`scan_part_isolating_writes`): 프로젝트 어디서든 그 이름의 속성을 쓰면 모든 사용자 변환기, 이름을 계산한
`setattr(X, name, …)`이면 끝 이름이 `X`인 사슬 클래스의 변환기다. 클래스 본문 밖의 `regex` 쓰기는 전처럼 보지 않는다.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass

from pythograph.routes.class_body import NAMESPACE_WRITES
from pythograph.routes.classes import ClassInfo, analyze_class, class_body_values, class_chain
from pythograph.routes.django.urlconf import class_regex
from pythograph.routes.flask.rules import CustomConverter
from pythograph.source.evaluate import Evaluator
from pythograph.source.symbols import ExternalSymbol, ProjectSymbol, SymbolTable

#: Werkzeug 기본 변환기 클래스(마지막 이름)의 `part_isolating`이다(Werkzeug 3.1.9 설치본에서 확인).
WERKZEUG_PART_ISOLATING: dict[str, bool] = {
    "BaseConverter": True,
    "UnicodeConverter": True,
    "AnyConverter": True,
    "PathConverter": False,
    "NumberConverter": True,
    "IntegerConverter": True,
    "FloatConverter": True,
    "UUIDConverter": True,
}

#: Werkzeug 변환기를 찾을 때 허용하는 모듈 접두사다(`werkzeug.routing`의 재수출과 `werkzeug.routing.converters`).
_WERKZEUG_MODULE = "werkzeug.routing"

#: 사슬에 있어도 값을 바꾸지 않는 외부 기반 클래스다.
_TRANSPARENT_BASES = frozenset({"builtins.object", "object"})

#: 만든 변환기 객체의 속성을 클래스 값과 다르게 만들 수 있는 메서드다.
_INSTANCE_HOOKS = frozenset({"__init__", "__new__", "__getattribute__"})

#: 클래스 본문 밖에서 쓰는지 찾는 속성 이름이다.
_PART_ISOLATING = "part_isolating"

#: 속성을 쓰거나 지우는 내장 함수와 그 메서드 이름이다.
_SETTERS = frozenset({"setattr", "delattr"})
_SETTER_METHODS = frozenset({"__setattr__", "__delattr__"})


@dataclass(frozen=True)
class PartIsolatingWrites:
    """프로젝트(볼 파일) 전체에서 클래스 본문 밖에 `part_isolating`을 쓸 수 있는 코드의 요약.

    Attributes:
        named: `X.part_isolating = …`(누적·주석 대입·`del` 포함)나 리터럴 이름의 `setattr`·`delattr`·`__setattr__`가
            있다. 대상이 어느 클래스인지(`self`·`cls`·별칭) 따지지 않고 모든 사용자 변환기의 값을 모르게 한다.
        computed: 이름을 계산한 `setattr(X, name, …)`·`delattr(X, name)`의 대상 끝 이름(`X`가 이름·속성일 때).
        untied: 이름을 계산한 쓰기의 대상이 이름·속성이 아니다(호출 결과 등, 모든 사용자 변환기의 값을 모른다).
    """

    named: bool
    computed: frozenset[str]
    untied: bool


def scan_part_isolating_writes(trees: Iterable[ast.Module]) -> PartIsolatingWrites:
    """모듈들에서 클래스 본문 밖의 `part_isolating` 쓰기를 모은다(사용자 변환기를 처음 읽을 때 한 번 부른다).

    클래스 본문 맨 위의 `part_isolating = …`는 `ast.Name` 묶음이라 여기에 걸리지 않는다(`class_body_values`가 읽는다).
    클래스 사전(`__dict__`·`vars(cls)`)은 쓸 수 없는 mappingproxy라 보지 않는다.

    Args:
        trees: 모듈 구문 트리들.

    Returns:
        쓰기 요약.
    """
    named = untied = False
    computed: set[str] = set()
    for tree in trees:
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Attribute)
                and node.attr == _PART_ISOLATING
                and isinstance(node.ctx, (ast.Store, ast.Del))
            ):
                named = True
            elif isinstance(node, ast.Call):
                kind, target = _setter_write(node)
                named = named or kind == "named"
                if kind == "computed":
                    if target is None:
                        untied = True
                    else:
                        computed.add(target)
    return PartIsolatingWrites(named, frozenset(computed), untied)


def _setter_write(call: ast.Call) -> tuple[str | None, str | None]:
    """호출이 `part_isolating`을 쓸 수 있는 `setattr`류인지 본다.

    Args:
        call: 호출 식.

    Returns:
        (`named`·`computed`·None, 계산한 이름 쓰기의 대상 끝 이름 또는 None).
    """
    func = call.func
    names = [
        argument for argument in call.args if isinstance(argument, ast.Constant) and argument.value == _PART_ISOLATING
    ]
    if isinstance(func, ast.Attribute) and func.attr in _SETTER_METHODS:
        return ("named" if names else None), None
    if not (isinstance(func, ast.Name) and func.id in _SETTERS and len(call.args) >= 2):
        return None, None
    name = call.args[1]
    if isinstance(name, ast.Constant):
        return ("named" if name.value == _PART_ISOLATING else None), None
    return "computed", _end_name(call.args[0])


def _end_name(node: ast.expr) -> str | None:
    """대상 식의 끝 이름(`Conv`, `module.Conv`의 `Conv`)을 돌려준다.

    Args:
        node: 대상 식.

    Returns:
        끝 이름, 이름·속성이 아니면 None.
    """
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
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
    return CustomConverter(regex=class_regex(evaluator, info), part_isolating=part_isolating)


def _written(info: ClassInfo, writes: PartIsolatingWrites) -> bool:
    """클래스 본문 밖의 쓰기가 이 변환기의 `part_isolating`에 닿을 수 있는지 본다.

    Args:
        info: 변환기 클래스 분석 결과.
        writes: 프로젝트의 쓰기 요약.

    Returns:
        닿을 수 있으면 True.
    """
    if writes.named or writes.untied:
        return True
    names = {
        entry.node.name
        for entry in info.chain
        if isinstance(entry, ProjectSymbol) and isinstance(entry.node, ast.ClassDef)
    }
    return bool(names & writes.computed)


def werkzeug_part_isolating(dotted: str) -> bool | None:
    """외부 점 경로가 Werkzeug 기본 변환기 클래스면 그 `part_isolating`을 돌려준다.

    Args:
        dotted: 외부 점 경로.

    Returns:
        값, Werkzeug 변환기가 아니면 None.
    """
    module, _, name = dotted.rpartition(".")
    if module == _WERKZEUG_MODULE or module.startswith(_WERKZEUG_MODULE + "."):
        return WERKZEUG_PART_ISOLATING.get(name)
    return None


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
    if not _plain_chain(info):
        return None
    for position, entry in enumerate(info.chain):
        if isinstance(entry, ExternalSymbol):
            # `_plain_chain`이 Werkzeug 변환기를 요구하고 `object`는 사슬 끝이라 여기서 만나는 외부 클래스는 그
            # 변환기다.
            return werkzeug_part_isolating(entry.dotted)
        assert isinstance(entry, ProjectSymbol) and isinstance(entry.node, ast.ClassDef)
        values = class_body_values(entry.node)
        if "part_isolating" in values:
            value = evaluator.value(entry.path, values["part_isolating"])
            return value if isinstance(value, bool) else None
        if "regex" in values and (position == 0 or _converter_subclass(symbols, entry)):
            regex = evaluator.string(entry.path, values["regex"])
            return None if regex is None else "/" not in regex
    return None


def _converter_subclass(symbols: SymbolTable, symbol: ProjectSymbol) -> bool:
    """프로젝트 클래스가 Werkzeug 변환기의 하위 클래스인지(만들 때 `BaseConverter.__init_subclass__`가 도는지) 본다.

    Args:
        symbols: 이름 해석기.
        symbol: 프로젝트 클래스.

    Returns:
        하위 클래스면 True.
    """
    return any(
        isinstance(entry, ExternalSymbol) and werkzeug_part_isolating(entry.dotted) is not None
        for entry in class_chain(symbols, symbol)
    )


def _plain_chain(info: ClassInfo) -> bool:
    """사슬이 Werkzeug의 클래스 속성 규칙만으로 `part_isolating`을 정하는 모양인지 본다.

    Args:
        info: 프로젝트 변환기 클래스 분석 결과.

    Returns:
        그렇다면 True.
    """
    werkzeug = False
    for position, entry in enumerate(info.chain):
        if isinstance(entry, ExternalSymbol):
            if entry.dotted in _TRANSPARENT_BASES:
                continue
            if werkzeug_part_isolating(entry.dotted) is None:
                return False
            werkzeug = True
        elif not isinstance(entry, ProjectSymbol) or not _plain_class(entry, position == 0):
            return False
    return werkzeug


def _plain_class(symbol: ProjectSymbol, registered: bool) -> bool:
    """사슬의 프로젝트 클래스가 클래스 속성 규칙 밖에서 값을 바꿀 수 없는지 본다.

    Args:
        symbol: 프로젝트 클래스.
        registered: 등록한 클래스 자신인지(자신의 `__init_subclass__`는 자신에게 돌지 않는다).

    Returns:
        바꿀 수 없으면 True.
    """
    node = symbol.node
    if not isinstance(node, ast.ClassDef) or node.decorator_list or node.keywords:
        return False
    values = class_body_values(node)
    hooks = _INSTANCE_HOOKS if registered else _INSTANCE_HOOKS | {"__init_subclass__"}
    return NAMESPACE_WRITES not in values and not any(name in values for name in hooks)
