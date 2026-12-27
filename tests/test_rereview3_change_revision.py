"""PR #38 3차 재검토 회귀(M06): 가상 환경 표식을 디렉터리 목록의 실제 철자로 Git 인덱스와 대조한다.

대소문자를 가리지 않는 파일 시스템(macOS·Windows 기본)에서는 `build/PYVENV.CFG`도 `build/pyvenv.cfg`로 열려 `build`를
가상 환경으로 본다. 물은 이름(`pyvenv.cfg`)으로 인덱스와 대조하면 추적하는 `build/PYVENV.CFG`를 추적하지 않는 파일로
세어 깨끗한 작업 트리의 revision을 뺀다. 대소문자를 가리는 파일 시스템에서는 `PYVENV.CFG`가 표식이 아니므로, 같은
저장소에서 두 환경이 각각 맞는 답을 내는지 함께 고정한다.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pythograph.graph import revision as revision_module
from pythograph.source import project as project_module
from pythograph.source.project import EnvironmentMarker, Project
from tests.test_rereview2_change_revision import build_nodes, graph_document, untracked_limitations
from tests.test_review_change_revision import commit, git, repository, write

__all__ = ["repository"]


def folds_case(directory: Path) -> bool:
    """디렉터리가 대소문자만 다른 이름을 같은 파일로 여는지 본다.

    Args:
        directory: 이미 있는 디렉터리.

    Returns:
        대소문자를 가리지 않으면 True.
    """
    (directory / "CaseProbe.txt").write_text("", encoding="utf-8")
    try:
        return (directory / "caseprobe.txt").exists()
    finally:
        (directory / "CaseProbe.txt").unlink()


@pytest.fixture
def upper_marker(repository: Path) -> Path:
    """`build` 패키지와 대문자 철자의 표식 `build/PYVENV.CFG`를 가진 저장소다(아직 커밋하지 않았다).

    Args:
        repository: 기본 합성 저장소.

    Returns:
        저장소 루트.
    """
    write(repository, "build/__init__.py", "")
    write(repository, "build/defs.py", "def value():\n    return 1\n")
    write(repository, "build/PYVENV.CFG", "")
    return repository


def test_tracked_marker_in_another_case_keeps_the_revision(upper_marker: Path) -> None:
    """추적하는 `build/PYVENV.CFG`와 깨끗한 작업 트리는 어느 파일 시스템에서나 HEAD를 싣는다."""
    head = commit(upper_marker)
    assert git(upper_marker, "status", "--porcelain") == ""
    document = graph_document(upper_marker)
    assert document["revision"] == head
    assert not untracked_limitations(document)
    # 대소문자를 가리지 않으면 표식이라 `build`를 건너뛰고, 가리면 표식이 아니라 패키지로 읽는다.
    expected = [] if folds_case(upper_marker) else ["build/defs.py#value"]
    assert [node for node in build_nodes(document) if node.endswith("#value")] == expected


def test_ignored_marker_in_another_case_withholds_the_revision(upper_marker: Path) -> None:
    """무시된 `build/PYVENV.CFG`가 커밋된 `build` 패키지를 분석에서 빼면 HEAD를 싣지 않는다.

    대소문자를 가리는 파일 시스템에서는 그 파일이 표식이 아니라 분석이 달라지지 않으므로 HEAD를 싣는다.
    """
    write(upper_marker, ".gitignore", "build/PYVENV.CFG\n")
    head = commit(upper_marker)
    assert git(upper_marker, "status", "--porcelain") == ""
    document = graph_document(upper_marker)
    if folds_case(upper_marker):
        assert build_nodes(document) == []
        assert document.get("revision") is None
        assert len(untracked_limitations(document)) == 1
    else:
        assert "build/defs.py#value" in build_nodes(document)
        assert document["revision"] == head


def test_project_records_the_marker_in_its_real_spelling(upper_marker: Path) -> None:
    """순회는 표식 파일을 물은 이름이 아니라 디렉터리 목록의 실제 이름으로 남긴다."""
    project = Project.open(upper_marker)
    files = project.python_files()
    if folds_case(upper_marker):
        assert project.environment_markers == {"build": EnvironmentMarker("build/PYVENV.CFG", True)}
        assert "build/defs.py" not in files
    else:
        assert project.environment_markers == {}
        assert "build/defs.py" in files


def test_exact_marker_spelling_reports_the_file_system(repository: Path) -> None:
    """정확한 철자의 표식은 그 철자로 남기고, 디렉터리가 대소문자를 가리지 않는지도 함께 알린다."""
    write(repository, "build/__init__.py", "")
    write(repository, "build/pyvenv.cfg", "")
    project = Project.open(repository)
    project.python_files()
    expected = EnvironmentMarker("build/pyvenv.cfg", folds_case(repository))
    assert project.environment_markers == {"build": expected}


def test_unlisted_marker_directory_keeps_the_asked_spelling(repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """디렉터리 목록을 다 보지 못하면(순회 상한) 물은 철자 그대로 남긴다(예전 판정과 같다)."""
    write(repository, "build/pyvenv.cfg", "")
    project = Project.open(repository)
    monkeypatch.setattr(project_module, "MAX_SCANNED_ENTRIES", 0)
    assert project._environment_marker("build") == EnvironmentMarker("build/pyvenv.cfg")


@pytest.mark.parametrize(
    ("marker", "tracked", "expected"),
    [
        (EnvironmentMarker("build/PYVENV.CFG", True), {"build/a.py", "build/PYVENV.CFG"}, 0),
        (EnvironmentMarker("build/PYVENV.CFG", True), {"build/a.py"}, 1),
        (EnvironmentMarker("build/PYVENV.CFG", True), {"build/a.py", "build/pyvenv.cfg"}, 0),
        (EnvironmentMarker("build/pyvenv.cfg", True), {"build/a.py", "build/PYVENV.CFG"}, 0),
        (EnvironmentMarker("build/pyvenv.cfg", False), {"build/a.py", "build/PYVENV.CFG"}, 1),
        (EnvironmentMarker("build/pyvenv.cfg", True), {"build/a.py", "other/PYVENV.CFG"}, 1),
        (EnvironmentMarker("pkg/env/Pyvenv.cfg", True), {"pkg/env/lib/b.py", "pkg/env/Pyvenv.cfg"}, 0),
    ],
    ids=[
        "tracked-real-spelling",
        "untracked",
        "index-differs-on-folding-directory",
        "disk-lower-index-upper-folding",
        "case-sensitive-other-file",
        "other-directory",
        "nested-mixed-case",
    ],
)
def test_hiding_markers_compare_the_real_spelling(marker: EnvironmentMarker, tracked: set[str], expected: int) -> None:
    """표식은 실제 철자로 인덱스와 대조한다. 대소문자만 다른 인덱스 철자는 대소문자를 가리지 않는 디렉터리에서만 같은
    파일이다(대소문자를 가리는 곳의 `PYVENV.CFG`는 다른 파일이라 표식을 추적한 것이 아니다)."""
    assert revision_module._hiding_markers([marker], frozenset(tracked)) == expected
