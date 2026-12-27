"""PR #38 재검토(2차) 회귀: 영속성 추출이 이름을 실제로 평가되는 범위와 실제 MRO 순서로 읽는다.

기본 인자·데코레이터는 정의를 감싼 범위에서 평가되고, 클래스 본문은 자기 이름 범위를 가지며, 컴프리헨션은 첫 순회
대상만 그 범위에서 평가된다. SQL 문자열은 소문자로 적어, 대문자 SQL 리터럴을 따로 읽는 경로와 섞이지 않게 한다.

추상 declarative 부모와 일반 믹스인은 둘 다 매핑되지 않은 클래스라 기반을 적은 순서의 MRO 하나로 읽는다. 잘못된 정적
사실의 부재와 올바른 사실의 존재를 함께 고정한다.
"""

from __future__ import annotations

from pathlib import Path

from tests.conftest import schema_document
from tests.test_review_persistence_scope import DJANGO, MakeProject, static_rows

#: 추상 부모와 믹스인이 같은 속성 키와 `__table_args__`를 선언하는 합성 모델 모듈의 머리다.
LINEAGE = """
    from sqlalchemy import Column, Integer, select
    from sqlalchemy.orm import DeclarativeBase


    class Base(DeclarativeBase):
        pass


    class Abstract(Base):
        __abstract__ = True
        __table_args__ = {"schema": "y"}
        id = Column("abstract_id", Integer, primary_key=True)
        only_abstract = Column("only_abstract", Integer)


    class Mixin:
        __table_args__ = {"schema": "x"}
        id = Column("mixin_id", Integer, primary_key=True)
        only_mixin = Column("only_mixin", Integer)
"""


def lineage_rows(make_project: MakeProject, body: str) -> set[tuple[object, object, object]]:
    """`LINEAGE` 뒤에 모델·질의를 붙인 프로젝트의 정적 relation-use를 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: `LINEAGE`와 같은 들여쓰기로 적은 모델·질의 소스.

    Returns:
        (channel, method, usr) 집합.
    """
    return static_rows(make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "models.py": LINEAGE + body}))


def limitations(root: Path) -> list[str]:
    """schema 문서의 limitations를 돌려준다.

    Args:
        root: 프로젝트 루트.

    Returns:
        한계 문장 목록.
    """
    found = schema_document(root)["limitations"]
    assert isinstance(found, list)
    return [str(item) for item in found]


def test_default_argument_reads_the_enclosing_scope(make_project: MakeProject) -> None:
    """기본 인자는 정의 시점에 바깥 함수에서 평가된다. 안쪽 함수의 같은 이름 지역 변수는 그 값이 아니다."""
    root = make_project(
        {
            "db.py": """
                import sqlite3

                cur = sqlite3.connect(":memory:").cursor()
                SQL = "select * from old"

                def outer():
                    SQL = "select * from new"

                    def inner(rows=cur.execute(SQL)):
                        SQL = "select * from stale"
                        return rows

                    return inner
            """,
        }
    )
    rows = static_rows(root)
    assert ("new", None, "db.py#outer") in rows
    assert not {row for row in rows if row[0] in {"stale", "old"}}
    assert not {row for row in rows if row[2] == "db.py#outer.inner"}


def test_decorator_argument_reads_the_enclosing_scope(make_project: MakeProject) -> None:
    """데코레이터 식도 정의를 감싼 범위에서 평가된다. 꾸며지는 함수의 지역 이름으로 읽지 않는다."""
    root = make_project(
        {
            "db.py": """
                import sqlite3

                cur = sqlite3.connect(":memory:").cursor()

                def decorated(register):
                    SQL = "select * from deco"

                    @register(cur.execute(SQL))
                    def inner():
                        SQL = "select * from stale"
                        return SQL

                    return inner
            """,
        }
    )
    rows = static_rows(root)
    assert ("deco", None, "db.py#decorated") in rows
    assert not {row for row in rows if row[0] == "stale"}


def test_class_body_comprehension_first_iterable_reads_the_class_scope(make_project: MakeProject) -> None:
    """클래스 본문 컴프리헨션은 첫 순회 대상만 클래스 범위에서 평가된다. 뒤 순회 대상과 메서드는 모듈 이름을 읽는다."""
    root = make_project(
        {
            "db.py": """
                import sqlite3

                cur = sqlite3.connect(":memory:").cursor()
                SQL = "select * from old"

                class Holder:
                    SQL = "select * from klass"
                    rows = [row for row in cur.execute(SQL)]
                    later = [row for row in cur.execute("select * from first") for other in cur.execute(SQL)]

                    def method(self):
                        return cur.execute(SQL)
            """,
        }
    )
    rows = static_rows(root)
    assert {("klass", None, "db.py#Holder"), ("first", None, "db.py#Holder"), ("old", None, "db.py#Holder")} <= rows
    assert ("old", None, "db.py#Holder.method") in rows
    assert ("klass", None, "db.py#Holder.method") not in rows


def test_class_body_read_before_binding_is_not_a_static_fact(make_project: MakeProject) -> None:
    """클래스 본문에서 대입보다 먼저 읽은 이름은 나중 값으로 확정하지 않는다."""
    root = make_project(
        {
            "db.py": """
                import sqlite3

                cur = sqlite3.connect(":memory:").cursor()

                class Early:
                    rows = [row for row in cur.execute(SQL)]
                    SQL = "select * from late"
            """,
        }
    )
    assert not {row for row in static_rows(root) if row[0] == "late"}
    assert any(text.startswith("unresolved-sql-arguments: 1 ") for text in limitations(root))


def test_sqlalchemy_default_argument_entity_reads_the_enclosing_scope(make_project: MakeProject) -> None:
    """`select(Model.id)`가 기본 인자면 `Model`은 바깥 함수의 별칭이다. 안쪽에서 다시 묶은 모델이 아니다."""
    root = make_project(
        {
            "requirements.txt": "SQLAlchemy==2.0.30\n",
            "models.py": """
                from sqlalchemy import Column, Integer, select
                from sqlalchemy.orm import DeclarativeBase

                class Base(DeclarativeBase):
                    pass

                class User(Base):
                    __tablename__ = "users"
                    id = Column(Integer, primary_key=True)

                class Other(Base):
                    __tablename__ = "others"
                    id = Column(Integer, primary_key=True)

                def outer():
                    Model = User

                    def inner(query=select(Model.id)):
                        Model = Other
                        return query

                    return inner
            """,
        }
    )
    rows = static_rows(root)
    assert ("users", "id", "models.py#outer") in rows
    assert not {row for row in rows if row[0] == "others" and row[2] != "models.py#Other"}


def test_django_default_argument_model_reads_the_enclosing_scope(make_project: MakeProject) -> None:
    """Django 질의가 기본 인자면 모델 별칭은 바깥 함수에서 읽고, 클래스 본문의 첫 순회 대상은 클래스 이름으로 읽는다."""
    root = make_project(
        {
            **DJANGO,
            "shop/models.py": """
                from django.db import models

                class Book(models.Model):
                    title = models.CharField(max_length=10)

                class Author(models.Model):
                    name = models.CharField(max_length=10)
            """,
            "shop/views.py": """
                from shop.models import Author, Book

                def outer():
                    Model = Book

                    def inner(rows=Model.objects.filter(title="x")):
                        Model = Author
                        return rows

                    return inner

                class Holder:
                    Model = Book
                    rows = [row for row in Model.objects.filter(title="y")]
            """,
        }
    )
    rows = static_rows(root)
    assert {("shop_book", "title", "shop/views.py#outer"), ("shop_book", "title", "shop/views.py#Holder")} <= rows
    assert not {row for row in rows if row[0] == "shop_author" and row[2] != "shop/models.py#Author"}


def test_mixin_before_abstract_parent_wins(make_project: MakeProject) -> None:
    """`class User(Mixin, Abstract)`의 스키마와 `id` 컬럼은 MRO에서 앞서는 `Mixin`의 것이다(모델·질의 모두)."""
    rows = lineage_rows(
        make_project,
        """
    class User(Mixin, Abstract):
        __tablename__ = "users"


    def users():
        return select(User.id)
        """,
    )
    assert {("x.users", "mixin_id", "models.py#User"), ("x.users", "mixin_id", "models.py#users")} <= rows
    # 가려지지 않은 추상 부모의 컬럼은 그대로 물려받는다.
    assert {("x.users", "only_abstract", "models.py#User"), ("x.users", "only_mixin", "models.py#User")} <= rows
    assert not {row for row in rows if row[0] == "y.users" or row[1] == "abstract_id"}


def test_abstract_parent_before_mixin_still_wins(make_project: MakeProject) -> None:
    """`class Member(Abstract, Mixin)`은 반대로 `Abstract`의 스키마와 컬럼이 보인다."""
    rows = lineage_rows(
        make_project,
        """
    class Member(Abstract, Mixin):
        __tablename__ = "members"


    def members():
        return select(Member.id)
        """,
    )
    assert {("y.members", "abstract_id", "models.py#Member"), ("y.members", "abstract_id", "models.py#members")} <= rows
    assert ("y.members", "only_mixin", "models.py#Member") in rows
    assert not {row for row in rows if row[0] == "x.members" or row[1] == "mixin_id"}


def test_mixin_hides_a_chain_of_abstract_parents(make_project: MakeProject) -> None:
    """추상 부모가 여러 단계여도 MRO 하나로 읽는다. 앞선 믹스인이 가리고, 가리지 않으면 가까운 추상 부모가 보인다."""
    rows = lineage_rows(
        make_project,
        """
    class Deep(Abstract):
        __abstract__ = True
        id = Column("deep_id", Integer, primary_key=True)


    class Order(Mixin, Deep):
        __tablename__ = "orders"


    class Item(Deep, Mixin):
        __tablename__ = "items"


    def orders():
        return select(Order.id, Order.only_abstract)


    def items():
        return select(Item.id)
        """,
    )
    assert {("x.orders", "mixin_id", "models.py#orders"), ("x.orders", "only_abstract", "models.py#orders")} <= rows
    assert {("y.items", "deep_id", "models.py#Item"), ("y.items", "deep_id", "models.py#items")} <= rows
    assert not {row for row in rows if row[1] == "abstract_id"}
    assert not {row for row in rows if row[0] in {"y.orders", "x.items"}}


def test_mapped_child_keeps_the_parent_resolution(make_project: MakeProject) -> None:
    """매핑된 구체 부모를 물려받는 자식은 부모가 푼 결과(믹스인 우선)를 그대로 쓴다. 조상 본문을 다시 읽지 않는다."""
    rows = lineage_rows(
        make_project,
        """
    class User(Mixin, Abstract):
        __tablename__ = "users"


    class Child(User):
        extra = Column("extra", Integer)


    def children():
        return select(Child.id, Child.extra)
        """,
    )
    assert {("x.users", "mixin_id", "models.py#children"), ("x.users", "extra", "models.py#children")} <= rows
    assert not {row for row in rows if row[1] == "abstract_id" or str(row[0]).startswith("y.")}


def test_inherited_tablename_follows_the_same_order(make_project: MakeProject) -> None:
    """`__tablename__`도 MRO에서 처음 선언한 매핑되지 않은 조상의 값을 쓴다."""
    root = make_project(
        {
            "requirements.txt": "SQLAlchemy==2.0.30\n",
            "models.py": """
                from sqlalchemy import Column, Integer
                from sqlalchemy.orm import DeclarativeBase

                class Base(DeclarativeBase):
                    pass

                class Named(Base):
                    __abstract__ = True
                    __tablename__ = "from_abstract"

                class Table:
                    __tablename__ = "from_mixin"

                class First(Table, Named):
                    id = Column(Integer, primary_key=True)

                class Second(Named, Table):
                    id = Column(Integer, primary_key=True)
            """,
        }
    )
    rows = static_rows(root)
    assert ("from_mixin", "id", "models.py#First") in rows
    assert ("from_abstract", "id", "models.py#Second") in rows
    assert ("from_abstract", "id", "models.py#First") not in rows
    assert ("from_mixin", "id", "models.py#Second") not in rows
