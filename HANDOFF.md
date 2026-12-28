# HANDOFF

세션을 이어받을 때 먼저 읽는 진행 상태 문서다. 작업 규칙의 정본은 [AGENTS.md](AGENTS.md)이고, 여기 적힌 상태는
실제 Git 상태·코드·검증 결과와 대조한 뒤 쓴다. 자기 분석 기록은 [DOGFOOD.md](DOGFOOD.md)에 있다.

## 현재 상태 (2026-11-28)

- **6차 개선 브랜치**: PR #36(5차 개선)이 `main` `2cabd5b`로 스쿼시 머지됐다(조정자 확인으로 그 `main` CI는 성공).
  `ccr-37904670-hxdjsx`를 그 커밋에서 다시 시작해 HANDOFF "남긴 것"의 Django `http_method_names` 두 번 대입(첫 대입을 읽는
  거짓 사실)과 같은 원인의 DRF lookup 속성·변환기 `regex`, 그 수정이 드러낸 Flask 사용자 변환기의 `part_isolating` 거짓
  `{**}`를 고쳤다(아래 "6차 개선"). 조정자가 `671ec72`까지 올려 PR #37이 됐고, 실제 Flask 3.1.3·Django 5.2.19로 돌린 독립
  리뷰(차단 1·고쳐야 할 것 3·사소한 것 2)를 그 다음 커밋들이 고쳤다(아래 "6차 개선 리뷰 반영"). 조정자가 `675cefd`까지
  올린 뒤 재확인(고쳐야 할 것 2·사소한 것 2)을 그 다음 커밋들이 고쳤다(아래 "6차 개선 재확인 반영"). 그 커밋들은 아직
  push하지 않았다(조정자가 올린다).
- 5차 개선(PR #36): Flask `MethodView` 상속 `methods` 누락과 같은 판정의 거짓 사실을 고쳤다(아래 "5차 개선"). 실제 Flask
  3.1.3으로 돌린 독립 리뷰(차단 0·고쳐야 할 것 4·사소한 것 3)와 재확인(차단 0·고쳐야 할 것 1·사소한 것 2)을 반영한 뒤
  머지됐다(아래 "5차 개선 리뷰 반영"·"5차 개선 재확인 반영").
- 4차 개선(PR #35): Flask의 모르는 뷰 식을 GET으로 내던 거짓 사실, 알려진 앱·블루프린트가 아닌 객체로 한 Flask 등록이
  한계 없이 사라지던 것, 표준 출력 쓰기의 잘린 문서·종료 상태 120을 고쳤다. 독립 리뷰(차단 0)의 S1–S4·N1–N4, 그 델타
  리뷰(차단 1·고쳐야 할 것 4·사소한 것 5)와 재확인(차단 0·고쳐야 할 것 3·사소한 것 4)을 모두 반영한 뒤 머지됐다(아래
  "4차 개선"·"4차 개선 리뷰 반영"·"델타 리뷰 반영"·"델타 재확인 반영").
- 3차 개선(PR #34): 상한 크기 버퍼를 미리 잡던 읽기(빠듯한 `ulimit -v`의 MemoryError), 닫힌 표준 입력 문구, Windows에서 건너뛰던
  금지 문자 이름 테스트, Windows mypy를 고쳤다. `dd67b99`의 CI는 9개 모두 성공했고 독립 리뷰의 지적은 그 다음 커밋이
  고쳤다(아래 "3차 개선 리뷰 반영").
- PR #33은 2026-11-17에 `main`으로 스쿼시 머지됐고(`596f379`) 그 `main` push의 CI가 성공했다(2026-11-16T17:59Z 실행). 아래
  PR #33 경과는 기록으로 남긴다.
- 발행본은 **0.3.1**이다. PyPI 게시(2026-11-03), 태그 `v0.3.1`, `pyproject.toml` 버전이 일치한다.
- isthmus `compatibility.json`의 pythograph 핀은 아직 **0.2.1**이다. isthmus가 게시본을 검증한 뒤 바꾸는 절차다
  (RELEASING 10단계). pythograph 저장소에서 고치지 않는다.
- PR #31은 2026-11-09에 `main`으로 스쿼시 머지됐다(`1ea33c4`). 2026-11-03 계열 9개 도구 검토의 pythograph 항목과,
  그 PR의 독립 리뷰 지적을 반영한 것이다. 변경은 모두 CHANGELOG `[Unreleased]`에 있고 아직 발행하지 않았다.
- `main` `1ea33c4`의 CI 체크 7개가 모두 성공했다(2026-11-10 확인).
- PR #33(브랜치 `ccr-37904670-hxdjsx`, `main` `aeb2b74` 기준)이 Windows CI 잡과 그 감사에서 나온 수정이다. `ae58402`의 CI가
  첫 `verify-windows`(3.13)까지 모두 통과했다. 독립 리뷰(판정 "수정 후 병합 가능")의 지적 S1–S4·N1–N7을 반영한 `9cee4e0`이
  PR head로 올라갔고, 처음 돈 `verify-windows (3.10)`이 "Windows fatal exception: stack overflow"로 죽었다(아래 "3.13까지의
  파서 스택 넘침"). `121ac23`·`c76c251`이 고쳐 Windows 3.10은 통과했지만 macOS 3.10이 페이지 배수가 아닌 스택 크기로 실패했고,
  `3a9ac2e`(스택을 1 MiB 배수로)가 고쳐 `3a9ac2e`의 CI는 macOS·Windows 3.10을 포함해 모두 통과했다. 재리뷰가 찾은 3.10·3.11의
  겹친 f-string 수정 `fb2bfba`와 HANDOFF `ce8ac66`이 PR head로 올라갔고, **`ce8ac66`의 CI는 6개 성공·3개 실패**였다. Windows
  3.10·3.13은 길이 임계 테스트가 `make_project`의 CRLF로 파일 길이가 달라져 실패했고(테스트 결함), macOS 3.13은
  `test_stacked_fstring_parsers_do_not_overflow_a_small_stack[annotation|module]`이 1 MiB 스레드에서 SIGBUS(-10)로 죽었다(제품
  결함: 3.12·3.13 파서도 작은 스택을 넘긴다). 둘과 델타 재리뷰(괄호 f-string)를 `1d2cc51`이 고쳤고, `470d06f`(HANDOFF)까지
  push된 **`470d06f`의 CI는 9개 모두 성공**했다(macOS 3.13 SIGBUS 사라짐, Windows 길이 임계 테스트 통과). 그 뒤 여러 관점의
  적대적 리뷰(리뷰어 4·검증자 4, 지적 16개 모두 확인, 반박 0)를 `c3f438c`가 고쳤고, `9234b72`(HANDOFF)까지 push된
  **`9234b72`의 CI는 9개 모두 성공**했다. 그 뒤 3차 적대적 리뷰(4관점, 차단 2·고쳐야 할 것 7·사소한 것, 모두 재현, 반박 0)가
  CLI 명령 스레드의 Ctrl+C 처리(출력 쓰기 중 SIGABRT, 임시 사본 남김)를 막아 병합을 막았다. `7912329`가 고쳤고 이 HANDOFF가
  그 다음 커밋이다(아래 "스레드 구성"·"3차 적대적 리뷰 반영"). 그 뒤 `3d333ff`의 4차 리뷰(C 스택 관점)가 차단 1을 찾았다:
  스레드를 만들 수 없으면 파일마다 1초를 기다렸다(31개 파일 30.3초, 0.3.1 0.26초). 별도 worktree의 분리된 HEAD에서
  `0d15406`가 그것과 고쳐야 할 것 2·사소한 것 3을 고쳤고 `3b7343e`가 HANDOFF다(아래 "4차 리뷰 반영"). 4차 리뷰의 나머지
  관점(interrupts·cli·regress-docs-tests, 검증자 확인)이 차단 2를 더 찾았다: Ctrl+C나 신호 처리기의 예외가
  `threading.Event` 안에 떨어지면 부른 스레드가 자기가 쥔 잠금에서 영원히 멈췄고(3.10–3.14), 계산 스레드가 끝을 알리지
  못하고 죽으면(빠듯한 `ulimit -v`의 MemoryError) CLI가 끝나지 않았다. `983d836`가 비동기 예외 주입을 걷어 내고 협조적
  취소와 신호에 안전한 기다림으로 바꿨고(아래 "4차 리뷰 2–4부 반영"), `4942dc2`(HANDOFF)까지 push됐다. **`4942dc2`의 CI는
  7개 성공·2개 실패**였다. macOS 3.10·3.13에서 새 스트레스 테스트
  `test_caller_waits_survive_signal_exceptions_at_any_point`가 하네스 자신의 코드(호출을 감싼 `try` 밖)에서 `Boom`을 받아
  끝났다(하네스 결함, 아래 "macOS의 늦은 타이머 신호"). `92225f2`가 하네스를 고쳤고 **`92225f2`의 CI는 9개 모두
  성공**했다. 그 뒤 5차 리뷰(동시성, CLI·회귀·테스트·문서 두 관점)가 차단 1을 찾았다: 스레드를 만들 수 없거나 주소
  공간이 빠듯하면 git 작업 트리의 graph가 내부 오류(2)였다(0.3.1·`3d333ff`는 0, 두 관점이 따로 찾았다). 고쳐야 할 것
  5(change-impact의 Ctrl+C가 12–17초 늦음 포함)·사소한 것 6과 함께 `02ff104`가 고치거나 적었고 **`02ff104`의 CI는 9개 모두
  성공**했다. 그 수정분만 다시 본 6차 리뷰가 고쳐야 할 것 1(끝을 알리지 못하고 죽은 작업 스레드의 예외를 Ctrl+C 없이도
  20초 늦게 전함, `02ff104`가 만든 회귀)과 사소한 것 4를 찾았고 이 HANDOFF 커밋이 고치거나 적었다(아래 "6차 리뷰 반영").

## 6차 개선 (2026-11-28, `main` `2cabd5b` 기준)

HANDOFF "남긴 것"의 Django `http_method_names` 두 번 대입(사용자 결정이 필요 없는 거짓 사실)을 고쳤다. 원인은
`analyze_class`가 클래스 속성을 본문의 첫 대입으로 모은 것(`setdefault`)이라 같은 값을 읽는 DRF lookup 속성과 Django·Flask
변환기 `regex`도 같은 거짓 사실을 냈다. Flask 변환기 `regex`를 마지막 대입으로 바꾸자 0.3.1부터 있던 다른 거짓 사실(Werkzeug
`part_isolating`을 보지 않아 세그먼트 하나에만 맞는 변환기를 `{**}`로 냄)이 맞던 출력까지 덮게 되어 함께 고쳤다. 실제 Django
6.1.3·DRF 3.18.3·Flask 3.1.3·Werkzeug 3.1.9를 설치한 스크래치 가상 환경에서 재현하고 확인했다.

| 항목 | 재현(고치기 전, 프레임워크 / pythograph) | 수정과 확인 |
|---|---|---|
| 클래스 속성을 첫 대입으로 읽음(0.3.1부터) | `http_method_names = ["get", "post"]` 뒤 `["get"]`인 뷰: `_allowed_methods()` GET / GET·POST(POST는 405). 기반에서 `["post"]` 뒤 `["get", "post", "delete"]`인 `Child`: GET·POST·DELETE / POST(GET·DELETE가 한계 없이 빠짐). `register_converter`한 `regex = "[0-9]+"` 뒤 `".+"`: resolver `files/<anything:rest>`가 `a/b`와 맞음 / `/files/{}`. `lookup_value_regex = "[0-9]+"` 뒤 `"[^/]+/[^/]+"`: `^things/(?P<pk>[^/]+/[^/]+)/$` / `/things/{}/`(표본 `/things/7/`이 풀리지 않음, `dump_django.py`로 확인). 블록 안 재대입·누적 대입·`del`·풀어 쓰기·import·`global`·`vars()`도 첫 대입이나 기본값을 써서 거짓 method·누락을 냈다 | `routes/classes.py` `class_body_values`가 파이썬이 클래스 사전을 만드는 대로 읽는다: 그 이름을 묶는 마지막 맨 위 문장이 이름 대입이면 그 값, 함수·클래스 정의면 리터럴이 아닌 값, 다른 묶음(`class_body.statement_irregular_names`)이면 모름. `global`·`nonlocal` 선언(`class_body.scope_declarations`)과 이름공간 쓰기(`vars()`·`locals()`·`exec`)는 위치와 무관하게 모름이고, 값 식이 본문이 묶는 이름을 읽어도 모름(모듈 상수로 평가하던 `PATTERN = …; regex = PATTERN`). `ClassInfo.attributes`의 값 식 None이 모름이고 `class_attribute`가 이름공간을 쓴 클래스 뒤의 이름도 모른다고 돌려준다. 모르는 `http_method_names`는 `ANY`와 템플릿 스코프 `route-coverage:`, DRF lookup은 "lookup settings that are not literal", 변환기 `regex`는 dynamic(모두 기존 경로). 결과는 클래스 정의마다 기억한다(약한 참조). `class_body.py`를 `routes/`로 옮겼다(Flask 전용이 아니다) |
| Flask 사용자 변환기의 `part_isolating`(0.3.1부터) | `class A(BaseConverter): regex = ".+"`: `/a/x` 200·`/a/x/y` 404 / `/a/{**}`(`path` 제약). `".*"`, `r"\S+"`, `PathConverter` 하위 클래스의 `regex = ".*?"`, 두 단계 상속, 믹스인 `regex`, `url_map.converters["path"] = A`도 같다 | `routes/flask/converter_class.py`가 `part_isolating`을 Werkzeug대로 구하고(`BaseConverter.__init_subclass__`: 자기 `regex`가 있고 `part_isolating`이 없으면 `"/" not in regex`, Werkzeug 변환기를 상속하지 않는 믹스인의 `regex`에는 돌지 않음), `rules.py` `_isolation`이 규칙의 `final` 부분(`part_isolating`이 아닌 변환기가 있는 세그먼트부터 끝, 같은 세그먼트 앞쪽 포함)을 정한다. 세그먼트 하나에만 맞는 변환기의 `/`와 맞는 정규식은 `/`를 넘지 않는 `regex` 파라미터(`{}`, 원문 `pattern`). 모르면(리터럴 아님, 사슬의 프로젝트 `__init__`·`__new__`·`__getattribute__`·기반 `__init_subclass__`·장식자·메타클래스·이름공간 쓰기, Werkzeug·`object` 밖 기반, 프로젝트 어디서든 본문 밖 `part_isolating` 쓰기 — 이름 쓰기·리터럴 `setattr`·`__setattr__`는 모든 변환기, 계산한 이름의 `setattr(X, …)`는 끝 이름이 사슬 클래스인 변환기) dynamic + "its part_isolating is not known". `part_isolating`인데 정규식에 `/`가 있으면 dynamic |

- **회귀 테스트와 변이**: 새 테스트 `test_class_attributes_follow_the_class_body`(뷰 16개)·
  `test_converter_and_lookup_attributes_follow_the_class_body`·`test_class_body_values_follow_the_last_top_level_binding`(22개)·
  `test_class_body_values_are_remembered`(`tests/test_django.py`), `test_custom_converters_follow_werkzeug_part_isolating`(규칙
  16개)·`test_custom_converter_part_isolating_that_may_change_is_unknown`(규칙 20개)·
  `test_part_isolating_written_outside_the_class_body_is_unknown`(9개)·`test_rule_isolation_follows_werkzeug_final_parts`
  (`tests/test_flask.py`). 스크래치 사본의 변이 27개(첫 대입으로 되돌리기 = `main` 동작, 다른 묶음·`global`·이름공간·
  함수 정의·본문 이름 읽기 무시, 이름공간 뒤 기반 값 넣기, 기억 끄기, 격리 무시·항상 격리·같은 세그먼트 무시·모름을 격리로·
  `/` 정규식 격리·기본 변환기 우선, 본문 밖 쓰기·장식자·메타클래스·이름공간·인스턴스 훅·기반 훅·외부 기반·계산한 이름·
  `__setattr__`·대상 모르는 쓰기 무시, 믹스인 훅, 명시 값 무시)가 모두 하나 이상의 새 테스트에서 실패한다.
- **적대적 입력**(판정은 실제 프레임워크): Flask 사례 56개(`test_client`로 `/r/x`·`/r/x/y`·`/r/` 탐침)에서 거짓·누락이
  `main` 34개·이 판 1개다. 남은 하나는 `part_isolating`이 아니고 정규식에 `/`가 있는 `[a-z]+/[a-z]+`의 `{**}`(두 세그먼트만
  받는다, `main`과 같음, 아래 "남긴 것"). Django·DRF 사례 28개(`experiments/oracle/dump_django.py`의 `_allowed_methods()`·
  resolver 판정)에서 `main` 20개·이 판 0개다. `main`이 맞고 이 판이 모름(`ANY`·dynamic·불투명 등록, 모두 한계로 센다)이 된
  사례는 Flask 11개(값을 정할 수 없는 `part_isolating`: 환경 변수, `__init__`의 `self.part_isolating`, 기반 훅, 블록 안
  재대입, `vars()`, 본문 밖 대입·리터럴·계산한 `setattr`·`type.__setattr__`, 본문 이름을 읽는 값, 앞 세그먼트의 모르는
  변환기 — `main`의 `{**}`는 우연히 맞았다)이고 Django 1개다. Django 하나는 `lookup_value_converter = "int"` 뒤 `"path"`인
  경로 모드 viewset으로, `main`의 `/t/{}/`(`int` 제약)는 표본 `/t/7/`이 풀려 오라클이 통과로 셌지만 실제 변환기는 `a/b`도 받는
  `path`라 템플릿이 틀렸고, 이 판은 가운데 세그먼트의 `path`라 dynamic이다. `main`이 맞고 이 판이 틀린 사례는 없다.
- **실제 프로젝트**(`main` 대 이 판, 같은 명령·고정 `--generated-at`, 스크래치에 얕게 복제): CTFd·redash·indico·flasky·
  microblog·flaskbb·Flask 저장소·healthchecks(`register_converter`한 변환기 둘)·django-oscar·netbox·taiga-back·
  django-rest-framework의 `routes --role server`를 `--framework auto|django|flask`와 `--include-tests` 유무로 돌린 72개
  문서가 종료 코드·표준 오류까지 바이트로 같다(사실이 있는 것은 CTFd 95·redash 37·indico 3·flasky 50·microblog 35·
  healthchecks 178·django-oscar 2개, 나머지는 설정 모듈을 찾지 못하거나 매개변수 수신자 등록이라 0개). healthchecks·CTFd의
  `graph`도 바이트로 같다. 바뀐 모양을 쓰는 프로젝트가 없어 합성 오라클이 주된 근거다.
- **성능**(부하 평균 약 20–30인 기계, 사용자 CPU 초, `main` / 이 판, 두 번씩): Django 깊이 30 사슬 3,000개 1.74–1.85 /
  1.87–1.97, 6,000개 3.58–3.90 / 3.24–3.82, Flask 깊이 30 사슬 6,000개 5.48–5.84 / 6.05–6.78, 격자 너비 8(240개) 1.34–1.45 /
  1.50–1.68. 네 앱 모두 두 판의 문서가 바이트로 같다. 본문 판정을 기억하기 전에는 Django 6,000개가 1.7배였다(등록마다
  사슬의 모든 본문을 다시 걸었다).
- **검증**: 3.13.18 전체 테스트 1807 passed, 4 skipped(`main`의 1770 + 새 37), 커버리지 94.34%(하한 90%, `class_body.py`·
  `rules.py` 100%, `classes.py` 98%, `converter_class.py` 99%). 3.10.20·3.11.18·3.12.3·3.14.6 전체 테스트는 마지막 테스트
  보강(`builtins.object`·직접 등록 변환기·속성 대상 `setattr` 사례) 전 트리에서 모두 1806 passed, 4 skipped였고 보강 뒤
  `tests/test_flask.py`·`test_django.py`·`test_fixtures.py`를 3.10·3.14에서 다시 돌려 통과했다. ruff·format·mypy(`--platform`
  win32·linux·darwin) 통과, CLI 계약 0/2/64(개발 설치와 새 가상 환경에 설치한 wheel), 자기 분석 `graph --project .`
  `unparsedFiles` 0·표준 오류 0바이트, 라우트 오라클(`run_all.py`, Django 5.2.17·DRF 3.18.1·Flask 3.1.3) 정밀도 69/69·28/28
  (기록 파일 변화 없음), 라우트 golden 변화 없음. Windows·macOS 실행은 CI만 확인한다. GLM 리뷰(`packet-ask`)는 이 환경에 없어
  받지 못했다.
- **이번에 하지 않은 것**: Flask 조건부 등록(사용자 결정), `url_map.add(Rule(...))`·Werkzeug `Map` 직접 사용 계수(새 한계 문장이
  필요해 별도 PR), 다시 묶인 기반 클래스 이름(이름 해석 문제, 별도 검토), 클래스 속성의 본문 밖 쓰기·장식자·메타클래스·훅
  (아래 "남긴 것"), 릴리스(관리자).

### 6차 개선 리뷰 반영 (PR #37, `671ec72` 이후)

실제 Flask 3.1.3·Werkzeug 3.1.9와 Django 5.2.19·DRF 3.18.3으로 돌린 독립 리뷰(차단 1·고쳐야 할 것 3·사소한 것 2)를
고쳤다. 리뷰어 앱(Flask 31개 `s01`–`s25`·`t01`–`t06`, Django 12개 `e01`–`e12`)과 하네스를 그대로 다시 썼다(Django 오라클은
5.2.17). "프레임워크 / `main` / `671ec72` / 이 판"이다.

| 지적 | 재현 | 반영 |
|---|---|---|
| B1(차단): 클래스 본문 밖 `part_isolating` 쓰기를 놓침 | `configure(klass, **kw)`의 `setattr(klass, k, v)`, 프로젝트 기반 classmethod의 `setattr(cls, k, v)`, 계산한 이름의 `type.__setattr__(A, NAME, False)`, `builtins.setattr(A, 'part_isolating', False)`, `from conv import A as Conv; setattr(Conv, NAME, False)`: 모두 Werkzeug는 여러 세그먼트를 받음 / `{**}`(맞음) / `{}`(거짓, 한계 없음) / dynamic. 계산한 이름 쓰기를 대상 끝 이름이 사슬 클래스 이름과 같을 때만 묶었다 | `scan_part_isolating_writes`가 계산한 이름의 `setattr`을 모듈 맨 위에서 대상이 이름 해석기로 모듈 수준 프로젝트 클래스에 풀릴 때만 그 클래스(풀린 이름)에 묶고, 함수·클래스·람다·내포 식 안이나 풀리지 않는 대상은 모든 사용자 변환기에 닿게 한다. 계산한 이름의 `__setattr__`, 속성 모양 `setattr`·`delattr`(`builtins.setattr`), 값으로 넘긴 `setattr`(`apply = setattr`), `exec`·`eval`(`builtins.` 포함, `model.eval()` 같은 메서드는 아님)도 모든 변환기에 닿는다 |
| S1: 근사 MRO의 다이아몬드 거짓 사실 | `D, E, F(BaseConverter)`, `E: regex='.+'`, `C(D, F): part_isolating=False`, `B(D, E)`, `A(B, C)`: 실제 MRO A B C D E F라 False / `{**}`(맞음) / `{}`(거짓) / `{**}`. 거울 사례(`s06`)는 `main`·`671ec72` 모두 거짓 `{**}`, 이 판은 `{}`(맞음). Django `e06`(다이아몬드 `http_method_names`)·DRF `e11`도 `main`·`671ec72`가 거짓 | `classes._Linearizer`가 사슬을 C3로 편다(외부 클래스·해석 실패는 기반을 모르는 잎, 해석 실패는 기반 목록에서 하나로 본다). 병합에 실패한 모순 계층(파이썬 TypeError)은 근사 순서와 `order_known=False`를 남기고 속성을 모두 모른다. 기반이 하나이거나 기반 사슬끼리 겹치지 않으면 병합 없이 잇고, 기반이 둘 이상인 클래스의 결과는 같은 이름 해석기의 호출들이 함께 기억한다(아래 성능). Flask `methods`·`part_isolating`·Django·DRF 속성이 모두 이 사슬을 쓴다 |
| S2: 변환기 `regex`가 Werkzeug 기반을 무시 | `class A(PathConverter, M)`(`M.regex='[0-9]+'`): `/r/a/b` 200 / `{}` / `{}` / dynamic. `class A(UnicodeConverter): regex='[0-9]+'`: `/r/abc` 200 / `int` 제약 / `int` 제약 / dynamic. `class A(AnyConverter): regex='.+'`(`any(abc,xyz)`): `/r/qqq` 404 / `{**}` / `{}`(`.+`) / dynamic | 사슬에 Werkzeug 밖 외부 기반·해석 실패가 있거나 인스턴스마다 `self.regex`를 정하는 Werkzeug 변환기(`UnicodeConverter`·`AnyConverter`·`NumberConverter`·`IntegerConverter`·`FloatConverter`)가 있으면 `regex`를 모른다. 앞선 외부 클래스가 가리면 모른다(아래 S3). Django·Flask 변환기 모두 `classes.instance_may_set`으로 클래스 장식자·클래스 키워드·이름공간 쓰기·`__getattribute__`·기반 `__init_subclass__`·`self.regex`를 쓰거나 `setattr`·`exec`를 쓰거나 객체를 다른 호출에 넘기는 생성 메서드가 있으면 모른다(`super().__init__`·`Base.__init__(self, …)` 위임은 그대로). `part_isolating`도 같은 판정을 쓰고(전에는 모든 `__init__`을 모름으로 봤다), Werkzeug 변환기는 클래스 사전에 직접 둔 값만 쓴다(값을 물려받는 `UnicodeConverter` 등 뒤에 클래스가 있으면 모른다) |
| S3: 문서의 과장, 앞선 프레임워크 클래스 | `class V(View, M)`(`M.http_method_names=['get']`): GET·POST·DELETE / GET / GET / `ANY`와 한계 | `classes.info_from_chain`이 투명하지 않은 외부 클래스(투명한 믹스인·표의 `mixin`·`ViewSetMixin` 제외)나 해석 실패 뒤의 프로젝트 클래스가 묶은 속성을 모른다고 둔다. README(영·한)·`docs/HTTP-ROUTES.md`·CHANGELOG를 코드가 하는 일과 남은 모양으로 고쳤다 |
| N1: 이름공간 쓰기를 놓치는 모양 | 람다 기본값의 바다코끼리(`t06`): 여러 세그먼트 200 / `{}`(`[a-z]+`) / `{}`(`.+`) / dynamic. 3.13 매개변수 주석의 바다코끼리, `exec(code, None)`·`exec(code, closure=None)`, `eval("(regex := …)")` | `class_body._bindings`가 둘러싼 범위에서 평가하는 부분(장식자·기본값·매개변수·반환 주석·람다 기본값·첫 반복 대상·값 없는 주석의 주석 식)을 걷고, `_writes_namespace`가 모든 `exec`·`eval` 호출과 `sys._getframe()`·`inspect.currentframe()`을 이름공간 쓰기로 본다. 메서드 본문의 바다코끼리·`exec`는 보지 않는다(흔한 코드라 정밀도를 지나치게 잃는다) |
| N2: 세지 않는 거짓 method | Django `e02`(다른 클래스를 돌려주는 프로젝트 클래스 장식자), `e03`(기반 `__init_subclass__`가 `cls.http_method_names`를 씀), `e12`(본문 밖 `V.http_method_names = …`): 세 판 모두 거짓 | 이번에는 고치지 않고 "남긴 것"에 적었다. 본문 밖 쓰기는 `part_isolating`처럼 프로젝트 전체를 보면 흔한 `setattr(self, k, v)` 때문에 거의 모든 클래스 뷰가 `ANY`가 되어 대상 묶기 설계가 필요하다 |

- **회귀 테스트와 변이**: 새 테스트 `test_attribute_lookup_follows_c3_and_framework_bases`·`test_class_chain_matches_python_c3`
  (무작위 계층 80개를 실제로 실행해 `__mro__`와 비교, 파이썬이 거부한 계층은 순서를 모름)·
  `test_custom_converter_regex_follows_the_converter_object`·
  `test_custom_converter_attributes_stay_unknown_when_any_reading_is_unsound`와 넓힌
  `test_part_isolating_written_outside_the_class_body_is_unknown`(B1 다섯 모양과 값 `setattr`·`exec`·별칭·매개변수가 가린
  클래스 이름)·`test_class_body_values_follow_the_last_top_level_binding`(N1 모양 9개)이 `671ec72` 코드에서 실패한다.
  `test_class_analysis_matches_the_path_by_path_reference`의 오라클을 경로마다 다시 펴 C3로 잇는 것으로 바꾸고 사슬·순서
  표시까지 비교한다(함께 쓰는 기억이 다른 클래스에서 시작한 분석을 바꾸지 않는지도 본다). 스크래치 사본의 변이 45개(앞선 판정
  15개를 새 코드에 맞춘 것, B1 8개, S1–S3 16개, N1 6개)가 모두 하나 이상의 테스트에서 실패한다.
- **다시 잰 적대적 입력**: 리뷰어 Flask 앱 31개에서 거짓·누락이 `main` 13·`671ec72` 12·이 판 2다(`t04`는 하네스가 함수 안 뷰
  usr를 거르지 못해 손으로 판정했다: `main` `{**}` 거짓, 두 판 `{}`). 남은 둘은 `/`를 담은 정규식의 `{**}`(`s12`, 세 판
  같음)와 `Map` 하위 클래스 앱(`s25`, 앱을 찾지 못한다는 문서 전체 한계, 세 판 같음)이다. 리뷰어 Django 앱 12개에서 `main` 7·
  `671ec72` 6·이 판 3(N2의 `e02`·`e03`·`e12`, 세 판 같음)이다. 앞선 Flask 56개는 `main` 34·이 판 1(`c05`), Django 28개는
  `main` 20·이 판 0이다. 네 집합 모두 `main`이 맞고 이 판이 틀린 사례는 없다. `main`이 맞고 이 판이 모름(한계로 셈)이 된
  사례는 앞선 Flask 11개와 Django 1개 그대로이고, 리뷰어 집합에서는 Flask `s07`·`s09`(`main`의 `int` 제약은 실제로는 틀렸다,
  `/r/abc` 200)뿐이다.
- **실제 프로젝트**(`main` 대 `d2d7dda`, 같은 명령·고정 `--generated-at`, 같은 커밋으로 다시 복제): 앞선 12개 프로젝트의
  `routes --role server` 72개 문서(`--framework auto|django|flask` × `--include-tests` 유무)가 종료 코드·표준 오류까지 바이트로
  같고, healthchecks·CTFd의 `graph`도 바이트로 같다(graph도 `analyze_class`를 쓴다). 바뀐 모양을 쓰는 프로젝트가 없어 합성
  오라클이 주된 근거라는 점은 그대로다.
- **성능**(부하 평균 약 7–20, 사용자 CPU 초, `main` / 이 판, 두 번씩): Flask 깊이 30 사슬 6,000개 5.07–5.16 / 5.23–5.32, 격자
  너비 8(240개) 1.26–1.32 / 0.82–0.83, Django 깊이 30 사슬 6,000개 2.85–3.14 / 3.10–3.11. 세 앱 모두 두 판의 문서가 바이트로
  같다. C3를 처음 넣었을 때는 격자가 2.3배, 기억을 모든 클래스에 함께 쓰면 사슬이 1.2–1.45배였다(깊이마다 다른 키가 쌓인다).
- **검증(`d2d7dda`)**: 3.13.18 전체 테스트 1830 passed, 4 skipped(`main`의 1770 + 새 60), 커버리지 94.36%(하한 90%,
  `class_body.py`·`rules.py` 100%, `classes.py` 98%, `converter_class.py` 96%), 3.10.20·3.14.6 전체 테스트 모두 1830
  passed, 4 skipped. ruff·format·mypy(`--platform` linux·win32·darwin) 통과, CLI 계약 0/2/64(개발 설치와 새 가상 환경에
  설치한 wheel), 자기 분석 `graph --project .` `unparsedFiles` 0·표준 오류 0바이트, 라우트 오라클(`run_all.py`, Django
  5.2.17·DRF 3.18.1·Flask 3.1.3) 정밀도 69/69·28/28(기록 파일 변화 없음), 라우트 golden 변화 없음. 3.11·3.12와 Windows·macOS는
  CI만 확인한다. GLM 리뷰(`packet-ask`)는 이 환경에 없어 받지 못했다.

### 6차 개선 재확인 반영 (`675cefd` 이후)

`675cefd`를 다시 본 좁은 재확인(고쳐야 할 것 2·사소한 것 2, B1·S2는 고쳐졌고 S1·S3는 해석한 기반에서만 고쳐졌다는 판정)을
고쳤다. 리뷰어 도구(`flask_cases3/4.py`, `my_django_cases2/3.py`, `fuzz_gen.py`·`fuzz_gen2.py`)를 그대로 다시 썼다.
"프레임워크 / `main` / `675cefd` / 이 판"이다.

| 지적 | 재현 | 반영 |
|---|---|---|
| S-A: 해석하지 못한 기반을 모두 한 잎으로 합침 | Django `f03`(`B(make())`와 `Mixin(object)`의 `http_method_names`): `Made`의 기반이 앞서 GET만 / POST·DELETE / POST·DELETE / `ANY`와 한계. 변환기 `g01`(`AfterCall(FromCall, ObjectMixin)`, `FromCall(make())`): `make()` 결과의 `[a-z]+/[a-z]+`가 앞섬 / `/f/{}/`(`int`) / 같음 / dynamic. Flask `u07`(`class M(object): regex = '.+'`, `A(M, BaseConverter)`): 세그먼트 하나의 `.+` / 거짓 `{**}` / dynamic(맨 `object`가 해석 실패라 순서를 모름) / `{}`(`.+`, 맞음) | `classes._Linearizer`가 해석하지 못한 기반을 기반을 적은 자리(클래스 id, 순번)마다 다른 잎(`_Unresolved`)으로 C3에 넣는다(`_class_key`가 자리마다 다른 키, 밖으로는 None). 깊이·다시 펴는 상한으로 멈춘 프로젝트 기반도 그 자리의 잎이다. 모듈이 어떻게든 묶지 않은 맨 `object`(조건부 대입·반복 변수·`global`·이름공간 쓰기·`*` import가 가리면 아님, `_unbound_builtin`)는 `builtins.object`, `Generic[T]`는 `typing.Generic`이고, 그 밖의 첨자 기반은 `__class_getitem__`이 다른 클래스를 돌려줄 수 있어 해석 실패다. Django 변환기 `regex`는 사슬에 해석 실패가 있으면 읽지 않는다(그 기반이 프로젝트 클래스의 하위 클래스면 실제 C3에서 그 클래스 앞에 온다: `LateSub(MidDigits, make_sub())`). `test_class_chain_matches_python_c3`의 무작위 계층에 호출 결과 기반과 맨 `object`를 섞어 해석 실패 자리까지 `__mro__`와 비교한다 |
| S-B: 생성 메서드 위임을 너무 넓게 믿음 | `u01`·`u02`(`__new__`가 `Other(map)`·`PathConverter(map)`를 돌려줌), `u10`(`self.__class__ = Other`), `u11`(사슬 밖 `Helper.__init__(self)`): 모두 여러 세그먼트 200 / `{}`(누락) / `{}`(누락) / dynamic. 고치는 중에 같은 종류를 더 찾았다(이 판의 테스트, Flask 3.1.3 확인): `super().setup()`·`super(C, self).setup()`, `me = self; configure(me)`, `configure(*[self])`, 묶인 메서드(`hooks = [self.setup]`)·property 설정자(`self.mode = …`), 다시 묶은 `super`(모듈의 `def super`, 함수 안 `def super`), `return Weird.__new__(cls)`: 실제 `regex`는 `.+` / `int` / `int`(`super(C, self)`·다시 묶은 `super`는 dynamic) / dynamic | `instance_may_set`: `__new__`는 `return super().__new__(cls, …)`(나머지 인자는 이름) 하나만 그대로이고 그 밖은 바꿀 수 있다고 본다. `__init__`은 어떤 객체든 그 속성·`__class__`를 쓰거나 지우면, 이름을 계산해 쓰거나 코드를 실행할 수 있는 이름을 쓰면, 만든 객체가 빠져나가면(`_escapes`) 바꿀 수 있다. `self`는 사슬의 프로젝트 클래스가 리터럴이 아닌 값(함수·property 같은 서술자일 수 있다, `_active_members`)으로 묶지 않은 속성의 읽기·쓰기와 사슬 안 클래스로의 생성 메서드 위임(`<사슬 클래스>.__init__(self, …)`, `super(<사슬 클래스>, self)`)에만 쓸 수 있고, 메서드 호출·묶인 메서드 읽기·property 읽기·쓰기·다른 호출의 인자(키워드 인자를 받는 위임 포함)·다른 이름·목록·람다·비교는 빠져나간다고 본다. `super(…)` 결과도 객체에 묶인 대리자라 `__init__`·`__new__` 밖 속성은 빠져나간다. 함수(`_local_names`: 매개변수·대입·안쪽 정의·import·`global`·`except … as`·`match`)나 모듈이 `super`를 묶으면 내장으로 보지 않는다 |
| N-a: 가려진 표 값과 Django 기본값 | 해석하지 못한 기반 뒤 `LogoutView`: 표의 POST만 냈다. 리뷰어 `fuzz_gen2` "default-used"(어느 클래스도 `http_method_names`를 묶지 않고 해석 실패 기반이 있는 뷰가 Django 기본값으로 핸들러를 모두 냄): h1 19·h2 23 | 표 값(`FRAMEWORK_HTTP_METHOD_NAMES`)은 앞에 가릴 수 있는 클래스·해석 실패가 있으면 모른다(`_add_external`의 `shadowed`). Django 기본값은 바꾸지 않았다: 기존 정책("method를 확정하지 못한 뷰(모르는 기반 클래스)"는 아는 method + 템플릿 스코프 `route-coverage:`, `ViewResolution.uncertain`)이 이미 세고, 기본값을 모름으로 바꾸면 표에 없는 외부 기반(서드파티 믹스인)도 같은 이유로 막아야 해 실제 프로젝트의 클래스 뷰 다수가 `ANY`가 된다. 아래 "남긴 것"에 적었다 |
| N-b: "별칭은 풀린 클래스" 문구가 넓음 | `T = A; setattr(T, NAME, False)`는 `T`가 모듈 변수로 풀려 모든 변환기에 닿는다(넓게 잡는 쪽) | import 별칭만 풀린 클래스로 묶고 `T = A` 같은 대입 별칭은 모든 사용자 변환기에 닿는다고 README·`docs/HTTP-ROUTES.md`·CHANGELOG를 고쳤다(코드는 그대로) |

- **회귀 테스트와 변이**: 넓힌 `test_class_chain_matches_python_c3`(호출 결과 기반·맨 `object`)·
  `test_attribute_lookup_follows_c3_and_framework_bases`(`f03`·해석 실패 뒤 `LogoutView`)·
  `test_converter_and_lookup_attributes_follow_the_class_body`(`g01`·`LateSub`)·
  `test_custom_converter_regex_follows_the_converter_object`(생성 메서드 모양 17개, `conv.py`의 조건부 `object`, `Generic`
  밖 첨자 기반)·`test_custom_converters_follow_werkzeug_part_isolating`(맨 `object` 믹스인)·
  `test_class_analysis_matches_the_path_by_path_reference`(오라클의 자리 잎)와 새
  `test_instance_may_set_follows_constructor_shapes`(23개)가 `675cefd` 코드에서 실패한다. 스크래치 사본의 변이 64개(앞선
  45개를 새 코드에 맞춘 것과 S-A 6개·N-a 1개·S-B 12개: 한 키로 합치기, 맨 `object` 해석 끄기·다시 묶여도 풀기, `Generic`
  첨자 끄기·모든 첨자 풀기, 해석 실패 사슬의 `regex` 읽기, 상한 잎 공유, 가려진 표 값 읽기, 모든 `__new__` 믿기·순수 위임
  안 믿기, `__class__` 무시, 사슬 밖 `__init__` 믿기, `super` 대리자 메서드·별칭·목록 믿기, 다시 묶은 `super` 믿기(모듈·함수),
  `self` 메서드 호출 믿기, 묶인 메서드·서술자 믿기, 리터럴 값도 서술자로 보기, `super` 없는 `__new__` 위임 믿기) 중 63개가 하나
  이상의 테스트에서 실패한다. 남은 하나(`self` 메서드 호출 믿기)는 이제 같은 동작이다: 프로젝트 클래스가 정의한 메서드는 모두
  `_active_members`라 읽기만으로 빠져나가고, 그 밖에 부를 수 있는 것은 Werkzeug 메서드나 `self`가 먼저 빠져나가야 만들 수
  있는 값뿐이다(부르기 판정은 넓게 잡는 쪽으로 남겼다).
- **다시 잰 적대적 입력**(거짓이거나 한계 없이 빠진 사실): 리뷰어 Flask 앱 43개(`t04`는 하네스 결함이라 42개 비교)
  `main` 20·`675cefd` 6·이 판 2, Django `e*` 12개 7·3·3, `my_django_cases2` 4개 4·4·0, `my_django_cases3` 2개 2·1·0,
  앞선 Flask 56개 `main` 34·이 판 1, Django 28개 20·0. 남은 것은 앞과 같다(Flask `s12`·`s25`·`c05`, Django N2 `e02`·`e03`·
  `e12`, 모두 세 판 같음). 퍼저(`fuzz_gen.py` 150개씩 g1·g2, `fuzz_gen2.py` 150개씩 h1·h2): 거짓·누락이 g1 `main` 0·12 /
  `675cefd` 0·0 / 이 판 0·0, g2 1·13 / 0·0 / 0·0, h1 33·5 / 25·0 / 19·0, h2 41·5 / 26·0 / 23·0이고, 이 판의 h1·h2 거짓은
  모두 위 N-a의 "default-used"(프로젝트 묶음 거짓 `main` 14·18, `675cefd` 7·4, 이 판 0)다. 모든 집합에서 `main`이 맞고(모름
  포함) 이 판이 틀린 사례는 없다. `675cefd`가 맞고 이 판이 틀린 것은 h1 `V55`·h2 `V399` 둘로, `675cefd`는 한 잎으로 합친
  해석 실패 때문에 순서를 모순으로 봐 우연히 `ANY`였고 이 판은 `main`과 같은 기본값(N-a 정책, 한계로 셈)이다.
- **실제 프로젝트**(`main` 대 이 판, 같은 12개 프로젝트를 같은 커밋으로 다시 복제): `routes --role server` 72개 문서
  (`--framework auto|django|flask` × `--include-tests` 유무)가 종료 코드·표준 오류까지 바이트로 같고(사실이 있는 것은 앞과 같은
  CTFd 95·redash 37·indico 3·flasky 50·microblog 35·healthchecks 178·django-oscar 2개), healthchecks·CTFd의 `graph`도 바이트로
  같다(맨 `object` 판정이 `graph`의 `analyze_class`에도 닿는다). 바뀐 모양을 쓰는 프로젝트가 없어 합성 오라클이 주된 근거다.
- **성능**(부하 평균 약 2, 사용자 CPU 초, `main` / 이 판, 두 번씩): Flask 깊이 30 사슬 6,000개 4.75–4.79 / 5.01–5.23, 격자
  너비 8(240개) 1.27–1.33 / 0.81–0.81, Django 깊이 30 사슬 6,000개 2.76–2.79 / 2.93–3.01. 세 앱 모두 두 판의 문서가
  바이트로 같다.
- **검증(이 커밋)**: 3.13.18 전체 테스트 1853 passed, 4 skipped(`675cefd`의 1830 + 새 23), 커버리지 94.41%(하한 90%,
  `class_body.py`·`rules.py` 100%, `classes.py` 99%, `converter_class.py` 97%), 3.10.20·3.14.6 전체 테스트 모두 1853
  passed, 4 skipped. ruff·format·mypy(`--platform` linux·win32·darwin) 통과, CLI 계약 0/2/64(개발 설치와 새 가상 환경에
  설치한 wheel), 자기 분석 `graph --project .` `unparsedFiles` 0·표준 오류 0바이트, 라우트 오라클(`run_all.py`, Django
  5.2.17·DRF 3.18.1·Flask 3.1.3) 정밀도 69/69·28/28(기록 파일 변화 없음), 라우트 golden 변화 없음. 3.11·3.12와 Windows·macOS는
  CI만 확인한다. GLM 리뷰(`packet-ask`)는 이 환경에 없어 받지 못했다.

## 5차 개선 (2026-11-25, `main` `1b3812a` 기준)

HANDOFF "남긴 것"의 Flask `MethodView` 상속 `methods` 누락(사용자 결정이 필요 없는 사실 누락)을 고쳤다. 실제 Flask 3.1.3·
Werkzeug 3.1.9를 설치한 스크래치 가상 환경에서 합성 앱 76개를 만들어 `url_map`과 pythograph 사실을 비교했고, 그 과정에서 같은
판정의 거짓 사실 모양도 찾아 함께 고쳤다. 고치기 전 재현, 고친 뒤 같은 확인, 수정을 되돌린 코드와 변이에서 실패하는 회귀
테스트를 확인했다. 모두 0.3.1부터 있었다.

| 항목 | 재현(고치기 전, Flask `url_map` / pythograph) | 수정과 확인 |
|---|---|---|
| 기반이 `methods`를 정의한 `MethodView` 하위 클래스의 method 누락 | `class Base(MethodView): methods = ["GET", "POST"]; def get` 뒤 `class Child(Base): def put` 등록: GET·POST·PUT / GET·POST(PUT이 한계 없이 빠짐). 믹스인 앞뒤(`class C(Methods, MethodView)`·`class C(MethodView, Methods)`), 두 기반(`Both(Left, Right)`), 다이아몬드, 깊은 사슬, 다른 모듈·별칭 import·모듈 속성 기반, 블루프린트·변수·호출 모양 등록도 같다. `analyze_class`의 사슬 첫 `methods` 정의만 읽었다(`docs/HTTP-ROUTES.md`는 합집합이라고 적고 있었다) | 새 `routes/flask/view_methods.py`의 `ClassViewMethods`가 Flask처럼 구한다: 본문이 정의하면 그 값(마지막 대입), 본문이 정의하지 않은 `MethodView` 하위 클래스는 직접 기반을 따라 내려가며 본문이 정의한 값·믹스인의 보통 조회 값을 모으고(같은 기반은 한 번) 사슬 전체의 핸들러 이름을 더한 합집합(`__init_subclass__`), 그 밖은 보통 속성 조회(외부 `View`에서 None으로 멈춘다). `_class_handlers`가 이 값을 쓰고, 클래스(정의 노드)마다 값과 사슬을 기억한다. `classes.py`에 `class_chain`·`own_assignment`를 더했다 |
| 같은 판정의 거짓 사실 | 본문 `methods = None` + `def put`: GET / PUT. 본문에서 두 번 대입(`["GET"]` 뒤 `["POST"]`): POST / GET. `class Late(View, Methods)`(믹스인 `methods = ["post"]`): GET / POST. 기반에 본문 밖 쓰기 `Plain.methods = ["POST"]`(`View`): POST / GET. `super().__init_subclass__`를 부르지 않는 기반 훅: GET / GET·POST. 옵션을 쓰는 훅(`cls.methods = ["DELETE"]`): DELETE / POST. 조건 안에서만 `super()`를 부르는 훅을 클래스 키워드로 건너뜀: GET / GET·POST. 함수가 아닌 `__init_subclass__ = classmethod(...)`: GET / GET·POST | 앞의 셋은 정확한 값이 됐다. 조회가 지나는 클래스(기반 포함)에 본문 밖 쓰기가 있거나, 프로젝트 기반의 `__init_subclass__`가 옵션 속성을 쓰거나 함수 정의가 아니거나, 본문에 `methods`가 없는 `MethodView` 하위 클래스에서 `MethodView`보다 앞선 프로젝트 기반 훅이 본문 맨 위 문장에서 `super().__init_subclass__(…)`를 부르지 않으면 값을 모르므로 `ANY` + 템플릿 스코프 `route-coverage:`다. 등록한 클래스 자신의 훅(하위 클래스에만 돈다)과 `MethodView`보다 뒤의 훅은 보지 않는다 |

- **회귀 테스트와 변이**: 새 테스트 `test_method_view_subclasses_union_inherited_methods`·
  `test_class_view_methods_through_writes_and_subclass_hooks`·`test_class_view_methods_are_remembered`(같은 클래스 40번 등록에
  값 계산 1번)·`test_method_view_lattice_visits_each_base_once`(깊이 12 다이아몬드 격자에서 기반마다 한 번). 앞의 셋은 `main`의
  `_class_handlers`로 되돌린 코드에서 실패한다. 스크래치 사본의 변이 17개(`main` 코드, 기반 값 더하기·내려가기·핸들러 더하기·
  기억·기반 쓰기·조회 쓰기·`View`에서 멈춤·마지막 대입·`None` 정의·훅 옵션 쓰기·훅 `super()`·`MethodView` 앞 훅만·`super()`
  판정·자기 훅 제외·본 기반 건너뛰기를 각각 끄거나 바꾼 것, 맨 위 문장의 `super()`만 받는 것)가 모두 하나 이상의 테스트에서
  실패한다.
- **적대적 입력**(76개, 판정은 Flask 3.1.3 `url_map`): 위 표의 모양과 함께 리터럴이 아닌 정의(이름·`frozenset`·`+`), 빈 목록·
  `None` 기반, 소문자 동사, 주석 대입(`ClassVar`), 튜플·집합, `put = B.post` 같은 대입 핸들러, `get = None`, `async def`, 메타클래스
  키워드, `Generic[T]` 기반, 중첩 클래스 기반, 앱 팩토리 지역 클래스, 함수가 만든 클래스, 조건부 기반 정의, 다시 묶인 기반 이름,
  `required_methods` 클래스 속성, `methods=`를 준 등록, `login_required(...)`로 감싼 뷰, 깊이 41 사슬, 모르는 외부 믹스인, 블록 안
  `methods`. `main`은 48개에서 사실이 빠지거나 거짓이었고(거짓 12개), `e7e8180`은 1개였다(다시 묶인 기반 이름 `class B` 두 번 —
  `main`의 거짓 DELETE가 그대로 남고 맞는 GET이 더해졌다, 아래 "남긴 것"). 이 문장은 그 76개에 대해서만 맞았다: 목록의
  메타클래스(`ABCMeta`)·블록 안 `methods`(실행되지 않는 `if DEBUG:`) 사례는 우연히 맞는 무해한 변형뿐이었고, 리뷰가 찾은 일반
  모양(옵션을 쓰는 메타클래스·장식자, 실행되는 블록 안 대입, 일찍 끝나는 훅)은 `e7e8180`에서 틀렸다. 아래 "5차 개선 리뷰
  반영"에서 고치고 다시 쟀다. 51개의 출력이 바뀌었다. 새 `ANY` 16개 중 14개는
  빠지거나 거짓이던 사실을 대신하고, 2개는 맞던 사실을 대신한다(하위 클래스 정의 뒤의 기반 쓰기, `MethodView` 앞 믹스인의
  `super()` 없는 훅 — 정밀도만 잃는다). `methods = []` 기반 아래 하위 클래스 2개는 `ANY`와 그 한계 대신 Flask와 같은 GET이다.
  한계 수가 줄어든 사례는 셋이고 모두 Flask `url_map`으로 증명했다: 그 두 라우트의 `route-coverage:` 1개와 usr 없는 `ANY`의
  `missing-route-usrs` 1개, `class M(View, A)`를 기반으로 둔 하위 클래스의 usr 없는 거짓 POST가 usr 있는 GET이 된
  `missing-route-usrs` 1개다. 핸들러 없는 method가 더해진 곳(`/child` POST 등)과 새 `ANY`에서는 `missing-route-usrs`가 는다.
- **실제 프로젝트**(`main` 대 이 판, 같은 명령·고정 `--generated-at`): flaskbb·flasky·microblog·pgadmin4(`web/pgadmin`의 파이썬
  파일)의 server routes와 `--include-tests`, Flask 저장소 자체 테스트와 examples 셋(tutorial·javascript·celery), flaskbb의
  graph·schema·client 15개 문서가 모두 바이트로 같다. flaskbb·pgadmin4·Flask 테스트의 클래스 뷰 등록은 헬퍼 함수의 매개변수
  수신자(`register_view(bp, …)`, `cls.as_view`)나 테스트 함수의 앱 매개변수를 거쳐 사실이 아니라 계수이고, flasky·microblog·
  examples는 클래스 뷰를 쓰지 않아 이 경로를 타지 않는다. 그래서 합성 오라클이 주된 근거다. 라우트 오라클(`run_all.py`)은
  정밀도 69/69·28/28, 기록 파일 변화 없음.
- **성능**(`e7e8180`, 부하 평균 약 30인 기계, 사용자 CPU 초, 두 번씩): 사슬 깊이 3의 클래스 N개를 두 번씩 등록한 모듈에서 `main` /
  이 판이 N=1,000 1.72–2.13 / 2.46–2.47, N=2,000 3.38–3.43 / 4.34–4.89다(이 판은 사실을 4배 낸다). 두 판 모두 N에 선형이다.
  이 측정은 깊이 3 사슬만 덮었고, 리뷰가 잰 깊은 사슬·격자에서는 2–3배 느렸다(아래 리뷰 반영 S4).
- **검증(`e7e8180`)**: 전체 테스트 3.10.20·3.11.18·3.12.3·3.13.18·3.14.6 모두 1745 passed, 4 skipped(기존 1741 + 새 4, 건너뜀은
  기존 대소문자 구별 3개·Windows 전용 1개), 3.13 커버리지 94.13%(하한 90%, `view_methods.py` 98%), ruff·format·mypy(`--platform`
  win32·linux·darwin) 통과, CLI 계약 0/2/64(개발 설치와 새 가상 환경에 설치한 wheel), 자기 분석 3.10·3.13·3.14 `unparsedFiles` 0·
  표준 오류 0바이트. 라우트 golden·오라클 기록은 바뀌지 않았다(fixture의 `ItemAPI`는 본문이 `methods`를 정의한다). Windows·macOS
  실행은 CI만 확인한다. GLM 리뷰(`packet-ask`)는 이 환경에 없어 받지 못했다.
- **이번에 하지 않은 것**: `url_map.add(Rule(...))` 계수(드물고 새 한계 문장이 필요하다), Flask 조건부 등록(사용자 결정), 다시 묶인
  기반 클래스 이름(이름 해석의 문제라 같은 `analyze_class`를 쓰는 Django·DRF 클래스 뷰에도 닿을 수 있어 따로 봐야 한다), 릴리스
  (RELEASING에 따라 관리자가 한다).

### 5차 개선 리뷰 반영 (PR #36, `e7e8180` 이후)

실제 Flask 3.1.3·Werkzeug 3.1.9로 돌린 독립 리뷰(차단 0·고쳐야 할 것 4·사소한 것 3, `main`이 맞고 `e7e8180`이 틀린 사례 0,
Django·DRF 출력은 바이트로 같음)를 고쳤다. 리뷰어 앱(`a0`, `a01`–`a18`)과 성능 앱을 그대로 다시 썼다. "Flask / `e7e8180` / 이
판"이다(OPTIONS·GET 옆의 HEAD는 생략).

| 지적 | 재현 | 반영 |
|---|---|---|
| S1: 다음 훅을 건너뛸 수 있는 훅의 거짓 사실(`a15`) | `if skip: return` 뒤 `super()`(클래스 키워드 `skip=True`), `super(MethodView, cls)`, `try … except ValueError: return` 뒤 `super()`: 셋 다 GET / GET·POST(한계 없음) / `ANY`. 리뷰 밖 `yield`를 담은 훅도 같다 | 새 `routes/flask/class_body.py` `calls_super_hook`이 본문 맨 위 문장의 호출만 받고, 그 앞 문장이 `return`·`raise`를 담으면(안쪽 정의 제외) 부르지 않는다고 본다. 인자 없는 `super()`와 `super(<정의한 클래스>, <첫 매개변수>)`만 받고 `yield`를 담거나 `async def`인 훅은 부르지 않는다고 본다. 안쪽 함수의 `return`과 `super(Own, cls)`는 합집합 그대로다(GET·POST) |
| S2: 본문 블록·다른 문장의 묶음(`a10`·`a16`) | `if FLAG: methods = ["POST"]`: POST / GET·POST. `try: methods = ["PUT"]`: PUT / GET. `if FLAG: def post`만: POST / GET. `View`의 `if FLAG: methods = ["DELETE"]`: DELETE / GET. `for methods in …`: PATCH / GET. `methods += ["POST"]`: GET·POST / GET. `del methods`: GET / POST. `methods, other = …`: POST / GET. 바다코끼리 `(methods := …)`: PUT / GET. 블록 안 `__init_subclass__`: GET / GET·POST. 모두 이 판은 `ANY` | `class_body.irregular_names`가 본문 맨 위의 이름 대입(값 있는 주석 대입 포함)·함수 정의가 아닌 방법으로 클래스 사전에 묶거나 지우는 이름(블록 안 대입·정의, 누적 대입, `del`, 풀어 쓰는 대입, 바다코끼리, `for`·`with`·`except` 대상, import, `global`·`nonlocal`, `match` 캡처, 맨 위 함수 정의 `methods`)을 모으고, `methods`면 그 클래스의 값, 핸들러 이름이면 `MethodView` 합집합, `__init_subclass__`면 함수가 아닌 훅처럼 모른다고 본다. 안쪽 함수·클래스·람다·내포 식의 본문은 걷지 않으므로 메서드의 지역 변수 `methods`는 합집합 그대로다. Flask 판정만 쓰고 `analyze_class`(Django·DRF)는 바꾸지 않았다 |
| S3: 클래스 장식자와 메타클래스(`a11`) | `@only_post`(`cls.methods = …`)·`setattr` 장식자: POST / GET·POST. `Meta.__new__`(PUT)·`Meta2.__init__`(DELETE): PUT·DELETE / GET. 메타클래스 기반 아래 `M3`: PUT / GET·POST(`main`은 GET). 이 판은 모두 `ANY` | 조회가 지나는 클래스(등록한 클래스, 합집합의 기반, 보통 조회의 사슬 항목)에 옵션 속성을 쓰는 프로젝트 장식자(팩토리면 팩토리 본문 전체를 `stores_options`로 본다)나 풀지 못한 장식자가 있으면, 또는 사슬의 프로젝트 클래스가 `type`·`abc.ABCMeta`가 아닌 메타클래스를 주면 모른다. 프로젝트 밖 장식자(`dataclass`)·다시 묶지 않은 내장 이름·옵션을 쓰지 않는 프로젝트 장식자·`ABCMeta`는 값 그대로다(함수 뷰 장식자와 같은 원칙) |
| S4: 성능(깊은 사슬·격자에서 `main`의 2–3배) | 리뷰어 측정 격자 너비 6 깊이 30(180개) 6.7 s → 14.1 s, 너비 8(240개) 14.5 s → 45.1 s, 깊이 30 사슬 6,000개 15.9 s → 30.6 s. 등록한 클래스마다 사슬을 세 번 폈다 | `ClassViewMethods.value`가 `ClassInfo`를 받아 `analyze_class`가 편 사슬(`ClassInfo.chain`, 비교에 넣지 않는 부산물)과 이름을 그대로 쓴다. 기반의 직접 기반·`MethodView` 여부·본문 판정은 클래스마다 한 번, 기반에서 물려받은 값은 재귀 없이 기반 먼저 클래스마다 한 번 구해 다이아몬드와 여러 등록이 다시 쓴다(등록 수 × 깊이를 걷지 않는다). 정적 상속 순환에 걸린 클래스는 모른다(전에는 한계 없는 GET·POST). 측정은 아래 |
| N1: 문서의 과장 | HANDOFF "적대적 입력"이 1개만 틀렸다고 적었고, README는 "follow Flask"라고만 적었다 | 위 "적대적 입력" 문장의 범위를 바로잡고, README(영·한)·`docs/HTTP-ROUTES.md`·CHANGELOG에 맨 위 대입·정의만 읽는다는 것과 모르는 경우·남은 모양을 적었다. 다시 잰 결과는 아래 |
| N2: 본문의 빈 `methods`(`a02`) | `methods = set()`·`[]` + `def post`: GET / `ANY`와 한계 | `_own`이 빈 모음을 거짓 값(None)으로 돌려 GET이다(`url_map`으로 확인). 한계 1개씩 줄어든 것은 Flask 값으로 증명했다 |
| N3: Django `http_method_names` 두 번 대입(`dj1`) | `Twice`는 GET만인데 두 판 모두 POST `/twice/` | 이 PR 범위 밖이라 바꾸지 않고 "남긴 것"에 적었다 |

- **회귀 테스트와 변이**: 새 테스트 `test_hooks_that_may_skip_the_method_view_hook_are_unknown`(S1)·
  `test_class_body_bindings_outside_plain_assignments_are_unknown`(S2)·
  `test_class_decorators_and_metaclasses_that_may_set_methods_are_unknown`(S3·N2)·
  `test_class_view_methods_reuse_the_registered_linearization`(S4, 먼저 등록한 기반의 사슬을 다시 펴지 않는다)가 모두 `e7e8180`
  코드에서 실패한다(단정 실패). `test_irregular_class_body_names_cover_every_binding_form`은 새 모듈의 묶음 형태(대입·`for`·`with`·
  `except`·import·`global`·`match` 캡처·누적 대입·`del`·풀어 쓰기·바다코끼리·안쪽 클래스)와 세지 않는 것(메서드 본문·안쪽 클래스
  본문·내포 식·람다·값 없는 주석)을 하나씩 본다. `test_method_view_lattice_visits_each_base_once`는 격자의 모든 클래스를 등록해도 물려받는 값을
  클래스마다 한 번 모으는지와 정적 상속 순환이 끝나는지를 본다. 스크래치 사본의 변이 33개(새 판정 16개: 앞 문장의
  `return`·`raise`, `super` 인자, `yield`, 안쪽 정의 건너뛰기, 묶음 걷기가 안쪽 본문으로 들어감, 블록 안 `methods`·핸들러·훅,
  장식자, 프로젝트 밖 장식자, 메타클래스, `ABCMeta`, 빈 모음, 사슬 다시 쓰기, 기반 장식자, 순환. 앞선 판정 17개를 새 코드에 맞춰
  다시 겨눈 것)가 모두 하나 이상의 테스트에서 실패한다.
- **다시 잰 적대적 입력**(Flask 3.1.3 `url_map`, HEAD·OPTIONS는 리뷰어 하네스처럼 판정, 스코프 한계가 덮는 누락은 따로 센다):
  리뷰어 앱 19개에서 한계 없이 빠지거나 거짓인 앱이 `main` 15·`e7e8180` 6·이 판 3(거짓 사실 28·19·3개)이다. 남은 셋은
  다시 묶인 클래스 이름(`a14`), 훅이 `_fix(cls)`에 넘겨 쓰는 경우(`a12` `/c4`)와 `decorators` 속성의 장식자(`a16` `/d`)다. 뒤 둘은
  스코프 없는 "묶지 못한 옵션 속성 쓰기" 한계가 세고, `a16` `/deco`(클래스에 단 `@app.route`)는 모델링하지 않은 등록 한계가 센다.
  `a17` `/leaf2`(깊이 40 믹스인 사슬)의 누락은 스코프 한계가 덮는다. 앞선 76개와 실행할 수 있는 새 사례 4개(S1·S2·S3·모든 클래스를
  등록한 격자)는 `main` 50·`e7e8180` 4·이 판 1(다시 묶인 기반 이름 `c48`)이다. 정적 상속 순환 사례는 Flask로 실행할 수 없어(NameError)
  판정하지 않았고, `e7e8180`의 한계 없는 GET·POST가 `ANY`가 됐다. `e7e8180` 대비 바뀐 출력은 리뷰어 앱 5개(`a02`·`a10`·`a11`·`a15`·
  `a16`)와 사례 5개(`c46`, S1·S2·S3 사례, 순환)뿐이고, `main`이나 `e7e8180`이 맞고 이 판이 틀린 사례는 없다. `c46`(실행되지 않는 `if DEBUG: methods = …`)은 맞던 GET·POST가 `ANY`가 됐다(정밀도만 잃는다).
- **성능**(부하 평균 약 24–30인 기계, 사용자 CPU 초, `main` / `e7e8180` / 이 판, 두 번씩, 리뷰어 앱): 격자 너비 6(180개)
  1.98–2.09 / 5.88–6.56 / 2.26–2.28, 너비 8(240개) 5.55–5.60 / 17.40–17.69 / 5.68–5.91, 깊이 30 사슬 3,000개 2.33–2.83 /
  4.54–4.71 / 3.16–3.18, 6,000개 5.38–5.88 / 9.41–11.81 / 6.51–7.44. 네 앱 모두 `e7e8180`과 이 판의 문서가 바이트로 같고 사실 수는
  `main`과 같다. 남은 차이는 등록한 클래스마다 사슬을 한 번씩 보는 훅·핸들러 묶음·메타클래스 판정과 물려받은 값 계산이다
  (6,000개 앱 프로파일에서 `analyze_class`의 약 30%).
- **검증(이 커밋)**: 3.13.18 전체 테스트 1750 passed, 4 skipped(`e7e8180`의 1745 + 새 5), 커버리지 94.21%(하한 90%,
  `view_methods.py` 99%, `class_body.py` 100%). 3.10.20·3.11.18·3.12.3·3.14.6 전체 테스트는 묶음 형태 단위 테스트를 더하기 전
  트리에서 모두 1749 passed, 4 skipped였고, 마지막 `tests/test_flask.py`를 네 버전에서 다시 돌려 모두 46 passed다. ruff·format·
  mypy(`--platform` win32·linux·darwin) 통과, CLI 계약 0/2/64(개발 설치와 새 가상 환경에 설치한 wheel), 자기 분석 3.10·3.13·3.14
  `unparsedFiles` 0·표준 오류 0바이트, 라우트 오라클 정밀도 69/69·28/28(기록 파일 변화 없음). 실제 프로젝트 15개 문서는
  `main`·`e7e8180`·이 판이 모두 바이트로 같다. Windows·macOS 실행은 CI만 확인한다.

### 5차 개선 재확인 반영 (`cf6be4a` 이후)

`e7e8180..cf6be4a` 재확인(차단 0)은 S1–S4·N2와 새 판정을 확인했고(새 적대적 입력 20개 이상, Django·DRF 바이트 같음, 성능
`main`의 0.8–1.4배), 모든 판에 있던 것 셋이 문서가 덮는다고 적은 범위와 어긋난다고 짚었다. 리뷰어 앱 `apps2`(`b01`–`b07`)를
그대로 썼다. "Flask / `cf6be4a` / 이 판"이다.

| 지적 | 재현 | 반영 |
|---|---|---|
| R1(고쳐야 할 것): 다른 클래스를 돌려주는 프로젝트 클래스 장식자를 믿음(`b07`) | `def swap(cls): return Other`(`delete`만): DELETE / GET(한계 없음) / `ANY`. `with_post`가 돌려주는 하위 클래스 `Wrapped(cls)`: GET·POST / GET / `ANY`. 내 사례 `cls = Other; return cls`·`if FLAG: return Other`·팩토리가 돌려주는 `return Other` 장식자도 DELETE / GET / `ANY` | `class_body.returns_its_argument`가 장식자 함수의 모든 `return`(안쪽 정의 제외)이 첫 매개변수이고 마지막 맨 위 문장도 그것이며 그 매개변수를 다시 묶지 않는지 보고, `returns_class_decorator`가 팩토리는 맨 위에서 한 번 정의한 그런 안쪽 함수 하나를 돌려주는지 본다. 그렇지 않은 프로젝트 함수, 프로젝트 클래스 장식자(인스턴스를 돌려준다), `yield`·`async def` 장식자는 모른다. 끝까지 가서 None을 돌려줄 수 있는 장식자와 클래스 장식자는 Flask로 import하면 `as_view`에서 실패하므로 판정 없이 모름으로 둔다. `REGISTRY.append(cls); return cls`와 그런 팩토리는 값 그대로다 |
| N1: 클래스 본문의 `vars()`·`locals()`(`b04`) | `vars()["methods"] = ["PUT"]`: PUT / GET / `ANY`. `for _v in ("post",): locals()[_v] = handler`: GET·POST / GET / `ANY`. 내 사례 `exec("methods = ['PATCH']")`: PATCH / GET / `ANY` | `class_body.irregular_names`가 안쪽 범위 밖의 인자 없는 `vars()`·`locals()`와 인자 하나인 `exec(code)`를 만나면 `NAMESPACE_WRITES`를 넣고, `view_methods`는 그 표식을 `methods`·핸들러 이름·`__init_subclass__` 모두의 비정규 묶음으로 본다. 인자 있는 `vars(Other)`와 메서드 안의 `locals()`는 값 그대로다 |
| N2: README의 "핸들러 이름을 묶은 뷰 클래스" | 코드는 핸들러 이름 묶음을 본문에 `methods`가 없는 `MethodView` 하위 클래스의 합집합에만 쓴다(`methods`를 정의한 클래스·`View`는 값 그대로, 맞다) | README(영·한)를 코드대로 고쳤다: `methods`는 그 클래스의 값, 핸들러 이름은 `methods` 없는 `MethodView` 하위 클래스, `__init_subclass__`는 프로젝트 기반의 훅. 장식자 문장도 "옵션 속성을 쓰지 않고 받은 클래스를 그대로 돌려주는" 장식자만 믿는다고 고쳤다(`docs/HTTP-ROUTES.md`의 `dataclass` 문장 포함) |

- **회귀 테스트와 변이**: 새 테스트 `test_class_decorators_that_may_return_another_class_are_unknown`(R1)·
  `test_namespace_writes_in_class_bodies_are_unknown`(N1)은 `cf6be4a` 코드에서 단정 실패하고, 넓힌
  `test_irregular_class_body_names_cover_every_binding_form`은 새 표식이 없어 실패한다. 단위 테스트
  `test_class_decorator_returns_its_argument`(10개)·`test_class_decorator_factory_returns_a_kept_decorator`(8개)가 판정의 경계를
  하나씩 본다. 변이 10개(모든 장식자 믿기, 끝 문장 `return` 확인 빼기, 매개변수 다시 묶기 무시, 아무 `return`이나 받기, 팩토리 믿기·
  안쪽 함수 무시·팩토리 불신, `exec` 무시, 인자 있는 `vars` 세기, 표식 무시)와 앞선 변이 33개를 새 코드에 맞춘 것이 모두 하나
  이상의 테스트에서 실패한다.
- **다시 잰 적대적 입력**(같은 판정 방식): 리뷰어 앱 25개(`a*` 19개와 판정 있는 `b*` 6개, `b06`은 `six`가 없어 판정 없음)에서
  한계 없이 빠지거나 거짓인 앱이 `main` 20·`cf6be4a` 5·이 판 4(거짓 사실 38·6·4개)다. 남은 넷은 다시 묶인 클래스 이름(`a14`)과
  스코프 없는 "묶지 못한 옵션 속성 쓰기" 한계가 세는 프로젝트 함수 쓰기(`a12` `/c4`의 `_fix(cls)` 훅, `a16` `/d`의 `decorators`
  속성, `b07` `/r3`의 `_set(cls)`를 부르는 장식자)다. 내 사례 81개(앞선 80개와 R1·N1 사례)는 `main` 51·`cf6be4a` 2·이 판
  1(`c48`)이다. `cf6be4a` 대비 바뀐 출력은 `b04`·`b07`과 R1·N1 사례뿐이고, `main`이나 `cf6be4a`가 맞고 이 판이 틀린 사례는 없다.
- **검증(이 커밋)**: 3.13.18 전체 테스트 1770 passed, 4 skipped(`cf6be4a`의 1750 + 새 20), 커버리지 94.22%(`class_body.py`
  100%, `view_methods.py` 99%), 3.10.20 전체 테스트 1770 passed, 4 skipped, 3.14.6 `tests/test_flask.py` 66 passed. ruff·format·
  mypy(`--platform` win32·linux·darwin) 통과, CLI 계약 0/2/64, 자기 분석 `unparsedFiles` 0·표준 오류 0바이트, 라우트 오라클 정밀도
  69/69·28/28(기록 파일 변화 없음). 실제 프로젝트 15개 문서는 `cf6be4a`와 바이트로 같다. 성능 표본(사용자 CPU 초, `main` /
  `cf6be4a` / 이 판, 한 번씩): 격자 240개 5.29 / 5.91 / 5.48, 깊이 30 사슬 6,000개 5.58 / 6.69 / 6.08이고 두 앱 모두 `cf6be4a`와
  이 판의 문서가 바이트로 같다.

## 4차 개선 (2026-11-22, `main` `1244635` 기준)

사용자 결정이 필요 없는 결함 세 가지를 고쳤다. 실제 Flask 3.1.3·Django 6.1.3·DRF 3.18.3을 설치한 스크래치 가상 환경에서
합성 앱 약 90개(Flask 75·Django·DRF 16)를 만들어 `url_map`·resolver와 pythograph 사실을 비교하는 오라클로 찾았고(Django·DRF 쪽은 새 결함 없음),
표준 출력 쪽은 `PYTHONUNBUFFERED=1`이 켜진 이 작업 환경에서 드러났다. 모두 고치기 전 재현, 고친 뒤 같은 확인, 수정을 되돌린
변이에서 실패하는 회귀 테스트를 확인했다.

| 항목 | 재현(고치기 전) | 수정과 확인 |
|---|---|---|
| Flask의 증명하지 못한 뷰 식을 GET으로 냄(0.3.1부터, 거짓 사실) | `hook_view = Hook.as_view("hook")`(post만 정의) 뒤 `app.add_url_rule("/hook", view_func=hook_view)`: Flask `url_map`은 POST만, pythograph는 `GET /hook`에 "emitted as ANY" 한계. `login_required(Put.as_view("put"))`·프로젝트 밖 함수·`methods`를 단 호출 가능 객체·블루프린트의 변수 뷰도 같다(Flask 문서의 `view = UserList.as_view(...)`·`register_api` 모양). `add_url_rule`은 `methods`가 없으면 `view_func.methods`를 먼저 쓴다 | `_methods`가 확정하지 못한 뷰(`view_methods`가 None이고 `uncertain`)를 문서 규칙("아는 method 또는 ANY")대로 `ANY`로 낸다. 그 자리의 `lambda`·`None` 뷰는 속성이 없어 GET이 증명되므로 확정으로 둔다(그 등록의 한계를 더 세지 않는다 — 합성 사례 g01·g02에서 한계 4개 줄었다). 한계 문장을 Django와 같은 "…emitted as ANY or as their known methods"로 바꿨다(`methods`를 준 등록·아는 method를 내는 뷰도 덮는다). `functools.partial` 뷰는 GET이 맞지만 이제 `ANY`다(정밀도만 잃고 거짓은 아니다). 새 테스트 `test_unresolved_view_without_methods_is_any`는 `_methods` 변이·람다 변이·`main` 코드에서 실패한다(람다 변이는 기존 `test_view_classes_and_unknown_methods`도 실패) |
| 알려진 앱·블루프린트가 아닌 객체로 한 Flask 등록이 한계 없이 사라짐(0.3.1부터) | `app = create_app()`에 단 `@app.route("/health")`·`@app.post`, `def register(app): app.add_url_rule(...)`, `current_app.add_url_rule`, `app.route(rule)(view)`가 사실 0건·한계 0건. 실제 프로젝트 flaskbb(헬퍼 `register_view`의 `bp_or_app.add_url_rule` 하나로 모든 라우트 등록)는 사실 0건에 버전·링크 한계만 있었다 | `_Registrar._unmodeled`가 `route`·단축 장식자·`add_url_rule`의 수신자를 객체로 찾지 못하면, 그리고 `X.route(rule)(view)` 모양이면 스코프 없는 `route-coverage:`로 센다. Flask가 아닌 외부 이름(`unittest.mock.patch` 장식자, `bottle.route`)은 세지 않고, 사전 `get` 결과 호출(`handlers.get(name)(request)`)은 모양부터 보지 않는다. 사실은 바뀌지 않는다. 새 테스트 `test_registrations_on_unknown_receivers_are_counted`(5개 세고 음성 3개 안 셈)는 장식자·외부 이름 제외·호출 모양·`add_url_rule` 네 변이와 `main` 코드에서 모두 실패한다. 클래스 본문 안 등록은 리뷰 반영에서 더했다(아래 "4차 개선 리뷰 반영") |
| 표준 출력 쓰기의 잘린 문서와 종료 상태 120(0.3.1부터, HANDOFF "`PYTHONUNBUFFERED`·`-u`의 잘린 출력" 행) | `PYTHONUNBUFFERED=1`에서 `ulimit -f 100`의 `graph > file`이 102,400 B로 잘린 채 0, 100,000 B 읽고 닫는 파이프에서 0(버퍼 있으면 BrokenPipeError 2), 부모가 O_NONBLOCK을 켠 파이프가 차면 65,536 B로 0. 버퍼 있는 기본 표준 출력은 그 비블로킹 파이프에서 2를 돌려준 뒤 인터프리터 종료 때 남은 바이트를 다시 비우다 실패해 종료 상태 120("Exception ignored on flushing sys.stdout") | `cli/main.py`의 `_stdout_raw`가 프로세스 표준 출력 래퍼 아래 원시 스트림(버퍼 없으면 그것, `BufferedWriter`면 `.raw`)을 찾고, `_write_all`이 래퍼를 비운 뒤 1 Mi 문자 조각을 증분 인코더로 인코딩해 짧은 쓰기를 남은 바이트로 다시 쓴다(None은 BlockingIOError, 0이나 맞지 않는 수는 OSError). 네 경우 모두 2이고 남는 바이트가 없다. 성공한 출력은 버퍼 유무·`PYTHONIOENCODING=cp1252`와 관계없이 바이트가 같고(flaskbb graph 1,069,990 B = 조각 둘, 비ASCII 경로 프로젝트), 할당 최고점은 20 Mi 문자 문서에서 20,971,893 B → 2,098,118 B다. 주입한 스트림은 전처럼 `write`로 쓴다(호출자의 줄바꿈 변환을 지킨다). 새 테스트 `test_stdout_short_writes_are_written_again`·`test_stdout_that_stops_accepting_exits_2_with_nothing_left`·`test_non_blocking_stdout_pipe_that_fills_exits_2`·`test_output_cut_by_file_size_limit_exits_2` 9개 중 8개가 `main` 코드에서 실패하고, `BufferedWriter`를 그대로 두는 변이는 남은 바이트·120 테스트 2개가 잡는다 |

- **실제 프로젝트 비교**(`main` 대 이 판, 같은 명령·고정 `--generated-at`): microblog·djangoproject.com·Django-Styleguide-Example·
  bakerydemo·flask(+examples 셋)·flasky·flaskbb에서 server·client routes·schema·graph와 `--include-tests` server routes 50개 문서 중
  48개가 바이트로 같고, 다른 2개(flaskbb server routes, 테스트 포함 판)는 사실이 같고 새 `route-coverage:` 한계 1개("1 route
  registrations …")만 더해졌다. Flask 저장소 자체 테스트(`--framework flask --include-tests`)는 사실 100개가 같고 fixture 앱
  매개변수로 한 등록 212개를 새로 센다(grep으로 센 등록 모양은 사실이 된 것을 합쳐 332개). 라우트 오라클(`run_all.py`)은
  정밀도 69/69·28/28, 기록 파일 변화 없음.
- **적대적 입력**(약 40개, 판정은 Flask `url_map`): 람다·괄호 람다·`methods`를 준 람다, `view_func=None`, `functools.partial`,
  앱 팩토리 지역 함수, import한 프로젝트 함수(이름·모듈 속성), `methods`를 단 호출 가능 객체, 프로젝트 믹스인에서 `methods`를 받는
  `View`, 블루프린트의 변수 뷰, `decorators` 속성, `methods`를 준 변수 뷰, `getattr`로 꺼낸 뷰, 헬퍼 매개변수·주석 단 매개변수·
  `current_app`·`self.app`·팩토리 결과·import한 앱. 그때 GET이 아닌 실제 method를 GET으로 내는 사례는 함수에 `.methods`를
  직접 달거나 장식자가 단 경우뿐이었고 리뷰 반영(S4)에서 고쳤다. 표준 출력은 `/dev/full`, 닫은 표준 출력, root-not-found 64 문서, cp1252
  `PYTHONIOENCODING`, 1 Mi 문자를 넘는 문서, 비블로킹 파이프, 일찍 닫는 파이프, 파일 크기 상한을 버퍼 유무 두 가지로 비교했다.
- **검증(이 브랜치, 리뷰 반영 포함)**: 전체 테스트 3.10.20·3.11.18·3.12.3·3.13.18·3.14.6 모두 1733 passed, 4 skipped(기존 1714 +
  새 19, 건너뜀은 기존 대소문자 구별 3개·Windows 전용 1개), 3.13 커버리지 94.06%(하한 90%), ruff·format·mypy(`--platform`
  win32·linux·darwin) 통과, CLI 계약 0/2/64(개발 설치와 새 가상 환경에 설치한 wheel), 자기 분석 3.10·3.13·3.14
  `unparsedFiles` 0·표준 오류 0바이트.
  Windows·macOS 실행(콘솔 `_WindowsConsoleIO` 경로 포함)은 CI만 확인한다. GLM 리뷰(`packet-ask`)는 이 환경에 없어 받지 못했다.

### 4차 개선 리뷰 반영 (PR #35)

독립 리뷰의 지적을 모두 스크래치 가상 환경의 Flask 3.1.3 `url_map`으로 재현한 뒤 고쳤다. "main / `e5f3247` / 이 판"은 같은
합성 앱의 pythograph 사실이다.

| 지적 | Flask `url_map` | main / `e5f3247` / 이 판 | 반영 |
|---|---|---|---|
| S1: 대입·문장으로 쓴 장식자 직접 호출 | `view2 = app.route("/assigned")(view)` GET, `other = app.post("/assigned-post")(other)` POST, `app.get("/shortcut-expr")(view)` GET, `x: object = app.route("/ann", methods=["PUT"])(v)` PUT | 사실 0·한계 0 / 사실 0·한계 0 / 네 사실 모두 | `_Registrar._call_form`이 문장·대입·주석 대입의 값을 보고, 수신자가 알려진 앱·블루프린트면 `view_func=view`인 `add_url_rule`처럼 낸다. 모르는 수신자는 `route`만 세고 단축 장식자 모양(`handlers.get(name)(request)`)은 보지 않는다 |
| S2: 클래스 본문 | `class Ext: def init_app(self, target): target.add_url_rule("/ext", …); self.app.add_url_rule("/selfapp", …)` GET 둘, 클래스 본문 `@app.route("/inclass", methods=["PATCH"])` | 사실 0·한계 0 / 사실 0·한계 0(README는 `self.app`을 센다고 적었다) / `PATCH /inclass`(usr `app.py#Api.handler`) + 등록 2개 한계 | 걷개가 클래스 본문과 메서드를 걷고(`_statement`), 객체 수집은 메서드·중첩 클래스만 걷는다(클래스 본문의 `app = …`는 메서드에서 이름으로 보이지 않는다). 메서드에서 만든 앱의 등록은 사실이다 |
| S3: 외부 이름 거름이 거꾸로 | `from externalpkg.web import shared_app; @shared_app.route("/external-app")` GET, `MyFlask(Flask)` 인스턴스의 `/sub` GET. FastAPI·Bottle·Quart는 Flask 라우트가 아니다 | 한계 없음 / 외부 앱은 세지 않고 `APIRouter()` 2·`FastAPI()`·`bottle.Bottle()`·`Quart()`·`MyFlask` 6개를 셈(앞 다섯은 프레임워크 import 한계와 이중) / 외부 앱·`MyFlask` 2개만 셈 | `_foreign`은 `mock`·`unittest.mock`과 `UNSUPPORTED_SERVER_FRAMEWORKS`의 이름, 그 생성자로 만든 모듈 변수(마지막 무조건 대입)·함수 지역 변수(`_foreign_local`)만 거른다. Flask 하위 클래스는 `route`·`add_url_rule`을 재정의할 수 있어 앱으로 모델링하지 않고 센다 |
| S4: 뷰 함수 옵션 속성 | `doc_index.methods = ["POST"]` POST, `req.required_methods = ["POST"]` + `methods=["GET"]` GET·POST, `@app.route` 아래 `f.methods`를 다는 장식자 POST, `setattr(v, "methods", ["DELETE"])` DELETE, 팩토리 장식자 PUT, `@app.route` 위 장식자 GET | 모두 GET / 모두 GET / 넷은 `ANY`, `required_methods`는 GET, 다섯 등록에 템플릿 스코프 한계, 위 장식자는 한계 없는 GET | 새 `routes/flask/view_options.py`가 모듈의 옵션 속성 쓰기(대입·주석 대입·누적 대입·`setattr`, 끝 이름 기준)와 장식자 본문의 쓰기를 찾고, `_decorated`(등록 장식자 아래 장식자만)·`_view_handlers`(함수 정의 모듈과 등록 모듈, 모든 장식자)가 그러면 확정하지 않는다. 프로젝트 밖 장식자는 옵션을 달지 않는다고 본다. `provide_automatic_options`는 자동 OPTIONS만 바꿔 보지 않는다 |
| N1: 한 번 묶인 변수의 `as_view` | `hook_view = Hook.as_view("hook")`(post만) POST | GET / `ANY` / `POST`(usr `app.py#Hook.post`) | `SymbolTable.proven`을 지난 모듈 변수 값이 `X.as_view(...)`면 그 클래스로 푼다(`_class_view_variable`). 다시 묶거나 그 변수에 옵션 속성을 쓰면 `ANY` |
| N2: 다른 블록 | `match`·`while`·`try … except*` 안 `@app.route` GET | 사실 0·한계 0 / 같음 / 사실 | 등록·객체 걷기가 `async with`·`while`·`match`·`except*`(3.11+)도 걷는다(`_BLOCK_STATEMENTS`, `_blocks`). 예외 이름·`match` 캡처는 함수 지역 묶음으로 가린다 |
| N3: 살아남은 변이 | — | — | `view_func=None` 사례(`/none`, `/none-keyword`)와 `_write_all`이 먼저 비우는지(줄 버퍼 래퍼에 남은 글자) 테스트를 더했다 |
| N4: 테스트 docstring | 3.14 main은 버퍼 있는 표준 출력의 파일 크기 상한에서 120 | 3.10–3.13 2, 3.14 120 / 2 / 2 | docstring과 CHANGELOG에 3.14의 120을 적었다 |

- **회귀 테스트와 변이**: 새 테스트 `test_single_bound_class_view_variable_keeps_class_methods`·
  `test_view_function_options_make_methods_unknown`·`test_call_form_registrations_are_emitted`·
  `test_registrations_inside_other_blocks_are_emitted`·`test_class_bodies_are_walked`·`test_view_option_targets_and_block_targets`·
  `test_write_all_flushes_pending_text_first`와 고친
  `test_unresolved_view_without_methods_is_any`·`test_registrations_on_unknown_receivers_are_counted`. `e5f3247` 코드에서 6개, main에서
  8개가 실패한다. 스크래치 사본의 변이 18개(대입의 호출 모양 끄기, 단축 장식자 호출 모양 끄기, 클래스 걷기 끄기, 클래스 본문
  대입을 객체로 두기, 거름 끄기·지역 생성자 무시·모듈 변수 생성자 무시·옛 외부 이름 거름, 장식자 옵션 무시, 모듈 옵션 무시, 모든
  장식자 보기, `setattr` 무시, 변수 `as_view` 끄기·그 옵션 무시·`proven` 무시, 블록 문장을 옛 셋으로, None 뷰 무시, `_write_all`
  비우기 제거)가 모두 하나 이상의 테스트에서 실패한다.
- **적대적 입력**(Flask `url_map`과 비교): 앱 팩토리 지역 함수의 옵션, import한 함수의 옵션(정의 모듈·`views.third.methods` 등록
  모듈), import한 장식자, 같은 모듈의 무관한 `self.methods`, 블루프린트의 호출 모양, 중첩 클래스·`staticmethod` 위 등록, 별칭
  import한 FastAPI·Starlette `Router`·Quart `Blueprint`와 `current_app` 별칭, import한 변수 `as_view`, 외부 클래스 `as_view`,
  `match` 캡처로 다시 묶인 앱, 장식자의 `required_methods`, 리터럴이 아닌 `setattr` 이름. 앞선 4차 합성 사례까지 94개 중 29개가
  바뀌었다. 이때 "`ANY`가 아닌 새 사실 중 `url_map`에 없는 것은 기존 설계뿐"이라고 적었지만 델타 리뷰가 새 거짓 사실(가린
  이름을 모듈 변수·객체로 푼 것)을 찾았다. 다시 잰 결과는 아래 "델타 리뷰 반영"에 있다.
- **실제 프로젝트**(main·`e5f3247`·이 판): 50개 문서 중 48개가 세 판 모두 같고, flaskbb server routes 두 판은 `e5f3247`과 한계 문장만
  다르다(수 1 같음). Flask 저장소 자체 테스트(`--framework flask --include-tests`)는 `e5f3247` 사실 100개가 그대로 있고, 테스트
  클래스 메서드에서 만든 앱의 등록 7개와 `bp.route("/", endpoint="a.b")(lambda: "")` 1개가 새 사실이며, 세는 등록은 212개 →
  230개(테스트 클래스 본문의 `@app.route` 등)다. 라우트 오라클은 정밀도 69/69·28/28, 기록 파일 변화 없음.

### 델타 리뷰 반영 (`e5f3247..26b4172`)

델타 리뷰가 찾은 것을 합성 앱으로 다시 만들어 Flask 3.1.3 `url_map`(Werkzeug 3.1.9)과 비교했다. "e5f3247 / 26b4172 / 이 판"이다.

| 지적 | Flask `url_map` | e5f3247 / 26b4172 / 이 판 | 반영 |
|---|---|---|---|
| B1(차단, 새 거짓 사실): 매개변수·지역 변수가 가린 뷰 이름을 모듈 변수로 풂 | 모듈 `view = Getter.as_view(…)`(get만), `def register(rule, view)`에 넘긴 `Poster`·팩토리 지역 `view = Poster…`는 POST, 팩토리 지역 `view = poster`(`poster.methods = ["POST"]`)는 POST | `ANY`·한계 / `GET`(usr `Getter.get`)·dynamic `GET` / `ANY`·한계, `/getter`는 `GET` 그대로 | `_view_handlers`가 `_resolve(view, scope)`로 지역 묶음을 보고, `_statement`가 함수 매개변수를 지역 묶음으로 둔다. 같은 원인의 기존 `view = poster` 거짓 GET도 `ANY`가 된다 |
| S-1(새 거짓 사실): 클래스 걷기가 가린 이름에 모듈 객체를 씀 | 클래스 본문 `bp = Blueprint(…, url_prefix="/admin")`의 `@bp.route("/panel")` → `/admin/panel`, 메서드·함수 매개변수 `bp`에 `api_bp`(`/api`)를 넘긴 `/api/items` | 없음(함수 매개변수는 `/main/items`) / `/main/panel`·`/main/items` / 사실 없이 등록 3개 계수 | `_lookup`이 안쪽 범위부터 객체 → 지역 묶음 순으로 보고 지역 묶음(매개변수·지역 대입·클래스 본문 대입)이 가리면 모르는 수신자로 센다. `_visible`이 바깥 클래스 본문을 건너뛴다(메서드는 클래스 본문 이름을 보지 못한다). 최상위 함수 매개변수도 같은 수정이다 |
| S-2: 모듈 수준 밖 프로젝트 장식자 | 앱 팩토리 안 장식자, `@Decos.post_only`(staticmethod), 클래스 본문 장식자, 클래스 기반 장식자 → POST | GET / GET(클래스 본문은 새 사실) / `ANY`·한계 | `_decorator_may_set_options`가 범위 안 지역 함수(`_visible_function`), `MemberSymbol`(그 클래스 본문), 클래스 장식자(본문의 쓰기와 `methods` 선언), 람다, 지역 값(`limiter = Limiter(app)`)을 보고, 프로젝트 밖 이름·밖 생성자로 만든 객체의 메서드는 달지 않는다고, 풀지 못한 장식자(매개변수, 정의를 찾지 못한 이름)는 단다고 본다 |
| S-3(기존): 간접 옵션 쓰기의 거짓 GET | 별칭·반복 변수·장식자가 아닌 헬퍼 매개변수·옵션을 쓴 함수의 `wraps`·다른 모듈의 `view.methods`·`__dict__`·`vars`·람다 장식자 → GET이 아닌 method | 모두 GET, 한계 없음 / 같음 / 다른 모듈·`__dict__`·`vars`·람다는 `ANY`, 별칭·반복·헬퍼·`wraps`는 GET + "4 writes …" 스코프 없는 한계 | `view_options.scan_option_writes`가 프로젝트 전체의 옵션 쓰기 대상(끝 이름)과 프로젝트 함수·클래스·장식자에 묶지 못한 쓰기 수를 한 번에 모은다. 리터럴이 아닌 `setattr`·`__dict__` 쓰기는 같은 모듈의 함수·클래스 대상만 본다(flaskbb의 `setattr(user, name, value)`를 옵션으로 세지 않는다) |
| S-4(성능 회귀): 장식자 본문을 등록마다 다시 걸음 | — | main / 26b4172 / 이 판: 5,000 등록·120줄 장식자 1.17–1.98 s / 8.1–13.3 s / 1.31–1.79 s, 2,500 등록·2,000문장 장식자 0.97–1.44 s / 62.6–75.5 s / 0.92–1.09 s(부하 있는 기계에서 두 번씩) | `_Collector.stores`가 정의마다 결과를 기억하고, 옵션 쓰기 훑기는 추출마다 한 번(두 패스), 남은 등록 사용 계수는 모듈마다 한 번 걷는다 |
| N1: 겹친 호출 모양 | `app.route("/c02a")(app.route("/c02b")(view))` 둘 다 GET | 1개 계수 / `/c02a ANY`, `/c02b` 잃음 / 둘 다 GET | `_call_form_view`가 안쪽 호출 모양을 먼저 등록하고 그 뷰를 바깥 등록에 쓴다 |
| N2: 다른 조용한 누락 | `return app.route(…)(v)`, `return app.add_url_rule(…)`, 목록 원소, 인자, `for … else`, 바다코끼리, `x = app.get; x(…)(v)`, `r = app.route; @r(…)`, 클래스에 단 `@app.route` | 모두 사실·한계 없음 / 같음 / `for … else`는 사실, 나머지 8개는 계수 | `_loop`가 `else` 블록을 걷고, `_Registrar.sweep`가 모듈을 다 걸은 뒤 처리하지 못한 알려진 앱·블루프린트의 등록 메서드 속성을 센다(수신자 끝 이름이 알려진 객체 이름일 때만 푼다) |
| N3: 이중 계수 | 함수 안 `r: APIRouter = APIRouter()`, 메서드 안 `self.router = APIRouter()` | 1 / 2 / 0(프레임워크 import 한계만) | `_foreign_local`이 주석 대입과 `self.X`·`cls.X` 대상도 기록한다. `h.web = bottle.Bottle()`·`bottle.default_app().route`는 여전히 센다(아래 "남긴 것") |
| N4: 본문 밖 `Hook.methods = {"PUT"}` | PUT | 변수 `ANY`·직접 `POST`·`PUT` / 둘 다 POST·PUT / 둘 다 `ANY`·한계 | `_class_handlers`가 등록한 클래스 이름이 옵션 쓰기 대상이면 methods를 모른다 |
| N5: 문서 과장 | — | — | 위 "적대적 입력"의 문장을 고치고, README·HTTP-ROUTES에 간접 쓰기의 한계와 호출되지 않는 함수·메서드 안 등록도 사실이라는 것을 적었다 |

- **회귀 테스트와 변이**: 새 테스트 `test_hidden_names_are_not_resolved_to_module_objects`·`test_decorators_outside_module_level_are_checked`·
  `test_indirect_option_writes_are_counted`·`test_decorator_option_checks_are_remembered`(장식자 판정을 등록 40개에 한 번)·
  `test_more_registration_shapes_are_emitted_or_counted`와 고친 `test_view_option_targets_and_block_targets` 6개가 모두 `26b4172`·
  `e5f3247`·main 코드에서 실패한다. 스크래치 사본의 변이 22개(B1 둘, S-1 둘, S-2 여섯, S-3 다섯 — 리터럴이 아닌 쓰기를 확실한
  쓰기로 보는 것 포함 —, S-4 하나, N1 하나, N2 둘, N3 둘, N4 하나)가 모두 하나 이상의 테스트에서 실패한다.
- **검증(델타 리뷰 반영 뒤)**: 전체 테스트 3.10.20·3.11.18·3.12.3·3.13.18·3.14.6 모두 1738 passed, 4 skipped(새 5개), 3.13 커버리지
  94.09%, ruff·format·mypy(win32·linux·darwin) 통과, CLI 계약 0/2/64(개발 설치·wheel), 자기 분석 3.10·3.13·3.14 `unparsedFiles` 0.
  실제 프로젝트 50개 문서는 `26b4172`와 모두 바이트로 같다(main·`e5f3247` 대비는 위와 같이 flaskbb 두 문서만 다르다). Flask 저장소
  자체 테스트는 `26b4172`와 사실 108개·계수 230개가 같다. 라우트 오라클 정밀도 69/69·28/28, 기록 파일 변화 없음.
- **다시 잰 합성 사례**: 이전 사례 94개와 리뷰 사례 11개, 105개 중 `26b4172` 대비 12개가 바뀌었다. 이때 적은 "남은 것은 설계
  사례뿐"은 재확인이 찾은 F1–F3·바다코끼리·`nonlocal` 사례로 틀렸다. 다시 잰 결과는 아래 "델타 재확인 반영"에 있다.

### 델타 재확인 반영 (`26b4172..ce58724`)

재확인(차단 0)이 찾은 것은 세 판(e5f3247·26b4172·ce58724) 모두에 있던 한계 없는 거짓 GET이었고, README가 덮는다고 적은 범위와
어긋났다. 합성 앱으로 다시 만들어 Flask 3.1.3 `url_map`과 비교했다("ce58724 / 이 판").

| 지적 | Flask `url_map` | ce58724 / 이 판 | 반영 |
|---|---|---|---|
| F1: 프로젝트 팩토리가 돌려준 객체의 메서드 장식자(`guard = make_guard()` 뒤 `@guard.allow("POST")`, 팩토리 지역 `g2 = make_guard()`) | POST /q3a, PUT /q3b | 한계 없는 GET 둘 / `ANY` 둘 + 템플릿 스코프 한계 (`Guard()` 인스턴스 `/q3c`는 전부터 `ANY`) | 장식자 주인이 프로젝트 함수 호출 결과면(`_value_may_set_options(owner=True)`) 클래스를 모르므로 달 수 있다고 본다. 등록 메서드 이름(`route`·단축 장식자·`add_url_rule`)은 먼저 건너뛰어 `app = create_app()`의 겹친 등록은 그대로다 |
| F2: 다른 모듈의 계산한 이름 쓰기(`tweaks.py`의 `setattr(index, NAME, …)`, `about.__dict__[KEY] = …`) | POST /q4a, PUT /q4b | 한계 없는 GET 둘 / `ANY` 둘 | 계산한 이름의 쓰기는 쓰는 모듈의 정의와 그 모듈이 프로젝트에서 가져온 정의 이름(`from views import index`, `import views` 뒤 `views.index`)을 받는다(`_project_imports`). flaskbb의 `setattr(user, name, value)`(매개변수)는 여전히 세지 않는다 |
| F3: 프로젝트 함수와 이름만 같은 매개변수에 쓰기(`def set_methods(handler, *m): handler.methods = …`) | POST /q4c | 한계 없는 GET, 쓰기 세지 않음(같은 이름의 `/handler`는 `ANY`) / GET + "1 writes …" 한계, `/handler`는 GET | 감싼 함수들의 매개변수·지역 대입 이름(`_function_locals`)에 쓰면 묶지 못한 쓰기로 세고 옵션 대상 이름에는 넣지 않는다 |
| 단순 참조 계수 | `if app.get:`, `print(app.route)`는 등록이 아님 | 각각 1개씩 셈 / 세지 않음 | 남은 등록 사용 계수는 부른 것(`X.route(…)`), 장식자로 쓴 것, 대입·바다코끼리 값(별칭)만 본다(`_registration_uses`) |
| `@app.route` 아래 `@staticmethod` | GET | `ANY` / GET | 다시 묶지 않은 내장 이름 장식자는 프로젝트 밖 이름이다(`_BUILTIN_NAMES`) |
| 바다코끼리·`nonlocal`(기존 거짓 사실) | `/other/walrus`, `/other/nl` | `/main/walrus`, `/o2/nl` / 사실 없이 등록 2개 계수 | 문장 자신의 바다코끼리 대상을 지역 묶음으로 두고(`_walrus_targets`), `nonlocal` 이름은 바깥 함수의 그 이름을 다시 묶이는 이름으로 표시한다(`rebound_locals`) |

- **회귀 테스트와 변이**: 새 테스트 `test_decorators_on_factory_objects_and_builtins`·`test_dynamic_and_parameter_option_writes`·
  `test_bare_references_walrus_and_nonlocal`이 모두 `ce58724` 코드에서 실패한다. 변이 9개(팩토리 객체 주인, 등록 이름 건너뛰기,
  내장 이름, 가져온 이름, 모듈 별칭, 지역 이름 쓰기, 부른·장식·별칭만 세기, 바다코끼리, `nonlocal`)가 모두 하나 이상의 테스트에서
  실패한다(등록 이름 건너뛰기를 빼면 `test_registrations_on_unknown_receivers_are_counted`도 실패한다).
- **다시 잰 합성 사례**(앞선 105개 + 재확인 6개, 111개, `ce58724` 대비 바뀐 것은 재확인 6개뿐): `ANY`가 아닌 사실 중 Flask
  `url_map`에 없는 것은 다음뿐이다. (1) 조건부 등록 decl(`if DEBUG:`, 결정 필요). (2) 호출되지 않는 함수 안 등록(`/a/x`,
  `/asyncwith`, 기존 설계). (3) `unresolved-route-prefix:`와 함께 낸 base 앵커 사실(다시 묶는 모듈 이름·등록이 보이지 않는
  블루프린트). (4) 묶지 못한 옵션 쓰기의 GET 여섯 개(별칭·반복 변수 둘·위임 헬퍼·`wraps`·이름만 같은 매개변수, 스코프 없는
  "writes" 한계가 센다). (5) 하네스가 읽지 않는 두 번째 앱(사실 자체는 맞다).
- **검증(재확인 반영 뒤)**: 전체 테스트 3.10.20·3.11.18·3.12.3·3.13.18·3.14.6 모두 1741 passed, 4 skipped(새 3개), 3.13 커버리지
  94.10%, ruff·format·mypy(win32·linux·darwin) 통과, CLI 계약 0/2/64(개발 설치·wheel), 자기 분석 3.10·3.13·3.14 `unparsedFiles` 0.
  실제 프로젝트 50개 문서와 Flask 저장소 자체 테스트 문서는 `ce58724`와 모두 바이트로 같다. 라우트 오라클 정밀도 69/69·28/28,
  기록 파일 변화 없음.
- **타이밍**(main / ce58724 / 이 판, 부하 있는 기계에서 두 번씩): 5,000 등록·120줄 장식자 0.96–1.31 s / 1.03–1.28 s / 1.17–1.59 s,
  2,500 등록·2,000문장 장식자 0.65–0.68 s / 0.77–0.78 s / 1.13–1.18 s, 2만 개 `handlers.get`·`app.config.get`과 등록 2,000개·
  `if app.get:` 2,000개인 모듈 3.9–4.2 s / 5.2–6.6 s / 5.8–6.2 s. 늘어난 몫은 모듈마다 한 번 더 걷는 바다코끼리 대상·함수 지역
  이름 수집이다(등록 수에 곱해지지 않는다).

## 3차 개선 (2026-11-22, `main` `596f379` 기준)

HANDOFF "남긴 것"의 작은 후속 중 사용자 결정이 필요 없는 네 가지를 고쳤다. 고치기 전 재현, 고친 뒤 같은 확인, 수정을 되돌리면
실패하는 회귀 테스트를 모두 확인했다.

| 항목 | 재현(고치기 전) | 수정과 확인 |
|---|---|---|
| 상한 크기 버퍼 미리 할당(적대적 리뷰 8, 기존 결함) | `Project._read_bytes`가 `read(4 MiB + 1)`, `--wrappers`가 `read(4 MiB + 1)`, `--roots-from`(파일·`-`)이 텍스트 핸들 `read(16 MiB + 1)`로 읽었다. 버퍼 있는 핸들은 요청 크기를 먼저 할당하므로(텍스트 핸들의 `read1`도) 22바이트 파일 읽기의 할당 최고점이 4,202,445 B(`module` 4,202,701 B), `--roots-from` 16,788,923 B, `--wrappers` 4,200,447 B였다. 프로세스 주소 공간을 VmSize + 3 MiB로 묶으면 `Project.module`이 MemoryError. 3.13 CLI는 `ulimit -v 58500`에서 `graph`가 `internal error (MemoryError)` 종료 2(3번 모두), `ulimit -v 70000`에서 `reach --roots-from` 2 | `source/inputs.py`의 `read_bounded`가 일반 파일은 연 핸들 크기 + 1(`regular_file_size`), 크기를 모르는 입력은 64 KiB 조각으로 상한 + 1까지 읽고 짧은 읽기(끝)에서 멈춘다. 크기를 아는 파일은 전처럼 `read`를 한 번 부르고 조각이 하나면 이어 붙이지 않는다. 최고점 10,746 B(`module` 26,557 B), `--roots-from` 77,242 B, `--wrappers` 71,678 B. VmSize + 512 KiB에서도 읽는다. 3.13 `ulimit -v 58500`의 `graph`는 `main` 2, 이 판 0(3번 모두). 명령이 성공하는 경계 `ulimit -v`는 인터프리터·스레드의 주소 공간 배치에 따라 단조롭지 않아(리뷰어 측정: `main`의 `graph`는 54,000·52,000 KiB에서 0인데 56,816·58,500 KiB에서 2) 수치 경계로 적지 않는다. 출력은 fixture 디렉터리 7개 × 명령 5개(graph·schema·client·Django·Flask)의 표준 출력·오류·종료 코드와 `main` 트리의 graph(1,468,299 B)·schema·client 문서가 바이트로 같다. 새 테스트 `test_small_source_reads_reserve_no_budget_sized_buffer[module|read_text]`·`test_roots_from_reads_reserve_no_cap_sized_buffer`·`test_small_wrapper_file_reserves_no_cap_sized_buffer`(할당 최고점 < 1 MiB, `tracemalloc`)는 수정 전 코드에서 실패하고, `test_bounded_reads_request_at_most_what_remains`(16개)는 짧은 읽기 멈춤·음수 상한 고정·크기 힌트·첫 요청 크기를 각각 바꾼 변이에서 6·2·7·16개 실패한다. 기존 `test_reads_request_only_the_byte_budget`(요청 `[9]`)과 `test_oversized_wrapper_file_reads_only_the_byte_budget`(최고점 < 8 MiB)은 그대로 통과한다(파일 크기 힌트 없이 조각으로만 읽은 첫 시도는 뒤 테스트를 8,403,124 B로 넘겨 힌트를 넣었다) |
| 닫힌 표준 스트림(리뷰 N6) | HANDOFF 행은 낡았다: `main`은 이미 `--version >&-`가 2(원인 문구), `--roots-from - <&-`가 64다(PR #33, CHANGELOG에 있음). 남은 것은 문구였다: `--roots-from - <&-`가 "could not be read as UTF-8 text"라 깨진 입력과 구별되지 않았다 | `_read`가 읽기 전에 닫힌 표준 입력(`None`·`closed`)을 따로 알린다: "--roots-from - reads standard input, but standard input is closed; pipe the roots in or pass a file."(종료 64 그대로). `_read_source`를 `_read_file`로 나눴다. `test_closed_stdin_roots_are_a_usage_error`(문구 전체)와 `test_exchange_stdout_reconfigures_only_streams_that_allow_it`(닫힌 `TextIOWrapper`)가 수정 전 코드에서 실패한다 |
| 금지 문자 파일 이름 테스트 | 이름 하나라도 못 만들면 테스트 전체를 건너뛰어 Windows에서는 NTFS가 받는 NEL·U+2028 이름도 검사하지 않았다. NTFS 이름 규칙(C0 제어 문자 거부)을 흉내 낸 pytest 플러그인으로 7개 모두 건너뜀 | `CONTROL_CHARACTER_NAMES_ALLOWED`(`os.name != "nt"`)로 C0 이름만 Windows에서 빼고 NEL·DEL·U+2028·U+2029 이름과 NEL이 든 디렉터리 성분(DEL·U+2029·디렉터리 성분은 새로 더함)은 모든 플랫폼에서 만든다. 다른 플랫폼에서 못 만들면 건너뛰지 않고 실패한다. 같은 흉내에서 7개 모두 통과, 제품 금지 문자 정규식에서 C1·U+2028/2029를 빼는 변이는 흉내에서 새 테스트 7개가 실패하고 옛 테스트는 7개 건너뛴다. Windows 실제 실행은 CI만 확인한다 |
| Windows에서 mypy | `uv run mypy --platform win32`: `inputs.py`의 `os.set_blocking`, `project.py`의 `os.O_DIRECTORY`·`os.O_NOFOLLOW` 오류 3개 | `sys.platform` 분기를 조건 맨 앞에 둔다(`sys.platform != "win32" and stat.S_ISFIFO(mode) and _NONBLOCK`, `sys.platform == "win32" or not _HAS_DIR_FD`). Windows에서는 원래 그 분기에 오지 않으므로 실행 결과는 같다. `getattr`로 읽는 방법은 이름 오타가 조용히 0이 되고 두 플래그를 빼는 변이를 어떤 테스트도 잡지 못해 쓰지 않았다. `--platform win32·linux·darwin` 모두 통과. CI `verify-windows`에 Typecheck 단계를 더했다 |

### 3차 개선 리뷰 반영 (PR #34)

독립 리뷰(차단 0)의 지적을 재현한 뒤 고쳤다.

| 지적 | 재현(고치기 전) | 반영과 확인 |
|---|---|---|
| 1(고쳐야 할 것): 크기를 모르는 이진 입력(파이프·FIFO의 `--wrappers`)은 조각 목록을 모았다가 이어 붙여, 상한 가까운 입력에서 목록과 결과를 함께 쥐었다 | 6 MB 파이프의 `load_wrappers` 할당 최고점: `main` 4,200,182 B, `9b1e4e0` 8,402,096 B. 리뷰어 측정 3.13 `ulimit -v 62000`에서 `main` 64, `9b1e4e0` 2 | 이진 조각은 `io.BytesIO`에 이어 쓴다(`_gather_bytes`, `getvalue`가 복사하지 않는다). 최고점 4,405,306 B(`main`의 약 1.05배). 새 테스트 `test_oversized_wrapper_pipe_holds_one_cap_sized_buffer`(최고점 < 상한 × 1.5)가 `dd67b99`에서 실패한다. 같은 `ulimit -v` 비교는 세 판 모두 단조롭지 않았다(58,000–72,000 KiB에서 `main` 2·2·64·64·64·64·64, 수정 판 64·2·2·64·64·64·64) |
| 2: 라이브러리로 부를 때 떼어 낸(`detach`) 표준 입력은 `closed`를 읽기만 해도 ValueError라 내부 오류 2였다(`main`은 64) | 리뷰어 `t_detached.py` | `_stdin_closed`가 ValueError를 닫힌 것으로 본다. `test_detached_stdin_roots_are_a_usage_error`가 `dd67b99`에서 실패한다 |
| 3: CHANGELOG·HANDOFF의 "성공하는 가장 작은 `ulimit -v`" 수치가 재현되지 않았다(`main`은 단조롭지 않다) | 리뷰어 표 | 수치 경계를 지우고 `ulimit -v 58500` 비교와 할당 최고점으로 적었다 |
| 4(사소함): `READ_CHUNK` 주석(텍스트 핸들은 조각이 128 KiB를 넘을 수 있다), DEL을 C1로 적은 주석, HANDOFF 다음 할 일의 없는 문구 확인 | 리뷰어 측정(4바이트 UTF-8 텍스트에서 아래 핸들 요청 196,608–262,144 B) | 주석을 고치고, Windows 확인은 CI 통과 수로 적었다. Windows 행렬 두 판의 Typecheck가 같은 결과인 것(mypy가 3.10으로 고정)은 무해해 그대로 둔다 |

Windows CI(`dd67b99`): `verify-windows (3.10)`·`(3.13)` 모두 1640 passed, 76 skipped이고 건너뛴 이유에 금지 문자 이름이 없다(전에는
그 테스트 7개가 Windows에서 건너뛰었다). 새 Typecheck 단계는 두 판 모두 `Success: no issues found in 89 source files`.

검증(이 브랜치): 전체 테스트 3.10.20·3.11.18·3.12.3·3.13.18·3.14.6 모두 1712 passed, 4 skipped(기존 1692 + 새 20, 건너뜀은
기존 대소문자 구별 3개·Windows 전용 1개), 3.13 커버리지 93.95%(하한 90%), ruff·format·mypy(`--platform` win32·linux·darwin)
통과, CLI 계약 0/2/64(개발 설치와 새 가상 환경에 설치한 wheel), 자기 분석 3.10·3.13·3.14 `unparsedFiles` 0·표준 오류 0바이트.
Windows 실행(금지 문자 이름 테스트, Typecheck 단계)은 CI만 확인한다. GLM 리뷰(`packet-ask`)는 이 환경에 없어 받지 못했다.

## PR #31에서 처리한 것

- **그래프 정확성**
  - 같은 점 경로의 재정의(property setter, `@overload` 뒤 구현, `singledispatch` 등록, 조건부 정의)의 모든 본문을 훑는다.
  - 모듈 수준 재묶음(정의·import 섞임)은 `local-value`로 센다. 다른 모듈의 import·모듈 속성 접근과 재수출 사슬에도 같은
    판정을 쓴다.
  - 일부 정의에서만 묶인 지역 이름은 다른 정의로 새지 않게 모름으로 센다. `@overload`는 `typing`·`typing_extensions` 출처일
    때만 스텁으로 뺀다.
  - 모두 외부인 대체 묶음(`ListView`/`object`)은 평소 해석을 써서 프레임워크 정점과 routes usr를 지킨다.
  - 모듈 루트 밖 암묵 루트 import는 `unresolved-import`로 센다. Celery 큐 호출은 `callback` 간선이고 태스크·시그널 수신자는
    `framework-dispatch:`로 센다.
- **순회 범위**: 이름으로 건너뛰던 `build`·`dist`·`env`·`venv`가 패키지면 순회한다. 소스를 담은 채 건너뛴 디렉터리는 한계로
  센다(한 단계 아래 namespace 패키지 포함, setuptools 산출물과 파이썬 없는 산출물 디렉터리 제외).
- **change-impact**
  - 비분석 파일은 바이트 대신 git blob id로 비교한다. `pyvenv.cfg`는 graph와 같은 판정을 위해 캡처한다.
  - 커밋 캡처는 `cat-file --batch` 한 번으로 읽는다. 정수 옵션 문법을 맞추고 `--generated-at`을 추가했다.
  - `input.files`는 이제 분석 파일 수만 세고, `input.contentDigest` 값은 0.3.1과 다르다.
- **routes 한계**: 지원하지 않는 서버 프레임워크 import를 센다(프로젝트 안 같은 이름 패키지는 제외). Flask 호스트 옵션을
  센다(끈 리터럴은 제외).
- **CI·문서**
  - CI 매트릭스는 3.10–3.14 전부, 릴리스는 `twine check --strict`와 sdist 설치를 검사한다. CI에 자기 분석을 추가했다.
  - 보안 문서에 change-impact의 git 사용을 반영했다. isthmus 적합성 벡터는 `c76e105`로 다시 벤더링했다.

## PR #31에서 제외한 것 (이유)

| 항목 | 이유 |
|---|---|
| `--source-root` 옵션 | 모든 명령의 입력 정체성(스냅샷·change-impact 캡처)에 닿는 새 입력 표면이다. 이번에는 `unresolved-import` 계수로 조용한 누락만 막았다. |
| FastAPI·Starlette 라우트 지원 | 새 프레임워크 규칙과 오라클이 필요하다. 이번에는 감지와 한계만 넣었다. |
| Windows CI 잡 | 2026-11-15 감사 뒤 추가했다(아래 "Windows CI 감사" 절). |
| 외부 타입 주석으로 `untyped-receiver` 줄이기 | 자기 분석 미해석의 대부분이지만 별도 설계가 필요하다. |
| 재정의 본문별 이름 해석 | 호출 수집(`collect`·`flow`·`exposure`)에 본문 맥락을 넘겨야 해 범위가 크다. 지금은 일부 정의에서만 묶인 이름을 모름으로 센다. |
| isthmus 호환 핀 갱신 | isthmus 저장소의 일이고, 게시본 검증 뒤에만 바꾼다. |
| dead·cycles·rules·MCP | 생산자 전용 범위라 해당하지 않는다. |

## Windows CI 감사 (2026-11-15, PR #33)

POSIX 전제를 먼저 감사했다. 로컬에서는 Windows 조건을 흉내 내 전체 테스트를 돌렸다: 텍스트 모드 쓰기의 CRLF(pathlib
`write_text` 대역), 디렉터리 핸들 없는 대체 경로(`_HAS_DIR_FD=False`), Git의 `core.autocrlf=true`(HOME의 설정), 기존
Windows 건너뛰기 표시. 흉내 내지 못하는 것(NTFS 대소문자 무시, `os.name == "nt"` 분기, 심볼릭 링크 권한, Windows의
`samestat(lstat, fstat)` 신원 일치)은 CPython 소스로 추론만 했고 CI만 확인한다.

- **고친 제품 결함**
  - 표준 출력을 로캘 인코딩으로 써서 Windows(cp1252)에서 한글 경로·식별자가 있으면 종료 2, 그 밖에는 UTF-8이 아닌 바이트와
    CRLF였다. `cli/main.py`의 `_exchange_stdout`이 표준 출력을 UTF-8·LF로, `graph/roots.py`의 `_read_stdin`이
    `--roots-from -`일 때만 표준 입력을 strict UTF-8로 바꾼다.
  - CRLF 선언 파일의 줄 끝 `\r`이 버전 지정자에 남아 거짓 `route-framework-version-unknown:`, aiohttp 하한 하락, schema의
    Flask-SQLAlchemy 이름 규칙·ORM 버전 한계 차이를 냈다(`routes/versions.py`의 `_compact`). Windows 잡에서는
    `make_project`가 CRLF를 쓰므로 Flask 테스트 다섯 개가 이 결함으로 실패했을 것이다.
- **플랫폼별 기대로 고친 테스트**: `pyproject.toml`을 로캘 인코딩으로 읽던 `test_cli`·`scripts/verify_cli_contract.py`(cp1252로
  디코드 실패), 문자열 길이로 바이트 예산을 기대하던 `test_graph_source_diagnostics`, Windows 캡처가 대소문자만 다른 파일 경로를
  먼저 거부하는 `test_change_materialization_identity`, 커밋과 작업 트리를 바이트로 비교하는 `test_change_capture_contracts`
  (`core.autocrlf=false` 고정).
- **건너뛰기**: 기존 표시(디렉터리 핸들·FIFO·`/dev/fd`·장치·POSIX 셸 스크립트·실행 권한 비트·shebang 자식·파일 이름의
  제어 문자)를 그대로 쓴다. 심볼릭 링크 테스트(48개)는 `tests/conftest.py`의 `SYMLINKS`가 Windows에서 링크를 못 만들 때만
  건너뛴다. POSIX에서 못 만들면 건너뛰지 않고 실패한다. Windows CI는 `PYTHOGRAPH_REQUIRE_SYMLINKS=1`이라 러너 권한이 바뀌면
  테스트를 시작하지 않는다(`pytest_configure`의 사용 오류, 종료 4). 첫 CI 실행에서 48개 모두 돌았다.
- **`.gitattributes`**: `* text=auto eol=lf`. Git for Windows 기본값(`core.autocrlf=true`)이 공유 벡터를 CRLF로 바꾸면
  `test_conformance`의 sha256 대조가 깨진다. 잡의 "Line endings" 단계가 체크아웃이 LF인지 확인한다.
- **잡 구성**: `verify-windows`(windows-latest, Python 3.10·3.13 행렬, bash). Windows stat·fstat 구현이 3.12에서 바뀌어
  (FileIdInfo·GetFileInformationByName) 신원 대조를 그 전후로 본다. 테스트·커버리지 게이트·CLI 계약(개발 설치·wheel)·자기 분석.
  Lint·Format·Typecheck는 뺐다. `mypy`는 실행 플랫폼이 기본값이라 Windows에서 `os.O_DIRECTORY`·`os.O_NOFOLLOW`
  (`project.py`, `_HAS_DIR_FD`로 막힘)와 `os.set_blocking`(`inputs.py`, `O_NONBLOCK`으로 막힘)을 없는 속성으로 본다
  (`uv run mypy --platform win32`로 재현). 3차 개선에서 플랫폼 분기로 고치고 Typecheck를 더했다. 흉내 낸 Windows 커버리지는
  약 93.7%다(게이트 90%).

### 독립 리뷰 반영 (PR #33)

- **S1**: CRLF 수정은 schema 사실도 바꾼다(`declared_majors` → Flask-SQLAlchemy 이름 규칙 메이저·ORM 버전 한계). CHANGELOG에
  적고 LF·CRLF 선언 파일의 schema 문서가 같다는 회귀 테스트를 더했다(수정 전 `User2FA` dynamic·한계 3개로 실패 확인).
- **S2**: 링크 건너뛰기를 Windows로 좁히고 `PYTHOGRAPH_REQUIRE_SYMLINKS`를 더했다.
- **S3·N5**: 표준 입력은 `--roots-from -`이 읽을 때만 strict UTF-8로 다시 연다. UTF-8 모드·C·C.UTF-8 로캘에서 0이던 깨진 바이트
  입력이 이제 64다(파일 입력과 같다). 테스트로 고정했고 docstring·CHANGELOG의 "strict 그대로" 주장을 고쳤다.
- **S4**: Windows 행렬을 3.10·3.13으로 넓혔다. 로컬 Linux 3.10 전체 실행도 통과했다.
- **N1–N4·N7**: 테스트의 CLI subprocess를 UTF-8로 읽고, README의 `project` 표기(UNC·`//?/`)와 PowerShell 5.1 재인코딩,
  `docs/CHANGE-IMPACT.md`의 `ident`·smudge·`working-tree-encoding`·순회 잘림을 적었다. N6은 아래 표에 남겼다.

### 3.13까지의 파서 스택 넘침 (`9cee4e0` Windows 3.10, 재리뷰, `ce8ac66` macOS 3.13, 적대적 리뷰 2·3차)

- **증상**: `tests/test_persistence_django.py::test_unparseable_parameter_annotations_are_not_models`의 4만 9,999개 `+` 문자열
  주석을 `parse_annotation`(`source/syntax.py`)이 `ast.parse`하다 프로세스가 죽었다(Python 예외·테스트 결과 없이 종료).
  `ce8ac66`에서는 macOS 3.13이 겹친 f-string 식(`~` 5,900개 ×3)을 1 MiB 스레드에서 읽다 SIGBUS로 죽었다.
- **원인**: 3.13까지의 파서는 깊이를 MAXSTACK(약 6,000단) 수로만 막고 남은 C 스택은 보지 않는다(3.14부터 문법 규칙마다
  스택 포인터로 본다. `Parser/parser.c`의 `_Py_ReachedRecursionLimitWithMargin`로 확인). Windows `python.exe`는 주 스레드
  스택을 2,000,000 B만 잡는다(`PCbuild/python.vcxproj`의 `StackReserveSize`, Linux·macOS 기본 8 MiB). 아래 실측은 Linux이고
  빌드를 적었다: uv 3.10.20, Ubuntu 3.11.18·3.12.3, 로컬 3.13.18, uv 독립 빌드 3.11.15·3.12.13·3.13.14(CI의 Linux 3.11·3.12가
  쓰는 빌드, 배포판보다 25–45% 더 쓴다).
  - 3.10: `ast2obj`(C 트리 → 파이썬 객체)에 깊이 검사가 없다(3.11부터 있음). 트리 한 단계에 약 64 B, 1 MiB 스레드는 약
    1.6만, 2,000,000 B는 약 3.2만 단계에서 죽는다(메서드 사슬은 절반). 사슬 상한 `MAX_CHAIN_TOKENS = 50_000`은 Linux 주
    스레드 8 MiB로 정한 값이었다.
  - 3.10·3.11: f-string 치환 필드마다 새 파서가 깊이 한도와 괄호 200단 한도를 처음부터 센다. 따옴표 네 종류로 f-string이
    4단까지 겹쳐 파서 다섯이 쌓인다. 오른쪽 재귀 중 가장 비싼 조건식(`x if x else `)은 3.10.20 4,656 KiB, 3.11.18
    3,728 KiB, uv 3.11.15 7,424 KiB(`~`는 5,120 KiB, 3차 리뷰 CS4). 여는 괄호 하나가 약 2 KiB(빌드에 따라 1.6–2.6 KiB, 짝을 맞춘 식은 글자당 약 1 KiB)라
    괄호 199단 + `~` 60개씩 다섯 겹, 2,319자가 3.10.20 2,032 KiB였다. `fb2bfba`의 "4,000자 이하면 파서 하나 한도의 2/3"
    전제는 틀렸다(델타 재리뷰 S1).
  - 3.11: `ast2obj` 깊이 한도가 재귀 한도의 3배 단계(한 단계 약 87–104 B)라, 재귀 한도를 약 2만 9천 넘게 올린 호출자에서는
    긴 사슬이 고정 8 MiB 스택(`470d06f`)을 넘긴다(적대적 리뷰).
  - 3.12·3.13: 파서 하나지만 한도 가까이 가면 넘칠 수 있다. `~` 5,967개 식은 3.13.18에서 파싱 768 KiB, 같은 스레드에서
    해제까지 1,264 KiB(전에 적은 1,280 KiB는 해제를 포함한 값이다). macOS 3.13의 SIGBUS 식은 Linux 3.13.18에서 768 KiB라
    macOS 프레임은 적어도 1.33배다. 괄호만으로는 200단 한도(약 400 KiB)라 1 MiB를 넘지 못한다.
  - 3.13 해제: trashcan은 C 재귀 한도(Linux·macOS 약 1만, Windows 3,000)에 거의 닿을 때까지 해제를 미루지 않는다. 6,000단
    트리를 전용 스택에서 파싱하고 부른 1 MiB 스레드에서 버리면 해제 재귀로 죽었다(-11, `1d2cc51`의 회귀 테스트가 찾음).
- **수정**:
  - 사슬(`121ac23`): 3.10에서 사슬 추정치(`chain_bound`: 파일 전체의 사슬 문자 수가 5만 이하면 그 수(문자열 안 포함), 넘으면
    가장 긴 논리 줄의 사슬 토큰 수)가 2,000을 넘으면 토큰당 1 KiB(최소 8 MiB) 스택에서 파싱한다.
  - 정렬(`3a9ac2e`, coordinator): macOS의 `pthread_attr_setstacksize`는 페이지(arm64 16 KiB) 배수가 아니면 거부한다.
    스택 크기를 1 MiB 배수로 올린다(`parse_stack_bytes`). 페이지 배수만 받는 대역 테스트 2개.
  - f-string(`1d2cc51`): 3.10·3.11에서 f-string이 있을 수 있는 소스(`may_contain_fstring`, `[fF][rR]?['"]`, 모든 접두사
    철자를 놓치지 않는 넉넉한 감지)는 길이와 무관하게 전용 스택이고 16 MiB를 더한다(최악 7,424 KiB의 약 2.2배, 하한
    8 MiB와 합쳐 24 MiB).
  - 트리 측정·폐기(`1d2cc51`): 깊이·노드 수 상한 검사(`tree_overflow`)를 파싱한 스레드에서 하고 넘는 트리는 그 스레드에서
    버린다(`parse_guarded`가 `(트리, 넘친 상한)`을 돌려준다).
  - 스레드 구성(`c3f438c`, 3차 리뷰 뒤 `7912329`, 4차 리뷰 뒤 `983d836`가 고침): CLI 명령의 계산(`run`)만
    `run_on_parse_stack`으로 어떤 허용 소스라도 그 자리에서 파싱할 크기의 스레드 하나에서 돌고(`largest_parse_stack_bytes`:
    3.10 65 MiB, 3.11 24 MiB, 3.12·3.13 8 MiB, 3.14 이상은 스레드 없이 주 스레드), 표준 출력·오류 쓰기(`_write`·`_report`)는
    주 스레드에서 한다. 스레드별 표시(`current_parse_stack_bytes`)가 그 크기 이상이면 `parse_guarded`는 그 자리에서 파싱하므로
    파일마다 스레드를 오가지 않는다.
    - 취소(`source/cancel.py`): 주 스레드가 Ctrl+C(신호 처리기의 예외)를 받으면 계산 스레드의 취소 표시(`CancelToken`)를
      세우고, 계산 스레드는 정해 둔 자리(`raise_if_cancelled`)에서 KeyboardInterrupt로 `with`·`finally`를 푼다. 자리: 파싱
      하나(`parse_guarded`), 디렉터리 열거 하나(`scan_directory`), graph의 정의·모듈·호출 지점·정점 하나, schema의 모듈 하나,
      client routes의 정의 하나, 큰 모듈 본문의 문장 하나, change-impact 캡처·사본의 파일 하나(5차 리뷰 F4), git 대기와
      `--roots-from` 읽기의 0.1초 조각. 다른 스레드에 비동기
      예외를 넣던 방식(`PyThreadState_SetAsyncExc`, ctypes)은 없앴다: 그 예외는 `threading` 내부에서 떨어져 잠금을 쥔 채
      남겼고(4차 리뷰 I-B1·I-S1), C 호출 중에는 닿지 않았다. 표시가 없는 스레드(주 스레드, 라이브러리 호출자)에서 확인
      자리는 아무것도 하지 않는다.
    - 기다림: 신호를 받을 수 있는 스레드는 `threading.Event`·`Condition`으로 기다리지 않는다(`Completion`: 만들 때 잡은 C
      잠금을 작업 스레드가 풀고, 부른 쪽은 0.1초 시간 제한 획득으로 기다린다. 획득 직후 예외가 나도 `done`을 먼저 보므로
      다시 기다리지 않는다). 조각마다 스레드가 살아 있는지 보고, 끝을 알리지 못하고 죽었으면 내부 오류(2)로 끝낸다(4차
      리뷰 R-B1). 끝을 알리는 메서드와 결과 자리는 미리 만들어 둔다. 멈출 때는 표시를 세운 뒤 최대 20초
      (`COMMAND_STOP_GRACE_SECONDS`) 기다리고 그 예외를 다시 낸다. 두 번째 Ctrl+C는 기다리지 않는다. GIL을 쥔 C 호출(큰
      파일의 `ast.parse`, 큰 힙의 순환 GC: 3.13 표준 라이브러리 코퍼스에서 한 번에 최대 11.9초, 전체 107초 중 36초)은 그
      호출이 끝날 때까지 Ctrl+C를 받는 일 자체를 늦춘다(0.3.1과 같다). 20초는 GIL을 놓고 막힌 호출에만 걸린다(4차 리뷰 D1).
    - 작업 소유: 누가 작업을 맡는지는 `_claims`의 첫 항목이다(작업 스레드는 시작하자마자 `"worker"`, 부른 쪽은 시작을
      포기하거나 멈출 때 `"caller"`를 `list.append`로 덧붙인다). 늦게 시작한 스레드는 작업하지 않아 계산은 두 번 돌지 않는다.
      시작이 낸 예외가 시작 도중에 난 예외(`start_interruption`: 앞 예외가 시작 전에 처리하던 예외와 다르다, 4차 리뷰
      B1)를 처리하다 난 것이면 끊긴 시작이라 그 예외(Ctrl+C, 신호 처리기의 예외)를 다시 낸다. RuntimeError("release
      unlocked lock")뿐 아니라, `Exception`인 신호 예외가 `Thread.start`의 정리(`del _limbo[self]`)와 새 스레드를 겨루게 해
      생긴 KeyError도 그렇다(4차 리뷰 반영 중 `leak_stack` 변형에서 찾음). 3b7343e까지는 1초 안에 스레드가
      들어오지 않으면 스레드 이유로 보고 작업을 부른 스레드에서 돌려 Ctrl+C를 잃었다(4차 리뷰 R1). 시작부터 기다림 끝까지
      한 `try`가 감싸 어디서 예외가 나도 스레드를 멈추게 한다(I-N2).
    - 전달: 결과·예외는 자리 하나에 담고(`take_outcome`) 꺼내며 비우고, 다시 낸 예외를 가리키는 지역 변수도 비운다. 담긴
      예외의 traceback 프레임은 `f_back`으로 작업 스레드의 `_run` 프레임과 그 결과 자리에 닿으므로(traceback 항목을 떼어도
      `f_back`은 남는다), 부른 쪽이 유예가 지나 그만둔 뒤 담긴 결과는 작업 스레드가 비운다(그만둔다는 표시와 끝 알림은
      늦게 보는 쪽이 비운다). 순환이 분석 힙 전체를 붙잡아 Ctrl+C 뒤 종료가 2–3배 느렸다(4차 리뷰 CLI-1).
    - 표준 입력·`--roots-from`: 경로·FIFO·`/dev/stdin`·`-` 모두 데몬 스레드에서 열고 읽고(`call_interruptibly`) 계산 스레드는
      0.1초씩 기다린다(I-S2). 데몬 스레드를 막은 인터프리터에서는 0.3.1처럼 그 자리에서 읽는다(5차 리뷰 F2). git의 change
      캡처는 읽기 스레드로 배수하는 나눠 기다리는 실행기를, revision 조회는 스레드 없이 `communicate`를 0.1초 조각으로 나눠
      부르는 실행기를 지나고(5차 리뷰 F1), 둘 다 그만두거나 시간이 지나면 자식을 죽이고 거둔다(I-S3, 표준 입력은 이제
      `/dev/null`). 어떤 내부 오류도(오류를 알리다 난 MemoryError 포함)
      `main`의 마지막 방어선에서 2가 되고, 닫힌 표준 스트림도 2(닫힌 표준 입력의 `--roots-from -`은 64)다.
    - 라이브러리 호출: 필요할 때만 스레드를 만들어 기다린다(같은 기다림·멈춤). 스레드는 인터프리터가 허락하면 데몬이다:
      부른 스레드가 표준 라이브러리 `Thread.start` 안에서 신호 처리기의 예외를 받으면 그 `Event`의 잠금이 남아 새 스레드가
      시작을 알리다 영원히 멈추고, 데몬이 아니면 인터프리터 종료가 그 스레드를 기다렸다(4차 리뷰 반영 중 스트레스
      실험에서 찾음, 9234b72부터). 끝난 스레드는 `threading._dangling`에서 스스로 빠져 부른 쪽에서 약한 참조 콜백이 Ctrl+C를
      버리지 않는다(I-S4). 스택 크기 설정·시작·복원은 모듈 잠금(`_stack_size_guard`) 안에서 하고, fork한 자식은
      `os.register_at_fork`로 잠금을 새로 만든다.
    - 컴파일 경고: 파서에는 고정 파일 이름 `<pythograph-source>`(`PARSE_FILENAME`)를 주고, 그 모듈 이름의 경고만 무시하는
      필터 하나를 import할 때 건다(4차 리뷰 CLI-3: 3.12 이상 SyntaxWarning이 분석 대상의 줄을 비밀 값까지 표준 오류에 썼다).
      컴파일 경고의 모듈 이름은 파일 이름에서 `.py`를 뗀 것이다(3.10–3.14 확인). 시작할 때의 `-W error::SyntaxWarning`보다
      앞서 결과가 바뀌지 않는다. 호스트가 나중에 넣은 필터는 앞서고 `warnings.resetwarnings()`는 이 필터를 지운다.
  - 임계(`c3f438c`): 라이브러리 호출의 임계를 256자에서 128자로 낮췄다. 가장 비싼 모양은 닫지 않은 여는 괄호(토크나이저
    200단 한도까지)다(적대적 리뷰). 128자 최악은 uv 3.11.15 348 KiB(`[`×126+`x=`), uv 3.12.13 304 KiB, 다른 빌드
    240–272 KiB이고(256자였다면 3.11.15 544 KiB, 배포판·로컬 368–432 KiB), 2배(696 KiB)가 1 MiB에 들어간다. macOS 프레임이
    Linux의 약 1.5배까지면 macOS에서도 2배가 남는다. 512 KiB 스레드 테스트가 Linux·macOS 판마다 확인한다(Windows는 예약이
    2,000,000 B라 증명하지 못하고, 임계를 256자로 되돌려도 uv 3.11.15에서만 실패하므로 임계 값도 테스트로 고정했다).
  - 스레드를 만들 수 없을 때(`7912329`, 3차 리뷰 CS1·F4, 4차 리뷰가 고침): 다음 소스만 0.3.1처럼 부른 스레드에서 파싱하지
    않고 스레드 이유로 센다(`_parses_safely_inline`): 3.10에서 사슬 토큰이 2,000개 넘는 논리 줄이 있는 소스(파일 전체 수가
    아니라 줄마다 센다), 3.10·3.11에서 치환 필드의 식(형식 지정 안의 필드 포함)에 f-string 리터럴이 든 소스(`_fstring_nests`:
    `Parser/string_parser.c`의 훑기 순서를 따른다. 파서가 거부하는 필드부터는 옛 넉넉한 판정, 토큰으로 나눌 수 없는 소스도
    거부), 3.11에서 가장 긴 논리 줄의 `ast2obj` 어림이 8 MiB를 넘는 소스, 주 스레드가 아닌 스레드에서 부른 128자 넘는
    소스(라이브러리 스레드의 스택은 알 수 없다). 논리 줄은 C 토크나이저처럼 `\r\n`·홀로 선 `\r`도 줄바꿈으로 읽는다
    (`_parser_lines`). 나머지는 0.3.1처럼 부른 스레드에서 파싱한다. 이 판정은 주 스레드 8 MiB를 가정한다(Windows 2,000,000 B는
    남긴 것). `c3f438c`는 `ce8ac66`의 기준(3.10 파일 전체 사슬 문자 2,000개, 4,000자 넘는 f-string 소스)을 0.3.1의 것이라고
    잘못 적었고, 스스로 계산한 스택을 무시해 3.11 재귀 한도 사슬과 1 MiB 라이브러리 스레드의 깊은 식을 부른 스레드에서
    파싱하다 죽었다.
  - 3.11 재귀 한도(`c3f438c`, `7912329`가 어림을 고침): 전용 스택을 `ast2obj` 어림 이상으로 잡는다. 깊이는 재귀 한도 × 3 단계와,
    사슬 문자 수에 파서 몫(파서 하나 6,000단, f-string이 있으면 다섯)을 더한 것 중 작은 쪽 × 256 B다. 그 어림이 비교할
    한도(전용 스택은 255 MiB에서 f-string 몫 16 MiB를 뺀 값, 스레드를 만들 수 없을 때는 8 MiB)를 넘으면 논리 줄마다 사슬
    토큰을 세어 다시 어림하고, f-string 몫까지 더해 그래도 255 MiB를 넘으면(사슬 토큰 약 100만 개 넘는 논리 줄. 묶음·표시
    괄호도 센다) 3.10의 사슬 상한처럼 파싱하지 않고 중첩 이유로 센다. 4차 리뷰 S2·N2 전에는 다시 셀지를 255 MiB와만 비교해
    f-string이 있는 평평한 모듈이 중첩 이유로, 스레드가 없을 때 재귀 한도 10,923 이상의 평범한 모듈이 스레드 이유로 남았다. `c3f438c`는 깊이를 소스 길이로 어림해 재귀 한도 약 35만 이상에서 100만 자
    넘는 평평한 소스까지 스레드를 만들어 보지도 않고 스레드 이유로 남겼다(CS2).
  - 상한(`7912329`): `MAX_PARSE_STACK_BYTES`를 255 MiB로 낮췄다. CPython은 Windows에서 256 MiB 미만만 받는다(`thread_nt.h`의
    `size < THREAD_MAX_STACKSIZE`).
- **재사용 데몬 스레드를 뺀 이유**(적대적 리뷰 1·2·4·8·10): 남은 스레드 때문에 `Py_EndInterpreter`가 "not the last
  thread"로 프로세스를 끝냈고(3.10–3.13, mod_wsgi식 임베딩), 데몬 스레드를 막은 3.12·3.13 격리 하위 인터프리터에서는 256자를
  넘는 모든 소스가 읽지 못한 소스가 됐다. 3.12·3.13에서 뒤의 `os.fork()`가 여러 스레드 경고를 냈고, 스레드와 glibc
  아레나가 주소 공간을 약 73 MB 더 썼다. 트리를 다른 코어에서 만들고 부른 쪽에서 읽고 해제하는 비용도 남았다.
- **재현**: 줄인 스택(Linux, `ulimit -s 1024`, graph): 3.10·3.11 괄호 f-string 모듈·주석은 `ce8ac66` 139 → `1d2cc51`부터 0,
  3.13 `~` 5,960개 모듈 139 → 0, 3.12는 전후 0. 하위 인터프리터(리뷰어 스크립트, `ce8ac66` / `470d06f` / `c3f438c`): 3.12·3.13
  격리 인터프리터의 긴 주석 Subscript / None / Subscript, 3.12·3.13 legacy 인터프리터 해제 정상 / abort(134) / 정상,
  3.10·3.11 `_xxsubinterpreters` 해제 정상 / RuntimeError 뒤 abort / 정상. 3.10·3.11 격리 인터프리터(스레드 불가)의 긴
  소스는 `470d06f` 스레드 이유 → `c3f438c` 파싱(0.3.1처럼 부른 스레드). 재귀 한도 4만의 20만 고리 사슬(3.11.18, 기본 8 MiB 주 스레드): `ce8ac66`·`470d06f` -11 → `c3f438c` 이유
  "source nesting too deep to parse". fork 경고(3.12·3.13, `-W error`): `c3f438c`는 스레드 1개, 경고 없음. 스택 크기 경합
  (3.10·3.13, 300회): 전역 설정 남음 0, 요청보다 작은 스레드 0. macOS 3.13의 SIGBUS는 로컬에서 재현할 수 없다(`470d06f`
  CI에서 통과).
  3차 리뷰 재현(`9234b72` → `7912329`, Linux, `PYTHONUNBUFFERED` 없이): 읽지 않는 파이프에 쓰는 중 SIGINT는 3.10–3.13 모두 -6
  ("Fatal Python error: _enter_buffered_busy") → -2(KeyboardInterrupt, 0.0–0.6초), 리뷰어의 pager 파이프라인(3.13) 134 → 130.
  change-impact 중 SIGINT(리뷰어 `ci_int.py`, 3.13, 지연 1.5–2.5초 7번): 사본 남김 4번(ENOTEMPTY) → 0번. 신호 처리기의
  TimeoutError(리뷰어 `alarm_inproc.py`): 예외가 밖으로 나가고 4초 뒤 호출자 출력에 120만 자 → 내부 오류 2, 출력 0자.
  시작 중 Ctrl+C 주입(리뷰어 `inject.py`, 3.10·3.13): 종료 0·계산 두 번·출력 두 번 → KeyboardInterrupt·계산 한 번·출력 0.
  스레드를 만들 수 없을 때(리뷰어 `cs1.py`): 3.11 재귀 한도 10만 사슬 139 → 스레드 이유, 1 MiB 라이브러리 스레드의 `~`·
  조건식 5,967단(3.13) 139 → 스레드 이유. 재귀 한도 100만·34만 9,526의 110만 자 평평한 소스(3.11): 스레드 이유 →
  SourceModule. Windows 규칙 대역(리뷰어 `win_cap.py`·`cs3/probe.py`, 3.11): 256 MiB 요청이 주 스레드에서 파싱되고 명령
  스레드가 시작하지 못함 → 명령 스레드 255 MiB로 시작. 3.10·3.11 격리 하위 인터프리터(리뷰어 `f4_subi.py`)의 f-string
  600줄·`os.path.join` 1,000줄 모듈: 3.10 둘 다 읽지 못함·3.11 f-string 읽지 못함 → 모두 파싱(0.3.1과 같다). 빠듯한
  `ulimit -v`(3.13, 76번): 종료 1이 없다(전에는 130,000 KiB에서 6번 중 1번꼴).
- **스레드 실패 이유**: "could not start a parser thread with a large enough stack"(깊이 한도로 가장하지 않는다. 이유
  문자열은 닫힌 계약이 아니고 docs/GRAPH.md·README에 적었다). 작업 스레드의 `BaseException`도 부른 스레드에서 다시 낸다.
  결과 없이 끝난 작업 스레드는 일어날 수 없어 AssertionError(내부 오류)로 둔다.
- **성능**(트리를 부른 쪽에서 읽고 해제하는 실제 경로, 같은 프로젝트를 번갈아 실행, 자식 프로세스 CPU user+sys): 4코어
  컨테이너에서 다른 작업이 한 코어쯤 계속 써 부하 평균이 약 1이었고, 같은 판을 반복하면 중앙값이 ±4–8% 흔들렸다.
  - 3차 리뷰 뒤(쓰기를 주 스레드로 옮긴 판, `ce8ac66` 대비, `9234b72`도 같은 실행에서): 자기 분석 graph 3.13 15회 −0.3%
    (`9234b72` −5.8%), 3.10 15회 −2.4%(`9234b72` +0.6%), 3.13 한 CPU 고정 9회 +2.6%(`9234b72` +0.7%), 3.13 표준 라이브러리 graph 3회 −5.5%(`9234b72` −2.1%).
    쓰기 위치를 옮긴 비용은 잡음 안이다.
  - CLI(`c3f438c`, 명령 스레드 하나, `ce8ac66` 대비): 3.13 표준 라이브러리(`.py` 3,185개) graph +3.5%(3회)와 다른 시각의
    −0.8%(3회), schema +3.8%(3회). 자기 분석 graph 30회 +2.0%(최소 +0.7%), 12회 +8.5%(한 CPU에 고정하면 +6.1%), schema
    12회 +6.5%(고정 +1.4%). 3.10은 빨라졌다: 표준 라이브러리 schema −9.2%(전에는 사슬 파일마다 스레드를 오갔다), 자기 분석
    graph −0.3%, schema −1.5%. 30회 비교에서 같은 코드를 주 스레드에서 그 자리 파싱으로 돌린 변형이 +0.1%라, 명령 스레드
    자체의 비용은 많아야 약 2%로 본다. 결과(`unparsedFiles` 0)는 모두 같다.
  - `470d06f`(재사용 스레드, 같은 실행에서): 3.13 표준 라이브러리 graph +3.5%, schema +11.5%, 자기 분석 graph +5.8–13.9%.
    한 CPU에 고정하면 −2.9%라 그 비용은 대부분 코어 사이 이동이다(적대적 리뷰 10과 같은 결론).
  - 라이브러리 호출(파싱마다 스레드, 트리를 부른 쪽에서 `ast.walk`): 표준 라이브러리의 전용 스택 파일 3,036개(3.13)·
    3,024개(3.10)에서 파일당 CPU +0.85 ms(3.13)·+1.17 ms(3.10), 한 CPU에 고정하면 +0.43·+0.41 ms(스레드 시작과 새 스택).
    앞 라운드의 0.04–0.23 ms는 트리를 작업 스레드에서 버린 측정이라 틀렸다.
  - glibc 아레나를 하나로 묶으면(`MALLOC_ARENA_MAX=1`) 표준 라이브러리 graph가 +9%라 아레나는 원인이 아니다.
- **테스트**: 1 MiB 스레드에서 읽는 별도 프로세스 테스트 — 긴 사슬(주석·깊은 모듈·넓은 모듈), `~` 겹친 f-string(파서 셋과
  파서 다섯)과 조건식 다섯 겹(f-string 몫이 덮는 최악), 괄호 f-string 2,319자, `~` 5,960개(3.13 해제).
  `tests/test_cli_interrupts.py`(3차 리뷰. `test_cli_maps_relayed_errors_to_exit_codes`만 `9234b72`에서도 통과하고 나머지는
  실패한다. 표준 입력 테스트는 당시 새 상수 때문에만 실패했다) — 읽지 않는 파이프에 쓰는 중 프로세스 그룹 SIGINT(치명 오류
  없이 SIGINT 종료), 계산 중 SIGINT가 계산 스레드의 `finally`를 실행시키는지(대역 계산은 취소 확인 자리를 지난다),
  change-impact 중 SIGINT 뒤 `pythograph-change-*`가 남지 않는지(개인 TMPDIR), 신호 처리기 예외 뒤 호출자 출력에 아무것도 쓰지
  않는지, 시작 중 Ctrl+C로 계산이 두 번 돌지 않는지(`except` 블록 안 변형 포함), 오류를 알리다 난 MemoryError가 2인지,
  `SystemExit` 전달(9234b72의 테스트를 되살렸다), 닫힌 표준 출력(표준 오류가 열려 있으면 원인 문구)·오류, 표준 입력과 FIFO를
  기다리는 중 SIGINT가 바로 끝나는지, 스레드를 하나도 만들 수 없을 때 파일마다 기다리지 않는지. 자식은 SIGINT 처리기를
  기본으로 되돌려 시작하고, Windows의 0.1초 대기는 이 테스트들이 확인하지 못한다. `tests/test_cancellation.py`(4차 리뷰 2–4부)
  — 부른 스레드의 기다림·멈춤 도중 아무 곳에서 신호 처리기의 예외를 받아도 멈추지 않는지(6,000번 스트레스, `3b7343e`에서
  3.10–3.14 모두 11–3,068번째에 멈춤), 늦게 시작한 스레드가 작업하지 않는지, 끊긴 시작이 Ctrl+C를 다시 내고 작업을 돌리지
  않는지, git 두 경로의 취소·시간 제한이 자식을 거두는지, FIFO·표준 입력 읽기의 취소, 실제 graph 분석 중 Ctrl+C가 2초 안에
  끝나는지, 넘긴 예외가 순환 참조를 남기지 않는지(GC를 끈 채 약한 참조, `3b7343e`에서 셋 모두 남음), 결과를 알리지 못하고 죽은
  계산 스레드가 내부 오류 2인지(`3b7343e`에서 멈춤), 읽기 스레드의 시작 실패 판정. `tests/test_source.py` — 스레드를 하나도
  만들 수 없을 때 3.11 재귀 한도 사슬을 스레드 이유로 세는지(`9234b72` 3.11 -11), 재귀 한도 100만의 110만 자 평평한 소스를
  파싱하는지, 잠금이 설정·시작을 직렬화하는지(잠금을 빼면 실패), 상한이 Windows가 받는 255 MiB인지, 부른 스레드 파싱 판정,
  겹친 f-string 판정(표·저장소 대조), 논리 줄 줄바꿈, 3.11 줄 단위 어림, 컴파일 경고를 내지 않고
  `-W error::SyntaxWarning`에서도 결과가 같은지(`3b7343e`에서 3.12–3.14 실패), 512 KiB 스레드의 임계 이하 최악 식(임계를
  256자로 되돌리면 uv 3.11.15에서 -11), 재귀 한도 4만의 사슬(`470d06f`까지 3.11에서 -11), 다른 스레드가 스택 크기 잠금을 잡은
  채 fork한 자식(훅을 빼면 멈춤), 끊긴 시작이 남긴 스택 크기 잠금·설정을 같은 스레드의 다음 시작이 푸는지(풀기를 빼면 다른
  스레드가 멈추고 되돌리기를 빼면 설정이 남는다. `3b7343e`에서는 자기 잠금에서 멈춤), 라이브러리 스레드가 데몬(막힌
  인터프리터에서는 아님)이고 합류됐으며 `threading._dangling`에서 빠졌는지, 전용 스레드 안 중첩 파싱, 길이 임계(정확히
  128·129자), 전용 스택 크기, `BaseException` 전달, f-string 감지. 링크 교체 테스트 10개는 교체가 실제로 일어났을 때만
  통과한다.
- **3.11 행렬**: Windows 행렬에는 더하지 않았다(3.11의 차이는 플랫폼과 무관한 파서 구조라 Linux 3.11 CI와 로컬 실행이
  덮는다).
- **알려진 대가**: CLI 명령 스레드가 스택(3.10 65 MiB, 3.11 24 MiB, 3.12·3.13 8 MiB)을 예약하고(Windows는 커밋), glibc에서는
  malloc 아레나 하나를 더 쓴다. 빠듯한 `RLIMIT_AS`에서 0.3.1보다 먼저 MemoryError(종료 2)가 난다(3.13 자기 분석 경계 약 123 MB
  → 134 MB, 해결하지 않음). 계산 스레드가 죽어도 이제 2로 끝난다. 계산 중 Ctrl+C는 GIL을 쥔 C 호출(큰 파일 파싱, 순환 GC)이
  끝날 때까지 처리되지 않고(0.3.1과 같다), 그 뒤 다음 확인 자리까지 늦는다(두 번째 Ctrl+C는 바로). 스택 크기 설정은 프로세스
  전체 설정이라 그 순간 호스트가 만든 스레드는 큰 스택을 받을 수 있다. 스택 보장은 파싱에 한한다: 3.10의 깊이 128 분석은 약
  560 KiB(256자 임계에서 잰 가장 비싼 문자열 주석과 겹치면 약 800 KiB)를 써서 라이브러리 호출 스레드에는 1 MiB 이상이
  필요하다(README). 3.14는 부른 쪽 스택이 256 KiB 이하로 아주 작으면 문법 오류 소스의 이유가 중첩 이유로 바뀔 수 있다(파싱
  여부는 같고 0.3.1과도 같다).

### 적대적 리뷰 반영 (`470d06f` 이후)

리뷰 원문은 스크래치(`reviews/pythograph-r2-wf.json`)에 있다. 16개 모두 코드·실행으로 확인한 뒤 처리했다.

| # | 지적 | 처리 |
|---|---|---|
| 1 | 재사용 데몬 스레드 때문에 `Py_EndInterpreter`가 abort(134, 3.10–3.13) | 재사용 스레드를 없앴다. CLI는 명령 스레드 하나, 라이브러리는 합류하는 스레드. 리뷰어 스크립트로 해제 정상 확인 |
| 2 | 격리 하위 인터프리터(데몬 금지)·스레드 없는 빌드에서 긴 소스가 모두 읽지 못한 소스 | 라이브러리 스레드는 데몬이 아니다. 스레드를 만들 수 없으면 0.3.1이 부른 스레드에서 파싱하던 소스는 그대로 파싱 |
| 3 | 스택 크기 설정·시작·복원이 직렬화되지 않음 | 모듈 잠금(`_stack_size_guard`), fork 자식은 잠금을 새로 만든다. 경합 스크립트 300회 0 |
| 4·11 | 3.12·3.13 fork 경고(남은 스레드) | 남는 스레드가 없다(`-W error`에서도 경고 없음) |
| 5 | 닫지 않은 괄호가 문서의 최악보다 1.5배, 512 KiB 테스트가 빠뜨림 | 임계를 128자로 낮추고 닫지 않은 모양을 테스트에 넣었다(256자면 uv 3.11.15에서 -11). 수치를 고쳤다 |
| 6 | 3.10 분석 재귀가 약 800 KiB | 코드 변경 없음. README·CHANGELOG에 라이브러리 스레드는 1 MiB 이상이라고 적었다 |
| 7 | 3.11에서 재귀 한도를 올리면 고정 8 MiB 스택에서 SIGSEGV | `ast2obj` 몫으로 스택을 키우고 256 MiB 상한은 이유로 센다. 회귀 테스트(이전 -11) |
| 8 | 주소 공간 약 73 MB 증가 | 재사용 스레드는 없앴다. CLI 명령 스레드의 스택·아레나 비용은 해결하지 않았다(3차 리뷰 L5·F3, 아래 남긴 것). `read(4 MiB + 1)` 미리 할당도 남긴 것 |
| 9 | 3.11 조작 파일의 이유가 바뀜(깊이 → 노드) | CHANGELOG에 한 줄. 라이브러리 호출에만 맞는 말이었다(3차 리뷰 F5에서 CLI는 명령마다 일정하지만 0.3.1과 다를 수 있다고 고쳤다) |
| 10 | 비용 주장(`<1%`)이 틀림: 트리를 부른 쪽에서 읽지 않고 쟀다 | 다시 쟀다(위 "성능", 트리를 부른 쪽에서 읽음). CLI는 명령 스레드라 파일당 오감이 없다 |
| 12 | CI가 MSVC 여유를 증명한다는 문서 | Linux·macOS로 한정했다. 파서 다섯 f-string 테스트를 더해 Windows 24 MiB 스레드가 최악을 실제로 받는다 |
| 13 | PR 본문·HANDOFF의 CI 상태가 낡음 | `470d06f` CI 9개 성공으로 고쳤다 |
| 14 | 배포판 빌드 수치, CI의 uv 빌드는 25–45% 더 | 잰 빌드를 적고 uv 독립 빌드 수치를 더했다 |
| 15 | 괄호 비용·1,280 KiB·trashcan 문구·"모든 버전의 괄호" | 여는 괄호 약 2 KiB, 파싱 768 / 해제 포함 1,264 KiB, trashcan은 한도에 거의 닿을 때까지 미루지 않음, 괄호는 3.10·3.11 겹친 파서로 한정 |
| 16 | fork 테스트가 `register_at_fork` 없이도 통과 | 새 fork 테스트는 잠금을 잡은 채 fork한다(훅을 빼면 멈춤 확인) |

### 3차 적대적 리뷰 반영 (`9234b72` 이후)

리뷰는 4관점(threads·stack·cli·regress-docs)이고 지적마다 검증자가 따로 재현했다(반박 0). 각 지적을 다시 재현한 뒤
처리했다(위 "재현"). 받아들이지 않은 지적은 없다.

| 지적 | 처리 |
|---|---|
| L1·cli F1(차단): 출력 쓰기 중 Ctrl+C가 `_enter_buffered_busy` SIGABRT(134), 중단 뒤에도 출력 | 출력·오류 쓰기를 주 스레드로 옮기고 계산만 명령 스레드에서 한다. 3.10–3.13 -6 → -2. 회귀 테스트(`9234b72`에서 -6) |
| L2·cli F2·regress F3: 버려진 명령 스레드가 change-impact 사본을 남기고, 신호 처리기 예외 뒤에도 호출자 출력에 씀 | 기다리던 중 예외를 받으면 명령 스레드에 KeyboardInterrupt를 넣어 풀게 하고 최대 20초 기다린다(두 번째 예외는 바로). 표준 입력 읽기와 git 대기는 짧게 나눠 예외가 닿게 했다. 회귀 테스트 3개(`9234b72`에서 실패) |
| regress F1: 오류를 알리다 난 MemoryError가 넘어와 예약된 1 | 계산 예외는 주 스레드의 기존 처리(64·2)로 가고, `main`에 고정 문구를 쓰는 마지막 방어선을 두었다. 회귀 테스트, `ulimit -v` 76번에 1 없음 |
| regress F2: 시작 중 Ctrl+C가 "release unlocked lock"이 되어 계산이 두 번 | 시작하지 못한 것이 확실할 때만(앞 예외가 없거나 스레드가 작업에 들어오지 않았을 때) 스레드 실패로 본다. 늦게 시작한 스레드는 취소 표시를 보고 작업하지 않는다. 회귀 테스트(`9234b72`에서 종료 0·두 번) |
| CS1·regress F4: 스레드를 만들 수 없을 때의 대체가 스스로 계산한 스택을 무시하고, 문서는 `ce8ac66` 동작을 0.3.1이라고 함 | 부른 스레드 파싱을 안전한 소스로 좁히되(줄마다 사슬, 겹친 f-string, 3.11 어림, 주 스레드 여부) 3.10 파일 전체 수·4,000자 f-string 기준은 버려 0.3.1과의 차이를 줄였다. 문서는 0.3.1 대비 정확히 적었다. 회귀 테스트(`9234b72` 3.11 -11) |
| CS2: 3.11 재귀 한도 35만 이상에서 100만 자 넘는 평평한 소스가 스레드 이유 | 깊이를 사슬 문자 수와 파서 몫으로 어림하고 넘으면 줄마다 다시 센다. 어림으로 거부할 때는 중첩 이유다. 회귀 테스트(`9234b72` 3.11 실패) |
| L4·CS3·regress F9: 256 MiB는 Windows가 거부 | 상한 255 MiB, 주석을 맞췄다. 테스트로 고정 |
| L3·regress F7(사소): Windows 0.1초 대기를 테스트가 확인하지 못하고, SIGINT를 무시한 채 물려받으면 테스트가 멈춤 | 자식이 SIGINT 처리기를 기본으로 되돌린다. Windows 대기는 확인하지 못한다고 적었다(코드 주석·테스트·HANDOFF) |
| L5·cli F3(사소): `RLIMIT_AS` 비용이 남음 | 해결하지 않았다고 고쳐 적었다(남긴 것) |
| CS4(사소): f-string 최악 7,424 KiB, 128자 최악 348·304 KiB | 수치를 고치고 조건식 다섯 겹과 `x=`로 끝나는 모양을 테스트에 더했다 |
| CS5(사소, 기존): 3.14의 이유가 부른 쪽 스택에 달림 | "결과는 같다"를 3.13까지로 한정하고 3.14 동작을 README·CHANGELOG에 적었다 |
| cli F4(사소, 기존): 닫힌 표준 스트림이 1이나 내부 오류 | 작아서 고쳤다: 닫힌 출력 2, 알릴 곳이 없어도 64, 닫힌 표준 입력의 `--roots-from -` 64. 테스트 |
| cli F5(사소, 기존): `PYTHONUNBUFFERED`에서 일찍 닫힌 파이프가 잘린 출력과 0 | CPython 동작이라 남긴 것 |
| cli F6(사소): CHANGELOG `## [0.3.1]` 앞 빈 줄 | 되살렸다 |
| regress F5(사소): CHANGELOG의 3.11 깊이·노드 문장이 CLI에는 틀림 | 라이브러리와 CLI를 나눠 고쳤다 |
| regress F6(사소): 잠금을 빼도 통과하는 테스트 | 다른 스레드가 잠금을 쥔 동안 시작하지 않는지 보는 테스트(잠금을 빼면 실패 확인) |
| regress F8(사소): 512 KiB 테스트는 임계를 되돌려도 uv 3.11.15에서만 실패 | 테스트 설명에 적고 임계 값을 고정했다 |
| regress F10(사소): "own calls are serialized", 800 KiB, Windows 커밋 | "자기 스택 크기 바꾸기를 직렬화", 800 KiB는 256자 임계에서 잰 상한이라고, CLI 스택은 Windows에서 커밋한다고 고쳤다 |
| regress F11(사소): `_stack_size_guard` 주석 | 더했다 |

### 4차 리뷰 반영 (`3d333ff` 이후)

리뷰는 C 스택 관점 하나이고 coordinator가 B1만 직접 확인했다. 나머지는 모두 고치기 전에 다시 재현했다(재현하지 못한
지적은 없다). 새 회귀 테스트는 모두 `3d333ff`에서 실패하는 것을 확인했다(B1은 시작 확인 대기 5·6회, S1은 세 파일이 스레드
이유, N1은 CR 파일이 한 줄 2,001토큰, N2는 거부, S2는 64 MiB 상한 테스트에서 73 MiB).

| 지적 | 재현(고치기 전) | 처리 |
|---|---|---|
| B1(차단): 스레드를 만들 수 없으면 파일마다 1초 | `ulimit -v 45000` 3.10 proj1(31개 파일) 30.5초. 라이브러리 `except KeyError:` 안 5개 모듈 5.01초 | `run_on_parse_stack`이 명령을 `except` 블록 밖에서 돌리고, 시작 실패는 앞 예외가 시작 전에 처리하던 예외와 다를 때만 끊긴 것으로 본다. 3.10 0.37–0.42초, 3.11 0.23–0.28초, 3.12 0.27초, 3.13 0.29초(0.3.1 0.23–0.54초), 출력 바이트 같음. 라이브러리 0.00초. 시작 중 Ctrl+C 테스트는 `except` 블록 안 변형까지 KeyboardInterrupt·한 번 실행 |
| S1: 3.10·3.11 대체가 `f"{name}.pdf"`·`f"turning {x} off"`·`f"{d['f']}"`를 겹친 f-string으로 셈 | 세 파일 모두 스레드 이유(0.3.1 파싱). `ulimit -v 45000` 3.11 proj2 unparsedFiles 2 | 치환 필드를 CPython처럼 훑어 식 안의 f 접두사 문자열만 센다. proj2 0(0.3.1과 같음). 표준 라이브러리+코퍼스 4,605파일(3.10)·3,845파일(3.11): 놓침 0·오탐 0(옛 판정 오탐 21·20). 무작위 f-string 약 24만 5천 개(파서로 유효성 확인, 실제 중첩 약 8만 5천): 놓침 0·오탐 0 |
| S2: 3.11 재귀 한도 40만에서 f-string 있는 평평한 모듈이 중첩 이유 | `band_fs.py` 실패(0.3.1 파싱) | 다시 셀지를 f-string 몫을 뺀 한도와 비교한다. `band_fs.py` 파싱 |
| S2 관련: 한 줄 138만 괄호 평평한 리터럴 | 중첩 이유(0.3.1 파싱) | 고치지 않았다(남긴 것). 문서에 괄호도 사슬 토큰이라고 적었다 |
| N1: CR만 쓰는 파일이 한 논리 줄, 문법 오류 파일의 이유 | 3.10 `cr_only.py` 스레드 이유(0.3.1 파싱). 3.11 `dataclasses.py`(3.14 문법) 스레드 이유 | 토큰화 전에 `\r\n`·`\r`를 `\n`으로 바꾼다. `cr_only.py` 파싱. `dataclasses.py`는 425행에 3.10 문법으로도 유효한 실제 중첩 f-string이 있어 여전히 스레드 이유다(문법 오류는 468행). 토큰으로 나눌 수 없는 소스는 계속 거부한다(남긴 것) |
| N2: 3.11 대체의 `ast2obj` 어림이 파일 전체라 재귀 한도 10,923 이상에서 평범한 모듈 거부 | `inspect.py`·`typing.py` 재귀 한도 11,000·20,000 스레드 이유(0.3.1 파싱) | 대체도 가장 긴 논리 줄로 어림한다. 둘 다 파싱. 남은 문턱(그 줄의 사슬 토큰 2,769개, f-string 없으면 26,769개)을 문서에 적었다 |
| N3(기존): 대체가 주 스레드 8 MiB를 가정 | `ulimit -s 1953`, 3.11 재귀 한도 1만, 2만 5천 항 사슬: 139(0.3.1도 139) | 고치지 않았다. 증거 없는 Windows 수치를 넣지 않고 README·CHANGELOG에 알려진 한계로 적었다(남긴 것) |

검증(`0d15406`, 모든 명령은 worktree를 `PYTHONPATH`로 가리키고 import 경로를 먼저 확인했다): 전체 테스트 3.10.20·3.11.18·
3.12.3·3.13.18·3.14.6과 macOS 페이지 흉내(16 KiB 배수만 받는 `stack_size`) 3.10·3.13에서 모두 1655 통과·4 건너뜀(플랫폼
조건), 3.13 커버리지 93.81%(하한 90%), ruff·format·mypy 통과, CLI 계약 0/2/64, 자기 분석 3.10·3.11·3.13·3.14 모두
194/194 파싱. 스레드가 있을 때 `graph` 출력은 `3d333ff`와 바이트까지 같다(저장소 스냅샷 1,256,833 B, 표준 라이브러리
코퍼스 36–37 MB, 3.10·3.11·3.13·3.14).

### 4차 리뷰 2–4부 반영 (`3b7343e` 이후, `983d836`)

관점은 interrupts·cli·regress-docs-tests이고 검증자가 모두 확인했다(R-N5만 반박돼 그 HANDOFF 행은 그대로 둔다). 각 지적을
고치기 전에 `3b7343e`(3d333ff와 같은 기다림 코드)에서 다시 재현했다. 설계는 coordinator가 정한 대로 비동기 예외 주입을 걷어
내고 협조적 취소와 신호에 안전한 기다림으로 바꿨다.

| 지적 | 재현(`3b7343e`) | 처리와 확인 |
|---|---|---|
| I-B1(차단): 부른 스레드가 `stop()`에서 자기가 쥔 Event 잠금을 기다리며 영원히 멈춤 | `race_generic` 3.10·3.12 1,348·1,601번째, `race_cli` 130·250번째, `race_stress_ki` 3.10–3.13 모두 `done_lock_locked=True`로 멈춤 | `Completion`(C 잠금 시간 제한 획득) 기다림. 새 판: `race_generic` 3.10·3.12 30,000번, `race_cli` 20,000번, `race_stress_ki` 변형 3.10–3.13 20,000번, `race_stress2` 변형 3.13 5,000번 모두 멈춤 0·작업 스레드 예외 0·다른 예외 0. `9234b72`는 `race_generic`·`race_cli` 멈춤 0이지만 `race_generic`에서 신호 예외가 `ParseStackUnavailableError`로 바뀐 것이 3.10 26번·3.12 11번이다(라이브러리에서는 Ctrl+C가 사라지고 그 자리에서 파싱한다). `race_stress*`는 `3d333ff` 내부를 보므로 `9234b72`에는 해당 없고, 0.3.1에는 스레드가 없다 |
| I-S1: 작업이 끝난 뒤 넣은 KeyboardInterrupt가 작업 스레드를 죽이고 20초 기다림 | `race_stress2` 3.13: `thread_excepthook` KeyboardInterrupt, `outcome=[1]` | 주입을 없앴다. 스트레스에서 작업 스레드 예외 0 |
| I-S2: FIFO·`/dev/stdin`의 `--roots-from`이 Ctrl+C 뒤 20초 | `fifo_roots` 3.12 FIFO·`/dev/stdin` 20.0초, 3.13 `/dev/stdin` 20.0초 | 모든 입력을 데몬 스레드에서 열고 읽는다. 새 판 FIFO 0.0초, `/dev/stdin` 0.1초(3.12·3.13). `9234b72`·0.3.1은 주 스레드에서 읽어 0.0초 |
| I-S3: revision 조회의 `subprocess.run`이 나뉘지 않아 20초, git 남김 | `git_hang` 3.13 plain/pid 20.0초 `sleep 60` 남음, trap/pgrp 20.1초 남음 | 두 경로가 같은 나눠 기다리는 실행기, 취소·시간 제한에 kill·거두기(5차 리뷰 뒤 revision 조회는 스레드 없는 `communicate` 조각, 같은 테스트 통과). 새 판 plain/pid·trap/pgrp 모두 0.1초, git 자식 남지 않음. `9234b72` 0.0초지만 `sleep 60` 남음, 0.3.1 0.3초·남지 않음 |
| I-S3·I-S5·R-S1: 나누기·취소 표시·시작 확인·`_write`의 None 검사를 빼도 테스트 통과 | 변이 4개(취소 표시, 1초 확인, `_wait_event` 한 번, `_done` 합류 한 번) 모두 통과 | 새 테스트와 변이 결과는 아래 |
| I-S4(기존): 라이브러리에서 Ctrl+C가 약한 참조 콜백에서 버려짐 | `ann_sigint` 150번: 0.3.1 0·0, 9234b72 0·1, 3b7343e 0·2(3.10·3.12) | 끝난 스레드가 `threading._dangling`에서 빠진다. 새 판 0·0 |
| I-N1: 시작 판정의 암묵적 앞 예외 | `except_start2` 0.01초(`0d15406`에서 이미 고침) | 유지(`start_interruption`) |
| I-N2: 시작과 기다림 사이 예외가 스레드를 감독 없이 남김 | `leak_stack` 3.10·3.12에서 `start()`의 `finally`로 새는 예외, 그리고 멈춤 | 한 `try`가 시작부터 기다림 끝까지 감싼다. 새 판(`leak_stack` 변형, 3.10·3.12 5,000번): 멈춤 0, 새는 KeyError·`ParseStackUnavailableError` 0, 스택 크기 남김 0, 프로세스 정상 종료 |
| 새로 찾음: `Thread.start` 안의 신호 예외가 남긴 표준 라이브러리 Event 잠금 때문에 새 스레드가 멈추고, 데몬이 아니라 종료가 멈춤 | 새 판 스트레스(3.12, 24번 중 2번 종료 멈춤, faulthandler: `_bootstrap_inner` → `_started.set`). `9234b72`도 `leak_stack` 변형 3.10·3.12에서 그렇게 멈춘 비데몬 스레드 4개씩이 종료를 막아 300초에 죽였다 | 라이브러리 스레드를 데몬으로(막힌 인터프리터만 아님). 24번 0 |
| 새로 찾음: 3.14에서 신호 예외가 `with _stack_size_guard.lock` 진입 직후에 떨어져 잠금을 쥔 채 빠져나가 다음 시작이 영원히 멈춤 | 새 판 스트레스 3.14 6,000번 중 727·3,984번째 멈춤(faulthandler: 주 스레드가 `_start`의 그 줄에서 대기). 3.14의 `with`는 `__enter__`를 보통 호출로 불러 그 끝에서 신호 처리기가 돈다 | 잠금을 `RLock`으로 바꾸고 같은 스레드의 다음 시작이 쥔 채 남은 잠금을 풀며, 바꾼 채 남은 스택 크기 설정도 되돌린다. 3.14 8개 시드 0, 3.10–3.13 7번 0. 결정적 테스트(남은 상태를 만들어 다시 시작) |
| 새로 찾음: `Exception`인 신호 예외가 `Thread.start` 안에서 KeyError로 바뀌어 새어 나옴 | `leak_stack` 변형 3.10·3.12: 5,000번 중 49·61번 KeyError(`9234b72` 22·27번, 그리고 Ctrl+C가 `ParseStackUnavailableError`로 바뀌어 라이브러리에서 사라진 것 14·9번) | 끊긴 시작이면 예외 종류와 무관하게 원래 예외를 다시 낸다. 0번. 테스트 |
| CLI-1: 넘긴 예외의 순환 참조가 분석 힙을 붙잡음 | GC를 끈 약한 참조 확인: 라이브러리·명령 스레드·`main` 2 모두 남음 | 꺼내며 비우고, 버려진 스레드의 결과는 그 스레드가 비운다(traceback 항목을 떼는 방법은 `f_back` 때문에 효과가 없어 쓰지 않았다). GC를 끈 약한 참조 테스트(라이브러리·명령 스레드·`main`·읽기 스레드, 늦은 InputError 포함)와 멈춘·끊긴·버려진 작업 테스트. 표준 라이브러리 코퍼스 graph(3.13)에 SIGINT 뒤 종료까지: 8초에 보내면 0.35–0.89초(`3d333ff` 5.48–6.02초), 22초에 보내면 0.62–0.74초(12.60–14.77초) |
| CLI-3(기존): 3.12+ SyntaxWarning이 분석 대상 줄(비밀 값)을 씀 | 3.12: `settings.py:1: SyntaxWarning ... DB_PASSWORD = "hunter2\\Q..."`, `-W error`면 그 파일 unparsed | 고정 파일 이름과 좁은 무시 필터(3.10–3.14 확인). 출력 0줄, `-W error`에서도 결과 같음 |
| CLI-4: 읽기 스레드가 어떤 RuntimeError든 그 자리에서 읽음 | 리뷰어 데모(표준 입력 두 번 읽음) | 같은 판정(`start_interruption`)과 차지 |
| CLI-2·CLI-5(기존): 두 번째 Ctrl+C·SIGTERM이 change-impact 사본을 남김 | 리뷰어 측정(ce8ac66도 같음) | 문서에 알려진 한계로 적었다. 정리 등록은 하지 않았다(남긴 것) |
| R-B1(H1, 차단): 끝을 알리지 못하고 죽은 계산 스레드를 영원히 기다림 | 대역(`_run`이 알리지 않음)에서 8초 넘게 멈춤 | 조각마다 `is_alive`, 미리 만든 알림. 대역(`_run`이 알리지 않음) 테스트가 2로 끝난다(`3b7343e`에서 멈춤). 3.13 `ulimit -v` 115,000–130,000 KiB 72번 모두 2, 140,000–200,000 KiB 18번 모두 0, 멈춤·SIGSEGV 0(`3b7343e` 118,000–121,000 KiB 24번 중 멈춤 4·SIGSEGV 2) |
| R-N1(R1): 시작 판정이 취소보다 먼저 들어옴을 봄 | 코드 읽기 | 차지(`list.append`)로 판정. 멈춤은 취소를 먼저 세운다 |
| R-N2(D1): "최대 20초"가 GIL을 쥔 파싱에는 거짓 | 리뷰어 측정(유예 20·0에서 13.7·16.0초) | README·README.ko·CHANGELOG·docstring을 고쳤다. 순환 GC도 같다(3.13 코퍼스 최대 11.9초) |
| R-N3(D2)·R-N4(D3) | — | 테스트 목록을 고치고 SystemExit 전달 테스트를 되살렸다. 중첩 도우미 docstring, `_ParseThread` 속성 주석 |

새 테스트의 변이 확인(3.12, `tests/test_cancellation.py`·`tests/test_cli_interrupts.py`·해당 `tests/test_source.py`): 19개
모두 죽었다 — 차지 확인 제거, 끊긴 시작을 스레드 이유로, git 한 번에 기다림, git kill 제거, roots 직접 읽기, 확인 자리 제거,
살아 있음 확인 제거, 전달 결과 비우기 제거, 멈춤 결과 비우기 제거, `_write`의 None 검사 제거(R-S1), `_dangling` 빼기 제거,
경고 필터 제거, 실제 파일 이름으로 파싱, 읽기 스레드 시작 판정 제거, 버려진 결과 비우기 제거, 시작 예외 바꾸기, fork 훅 제거,
잠금 풀기 제거(3.12·3.14), 설정 되돌리기 제거. 리뷰의 옛 변이 4개(취소 표시, 1초 확인, `_wait_event` 한 번, `_done` 합류 한
번)는 그 코드가 없어져 해당하지 않는다(같은 성질은 위 변이가 본다).

Ctrl+C 지연(프로세스 그룹 SIGINT를 무작위 시각에, 끝날 때까지의 초): 자기 분석(3.13, 0.4–3초 사이 30번): 새 판 중앙값 0.34·p90
0.42·최대 0.52초, `3d333ff` 0.76·1.08·2.02초. 표준 라이브러리 코퍼스(3–70초 사이): 새 판 30번 중앙값 7.90·p90 10.07·최대
15.20초(32초 이전 0.20–2.22초), `3d333ff` 12번 18.69·20.02·35.06초. 멈춤·치명 오류 0, 모두 SIGINT 종료. 코퍼스 후반의 대부분은
인터프리터 마무리의 가비지 컬렉션이다(단계별 진단 35–65초: 처리기·멈춤·`atexit`까지 0.0–3.9초, 그 뒤 종료까지 7.9–9.8초. 종료
직전 `gc.freeze()`를 부르면 전체 0.16–0.48초. 0.3.1은 같은 구간 17–21초가 모두 마무리다). 처리기가 늦은 3.8초는 GIL을 쥔 순환
GC다. 성능(자식 CPU, 번갈아 실행): `3d333ff` 대비 3.13 자기 분석 graph 10번 중앙값 +3.7%(최소 −0.7%), 표준 라이브러리 코퍼스
graph 3번 +1.7%(최소 −0.4%).

검증(`983d836`, 모든 명령은 worktree를 `PYTHONPATH`로 가리키고 import 경로를 먼저 확인했다): 전체 테스트 3.10.20·3.11.18·
3.12.3·3.13.18·3.14.6과 macOS 페이지 흉내 3.10·3.13에서 모두 1681 passed, 4 skipped, 3.13 커버리지 93.95%(하한 90%),
ruff·format·mypy 통과, CLI 계약 0/2/64, 자기 분석 3.10–3.14 모두 195/195 파싱(`source/cancel.py`가 늘었다), 표준 오류 0바이트.
`graph` 출력은 스레드가 있을 때(3.10·3.13)와 스레드를 만들 수 없을 때(3.11·3.13) 모두 저장소 스냅샷(1,256,833 B)과 표준
라이브러리 코퍼스(36–37 MB, 스택 크기 잠금 수정 직전 트리)에서 `3b7343e`와 바이트까지 같다.

### macOS의 늦은 타이머 신호 (`4942dc2` CI)

macOS 3.10·3.13 잡에서 스트레스 하네스가 타이머를 끈 뒤(`setitimer(…, 0)`) 하네스 코드(3.13은 다음 반복의
`random.uniform`, 3.10은 `try` 뒤의 `state["started"] = None`)에서 SIGALRM 처리기의 `Boom`을 받아 종료 1로 끝났다. 제품
코드 밖이다. 원인: 끄기 직전에 만료된 타이머의 신호를 다른 스레드가 받으면(POSIX는 프로세스로 온 신호를 막지 않은 아무
스레드에나 줄 수 있고, Linux는 주 스레드를 먼저 고른다) C 처리기가 그 스레드에서 늦게 표시를 세우고, 파이썬 처리기는 주
스레드의 다음 확인 자리에서 돈다(파이썬 처리기는 늘 주 스레드에서 돈다, `signal` 문서). Linux에서 주 스레드가 SIGALRM을
막게 해 다른 스레드 전달을 흉내 내면 고치기 전 하네스가 3번 모두 같은 모양(`try` 앞뒤의 `state["started"]` 대입에서
`Boom`)으로 실패했다. 고친 하네스는 처리기가 호출을 감싼 `try` 안(`armed`)에서만 예외를 낸다. 같은 흉내에서 3.13·3.10 각
8번(시드 3·5·7·11·13·17·19·23), 3.12 2번, 정상 전달에서 3.10·3.12·3.13 각 2번, 3.14 11번 모두 `ok True {} {}`였다.

같은 흉내에서 3.14만 6번 중 4번 멈췄다(faulthandler 시간 초과). 멈춘 프로세스를 `sys.remote_exec`로 보면 표준
라이브러리의 `threading._active_limbo_lock`(RLock)을 주 스레드가 쥔 채(count 1) 남았고, 그 뒤 시작한 스레드 수백 개가
`_bootstrap_inner`의 `with _active_limbo_lock:`에서 멈춰 작업에 들어가지 못했다(살아 있으므로 부른 쪽은 계속 기다린다).
pythograph 없이 스레드만 시작하는 스크립트로도 3.14에서 재현했다(20,000번 시작 중 다른 스레드 전달 2번 중 1번·정상 전달
2번 중 2번, 467·9·1,219번째. 같은 스크립트는 3.10·3.12·3.13에서 그보다 먼저 표준 라이브러리의 "release unlocked lock"
RuntimeError로 끝나 잠금이 남는지는 보지 못했다). pythograph 코드는 이 잠금을 직접 쓰지 않으므로 신호 예외가
`Thread.start` 안의 `with` 경계에 떨어진 것으로 보인다(어디서 남았는지는 직접 보지 못했다. `with` 경계의 비동기 예외는
오래된 문제(bpo-29988)이고 3.14 전용 CPython 이슈는 찾지 못했다). 제품 영향: 3.14는 파싱 스레드를 만들지
않고(`largest_parse_stack_bytes` 0), 스레드는 `--roots-from` 읽기(`call_interruptibly`)뿐이며 그 시작이 끊기면 그 예외로
프로세스가 끝난다. 이 스트레스 테스트는 스레드를 강제하므로 macOS 3.14에서 돌리면 멈출 수 있다(CI 행렬의 macOS는
3.10·3.13이다). 아래 "남긴 것"에 적었다.

### 5차 리뷰 반영 (`92225f2` 이후)

`3d333ff..4942dc2`를 두 관점(동시성, CLI·회귀·테스트·문서)으로 다시 리뷰했다. 지적은 모두 재현했고 반박은 없다. 아래 F·T·N은
CLI 관점, C는 동시성 관점이다(동시성 F2는 CLI F1과 같은 결함이라 F1에 합쳤다).

| 지적 | 재현(고치기 전) | 반영과 확인 |
|---|---|---|
| F1(차단): revision 조회가 git 호출마다 읽기 스레드 둘을 시작했다. 스레드를 만들 수 없으면 RuntimeError, 빠듯한 `ulimit -v`에서는 스레드마다 생기는 glibc 아레나로 메모리가 먼저 모자라 git 작업 트리의 graph(`--revision` 없음)가 내부 오류(2)였다. 0.3.1·`3d333ff`는 `subprocess.run`이라 POSIX에서 스레드가 없었다 | 모든 `Thread.start`를 거부하면 `3d333ff` 0, `4942dc2` 2. 자기 분석 3.10 `ulimit -v` 200,000·260,000에서 `3d333ff` 0·0, `4942dc2` 2·2 | `_run_git_process`가 POSIX에서 `Popen.communicate`를 0.1초 조각으로 나눠 부르고 조각마다 취소 표시를 본다(스레드 없음. 시간 초과 뒤 다시 불러도 읽은 출력을 잃지 않는다는 것은 `subprocess` 문서의 보장이다). 같은 재현이 0(revision 기록), 3.13 자기 분석 `ulimit -v` 160,000·200,000·210,000·230,000·260,000 각 3번 모두 0(`3d333ff`와 같다), 3.10 200,000·260,000 각 2번 0. 새 테스트 `test_revision_lookup_starts_no_threads`·`test_refused_threads_still_record_the_git_revision`은 `92225f2` 코드에서 실패한다. 기존 취소·시간 제한 테스트(`[revision]`) 통과 |
| F2: `call_interruptibly`가 데몬 스레드를 막은 인터프리터에서도 데몬 스레드를 만들었다(`3d333ff`는 경로를 그 자리에서 읽었다) | 3.14 `concurrent.interpreters`의 `reach --roots-from`: `3d333ff` 64(노드가 아닌 뿌리 경고, 출력 839 B), `4942dc2` 2 | 데몬 스레드를 허락하지 않으면 0.3.1처럼 그 자리에서 부른다(`daemon_threads_allowed`를 `source.cancel`로 옮겨 `syntax`와 함께 쓴다). 같은 재현이 `3d333ff`와 같은 64·839 B. 새 테스트 `test_interruptible_calls_run_inline_where_daemon_threads_are_refused`는 `92225f2` 코드에서 실패한다 |
| T1: 파일 하나를 파싱하기 전의 확인 자리(`parse_guarded`)를 빼도, 디렉터리 자리를 함께 빼도 모든 테스트가 통과했다(작은 파일만 쓰는 테스트는 뒤 단계의 자리가 대신 멈춘다). 리뷰어 측정: 표준 라이브러리 코퍼스에서 3초에 보낸 Ctrl+C가 0.18초 → 30.89초 | 두 변이 | `test_parsing_a_file_is_a_cancellation_checkpoint`·`test_listing_a_directory_is_a_cancellation_checkpoint`가 각 변이에서 실패한다 |
| N1: 새 중첩 도우미 7개에 문서 주석이 없었다 | AST 검사 | 붙였다. 같은 검사로 찾은 기존 `test_source.py`의 5개에도 붙였다 |
| N2: pythograph를 처음 import한 곳이 `warnings.catch_warnings()` 안이면(pytest의 수집·테스트) 경고 필터가 그 블록과 함께 사라진다 | 3.12: 필터 없음, 경고는 `<pythograph-source>:1: SyntaxWarning …`으로 소스 줄 없이 나온다(비밀 값은 나오지 않는다) | README 두 판에 적었다. 코드는 그대로 둔다(라이브러리 경로에서 전역 경고 상태를 다시 바꾸지 않는다) |
| N3: `_PROMPT_SECONDS` 주석이 실제 쓰임(멈춤 방지 합류 상한)과 달랐다 | — | 주석을 고쳤다. 1초 미만 확인은 그대로 둔다(CI에서 실패한 적 없다) |
| C-F1: 멈출 때 `is_alive`를 믿었다. 3.10–3.12의 `is_alive`는 신호 예외가 그 안에 떨어지면 표준 라이브러리의 bpo-45274 처리가 아직 도는 작업 스레드의 잠금을 풀고 끝난 것으로 표시해, 첫 Ctrl+C에도 정리를 기다리지 않고 나갈 수 있었다(약 5만 번에 한 번) | 리뷰어 재현: 3.12에서 그 자리에 떨어진 Ctrl+C 뒤 0.1초에 나가고 `pythograph-change-*` 사본이 남았다(3.10도 같다) | `stop`은 끝 알림과 20초 유예로만 기다린다(끝을 알리지 못하고 죽은 스레드는 유예까지 기다린다). `test_stopping_waits_for_cleanup_even_if_the_thread_looks_finished`가 옛 `stop`에서 실패한다 |
| C-F3: 입력 읽기 스레드와 git 배수·쓰기 스레드가 `threading._dangling`에서 빠지지 않아, 그 약한 참조 콜백(부른 스레드에서 돈다)에 닿은 Ctrl+C가 "Exception ignored"로 사라질 수 있었다(4차 리뷰 I-S4와 같은 종류) | 리뷰어 측정: 입력 읽기 4,000번 중 10–17번(3.10–3.13), 3.14 graph에서 재현 | `forget_finished_thread`를 `source.cancel`로 옮겨 세 스레드도 끝날 때 부른다. `test_reader_threads_leave_no_weakref_callback_for_the_caller`가 셋 중 어느 호출을 빼도 실패한다. 시작하지 못한 스레드 객체의 콜백(파싱 4,000번 중 1–2번)은 남는다 |
| C-F4: change-impact의 캡처와 비교 사본 쓰기에 확인 자리가 없어 큰 저장소에서 Ctrl+C가 늦었다(`3d333ff`는 비동기 예외라 바로 멈췄다) | 리뷰어 저장소(19,897 파일) 3.13에서 3·6초 Ctrl+C가 12.06·8.10초 뒤 종료(리뷰어 측정 14.8–17.3초, CPU 절반이면 20초 유예까지), 확인 자리 사이 최대 13.55초 | 파일 하나를 캡처·쓸 때마다 확인한다. 같은 측정이 3·6·10초 모두 0.03–0.06초(3.10 0.03초), 사본 남지 않음, 최대 간격 0.31초. `test_change_capture_and_its_copy_are_cancellation_checkpoints`가 두 자리 중 어느 하나를 빼도 실패한다 |
| C-N1: 스택 크기 잠금이 끊긴 채 남는 일은 3.14만이 아니다 | 리뷰어 재현 3.10·3.12·3.13 | 아래 "남긴 것"의 문구를 고쳤다 |
| C-N2: `threading.stack_size()`는 인자 없이도 설정을 0으로 바꾼다. 이전 값을 읽은 직후 신호 예외가 나면 호스트의 스택 크기가 0으로 남는다(`3d333ff`부터, 라이브러리 호출만) | 리뷰어 재현 3.12·3.13(32 MiB → 0) | 파이썬 코드만으로 바꾸기와 기록을 한 번에 할 수 없어 "남긴 것"에 적었다 |
| C-N3: `call_interruptibly`가 그만둘 때 작업을 차지하지 않아, 시작이 늦은 읽기 스레드가 부른 쪽이 나간 뒤에 함수를 부를 수 있었다(입력 읽기 4,000번 중 350–440번, CLI에는 해가 없다) | 리뷰어 측정 | 그만둘 때 `"caller"`를 덧붙여 아직 시작하지 않은 스레드는 함수를 부르지 않는다 |

동시성 관점이 확인한 것: 작업이 두 번 돈 경우·KeyboardInterrupt가 다른 예외로 바뀐 경우·멈춤 0(4,000번씩, 3.10–3.14),
`Completion`의 신호 안전성, git 자식 정리(SIGINT를 무시하는 가짜 git도 0.06초에 죽이고 거둔다), `--roots-from -`의 0.06–0.11초
Ctrl+C, 분석 코드에 확인 자리의 KeyboardInterrupt를 삼키는 `except BaseException`이 없음. CLI 관점이 확인한 것: CLI 계약,
ruff·format·mypy, 3.10·3.13의 graph·routes·schema 출력과 표준 라이브러리 코퍼스 graph가 `3d333ff`와 바이트까지 같음,
`--roots-from` 입력 12가지와 git 오류의 종료 코드·출력이 `3d333ff`와 같음, 경고 필터가 좁고 하나만 걸림, 코퍼스 Ctrl+C
0.15–0.80초(`3d333ff` 2.42–11.24초), README 두 판이 같은 내용.

검증(이 커밋, worktree를 `PYTHONPATH`로 가리켰다): 전체 테스트 3.10.20·3.11.18·3.12.3·3.13.18·3.14.6 모두 1689 passed,
4 skipped, 3.13 커버리지 93.93%(하한 90%), ruff·format·mypy 통과, CLI 계약 0/2/64, 자기 분석 3.10·3.13·3.14 `unparsedFiles` 0·
표준 오류 0바이트(3.14의 표준 오류는 상대 경로로 부른 가상 환경의 `sys.prefix` 경고뿐이다).

### 6차 리뷰 반영 (`02ff104` 이후)

`92225f2..02ff104`만 다시 리뷰했다(차단 0). 지적은 모두 재현했다.

| 지적 | 재현(고치기 전) | 반영과 확인 |
|---|---|---|
| F1(`02ff104`가 만든 회귀): `stop`이 `is_alive`를 보지 않게 되자, 작업이 예외로 끝났는데 작업 스레드가 끝을 알리지 못하고 죽으면(메모리가 모자란 `finally`) Ctrl+C가 없어도 `run`의 `stop`이 20초 유예를 다 기다렸다 | 리뷰어 `stop_dead2.py`(끝 알림이 MemoryError): `92225f2` 0.20초, `02ff104` 라이브러리·CLI 모두 20.10초 | `_wait`가 끊기지 않고 합류를 마치면 `_joined`를 세우고 `stop`은 그때 기다리지 않는다. `is_alive`를 믿을 수 있는 3.13부터는 기다리는 동안에도 본다(`_IS_ALIVE_SIGNAL_SAFE`). 같은 재현이 3.10·3.13 모두 0.10초. Ctrl+C 뒤 죽는 경우(`stop_dead.py`)는 3.13 0.40초, 3.10–3.12는 20.30초(bpo-45274 때문에 `is_alive`를 믿지 않는 대가, 아래 "남긴 것"). 새 테스트 `test_a_worker_that_dies_without_signalling_relays_its_error_promptly`는 `_joined` 확인을 빼면 3.10·3.13에서 실패한다 |
| N1: `communicate`를 0.1초 조각으로 다시 부르면 표준 라이브러리가 시간 초과마다 그때까지 읽은 출력을 모두 이어 붙인다(`exc.output`) | 리뷰어 측정 3.12: 3초에 걸친 200 MB 출력의 부모 CPU 0.55초 → 2.70초, 50 MB 0.14초 → 0.57초. 최대 RSS는 같다 | revision 조회의 출력(`rev-parse`·`status`)은 작아 그대로 두고 "남긴 것"에 적었다 |
| N2: 그만둘 때 작업 차지(C-N3)와 파이프 닫기에 회귀 테스트가 없었다 | 각 줄을 뺀 변이가 모든 테스트를 통과 | `test_an_abandoned_read_never_starts_after_the_caller_left`와 `test_git_waits_stop_on_cancel_and_reap_the_child[revision]`의 파이프 닫힘 확인이 각 변이에서 실패한다 |
| N3(Windows, 확인하지 못함): Windows의 `communicate`는 읽기 스레드로 읽고 그 스레드가 버퍼 잠금을 쥔 채 읽으므로, 죽인 자식의 손자가 파이프를 쥐고 있으면 부른 쪽의 `close`가 EOF까지 막힌다 | 리뷰어가 같은 구조를 Linux에서 재현(`close`가 2.00초 막힘) | Windows에서는 파이프를 닫지 않는다(읽기 스레드가 끝나면 파일 객체가 정리되며 닫힌다). Windows에서 실행해 보지는 못했다 |
| N4(기존, `0.3.1`부터): change 캡처의 배수 스레드를 만들 수 없으면(3.14 격리 하위 인터프리터) 감독하는 `try` 앞에서 실패해 `git` 자식과 파이프가 남았다 | 리뷰어 `subinterp_change.py`: 종료 2, 자식 `poll()` None | 스레드를 `try` 안에서 만든다. 실패는 전처럼 나가고(종료 2) 자식은 죽여 거둔다. `test_a_refused_drain_thread_still_reaps_the_git_child`가 `02ff104`에서 실패한다 |

리뷰어가 확인한 것: 스레드 없는 revision 조회(스레드 거부·`ulimit -v 60000`·실제 3.14 하위 인터프리터에서 `3d333ff` 2 → 0),
`communicate` 조각 읽기(3 MB 교차 출력 바이트 일치, 파이프를 닫고 남는 자식, 손자가 파이프를 쥔 경우 0.30초 취소, SIGINT를
무시하는 git도 0.30초에 죽이고 거둠, `-X dev`에서 ResourceWarning 없음), 확인 자리가 정리 안쪽에 있고 KeyboardInterrupt를
다른 오류로 바꾸지 않음, 새 테스트가 `92225f2`에서 실패, CPU 부하 4개 아래 10번 반복 0 실패, 3.10 전체 1689 passed.

검증(이 커밋): 전체 테스트 3.10.20·3.11.18·3.12.3·3.13.18·3.14.6 모두 1692 passed, 4 skipped(3.12.3은 기존
`test_ast2obj_stack_follows_the_recursion_limit` 한 테스트가 170초라 전체 약 5분이다. `3d333ff`도 168초), ruff·format·mypy 통과,
CLI 계약 0/2/64, 자기 분석 `unparsedFiles` 0.

### 남긴 것 (이유)

| 항목 | 이유 |
|---|---|
| change-impact의 Git 작업 트리 변환 | `core.autocrlf=true`·`ident`·smudge filter·`working-tree-encoding`에서 `--head` 없이 분석하면 손대지 않은 파일이 `modified`다(과다 선택, 누락은 아니다. seed가 많으면 순회 잘림으로 끝날 수 있다). 바이트 신원 설계를 바꾸거나 변환 조건을 감지해 한계로 세야 해 설계가 필요하다. 지금은 `docs/CHANGE-IMPACT.md`에만 적었다(계수하지 않음). |
| Windows `project` 정규화 | bridge-facts v1은 POSIX 경로를 가정하고 Windows 정규화는 isthmus와 별도 합의 사항이다. pythograph는 realpath를 슬래시로 쓴 값(`C:/…`)을 낸다(README에 적음). |
| 릴리스 워크플로의 Windows 검증 | 요청 범위가 CI다. CI 결과가 안정적이면 `release.yml` verify 매트릭스에 같은 잡을 더할지 정한다. |
| CLI 명령 스레드의 `RLIMIT_AS` 비용 | 명령 스레드 스택(3.10 65 MiB)과 glibc 아레나로 빠듯한 `ulimit -v`에서 0.3.1보다 먼저 MemoryError(2)가 난다(3.13 자기 분석 약 123 MB → 134 MB). 3.10은 프로젝트의 가장 긴 사슬로 스레드 크기를 잡으면 줄일 수 있다(3차 리뷰 F3 제안). 해결하지 않았다. |
| Windows Ctrl+C 대기 확인 | 주 스레드의 0.1초 대기가 Windows에서 Ctrl+C를 받는지 테스트하지 못했다. `CREATE_NEW_PROCESS_GROUP`과 `CTRL_C_EVENT`로 Windows 잡에 더할 수 있다. |
| 라이브러리 호출의 스레드 오감 비용 | CLI는 명령 스레드 하나라 없다. 라이브러리로 부르면 128자를 넘는 소스마다 약 0.4–1.2 ms(CPU)가 든다(위 "성능"). 호출자가 큰 스택 스레드를 쓰면 없앨 수 있도록 `run_on_parse_stack`을 공개 API로 문서화할지 정한다. |
| 스레드 없는 대체의 Windows 주 스레드(4차 리뷰 N3) | 대체 판정은 주 스레드 8 MiB를 가정한다. Windows `python.exe` 주 스레드(2,000,000 B)나 `ulimit -s`를 줄인 POSIX에서는 규칙 안의 소스(재귀 한도 1만인 3.11의 2만 5천 항 사슬, `ulimit -s 1953`으로 흉내 내 139)가 0.3.1처럼 프로세스를 죽인다. POSIX는 `RLIMIT_STACK`으로 실제 크기를 볼 수 있지만 Windows 예산은 실측 없이 정하지 않는다. 문서에 적었다. |
| 3.11 한 줄 괄호 리터럴(4차 리뷰 S2 관련) | 재귀 한도 40만에서 한 줄에 괄호 138만 개인 평평한 리터럴(4 MB)은 괄호를 사슬 토큰으로 세어 255 MiB를 넘어 중첩 이유다(0.3.1은 파싱). 호출·첨자 뒤의 괄호만 세면 고칠 수 있지만 3.10 사슬 상한과 셈법이 갈라진다. 문서에 괄호도 센다고 적었다. |
| 얕은 겹친 f-string(4차 리뷰 N1 관련) | 스레드를 만들 수 없을 때 3.10·3.11은 깊이와 무관하게 겹친 f-string이 있는 소스를 스레드 이유로 센다(표준 라이브러리 `dataclasses.py` 425행 같은 얕은 것도). 겹친 파서의 실제 깊이를 길이로 묶는 규칙은 실측이 필요하다. 토큰으로 나눌 수 없는 소스(대개 문법 오류)도 순수 파이썬 토크나이저와 C 토크나이저가 같은 곳에서 멈춘다고 증명하지 않아 스레드 이유다. |
| change-impact 사본(4차 리뷰 CLI-2·CLI-5) | 두 번째 Ctrl+C나 SIGTERM은 계산 스레드가 `TemporaryDirectory`를 지우기 전에 프로세스를 끝내 `pythograph-change-*` 사본을 남길 수 있다(0.3.1·ce8ac66도 같다). 사본 디렉터리를 등록해 주 스레드가 나가는 길에 지우거나 SIGTERM을 Ctrl+C와 같은 멈춤 경로로 잇는 방법이 있다. 이번에는 문서에 알려진 한계로만 적었다. |
| GIL을 쥔 C 호출의 Ctrl+C 지연 | 큰 파일의 `ast.parse`(4 MiB 약 12초)와 순환 GC(3.13 표준 라이브러리 코퍼스에서 한 번 최대 11.9초, 전체 107초 중 36초)가 끝날 때까지 주 스레드도 신호 처리기를 돌리지 못한다. GC는 파싱이 끝난 뒤 `gc.freeze()`나 문턱 조정으로 줄일 수 있어 보이지만 측정·검토가 필요하다. |
| Ctrl+C 뒤 종료 때의 가비지 컬렉션 | 큰 프로젝트에서 계산 후반에 멈추면 인터프리터 마무리의 가비지 컬렉션이 분석이 남긴 객체를 훑어 종료가 늦다(3.13 표준 라이브러리 코퍼스 35초 이후 `atexit` 뒤 8–10초, 0.3.1은 같은 구간 17–21초, 정상 종료는 0.13초). 진단 실험에서 종료 직전 `gc.freeze()`가 이를 0.16–0.48초로 줄였지만 `__del__`이 있는 객체를 정리하지 않게 되므로 검토가 필요해 넣지 않았다. |
| 끊긴 스택 크기 잠금 | 주 스레드가 잠금을 얻은 직후 신호 예외로 빠져나가면 같은 스레드의 다음 시작이 풀지만, 그동안 다른 스레드의 라이브러리 파싱은 기다린다. 잠금을 얻는 `_StackSizeGuard.enter`가 파이썬 메서드라 3.10–3.13에서도 난다(5차 리뷰 N1: 3.10·3.12·3.13에서 다른 스레드의 파싱이 5초 안에 끝나지 않다가 주 스레드가 다시 파싱하자 끝났다. `3d333ff`의 `with`는 3.12·3.13 3,000번 중 0번). |
| 호스트의 스레드 스택 크기(5차 리뷰 N2, `3d333ff`부터) | `threading.stack_size()`는 인자 없이 불러도 설정을 0으로 바꾸고 이전 값을 돌려준다. 이전 값을 읽은 직후 `dirty` 표시 전에 신호 예외가 나면 호스트가 정한 크기(예: 32 MiB)가 0으로 남는다(라이브러리 호출만). `stack_size(새 크기)`로 한 번에 바꾸면 창이 줄지만 그 사이에 끊기면 우리 크기가 호스트 설정으로 남아 더 나쁘다. 파이썬 코드만으로는 바꾸기와 기록을 한 번에 할 수 없어 그대로 둔다. |
| 라이브러리 호출의 스레드 오감 | 긴 소스마다 스레드 하나를 만들고 버린다(파일당 약 +0.85 ms). 프로세스마다 오래 사는 작업 스레드 하나로 바꾸면 스레드 객체 오감과 비용이 모두 사라진다(coordinator 제안, 이번에는 하지 않음). |
| `Thread.start` 안의 신호 예외(표준 라이브러리) | 시작 도중 신호 처리기의 예외가 표준 라이브러리 코드에 떨어지면 새 스레드가 `_started.set()`에서 영원히 멈추거나(데몬이라 종료는 막지 않는다) `threading._limbo`에 실제 스레드 없는 항목이 남는다. 신호를 마이크로초 창에 겨눈 스트레스(`leak_stack` 변형, 스위치 간격 1e-6, 5,000번)에서 3.10은 멈춘 스레드 7개·실제 스레드 없는 항목 24개, 3.12는 3개·16개였다(그래도 부른 쪽의 호출은 모두 결과나 그 신호 예외로 끝났다). 데몬 스레드를 막은 3.12 이상 격리 하위 인터프리터에서는 라이브러리 스레드가 데몬이 아니어서 멈춘 스레드가 그 인터프리터의 종료를 막을 수 있다. 오래 사는 작업 스레드 하나로 바꾸면 이 창도 사라진다. |
| 3.14의 `threading._active_limbo_lock`(표준 라이브러리) | 3.14에서 주 스레드의 `Thread.start` 도중 신호 처리기의 예외가 나면 이 잠금이 주 스레드에 남아 그 뒤의 모든 새 스레드가 시작하자마자 멈춘다(pythograph 없이 재현, 위 "macOS의 늦은 타이머 신호"). 3.14의 제품 경로는 파싱 스레드를 쓰지 않고 `--roots-from` 읽기의 시작이 끊기면 프로세스가 끝나므로 CLI에는 영향이 없다. 라이브러리 호출자가 같은 프로세스에서 계속 스레드를 만들면 영향을 받는다(pythograph 밖의 문제). 스레드를 강제하는 스트레스 테스트는 macOS 3.14에서 멈출 수 있다(CI 행렬 밖). CPython에 보고할지 정한다. |
| change 캡처의 읽기 스레드 | change-impact의 git 캡처(출력 상한, 표준 입력)는 0.3.1부터 읽기·쓰기 스레드로 배수한다. 스레드를 만들 수 없으면 그 명령은 0.3.1처럼 내부 오류(2)다. 선택기 하나로 읽고 쓰면 스레드 없이 할 수 있지만 Windows는 파이프에 선택기를 쓸 수 없어 두 경로가 된다. |
| 3.12까지 Ctrl+C 뒤 알림 없이 죽은 작업 스레드 | Ctrl+C로 기다림이 끊긴 뒤 작업 스레드가 끝을 알리지 못하고 죽으면(메모리가 모자란 `finally`) 3.10–3.12는 20초 유예를 다 기다린다(3.13부터 0.40초). 그 버전의 `is_alive`는 신호 예외가 그 안에 떨어지면 아직 도는 스레드를 끝난 것으로 표시해(bpo-45274) 정리 전에 나가게 하므로 믿지 않는다(5차 리뷰 C-F1). `threading._active` 소속으로 대신 볼 수 있지만 비공개 속성이고 시작 직후 잠깐 빠져 있어 하지 않았다. |
| revision 조회의 큰 출력 | 스레드 없는 `communicate` 조각 읽기는 시간 초과마다 읽은 출력을 다시 이어 붙여, 수십 MB가 넘는 출력이면 부모 CPU가 늘어난다(6차 리뷰 N1, 3.12에서 200 MB 0.55초 → 2.70초). revision 조회의 출력은 작다. 선택기로 직접 읽으면 없앨 수 있지만 Windows는 파이프에 선택기를 쓸 수 없어 두 경로가 되고 취소 테스트를 다시 짜야 해 3차 개선에서도 뺐다. |
| Flask 뷰 옵션 속성 판정의 남은 모양(델타 리뷰 반영) | 이름 기준이다. 다른 이름으로 단 속성(`f = view; f.methods = …`)·반복 변수·장식자가 아닌 함수의 매개변수·옵션을 쓴 함수의 `wraps`는 원래 뷰에 이르지 못해 GET 사실을 두고 스코프 없는 한계로만 센다(모두 `ANY`로 내리면 정밀도를 지나치게 잃는다). 프로젝트 밖 장식자는 옵션을 달지 않는다고 본다. 이름이 같은 다른 함수의 쓰기도 그 이름의 뷰를 `ANY`로 만들고, 쓰는 순서는 따지지 않는다(넓게 잡는 쪽). |
| Flask 프레임워크 객체의 남은 이중 계수(델타 리뷰 반영) | `h.web = bottle.Bottle()` 뒤 `h.web.route`, `bottle.default_app().route`는 수신자를 프레임워크 객체로 증명하지 못해 모델링하지 않은 등록으로도 센다(프레임워크 import 한계와 이중). |
| Flask 조건부 등록(결정 필요) | `docs/HTTP-ROUTES.md` 결정은 "조건부 등록은 decl이 아니라 스코프 있는 한계"인데 Flask 걷개는 `if`·`try` 블록 안 `@app.route`를 평범한 decl로 낸다(`if DEBUG:` 아래 `/debug`, 0.3.1부터). Django는 결정대로다. Flask도 결정대로 바꾸면 흔한 `if app.config[...]:` 등록이 사실에서 빠지므로 사용자 결정으로 남긴다. |
| Flask `url_map.add(Rule(...))`(4차 개선) | Werkzeug `Rule`을 `app.url_map.add`로 직접 더한 규칙은 한계 없이 사라진다. 드물고 새 한계 문장이 필요해 남겼다. 같은 행에 있던 `MethodView` 상속 `methods` 누락은 5차 개선에서 고쳤다. |
| Flask 클래스 뷰 methods의 남은 모양(5차 개선, 리뷰 반영 뒤) | 같은 모듈에서 다시 묶인 기반 클래스 이름(`class B`를 두 번 정의)은 마지막 정의로 푼다(0.3.1부터, 하위 클래스를 만들 때의 `B`가 아닐 수 있어 거짓 사실이 남는다 — 이번 수정은 맞는 method를 더했을 뿐 고치지 않았다. 이름 해석의 문제라 같은 `analyze_class`를 쓰는 Django·DRF에도 닿을 수 있다). 훅이 프로젝트 함수에 클래스를 넘겨 그 함수가 `methods`를 쓰는 경우(`_fix(cls)`)와 `decorators` 클래스 속성의 장식자가 옵션 속성을 다는 경우는 클래스 뷰 판정이 보지 않고 "묶지 못한 옵션 속성 쓰기" 한계만 센다(그 함수를 다른 곳에서 `@` 장식자로 쓰면 세지 않는다). 받은 클래스를 돌려주는 장식자가 클래스를 프로젝트 함수에 넘겨 쓰는 경우(`_set(cls)`)도 같다. 상속 깊이 32를 넘는 사슬은 아는 method + 한계다. 본문 밖 쓰기·장식자·메타클래스·블록 안 묶음·훅은 순서·조건을 따지지 않아 원래 맞던 사실도 `ANY`가 될 수 있다(넓게 잡는 쪽). |
| 클래스 속성의 남은 모양(6차 개선, 리뷰 반영 뒤) | `http_method_names`·DRF lookup은 클래스 본문과 C3 사슬만 읽는다. 본문 밖 쓰기(`V.http_method_names = …`), 프로젝트 클래스 장식자(다른 클래스를 돌려주는 것 포함)·기반 `__init_subclass__`·메타클래스가 쓰는 값, 생성 메서드가 쓰는 `self.http_method_names`는 보지 않는다(리뷰 N2 `e02`·`e03`·`e12`, 0.3.1부터 거짓 method). 장식자·훅은 변환기 `regex`처럼 `instance_may_set`으로 모르게 할 수 있지만 Django 클래스 뷰에 흔한 프로젝트 밖 장식자(`method_decorator`)를 믿는 규칙과 함께 정해야 하고, 본문 밖 쓰기는 흔한 `setattr(self, k, v)`를 대상에 묶는 설계가 필요하다. 블록 안에서 정의한 핸들러(`if FLAG: def post`)도 Django 핸들러 집합에 들어가지 않는다(2026-12-28 리뷰 반영 뒤 `route-coverage:`로 남긴다). 어느 클래스도 `http_method_names`를 묶지 않았는데 사슬에 해석하지 못한 기반이나 표에 없는 외부 기반이 있으면 Django 기본값으로 핸들러를 모두 내고 "method를 확정하지 못한 뷰" 한계로 센다(재확인 N-a, 리뷰어 퍼저의 "default-used"). 그 기반이 값을 정할 수 있으므로 모름(`ANY`)이 더 맞지만 서드파티 믹스인을 쓰는 클래스 뷰 다수가 `ANY`가 되어 정밀도와 함께 정할 정책이다. 프로젝트 밖 기반의 `regex`(Werkzeug `BaseConverter.regex = "[^/]+"` 등)는 읽지 않아 `regex`를 정의하지 않은 변환기는 dynamic이다. Flask `methods`(`view_methods`)는 5차 개선의 순서를 보지 않는 묶음 판정 그대로다(사슬은 C3). |
| `/`를 담은 변환기 정규식·항목(6차 개선) | `part_isolating`이 아니고 정규식에 `/`가 있는 변환기(`[a-z]+/[a-z]+`, Django 변환기 포함)는 정해진 세그먼트 수만 받지만 `{**}`로 낸다(넓게 잡는 쪽, 0.3.1부터). 정규식의 세그먼트 수를 세어 템플릿으로 펼치면 고칠 수 있다. Flask `any("a/b", c)`처럼 `/`를 담은 항목은 `AnyConverter`가 `part_isolating`이라 세그먼트 하나에 맞추므로 맞지 않는데(Flask 3.1.3 `/x/a/b` 404) `/x/a/b`를 사실로 낸다(거짓 사실, 0.3.1부터). `final`이 아닌 세그먼트의 `/` 담은 항목을 빼고 한계로 세면 고칠 수 있다. |

## 다음 할 일

1. PR #37(6차 개선)에 재확인 반영 커밋을 올리고 CI·리뷰를 확인한 뒤 머지한다.
2. 행렬로 바뀐 잡 이름(`verify-windows (3.10)`·`verify-windows (3.13)`)을 필수 체크로 둘지 정한다(PR #33에서 넘어온 일).
3. 0.3.2 또는 0.4.0 릴리스. change-impact `input.files`의 의미가 바뀌었고 표준 출력이 항상 UTF-8·LF가 됐으므로 버전 판단에
   반영하고 RELEASING 절차를 따른다.
4. isthmus에 게시본 검증과 `compatibility.json` 핀 갱신을 요청한다.
5. 위 제외·남긴 항목 중 사용자가 고른 것.

## 주의

- **리뷰 방식**: AGENTS가 요구하는 GLM 리뷰(`packet-ask`)는 PR #31 작업 환경에 없어 실행하지 못했다. 대신 독립 Claude 리뷰를
  받았고, 지적을 코드·fixture로 확인한 뒤 반영했다. PR #31은 GLM 리뷰 없이 머지됐다. Windows CI 브랜치 작업 환경에도
  `packet-ask`가 없어 GLM 리뷰를 받지 못했다. 쓸 수 있으면 원래 절차로 돌아간다.
- **Windows 테스트 입력**: `make_project`는 텍스트 모드로 써서 Windows에서 CRLF 파일을 만든다(일부러 둔다). 바이트 수를
  기대하는 테스트는 파일 크기를 쓰고, 길이 임계를 검사하는 테스트는 `write_bytes`로 쓴다(`ce8ac66`의 Windows 실패). Git
  저장소를 만드는 테스트가 커밋과 작업 트리 바이트를 비교하면 `core.autocrlf=false`를 저장소 설정으로 고정한다.
- **발행된 CHANGELOG 절은 고치지 않는다.** PR #31 작업 중 0.3.1 절의 첫 줄을 번역해 다시 쓴 적이 있어 원문으로 되돌렸다.
- **로컬 git 버전**: `change-impact`는 git 2.45 이상의 `--no-lazy-fetch`를 쓴다. 낮은 git에서는 partial clone 관련 경로가
  거부로 끝난다.
- **pytest 요약 줄**: 저장소 설정에 `-q`가 있어, `-q`를 또 주면 통과 개수 요약이 사라진다. 개수를 볼 때는 `-q` 없이 돌린다.
- **자기 분석**: `routes --role server --project .`는 Django·Flask fixture가 함께 있어 `--framework` 없이 exit 64로 끝난다.
  예상된 사용법 오류다.
