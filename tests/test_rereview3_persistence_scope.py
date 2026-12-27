"""PR #38 3차 재검토 회귀(H08, H09): 클래스 본문을 위에서 아래로 실행한 결과로 SQL과 컬럼을 읽는다.

클래스 본문은 실행되지 않은 대입(`if False: sql = …`)과 `del`로 지운 이름을 바깥 범위에서 읽는다. 한 클래스 안에서는
마지막 대입이 속성 값이고, 클래스 사이에서만 MRO의 첫 선언이 보인다. SQL 문자열은 소문자로 적어, 대문자 SQL 리터럴을
따로 읽는 경로와 섞이지 않게 한다. 잘못된 정적 사실의 부재와 올바른 사실의 존재를 함께 고정한다.
"""

from __future__ import annotations

import pytest

from tests.conftest import schema_document
from tests.test_review_persistence_scope import MakeProject, static_rows

#: 모듈 수준 SQL 하나와 커서를 가진 합성 모듈의 머리다.
CURSOR = """
import sqlite3

cur = sqlite3.connect(":memory:").cursor()
sql = "select * from live"


"""


def class_relations(make_project: MakeProject, body: str) -> tuple[set[object], list[str]]:
    """`CURSOR` 뒤에 클래스 `C`의 본문을 붙인 프로젝트의 정적 관계 이름과 한계를 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: 클래스 본문(들여쓰기 없이 적는다).

    Returns:
        (정적 relation-use의 channel 집합, 한계 문장 목록).
    """
    lines = "".join(f"    {line}\n" for line in body.strip("\n").splitlines())
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "db.py": CURSOR + "class C:\n" + lines})
    found = schema_document(root)["limitations"]
    assert isinstance(found, list)
    return {channel for channel, _, _ in static_rows(root)}, [str(item) for item in found]


# ------------------------------------------------------------------ H08


@pytest.mark.parametrize(
    "body",
    [
        "if False:\n    sql = 'select * from stale'\nrows = [r for r in cur.execute(sql)]",
        "try:\n    sql = 'select * from stale'\nexcept Exception:\n    pass\ncur.execute(sql)",
        "for sql in ('select * from stale',):\n    pass\ncur.execute(sql)",
        "sql = 'select * from stale'\nif cur:\n    del sql\ncur.execute(sql)",
        "sql = 'select * from stale'\ncur.execute(sql)\ndel sql",
        "cur.execute(sql)\nsql = 'select * from stale'\ndel sql",
    ],
    ids=["if-false", "try", "for-target", "conditional-del", "read-before-del", "read-before-binding"],
)
def test_unproven_class_body_binding_is_not_a_static_relation(make_project: MakeProject, body: str) -> None:
    """실행 여부를 모르는 대입·삭제가 건드린 이름으로는 SQL을 확정하지 않는다.

    `if False: sql = "…stale"` 뒤의 `cur.execute(sql)`는 실제로 모듈의 `live`를 읽는다. 클래스의 `stale`을 정적으로
    내면 틀린 사실이다. 어느 값인지 증명하지 못하므로 `live`도 확정하지 않고 읽지 못한 인자로 센다.
    """
    relations, texts = class_relations(make_project, body)
    assert relations == set()
    assert any(text.startswith("unresolved-sql-arguments: 1 ") for text in texts)


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("sql = 'select * from stale'\ndel sql\nrows = [r for r in cur.execute(sql)]", "live"),
        ("sql = 'select * from stale'; del sql; cur.execute(sql)", "live"),
        ("rows = [r for r in cur.execute(sql)]", "live"),
        ("sql = 'select * from own'\nrows = [r for r in cur.execute(sql)]", "own"),
        ("sql = 'select * from first'\nother = 1\ncur.execute(sql)", "first"),
    ],
    ids=["deleted-reads-outer", "deleted-same-line", "outer-only", "class-value", "plain-assignment"],
)
def test_proven_class_body_name_resolves(make_project: MakeProject, body: str, expected: str) -> None:
    """증명되는 경우는 그대로 확정한다: 맨 위 `del` 뒤의 읽기는 바깥 값, 조건 없는 대입 뒤의 읽기는 클래스 값이다."""
    relations, texts = class_relations(make_project, body)
    assert relations == {expected}
    assert not any(text.startswith("unresolved-sql-arguments:") for text in texts)


# ------------------------------------------------------------------ H09

#: declarative 기반과 SQLAlchemy import다.
MAPPED = """
from sqlalchemy import Column, Integer, select
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


"""

#: `users` 테이블의 구체 모델과 `id`를 읽는 질의다. `{bases}`·`{body}`를 채운다.
USER = """

class User({bases}):
    __tablename__ = "users"
{body}


def query():
    return select(User.id)
"""


def columns(make_project: MakeProject, parents: str, bases: str = "Abstract", body: str = "    pass") -> set[object]:
    """부모 클래스 소스와 `User` 선언으로 만든 프로젝트에서 `users`의 정적 컬럼 사실을 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        parents: `MAPPED` 뒤에 붙일 부모 클래스 소스.
        bases: `User`의 기반 목록.
        body: `User` 본문(4칸 들여쓰기).

    Returns:
        (컬럼 이름, 사실을 낸 심볼의 이름) 집합.
    """
    source = MAPPED + parents + USER.format(bases=bases, body=body)
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "models.py": source})
    return {
        (method, str(usr).split("#", 1)[1])
        for channel, method, usr in static_rows(root)
        if channel == "users" and method is not None
    }


ABSTRACT = "class Abstract(Base):\n    __abstract__ = True\n"


def test_last_assignment_in_an_abstract_parent_wins(make_project: MakeProject) -> None:
    """추상 부모가 같은 속성을 두 번 대입하면 마지막 컬럼이 속성이다(모델과 질의 모두 `last_id`)."""
    parents = ABSTRACT + '    id = Column("first_id", Integer, primary_key=True)\n'
    parents += '    id = Column("last_id", Integer, primary_key=True)\n'
    assert columns(make_project, parents) == {("last_id", "User"), ("last_id", "query")}


def test_last_assignment_in_a_mixin_still_precedes_later_bases(make_project: MakeProject) -> None:
    """클래스 안에서는 마지막 대입, 클래스 사이에서는 MRO의 첫 클래스다(`Mixin`의 `m_last`가 `Abstract`보다 앞선다)."""
    parents = (
        'class Mixin:\n    id = Column("m_first", Integer, primary_key=True)\n'
        '    id = Column("m_last", Integer, primary_key=True)\n\n\n'
        + ABSTRACT
        + '    id = Column("abstract_id", Integer, primary_key=True)\n'
    )
    assert columns(make_project, parents, "Mixin, Abstract") == {("m_last", "User"), ("m_last", "query")}
    assert columns(make_project, parents, "Abstract, Mixin") == {("abstract_id", "User"), ("abstract_id", "query")}


def test_own_class_body_last_assignment_wins(make_project: MakeProject) -> None:
    """구체 모델 자신의 본문도 마지막 대입을 읽고, 부모의 다른 컬럼은 그대로 물려받는다."""
    parents = ABSTRACT + '    pk = Column("pk", Integer, primary_key=True)\n'
    body = '    id = Column("own_first", Integer)\n    id = Column("own_last", Integer)'
    found = columns(make_project, parents, body=body)
    assert found == {("own_last", "User"), ("own_last", "query"), ("pk", "User")}


@pytest.mark.parametrize(
    "rebinding",
    ["    del id\n", "    id = 5\n", "    def id(self):\n        return 1\n", "    id = relationship('Other')\n"],
    ids=["del", "plain-value", "method", "relationship"],
)
def test_rebound_or_deleted_attribute_is_not_a_column(make_project: MakeProject, rebinding: str) -> None:
    """컬럼을 대입한 뒤 지우거나 컬럼이 아닌 값으로 다시 묶은 속성은 컬럼이 아니다(다른 컬럼은 그대로다)."""
    parents = ABSTRACT + '    id = Column("first_id", Integer, primary_key=True)\n' + rebinding
    parents += '    pk = Column("pk", Integer, primary_key=True)\n'
    assert columns(make_project, parents) == {("pk", "User")}


@pytest.mark.parametrize(
    "block",
    [
        '    id = Column("first_id", Integer, primary_key=True)\n    if Integer:\n'
        '        id = Column("cond_id", Integer, primary_key=True)\n',
        '    if Integer:\n        id = Column("cond_id", Integer, primary_key=True)\n',
        '    id = Column("first_id", Integer, primary_key=True)\n    if Integer:\n        del id\n',
    ],
    ids=["conditional-reassignment", "conditional-only", "conditional-del"],
)
def test_conditionally_rebound_column_name_is_withheld(make_project: MakeProject, block: str) -> None:
    """조건 블록이 다시 묶거나 지울 수 있는 컬럼은 이름을 확정하지 않는다(`first_id`도 `cond_id`도 내지 않는다)."""
    parents = ABSTRACT + block + '    pk = Column("pk", Integer, primary_key=True)\n'
    assert columns(make_project, parents) == {("pk", "User")}


def test_assignment_after_a_conditional_block_is_certain_again(make_project: MakeProject) -> None:
    """조건 블록 뒤의 맨 위 대입은 다시 확정 값이다. 값 없는 주석(`id: int`)은 앞선 선언을 가리지 않는다."""
    parents = ABSTRACT + (
        '    if Integer:\n        id = Column("cond_id", Integer, primary_key=True)\n'
        '    id = Column("final_id", Integer, primary_key=True)\n    id: int\n'
    )
    assert columns(make_project, parents) == {("final_id", "User"), ("final_id", "query")}
