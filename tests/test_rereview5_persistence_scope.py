"""PR #38 5차 재검토 회귀(H08, H09a, H09b): 패턴 캡처, 가려진 래퍼, 감싼 관계.

클래스 본문이 지운 이름을 `match` 캡처·예외 이름이 다시 묶으면 모듈 전역으로 확정하지 않는다. 클래스 본문이 다시 묶은
`deferred`·`cast`·`Column`은 SQLAlchemy 호출이 아니므로 앞선 컬럼 선언을 되살리지 않는다. `cast(T, relationship(X))`의
조인 대상은 타입 힌트 `T`가 아니라 `X`다. 잘못된 정적 사실의 부재와 올바른 사실의 존재를 함께 고정한다.
"""

from __future__ import annotations

import pytest

from tests.conftest import schema_document
from tests.test_rereview4_persistence_scope import KEY, columns
from tests.test_review_persistence_scope import MakeProject, static_rows

# ------------------------------------------------------------------ H08

#: 모듈 전역 `sql`은 `stale`이다. `{body}`가 `outer` 안 클래스의 본문이고 `config`가 실제 SQL을 가진다.
CAPTURED = """
import sqlite3

sql = "select * from stale"


def outer(cur, sql, config):
    class C:
{body}

    return C


def run(cur, config):
{function}
"""


def captured_relations(
    make_project: MakeProject, body: str = "pass", function: str = "pass"
) -> tuple[set[object], int]:
    """`CAPTURED`로 만든 프로젝트의 정적 관계 이름과 읽지 못한 SQL 인자 수를 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: `outer` 안 클래스 `C`의 본문(들여쓰기 없이 적는다).
        function: `run` 함수의 본문(들여쓰기 없이 적는다).

    Returns:
        (정적 relation-use의 channel 집합, `unresolved-sql-arguments:` 한계의 건수).
    """
    inner = "\n".join(f"        {line}" for line in body.splitlines())
    outer = "\n".join(f"    {line}" for line in function.splitlines())
    source = CAPTURED.format(body=inner, function=outer)
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "db.py": source})
    found = schema_document(root)["limitations"]
    assert isinstance(found, list)
    counts = [int(str(item).split()[1]) for item in found if str(item).startswith("unresolved-sql-arguments:")]
    return {channel for channel, _, _ in static_rows(root)}, sum(counts)


#: 클래스 본문이 `sql`을 묶었다가 지우는 머리다. 그 뒤의 읽기는 다시 묶지 않는 한 모듈 전역으로 간다.
DELETED = "sql = 'select * from unused'\ndel sql\n"


@pytest.mark.parametrize(
    "rebinding",
    [
        'match config:\n    case {"sql": sql}:\n        pass\n',
        "match config:\n    case [*sql]:\n        pass\n",
        "match config:\n    case {**sql}:\n        pass\n",
        "match config:\n    case sql:\n        pass\n",
        'match config:\n    case {"sql": str() as sql}:\n        pass\n',
        "if config:\n    sql = config['sql']\n",
        "for sql in config.values():\n    pass\n",
        "with config as sql:\n    pass\n",
    ],
    ids=[
        "mapping-capture",
        "star-capture",
        "mapping-rest",
        "bare-capture",
        "as-capture",
        "conditional-assignment",
        "loop-target",
        "with-target",
    ],
)
def test_rebinding_after_class_del_is_not_the_module_global(make_project: MakeProject, rebinding: str) -> None:
    """클래스 본문이 지운 이름을 캡처·조건 블록이 다시 묶으면 모듈 전역으로 확정하지 않는다.

    `sql = …; del sql` 뒤의 `match config: case {"sql": sql}: pass`는 `sql`을 `config`의 값으로 다시 묶는다.
    `outer(cur, None, {"sql": "select * from live"})`의 `cur.execute(sql)`는 `live`를 읽는다. 캡처를 묶음으로 세지
    않으면 마지막 묶음이 `del`이라 모듈의 `stale`이 정적 사실로 나온다.
    """
    relations, unresolved = captured_relations(make_project, DELETED + rebinding + "rows = cur.execute(sql).fetchall()")
    assert relations == set()
    assert unresolved == 1


def test_exception_name_after_class_del_is_not_the_module_global(make_project: MakeProject) -> None:
    """`except … as sql` 안의 읽기는 예외 객체다. 지운 뒤라도 모듈 전역으로 확정하지 않는다."""
    body = DELETED + "try:\n    raise ValueError('select * from live')\nexcept ValueError as sql:\n    cur.execute(sql)"
    relations, unresolved = captured_relations(make_project, body)
    assert relations == set()
    assert unresolved == 1


def test_plain_class_del_still_reads_the_module_global(make_project: MakeProject) -> None:
    """다시 묶지 않으면 지운 이름의 읽기는 전처럼 모듈 전역이다(대조 사례)."""
    relations, unresolved = captured_relations(make_project, DELETED + "rows = cur.execute(sql).fetchall()")
    assert relations == {"stale"}
    assert unresolved == 0


def test_capture_of_another_name_keeps_the_module_global(make_project: MakeProject) -> None:
    """다른 이름을 묶는 캡처는 지운 이름의 읽기를 바꾸지 않는다(대조 사례)."""
    body = DELETED + 'match config:\n    case {"sql": other}:\n        pass\nrows = cur.execute(sql).fetchall()'
    relations, unresolved = captured_relations(make_project, body)
    assert relations == {"stale"}
    assert unresolved == 0


@pytest.mark.parametrize(
    "capture",
    ['case {"sql": sql}', "case [*sql]", "case {**sql}", "case sql"],
    ids=["mapping-capture", "star-capture", "mapping-rest", "bare-capture"],
)
def test_capture_in_a_function_is_a_local_binding(make_project: MakeProject, capture: str) -> None:
    """함수 본문의 패턴 캡처는 지역 이름을 묶는다. 같은 이름의 모듈 전역을 읽지 않는다."""
    function = f"match config:\n    {capture}:\n        pass\nreturn cur.execute(sql).fetchall()"
    relations, unresolved = captured_relations(make_project, function=function)
    assert relations == set()
    assert unresolved == 1


def test_function_without_a_capture_reads_the_module_global(make_project: MakeProject) -> None:
    """캡처가 없는 함수는 모듈 전역을 읽는다(대조 사례)."""
    relations, unresolved = captured_relations(make_project, function="return cur.execute(sql).fetchall()")
    assert relations == {"stale"}
    assert unresolved == 0


# ------------------------------------------------------------------ H09a

#: `note = Column("stale_note")`를 선언하는 줄이다. 그 뒤에 가려진 래퍼로 다시 묶는다.
STALE = '    note = Column("stale_note", Integer)\n'

#: 클래스 본문에 둔, 받은 컬럼을 버리고 다른 컬럼을 돌려주는 `deferred`다.
LOCAL_DEFERRED = '    def deferred(col):\n        return Column("actual_note", Integer)\n'


@pytest.mark.parametrize(
    "body",
    [
        LOCAL_DEFERRED + STALE + "    note = deferred(note)",
        '    column_property = lambda col: Column("actual_note", Integer)\n'
        + STALE
        + "    note = column_property(note)",
        '    cast = lambda kind, col: Column("actual_note", Integer)\n' + STALE + "    note = cast(int, note)",
        STALE + '    for deferred in [lambda col: Column("actual_note", Integer)]:\n        pass\n'
        "    note = deferred(note)",
        LOCAL_DEFERRED + STALE + "    note = cast(int, deferred(note))",
        LOCAL_DEFERRED + '    note = deferred(Column("stale_note", Integer))',
        '    def Column(*args):\n        return deferred(mapped_column("actual_note", Integer))\n' + STALE,
        '    class typing:\n        cast = staticmethod(lambda kind, col: Column("actual_note", Integer))\n'
        + STALE
        + "    note = typing.cast(int, note)",
    ],
    ids=[
        "local-deferred",
        "local-column-property",
        "local-cast",
        "loop-bound-deferred",
        "cast-of-local-deferred",
        "inline-column-in-local-deferred",
        "local-column",
        "local-typing-namespace",
    ],
)
def test_wrapper_shadowed_in_the_class_body_does_not_restore_the_column(make_project: MakeProject, body: str) -> None:
    """클래스 본문이 다시 묶은 `deferred`·`cast`·`Column`은 SQLAlchemy 호출이 아니다. 앞선 컬럼을 되살리지 않는다.

    모듈이 `from sqlalchemy.orm import deferred`를 했어도 `User` 본문의 `def deferred(col): return
    Column("actual_note")` 뒤 `note = deferred(note)`는 `users.actual_note`다. 모듈 수준 import로 풀어 벗기면
    `users.stale_note`가 모델과 질의의 틀린 사실로 나온다. 그 속성은 컬럼 이름을 모르는 속성으로 두고, 추상 부모의
    같은 이름 컬럼(`inherited`)도 가린다.
    """
    parents = "from sqlalchemy.orm import mapped_column\n"
    assert columns(make_project, body, parents) == {KEY}


def test_wrapper_shadowed_in_another_class_is_still_unwrapped(make_project: MakeProject) -> None:
    """다른 클래스가 묶은 `deferred`는 이 클래스의 `deferred(note)`를 가리지 않는다(대조 사례)."""
    parents = "class Unrelated:\n" + LOCAL_DEFERRED
    body = '    note = Column("own_note", Integer)\n    note = deferred(note)'
    assert columns(make_project, body, parents) == {KEY, ("own_note", "User"), ("own_note", "query")}


# ------------------------------------------------------------------ H09b

#: `users`·`accounts`·`links`·`invoices` 모델이다. `{account}`가 `Invoice.account`의 값이다.
JOINED = """
import typing
from typing import cast

from sqlalchemy import Column, ForeignKey, Integer, select
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)


class Account(Base):
    __tablename__ = "accounts"
    id = Column(Integer, primary_key=True)


class Invoice(Base):
    __tablename__ = "invoices"
    id = Column(Integer, primary_key=True)
    account_id = Column(Integer, ForeignKey("accounts.id"))
{account}


def query():
    return select(Invoice).join(Invoice.account)
"""


def joined_tables(make_project: MakeProject, account: str) -> set[object]:
    """`Invoice.account`를 주어진 값으로 둔 프로젝트에서 `query`가 읽는 정적 테이블을 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        account: `Invoice` 본문에 둘 문장(4칸 들여쓰기).

    Returns:
        `query` 심볼의 테이블 수준 relation-use channel 집합.
    """
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "models.py": JOINED.format(account=account)})
    return {channel for channel, method, usr in static_rows(root) if method is None and str(usr).endswith("#query")}


@pytest.mark.parametrize(
    "account",
    [
        "    account = relationship(Account)",
        "    account = cast(User, relationship(Account))",
        '    account = cast("User", relationship("Account"))',
        "    account = typing.cast(User, relationship(lambda: Account))",
        "    account = cast(User, cast(User, relationship(argument=Account)))",
        "    account: User = cast(User, relationship(Account))",
    ],
    ids=["plain", "cast", "cast-of-strings", "typing-cast-of-lambda", "nested-cast", "annotated-cast"],
)
def test_relationship_inside_a_cast_joins_its_own_target(make_project: MakeProject, account: str) -> None:
    """`cast(T, relationship(X))`의 조인 대상은 `X`다. 타입 힌트 `T`의 테이블을 내지 않는다.

    `account = cast(User, relationship(Account))` 뒤 `select(Invoice).join(Invoice.account)`의 실제 SQL은
    `JOIN accounts`다. 바깥 `cast` 호출의 첫 인자를 대상으로 읽으면 `users`가 틀린 사실로 나오고 `accounts`가 빠진다.
    """
    assert joined_tables(make_project, account) == {"invoices", "accounts"}


def test_secondary_inside_a_cast_is_read_from_the_relationship(make_project: MakeProject) -> None:
    """`secondary=`도 벗긴 `relationship(…)` 호출에서 읽는다. `cast`가 없을 때와 같은 테이블이 나온다."""
    plain = joined_tables(make_project, '    account = relationship(Account, secondary="links")')
    wrapped = joined_tables(make_project, '    account = cast(User, relationship(Account, secondary="links"))')
    assert "links" in plain
    assert wrapped == plain


def test_relationship_shadowed_in_the_class_body_is_not_a_join_target(make_project: MakeProject) -> None:
    """클래스 본문이 다시 묶은 `relationship`은 SQLAlchemy 관계가 아니다. 조인 대상을 내지 않는다."""
    account = "    def relationship(target):\n        return 1\n\n    account = relationship(Account)"
    assert joined_tables(make_project, account) == {"invoices"}
