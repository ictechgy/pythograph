"""PR #38 4차 재검토 회귀(H08, H09): 클래스 본문이 묶은 이름은 지운 뒤에도, 다시 묶은 뒤에도 클래스의 이름이다.

함수 안 클래스가 묶었다가 `del`로 지운 이름은 감싸는 함수의 지역이 아니라 모듈 전역을 읽는다. 자기 값을 감싸 다시 묶은
컬럼(`note = deferred(note)`)은 같은 컬럼이고, 컬럼이 아닌 값으로 묶은 속성은 조상의 같은 이름 컬럼을 가린다. SQL
문자열은 소문자로 적어, 대문자 SQL 리터럴을 따로 읽는 경로와 섞이지 않게 한다. 잘못된 정적 사실의 부재와 올바른 사실의
존재를 함께 고정한다.
"""

from __future__ import annotations

import pytest

from tests.conftest import schema_document
from tests.test_review_persistence_scope import MakeProject, static_rows

# ------------------------------------------------------------------ H08

#: 모듈 전역과 감싸는 함수의 지역이 같은 이름으로 다른 SQL을 가진 모듈이다. `{body}`가 함수 안 클래스의 본문이다.
NESTED = """
import sqlite3

sql = "select * from live"


def outer(cur):
    sql = "select * from stale"

    class C:
{body}

    return C
"""


def nested_relations(make_project: MakeProject, body: str) -> tuple[set[object], list[str]]:
    """`outer` 안 클래스 `C`의 본문으로 만든 프로젝트의 정적 관계 이름과 한계를 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: 클래스 본문(들여쓰기 없이 적는다).

    Returns:
        (정적 relation-use의 channel 집합, 한계 문장 목록).
    """
    lines = "\n".join(f"        {line}" for line in body.strip("\n").splitlines())
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "db.py": NESTED.format(body=lines)})
    found = schema_document(root)["limitations"]
    assert isinstance(found, list)
    return {channel for channel, _, _ in static_rows(root)}, [str(item) for item in found]


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("sql = 'select * from own'\ndel sql\nrows = [row for row in cur.execute(sql)]", "live"),
        ("sql = 'select * from own'\ndel sql\nrows = cur.execute(sql).fetchall()", "live"),
        ("sql = 'select * from own'; del sql; cur.execute(sql)", "live"),
        ("rows = [row for row in cur.execute(sql)]", "stale"),
        ("rows = cur.execute(sql).fetchall()", "stale"),
        ("sql = 'select * from own'\nrows = [row for row in cur.execute(sql)]", "own"),
    ],
    ids=[
        "deleted-comprehension",
        "deleted-call",
        "deleted-same-line",
        "free-comprehension",
        "free-call",
        "class-value",
    ],
)
def test_nested_class_name_reads_the_scope_python_reads(make_project: MakeProject, body: str, expected: str) -> None:
    """함수 안 클래스가 묶었다가 지운 이름은 모듈 전역을, 한 번도 묶지 않은 이름은 감싸는 함수의 지역을 읽는다.

    클래스 본문이 묶는 이름의 읽기(`LOAD_NAME`)는 클래스 이름공간에 없으면 감싸는 함수를 건너뛰고 전역으로 간다.
    `sql = …; del sql` 뒤의 `cur.execute(sql)`는 `outer`의 `stale`이 아니라 모듈의 `live`를 읽는다. 본문이 한 번도 묶지
    않은 이름만 자유 변수로 감싸는 함수의 값을 읽는다.
    """
    relations, texts = nested_relations(make_project, body)
    assert relations == {expected}
    assert not any(text.startswith("unresolved-sql-arguments:") for text in texts)


@pytest.mark.parametrize(
    "body",
    [
        "cur.execute(sql)\nsql = 'select * from own'",
        "sql = 'select * from own'\nif cur:\n    del sql\ncur.execute(sql)",
        "if cur:\n    sql = 'select * from own'\ncur.execute(sql)",
    ],
    ids=["read-before-binding", "conditional-del", "conditional-binding"],
)
def test_unproven_nested_class_name_is_not_a_static_relation(make_project: MakeProject, body: str) -> None:
    """어느 값을 읽는지 증명하지 못한 이름으로는 `stale`도 `live`도 `own`도 확정하지 않는다."""
    relations, texts = nested_relations(make_project, body)
    assert relations == set()
    assert any(text.startswith("unresolved-sql-arguments: 1 ") for text in texts)


# ------------------------------------------------------------------ H09

#: declarative 기반과, `note` 컬럼을 `inherited`라는 이름으로 가진 추상 부모다.
MAPPED = """
import typing
from typing import cast

from sqlalchemy import Column, Integer, select
from sqlalchemy.orm import column_property, declarative_base, deferred, relationship

Base = declarative_base()


class Abstract(Base):
    __abstract__ = True
    id = Column("abstract_id", Integer, primary_key=True)
    note = Column("inherited", Integer)

"""

#: `users` 테이블의 구체 모델과 `{attribute}`를 읽는 질의다.
USER = """

class User({bases}):
    __tablename__ = "users"
{body}


def query():
    return select(User.{attribute})
"""


def columns(
    make_project: MakeProject, body: str, parents: str = "", bases: str = "Abstract", attribute: str = "note"
) -> set[object]:
    """`User` 선언으로 만든 프로젝트에서 `users`의 정적 컬럼 사실을 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: `User` 본문(4칸 들여쓰기).
        parents: `MAPPED` 뒤에 붙일 클래스 소스.
        bases: `User`의 기반 목록.
        attribute: 질의가 읽는 속성 이름.

    Returns:
        (컬럼 이름, 사실을 낸 심볼의 이름) 집합.
    """
    source = MAPPED + parents + USER.format(bases=bases, body=body, attribute=attribute)
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "models.py": source})
    return {
        (method, str(usr).split("#", 1)[1])
        for channel, method, usr in static_rows(root)
        if channel == "users" and method is not None
    }


#: 모든 사례에 공통인 물려받은 기본 키 컬럼 사실이다.
KEY = ("abstract_id", "User")


@pytest.mark.parametrize(
    "rebinding",
    [
        "    note = deferred(note)",
        "    note = column_property(note)",
        "    note = cast(int, note)",
        "    note = typing.cast(int, deferred(note))",
        "    note = note",
        "    note: int = deferred(note)",
    ],
    ids=["deferred", "column-property", "cast", "cast-of-deferred", "plain-name", "annotated"],
)
def test_self_rebinding_keeps_the_own_column(make_project: MakeProject, rebinding: str) -> None:
    """자기 값을 감싸 다시 묶은 속성은 같은 컬럼이다. 부모의 같은 이름 컬럼으로 넘어가지 않는다.

    `note = Column("own_note")` 뒤의 `note = deferred(note)`는 `users.own_note`다. 다시 묶었다고 선언을 지우면 추상
    부모의 `inherited`가 모델과 질의의 사실로 나온다.
    """
    body = '    note = Column("own_note", Integer)\n' + rebinding
    assert columns(make_project, body) == {KEY, ("own_note", "User"), ("own_note", "query")}


def test_self_rebinding_in_a_mixin_precedes_a_later_abstract_parent(make_project: MakeProject) -> None:
    """믹스인이 `id = cast(int, id)`로 다시 묶어도 `mixin_id`다. MRO 뒤쪽 추상 부모의 `abstract_id`가 아니다."""
    parents = 'class Mixin:\n    id = Column("mixin_id", Integer, primary_key=True)\n    id = cast(int, id)\n'
    found = columns(make_project, "    pass", parents, "Mixin, Abstract", "id")
    assert found == {("mixin_id", "User"), ("mixin_id", "query"), ("inherited", "User")}


@pytest.mark.parametrize(
    "body",
    [
        "    note = something_unknown()",
        "    note = 5",
        "    note = other",
        "    def note(self):\n        return 1",
        "    note = relationship('Other')",
        '    note = Column("own_note", Integer)\n    note = something_unknown(note)',
        '    other = Column("other_column", Integer)\n    note = deferred(other)',
        "    if typing.TYPE_CHECKING:\n        note = 5",
        "    import note",
    ],
    ids=[
        "unknown-call",
        "plain-value",
        "other-name",
        "method",
        "relationship",
        "unknown-wrapper",
        "other-column",
        "conditional",
        "import",
    ],
)
def test_non_column_binding_shadows_the_inherited_column(make_project: MakeProject, body: str) -> None:
    """컬럼이 아닌 값으로 묶은 속성은 클래스 사전에 남아 조상의 같은 이름 컬럼을 가린다.

    SQLAlchemy는 하위 클래스가 가린 믹스인·추상 부모의 컬럼을 복사하지 않는다. `note = something_unknown()` 뒤의
    `User.note`를 부모의 `inherited`로 내면 틀린 사실이다. 그 속성은 컬럼 이름을 모르는 속성으로 둔다.
    """
    found = columns(make_project, body)
    assert ("inherited", "User") not in found
    assert ("inherited", "query") not in found
    assert KEY in found
    assert not any(symbol == "query" for _, symbol in found)


def test_intermediate_class_shadows_a_later_ancestor(make_project: MakeProject) -> None:
    """중간 추상 클래스가 `note = 5`로 묶어도 그 뒤 조상의 `note` 컬럼은 보이지 않는다."""
    parents = "class Middle(Abstract):\n    __abstract__ = True\n    note = 5\n"
    assert columns(make_project, "    pass", parents, "Middle") == {KEY}


@pytest.mark.parametrize(
    "body",
    ["    pass", '    note = Column("own_note", Integer)\n    del note', "    note = 5\n    del note"],
    ids=["untouched", "column-deleted", "value-deleted"],
)
def test_deleted_or_untouched_attribute_exposes_the_inherited_column(make_project: MakeProject, body: str) -> None:
    """이름을 묶지 않았거나 `del`로 지운 클래스에서만 부모의 컬럼이 보인다(대조 사례)."""
    assert columns(make_project, body) == {KEY, ("inherited", "User"), ("inherited", "query")}


def test_wrapped_inline_column_is_still_read(make_project: MakeProject) -> None:
    """`deferred(Column("wrapped"))`처럼 감싼 자리에서 선언한 컬럼은 전처럼 읽는다."""
    found = columns(make_project, '    note = deferred(Column("wrapped", Integer))')
    assert found == {KEY, ("wrapped", "User"), ("wrapped", "query")}
