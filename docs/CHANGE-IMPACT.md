# 실제 변경 분석

```sh
pythograph change-impact --project . --base HEAD~1 --head HEAD > change.json
pythograph change-impact --project . --base HEAD --max-depth 8 --max-reached 500 > working-change.json
```

`--project`는 Git 저장소 루트다(git이 찾은 저장소 루트가 `--project`가 아니면 — 빈·깨진 `.git` 아래에서 부모 저장소로 올라간 경우 — 입력 오류 2다). `--head`가 없으면 base와 작업 트리의 추적 파일·비무시 미추적 파일을 비교한다.
두 시점의 파일 바이트를 별도 임시 디렉터리에 고정하고 AST와 기존 순회 엔진으로 각각 분석한다. 삭제·rename의 과거
호출자는 before에 보존한다. 같은 바이트의 유일한 삭제/추가 파일은 rename 후보로 표시한다(같은 내용의 삭제 하나와 추가
하나가 짝일 때만. 같은 내용이 여럿이면 표시하지 않는다). 줄바꿈 차이도 변경이다.
두 시점의 간선을 섞은 경로를 만들지 않는다. 대상 프로젝트를 import하거나 실행하지 않는다.

`pythograph-change-impact` v1에는 before/after 입력의 실제 SHA-256, source revision, seed 이유, 미매핑 파일,
기존 language-traversal 문서, 검토할 호출자와 연결된 정적 테스트 후보가 있다. 테스트 후보 표식은 파일 이름 규칙이며
실행 가능성·실패를 증명하지 않는다. 모든 변경 파일 선언을 seed로 고르는 파일 정밀도여서 무관한 선언·테스트가 포함될
수 있다. 기존 `impact <id>`는 한쪽 그래프 탐색으로 유지한다. MCP 서버는 제공하지 않으며 CLI JSON adapter는 전체
출처·한계를 보존해야 한다. 새 보고서 전체를 기존 language-traversal 입력으로 넘기지 않는다.

두 `traversal.project`는 [공유 순회 계약](https://github.com/ictechgy/isthmus/blob/main/docs/LANGUAGE-TRAVERSAL.md)의
POSIX realpath 규칙에 따라 원래 `--project`의 정규 경로를 보존한다(Windows는 realpath를 `/`로 쓴 값, README 참고).
임시 캡처 디렉터리는 논리 프로젝트 신원이 아니다.
`testCandidate`는 일반 그래프와 같은 `is_test_path` 정책(`test_*.py`, `*_test.py`, `tests.py`, `conftest.py`,
`test/`·`tests/` 디렉터리)을 쓴다. `testimonials.py`처럼 접두사만 비슷한 소스는 테스트로 표시하지 않는다.

항상 `status: incomplete`다. 빈 결과는 안전 보장이나 테스트 생략 허가가 아니다. 두 순회 문서의 미해석 호출·깊이·행
제한을 함께 읽어야 한다. signals, middleware, settings 이름으로 연결되는 클래스 및 framework가 생성하는
serializer/permission callback은 일부 누락될 수 있다. 선언 없는 설정·API·DB 계약 변경은 `unmappedFiles`로 남으며
영향을 추측해 pass로 바꾸지 않는다.

캡처 상한은 20,000파일이다. 그래프가 읽는 파일(`.py`, `pyproject.toml`, `setup.cfg`, 건너뛰기 판정의 `pyvenv.cfg`)만 바이트를 캡처하며 파일당 4 MiB,
총 128 MiB다. 그래프가 정해진 이름으로 찾는 파일(위 설정과 `setup.py`·`__init__.py`)은 대소문자만 다른 철자
(`PYPROJECT.TOML`·`SETUP.CFG`·`SETUP.PY`·`build/PYVENV.CFG`)도 바이트를 캡처해 실제 이름으로 펼친다. 대소문자를 가리지 않는
파일 시스템에서 일반 graph가 읽는 설정을 스냅숏만 놓치면 라이브러리의 공개 함수가 닫힌 세계의 `bound`로 올라간다. 그 밖의 추적·비무시 파일(이미지·데이터·번들)은 바이트를 담지 않고 git blob id로만 바뀜·rename 후보를
비교한다(`input.identityOnlyFiles`). 커밋 쪽은 `ls-tree`의 객체 id를 쓰고, 작업 트리 쪽은 같은 nofollow 검사로 파일을 흘려
읽어 `git hash-object --no-filters`와 같은 id를 구한다(합산 4 GiB, `limits.hashBytes`). 초과는 부분 분석 없이 코드 2다.
그래서 `input.files`는 바이트를 캡처한 분석 파일 수만 세고, `input.contentDigest`는 분석 파일의 바이트와 나머지 파일의
경로·blob id를 함께 해시한다 — 0.3.1과 같은 입력이어도 digest 값이 달라지므로 버전이 다른 실행의 digest를 비교하지 않는다.
보고서 상한은 16 Mi 문자(isthmus와 같은 UTF-16 코드 단위)다.
`cost`는 준비와 전체 분석 시간을 포함한다. `--generated-at <timestamp>`는 두 순회 문서의 `generatedAt`을 고정하므로 같은
입력이면 `cost` 밖의 출력이 같다(`cost`는 실측 밀리초라 실행마다 다르다). `--max-depth`·`--max-reached`는 `reach`·`impact`와
같은 정수 문법이다(`1_0`·공백·부호·앞자리 0은 사용법 오류 64). ignored 파일, symlink, submodule은 포함하지 않는다. 작업 트리는 두 번
읽은 내용과 누락 목록(`input.omissions`)이 모두 같을 때만 분석하지만 파일 시스템 원자적 snapshot은 아니다. 분석 후 새 편집은 재분석해야 한다.
작은 fixture 결과를 전체 앱의 정확도나 실제 실패 예측으로 일반화하지 않는다.

이 선택은 일반 `graph --project`의 파일 순회와 다르다. 일반 순회는 Git ignore를 적용하지 않지만, 변경 분석은
Git이 고른 캡처 안에서만 사실을 계산한다. 의도적으로 선택하지 않은 ignored 미추적 파일은 `input.omissions`가 아니다.
따라서 ignored 파일이 모듈 값을 바꾸는 코드라면 일반 그래프와 내부 순회의 `bound` 대상이 달라질 수 있다.
`bound`의 닫힌 흐름은 선택된 소스가 프로그램 전체라는 기존 가정 아래의 사실이며 캡처 밖 런타임 소스까지 닫혔다는
보장이 아니다. 해당 소스도 검토하려면 Git 추적 입력에 포함하거나 일반 `graph` 결과를 함께 검토한다. 두 내부 순회를
보고서의 `scope`·입력 출처·전체 한계와 분리해 런타임 완전성 증거로 소비하지 않는다.

`input.omissions`는 빠진 경로·종류(`symlink`, `submodule`, `directory`, `non-regular`, 실제 삭제인 `missing`, Windows에서
열 수 없는 이름인 `unsupported-path`)와 `sourceMayBeHidden`을 보존한다. `aux.py`·`con.py`·`a:b.md` 같은 이름은 POSIX에서
정상 파일이라 그대로 캡처하고, Windows에서만 그 파일을 `unsupported-path` 누락으로 남긴다(실행 전체를 실패시키지 않는다).
경로 판정은 캡처·읽기·임시 기록이 한 함수를 쓴다: 루트의 `a:b.md`·`a:b.py`도 중첩 경로(`notes/a:b.md`)와 같이 POSIX에서는
정상 파일이고, 어느 플랫폼에서도 읽을 수 없는 철자(역슬래시·NUL·`..`·절대 경로)는 `unsupported-path` 누락 하나다.
건너뛰기 이름(`build`·`dist`·`env`·`venv`)의 디렉터리도 일반 그래프와 같이 `__init__.py`가 있고 `pyvenv.cfg`가 없으면 실제
패키지로 보아, 그 안의 링크·서브모듈은 소스를 가릴 수 있는 누락이다. 패키지 표식은 대소문자를 접어 견준다: 대소문자를
가리지 않는 파일 시스템(macOS·Windows 기본)은 `build/__INIT__.py`를 `__init__.py`로 열기 때문에, 철자만 다른 표식도
패키지일 수 있다고 보고 누락 가능성을 남긴다(`pyvenv.cfg`는 정확한 철자만 가상환경 표식이다). 링크 대상은 조회하지 않는다. 소스를 가릴 수 있는 누락은 새 임시 디렉터리의 스캔과
별도로 원래 프로그램의 불확실성으로 전달하므로, 모듈 수준 호출을 닫힌 전체 프로그램의 `bound` 사실로 승격하지 않는다.
확인한 직접 호출과 함수 내부의 닫힌 지역 흐름은 유지하며 문서 링크만 빠진 경우 정상 `bound`를 일괄 제거하지 않는다.
실제 파일 순회의 링크·오류 개수는 위조하지 않는다. 정상 Git 삭제는 미확인 외부 소스와 구분한다.

작업 파일은 일반 Project 읽기와 같은 nofollow·디렉터리 핸들·nonblock·fstat 신원 검사를 사용한다. 검사 뒤 링크·FIFO·
다른 파일로 교체되면 코드 2이며 부분 성공 문서를 쓰지 않는다. 플랫폼이 디렉터리 핸들을 지원하지 않으면 기존의
경로 재검사와 파일 핸들 신원 대조를 적용한다. 모든 플랫폼의 파일 시스템 원자성을 보장한다는 뜻은 아니다.

작업 트리 캡처는 파일 바이트를, 커밋 캡처는 blob 바이트를 그대로 비교한다(Git의 체크아웃·커밋 변환을 거치지 않는다).
그래서 Git이 작업 트리 바이트를 blob과 다르게 쓰는 저장소에서 `--head` 없이 분석하면 손대지 않은 파일도 `modified`로
나온다: 줄바꿈 변환(Git for Windows 기본값 `core.autocrlf=true`, `core.autocrlf=input`, `.gitattributes`의 `text`·`eol`),
`ident`의 `$Id$` 펼침, smudge filter(git-lfs는 작업 트리에 실제 내용, blob에 포인터를 둔다), `working-tree-encoding`(작업
트리가 UTF-16 등이면 그 `.py`는 UTF-8이 아니라 파싱 실패로도 남는다). 그 파일의 선언이 모두 seed가 되는 과다 선택이며 의존
경로를 빠뜨리지는 않는다. 다만 seed가 많아지면 `--max-reached`·`--max-depth`에 먼저 닿을 수 있고, 그때는 순회 문서의
`truncated`·`truncationReasons`로 잘림을 알린다. seed가 상한 10,000개를 넘으면 시점별 보고서 필드 `seedsTruncated`가
참이 된다(잘림 이유 값이 아니다). 보고서는 이 변환을 아직 한계로 세지 않는다. 정확한 변경 목록이 필요하면 두 커밋을 비교(`--head`)하거나 변환이 없는 체크아웃에서 분석한다.

임시 materialization도 같은 nofollow 디렉터리 핸들 검사를 재사용하고 파일은 exclusive create로 쓴다.
디렉터리의 raw Git prefix와 실제 `(device, inode)`를 등록해 같은 논리 prefix만 재사용한다. 선택한 두 경로가 대상
파일 시스템의 case·Unicode 별칭 때문에 같은 디렉터리나 파일로 합쳐지면 코드 2·빈 stdout으로 거부한다.
모든 POSIX 경로를 소문자나 Unicode 정규형으로 바꾸지는 않으며, 실제로 별개인 파일 시스템에서는 두 경로를 보존한다.

커밋 캡처는 분석 파일 blob을 `git cat-file --batch` 한 번으로 읽는다(필터·textconv 없음). 캡처마다 Git 실행은 파일 수와
무관하게 `rev-parse`·`ls-tree`·`cat-file`(작업 트리는 `ls-files`와 필요하면 `rev-parse --show-object-format`)과 각 명령 앞의
설정 조회뿐이다. 캡처가 실행하는 각 Git 명령은 설정 조회부터 stdout·stderr 합산 128 MiB를 읽는 중 제한한다. 초과·읽기 오류·기존
60초 시간 초과는 입력 실패다. 바이트 길이를 다 모은 뒤 검사하는 메모리 제한이 아니다. 직접 소유한 Git 자식만
정리하며 다른 프로세스 그룹을 중단하지 않는다. 이 상한은 명령별 출력 바이트이고 전체 준비 시간·OS RSS 상한은 아니다.
