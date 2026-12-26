"""PR #38 1차 재검토 회귀(H01–H03, M01–M03): 경유지·별칭·범위 소유자·풀린 대상으로 클라이언트 사실을 정한다.

재수출 경유지의 쓰기, 별칭으로 넘어간 동사 후보, 지역 모듈 별칭의 속성, 클래스 본문 안 람다·컴프리헨션·`nonlocal`의
범위, `Request` 객체를 받는 헬퍼의 풀린 대상, 중첩 서식 번호, 의존성 선언 표, 래퍼 선언 스키마를 합성 프로젝트로
고정한다.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pythograph.routes.client.formats import format_pieces
from pythograph.routes.client.wrappers import MAX_WRAPPERS_BYTES
from pythograph.routes.versions import _toml_declarations, declared_minimum
from pythograph.source.project import Project
from tests.conftest import run_cli
from tests.test_review_client_scope import (
    MakeProject,
    calls,
    calls_with_wrappers,
    direct_edges,
    limitations,
    wrapper_entry,
    wrappers_file,
)

#: `x.py`의 모듈 함수 `target`을 GET 래퍼로 선언한 파일 내용이다.
TARGET_WRAPPER = {
    "format": "http-wrappers",
    "version": 1,
    "wrappers": [wrapper_entry(owner="x.py", name="target", pathAnchor="root")],
}

#: 두 함수를 가진 합성 모듈이다.
TARGETS = """
    def target(path):
        return path

    def other(path):
        return path
"""


# ------------------------------------------------------------------ H01


def test_write_at_a_reexport_hop_withholds_the_original_target(make_project: MakeProject, tmp_path: Path) -> None:
    """재수출 모듈의 이름을 바꿔 끼우면(`helper.target = other`) 그 이름을 거친 호출은 원래 정의에 닿지 않는다."""
    root = make_project(
        {
            "x.py": TARGETS,
            "helper.py": "from x import target\n",
            "m.py": """
                import helper
                from x import other

                helper.target = other

                def after():
                    return helper.target("/after")
            """,
            "control.py": """
                import helper2

                def before():
                    return helper2.target("/before")
            """,
            "helper2.py": "from x import target\n",
        }
    )
    edges = direct_edges(root)
    assert ("after", "target", "call") not in edges
    # 쓰지 않은 경유지를 거친 호출은 그대로 원래 정의다.
    assert ("before", "target", "call") in edges
    summary = calls_with_wrappers(root, wrappers_file(tmp_path, TARGET_WRAPPER))
    assert "after" not in summary
    assert summary["before"] == [("GET", "/before", "root", None)]


def test_global_rebinding_of_an_imported_name_withholds_the_target(make_project: MakeProject, tmp_path: Path) -> None:
    """가져온 이름을 함수가 `global`로 다시 묶으면 그 모듈의 호출은 원래 정의로 확정하지 않는다."""
    root = make_project(
        {
            "x.py": TARGETS,
            "m.py": """
                from x import other, target

                def patch():
                    global target
                    target = other

                def after():
                    return target("/after")
            """,
        }
    )
    assert ("after", "target", "call") not in direct_edges(root)
    assert "after" not in calls_with_wrappers(root, wrappers_file(tmp_path, TARGET_WRAPPER))


def test_alias_of_a_conditionally_rebound_import_keeps_every_verb_candidate(make_project: MakeProject) -> None:
    """여러 대상으로 묶인 이름을 별칭에 담아 불러도(`send = go`) 이름 해석기가 고른 동사 하나를 확정하지 않는다."""
    root = make_project(
        {
            "m.py": """
                from requests import get as go

                if False:
                    from requests import post as go

                send = go
                again = send

                def run():
                    return send("https://api.test/items")

                def twice():
                    return again("https://api.test/more")
            """,
        }
    )
    summary = calls(root)
    assert summary["run"] == [(None, "/items", "root", "api.test")]
    assert summary["twice"] == [(None, "/more", "root", "api.test")]


# ------------------------------------------------------------------ H02


def test_local_module_alias_reads_the_attribute_from_its_own_module(make_project: MakeProject) -> None:
    """함수 안 `import cfg2 as cfg`의 `cfg.BASE`는 모듈 수준 `import cfg`의 모듈이 아니라 `cfg2`의 상수다."""
    root = make_project(
        {
            "cfg.py": 'BASE = "https://a.test"\n',
            "cfg2.py": 'BASE = "https://b.test"\n',
            "m.py": """
                import requests

                import cfg

                def local():
                    import cfg2 as cfg

                    return requests.get(cfg.BASE + "/x")

                def outer():
                    return requests.get(cfg.BASE + "/y")
            """,
        }
    )
    summary = calls(root)
    assert summary["local"] == [("GET", "/x", "root", "b.test")]
    assert summary["outer"] == [("GET", "/y", "root", "a.test")]


def test_class_namespace_is_not_visible_inside_comprehensions_and_lambdas(make_project: MakeProject) -> None:
    """클래스 본문 안의 컴프리헨션 본문·람다 본문은 클래스 이름공간을 보지 못한다(모듈 이름을 읽는다)."""
    root = make_project(
        {
            "m.py": """
                import requests

                URL = "https://mod.test/m"

                def load():
                    return 1

                class Holder:
                    URL = "https://cls.test/c"

                    def load():
                        return 2

                    rows = [load() for _ in [1]]
                    send = lambda: requests.get(URL)
                    direct = requests.get(URL)
            """,
        }
    )
    edges = direct_edges(root)
    assert ("Holder", "load", "call") in edges
    assert ("Holder", "Holder.load", "call") not in edges
    # 람다 본문은 모듈의 URL, 본문에서 바로 평가되는 호출은 클래스의 URL이다.
    assert calls(root)["Holder"] == [("GET", "/c", "root", "cls.test"), ("GET", "/m", "root", "mod.test")]


def test_nonlocal_write_skips_the_class_body_between(make_project: MakeProject) -> None:
    """메서드의 `nonlocal send`는 사이의 클래스 본문 `send`가 아니라 바깥 함수의 `send`를 다시 묶는다."""
    root = make_project(
        {
            "m.py": """
                def target():
                    return 1

                def other():
                    return 2

                def outer():
                    send = target

                    class Inner:
                        send = "x"

                        def patch(self):
                            nonlocal send
                            send = other

                    Inner().patch()
                    return send()

                def control():
                    send = target
                    return send()
            """,
        }
    )
    edges = direct_edges(root)
    assert ("outer", "target", "call") not in edges
    assert ("control", "target", "call") in edges


# ------------------------------------------------------------------ H03


def test_request_escape_is_judged_by_the_resolved_callee(make_project: MakeProject) -> None:
    """`Request`를 받는 호출이 urllib의 전송인지는 철자가 아니라 풀린 대상으로 정한다."""
    root = make_project(
        {
            "m.py": """
                import urllib.request
                from urllib.request import Request, build_opener, urlopen
                from urllib.request import urlopen as send

                def open(request):
                    request.method = "POST"

                def user_open():
                    req = Request("https://api.test/probe")
                    open(req)
                    return urlopen(req)

                def aliased_sender():
                    req = Request("https://api.test/put", method="PUT")
                    return send(req)

                def opener_sender():
                    req = Request("https://api.test/opened", method="PUT")
                    build_opener().open(req)
                    return urllib.request.urlopen(req)

                def unknown_receiver(session):
                    req = Request("https://api.test/session", method="PUT")
                    session.open(req)
                    return urlopen(req)
            """,
        }
    )
    summary = calls(root)
    # 사용자 함수 `open`은 객체를 바꿀 수 있다. GET으로 확정하지 않는다.
    assert summary["user_open"] == [(None, None, "base", None)]
    assert summary["aliased_sender"] == [("PUT", "/put", "root", "api.test")]
    assert summary["opener_sender"] == [("PUT", "/opened", "root", "api.test")]
    assert summary["unknown_receiver"] == [(None, None, "base", None)]
    assert "changed or passed elsewhere" in limitations(root)


# ------------------------------------------------------------------ M01


def test_nested_format_fields_share_the_numbering_state(make_project: MakeProject) -> None:
    """형식 지정자 안의 중첩 필드도 자동·수동 번호를 함께 센다(`"{0:{}}"`는 `ValueError`다)."""
    assert format_pieces("/{0:{}}") is None
    assert format_pieces("/{:{0}}") is None
    assert format_pieces("/{0:{1}}") is not None
    pieces = format_pieces("/{:{}}/{}")
    assert pieces is not None
    assert [piece.key for piece in pieces if not isinstance(piece, str)] == [0, 2]
    root = make_project(
        {
            "m.py": """
                import requests

                def mixed():
                    return requests.get("https://api.test/{0:{}}".format("foo", 3))

                def plain():
                    return requests.get("https://api.test/{}/{}".format("a", "b"))
            """,
        }
    )
    summary = calls(root)
    assert summary["mixed"] == [("GET", None, "base", None)]
    assert summary["plain"] == [("GET", "/a/b", "root", "api.test")]


# ------------------------------------------------------------------ M02

#: aiohttp base 세션으로 상대 경로를 요청하는 합성 클라이언트다(3.11 이상을 증명해야 경로를 확정한다).
AIOHTTP_CLIENT = """
    import aiohttp

    async def run():
        async with aiohttp.ClientSession(base_url="https://a.test/v1/") as session:
            return await session.get("items")
"""


@pytest.mark.parametrize(
    ("manifest", "proven"),
    [
        ('[project]\nname = "x"\ndependencies = ["aiohttp>=3.12"]\n', True),
        (
            '[project]\nname = "x"\ndependencies = ["aiohttp"]\n\n'
            '[tool.mytool.packages]\ndescription = "TODO aiohttp>=3.12"\n',
            False,
        ),
        (
            '[project]\nname = "x"\ndependencies = ["aiohttp"]\n\n[tool.mytool]\ndependencies = ["aiohttp>=3.12"]\n',
            False,
        ),
        ('dependencies = ["aiohttp>=3.12"]\n', False),
        ('[project]\nname = "x"\ndependencies = ["aiohttp>=3.12", "aiohttp-retry", "types-aiohttp"]\n', True),
        (
            '[project]\nname = "x"\ndependencies = ["aiohttp>=3.12"]\n'
            '[project.optional-dependencies]\nfast = ["aiohttp[speedups]"]\n',
            False,
        ),
        ('[tool.poetry.dependencies]\naiohttp = "^3.12"\n', True),
        ('[tool.poetry.dependencies]\naiohttp = "^3.12"\n[tool.poetry.group.dev.dependencies]\naiohttp = "*"\n', False),
        ('[tool.uv]\ndev-dependencies = ["aiohttp>=3.12"]\n', True),
        ('[dependency-groups]\ndev = ["aiohttp>=3.12"]\n', True),
    ],
    ids=[
        "project-floor",
        "unrelated-tool-table",
        "unrelated-tool-key",
        "key-before-any-table",
        "similar-names",
        "extras-without-floor",
        "poetry-floor",
        "poetry-star",
        "uv-key",
        "dependency-groups",
    ],
)
def test_only_dependency_tables_prove_the_aiohttp_floor(make_project: MakeProject, manifest: str, proven: bool) -> None:
    """의존성 선언 표·키만 하한의 근거이고, 지정자 없는 선언이 하나라도 있으면 하한을 증명하지 못한다."""
    root = make_project({"m.py": AIOHTTP_CLIENT})
    (root / "pyproject.toml").write_text(manifest, encoding="utf-8")
    assert (declared_minimum(Project.open(root), "aiohttp") is not None) is proven
    expected = [("GET", "/v1/items", "root", "a.test")] if proven else [("GET", None, "base", None)]
    assert calls(root)["run"] == expected


def test_requirement_files_keep_unconstrained_declarations(make_project: MakeProject) -> None:
    """요구 파일의 지정자 없는 줄(`aiohttp`, URL 참조)도 선언이다. 다른 파일의 하한만으로 증명하지 않는다."""
    root = make_project({"m.py": AIOHTTP_CLIENT, "requirements.txt": "aiohttp>=3.12\n"})
    assert declared_minimum(Project.open(root), "aiohttp") == (3, 12)
    (root / "requirements-dev.txt").write_text("aiohttp  # newest\n", encoding="utf-8")
    assert declared_minimum(Project.open(root), "aiohttp") is None
    (root / "requirements-dev.txt").write_text("aiohttp @ git+https://example.invalid/aiohttp\n", encoding="utf-8")
    assert declared_minimum(Project.open(root), "aiohttp") is None
    # 이름이 비슷한 다른 패키지와 주석 속 이름은 선언이 아니다.
    (root / "requirements-dev.txt").write_text("aiohttp-retry\n# aiohttp is pinned elsewhere\n", encoding="utf-8")
    assert declared_minimum(Project.open(root), "aiohttp") == (3, 12)


def test_toml_declaration_filter_keeps_only_declaring_tables() -> None:
    """`[tool.<임의 도구>]`의 표·키는 이름이 `packages`·`dependencies`여도 선언 줄로 남기지 않는다."""
    text = (
        '[project]\ndependencies = ["a>=1"]\n'
        '[tool.mytool.packages]\nnote = "b>=2"\n'
        '[tool.mytool]\ndependencies = ["c>=3"]\n'
        '[tool.hatch.envs.default]\ndependencies = ["d>=4"]\n'
        '[packages]\ne = ">=5"\n'
    )
    kept = _toml_declarations(text)
    assert "a>=1" in kept and "d>=4" in kept and 'e = ">=5"' in kept
    assert "b>=2" not in kept and "c>=3" not in kept
    assert kept.count("\n") == text.count("\n")


# ------------------------------------------------------------------ M03


@pytest.mark.parametrize(
    "suffix",
    [
        [{"bad": 1}],
        [{"literal": 1}],
        [{"literal": "a", "shape": "scalar"}],
        [{"argument": {"label": "slug"}}],
        [{"argument": {"label": "slug"}, "shape": "map"}],
        [{"argument": {"index": None}, "shape": "scalar"}],
        [{"argument": {"label": "slug"}, "shape": "scalar", "extra": 1}],
    ],
    ids=["unknown-key", "literal-type", "literal-with-shape", "no-shape", "bad-shape", "null-index", "extra-key"],
)
def test_path_suffix_items_follow_the_contract_shape(
    make_project: MakeProject, tmp_path: Path, suffix: list[object]
) -> None:
    """다른 언어 항목의 `pathSuffix`도 항목 모양(`literal` 또는 `argument`+`shape`)을 검사한다."""
    root = make_project({"api.py": "def send(path):\n    return path\n"})
    content = {"format": "http-wrappers", "version": 2, "wrappers": [wrapper_entry(language="go", pathSuffix=suffix)]}
    code, out, err = run_cli(
        ["routes", "--role", "client", "--project", str(root), "--wrappers", wrappers_file(tmp_path, content)]
    )
    assert code == 64 and out == "" and "pathSuffix[0]" in err


def test_valid_path_suffix_and_size_cap(make_project: MakeProject, tmp_path: Path) -> None:
    """계약 모양의 `pathSuffix`는 받고, 1 MiB를 넘는 선언 파일은 파싱하기 전에 거부한다."""
    root = make_project({"api.py": "def send(path):\n    return path\n"})
    suffix = [
        {"literal": "details"},
        {"argument": {"label": "slug"}, "shape": "scalar"},
        {"argument": {"index": 2, "label": "segments"}, "shape": "array"},
    ]
    content = {"format": "http-wrappers", "version": 2, "wrappers": [wrapper_entry(language="go", pathSuffix=suffix)]}
    arguments = ["routes", "--role", "client", "--project", str(root), "--wrappers"]
    code, _, err = run_cli([*arguments, wrappers_file(tmp_path, content)])
    assert code == 0, err
    empty = json.dumps({"format": "http-wrappers", "version": 2, "wrappers": []})
    exact = tmp_path / "exact.json"
    exact.write_text(empty + " " * (MAX_WRAPPERS_BYTES - len(empty)), encoding="utf-8")
    code, _, err = run_cli([*arguments, str(exact)])
    assert code == 0, err
    over = tmp_path / "over.json"
    over.write_text(empty + " " * (MAX_WRAPPERS_BYTES - len(empty) + 1), encoding="utf-8")
    code, out, err = run_cli([*arguments, str(over)])
    assert code == 64 and out == "" and "larger than 1 MiB" in err
    assert MAX_WRAPPERS_BYTES == 1024 * 1024


def test_help_names_both_wrapper_versions() -> None:
    """도움말은 받는 선언 버전(v1·v2)을 안내한다."""
    code, out, _ = run_cli(["help", "routes"])
    assert code == 0 and "http-wrappers v1 or v2" in out
