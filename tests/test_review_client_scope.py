"""병렬 리뷰(2026-12-26) 회귀: 렉시컬 범위·다시 묶인 이름·객체 변경을 정적 사실로 확정하지 않는다.

클라이언트(`routes --role client`)와 호출 그래프(`graph`)의 규칙을 합성 프로젝트로 고정한다.
"""

from __future__ import annotations

import ast
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from pythograph.routes.client.formats import format_pieces
from pythograph.routes.client.libraries import _annotation_target
from pythograph.routes.versions import _manifest_specs
from pythograph.source.lexical import CLASS, COMPREHENSION, FUNCTION, LAMBDA, LexicalIndex
from tests.conftest import GENERATED_AT, run_cli

#: 합성 프로젝트를 만드는 함수 타입이다.
MakeProject = Callable[[dict[str, str]], Path]


def document(command: list[str], project: Path, *extra: str) -> dict[str, Any]:
    """명령을 실행해 문서를 읽는다.

    Args:
        command: 하위 명령과 고정 인자.
        project: 프로젝트 경로.
        extra: 추가 인자.

    Returns:
        문서.
    """
    code, out, err = run_cli([*command, "--project", str(project), "--generated-at", GENERATED_AT, *extra])
    assert code == 0, err
    result: dict[str, Any] = json.loads(out)
    return result


def calls(project: Path) -> dict[str, list[tuple[Any, ...]]]:
    """클라이언트 사실을 함수 이름 → [(method, channel 또는 None, 앵커, authority)]로 요약한다.

    Args:
        project: 프로젝트 경로.

    Returns:
        요약 사전(값은 정렬한 목록).
    """
    summary: dict[str, list[tuple[Any, ...]]] = {}
    for fact in document(["routes", "--role", "client"], project)["facts"]:
        usr = fact["symbol"]["usr"].split("#", 1)[1]
        channel = None if fact["dynamic"] else fact["channel"]
        summary.setdefault(usr, []).append((fact.get("method"), channel, fact["pathAnchor"], fact.get("authority")))
    return {usr: sorted(items, key=repr) for usr, items in summary.items()}


def limitations(project: Path, *extra: str) -> str:
    """클라이언트 문서의 limitation을 한 문자열로 잇는다.

    Args:
        project: 프로젝트 경로.
        extra: 추가 인자.

    Returns:
        이은 문자열.
    """
    return "\n".join(document(["routes", "--role", "client"], project, *extra)["limitations"])


def direct_edges(project: Path) -> set[tuple[str, str, str]]:
    """호출 그래프의 `direct` 간선을 (from, to, kind)로 모은다.

    Args:
        project: 프로젝트 경로.

    Returns:
        간선 집합.
    """
    edges = document(["graph"], project)["edges"]
    return {
        (edge["from"].split("#", 1)[1], edge["to"].split("#", 1)[1], kind)
        for edge in edges
        if edge["evidence"] == "direct"
        for kind in edge["kinds"]
    }


def test_format_rejects_non_ascii_digits_and_mixed_numbering() -> None:
    """`str.format`은 십진 숫자만 위치 인덱스로 보고 자동·수동 번호를 섞으면 실패한다(`int()` 크래시 방지).

    위 첨자 `²`는 십진 숫자가 아니라 키워드 이름이다. 아랍-인도 숫자 `٣`은 CPython이 인자 번호 3으로 읽으므로
    (`"/{٣}/x".format("a", "b", "c", "d") == "/d/x"`) 키워드 이름으로 풀지 않고 보류한다.
    """
    assert format_pieces("/{²}") is not None
    assert format_pieces("/{٣}/x") is None
    assert format_pieces("/{}/{0}") is None
    assert format_pieces("/{0}/{}") is None
    assert format_pieces("/{0}/{1}") is not None


def test_format_with_superscript_digit_does_not_crash(make_project: MakeProject) -> None:
    """`"{²}".format(...)` 호출이 있어도 분석이 끝난다(전에는 `int("²")`로 내부 오류였다)."""
    root = make_project(
        {
            "app.py": """
                import requests

                def call(v):
                    return requests.get("https://a.example.com/{²}/x".format(**v))

                def mixed(v):
                    return requests.get("https://a.example.com/{}/{0}".format(v))
            """
        }
    )
    summary = calls(root)
    assert summary["call"][0][1] is None
    assert summary["mixed"][0][1] is None


def test_string_annotation_nodes_stay_alive() -> None:
    """문자열 주석을 파싱한 식은 파서가 붙잡아 준 것을 쓴다(임시 식의 `id()` 재사용으로 값이 섞이지 않는다)."""
    kept: dict[str, ast.expr | None] = {}

    def parse(text: str) -> ast.expr | None:
        """원문마다 한 번 파싱해 살려 둔다."""
        if text not in kept:
            kept[text] = ast.parse(text, mode="eval").body
        return kept[text]

    first = _annotation_target(ast.Constant(value="Session"), parse)
    second = _annotation_target(ast.Constant(value="Session"), parse)
    other = _annotation_target(ast.Constant(value="Other"), parse)
    assert first is second and first is kept["Session"]
    assert other is kept["Other"] and other is not first


def test_lambda_and_comprehension_names_are_not_outer_values(make_project: MakeProject) -> None:
    """람다 매개변수·컴프리헨션 변수는 철자가 같은 바깥 상수·클라이언트가 아니다. 첫 반복 대상은 바깥 범위다."""
    root = make_project(
        {
            "app.py": """
                import httpx
                import requests

                URL = "https://a.example.com/module"

                def comp(urls, clients):
                    client = httpx.Client(base_url="https://a.example.com/v1")
                    first = [requests.get(URL) for URL in urls]
                    second = [client.get("/users") for client in clients]
                    return first, second

                def lam():
                    return lambda URL: requests.post(URL)

                def control(urls):
                    return [requests.get(URL) for _ in urls]

                def first_iterable():
                    return [requests.get(u) for u in [URL]]
            """
        }
    )
    summary = calls(root)
    assert summary["comp"] == [("GET", None, "base", None)]
    assert summary["lam"] == [("POST", None, "base", None)]
    assert summary["control"] == [("GET", "/module", "root", "a.example.com")]
    assert summary["first_iterable"] == [("GET", None, "base", None)]


def test_parameter_shadowing_module_alias_and_nonlocal_writes(make_project: MakeProject) -> None:
    """매개변수가 가린 모듈 별칭(`def f(cfg): cfg.BASE`)과 `nonlocal`로 다시 쓰인 지역 이름은 상수가 아니다."""
    root = make_project(
        {
            "cfg.py": 'BASE = "https://api.example.com/v1"\n',
            "app.py": """
                import cfg
                import httpx
                import requests

                def shadowed(cfg):
                    return requests.get(cfg.BASE + "/orders")

                def module_alias():
                    return requests.get(cfg.BASE + "/orders")

                def rebound():
                    base = "https://old.example.com/first"
                    client = httpx.Client(base_url="https://one.example.com/a/")

                    def swap():
                        nonlocal base, client
                        base = "https://new.example.com/second"
                        client = httpx.Client(base_url="https://two.example.com/b/")

                    swap()
                    return requests.get(base), client.get("items")
            """,
        }
    )
    summary = calls(root)
    assert summary["shadowed"] == [("GET", "/orders", "base", None)]
    assert summary["module_alias"] == [("GET", "/v1/orders", "root", "api.example.com")]
    assert ("GET", None, "base", None) in summary["rebound"]
    assert all(authority is None for _, _, _, authority in summary["rebound"])


def test_import_alias_reuse_does_not_pick_one_verb(make_project: MakeProject) -> None:
    """`from requests import get as go` 뒤 `post as go`면 `go(url)`의 동사를 확정하지 않는다."""
    root = make_project(
        {
            "app.py": """
                from requests import get as go

                def first():
                    return go("https://a.example.com/before")

                from requests import post as go

                def second():
                    return go("https://a.example.com/after")
            """,
            "cond.py": """
                import flags

                if flags.NEW:
                    from requests import put as send
                else:
                    from helpers import send

                def call():
                    return send("https://a.example.com/x")
            """,
            "plain.py": """
                import urllib.parse
                import urllib.request

                def call():
                    return urllib.request.urlopen("https://a.example.com/plain")
            """,
        }
    )
    summary = calls(root)
    assert summary["first"] == [(None, "/before", "root", "a.example.com")]
    assert summary["second"] == [(None, "/after", "root", "a.example.com")]
    assert [usr for usr in summary if usr == "call"] == ["call"]
    assert summary["call"] == [("GET", "/plain", "root", "a.example.com")]
    assert "bound to more than one target or reassigned" in limitations(root)


def test_module_client_rebinding_is_not_proven(make_project: MakeProject) -> None:
    """모듈 수준 클라이언트를 `global`이나 조건부 대입으로 다시 묶으면 첫 대입의 base를 쓰지 않는다."""
    root = make_project(
        {
            "app.py": """
                import httpx

                client = httpx.Client(base_url="https://one.example.com/a/")
                stable = httpx.Client(base_url="https://one.example.com/a/")

                def rebind():
                    global client
                    client = httpx.Client(base_url="https://two.example.com/b/")

                def use_client():
                    return client.get("/items")

                def use_stable():
                    return stable.get("items")
            """
        }
    )
    summary = calls(root)
    assert summary["use_stable"] == [("GET", "/a/items", "root", "one.example.com")]
    assert all(authority is None for _, _, _, authority in summary.get("use_client", []))


def test_class_attribute_bindings_invalidate_uniqueness(make_project: MakeProject) -> None:
    """조건부 클래스 속성, `+=`, 튜플 대입, 데이터 클래스 필드, `setattr`은 클래스 본문 상수의 유일성을 깬다."""
    root = make_project(
        {
            "app.py": """
                import os
                from dataclasses import dataclass

                import requests

                class Cond:
                    BASE = "https://prod.example.com/api"
                    if os.environ.get("DEBUG"):
                        BASE = "https://dev.example.com/api"

                    def call(self):
                        return requests.get(self.BASE + "/x")

                class Aug:
                    BASE = "https://prod.example.com/api"
                    BASE += "/v2"

                    def call(self):
                        return requests.get(self.BASE + "/x")

                class Tup:
                    BASE = "https://prod.example.com/api"
                    BASE, OTHER = "https://x.example.com", 1

                    def call(self):
                        return requests.get(self.BASE + "/x")

                @dataclass
                class Data:
                    base: str = "https://prod.example.com/api"
                    method: str = "GET"

                    def call(self):
                        return requests.request(self.method, self.base + "/x")

                class Setter:
                    base = "https://prod.example.com/api"

                    def patch(self, value):
                        setattr(self, "base", value)

                    def call(self):
                        return requests.get(self.base + "/x")

                class Plain:
                    base = "https://prod.example.com/api"

                    def call(self):
                        return requests.get(self.base + "/x")
            """
        }
    )
    summary = calls(root)
    for name in ("Cond", "Aug", "Tup", "Setter"):
        assert summary[f"{name}.call"] == [("GET", "/x", "base", None)], name
    assert summary["Data.call"] == [(None, "/x", "base", None)]
    assert summary["Plain.call"] == [("GET", "/api/x", "root", "prod.example.com")]


def test_overload_stubs_do_not_hide_the_implementation(make_project: MakeProject) -> None:
    """`@overload` 스텁 다음의 구현 본문이 하는 대입(`self.target = a`)을 본다."""
    root = make_project(
        {
            "app.py": """
                from typing import overload

                import requests

                class Api:
                    target = "https://stub.example.com/y"

                    @overload
                    def point(self, a: int) -> None: ...
                    @overload
                    def point(self, a: str) -> None: ...
                    def point(self, a):
                        self.target = a

                    def call(self):
                        return requests.get(self.target)
            """
        }
    )
    assert calls(root)["Api.call"] == [("GET", None, "base", None)]


def test_urllib_request_changes_after_creation(make_project: MakeProject) -> None:
    """`Request`를 만든 뒤의 변경·전달·풀기 인자는 생성 호출의 URL·동사를 확정하지 못하게 한다."""
    root = make_project(
        {
            "app.py": """
                import urllib.request

                def method_changed():
                    req = urllib.request.Request("https://u.example.com/a")
                    req.method = "DELETE"
                    return urllib.request.urlopen(req)

                def data_changed(body):
                    req = urllib.request.Request("https://u.example.com/a2")
                    req.data = body
                    return urllib.request.urlopen(req)

                def getter_changed():
                    req = urllib.request.Request("https://u.example.com/a3")
                    req.get_method = lambda: "PUT"
                    return urllib.request.urlopen(req)

                def url_changed():
                    req = urllib.request.Request("https://u.example.com/b")
                    req.full_url = "https://other.example.com/zzz"
                    return urllib.request.urlopen(req)

                def helper(r):
                    r.method = "PUT"

                def escaped():
                    req = urllib.request.Request("https://u.example.com/c")
                    helper(req)
                    return urllib.request.urlopen(req)

                def star(args):
                    return urllib.request.urlopen("https://u.example.com/d", *args)

                def double_star(kwargs):
                    return urllib.request.urlopen(urllib.request.Request("https://u.example.com/e", **kwargs))

                def untouched():
                    req = urllib.request.Request("https://u.example.com/f", method="PATCH")
                    req.add_header("X", "1")
                    return urllib.request.urlopen(req)

                def closure(url):
                    req = urllib.request.Request("https://u.example.com/g" + url)

                    def send():
                        url = "/shadow"
                        return urllib.request.urlopen(req)

                    return send
            """
        }
    )
    summary = calls(root)
    for name in ("method_changed", "data_changed", "getter_changed"):
        assert summary[name][0][0] is None and summary[name][0][3] == "u.example.com", name
    assert summary["url_changed"] == [(None, None, "base", None)]
    assert summary["escaped"] == [(None, None, "base", None)]
    assert summary["star"] == [(None, "/d", "root", "u.example.com")]
    assert summary["double_star"] == [(None, "/e", "root", "u.example.com")]
    assert summary["untouched"] == [("PATCH", "/f", "root", "u.example.com")]
    assert summary["closure.send"] == [("GET", None, "root", "u.example.com")]
    assert "urllib.request.Request object that is changed or passed elsewhere" in limitations(root)


@pytest.mark.parametrize(
    ("files", "proven"),
    [
        ({"requirements.txt": "aiohttp\n# TODO aiohttp>=3.12\n"}, False),
        ({"requirements.txt": "aiohttp  # aiohttp>=3.12\n"}, False),
        ({"pyproject.toml": '[project]\ndescription = "requires aiohttp>=3.13"\ndependencies = ["aiohttp"]\n'}, False),
        ({"pyproject.toml": '[project]\ndependencies = ["aiohttp"] # aiohttp>=3.13\n'}, False),
        ({"setup.cfg": "[metadata]\ndescription = needs aiohttp>=3.13\n"}, False),
        ({"requirements.txt": "aiohttp>=3.12\n"}, True),
        ({"pyproject.toml": '[project]\ndependencies = [\n  "aiohttp>=3.12",\n]\n'}, True),
        ({"pyproject.toml": '[dependency-groups]\ndev = ["aiohttp>=3.12"]\n'}, True),
        ({"setup.cfg": "[options]\ninstall_requires =\n    aiohttp>=3.12\n"}, True),
    ],
)
def test_aiohttp_version_only_from_dependency_declarations(
    make_project: MakeProject, files: dict[str, str], proven: bool
) -> None:
    """aiohttp base 결합 규칙의 버전 근거는 실제 의존성 선언뿐이다(주석·패키지 설명은 근거가 아니다)."""
    source = """
        import aiohttp

        async def call():
            async with aiohttp.ClientSession(base_url="https://a.example.com/v1/") as session:
                return await session.get("items")
    """
    root = make_project({"app.py": source, **files})
    summary = calls(root)["call"]
    if proven:
        assert summary == [("GET", "/v1/items", "root", "a.example.com")]
    else:
        assert summary[0][1] is None


def test_manifest_declaration_filter_keeps_real_declarations() -> None:
    """선언 필터는 의존성 표·키의 값만 남기고 여러 줄 문자열·다른 키를 지운다."""
    text = (
        '[project]\nname = "x"\ndescription = """\naiohttp>=9.9\n"""\n'
        'dependencies = [\n  "flask>=3.0,<4",  # django>=1\n]\n'
        '[tool.other]\nnote = "django>=5,<6"\n'
        '[tool.uv]\ndev-dependencies = ["httpx>=0.27"]\n'
        '[tool.poetry.group.dev.dependencies]\nwerkzeug = "^3.1"\n'
    )
    assert _manifest_specs("pyproject.toml", text) == [("flask", ">=3.0,<4"), ("httpx", ">=0.27"), ("werkzeug", "^3.1")]
    assert _manifest_specs("requirements.txt", "-r base.txt\n--hash=sha256:abc\ndjango>=5,<6\n") == [
        ("django", ">=5,<6\n")
    ]


def wrappers_file(tmp_path: Path, content: object) -> str:
    """래퍼 선언 파일을 쓴다.

    Args:
        tmp_path: 임시 디렉터리.
        content: JSON 값.

    Returns:
        파일 경로.
    """
    path = tmp_path / "wrappers.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    return str(path)


def wrapper_entry(**changes: object) -> dict[str, object]:
    """파이썬 래퍼 선언 하나를 만든다.

    Args:
        changes: 바꿀 필드.

    Returns:
        선언 항목.
    """
    entry: dict[str, object] = {
        "language": "python",
        "kind": "function",
        "owner": "api.py",
        "name": "send",
        "pathArg": {"index": 0},
        "defaultMethod": "GET",
        "pathAnchor": "base",
    }
    entry.update(changes)
    return entry


@pytest.mark.parametrize(
    "content",
    [
        {"format": "http-wrappers", "version": True, "wrappers": []},
        {"format": "http-wrappers", "version": 1.0, "wrappers": []},
        {"format": "http-wrappers", "version": 1, "wrappers": [wrapper_entry(pathArg={"index": None})]},
        {"format": "http-wrappers", "version": 1, "wrappers": [wrapper_entry(pathArg={"index": True})]},
        {"format": "http-wrappers", "version": 1, "wrappers": [wrapper_entry(pathSuffix=[])]},
        {"format": "http-wrappers", "version": 2, "wrappers": [wrapper_entry(pathSuffix=[])]},
        {"format": "http-wrappers", "version": 2, "wrappers": [wrapper_entry(language="go", pathSuffix="x")]},
        {"format": "http-wrappers", "version": 2, "wrappers": [wrapper_entry(language="go", pathSuffix=[{}] * 33)]},
    ],
)
def test_wrapper_declarations_are_validated(make_project: MakeProject, tmp_path: Path, content: object) -> None:
    """불리언 버전, null 인덱스, v1의 `pathSuffix`, 파이썬 항목의 `pathSuffix`는 선언 오류(64)다."""
    root = make_project({"api.py": "def send(path):\n    return path\n"})
    path = wrappers_file(tmp_path, content)
    code, out, err = run_cli(["routes", "--role", "client", "--project", str(root), "--wrappers", path])
    assert code == 64 and out == "" and "wrappers" in err


def test_wrapper_file_shared_with_other_languages(make_project: MakeProject, tmp_path: Path) -> None:
    """go·rust 항목과 v2 `pathSuffix`가 든 공용 선언 파일을 받아들이고 파이썬 항목만 적용한다."""
    root = make_project(
        {
            "api.py": """
                import requests

                def send(path):
                    return requests.get("https://a.example.com" + path)

                def caller():
                    return send("/orders")
            """
        }
    )
    content = {
        "format": "http-wrappers",
        "version": 2,
        "wrappers": [
            wrapper_entry(language="go", owner="x.go", name="Do", pathSuffix=[{"literal": "/v1"}]),
            wrapper_entry(language="rust", owner="src/api.rs", name="send"),
            wrapper_entry(),
        ],
    }
    summary = calls_with_wrappers(root, wrappers_file(tmp_path, content))
    assert ("GET", "/orders", "base", None) in summary["caller"]


def calls_with_wrappers(project: Path, wrappers: str) -> dict[str, list[tuple[Any, ...]]]:
    """래퍼 선언을 준 클라이언트 사실을 함수 이름별로 요약한다.

    Args:
        project: 프로젝트 경로.
        wrappers: 선언 파일 경로.

    Returns:
        요약 사전.
    """
    summary: dict[str, list[tuple[Any, ...]]] = {}
    for fact in document(["routes", "--role", "client"], project, "--wrappers", wrappers)["facts"]:
        usr = fact["symbol"]["usr"].split("#", 1)[1]
        channel = None if fact["dynamic"] else fact["channel"]
        summary.setdefault(usr, []).append((fact.get("method"), channel, fact["pathAnchor"], fact.get("authority")))
    return summary


def test_wrapper_owner_must_be_the_declared_shape(make_project: MakeProject, tmp_path: Path) -> None:
    """`owner`가 함수인 `Class.method` 꼴 선언(중첩 함수)은 래퍼로 적용하지 않고 미해결로 낸다."""
    root = make_project(
        {
            "api.py": """
                def outer():
                    def send(path):
                        return path

                    return send("/inner")

                class Gate:
                    def send(self, path):
                        return path

                def caller(gate: Gate):
                    return gate.send("/orders")
            """
        }
    )
    nested = wrapper_entry(owner="api.py#outer", kind="function")
    method = wrapper_entry(owner="api.py#Gate", kind="function")
    path = wrappers_file(tmp_path, {"format": "http-wrappers", "version": 1, "wrappers": [nested, method]})
    summary = calls_with_wrappers(root, path)
    assert "outer" not in summary
    assert summary["caller"] == [("GET", "/orders", "base", None)]
    assert "http-wrapper-unresolved:" in limitations(root, "--wrappers", path)


def test_monkeypatched_wrapper_is_not_resolved_to_the_original(make_project: MakeProject, tmp_path: Path) -> None:
    """선언된 래퍼 이름을 다른 함수로 바꿔 끼우면(`api.send = other`) 원래 래퍼 호출로 확정하지 않는다."""
    root = make_project(
        {
            "api.py": """
                def send(path):
                    return path
            """,
            "app.py": """
                import api

                def other(path):
                    return None

                api.send = other

                def caller():
                    return api.send("/orders")
            """,
        }
    )
    path = wrappers_file(tmp_path, {"format": "http-wrappers", "version": 1, "wrappers": [wrapper_entry()]})
    assert "caller" not in calls_with_wrappers(root, path)
    assert "bound to more than one target or reassigned" in limitations(root, "--wrappers", path)


def test_graph_does_not_prove_rebound_targets(make_project: MakeProject) -> None:
    """다시 묶인 `def`, `m.fn = other`, 클래스 속성 교체, `nonlocal` 쓰기, 람다·컴프리헨션 변수는 `direct`가 아니다."""
    root = make_project(
        {
            "m.py": """
                def a(): ...
                def b(): ...
                def target(): ...
                def third(): ...
                def f3(): ...

                def patch():
                    global target
                    target = third

                def caller_after_global():
                    target()

                def nl():
                    f = a
                    def c():
                        nonlocal f
                        f = b
                    c()
                    f()

                def reader():
                    f = a
                    def c():
                        return f
                    f()

                class C:
                    def meth(self): ...
                class D:
                    def meth(self): ...
                class E:
                    def meth(self): ...

                C.meth = third
                setattr(D, "meth", third)

                def use_c():
                    C().meth()
                def use_d():
                    D().meth()
                def use_e():
                    E().meth()

                def comp(items):
                    return [a() for a in items], (lambda b: b())(third)
            """,
            "other_mod.py": """
                import m

                def other(): ...

                m.f3 = other

                def call_f3():
                    m.f3()
            """,
        }
    )
    edges = direct_edges(root)
    assert ("caller_after_global", "target", "call") not in edges
    assert ("nl", "a", "call") not in edges
    assert ("use_c", "C.meth", "call") not in edges
    assert ("use_d", "D.meth", "call") not in edges
    assert ("call_f3", "f3", "call") not in edges
    assert ("comp", "a", "call") not in edges and ("comp", "b", "call") not in edges
    assert ("reader", "a", "call") in edges
    assert ("use_e", "E.meth", "call") in edges


def test_lexical_index_scopes() -> None:
    """렉시컬 색인은 이름 읽기를 묶는 범위(함수·클래스·람다·컴프리헨션)와 유일한 대입 값을 준다."""
    source = """
X = 1

def outer(p, *args, q=X, **kwargs):
    local = "v"
    twice = 1
    twice = 2
    items = []
    items.append(1)

    def inner():
        nonlocal local
        local = "w"
        return twice

    use(p, local, twice, items, X, args, kwargs)
    return [y for y in X if (z := y)], (lambda X: X), z

class Body:
    name = "a"
    if X:
        cond = 1
    ref = name
    later = after
    after = 2

    def method(self):
        return name

def uses_global():
    global X
    X = 2
    return X

for loop in X:
    pass
"""
    tree = ast.parse(source)
    index = LexicalIndex(tree)
    names: dict[tuple[str, int], ast.Name] = {
        (node.id, node.lineno): node
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
    }

    def owner_kind(name: str, line: int) -> str | None:
        """이름 읽기를 묶는 범위의 종류를 돌려준다."""
        owner = index.owner(names[(name, line)])
        return owner.kind if owner is not None else None

    def single(name: str, line: int) -> object:
        """이름 읽기의 유일한 대입 값(상수)을 돌려준다."""
        node = names[(name, line)]
        owner = index.owner(node)
        assert owner is not None
        value = index.single_value(node, owner)
        return value.value if isinstance(value, ast.Constant) else value

    assert owner_kind("p", 16) == FUNCTION and owner_kind("args", 16) == FUNCTION
    assert owner_kind("X", 16) is None and owner_kind("X", 4) is None
    assert single("local", 16) is None, "nonlocal로 다시 쓰인 이름은 유일하지 않다"
    assert single("twice", 16) is None and single("items", 16) is None
    assert owner_kind("twice", 14) == FUNCTION
    assert owner_kind("y", 17) == COMPREHENSION and owner_kind("X", 17) in (None, LAMBDA)
    assert owner_kind("z", 17) == FUNCTION
    assert owner_kind("name", 23) == CLASS and single("name", 23) == "a"
    assert single("after", 24) is None, "읽기보다 뒤의 클래스 본문 대입은 그 읽기의 값이 아니다"
    assert owner_kind("name", 28) is None, "메서드는 클래스 본문 이름을 보지 않는다"
    assert owner_kind("X", 33) is None
