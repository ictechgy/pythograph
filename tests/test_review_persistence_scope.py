"""병렬 리뷰(2026-12-26) 회귀: 영속성 추출이 다른 범위·다른 모듈의 이름을 테이블·컬럼 사실로 확정하지 않는다.

중첩 함수·람다·클로저가 가린 SQL 상수와 모델 이름, 믹스인이 선언한 스키마의 모듈, 상수로 적은 컬럼 이름, 조건부
`__tablename__`·`Meta`, 다이아몬드 상속의 믹스인 조회 횟수를 합성 프로젝트로 고정한다.
"""

from __future__ import annotations

import ast
from collections.abc import Callable
from pathlib import Path

import pytest

from pythograph.persistence.django.catalog import DjangoCatalog
from pythograph.persistence.sqlalchemy.catalog import SqlAlchemyCatalog
from tests.conftest import class_lattice, relation_rows, schema_document

#: 합성 프로젝트를 만드는 함수 타입이다.
MakeProject = Callable[[dict[str, str]], Path]

#: 합성 Django 프로젝트의 기본 파일이다.
DJANGO = {
    "manage.py": 'import os\nos.environ.setdefault("DJANGO_SETTINGS_MODULE", "site_pkg.settings")\n',
    "requirements.txt": "Django==5.2.17\n",
    "site_pkg/__init__.py": "",
    "site_pkg/settings.py": (
        'INSTALLED_APPS = ["shop"]\nDATABASES = {"default": {"ENGINE": "django.db.backends.postgresql"}}\n'
    ),
    "shop/__init__.py": "",
}


def static_rows(root: Path) -> set[tuple[object, object, object]]:
    """정적 relation-use를 (관계, 컬럼, usr) 집합으로 요약한다.

    Args:
        root: 프로젝트 루트.

    Returns:
        (channel, method, usr) 집합.
    """
    rows = relation_rows(schema_document(root))
    return {(channel, method, usr) for channel, method, dynamic, usr in rows if not dynamic}


def test_nested_function_sql_constant_stays_in_its_scope(make_project: MakeProject) -> None:
    """중첩 함수 안의 `SQL = …`은 바깥 함수의 지역 이름이 아니다. 바깥 실행문은 모듈 상수를 읽는다."""
    root = make_project(
        {
            "requirements.txt": "SQLAlchemy==2.0.30\n",
            "db.py": """
                import sqlite3

                SQL = "SELECT * FROM live"

                def run(cur):
                    def inner():
                        SQL = "SELECT * FROM archived"
                        return SQL
                    cur.execute(SQL)
            """,
        }
    )
    rows = static_rows(root)
    assert ("live", None, "db.py#run") in rows
    assert ("archived", None, "db.py#run") not in rows


def test_captured_parameter_is_not_the_module_constant(make_project: MakeProject) -> None:
    """바깥 함수의 매개변수·지역 이름을 읽는 중첩 함수는 철자가 같은 모듈 SQL 상수로 바꿔 읽지 않는다."""
    root = make_project(
        {
            "requirements.txt": "SQLAlchemy==2.0.30\n",
            "db.py": """
                import sqlite3

                SQL = "SELECT * FROM live"

                def outer(SQL):
                    def run(cur):
                        cur.execute(SQL)
                    return run

                def reader(cur):
                    cur.execute(SQL)
            """,
        }
    )
    rows = static_rows(root)
    assert ("live", None, "db.py#reader") in rows
    assert ("live", None, "db.py#outer.run") not in rows


def test_global_declared_sql_name_is_not_substituted(make_project: MakeProject) -> None:
    """`global SQL`을 선언한 함수는 그 이름을 다시 묶을 수 있다. 모듈 상수의 첫 값을 그 실행문에 확정하지 않는다."""
    root = make_project(
        {
            "requirements.txt": "SQLAlchemy==2.0.30\n",
            "db.py": """
                import sqlite3

                SQL = "SELECT * FROM live"

                def rebinding(cur):
                    global SQL
                    SQL = "SELECT * FROM " + cur.fetchone()[0]
                    cur.execute(SQL)
            """,
        }
    )
    assert ("live", None, "db.py#rebinding") not in static_rows(root)


def test_lambda_parameter_shadows_django_model(make_project: MakeProject) -> None:
    """람다 매개변수·클로저가 가린 이름은 모듈 모델이 아니다. 가리지 않은 람다 본문은 그대로 모델을 읽는다."""
    root = make_project(
        {
            **DJANGO,
            "shop/models.py": """
                from django.db import models

                class C(models.Model):
                    name = models.CharField(max_length=10)

                    class Meta:
                        db_table = "shop_c"

                lam = lambda C: C.objects.first()

                def outer(C):
                    def inner():
                        return C.objects.first()
                    return inner

                def nested_lambda(items):
                    return [(lambda C: C.objects.count())(item) for item in items]

                def plain():
                    return (lambda: C.objects.count())()
            """,
        }
    )
    rows = static_rows(root)
    assert ("shop_c", None, "shop/models.py#plain") in rows
    owners = {usr for channel, _, usr in rows if channel == "shop_c"}
    assert owners == {"shop/models.py#C", "shop/models.py#plain"}


def test_mixin_schema_is_read_in_the_mixin_module(make_project: MakeProject) -> None:
    """믹스인의 `__table_args__`가 쓰는 `SCHEMA`는 믹스인 모듈의 상수다. 컬럼 이름 상수도 컬럼 이름으로 읽는다."""
    root = make_project(
        {
            "requirements.txt": "SQLAlchemy==2.0.30\n",
            "mix.py": """
                SCHEMA = "archive"

                class Tenant:
                    __table_args__ = {"schema": SCHEMA}
            """,
            "db.py": """
                import os
                from mix import Tenant
                from sqlalchemy import Column, Integer, Numeric, select
                from sqlalchemy.orm import declarative_base

                SCHEMA = "public"
                PK = "account_id"
                ENV_NAME = os.environ["COLUMN"]
                Money = Numeric(10, 2)
                Base = declarative_base()

                class Account(Tenant, Base):
                    __tablename__ = "accounts"
                    id = Column(PK, Integer, primary_key=True)
                    balance = Column(Money)
                    plain = Column(Integer)
                    hidden = Column(ENV_NAME, Integer)

                def pick():
                    return select(Account.id, Account.balance, Account.plain, Account.hidden)
            """,
        }
    )
    rows = static_rows(root)
    columns = {method for channel, method, usr in rows if channel == "archive.accounts" and usr == "db.py#pick"}
    assert {None, "account_id", "balance", "plain"} <= columns
    assert "id" not in columns and "hidden" not in columns
    assert not any(str(channel).startswith("public.") for channel, _, _ in rows)


def test_conditional_table_declarations_are_unknown(make_project: MakeProject) -> None:
    """조건 블록이 다시 쓰는 `__tablename__`·`__table_args__`는 첫 단계 대입 값을 확정하지 않는다."""
    root = make_project(
        {
            "requirements.txt": "SQLAlchemy==2.0.30\n",
            "db.py": """
                import os
                from sqlalchemy import Column, Integer, select
                from sqlalchemy.orm import declarative_base

                Base = declarative_base()

                class Name(Base):
                    __tablename__ = "n1"
                    if os.environ.get("ALT"):
                        __tablename__ = "n2"
                    id = Column(Integer, primary_key=True)

                class Schema(Base):
                    __tablename__ = "s1"
                    __table_args__ = {"schema": "a"}
                    try:
                        __table_args__ = {"schema": os.environ["S"]}
                    except KeyError:
                        pass
                    id = Column(Integer, primary_key=True)

                class Fixed(Base):
                    __tablename__ = "old"
                    __tablename__ = "fixed"
                    id = Column(Integer, primary_key=True)

                def pick():
                    return select(Name), select(Schema), select(Fixed)
            """,
        }
    )
    channels = {channel for channel, _, _ in static_rows(root)}
    assert channels == {"fixed"}


def test_conditional_django_meta_is_unknown(make_project: MakeProject) -> None:
    """조건부 `db_table`·조건부 `class Meta`는 기본 이름이나 첫 값을 확정하지 않는다. 마지막 `Meta`가 남는다."""
    root = make_project(
        {
            **DJANGO,
            "shop/models.py": """
                import os
                from django.db import models

                A = os.environ.get("A")

                class B(models.Model):
                    class Meta:
                        db_table = "b1"
                        if A:
                            db_table = "b2"

                class D(models.Model):
                    if A:
                        class Meta:
                            db_table = "d1"

                class E(models.Model):
                    class Meta:
                        db_table = "e_old"

                    class Meta:
                        db_table = "e_new"

                class F(models.Model):
                    class Meta:
                        db_table = "f1"
                        db_table += "_x"

                def use():
                    return B.objects.count(), D.objects.count(), E.objects.count(), F.objects.count()
            """,
        }
    )
    channels = {channel for channel, _, _ in static_rows(root)}
    assert channels == {"e_new"}


def test_sqlalchemy_mixin_lattice_is_looked_up_once_per_class(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    """다이아몬드 상속 격자의 믹스인 조회는 경로 수가 아니라 클래스 수에 비례한다(없다는 결과도 기억한다)."""
    lattice = class_lattice(12)
    source = (
        "from sqlalchemy import Column, Integer\nfrom sqlalchemy.orm import declarative_base\n\n"
        "Base = declarative_base()\n\n"
        f"{lattice}\n"
        'class Record(Top, Base):\n    __tablename__ = "records"\n    id = Column(Integer, primary_key=True)\n'
    )
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "db.py": source})
    calls = {"value": 0, "columns": 0}
    find_value = SqlAlchemyCatalog._find_mixin_value
    body = SqlAlchemyCatalog._body

    def counting_value(self: SqlAlchemyCatalog, mixin: object, attribute: str, depth: int) -> object:
        calls["value"] += 1
        return find_value(self, mixin, attribute, depth)  # type: ignore[arg-type]

    def counting_body(self: SqlAlchemyCatalog, symbol: object) -> object:
        calls["columns"] += 1
        return body(self, symbol)  # type: ignore[arg-type]

    monkeypatch.setattr(SqlAlchemyCatalog, "_find_mixin_value", counting_value)
    monkeypatch.setattr(SqlAlchemyCatalog, "_body", counting_body)
    assert ("records", None, "db.py#Record") in static_rows(root)
    classes = [node for node in ast.parse(lattice).body if isinstance(node, ast.ClassDef)]
    edges = len(classes) + sum(len(node.bases) for node in classes)
    # 조회 속성 둘(`tablename`·`table_args`)과 컬럼 수집이 각각 클래스·기반 간선 수 안에서 끝난다.
    assert 0 < calls["value"] <= 2 * edges
    assert calls["columns"] <= 6 * edges


def test_django_meta_lattice_is_looked_up_once_per_class(
    make_project: MakeProject, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Django `Meta` 조회도 다이아몬드 상속 격자에서 클래스마다 한 번만 계산한다."""
    lattice = class_lattice(12)
    source = (
        "from django.db import models\n\n"
        f"{lattice}\n"
        "class Entry(Top, models.Model):\n    label = models.CharField(max_length=30)\n"
    )
    root = make_project({**DJANGO, "shop/models.py": source})
    calls = 0
    original = DjangoCatalog._find_meta_class

    def counting(self: DjangoCatalog, symbol: object, depth: int) -> object:
        nonlocal calls
        calls += 1
        return original(self, symbol, depth)  # type: ignore[arg-type]

    monkeypatch.setattr(DjangoCatalog, "_find_meta_class", counting)
    assert ("shop_entry", None, "shop/models.py#Entry") in static_rows(root)
    classes = [node for node in ast.parse(lattice).body if isinstance(node, ast.ClassDef)]
    assert 0 < calls <= 2 * (len(classes) + sum(len(node.bases) for node in classes))
