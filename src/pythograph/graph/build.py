"""프로젝트를 읽어 호출 그래프를 만든다.

순서: 선언 색인 → 정의마다 자기 범위의 간선·호출 지점 → 장식자·상속 간선 → 뷰 클래스 핸들러와 디스패치 경로
→ `bound` 후보 호출의 값 흐름(`bound.py`) → 요청된 상속 멤버 정점(작업 목록으로 고정점까지) → 간선 정리·미해석 수·
한계 문구. 같은 입력이면 같은 그래프다(모든 목록을 id 순으로 정렬한다).
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass, field

from pythograph.graph.bound import BoundDispatcher, BoundSummary
from pythograph.graph.calls import CallOutcome, CallResolver, InheritedRequest, NameFilter, Target
from pythograph.graph.collect import collect_scope, self_attribute_uses
from pythograph.graph.exposure import ProgramFacts, collect_program, tests_joined
from pythograph.graph.flow import FlowAnalyzer
from pythograph.graph.framework import (
    DISPATCH_ENTRY,
    framework_closure,
    handler_names,
    is_callback_attribute,
)
from pythograph.graph.index import Definition, DefinitionIndex
from pythograph.graph.limitations import graph_limitations
from pythograph.graph.model import EVIDENCE_ORDER, CallGraph, GraphEdge, GraphNode, NodeLocation
from pythograph.graph.scope import Resolver
from pythograph.graph.source_diagnostics import source_statistics
from pythograph.graph.tasks import is_decorated
from pythograph.graph.values import ClassValue, FunctionValue
from pythograph.source.cancel import raise_if_cancelled
from pythograph.source.project import Project
from pythograph.source.symbols import SymbolTable


@dataclass
class NodeRecord:
    """만드는 중인 정점.

    Attributes:
        node: 정점.
        calls: 자기 호출 지점 해석 결과.
    """

    node: GraphNode
    calls: list[CallOutcome] = field(default_factory=list)


@dataclass
class GraphBuilder:
    """그래프를 조립하는 상태."""

    project: Project
    index: DefinitionIndex
    resolver: Resolver
    calls: CallResolver
    records: dict[str, NodeRecord] = field(default_factory=dict)
    edges: list[tuple[str, Target, str]] = field(default_factory=list)
    handlers: set[str] = field(default_factory=set)
    materialized: set[str] = field(default_factory=set)
    extra: dict[str, Counter[str]] = field(default_factory=dict)
    include_tests: bool = False
    scan: ModuleScan | None = None
    bound: BoundSummary = field(default_factory=BoundSummary)
    program: ProgramFacts | None = None

    def add_extra(self, node_id: str, reason: str, count: int) -> None:
        """호출 지점 밖의 미해석 수를 더한다(모든 모드에 더한다). 상속 멤버 정점은 나중에 만들어져도 된다.

        Args:
            node_id: 정점 id.
            reason: 이유.
            count: 수(0이면 더하지 않는다).
        """
        if count:
            self.extra.setdefault(node_id, Counter())[reason] += count

    def add_edges(self, source: str, targets: list[Target], evidence: str = "direct") -> None:
        """간선을 더한다.

        Args:
            source: 출발 정점 id.
            targets: 대상 목록.
            evidence: 근거 등급.
        """
        self.edges.extend((source, target, evidence) for target in targets)


def build_graph(project: Project, include_tests: bool) -> CallGraph:
    """호출 그래프를 만든다.

    Args:
        project: 분석 대상 프로젝트.
        include_tests: 테스트 소스를 정점으로 포함할지.

    Returns:
        호출 그래프.
    """
    symbols = SymbolTable(project)
    index = DefinitionIndex(project, symbols, include_tests)
    resolver = Resolver(index, symbols)
    scan = scan_modules(index)
    names, dynamic_writes = name_filter(index, scan)
    _configure_resolver(resolver, scan)
    builder = GraphBuilder(project, index, resolver, CallResolver(resolver, names), include_tests=include_tests)
    builder.scan = scan
    for definition in sorted(index.definitions.values(), key=lambda item: item.id):
        raise_if_cancelled()  # Ctrl+C로 멈출 수 있는 자리(정의 하나마다, `source.cancel`).
        _add_definition(builder, definition)
    for definition in index.classes():
        raise_if_cancelled()
        _add_view_handlers(builder, definition)
    _add_bound(builder)
    _materialize_requests(builder)
    return _finish(builder, dynamic_writes)


def _add_definition(builder: GraphBuilder, definition: Definition) -> None:
    """정의 하나의 정점·간선·호출 지점을 더한다.

    Args:
        builder: 조립 상태.
        definition: 정의.
    """
    record = NodeRecord(GraphNode(definition.id, definition.kind, definition_location(builder.index, definition)))
    builder.records[definition.id] = record
    facts = collect_scope(builder.calls, definition)
    record.calls.extend(facts.calls)
    builder.edges.extend((definition.id, target, evidence) for target, evidence in facts.edges)
    builder.add_edges(definition.id, _decorator_targets(builder, definition))
    if definition.kind == "class":
        bases = builder.resolver.linearizer.bases(definition)
        targets = [Target(entry.key, "inherit") for entry in bases if entry.kind == "project"]
        builder.add_edges(definition.id, targets)


def _decorator_targets(builder: GraphBuilder, definition: Definition) -> list[Target]:
    """정의 → 프로젝트 장식자(장식자 팩토리 호출이면 그 팩토리) 간선 대상이다. 같은 점 경로의 모든 정의 장식자를 본다.

    Args:
        builder: 조립 상태.
        definition: 정의.

    Returns:
        대상 목록.
    """
    if definition.parent is None:
        return []
    targets: list[Target] = []
    for node in definition.nodes:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for decorator in node.decorator_list:
            expr = decorator.func if isinstance(decorator, ast.Call) else decorator
            value = builder.resolver.value(definition.parent, expr)
            if isinstance(value, (FunctionValue, ClassValue)):
                targets.append(Target(value.definition.id, "decorator"))
    return targets


def _add_view_handlers(builder: GraphBuilder, definition: Definition) -> None:
    """뷰 클래스의 핸들러 정점마다 디스패치 경로 훅 간선을 더한다.

    Args:
        builder: 조립 상태.
        definition: 클래스 정의.
    """
    names = handler_names(builder.resolver, definition)
    if not names:
        return
    closure = framework_closure(builder.resolver, definition, [DISPATCH_ENTRY])
    targets = [
        Target(_hook_target(builder, definition, hook.definition), "dispatch")
        for hook in closure.hooks
        if hook.definition
    ]
    targets.extend(Target(_owner_id(member), "attribute") for member in closure.attributes)
    callbacks = sum(1 for member in closure.attributes if is_callback_attribute(builder.resolver, member))
    for name in names:
        handler = _handler_node(builder, definition, name)
        if handler is None:
            continue
        builder.handlers.add(handler)
        builder.add_edges(handler, targets)
        builder.add_extra(handler, "framework-callback", callbacks)
        builder.add_extra(handler, "dynamic-attribute", closure.rebound)
        if handler in builder.records and builder.resolver.linearizer.lookup(definition, name).kind == "rebound":
            # 자기 정의를 본문이 다시 묶었다: 요청이 그 정의 본문으로 간다고 볼 수 없다(상속은 `_add_inherited`가 센다).
            builder.add_extra(handler, "dynamic-attribute", 1)


def _handler_node(builder: GraphBuilder, definition: Definition, name: str) -> str | None:
    """핸들러 이름의 정점 id다(정의했으면 정의, 물려받았으면 상속 멤버 정점).

    Args:
        builder: 조립 상태.
        definition: 뷰 클래스.
        name: 핸들러 이름.

    Returns:
        정점 id, 멤버가 없으면 None.
    """
    member = builder.resolver.linearizer.lookup(definition, name)
    if member.kind in ("method", "rebound") and member.definition is not None:
        # 다시 묶은 핸들러도 routes가 이 클래스 기준 id로 내므로 정점은 있어야 한다.
        return builder.calls.exact_member(definition, member.definition)
    if member.kind == "framework-method":
        return builder.calls.framework_member(definition, name)
    return None


def _hook_target(builder: GraphBuilder, receiver: Definition, member: Definition) -> str:
    """정확한 수신자의 훅 정점 id다.

    Args:
        builder: 조립 상태.
        receiver: 수신자 클래스.
        member: 훅 메서드 정의.

    Returns:
        정점 id.
    """
    return builder.calls.exact_member(receiver, member)


def _owner_id(member: object) -> str:
    """클래스 속성 멤버를 정의한 클래스 id다.

    Args:
        member: 멤버 조회 결과.

    Returns:
        클래스 id.
    """
    owner = getattr(member, "owner", None)
    return owner.key if owner is not None else ""


def _add_bound(builder: GraphBuilder) -> None:
    """`bound` 후보 호출 지점마다 수신자 값 흐름으로 `bound` 간선을 더한다(상속 멤버 정점 요청 전에 한다).

    Args:
        builder: 조립 상태.
    """
    index, resolver = builder.index, builder.resolver
    assert builder.scan is not None
    whole = tests_joined(builder.project, builder.scan.imports)
    if whole and not builder.include_tests:
        # 테스트가 아닌 모듈이 테스트 소스를 import하면 테스트 소스도 프로그램이다(정점은 아니어도 흐름에 든다).
        index = DefinitionIndex(builder.project, index.symbols, include_tests=True)
        resolver = Resolver(index, index.symbols)
        _configure_resolver(resolver, scan_modules(index))
    facts = collect_program(builder.project, index, resolver, whole)
    builder.program = facts
    flows = FlowAnalyzer(index, resolver, facts)
    dispatcher = BoundDispatcher(builder.index, builder.calls, facts, flows)
    for node_id in sorted(builder.records):
        raise_if_cancelled()
        for outcome in builder.records[node_id].calls:
            if outcome.site is None:
                continue
            targets, reason = dispatcher.resolve(outcome.site)
            if targets:
                outcome.bound = targets
                builder.add_edges(node_id, targets, "bound")
                builder.bound.linked[outcome.reason] += 1
            else:
                builder.bound.open[reason or "no-project-method"] += 1
    builder.bound.unknown_writes = flows.unknown_target_writes()


def _materialize_requests(builder: GraphBuilder) -> None:
    """요청된 상속 멤버 정점을 고정점까지 만든다.

    Args:
        builder: 조립 상태.
    """
    while True:
        pending = [
            request for key, request in sorted(builder.calls.requests.items()) if key not in builder.materialized
        ]
        if not pending:
            break
        for request in pending:
            builder.materialized.add(request.id)
            if request.id not in builder.records:
                _add_inherited(builder, request)


def _add_inherited(builder: GraphBuilder, request: InheritedRequest) -> None:
    """상속 멤버 정점 하나와 그 간선을 더한다.

    Args:
        builder: 조립 상태.
        request: 요청.
    """
    location = definition_location(builder.index, request.receiver)
    builder.records[request.id] = NodeRecord(GraphNode(request.id, "inherited-method", location))
    member = builder.resolver.linearizer.lookup(request.receiver, request.name)
    if member.kind == "method" and member.definition is not None:
        builder.add_edges(request.id, [Target(member.definition.id, "inherit")])
        builder.add_edges(request.id, _exact_self_targets(builder, request.receiver, member.definition))
        rebound = _rebound_self_uses(builder, request.receiver, member.definition)
        builder.add_extra(request.id, "dynamic-attribute", rebound)
    elif member.kind == "rebound":
        # 부모 본문이 정의 뒤에 이름을 다시 묶었다: 옛 정의로 잇지 않고 구현을 모른다고 센다.
        builder.add_extra(request.id, "dynamic-attribute", 1)
    elif member.kind == "framework-method":
        _add_framework_member(builder, request)
    else:
        builder.add_extra(request.id, "framework-implementation", 1)


def _exact_self_targets(builder: GraphBuilder, receiver: Definition, method: Definition) -> list[Target]:
    """물려받은 메서드 본문의 `self.X` 사용을 정확한 수신자 클래스로 다시 푼 대상이다.

    Args:
        builder: 조립 상태.
        receiver: 정확한 수신자 클래스.
        method: 물려받은 메서드 정의.

    Returns:
        대상 목록.
    """
    targets: list[Target] = []
    for name, is_call in self_attribute_uses(method):
        member = builder.resolver.linearizer.lookup(receiver, name)
        if member.kind == "method" and member.definition is not None:
            if is_call or _is_property(builder, member.definition, name):
                targets.append(Target(builder.calls.exact_member(receiver, member.definition), "call"))
        elif member.kind == "framework-method" and is_call:
            targets.append(Target(builder.calls.framework_member(receiver, name), "call"))
        elif member.kind == "attribute" and member.owner is not None:
            targets.append(Target(member.owner.key, "attribute"))
    return targets


def _rebound_self_uses(builder: GraphBuilder, receiver: Definition, method: Definition) -> int:
    """물려받은 메서드 본문의 `self.X` 가운데 정확한 수신자에서 다시 묶인 메서드라 잇지 못한 사용 수다.

    Args:
        builder: 조립 상태.
        receiver: 정확한 수신자 클래스.
        method: 물려받은 메서드 정의.

    Returns:
        사용 수(이름과 호출 여부마다 하나).
    """
    count = 0
    for name, is_call in self_attribute_uses(method):
        member = builder.resolver.linearizer.lookup(receiver, name)
        if member.kind == "rebound" and member.definition is not None:
            count += is_call or _is_property(builder, member.definition, name)
    return count


def _is_property(builder: GraphBuilder, method: Definition, name: str) -> bool:
    """메서드가 property·cached_property인지 본다.

    Args:
        builder: 조립 상태.
        method: 메서드 정의.
        name: 이름.

    Returns:
        그렇다면 True.
    """
    if method.parent is None:
        return False
    decorators = builder.index.class_members(method.parent).decorators.get(name, set())
    return bool(decorators & {"property", "cached_property"})


def _add_framework_member(builder: GraphBuilder, request: InheritedRequest) -> None:
    """프레임워크가 구현한 상속 멤버 정점의 훅·속성 간선과 미해석 콜백 수를 더한다.

    Args:
        builder: 조립 상태.
        request: 요청.
    """
    closure = framework_closure(builder.resolver, request.receiver, [request.name])
    targets = [
        Target(_hook_target(builder, request.receiver, hook.definition), "framework")
        for hook in closure.hooks
        if hook.definition is not None
    ]
    targets.extend(Target(_owner_id(member), "attribute") for member in closure.attributes)
    builder.add_edges(request.id, targets)
    callbacks = sum(1 for member in closure.attributes if is_callback_attribute(builder.resolver, member))
    builder.add_extra(request.id, "framework-callback", callbacks)
    builder.add_extra(request.id, "dynamic-attribute", closure.rebound)


def definition_location(index: DefinitionIndex, definition: Definition) -> NodeLocation:
    """정의의 위치다(모듈은 경로만). 열은 1부터 시작하는 UTF-8 바이트 열이다.

    Args:
        index: 선언 색인.
        definition: 정의.

    Returns:
        위치.
    """
    node = definition.node
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return NodeLocation(definition.path)
    column = node.col_offset + 1
    module = index.module_of(definition.path)
    if module is not None and module.has_bom and node.lineno == 1:
        column += 3
    return NodeLocation(definition.path, node.lineno, column)


@dataclass
class ModuleScan:
    """모듈 AST를 한 번 훑어 모은 사실(이름 필터·해석기 다시 쓰기 규칙·테스트 소스 import 판정이 함께 쓴다).

    Attributes:
        names: 프로젝트가 정의하는 함수·클래스 이름과 속성으로 쓰는 이름.
        written: 속성으로 쓰는 이름(`obj.x = …`·누적·풀기·반복 대상, 리터럴 `setattr`).
        dynamic_lookup: 프로젝트 클래스가 `__getattr__`·`__getattribute__`를 정의하는지.
        dynamic_writes: 계산된 이름의 `setattr` 호출 수.
        global_paths: 함수 안 `global` 선언이 있는 모듈 경로.
        namespace_paths: 인자 없는 `globals()`·`vars()`·`locals()` 호출이 있는 모듈 경로.
        imports: 모듈 경로 → (모듈, import 문) 목록.
    """

    names: set[str] = field(default_factory=set)
    written: set[str] = field(default_factory=set)
    dynamic_lookup: bool = False
    dynamic_writes: int = 0
    global_paths: set[str] = field(default_factory=set)
    namespace_paths: set[str] = field(default_factory=set)
    imports: list[tuple[Definition, ast.Import | ast.ImportFrom]] = field(default_factory=list)


def scan_modules(index: DefinitionIndex) -> ModuleScan:
    """색인한 모듈의 AST를 한 번 훑는다.

    Args:
        index: 선언 색인.

    Returns:
        모은 사실.
    """
    scan = ModuleScan()
    for module in index.modules:
        raise_if_cancelled()
        for node in ast.walk(module.node):
            _scan_node(scan, module, node)
    return scan


def _scan_node(scan: ModuleScan, module: Definition, node: ast.AST) -> None:
    """노드 하나를 `ModuleScan`에 반영한다.

    Args:
        scan: 채울 사실.
        module: 모듈 정의.
        node: 노드.
    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        scan.names.add(node.name)
    if isinstance(node, ast.ClassDef):
        scan.dynamic_lookup = scan.dynamic_lookup or any(_is_dynamic_lookup(item) for item in node.body)
    elif isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
        scan.written.add(node.attr)
    elif isinstance(node, ast.Call) and _is_setattr(node):
        literal = _setattr_name(node)
        if literal is None:
            scan.dynamic_writes += 1
        else:
            scan.written.add(literal)
    elif isinstance(node, ast.Call) and _is_namespace_call(node):
        scan.namespace_paths.add(module.path)
    elif isinstance(node, ast.Global):
        scan.global_paths.add(module.path)
    elif isinstance(node, (ast.Import, ast.ImportFrom)):
        scan.imports.append((module, node))


def name_filter(index: DefinitionIndex, scan: ModuleScan) -> tuple[NameFilter, int]:
    """프로젝트가 정의·대입하는 속성 이름 집합을 만든다.

    Args:
        index: 선언 색인.
        scan: 모듈 AST 사실.

    Returns:
        (필터, 계산된 이름의 setattr 호출 수).
    """
    names = scan.names | scan.written
    for definition in index.classes():
        names.update(index.class_members(definition).attributes)
    return NameFilter(names, scan.dynamic_lookup), scan.dynamic_writes


def _configure_resolver(resolver: Resolver, scan: ModuleScan) -> None:
    """해석기에 다시 쓰기 규칙의 입력(속성으로 쓰는 이름, `global` 선언 모듈)을 넣는다.

    해석기는 이 이름의 모듈 전역·클래스 본문 값을 정확한 값으로 보지 않는다(몽키패치·인스턴스 속성이 가린다).

    Args:
        resolver: 값 해석기.
        scan: 모듈 AST 사실.
    """
    resolver.written_attributes = frozenset(scan.written)
    resolver.global_paths = frozenset(scan.global_paths)
    resolver.namespace_paths = frozenset(scan.namespace_paths)


def _is_namespace_call(node: ast.Call) -> bool:
    """인자 없는 `globals()`·`vars()`·`locals()` 호출인지 본다.

    Args:
        node: 호출.

    Returns:
        그렇다면 True.
    """
    return isinstance(node.func, ast.Name) and node.func.id in ("globals", "vars", "locals") and not node.args


def _is_dynamic_lookup(statement: ast.stmt) -> bool:
    """클래스 본문 문장이 `__getattr__`·`__getattribute__` 정의인지 본다(모듈 수준 PEP 562 `__getattr__`은 뺀다 —
    모듈 속성은 모듈 값으로 따로 풀고, 모르면 이미 미해석이다).

    Args:
        statement: 클래스 본문 문장.

    Returns:
        그렇다면 True.
    """
    names = ("__getattr__", "__getattribute__")
    return isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)) and statement.name in names


def _is_setattr(node: ast.Call) -> bool:
    """`setattr(...)` 호출인지 본다.

    Args:
        node: 호출.

    Returns:
        그렇다면 True.
    """
    return isinstance(node.func, ast.Name) and node.func.id == "setattr" and len(node.args) >= 2


def _setattr_name(node: ast.Call) -> str | None:
    """`setattr`의 리터럴 이름을 돌려준다.

    Args:
        node: setattr 호출.

    Returns:
        이름, 리터럴이 아니면 None.
    """
    name = node.args[1]
    return name.value if isinstance(name, ast.Constant) and isinstance(name.value, str) else None


def _finish(builder: GraphBuilder, dynamic_writes: int) -> CallGraph:
    """정점·간선을 정리하고 미해석 수와 한계를 계산한다.

    Args:
        builder: 조립 상태.
        dynamic_writes: 계산된 이름의 setattr 호출 수.

    Returns:
        호출 그래프.
    """
    nodes = [_finish_node(builder.records[key], builder.extra.get(key, Counter())) for key in sorted(builder.records)]
    edges = merge_edges(builder.edges, set(builder.records))
    statistics = _statistics(builder, nodes, edges, dynamic_writes)
    limitations = graph_limitations(builder.project, statistics)
    return CallGraph(nodes, edges, limitations, statistics)


def _finish_node(record: NodeRecord, extra: Counter[str]) -> GraphNode:
    """정점의 모드별 미해석 수와 이유를 채운다.

    Args:
        record: 정점 기록.
        extra: 호출 지점 밖의 미해석 수.

    Returns:
        정점.
    """
    raise_if_cancelled()  # 정점마다 Ctrl+C로 멈출 수 있는 자리(`source.cancel`).
    reasons: Counter[str] = Counter(extra)
    partial = linked = linked_partial = 0
    for outcome in record.calls:
        if outcome.status == "unresolved":
            reasons[outcome.reason] += 1
            linked += bool(outcome.bound)
        elif outcome.status == "partial":
            partial += 1
            reasons[outcome.reason] += 1
            linked_partial += bool(outcome.bound)
    base = sum(reasons.values())
    # 등급이 포개지므로(direct ⊂ bound ⊂ candidate) 약한 모드일수록 미해석 수가 작거나 같다.
    record.node.unresolved = {
        "direct": base,
        "bound": base - linked - linked_partial,
        "candidates": base - partial - linked,
    }
    record.node.reasons = dict(sorted(reasons.items()))
    return record.node


def merge_edges(raw: list[tuple[str, Target, str]], nodes: set[str]) -> list[GraphEdge]:
    """간선을 (출발, 도착, 등급)마다 하나로 합치고, 더 강한 간선이 종류를 모두 싣는 약한 간선은 뺀다.

    약한 간선이 빠져도 어느 모드의 순회도 바뀌지 않는다(tsograph 스냅샷 규칙과 같다).

    Args:
        raw: (출발, 대상, 등급) 목록.
        nodes: 존재하는 정점 id.

    Returns:
        정렬한 간선 목록.
    """
    grouped: dict[tuple[str, str], dict[str, set[str]]] = {}
    for source, target, evidence in raw:
        if target.node_id in nodes and source in nodes:
            grouped.setdefault((source, target.node_id), {}).setdefault(evidence, set()).add(target.kind)
    result: list[GraphEdge] = []
    for (source_id, target_id), tiers in sorted(grouped.items()):
        covered: set[str] = set()
        for evidence in EVIDENCE_ORDER:
            kinds = tiers.get(evidence)
            if kinds is None or kinds <= covered:
                continue
            result.append(GraphEdge(source_id, target_id, tuple(sorted(kinds)), evidence))
            covered |= kinds
    return result


def _statistics(
    builder: GraphBuilder, nodes: list[GraphNode], edges: list[GraphEdge], dynamic_writes: int
) -> dict[str, object]:
    """스냅샷 집계를 만든다.

    Args:
        builder: 조립 상태.
        nodes: 정점.
        edges: 간선.
        dynamic_writes: 계산된 이름의 setattr 호출 수.

    Returns:
        집계 사전.
    """
    statuses: Counter[str] = Counter()
    unresolved: Counter[str] = Counter()
    partial: Counter[str] = Counter()
    extra: Counter[str] = Counter()
    for node_id, record in builder.records.items():
        extra.update(builder.extra.get(node_id, Counter()))
        for outcome in record.calls:
            statuses[outcome.status] += 1
            if outcome.status == "unresolved":
                unresolved[outcome.reason] += 1
            elif outcome.status == "partial":
                partial[outcome.reason] += 1
    return {
        "nodes": dict(sorted(Counter(node.kind for node in nodes).items())),
        "edges": dict(sorted(Counter(kind for edge in edges for kind in edge.kinds).items())),
        "edgesByEvidence": dict(sorted(Counter(edge.evidence for edge in edges).items())),
        "callSites": dict(sorted(statuses.items())),
        "unresolvedCalls": dict(sorted(unresolved.items())),
        "partialCalls": dict(sorted(partial.items())),
        "frameworkUnresolved": dict(sorted(extra.items())),
        "viewHandlers": len(builder.handlers),
        "frameworkEntries": _framework_entries(builder),
        "boundDispatch": _bound_statistics(builder),
        "dynamicAttributeWrites": dynamic_writes,
        "unparsedFiles": builder.index.unparsed,
        "sourceAnalysis": source_statistics(builder.project, builder.include_tests),
        "mroApproximated": len(builder.resolver.linearizer.approximated),
    }


def _framework_entries(builder: GraphBuilder) -> dict[str, int]:
    """프레임워크가 부르는 함수(Celery 태스크·Django 시그널 수신자) 수를 종류별로 센다.

    Args:
        builder: 조립 상태.

    Returns:
        종류 → 수(정렬).
    """
    counts: Counter[str] = Counter()
    for definition in builder.index.definitions.values():
        if definition.kind in ("function", "method") and is_decorated(definition):
            kind = builder.calls.tasks.kind(definition)
            if kind is not None:
                counts[kind] += 1
    return dict(sorted(counts.items()))


def _bound_statistics(builder: GraphBuilder) -> dict[str, object]:
    """`bound` 집계: 이은 호출(원래 이유별), 열린 후보(열린 이유별), 프로그램 판정, 모델링하지 않은 쓰기 수.

    Args:
        builder: 조립 상태.

    Returns:
        집계 사전.
    """
    facts = builder.program
    assert facts is not None
    return {
        "linked": dict(sorted(builder.bound.linked.items())),
        "open": dict(sorted(builder.bound.open.items())),
        "program": "library" if facts.library is not None else "application",
        "scanIncomplete": facts.incomplete is not None,
        "wholeProgramTests": facts.whole,
        "unknownTargetWrites": builder.bound.unknown_writes,
    }
