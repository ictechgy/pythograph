# Changelog

이 프로젝트의 주요 변경 사항을 기록한다.

## [Unreleased]

## [0.6.0] - 2027-01-02

### Added

- `pythograph mcp`: zero-dependency MCP stdio server conforming to the 9-tool v1 standard (`summary`, `query`, `impact`, `change_impact`, `routes`, `schema` with 4-version negotiation and dual `structuredContent` output).

## [0.5.0] - 2027-01-01

### Added

- `reach`·`impact`: 심볼마다 한 줄(최대 20줄)로 줄여 쓰는 `--format agent`를 더한다. 기본값 `--format json`의 출력은 그대로다.

## [0.4.1] - 2026-12-30

### Fixed

- schema(SQL): 플레이스홀더가 붙은 이름(`f"… FROM orders_{year}"`, `sales.{table}`, `"orders_{year}"`)의 앞부분을 정적 테이블로
  내지 않고 dynamic 사실로 낸다.
- schema(SQLAlchemy): 대상 인자가 없는 `posts: Mapped[list["Post"]] = relationship()`의 대상을 주석에서 읽는다. 대상을 풀지
  못한 관계를 쓰면 조용히 버리지 않고 dynamic 사실과 한계를 남기며, 물려받은 관계도 부모의 대상을 쓴다.
- routes(Django·DRF): `dispatch`에 단 `method_decorator(require_POST)`(클래스 장식자의 `name="dispatch"` 포함)가 405로 막는
  동사를 내지 않는다. 모듈 변수에 담은 동사 제한 장식자(`only = require_http_methods(["POST"])`)를 따라가 읽고, 풀지 못하면
  `ANY`와 `route-coverage:`를 낸다. 클래스 본문 블록 안에서 정의한 핸들러는 `route-coverage:`로 남긴다.
- schema(SQL): `DELETE`·`MERGE`의 `USING`, 괄호 조인의 첫 테이블, 조인 조건 뒤 쉼표의 테이블, `STRAIGHT_JOIN`, `COPY`의 대상을
  dynamic 사실로 센다. `COPY … FROM STDIN`의 `STDIN`과 달러 인용 문자열 안의 이름은 더는 테이블로 내지 않는다. 이 자리의
  테이블 이름을 사실로 내는 일은 계열 공유 벡터(isthmus)를 함께 바꿔야 해서 미뤘다.
- graph: 클래스 본문이 정의 뒤에 다시 묶거나 지운 메서드(`m = staticmethod(other)`, `del m`)로 `direct` 간선을 내지 않고
  `dynamic-attribute`로 센다. `m = decorator(m)`은 그대로 정의에 잇는다.
- 0.4.0에서 생긴 이차 시간을 없앴다. 한 함수의 문장 수(schema)와 Flask URL 맵 설정 쓰기 수(routes)에 선형에 가깝게 든다.
- graph: 본문이 다시 묶은 뷰 핸들러(`get = actual`)의 정점과 `dispatch` 간선을 지켜, `routes` 문서를 넘긴 `reach`·`impact`가
  `root-not-found:`와 64로 끝나지 않는다. 옛 정의로 잇지 않고 `dynamic-attribute`로 세며, 다시 묶은 프레임워크 훅과 물려받은
  본문의 `self.X()`도 센다.
- routes(Django): 재정의한 `dispatch`가 일부 요청만 부모로 보내면 부모에 단 동사 제한으로 유효한 동사를 빼지 않고 아는 동사와
  `route-coverage:`를 낸다. `dispatch`에 단 장식자는 클래스 본문이 묶은 이름을 같은 이름의 모듈 변수보다 먼저 읽는다.
  HEAD만 허용하는 바깥 제한(`require_http_methods(["HEAD"])(V.as_view())`)의 경로가 사라지지 않는다.
- routes(Django): `method_decorator`에 넘긴 장식자 목록을 목록마다 한 번만 접어, 겹친 목록의 지수 시간과 공유 목록의 이차 시간을
  없앤다. 중첩이나 별칭이 깊어도 제한을 잃지 않고, 풀지 못한 `*목록`은 불확실로 남긴다. 물려받은 클래스 본문도 뷰마다 다시
  훑지 않는다.
- schema(SQLAlchemy): `relationship(**opts)`의 `argument`·`secondary`를 읽어 주석보다 앞세우고, 풀지 못한 `**`는 dynamic 사실로
  남긴다. 문자열 전방 참조(`Mapped[list["Post"]]`)를 클래스 본문의 별칭으로 바꾸지 않는다.
- schema(SQL): SQLite 모듈의 `$p$` 바인딩을 달러 인용 문자열로 읽어 `FROM`을 잃지 않고, 방언을 모르면 가려진 관계를 dynamic으로
  센다. 인용된 동적 이름 뒤의 테이블(`FROM "orders_{year}", customers`)을 계속 읽고, 관계 이름이 미해석인 소문자 SQL도
  `skipped-sql-literals:`로 센다.

## [0.4.0] - 2026-12-27

### Fixed

- 이름을 철자만으로 모듈 전역 값에 묶던 상수 평가기·호출 그래프 해석기가 렉시컬 범위를 따른다. 람다 매개변수·컴프리헨션
  변수·함수 매개변수·지역 대입이 가린 이름은 모듈 상수·클라이언트·정의로 확정하지 않고, `global`·`nonlocal`로 다시 쓰이거나
  `m.fn = other`·`C.meth = other`·`setattr(...)`로 바뀐 정의는 원래 대상의 `direct` 간선이 되지 않는다. 해제된 임시 식
  노드의 `id()`가 재사용되어 다른 식의 메모 값이 섞이던 문제도 고쳤다(메모에 노드를 함께 붙잡는다).
- client: `"{²}".format(...)`가 `int()` 오류로 끝나던 문제를 고쳤다(ASCII 숫자만 위치 인덱스이고, 자동·수동 번호를 섞은
  템플릿은 풀지 않는다). 여러 대상으로 다시 묶인 import 이름(`get as go` 뒤 `post as go`)은 동사를 고르지 않고, 모듈 수준
  클라이언트는 문자열 상수와 같은 유일성 증명을 지나야 한다. 클래스 본문의 조건부 대입·`+=`·튜플 대입·`setattr`·데이터
  클래스 필드는 상수의 유일성을 깬다. 생성 뒤 바꾸거나 다른 함수로 넘긴 `urllib.request.Request`는 URL·동사를 모르는 값으로
  둔다. aiohttp 버전 하한은 의존성 선언에서만 읽는다(주석·`description`의 `aiohttp>=3.12`는 근거가 아니다).
  `http-wrappers`는 불리언 `version`·null `index`를 거부하고 v2 파일과 go·rust 항목을 받으며, 선언한 모양(클래스의
  메서드·모듈 함수)이 아닌 대상과 바꿔 끼운 래퍼 이름에는 적용하지 않는다.
- routes(DRF): 라우터 등록과 수동 `ViewSet.as_view({...})`가 연결한 동사와 `http_method_names`의 교집합만 낸다(DRF는 목록
  밖 동사를 405로 거부한다). `@action`은 클래스 사전에 남는 정의만 보아 자식의 메서드·대입이 부모 action을 가리고,
  `url_path=""`는 함수 이름이다. HEAD는 같은 연결에 GET이 있을 때만 줄이고 직접 정의한 `options`는 선언으로 남긴다.
  `DefaultRouter`의 풀지 못한 등록은 형식 접미사 요청까지 덮는 스코프를 단다.
- routes(Django URLconf): 이름 대입으로 같은 목록을 가리키는 별칭의 변경을 반영하고, 모델링하지 않은 변경(슬라이스 대입·
  `del`·`match`·`try*`·반복문 재대입·모르는 함수로의 전달·전역을 쓰는 헬퍼)은 조용히 넘기지 않고 불투명 항목과
  `route-coverage:`로 남긴다. `i18n_patterns(*목록)`을 읽고, `SimpleRouter(**kwargs)`·제3 모듈이 등록한 공유 라우터는 모르는
  라우터다. 같은 하위 목록을 반복해 펴는 다이아몬드 include에 펼침 예산을 두어, 깊이 22(400만 경로)에서 90초 넘게 돌던
  입력이 한계와 함께 1초 안에 끝난다.
- routes(Flask): `strict_slashes`·`merge_slashes`·사용자 변환기를 규칙을 URL 맵에 넣는 시점(앱 규칙은 규칙을 단 문장,
  블루프린트 규칙은 `register_blueprint` 문장)의 값으로 읽는다. 뒤에 바꾼 설정이 앞서 단 규칙에 닿지 않는다. 함수 안에서 같은
  이름에 다시 만든 `Flask`·`Blueprint`를 생성 호출마다 따로 두어 앞 객체의 접두사를 덮지 않는다. `**options`로 넘긴
  `methods`·`strict_slashes`·`url_prefix`·정적 경로를 기본값으로 두지 않고, 풀지 못한 `register_blueprint` 인자를
  `route-coverage:`로 남긴다. 주석 대입(`app: Flask = Flask(__name__)`)의 앱을 읽고, `Cls.as_view(...)`의 클래스 식을 등록
  문장의 범위에서 풀며, 장식자가 감싼 변환기 `__init__`·`__new__`는 `regex`를 바꿀 수 있다고 본다.
- persistence: 함수의 지역 이름 수집이 중첩 함수·클래스 안으로 내려가지 않아 안쪽 함수의 `SQL = …`이 바깥 실행문의 SQL로
  귀속되지 않는다. 람다 매개변수와 클로저 이름이 철자가 같은 모듈 SQL 상수·모델을 가린다. 물려받은 SQLAlchemy
  `__table_args__`의 스키마 식은 그것을 선언한 믹스인·추상 부모의 모듈에서 읽고, `Column(PK_NAME, Integer)`의 상수 이름을
  컬럼 이름으로 읽는다. 조건 블록·`+=`·`del`이 건드리는 `__tablename__`·`__table__`·`__table_args__`·Django `Meta` 옵션과
  조건부로 정의하거나 다시 묶은 `class Meta`는 모르는 값이다(본문에 `class Meta`가 둘이면 마지막 것). 믹스인·`Meta` 조회를
  (클래스, 깊이)마다 기억해 다이아몬드 상속에서 경로 수만큼 되풀이하지 않는다.
- change-impact: 건너뛰기 이름(`build`·`dist`·`env`·`venv`)의 디렉터리도 `__init__.py`가 있고 `pyvenv.cfg`가 없는 실제
  패키지면 그 안의 링크·서브모듈을 소스를 가릴 수 있는 누락으로 분류한다(일반 그래프와 같은 판정). 작업 트리 재확인에서
  내용 해시와 함께 누락 목록도 비교한다. rename 후보는 같은 내용의 삭제 하나와 추가 하나가 짝일 때만 표시하고 행 수에
  선형으로 찾는다. `aux.py`·`con.py`·`a:b.md` 같은 POSIX 파일 이름을 그대로 캡처한다(Windows에서는 그 파일만
  `unsupported-path` 누락). git이 찾은 저장소 루트가 `--project`가 아니면(빈·깨진 `.git`) 거부한다.
- revision: git이 찾은 저장소 루트가 프로젝트 루트가 아니거나, 인덱스 항목에 assume-unchanged·skip-worktree 표시가 있거나,
  분석한 파이썬 파일이 인덱스에 없으면(무시된 생성 파일) `revision`을 싣지 않고 `revision-unverified:`로 알린다. git
  출력은 64 MiB 상한 안에서 읽고, 모든 git 호출에 `GIT_NO_REPLACE_OBJECTS=1`·`GIT_ALLOW_PROTOCOL=""`·
  `-c protocol.allow=never`를 준다.
- 상한: `--roots-from` 입력 상한(16 MiB)을 UTF-8 바이트로, 출력 문서 상한(16 Mi)을 isthmus와 같은 UTF-16 코드 단위로
  잰다. BMP 밖 문자가 많은 문서가 문자 수로는 상한 안인데 isthmus에서 거부되던 차이를 없앴다.
- PR #38 재검토(1차) 후속. 경고와 함께라도 틀린 정적 사실이 남던 자리를 고쳤다.
  - graph·client: 재수출 경유 모듈의 이름을 다시 쓰거나(`helper.target = other`) 가져온 이름을 `global`로 다시 묶으면 원래
    정의의 `direct` 간선·래퍼 호출을 내지 않는다. 한 번 대입한 별칭(`send = go`)은 후보를 모두 물려받아 동사 하나를 고르지
    않는다. 함수 안 `import cfg2 as cfg`의 `cfg.BASE`는 `cfg2`의 값이고, 클래스 본문 안 람다·컴프리헨션 본문과 `nonlocal`은
    클래스 이름공간을 건너뛴다. `Request` 객체를 받는 호출이 urllib 전송인지는 풀린 대상으로 정한다(사용자 함수
    `open(req)`는 변경 가능, `urlopen as send`는 전송). `"{0:{}}"` 같은 중첩 형식 필드도 번호 상태를 함께 센다.
  - client 선언: `pyproject.toml`은 `[project]`·`[dependency-groups]`·알려진 도구의 의존성 표·키만 읽고, 지정자 없는
    `aiohttp` 선언이 있으면 다른 줄의 하한으로 버전을 증명하지 않는다. `--wrappers`는 파싱 전에 1 MiB(isthmus 계약)로
    자르고 다른 언어 v2 항목의 `pathSuffix` 항목 모양을 검사한다. 도움말은 v1·v2를 안내한다.
  - routes(Django·DRF): 읽지 못한 `http_method_names`(본문 변경, 같은 대입의 별칭, `as_view(**options)`)는 `ANY`와
    한계다(금지된 POST를 사실로 남기지 않는다). 암시적 HEAD와 사용자 OPTIONS를 채운 뒤 허용 동사로 거르고 GET이 남을
    때만 HEAD를 줄인다. `urlpatterns[:] = [...]`·`pop()`·`clear()`를 반영하고, 항목을 뺄 수 있는 모르는 변경은 기존 항목을
    조건부로 내린다. `include(children)` 뒤의 목록 변경은 include 아래 경로에 반영한다. `router.urls`는 처음 읽은 결과를
    기억하고 `register`만 지운다. 펼침 예산은 다시 들어간 include 걸음까지 세고, 형식 접미사 변환은 결과를 함께 쓴다.
  - routes(Flask): 중첩 블루프린트의 `url_prefix`는 맨 위 블루프린트를 앱에 등록하는 시점의 값이다. 증명하지 못한
    `merge_slashes`로 `//` 규칙을 합치지 않고, 등록과 다른 범위에서 쓴 `strict_slashes` 등은 하나뿐이어도 소급하지 않는다.
  - persistence: 안쪽 함수의 `nonlocal` 쓰기는 바깥 이름을 바꾸고, 컴프리헨션 반복 변수는 모듈 SQL 상수를 가린다.
    SQLAlchemy 믹스인 값은 C3 MRO에서 처음 정의한 클래스의 것을 그 클래스의 모듈에서 읽는다(간접 믹스인의 컬럼 이름 상수,
    다이아몬드의 `__table_args__`).
  - change-impact·revision: 패키지 표식은 대소문자를 접어 견준다(`build/__INIT__.py`). 경로 판정을 캡처·읽기·임시 기록이
    함께 써 루트의 `a:b.md`·`a:b.py`가 중첩 경로와 같게 처리된다. `.gitignore`가 가린 `pyproject.toml`·`setup.cfg`가 있으면
    `revision`을 싣지 않는다.
- PR #38 재검토(2차) 후속. 1차 수정의 변형에서 남거나 새로 생긴 틀린 정적 사실과 사라진 핸들러를 고쳤다.
  - client: 다른 모듈에서 두 번 묶인 동사 별칭을 `from helper import go`·`helper.go(...)`로 써도 한 동사로 확정하지 않는다.
    재수출 경유 모듈의 속성 쓰기(`cfg.BASE = …`)가 있으면 원래 상수를 URL로 접지 않는다. `.open(req)`는 urllib opener임을
    증명한 수신자에서만 전송이고(`SimpleNamespace(open=patch).open(req)`는 전달), 매개변수 기본값·장식자는 정의를 실행하는
    바깥 범위에서 판정한다. 중첩 서식 필드의 번호는 속성·첨자를 뗀 첫 부분으로 센다(`"{:{0.width}}"`는 dynamic).
  - client 선언: TOML 점 키와 표 머리를 같은 경로로 정규화해, 루트의 `project.dependencies`가
    `[project.optional-dependencies]`에 가려 더 높은 aiohttp 하한을 증명하지 않는다. `pathSuffix`의 `shape`가 배열·객체면
    내부 오류(종료 2)가 아니라 선언 오류(64)다.
  - routes(Django·DRF): 클래스 본문 밖의 `http_method_names` 변경(`Custom.http_method_names.remove("post")`, 대입,
    `setattr`, 메서드 안 `self.http_method_names = …`)을 프로젝트 전체에서 찾아 그 클래스의 동사를 확정하지 않는다. viewset이
    직접 정의한 동사 메서드(`def post`)는 연결에 없어도 핸들러다. 중첩 include가 안쪽 접두사를 잃고 `/outer/x/`를 확정하던
    1차 수정의 회귀를 없앴고, 조건부 교체·반복문·헬퍼가 항목을 뺄 수 있으면 기존 항목을 조건부로 내린다(더하기만 하면
    그대로 사실이다). `router.urls`는 어떤 읽기든 처음에 목록을 만들고 그 목록 객체 자체를 돌려준다
    (`first = r.urls; first.clear()`는 다음 조회도 비운다).
  - routes(Flask): 규칙별 `merge_slashes=False`를 맵 기본값보다 앞세운다(`/a//b` 그대로). 값 있는 주석 대입은 보통 대입과
    같은 쓰기이고, 누적 대입·묶음 대상·`setattr`·`app.url_map = Map(…)`은 값을 모르는 쓰기다. 본문 밖의
    `Item.methods.remove("POST")`도 그 뷰의 동사를 확정하지 않게 한다.
  - persistence: 매개변수 기본값·장식자·주석·기반 식은 정의를 감싼 범위에서 읽고 그 범위에 귀속한다. 클래스 본문은 자기
    이름 범위이고 컴프리헨션은 첫 반복 대상만 클래스 이름을 본다. SQLAlchemy 추상 declarative 부모와 일반 믹스인을 MRO
    하나로 훑어 `class User(Mixin, Abstract)`의 스키마·`__tablename__`·같은 키의 컬럼을 `Mixin`에서 읽는다
    (`x.users.mixin_id`, 모델과 질의 모두).
  - change-impact·revision: 루트 설정(`setup.py`·`setup.cfg`·`pyproject.toml`)을 루트 목록의 실제 이름으로 찾고, 대소문자만
    다른 철자(`PYPROJECT.TOML`·`SETUP.CFG`)도 캡처해 실제 이름으로 펼친다. 일반 graph만 라이브러리로 보고 스냅숏은 모듈
    함수를 `bound`로 올리던 불일치를 없앴다. 무시된 `build/pyvenv.cfg`가 커밋된 `build` 패키지를 분석에서 빼면
    `revision`을 싣지 않는다(추적하는 파이썬 파일이 없는 보통의 가상 환경은 그대로 HEAD다).
- PR #38 재검토(3차) 후속. 2차 수정의 새 코드가 좁은 변형에서 낸 틀린 정적 사실을 고쳤다.
  - client: 경유 모듈 속성을 HTTP 함수가 아닌 값으로 덮어쓴 호출(`helper.go = local` 뒤 `helper.go(...)`)을 동사 모르는
    요청으로도 내지 않는다. 가져온 이름을 같은 모듈에서 다시 묶으면 양쪽 후보를 합친다(겹치는 한 동사로 줄이지 않는다).
    `@staticmethod`의 첫 매개변수와 클래스로 부른 메서드의 첫 인자(`Setup.change(helper)`)는 `self`가 아니라 넘긴 객체라
    그 쓰기(`cfg.BASE = …`)가 모듈 상수를 바꾼다. `urlopen(req, data=…)`·`opener.open(req, data=…)`는 `req.data`를 바꾸므로
    같은 요청 객체의 다른 전송을 GET으로 확정하지 않는다. ASCII가 아닌 십진 숫자 서식 번호(`{٠}`, `{:{٠.real}}`)는
    CPython이 인자 번호로 읽으므로 풀지 않는다.
  - client 선언: 인라인 표(`project = {description = "TODO aiohttp>=3.12", dependencies = ["requests"]}`)는 값을 TOML로
    읽어(3.11 이상 `tomllib`, 3.10은 같은 답을 내는 내장 읽개) 의존성 키의 값만 선언으로 본다. 읽지 못한 인라인 표는 버전
    증거로 쓰지 않는다.
  - routes(Django·DRF): 클래스 본문 끝의 `del post`로 지운 메서드·속성은 그 클래스의 사전에 없다(기반의 값이 보인다).
    함수 매개변수가 수신자인 `http_method_names` 변경(`def narrow(Other): …`, `narrow(Custom)`)은 이름이 같은 모듈
    클래스가 아니라 넘긴 클래스에 닿고, 인자를 풀지 못하면 모든 뷰에 닿는다. `urlpatterns *= 0`은 목록을 제자리에서
    비우고, 횟수를 모르거나 조건 아래이거나 다른 누적 연산자면 그 목록을 확정하지 않는다. 연쇄 비교의 셋째 피연산자부터
    (`0 > 1 > len(r.urls)`)·클래스 본문·주석 안의 `r.urls`는 캐시를 증명하지 못하고, 함수 기본값·장식자의 읽기는 증명한다.
    `reset(r.urls)`는 캐시된 목록 객체를 넘긴다.
  - routes(Flask): `setattr`·`delattr`는 내장 함수임을 증명했을 때만 설정 쓰기로 읽는다. 모듈이 같은 이름을 정의·import·
    대입했으면(`def setattr(*args): pass`) 값을 모르는 쓰기이고 `builtins.setattr(…)`는 그대로 읽는다.
  - persistence: 클래스 본문의 조건 블록 대입(`if False: SQL = …`)·반복 대상·`del`이 건드린 이름으로 SQL을 확정하지 않는다
    (맨 위 `del` 뒤에서만 읽으면 바깥 값이다). SQLAlchemy는 한 클래스 안에서 마지막 대입을 속성으로 읽고(`id`를 두 번
    대입한 추상 부모는 `last_id`) 클래스 사이에서만 MRO의 첫 선언을 쓴다. `del`·컬럼이 아닌 값으로 다시 묶은 속성은 컬럼이
    아니고, 조건 블록이 다시 묶을 수 있는 컬럼은 이름을 확정하지 않는다.
  - revision: 가상 환경 표식을 디렉터리 목록의 실제 철자로 인덱스와 대조한다. 대소문자를 가리지 않는 파일 시스템에서
    추적하는 `build/PYVENV.CFG`를 추적하지 않는 `build/pyvenv.cfg`로 세어 깨끗한 작업 트리의 `revision`을 빼지 않는다.
- PR #38 재검토(4차) 후속. 3차 수정의 새 코드가 좁은 변형에서 낸 틀린 정적 사실과 한계 없이 사라진 경로를 고쳤다.
  - routes(Django·DRF): `http_method_names`를 바꾸는 도우미의 호출을 철자가 아니라 풀린 함수로 찾는다
    (`from hooks import narrow as restrict` 뒤 `restrict(Custom)`, `import hooks as h` 뒤 `h.narrow(Custom)`, 재수출 별칭).
    호출을 찾지 못했거나 도우미가 매개변수를 다시 묶거나 장식자가 붙었으면 영향 받는 클래스가 없다고 보지 않고 모든 뷰의
    동사를 확정하지 않는다. `urlpatterns *= n`(n ≥ 2)은 항목을 n번 되풀이해 두어 뒤의 `pop()`·`del urlpatterns[0]`이 남기는
    경로가 맞고(`/old/`가 사실도 한계도 없이 사라지지 않는다), 횟수를 모르거나 256개를 넘으면 그 뒤의 삭제도 한계를 지우지
    않는다. 이름에 묶기만 한 람다의 본문(`lazy = lambda: inspect_urls(r.urls)`)과 정적으로 거짓인 `DEBUG and …`의 뒤쪽은
    `r.urls`를 읽지 않아 뒤의 `r.trailing_slash = ""`가 반영되고(`/x`), 값을 모르는 `cond and inspect_urls(r.urls)`·
    넘기거나 부른 람다 안의 읽기는 조건부 읽기다.
  - routes(Flask): `builtins.setattr(…)`도 호출 자리의 범위에서 내장임을 증명해야 쓰기다. `builtins`가 매개변수·지역
    이름·모듈 재대입·star import로 가려질 수 있으면(`def create_app(builtins)`를 `create_app(Fake)`로 부름) 값을 모르는
    쓰기다. `from builtins import setattr as put`의 `put(…)`은 내장으로 읽는다. 도우미 호출을 풀린 함수로 찾는 규칙은
    `MethodView.methods`에도 같다.
  - persistence: 함수 안 클래스가 묶었다가 `del`로 지운 이름은 감싸는 함수의 지역이 아니라 모듈 전역을 읽는다(한 번도
    묶지 않은 이름만 감싸는 함수의 값을 읽는다). SQLAlchemy에서 자기 값을 감싸 다시 묶은 속성(`note = deferred(note)`,
    `id = cast(int, id)`)은 같은 컬럼이고, 컬럼이 아닌 값으로 묶은 속성(`note = something()`)은 조상의 같은 이름 컬럼을
    가려 부모의 컬럼으로 내지 않는다. `del note` 뒤에만 조상의 컬럼이 보인다.
  - client: 여러 번 묶인 별칭의 후보를 서로 다른 대상만 한 번씩 담고 같은 범위·이름의 계산을 한 번만 한다. `if`/`else`
    단계마다 별칭 두 개를 넘기거나 맞바꾸면 2·4·6·8단계의 후보가 4·16·64·256개로 늘던 것이 단계 수와 관계없이 2개다
    (판정은 그대로 `methodDynamic`).
- PR #38 재검토(5차) 후속. 4차 수정의 새 코드가 좁은 변형에서 낸 틀린 정적 사실을 고쳤다.
  - routes(Django·DRF): `urlpatterns *= n`이 되풀이한 항목을 자리마다 다른 객체로 두어, 조건 블록이 그 목록을
    잘라 다시 묶으면(`if DEBUG: urlpatterns = urlpatterns[:1]`) 빠진 자리의 항목이 조건부가 된다. 그 뒤의 `pop()`·
    `del urlpatterns[0]`이 뺀 `/old/`가 정적 사실로 남지 않는다. 남은 항목의 순서나 횟수까지 달라지면
    (`urlpatterns[::-1]`) 기존 항목을 모두 조건부로 둔다. 람다·지역 함수를 다른
    이름·컨테이너·속성에 옮겨 불러도(`probe = lazy; probe()`, `fns = [lazy]; fns[0]()`, `holder.cb()`, `for f in fns:
    f()`, `def a(): b()`) 본문의 `r.urls` 읽기와 `urlpatterns.clear()`가 실행된 것으로 보고, 인자 안에 담아 넘긴 함수
    (`run_all([lazy])`)도 같다. 항목을 뺄 수 있는 함수를 다른 코드에 넘겼으면 그 뒤에 더한 항목도 확정하지 않는다.
  - routes(Flask): `setattr`·`builtins`·별칭 이름을 묶는 자리를 셀 때 이름을 문자열로 담는 구문도 센다(`match` 패턴
    캡처 `case {"handler": put}`·`case [*put]`·`case {**put}`, `except … as put`, 타입 매개변수). `globals()`를 쓰는 모듈과
    `global`로 선언한 이름은 묶은 자리 수로 내장임을 증명하지 못한다.
  - persistence: 클래스 본문이 지운 이름을 `match` 패턴 캡처·예외 이름이 다시 묶을 수 있으면 모듈 전역으로 확정하지
    않고(`unresolved-sql-arguments:`), 패턴 캡처는 함수 본문에서도 지역 묶음이다. SQLAlchemy 클래스 본문이나 바깥 함수가
    다시 묶은 `deferred`·`column_property`·`cast`·`Column`·`relationship`은 모듈의 import로 풀지 않아 앞선 컬럼 선언
    (`stale_note`)을 되살리지 않는다. `cast(User, relationship(Account))`의 조인 대상과 `secondary`는 타입 힌트가 아니라
    벗긴 `relationship(…)` 호출에서 읽는다(`JOIN accounts`).
- PR #38 재검토(6차) 후속. 5차 수정의 새 코드가 좁은 변형에서 낸 틀린 정적 사실과 비용 문제를 고쳤다.
  - routes(Django·DRF): 목록을 인자로 받는 호출은 호출한 이름이 지역 함수 하나만 가리킨다고 증명될 때만 본문을 본다.
    `run = keep` 뒤 `run = list.clear`, `run = keep if DEBUG else list.clear`, 조건 블록·`global`로 다시 묶은 함수 이름,
    컴프리헨션 변수·람다 매개변수로 부른 `run(urlpatterns)`는 모르는 함수로의 전달이라 비워진 `/old/`가 정적 사실로 남지
    않는다(한 번만 묶은 별칭 `run = keep`은 따라간다). 되풀이한 목록을 펼 때 객체의 정체가 아니라 내용으로 같은 항목을
    가려, include를 담은 목록을 두 단계로 64번씩 되풀이하고 안쪽 목록을 나중에 바꿔도 `/o/i/ok/`가 993번이 아니라 한 번
    나오고 펼침 예산을 넘겨 뒤의 `/tail/`을 잃지 않는다. 빈 목록의 `*= n`은 바로 끝난다. 별칭 전파는 길이가 같은
    튜플·목록 풀기를 자리끼리만 잇고 닿는 이름을 한 번씩만 지나, 지역 함수 N개를 한 번에 재배치해도 일이 N에 비례한다
    (200개 재배치가 12초대에서 0.2초 아래로 줄었다).
  - persistence(Django): `Meta` 본문을 위에서 아래로 읽는다. 패턴 캡처·조건 블록 뒤의 맨 위 대입(`proxy = True`)이 옵션
    값이다. `Meta.abstract`·`Meta.proxy`를 끝까지 읽지 못한 모델과 그 자식은 테이블을 dynamic 사실로 두어, 프록시일 수
    있는 모델의 `shop_customer`·`user_ptr_id`를 지어내지 않는다(`dynamic-relation-names:`). 클래스 본문의 SQL 이름과
    `__tablename__`도 마지막 맨 위 대입이 앞선 캡처·조건부 묶음을 덮어쓴다.
  - persistence(SQLAlchemy): 클래스 본문의 가림을 문장 순서로 판정한다. 나중에 묶는 이름(`id = db.Column(…,
    primary_key=True)` 아래의 `db = Column(Integer)`)은 앞의 선언을 가리지 않아 조인 상속 자식의 컬럼이 부모 테이블
    (`person.level`)로 가지 않는다. 앞서 다시 묶은 이름으로 만든 속성이 기본 키일 수 있으면 자동 이름 자식의 테이블을
    정하지 않는다. 모듈이 import 말고 다른 것으로도 묶은 SQLAlchemy 이름(`if True: deferred = lambda col: …`)은 SQLAlchemy
    함수로 풀지 않는다. 관계의 대상·`secondary` 인자는 본문이 앞서 묶은 이름을 먼저 읽고(`User = Account` 뒤의
    `relationship(User)`는 `JOIN accounts`), 람다 본문은 모듈에서 읽는다.
- 같은 점 경로를 다시 정의한 함수·메서드·클래스(property setter, `@overload` 스텁 뒤 구현, `singledispatch`의
  `@f.register def _`, 모듈·클래스·함수 안 조건부 정의)는 첫 정의 본문만 훑어 뒤 정의의 호출 간선이 한계 없이 사라졌다.
  이제 모든 정의의 본문·장식자·이름 묶음을 한 정점에 모은다. `typing`·`typing_extensions`의 `@overload` 스텁만(모듈 import로
  출처 확인) 구현이 있으면 빼고, plum이나 프로젝트의 등록 장식자 `overload`로 장식한 본문은 구현으로 훑는다. 일부 정의에서만
  묶이거나 `global`·`nonlocal`로 선언된 이름은 다른 정의의 참조로 새지 않게 모르는 값(`local-value`)으로 센다. 위치는 첫 정의
  그대로다.
- 모듈 수준에서 정의·import가 같은 이름을 다시 묶으면(`def fast` 뒤 `from x import run as fast`, `try`/`except ImportError`
  대체) 이름 해석기가 문장 순서와 무관하게 정의를 먼저 골라 실행되지 않을 수 있는 대상에 `direct` 간선을 냈다. 이제 모든 묶음이
  같은 대상이면 그 값, 모두 외부면 평소 해석(외부 기반 클래스의 프레임워크 정점·routes usr 유지), 그 밖에는 모르는 값
  (`local-value`)으로 센다. 다른 모듈이 그 이름을 import하거나 모듈 속성으로 읽을 때(`from pkg import parse`, `pkg.parse()`)와
  재수출 사슬의 중간 모듈이 다시 묶을 때도 같은 판정을 쓴다.
- 이름만 보고 건너뛰던 `build`·`dist`·`env`·`venv` 디렉터리가 `__init__.py`를 직접 담고 `pyvenv.cfg`가 없으면 프로젝트
  패키지로 순회한다(`shop/build/views.py`의 블루프린트가 한계 없이 사라졌다). 패키지가 아닌 `.py`를 직접 담은 그런 디렉터리는
  graph `scan-incomplete:`·routes `route-coverage:`·schema `scan-truncated:`로 세고 닫힌 세계 `bound` 증명을 막는다. 한 단계 아래
  일반 패키지만 둔 namespace 배치(`shop/build/handlers/__init__.py`)도 같이 세고, setuptools 산출물(`build/lib/…` 등) 아래 패키지와
  `.py` 없이 항목만 많은 산출물 디렉터리는 세지 않는다. 건너뛰는 이름 목록을 README에 적었다.
- 모듈 루트(`manage.py` 디렉터리·프로젝트 루트·`src/`)로 풀지 못한 절대 import를 외부로 확정해, `manage.py` 없는
  `backend/app/api.py`의 `from app.models import load` 호출이 미해석으로도 세지지 않고 사라졌다. 쓰는 모듈의 암묵 루트(가장 바깥
  패키지의 부모) 아래에 같은 이름의 패키지·모듈이 있으면 `unresolved-import`로 센다.
- Celery 태스크의 `delay`·`apply_async`·`s`·`si` 등 큐 호출이 외부 호출로 사라져 `impact <태스크>`가 큐에 넣는 쪽을 놓쳤다. 이제
  태스크로 가는 direct `callback` 간선이고, 태스크로 확인하지 못한 장식 함수의 같은 호출은 `framework-callback`으로 센다.
  Celery 태스크(프로젝트 밖 `@<x>.task`는 이름만 보므로 다른 태스크 라이브러리도 포함)·Django `@receiver` 수신자는 뷰 핸들러가
  없어도 `framework-dispatch:` 한계로 알리고 스냅샷
  `statistics.frameworkEntries`에 종류별 수를 싣는다(추가 필드).
- `change-impact`가 그래프가 읽지 않는 추적 파일(이미지·데이터·번들)까지 바이트 예산에 넣어, 5 MB 바이너리 하나로 전체가
  `capture byte budget exceeded`로 실패했다. 이제 `.py`·`pyproject.toml`·`setup.cfg`·`pyvenv.cfg`만 바이트를 캡처하고 나머지는 git blob id로
  바뀜·rename 후보를 비교한다(`input.identityOnlyFiles`, `limits.hashBytes` 추가). 커밋 캡처는 파일마다 `cat-file`을 두 번
  띄우던 것을 `ls-tree -l`과 `cat-file --batch` 한 번으로 바꿨다(파일 501개 2캡처에서 git 프로세스 약 4,000개 → 상수 개).
- `change-impact`의 `--max-depth`·`--max-reached`가 `int()`로 읽어 `1_0`·` 8`·`+8`을 받았다. `reach`·`impact`와 같은 정수
  문법으로 검증한다. `--generated-at`을 더해 두 순회 문서의 `generatedAt`을 고정할 수 있다(`cost`만 실행마다 다르다).
- README·README.ko·AGENTS의 보안·상태 설명이 git을 `revision` 읽기에만 쓴다고 적었다. `change-impact`가 실행하는 git
  명령(`rev-parse`·`ls-tree`·`cat-file --batch`·`ls-files`)과 상태 표 행을 더했고 CLI 계약 검사에 `change-impact`의
  0/2/64와 `cost` 밖 결정성을 넣었다.
- `routes --role server`가 FastAPI·Starlette 등 지원하지 않는 서버 프레임워크만 있는 프로젝트에 "Django settings나 Flask
  앱이 없다"는 한계만 내고, 그런 모듈이 Flask 앱 옆에 있어도 알리지 않았다. 그 프레임워크를 import한 모듈 수를
  `route-coverage:`로 센다. 최상위 이름이 프로젝트 안 패키지로 풀리면(프로젝트의 `bottle/`) 세지 않는다.
- Flask `subdomain`·`host`·`redirect_to`(규칙·블루프린트·등록)와 앱의 `host_matching`·`subdomain_matching`·`static_host`를 한계
  없이 평범한 경로 사실로 냈다. 경로 사실은 유지하고 등록마다 `route-coverage:`로 센다. 끈 리터럴(`False`·`None`·빈 문자열)로
  준 옵션은 Flask 기본값과 같아 세지 않는다.
- 모든 명령이 문서를 표준 출력의 로캘 인코딩으로 써서, Windows(파이프·파일로 돌린 표준 출력은 ANSI 코드 페이지, 예: cp1252)나
  UTF-8이 아닌 로캘에서 한글 경로·식별자가 든 문서는 쓰기 실패로 종료 2였고, 코드 페이지에 있는 문자(é)는 UTF-8이 아닌
  바이트가 됐다. Windows 텍스트 모드는 줄바꿈도 CRLF로 바꿨다. 이제 로캘·`PYTHONIOENCODING`과 무관하게 UTF-8·LF·strict로
  쓴다. C·C.UTF-8 로캘이나 UTF-8 모드(`PYTHONUTF8`)에서 파이썬이 고르는 surrogateescape도 strict가 되지만 모든 문서는 쓰기
  전에 짝 없는 서러게이트를 거부하므로 그 로캘의 출력 바이트는 같다. `--roots-from -`은 표준 입력을 읽을 때만 다시 열어 파일
  입력과 같은 엄격한 UTF-8로 읽는다. 로캘 인코딩 환경에서는 한글 id가 깨져 정점을 찾지 못하고 64였던 것이 고쳐지고, UTF-8
  모드·C·C.UTF-8 로캘에서는 UTF-8이 아닌 바이트(usr가 아닌 필드 포함)를 surrogateescape로 받아 0이던 입력이 이제 파일
  입력처럼 64다. 사실·한계·종료 코드 계약은 그대로다.
- CRLF 줄바꿈 선언 파일(Windows 체크아웃의 Git 기본값 `core.autocrlf=true`)에서 줄 끝 지정자의 `\r`이 버전에 남아 메이저
  제한·하한을 읽지 못했다. routes는 `flask>=3.1,<4`·`Django>=5.2,<6`에 거짓 `route-framework-version-unknown:` 한계를 냈고,
  client는 aiohttp 하한 `>=3.11`이 3.0으로 내려가 base URL 결합 사실이 달랐다. schema도 같은 선언으로 Flask-SQLAlchemy 이름
  규칙 메이저와 ORM 버전 한계를 정하므로, `flask-sqlalchemy>=3.1,<4`·`sqlalchemy>=2.0,<3` CRLF 선언에서 `User2FA` 같은
  모델이 2·3 규칙이 다른 dynamic 사실(`User2FA`)이 되고 열 사실이 빠졌으며 `flask-sqlalchemy-naming-unverified:`·
  `persistence-framework-version-unknown:` 한계가 붙었다. 이제 지정자의 공백 문자(탭·CR·LF 포함)를 모두 지우고 읽어 세
  명령 모두 LF 파일과 같은 문서를 낸다(정적 `user2_fa`와 열 사실, 한계 없음).
- 분석 대상 소스·`--wrappers`·`--roots-from`을 `read(상한 + 1)`로 읽어, 내용이 몇 바이트든 상한 크기 버퍼(소스 파일마다·
  `--wrappers` 4 MiB, `--roots-from` 16 MiB)를 먼저 할당했다. 빠듯한 `RLIMIT_AS`(`ulimit -v`)에서는 22바이트 프로젝트의
  `graph`·`routes --role client --wrappers`·`reach --roots-from`이 `internal error (MemoryError)`로 종료 2였다(3.13 `ulimit -v
  58500`의 `graph`). 이제 일반 파일은 연 핸들의 크기 + 1만, 파이프·텍스트 입력은 64 KiB 조각으로 상한 + 1까지 읽는다(청하는
  크기는 여전히 상한 + 1을 넘지 않고, 파이프로 온 큰 이진 입력도 상한 크기 버퍼 하나만 쓴다). 22바이트 소스 읽기의 할당
  최고점은 약 4.2 MB에서 약 11 KB가 됐다. 출력은 같다(fixture 디렉터리 7개 × 명령
  5개와 이 저장소의 graph·schema·client 문서가 종료 코드·표준 오류까지 바이트로 같다).
- 표준 입력을 닫고 `--roots-from -`을 주면(`<&-`) 종료 64는 맞지만 문구가 깨진 입력과 같은 "could not be read as UTF-8
  text"라 원인을 가렸다. 이제 "standard input is closed"라고 알린다(종료 코드는 같다).
- Flask에서 `methods` 없이 등록한 뷰의 method를 증명하지 못해도(감싼 `login_required(...)`·다시 묶이거나 매개변수·지역
  대입이 가린 변수의 뷰, 프로젝트 밖 함수, `functools.partial`, 모르는 기반 클래스에서 `methods`를 받을 수 있는 `View`) GET으로
  내고 "ANY로 냈다"는 `route-coverage:` 한계를 붙였다. 프로젝트 함수도 Flask 문서("View Function Options")대로
  `methods`·`required_methods` 속성을 다는 경우(프로젝트 어디서든 `doc_index.methods = ["POST"]`·`setattr`·`__dict__`·`vars`
  쓰기 — 계산한 이름의 쓰기는 쓰는 모듈의 정의와 그 모듈이 프로젝트에서 가져온 이름만 —, `@app.route` 아래에서 그 속성을
  다는 장식자: 모듈·앱 팩토리·클래스 본문의 함수, 장식자 팩토리, 클래스 장식자, `Decos.post_only` 같은 클래스 멤버, 람다,
  프로젝트 함수가 돌려준 객체의 메서드(`guard = make_guard()` 뒤 `@guard.allow(…)`), 풀지 못한 장식자)를 무시하고 GET만
  냈다. Flask `add_url_rule`은 그 속성을 GET
  기본값보다 먼저 쓰므로 Flask가 405로 거부하는 GET 사실이 되고 받는 POST·PUT·DELETE는 빠졌다(Flask 3.1.3 `url_map`으로
  확인). 이제 그런 등록은 `ANY`(`methods`를 주면 그 동사)와 템플릿 스코프의 한계다. 프로젝트 함수·클래스에 묶지 못한 옵션
  쓰기(별칭 `f = view`, 반복 변수, 프로젝트 함수와 이름이 같아도 감싼 함수의 매개변수·지역 변수, 옵션을 쓴 함수의
  `functools.wraps`·`update_wrapper`)는 GET 사실을 두고 스코프 없는 `route-coverage:`로 센다. 프로젝트 밖 장식자와
  `staticmethod` 같은 내장 이름은 옵션을 달지 않는다고 본다. 반대로 증명할 수
  있는 것은 더 정확해졌다: 한 번만 묶인 모듈 변수의 `Hook.as_view("hook")`은 그 클래스의 method와 핸들러(post만 정의하면
  `POST`, 본문 밖에서 `Hook.methods = …`를 대입하면 `ANY`), 그 자리의 `lambda`·`None` 뷰는 한계 없는 GET이다. 한계 문장은
  `methods`를 준 등록과 아는 method를 내는 뷰도 덮도록 "were emitted as ANY or as their known methods"로 바꿨다(Django
  문장과 같다).
- Flask 등록 여러 모양이 사실도 한계도 없이 사라져 빈 문서가 완전한 결과처럼 읽혔다. 알려진 앱의 `app.route(rule)(view)`·
  `app.post(rule)(view)`(문장·대입·주석 대입의 값, 겹친 호출 포함), 클래스 본문·메서드 안 등록(확장의 `init_app`, 클래스
  본문의 `@app.route`, 메서드에서 만든 앱), `match`·`while`·`async with`·`try … except*`·`for … else` 블록 안 등록은 이제
  다른 등록처럼 사실로 낸다(호출되지 않는 함수·메서드 안 등록도 앱 팩토리처럼 사실이다). 알려진 앱·블루프린트가 아닌
  객체를 거친 등록(`def register(app)` 같은 헬퍼 매개변수, 매개변수·클래스 본문이 가린 같은 이름, `app = create_app()`에 단
  `@app.route`, `self.app`, `current_app`, 다른 패키지에서 import한 앱, Flask 하위 클래스 인스턴스, 수신자를 모르는
  `x.route(rule)(view)`)과 그 모양 밖의 알려진 앱 사용(`return app.route(rule)(view)`, 목록 원소·인자, 바다코끼리,
  `x = app.get`, 클래스에 단 `@app.route`. `if app.get:` 같은 단순 참조는 빼고)은 스코프 없는 `route-coverage:`로 센다(flaskbb는 헬퍼 하나로 모든 라우트를
  등록해 사실 0건, 한계 없음이었다). 전에는 함수 매개변수 `bp`·`app`을 같은 이름의 모듈 블루프린트·앱으로 풀어 다른 접두사의
  사실(`/main/items`, 실제 `/api/items`)을 냈고, 바다코끼리 대입(`if (bp := other):`)과 안쪽 함수의 `nonlocal` 재대입이 가린
  이름도 바깥 블루프린트로 풀었다(`/main/walrus`, 실제 `/other/walrus`). 테스트 대역(`mock.patch`)과 지원하지 않는 서버 프레임워크의 이름·인스턴스
  (`bottle.route`, 모듈·함수 지역·`self.X`의 `FastAPI()`·`APIRouter()`·`bottle.Bottle()`·`Quart()`)는 그 import 한계가 이미
  세므로 세지 않는다.
- 문서를 표준 출력의 `TextIOWrapper`로 써서, `python -u`·`PYTHONUNBUFFERED`(컨테이너 이미지에 흔하다)에서는 원시
  스트림의 짧은 쓰기와 블로킹하지 않는 파이프의 "쓰지 못함"(None)을 버리고 잘린 문서로 0이었다: 읽는 쪽이 중간에 닫은
  파이프, 파일 크기 상한(`RLIMIT_FSIZE`)·디스크 공간에 닿은 파일(`ulimit -f 100`이면 102,400 B로 잘림), 차 버린 블로킹하지
  않는 파이프(65,536 B). 버퍼 있는 기본 표준 출력은 블로킹하지 않는 파이프(모든 버전)와 파일 크기 상한(3.14)에서 2를
  돌려준 뒤 남은 바이트를 인터프리터 종료 때 다시 비우다 실패해 종료 상태가 계약 밖의 120이었다. 이제 프로세스 표준 출력은 문서를 1 Mi 문자 조각으로 인코딩해
  그 아래 원시 스트림에 끝까지 쓰므로(짧은 쓰기는 남은 바이트로 다시 쓴다) 네 경우 모두 2이고 남는 바이트가 없다. 성공한
  출력의 바이트는 같고, 문서 전체를 한꺼번에 인코딩하지 않아 쓰는 동안의 할당 최고점도 줄었다(20 Mi 문자 문서
  20,971,893 B → 2,098,118 B). 주입한 스트림(라이브러리 호출)은 전처럼 그 스트림의 `write`로 쓴다.
- Flask 클래스 뷰의 methods를 Flask가 만드는 대로 구한다(`routes/flask/view_methods.py`·`routes/class_body.py`). 기반 클래스가
  `methods`를 정의하면 그 값만 내서, 하위 클래스가 정의하거나 상속한 핸들러(`class Child(Base): def put`)·믹스인 값·다른 기반
  값이 사실도 한계도 없이 빠졌다. 이제 본문이 `methods`를 정의하지 않은 `MethodView` 하위 클래스는 직접 기반의 값과
  `hasattr`인 핸들러의 합집합이다(`MethodView.__init_subclass__`, `docs/HTTP-ROUTES.md`에 적은 규칙은 그대로다). 값은 본문 맨
  위의 이름 대입·함수 정의만 읽는다. 같은 판정에서 0.3.1부터 있던 거짓 사실도 고쳤다.
  - 정확한 값이 된 것: 본문의 `methods = None`(Flask는 GET, 전에는 핸들러 method), 본문의 두 번째 대입(전에는 첫 대입),
    `class C(View, Mixin)`(조회가 `View.methods`에서 멈추는데 믹스인 값을 냈다), 본문의 빈 `methods`(`[]`·`set()`, Flask는
    GET, 전에는 `ANY`와 한계).
  - 값을 모르므로 `ANY` + 템플릿 스코프 `route-coverage:`가 된 것(전에는 거짓 method나 한계 없는 누락): 본문 밖에서 `methods`를
    쓴 기반 클래스(`Base.methods = …`), 옵션 속성을 쓰거나 받은 클래스가 아닌 것(다른 클래스·하위 클래스·None)을 돌려줄 수
    있는 프로젝트 클래스 장식자(팩토리 포함)와 풀지 못한 클래스 장식자, `type`·`abc.ABCMeta`가 아닌 메타클래스, 블록(`if`·
    `try`·`for`) 안 대입·정의나 누적 대입·`del`·풀어 쓰는 대입·바다코끼리로 묶은 `methods`·핸들러 이름·`__init_subclass__`,
    본문의 인자 없는 `vars()`·`locals()`와 `exec(code)`(클래스 사전 전체를 바꿀 수 있다), 옵션 속성을 쓰거나 함수가 아닌
    프로젝트 기반 `__init_subclass__`, 다음 훅을 반드시 부르지 않는 훅(`if skip: return`·`try … except: return` 뒤의
    `super()`, `super(MethodView, cls)`, 조건 안의 호출, `yield`를 담은 훅).
  - 정밀도만 잃는 것: 쓰는 순서·조건은 따지지 않으므로 기반 쓰기가 하위 클래스 정의 뒤에 있거나 조건이 실행되지 않아 원래
    사실이 맞았던 경우도 `ANY`가 된다.

  본문이 비지 않은 리터럴 목록을 한 번 대입한 클래스와 사슬 어디에도 `methods` 정의·쓰기가 없는 클래스는 사슬에
  `__init_subclass__`·클래스 장식자·메타클래스·블록 안 묶음이 없으면 사실이 바뀌지 않는다. 같은 모듈에서 다시 묶인 기반
  클래스 이름은 여전히 마지막 정의로 풀어 거짓 사실이 남을 수 있다.
- Django 클래스 뷰의 `http_method_names`, DRF viewset의 lookup 속성, `register_converter`·Flask `url_map.converters` 변환기
  클래스의 `regex`를 본문의 첫 대입으로 읽고(`setdefault`) 사슬을 왼쪽 우선 깊이 우선 근사로 펴서 거짓 사실이 나왔다:
  `http_method_names = ["get", "post"]` 뒤 `["get"]`인 뷰의 POST(Django는 405), 기반의 두 번째 대입을 쓰는 하위 클래스에서
  빠진 GET·DELETE, `regex = "[0-9]+"` 뒤 `".+"`인 Django 변환기의 `{}`(실제는 `{**}`), `lookup_value_regex`를 `"[^/]+/[^/]+"`로
  다시 대입한 viewset의 `/t/{}/`(실제는 `/t/{}/{}/`), 다이아몬드 계층에서 실제 MRO가 아닌 클래스의 값, `class V(View, M)`처럼
  앞선 프레임워크 클래스가 가리는 믹스인 값(GET만 내고 POST·DELETE를 한계 없이 뺐다), `class A(PathConverter, M)`·
  `UnicodeConverter`·`AnyConverter` 하위 클래스처럼 Werkzeug 기반이 정하는 `regex` 대신 클래스 `regex`로 낸 템플릿·제약. 이제
  사슬을 파이썬처럼 C3로 펴고(모순 계층은 모든 속성을 모른다. 해석하지 못한 기반은 기반을 적은 자리마다 다른 클래스이고, 모듈이
  묶지 않은 맨 `object`는 `builtins.object`, `Generic[T]`는 `typing.Generic`이다), 그 이름을 묶은 첫 프로젝트 클래스나 표의
  프레임워크 값(`LogoutView.http_method_names`) 앞에 투명하지 않은 외부 클래스나 해석하지 못한 기반이 있으면 모르며, 한
  본문에서는 그 이름을 묶는 마지막 맨 위 문장이 값을 정한다(`routes/classes.py` `class_body_values`, 규칙은
  `docs/HTTP-ROUTES.md`). 그 문장이 블록 안 대입·누적 대입·`del`·풀어 쓰는 대입·바다코끼리(람다 기본값·주석 안
  포함)·import이거나 이름을 `global`로 선언했거나 값이 본문이 묶는 이름을 읽거나(`PATTERN = …; regex = PATTERN`, 전에는 모듈
  상수로 평가했다) 본문이 `vars()`·`locals()`·`exec`·`eval`·`sys._getframe()`을 부르면 값을 모른다. 변환기 `regex`는 클래스
  장식자·메타클래스·기반 `__init_subclass__`, `return super().__new__(cls, …)`가 아닌 `__new__`, `self.regex`·
  `self.__class__`를 쓰거나 객체를 다른 코드에 닿게 하는(메서드 호출, `super().setup()`, 묶인 메서드·property 읽기·쓰기, 인자로
  넘기기, `me = self`, 사슬 밖 클래스의 `Helper.__init__(self)`) `__init__`이 있거나, 해석하지 못한 기반·Werkzeug 밖
  기반·인스턴스마다 `regex`를 정하는 Werkzeug 변환기가 사슬에 있어도 모른다. 사슬 안 클래스로의 `__init__` 위임만 그대로 둔다.
  모르면 뷰는 `ANY`와 템플릿 스코프의 `route-coverage:`, DRF 등록은 "lookup settings that are not literal" `route-coverage:`,
  변환기 규칙은 dynamic이다. 앞 블록의 묶음 뒤에 맨 위 대입이 오면 그 대입의 값이다. 본문 밖 속성 쓰기,
  `http_method_names`·lookup 속성을 쓰는 프로젝트 클래스 장식자·기반 훅·메타클래스, 생성 메서드가 쓰는
  `self.http_method_names`는 전처럼 보지 않는다.
- Flask 사용자 변환기의 정규식이 `/`와 맞으면(`regex = ".+"`·`".*"`·`r"\S+"`) `{**}`(`path` 제약)로 내서, Werkzeug 3.1.9가
  `part_isolating`(자기 `regex`에 `/`가 없는 `BaseConverter` 하위 클래스의 기본값)으로 세그먼트 하나에만 맞추고 404로 거부하는
  `/files/a/b`와도 맞췄다(Flask 3.1.3 `test_client`로 확인). 이제 `part_isolating`을 Werkzeug가 정하는 대로 구하고
  (`routes/flask/converter_class.py`, C3 사슬에서 처음 클래스 사전에 값을 둔 클래스), 그 세그먼트와 앞 세그먼트에
  `part_isolating`이 아닌 변환기(`path` 등)가 없으면 `/`를 넘지 않는 `regex` 파라미터(`{}`, 원문 `pattern`)로 낸다.
  `PathConverter` 하위 클래스가 자기 `regex`를 정의한 경우도 그렇다. 값을 모르면 그 규칙은 dynamic과
  `route-coverage:`("its part_isolating is not known")다: 리터럴이 아닌 값, 사슬의 프로젝트 클래스가 값을 바꿀 수 있음(장식자·
  메타클래스·이름공간 쓰기·`__getattribute__`·기반 `__init_subclass__`·`self.part_isolating`을 쓰거나 객체를 넘기는 생성 메서드),
  Werkzeug 밖 기반, 값을 물려받는 Werkzeug 변환기 뒤의 클래스, 프로젝트 어디서든 클래스 본문 밖에서 `part_isolating`을 쓸 수
  있는 코드(그 이름의 속성 쓰기, 리터럴·계산한 이름의 `setattr`·`builtins.setattr`·`__setattr__`, 값으로 넘긴 `setattr`,
  `exec`·`eval`. 모듈 맨 위에서 대상이 모듈 수준 프로젝트 클래스로 풀리는 계산한 이름의 `setattr`만 그 클래스에 묶고(import
  별칭은 풀린 클래스), 함수 안의 매개변수·`cls` 대상과 `T = A` 같은 대입 별칭 대상의 쓰기는 모든 변환기에 닿는다).
  `part_isolating`인데 정규식에 `/`가 있으면 dynamic이다. `/`와 맞지 않는 정규식과 `part_isolating = False`인 변환기는 전과
  같다. 위 첫 대입 수정만 하면 `regex = "[^/]+"` 뒤 `".+"`인 변환기가 맞던 `{}`에서 거짓 `{**}`가 되므로 함께 고쳤다.

### Changed

- CI·릴리스 검증에 Python 3.11·3.12를 더했다(분류자의 3.10–3.14 전부). 릴리스는 `twine check --strict`(twine 7.0.0)와 sdist
  설치 뒤 CLI 계약을 확인하고, CI는 이 저장소에 `graph`를 돌려 파싱 실패 0을 확인한다(자기 분석).
- README의 Ruff 명령에 `scripts`를, `pyproject.toml` 설명에 client 호출·호출 그래프·변경 영향을 더했고 RELEASING의 끝난 첫
  릴리스 단계를 버전 고정 예 갱신으로 바꿨다.
- `change-impact` 문서의 `input.files`는 이제 바이트를 캡처한 분석 파일(`.py`·`pyproject.toml`·`setup.cfg`·`pyvenv.cfg`) 수만 센다(이전에는
  모든 추적 파일). 나머지 추적 파일은 새 `input.identityOnlyFiles`로 센다. 비분석 파일을 바이트 대신 경로·git blob id로 해시하므로
  같은 입력이라도 `input.contentDigest` 값이 0.3.1과 다르다 — 버전이 다른 실행의 digest를 서로 비교하지 않는다.
- isthmus 공유 적합성 벡터를 `c76e105`로 다시 벤더링했다(`http-dispatch.json`에 `consumer` 전용 사례 4건 추가, 생산자 사례 수 같음).
- CI에 Windows 잡(`windows-latest`, Python 3.10·3.13 — Windows stat·fstat 구현이 바뀐 3.12 전후)을 더했다. 테스트·커버리지
  게이트·CLI 계약(개발 설치·빌드한 wheel)·자기 분석을 돌리고 건너뛴 테스트와 이유를 로그에 남긴다. `.gitattributes`로 모든
  텍스트 파일을 LF로 체크아웃해 공유 벡터 sha256·fixture 바이트·golden이 Windows에서도 같다. Windows에 없는 기능(디렉터리
  핸들·FIFO·`/dev/fd`·POSIX 셸 스크립트·실행 권한 비트)을 쓰는 테스트는 전처럼 건너뛴다. 계약 금지 문자 파일 이름 테스트는
  NTFS가 거부하는 C0 제어 문자 이름만 Windows에서 빼고 NTFS가 받는 이름(NEL·DEL, U+2028/2029)으로 검사한다(전에는 이름 하나를
  못 만들면 테스트 전체를 건너뛰어 Windows에서는 아무것도 검사하지 않았다). Windows 잡은 Typecheck(`mypy`)도 돈다:
  `os.O_DIRECTORY`·`os.O_NOFOLLOW`·`os.set_blocking`을 쓰는 곳을 `sys.platform` 분기 안에 두어(실행 결과는 같다) Windows의
  mypy가 없는 속성으로 보지 않는다. 심볼릭 링크
  테스트는 권한 없는 Windows에서만 건너뛰고(POSIX에서 링크를 못 만들면 실패로 드러난다), Windows CI는
  `PYTHOGRAPH_REQUIRE_SYMLINKS=1`로 링크를 만들 수 없으면 테스트를 시작하지 않는다. `change-impact` 문서에 Git의 작업 트리
  변환(줄바꿈·`ident`·smudge filter·`working-tree-encoding`)이 작업 트리 비교에서 과다 선택과 순회 잘림을 만들 수 있다는 점을
  적었다.

### Security

- Python 3.13까지 조작한 소스 한 줄(문자열 주석 포함)로 C 스택을 넘겨 프로세스가 출력 없이 죽을 수 있었다(Windows "fatal
  exception: stack overflow", POSIX SIGSEGV 139, macOS SIGBUS). schema·graph·routes·change-impact 모두 해당하고 0.3.1도
  같다. Windows `python.exe`의 주 스레드 스택은 2,000,000 B(Linux·macOS 기본 8 MiB)라 Windows에서 먼저 드러났다. 3.13까지의
  파서는 깊이를 MAXSTACK(약 6,000단) 수로만 막고 남은 C 스택은 보지 않는다(3.14부터 본다). 실측은 Linux이고 빌드를
  적었다(CI의 uv 독립 빌드는 배포판 빌드보다 25–45% 더 쓴다).
  - 3.10: 왼쪽 결합 사슬(`a + a + …`, `x.f().f()…`, `x[0][0]…`)을 파이썬 객체로 바꾸는 `ast2obj`에 깊이 검사가 없어 한
    단계에 약 64 B를 쓴다(3.10.20 실측: 1 MiB 스택은 약 1.6만, 2,000,000 B는 약 3.2만 단계에서 죽는다).
  - 3.10·3.11: f-string 치환 필드마다 새 파서가 깊이 한도와 괄호 200단 한도를 다시 센다. 오른쪽 재귀(`~`·`not`·단항
    `-`·`lambda`·조건식·`**`)나 괄호를 f-string 4단(따옴표 네 종류)에 겹치면 파서 다섯이 쌓인다(조건식 최악 3.10.20
    4,656 KiB, uv 3.11.15 7,424 KiB). 여는 괄호 하나가 약 2 KiB(짝을 맞춘 식은 글자당 약 1 KiB)라 2,319자로 약 2 MiB가
    들었다(3.10.20).
  - 3.11: `ast2obj`의 깊이 한도가 재귀 한도의 3배 단계라, 재귀 한도를 올린 호출자에서는 긴 사슬이 고정 크기 스택을 넘긴다.
  - 3.12·3.13: 파서 하나가 한도 가까이 가면 넘칠 수 있다. `~` 5,967개 식은 3.13.18에서 파싱에 768 KiB, 같은 스레드에서
    트리까지 해제하면 1,264 KiB가 들었고, macOS 3.13은 `~` 5,900개를 f-string 셋에 겹친 식을 1 MiB 스레드에서 파싱하다
    죽었다. 3.13의 trashcan은 C 재귀 한도(약 1만 단, Windows 3,000)에 거의 닿을 때까지 해제를 미루지 않는다.
  이제 CLI 명령의 계산은 어떤 허용 소스라도 그 자리에서 파싱할 크기의 스레드 하나에서 돌고(3.10 65 MiB, 3.11 24 MiB, 3.12·3.13
  8 MiB, 3.14 이상은 스레드 없이 주 스레드), 출력·오류 쓰기는 주 스레드에서 한다. 종료 코드는 전과 같다. Ctrl+C는 계산
  스레드에 멈추라고 요청하고(협조적 취소, 다른 스레드에 예외를 넣지 않는다), 계산 스레드는 파일 하나를 파싱하기 전, 디렉터리
  하나를 열거하기 전, 정의·모듈 하나를 분석하기 전, 정점 하나를 쓰기 전, change-impact가 파일 하나를 캡처하거나
  사본에 쓰기 전, git 대기와 `--roots-from`
  읽기(경로·FIFO·`/dev/stdin`·`-` 모두 데몬 스레드에서 열고 읽는다. 데몬 스레드를 막은 인터프리터에서는 0.3.1처럼 그
  자리에서 읽는다)의 0.1초 조각마다 그 요청을 보고 `with`·`finally`(change-impact 임시 사본 지우기, git 자식 죽이고
  거두기)를 풀며 주 스레드는 KeyboardInterrupt로 끝난다. revision 조회의 git 대기는 0.3.1처럼 POSIX에서 스레드를 만들지
  않는다(`communicate`를 조각으로 나눠 부른다). GIL을 쥔 C 호출(큰
  파일의 파싱, 큰 힙의 순환 GC: 3.13 표준 라이브러리 코퍼스에서 최대 약 12초)은 끝날 때까지 Ctrl+C를 받는 일조차
  늦추고(0.3.1과 같다), 그 뒤 주 스레드는 다음 확인 자리까지 최대 20초를 기다린다(GIL을 놓고 막힌 호출에만 쓰인다). 두 번째
  Ctrl+C는 기다리지 않는다. 큰 프로젝트에서는 그 뒤 인터프리터의 마지막 가비지 컬렉션이 분석이 남긴 객체를 훑느라 더
  걸린다(3.13 표준 라이브러리 코퍼스 후반에서 8–10초, 0.3.1은 17–21초). 두 번째 Ctrl+C나 SIGTERM은 change-impact의
  `pythograph-change-*` 사본을 남길 수 있다 (0.3.1과 같다). 쓰는 중의 Ctrl+C는 전처럼 쓰기를 끊는다. 주 스레드는 0.1초마다
  깨어나 기다려 Windows에서도 Ctrl+C를 받는다(Windows는 테스트로 확인하지 못했다). 신호를 받는 스레드의 기다림은
  `threading.Event`가 아니라 C 수준 잠금이라 신호 처리기의 예외가 어디에 떨어져도 멈춰 서지 않고, 계산 스레드가 결과를 알리지
  못하고 죽으면 주 스레드가 알아채 2로 끝난다. 오류를 알리다 다시 난 오류(MemoryError 등)와 닫힌 표준 스트림도 예약된 1이
  아니라 2(닫힌 표준 입력의 `--roots-from -`은 64)다. 분석 대상 소스의 컴파일 경고(3.12부터 잘못된 이스케이프의 SyntaxWarning,
  3.10·3.11은 DeprecationWarning)는 내지 않는다: 3.12 이상에서 그 줄을 비밀 값까지 표준 오류에 썼고(0.3.1도 같다),
  `-W error::SyntaxWarning`이면 그 파일을 읽지 못한 것으로 셌다. 파서에는 고정 파일 이름 `<pythograph-source>`를 주고 그
  이름의 경고만 무시하는 필터 하나를 import할 때 건다(호스트가 나중에 넣은 필터가 앞선다). 라이브러리로 부른 스레드에서는
  3.13까지 128자를 넘는 소스, 3.10의 긴 사슬(사슬 추정치: 파일 전체의 사슬 문자 수가 5만 이하면 그 수(문자열 안 포함), 넘으면
  가장 긴 논리 줄의 사슬 토큰 수가 2,000 초과), 3.10·3.11에서 f-string이 있을 수 있는 소스(길이와 무관)를 스레드에서 파싱하고
  바로 합류한다(데몬 스레드를 막은 3.12 이상 격리 하위 인터프리터에서만 데몬이 아니다: 표준 라이브러리 `Thread.start` 안에
  닿은 Ctrl+C가 새 스레드를 멈춰 세워도 종료를 막지 않게 한다). 끝난 파싱 스레드는 표준 라이브러리의 끝난 스레드
  집합(`threading._dangling`)에서 스스로 빠져, 부른 쪽에서 약한 참조 콜백이 돌다 Ctrl+C를 버리지 않는다(`parse_annotation`
  반복 3.12에서 150번 중 2번 → 0번, 0.3.1과 같다). 스택은 기본 8 MiB, 3.10 긴 사슬은 토큰당 1 KiB, 3.11은 `ast2obj` 어림(재귀
  한도 × 3 단계와, 사슬 문자 수에 파서 몫 6,000단(f-string이 있으면 다섯)을 더한 것 중 작은 쪽 × 256 B) 중 큰 것에 f-string 몫
  16 MiB를 더한다 (1 MiB 배수. macOS는 페이지 배수가 아닌 스택을 거부한다). 상한(깊이·노드 수)을 넘는 트리는 파싱한 스레드에서
  버린다. 128자 이하에서 가장 비싼 식(닫지 않은 여는 괄호)은 uv 3.11.15에서 348 KiB(다른 빌드 240–304 KiB)라 2배를 두어도 1
  MiB 스레드에 들어간다(256자였다면 544 KiB). 3.13까지 결과는 같다: 깊은 모듈은 `source nesting too deep to parse`, 넓지만
  얕은 줄은 그대로 분석하며, 각 버전 파서의 실패(3.12 이상의 괄호 한도 문법 오류 등)도 그대로다. 3.14는 파서가 스택을 직접
  보므로 부른 쪽 스택이 아주 작으면(256 KiB 이하) 문법 오류인 소스의 이유가 중첩 이유로 바뀔 수 있다(파싱 여부는 같고
  0.3.1과도 같다). 3.11에서 깊이 약 2,950단을 넘으면서 노드도 100만 개를 넘는 조작 파일의 이유(깊이와 노드 수)는 파싱할 때의
  파이썬 호출 깊이에 달려 있어, 라이브러리 호출에서는 부른 쪽과 무관해졌고 CLI에서는 명령마다 일정하지만 0.3.1과 다를 수 있다.
  필요한 스레드를 만들 수 없으면(스레드 없는 빌드, 3.10·3.11 격리 하위 인터프리터, 빠듯한 `ulimit -v` 같은 자원 부족) 다음
  소스만 0.3.1처럼 부른 스레드에서 파싱하지 않고 모듈이면 `could not start a parser thread with a large enough stack` 이유의
  읽지 못한 소스, 주석이면 모르는 주석으로 센다: 3.10에서 사슬 토큰이 2,000개 넘는 논리 줄이 있는 소스, 3.10·3.11에서 치환
  필드의 식(형식 지정 안의 필드 포함)에 f-string 리터럴이 든 소스(토큰으로 나눌 수 없는 소스, 파서가 거부하는 필드부터
  f-string 시작이 보이는 소스도), 3.11에서 `ast2obj` 어림이 8 MiB를 넘는 논리 줄이 있는 소스(재귀 한도 10,923 이상에서
  f-string이 있을 수 있으면 그 줄의 사슬 토큰 2,769개, 없으면 26,769개부터), 주 스레드가 아닌 스레드에서 부른 128자 넘는 소스.
  논리 줄은 파서처럼 `\n`·`\r\n`·홀로 선 `\r`에서 끝난다. 나머지는 0.3.1처럼 기다리지 않고 부른 스레드에서 파싱한다. 이 규칙은
  주 스레드를 8 MiB로 보므로 Windows `python.exe` 주 스레드(2,000,000 B)나 `ulimit -s`를 줄인 환경에서는 0.3.1처럼 규칙 안의
  소스도 프로세스를 죽일 수 있다(재귀 한도 1만인 3.11의 2만 5천 항 사슬을 `ulimit -s 1953`으로 흉내 내 확인했다. Windows에서는
  확인하지 못했다). 3.11에서 f-string 몫까지 더해 어림한 스택이 255 MiB(Windows가 받는 최대 아래)를 넘으면(사슬 토큰 약 100만
  개 넘는 논리 줄. 묶음·표시 괄호도 세므로 한 줄에 괄호가 100만 개 넘는 평평한 리터럴도 해당) 3.10의 사슬 상한처럼 파싱하지
  않고 중첩 이유로 센다. 스택 크기 설정(`threading.stack_size`)은 프로세스 전체 설정이라, pythograph는 자기 스택 크기 바꾸기를
  잠금으로 직렬화하고 스레드를 시작하는 순간에만 바꾸고 되돌린다. 호스트가 그 순간 만든 스레드는 그 크기를 받을 수 있다. CLI
  명령 스레드는 스택(Windows에서는 커밋)과 glibc에서는 malloc 아레나를 더 쓰므로 빠듯한 `RLIMIT_AS`에서는 0.3.1보다 먼저
  MemoryError (종료 2)가 난다. 파싱 밖의 분석 재귀는 별개다: 3.10은 깊이 128 분석에 약 560 KiB(256자 임계에서 잰 가장 비싼
  문자열 주석과 겹치면 약 800 KiB, 128자 임계에서는 그 이하)를 쓰므로 라이브러리로 부르는 스레드에는 1 MiB 이상을 준다.

## [0.3.1] - 2026-11-03

- Preserve imported DRF router aliases and module attributes, while conditional or externally mutated router state stays opaque. Execute the vendored SQL relation conformance cases and include scripts in Ruff checks.

### Fixed

- 다른 모듈에서 가져온 DRF 라우터의 `router.urls`를 정적으로 해석한다. import 이후의
  외부 등록 변경과 순환 import는 확정 경로로 추측하지 않고 기존 한계 보고를 유지한다.
- 그래프 파서 진단이 `requires-python`의 흔한 형식(`>=3.11,<4`, `~=3.11`, `>3.10`, `==3.11.*`)에서도 하한을 읽어
  `runtime-below-minimum`·`minimum-not-newer`를 판정한다. 전에는 문자열 전체가 `>=숫자버전` 하나일 때만 읽고 나머지는
  `not-evaluated`였다. 상한은 실행 버전과 비교하지 않는다. 상한이 하한과 겹치지 않아 만족할 수 없는 요구(`>=3.10,<3.9`),
  실행 버전이 `!=` 조건에 걸리는 경우, 사전 릴리스·epoch·로컬 버전처럼 읽지 않는 조건이 있는 경우는 계속
  `not-evaluated`다. 상태 값 집합과 사실·`graphRevision`은 바뀌지 않는다.

- 그래프 누락 진단에 정점 대상·추가 테스트 문맥·전체 파싱 시도의 분모와 이유를 구분한
  `statistics.sourceAnalysis`를 더한다. `unparsed-files:`와 `supplemental-test-files:`는 배타적인 범위이며
  `source-budget:`는 두 범위와 겹칠 수 있는 실행 전체 예산 실패 수다. 기존 `unparsedFiles`·64 MiB 상한·그래프 사실과
  `graphRevision`은 유지한다. 실제 파서 거부가 있으면 실행 Python과 정식 프로젝트 최소 버전을 함께 진단하며,
  새 문법을 소스 자체의 문법 오류로 단정하거나 미지원 런타임의 분석을 지원 완료로 판정하지 않는다.

### Changed

- `schema`가 모듈마다 구문 트리를 한 번만 펼쳐 Django·SQLAlchemy 사용, SQL 텍스트, docstring·import 판독이 함께 쓴다.
  전에는 판독기마다 같은 트리를 따로 `ast.walk`해 사용 판독 단계에서 모듈 하나를 최대 일곱 번 훑었다
  (netbox `schema` 중앙값 4.64 → 3.58 s, 최대 RSS 약 279 MiB로 같음). 출력은 같다.
- Python 3.14를 CI와 릴리스 검증(ubuntu)에 더하고 패키지 분류자에 `Programming Language :: Python :: 3.14`를 싣는다.
  분석 대상 코드는 실행 중인 인터프리터의 `ast`로 파싱하므로 3.14 문법을 쓰는 프로젝트는 3.14로 실행해야 한다.

## [0.3.0] - 2026-10-24

기존 `impact <id>` 출력은 유지된다.
새 `change-impact` 보고서는 시점별 `traversal`을 분리해 소비하고 전체 출처·한계를 보존해야 한다.

### Added

- `change-impact --project <git-root> --base <commit> [--head <commit>]`: 실제 변경의 before/after 소스를 고정하고
  각 그래프에서 삭제·rename caller와 검토할 호출자·테스트 후보를 따로 계산한다. 내용 해시, 파일 seed 이유,
  미매핑 파일, 준비 비용, 미해석 framework 경로와 깊이/행 제한을 보존하며 안전 판정을 하지 않는다.

### Security

- `graph`·`reach`·`impact`가 `revision`을 읽으려고 실행하는 git이 git 설정(분석 대상 저장소의 `.git/config`와 그
  include, 사용자·시스템 설정)이 정한 filter 드라이버(`clean`·`smudge`·`process`)를 실행하지 않는다. git 호출마다 바로
  앞에서 드라이버 이름을 모아 빈 명령과 `required=false`로 덮고 `log.showSignature`도 끈다. 서브모듈 안에서는 git을
  띄우지 않는다(`git status --ignore-submodules=all`, 인덱스에 서브모듈이 있으면 status를 실행하지 않는다). 드라이버를
  모으지 못하거나 이름에 `=`·제어 문자·UTF-8이 아닌 바이트가 있어 덮을 수 없으면 git 명령을 더 실행하지 않는다. 전에는
  `.git`째 받은 압축본·사본을 분석하면 `git status`가 stat 캐시가 낡은 파일을 다시 읽으며 그 `.git/config`(include와
  서브모듈 저장소 설정 포함)가 정한 filter 명령을 `.gitattributes`·`.git/info/attributes`를 따라 사용자 권한으로
  실행했다. 깨끗한 저장소의 revision 판독은 git 프로세스 2개에서 6개가 된다(파일 314개 클론에서 중앙값 32 → 69 ms).
  무엇을 덮고 무엇을 여전히 신뢰하는지는 README Security(보안) 절에 있다.
- 같은 git이 부분 clone(promisor 원격)에 빠진 객체를 받아 오는 지연 fetch를 띄우지 않는다. 모든 호출에
  `GIT_NO_LAZY_FETCH=1`을 주고, 같은 설정 조회에 promisor 키(`extensions.partialClone`, `remote.<이름>.promisor`·
  `partialCloneFilter`)가 보이면 설정 조회가 아닌 호출에 `--no-lazy-fetch`도 붙인다. 둘 다 git 2.45부터 있고, 옛 git은
  변수를 무시하지만 옵션은 시작 전에 거부하므로 그런 저장소를 읽지 않는다. 전에는 `.git`째 받은 부분 clone에서
  `git status`가 빠진 객체를 만나면 그 fetch가 `remote.<이름>.uploadpack`·`core.sshCommand` 같은 원격 설정의 명령을
  사용자 권한으로 실행했고, filter 덮기·서브모듈 정책으로는 막히지 않았다.

### Fixed

- 변경 캡처의 임시 디렉터리는 raw 경로 prefix와 실제 디렉터리 신원을 대조하고 파일·새 디렉터리를 exclusive로
  만든다. case·Unicode 별칭으로 서로 다른 Git 경로가 합쳐지면 부분 JSON 없이 입력 실패로 끝내며, 별개 경로인
  파일 시스템에서는 유지한다. Git 선택 범위와 일반 순회의 차이·ignored 미추적 writer의 `bound` 가정을 명시했다.
- 변경 분석의 테스트 후보가 공통 경로 정책을 따르고 두 내부 순회의 `project`가 원래 프로젝트의 POSIX realpath를
  보존한다. 임시 디렉터리 신원을 쓰지 않는다.
- 캡처에서 제외한 링크·gitlink·비정규 입력과 실제 삭제의 경로·사유를 보존한다. 소스 누락을 새 스캔에서 잊어 모듈
  수준 호출을 `bound`로 승격하지 않고, 직접 호출·닫힌 지역 흐름·문서 링크만 있는 정상 입력의 사실은 유지한다.
- 작업 파일도 기존 Project의 nofollow·dir-fd·nonblock·fstat 검사로 읽고, 캡처 Git의 설정 조회와 본 명령 출력은
  stdout·stderr 합산 예산을 읽는 중 적용한다. 실패·시간 초과를 일반 성공으로 바꾸지 않는다.

- `graph`·`reach`·`impact`가 `revision`용 git을 PATH의 절대 경로 항목에서만 찾아 그 절대 경로로 실행한다. 빈·상대
  PATH 항목, 프로젝트 안, 현재 디렉터리에 바로 있는 git(Windows에서 현재 디렉터리의 `git.exe` 포함)은 실행하지 않고,
  찾지 못하면 `revision`을 생략한다. 프로젝트·현재 디렉터리는 파일 신원(장치·inode)으로 비교해 대소문자·유니코드
  정규화만 다른 PATH 철자(macOS 기본 APFS)도 막는다. 분석 대상 저장소에 심은 git이 실행될 수 있던 문제다.

- 구문 트리 중첩이 상한(graph·reach·impact 128단, routes·schema 256단)을 넘는 모듈(긴 연산자·속성·호출·첨자 사슬,
  긴 `elif`)은 분석하지 않고 파싱 실패와 같은 한계(graph `unparsed-files:`, routes `route-coverage:`·
  `route-call-coverage:`, schema `unreadable-sources:`)로 남긴다. 그런 파일 하나 때문에 명령 전체가 내부
  오류(RecursionError, 종료 2)와 빈 출력으로 끝나던 문제다. graph 계열은 깊이 약 190부터, routes·schema는 재귀가 얕아
  약 500(client)~1,000(URLconf·설정 사슬)부터 끝났으므로 상한을 명령마다 따로 둔다.
- Python 3.10에서는 한 논리 줄의 사슬 토큰(이항 연산자·`.`·`(`·`[`)이 5만 개를 넘는 모듈을 파싱 전에 같은 파싱
  실패로 거른다. f-string 치환 필드 안의 사슬(`f"{a+a+…}"`, 그런 문자열 주석 포함)도 그 줄에 더해 센다. `ast.parse`가
  세그폴트해 종료 코드 139와 빈 출력으로 끝나던 문제다. 얕은 한 줄 목록이라도 사슬 토큰이 5만 개를 넘으면 함께
  걸러진다.
- 문자열 주석 파싱을 한 함수로 모아, NUL이 든 주석(3.10)·아주 긴 주석에서 schema가, 깊은 `"X | None | …"` 주석에서
  graph·`routes --role client`가 내부 오류로 끝나던 문제를 고친다. 그런 주석은 모르는 주석으로 본다.
- 50단보다 깊게 중첩된 `re_path`·변환기 정규식은 변환하지 않고 dynamic 사실과 `route-coverage:` 한계로 낸다. 깊게
  중첩된 정규식 하나로 `routes --role server` 전체가 내부 오류(종료 2)로 끝나던 문제다.

- 이름(디렉터리 성분 포함)에 교환 형식이 금지하는 문자(NEL을 포함한 C0·C1 제어 문자, U+2028/U+2029)가 든 파이썬
  파일은 분석하지 않고 한계(graph `scan-incomplete:`, routes `route-coverage:`·`route-call-coverage:`, schema
  `unreadable-sources:`)로 센다. 그런 이름이 `symbol.usr`·`location.path`에 실려 isthmus가 문서 전체를 거부하던 문제다.
- 짝 없는 서러게이트가 든 dynamic 라우트 원문과 정규식 `pattern`, 제어 문자가 든 `pattern`을 싣지 않는다. 출력
  쓰기가 UnicodeEncodeError로 종료 2와 빈 출력이 되거나 isthmus가 `paramConstraints`로 문서를 거부하던 문제다. 그래도
  UTF-8로 쓸 수 없는 문서는 원인(짝 없는 서러게이트)을 밝히고 종료 2로 끝나며, 래퍼 선언 텍스트의 서러게이트는 선언
  오류(64)다.
- `routes --role server`가 교환 형식의 method 집합(GET·HEAD·POST·PUT·PATCH·DELETE·OPTIONS·TRACE) 밖 동사(Flask
  `methods`, Django `http_method_names`, viewset 매핑, `require_http_methods`·`api_view`·`@action`의 `PURGE`·`PROPFIND`
  등)를 route-decl로 내지 않고 그 등록의 `route-coverage:` 한계로 남긴다. 템플릿을 증명한 등록이면 그 템플릿 스코프를
  싣고, `ANY`로 바꾸지 않는다. 동사 하나 때문에 isthmus가 서버 문서 전체를 입력 오류(종료 2)로 거부하던 문제다.
- `routes --role client`가 래퍼 선언의 `service`가 `--service`와 다른 사실을 내면 문서 수준 `service`를 싣지 않는다
  (사실마다의 service는 그대로다). 문서 값과 사실 값이 갈려 isthmus가 문서 전체를 입력 오류(종료 2)로 거부하던 문제다.
- Flask 규칙의 템플릿 펼침이 16개를 넘으면(`any()` 곱, 큰 `any()`, 빈 값 변형) Django와 같이
  `route-template-expansion-capped:`로 센다(전에는 `route-coverage:`).

- `routes --role client`가 `globals()`(어느 범위든)·모듈 수준 `vars()`·`locals()`를 부르는 모듈의 이름과, 수신자를
  모르는 같은 이름의 속성 대입(`sys.modules[__name__].X = …`)이 있는 이름을 URL 상수로 치환하지 않는다(graph와 같은
  판정). 런타임에 바뀌는 base URL이 정적 `root`·`authority` 사실로 나가던 문제다.
- 디렉터리 순회가 소스를 가릴 수 있는 이름의 심볼릭 링크(끊어진 것을 포함한 `*.py` 이름, 확장자가 없고 순회가
  건너뛰지 않는 이름)만 한계로 센다. `CLAUDE.md -> AGENTS.md`·`README.md`·`.venv` 같은 링크 하나가 스코프 없는 한계가
  되어 isthmus가 그 문서의 `route-call-without-decl`·`route-method-mismatch` 진단을 모두 완화하고 graph `bound` 닫힌
  세계 증명을 막던 문제다. 링크 대상에는 접근하지 않아, 분석 머신에 어떤 경로가 있는지가 한계 수로 드러나지 않는다.

- `routes --role client --wrappers`가 선언 파일을 일반 파일이나 파이프일 때만 열고 최대 4 MiB + 1바이트만 읽는다.
  파일 전체를 읽은 뒤 자르던 탓에 큰 파일·`/dev/zero` 링크가 상한과 무관하게 메모리를 쓰고, 쓰는 쪽이 없는 FIFO는
  명령을 멈추던 문제다. 디렉터리·장치는 내용을 읽지 않고 2로 끝난다(마지막 링크는 지금처럼 따라간다). 파이프(셸
  프로세스 치환 `<(…)`)는 지금처럼 읽고, 쓰는 쪽이 없는 FIFO는 기다리지 않고 빈 입력으로 읽는다.
  `reach`·`impact --roots-from`의 파일도 같은 규칙이다(일반 파일·파이프가 아니면 64).
- `requirements*.txt`·`requirements/*.txt`를 찾는 디렉터리 열거도 순회 항목 상한(200,000개)을 지킨다. 넘친
  디렉터리는 일부만 고르지 않고 요구 파일을 읽지 않는다.

- 같은 상수를 여러 번 참조하는 f-string·`+`·목록 사슬(`B = f"{A}{A}…"`)을 한 번만 펼치고, 이렇게 만든 값이 64 KiB
  (클라이언트 URL은 조각 4,096개)를 넘으면 모르는 값으로 본다. 수백 바이트 모듈 하나로 schema·routes가 수 초~수 분과
  수백 MiB를 쓰던 문제다. 상한을 넘은 SQL 텍스트는 `skipped-sql-literals:` 한계로 센다.
- 8 KiB(템플릿 상한의 4배)보다 긴 라우트 원문(슬래시를 합친 Flask 규칙, include 접두사까지 이은 Django 경로)과,
  그보다 짧아도 리터럴 글자(Flask 변환기 밖 글자, Django `path()` 변환기 자리 밖 글자와 `re_path` 묶음 밖 리터럴)만으로
  템플릿 상한(2,048자)을 넘는 경로는 변환하지 않고 너무 긴 템플릿과 같은 dynamic 사실로 낸다. 나머지 변환(Flask
  규칙·변환기 인자, Django 변환기 자리·정규식 토큰열)은 원문 길이에 선형으로 만든다. 수십 KB 경로 하나로, 또는 긴
  상수를 경로마다 재사용한(`path(BIG + "eN/")`) 수 KB 모듈 하나로 `routes --role server`가 수십 초~수 시간을 쓰던
  문제다.
- 경로 파라미터의 종류(`int`·`slug` 등)를 정할 때 문자 집합마다 ASCII 판정을 한 번만 한다. 같은 변환기를 수백 번
  쓰는 경로(`<int:p0>/<int:p1>/…`)에서 파라미터마다 128자를 다시 맞춰 봐서 8 KiB 경로 하나에 약 28 ms(이제 약
  10 ms)가 들던 문제다. 출력은 같다.
- 버전 선언(`requirements*.txt`·잠금 파일·`pyproject.toml`·`Pipfile`·`setup.cfg`)과 graph 라이브러리 판정의
  `pyproject.toml` 표 머리를 읽는 정규식을 입력 길이에 선형으로 바꾼다. 긴 공백·빈 줄·닫히지 않은 괄호가 든 선언
  파일 하나로 schema·routes·graph·reach·impact가 수 시간 멈출 수 있던 문제다. PEP 508·TOML에 맞는 선언의 결과는 같다.
- 대문자 SQL 리터럴과 SQL 인자의 관계 스캔·DB-API 파라미터 치환을 리터럴 길이에 선형으로 만든다. 수십 KB 리터럴
  하나로 schema가 수 초~수십 초(4 MiB면 수 시간)를 쓰던 문제다. 출력은 같다.
- 같은 부모를 여러 경로로 물려받는 다이아몬드 상속 격자를 (클래스, 깊이)마다 한 번만 편다(뷰 클래스 분석, SQLAlchemy
  매핑 해석). 1 KB 남짓한 모듈 하나로 graph·schema·routes가 깊이 20에서 수십 초를 쓰고 상속 깊이 상한(32)에 닿으면
  끝나지 않던 문제다. 출력은 같다. 파이썬으로 만들 수 없는 촘촘한 정적 상속 순환 때문에 같은 클래스를 1,024번 넘게
  다시 펴야 하면 남은 기반을 모르는 기반으로 본다.
- `routes --role server`가 서로(또는 자기)를 등록한 Flask 블루프린트의 순환을 닫는 등록을 따라가지 않고
  `route-coverage:` 한계로 센다. 순환 하나로 내부 오류(RecursionError, 종료 2)와 빈 출력으로 끝나던 문제다. 같은
  블루프린트를 여러 경로로 등록한 격자는 계약 동사 사실이 100,000개를 넘는 순간 멈춰 같은 사실 상한 오류를 빨리
  내고, 하위 등록이 200,000개를 넘으면 `route-coverage:` 한계와 함께 멈춘다(규칙 없는 격자가 끝나지 않던 문제).

- 모듈 이름 해석 결과를 한 실행 안에서 기억한다. `manage.py`가 여러 개(모두 모듈 루트)인 저장소에서 같은 외부
  이름을 찾을 때마다 루트 수 × 후보 2개의 성분별 lstat을 되풀이하던 문제다(합성 6서비스 monorepo에서 schema
  17.1 → 1.6 s, graph 10.2 → 1.6 s). 출력은 같다.
- 모듈 이름을 풀 때 모듈 루트(`manage.py`가 있는 디렉터리)마다 항목 이름을 한 번만 읽어, 이름의 첫 성분이 없는
  루트에서는 후보 경로를 lstat하지 않는다. 파일마다 모듈 이름을 정할 때와 graph가 import마다 루트의 테스트 디렉터리
  판정을 할 때도 루트 전부를 다시 훑지 않는다. 항목 비교는 대소문자·유니코드 정규화를 무시하므로(macOS 기본 APFS가 같은
  항목으로 찾는 철자를 거르지 않는다) 해석 결과와 링크 수는 같다. 전에는 빈 `manage.py`만 늘려도 고유 이름마다 모든
  루트를 검사해 명령이 루트 수에 비례해 느려졌다(graph, 고유 이름 400개·루트 256개 5.07 → 0.21 s). 출력은 같다.
- graph가 클래스 수준 대입을 클래스마다 한 번만 모은다. 메서드만 있는 클래스를 MRO 조회마다 다시 훑던 문제다. 출력은
  같다.
- schema의 Django 모델·SQLAlchemy 매핑 선언 단계가 모듈마다 자기 모듈의 모델·테이블만 본다. 모듈마다 전체 모델을
  훑어 모듈 수 × 모델 수가 들던 문제다(합성 앱 800개에서 6.8 → 4.9 s). 출력은 같다.
- Flask 앱 팩토리 안 `add_url_rule(view_func=지역 함수)`가 등록마다 모듈 구문 트리 전체를 걷지 않는다(등록 4,000개
  9.5 → 0.35 s). 출력은 같다.

- `bound` 값 흐름이 같은 이름의 속성 쓰기를 이름마다 한 번만 수신자별로 나눠 둔다. 전에는 질의마다 같은 이름 쓰기
  전체를 다시 판정해, `self.repo = repo`를 쓰고 `self.repo.save()`를 부르는 평범한 클래스(또는 같은 이름 모듈 전역을
  부르는 모듈)가 N개면 `graph`·`reach`·`impact`가 N의 제곱으로 느려졌다(합성 서비스 클래스 4,000개에서 `graph` 약
  12초 → 2초). 출력은 같다.

- `reach`·`impact`의 다중 root 전파가 정점마다 자기 자신이 아닌 가장 작은 root 65개만 보고 전파 중단을 판정한다.
  전에는 전파마다 허브 정점의 기록 전체를 다시 세어 root가 1천~1만 개일 때 순회가 몇 배 느렸다(sympy 사본 root
  1만 개 `impact` 약 29초 → 20초). 출력은 같다.

### Changed

- CI와 릴리스 빌드가 hatchling과 그 의존성의 버전·해시를 고정한 `build-constraints.txt`를 `--require-hashes`로
  쓰고, setup-uv의 uv를 0.12.17로 고정한다. 태그 시점의 PyPI 최신 빌드 백엔드가 게시물에 들어가지 않게 하기
  위해서다. 다시 만드는 절차는 `RELEASING.md` "빌드 도구 고정"에 있다.

- `graph`·`reach`·`impact`: git-lfs처럼 filter로 정규화되던 파일은 git stat 캐시가 낡으면(복사·압축 해제한 트리, touch한
  파일) 작업 트리를 바뀐 것으로 보고 `revision`을 싣지 않는다. 확인하지 못한 깨끗한 `HEAD`를 주장하지 않기 위해서다.
  서브모듈이 있는 작업 트리와 덮을 수 없는 filter 드라이버 이름이 있는 저장소는 `revision`을 싣지 않고, 스냅샷과 순회
  문서의 `limitations` 끝에 `revision-unverified:` 한계로 이유를 단다. 도움말의 `--revision` 기본값 설명에 서브모듈
  조건을 더했다. 부분 clone은 이미 있는 객체로만 읽어, 작업 트리를 확인하는 데 빠진 객체가 필요하거나 git이 2.45보다
  오래되면 `revision`을 싣지 않고 같은 `revision-unverified:` 한계를 단다. 이런 트리에서 `revision`이 필요하면
  `--revision`으로 준다.

- routes·schema가 증명하지 못한 모듈 상수를 평가하지 않는다. 묶음 규칙은 graph·`routes --role client`와 같아, 모듈
  수준에서 두 번 이상 묶이거나(`+=`, 두 번째 대입, 반복 변수, import), `if`·`try`·`for`·`while`·`with`·`match` 블록
  안에서 묶이거나, 함수가 `global`로 선언하거나, `globals()`(모듈 수준 `vars()`·`locals()`)를 부르는 모듈에 있는 이름은
  모르는 값이다. 여기에 더해 모듈 어디서든 제자리에서 바뀌는 이름(`INSTALLED_APPS.append(...)`, `NAME[k] = ...`)도
  모르는 값으로 보고, import·star import·모듈 별칭으로 거쳐 가는 모든 모듈의 묶음을 본다. 그 값으로 만든 경로는
  `dynamic`, method 목록은 아는 method나 `ANY`와 템플릿 스코프의 `route-coverage:`, 조건부 `FORCE_SCRIPT_NAME`은 `base`
  앵커와 `unresolved-route-prefix:`, 그렇게 바뀌는 `INSTALLED_APPS`는 `framework-provided-routes:` 한계("INSTALLED_APPS
  could not be read …"), 테이블 이름은 `dynamic` 사실과 `dynamic-relation-names:`, `execute()`에 넘긴 SQL 상수는
  `unresolved-sql-arguments:`가 된다. schema는 그런 이름이 가리키는 Core `Table` 객체(`select(users)`,
  `__table__ = users`, `secondary=users`)도 테이블로 풀지 않고 같은 dynamic 사실로 낸다. `routes --role server`는 그런
  이름에 묶인 Flask 앱·블루프린트에 단 규칙과 그 이름을 거친 블루프린트 등록을 `base` 앵커와
  `unresolved-route-prefix:`로 내고(`bp = Blueprint(…, url_prefix="/api")` 뒤 `if V2: bp = Blueprint(…)`), 그런
  앱의 정적 파일은 스코프 없는 `framework-provided-routes:`로 둔다(함수 안 지역 이름은 판정하지 않는다). 전에는 마지막
  무조건 대입을 상수로 써 `/api/users/` 같은 거짓 정적 경로·method·테이블 이름을 내거나, `INSTALLED_APPS`에 더한
  staticfiles·DRF 앱과 `FORCE_SCRIPT_NAME`의 한계를 빠뜨렸고, Flask는 마지막으로 만든 객체의 접두사로 `/v2/users`를
  한계 없는 root 경로로 냈다.
- schema: SQL 텍스트 관계 추출이 같은 문장(비인용 `;`로 나뉜다)의 CTE 이름인 한정자 없는 피연산자, 함수 인자 안 `FROM`의
  피연산자(`EXTRACT(YEAR FROM created_at)`·`TRIM`·`SUBSTRING` 등. 그 안의 하위 질의는 그대로 관계다),
  `IS [NOT] DISTINCT FROM`의 피연산자를 relation-use로 내지 않고, 그 자리의 플레이스홀더도 dynamic
  사실·`dynamic-relation-names:` 수로 세지 않는다(persistence 생산자 계열 공통 사례 14개). 전에는 이 이름을 정적
  relation-use로 내 isthmus가 완전한 카탈로그와 맞출 때 거짓 `relation-use-without-decl` error를 냈다. 규칙을 문구
  그대로 적용하므로 실제 테이블과 이름이 같은 CTE는 같은 문장의 그 테이블 사용(CTE 본문이 읽는 테이블, `INSERT INTO`
  대상)도 가리고, 절 단어가 아닌 이름 뒤 괄호 속 DML의 `FROM`(`COPY (DELETE FROM t …)`)은 함수 인자로 읽는다.

- `manage.py` 디렉터리가 256개를 넘으면 (깊이, 경로) 순으로 얕은 256개만 모듈 루트로 쓰고, 나머지 디렉터리에서만 풀리는
  import는 외부로 본다. 쓰지 않은 디렉터리 수는 graph `scan-incomplete:`(닫힌 세계 `bound` 증명도 막는다), routes
  `route-coverage:`·`route-call-coverage:`, schema `scan-truncated:` 한계로 남기고 종료 0으로 계속한다. 모든 루트에 같은
  첫 성분을 두는 조작 입력도 이름당 비용이 루트 256개분으로 묶인다(graph, 고유 이름 400개, 루트 1,024개 23.8 → 6.3 s,
  4,096개 94.3 → 8.0 s).
- graph·reach·impact·routes·schema: 한 실행이 파싱하는 파이썬 소스를 모두 합쳐 64 MiB(파싱에 성공한 모듈만 센다)로
  묶는다. 합이 이를 넘게 할 모듈은 파싱하지 않고 graph `unparsed-files:`(이유 줄을 따로 싣고 닫힌 세계 `bound` 증명도
  막는다), routes `route-coverage:`·`route-call-coverage:`, schema `unreadable-sources:` 한계에 "the run's total parsed
  source would exceed its 64 MiB budget; pass a narrower --project"로 남기고 나머지로 성공한다. 명령마다 파싱 순서가
  정해져 있어 같은 입력이면 같은 모듈이 빠진다. 전에는 파일당 4 MiB 상한만 있어 파싱한 구문 트리가 파일 수만큼 끝없이
  쌓였다. 보통 코드는 이 예산을 다 채워도 최대 RSS가 약 2–4 GB다. 리터럴 위주 소스는 바이트당 약 220–350 B가 남아 예산
  안에서도 15–25 GB가 될 수 있으므로, README가 신뢰하지 않는 저장소는 OS 메모리 제한 아래에서 돌리라고 안내한다.
- graph·reach·impact·routes·schema: 구문 트리 노드(문맥·연산자 잎 포함)가 1,000,000개를 넘는 모듈은 트리를 남기지
  않고 파싱하지 못한 파일과 같은 한계(graph `unparsed-files:`, routes `route-coverage:`·`route-call-coverage:`, schema
  `unreadable-sources:`, 이유 "syntax tree larger than 1,000,000 nodes")로 남기며, 그 모듈은 파싱 총량 예산을 쓰지
  않는다. 설치본·표준 라이브러리의 큰 파일 551개 중 가장 큰 실제 모듈은 약 20만 노드다. 전에는 리스트 리터럴이나
  `x = 1` 줄로 채운 4 MiB 모듈 하나가 예산 안에서 약 280만 노드·0.9 GB를 끝까지 남겨, 그런 파일 몇 개로 메모리가
  고갈됐다(`x = 1` 4 MiB 파일 2개의 graph 3.07 → 2.16 GB·24.5 → 4.5 s, 6개도 2.31 GB). 남은 위험: 노드 상한 아래로
  나눈 리터럴 위주 모듈 여러 개는 아직 예산 안에서 15–25 GB를 쓸 수 있고 pythograph는 이를 막지 않는다. 이를 막을
  실행당 노드 예산이나, 추출 도중 구문 트리를 놓는 구조(지금은 이름 해석이 명령 끝까지 트리를 다시 쓴다)는 아직 정하지
  않았다.
- schema: Flask-SQLAlchemy 2.x 자동 테이블 이름 규칙(`([A-Z]+)(?=[a-z0-9])`)을 1,000자를 넘는 클래스 이름에는 적용하지
  않는다. 2.x가 후보면(2로 선언했거나 한 메이저로 선언하지 않았으면) 그런 클래스의 자동 테이블 이름은 `dynamic` 사실과
  `flask-sqlalchemy-naming-unverified:` 한계(그런 클래스 수와 `__tablename__`을 적으라는 안내)가 되고, 3.x만 후보면
  지금처럼 3.x 규칙으로 짓는다. 전에는 이 정규식의 역추적이 이름 길이의 제곱이라 긴 대문자 클래스 이름 하나로 schema가
  수 초에서 하루 가까이 멈췄다(32,000자 이름 4.78 → 0.07 s). 정규식과 1,000자 이하 이름의 결과는 그대로다.

## [0.2.2] - 2026-10-13 (UTC)

PyPI에 발행했다.

### Fixed

- 같은 검색 루트의 `name.py`와 `name/__init__.py`가 공존하면 Python import와 같이 일반 패키지를 먼저
  선택한다. 가려진 모듈로 향하던 거짓 직접 호출 간선과 실제 패키지 대상의 누락을 바로잡는다.

- 모듈·패키지 이름 해석과 소스·의존성 선언 읽기에서 마지막 파일뿐 아니라 모든 프로젝트 상대 경로 성분의 링크를
  거부한다. Django settings·URLconf 문자열이 링크 부모를 통해 프로젝트 밖 파일의 사실을 가져오던 경계를 바로잡는다.
- 내부를 가리키는 링크와 Windows 디렉터리 junction도 제외하며, 같은 링크는 중복 없이 한계에 센다.
- 지원하는 운영체제에서는 디렉터리 핸들 상대 `O_NOFOLLOW`로 순회·읽기를 고정하고, 읽기 전에 파일 신원을 확인한다.
  링크 교체 경쟁 회귀 테스트와 대체 경로의 원자성 한계를 문서화한다. 분석 대상 코드는 여전히 import·실행하지 않는다.

- 파일 전체를 읽은 뒤 자르던 경로를 제한된 스트림 읽기로 바꿔 4 MiB 상한을 실제 메모리 사용에 적용한다.
- 디렉터리 전체를 정렬하기 전에 순회 항목 상한을 적용한다. 초과 디렉터리는 임의 부분 수확 대신 통째로 제외하고 한계를 남긴다.
- 디렉터리·항목 읽기 실패를 모든 생산자의 한계에 세고, 누락 모듈이 있는데도 `bound` 근거를 확정하던 경로를 막는다.

## [0.2.1] - 2026-10-01

### Fixed

- SQL FROM/JOIN의 테이블 값 함수를 관계로 추측하지 않고 미해석 피연산자로 센다.

## [0.2.0] - 2026-10-01

0.1.0 이후 #7–#12를 담는다. 클라이언트 route-call(`routes --role client`, #10)로 파이썬 호출부를 서버 route에 잇고, `bound` 근거
등급과 대형 그래프 스냅샷 상한 분리(#9)로 호출 그래프를 넓혔다. isthmus 공유 벡터를 두 번 다시 벤더링했고(#8, #12), 문서를
정리했다(#7, #11). python route-decl·route-call 문서를 받는 isthmus 발행 버전은 isthmus-cli 0.10.0이다.

### Added (클라이언트 route-call, #10)

- `pythograph routes --role client`: requests(최상위 함수·`Session`)·httpx(최상위 함수·`Client`·`AsyncClient`의 `base_url`)·
  aiohttp(`ClientSession`의 `base_url`·`aiohttp.request`)·`urllib.request.urlopen`(`Request(method=)`·`data`) 호출과
  `--wrappers`(isthmus `http-wrappers` v1, `"language": "python"`)로 선언한 래퍼 호출을 isthmus http `route-call` 사실로 낸다
  (`platform: "python"`, `roles: ["client"]`). `symbol.usr`는 감싸는 선언의 pythograph id라 `graph`·`reach`·`impact` 정점과 같다.
  규칙과 확인한 소스는 `docs/HTTP-CLIENTS.md`.
- base 결합은 isthmus 확정 이름을 따른다: `httpx-base-url`(끝 `/` 보장, 경로 앞 `/` 모두 제거, 점 세그먼트 제거),
  `aiohttp-base-url`(RFC 3986, 경로 있는 base·상대 경로는 3.11 이상, base 세션의 절대 URL은 3.12 이상을 선언 파일로 증명할 때만
  주장 — `versions.declared_minimum`). `urllib.parse.urljoin`은 벡터가 없어 절대 URL과 `/` 경로만 주장한다.
- URL 조립: f-string·`+`·`%` 서식·`str.format`, 한 번만 묶인 모듈 상수(다른 모듈 포함, `global`·모듈 속성 대입이 있으면 아님),
  모든 대입이 같은 리터럴인 클래스 속성·`__init__` 필드, 증명한 query 꼬리 지역 변수, 고엔트로피·웹훅 마스킹. dynamic 사실은
  `channel: null`과 마스킹한 `channelPrefix`를 싣는다.
- 한계: `route-call-coverage:`(모델링하지 않은 요청 API, 타입 모르는 수신자의 URL 리터럴 호출, 스캔 공백),
  `ambiguous-base-join:`, `http-wrapper-undeclared:`, `http-wrapper-unresolved:`.
- 모의 서버 오라클(`experiments/client_oracle/`, `fixtures/client/shop-client`): 스크래치 가상 환경에서 실제 requests 2.34.2·
  httpx 0.28.1·aiohttp 3.14.3·urllib 요청을 127.0.0.1 `http.server`에 기록해 35개 시나리오 일치 31·dynamic 4·불일치 0.
  `tests/test_client_oracle.py`가 기록과 golden(`tests/golden/client-shop-client.json`)을 오프라인으로 다시 확인한다.
- 파이썬 클라이언트 × Django 서버 종단 trace(`experiments/client_e2e/`, `fixtures/e2e/py-client`): isthmus main `3a45450` 빌드로
  route 네 개 모두 호출부(exact) → 핸들러 → relation-use, 호출부 → 화면 함수가 이어진다(`tests/test_client_e2e.py`).
- isthmus 공유 적합성 벡터를 `3a45450`(#133)으로 다시 벤더링했다. 실행하는 생산자 사례는 `producer`·`producer:pythograph`
  135건(url-compose 57건 포함)이며 모두 통과한다. `scope.dynamic-*`은 `dynamicScope`를 아직 내지 않아 건너뛴다.

### Added (bound 근거 등급·대형 그래프 스냅샷, #9)

- `bound` 근거 등급(tsograph와 같은 계약): 타입 모르는 수신자·인스턴스 속성 수신자·재정의 후보가 있는 주석 수신자의 메서드
  호출은 수신자로 들어오는 관찰된 값이 모두 프로젝트 클래스 인스턴스일 때만 구현마다 `bound` 간선을 둔다. 전체 프로그램 값
  흐름(`graph/flow.py`): 생성자, 재대입한 지역 이름, 모듈 수준 인스턴스(조건부 대입·`global`·몽키패치 쓰기 합침), `__init__`
  매개변수로 받은 속성(DI), 호출 지점이 모두 프로젝트 안인 함수 매개변수, 팩토리 반환 값. 열린 자리(`graph/exposure.py`):
  라이브러리 공개 이름(`setup.py`·`setup.cfg`·`pyproject.toml` `[project]`/`[tool.poetry]`, 설치하지 않는 앱 표시는 제외), 값으로
  새는 함수·클래스(뷰·시그널 등록), 장식한 함수·클래스(Celery·시그널·래퍼), 프레임워크 기반 클래스(관리 명령·뷰), 문자열로 적은
  이름, 호출 지점 없는 함수, 메서드 매개변수, `self`·`cls`, `*args`·`**kwargs` 펼치기, 계산된 `getattr`·모듈 이름공간
  노출(`globals()`·`sys.modules`·동적 import), 계산된 이름의 쓰기(`setattr`·`__dict__`·`vars()`·`__class__`) 대상, 속성 훅·서술자·
  메서드 가림, 동적 생성·`exec`·동적 하위 클래스, 물려받은 메타클래스·`__new__` 쓰기, 조건부 재정의, 불완전한 스캔, 테스트 소스(별도 프로그램 — 테스트가 아닌 모듈이 import하면 함께 훑는다).
  `bound`·`candidates` 모드의 미해석 수에서 이은 호출을 빼고, `statistics.boundDispatch`와 `bound-dispatch:`·`bound-assumptions:`
  한계를 싣는다. 기본 모드는 `direct`를 유지한다(공개 앱 네 개에서 이은 호출 0건, `DOGFOOD.md`).
- 건전성 탐침(`tests/test_graph_bound_probes.py`): 흐름을 숨기는 기법을 섞은 합성 프로그램을 테스트 안에서 실행해 런타임
  수신자가 `bound`·direct 대상에 모두 있는지 본다(로컬 3,000개 위반 0건). 순회 오라클에 `bound` 모드·모드 사이 등급 포개짐·
  실제 그래프 비교를 더했다.
- `graph` 스냅샷 출력 상한을 isthmus 입력 상한(16 Mi 문자)에서 떼어 256 Mi 문자로 올렸다(스냅샷은 isthmus 입력이 아니다,
  직렬화 봉우리 약 2바이트/문자). netbox 규모 스냅샷(21 Mi 문자)이 이제 끝까지 나온다. `reach`·`impact`는 16 Mi 그대로다.

### Fixed (direct 등급, #9)

- 모듈 전역·클래스 본문 속성을 다시 쓰는 곳(두 번째 모듈 수준 대입, `global` 대입, `globals()`, 같은 이름의 속성 쓰기·리터럴
  `setattr`, 클래스 본문 중복 대입)이 있거나 값이 서술자면 정확한 수신자로 보지 않는다. 전에는 마지막 무조건 대입 값을 정확한
  값으로 보아 몽키패치된 전역·클래스 속성의 호출을 빠뜨렸다(건전성 탐침이 찾았다). 이름 기준이라 보수적이다(babybuddy에서
  클래스 속성 간선 7개가 빠졌고 핸들러 도달은 같다). 새 해석기 이유는 `local-value`·`dynamic-attribute`로 묶는다.

### Changed

- isthmus 공유 적합성 벡터를 `76b6141`로 다시 벤더링했다(#8). `url-compose.json`에 Spring base 결합 케이스 13개
  (`base-join/spring-*`, `producer:kartograph`)가 더해져 sha256만 바뀌었고, pythograph는 `compose.*`를 건너뛰므로 실행 사례(78건)는 같다.
- isthmus 공유 적합성 벡터를 `2954375`(#134, aiohttp `versionRange` 보강)로 다시 벤더링했다(#12). pythograph 동작은 그대로다.
- README 설치 절을 PyPI(`uv tool install pythograph`·`pipx install pythograph`) 기준으로 바꿨다(#7).
- AGENTS.md·DOGFOOD.md 로드맵 문구를 동기화했다(#11): 구현된 `bound` 근거 등급을 장기 범위에서 빼고, netbox `graph` 출력 상한
  초과가 #9 재측정에서 해결됐음을 연결했다.
- README(en/ko)의 isthmus 호환 절: python route-decl·route-call을 받는 발행 버전으로 개발 commit(`3a45450`) 대신 isthmus-cli
  0.10.0(npm)을 적었다.

## [0.1.0] - 2026-09-30

### Changed

- Phase 6 종료 조건 기록(`experiments/e2e/recorded/`)의 Android 문서를 kartograph `4c09d91`(#122 Retrofit route-call usr·상속
  인터페이스 호출 간선, #123 Retrofit baseUrl 결합)로 다시 기록하고, route 선택에 `POST /api/checkout/`을 더해 trace를 다시
  만들었다. Android `OrdersService.getOrder` → `OrderRepository.load`(1) → `OrderViewModel.refresh`(2)와 `OrdersService.checkout`
  → `CheckoutRepository.submit`(1) → `CheckoutViewModel.pay`(2)가 체인에 붙고, `unattributed-calls-omitted` gap(route 3개·
  relation 2개)이 사라졌다. **Android 기록은 kartograph `4c09d91` 이상에 의존한다** — 그 전 판으로 다시 기록하면
  `tests/test_e2e_trace.py`가 실패한다. iOS 기록(cartograph 0.22.0)과 서버 문서는 바뀌지 않았다.
- `experiments/e2e/record_clients.py --client ios|android`: 한 클라이언트만 다시 기록한다(생략하면 둘 다).

### Added

- 릴리스 준비(게시는 아직 하지 않음): `.github/workflows/release.yml` 초안(`v*` 태그 push → ubuntu·macOS × Python 3.10·3.13 검증 →
  태그·버전 대조와 sdist·wheel 빌드, 깨끗한 가상 환경의 wheel 설치·`--version`·CLI 계약 확인 → 환경 `pypi`에서 PyPI Trusted
  Publishing 게시, 액션은 커밋 SHA 고정)과 관리자가 직접 할 절차를 적은 `RELEASING.md`.
- `DOGFOOD.md`: 공개 앱 네 개(Django-Styleguide-Example, babybuddy, microblog, netbox)의 route 오라클 정밀도·재현율,
  schemagraph·isthmus 조인율, 핸들러 → relation-use 도달률, 미해석 호출 분포, 실행 시간·메모리와 고친 문제.

- `pythograph graph`·`reach`·`impact`: 표준 라이브러리 `ast`로 만든 파이썬 호출 그래프(`pythograph-graph` v1 스냅샷)와
  isthmus `language-traversal` v1 순회 문서(`docs/GRAPH.md`). 정점은 모듈·함수·메서드·클래스·중첩 정의와 routes가 등록
  클래스 기준으로 내는 상속 멤버 핸들러(`<클래스>.<멤버>`)이고, id는 routes·schema `symbol.usr`와 같다. 간선은 import(절대·상대·
  별칭·`__init__` 재수출·`*`)·모듈 속성·생성자(`__init__`)·C3 MRO로 푼 `self`·`super()`·주석 수신자·property·장식자·콜백·참조·
  클래스 속성·상속이며 근거 등급 `direct`와 하위 클래스 재정의 `candidate`를 싣는다(`bound`는 아직 없다 — `--dispatch bound`는
  direct 그래프다). 대상을 모르는 호출은 추측하지 않고 이유별로 세어 `unresolvedCalls`로 낸다(타입 모르는 수신자는 프로젝트가
  그 이름을 정의·대입하지 않을 때만 외부로 확정).
- 프레임워크 디스패치: Django 5.2.17·DRF 3.18.1·Flask 3.1.3 설치본 소스를 ast로 읽어 만든 훅 표
  (`experiments/graph/dump_framework_hooks.py` → `graph/framework_table.py`)로 `as_view()` 디스패치 경로와 프레임워크 구현
  (`ModelViewSet.retrieve` → `get_queryset`, `ModelSerializer.save` → `create`)이 부르는 프로젝트 훅을 잇는다. 프레임워크가 클래스
  속성으로 만드는 객체는 `framework-callback` 미해석으로 센다.
- 순회: `--dispatch direct|bound|candidates`, `--max-depth`, `--max-reached`, `--roots-from <file|->`(JSON 배열·bridge-facts),
  `--revision`, `--generated-at`. 다중 root 단일 패스(root별 오라클과 무작위 그래프 비교 테스트), root별 하한 `evidence`,
  `rootsTruncated`, 정점이 아닌 root는 문서를 쓰고 64(root-not-found), 제어 문자 id는 64. `revision`은 작업 트리가 깨끗할 때의
  git HEAD(또는 `--revision`), `graphRevision`은 그래프 내용 SHA-256.
- `exchange/order.py`: registration-order `order` 검증기. isthmus `f9dcd1d`의 `http-dispatch` 벡터를 벤더링하고
  `dispatch.validate` 18건과 routes 출력 golden에 적용한다(생산자 사례 78건 100%).
- Phase 6 종료 조건 fixture(`fixtures/e2e/shop-api`, `experiments/e2e/`): 합성 Django+DRF 서버, Django DDL의 schemagraph 카탈로그,
  합성 iOS(cartograph)·Android(kartograph) 클라이언트를 isthmus `trace`(workspace)로 잇고 세 질문(API → DB·DB 의존자, API →
  클라이언트 호출부 → 영향 심볼, 테이블 → API → 클라이언트)의 기대 경로 일치를 기록한다. `tests/test_e2e_trace.py`가 오프라인으로
  다시 확인한다.

- 저장소 골격: `pyproject.toml`(hatchling, Python 3.10 이상, 런타임 의존성 없음, 콘솔 스크립트 `pythograph`),
  `uv tool install`·`pipx install` 배포, dev 도구(uv·pytest·pytest-cov·ruff·mypy), GitHub Actions CI(ubuntu·macOS,
  Python 3.10·3.13, lint·format·typecheck·테스트·커버리지 90%·CLI 계약·wheel 설치 계약).
- CLI: `pythograph --version`, `help`, 종료 코드 계약 0/2/64(1은 예약, 예기치 못한 내부 오류도 2),
  키 정렬 결정적 JSON, `--generated-at`으로 바이트 단위 재현.
- `pythograph routes --role server`: Django URLconf(설정 모듈·`ROOT_URLCONF`·`include`·변환기·`re_path` 정규식 구문
  트리 변환·함수/클래스 뷰 method), Django REST framework(`SimpleRouter`·`DefaultRouter`·`@action`·형식 접미사·
  `api_view`·generic view·viewset), Flask/Werkzeug(앱 팩토리·블루프린트 중첩·`add_url_rule`·`MethodView`·변환기·
  `strict_slashes`·`merge_slashes`)를 isthmus http `route-decl`(platform `python`)로 낸다. Django는
  `dispatch: "registration-order"`와 `order`, Flask는 `specificity`다. 규칙은 Django 5.2.17·DRF 3.18.1·Flask 3.1.3·
  Werkzeug 3.1.9 소스로 확인했다(`docs/HTTP-ROUTES.md`).
- 심볼 id 규칙 `<프로젝트 상대 경로>#<어휘적 점 경로>`(클래스 핸들러는 등록 클래스 기준). 다음 단계 호출 그래프가
  같은 id를 쓴다.
- `--dispatch specificity`: registration-order를 아직 받지 않는 isthmus용 근사(거짓 match만 가능, 거짓 error 없음).
- isthmus 공유 적합성 벡터를 `78d3dee`에서 벤더링하고 `conformance.lock`으로 고정했다. 해당 생산자 사례 60건을
  100% 통과한다.
- `pythograph schema`: Django 모델(추상·프록시·다중 테이블 상속, `INSTALLED_APPS`·`AppConfig` 앱 라벨, 백엔드별
  `truncate_name` 절단, M2M 중간 테이블, django.contrib 모델)과 QuerySet 사용(조회식 조인·역관계·관계 매니저·
  `values`·`F`·`Q`·집계·`raw()`·`RawSQL`·`extra(tables=)`), SQLAlchemy 2.x·Flask-SQLAlchemy 3 매핑(Declarative·
  믹스인·상속·스키마·Core `Table`·자동 snake_case 이름, 버전 미상이면 2·3 규칙이 같은 이름만)과 질의
  (`select`·`session.query`·`Model.query`·`filter_by`·`text()`), SQL 텍스트(가족 공유 추출기 포트와 공유 벡터)를
  isthmus persistence `relation-use`(platform `python`)로 낸다. 확정하지 못한 이름은 dynamic 사실과 한계다. 테스트·
  마이그레이션은 기본으로 읽지 않는다. 규칙은 Django 5.2.17·SQLAlchemy 2.0.54·Flask-SQLAlchemy 3.1.1(2.5.1 비교)
  소스로 확인했다(`docs/PERSISTENCE.md`).
- persistence 명명 벡터(`fixtures/persistence-naming/`)와 오라클(`experiments/persistence/`): 실제 ORM(Django 백엔드 4개,
  SQLAlchemy, Flask-SQLAlchemy) 이름과 100% 일치, 기록을 오프라인 테스트로 다시 확인한다. 사용 fixture 두 개의 ORM DDL로
  schemagraph·isthmus 종단 조인에서 error 0을 확인했다.
- 합성 fixture(`fixtures/django/drf-shop`, `fixtures/flask/blog-app`)와 오라클 하네스(`experiments/oracle/`):
  resolver 순회·DRF 라우터·Flask `url_map` 대비 정밀도 100%, 기록을 오프라인 테스트로 다시 확인한다.

### Fixed

- 이름 해석: 프로젝트 모듈의 `from x import *`를 패키지 `__init__`을 거쳐 거듭 따라가고 리터럴 `__all__`·밑줄 규칙을 지킨다.
  외부·`__all__` 미확정 모듈의 `*`는 가림(그래프 `star-import`)이다. routes·schema는 별 import를 전혀 따라가지 않았고
  그래프는 한 단계만 따라갔다.
- schema: `django.forms` 필드(`forms.CharField` 등)를 선언한 ModelForm·Form을 모델로 오인해 없는 테이블을 내던 문제,
  `from app import models` 뒤 `models.Book.objects`처럼 모듈 속성으로 닿은 모델을 풀지 않던 문제(바깥 함수까지 지역에서 다시
  묶으면 풀지 않는다), 조건부 `INSTALLED_APPS.remove(...)`가 앱 목록 전체를 불완전하게 만들던 문제(무조건 `remove`는 적용).
- routes(Django): 맨 앞 include 문자열이 설정값(`path(settings.BASE_PATH, include(...))`)이면 하위 경로가 모두 dynamic이던
  문제 → 그 조각을 떼고 `pathAnchor: "base"`와 `unresolved-route-prefix:`. `django.contrib.auth.views` 클래스(`LogoutView`는
  `http_method_names`로 post만)와 `Base…View`·`ProcessFormView`·`DeletionMixin`·템플릿·날짜 믹스인을 알려진 클래스 표에
  더했다(Django 5.2.17 설치본 조사). 호출 그래프 프레임워크 표도 같은 클래스로 다시 만들어 상속 핸들러 route usr가 그래프
  정점이 된다. 설정 모듈을 찾지 못한 한계 문구에 `--settings` 안내를 더했다.
- routes(Flask): 앱 팩토리 안의 import(`from app.auth import bp as auth_bp`, `from . import main`)를 따라가 `register_blueprint`
  대상과 `url_prefix`를 푼다. import 뒤 대입·반복 변수·with 대상으로 다시 묶은 이름은 풀지 않는다.
- `graph`: 16 Mi 문자 출력 상한을 넘을 때 "isthmus rejects" 대신 상한과 `reach`/`impact` 사용을 안내한다.

### Changed

- 배포 메타데이터: Python 3.10~3.13·Django·Flask·`Typing :: Typed` 분류자, Repository·Changelog URL. README의 문서 링크를
  PyPI에서도 열리도록 절대 URL로 바꾸고, 설치 절에 PyPI 릴리스 전까지의 GitHub·wheel 설치(`uv tool install`·`pipx install`)를 적었다.
- isthmus 공유 적합성 벡터를 `f9dcd1d`로 다시 벤더링했다(`http-dispatch.json` 추가).
- README·`docs/HTTP-ROUTES.md`·`docs/PERSISTENCE.md`: isthmus `main`(`f9dcd1d`)이 `platform: "python"`(http
  `registration-order`, persistence, python 순회 분석)을 받는다는 호환 정보와 호출 그래프 구현을 반영했다.
