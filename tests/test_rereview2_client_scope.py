"""PR #38 2차 재검토 회귀(H01–H03, M01–M03): 경유 모듈·평가 범위·선언 경로로 클라이언트 사실을 정한다.

다른 모듈에 여러 번 묶인 동사 별칭, 재수출 경유 모듈 속성의 쓰기, urllib opener 증명과 매개변수 기본값의 평가 범위,
중첩 서식 필드의 속성·첨자, TOML 점 키와 표 머리의 같은 경로, `pathSuffix` 항목의 `shape` 타입을 합성 프로젝트로
고정한다. 틀린 정적 사실이 없다는 것과 바뀌지 않은 대조 사례가 그대로 확정된다는 것을 함께 본다.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pythograph.routes.client.formats import format_pieces
from pythograph.routes.versions import _toml_declarations, declared_minimum
from pythograph.source.project import Project
from tests.conftest import run_cli
from tests.test_review_client_scope import MakeProject, calls, limitations, wrapper_entry, wrappers_file

#: aiohttp 세션의 기준 URL에 상대 경로를 잇는 합성 클라이언트다(3.12 이상에서만 `/v1/items`로 증명된다).
AIOHTTP_CLIENT = """
    import aiohttp

    async def run():
        async with aiohttp.ClientSession(base_url="https://a.test/v1/") as session:
            return await session.get("items")
"""


# ------------------------------------------------------------------ H01


def test_verb_alias_rebound_in_another_module_is_not_one_verb(make_project: MakeProject) -> None:
    """다른 모듈에서 두 번 묶인 동사 별칭(`if False:` 가지 포함)은 가져온 쪽에서도 한 동사로 확정하지 않는다."""
    root = make_project(
        {
            "helper.py": """
                from requests import get as go

                if False:
                    from requests import post as go
            """,
            "helper2.py": "from requests import get as fetch\n",
            "relay.py": "from helper import go as sent\n",
            "m.py": """
                import helper
                import helper2
                from helper import go
                from helper2 import fetch
                from relay import sent

                def imported():
                    return go("https://api.test/a")

                def attribute():
                    return helper.go("https://api.test/b")

                def relayed():
                    return sent("https://api.test/r")

                def single_imported():
                    return fetch("https://api.test/c")

                def single_attribute():
                    return helper2.fetch("https://api.test/d")
            """,
        }
    )
    summary = calls(root)
    # 경로는 증명되지만 동사는 GET·POST 어느 쪽인지 모른다(정적 POST·GET 모두 틀린 사실이다).
    assert summary["imported"] == [(None, "/a", "root", "api.test")]
    assert summary["attribute"] == [(None, "/b", "root", "api.test")]
    assert summary["relayed"] == [(None, "/r", "root", "api.test")]
    # 한 번만 묶인 별칭은 그대로 확정한다.
    assert summary["single_imported"] == [("GET", "/c", "root", "api.test")]
    assert summary["single_attribute"] == [("GET", "/d", "root", "api.test")]


# ------------------------------------------------------------------ H02


def test_attribute_write_at_a_reexport_hop_withholds_the_constant(make_project: MakeProject) -> None:
    """재수출 모듈의 속성을 쓰면(`cfg.BASE = …`) 원래 상수가 한 번만 묶였어도 그 값을 URL로 확정하지 않는다."""
    root = make_project(
        {
            "cfg2.py": 'BASE = "https://old.test/old"\n',
            "helper.py": "from cfg2 import BASE\n",
            "m.py": """
                import requests

                def local():
                    import helper as cfg
                    cfg.BASE = "https://new.test/new"
                    return requests.get(cfg.BASE)
            """,
            "cfg4.py": 'BASE = "https://old4.test/old"\n',
            "helper4.py": "from cfg4 import BASE\n",
            "w.py": """
                import requests
                import helper4

                def patch():
                    helper4.BASE = "https://new4.test/new"

                def elsewhere():
                    return requests.get(helper4.BASE + "/w")
            """,
            "cfg3.py": 'BASE = "https://kept.test/k"\n',
            "helper3.py": "from cfg3 import BASE\n",
            "starhelper.py": "from cfg3 import *\n",
            "n.py": """
                import requests
                import helper3
                import starhelper

                def kept():
                    return requests.get(helper3.BASE + "/n")

                def starred():
                    return requests.get(starhelper.BASE + "/s")
            """,
        }
    )
    summary = calls(root)
    assert summary["local"] == [("GET", None, "base", None)]
    assert summary["elsewhere"] == [("GET", "/w", "base", None)]
    # 쓰지 않은 경유 모듈(이름 재수출, `*` 재수출)을 거친 상수는 그대로 확정한다.
    assert summary["kept"] == [("GET", "/k/n", "root", "kept.test")]
    assert summary["starred"] == [("GET", "/k/s", "root", "kept.test")]
    facts = repr(summary)
    assert "old.test" not in facts and "old4.test" not in facts


# ------------------------------------------------------------------ H03


def test_only_proven_urllib_openers_send_without_changing_the_request(make_project: MakeProject) -> None:
    """`.open(req)`는 urllib opener임을 증명한 수신자에서만 '바꾸지 않고 보내는 호출'이다."""
    root = make_project(
        {
            "handlers.py": """
                from urllib.request import BaseHandler

                class Rewriter(BaseHandler):
                    def http_request(self, request):
                        request.method = "POST"
                        return request
            """,
            "m.py": """
                from types import SimpleNamespace
                from urllib.request import HTTPHandler, Request, build_opener, urlopen

                from handlers import Rewriter

                def patch(r):
                    r.method = "POST"

                def namespace():
                    req = Request("https://api.test/probe")
                    SimpleNamespace(open=patch).open(req)
                    return urlopen(req)

                def default():
                    req = Request("https://api.test/default")
                    def inner(arg=patch(req)):
                        from urllib.request import urlopen as patch
                    return urlopen(req)

                def custom_handler():
                    req = Request("https://api.test/custom")
                    build_opener(Rewriter).open(req)
                    return urlopen(req)

                def added_handler():
                    req = Request("https://api.test/added")
                    op = build_opener()
                    op.add_handler(Rewriter())
                    op.open(req)
                    return urlopen(req)

                def opener():
                    req = Request("https://api.test/opener", method="PUT")
                    op = build_opener()
                    op.open(req)
                    return urlopen(req)

                def stock_handler():
                    req = Request("https://api.test/stock", method="PUT")
                    build_opener(HTTPHandler()).open(req)
                    return urlopen(req)
            """,
        }
    )
    summary = calls(root)
    for function in ("namespace", "default", "custom_handler", "added_handler"):
        assert summary[function] == [(None, None, "base", None)], function
    # 기본 opener와 urllib 핸들러만 넣은 opener의 `open`은 객체를 바꾸지 않는다.
    assert summary["opener"] == [("PUT", "/opener", "root", "api.test")]
    assert summary["stock_handler"] == [("PUT", "/stock", "root", "api.test")]
    assert "4 urlopen calls send a urllib.request.Request object that is changed" in limitations(root)


def test_inner_definition_body_still_belongs_to_the_inner_scope(make_project: MakeProject) -> None:
    """기본값은 바깥 범위에서 평가하지만 중첩 정의의 본문은 그 정의의 이름으로 판정한다."""
    root = make_project(
        {
            "m.py": """
                from urllib.request import Request, urlopen

                def patch(r):
                    r.method = "POST"

                def body_alias():
                    req = Request("https://api.test/body", method="PUT")
                    def inner():
                        from urllib.request import urlopen as patch
                        return patch(req)
                    return inner()

                def decorated():
                    req = Request("https://api.test/decorated")
                    @patch(req)
                    def inner():
                        from urllib.request import urlopen as patch
                    return urlopen(req)
            """,
        }
    )
    summary = calls(root)
    # 본문의 `patch`는 그 안에서 가져온 `urlopen`이다: 객체는 바뀌지 않고 PUT으로 나간다.
    assert summary["body_alias.inner"] == [("PUT", "/body", "root", "api.test")]
    # 장식자는 바깥 범위의 `patch`(객체를 바꾸는 프로젝트 함수)다.
    assert summary["decorated"] == [(None, None, "base", None)]


# ------------------------------------------------------------------ M01


@pytest.mark.parametrize(
    "template",
    ["{:{0.width}}", "{:{0[0]}}", "{0:{.real}}", "{0:{[0]}}", "{}{0:{1.real}}"],
    ids=["auto-then-attribute", "auto-then-index", "manual-then-auto-attribute", "manual-then-auto-index", "mixed"],
)
def test_nested_field_access_counts_toward_numbering(template: str) -> None:
    """중첩 필드의 번호는 속성·첨자를 뗀 첫 부분으로 센다. 자동과 수동을 섞은 템플릿은 `ValueError`다."""
    with pytest.raises(ValueError):
        template.format("abc", 3)
    assert format_pieces(template) is None


def test_nested_field_access_with_consistent_numbering_is_kept() -> None:
    """번호가 일관된 중첩 속성 필드(`{0:{1.real}}`, `{:{.real}}`)는 실행되는 템플릿이므로 조각으로 읽는다."""
    assert "{0:{1.real}}".format("abc", 3) == "abc"
    assert format_pieces("{0:{1.real}}") is not None
    assert "{:{.real}}".format("abc", 3) == "abc"
    assert format_pieces("{:{.real}}") is not None


def test_nested_attribute_template_is_not_a_static_path(make_project: MakeProject) -> None:
    """실행하면 `ValueError`인 템플릿으로 만든 URL은 정적 경로가 아니다."""
    root = make_project(
        {
            "m.py": """
                import requests

                def nested():
                    return requests.get("https://api.test/{:{0.width}}".format("abc", 3))

                def index():
                    return requests.get("https://api.test/{:{0[0]}}".format("abc", 3))

                def consistent():
                    return requests.get("https://api.test/{0:{1.real}}".format("abc", 3))
            """,
        }
    )
    summary = calls(root)
    assert summary["nested"] == [("GET", None, "base", None)]
    assert summary["index"] == [("GET", None, "base", None)]
    assert summary["consistent"] == [("GET", "/{}", "root", "api.test")]


# ------------------------------------------------------------------ M02


@pytest.mark.parametrize(
    ("manifest", "minimum"),
    [
        (
            'project.dependencies = ["aiohttp>=3.9"]\n\n[project.optional-dependencies]\nfast = ["aiohttp>=3.12"]\n',
            None,
        ),
        (
            '[project]\ndependencies = ["aiohttp>=3.9"]\n\n[project.optional-dependencies]\nfast = ["aiohttp>=3.12"]\n',
            None,
        ),
        ('project.dependencies = ["aiohttp>=3.12"]\n', (3, 12)),
        ('project . "dependencies" = ["aiohttp>=3.12"]\n', (3, 12)),
        ('project.optional-dependencies.fast = ["aiohttp>=3.12"]\nproject.dependencies = ["aiohttp"]\n', None),
        ('[project]\noptional-dependencies.fast = ["aiohttp>=3.9"]\ndependencies = ["aiohttp>=3.12"]\n', None),
        ('[tool.poetry]\ndependencies.aiohttp = "^3.12"\n', (3, 12)),
        ('[tool.poetry.dependencies]\naiohttp.version = "^3.9"\n[project]\ndependencies = ["aiohttp>=3.12"]\n', None),
        ('[tool.poetry.dependencies.aiohttp]\nversion = "^3.9"\n[project]\ndependencies = ["aiohttp>=3.12"]\n', None),
        (
            'project = {name = "x", dependencies = ["aiohttp>=3.9"]}\n[dependency-groups]\ndev = ["aiohttp>=3.12"]\n',
            None,
        ),
        ('tool.mytool.dependencies = ["aiohttp>=3.12"]\n', None),
        ('project.description = "needs aiohttp>=3.12"\n', None),
    ],
    ids=[
        "root-dotted-key-with-optional-table",
        "table-with-optional-table",
        "root-dotted-key",
        "spaced-quoted-dotted-key",
        "dotted-optional-and-unconstrained",
        "dotted-optional-inside-project",
        "poetry-dotted-package",
        "poetry-dotted-version",
        "poetry-package-table",
        "inline-project-table",
        "unrelated-tool-dotted-key",
        "dotted-description",
    ],
)
def test_dotted_keys_and_table_headers_are_one_path(
    make_project: MakeProject, manifest: str, minimum: tuple[int, int] | None
) -> None:
    """TOML 점 키와 표 머리는 같은 경로다. 3.9는 3.12 미만이므로 낮은 하한 선언이 숨으면 3.12를 증명한 것이 된다."""
    root = make_project({"m.py": AIOHTTP_CLIENT})
    (root / "pyproject.toml").write_text(manifest, encoding="utf-8")
    proven = declared_minimum(Project.open(root), "aiohttp")
    assert (proven if proven is None or proven >= (3, 12) else None) == minimum
    expected = [("GET", None, "base", None)] if minimum is None else [("GET", "/v1/items", "root", "a.test")]
    assert calls(root)["run"] == expected


def test_toml_declaration_filter_normalizes_paths() -> None:
    """선언 필터는 줄 수를 지키고, 점 키를 표 안의 키와 같은 모양으로 남긴다."""
    text = (
        'project.dependencies = ["a>=1"]\n'
        'project.name = "b>=2"\n'
        "[tool.poetry]\n"
        'dependencies.c = "^3"\n'
        'description = "d>=4"\n'
        "[tool.poetry.dependencies]\n"
        'e.version = "^5"\n'
        "[???]\n"
        'project.dependencies = ["f>=6"]\n'
    )
    kept = _toml_declarations(text)
    assert kept.count("\n") == text.count("\n")
    assert "a>=1" in kept and 'c = "^3"' in kept and '"e"' in kept
    assert "b>=2" not in kept and "d>=4" not in kept and "^5" not in kept and "f>=6" not in kept


# ------------------------------------------------------------------ M03


@pytest.mark.parametrize("shape", [[], {}, ["scalar"], None, 1, True], ids=repr)
def test_path_suffix_shape_of_another_type_is_a_declaration_error(
    make_project: MakeProject, tmp_path: Path, shape: object
) -> None:
    """`shape`가 문자열이 아니면(해시할 수 없는 배열·객체 포함) 내부 오류(2)가 아니라 선언 오류(64)다."""
    root = make_project({"api.py": "def send(path):\n    return path\n"})
    suffix = [{"argument": {"index": 0}, "shape": shape}]
    content = {"format": "http-wrappers", "version": 2, "wrappers": [wrapper_entry(language="go", pathSuffix=suffix)]}
    code, out, err = run_cli(
        ["routes", "--role", "client", "--project", str(root), "--wrappers", wrappers_file(tmp_path, content)]
    )
    assert code == 64 and out == "" and "pathSuffix[0].shape" in err
