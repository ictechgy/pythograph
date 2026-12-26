"""병렬 리뷰(2026-12-26) 회귀: change-impact 캡처·revision 판독·입출력 상한이 분석한 입력과 어긋난 근거를 내지 않는다.

건너뛰기 이름의 실제 패키지 안 누락, 두 번 읽기의 누락 비교, rename 후보 짝짓기, POSIX 파일 이름, 부모 저장소로
올라가는 git, assume-unchanged·skip-worktree·무시된 분석 파일, 대체 참조, git 출력 상한, UTF-8 바이트·UTF-16 단위
상한을 합성 저장소로 고정한다.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
from pathlib import Path

import pytest

from pythograph.cli.common import InputError
from pythograph.exchange import document as document_module
from pythograph.exchange.document import DocumentLimitError, encode_document, utf16_length
from pythograph.graph import change as change_module
from pythograph.graph import revision as revision_module
from pythograph.graph import roots as roots_module
from pythograph.graph.change import (
    Capture,
    _folded,
    _omission,
    _same_input,
    analyze_change,
    capture,
    changed_files,
)
from pythograph.graph.roots import RootsError, collect_roots
from pythograph.graph.traversal import TraversalRequest
from pythograph.source.project import SourceOmission
from tests.conftest import GENERATED_AT, SYMLINKS, run_cli

#: POSIX에서만 만들 수 있는 파일 이름을 쓰는 테스트 표시다.
POSIX_NAMES = pytest.mark.skipif(os.name == "nt", reason="Windows cannot create these file names")


def git(root: Path, *args: str) -> str:
    """합성 fixture 저장소에서만 git을 실행한다.

    Args:
        root: 저장소 루트.
        args: git 인자.

    Returns:
        표준 출력.
    """
    return subprocess.check_output(["git", "-c", "core.hooksPath=", "-C", str(root), *args], text=True).strip()


def write(root: Path, path: str, text: str) -> None:
    """프로젝트 상대 파일을 쓴다.

    Args:
        root: 저장소 루트.
        path: 상대 경로.
        text: 내용.
    """
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    """닫힌 세계 `bound` 양성(모듈 함수 `store`)을 가진 합성 저장소다.

    Args:
        tmp_path: pytest 임시 디렉터리.

    Returns:
        저장소 루트(realpath).
    """
    root = (tmp_path / "repo").resolve()
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "core.autocrlf", "false")
    git(root, "config", "user.name", "Fixture")
    git(root, "config", "user.email", "fixture@example.invalid")
    write(root, "repos.py", "class Repo:\n    def save(self):\n        return 1\n")
    write(
        root,
        "app.py",
        "from repos import Repo\ndef store(repo):\n    return repo.save()\n"
        "def main():\n    def inner(repo):\n        return repo.save()\n"
        "    inner(Repo())\n    return store(Repo())\n",
    )
    return root


def commit(root: Path) -> str:
    """작업 트리를 커밋하고 커밋 id를 돌려준다.

    Args:
        root: 저장소 루트.

    Returns:
        HEAD 커밋 id.
    """
    git(root, "add", ".")
    git(root, "commit", "-qm", "fixture")
    return git(root, "rev-parse", "HEAD")


def bound_candidates(root: Path) -> dict[str, str]:
    """`--dispatch bound` 변경 분석의 after 후보를 id → 근거로 돌려준다.

    Args:
        root: 저장소 루트.

    Returns:
        후보 id → evidence.
    """
    request = TraversalRequest((), "dependents", 8, 1000, "bound")
    result = analyze_change(root, "HEAD", None, request)
    after = result["after"]
    assert isinstance(after, dict)
    return {row["id"]: row["evidence"] for row in after["reviewCandidates"]}


# ------------------------------------------------------------------ 캡처 누락


@pytest.mark.parametrize(
    ("listed", "unread", "expected"),
    [
        ({"build/__init__.py"}, set(), True),
        (set(), set(), False),
        ({"build/__init__.py", "build/pyvenv.cfg"}, set(), False),
        (set(), {"build/__init__.py"}, True),
        ({"build/__INIT__.py"}, set(), True),
        (set(), {"build/__Init__.py"}, True),
        ({"build/__init__.py", "build/PYVENV.CFG"}, set(), True),
    ],
    ids=[
        "package",
        "not-a-package",
        "virtual-environment",
        "marker-unread",
        "marker-other-case",
        "unread-marker-other-case",
        "environment-other-case",
    ],
)
def test_omission_inside_a_skipped_name_follows_the_package_rule(
    listed: set[str], unread: set[str], expected: bool
) -> None:
    """건너뛰기 이름(`build`)의 디렉터리도 실제 패키지면 그래프가 들어가므로 그 안의 링크는 소스를 가릴 수 있다."""
    found = _omission(("build/hidden.py", "symlink", None), _folded(frozenset(listed)), _folded(frozenset(unread)))
    assert found == SourceOmission("build/hidden.py", "symlink", expected)
    listed_modules = _folded(frozenset({"node_modules/__init__.py"}))
    never = _omission(("node_modules/hidden.py", "symlink", None), listed_modules)
    assert never.may_hide_source is False


@SYMLINKS
def test_package_marker_in_another_case_keeps_program_evidence_open(repository: Path) -> None:
    """`build/__INIT__.py`는 대소문자를 가리지 않는 파일 시스템에서 패키지 표식으로 열린다.

    일반 그래프가 그 디렉터리에 들어가 `scanIncomplete`를 세는 환경에서 change-impact만 누락 가능성을 지우면 모듈
    함수 `store`가 `bound`로 올라간다. 표식 철자가 모호하면 어느 파일 시스템에서나 누락 가능성을 남긴다.
    """
    write(repository, "build/__INIT__.py", "")
    (repository / "build" / "hidden.py").symlink_to("absent-fixture.py")
    commit(repository)
    for captured in (capture(repository), capture(repository, "HEAD")):
        assert [(item.path, item.may_hide_source) for item in captured.omissions] == [("build/hidden.py", True)]
    write(repository, "repos.py", "class Repo:\n    def save(self):\n        return 2\n")
    found = bound_candidates(repository)
    assert "app.py#store" not in found
    assert found["app.py#main.inner"] == "bound"


@SYMLINKS
def test_link_inside_a_real_package_keeps_program_evidence_open(repository: Path) -> None:
    """`build/__init__.py`가 있는 패키지 안의 소스 링크는 일반 그래프처럼 모듈 함수의 `bound` 승격을 막는다."""
    write(repository, "build/__init__.py", "")
    (repository / "build" / "hidden.py").symlink_to("absent-fixture.py")
    commit(repository)
    write(repository, "repos.py", "class Repo:\n    def save(self):\n        return 2\n")
    captured = capture(repository)
    assert [(item.path, item.may_hide_source) for item in captured.omissions] == [("build/hidden.py", True)]
    found = bound_candidates(repository)
    assert "app.py#store" not in found
    # 함수 안에서 닫힌 지역 흐름은 누락과 무관하게 남는다(후보가 아예 없어서 통과하는 것이 아니다).
    assert found["app.py#main.inner"] == "bound"


@SYMLINKS
def test_link_inside_a_plain_build_directory_stays_closed(repository: Path) -> None:
    """패키지가 아닌 `build/` 안의 링크는 그래프가 들어가지 않는 자리라 닫힌 세계 근거를 지우지 않는다."""
    write(repository, "build/notes.txt", "x\n")
    (repository / "build" / "hidden.py").symlink_to("absent-fixture.py")
    commit(repository)
    write(repository, "repos.py", "class Repo:\n    def save(self):\n        return 2\n")
    assert [item.may_hide_source for item in capture(repository).omissions] == [False]
    found = bound_candidates(repository)
    assert found["app.py#store"] == "bound"
    assert found["app.py#main.inner"] == "bound"


def test_stability_check_compares_omissions() -> None:
    """두 번 읽은 작업 트리는 내용 해시가 같아도 누락 목록이 다르면 흔들린 입력이다."""
    plain = Capture({"a.py": b"x"}, "sha256:same", None, ())
    hidden = Capture({"a.py": b"x"}, "sha256:same", None, (SourceOmission("hidden.py", "symlink", True),))
    reason = Capture({"a.py": b"x"}, "sha256:same", None, (SourceOmission("hidden.py", "non-regular", True),))
    assert _same_input(plain, plain)
    assert _same_input(hidden, Capture({"a.py": b"x"}, "sha256:same", None, hidden.omissions))
    assert not _same_input(plain, hidden)
    assert not _same_input(hidden, reason)
    assert not _same_input(plain, Capture({"a.py": b"y"}, "sha256:other", None, ()))


def test_working_tree_change_between_reads_is_refused(repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """작업 트리 재확인에서 누락만 달라져도 분석하지 않고 다시 시도하라고 알린다."""
    commit(repository)
    original = change_module.capture
    calls = 0

    def drifting(root: Path, revision: str | None = None) -> Capture:
        """세 번째 캡처(재확인)에만 소스를 가릴 수 있는 누락을 더한다."""
        nonlocal calls
        calls += 1
        found = original(root, revision)
        if calls < 3:
            return found
        extra = (*found.omissions, SourceOmission("hidden.py", "symlink", True))
        return Capture(found.files, found.digest, found.revision, extra, found.others)

    monkeypatch.setattr(change_module, "capture", drifting)
    with pytest.raises(InputError, match="working tree changed during capture"):
        analyze_change(repository, "HEAD", None, TraversalRequest((), "dependents", 8, 1000, "direct"))


# ------------------------------------------------------------------ rename 후보


def snapshot(files: dict[str, bytes]) -> Capture:
    """파일만 가진 캡처를 만든다.

    Args:
        files: 경로 → 바이트.

    Returns:
        캡처.
    """
    return Capture(files, "sha256:x", None, ())


def candidates(before: dict[str, bytes], after: dict[str, bytes]) -> dict[str, str | None]:
    """추가 행의 rename 후보를 경로 → 후보로 돌려준다.

    Args:
        before: 이전 파일.
        after: 이후 파일.

    Returns:
        추가 경로 → `renameCandidateFrom`(없으면 None).
    """
    rows = changed_files(snapshot(before), snapshot(after))
    return {row["path"]: row.get("renameCandidateFrom") for row in rows if row["status"] == "added"}


def test_rename_candidates_are_unique_one_to_one_pairs() -> None:
    """같은 내용의 삭제 하나와 추가 하나만 rename 후보다. 삭제 하나를 여러 추가에 배정하지 않는다."""
    assert candidates({"a.py": b"x"}, {"b.py": b"x"}) == {"b.py": "a.py"}
    assert candidates({"a.py": b"x"}, {"b.py": b"x", "c.py": b"x"}) == {"b.py": None, "c.py": None}
    assert candidates({"a.py": b"x", "d.py": b"x"}, {"b.py": b"x"}) == {"b.py": None}
    assert candidates({"a.py": b"x", "d.py": b"x"}, {"b.py": b"x", "c.py": b"x"}) == {"b.py": None, "c.py": None}
    mixed = candidates({"a.py": b"x", "k.py": b"y"}, {"b.py": b"x", "l.py": b"y", "m.py": b"z"})
    assert mixed == {"b.py": "a.py", "l.py": "k.py", "m.py": None}


def test_rename_grouping_looks_at_each_row_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """rename 후보 탐색은 추가 행마다 모든 삭제 행을 다시 훑지 않는다(행 수에 선형)."""
    count = 400
    before = {f"old_{index}.py": f"v{index}".encode() for index in range(count)}
    after = {f"new_{index}.py": f"v{index}".encode() for index in range(count)}
    calls = 0
    original = change_module._identity

    def counting(value: Capture, path: str) -> object:
        """신원 조회 횟수를 센다."""
        nonlocal calls
        calls += 1
        return original(value, path)

    monkeypatch.setattr(change_module, "_identity", counting)
    rows = changed_files(snapshot(before), snapshot(after))
    assert sum("renameCandidateFrom" in row for row in rows) == count
    # 경로마다 양쪽 신원 한 번씩(바뀜 판정)과 바뀐 행마다 한 번(짝짓기)이다.
    assert calls <= 3 * 2 * count


# ------------------------------------------------------------------ 경로 철자


@POSIX_NAMES
def test_posix_file_names_that_windows_reserves_are_captured(repository: Path) -> None:
    """`aux.py`·`con.py`·`a:b.md`는 POSIX의 보통 이름이다. 그런 파일 하나 때문에 캡처 전체가 실패하지 않는다."""
    write(repository, "utils/aux.py", "def helper():\n    return 1\n")
    write(repository, "con.py", "VALUE = 1\n")
    write(repository, "notes/a:b.md", "x\n")
    commit(repository)
    captured = capture(repository, "HEAD")
    assert {"utils/aux.py", "con.py"} <= set(captured.files)
    assert "notes/a:b.md" in captured.others
    write(repository, "utils/aux.py", "def helper():\n    return 2\n")
    result = analyze_change(repository, "HEAD", None, TraversalRequest((), "dependents", 8, 1000, "direct"))
    assert [row["path"] for row in result["changes"]] == ["utils/aux.py"]  # type: ignore[union-attr]


@POSIX_NAMES
def test_root_level_colon_names_behave_like_nested_ones(repository: Path) -> None:
    """루트의 `a:b.md`·`a:b.py`도 `notes/a:b.md`처럼 캡처·읽기·임시 디렉터리 쓰기를 같은 판정으로 지난다.

    드라이브 철자는 Windows에서만 다른 위치를 가리킨다. POSIX에서 루트의 `a:b.md`가 누락·삭제로, `a:b.py`가 종료 2로
    끝나면 중첩 경로의 같은 이름과 결과가 달라진다.
    """
    write(repository, "a:b.md", "x\n")
    write(repository, "a:b.py", "def colon():\n    return 1\n")
    write(repository, "notes/a:b.md", "x\n")
    commit(repository)
    for captured in (capture(repository), capture(repository, "HEAD")):
        assert captured.omissions == ()
        assert "a:b.py" in captured.files
        assert {"a:b.md", "notes/a:b.md"} <= set(captured.others)
    result = analyze_change(repository, "HEAD", None, TraversalRequest((), "dependents", 8, 1000, "direct"))
    assert result["changes"] == []
    write(repository, "a:b.py", "def colon():\n    return 2\n")
    result = analyze_change(repository, "HEAD", None, TraversalRequest((), "dependents", 8, 1000, "direct"))
    assert [row["path"] for row in result["changes"]] == ["a:b.py"]  # type: ignore[union-attr]


def test_unreadable_spellings_are_one_omission_on_every_platform() -> None:
    """`Project`가 읽지 않는 철자(역슬래시)는 캡처 전체를 실패시키지 않고 그 파일만 `unsupported-path` 누락이다."""
    state = change_module._CaptureState()
    metadata = ["100644", "blob", "1" * 40, "3"]
    change_module._capture_row(Path("."), "f" * 40, metadata, "notes/a\\b.py", state)
    assert state.files == {} and state.pending == {}
    assert state.omissions == [("notes/a\\b.py", "unsupported-path", None)]


def test_windows_aliases_become_per_file_omissions_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows에서는 풀어 쓸 수 없는 철자의 파일만 누락으로 남긴다(소스 이름이면 소스를 가릴 수 있다)."""
    monkeypatch.setattr(change_module, "_REJECT_WINDOWS_ALIASES", True)
    state = change_module._CaptureState()
    metadata = ["100644", "blob", "1" * 40, "3"]
    for path in ("utils/aux.py", "notes/a:b.md", "trailing./x.py"):
        change_module._capture_row(Path("."), "f" * 40, metadata, path, state)
    assert state.files == {} and state.pending == {} and state.others == {}
    found = [_omission(raw) for raw in state.omissions]
    assert found == [
        SourceOmission("utils/aux.py", "unsupported-path", True),
        SourceOmission("notes/a:b.md", "unsupported-path", False),
        SourceOmission("trailing./x.py", "unsupported-path", True),
    ]


@pytest.mark.parametrize("path", ["a/../b.py", "a//b.py", ".git/config", "x/.GIT/y.py", "bell\x07.py", ""])
def test_escaping_paths_fail_the_capture_and_name_the_path(path: str) -> None:
    """경로 탈출·`.git`·제어 문자는 어느 플랫폼에서나 캡처 전체를 실패시키고, 오류 문구가 그 경로를 가리킨다."""
    with pytest.raises(InputError) as raised:
        change_module._capture_row(
            Path("."), "f" * 40, ["100644", "blob", "1" * 40, "3"], path, change_module._CaptureState()
        )
    assert repr(path) in str(raised.value)


# ------------------------------------------------------------------ 저장소 루트


def test_git_does_not_climb_to_an_enclosing_repository(repository: Path) -> None:
    """빈 `.git` 아래에서 git은 부모 저장소를 찾아 올라간다. 그 저장소의 HEAD·내용을 이 프로젝트 것으로 쓰지 않는다."""
    write(repository, "sub/inner.py", "def inner():\n    return 1\n")
    commit(repository)
    child = repository / "sub"
    (child / ".git").mkdir()
    reading = revision_module.read_git_revision(child)
    assert reading == revision_module.GitRevision(None, revision_module.FOREIGN_ROOT_LIMITATION)
    with pytest.raises(InputError, match="Git repository root"):
        capture(child, "HEAD")
    with pytest.raises(InputError, match="Git repository root"):
        capture(child)


# ------------------------------------------------------------------ revision


def test_clean_repository_records_head(repository: Path) -> None:
    """깨끗한 저장소는 분석 파일 목록을 줘도 HEAD를 싣는다."""
    head = commit(repository)
    assert revision_module.read_git_revision(repository, ["app.py", "repos.py"]) == revision_module.GitRevision(head)


@pytest.mark.parametrize("flag", ["--assume-unchanged", "--skip-worktree"])
def test_hidden_index_flags_withhold_the_revision(repository: Path, flag: str) -> None:
    """assume-unchanged·skip-worktree 파일은 고쳐도 status가 깨끗하다. HEAD를 분석한 소스로 싣지 않는다."""
    commit(repository)
    git(repository, "update-index", flag, "app.py")
    write(repository, "app.py", "from repos import Repo\ndef changed(repo):\n    return repo.save()\n")
    assert git(repository, "status", "--porcelain") == ""
    reading = revision_module.read_git_revision(repository, ["app.py", "repos.py"])
    assert reading.revision is None
    assert reading.limitation is not None
    assert reading.limitation.startswith("revision-unverified: 1 index entries are marked")


def test_ignored_analyzed_file_withholds_the_revision(repository: Path) -> None:
    """`.gitignore`가 가린 파이썬 파일은 분석은 되지만 커밋에 없다. CLI는 revision 없이 이유를 한계로 남긴다."""
    write(repository, ".gitignore", "gen.py\n")
    head = commit(repository)
    write(repository, "gen.py", "def ignored():\n    return 1\n")
    assert git(repository, "status", "--porcelain") == ""
    assert revision_module.read_git_revision(repository, ["app.py", "repos.py"]).revision == head
    reading = revision_module.read_git_revision(repository, ["app.py", "gen.py", "repos.py"])
    assert reading.revision is None
    assert reading.limitation is not None and "1 analyzed files" in reading.limitation
    code, out, err = run_cli(["graph", "--project", str(repository), "--generated-at", GENERATED_AT])
    assert code == 0, err
    document = json.loads(out)
    assert "revision" not in document or document["revision"] is None
    assert any("are not tracked by git" in text for text in document["limitations"])


def test_ignored_project_configuration_withholds_the_revision(repository: Path) -> None:
    """`.gitignore`가 가린 `pyproject.toml`도 그래프를 바꾼다(라이브러리 판정). 그런 트리는 HEAD가 분석한 입력이 아니다."""
    write(repository, ".gitignore", "pyproject.toml\nsetup.cfg\n")
    head = commit(repository)
    code, out, err = run_cli(["graph", "--project", str(repository), "--generated-at", GENERATED_AT])
    assert code == 0, err
    assert json.loads(out)["revision"] == head
    write(repository, "pyproject.toml", '[project]\nname = "fixture"\nversion = "1"\n')
    assert git(repository, "status", "--porcelain") == ""
    code, out, err = run_cli(["graph", "--project", str(repository), "--generated-at", GENERATED_AT])
    assert code == 0, err
    document = json.loads(out)
    assert document.get("revision") is None
    assert any(
        text.startswith("revision-unverified: 1 analyzed files") and "are not tracked by git" in text
        for text in document["limitations"]
    )
    # 추적하는 설정 파일은 깨끗하면 그대로 HEAD를 싣는다(하위 디렉터리의 같은 이름은 루트 설정이 아니다).
    write(repository, ".gitignore", "")
    tracked = commit(repository)
    code, out, err = run_cli(["graph", "--project", str(repository), "--generated-at", GENERATED_AT])
    assert code == 0, err
    assert json.loads(out)["revision"] == tracked


def test_replace_references_are_not_followed(repository: Path) -> None:
    """대체 참조(`git replace`)가 있어도 같은 커밋 id는 같은 내용이다."""
    first = commit(repository)
    write(repository, "app.py", "from repos import Repo\ndef replaced(repo):\n    return repo.save()\n")
    second = commit(repository)
    expected = capture(repository, second).files["app.py"]
    git(repository, "replace", second, first)
    assert "replaced" not in git(repository, "show", f"{second}:app.py")  # 보통의 git은 대체 커밋을 읽는다.
    captured = capture(repository, second)
    assert captured.files["app.py"] == expected
    assert b"replaced" in captured.files["app.py"]


def test_git_environment_and_configuration_are_isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """모든 git 호출은 대체 참조·전송 프로토콜을 끈 환경과 설정으로 실행한다."""
    seen: list[tuple[list[str], dict[str, str]]] = []

    def record(command: list[str], _project: Path, environment: dict[str, str]) -> None:
        """받은 인자와 환경을 기록하고 실행하지 않는다."""
        seen.append((command, environment))

    monkeypatch.setattr(revision_module, "_run_git_process", record)
    assert revision_module._run_git("git", tmp_path, "status") is None
    command, environment = seen[0]
    assert environment["GIT_NO_REPLACE_OBJECTS"] == "1"
    assert environment["GIT_ALLOW_PROTOCOL"] == ""
    assert environment["GIT_NO_LAZY_FETCH"] == "1"
    pairs = [command[index + 1] for index, item in enumerate(command) if item == "-c"]
    assert "protocol.allow=never" in pairs and "core.fsmonitor=false" in pairs


def test_git_output_over_the_budget_withholds_the_revision(repository: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """git 출력이 조회 예산을 넘으면 읽기를 멈추고 revision 없이 이유를 알린다(목록을 통째로 담지 않는다)."""
    head = commit(repository)
    assert revision_module.read_git_revision(repository).revision == head
    monkeypatch.setattr(revision_module, "MAX_REVISION_OUTPUT_BYTES", 16)
    reading = revision_module.read_git_revision(repository)
    assert reading == revision_module.GitRevision(None, revision_module.OUTPUT_BUDGET_LIMITATION)


def test_index_listing_is_summarized_entry_by_entry() -> None:
    """인덱스 목록에서 gitlink·숨김 표시·추적하는 파이썬 파일만 추린다(표시 없는 옛 형식도 읽는다)."""
    object_id = b"1" * 40
    listing = b"".join(
        [
            b"H 100644 " + object_id + b" 0\tapp.py\0",
            b"h 100644 " + object_id + b" 0\tassumed.py\0",
            b"S 100644 " + object_id + b" 0\tskipped.txt\0",
            b"s 100644 " + object_id + b" 0\tboth.py\0",
            b"H 160000 " + object_id + b" 0\tvendor/lib\0",
            b"M 160000 " + object_id + b" 1\tconflict\0",
            b"M 160000 " + object_id + b" 2\tconflict\0",
            b"100644 " + object_id + b" 0\told format.py\0",
            b"malformed entry without a tab\0",
        ]
    )
    summary = revision_module._scan_index(listing)
    assert summary.gitlinks == 2
    assert summary.flagged == 3
    assert summary.tracked == frozenset({"app.py", "assumed.py", "both.py", "old format.py"})
    assert revision_module._scan_index(b"") == revision_module._IndexSummary(0, 0, frozenset())


# ------------------------------------------------------------------ 입출력 상한


def test_output_limit_counts_utf16_code_units(monkeypatch: pytest.MonkeyPatch) -> None:
    """출력 상한은 소비자(isthmus)가 재는 UTF-16 코드 단위다. U+FFFF를 넘는 문자는 2로 센다."""
    assert utf16_length("abc") == 3
    assert utf16_length("한글") == 2
    assert utf16_length("a😀한𝄞") == 6
    emoji = {"k": "😀"}
    korean = {"k": "한"}
    length = len(json.dumps(emoji, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    monkeypatch.setattr(document_module, "MAX_OUTPUT_LENGTH", length)
    assert len(encode_document(korean)) == length
    with pytest.raises(DocumentLimitError, match="UTF-16"):
        encode_document(emoji)
    monkeypatch.setattr(document_module, "MAX_OUTPUT_LENGTH", length + 1)
    assert utf16_length(encode_document(emoji)) == length + 1


def test_roots_input_limit_counts_utf8_bytes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """`--roots-from` 상한은 파일·표준 입력 모두 UTF-8 바이트다. 문자 수로는 상한 안이어도 바이트로 넘으면 거부한다."""
    text = json.dumps(["한"], ensure_ascii=False)
    assert (len(text), len(text.encode())) == (5, 7)
    source = tmp_path / "roots.json"
    source.write_bytes(text.encode())
    monkeypatch.setattr(roots_module, "MAX_ROOTS_INPUT", 7)
    assert collect_roots([], str(source), None) == ("한",)
    assert collect_roots([], "-", io.StringIO(text)) == ("한",)
    assert collect_roots([], "-", io.TextIOWrapper(io.BytesIO(text.encode()), encoding="utf-8")) == ("한",)
    monkeypatch.setattr(roots_module, "MAX_ROOTS_INPUT", 5)
    for stdin in (None, io.StringIO(text), io.TextIOWrapper(io.BytesIO(text.encode()), encoding="utf-8")):
        with pytest.raises(RootsError, match="larger than 16 MiB"):
            collect_roots([], str(source) if stdin is None else "-", stdin)


def test_roots_input_is_decoded_strictly(tmp_path: Path) -> None:
    """UTF-8이 아닌 바이트는 파일·표준 입력 모두 읽지 못한 입력이다(서러게이트로 지나가지 않는다)."""
    source = tmp_path / "roots.json"
    source.write_bytes(b'["caf\xe9"]')
    with pytest.raises(RootsError, match="could not be read as UTF-8"):
        collect_roots([], str(source), None)
    stdin = io.TextIOWrapper(io.BytesIO(b'["caf\xe9"]'), encoding="utf-8", errors="surrogateescape")
    with pytest.raises(RootsError, match="could not be read as UTF-8"):
        collect_roots([], "-", stdin)
