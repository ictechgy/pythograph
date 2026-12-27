"""PR #38 재검토(2차) 회귀: change-impact 스냅숏과 자동 revision이 그래프가 실제로 읽은 설정·표식과 어긋나지 않는다.

대소문자만 다른 루트 설정(`PYPROJECT.TOML`·`SETUP.CFG`·`SETUP.PY`)은 일반 graph와 change-impact 스냅숏이 똑같이
라이브러리로 읽고, `.gitignore`가 가린 가상 환경 표식(`pyvenv.cfg`)이 커밋된 패키지를 분석에서 빼면 HEAD를 revision으로
싣지 않는다. 잘못된 `bound` 승격의 부재와 남아야 하는 지역 `bound` 후보의 존재를 함께 고정한다.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pythograph.graph import revision as revision_module
from pythograph.graph.change import capture, is_analyzed
from pythograph.graph.exposure import detect_library
from pythograph.source import project as project_module
from pythograph.source.project import EnvironmentMarker, Project
from tests.conftest import GENERATED_AT, run_cli
from tests.test_review_change_revision import bound_candidates, commit, git, repository, write

__all__ = ["repository"]

#: `[project]` 표를 가진 최소 pyproject 내용이다.
PACKAGED = '[project]\nname = "fixture"\nversion = "1"\n'

#: `Repo.save`의 반환값만 바꾼 작업 트리 내용이다(변경 분석의 after).
CHANGED = "class Repo:\n    def save(self):\n        return 2\n"


def graph_document(root: Path) -> dict[str, object]:
    """`graph` 명령을 revision 자동 판독으로 실행해 문서를 돌려준다.

    Args:
        root: 저장소 루트.

    Returns:
        문서.
    """
    code, out, err = run_cli(["graph", "--project", str(root), "--generated-at", GENERATED_AT])
    assert code == 0, err
    document: dict[str, object] = json.loads(out)
    return document


def build_nodes(document: dict[str, object]) -> list[str]:
    """그래프 문서에서 `build/` 아래 노드 id를 돌려준다.

    Args:
        document: 문서.

    Returns:
        노드 id 목록.
    """
    nodes = document["nodes"]
    assert isinstance(nodes, list)
    return [node["id"] for node in nodes if str(node["id"]).startswith("build/")]


def untracked_limitations(document: dict[str, object]) -> list[str]:
    """문서의 한계 중 추적하지 않는 분석 입력 때문에 revision을 싣지 않은 이유만 돌려준다.

    Args:
        document: 문서.

    Returns:
        한계 문장 목록.
    """
    found = document["limitations"]
    assert isinstance(found, list)
    return [text for text in found if text.startswith("revision-unverified:") and "are not tracked by git" in text]


# ------------------------------------------------------------------ H10: 대소문자만 다른 루트 설정


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("PYPROJECT.TOML", True),
        ("Setup.Cfg", True),
        ("SETUP.PY", True),
        ("build/PYVENV.CFG", True),
        ("pkg/__INIT__.PY", True),
        ("pkg/module.py", True),
        ("pyproject.toml", True),
        ("PYPROJECT.TOML.bak", False),
        ("README.MD", False),
        ("pkg/MODULE.PY", False),
    ],
)
def test_capture_reads_probed_names_in_any_case(path: str, expected: bool) -> None:
    """그래프가 정해진 이름으로 찾는 파일은 대소문자만 달라도 바이트를 캡처한다. 다른 대문자 파일은 비분석이다."""
    assert is_analyzed(path) is expected


@pytest.mark.parametrize(
    ("name", "content", "reason"),
    [
        ("pyproject.toml", PACKAGED, "pyproject.toml declares [project] or [tool.poetry]"),
        ("PYPROJECT.TOML", PACKAGED, "PYPROJECT.TOML declares [project] or [tool.poetry]"),
        ("SETUP.CFG", "[metadata]\nname = fixture\n", "SETUP.CFG at the project root"),
        ("SETUP.PY", "", "SETUP.PY at the project root"),
    ],
)
def test_case_variant_configuration_keeps_the_snapshot_library_public(
    repository: Path, name: str, content: str, reason: str
) -> None:
    """루트 설정의 철자가 대문자여도 일반 graph와 change-impact 스냅숏이 같은 라이브러리 판정을 낸다.

    대소문자를 가리지 않는 파일 시스템에서 일반 graph는 `PYPROJECT.TOML`을 읽어 공개 함수를 열어 두는데, 스냅숏이 그
    파일을 펼치지 않으면 모듈 함수 `store`만 `bound`로 올라간다.
    """
    write(repository, name, content)
    commit(repository)
    assert detect_library(Project.open(repository)) == reason
    assert name in capture(repository, "HEAD").files
    assert name in capture(repository).files
    write(repository, "repos.py", CHANGED)
    found = bound_candidates(repository)
    assert "app.py#store" not in found
    # 함수 안에서 닫힌 지역 흐름은 라이브러리 판정과 무관하게 남는다(후보가 아예 없어서 통과하는 것이 아니다).
    assert found["app.py#main.inner"] == "bound"


def test_application_without_configuration_still_promotes_the_module_function(repository: Path) -> None:
    """대조군: 루트 설정이 없으면 닫힌 세계라 모듈 함수 `store`도 `bound` 후보다."""
    commit(repository)
    assert detect_library(Project.open(repository)) is None
    write(repository, "repos.py", CHANGED)
    found = bound_candidates(repository)
    assert found["app.py#store"] == "bound"
    assert found["app.py#main.inner"] == "bound"


def test_case_variant_configuration_follows_the_same_rules(repository: Path) -> None:
    """대문자 철자도 같은 규칙으로 읽는다. 하위 디렉터리의 같은 이름과 그 이름의 디렉터리는 루트 설정이 아니다."""
    write(repository, "PYPROJECT.TOML", "[tool.ruff]\nline-length = 1\n")
    write(repository, "conf/SETUP.CFG", "[metadata]\nname = fixture\n")
    (repository / "SETUP.PY").mkdir()
    project = Project.open(repository)
    assert project.root_spellings(("setup.py", "setup.cfg", "pyproject.toml")) == [("pyproject.toml", "PYPROJECT.TOML")]
    assert detect_library(project) is None
    write(repository, "PYPROJECT.TOML", '[project]\nname = "x"\n[tool.uv]\npackage = false\n')
    assert detect_library(Project.open(repository)) is None
    (repository / "PYPROJECT.TOML").write_bytes(b"\xff\xfe[project]")
    assert detect_library(Project.open(repository)) == "PYPROJECT.TOML could not be read"


def test_root_spellings_fall_back_to_exact_names(repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """루트 목록을 읽지 못하면 정확한 철자만 확인한다(읽던 설정을 놓치지 않는다)."""
    write(repository, "setup.cfg", "")
    project = Project.open(repository)

    def refuse(_relative: str) -> None:
        """루트 목록 읽기를 실패시킨다."""
        raise OSError("fixture")

    monkeypatch.setattr(Project, "scan_directory", lambda _self, relative: refuse(relative))
    assert project.root_spellings(("pyproject.toml", "setup.cfg")) == [("setup.cfg", "setup.cfg")]


def test_root_spellings_do_not_trust_a_truncated_listing(repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """루트 항목이 순회 상한보다 많으면 목록을 다 보지 못했으므로 정확한 철자를 직접 확인한다."""
    write(repository, "setup.cfg", "")
    monkeypatch.setattr(project_module, "MAX_SCANNED_ENTRIES", 1)
    assert Project.open(repository).root_spellings(("setup.cfg",)) == [("setup.cfg", "setup.cfg")]
    assert detect_library(Project.open(repository)) == "setup.cfg at the project root"


def test_tracked_case_variant_configuration_keeps_the_revision(repository: Path) -> None:
    """추적하는 `PYPROJECT.TOML`은 인덱스의 실제 철자와 대조하므로 깨끗하면 HEAD를 싣는다."""
    write(repository, "PYPROJECT.TOML", PACKAGED)
    head = commit(repository)
    document = graph_document(repository)
    assert document["revision"] == head
    assert not untracked_limitations(document)


def test_ignored_case_variant_configuration_withholds_the_revision(repository: Path) -> None:
    """`.gitignore`가 가린 `PYPROJECT.TOML`도 라이브러리 판정을 바꾸는 입력이라 HEAD를 싣지 않는다."""
    write(repository, ".gitignore", "PYPROJECT.TOML\n")
    head = commit(repository)
    assert graph_document(repository)["revision"] == head
    write(repository, "PYPROJECT.TOML", PACKAGED)
    assert git(repository, "status", "--porcelain") == ""
    document = graph_document(repository)
    assert document.get("revision") is None
    assert len(untracked_limitations(document)) == 1


# ------------------------------------------------------------------ M06: 가상 환경 표식


@pytest.fixture
def packaged_build(repository: Path) -> Path:
    """`build` 패키지를 추적하고 `build/pyvenv.cfg`와 `venv/`만 무시하는 저장소다.

    Args:
        repository: 기본 합성 저장소.

    Returns:
        저장소 루트.
    """
    write(repository, "build/__init__.py", "")
    write(repository, "build/defs.py", "def value():\n    return 1\n")
    write(repository, ".gitignore", "build/pyvenv.cfg\nvenv/\n")
    return repository


def test_ignored_environment_marker_withholds_the_revision(packaged_build: Path) -> None:
    """무시된 `build/pyvenv.cfg`가 커밋된 `build` 패키지를 분석에서 빼면 그 그래프는 HEAD의 그래프가 아니다."""
    head = commit(packaged_build)
    clean = graph_document(packaged_build)
    assert clean["revision"] == head
    assert "build/defs.py#value" in build_nodes(clean)
    write(packaged_build, "build/pyvenv.cfg", "")
    assert git(packaged_build, "status", "--porcelain") == ""
    hidden = graph_document(packaged_build)
    assert build_nodes(hidden) == []
    assert hidden.get("revision") is None
    assert [text.split(" analyzed files")[0] for text in untracked_limitations(hidden)] == ["revision-unverified: 1"]


def test_ordinary_ignored_environment_keeps_the_revision(packaged_build: Path) -> None:
    """추적하는 파이썬 파일이 없는 보통의 가상 환경은 HEAD에도 없는 디렉터리라 revision을 막지 않는다."""
    head = commit(packaged_build)
    write(packaged_build, "venv/pyvenv.cfg", "home = /usr/bin\n")
    write(packaged_build, "venv/lib/site.py", "x = 1\n")
    assert git(packaged_build, "status", "--porcelain") == ""
    document = graph_document(packaged_build)
    assert document["revision"] == head
    assert "build/defs.py#value" in build_nodes(document)
    assert not untracked_limitations(document)


def test_tracked_environment_marker_keeps_the_revision(packaged_build: Path) -> None:
    """표식을 추적하면 HEAD를 펼친 곳도 같은 디렉터리를 건너뛰므로 revision을 싣는다."""
    write(packaged_build, ".gitignore", "venv/\n")
    write(packaged_build, "build/pyvenv.cfg", "")
    head = commit(packaged_build)
    document = graph_document(packaged_build)
    assert build_nodes(document) == []
    assert document["revision"] == head
    assert not untracked_limitations(document)


@pytest.mark.parametrize(
    ("markers", "tracked", "expected"),
    [
        (["build"], {"build/__init__.py", "build/defs.py"}, 1),
        (["build"], {"build/__init__.py", "build/pyvenv.cfg"}, 0),
        (["venv"], {"app.py"}, 0),
        (["build"], {"builder/x.py", "build/notes.cfg"}, 0),
        (["build", "pkg/env"], {"build/a.py", "pkg/env/lib/b.py"}, 2),
        ([], {"build/a.py"}, 0),
    ],
    ids=["hides-tracked-source", "tracked-marker", "nothing-tracked", "prefix-only", "two-directories", "no-marker"],
)
def test_hiding_markers_counts_untracked_markers_over_tracked_sources(
    markers: list[str], tracked: set[str], expected: int
) -> None:
    """추적하지 않는 표식이 추적하는 파이썬 파일을 가린 디렉터리만 센다."""
    files = [EnvironmentMarker(f"{directory}/pyvenv.cfg") for directory in markers]
    assert revision_module._hiding_markers(files, frozenset(tracked)) == expected


def test_index_summary_keeps_markers_and_case_variants() -> None:
    """인덱스 요약은 가상 환경 표식과 대소문자만 다른 설정 파일을 실제 철자로 남긴다."""
    object_id = b"1" * 40
    listing = b"".join(
        b"H 100644 " + object_id + b" 0\t" + path + b"\0"
        for path in (b"app.py", b"PYPROJECT.TOML", b"build/pyvenv.cfg", b"docs/guide.md", b"Setup.Cfg")
    )
    summary = revision_module._scan_index(listing)
    assert summary.tracked == frozenset({"app.py", "PYPROJECT.TOML", "build/pyvenv.cfg", "Setup.Cfg"})
