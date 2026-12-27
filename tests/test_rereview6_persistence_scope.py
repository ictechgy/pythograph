"""PR #38 6차 재검토 회귀(H08, H09a, H09b): 클래스 본문은 위에서 아래로 실행된다.

조건 블록·패턴 캡처가 묶은 이름도 그 뒤의 첫 단계 대입이 덮어쓰면 값이 하나다. Django `Meta.proxy`·`Meta.abstract`를
끝까지 읽지 못하면 소유 테이블을 지어내지 않는다. SQLAlchemy 클래스 본문의 이름은 그 문장보다 앞에서 묶었을 때만
모듈 이름을 가리고, 관계 인자는 그때까지의 클래스 이름공간에서 먼저 읽힌다. 잘못된 정적 사실의 부재와 올바른 사실의
존재를 함께 고정한다.
"""

from __future__ import annotations

import pytest

from tests.conftest import relation_rows, schema_document
from tests.test_rereview5_persistence_scope import captured_relations
from tests.test_review_persistence_scope import DJANGO, MakeProject, static_rows

# ------------------------------------------------------------------ H08: 순서대로 읽는 Meta와 클래스 이름

#: `real_users` 테이블의 구체 모델과, `{meta}`를 Meta 본문으로 가진 자식 모델이다.
PROXY = """
from django.db import models

cfg = {{}}


class User(models.Model):
    name = models.CharField(max_length=10)

    class Meta:
        app_label = "shop"
        db_table = "real_users"


class Customer(User):
    class Meta:
        app_label = "shop"
{meta}


def query():
    return Customer.objects.all()
"""

#: `{meta}`를 Meta 본문으로 가진 부모 모델과 그 자식이다.
ABSTRACT = """
from django.db import models

cfg = {{}}


class Base(models.Model):
    name = models.CharField(max_length=10)

    class Meta:
        app_label = "shop"
{meta}


class Item(Base):
    class Meta:
        app_label = "shop"


def query():
    return Item.objects.filter(name="x")
"""


def django_rows(make_project: MakeProject, template: str, meta: str) -> tuple[set[tuple[object, object]], list[str]]:
    """Meta 본문을 채운 Django 프로젝트의 정적 (관계, 컬럼) 사실과 dynamic 한계를 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        template: `PROXY` 또는 `ABSTRACT`.
        meta: Meta 본문(들여쓰기 없이 적는다. 비면 `pass`).

    Returns:
        (정적 (channel, method) 집합, `dynamic-relation-names:` 한계 문장 목록).
    """
    lines = "\n".join(f"        {line}" for line in (meta or "pass").splitlines())
    root = make_project({**DJANGO, "shop/models.py": template.format(meta=lines)})
    document = schema_document(root)
    found = document["limitations"]
    assert isinstance(found, list)
    static = {(channel, method) for channel, method, dynamic, _ in relation_rows(document) if not dynamic}
    return static, [str(item) for item in found if str(item).startswith("dynamic-relation-names:")]


#: `proxy`·`abstract`를 값이 정해진 사전에서 캡처하는 `match` 문이다(분석기는 무엇이 캡처되는지 따라가지 않는다).
CAPTURE = 'match {{"{name}": False}}:\n    case {{"{name}": {name}}}:\n        pass\n'

#: 프록시 `Customer`가 내는 사실이다. 자기 테이블도 부모 연결 컬럼도 없다.
PROXY_ROWS = {("real_users", None), ("real_users", "id"), ("real_users", "name")}


@pytest.mark.parametrize(
    "meta",
    [
        CAPTURE.format(name="proxy") + "proxy = True",
        "if cfg:\n    proxy = False\nproxy = True",
        "proxy = False\nproxy = True",
        "proxy: bool = True",
    ],
    ids=["after-capture", "after-conditional", "after-assignment", "annotated"],
)
def test_later_meta_assignment_overrides_an_earlier_binding(make_project: MakeProject, meta: str) -> None:
    """Meta 본문 첫 단계의 마지막 대입이 옵션 값이다. 앞선 패턴 캡처·조건 블록은 덮어쓰인다.

    `match {"proxy": False}: case {"proxy": proxy}: pass` 뒤의 `proxy = True`는 프록시다. 캡처 때문에 옵션을 모르는
    값으로 남기고 그것을 거짓으로 치면 없는 테이블 `shop_customer`와 `shop_customer.user_ptr_id`가 나온다.
    """
    static, texts = django_rows(make_project, PROXY, meta)
    assert static == PROXY_ROWS
    assert texts == []


@pytest.mark.parametrize(
    "meta",
    [
        'match cfg:\n    case {"proxy": proxy}:\n        pass',
        "if cfg:\n    proxy = True",
        "proxy = True\nif cfg:\n    proxy = False",
        "proxy, managed = True, True",
        "proxy = True\ndel proxy",
        "def proxy(): ...",
        "flag = (proxy := True)",
        "def helper(value=(proxy := True)): ...",
    ],
    ids=[
        "capture",
        "conditional",
        "conditional-after-assignment",
        "unpacking",
        "deleted",
        "function",
        "walrus",
        "walrus-in-a-default",
    ],
)
def test_unresolved_proxy_does_not_invent_a_table(make_project: MakeProject, meta: str) -> None:
    """`Meta.proxy`를 끝까지 읽지 못하면 자기 테이블과 부모 연결 컬럼을 확정하지 않는다.

    프록시면 테이블은 부모의 `real_users`뿐이고 아니면 `shop_customer`가 생긴다. 어느 쪽이든 쓰는 부모 테이블만
    정적으로 내고 자기 테이블은 이름을 모르는 사용(dynamic)으로 둔다.
    """
    static, texts = django_rows(make_project, PROXY, meta)
    assert static == PROXY_ROWS
    assert any("Meta.abstract or Meta.proxy" in text for text in texts)


@pytest.mark.parametrize("meta", ["", CAPTURE.format(name="proxy") + "proxy = False"], ids=["unset", "false"])
def test_multi_table_child_keeps_its_own_table(make_project: MakeProject, meta: str) -> None:
    """프록시가 아닌 자식은 자기 테이블과 부모 연결 컬럼을 가진다(대조 사례)."""
    static, texts = django_rows(make_project, PROXY, meta)
    assert static == PROXY_ROWS | {("shop_customer", None), ("shop_customer", "user_ptr_id")}
    assert texts == []


def test_later_abstract_assignment_overrides_a_capture(make_project: MakeProject) -> None:
    """캡처 뒤의 `abstract = True`는 추상 부모다. 부모 테이블은 없고 필드는 자식 테이블의 컬럼이다."""
    static, texts = django_rows(make_project, ABSTRACT, CAPTURE.format(name="abstract") + "abstract = True")
    assert static == {("shop_item", None), ("shop_item", "id"), ("shop_item", "name")}
    assert texts == []


@pytest.mark.parametrize(
    "meta",
    ['match cfg:\n    case {"abstract": abstract}:\n        pass', "if cfg:\n    abstract = True"],
    ids=["capture", "conditional"],
)
def test_unresolved_abstract_does_not_invent_tables(make_project: MakeProject, meta: str) -> None:
    """부모가 추상인지 모르면 부모 테이블도, 자식의 부모 연결 컬럼도, 복사한 컬럼도 확정하지 않는다.

    추상이면 `shop_base`가 없고 `shop_item.name`이 있다. 구체면 `shop_base.name`과 `shop_item.base_ptr_id`가 있다.
    """
    static, texts = django_rows(make_project, ABSTRACT, meta)
    assert static == set()
    assert any("Meta.abstract or Meta.proxy" in text for text in texts)


def test_concrete_parent_keeps_both_tables(make_project: MakeProject) -> None:
    """`abstract`를 두지 않은 부모는 구체 모델이다(대조 사례)."""
    static, texts = django_rows(make_project, ABSTRACT, "")
    assert {("shop_base", "name"), ("shop_item", None), ("shop_item", "base_ptr_id")} <= static
    assert texts == []


def test_later_meta_class_overrides_a_conditional_one(make_project: MakeProject) -> None:
    """조건 블록의 `class Meta` 뒤에 첫 단계의 `class Meta`가 다시 오면 그것이 남는다."""
    source = """
        import os
        from django.db import models

        class D(models.Model):
            if os.environ.get("A"):
                class Meta:
                    db_table = "d_old"

            class Meta:
                db_table = "d_new"

        class E(models.Model):
            class Meta:
                db_table = "e_old"

            if os.environ.get("A"):
                class Meta:
                    db_table = "e_new"

        def use():
            return D.objects.count(), E.objects.count()
    """
    root = make_project({**DJANGO, "shop/models.py": source})
    assert {channel for channel, _, _ in static_rows(root)} == {"d_new"}


#: 클래스 본문에서 `sql`을 `config`의 값으로 캡처하는 문장이다.
SQL_CAPTURE = 'match config:\n    case {"sql": sql}:\n        pass\n'
LIVE = "sql = 'select * from live'\n"
READ = "rows = cur.execute(sql).fetchall()"


@pytest.mark.parametrize(
    "body",
    [
        SQL_CAPTURE + LIVE + READ,
        "if cur:\n    sql = 'select * from other'\n" + LIVE + READ,
        "sql = 'select * from other'\n" + LIVE + READ,
        "sql = 'select * from other'\ndel sql\n" + LIVE + READ,
        "for sql in config:\n    pass\n" + LIVE + READ,
    ],
    ids=["after-capture", "after-conditional", "after-assignment", "after-del", "after-loop"],
)
def test_last_class_assignment_overrides_earlier_bindings(make_project: MakeProject, body: str) -> None:
    """클래스 본문 첫 단계의 대입이 마지막 묶음이고 읽기가 모두 그 뒤면 그 값을 읽는다."""
    relations, unresolved = captured_relations(make_project, body)
    assert relations == {"live"}
    assert unresolved == 0


@pytest.mark.parametrize(
    "body",
    [
        SQL_CAPTURE + READ + "\n" + LIVE,
        LIVE + SQL_CAPTURE + READ,
        SQL_CAPTURE + "sql = sql or 'select * from live'\n" + READ,
        SQL_CAPTURE + LIVE + "if cur:\n    del sql\n" + READ,
        SQL_CAPTURE + "sql, other = 'select * from live', 1\n" + READ,
    ],
    ids=["read-before", "capture-after", "reads-itself", "conditional-del-after", "unpacking"],
)
def test_class_name_without_a_dominating_assignment_is_unresolved(make_project: MakeProject, body: str) -> None:
    """마지막 대입보다 앞이나 그 우변에서 읽거나, 그 뒤에 다시 묶거나 지울 수 있으면 값을 확정하지 않는다."""
    relations, unresolved = captured_relations(make_project, body)
    assert relations == set()
    assert unresolved == 1


#: `{body}`를 본문 앞쪽에 둔 SQLAlchemy 모델이다.
TABLENAME = """
from sqlalchemy import Column, Integer, select
from sqlalchemy.orm import declarative_base

Base = declarative_base()
cfg = {{}}


class User(Base):
{body}
    id = Column(Integer, primary_key=True)


def query():
    return select(User)
"""

NAME_CAPTURE = '    match cfg:\n        case {"t": __tablename__}:\n            pass\n'


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (NAME_CAPTURE + '    __tablename__ = "users"', {"users"}),
        ('    if cfg:\n        __tablename__ = "other"\n    __tablename__ = "users"', {"users"}),
        ('    __tablename__ = "users"\n' + NAME_CAPTURE.rstrip("\n"), set()),
        ('    __tablename__ = "users"\n    flag = (__tablename__ := cfg.get("t"))', set()),
    ],
    ids=["after-capture", "after-conditional", "capture-after", "walrus-after"],
)
def test_last_tablename_assignment_names_the_table(make_project: MakeProject, body: str, expected: set[str]) -> None:
    """`__tablename__`도 마지막 첫 단계 대입이 값이다. 그 뒤에 조건 블록·캡처가 건드리면 이름을 모른다."""
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "models.py": TABLENAME.format(body=body)})
    assert {channel for channel, _, _ in static_rows(root)} == expected


# ------------------------------------------------------------------ H09a: 문장 순서로 보는 가림

#: Flask-SQLAlchemy 기반의 부모와, `{body}`를 본문으로 가진 자식이다(테이블 이름은 자동이다).
JOINED = """
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Column, Integer, select

db = SQLAlchemy()


class Person(db.Model):
    id = db.Column(db.Integer, primary_key=True)


class Admin(Person):
{body}


def query():
    return select(Admin.level)
"""

#: 자식의 기본 키다. 부모 키를 참조하므로 자식은 자기 테이블 `admin`을 가진다(조인 상속).
OWN_KEY = '    id = db.Column(db.Integer, db.ForeignKey("person.id"), primary_key=True)\n'


def admin_rows(make_project: MakeProject, body: str) -> set[tuple[object, object]]:
    """`Admin` 본문을 채운 프로젝트에서 `query`와 `Admin`이 내는 정적 (관계, 컬럼) 사실을 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: `Admin` 본문(4칸 들여쓰기).

    Returns:
        (channel, method) 집합(`Person`이 낸 사실 제외).
    """
    files = {"requirements.txt": "Flask-SQLAlchemy==3.1.1\nSQLAlchemy==2.0.30\n", "models.py": JOINED.format(body=body)}
    root = make_project(files)
    return {(channel, method) for channel, method, usr in static_rows(root) if not str(usr).endswith("#Person")}


@pytest.mark.parametrize(
    ("tail", "column"),
    [
        ("    db = Column(Integer)", "db"),
        ("    Column = None", None),
        ("    def Column(*args): ...", None),
        ("    extra = Column(Integer)", "extra"),
    ],
    ids=["later-db", "later-column", "later-function", "unrelated"],
)
def test_later_class_binding_does_not_shadow_an_earlier_column(
    make_project: MakeProject, tail: str, column: str | None
) -> None:
    """클래스 본문이 나중에 묶는 이름은 앞 문장의 `db.Column(…)`·`Column(…)`을 가리지 않는다.

    `id = db.Column(…, primary_key=True)` 두 줄 아래의 `db = Column(Integer)`는 앞의 기본 키를 지우지 않는다. 클래스
    전체로 가림을 판정하면 기본 키를 잃어 단일 테이블 상속으로 읽고 `person.level`·`person.db`를 낸다. 실제 자식
    테이블은 `admin`이다.
    """
    found = admin_rows(make_project, OWN_KEY + "    level = Column(Integer)\n" + tail)
    expected = {("admin", None), ("admin", "id"), ("admin", "level"), ("person", None), ("person", "id")}
    assert found == expected | ({("admin", column)} if column else set())


@pytest.mark.parametrize(
    "body",
    [
        "    def Column(*args, **kwargs):\n        return db.Column(db.Integer, primary_key=True)\n\n"
        "    id = Column(Integer)\n    level = db.Column(db.Integer)",
        "    db = db\n" + OWN_KEY + "    level = Column(Integer)",
        "    for Column in [db.Column]:\n        pass\n    id = Column(Integer, primary_key=True)\n"
        "    level = db.Column(db.Integer)",
        "    flag = (Column := db.Column)\n    id = Column(Integer, primary_key=True)\n"
        "    level = db.Column(db.Integer)",
    ],
    ids=["earlier-function", "earlier-db", "earlier-loop-variable", "earlier-walrus"],
)
def test_earlier_class_binding_leaves_the_table_owner_unknown(make_project: MakeProject, body: str) -> None:
    """앞서 다시 묶은 이름으로 만든 속성이 기본 키일 수 있으면 자기 테이블인지 부모 테이블인지 확정하지 않는다.

    기본 키가 있으면 `admin.level`이고 없으면 `person.level`이다. 어느 쪽도 정적으로 내지 않는다.
    """
    found = admin_rows(make_project, body)
    assert not {("person", "level"), ("admin", "level"), ("admin", None)} & found


def test_child_without_a_key_shares_the_parent_table(make_project: MakeProject) -> None:
    """기본 키를 두지 않은 자식은 부모 테이블을 쓴다(단일 테이블 상속, 대조 사례)."""
    found = admin_rows(make_project, "    level = db.Column(db.Integer)")
    assert found == {("person", None), ("person", "id"), ("person", "level")}


#: 모듈 수준 `{extra}` 문장과 `{note}`를 본문으로 가진 `users` 모델이다.
REBOUND = """
from typing import cast

from sqlalchemy import Column, Integer, select
from sqlalchemy.orm import declarative_base, deferred
{extra}
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
{note}


def query():
    return select(User.note)
"""

REPLACEMENT = 'lambda *args: Column("actual_note", Integer)'


@pytest.mark.parametrize(
    ("extra", "note"),
    [
        (f"if True:\n    deferred = {REPLACEMENT}\n", "note = deferred(note)"),
        (f"for cast in [{REPLACEMENT}]:\n    pass\n", "note = cast(int, note)"),
        (f"deferred = {REPLACEMENT}\n", "note = deferred(note)"),
        (f"def swap():\n    global deferred\n    deferred = {REPLACEMENT}\n\n\nswap()\n", "note = deferred(note)"),
    ],
    ids=["conditional-assignment", "loop-variable", "assignment", "global-declaration"],
)
def test_wrapper_rebound_in_the_module_does_not_restore_the_column(
    make_project: MakeProject, extra: str, note: str
) -> None:
    """모듈이 import한 래퍼 이름을 다른 것으로도 묶으면 SQLAlchemy 래퍼라고 믿지 않는다.

    `from sqlalchemy.orm import deferred` 뒤 `if True: deferred = lambda col: Column("actual_note")`면
    `note = deferred(note)`는 `users.actual_note`다. import로 풀어 벗기면 `users.stale_note`가 나온다.
    """
    body = f'    note = Column("stale_note", Integer)\n    {note}'
    root = make_project(
        {"requirements.txt": "SQLAlchemy==2.0.30\n", "models.py": REBOUND.format(extra=extra, note=body)}
    )
    columns = {method for channel, method, _ in static_rows(root) if channel == "users"}
    assert "stale_note" not in columns
    assert "id" in columns


def test_wrapper_imported_twice_is_still_unwrapped(make_project: MakeProject) -> None:
    """같은 이름을 import로만 거듭 묶으면(`try`/`except ImportError`) 래퍼로 읽는다(대조 사례)."""
    fallback = "from sqlalchemy.orm.properties import deferred"
    extra = f"try:\n    from sqlalchemy.orm import deferred\nexcept ImportError:\n    {fallback}\n"
    body = '    note = Column("own_note", Integer)\n    note = deferred(note)'
    root = make_project(
        {"requirements.txt": "SQLAlchemy==2.0.30\n", "models.py": REBOUND.format(extra=extra, note=body)}
    )
    assert ("users", "own_note") in {(channel, method) for channel, method, _ in static_rows(root)}


# ------------------------------------------------------------------ H09b: 관계 인자의 평가 범위

#: `users`·`accounts`·`invoices` 모델과 연결 테이블 둘이다. `{body}`가 `Invoice` 본문의 뒤쪽이다.
INVOICE = """
from typing import cast

from sqlalchemy import Column, ForeignKey, Integer, Table, select
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()
links = Table("stale_links", Base.metadata, Column("invoice_id", Integer))
live_links = Table("live_links", Base.metadata, Column("invoice_id", Integer))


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
{body}


def query():
    return select(Invoice).join(Invoice.account)
"""


def invoice_tables(make_project: MakeProject, body: str) -> set[object]:
    """`Invoice` 본문을 채운 프로젝트에서 `query`가 읽는 정적 테이블을 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: `Invoice` 본문의 뒤쪽(들여쓰기 없이 적는다).

    Returns:
        `query` 심볼의 테이블 수준 relation-use channel 집합.
    """
    lines = "\n".join(f"    {line}" for line in body.splitlines())
    root = make_project({"requirements.txt": "SQLAlchemy==2.0.30\n", "models.py": INVOICE.format(body=lines)})
    return {channel for channel, method, usr in static_rows(root) if method is None and str(usr).endswith("#query")}


@pytest.mark.parametrize(
    "body",
    [
        "User = Account\naccount = cast(Account, relationship(User))",
        "User = Account\naccount = relationship(User)",
        "User = Account\naccount = relationship(argument=User)",
        "Target = Account\nUser = Target\nTarget = User\naccount = relationship(User)",
        'User = "Account"\naccount = relationship(User)',
        "User = lambda: Account\naccount = relationship(User)",
    ],
    ids=["cast", "positional", "keyword", "chain", "string", "lambda-value"],
)
def test_relationship_argument_reads_the_class_binding_first(make_project: MakeProject, body: str) -> None:
    """관계 인자는 클래스를 만드는 동안 평가되므로 본문이 앞서 묶은 이름을 먼저 읽는다.

    `Invoice` 본문의 `User = Account` 뒤 `relationship(User)`는 `Account`를 가리킨다(실제 SQL `JOIN accounts`).
    모듈에서만 풀면 `users`가 틀린 사실로 나오고 `accounts`가 빠진다.
    """
    assert invoice_tables(make_project, body) == {"invoices", "accounts"}


@pytest.mark.parametrize(
    "body",
    [
        "User = Account\naccount = relationship(lambda: User)",
        "account = relationship(User)\nUser = Account",
        "account = relationship(User)",
    ],
    ids=["lambda-body", "bound-later", "unbound"],
)
def test_relationship_argument_outside_the_class_binding_reads_the_module(make_project: MakeProject, body: str) -> None:
    """람다 본문은 클래스 이름공간을 보지 않고, 아직 묶지 않은 이름은 모듈 전역을 읽는다. 둘 다 모듈의 `User`다."""
    assert invoice_tables(make_project, body) == {"invoices", "users"}


@pytest.mark.parametrize(
    "body",
    [
        "if id:\n    User = Account\naccount = relationship(User)",
        "User, other = Account, 1\naccount = relationship(User)",
        "class models:\n    User = Account\n\naccount = relationship(models.User)",
        "flag = (User := Account)\naccount = relationship(User)",
    ],
    ids=["conditional", "unpacking", "attribute-of-a-class-name", "walrus"],
)
def test_relationship_argument_with_an_unknown_class_binding_has_no_target(
    make_project: MakeProject, body: str
) -> None:
    """클래스 본문이 값을 모르게 묶은 이름은 모듈의 같은 이름으로 풀지 않는다. 대상 테이블을 내지 않는다."""
    assert invoice_tables(make_project, body) == {"invoices"}


def test_secondary_reads_the_class_binding_first(make_project: MakeProject) -> None:
    """`secondary=links`도 본문이 앞서 묶은 `links = live_links`를 읽는다. 모듈의 `stale_links`가 아니다."""
    rebound = invoice_tables(make_project, "links = live_links\naccount = relationship(Account, secondary=links)")
    assert rebound == {"invoices", "accounts", "live_links"}
    module = invoice_tables(make_project, "account = relationship(Account, secondary=links)\nlinks = live_links")
    assert module == {"invoices", "accounts", "stale_links"}
