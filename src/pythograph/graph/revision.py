"""분석한 소스의 revision: 프로젝트 루트 git 저장소의 HEAD, 작업 트리가 깨끗할 때만.

작업 트리에 커밋하지 않은 변경·추적하지 않는 파일이 있으면 HEAD는 분석한 소스가 아니므로 싣지 않는다(isthmus trace가
revision이 없는 분석을 `analysis-revision-unknown`으로 드러낸다). 그래프 내용의 신원은 `graphRevision`이 맡는다.

git은 프로젝트 루트에 `.git`이 있을 때만(부모 디렉터리는 찾지 않는다), 선택 잠금·fsmonitor 없이
(`GIT_OPTIONAL_LOCKS=0`, `core.fsmonitor=false` — isthmus capture와 같은 설정) 시간 제한을 두고 실행한다.
git 실행 파일은 PATH의 절대 경로 항목에서만 찾아 그 절대 경로로 실행하고, 실제 위치가 프로젝트 안이거나 현재
디렉터리에 바로 있는 것은 쓰지 않는다(상대 이름 `git`은 Windows에서는 현재 디렉터리의, POSIX에서는 PATH의 빈·상대
항목이 가리키는 프로젝트의 `git`을 먼저 실행할 수 있다). 분석 대상 프로젝트의 코드는 실행하지 않는다. git이 없거나
실패하면 revision을 싣지 않는다.

분석 대상 `.git`(과 사용자·시스템) 설정이 정한 명령도 실행하지 않는다(README "Security"). `.git`째 받은 압축본·사본은
`.git/config`가 정한 filter 드라이버를 git이 stat 캐시가 낡은 파일을 다시 읽을 때 실행하기 때문이다(git(1) SECURITY).
- git 호출마다 바로 앞에서 설정된 filter 드라이버(clean·smudge·process)를 모아 빈 명령과 `required=false`로 덮는다.
  빈 명령은 git이 실행하지 않는다. `--attr-source`는 `.git/info/attributes`를 막지 못해 쓰지 않는다. 서명 확인 표시
  (`log.showSignature`)도 끈다. diff·log 계열 호출은 없으므로 `--no-ext-diff`·`--no-textconv`는 해당이 없다.
- 서브모듈 안에서는 git을 띄우지 않는다. status는 `--ignore-submodules=all`로 돌고, 인덱스에 서브모듈(gitlink)이 있으면
  status를 실행하지 않는다. 서브모듈 작업 트리가 깨끗한지는 그 저장소 자신의 설정을 따라야만 알 수 있고, pythograph는
  서브모듈 디렉터리의 소스도 분석하므로 그때는 revision을 싣지 않는다.
- 덮을 수 없는 드라이버 이름(`=`·제어 문자·UTF-8 아님)이 있으면 다른 git 명령을 실행하지 않는다(fail-closed).
- 부분 clone(promisor 원격)의 빠진 객체를 받는 지연 fetch를 띄우지 않는다. 그 fetch는 저장소 설정의 원격 명령
  (`remote.<이름>.uploadpack`·`core.sshCommand` 등)을 실행한다. 모든 호출에 `GIT_NO_LAZY_FETCH=1`을 주고, 같은 설정
  조회에 promisor 키가 보이면 `--no-lazy-fetch`도 붙인다. 둘 다 git 2.45부터 있고, 옛 git은 환경 변수를 조용히
  무시하지만 모르는 옵션에는 명령을 시작하지 않고 실패한다(fail-closed). promisor 키가 없는 저장소에는 옵션을 붙이지
  않으므로 어느 git에서나 지금처럼 읽는다.
일부러 보지 않거나 막아서 revision을 싣지 못한 세 경우(서브모듈, 덮을 수 없는 드라이버 이름, 지연 fetch 없이 읽지 못한
부분 clone)는 `revision-unverified:` 한계 문구를 함께 돌려준다(막은 사실을 조용히 넘기지 않는다). git-lfs처럼 filter로
정규화되던 파일은 stat 캐시가 낡으면 바뀐 것으로 보여 revision을 싣지 않는다(fail-safe). 나머지 설정(`core.worktree`
등)은 git이 무엇을 보고할지를 정하고 위에서 닫은 경로 밖의 설정은 여전히 믿으므로, revision은 `.git`만큼만 믿을 수
있다.

HEAD가 분석한 소스를 가리키지 않을 수 있는 네 경우도 revision을 싣지 않고 `revision-unverified:`로 알린다.
- git이 찾은 저장소 루트(`rev-parse --show-toplevel`)가 프로젝트 루트가 아니다(빈·깨진 `.git` 아래에서 git이 부모
  저장소를 찾아 올라간 경우). 부모 저장소의 HEAD는 이 프로젝트의 revision이 아니다.
- 인덱스 항목에 assume-unchanged·skip-worktree 표시가 있다. status는 그런 파일의 변경을 보고하지 않는다.
- 분석한 파이썬 파일 가운데 인덱스에 없는 것이 있다(`.gitignore`가 가린 생성 파일). status는 무시된 파일을 보고하지
  않는다.
- git 출력이 조회 예산(`MAX_REVISION_OUTPUT_BYTES`)을 넘었다. 인덱스 목록을 통째로 메모리에 담지 않는다.
`GIT_NO_REPLACE_OBJECTS=1`로 대체 참조(`git replace`)를 따르지 않고, `protocol.allow=never`·`GIT_ALLOW_PROTOCOL=""`로
어떤 전송도 시작하지 못하게 한다.
"""

from __future__ import annotations

import os
import re
import selectors
import stat
import subprocess
import threading
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from pythograph.source.cancel import WAIT_SLICE_SECONDS, Completion, forget_finished_thread, raise_if_cancelled
from pythograph.source.project import ENVIRONMENT_MARKER, EnvironmentMarker
from pythograph.source.text import FORBIDDEN_CHARACTERS

#: git 명령 시간 제한(초)이다.
GIT_TIMEOUT_SECONDS = 60

#: git 자식을 기다리는 대기를 나누는 간격(초)이다. 조각마다 명령 스레드의 취소 표시를 보고(`raise_if_cancelled`),
#: 그만두면 자식을 죽이고 거둔다(`source.syntax.run_on_parse_stack`).
_WAIT_SLICE_SECONDS = WAIT_SLICE_SECONDS

#: revision 조회의 git 호출 하나가 낼 수 있는 stdout·stderr 합산 바이트 상한이다. 넘으면 읽기를 멈추고 revision을
#: 싣지 않는다. 항목당 100바이트 안팎인 `ls-files --stage` 목록으로 수십만 파일까지 받는다. 상한이 없으면 접두사를
#: 압축한 작은 인덱스 하나가 기가바이트 단위의 목록으로 풀려 메모리를 다 쓴다.
MAX_REVISION_OUTPUT_BYTES = 64 * 1024 * 1024

#: 커밋 id 형식(SHA-1 40자, SHA-256 64자)이다.
_OBJECT_ID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")

#: 모든 git 호출(드라이버 조회 포함)에 붙이는 설정이다. fsmonitor 훅과 untracked cache 기록을 끄고(isthmus capture와
#: 같은 설정), log 계열이 서명을 확인하려고 gpg를 실행하지 않게 한다(분석 대상 설정의 명령을 막는 계열 공통 설정).
#: `protocol.allow=never`는 어떤 전송(fetch·clone·서브모듈 갱신)도 시작하지 못하게 한다(읽기 전용 조회에는 필요 없다).
_GIT_CONFIG = (
    "-c",
    "core.fsmonitor=false",
    "-c",
    "core.untrackedCache=false",
    "-c",
    "log.showSignature=false",
    "-c",
    "protocol.allow=never",
)

#: 모든 git 호출에 주는 환경이다. 선택 잠금·프롬프트·지연 fetch를 끄고, 대체 참조(`git replace`)를 따르지 않으며
#: (같은 커밋 id가 다른 내용을 가리키지 않게), 전송 프로토콜 허용 목록을 비운다.
_GIT_ENVIRONMENT = {
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_ALLOW_PROTOCOL": "",
    "LC_ALL": "C",
}

#: 분석용 git 호출마다 먼저 모으는 설정 키다. git이 작업 트리 파일을 읽고 쓸 때 실행하는 filter 드라이버 명령 키와,
#: promisor 원격(부분 clone)을 만드는 키다. 섹션·변수 이름은 소문자로 맞춘 키에 대어 본다.
_SETTING_KEYS = (
    r"^(filter\..*\.(clean|smudge|process)|extensions\.partialclone|remote\.(.*\.)?(promisor|partialclonefilter))$"
)

#: promisor 원격을 만드는 키다. git(promisor-remote.c)은 `extensions.partialClone`, 참인 `remote.<이름>.promisor`, 값과
#: 무관하게 `remote.<이름>.partialCloneFilter`가 있는 원격을 promisor로 쓰고 이름 없는 `remote.promisor`도 받는다. 값은
#: 보지 않는다. 거짓 양성(`promisor = false`)은 지연 fetch를 한 번 더 끌 뿐이다.
_PROMISOR_KEY = re.compile(rb"extensions\.partialclone|remote\.(?:.*\.)?(?:promisor|partialclonefilter)", re.DOTALL)

#: promisor 원격이 있는 저장소의 분석용 호출에 붙이는 전역 옵션이다(git 2.45+, `GIT_NO_LAZY_FETCH=1`과 같다). 이 옵션을
#: 모르는 옛 git은 하위 명령을 시작하기 전에 사용 오류(129)로 끝나므로 환경 변수를 무시하고 지연 fetch를 띄우지 못한다.
_NO_LAZY_FETCH = "--no-lazy-fetch"

#: 드라이버마다 덮는 키와 값이다. 빈 명령은 git이 실행하지 않고(filter 없이 원문을 쓴다), required=false라야
#: "filter 실패"로 끝나지 않는다.
_NEUTRALIZED_KEYS = (("clean", ""), ("smudge", ""), ("process", ""), ("required", "false"))

#: 서브모듈(gitlink) 인덱스 항목의 mode다.
_GITLINK_MODE = b"160000"

#: 덮을 수 없는 드라이버 이름 때문에 git 명령을 실행하지 않았을 때의 한계 문구다. 이름 원문은 싣지 않는다(신뢰하지
#: 않는 설정 값이고 제어 문자가 섞일 수 있다).
FILTER_DRIVER_LIMITATION = (
    "revision-unverified: the git configuration defines a filter driver whose name contains '=', a control "
    "character, or bytes that are not UTF-8, which git cannot be told to skip, so pythograph ran no git command "
    "on the work tree (git config --get-regexp '^filter\\.' lists the drivers; rename or remove that one); "
    "pass --revision to record the analyzed revision"
)

#: promisor 원격이 있는 저장소에서 지연 fetch를 끈 git 명령이 실패했을 때의 한계 문구다(빠진 객체가 필요했거나 git이
#: `--no-lazy-fetch`를 모른다).
LAZY_FETCH_LIMITATION = (
    "revision-unverified: the repository has a promisor remote (a partial clone), so pythograph ran git with lazy "
    "fetching turned off (--no-lazy-fetch, git 2.45 or later), because fetching missing objects would run commands "
    "from the repository's configuration, and git could not read the work tree that way; pass --revision to record "
    "the analyzed revision"
)


#: git이 찾은 저장소 루트가 프로젝트 루트가 아닐 때의 한계 문구다.
FOREIGN_ROOT_LIMITATION = (
    "revision-unverified: git resolved a repository whose work tree root is not the project directory (the "
    "project's .git is empty or broken, so git used an enclosing repository), and that repository's HEAD does not "
    "identify the analyzed source; pass --revision to record the analyzed revision"
)

#: git 출력이 조회 예산을 넘었을 때의 한계 문구다.
OUTPUT_BUDGET_LIMITATION = (
    f"revision-unverified: a git command wrote more than {MAX_REVISION_OUTPUT_BYTES // (1024 * 1024)} MiB while "
    "pythograph checked the work tree (a very large index listing), so pythograph stopped reading it and cannot "
    "tell whether the analyzed source is HEAD; pass --revision to record the analyzed revision"
)


@dataclass(frozen=True)
class GitRevision:
    """revision 판독 결과.

    Attributes:
        revision: 작업 트리가 깨끗할 때의 HEAD 커밋 id, 아니면 None.
        limitation: 작업 트리를 일부러 보지 않아 revision을 싣지 못한 이유(`revision-unverified:` 한계 문구).
            git이 없거나 실패했거나 더러운 트리는 None이다(revision이 없다는 것 자체가 소비자에게 가는 신호다).
    """

    revision: str | None
    limitation: str | None = None


@dataclass(frozen=True)
class _RepositorySettings:
    """분석용 git 호출 하나 바로 앞에서 모은 설정 요약.

    Attributes:
        drivers: 덮을 filter 드라이버 이름(정렬·중복 제거).
        promisor: promisor 원격을 만드는 키가 있는지(부분 clone).
    """

    drivers: tuple[str, ...]
    promisor: bool


class _UnneutralizableDriverError(Exception):
    """`-c`로 덮을 수 없는 filter 드라이버 이름이 설정에 있다(git 명령을 더 실행하지 않는다)."""


class _LazyFetchRefusedError(Exception):
    """promisor 원격이 있는 저장소에서 지연 fetch를 끈 git 명령이 실패했다(git 명령을 더 실행하지 않는다)."""


class _OutputBudgetError(Exception):
    """revision 조회의 git 출력이 `MAX_REVISION_OUTPUT_BYTES`를 넘었다(읽기를 멈추고 자식을 거둔다)."""


class _ForeignRootError(Exception):
    """git이 찾은 저장소 루트가 프로젝트 루트가 아니다(그 저장소의 HEAD는 이 프로젝트의 revision이 아니다)."""


#: 그래프가 프로젝트 루트에서 정해진 이름으로 읽는 설정 파일 이름이다. 라이브러리 판정(`graph.exposure`: `setup.py`,
#: `setup.cfg`, `pyproject.toml`의 `[project]`·`[tool.poetry]`)과 `requires-python` 진단이 읽으므로, 이 파일이
#: 추적되지 않으면(`.gitignore`가 가린 설정) 그래프가 달라져도 HEAD는 같다. 대소문자만 다른 철자(`PYPROJECT.TOML`)도
#: 같은 설정으로 읽으므로 호출하는 쪽이 실제 철자(`Project.root_spellings`)를 넘긴다.
ANALYZED_METADATA = ("pyproject.toml", "setup.cfg", "setup.py")

#: 인덱스 경로(바이트)의 파일 이름을 소문자로 바꿔 비교하는 이름이다(`ANALYZED_METADATA`와 표식).
_METADATA_NAMES = frozenset(name.encode("ascii") for name in (*ANALYZED_METADATA, ENVIRONMENT_MARKER))


@dataclass(frozen=True)
class _IndexSummary:
    """`git ls-files --stage -v -z` 목록에서 revision 판정에 쓰는 것만 추린 요약.

    Attributes:
        gitlinks: 서브모듈(gitlink, mode 160000) 경로 수.
        flagged: assume-unchanged·skip-worktree 표시가 있는 항목 수.
        tracked: 추적하는 분석 대상 경로(`.py`, 그리고 대소문자를 접어 `ANALYZED_METADATA`·`ENVIRONMENT_MARKER` 이름인
            파일. 프로젝트 상대, `/` 구분, 인덱스의 실제 철자).
    """

    gitlinks: int
    flagged: int
    tracked: frozenset[str]


def git_revision(project: Path) -> str | None:
    """작업 트리가 깨끗하면 HEAD 커밋 id를 돌려준다(`read_git_revision`의 revision만).

    Args:
        project: 프로젝트 realpath.

    Returns:
        커밋 id, 저장소가 아니거나 믿을 수 있는 git이 없거나 더럽거나 읽지 못하거나 확인하지 않았으면 None.
    """
    return read_git_revision(project).revision


def read_git_revision(
    project: Path, analyzed: Iterable[str] = (), markers: Iterable[EnvironmentMarker] = ()
) -> GitRevision:
    """작업 트리가 깨끗하면 HEAD 커밋 id를, 일부러 확인하지 않았으면 그 이유를 돌려준다.

    Args:
        project: 프로젝트 realpath.
        analyzed: 분석한 파일(파이썬 소스와 `ANALYZED_METADATA` 설정 파일)의 프로젝트 상대 경로. 인덱스에 없는
            파일이 있으면(무시된 생성 파일·설정) HEAD는 분석한 입력이 아니다.
        markers: 순회가 디렉터리에 들어가지 않게 한 가상 환경 표식 파일(`Project.environment_markers`의 값, 실제
            철자). 표식은 추적하지 않는데 그 아래 파이썬 파일은 추적하면, HEAD를 펼친 곳의 그래프는 그 파일을 읽는다.

    Returns:
        판독 결과. 저장소가 아니거나 믿을 수 있는 git이 없거나 더럽거나 읽지 못하면 revision이 None이다.
    """
    if not os.path.lexists(project / ".git"):
        return GitRevision(None)
    executable = _git_executable(project)
    if executable is None:
        return GitRevision(None)
    try:
        return _clean_head(executable, project, analyzed, markers)
    except _UnneutralizableDriverError:
        return GitRevision(None, FILTER_DRIVER_LIMITATION)
    except _LazyFetchRefusedError:
        return GitRevision(None, LAZY_FETCH_LIMITATION)
    except _OutputBudgetError:
        return GitRevision(None, OUTPUT_BUDGET_LIMITATION)
    except _ForeignRootError:
        return GitRevision(None, FOREIGN_ROOT_LIMITATION)


def _clean_head(
    executable: str, project: Path, analyzed: Iterable[str] = (), markers: Iterable[EnvironmentMarker] = ()
) -> GitRevision:
    """서브모듈·숨김 표시·추적하지 않는 분석 파일이 없으면 작업 트리가 깨끗할 때의 HEAD를 읽는다.

    서브모듈이 있으면 status를 실행하지 않는다. 그 작업 트리를 보려면 git이 서브모듈 저장소 자신의 설정(filter 등)을
    따라야 하는데, 그 설정은 상위 저장소의 드라이버 조회에 보이지 않아 덮을 수 없다. 서브모듈을 건너뛴 status는
    서브모듈 안의 변경을 못 본 채 깨끗하다고 주장하므로 쓰지 않는다(pythograph는 서브모듈 디렉터리도 분석한다).

    status가 깨끗해도 HEAD가 분석한 소스가 아닌 두 경우를 인덱스 목록으로 가린다. assume-unchanged·skip-worktree
    표시가 있는 파일은 고쳐도 status에 나오지 않고, `.gitignore`가 가린 파이썬 파일은 분석은 되지만 커밋에 없다.
    `.gitignore`가 가린 가상 환경 표식은 반대로, 커밋에 있는 파이썬 파일을 분석에서 뺀다(`_hiding_markers`).

    Args:
        executable: git 절대 경로.
        project: 프로젝트 realpath.
        analyzed: 분석한 파이썬 파일의 프로젝트 상대 경로.
        markers: 순회가 디렉터리에 들어가지 않게 한 가상 환경 표식 파일(실제 철자).

    Returns:
        판독 결과.

    Raises:
        _UnneutralizableDriverError: 덮을 수 없는 드라이버 이름이 있다.
        _LazyFetchRefusedError: 부분 clone에서 지연 fetch를 끈 git 명령이 실패했다.
        _OutputBudgetError: git 출력이 조회 예산을 넘었다.
        _ForeignRootError: git이 찾은 저장소 루트가 프로젝트 루트가 아니다.
    """
    index = _git(executable, project, "ls-files", "--stage", "-v", "-z")
    if index is None:
        return GitRevision(None)
    summary = _scan_index(index)
    del index
    if summary.gitlinks:
        return GitRevision(None, _submodule_limitation(summary.gitlinks))
    if summary.flagged:
        return GitRevision(None, _flagged_limitation(summary.flagged))
    head = _head_if_clean(executable, project)
    if head is None:
        return GitRevision(None)
    untracked = sum(1 for path in analyzed if path not in summary.tracked) + _hiding_markers(markers, summary.tracked)
    if untracked:
        return GitRevision(None, _untracked_limitation(untracked))
    return GitRevision(head)


def _hiding_markers(markers: Iterable[EnvironmentMarker], tracked: frozenset[str]) -> int:
    """추적하지 않는 가상 환경 표식이 추적하는 파이썬 파일을 분석에서 뺀 디렉터리 수를 센다.

    `build/__init__.py`·`build/defs.py`는 커밋에 있는데 `build/pyvenv.cfg`만 `.gitignore`가 가리면, 작업 트리의
    그래프는 `build`를 가상 환경으로 보고 건너뛰지만 HEAD를 펼친 곳의 그래프는 그 패키지를 읽는다. status는 무시된
    파일을 보고하지 않으므로 인덱스와 직접 대조한다. 추적하는 파이썬 파일이 그 아래에 없는 보통의 가상 환경은 HEAD에도
    없는 디렉터리라 세지 않는다.

    표식은 디렉터리 목록에서 본 실제 철자로 대조한다. 대소문자를 가리지 않는 파일 시스템에서 추적하는
    `build/PYVENV.CFG`는 `build/pyvenv.cfg`로도 열리지만 인덱스에는 실제 철자로 있다. 그런 디렉터리에서는 인덱스의
    철자가 디스크와 대소문자만 달라도 Git이 같은 파일로 본다(status가 깨끗하다).

    Args:
        markers: 순회가 디렉터리에 들어가지 않게 한 표식 파일(실제 철자).
        tracked: 추적하는 분석 대상 경로(`_IndexSummary.tracked`).

    Returns:
        그런 디렉터리 수(표식 파일 하나가 인덱스에 없는 분석 입력 하나다).
    """
    folded = {path.lower() for path in tracked if path.rpartition("/")[2].lower() == ENVIRONMENT_MARKER}
    hiding = [
        marker.path.rpartition("/")[0] + "/"
        for marker in markers
        if marker.path not in tracked and not (marker.folds_case and marker.path.lower() in folded)
    ]
    if not hiding:
        return 0
    covered = {prefix for path in tracked if path.endswith(".py") for prefix in hiding if path.startswith(prefix)}
    return len(covered)


def _head_if_clean(executable: str, project: Path) -> str | None:
    """작업 트리가 깨끗하면(서브모듈은 보지 않는다) HEAD 커밋 id를 읽는다.

    HEAD와 함께 git이 찾은 저장소 루트를 읽어 프로젝트 루트인지 확인한다. `.git`이 비었거나 깨졌으면 git은 부모
    디렉터리의 저장소를 찾아 올라가므로, 프로젝트와 무관한 커밋을 revision으로 싣지 않게 한다.

    Args:
        executable: git 절대 경로.
        project: 프로젝트 realpath.

    Returns:
        커밋 id, 더럽거나 읽지 못하면 None.

    Raises:
        _UnneutralizableDriverError: 덮을 수 없는 드라이버 이름이 있다.
        _LazyFetchRefusedError: 부분 clone에서 지연 fetch를 끈 git 명령이 실패했다.
        _OutputBudgetError: git 출력이 조회 예산을 넘었다.
        _ForeignRootError: git이 찾은 저장소 루트가 프로젝트 루트가 아니다.
    """
    status = _git(
        executable, project, "status", "--porcelain=v1", "--untracked-files=normal", "--ignore-submodules=all"
    )
    if status is None or status.strip():
        return None
    head = _git(executable, project, "rev-parse", "--show-toplevel", "--verify", "HEAD")
    if head is None or not head.endswith(b"\n"):
        return None
    toplevel, separator, commit = head[:-1].rpartition(b"\n")
    text = commit.decode("ascii", "replace")
    if not separator or not _OBJECT_ID.fullmatch(text):
        return None
    if not is_project_root(toplevel, project):
        raise _ForeignRootError
    return text


def is_project_root(toplevel: bytes, project: Path) -> bool:
    """git이 보고한 저장소 루트(`rev-parse --show-toplevel`)가 프로젝트 디렉터리인지 본다.

    문자열이 아니라 파일 신원으로 견준다(`os.path.samefile`). git은 링크를 푼 경로를, Windows에서는 `/` 구분 경로를
    돌려주므로 철자가 달라도 같은 디렉터리일 수 있다. 확인하지 못하면 아니라고 본다(fail-closed).

    Args:
        toplevel: git이 보고한 경로 바이트(끝 줄바꿈 없음).
        project: 프로젝트 realpath.

    Returns:
        같은 디렉터리면 True.
    """
    try:
        return bool(toplevel) and os.path.samefile(os.fsdecode(toplevel), project)
    except (OSError, ValueError):
        return False


def _scan_index(index: bytes) -> _IndexSummary:
    """`git ls-files --stage -v -z` 출력을 항목 하나씩 훑어 요약한다(목록 전체를 조각 리스트로 펼치지 않는다).

    항목은 `[<표시> ]<mode> <object> <stage>\\t<경로>\\0`이다. 표시(`-v`)는 소문자면 assume-unchanged, `S`면
    skip-worktree다. 충돌 중인 gitlink는 stage마다 한 항목씩 나오므로 경로로 센다.

    Args:
        index: ls-files 출력.

    Returns:
        요약.
    """
    gitlinks: set[bytes] = set()
    python: set[str] = set()
    flagged = 0
    start = 0
    entries = 0
    while start < len(index):
        end = index.find(b"\0", start)
        end = len(index) if end < 0 else end
        meta, tab, path = index[start:end].partition(b"\t")
        start = end + 1
        if not tab:
            continue
        fields = meta.split(b" ")
        tag = fields[0] if len(fields) == 4 else b"H"
        if fields[-3:-2] == [_GITLINK_MODE]:
            gitlinks.add(path)
        if tag == b"S" or tag.islower():
            flagged += 1
        if path.endswith(b".py") or path.rpartition(b"/")[2].lower() in _METADATA_NAMES:
            python.add(path.decode("utf-8", "surrogateescape"))
        entries += 1
        if not entries % 4096:
            raise_if_cancelled()
    return _IndexSummary(len(gitlinks), flagged, frozenset(python))


def _flagged_limitation(count: int) -> str:
    """assume-unchanged·skip-worktree 표시 때문에 revision을 싣지 않은 이유다.

    Args:
        count: 표시가 있는 인덱스 항목 수.

    Returns:
        한계 문구.
    """
    return (
        f"revision-unverified: {count} index entries are marked assume-unchanged or skip-worktree, and git status "
        "does not report changes to those files, so pythograph cannot tell whether the analyzed source is HEAD; "
        "pass --revision to record the analyzed revision"
    )


def _untracked_limitation(count: int) -> str:
    """분석한 파이썬 파일이 인덱스에 없어 revision을 싣지 않은 이유다.

    Args:
        count: 인덱스에 없는 분석 파일 수.

    Returns:
        한계 문구.
    """
    return (
        f"revision-unverified: {count} analyzed files (Python sources or project configuration) are not tracked by "
        "git (for example files hidden by .gitignore), so HEAD does not contain all of the analyzed input; pass "
        "--revision to record the analyzed revision"
    )


def _submodule_limitation(count: int) -> str:
    """서브모듈 때문에 revision을 싣지 않은 이유다.

    Args:
        count: 서브모듈 수.

    Returns:
        한계 문구.
    """
    return (
        f"revision-unverified: the work tree has {count} git submodule(s); pythograph does not run git inside them "
        "(that would follow their repositories' configuration, such as filter commands), so it cannot tell whether "
        "the analyzed source is HEAD; pass --revision to record the analyzed revision"
    )


def _git_executable(project: Path) -> str | None:
    """실행할 git을 PATH의 절대 경로 항목에서 찾는다.

    상대 이름 `git`을 실행하면 Windows CreateProcess는 PATH보다 부모 프로세스의 현재 디렉터리를 먼저 찾고,
    POSIX는 PATH의 빈 항목·상대 항목을 작업 디렉터리(프로젝트) 기준으로 풀어 분석 대상 저장소에 든 `git`을 실행할 수
    있다. 그래서 절대 경로 항목만 보고 찾은 절대 경로로 실행한다. PATH가 없으면 subprocess처럼 `os.defpath`를 본다.
    `shutil.which`는 Windows에서 현재 디렉터리를 먼저 볼 수 있어 쓰지 않는다. Windows에서는 cmd.exe를 거치는
    `.cmd`·`.bat`을 빼고 `git.exe`만 찾는다.

    Args:
        project: 프로젝트 realpath.

    Returns:
        git 절대 경로, 찾지 못했거나 현재 디렉터리·프로젝트를 확인하지 못하면 None.
    """
    try:
        current_info = os.stat(os.getcwd())
        project_info = os.stat(project)
    except OSError:
        # 현재 디렉터리가 지워졌거나 프로젝트를 다시 확인하지 못했다. 걸러야 할 위치를 모르므로 git을 고르지 않는다
        # (revision 없이 계속한다).
        return None
    name = "git.exe" if os.name == "nt" else "git"
    for directory in os.get_exec_path():
        candidate = os.path.join(directory, name)
        if os.path.isabs(directory) and _is_trusted_git(candidate, project_info, current_info):
            return candidate
    return None


def _is_trusted_git(candidate: str, project_info: os.stat_result, current_info: os.stat_result) -> bool:
    """후보가 실행 가능한 일반 파일이고, 실제 위치가 프로젝트 밖이며 현재 디렉터리에 바로 있지 않은지 본다.

    링크를 풀어 실제 위치로 판정하고, 디렉터리는 경로 문자열이 아니라 파일 신원(장치·inode)으로 비교한다.
    대소문자·유니코드 정규화를 무시하는 파일 시스템(macOS 기본 APFS 등)에서는 철자만 다른 PATH 항목이
    같은 디렉터리를 가리켜 문자열 비교를 빠져나가기 때문이다. 현재 디렉터리는 그 디렉터리 자체만 거른다(Windows가
    암묵적으로 찾던 위치다). 하위 트리까지 거르면 현재 디렉터리가 `/`(컨테이너·서비스의 기본값)나 홈일 때
    시스템·사용자 git까지 버려 revision이 사라진다.

    Args:
        candidate: PATH 항목과 실행 파일 이름을 이은 경로.
        project_info: 프로젝트 디렉터리의 stat.
        current_info: 현재 디렉터리의 stat.

    Returns:
        실행해도 되면 True.
    """
    try:
        if not stat.S_ISREG(os.stat(candidate).st_mode) or not os.access(candidate, os.X_OK):
            return False
        directory = os.path.dirname(os.path.realpath(candidate))
        if os.path.samestat(os.stat(directory), current_info):
            return False
        return not _lies_within(directory, project_info)
    except (OSError, ValueError):
        # 후보가 없거나 읽을 수 없다(ValueError는 이름의 NUL). 실제 위치를 확인하지 못한 후보도 쓰지 않는다.
        # 다음 PATH 항목을 본다.
        return False


def _lies_within(directory: str, project_info: os.stat_result) -> bool:
    """디렉터리 자신이나 그 조상 중 하나가 프로젝트 디렉터리인지 파일 신원으로 본다.

    Args:
        directory: 링크를 푼 절대 경로.
        project_info: 프로젝트 디렉터리의 stat.

    Returns:
        프로젝트 안이면 True.

    Raises:
        OSError: 조상 디렉터리를 확인하지 못했다(호출자는 그 후보를 쓰지 않는다).
    """
    while not os.path.samestat(os.stat(directory), project_info):
        parent = os.path.dirname(directory)
        if parent == directory:
            return False
        directory = parent
    return True


def _git(
    executable: str,
    project: Path,
    *arguments: str,
    output_limit: int | None = None,
    input_data: bytes | None = None,
) -> bytes | None:
    """분석 대상 설정의 filter 드라이버를 덮고 지연 fetch를 끈 채 git 명령 하나를 실행한다.

    바로 앞에서 설정을 다시 모아(`_repository_settings`) 그때의 드라이버를 덮고, promisor 원격이 보이면
    `--no-lazy-fetch`를 붙인다. 모든 분석용 호출이 이 함수를 지난다. 호출마다 따로 막으면 한쪽만 설정의 명령을
    실행하는 어긋남이 생긴다. 설정을 모으지 못하면 그 명령은 실행하지 않는다(fail-closed). promisor 저장소에서 명령이
    실패하면 지연 fetch를 끈 탓일 수 있으므로(빠진 객체, 옵션을 모르는 옛 git) 조용히 넘기지 않고 알린다.

    Args:
        executable: `_git_executable`이 고른 git 절대 경로.
        project: 작업 디렉터리.
        arguments: git 하위 명령과 인자.
        output_limit: 지정하면 설정 조회와 본 명령의 stdout·stderr 합을 읽는 중 제한한다.
        input_data: 본 명령의 표준 입력(`cat-file --batch`의 객체 id 목록). `output_limit`과 함께만 쓴다.

    Returns:
        표준 출력 바이트, 설정을 모으지 못했거나 git이 실패하면 None.

    Raises:
        _UnneutralizableDriverError: 덮을 수 없는 드라이버 이름이 있다.
        _LazyFetchRefusedError: promisor 원격이 있는 저장소에서 명령이 실패했다.
    """
    settings = (
        _repository_settings(executable, project)
        if output_limit is None
        else _repository_settings(executable, project, output_limit=output_limit)
    )
    if settings is None:
        return None
    isolated = (*_isolating_arguments(settings), *arguments)
    completed = (
        _run_git(executable, project, *isolated)
        if output_limit is None
        else _run_git(executable, project, *isolated, output_limit=output_limit, input_data=input_data)
    )
    if completed is None:
        return None
    if completed.returncode == 0:
        return completed.stdout
    if settings.promisor:
        raise _LazyFetchRefusedError
    return None


def _repository_settings(
    executable: str, project: Path, *, output_limit: int | None = None
) -> _RepositorySettings | None:
    """git이 이 저장소에서 읽는 설정 전체에서 filter 드라이버 이름과 promisor 원격 여부를 모은다.

    시스템·사용자·저장소·worktree 설정과 include를 모두 본다. 설정 조회는 명령을 실행하지 않고 객체도 읽지 않는다.
    `git config`의 종료 1과 빈 출력은 "일치 없음"이다.

    Args:
        executable: git 절대 경로.
        project: 작업 디렉터리.
        output_limit: 설정 원문도 읽는 중 제한할 합산 출력 예산이다.

    Returns:
        설정 요약, 조회가 실패했거나 출력 형식이 다르면 None.

    Raises:
        _UnneutralizableDriverError: 덮을 수 없는 이름이 있다.
    """
    arguments = ("config", "-z", "--includes", "--get-regexp", _SETTING_KEYS)
    completed = (
        _run_git(executable, project, *arguments)
        if output_limit is None
        else _run_git(executable, project, *arguments, output_limit=output_limit)
    )
    if completed is None:
        return None
    if completed.returncode == 1 and not completed.stdout:
        return _RepositorySettings((), promisor=False)
    if completed.returncode != 0:
        return None
    return _parse_settings(completed.stdout)


def _parse_settings(output: bytes) -> _RepositorySettings | None:
    """`git config -z --get-regexp` 출력에서 드라이버 이름과 promisor 키를 뽑는다.

    레코드는 `키\\n값\\0`(값 없는 키는 `키\\0`)이다. 키의 섹션·변수 이름은 소문자로, subsection(드라이버·원격 이름)은
    그대로 나온다. 드라이버 이름은 `filter.`과 마지막 `.<키>` 사이 전체다. 점이 들어갈 수 있고 빈 이름(`[filter ""]`)도
    git이 쓴다.

    Args:
        output: 조회 출력.

    Returns:
        설정 요약, 형식이 어긋나면 None(조회 정규식에 맞는 키만 올 수 있으므로 출력을 믿지 않는다).

    Raises:
        _UnneutralizableDriverError: 덮을 수 없는 이름이 있다.
    """
    names: set[str] = set()
    promisor = False
    for record in output.split(b"\0"):
        if not record:
            continue
        key = record.partition(b"\n")[0]
        if _PROMISOR_KEY.fullmatch(key):
            promisor = True
        elif key.startswith(b"filter.") and key.count(b".") >= 2:
            names.add(_neutralizable_name(key[len(b"filter.") : key.rindex(b".")]))
        else:
            return None
    return _RepositorySettings(tuple(sorted(names)), promisor)


def _neutralizable_name(raw: bytes) -> str:
    """드라이버 이름을 `-c filter.<이름>.<키>=`로 덮을 수 있으면 문자열로 돌려준다.

    git은 `-c` 값을 첫 `=`에서 키와 값으로 나누므로 `=`가 든 이름은 다른 키가 된다. UTF-8이 아닌 이름은 Windows에서
    인자가 UTF-16으로 바뀌며 다른 이름이 되고, 제어 문자 이름은 정상 설정에서 나오지 않으므로 함께 거부한다
    (gartograph와 같은 판단). `GIT_CONFIG_COUNT`·`GIT_CONFIG_KEY_<n>` 환경 변수(git 2.31+)로 넘기는 대안은 옛 git이
    조용히 무시해 드라이버가 실행되므로(fail-open) 쓰지 않는다.

    Args:
        raw: 드라이버 이름 바이트.

    Returns:
        이름.

    Raises:
        _UnneutralizableDriverError: 덮을 수 없는 이름.
    """
    try:
        name = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise _UnneutralizableDriverError from error
    if "=" in name or FORBIDDEN_CHARACTERS.search(name):
        raise _UnneutralizableDriverError
    return name


def _isolating_arguments(settings: _RepositorySettings) -> list[str]:
    """분석용 호출의 하위 명령 앞에 붙일 전역 인자다: 드라이버를 덮는 `-c`와, promisor 원격이 있으면 `--no-lazy-fetch`.

    Args:
        settings: 바로 앞에서 모은 설정 요약.

    Returns:
        git 인자.
    """
    lazy_fetch = [_NO_LAZY_FETCH] if settings.promisor else []
    return [*_neutralizing_arguments(settings.drivers), *lazy_fetch]


def _neutralizing_arguments(names: tuple[str, ...]) -> list[str]:
    """드라이버 이름마다 명령 세 키를 빈 값으로, required를 false로 덮는 `-c` 인자다.

    Args:
        names: 드라이버 이름.

    Returns:
        git 인자.
    """
    return [
        argument
        for name in names
        for key, value in _NEUTRALIZED_KEYS
        for argument in ("-c", f"filter.{name}.{key}={value}")
    ]


def _run_git(
    executable: str, project: Path, *arguments: str, output_limit: int | None = None, input_data: bytes | None = None
) -> subprocess.CompletedProcess[bytes] | None:
    """공통 설정과 줄인 환경으로 git 프로세스 하나를 실행한다.

    `GIT_NO_LAZY_FETCH=1`은 git 2.45부터 모든 호출(과 그 자식)의 지연 fetch를 끈다. promisor 키 판정이 놓친 원격이
    있어도 막기 위한 이중 장치이고, 옛 git은 이 변수를 무시하므로 혼자 쓰지 않는다(`_NO_LAZY_FETCH`).

    Args:
        executable: git 절대 경로.
        project: 작업 디렉터리.
        arguments: git 인자(덮는 `-c`·`--no-lazy-fetch`와 하위 명령).
        output_limit: 지정하면 stdout·stderr 합산 바이트를 읽는 중 제한한다(초과는 실패).
        input_data: 표준 입력 바이트(`output_limit`이 있을 때만 쓴다. 없으면 표준 입력은 비어 있다).

    Returns:
        끝난 프로세스, git을 실행하지 못했거나 시간이 지나면 None.
    """
    environment = {key: value for key, value in os.environ.items() if key in ("PATH", "HOME", "SYSTEMROOT")}
    environment.update(_GIT_ENVIRONMENT)
    command = [executable, *_GIT_CONFIG, *arguments]
    if output_limit is None:
        return _run_git_process(command, project, environment)
    return _run_git_bounded(command, project, environment, output_limit, input_data)


def _run_git_process(
    command: list[str], project: Path, environment: dict[str, str]
) -> subprocess.CompletedProcess[bytes] | None:
    """git 프로세스 하나를 출력 상한(`MAX_REVISION_OUTPUT_BYTES`) 안에서 실행한다(revision 조회).

    POSIX에서는 0.3.1의 `subprocess.run`처럼 스레드를 만들지 않는다: 선택기로 두 파이프를 함께 읽으며 읽은 합이 상한을
    넘는 순간 멈춘다(`_read_in_slices`). 기다림은 `_WAIT_SLICE_SECONDS`씩 나누고 조각마다 취소 표시를 본다. 읽기
    스레드를 쓰면 스레드를 만들 수 없거나 주소 공간이 빠듯할 때(스레드마다 glibc 아레나) revision 조회가 내부 오류가
    됐다(5차 리뷰 F1). Windows는 파이프에 선택기를 쓸 수 없어 change 캡처와 같은 읽기 스레드(`_run_git_bounded`)로
    같은 상한을 지킨다. 그만두거나 시간이 지나거나 상한을 넘으면 자식을 죽이고 거둔다(4차 리뷰 I-S3).

    Args:
        command: 실행할 인자.
        project: 작업 디렉터리.
        environment: 줄인 환경.

    Returns:
        끝난 프로세스, git을 실행하지 못했거나 시간이 지나면 None.

    Raises:
        KeyboardInterrupt: 명령을 그만두라고 했다(`raise_if_cancelled`).
        _OutputBudgetError: 출력이 상한을 넘었다.
    """
    if os.name == "nt":
        overflow: list[bool] = []
        bounded = _run_git_bounded(command, project, environment, MAX_REVISION_OUTPUT_BYTES, overflow=overflow)
        if overflow:
            raise _OutputBudgetError
        return bounded
    try:
        process = subprocess.Popen(
            command,
            cwd=project,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except (OSError, UnicodeError):
        return None
    code: int | None = None
    try:
        deadline = time.monotonic() + GIT_TIMEOUT_SECONDS
        output = _read_in_slices(process, deadline, MAX_REVISION_OUTPUT_BYTES)
        if output is not None:
            code = _wait_process(process, deadline)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    finally:
        _reap_child(process)
        _close_pipes(process)
    if output is None or code is None:
        return None
    return subprocess.CompletedProcess(command, code, *output)


def _read_in_slices(process: subprocess.Popen[bytes], deadline: float, limit: int) -> tuple[bytes, bytes] | None:
    """자식의 두 파이프를 스레드 없이 끝까지 읽되 합산 바이트 상한과 기한을 지키고, 조각마다 취소 표시를 본다.

    선택기로 읽을 수 있는 파이프만 `os.read`로 읽는다(POSIX). 한쪽만 기다리지 않으므로 다른 쪽 파이프가 차서 자식이
    멈추는 교착이 없다. 상한을 넘는 청크는 보관하지 않고 바로 멈춘다.

    Args:
        process: 표준 출력·오류를 파이프로 연 자식.
        deadline: `time.monotonic` 기한.
        limit: stdout·stderr 합산 바이트 상한.

    Returns:
        (표준 출력, 표준 오류), 기한이 지나면 None.

    Raises:
        KeyboardInterrupt: 명령을 그만두라고 했다(`raise_if_cancelled`).
        _OutputBudgetError: 읽은 합이 상한을 넘었다.
    """
    assert process.stdout is not None and process.stderr is not None
    chunks: dict[int, list[bytes]] = {process.stdout.fileno(): [], process.stderr.fileno(): []}
    used = 0
    with selectors.DefaultSelector() as selector:
        for descriptor in chunks:
            selector.register(descriptor, selectors.EVENT_READ)
        while selector.get_map():
            ready = selector.select(min(_WAIT_SLICE_SECONDS, max(0.001, deadline - time.monotonic())))
            if not ready:
                raise_if_cancelled()
            if time.monotonic() >= deadline:
                return None
            for key, _ in ready:
                data = os.read(key.fd, 65536)
                if not data:
                    selector.unregister(key.fd)
                    continue
                used += len(data)
                if used > limit:
                    raise _OutputBudgetError
                chunks[key.fd].append(data)
    stdout, stderr = (b"".join(pieces) for pieces in chunks.values())
    return stdout, stderr


def _close_pipes(process: subprocess.Popen[bytes]) -> None:
    """자식의 표준 출력·오류 파이프를 닫는다(`communicate`가 끝나지 못하고 빠져나간 경우에도 남기지 않는다).

    Windows에서는 닫지 않는다: 그곳의 `communicate`는 표준 라이브러리 읽기 스레드로 읽고, 그 스레드가 버퍼 잠금을 쥐고
    읽는 동안 닫기는 EOF까지 막힌다(죽인 자식의 손자가 파이프를 쥐고 있으면 Ctrl+C 뒤에도 끝나지 않는다, 6차 리뷰 N3,
    Windows에서는 확인하지 못했다). 읽기 스레드가 끝나면 파일 객체가 정리되며 닫힌다.

    Args:
        process: 자식.
    """
    if os.name == "nt":
        return
    for stream in (process.stdout, process.stderr):
        if stream is not None:
            stream.close()


def _run_git_bounded(
    command: list[str],
    project: Path,
    environment: dict[str, str],
    limit: int,
    input_data: bytes | None = None,
    overflow: list[bool] | None = None,
) -> subprocess.CompletedProcess[bytes] | None:
    """작은 청크를 동시에 배수하며 출력 예산(`limit`)·시간을 지킨다. 직접 소유한 자식만 정리한다.

    `overflow`를 주면 실패 원인이 예산 초과일 때 True를 하나 넣는다(다른 실패와 가려야 하는 호출자용).

    change 캡처의 git 호출이 이 함수를 지난다(revision 조회는 스레드 없는 `_run_git_process`). 기다림은
    `_WAIT_SLICE_SECONDS`씩 나누고 조각마다 취소 표시를 본다(`raise_if_cancelled`). 그만두거나 시간이 지나면 자식을
    죽이고 거둔다(4차 리뷰 I-S3). 표준 입력은 `input_data`가 없으면 비어 있다. reader는 프로세스에 신호를 보내거나
    wait하지 않는다. 부모만 Popen의 아직 수거하지 않은 자식을 kill/wait하므로 수거 뒤 재사용된 PID·프로세스 그룹에
    신호를 보내지 않는다. stderr도 같은 예산에 포함하고 어느 실패도 성공 출력으로 바꾸지 않는다. `input_data`가 있으면
    별도 writer가 표준 입력에 쓰고 닫는다. 출력 배수와 동시에 써야 큰 출력이 파이프를 채워도 교착하지 않는다. 쓰기
    실패(자식이 먼저 끝남)는 실패다. 기다리는 쪽은 신호를 받는 주 스레드일 수 있으므로(3.14, 스레드 없는 대체)
    `threading.Event`가 아니라 `Completion`으로 기다린다.
    """
    if limit < 0:
        return None
    chunks: list[list[bytes]] = [[], []]
    lock = threading.Lock()
    failed = threading.Event()
    drained = Completion()
    used = 0
    finished = 0
    read_size = min(8192, limit + 1)

    def drain(stream: BinaryIO, index: int) -> None:
        """파이프 한 개를 읽되 합산 예산을 넘는 청크는 보관하지 않는다."""
        nonlocal used, finished
        try:
            with stream:
                while data := os.read(stream.fileno(), read_size):
                    with lock:
                        if failed.is_set() or _over_budget(used + len(data), limit, overflow):
                            failed.set()
                            drained.set()
                            return
                        chunks[index].append(data)
                        used += len(data)
        except (OSError, ValueError, MemoryError):
            failed.set()
            drained.set()
        finally:
            forget_finished_thread()
            with lock:
                finished += 1
                if finished == 2:
                    drained.set()

    try:
        process = subprocess.Popen(
            command,
            cwd=project,
            env=environment,
            stdin=subprocess.DEVNULL if input_data is None else subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except (OSError, UnicodeError):
        return None
    assert process.stdout is not None and process.stderr is not None
    started: list[threading.Thread] = []
    try:
        # 스레드를 만들다 실패해도(데몬 스레드를 막은 하위 인터프리터) 아래 `finally`가 자식을 거둔다(6차 리뷰 N4).
        writers = _writers(process, input_data, failed, drained)
        readers = [
            *(
                threading.Thread(target=drain, args=(stream, index), daemon=True)
                for index, stream in enumerate((process.stdout, process.stderr))
            ),
            *(writer for writer, _ in writers),
        ]
        deadline = time.monotonic() + GIT_TIMEOUT_SECONDS
        for reader in readers:
            reader.start()
            started.append(reader)
        # 출력이 끝난 뒤에도 쓰기 실패가 늦게 기록될 수 있으므로 writer가 끝난 것을 확인하고 판정한다.
        if not _wait_event(drained, deadline) or not _done(writers, deadline) or failed.is_set():
            return None
        code = _wait_process(process, deadline)
        if code is None:
            return None
        return subprocess.CompletedProcess(command, code, b"".join(chunks[0]), b"".join(chunks[1]))
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        _reap(process, started, failed)


def _over_budget(total: int, limit: int, overflow: list[bool] | None) -> bool:
    """읽은 합이 예산을 넘는지 보고, 넘으면 호출자가 준 표시에 남긴다.

    Args:
        total: 이번 청크까지 읽은 합.
        limit: 예산.
        overflow: 초과를 알릴 목록(없으면 남기지 않는다).

    Returns:
        넘으면 True.
    """
    if total <= limit:
        return False
    if overflow is not None:
        overflow.append(True)
    return True


def _reap(process: subprocess.Popen[bytes], readers: list[threading.Thread], failed: threading.Event) -> None:
    """자식을 (살아 있으면) 죽이고 거둔 뒤 읽기·쓰기 스레드를 잠깐 기다린다.

    poll은 Popen이 소유한 자식만 수거한다. 살아 있거나 아직 수거 전인 같은 자식에만 kill한다. 시작이 돌아온 스레드만
    합류한다(시작 도중 예외로 끝난 스레드는 시작을 알리지 못했을 수 있어 `join`이 RuntimeError를 낸다). 여기서 받은
    예외(두 번째 Ctrl+C)는 그대로 나간다.

    Args:
        process: 자식.
        readers: 시작이 돌아온 읽기·쓰기 스레드.
        failed: 실패 표시(거두지 못하면 세운다).
    """
    if not _reap_child(process):
        failed.set()
    for reader in readers:
        reader.join(timeout=1)


def _reap_child(process: subprocess.Popen[bytes]) -> bool:
    """자식을 (살아 있으면) 죽이고 1초까지 거둔다. poll은 Popen이 소유한 자식만 수거하므로 재사용된 PID에 신호를 보내지
    않는다.

    Args:
        process: 자식.

    Returns:
        거뒀으면 True.
    """
    if process.poll() is None:
        process.kill()
    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        return False
    return True


def _writers(
    process: subprocess.Popen[bytes], data: bytes | None, failed: threading.Event, drained: Completion
) -> list[tuple[threading.Thread, Completion]]:
    """표준 입력 writer 스레드와 그 완료 표시 목록을 만든다(시작은 호출자가 한다). 입력이 없으면 비어 있다.

    Args:
        process: 표준 입력을 파이프로 연 자식.
        data: 쓸 바이트.
        failed: 실패 표시.
        drained: 대기를 끝낼 표시.

    Returns:
        (스레드, 완료 표시) 0개 또는 1개.
    """
    if data is None:
        return []
    assert process.stdin is not None
    finished = Completion()
    writer = threading.Thread(target=_feed, args=(process.stdin, data, failed, drained, finished), daemon=True)
    return [(writer, finished)]


def _feed(stream: BinaryIO, data: bytes, failed: threading.Event, drained: Completion, finished: Completion) -> None:
    """표준 입력에 모두 쓰고 닫는다. 실패하면(자식이 먼저 끝남) 결과를 쓰지 않도록 표시한다.

    Args:
        stream: 자식의 표준 입력.
        data: 쓸 바이트.
        failed: 실패 표시.
        drained: 대기를 끝낼 표시.
        finished: 끝났다고 알릴 표시.
    """
    try:
        with stream:
            stream.write(data)
    except (OSError, ValueError):
        failed.set()
        drained.set()
    finally:
        forget_finished_thread()
        finished.set()


def _done(writers: list[tuple[threading.Thread, Completion]], deadline: float) -> bool:
    """writer가 모두 기한 안에 끝났는지 본다(없으면 True).

    Args:
        writers: 표준 입력 writer와 그 완료 표시.
        deadline: `time.monotonic` 기한.

    Returns:
        끝났으면 True.
    """
    return all(_wait_event(finished, deadline) for _, finished in writers)


def _wait_event(event: Completion, deadline: float) -> bool:
    """기한까지 표시를 기다리되 `_WAIT_SLICE_SECONDS`씩 나눠 기다리고, 조각마다 취소 표시를 본다.

    Args:
        event: 기다릴 표시.
        deadline: `time.monotonic` 기한.

    Returns:
        기한 안에 표시되면 True.

    Raises:
        KeyboardInterrupt: 명령을 그만두라고 했다(`raise_if_cancelled`).
    """
    while not event.wait(min(_WAIT_SLICE_SECONDS, max(0.0, deadline - time.monotonic()))):
        raise_if_cancelled()
        if time.monotonic() >= deadline:
            return False
    return True


def _wait_process(process: subprocess.Popen[bytes], deadline: float) -> int | None:
    """출력을 다 읽은 자식이 끝나기를 기한까지 나눠 기다리고, 조각마다 취소 표시를 본다.

    Args:
        process: 자식.
        deadline: `time.monotonic` 기한.

    Returns:
        종료 코드, 기한이 지나면 None.

    Raises:
        KeyboardInterrupt: 명령을 그만두라고 했다(`raise_if_cancelled`).
    """
    while True:
        try:
            return process.wait(timeout=min(_WAIT_SLICE_SECONDS, max(0.001, deadline - time.monotonic())))
        except subprocess.TimeoutExpired:
            raise_if_cancelled()
            if time.monotonic() >= deadline:
                return None
