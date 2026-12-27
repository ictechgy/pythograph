"""PR #38 3차 재검토 회귀(H01–H03, M01, M02): 클라이언트 사실을 실제로 실행되는 묶음·인자·선언으로만 정한다.

경유 모듈 속성을 지역 함수로 덮어쓴 호출, 지역 묶음과 가져온 묶음의 후보 합집합, `@staticmethod`·클래스로 부른 메서드의
첫 매개변수, `urlopen(req, data=…)`이 바꾸는 요청 객체, ASCII가 아닌 십진 숫자 서식 번호, 인라인 표의 설명 문자열을
합성 프로젝트로 고정한다. 틀린 정적 사실이 없다는 것과 바뀌지 않은 대조 사례가 그대로 확정된다는 것을 함께 본다.
"""

from __future__ import annotations

import sys

import pytest

from pythograph.routes import versions
from pythograph.routes.client.formats import format_pieces
from pythograph.routes.versions import _toml_declarations, declared_minimum
from pythograph.source.project import Project
from tests.test_review_client_scope import MakeProject, calls, limitations

#: 한 번만 묶인 동사 별칭과, `if False:` 가지에서 한 번 더 묶인 동사 별칭 모듈이다.
SINGLE_ALIAS = "from requests import get as go\n"
DOUBLE_ALIAS = "from requests import get as go\n\nif False:\n    from requests import post as go\n"

#: 호출 전에 경유 모듈 속성을 HTTP 함수가 아닌 지역 함수로 덮어쓰는 모듈이다.
OVERWRITE = """
    import helper

    def local(url):
        return url

    helper.go = local
"""

# ------------------------------------------------------------------ H01


@pytest.mark.parametrize(
    ("helper", "caller", "other"),
    [
        (DOUBLE_ALIAS, OVERWRITE + '\n    def call():\n        return helper.go("https://api.test/ghost")\n', None),
        (
            DOUBLE_ALIAS,
            'from helper import go\n\ndef call():\n    return go("https://api.test/ghost")\n',
            OVERWRITE,
        ),
        (SINGLE_ALIAS, OVERWRITE + '\n    def call():\n        return helper.go("https://api.test/ghost")\n', None),
    ],
    ids=["same-module", "other-module", "single-binding"],
)
def test_overwritten_module_attribute_is_not_an_http_call(
    make_project: MakeProject, helper: str, caller: str, other: str | None
) -> None:
    """`helper.go = local`로 덮어쓴 이름의 호출은 HTTP 요청이 아니다(동사를 모르는 요청으로도 내지 않는다)."""
    files = {"helper.py": helper, "m.py": caller}
    if other is not None:
        files["other.py"] = other
    root = make_project(files)
    assert "call" not in calls(root)
    if helper == DOUBLE_ALIAS:
        # 여러 번 묶인 이름이라 HTTP 함수일 수도 있었다는 공백을 남긴다.
        assert "route-call-coverage:" in limitations(root)


@pytest.mark.parametrize(
    ("helper", "second"),
    [(SINGLE_ALIAS, "post"), (DOUBLE_ALIAS, "put"), (DOUBLE_ALIAS, "post")],
    ids=["import-and-local", "three-verbs", "same-verb-pair"],
)
def test_local_rebinding_joins_the_imported_candidates(make_project: MakeProject, helper: str, second: str) -> None:
    """가져온 이름을 같은 모듈에서 다시 묶으면 두 쪽 후보를 모두 본다(한 동사로 줄이지 않는다).

    `from helper import go`의 후보(`get`, 또는 `get`·`post`)와 지역 `if False:` 가지의 후보를 합친다. 지역 가지가
    `post`이고 가져온 쪽이 `get`·`post`일 때 겹치는 `post` 하나로 줄여 정적 POST를 내면 실제 GET을 놓친다.
    """
    root = make_project(
        {
            "helper.py": helper,
            "m.py": f"""
                from helper import go

                if False:
                    from requests import {second} as go

                def call():
                    return go("https://api.test/both")
            """,
        }
    )
    assert calls(root)["call"] == [(None, "/both", "root", "api.test")]


def test_untouched_aliases_keep_their_verbs(make_project: MakeProject) -> None:
    """덮어쓰지 않은 별칭은 그대로다: 한 번 묶인 것은 그 동사, 두 번 묶인 것은 동사를 모르는 요청이다."""
    root = make_project(
        {
            "single.py": SINGLE_ALIAS,
            "double.py": DOUBLE_ALIAS,
            "m.py": """
                import double
                import single

                def one():
                    return single.go("https://api.test/one")

                def two():
                    return double.go("https://api.test/two")
            """,
        }
    )
    summary = calls(root)
    assert summary["one"] == [("GET", "/one", "root", "api.test")]
    assert summary["two"] == [(None, "/two", "root", "api.test")]


# ------------------------------------------------------------------ H02

#: 재수출한 기준 URL과, 그 모듈 속성을 읽어 요청하는 함수다.
REEXPORT = {"cfg2.py": 'BASE = "https://old.test/old"\n', "helper.py": "from cfg2 import BASE\n"}

SENDER = """
    import requests

    import helper
    {setup}

    def send():
        return requests.get(helper.BASE)
"""


def reexport_calls(make_project: MakeProject, setup: str) -> list[tuple[object, ...]]:
    """`SENDER`에 준비 코드를 넣은 프로젝트에서 `send`의 클라이언트 사실을 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        setup: `SENDER`와 같은 들여쓰기로 적은 준비 코드.

    Returns:
        (method, channel 또는 None, 앵커, authority) 목록.
    """
    return calls(make_project({**REEXPORT, "m.py": SENDER.format(setup=setup)}))["send"]


@pytest.mark.parametrize(
    "setup",
    [
        """
    class Setup:
        @staticmethod
        def change(cfg):
            cfg.BASE = "https://new.test/new"

    Setup.change(helper)
        """,
        """
    class Setup:
        def change(cfg):
            cfg.BASE = "https://new.test/new"

    Setup.change(helper)
        """,
        """
    class Setup:
        @classmethod
        def change(cls, cfg):
            cfg.BASE = "https://new.test/new"

    Setup.change(helper)
        """,
        """
    sm = staticmethod

    class Setup:
        @sm
        def change(cfg):
            cfg.BASE = "https://new.test/new"

    Setup.change(helper)
        """,
        """
    class Setup:
        @staticmethod
        def change(cfg):
            setattr(cfg, "BASE", "https://new.test/new")

    Setup.change(helper)
        """,
    ],
    ids=["staticmethod", "plain-method-on-class", "classmethod-second", "aliased-staticmethod", "setattr"],
)
def test_first_parameter_that_receives_a_module_is_a_write(make_project: MakeProject, setup: str) -> None:
    """`@staticmethod`의 첫 매개변수와 클래스로 부른 메서드의 첫 인자는 넘긴 객체다(`self`가 아니다).

    `Setup.change(helper)`는 `helper.BASE`를 바꾼다. 첫 매개변수의 쓰기를 인스턴스 속성으로 넘기면 예전 주소
    `/old`가 정적 사실로 남는다.
    """
    found = reexport_calls(make_project, setup)
    assert found and all(channel is None for _, channel, _, _ in found)
    assert all(authority is None for _, _, _, authority in found)


def test_instance_attribute_write_does_not_touch_the_module(make_project: MakeProject) -> None:
    """인스턴스로 부른 메서드의 `self.BASE = …`는 인스턴스 속성이라 모듈의 `BASE`는 그대로 확정한다."""
    setup = """
    class Setup:
        def change(self):
            self.BASE = "https://new.test/new"

    Setup().change()
    """
    assert reexport_calls(make_project, setup) == [("GET", "/old", "root", "old.test")]


# ------------------------------------------------------------------ H03


def request_calls(make_project: MakeProject, body: str) -> tuple[list[tuple[object, ...]], str]:
    """`send` 함수 본문 하나로 만든 프로젝트의 클라이언트 사실과 한계를 돌려준다.

    Args:
        make_project: 합성 프로젝트 픽스처.
        body: `send` 본문(함수 안 들여쓰기 없이 한 줄에 한 문장).

    Returns:
        (`send`의 사실 목록, 한계 문장을 이은 문자열).
    """
    lines = "".join(f"    {line}\n" for line in body.strip().splitlines())
    source = "from urllib.request import Request, build_opener, urlopen\n\n\ndef send():\n" + lines
    root = make_project({"m.py": source})
    return calls(root).get("send", []), limitations(root)


def test_urlopen_data_changes_the_request_for_later_sends(make_project: MakeProject) -> None:
    """`urlopen(req, data=b"X")`는 `req.data`를 바꾸므로 같은 객체의 다음 `urlopen(req)`는 GET이 아니다."""
    found, text = request_calls(
        make_project,
        """
req = Request("https://api.test/probe")
urlopen(req, data=b"X")
urlopen(req)
        """,
    )
    # 첫 요청은 POST다. 두 번째는 실제로 POST인데, 정적 GET으로 내지 않고 동사를 모르는 요청으로 낸다.
    assert found == [("POST", "/probe", "root", "api.test"), (None, "/probe", "root", "api.test")]
    assert "urllib.request.Request object that is changed" in text


def test_opener_data_changes_the_request_for_later_sends(make_project: MakeProject) -> None:
    """`opener.open(req, data=…)`도 요청 객체를 바꾼다."""
    found, _ = request_calls(
        make_project,
        """
req = Request("https://api.test/opener")
build_opener().open(req, data=b"X")
urlopen(req)
        """,
    )
    assert ("GET", "/opener", "root", "api.test") not in found
    assert (None, "/opener", "root", "api.test") in found


def test_unknown_send_arguments_withhold_the_method(make_project: MakeProject) -> None:
    """`urlopen(req, **options)`는 `data`를 넘겼는지 모르므로 어느 요청도 GET으로 확정하지 않는다."""
    found, _ = request_calls(
        make_project,
        """
req = Request("https://api.test/kwargs")
options = {}
urlopen(req, **options)
urlopen(req)
        """,
    )
    assert found == [(None, "/kwargs", "root", "api.test")] * 2


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ('req = Request("https://api.test/plain")\nurlopen(req)\nurlopen(req)', ["GET", "GET"]),
        ('req = Request("https://api.test/plain")\nurlopen(req, data=None)\nurlopen(req)', ["GET", "GET"]),
        ('req = Request("https://api.test/plain", method="PUT")\nurlopen(req, data=b"X")\nurlopen(req)', ["PUT"] * 2),
        ('req = Request("https://api.test/plain")\nurlopen(req, b"X")', ["POST"]),
    ],
    ids=["no-data", "data-none", "explicit-method", "single-post"],
)
def test_requests_that_keep_their_data_stay_static(make_project: MakeProject, body: str, expected: list[str]) -> None:
    """`data`를 넘기지 않았거나(`None` 포함) 동사를 명시했으면 요청의 동사는 그대로 확정한다."""
    found, text = request_calls(make_project, body)
    assert found == [(method, "/plain", "root", "api.test") for method in expected]
    assert "urllib.request.Request object that is changed" not in text


# ------------------------------------------------------------------ M01


@pytest.mark.parametrize(
    "template",
    ["/{:{\u0660.real}}", "/{:{\u0660}}", "/{:{1\u0660}}", "/{\u0660}", "/{\u0663}/x", "/{\u0660}/{}"],
    ids=["nested-attribute", "nested-plain", "nested-mixed-digits", "top-level", "top-level-three", "with-automatic"],
)
def test_non_ascii_decimal_field_numbers_are_withheld(template: str) -> None:
    """ASCII가 아닌 십진 숫자도 CPython에서는 인자 번호다(`"{:{٠.real}}".format("abc")`는 번호 섞임 `ValueError`).

    키워드 이름이나 자동 번호로 읽으면 실행하면 실패하거나 다른 인자를 쓰는 템플릿을 정적 경로로 낸다.
    """
    assert format_pieces(template) is None


def test_ascii_numbering_and_keywords_still_resolve() -> None:
    """ASCII 번호·자동 번호·키워드 이름(십진 숫자가 아닌 `²`, 한글 이름 포함)은 그대로 읽는다."""
    for template in ("/{}/x", "/{0}/{0}", "/{:{}}", "/{0:{1}}", "/{name}", "/{\u00b2}", "/{:{\ub108\ube44}}"):
        assert format_pieces(template) is not None, template


def test_non_ascii_decimal_format_call_is_dynamic(make_project: MakeProject) -> None:
    """`"…/{:{٠.real}}".format("abc")` 호출은 정적 `/{}`가 아니라 dynamic이다. 보통 서식 호출은 그대로 확정한다."""
    root = make_project(
        {
            "m.py": """
                import requests

                def odd():
                    return requests.get("https://api.test/{:{\u0660.real}}".format("abc"))

                def plain():
                    return requests.get("https://api.test/{}/x".format("abc"))
            """,
        }
    )
    summary = calls(root)
    assert [channel for _, channel, _, _ in summary["odd"]] == [None]
    assert summary["plain"] == [("GET", "/abc/x", "root", "api.test")]


# ------------------------------------------------------------------ M02

#: aiohttp 세션의 기준 URL에 상대 경로를 잇는 합성 클라이언트다(3.12 이상에서만 `/v1/items`로 증명된다).
AIOHTTP_CLIENT = """
    import aiohttp

    async def run():
        async with aiohttp.ClientSession(base_url="https://a.test/v1/") as session:
            return await session.get("items")
"""

#: 인라인 표 값 → `project` 키 아래에서 선언으로 읽어야 하는 요구 문자열·패키지 이름이다.
INLINE_TABLES = [
    ('{name="demo",version="1.0",description="TODO aiohttp>=3.12",dependencies=["requests"]}', ["requests"]),
    ('{ name = "demo", dependencies = ["aiohttp>=3.12", "requests"] }', ["aiohttp>=3.12", "requests"]),
    ('{dependencies = [\n  "aiohttp>=3.12",\n], keywords = ["flask>=9"]}', ["aiohttp>=3.12"]),
    (
        '{optional-dependencies = {dev = ["pytest>=8"], web = ["aiohttp>=3.13"]}, description = \'aiohttp>=1\'}',
        ["pytest>=8", "aiohttp>=3.13"],
    ),
    ('{optional-dependencies.dev = ["pytest>=8"]}', ["pytest>=8"]),
    ("{version = 1, released = 1979-05-27T07:32:00Z, flag = true, dependencies = []}", []),
    ('{dependencies = ["a\\u00e9>=1"], "quoted.key" = 1}', ["a\u00e9>=1"]),
    ('{description = """x""", dependencies = ["a>=1"]}', ["a>=1"]),
    ("{}", []),
    # 키 줄에서 잘라 낸 값은 등호 뒤 공백으로 시작하고 줄 끝 공백으로 끝난다.
    (' { dependencies = [ "a>=1" ] }  ', ["a>=1"]),
    ("\t{dependencies=['b>=2']}", ["b>=2"]),
    # 읽지 못하는 값(같은 키 두 번, 닫히지 않은 배열, 인라인 표의 마지막 쉼표)은 실패다.
    ('{dependencies = ["a>=1"], dependencies = ["b>=2"]}', None),
    ('{dependencies = ["a>=1"', None),
    ('{dependencies = ["a>=1"],}', None),
]


def declared(value: object) -> list[str] | None:
    """읽은 인라인 표 값에서 `project` 아래 선언을 모은다.

    Args:
        value: `_parse_inline`·`_InlineReader.parse`의 결과.

    Returns:
        선언 목록, 값을 읽지 못했으면 None.
    """
    if not isinstance(value, dict):
        return None
    found: list[str] = []
    versions._collect_declared(("project",), value, found, 0)
    return found


@pytest.mark.parametrize(("text", "expected"), INLINE_TABLES, ids=[str(index) for index in range(len(INLINE_TABLES))])
def test_inline_tables_keep_only_dependency_values(text: str, expected: list[str] | None) -> None:
    """인라인 표는 값을 TOML로 읽어 의존성 키의 값만 선언으로 남긴다(3.10용 읽개와 `tomllib`이 같은 답을 낸다)."""
    assert declared(versions._InlineReader(text).parse()) == expected
    assert declared(versions._parse_inline(text)) == expected


@pytest.mark.skipif(sys.version_info < (3, 11), reason="tomllib은 3.11에 들어왔다")
def test_inline_reader_agrees_with_tomllib_on_poetry_tables() -> None:
    """도구 표의 패키지 이름 → 버전 모양은 이름만 남긴다(하한 없는 선언). 두 읽개가 같은 답을 낸다."""
    text = '{poetry = {dependencies = {aiohttp = "^3.12", requests = {version = "^2", extras = ["s"]}}, x = "y>=9"}}'
    for value in (versions._InlineReader(text).parse(), versions._parse_inline(text)):
        found: list[str] = []
        versions._collect_declared(("tool",), value, found, 0)
        assert found == ["aiohttp", "requests"]


def test_inline_table_description_is_not_a_declaration() -> None:
    """`project = {description = "TODO aiohttp>=3.12", dependencies = ["requests"]}`는 aiohttp를 선언하지 않는다."""
    text = 'project = {name="demo",version="1.0",description="TODO aiohttp>=3.12",dependencies=["requests"]}\n'
    assert _toml_declarations(text) == '"requests"\n'


def test_inline_table_spanning_lines_keeps_the_line_count() -> None:
    """인라인 표 안의 여러 줄 배열도 값 전체를 읽고, 남긴 글은 시작 줄에 쓴다(줄 수는 그대로다)."""
    text = (
        'project = {description = "aiohttp>=9", dependencies = [\n'
        '  "aiohttp>=3.12",  # 주석\n'
        '], keywords = ["flask>=9"]}\n'
        "[project.urls]\n"
        'home = "aiohttp>=3"\n'
    )
    assert _toml_declarations(text) == '"aiohttp>=3.12"\n\n\n\n\n'


def test_unreadable_inline_table_proves_no_version() -> None:
    """닫히지 않은 인라인 표는 버전 지정자를 모두 지운다. 안의 패키지는 하한 없는 선언으로 남는다."""
    kept = _toml_declarations('project = {description = "x", dependencies = [\n  "aiohttp>=3.12",\n')
    assert "3.12" not in kept and "aiohttp" in kept
    assert kept.count("\n") == 2


@pytest.mark.parametrize(
    ("manifest", "expected"),
    [
        ('project = {name="demo",description="TODO aiohttp>=3.12",dependencies=["requests"]}\n', None),
        ('project = {name="demo",description="TODO",dependencies=["aiohttp>=3.12"]}\n', (3, 12)),
        ('project = {name="demo",dependencies=[\n  "aiohttp>=3.12",\n], keywords=["x"]}\n', (3, 12)),
        ('project = {name="demo",dependencies=["aiohttp"], description="aiohttp>=3.12"}\n', None),
        ('project = {dependencies=["aiohttp>=3.12"], optional-dependencies={old=["aiohttp>=3.0"]}}\n', (3, 0)),
        ('[tool]\npoetry = {dependencies = {aiohttp = "^3.12"}, description = "aiohttp>=3.13"}\n', None),
        ('[project]\nname = "demo"\ndependencies = ["aiohttp>=3.12"]\n', (3, 12)),
    ],
    ids=["description-only", "inline-list", "multiline-array", "unconstrained", "lowest-bound", "poetry", "table"],
)
def test_declared_minimum_reads_inline_tables_by_key(
    make_project: MakeProject, manifest: str, expected: tuple[int, int] | None
) -> None:
    """최소 버전은 인라인 표의 의존성 값에서만 읽는다. 설명·키워드 문자열은 증거가 아니다."""
    root = make_project({"pyproject.toml": manifest, "app.py": "x = 1\n"})
    assert declared_minimum(Project.open(root), "aiohttp") == expected


def test_inline_description_does_not_prove_aiohttp_base_url_joining(make_project: MakeProject) -> None:
    """설명 문자열의 `aiohttp>=3.12`로는 `base_url` 결합 규칙을 증명하지 못한다(정적 `/v1/items`를 내지 않는다)."""
    described = 'project = {name="demo",version="1.0",description="TODO aiohttp>=3.12",dependencies=["requests"]}\n'
    root = make_project({"pyproject.toml": described, "app.py": AIOHTTP_CLIENT})
    assert [channel for _, channel, _, _ in calls(root)["run"]] == [None]
    declared_inline = 'project = {name="demo",version="1.0",description="TODO",dependencies=["aiohttp>=3.12"]}\n'
    root = make_project({"pyproject.toml": declared_inline, "app.py": AIOHTTP_CLIENT})
    assert calls(root)["run"] == [("GET", "/v1/items", "root", "a.test")]
