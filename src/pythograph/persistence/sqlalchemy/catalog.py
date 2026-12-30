"""SQLAlchemy 2.x·Flask-SQLAlchemy 3 매핑 목록: Declarative 클래스·Core `Table` → 테이블·컬럼.

규칙은 SQLAlchemy 2.0.54·Flask-SQLAlchemy 3.1.1 소스로 확인했다(`docs/PERSISTENCE.md`):

- Declarative 기반: `DeclarativeBase`·`DeclarativeBaseNoMeta` 하위 클래스, `declarative_base()`,
  `registry().generate_base()`, Flask-SQLAlchemy `db.Model`.
- 테이블 이름: 자기 `__table__`(Core `Table`), 자기 `__tablename__`, 매핑되지 않은 믹스인·추상 클래스의
  `__tablename__` 순서다. 매핑된 부모의 이름은 물려받지 않는다(`_ClassScanMapperConfig._scan_attributes`).
  이름이 없고 매핑된 부모가 있으면 단일 테이블 상속이라 부모 테이블을 쓴다.
- Flask-SQLAlchemy는 이름이 없으면 `camel_to_snake_case(클래스 이름)`을 붙인다(`should_set_tablename`). 매핑된
  부모가 있을 때 자기 기본 키 컬럼이 없으면 단일 테이블 상속으로 부모 테이블을 쓴다(`__table_cls__`).
  `disable_autonaming=True`거나 `model_class`가 이미 만든 declarative 클래스면 자동 이름이 없다.
- 컬럼 이름: `Column`·`mapped_column`의 첫 위치 문자열(리터럴 또는 문자열 상수 이름) 또는 `name=`, 없으면 속성
  이름. `x: Mapped[T]`만 있는 주석도 컬럼이다. 믹스인 컬럼은 각 매핑 클래스에 복사된다.
- 스키마: `__table_args__`의 `schema`, 없으면 기반 `MetaData(schema=...)`. 물려받은 `__table_args__`의 값 식은 그것을
  선언한 클래스(믹스인·추상 부모)의 모듈에서 읽는다.
- 클래스 본문의 조건 블록·`+=`·`del`이 건드리는 `__tablename__`·`__table__`·`__table_args__`는 값을 모른다.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field

from pythograph.persistence.model import RelationName
from pythograph.persistence.names import FSA_NAMING, MAX_FSA2_AUTONAME_LENGTH
from pythograph.persistence.scope import conditional_names, inline_names, unsettled_names
from pythograph.source.cancel import raise_if_cancelled
from pythograph.source.evaluate import UNKNOWN, Evaluator
from pythograph.source.project import SourceModule
from pythograph.source.symbols import (
    ExternalSymbol,
    ProjectSymbol,
    Symbol,
    SymbolTable,
    ValueSymbol,
    is_external,
)
from pythograph.source.syntax import parse_annotation

#: 상속 사슬을 따라가는 최대 깊이다.
MAX_CLASS_DEPTH = 32

#: 값을 모르는 `__table_args__` 자리표시다(dict·tuple이 아니라 `_schema`가 스키마를 모르는 것으로 읽는다).
_UNKNOWN_TABLE_ARGS = ast.Constant(value=...)

#: 인자는 있지만 값을 모르는 관계 인자 자리표시다(이름·문자열이 아니라 대상·연결 테이블로 풀리지 않는다).
_UNREADABLE = ast.Constant(value=...)

#: Declarative 기반 클래스의 외부 점 경로다.
_DECLARATIVE_BASES = frozenset(
    {
        "sqlalchemy.orm.DeclarativeBase",
        "sqlalchemy.orm.DeclarativeBaseNoMeta",
        "sqlalchemy.orm.decl_api.DeclarativeBase",
        "sqlalchemy.orm.decl_api.DeclarativeBaseNoMeta",
    }
)

#: `declarative_base()` 함수의 외부 점 경로다.
_DECLARATIVE_FACTORIES = frozenset(
    {
        "sqlalchemy.orm.declarative_base",
        "sqlalchemy.orm.decl_api.declarative_base",
        "sqlalchemy.ext.declarative.declarative_base",
    }
)

#: Flask-SQLAlchemy 확장 클래스의 외부 점 경로다.
_FSA_CLASSES = frozenset({"flask_sqlalchemy.SQLAlchemy", "flask_sqlalchemy.extension.SQLAlchemy"})

#: SQLAlchemy가 공개하는 이름을 찾을 모듈이다. Flask-SQLAlchemy `db.<이름>`도 같은 이름으로 본다.
_SQLALCHEMY_MODULES = ("sqlalchemy.", "sqlalchemy.orm.", "sqlalchemy.schema.", "sqlalchemy.sql.")


@dataclass(frozen=True)
class BaseInfo:
    """Declarative 기반의 이름 규칙.

    Attributes:
        autonaming: Flask-SQLAlchemy 자동 이름을 쓰는지(모르면 None).
        schema: 기반 `MetaData`의 스키마(없으면 None).
        fsa: Flask-SQLAlchemy `db.Model`인지.
    """

    autonaming: bool | None
    schema: str | None
    fsa: bool


@dataclass(frozen=True)
class SaColumn:
    """매핑 클래스의 컬럼 속성.

    Attributes:
        key: 속성 이름.
        column: 컬럼 이름(모르면 None).
        owner: 컬럼을 가진 테이블의 클래스 키.
        primary_key: 기본 키인지.
        node: 선언 위치.
        path: 선언 모듈.
    """

    key: str
    column: str | None
    owner: str
    primary_key: bool
    node: ast.AST | None
    path: str


@dataclass(frozen=True)
class SaRelationship:
    """매핑 클래스의 관계 속성.

    Attributes:
        key: 속성 이름.
        target: 대상 클래스 키(모르면 None).
        secondary: 연결 테이블 이름(없으면 None, 모르면 `...`).
    """

    key: str
    target: str | None
    secondary: object


@dataclass
class SaModel:
    """매핑 클래스 하나.

    Attributes:
        key: 심볼 id.
        name: 클래스 이름.
        path: 모듈 경로.
        node: 클래스 정의.
        base: 기반 이름 규칙.
        table_owner: 테이블을 가진 클래스 키(단일 테이블 상속이면 조상, 모르면 None).
        table: 자기 테이블 이름(테이블 소유자일 때, 모르면 None).
        columns: 컬럼 속성.
        relationships: 관계 속성.
        parents: 매핑된 부모 클래스 키.
        abstract: `__abstract__`인지.
    """

    key: str
    name: str
    path: str
    node: ast.ClassDef
    base: BaseInfo
    table_owner: str | None = None
    table: RelationName | None = None
    columns: dict[str, SaColumn] = field(default_factory=dict)
    relationships: dict[str, SaRelationship] = field(default_factory=dict)
    parents: list[str] = field(default_factory=list)
    abstract: bool = False


@dataclass
class SaTable:
    """Core `Table`·`table()` 하나.

    Attributes:
        name: 테이블 이름(모르면 None).
        columns: 컬럼 이름 집합(`c.<이름>` 접근용).
        node: `Table(...)` 호출.
        path: 모듈 경로.
    """

    name: RelationName | None
    columns: set[str]
    node: ast.Call
    path: str


#: MRO 순서의 프로젝트 조상과, 그 본문을 직접 물려받는지(추상 부모·믹스인 쪽 조상인지)다.
_Lineage = list[tuple[ProjectSymbol, bool]]
#: 문장이 다시 묶으면서 지운 컬럼 선언이다: 속성 키 → (컬럼 호출, 컬럼 이름을 모르는 선언이었는지).
_Previous = dict[str, tuple[ast.Call | None, bool]]
#: 클래스 본문을 위에서 아래로 읽는 동안 그때까지 본문이 묶은 이름이다: 이름 → 바깥 범위에서 읽을 수 있는 값 식
#: (`User = Account`의 `Account`). 조건 블록·정의·구조 분해처럼 값을 모르는 묶음은 None이다.
_Env = dict[str, "ast.expr | None"]


@dataclass(frozen=True)
class _Spread:
    """`relationship(**사전)`이 넘기는 인자.

    Attributes:
        values: 인자 이름 → 값 식(값을 모르면 `_UNREADABLE`).
        complete: 넘기는 인자를 모두 읽었는지.
    """

    values: dict[str, ast.expr]
    complete: bool


@dataclass
class _ClassBody:
    """클래스 본문에서 읽은 매핑 재료."""

    tablename: object = None
    tablename_none: bool = False
    table: ast.expr | None = None
    table_args: ast.expr | None = None
    abstract: bool = False
    columns: list[tuple[str, ast.Call | None, ast.AST]] = field(default_factory=list)
    # 관계 속성: (키, `relationship(…)` 호출, 그 문장을 실행할 때까지 본문이 묶은 이름, 속성 주석).
    relationships: list[tuple[str, ast.Call, _Env, ast.expr | None]] = field(default_factory=list)
    # 조건 블록이 다시 묶거나 지울 수 있어 컬럼 이름을 확정하지 못하는 속성 키다.
    unknown_columns: set[str] = field(default_factory=set)
    # 본문이 묶었지만 컬럼으로 읽지 못한 속성 키다(`note = something()`, 관계, 메서드). 클래스 사전에 그 이름이
    # 있으므로 MRO 뒤쪽 조상의 같은 이름 컬럼·관계를 가린다.
    shadowed: set[str] = field(default_factory=set)
    # 본문이 앞서 다시 묶은 이름으로 부른 호출을 값으로 가진 속성 키다(`def Column(…): …` 뒤의 `id = Column(…)`).
    # 그 호출이 무엇을 돌려주는지 모르므로 기본 키 컬럼일 수도 있다(`_place_table`).
    opaque: set[str] = field(default_factory=set)


class SqlAlchemyCatalog:
    """프로젝트의 SQLAlchemy 매핑 목록."""

    def __init__(self, symbols: SymbolTable, modules: list[SourceModule], fsa_majors: tuple[int, ...] = (3,)) -> None:
        """목록을 만든다.

        Args:
            symbols: 이름 해석기.
            modules: 매핑을 찾을 모듈.
            fsa_majors: Flask-SQLAlchemy 자동 이름 후보 메이저(버전을 모르면 2와 3).
        """
        self.symbols = symbols
        self.fsa_majors = fsa_majors
        self.naming_disagreements = 0
        # 2.x 규칙을 적용하지 않아 자동 이름을 모르는 긴 클래스 이름 수다(`_auto_name`). 두 규칙이 다른 이름 수
        # (`naming_disagreements`)와 따로 센다.
        self.long_autoname_classes = 0
        self.evaluator = Evaluator(symbols)
        self.models: dict[str, SaModel] = {}
        self.tables: dict[int, SaTable] = {}
        self.models_by_path: dict[str, list[SaModel]] = {}
        self.tables_by_path: dict[str, list[SaTable]] = {}
        self.unknown_tablenames = 0
        self.unsupported: set[str] = set()
        self._bodies: dict[str, _ClassBody] = {}
        # 모듈 변수 (경로, 이름) → `relationship(**변수)`가 넘기는 인자다.
        self._spreads: dict[tuple[str, str], _Spread] = {}
        self._import_targets: dict[str, dict[str, list[str]]] = {}
        # 믹스인 클래스의 선형화다((클래스, 깊이) → 자기와 프로젝트 조상의 MRO 순서). 다이아몬드 상속에서 같은
        # 조상을 경로마다 다시 펴지 않게 기억한다. 깊이를 키에 넣어 깊이 상한에서 잘린 결과가 메모 없는 결과와 같다.
        self._mixin_orders: dict[tuple[str, int], tuple[ProjectSymbol, ...]] = {}
        self._bases: dict[str, BaseInfo | None] = {}
        self._classes: dict[str, ProjectSymbol] = {}
        # `_resolve`의 "매핑이 아니다" 결과를 기억한다. 깊이 절단이 끼지 않은 결과는 어느 깊이에서나 같아 키만으로
        # 둔다. 끼어든 결과는 깊이에 따라 다르고 뒤에 조상이 매핑으로 풀리면 달라질 수 있어 (키, 깊이)와 그때의 매핑
        # 수로 둔다. 깊이 절단(기억한 절단 결과를 다시 쓴 것 포함)은 `_depth_cuts`로 세어 결과가 절단에 기댔는지 가린다.
        self._non_models: set[str] = set()
        self._cut_misses: dict[tuple[str, int], int] = {}
        self._depth_cuts = 0
        for module in modules:
            raise_if_cancelled()  # 모듈마다 Ctrl+C로 멈출 수 있는 자리(`source.cancel`).
            self._collect_module(module)
        for key in list(self._classes):
            self._resolve(key, 0)
        for model in list(self.models.values()):
            self._link_relationships(model)
        self._index_by_path()

    def _index_by_path(self) -> None:
        """선언 모듈 경로마다 그 모듈의 매핑 클래스와 Core 테이블을 카탈로그 순서대로 모은다.

        모듈마다 전체 목록을 돌며 경로로 거르면 모듈 수 × (매핑 + 테이블) 수가 들어 생성자 끝에서 한 번 만든다.
        생성자가 끝난 뒤에는 매핑·테이블을 더하지 않으므로 색인이 낡지 않는다.
        """
        for model in self.models.values():
            self.models_by_path.setdefault(model.path, []).append(model)
        for table in self.tables.values():
            self.tables_by_path.setdefault(table.path, []).append(table)

    # ------------------------------------------------------------------ 조회

    def relation(self, key: str) -> RelationName | None:
        """매핑 클래스의 테이블 이름을 돌려준다.

        Args:
            key: 클래스 키.

        Returns:
            관계 이름 또는 None.
        """
        model = self.models.get(key)
        if model is None or model.table_owner is None:
            return None
        owner = self.models.get(model.table_owner)
        return owner.table if owner is not None else None

    def ancestors(self, key: str) -> list[str]:
        """조인 상속으로 함께 읽는 조상 테이블 소유 클래스를 돌려준다.

        Args:
            key: 클래스 키.

        Returns:
            조상 키 목록(자기 테이블 소유자 제외).
        """
        found: list[str] = []
        model = self.models.get(key)
        own = model.table_owner if model else None
        pending = list(model.parents) if model else []
        while pending and len(found) <= MAX_CLASS_DEPTH:
            current = self.models.get(pending.pop(0))
            if current is None:
                continue
            owner = current.table_owner
            if owner is not None and owner != own and owner not in found:
                found.append(owner)
            pending.extend(current.parents)
        return found

    def model_for_symbol(self, symbol: Symbol | None) -> str | None:
        """해석 결과가 매핑 클래스면 키를 돌려준다.

        Args:
            symbol: 해석 결과.

        Returns:
            클래스 키 또는 None.
        """
        if isinstance(symbol, ProjectSymbol) and symbol.id in self.models and not self.models[symbol.id].abstract:
            return symbol.id
        return None

    def table_for_symbol(self, symbol: Symbol | None) -> SaTable | None:
        """해석 결과가 모듈 수준 Core 테이블 하나로 증명되면 돌려준다.

        다시 묶이는 이름(두 번 이상 묶이거나 조건·반복·예외 블록 안에서 묶이는 등, `SymbolTable.proven`)은 실행
        경로에 따라 다른 테이블을 가리키므로 테이블로 풀지 않는다. 호출자는 풀지 못한 식처럼 다룬다: 쿼리 엔터티는
        dynamic 사실과 `dynamic-relation-names:`, `__table__`은 계산된 테이블 이름, `secondary=`는 모르는 연결
        테이블이다.

        Args:
            symbol: 해석 결과.

        Returns:
            테이블 또는 None.
        """
        if isinstance(symbol, ValueSymbol) and isinstance(symbol.node, ast.Call) and self.symbols.proven(symbol):
            return self.tables.get(id(symbol.node))
        return None

    # ------------------------------------------------------------------ 모으기

    def _collect_module(self, module: SourceModule) -> None:
        """모듈 수준 클래스와 Core 테이블 대입을 모은다.

        Args:
            module: 모듈.
        """
        for node in ast.walk(module.tree):
            if isinstance(node, ast.Call) and self.is_table_call(module.path, node):
                self.tables[id(node)] = self._core_table(module.path, node)
        for statement in module.tree.body:
            if isinstance(statement, ast.ClassDef):
                symbol = ProjectSymbol(module.path, statement.name, statement)
                self._classes[symbol.id] = symbol

    def sqlalchemy_name(self, path: str, node: ast.expr) -> str | None:
        """식이 SQLAlchemy 공개 이름(또는 Flask-SQLAlchemy `db.<이름>`)이면 마지막 이름을 돌려준다.

        Args:
            path: 모듈 경로.
            node: 식.

        Returns:
            이름(`Column`, `select` 등) 또는 None. 모듈이 그 이름을 import 말고 다른 것으로도 묶으면 None이다
            (`_imported_only`).
        """
        if isinstance(node, ast.Attribute) and self.fsa_instance(path, node.value) is not None:
            return node.attr
        resolved = self.symbols.resolve_expr(path, node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        if isinstance(resolved, ExternalSymbol) and resolved.dotted.startswith(_SQLALCHEMY_MODULES):
            return resolved.dotted.rsplit(".", 1)[-1] if self._imported_only(path, node) else None
        return None

    def _imported_only(self, path: str, node: ast.expr) -> bool:
        """식의 뿌리 이름을 모듈이 import로만 묶는지 본다.

        `from sqlalchemy.orm import deferred` 뒤에 `if True: deferred = lambda col: …`처럼 모듈이 그 이름을 대입·정의·
        반복 변수로 다시 묶거나 어느 함수가 `global`로 선언하면, import가 가리키는 SQLAlchemy 함수라고 증명하지
        못한다. import만 여러 번이면 끝 이름이 모두 같을 때만 믿는다(`try: from sqlalchemy.orm import declarative_base`
        / `except ImportError: from sqlalchemy.ext.declarative import declarative_base`).

        Args:
            path: 모듈 경로.
            node: 그 모듈의 식.

        Returns:
            import로만 묶으면(또는 모듈이 그 이름을 묶지 않으면) True.
        """
        root = node
        while isinstance(root, ast.Attribute):
            root = root.value
        index = self.symbols.index(path)
        if not isinstance(root, ast.Name) or index is None:
            return True
        if path not in self._import_targets:
            self._import_targets[path] = _module_import_targets(index.module.tree)
        targets = self._import_targets[path].get(root.id, [])
        summary = index.bindings()
        return (
            root.id not in summary.declared_globals
            and summary.counts[root.id] == len(targets)
            and len({target.rsplit(".", 1)[-1] for target in targets}) <= 1
        )

    def _shadowed(self, symbol: ProjectSymbol, node: ast.expr, env: _Env) -> bool:
        """클래스 본문 식의 뿌리 이름을 그 클래스나 바깥 함수가 이미 다시 묶어 모듈 수준 묶음을 가리는지 본다.

        모듈이 `from sqlalchemy.orm import deferred`를 했어도 클래스 본문이 앞서 `def deferred(col): …`를 두었거나
        바깥 함수가 `Column`을 매개변수로 받으면 그 안의 `deferred(…)`·`Column(…)`은 SQLAlchemy 호출이 아니다. 이름
        해석은 모듈 수준 묶음만 보므로 클래스 속성 값을 읽기 전에 걸러 낸다.

        클래스 본문은 위에서 아래로 실행되고, 본문이 묶는 이름도 묶기 전에는 모듈 전역을 읽는다. 그래서 이 문장보다
        앞에서 묶은 이름(`env`)만 가린다. `id = db.Column(…, primary_key=True)` 두 줄 아래의 `db = Column(Integer)`는
        앞의 `db.Column`을 가리지 않고, 그 줄의 우변 `Column(Integer)`도 `db`를 묶기 전에 평가된다.

        Args:
            symbol: 클래스.
            node: 클래스 본문의 식.
            env: 이 문장을 실행할 때까지 본문이 묶은 이름.

        Returns:
            지역 묶음이 가리면 True.
        """
        root = node
        while isinstance(root, (ast.Attribute, ast.Subscript)):
            root = root.value
        index = self.symbols.index(symbol.path)
        if not isinstance(root, ast.Name) or index is None:
            return False
        owner = index.lexical().owner(root)
        if owner is None:
            return False
        return root.id in env if owner.node is symbol.node else True

    def fsa_instance(self, path: str, node: ast.expr) -> ast.Call | None:
        """식이 Flask-SQLAlchemy 확장 객체(`db = SQLAlchemy(...)`)면 생성 호출을 돌려준다.

        Args:
            path: 모듈 경로.
            node: 식.

        Returns:
            생성 호출 또는 None.
        """
        resolved = self.symbols.resolve_expr(path, node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        if not (isinstance(resolved, ValueSymbol) and isinstance(resolved.node, ast.Call)):
            return None
        factory = self.symbols.resolve_expr(resolved.path, resolved.node.func)
        if isinstance(factory, ExternalSymbol) and factory.dotted in _FSA_CLASSES:
            return resolved.node
        return None

    def is_table_call(self, path: str, node: ast.Call) -> bool:
        """호출이 Core `Table(...)`·`table(...)`인지 본다.

        Args:
            path: 모듈 경로.
            node: 호출.

        Returns:
            그러면 True.
        """
        return self.sqlalchemy_name(path, node.func) in ("Table", "table") and bool(node.args)

    def _core_table(self, path: str, node: ast.Call) -> SaTable:
        """Core 테이블 호출을 읽는다.

        Args:
            path: 모듈 경로.
            node: `Table("name", metadata, Column(...), schema=...)` 호출.

        Returns:
            테이블.
        """
        name = self.evaluator.string(path, node.args[0])
        keywords = {keyword.arg: keyword.value for keyword in node.keywords if keyword.arg}
        schema = self.evaluator.string(path, keywords["schema"]) if "schema" in keywords else None
        if "schema" in keywords and schema is None:
            name = None
        elif "schema" not in keywords:
            schema = self._table_metadata_schema(path, node)
        columns: set[str] = set()
        for argument in node.args[1:]:
            if isinstance(argument, ast.Call) and self.sqlalchemy_name(path, argument.func) in ("Column", "column"):
                column = self.column_name(path, argument, None)
                if column is not None:
                    columns.add(column)
        relation = None if name is None else RelationName(((schema,) if schema else ()) + (name,))
        return SaTable(relation, columns, node, path)

    def _table_metadata_schema(self, path: str, node: ast.Call) -> str | None:
        """스키마 인자가 없는 Core 테이블의 `MetaData(schema=...)` 기본 스키마를 구한다.

        `Table(name, Base.metadata, ...)`는 기반의 MetaData, `Table(name, metadata, ...)`는 그 MetaData 대입,
        Flask-SQLAlchemy `db.Table(name, ...)`은 `SQLAlchemy(metadata=...)`의 스키마를 쓴다.

        Args:
            path: 모듈 경로.
            node: 테이블 호출.

        Returns:
            스키마 또는 None.
        """
        if isinstance(node.func, ast.Attribute):
            fsa = self.fsa_instance(path, node.func.value)
            if fsa is not None:
                return self._metadata_schema(path, fsa)
        if len(node.args) < 2:
            return None
        metadata = node.args[1]
        if isinstance(metadata, ast.Attribute) and metadata.attr == "metadata":
            info = self.base_info(path, metadata.value)
            return info.schema if info is not None else None
        if isinstance(metadata, ast.Call):
            return self._schema_keyword(path, metadata)
        resolved = self.symbols.resolve_expr(path, metadata) if isinstance(metadata, ast.Name) else None
        if isinstance(resolved, ValueSymbol) and isinstance(resolved.node, ast.Call):
            return self._schema_keyword(resolved.path, resolved.node)
        return None

    def column_name(self, path: str, call: ast.Call, key: str | None) -> str | None:
        """`Column`·`mapped_column` 호출의 컬럼 이름을 구한다.

        Args:
            path: 모듈 경로.
            call: 호출.
            key: 속성 이름(이름 인자가 없을 때 쓴다).

        Returns:
            컬럼 이름 또는 None.
        """
        for keyword in call.keywords:
            if keyword.arg == "name":
                return self.evaluator.string(path, keyword.value)
        if not call.args:
            return key
        first = call.args[0]
        if isinstance(first, (ast.Constant, ast.JoinedStr)):
            value = self.evaluator.value(path, first)
            return value if isinstance(value, str) else key
        if isinstance(first, (ast.Name, ast.Attribute)):
            return self._named_first_argument(path, first, key)
        return key

    def _named_first_argument(self, path: str, first: ast.Name | ast.Attribute, key: str | None) -> str | None:
        """`Column(PK_NAME, Integer)`처럼 이름으로 적은 첫 위치 인자를 컬럼 이름 또는 타입으로 가린다.

        문자열 상수로 풀리면 그것이 컬럼 이름이다. 타입(`Integer`, 프로젝트 타입 클래스, `Money = Numeric(10, 2)` 같은
        타입 별칭)이면 이름 인자가 없는 것이므로 속성 이름을 쓴다. 호출이 아닌 식으로 만든 모듈 값인데 읽지 못하면
        (`PK = os.environ["PK"]`) 이름일 수 있으므로 모른다.

        Args:
            path: 모듈 경로.
            first: 첫 위치 인자.
            key: 속성 이름.

        Returns:
            컬럼 이름, 모르면 None.
        """
        value = self.evaluator.value(path, first)
        if isinstance(value, str):
            return value
        resolved = self.symbols.resolve_expr(path, first)
        if value is UNKNOWN and isinstance(resolved, ValueSymbol) and not isinstance(resolved.node, ast.Call):
            return None
        return key

    # ------------------------------------------------------------------ 기반

    def base_info(self, path: str, node: ast.expr) -> BaseInfo | None:
        """기반 클래스 식이 Declarative 기반이면 이름 규칙을 돌려준다.

        Args:
            path: 모듈 경로.
            node: 기반 식.

        Returns:
            이름 규칙 또는 None.
        """
        if isinstance(node, ast.Attribute) and node.attr == "Model":
            call = self.fsa_instance(path, node.value)
            if call is not None:
                return self._fsa_base(path, call)
        resolved = self.symbols.resolve_expr(path, node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        if isinstance(resolved, ValueSymbol) and isinstance(resolved.node, ast.Call):
            return self._factory_base(resolved.path, resolved.node)
        if isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef):
            return self._class_base(resolved)
        return None

    def _factory_base(self, path: str, call: ast.Call) -> BaseInfo | None:
        """`declarative_base(...)`·`registry().generate_base()` 호출이면 기반 규칙을 돌려준다.

        Args:
            path: 대입이 있는 모듈 경로.
            call: 호출.

        Returns:
            이름 규칙 또는 None.
        """
        factory = (
            self.symbols.resolve_expr(path, call.func) if isinstance(call.func, (ast.Name, ast.Attribute)) else None
        )
        generated = isinstance(call.func, ast.Attribute) and call.func.attr == "generate_base"
        if not generated and not (isinstance(factory, ExternalSymbol) and factory.dotted in _DECLARATIVE_FACTORIES):
            return None
        return BaseInfo(False, self._metadata_schema(path, call), False)

    def _class_base(self, symbol: ProjectSymbol) -> BaseInfo | None:
        """`class Base(DeclarativeBase)`면 기반 규칙을 돌려준다.

        Args:
            symbol: 클래스.

        Returns:
            이름 규칙 또는 None.
        """
        if symbol.id in self._bases:
            return self._bases[symbol.id]
        self._bases[symbol.id] = None
        node = symbol.node
        assert isinstance(node, ast.ClassDef)
        found = None
        for base in node.bases:
            resolved = self.symbols.resolve_expr(symbol.path, base)
            if isinstance(resolved, ExternalSymbol) and resolved.dotted in _DECLARATIVE_BASES:
                found = BaseInfo(False, self._class_metadata_schema(symbol), False)
        self._bases[symbol.id] = found
        return found

    def _fsa_base(self, path: str, call: ast.Call) -> BaseInfo:
        """Flask-SQLAlchemy `db.Model`의 이름 규칙을 구한다.

        Args:
            path: 모듈 경로(해석 기준).
            call: `SQLAlchemy(...)` 생성 호출.

        Returns:
            이름 규칙.
        """
        keywords = {keyword.arg: keyword.value for keyword in call.keywords if keyword.arg}
        disabled = keywords.get("disable_autonaming")
        schema = self._metadata_schema(path, call)
        if disabled is not None and not (isinstance(disabled, ast.Constant) and disabled.value is False):
            autonaming = None if not isinstance(disabled, ast.Constant) else not bool(disabled.value)
            return BaseInfo(autonaming, schema, True)
        model_class = keywords.get("model_class")
        if model_class is None:
            return BaseInfo(True, schema, True)
        resolved = (
            self.symbols.resolve_expr(path, model_class) if isinstance(model_class, (ast.Name, ast.Attribute)) else None
        )
        if isinstance(resolved, ValueSymbol) and isinstance(resolved.node, ast.Call):
            made = self._factory_base(resolved.path, resolved.node)
            # 이미 만든 declarative 클래스는 그대로 쓴다(자동 이름 없음).
            return BaseInfo(False if made else None, schema, True)
        if isinstance(resolved, ProjectSymbol):
            return BaseInfo(True, schema, True)
        return BaseInfo(None, schema, True)

    def _metadata_schema(self, path: str, call: ast.Call) -> str | None:
        """`metadata=MetaData(schema=...)` 키워드의 스키마를 읽는다.

        Args:
            path: 모듈 경로.
            call: 기반을 만드는 호출.

        Returns:
            스키마 또는 None.
        """
        for keyword in call.keywords:
            if keyword.arg == "metadata" and isinstance(keyword.value, ast.Call):
                return self._schema_keyword(path, keyword.value)
        return None

    def _class_metadata_schema(self, symbol: ProjectSymbol) -> str | None:
        """`class Base(DeclarativeBase): metadata = MetaData(schema=...)`의 스키마를 읽는다.

        Args:
            symbol: 기반 클래스.

        Returns:
            스키마 또는 None.
        """
        node = symbol.node
        assert isinstance(node, ast.ClassDef)
        for statement in node.body:
            target, value = _assignment(statement)
            if target == "metadata" and isinstance(value, ast.Call):
                return self._schema_keyword(symbol.path, value)
        return None

    def _schema_keyword(self, path: str, call: ast.Call) -> str | None:
        """호출의 `schema=` 문자열을 읽는다.

        Args:
            path: 모듈 경로.
            call: 호출.

        Returns:
            스키마 또는 None.
        """
        for keyword in call.keywords:
            if keyword.arg == "schema":
                return self.evaluator.string(path, keyword.value)
        return None

    # ------------------------------------------------------------------ 해석

    def _resolve(self, key: str, depth: int) -> SaModel | None:
        """클래스가 매핑 클래스(또는 추상 매핑 클래스)면 해석한다(부모 먼저, 캐시).

        매핑이 아니라는 결과도 기억한다. 기억하지 않으면 모델과 무관한 다이아몬드 상속 격자에서 같은 클래스를 경로마다
        다시 풀어 깊이 d에 2^d번 재귀한다. 상속 순환은 깊이 상한에서만 끊기므로 순환 격자도 같다.

        Args:
            key: 클래스 키.
            depth: 깊이.

        Returns:
            매핑 클래스 또는 None.
        """
        if key in self.models:
            return self.models[key]
        if key in self._non_models:
            return None
        symbol = self._classes.get(key)
        if symbol is not None and (depth > MAX_CLASS_DEPTH or self._cut_misses.get((key, depth)) == len(self.models)):
            self._depth_cuts += 1
            return None
        cuts, mapped = self._depth_cuts, len(self.models)
        model = self._resolve_class(symbol, depth) if symbol is not None else None
        if model is None:
            self._remember_miss(key, depth, cuts, mapped)
        return model

    def _remember_miss(self, key: str, depth: int, cuts: int, mapped: int) -> None:
        """매핑이 아니라는 결과를 기억한다.

        해석 중 깊이 절단이 없었으면 어느 깊이·순서에서도 같은 결과다. 절단이 끼었으면 더 얕은 깊이에서는 끊긴
        조상까지 닿을 수 있고, 다른 클래스가 뒤에 매핑으로 풀리면(역순 사슬의 조상) 같은 깊이에서도 달라진다. 그래서
        같은 깊이에서 매핑 목록이 그대로인 동안만 쓴다. 해석 중 매핑이 새로 생겼으면 앞서 본 부모의 결과가 이미 낡았을
        수 있어 기억하지 않는다.

        Args:
            key: 클래스 키.
            depth: 해석한 깊이.
            cuts: 해석을 시작할 때의 깊이 절단 수.
            mapped: 해석을 시작할 때의 매핑 수.
        """
        if self._depth_cuts == cuts:
            self._non_models.add(key)
        elif len(self.models) == mapped:
            self._cut_misses[(key, depth)] = mapped

    def _resolve_class(self, symbol: ProjectSymbol, depth: int) -> SaModel | None:
        """깊이 상한 안의 클래스가 매핑 클래스면 부모를 먼저 풀어 해석한다(`_resolve`가 기억을 맡는다).

        Args:
            symbol: 클래스.
            depth: 깊이.

        Returns:
            매핑 클래스 또는 None.
        """
        key = symbol.id
        if self._class_base(symbol) is not None:
            return None
        node = symbol.node
        assert isinstance(node, ast.ClassDef)
        base: BaseInfo | None = None
        parents: list[SaModel] = []
        project_bases: list[ProjectSymbol] = []
        unmapped: list[ProjectSymbol] = []
        for expression in node.bases:
            info = self.base_info(symbol.path, expression)
            resolved = self.symbols.resolve_expr(symbol.path, expression)
            parent = self._resolve(resolved.id, depth + 1) if isinstance(resolved, ProjectSymbol) else None
            if isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef):
                project_bases.append(resolved)
            if info is not None:
                base = base or info
            elif parent is not None:
                parents.append(parent)
                base = base or parent.base
                if parent.abstract and isinstance(resolved, ProjectSymbol):
                    unmapped.append(resolved)
            elif isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef):
                unmapped.append(resolved)
            elif isinstance(resolved, ExternalSymbol) and resolved.dotted.startswith("sqlmodel"):
                self.unsupported.add("sqlmodel")
        if base is None:
            return None
        body = self._body(symbol)
        model = SaModel(symbol.id, symbol.qualname, symbol.path, node, base, abstract=body.abstract)
        model.parents = [parent.key for parent in parents if not parent.abstract]
        self.models[key] = model
        lineage = self._lineage(project_bases, unmapped)
        self._place_table(model, body, parents, lineage)
        self._collect_columns(model, body, parents, lineage)
        return model

    def _lineage(self, bases: list[ProjectSymbol], unmapped: list[ProjectSymbol]) -> _Lineage:
        """클래스의 프로젝트 조상을 파이썬 MRO 순서 하나로 펴고, 본문을 직접 물려받는 조상을 표시한다.

        추상 매핑 부모(`__abstract__ = True`)와 일반 믹스인은 둘 다 매핑되지 않은 클래스라 SQLAlchemy가 그 속성을 MRO
        순서로 읽는다. 둘을 따로 훑으면(부모 먼저, 믹스인 다음) `class User(Mixin, Abstract)`에서 뒤에 오는 `Abstract`의
        `__table_args__`·컬럼이 앞에 오는 `Mixin`의 것을 가린다. 매핑된 구체 부모 뒤에만 있는 조상은 그 부모의 해석
        결과에 이미 들어 있으므로 본문을 다시 읽지 않는다.

        Args:
            bases: 클래스 본문에 적은 순서의 프로젝트 기반(매핑 부모·추상 부모·믹스인·declarative 기반 모두).
            unmapped: 그중 추상 매핑 부모와 일반 믹스인.

        Returns:
            (조상 클래스, 본문을 직접 물려받는지) 목록(MRO 순서).
        """
        direct = {item.id for base in unmapped for item in self._linearize_mixin(base, 0)}
        return [(item, item.id in direct) for item in self._mixin_order(bases)] if bases else []

    def _inherited_body(self, symbol: ProjectSymbol, direct: bool) -> _ClassBody | None:
        """조상 클래스가 매핑되지 않은 클래스(추상 부모·믹스인)면 그 본문 재료를 돌려준다.

        Args:
            symbol: 조상 클래스.
            direct: 본문을 직접 물려받는 조상인지(`_lineage`).

        Returns:
            본문 재료, 매핑된 구체 클래스·declarative 기반이거나 직접 물려받지 않으면 None.
        """
        known = self.models.get(symbol.id)
        if not direct or (known is not None and not known.abstract) or self._class_base(symbol) is not None:
            return None
        return self._body(symbol)

    def _body(self, symbol: ProjectSymbol) -> _ClassBody:
        """클래스 본문의 매핑 재료를 읽는다(캐시).

        Args:
            symbol: 클래스.

        Returns:
            본문 재료.
        """
        if symbol.id in self._bodies:
            return self._bodies[symbol.id]
        node = symbol.node
        assert isinstance(node, ast.ClassDef)
        body = _ClassBody()
        env: _Env = {}
        for statement in node.body:
            previous = self._settle_rebinding(symbol, statement, body)
            # 식 안의 `:=`는 문장 도중에 묶는다. 같은 문장의 뒤쪽 식도 그 이름을 읽을 수 있으므로 미리 적는다.
            env.update(dict.fromkeys(inline_names(statement)))
            self._read_statement(symbol, statement, body, previous, env)
            _bind_statement(statement, env)
        body.shadowed = set(env) - {key for key, _, _ in body.columns}
        self._blur_conditional(node, body)
        self._bodies[symbol.id] = body
        return body

    def _settle_rebinding(self, symbol: ProjectSymbol, statement: ast.stmt, body: _ClassBody) -> _Previous:
        """문장이 다시 묶거나 지우는 속성의 앞선 컬럼·관계 선언을 정리한다.

        클래스 본문은 위에서 아래로 실행되므로 한 클래스 안에서는 마지막 대입이 속성 값이다
        (`id = Column("first_id")` 뒤 `id = Column("last_id")`면 `last_id`). 클래스 사이에서만 MRO의 첫 선언이
        보인다. 본문 첫 단계의 대입·정의·`del`은 앞선 선언을 지우고, 조건 블록 안의 대입·`del`은 실행 경로에 따라
        다르므로 그 속성의 컬럼 이름을 모르는 것으로 둔다.

        지운 컬럼 선언은 돌려준다. 오른쪽이 방금까지의 자기 값을 읽는 대입(`note = deferred(note)`)은 그 선언을 다시
        쓴다(`_read_attribute_value`).

        Args:
            symbol: 클래스.
            statement: 본문 첫 단계 문장.
            body: 채울 재료.

        Returns:
            이 문장이 지운 컬럼 선언: 속성 키 → (컬럼 호출, 컬럼 이름을 모르는 선언이었는지).
        """
        certain = _rebound_names(statement)
        if certain:
            previous = {key: (call, key in body.unknown_columns) for key, call, _ in body.columns if key in certain}
            body.columns = [entry for entry in body.columns if entry[0] not in certain]
            body.relationships = [entry for entry in body.relationships if entry[0] not in certain]
            body.unknown_columns -= certain
            body.opaque -= certain
            return previous
        if isinstance(statement, (ast.Assign, ast.AnnAssign, ast.Delete, ast.Expr, ast.Pass)):
            return {}
        declared = {key for key, _, _ in body.columns}
        for name in sorted(conditional_names([statement])):
            if name not in declared and not self._assigns_column(symbol, statement, name):
                continue
            body.unknown_columns.add(name)
            if name not in declared:
                body.columns.append((name, None, statement))
        return {}

    def _assigns_column(self, symbol: ProjectSymbol, statement: ast.stmt, name: str) -> bool:
        """조건 블록 안에 그 이름으로 컬럼을 대입하는 문장이 있는지 본다.

        Args:
            symbol: 클래스.
            statement: 조건 블록 문장.
            name: 속성 이름.

        Returns:
            `name = Column(…)`·`name = mapped_column(…)`이 있으면 True.
        """
        for node in ast.walk(statement):
            target, value = _assignment(node) if isinstance(node, ast.stmt) else (None, None)
            declares = target == name and isinstance(value, ast.Call)
            if declares and isinstance(value, ast.Call) and self._is_column_call(symbol.path, value):
                return True
        return False

    def _is_column_call(self, path: str, call: ast.Call) -> bool:
        """호출이 `Column`·`mapped_column`인지 본다.

        Args:
            path: 모듈 경로.
            call: 호출.

        Returns:
            컬럼 선언 호출이면 True.
        """
        return self.sqlalchemy_name(path, call.func) in ("Column", "mapped_column")

    def _blur_conditional(self, node: ast.ClassDef, body: _ClassBody) -> None:
        """조건 블록·`+=`·`del`이 건드리는 테이블 선언을 모르는 값으로 바꾼다.

        `__tablename__ = "a"` 뒤 `if FLAG: __tablename__ = "b"`면 실행 경로에 따라 이름이 다르다. 첫 단계 대입만 읽은
        값을 확정하지 않는다. 조건 블록·패턴 캡처 뒤에 첫 단계 대입이 다시 오면 그 값이 남는다(`unsettled_names`).

        Args:
            node: 클래스 정의.
            body: 본문 재료.
        """
        blurred = unsettled_names(node.body)
        if blurred & {"__tablename__", "__table__"}:
            body.tablename, body.tablename_none, body.table = ..., False, None
        if "__table_args__" in blurred:
            body.table_args = _UNKNOWN_TABLE_ARGS

    def _read_statement(
        self, symbol: ProjectSymbol, statement: ast.stmt, body: _ClassBody, previous: _Previous, env: _Env
    ) -> None:
        """클래스 본문 문장 하나를 읽는다.

        Args:
            symbol: 클래스.
            statement: 문장.
            body: 채울 재료.
            previous: 이 문장이 다시 묶으면서 지운 컬럼 선언(`_settle_rebinding`).
            env: 이 문장을 실행할 때까지 본문이 묶은 이름.
        """
        target, value = _assignment(statement)
        if target is None:
            if isinstance(statement, ast.FunctionDef) and statement.name == "__tablename__":
                body.tablename = ...  # @declared_attr로 계산하는 이름이다.
            return
        if target == "__tablename__":
            if isinstance(value, ast.Constant) and value.value is None:
                # `__tablename__ = None`은 "자기 테이블 없음"이다. 자동 이름도 붙지 않는다(단일 테이블 상속).
                body.tablename_none = True
                return
            body.tablename = self.evaluator.string(symbol.path, value) if value is not None else None
            if body.tablename is None:
                body.tablename = ...
        elif target == "__table__":
            body.table = value
        elif target == "__table_args__":
            body.table_args = value
        elif target == "__abstract__":
            body.abstract = isinstance(value, ast.Constant) and value.value is True
        elif isinstance(value, (ast.Call, ast.Name)):
            self._read_attribute_value(symbol, target, value, statement, body, previous, env)
        elif (
            value is None and isinstance(statement, ast.AnnAssign) and self._mapped_column_annotation(symbol, statement)
        ):
            # 값 없는 주석은 이름을 다시 묶지 않는다. 앞선 `x = Column("이름")` 선언을 가리지 않는다.
            if all(key != target for key, _, _ in body.columns):
                body.columns.append((target, None, statement.target))

    def _read_attribute_value(
        self,
        symbol: ProjectSymbol,
        target: str,
        value: ast.expr,
        statement: ast.stmt,
        body: _ClassBody,
        previous: _Previous,
        env: _Env,
    ) -> None:
        """속성에 대입한 값이 컬럼·관계면 기록한다.

        `deferred(…)`·`column_property(…)`·`typing.cast(T, …)`는 감싼 값을 그대로 속성에 둔다. 벗긴 값이 같은 속성
        이름이면(`note = Column("own_note")` 뒤 `note = deferred(note)`, `id = cast(int, id)`) 방금까지의 자기 선언을
        다시 쓴다. 컬럼 이름은 그대로 `own_note`다. 그 밖의 값(`note = something()`, 다른 이름)은 컬럼으로 읽지 않는다.
        감싼 호출이나 `Column`·`relationship` 이름을 클래스 본문이 앞서 다시 묶었을 때도(`def deferred(col): …`) 읽지
        않는다. 그 호출이 무엇을 돌려주는지 모르므로 속성을 `_ClassBody.opaque`에 적는다. 컬럼이 아닌 속성은
        `_ClassBody.shadowed`에 남아 조상의 같은 이름 컬럼을 가린다.

        Args:
            symbol: 클래스.
            target: 속성 이름.
            value: 대입한 값 식.
            statement: 문장.
            body: 채울 재료.
            previous: 이 문장이 다시 묶으면서 지운 컬럼 선언.
            env: 이 문장을 실행할 때까지 본문이 묶은 이름.
        """
        source = self._wrapped_value(symbol, value, env)
        if isinstance(source, ast.Name):
            if source.id == target and target in previous:
                call, unknown = previous[target]
                body.columns.append((target, call, _target_node(statement)))
                if unknown:
                    body.unknown_columns.add(target)
            return
        if not isinstance(source, ast.Call):
            return
        if self._shadowed(symbol, source.func, env):
            body.opaque.add(target)
            return
        name = self.sqlalchemy_name(symbol.path, source.func)
        if name in ("Column", "mapped_column"):
            body.columns.append((target, source, _target_node(statement)))
        elif name == "relationship":
            # 대상 클래스와 `secondary=`는 감싼 호출(`cast(User, relationship(Account))`)이 아니라
            # 벗긴 관계 호출에 있다. 인자는 이 문장을 실행하는 시점의 클래스 이름공간에서 먼저 읽힌다.
            annotation = statement.annotation if isinstance(statement, ast.AnnAssign) else None
            body.relationships.append((target, source, dict(env), annotation))

    def _wrapped_value(self, symbol: ProjectSymbol, value: ast.expr, env: _Env) -> ast.expr:
        """`deferred(x)`·`column_property(x)`·`typing.cast(T, x)`가 감싼 값 식을 벗겨 돌려준다.

        감싼 호출의 이름을 클래스 본문이 앞서 다시 묶었거나 바깥 함수가 묶었으면(`def deferred(col): …`) 벗기지 않는다.
        그 호출이 무엇을 돌려주는지 모르므로 호출 전체가 값이다. 모듈이 그 이름을 import 말고 다른 것으로도 묶을 때도
        같다(`_imported_only`).

        Args:
            symbol: 클래스.
            value: 대입한 값 식.
            env: 이 문장을 실행할 때까지 본문이 묶은 이름.

        Returns:
            가장 안쪽 값 식(감싼 호출이 아니면 받은 식 그대로).
        """
        path = symbol.path
        current = value
        while isinstance(current, ast.Call) and not self._shadowed(symbol, current.func, env):
            resolved = (
                self.symbols.resolve_expr(path, current.func)
                if isinstance(current.func, (ast.Name, ast.Attribute)) and self._imported_only(path, current.func)
                else None
            )
            if self.sqlalchemy_name(path, current.func) in ("column_property", "deferred") and current.args:
                current = current.args[0]
            elif is_external(resolved, "typing.cast", "typing_extensions.cast") and len(current.args) == 2:
                current = current.args[1]
            else:
                break
        return current

    def _mapped_column_annotation(self, symbol: ProjectSymbol, statement: ast.AnnAssign) -> bool:
        """값 없는 `x: Mapped[T]` 주석이 컬럼인지 본다. T가 매핑 클래스나 컬렉션이면 관계라 컬럼이 아니다.

        Args:
            symbol: 클래스.
            statement: 주석 대입.

        Returns:
            컬럼이면 True.
        """
        annotation: ast.expr | None = statement.annotation
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            annotation = parse_annotation(annotation.value)
        if not isinstance(annotation, ast.Subscript):
            return False
        head = (
            annotation.value.attr
            if isinstance(annotation.value, ast.Attribute)
            else getattr(annotation.value, "id", "")
        )
        if head != "Mapped":
            return False
        inner = annotation.slice
        text = ast.unparse(inner)
        if any(
            word in text
            for word in ("List[", "list[", "Set[", "set[", "Dict[", "dict[", "WriteOnlyMapped", "DynamicMapped")
        ):
            return False
        names = {child.id for child in ast.walk(inner) if isinstance(child, ast.Name)}
        names |= {
            child.value for child in ast.walk(inner) if isinstance(child, ast.Constant) and isinstance(child.value, str)
        }
        return not any(self._is_class_name(symbol.path, name) for name in names)

    def _is_class_name(self, path: str, name: str) -> bool:
        """이름이 프로젝트 클래스를 가리키는지 본다(관계 주석 판정용).

        Args:
            path: 모듈 경로.
            name: 이름.

        Returns:
            프로젝트 클래스면 True.
        """
        if any(symbol.qualname == name for symbol in self._classes.values()):
            return True
        resolved = self.symbols.resolve_name(path, name)
        return isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef)

    def _place_table(self, model: SaModel, body: _ClassBody, parents: list[SaModel], lineage: _Lineage) -> None:
        """테이블 소유자와 이름을 정한다.

        Args:
            model: 매핑 클래스.
            body: 자기 본문 재료.
            parents: 매핑된(추상 포함) 부모.
            lineage: MRO 순서의 프로젝트 조상(`_lineage`).
        """
        if model.abstract:
            return
        schema = self._schema(model, body, lineage)
        if body.table is not None:
            model.table_owner, model.table = model.key, self._table_expression(model.path, body.table)
            return
        name = body.tablename if body.tablename is not None else self._inherited_tablename(lineage)
        mapped = [parent for parent in parents if not parent.abstract]
        if body.tablename_none:
            if mapped:
                model.table_owner = mapped[0].table_owner
                return
            name = ...
        if name is None and mapped:
            if model.base.autonaming and self._own_primary_key(model, body):
                name = self._auto_name(model.name)
            elif model.base.autonaming is None or (model.base.autonaming and body.opaque):
                # 값을 모르는 속성이 기본 키 컬럼일 수 있으면 자기 테이블(조인 상속)인지 부모 테이블(단일 테이블
                # 상속)인지 모른다. 부모 테이블의 컬럼으로 확정하지 않는다.
                name = ...
            else:
                model.table_owner = mapped[0].table_owner
                return
        if name is None and model.base.autonaming:
            name = self._auto_name(model.name)
        model.table_owner = model.key
        if not isinstance(name, str) or schema is ...:
            self.unknown_tablenames += 1
            return
        model.table = RelationName(((schema,) if isinstance(schema, str) else ()) + (name,))

    def _auto_name(self, class_name: str) -> object:
        """Flask-SQLAlchemy 자동 이름을 후보 메이저 모두에서 같을 때만 돌려준다.

        후보에 2.x가 있고 클래스 이름이 `MAX_FSA2_AUTONAME_LENGTH`자를 넘으면 2.x 규칙을 부르지 않고 이름을 모르는
        것으로 센다(`long_autoname_classes`). 2.x 정규식은 이름 길이의 제곱 시간이 들고, 2.x 이름을 모르면 버전을 모를
        때 두 규칙이 같은지도 확인할 수 없어서다. 3.x만 후보면 규칙이 선형이라 길이와 관계없이 이름을 짓는다.

        Args:
            class_name: 클래스 이름.

        Returns:
            이름, 후보마다 다르거나 2.x 규칙을 적용하지 않았으면 `...`.
        """
        if 2 in self.fsa_majors and len(class_name) > MAX_FSA2_AUTONAME_LENGTH:
            self.long_autoname_classes += 1
            return ...
        names = {FSA_NAMING[major](class_name) for major in self.fsa_majors}
        if len(names) == 1:
            return next(iter(names))
        self.naming_disagreements += 1
        return ...

    def _inherited_tablename(self, lineage: _Lineage) -> object:
        """매핑되지 않은 믹스인·추상 부모의 `__tablename__`을 MRO 순서로 찾는다(매핑된 부모 이름은 물려받지 않는다).

        Args:
            lineage: MRO 순서의 프로젝트 조상(`_lineage`).

        Returns:
            이름, 없으면 None, 계산 이름이면 `...`.
        """
        for symbol, direct in lineage:
            body = self._inherited_body(symbol, direct)
            if body is not None and (body.tablename is not None or body.tablename_none):
                return body.tablename
        return None

    def _schema(self, model: SaModel, body: _ClassBody, lineage: _Lineage) -> object:
        """`__table_args__`(자기, 그다음 MRO에서 처음 선언한 믹스인·추상 부모) 또는 기반 `MetaData`의 스키마를 구한다.

        값 식은 `__table_args__`를 선언한 클래스의 모듈에서 읽는다. 다른 모듈의 믹스인이 쓴 `SCHEMA`는 그 모듈의
        상수이지 모델 모듈의 철자 같은 이름이 아니다.

        Args:
            model: 매핑 클래스.
            body: 자기 본문 재료.
            lineage: MRO 순서의 프로젝트 조상(`_lineage`).

        Returns:
            스키마, 없으면 None, 읽지 못하면 `...`.
        """
        args, args_path = body.table_args, model.path
        if args is None:
            for symbol, direct in lineage:
                inherited = self._inherited_body(symbol, direct)
                if inherited is not None and inherited.table_args is not None:
                    args, args_path = inherited.table_args, symbol.path
                    break
        if args is None:
            return model.base.schema
        options = args.elts[-1] if isinstance(args, ast.Tuple) and args.elts else args
        if isinstance(args, ast.Tuple) and not isinstance(options, ast.Dict):
            return model.base.schema
        if not isinstance(options, ast.Dict):
            return ...
        for key, value in zip(options.keys, options.values, strict=False):
            if isinstance(key, ast.Constant) and key.value == "schema":
                schema = self.evaluator.string(args_path, value)
                return schema if schema is not None else ...
        return model.base.schema

    def _mixin_order(self, mixins: list[ProjectSymbol]) -> tuple[ProjectSymbol, ...]:
        """믹스인 목록과 그 프로젝트 조상을 파이썬 MRO 순서로 편다.

        클래스 속성(`__tablename__`·`__table_args__`·컬럼)은 MRO에서 처음 정의한 클래스의 것이 보인다.
        `User(Left, Right)`에서 `Left`와 `Right`가 같은 `Common`을 물려받으면 순서는 `Left, Right, Common`이라
        `Right`가 정의한 값이 `Common`의 값을 가린다(깊이 우선으로 훑으면 `Common`을 먼저 본다).

        Args:
            mixins: 클래스 본문에 적은 순서의 믹스인.

        Returns:
            MRO 순서의 클래스(중복 없음).
        """
        if len(mixins) == 1:
            return self._linearize_mixin(mixins[0], 0)
        return _c3_order([list(self._linearize_mixin(mixin, 0)) for mixin in mixins], list(mixins))

    def _linearize_mixin(self, mixin: ProjectSymbol, depth: int) -> tuple[ProjectSymbol, ...]:
        """믹스인 하나의 선형화(자기와 프로젝트 조상)를 구한다((클래스, 깊이)마다 기억한다).

        프로젝트 밖 기반과 풀지 못한 기반은 본문을 읽을 수 없어 순서에 넣지 않는다.

        Args:
            mixin: 믹스인 클래스.
            depth: 깊이.

        Returns:
            MRO 순서의 클래스.
        """
        memo = (mixin.id, depth)
        if memo in self._mixin_orders:
            return self._mixin_orders[memo]
        # 상속 순환에서 같은 열쇠로 다시 들어오면 자기만 돌려준다(계산이 끝나면 실제 결과로 바꾼다).
        self._mixin_orders[memo] = (mixin,)
        node = mixin.node
        assert isinstance(node, ast.ClassDef)
        bases: list[ProjectSymbol] = []
        for base in node.bases if depth <= MAX_CLASS_DEPTH else ():
            resolved = self.symbols.resolve_expr(mixin.path, base)
            if isinstance(resolved, ProjectSymbol) and isinstance(resolved.node, ast.ClassDef):
                bases.append(resolved)
        rest = _c3_order([list(self._linearize_mixin(base, depth + 1)) for base in bases], bases)
        self._mixin_orders[memo] = (mixin, *(item for item in rest if item.id != mixin.id))
        return self._mixin_orders[memo]

    def _own_primary_key(self, model: SaModel, body: _ClassBody) -> bool:
        """자기 본문에 기본 키 컬럼이 있는지 본다(Flask-SQLAlchemy 단일 테이블 상속 판정).

        Args:
            model: 매핑 클래스.
            body: 본문 재료.

        Returns:
            있으면 True.
        """
        return any(call is not None and _primary_key(call) for _, call, _ in body.columns)

    def _table_object(self, path: str, node: ast.expr | None) -> SaTable | None:
        """`__table__` 값(Core `Table(...)` 호출 또는 그 이름)을 테이블로 푼다.

        Args:
            path: 모듈 경로.
            node: 값 식.

        Returns:
            테이블 또는 None.
        """
        if isinstance(node, ast.Call):
            return self.tables.get(id(node))
        if isinstance(node, (ast.Name, ast.Attribute)):
            return self.table_for_symbol(self.symbols.resolve_expr(path, node))
        return None

    def _table_expression(self, path: str, node: ast.expr) -> RelationName | None:
        """`__table__` 값의 테이블 이름을 구한다.

        Args:
            path: 모듈 경로.
            node: 값 식.

        Returns:
            관계 이름 또는 None.
        """
        table = self._table_object(path, node)
        return table.name if table is not None else None

    def _collect_columns(self, model: SaModel, body: _ClassBody, parents: list[SaModel], lineage: _Lineage) -> None:
        """조상(MRO 순서: 매핑 부모는 소유자 유지, 추상 부모·믹스인은 복사)·자기 컬럼과 관계를 모은다.

        같은 속성 키는 MRO에서 처음 선언한 조상의 컬럼이 보인다. `class User(Mixin, Abstract)`의 `id`는 `Abstract`가
        아니라 `Mixin`의 컬럼이다. 컬럼이 아닌 값으로 그 이름을 묶은 클래스(`note = something()`)도 MRO 뒤쪽 조상의
        같은 이름 컬럼을 가린다(SQLAlchemy는 가려진 믹스인 컬럼을 복사하지 않는다). 가려진 속성은 컬럼 이름을 모르는
        속성으로 둔다. `del note`로 이름을 지웠을 때만 조상의 컬럼이 다시 보인다.

        Args:
            model: 매핑 클래스.
            body: 자기 본문 재료.
            parents: 부모.
            lineage: MRO 순서의 프로젝트 조상(`_lineage`).
        """
        owner = model.table_owner or model.key
        hidden = set(body.shadowed)
        for symbol, direct in lineage:
            known = self.models.get(symbol.id)
            inherited = self._inherited_body(symbol, direct)
            if known is not None and not known.abstract:
                for key, column in known.columns.items():
                    model.columns.setdefault(key, _hidden_column(column, owner) if key in hidden else column)
            # 컬럼 식은 그것을 선언한 클래스의 모듈에서 읽는다(여러 단계를 물려받아도 같다).
            blurred = (inherited.unknown_columns if inherited is not None else set()) | hidden
            for key, call, node in inherited.columns if inherited is not None else ():
                model.columns.setdefault(key, self._column(symbol.path, key, call, node, owner, key in blurred))
            if isinstance(symbol.node, ast.ClassDef):
                hidden |= self._body(symbol).shadowed
        for parent in parents:
            for key, relationship in parent.relationships.items():
                if key not in body.shadowed:
                    model.relationships.setdefault(key, relationship)
        for key, call, node in body.columns:
            model.columns[key] = self._column(model.path, key, call, node, owner, key in body.unknown_columns)
        table = self._table_object(model.path, body.table)
        for name in sorted(table.columns) if table is not None else ():
            model.columns.setdefault(name, SaColumn(name, name, owner, False, None, model.path))
        for key, call, env, _ in body.relationships:
            model.relationships[key] = SaRelationship(key, None, self._secondary(model.path, call, env))

    def _column(
        self, path: str, key: str, call: ast.expr | None, node: ast.AST, owner: str, unknown: bool = False
    ) -> SaColumn:
        """컬럼 선언 하나를 속성으로 바꾼다.

        Args:
            path: 선언 모듈.
            key: 속성 이름.
            call: `Column`·`mapped_column` 호출(주석만 있으면 None).
            node: 위치.
            owner: 테이블 소유 클래스 키.
            unknown: 조건 블록이 다시 묶을 수 있어 컬럼 이름을 확정하지 못하는지.

        Returns:
            컬럼 속성.
        """
        if unknown:
            return SaColumn(key, None, owner, False, node, path)
        if not isinstance(call, ast.Call):
            return SaColumn(key, key, owner, False, node, path)
        return SaColumn(key, self.column_name(path, call, key), owner, _primary_key(call), node, path)

    def _secondary(self, path: str, call: ast.Call, env: _Env) -> object:
        """`relationship(secondary=...)`의 연결 테이블 이름을 구한다.

        Args:
            path: 모듈 경로.
            call: 관계 호출.
            env: 관계 문장을 실행할 때까지 클래스 본문이 묶은 이름(`links = live_links` 뒤의 `secondary=links`).

        Returns:
            관계 이름, 없으면 None, 모르면 `...`.
        """
        path, value, _ = self._relationship_keyword(path, call, env, "secondary")
        if value is None:
            return None
        text = self.evaluator.string(path, value) if isinstance(value, ast.Constant) else None
        if text is not None:
            return RelationName(tuple(text.split(".")))
        resolved = self.symbols.resolve_expr(path, value) if isinstance(value, (ast.Name, ast.Attribute)) else None
        table = self.table_for_symbol(resolved)
        return table.name if table is not None and table.name is not None else ...

    def _relationship_keyword(
        self, path: str, call: ast.Call, env: _Env, name: str
    ) -> tuple[str, ast.expr | None, bool]:
        """관계 호출의 키워드 인자 하나를 `**사전`까지 풀어 읽는다.

        Args:
            path: 모듈 경로.
            call: 관계 호출.
            env: 관계 문장을 실행할 때까지 클래스 본문이 묶은 이름.
            name: 인자 이름.

        Returns:
            (값 식을 읽을 모듈 경로, 값 식, 인자를 모두 읽었는지). 인자가 없으면 값 식은 None이고, 풀지 못한 `**`가 그
            인자를 가질 수 있으면 셋째 값이 False다. 값을 모르는 이름이면 값 식은 `_UNREADABLE`이다.
        """
        complete = True
        for keyword in call.keywords:
            if keyword.arg == name:
                return path, _class_scoped(keyword.value, env) or _UNREADABLE, True
        for keyword in call.keywords:
            if keyword.arg is not None:
                continue
            origin, spread = self._spread(path, keyword.value, env)
            if name in spread.values:
                return origin, spread.values[name], True
            complete = complete and spread.complete
        return path, None, complete

    def _spread(self, path: str, value: ast.expr, env: _Env) -> tuple[str, _Spread]:
        """`**` 뒤의 식을 인자로 푼다(그 자리의 사전이나 정적 값 하나로 증명된 모듈 변수).

        클래스 본문이 묶은 이름은 관계 문장 전에 제자리에서 바뀔 수 있어 풀지 않는다. 모듈 변수의 사전은 여러 관계가
        함께 쓰므로 한 번만 읽는다.

        Args:
            path: 모듈 경로.
            value: `**` 뒤의 식.
            env: 관계 문장을 실행할 때까지 클래스 본문이 묶은 이름.

        Returns:
            (사전을 적은 모듈 경로, 인자). 풀지 못하면 불완전한 빈 인자다.
        """
        if isinstance(value, ast.Dict):
            return path, self._spread_arguments(path, value, env)
        if isinstance(value, (ast.Name, ast.Attribute)) and _class_scoped(value, env) is value:
            symbol = self.symbols.resolve_expr(path, value)
            if isinstance(symbol, ValueSymbol) and isinstance(symbol.node, ast.Dict) and self.symbols.proven(symbol):
                key = (symbol.path, symbol.name)
                if key not in self._spreads:
                    self._spreads[key] = self._spread_arguments(symbol.path, symbol.node, {})
                return symbol.path, self._spreads[key]
        return path, _Spread({}, False)

    def _spread_arguments(self, path: str, node: ast.Dict, env: _Env) -> _Spread:
        """사전 리터럴의 키를 인자 이름으로 읽는다. 같은 키는 마지막 값이다.

        Args:
            path: 사전을 적은 모듈 경로.
            node: 사전 리터럴.
            env: 사전 안의 식이 볼 클래스 본문 이름.

        Returns:
            인자. 풀지 못한 키나 안쪽 `**`가 있으면 앞서 적은 값이 덮일 수 있어 그 뒤에 적은 값만 믿는다.
        """
        values: dict[str, ast.expr] = {}
        complete = True
        for key, value in zip(node.keys, node.values, strict=True):
            scoped = _class_scoped(key, env) if key is not None else None
            name = self.evaluator.string(path, scoped)
            if name is None:
                values.clear()
                complete = False
            else:
                values[name] = _class_scoped(value, env) or _UNREADABLE
        return _Spread(values, complete)

    def _link_relationships(self, model: SaModel) -> None:
        """관계의 대상 클래스를 푼다(클래스 이름 문자열·클래스·람다).

        Args:
            model: 매핑 클래스.
        """
        body = self._bodies.get(model.key)
        own = body.relationships if body else []
        for key, call, env, annotation in own:
            target = self._relationship_target(model.path, call, env, annotation)
            model.relationships[key] = SaRelationship(key, target, model.relationships[key].secondary)
        # 물려받은 관계는 부모의 대상을 푼 뒤에 다시 읽는다(부모가 카탈로그에서 앞선다).
        for key in model.relationships.keys() - {entry[0] for entry in own}:
            inherited = (self.models[parent].relationships.get(key) for parent in model.parents)
            model.relationships[key] = next((item for item in inherited if item), model.relationships[key])

    def _relationship_target(
        self, path: str, call: ast.Call, env: _Env, annotation: ast.expr | None = None
    ) -> str | None:
        """관계 호출의 대상 클래스 키를 구한다.

        호출 인자는 클래스를 만드는 동안 평가되므로 클래스 본문이 앞서 묶은 이름을 먼저 읽는다(`User = Account` 뒤의
        `relationship(User)`는 `Account`다). 람다 본문은 나중에 평가되고 클래스 이름공간을 보지 않으므로
        (`relationship(lambda: User)`) 모듈에서 읽는다. `**사전`에 적은 `argument`도 대상 인자이고, 풀지 못한 `**`는 그
        인자를 가질 수 있어 대상을 모른다. 대상 인자가 없으면 SQLAlchemy 2.0처럼 `Mapped[…]` 주석에서 읽는다. 주석의
        문자열 전방 참조(`from __future__ import annotations`의 모든 주석 포함)는 클래스 본문의 이름이 아니라 모듈의
        이름이나 매핑 클래스 이름이다.

        Args:
            path: 모듈 경로.
            call: 관계 호출.
            env: 관계 문장을 실행할 때까지 클래스 본문이 묶은 이름.
            annotation: 관계 속성의 주석.

        Returns:
            클래스 키 또는 None.
        """
        complete = True
        if call.args:
            argument = _class_scoped(call.args[0], env)
        else:
            origin, argument, complete = self._relationship_keyword(path, call, env, "argument")
            path = origin
        if argument is None and not call.args and complete:
            argument, quoted = _mapped_class(annotation)
            # 주석의 이름은 매퍼를 구성할 때 읽는다. `TYPE_CHECKING` import처럼 모듈에서 풀리지 않으면 클래스 이름이다.
            if isinstance(argument, (ast.Name, ast.Attribute)) and (self.symbols.resolve_expr(path, argument) is None):
                argument, quoted = ast.Constant(ast.unparse(argument)), True
            if argument is not None and not quoted and not self._postponed_annotations(path):
                argument = _class_scoped(argument, env)
        if isinstance(argument, ast.Lambda):
            argument = argument.body
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
            name = argument.value.rpartition(".")[2]
            found = [key for key, item in self.models.items() if item.name == name and not item.abstract]
            return found[0] if len(found) == 1 else None
        if isinstance(argument, (ast.Name, ast.Attribute)):
            return self.model_for_symbol(self.symbols.resolve_expr(path, argument))
        return None

    def _postponed_annotations(self, path: str) -> bool:
        """모듈이 `from __future__ import annotations`로 모든 주석을 문자열로 두는지 본다.

        Args:
            path: 모듈 경로.

        Returns:
            그렇다면 True.
        """
        index = self.symbols.index(path)
        for statement in index.module.tree.body if index is not None else ():
            if isinstance(statement, ast.ImportFrom) and statement.module == "__future__":
                if any(alias.name == "annotations" for alias in statement.names):
                    return True
            elif not (isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant)):
                return False  # `__future__` import는 docstring 뒤 맨 앞에만 올 수 있다.
        return False


#: 관계 주석의 바깥 이름이다(`sqlalchemy.orm`).
_MAPPED_NAMES = frozenset({"Mapped", "WriteOnlyMapped", "DynamicMapped"})

#: 대상 클래스가 값(마지막) 인자인 컬렉션 이름이다. 그 밖의 컬렉션은 첫 인자다.
_MAPPING_COLLECTIONS = frozenset({"dict", "Dict", "Mapping", "MutableMapping", "OrderedDict", "defaultdict"})


def _mapped_class(annotation: ast.expr | None) -> tuple[ast.expr | None, bool]:
    """`Mapped[…]` 주석에서 컬렉션·`Optional`·`| None`·문자열을 벗겨 관계 대상 클래스 식을 구한다.

    Args:
        annotation: 관계 속성의 주석.

    Returns:
        (클래스를 가리키는 이름·속성 식, 문자열 안에 적혔는지). `Mapped` 주석이 아니거나 클래스가 하나로 정해지지
        않으면 식이 None이다.
    """
    mapped = quoted = False
    current = annotation
    while current is not None:
        if isinstance(current, ast.Constant) and isinstance(current.value, str):
            current, quoted = parse_annotation(current.value), True
        elif isinstance(current, ast.BinOp) and isinstance(current.op, ast.BitOr):
            current = _only_class([current.left, current.right])
        elif isinstance(current, ast.Subscript):
            head = current.value.attr if isinstance(current.value, ast.Attribute) else getattr(current.value, "id", "")
            if not mapped and head not in _MAPPED_NAMES:
                return None, quoted
            mapped = True
            items = current.slice.elts if isinstance(current.slice, ast.Tuple) else [current.slice]
            if head == "Union":
                current = _only_class(items)
            else:
                current = items[-1 if head in _MAPPING_COLLECTIONS else 0] if items else None
        else:
            return (current if mapped and isinstance(current, (ast.Name, ast.Attribute)) else None), quoted
    return None, quoted


def _only_class(items: list[ast.expr]) -> ast.expr | None:
    """합집합 항목에서 None을 뺀 하나를 돌려준다.

    Args:
        items: 항목 식.

    Returns:
        남은 하나, 둘 이상이거나 없으면 None.
    """
    kept = [item for item in items if not (isinstance(item, ast.Constant) and item.value is None)]
    return kept[0] if len(kept) == 1 else None


def _owned(column: SaColumn, owner: str) -> SaColumn:
    """추상 부모 컬럼을 자식 테이블 소유로 바꾼다.

    Args:
        column: 컬럼.
        owner: 새 소유자.

    Returns:
        컬럼.
    """
    return SaColumn(column.key, column.column, owner, column.primary_key, column.node, column.path)


def _primary_key(call: ast.Call) -> bool:
    """호출에 `primary_key=True`가 있는지 본다.

    Args:
        call: 호출.

    Returns:
        있으면 True.
    """
    return any(
        keyword.arg == "primary_key" and isinstance(keyword.value, ast.Constant) and keyword.value.value is True
        for keyword in call.keywords
    )


def _hidden_column(column: SaColumn, owner: str) -> SaColumn:
    """하위 클래스가 다른 값으로 가린 조상 컬럼 속성을 컬럼 이름을 모르는 속성으로 바꾼다.

    Args:
        column: 조상의 컬럼 속성.
        owner: 테이블 소유 클래스 키.

    Returns:
        컬럼 이름이 없는 속성.
    """
    return SaColumn(column.key, None, owner, False, None, column.path)


def _assignment(statement: ast.stmt) -> tuple[str | None, ast.expr | None]:
    """단순 이름 대입이면 (이름, 값)을 돌려준다. 값 없는 주석이면 값은 None이다.

    Args:
        statement: 문장.

    Returns:
        (이름, 값) 또는 (None, None).
    """
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Name):
        return statement.targets[0].id, statement.value
    if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
        return statement.target.id, statement.value
    return None, None


def _bind_statement(statement: ast.stmt, env: _Env) -> None:
    """클래스 본문 첫 단계 문장이 묶거나 지우는 이름을 `env`에 반영한다.

    `del`은 이름을 지운다. 단순 이름 대입(`User = Account`)은 바깥 범위에서 읽을 수 있는 값 식을 적고
    (`_class_scoped`), 그 밖의 묶음(정의, 구조 분해, 조건 블록·패턴 캡처·import)은 값을 모르는 묶음이다. 우변은 이름을
    묶기 전에 평가되므로 값은 문장 이전의 `env`로 읽는다.

    Args:
        statement: 클래스 본문 첫 단계 문장.
        env: 그때까지 본문이 묶은 이름(제자리에서 고친다).
    """
    certain = _rebound_names(statement)
    if isinstance(statement, ast.Delete):
        for name in certain:
            env.pop(name, None)
        return
    target, value = _assignment(statement)
    settled = _class_scoped(value, env) if target is not None and value is not None else None
    for name in certain or conditional_names([statement]):
        env[name] = None
    if target is not None and value is not None:
        env[target] = settled


def _class_scoped(node: ast.expr, env: _Env) -> ast.expr | None:
    """클래스 본문에서 평가되는 식을 바깥(모듈) 범위에서 읽어도 되는 식으로 바꾼다.

    식이 본문이 묶은 이름 자체면 그 이름의 값 식이다(`User = Account` 뒤의 `User`는 `Account`). 본문이 묶은 이름을
    안에 품은 식(`models.User`의 `models`, 호출 인자)은 값을 모른다. 람다 본문은 클래스 이름공간을 보지 않으므로
    그 안의 이름은 따지지 않는다.

    Args:
        node: 클래스 본문의 식.
        env: 그 식을 평가할 때까지 본문이 묶은 이름.

    Returns:
        바깥 범위에서 읽을 식, 값을 모르면 None.
    """
    if isinstance(node, ast.Name) and node.id in env:
        return env[node.id]
    pending: list[ast.AST] = [node]
    while pending:
        current = pending.pop()
        if isinstance(current, ast.Lambda):
            continue
        if isinstance(current, ast.Name) and current.id in env:
            return None
        pending.extend(ast.iter_child_nodes(current))
    return node


def _module_import_targets(tree: ast.Module) -> dict[str, list[str]]:
    """모듈 범위(함수·클래스 본문 제외)의 import가 묶는 이름마다 가져오는 대상의 점 경로를 모은다.

    Args:
        tree: 모듈 구문 트리.

    Returns:
        이름 → 대상 경로 목록(import한 횟수만큼).
    """
    targets: dict[str, list[str]] = {}
    pending: list[ast.AST] = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:
                package = alias.name.split(".")[0]
                targets.setdefault(alias.asname or package, []).append(alias.name if alias.asname else package)
        elif isinstance(node, ast.ImportFrom):
            origin = "." * node.level + (node.module or "")
            for alias in node.names:
                if alias.name != "*":
                    targets.setdefault(alias.asname or alias.name, []).append(f"{origin}.{alias.name}")
        pending.extend(ast.iter_child_nodes(node))
    return targets


def _rebound_names(statement: ast.stmt) -> set[str]:
    """본문 첫 단계 문장이 반드시 다시 묶거나 지우는 이름을 모은다.

    Args:
        statement: 클래스 본문 첫 단계 문장.

    Returns:
        대입(구조 분해 포함)·값 있는 주석 대입·함수·클래스 정의·`del`의 이름 집합. 그 밖의 문장은 빈 집합.
    """
    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {statement.name}
    targets: list[ast.expr] = []
    if isinstance(statement, (ast.Assign, ast.Delete)):
        targets = list(statement.targets)
    elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
        targets = [statement.target]
    stored = (ast.Store, ast.Del)
    return {
        node.id
        for target in targets
        for node in ast.walk(target)
        if isinstance(node, ast.Name) and isinstance(node.ctx, stored)
    }


def _target_node(statement: ast.stmt) -> ast.AST:
    """대입문의 대상 노드(위치용)를 돌려준다.

    Args:
        statement: 대입문.

    Returns:
        대상 노드.
    """
    if isinstance(statement, ast.Assign):
        return statement.targets[0]
    if isinstance(statement, ast.AnnAssign):
        return statement.target
    return statement


def _c3_order(sequences: list[list[ProjectSymbol]], bases: list[ProjectSymbol]) -> tuple[ProjectSymbol, ...]:
    """기반들의 선형화를 C3로 합친다(파이썬 MRO에서 클래스 자신을 뺀 나머지).

    C3로 합칠 수 없는 계층(파이썬은 클래스를 만들다 TypeError로 실패한다)은 적은 순서대로 처음 나온 클래스를
    남긴다. 그런 프로그램은 실행되지 않으므로 어느 순서든 거짓 사실이 아니다.

    Args:
        sequences: 기반마다의 선형화.
        bases: 클래스 본문에 적은 순서의 기반.

    Returns:
        합친 순서(중복 없음).
    """
    pending = [list(sequence) for sequence in [*sequences, list(bases)] if sequence]
    merged: list[ProjectSymbol] = []
    while pending:
        head = _c3_head(pending)
        if head is None:
            seen = {item.id for item in merged}
            for sequence in pending:
                for item in sequence:
                    if item.id not in seen:
                        seen.add(item.id)
                        merged.append(item)
            break
        merged.append(head)
        pending = [rest for rest in ([item for item in sequence if item.id != head.id] for sequence in pending) if rest]
    return tuple(merged)


def _c3_head(pending: list[list[ProjectSymbol]]) -> ProjectSymbol | None:
    """다른 선형화의 꼬리에 없는 첫 머리를 고른다.

    Args:
        pending: 남은 선형화(빈 것 없음).

    Returns:
        다음 클래스, 고를 수 없으면 None(모순 계층).
    """
    tails = {item.id for sequence in pending for item in sequence[1:]}
    for sequence in pending:
        if sequence[0].id not in tails:
            return sequence[0]
    return None
