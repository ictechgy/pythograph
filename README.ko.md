# pythograph

<img src="https://raw.githubusercontent.com/ictechgy/pythograph/main/icon.png" alt="pythograph의 푸른박새 마스코트" width="112" height="112" align="right">

[![PyPI](https://img.shields.io/pypi/v/pythograph)](https://pypi.org/project/pythograph/)
[![Python versions](https://img.shields.io/pypi/pyversions/pythograph)](https://pypi.org/project/pythograph/)
[![CI](https://github.com/ictechgy/pythograph/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ictechgy/pythograph/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/pypi/l/pythograph)](https://github.com/ictechgy/pythograph/blob/main/LICENSE)

[English](README.md)

Python 서비스(Django, Django REST framework, Flask, SQLAlchemy)의 정적 사실을
[isthmus](https://github.com/ictechgy/isthmus) bridge-facts 교환 형식으로 낸다.

pythograph는 정적 분석 CLI 가족(TypeScript/JavaScript의 tsograph, Swift의 cartograph, Kotlin의 kartograph,
Dart의 dartograph, Go의 gartograph, Rust의 rustograph, SQL의 schemagraph)의 Python 생산자다. 각 도구는 자기
언어에서 본 것만 보고하고, 조인은 isthmus가 한다.

분석 대상 프로젝트는 표준 라이브러리 `ast`로만 파싱한다. import하거나 실행하지 않으며, pythograph는 런타임
의존성이 없고 네트워크를 쓰지 않는다. 띄우는 외부 프로그램은 프로젝트 루트에서 실행하는 git 하나다. `graph`·`reach`·
`impact`는 `revision`을 읽으려고, `change-impact`는 비교할 소스를 캡처하려고 실행한다. 이 git은 저장소 git 설정이 정한 filter 명령을 실행하지 않고, 부분 clone에 빠진 객체를
받아 오지 않으며, 서브모듈 안에서는 돌지 않는다([보안](#보안)).

## 상태

| 영역 | 상태 |
|---|---|
| `pythograph routes --role server`: Django URLconf, Django REST framework 라우터·뷰, Flask/Werkzeug 규칙 → `route-decl` 사실 | 구현됨 |
| `pythograph schema`: Django 모델·QuerySet, SQLAlchemy 2.x·Flask-SQLAlchemy 3 매핑·질의, SQL 텍스트 → persistence `relation-use` 사실 | 구현됨 |
| `pythograph graph`·`reach`·`impact`: Python 호출 그래프 → isthmus `language-traversal` v1(근거 등급 `direct`·`bound`·`candidate`, `unresolvedCalls`, Django·DRF·Flask 디스패치) | 구현됨 |
| `pythograph routes --role client`: requests·httpx·aiohttp·urllib 호출과 선언한 HTTP 래퍼 → `route-call` 사실 | 구현됨 |
| `pythograph change-impact`: Git base/head(또는 작업 트리) 캡처 → 분리된 before/after `language-traversal` 보고서([규칙](docs/CHANGE-IMPACT.md)) | 구현됨 |

isthmus-cli 0.10.0(npm)은 `platform: "python"`의 http 문서(서버 `route-decl`·`registration-order`, 클라이언트 `route-call`)·
persistence 문서와 python `language-traversal` 분석을 받는 첫 릴리스다([isthmus 호환](#isthmus-호환) 참고).

## 요구 사항과 설치

- Python 3.10 이상(Django 5.x가 3.10 이상을 요구하고, pythograph는 실행 중인 인터프리터로 분석 대상을
  파싱하므로 프로젝트와 같거나 새 파이썬으로 실행한다).
- Linux, macOS, Windows. CI는 Linux에서 Python 3.10–3.14, macOS와 Windows에서 3.10·3.13을 돈다. 모든 명령은
  로캘·콘솔 코드 페이지·`PYTHONIOENCODING`과 무관하게 UTF-8·LF 줄바꿈 JSON을 쓰고, `--roots-from -`은 표준 입력을
  roots 파일처럼 엄격한 UTF-8로 읽는다. Windows PowerShell 5.1은 네이티브 명령 출력을 다시 인코딩하므로(콘솔 코드
  페이지로 디코드하고 `>`는 UTF-16LE로 쓴다) `cmd /c`로 리디렉션하거나 바이트를 그대로 넘기는 PowerShell 7.4 이상을 쓴다.
- 모든 문서의 `project`는 프로젝트 realpath를 `/`로 쓴 값이다. Linux·macOS는 POSIX realpath, Windows는 드라이브·UNC
  형태다(`C:/work/shop`, `//server/share/shop`, `\\?\` 경로를 주면 `//?/C:/work/shop`). bridge-facts v1은 POSIX 경로를
  가정하고 Windows 정규화(드라이브 문자 대소문자, `\\?\` 접두사)는 나중 합의로 남겨 두었으므로, 조인은 생산자들이
  루트를 같은 철자로 쓴 문서끼리만 맞는다.

[PyPI](https://pypi.org/project/pythograph/)에서 설치한다.

```sh
uv tool install pythograph
# 또는
pipx install pythograph

pythograph --version
```

아직 릴리스되지 않은 변경을 써 보려면 GitHub에서 설치한다(`uv tool install git+https://github.com/ictechgy/pythograph`, 또는
`@v0.4.1` 같은 릴리스 태그로 고정). 체크아웃에서 빌드한 wheel(`uv build`)도 같은 방식이다:
`uv tool install dist/pythograph-<버전>-py3-none-any.whl`. 릴리스 절차는 [RELEASING.md](RELEASING.md)에 있다.

## 빠른 시작

작은 합성 Flask 소스를 만든다. 분석기는 import하거나 실행하지 않고 읽으며, 이 예제에 Flask 설치는 필요하지 않다.

```sh
mkdir -p pythograph-demo
cat > pythograph-demo/app.py <<'PYTHON'
from flask import Flask
app = Flask(__name__)
@app.get('/items')
def items():
    return []
PYTHON
pythograph routes --role server --framework flask --project pythograph-demo
```

## `pythograph routes --role server`

```sh
pythograph routes --role server --project <root> [--service <name>] [--include-tests]
                  [--framework auto|django|flask] [--settings <module>]
                  [--dispatch specificity] [--generated-at <timestamp>] [--format json]
```

bridge-facts v1 문서를 표준 출력에 쓴다: `platform: "python"`, `target: "http"`, `roles: ["server"]`,
`dispatch`, `sourceSets`, (라우트, HTTP method)마다 `route-decl` 사실 하나.

- `--project`(필수): 프로젝트 루트. `project`는 그 realpath를 `/`로 쓴 값이고([요구 사항과 설치](#요구-사항과-설치))
  모든 `location.path`는 그 기준 상대 경로다.
- `--framework`: 기본 `auto`는 Django(`manage.py`·`wsgi.py`·`asgi.py`의 `DJANGO_SETTINGS_MODULE` 기본값 또는
  `--settings`)와 Flask(`Flask(...)`·`Blueprint(...)` 객체)를 찾는다. 둘 다 있으면 하나를 고를 때까지 사용법 오류다.
- `--settings`: 진입 파일이 설정 모듈을 알려 주지 않을 때의 Django 설정 모듈.
- `--include-tests`: 테스트 소스(`test_*.py`, `*_test.py`, `tests.py`, `conftest.py`, `tests/`·`test/` 아래)의
  라우트도 `testSource: true`와 `sourceSets.tests: "included"`로 낸다.
- `--dispatch specificity`: Django 문서를 `specificity`로 선언하고 `order`를 싣지 않는다([결정 사항](#결정-사항)).
- `--generated-at`: 바이트 단위로 같은 출력을 위한 고정 `generatedAt`.
- 종료 코드: `0` 성공(사실 0건도 성공이며 완전성의 증거가 아니다), `2` 읽을 수 없는 프로젝트·사실 100,000건
  초과·출력 16 Mi 문자(isthmus가 세는 UTF-16 코드 단위) 초과·내부 오류(문구에 원인과 해결 방향을 담고 소스 원문·절대 경로는 싣지 않는다),
  `64` 사용법 오류. `1`은 예약이다. 문서는 표준 출력 아래 파일에 직접 쓰므로, 끝까지 쓰지 못한 출력(읽는 쪽이 닫은
  파이프, 가득 찬 디스크·파일 크기 상한, 블로킹하지 않는 파이프)은 `python -u`·`PYTHONUNBUFFERED`에서도 `2`다.

### 모델링하는 것

모든 규칙은 설치한 패키지 소스(Django 5.2.17, djangorestframework 3.18.1, Flask 3.1.3, Werkzeug 3.1.9)로
확인했다. 소스 파일까지 적은 전체 표는 [docs/HTTP-ROUTES.md](docs/HTTP-ROUTES.md)에 있다.

- **Django**: 설정 모듈의 `ROOT_URLCONF`(프로젝트 설정 모듈의 star import 포함), 목록·`+`·`+=`·`.append`·
  `.extend`·`.insert`로 만든 `urlpatterns`, `path()`·`re_path()`·`include()`(모듈 문자열·모듈 객체·목록·
  `(patterns, app_name)` 튜플·중첩), 기본·등록 경로 변환기, 구문 트리로 바꿀 수 있는 `re_path` 정규식, 함수 뷰
  (`ANY`, `require_http_methods`·`require_GET`·`require_POST`·`require_safe`·`api_view`로 좁힘), 클래스 뷰
  (`as_view()`, 클래스 사슬의 핸들러, `http_method_names`), 등록 순서(처음 맞는 패턴이 이긴다).
- **Django REST framework**: `SimpleRouter`·`DefaultRouter`(`trailing_slash`, `use_regex_path`, lookup 설정,
  `detail`·`methods`·`url_path`·`.mapping`이 있는 `@action`), `DefaultRouter`의 API 루트와 형식 접미사 변형,
  `format_suffix_patterns`, `APIView`, generic view, viewset.
- **Flask**: 모듈 수준·앱 팩토리의 `Flask(...)`·`Blueprint(...)`, `@route`, `@get`·`@post`·`@put`·`@delete`·
  `@patch`, `add_url_rule`, `register_blueprint`(중첩, `url_prefix`), `MethodView`·`View`, Werkzeug 변환기(`string`·
  `int`·`float`·`uuid`·`path`·`any`·`part_isolating`을 따르는 사용자 변환기), `strict_slashes`, `merge_slashes`.

### 사실을 만드는 방법

- **channel**: 정규 경로 템플릿. 세그먼트 전체 파라미터는 `{}`, 일부면 리터럴 골격(`/files/{}.json`), `/`와 맞을
  수 있는 끝 파라미터는 `{**}`이고, 증명할 수 없는 경로(한 세그먼트 두 파라미터, 중간 catch-all, 전후방 탐색,
  고정되지 않은 정규식)는 `dynamic`과 `route-coverage:`다. 리터럴은 디코드된 경로 공간이라 pchar가 아닌 문자는
  UTF-8로 퍼센트 인코딩하고 `%`는 `%25`가 된다.
- **method**: 대문자 동사 또는 `ANY`. GET 옆의 HEAD와 자동 OPTIONS는 내지 않는다(isthmus `head-as-get`·
  `options-any`가 맞춘다). 명시한 OPTIONS는 낸다. 교환 형식의 동사 집합(`GET`·`HEAD`·`POST`·`PUT`·`PATCH`·
  `DELETE`·`OPTIONS`·`TRACE`) 밖 동사(Flask `methods`나 Django `http_method_names`의 `PURGE` 등)는 내지 않고
  `ANY`로도 바꾸지 않으며, 그 등록은 템플릿을 증명하면 그 템플릿 스코프의 `route-coverage:` 한계가 된다.
- **paramConstraints**: `int`·`slug`·`uuid`·`path`(`{**}`)·`regex`(원문 포함). 정보 필드인 `pattern`은 정규식
  원문에 교환 형식이 금지하는 문자(제어 문자·U+2028/U+2029·짝 없는 서러게이트)가 있으면 뺀다.
- **trailingSlash**: Django와 strict Flask 규칙은 `strict`, 정규식의 `/?`와 Flask `strict_slashes=False`는
  `optional`, `{**}` 뒤는 생략.
- **order**(Django): `{group: "django:<ROOT_URLCONF>", index: <깊이 우선 순번>}`.
- **location**: 경로 문자열 인자(Django `path()`·`re_path()`, Flask 장식자·`add_url_rule`), DRF 경로는
  `router.register()`의 prefix, extra action은 `@action` 장식자. 1부터 시작하는 줄과 UTF-8 바이트 열.

### 심볼 id

`symbol.usr`는 `<프로젝트 상대 POSIX 경로>#<어휘적 점 경로>`다. 바깥 선언부터 잇고 `<locals>`는 넣지 않는다:
`catalog/views.py#item_list`, `blog/__init__.py#create_app.index`, `catalog/views.py#ItemEditView.get`,
`orders/views.py#OrderViewSet.list`. 클래스 핸들러는 메서드를 상속했어도 URL에 등록한 클래스 이름을 쓰고, 호출
그래프(`pythograph graph`)가 같은 id의 상속 멤버 정점을 만든다. 프로젝트 밖에서 정의한 뷰는 usr가 없고 `missing-route-usrs:`로
센다.

### 한계

값을 증명하지 못하면 추측하지 않고 `dynamic`, `pathAnchor: "base"`, 계약 접두사의 limitation으로 내며, 상한을
증명할 때만 `limitationScopes`를 싣는다. 예: 조건부 등록(`if settings.DEBUG:`)은 그 템플릿 스코프의
`route-coverage:`, 풀지 못한 include와 제3자 URL 모듈은 include 접두사 스코프, Django admin·`static()`·
`django.contrib.staticfiles`·Flask 정적 파일은 접두사 스코프의 `framework-provided-routes:`(Flask 정적 파일은
`GET`·`HEAD`도), `FORCE_SCRIPT_NAME`·`i18n_patterns`·등록이 보이지 않는 블루프린트는 `base` 앵커와
`unresolved-route-prefix:`, Django 5·DRF 3·Flask 3으로 버전을 제한하지 않은 프로젝트는
`route-framework-version-unknown:`이다. 증명하지 못한 모듈 상수·설정([소스 읽기 상한](#소스-읽기-상한): 두 번 묶임,
`+=`, `if`·반복문·`try`·`with`·`match` 블록 안 대입, `global` 재대입, `INSTALLED_APPS.append(...)` 같은 제자리 변경)은
모르는 값이다. 그 값으로 만든 경로 문자열은 `dynamic`, method 목록은 아는 method나 `ANY`와 템플릿 스코프의
`route-coverage:`, 조건부 `FORCE_SCRIPT_NAME`은 `base` 앵커, 그렇게 바뀌는 `INSTALLED_APPS`는 스코프 없는
`framework-provided-routes:` 한계가 된다. 그런 이름에 묶인 Flask 앱·블루프린트는 실행할 때 다른 객체일 수 있으므로, 그
이름을 거친 규칙과 블루프린트 등록은 `base` 앵커와 `unresolved-route-prefix:`가 된다. Flask는 `GET` 기본값보다 뷰의
`methods`·`required_methods` 속성("View Function Options")을 먼저 읽으므로, method를 증명하지 못한 뷰는 `ANY`와 템플릿
스코프의 `route-coverage:`다(`methods=`를 주면 그 동사에 같은 한계가 붙는다): 호출로 감싸거나 다시 묶이거나 가려진
변수에 담은 뷰, 프로젝트 밖 뷰, 모르는 기반 클래스가 있거나 `methods` 조회가 본문 밖에서 `methods`를 대입한 클래스(뷰
클래스나 기반)를 지나거나 프로젝트 기반 클래스의 `__init_subclass__`가 그 속성을 쓰는 뷰 클래스(본문에 `methods`가 없는
`MethodView` 하위 클래스는 그 훅이 `super().__init_subclass__`를 부르기 전에 끝날 수 있을 때도), 그 속성을 쓰지 않고
받은 클래스를 그대로 돌려준다고 증명하지 못한 프로젝트 클래스 장식자(모든 `return`이 받은 인자여야 하고, 팩토리는 그런
함수를 돌려줘야 한다)나 풀지 못한 클래스 장식자를 조회가 지나는 뷰 클래스, `type`·`abc.ABCMeta`가 아닌 메타클래스를 쓰는
뷰 클래스, 본문 맨 위의 이름 대입이 아닌 방법(`if`·`try`·`for` 안, `+=`, `del`, 풀어 쓰는 대입)으로 `methods`를 묶거나
본문에서 `vars()`·`locals()`·`exec(code)`를 부르는 뷰 클래스, 본문에 `methods`가 없고 사슬이 그런 방법으로 핸들러 이름을 묶은
`MethodView` 하위 클래스, 프로젝트 기반이 그런 방법으로 `__init_subclass__`를 묶은 뷰 클래스, 프로젝트 어디서든 그
이름에 그 속성을 쓰거나(대입·`setattr`·`__dict__`·`vars`. 속성 이름·열쇠를 계산하는 쓰기는 대상이 쓰는 모듈에서
정의했거나 그 모듈이 프로젝트에서 가져온 이름(`from views import index`, `views.index`)일 때만 센다) 등록 장식자 아래
장식자가 그 속성을 달 수 있는 함수(그 속성을 쓰는 프로젝트 장식자 함수·팩토리·클래스(`__call__`과 `methods` 선언
포함)·클래스 멤버·람다, 프로젝트 함수가 돌려준 객체의 메서드(`guard = make_guard()` 뒤 `@guard.allow(...)`), 매개변수처럼
풀지 못한 장식자). 프로젝트 밖 장식자, `staticmethod` 같은 내장 이름, 프로젝트 밖 생성자로 만든 객체의
메서드(`login_required`, `cache.cached`)는 달지 않는다고 본다. 프로젝트 함수·클래스에 묶지 못한 쓰기(`f = view` 같은
별칭, 반복 변수, 프로젝트 함수와 이름이 같아도 감싼 함수의 매개변수·지역 변수, 그 속성이 있는 함수의
`functools.wraps`·`update_wrapper`)는 `GET` 사실을 그대로 두고 스코프 없는 `route-coverage:` 하나로 센다. 그
자리의 `lambda`·`None`은 `GET`이고, `View.as_view(...)`에 한 번만 묶인 모듈 변수는 그 클래스의 method를 낸다. 그 밖의
클래스 뷰 method는 본문 맨 위의 이름 대입·정의만 읽어 Flask가 만드는 대로 구한다: 본문에서 `methods`를 대입하지 않은
`MethodView` 하위 클래스는 직접 기반의 `methods`와 가진 핸들러 이름의 합집합이고(`MethodView.__init_subclass__`), 그 밖의
클래스는 보통 속성 조회라 `View.methods`에서 멈추며, `None`이나 빈 `methods`는 `GET`이다. 위처럼 증명하지 못하는 경우는
`ANY`이고, 한 모듈에서 두 번 정의한 기반 클래스 이름은 여전히 마지막 정의로 푼다(`docs/HTTP-ROUTES.md`). Django·DRF·
변환기 클래스에서 읽는 클래스 속성(`http_method_names`, DRF lookup 설정, 변환기 `regex`)은 클래스 사슬과 본문에서 증명할 때만
읽는다: 사슬 순서는 파이썬의 C3이고(C3가 거부하는 계층은 모든 속성을 모른다. 해석하지 못한 기반은 저마다 다른 모르는
클래스이고, 모듈이 묶지 않은 맨 `object`는 `builtins.object`, `Generic[T]`는 `typing.Generic`이다), 그 이름을 묶은 첫 프로젝트
클래스가 이기지만 그 앞에 프레임워크·해석하지 못한 기반이 있으면 모르며(`class V(View, M)`은 `M`이 아니라
`View.http_method_names`, `LogoutView.http_method_names` 같은 프레임워크 값도 그런 기반 뒤에 있으면 모른다), 그 본문에서는 그
이름을 묶는 마지막 맨 위 문장이 정한다. 그 문장이 다른 방법(블록 안, `+=`, `del`, 풀어 쓰는 대입, import, 본문·람다 기본값·주석
안의 바다코끼리)으로 묶거나, 이름을 `global`로 선언했거나, 값이 본문이 묶는 이름을 읽거나, 본문이
`vars()`·`locals()`·`exec`·`eval`·`sys._getframe()`을 부르면 값을 모른다. 변환기 `regex`는 사슬에 해석하지 못한 기반이 있거나,
사슬의 클래스에 장식자·메타클래스·기반 `__init_subclass__`, `return super().__new__(cls, ...)`가 아닌 `__new__`, `self.regex`·
`self.__class__`를 쓰거나 객체를 다른 코드에 닿게 하는(그 메서드 호출, `super().setup()`, 사슬의 프로젝트 클래스가 정의한
메서드·property 읽기·쓰기, 인자로 넘기기, 다른 이름에 묶기. 사슬 안 클래스의 `__init__`으로 위임하는 것만 된다) `__init__`이
있어도 모른다. 모르면 뷰는 `ANY`와 템플릿 스코프의 `route-coverage:`, DRF 등록은 내지 않고 세며, 변환기 규칙은 `dynamic`이다.
클래스 본문 밖 쓰기(`V.http_method_names = ...`)와
`http_method_names`·lookup 설정을 쓰는 프로젝트 장식자·기반 훅은 보지 않는다. 정규식이 `/`와 맞을 수 있는 Flask 사용자
변환기는 Werkzeug가 part-isolating으로 만들고(자기 `regex`에 `/`가 없는 하위 클래스의 기본값) 그 세그먼트나 앞 세그먼트에
part-isolating이 아닌 변환기가 없으면 경로 세그먼트 하나에만 맞는다. `part_isolating`을 증명하지 못하면(리터럴이 아닌 값,
값을 바꿀 수 있는 생성 메서드·기반 훅, 클래스 장식자·메타클래스, Werkzeug 밖 기반, 인스턴스마다 `regex`를 정하는 Werkzeug
기반, 함수 안의 계산한 `setattr`을 포함해 클래스 본문 밖에서 `part_isolating`을 쓸 수 있는 프로젝트 코드) 그
규칙은 `dynamic`과 `route-coverage:` 한계다. 매개변수·지역
대입(바다코끼리 대상 포함)·클래스 본문 대입, 안쪽 함수가 `nonlocal`로 다시 묶는 이름은 파이썬처럼 같은 이름의 바깥
앱·블루프린트·뷰를 가린다. `app.route(rule)(view)`와 같은 모양의 단축
장식자(겹친 것 포함)는 `add_url_rule`처럼 내고, 클래스 본문·메서드와 `match`·`while`·`async with`·`try … except*`·
`for … else` 안 등록도 다른 등록처럼 읽으며, 호출되지 않는 함수·메서드 안 등록도 사실이 된다(앱 팩토리와 같은 설계).
알려진 Flask 앱·블루프린트가 아닌 객체(`def register(app)` 같은 매개변수, `self.app`, `app = create_app()`,
`current_app`, 다른 패키지에서 import한 앱, Flask 하위 클래스 인스턴스)를 거친 등록과 이 모양 밖의 알려진 앱 사용
(`return app.route(rule)(view)`, 목록 원소·호출 인자, 바다코끼리, `x = app.get`, 클래스에 단 `@app.route`. `if app.get:`
같은 단순 참조는 등록이 아니다)은 사실로 내지
않고 스코프 없는 `route-coverage:`로 센다. 테스트 대역(`mock.patch`)과 위의 지원하지 않는 프레임워크 객체(`FastAPI()`,
`APIRouter()`, `Quart()`, 함수 지역 변수와 `self.X` 속성 포함)는 그 프레임워크 import 한계가 이미 세므로 여기서 세지 않는다.

### 결정 사항

- **Django는 `registration-order`, Flask는 `specificity`**다(소스로 확인). isthmus `f9dcd1d` 이전 판은 `registration-order`를
  거부하므로 `--dispatch specificity`로 Django를 specificity로 선언하고 `order`를 뺄 수 있다. 이 근사는 가려진
  패턴이 match되는 거짓 match만 만들 수 있고 거짓 error는 만들지 않는다. isthmus는 method를 먼저 거르고 method
  불일치를 어떤 후보도 그 method를 받지 않을 때만 내는데, 그때는 Django도 405를 낸다.
- **가려진 패턴도 선언이다.** 가림 판정은 소비자가 `order`로 한다.
- **조건부 등록은 선언이 아니라 스코프 있는 한계다.**

## `pythograph routes --role client`

```sh
pythograph routes --role client --project <root> [--wrappers <file>] [--service <name>]
                  [--include-tests] [--generated-at <timestamp>] [--format json]
```

bridge-facts v1 문서(`platform: "python"`, `target: "http"`, `roles: ["client"]`)와 HTTP 요청 식마다 `route-call` 사실 하나를
표준 출력에 쓴다. 확인한 라이브러리 소스를 붙인 전체 규칙, 오라클 기록, 종단 trace는
[docs/HTTP-CLIENTS.md](docs/HTTP-CLIENTS.md)에 있다.

- **라이브러리**(이름 해석으로만 판정하고 같은 이름의 프로젝트 함수는 보지 않는다): requests 2.34(최상위 함수·`Session`),
  httpx 0.28(최상위 함수, `base_url`을 준 `Client`·`AsyncClient`), aiohttp 3.x(`base_url`을 준 `ClientSession`, `aiohttp.request`),
  `urllib.request.urlopen`(`Request(method=)`·`data`). 클라이언트는 한 번만 묶인 지역 이름, `with`·`async with`, 모듈 변수, 모든
  대입이 클라이언트인 인스턴스 필드·클래스 속성, 클라이언트 타입 주석, 클라이언트 클래스를 상속한 프로젝트 클래스로 따라간다.
- **base 결합**은 isthmus 결합 방식 이름을 쓴다: `httpx-base-url`(base 끝 `/`를 보장하고 경로 앞 `/`를 모두 떼어 `/x`도 base
  경로 뒤), `aiohttp-base-url`(RFC 3986: `/x`는 base 경로를 바꾼다. 경로 있는 base와 상대 경로는 aiohttp 3.11 이상, base 세션의
  절대 URL은 3.12 이상을 프로젝트 잠금·요구 파일로 증명해야 주장한다), requests·urllib은 base가 없다. `urllib.parse.urljoin`은
  아직 벡터가 없어 절대 URL과 `/`로 시작하는 경로만 주장한다.
- **URL 문자열**: f-string, `+`, `%` 서식, `str.format`, 증명한 모듈 상수(한 번만 묶이고 다시 묶이지 않으며 `global`·모듈 속성
  대입, `sys.modules[__name__].API_ROOT = …`처럼 수신자를 모르는 같은 이름의 속성 대입이 없고, `globals()`·모듈 수준
  `vars()`·`locals()`를 부르지 않는 모듈), 값이 하나인 클래스 속성·`__init__` 필드, 증명한 query 꼬리 지역 변수. 보간은
  세그먼트 전체를 채울 때만 `{}`이고 아니면 `dynamic`과 마스킹한 `channelPrefix`다(`channel`은 null이라 URL 원문이 도구
  밖으로 나가지 않는다). host가 리터럴이면 `root`와 `authority`, host가 값이거나 base를 모르면 `base`다.
- **래퍼**(`--wrappers`, isthmus `http-wrappers` v1·v2, 최대 1 MiB): `"language": "python"` 항목. `owner`는 메서드·생성자(`name: "__init__"`,
  데이터 클래스 포함)면 pythograph 클래스 id(`api/client.py#Gateway`), 모듈 함수면 모듈 경로(`api/net.py`)다. `label`은 키워드
  인자, `index`는 위치 인자(수신자 제외)다. 모르는 필드·잘못된 항목은 64로 끝나고, 아무것도 맞지 않는 선언은
  `http-wrapper-unresolved:`로 낸다. 래퍼 `service`는 `--service` 대신 그 래퍼 사실에 싣는다. `--service`와 다르면 문서 수준
  `service`는 싣지 않고(isthmus는 문서 값과 다른 사실 service를 거부한다) `--service`는 나머지 사실에만 싣는다.
- **symbol.usr**는 감싸는 함수·메서드·클래스 본문·모듈 id로 `graph`·`reach`·`impact`와 같다.
- **한계**: `route-call-coverage:`(urllib3·`http.client`·`send`·`build_request` 같은 모델링하지 않은 요청 API, 클라이언트 타입을
  모르는 수신자에 넘긴 URL 리터럴, 스캔 공백), `ambiguous-base-join:`, `http-wrapper-undeclared:`(매개변수를 요청 URL로
  흘려보내는 함수), `http-wrapper-unresolved:`.

## `pythograph schema`

```sh
pythograph schema --project <root> [--include-tests] [--settings <module>] [--generated-at <timestamp>] [--format json]
```

bridge-facts v1 문서(`platform: "python"`, `target: "persistence"`, 사실이 없으면 `null`)와 관찰한 관계·컬럼 참조마다
`relation-use` 사실 하나를 표준 출력에 쓴다. isthmus가 `docs/GRAPH-EXCHANGE.md`의 persistence 규칙으로
`platform: "sql"` 문서(schemagraph `facts --document <catalog>`)와 조인한다. 출처를 붙인 전체 규칙은
[docs/PERSISTENCE.md](docs/PERSISTENCE.md)에 있다.

- **Django**: 모델 클래스(추상·프록시·다중 테이블 상속·`Meta` 상속) → 테이블(`<app_label>_<모델>`을 백엔드
  `max_name_length`로 `truncate_name`한 것, 또는 `Meta.db_table`), 필드 → 컬럼(`db_column`, 외래 키 `<이름>_id`,
  M2M 중간 테이블과 컬럼), `INSTALLED_APPS`·`AppConfig`의 앱 라벨, `DATABASES` 백엔드, django.contrib 모델. 사용:
  매니저·QuerySet 사슬, 조회식(`author__profile__city`, 역관계, `attname`, `pk`), `values`·`order_by`·`F`·`Q`·집계,
  `create`·`update` 키워드, 증명한 인스턴스의 관계 매니저·정방향 관계, `raw()`, `RawSQL`, `extra(tables=)`, 커서 SQL.
- **SQLAlchemy 2.x·Flask-SQLAlchemy 3**: Declarative 클래스(`DeclarativeBase`, `declarative_base()`, snake_case 자동
  이름의 `db.Model`), 믹스인, 단일·조인 테이블 상속, `__table_args__`·`MetaData` 스키마, Core `Table`,
  `ForeignKey("t.c")`, `relationship(secondary=)`. 사용: 문장 엔터티(`select`·`insert`·`update`·`delete`·
  `session.query`·`session.get`·`join`), `Model.column`, `Model.relationship`, `Model.query`, `filter_by`, 생성자,
  `table.c.name`, `text()`.
- **SQL 텍스트**: 가족 공유 어휘 추출기(tsograph·dartograph·cartograph·kartograph와 같은 벡터)로 명시 SQL 인자를,
  그 밖에는 대문자 SQL 리터럴을 읽는다(docstring 제외). persistence 생산자 계열 공통 규칙대로 `;`로 나뉜 같은 문장의
  CTE 이름인 한정자 없는 이름, 함수 인자 안 `FROM`의 피연산자(`EXTRACT(YEAR FROM created_at)`·`TRIM`·`SUBSTRING`. 그
  안의 하위 질의는 그대로 센다), `IS [NOT] DISTINCT FROM`의 피연산자는 relation-use가 아니다. 규칙을 문구 그대로
  적용하므로 실제 테이블과 이름이 같은 CTE는 같은 문장에서 그 테이블도 가리고(`WITH users AS (SELECT * FROM users …)`의
  본문이 읽는 `users`, `INSERT INTO users` 대상), 절 단어가 아닌 이름 뒤 괄호 속 DML의 `FROM`
  (`COPY (DELETE FROM t …)`)은 함수 인자로 읽는다.
- **channel**은 코드·매핑이 쓴 관계 이름(한정했을 때만 `schema.table`, 기본 스키마는 추측하지 않음), **method**는
  컬럼, **symbol.usr**는 감싸는 함수·메서드·모델 클래스이며 `routes`와 같은 id다. 백엔드·앱 라벨·Flask-SQLAlchemy
  버전에 따라 갈리는 이름, 풀지 못한 모델·조회식, 증명하지 못한 모듈 상수(`TABLE += ...` 뒤의 `db_table = TABLE`,
  조건부로 다시 대입한 접두사로 만든 `__tablename__`), 증명하지 못한 이름으로 가리킨 Core `Table` 객체(`users`를 다시
  대입한 뒤의 `select(users)`·`__table__ = users`·`secondary=users`), 실행 중에 만든 SQL은 추측하지 않고 `dynamic`
  사실과 `dynamic-relation-names:` 한계로 낸다. 그런 상수를 `execute()`에 넘기면 `unresolved-sql-arguments:`로 센다.
- 테스트 소스(`--include-tests`가 없을 때)와 마이그레이션(Django `migrations/`, Alembic `versions/`)은 읽지 않는다.
  마이그레이션은 과거 스키마를 기술한다.

## `pythograph graph`·`reach`·`impact`

```sh
pythograph graph  --project <root> [--include-tests] [--revision <id>] [--generated-at <timestamp>]
pythograph reach  --project <root> [--dispatch direct|bound|candidates] [--max-depth <n>] [--max-reached <n>]
                  [--roots-from <file|->] [--include-tests] [--revision <id>] [--generated-at <timestamp>]
                  [--format json|agent] [--] <id>...
pythograph impact (reach와 같은 옵션)
```

프로젝트의 파이썬 호출 그래프를 표준 라이브러리 `ast`로 만든다. `graph`는 pythograph 자체 스냅샷(`pythograph-graph` v1),
`reach`는 root가 기대는 심볼(`dependencies`), `impact`는 root에 기대는 심볼(`dependents`)을 isthmus
[`language-traversal` v1](https://github.com/ictechgy/isthmus/blob/main/docs/LANGUAGE-TRAVERSAL.md)로 낸다. id는 `routes`·
`schema`의 `symbol.usr`와 같은 문자열이다. 전체 규칙은 [docs/GRAPH.md](docs/GRAPH.md)에 있다.
`--format agent`는 JSON 문서 대신 코딩 에이전트용 압축 텍스트를 쓴다. 심볼마다 한 줄(최대 20줄, 생략한 수 표시)과 한계 수를
싣는다. isthmus 입력이 아니며 기본값은 `json`이다.

- **정점**: 모듈(`<경로>#<module>`), 함수·메서드·클래스·중첩 정의, 상속 멤버(`<등록 클래스>.<멤버>`, 뷰 핸들러와 정확한
  수신자의 물려받은 멤버).
- **간선**: `call`, `new`(프로젝트 `__init__` 또는 클래스), `callback`, `reference`, `decorator`, `attribute`(클래스 본문
  속성), `inherit`, `dispatch`·`framework`(프레임워크 디스패치). import(절대·상대·별칭·`__init__` 재수출·`*`), 모듈 속성, 생성자,
  프로젝트 클래스의 C3 MRO로 푼 `self`·`super()`, 주석·반환 주석 수신자, 모듈 수준 인스턴스, property를 따라간다.
- **근거 등급**: 정적으로 푼 간선은 `direct`, `self`·`cls`·주석 수신자의 프로젝트 하위 클래스 재정의는 `candidate`다.
  타입을 모르거나 재정의될 수 있는 수신자의 메서드 호출은 수신자로 들어오는 관찰된 값이 모두 프로젝트 클래스 인스턴스일 때만
  `bound` 간선을 둔다(`--dispatch bound`가 따라간다): 생성자, 모듈 수준 인스턴스, `__init__`에서 생성자 매개변수로 받은
  속성(DI), 호출 지점이 모두 프로젝트 안인 함수 매개변수, 팩토리 반환 값. 열린 자리에는 `bound`가 없다: 라이브러리(프로젝트
  루트에 `setup.py`·`setup.cfg`나 `pyproject.toml`의 `[project]`·`[tool.poetry]`)의 공개 함수·클래스·모듈 전역, 프레임워크가
  부르는 진입점(값으로 넘긴 함수, 장식한 함수, 프레임워크 기반 클래스), 계산된 `getattr`·`setattr`과 모듈 이름공간,
  `*args`·`**kwargs` 펼치기, 감싸는 장식자, 값을 모르는 몽키패치 쓰기, `self`·`cls`, 테스트 소스(별도 프로그램). 라이브러리
  코드를 거쳐 돌아오는 값과 타입 모르는 수신자에 대한 계산된 이름의 쓰기는 모델링하지 않는다(`bound-assumptions:`). 공개 앱
  네 개에서 `bound`로 이은 호출이 0건이라 기본은 `direct`를 유지한다. 모듈 전역·클래스 본문 속성은 다시 쓰이지 않을 때만
  정확한 수신자다.
- **추측 없음**: 대상을 모르는 호출은 이유별(`parameter`, `untyped-receiver`, `dynamic-attribute`, `getattr`,
  `dynamic-callee`, `unresolved-import`, `framework-callback` 등)로 세어 정점마다 `unresolvedCalls`로 싣는다. 타입 모르는
  수신자의 호출은 프로젝트가 그 이름을 정의·대입하지 않을 때만 외부로 확정한다.
- **프레임워크 디스패치**: Django 5.2.17·DRF 3.18.1·Flask 3.1.3 설치본 소스를 ast로 읽어 만든 표로 `as_view()` 디스패치 경로
  (`dispatch`·`initial`·권한·`__init__`)와 프레임워크 구현(`ModelViewSet.retrieve` → `get_object` → `get_queryset`,
  `ModelSerializer.save` → `create`)이 부르는 프로젝트 훅을 잇는다. 프레임워크가 클래스 속성으로 만드는 객체
  (`serializer_class`·`permission_classes`)는 `framework-callback` 미해석으로 센다. Celery 태스크(`@shared_task`·`@app.task`. 프로젝트 값이 아닌
  `@<x>.task`는 모두 세므로 Huey·Prefect 같은 다른 태스크 라이브러리도 포함한다)와 Django `@receiver` 함수는 워커·시그널 발송이 부르므로 그래프 호출자가 없고 `framework-dispatch:`로 센다. 태스크를 큐에 넣는
  호출(`task.delay(...)`·`apply_async`·`s`·`si`)은 그 태스크로 가는 `callback` 간선이다.
- **스냅샷 크기**: `graph` 스냅샷은 isthmus 입력이 아니라 256 Mi 문자까지 쓴다(직렬화 중 출력 문자당 약 2바이트를 더 쓴다).
  `reach`·`impact`는 isthmus 입력 상한 16 Mi 문자를 그대로 둔다. 직렬화 방식은 그대로라 상한을 올린 것만으로 16 Mi 문자 이하 스냅샷은 바뀌지 않는다.
- **순회 문서**: `dispatch` 선언, root별 하한 `evidence`, `unresolvedCalls`, 다중 root 단일 패스(root별 오라클과 무작위 비교),
  `--max-depth`·`--max-reached` 잘림, `rootsTruncated`. 정점이 아닌 root는 `symbol` 없이 싣고 문서를 쓴 뒤 64로 끝난다.
  `revision`은 `--revision` 또는 작업 트리가 깨끗할 때의 git HEAD다. 저장소 git 설정을 따르지 않고는 깨끗한지 확인할
  수 없는 작업 트리(서브모듈이 있는 트리, 확인에 쓰는 객체가 빠진 부분 clone)와 HEAD가 분석한 소스가 아닐 수 있는
  트리(assume-unchanged·skip-worktree 표시가 있는 인덱스, git이 추적하지 않는 분석 파이썬 파일·프로젝트 설정 파일, 다른 저장소로 풀리는
  `.git`, [보안](#보안))는 생략하고 스냅샷과 순회 문서에 `revision-unverified:` 한계를 단다. `graphRevision`은 그래프 내용 SHA-256이다.

## 검증

`experiments/oracle/`의 하네스가 스크래치 가상 환경에서 합성 fixture를 import해 pythograph 사실을 Django resolver
순회·DRF 라우터·Flask `url_map`과 비교한다(`tests/test_fixtures.py`가 기록을 오프라인으로 다시 확인한다):

| 대상 | 정밀도 | 재현율 |
|---|---|---|
| `fixtures/django/drf-shop` | 69/69 | 58/59(의도한 dynamic 전방 탐색 패턴 1건) |
| `fixtures/flask/blog-app` | 28/28 | 27/27 |
| HackSoftware/Django-Styleguide-Example `a70ef43`(MIT, 스크래치 복제) | 21/21 | 21/22(DEBUG 전용 `static()` 경로) |

공개 앱 네 개(Django-Styleguide-Example, babybuddy, microblog, netbox — 스크래치에만 복제)에서 프레임워크 resolver 대비
route 정밀도, schemagraph·isthmus 조인율, 핸들러 → relation-use 도달률, 미해석 호출 이유, 실행 시간을 잰 도그푸딩 결과와 고친
문제는 [DOGFOOD.md](DOGFOOD.md)에 있다.

isthmus 공유 적합성 벡터(`conformance/`, isthmus `c76e105`에서 벤더링해 `conformance.lock`으로 고정)의 `producer`·
`producer:pythograph` 사례 149건(`template.grammar`·`template.normalize`·`scope.validate`·`scope.applies`·`dispatch.validate`·SQL 관계 14건과
query 꼬리·보간·정규화·strip·마스킹·`rfc3986`/`httpx-base-url`/`aiohttp-base-url` 결합·래퍼 인자 바인딩의 url-compose 57건)을
100% 통과하고, `dispatch.validate` 검증기는 routes 출력 golden에도 적용한다.

**클라이언트 모의 서버 오라클.** `experiments/client_oracle/`이 합성 클라이언트 `fixtures/client/shop-client`를 스크래치 환경에서
127.0.0.1의 `http.server`로 실행해(이름 해석·연결을 돌려 외부 요청 없음) requests·httpx·aiohttp·urllib가 실제로 보낸 요청을
기록한다. 2026-09-30 기록: 35개 시나리오, 일치 31 · dynamic 4 · 불일치 0(`tests/test_client_oracle.py`가 오프라인으로 다시 확인).

**파이썬 클라이언트 × Django 서버 trace.** `experiments/client_e2e/`가 합성 파이썬 클라이언트(`fixtures/e2e/py-client`)와 Phase 6
Django 서버 기록을 isthmus `trace`(main `3a45450`)로 잇는다. 선택한 route 네 개 모두 파이썬 호출부가 서버 핸들러에 exact로 붙고,
그 호출부를 부르는 화면 함수와 relation-use·테이블까지 이어진다(`tests/test_client_e2e.py`).

**Phase 6 종료 조건(Django 백엔드 × iOS/Android 체인).** `experiments/e2e/`가 합성 Django+DRF 서버(`fixtures/e2e/shop-api`),
Django DDL의 schemagraph 카탈로그, 합성 iOS(cartograph)·Android(kartograph) 클라이언트의 route-call·역방향 순회를 isthmus
`trace`(workspace)로 잇고, 세 질문 — (a) API → DB 테이블 + DB 의존자, (b) API → 클라이언트 호출부 → 영향 심볼, (c) 테이블 → API →
클라이언트 — 의 기대 경로가 일치한다. Android 기록은 kartograph `4c09d91` 이상(Retrofit route-call usr·`baseUrl` 결합)이
필요하고, 그래서 Android 주문·결제 호출이 체인에 붙는다. 기록한 입력·출력을 `tests/test_e2e_trace.py`가 오프라인으로 다시
확인한다(표는
[docs/GRAPH.md](docs/GRAPH.md#phase-6-종료-조건-django-백엔드--iosandroid-체인)).

persistence 명명 벡터(`fixtures/persistence-naming/vectors.json`)는 스크래치 환경에서 합성 모델을 실제 ORM으로 import해
기록한다(`experiments/persistence/run_naming.py`): Django 5.2.17 `_meta` 이름을 백엔드별 `connection.ops`(sqlite3·
postgresql·mysql·oracle)로 인용한 것과 SQLAlchemy 2.0.54·Flask-SQLAlchemy 3.1.1 매퍼다. pythograph는 100% 일치한다
(Django 모델×백엔드 136/136, SQLAlchemy 9/9·Flask-SQLAlchemy 10/10 클래스, 모든 테이블·컬럼). 두 persistence
fixture의 `pythograph schema` 출력을 ORM이 만든 DDL의 schemagraph 카탈로그와 조인하면(`experiments/persistence/run_e2e.py`)
isthmus error가 없다(매치 41·20).

## isthmus 호환

isthmus-cli 0.10.0(npm, `npm install --global isthmus-cli@0.10.0`)이 `platform: "python"`을 받는 발행 버전이다: http
`route-decl`(Django의 `registration-order`와 `order`, 가림 진단 포함), 클라이언트 `route-call`(`routes --role client`),
persistence `relation-use`, trace의 python `forward`·`reverse` 분석(`language-traversal` v1). 그 전 isthmus 릴리스는 python
route-decl·route-call 문서를 입력 오류로 거부한다. 그런 옛 판용 `--dispatch specificity`는 그대로 남아 있다.

## 소스 읽기 상한

파일은 최대 4 MiB와 초과 확인용 1바이트만 읽고, 메모리는 상한 전체를 미리 잡지 않고 실제 내용만큼만 잡습니다(파일
크기, 파이프·텍스트 입력은 64 KiB 조각). `--wrappers`(상한 1 MiB)와 `--roots-from`(상한 16 MiB, UTF-8 바이트 기준)도 같은 방식으로
읽습니다. 디렉터리 열거는 최대 200,000개와 초과 확인용 항목 하나, 깊이는 64까지입니다. 상한을 넘는 디렉터리는
파일시스템 열거 순서에 따른 임의의 일부 대신 전체를 제외하고, 앞서 완전히 순회한 디렉터리의 파일은 보존합니다. 읽지
못한 디렉터리 항목 수는 routes·schema·graph 한계에 남기고,
보이지 않는 모듈에 의존하는 닫힌 세계 `bound` 증명도 막습니다. 이런 한계와 함께 성공한 명령은 여전히 불완전한 분석입니다.

순회는 점 디렉터리(`.git`·`.venv`·`.tox` 등)와 `__pycache__`·`node_modules`·`site-packages`·`htmlcov`·`build`·`dist`·`env`·
`venv` 이름의 디렉터리에 들어가지 않습니다. 다만 `build`·`dist`·`env`·`venv` 디렉터리가 `__init__.py`를 직접 담고
`pyvenv.cfg`가 없으면 프로젝트 패키지로 보고 순회합니다. 이 이름의 디렉터리가 패키지가 아닌 `.py`를 직접 담거나 한 단계 아래에
일반 패키지를 담으면(`shop/build/__init__.py` 없이 `shop/build/handlers/__init__.py`를 둔 namespace 배치) 빌드 산출물이나 가상
환경으로 보고 건너뛰되, 한계(graph `scan-incomplete:`, routes `route-coverage:`·`route-call-coverage:`, schema
`scan-truncated:`)로 세고 닫힌 세계 `bound` 증명을 막습니다. 분석하려면 더 좁은 `--project`를 주세요. setuptools 산출물
디렉터리(`build/lib/…`·`build/lib.<플랫폼>/…`·`build/temp.*`·`build/bdist.*`·`build/scripts-*`) 아래 패키지는 소스 복사본이라
세지 않고, 항목만 많고 파이썬이 없는 산출물 디렉터리도 세지 않습니다.

파일 경로는 모든 사실의 `location.path`와 심볼 id가 되므로, 프로젝트 상대 경로가 UTF-8이 아니거나 교환 형식이 금지하는
문자(NEL을 포함한 C0·C1 제어 문자, U+2028/U+2029)를 담은 파이썬 파일은 분석하지 않습니다. isthmus가 문서 전체를 거부하는
출력을 내는 대신 graph `scan-incomplete:`, routes `route-coverage:`·`route-call-coverage:`, schema `unreadable-sources:`
한계로 셉니다.

`manage.py`가 있는 디렉터리는 Django가 `sys.path`에 넣는 곳이라 모듈 루트입니다. import는 이 디렉터리들(얕은 것부터),
프로젝트 루트, `src/` 순서로 풀고, 모듈 이름은 파일을 담은 가장 깊은 루트를 기준으로 짓습니다. 모듈 루트로 쓰는 `manage.py`
디렉터리는 (깊이, 경로) 순으로 얕은 256개까지입니다. 나머지 디렉터리에서만 풀리는 import는 외부로 보이므로, 그 디렉터리
수를 graph `scan-incomplete:`, routes `route-coverage:`·`route-call-coverage:`, schema `scan-truncated:` 한계로 세고 닫힌
세계 `bound` 증명도 막습니다. 그런 프로젝트는 `--project`를 좁혀 따로 분석하세요. 모듈 루트의 항목은 한 번만 읽으므로,
이름을 풀 때는 그 이름의 첫 성분이 있는 루트에서만 파일시스템을 봅니다.
`graph`·`reach`·`impact`는 쓰는 모듈의 암묵 루트(그 모듈을 담은 가장 바깥 패키지의 부모, 패키지가 아닌 스크립트는 그
디렉터리) 아래에 같은 이름의 패키지·모듈이 있는 절대 import를 외부로 보지 않습니다. `manage.py` 없는
`backend/app/api.py`의 `from app.models import load`는 `unresolved-import`로 세어 순회가 불완전할 수 있음을 알립니다.

구문 트리 중첩이 `graph`·`reach`·`impact`는 128단, 재귀가 더 얕은 `routes`·`schema`는 256단을 넘는 모듈(아주 긴
연산자·속성·호출·첨자 사슬, 긴 `elif` 사슬 등)은 분석하지 않습니다. 생성되거나 조작된 파일 하나가 파이썬 재귀 한도를
넘겨 명령 전체를 끝내지 않게 하려는 것입니다. 이런 모듈은 파싱하지 못한 파일처럼 graph `unparsed-files:`, routes
`route-coverage:`, schema `unreadable-sources:` 한계에 "source nesting too deep to parse" 이유로 남습니다. 공개
패키지에서 100단을 넘는 모듈은 드뭅니다. Python 3.10의 파서는 아주 긴 사슬에서 오류 대신 프로세스가 죽으므로, 3.10에서는
한 논리 줄의 사슬 토큰(이항 연산자·`.`·`(`·`[`)이 50,000개를 넘는 파일을 파싱하지 않고 같은 한계로 남깁니다(그 줄이 얕은
목록이어도 그렇습니다). f-string 치환 필드 안의 사슬도 그 줄에 더해 셉니다(f-string의 사슬 문자를 모두 셉니다). 문자열
주석(`"Mapped[str]"`·`"Client | None"` 같은 전방 참조)도 같은 상한으로 파싱하며, 파싱할 수 없거나(NUL 문자 포함) 너무
깊은 주석은 모르는 주석으로 봅니다. Python 3.13까지의 파서는 중첩을 수로만 막으므로 이 상한 안의 소스로도 작은 C
스택(Windows 주 스레드는 2 MB)을 넘길 수 있습니다. 3.10의 긴 사슬, 3.10·3.11의 겹친 f-string(치환 필드마다 파서를 새로
만들어 괄호·단항 연산자가 쌓입니다), 재귀 한도를 올린 호출자에서 3.11의 긴 사슬, 3.12·3.13의 깊은 단항 연산자가
그렇습니다. 그래서 CLI는 명령의 계산을 어떤 허용 소스라도 담을 스택의 스레드 하나에서 하고(3.10 65 MiB, 3.11 24 MiB,
3.12·3.13 8 MiB. Windows에서는 이 스택을 커밋합니다) 출력·오류는 주 스레드에서 씁니다. 3.14의 파서는 스택을 직접
확인하므로 3.14는 스레드를 쓰지 않습니다. 그래서 3.14에서는 부른 쪽 스택이 아주 작으면(256 KiB 이하) 문법 오류인 소스가
중첩 이유로 보고될 수 있습니다(파싱 여부는 같고 0.3.1과도 같습니다). 종료 코드는 전과 같습니다. 계산 중의 Ctrl+C는 그
스레드에 멈추라고 요청합니다. 그 스레드는 파일 하나를 파싱하기 전, 디렉터리 하나를 열거하기 전, 정의나 모듈 하나를
분석하기 전, 정점 하나를 쓰기 전, change-impact가 파일 하나를 캡처하거나 사본에 쓰기 전, 그리고 git을 기다리거나
`--roots-from`을 읽는 동안 0.1초마다 요청을 보고 풀려
정리(change-impact의 임시 사본 지우기 등)를 마친 뒤 KeyboardInterrupt로 끝납니다. 데몬 스레드를 막은 인터프리터(3.12
이상의 격리 하위 인터프리터)에서는 `--roots-from`을 0.3.1처럼 그 자리에서 읽으므로, 거기서 막힌 읽기는 Ctrl+C를 보지
못합니다. GIL을 쥔 C 호출은 아무것도 끊지
못합니다: 큰 파일 하나의 파싱(잰 기계에서 4 MiB에 약 12초, 느린 기계에서는 더)이나 큰 힙의 순환 GC(3.13 표준 라이브러리
코퍼스에서 최대 약 12초)가 끝날 때까지는 Ctrl+C를 받는 일 자체가 늦습니다(0.3.1과 같습니다). 그 뒤 주 스레드는 다음 확인
자리까지 최대 20초를 기다리는데, 이 시간은 GIL을 놓고 막힌 호출에만 쓰입니다. 두 번째 Ctrl+C는 기다림을 바로 끝냅니다.
큰 프로젝트에서는 그 뒤 인터프리터의 마지막 가비지 컬렉션이 분석이 남긴 객체를 훑느라 더 걸립니다(3.13 표준 라이브러리
코퍼스 후반에서 8–10초, 0.3.1은 17–21초).
두 번째 Ctrl+C나 SIGTERM(처리기를 두지 않습니다)은 change-impact의 `pythograph-change-*` 사본을 임시 디렉터리에 남길 수
있습니다(0.3.1과 같습니다). 쓰는 중의 Ctrl+C는 전처럼 쓰기를 끊습니다. 계산 스레드가 결과를 알리지 못하고 죽으면(빠듯한
`ulimit -v`에서 끝내다 난 MemoryError 등) 주 스레드가 알아채 2로 끝납니다. 분석 대상 소스의 컴파일 경고는 내지
않습니다(3.12의 잘못된 이스케이프 SyntaxWarning은 그 줄을 비밀 값까지 표준 오류에 썼습니다): 파서에는 언제나 파일 이름
`<pythograph-source>`를 주고, pythograph를 import할 때 그 이름의 경고만 무시하는 필터 하나를 겁니다. 호스트가 나중에
넣은 경고 필터가 앞서고, `warnings.resetwarnings()`는 그 필터를 지웁니다. pythograph를 처음 import한 곳이
`warnings.catch_warnings()` 안이면(pytest는 수집과 테스트마다 그 안에서 돌립니다) 필터도 그 블록과 함께 사라지고, 그때
경고는 `<pythograph-source>` 이름으로 소스 줄 없이 나옵니다. 라이브러리로 다른 스레드에서 부르면 3.13까지
128자를 넘는 소스, 3.10의 긴 사슬, 3.10·3.11에서 f-string이 있을 수 있는 소스를 스택이 큰 스레드에서 파싱하고 바로
합류하며, 상한을 넘는 트리는 그 스레드에서 버립니다. 3.13까지 결과는 같습니다. 그 스레드는 인터프리터가 데몬 스레드를
막지 않으면(3.12 이상의 격리 하위 인터프리터만 막습니다) 데몬입니다: 표준 라이브러리의 `Thread.start` 안에 닿은 Ctrl+C는
새 스레드를 작업을 맡기 전에 멈춰 세울 수 있는데, 데몬이면 인터프리터 종료를 막지 않습니다. 끝난 파싱 스레드는 표준
라이브러리의 끝난 스레드 집합에서 스스로 빠져, 부른 쪽이 스레드 객체를 놓을 때 약한 참조 콜백이 돌지 않습니다: 파이썬은
그 콜백의 예외를 버려서 그 사이에 닿은 Ctrl+C가 사라지고 분석이 계속됐습니다(`parse_annotation` 반복에서 3.12는 바꾸기
전 150번 중 2번, 지금은 3.10·3.12 모두 150번 중 0번으로 0.3.1과 같습니다). 그 스레드를 만들 수 없으면(스레드 없는 빌드,
3.10·3.11의 격리 하위 인터프리터, 빠듯한 `ulimit -v` 같은 자원 부족) 0.3.1처럼 기다리지 않고 부른 스레드에서 파싱하되,
사슬 토큰이 2,000개 넘는 논리 줄(3.10), 치환 필드의 식(형식 지정 안의 필드 포함)에 든 f-string 리터럴(3.10·3.11.
토큰으로 나눌 수 없는 소스와, 파서가 거부하는 필드부터 f-string 시작이 보이는 f-string도), `ast2obj` 어림이 8 MiB를 넘는
논리 줄(재귀 한도 10,923 이상의 3.11. f-string이 있을 수 있으면 그 줄의 사슬 토큰 2,769개, 없으면 26,769개부터), 주
스레드가 아닌 스레드에서 부른 128자 넘는 소스는 "could not start a parser thread with a large enough stack" 이유로
남기고 주석은 모르는 주석이 됩니다. 논리 줄은 파서처럼 `\n`·`\r\n`·홀로 선 `\r`에서 끝납니다. 이 규칙은 주 스레드를 8
MiB로 보므로 Windows 주 스레드(2,000,000 B)나 `ulimit -s`를 줄인 환경에서는 0.3.1처럼 규칙 안의 소스도 프로세스를 죽일
수 있습니다(예: 재귀 한도 1만인 3.11의 2만 5천 항 사슬). 3.11에서 f-string 몫 16 MiB까지 더해 어림한 스택이 255 MiB를
넘는 소스(재귀 한도를 아주 크게 올렸을 때 사슬 토큰 약 100만 개 넘는 논리 줄. 묶음·표시 괄호도 세므로 한 줄에 괄호가
100만 개 넘는 평평한 리터럴도 해당)는 3.10의 사슬 상한처럼 파싱하지 않고 중첩 이유로 남깁니다. 스택 크기 설정은 프로세스
전체에 걸립니다. pythograph는 자기 스택 크기 바꾸기를 직렬화하지만 호스트 프로그램이 같은 순간에 만든 스레드는 큰 스택을
받을 수 있습니다. `RLIMIT_AS`가 빠듯하면 CLI 스레드의 스택과 (glibc에서는) malloc 아레나 때문에 0.3.1보다 먼저 메모리가
모자라(종료 2) 끝납니다. 스택 보장은 파싱에 한합니다. 3.10은 깊이 128 분석에서 파이썬 프레임 약 870개를 재귀하므로
(Linux 약 560 KiB, 이전 256자 임계에서 잰 가장 비싼 문자열 주석과 겹치면 약 800 KiB, 지금은 그 이하) 라이브러리로 부르는
스레드에는 1 MiB 이상을 주세요.

그래프 스냅샷의 `statistics.sourceAnalysis`는 정점 대상, 정점에서 제외했지만 추가 문맥으로 읽은 테스트, 전체 파싱
시도의 분모·결과·원인을 나눠 싣습니다. `unparsed-files:`와 `supplemental-test-files:`는 배타적인 범위이며,
`source-budget:`는 두 범위와 겹칠 수 있는 실행 전체 수입니다. 요청하지 않은 테스트는 미시도로 셉니다. 실제 파서의
문법 거부가 있으면 실행 Python과 크기를 제한해 정적으로 읽은 `[project].requires-python`도 알립니다. 대상의 더 새
최소 버전은 환경 차단으로 남습니다. 파서 거부만으로 소스 오류와 실행 Python보다 새 문법을 구분하지 않습니다.
자세한 필드는 [그래프 진단](docs/GRAPH.md)에 있습니다.

실행 하나가 파싱하는 파이썬 소스는 모두 합쳐 64 MiB까지입니다(파싱에 성공한 모듈만 셉니다). 합이 이 예산을 넘게 할
모듈은 파싱하지 않고, 파싱하지 못한 파일처럼 graph `source-budget:`, routes `route-coverage:`·`route-call-coverage:`,
schema `unreadable-sources:` 한계에 "the run's total parsed source would exceed its 64 MiB budget; pass a narrower
--project" 이유로 남깁니다. 명령은 나머지 모듈로 성공합니다. 명령마다 파싱 순서가 정해져 있어(경로 순, import로 닿은
모듈은 처음 필요할 때) 같은 입력이면 실행마다 같은 모듈이 빠집니다. 파싱한 구문 트리는 이름 해석이 어느 모듈로든 돌아갈 수
있어 명령이 끝날 때까지 메모리에 남습니다. 보통 코드는 최대 메모리가 소스 바이트당 약 30–55 B라(sympy 1,532파일
26 MB의 `graph`가 약 1 GB) 예산을 다 채워도 약 2–4 GB입니다. 구문 트리 노드(문맥·연산자 잎 포함)가 1,000,000개를 넘는
모듈도 남기지 않고 같은 한계에 "syntax tree larger than 1,000,000 nodes" 이유로 남깁니다. 설치한 패키지(sympy·torch·
NumPy·SciPy·faker 등)와 표준 라이브러리의 큰 파일을 재 보니 가장 큰 실제 모듈이 약 20만 노드였고, `x = 1` 줄로 채운
4 MiB 모듈은 약 280만 노드로 약 0.9 GB가 남았습니다. 그래서 모듈 하나가 남기는 트리는 약 0.45 GB까지이고, 모듈 하나를
파싱하는 동안의 봉우리는 파일 크기 상한(4 MiB)이 묶어 약 2–3 GB입니다. 노드 상한 아래의 리터럴 위주 모듈(큰 리스트
리터럴·생성된 표·`x = 1` 수천 줄)은 여전히 소스 바이트당 약 220–350 B가 남아, 그런 데이터를 여러 모듈로 나눈 조작
저장소는 예산 안에서도 15–25 GB를 쓸 수 있습니다. pythograph는 이 경우를 아직 막지 않습니다. 신뢰하지 않는 저장소는
운영체제 메모리 제한(cgroup·컨테이너 메모리 제한, Linux `ulimit -v`) 아래에서 분석하세요.

상수 평가는 라우트 문자열·설정값·SQL 텍스트·클라이언트 URL에서 f-string·`+`·목록 리터럴·모듈 상수를 따라갑니다. 같은
상수를 여러 번 참조하는 짧은 사슬(`B = f"{A}{A}…"`, `C = f"{B}{B}…"`)은 그대로 펼치면 단계마다 곱으로 커지므로, 같은 참조는
한 번만 펼치고 이렇게 만든 값은 64 KiB(문자열은 문자 수, 목록은 원소 수와 그 문자 수), 클라이언트 URL 식은 조각 4,096개까지만
만듭니다. 더 큰 값은 모르는 값으로 봅니다. dynamic 라우트·route-call 사실, 읽지 못한 설정값이 되고, SQL 텍스트는
`skipped-sql-literals:` 한계가 됩니다. 문자열 리터럴 하나는 파일 크기 상한(4 MiB)만 받습니다. 8 KiB(템플릿 상한
2,048자의 4배)보다 긴 경로 문자열(연속 `/`를 합친 Flask 규칙, include 접두사까지 이은 Django `path()`·`re_path()`
문자열)과, 그보다 짧아도 리터럴 글자(Flask 변환기 밖, Django `path()` 변환기 자리 밖, `re_path` 묶음 밖)만으로 템플릿
상한을 넘는 경로는 변환하지 않고 너무 긴 템플릿과 같은 dynamic 사실로 냅니다.

라우트 문자열·설정값·SQL 텍스트·schema 이름은 증명한 모듈 상수만 따라가며, 묶음 규칙은 호출 그래프의 안정 전역 판정·
`routes --role client`와 같습니다. 모듈 수준에서 두 번 이상 묶이거나(`+=`, 두 번째 대입, 반복 변수, import),
`if`·`try`·`for`·`while`·`with`·`match` 블록 안에서 묶이거나, 함수가 `global`로 선언하거나, `globals()`(모듈 수준
`vars()`·`locals()`)를 부르는 모듈에 있는 이름은 무조건 대입이 있어도 모르는 값입니다. 여기에 더해 모듈 어디서든
제자리에서 바꾸는 이름(`NAME.append(...)`, `NAME[k] = ...`)도 모르는 값으로 보고, import·star import·모듈 별칭으로
거쳐 가는 모든 모듈의 묶음을 봅니다. 그래서 star import한 설정을 바꾸는 설정 모듈(`from .base import *` 뒤
`INSTALLED_APPS += [...]`)은 그 설정을 모르는 값으로 만듭니다.

클래스 계층(routes·graph의 뷰 클래스, schema의 SQLAlchemy 매핑)은 32단까지만 따라가고 클래스마다 깊이별로 한 번만 펼치므로,
다이아몬드 모양 계층도 지수로 많은 경로 수가 아니라 클래스 수에 비례하는 시간이 듭니다. 파이썬으로는 만들 수 없는
정적 상속 순환이 있으면 지나온 경로에 따라 결과가 달라지는데, 뷰 클래스 하나를 그렇게 다시 펴는 일이 1,024번을 넘으면
남은 기반을 모르는 기반으로 봅니다. 순환을 닫는 Flask 블루프린트 등록(Flask는 등록하다 실패합니다)은 따라가지 않고
`route-coverage:`로 셉니다. 같은 블루프린트를 여러 경로로 등록하면 Flask처럼 경로마다 펼치되 하위 등록 200,000개까지만
펼치고(넘으면 `route-coverage:`), 펼치는 도중 route-decl 사실이 100,000개를 넘어 문서를 낼 수 없게 되면 바로 멈추고
평소의 사실 상한 오류(종료 코드 2)로 끝납니다.

Flask-SQLAlchemy 2의 자동 테이블 이름 규칙(`([A-Z]+)(?=[a-z0-9])`, Flask-SQLAlchemy가 쓴 그대로 둡니다)은 긴 대문자
연속에서 클래스 이름 길이의 제곱만큼 역추적하므로, 1,000자를 넘는 클래스 이름에는 적용하지 않습니다. 메이저 2가
후보이면(2로 선언했거나 한 메이저로 선언하지 않았으면) 그런 클래스의 자동 테이블 이름은 `dynamic` 사실과
`flask-sqlalchemy-naming-unverified:` 한계가 됩니다. `__tablename__`을 적으면 그 이름을 씁니다. 선형인
Flask-SQLAlchemy 3 규칙은 길이와 관계없이 적용합니다.

모듈·패키지 이름 해석과 의존성 선언 파일을 포함해 프로젝트 상대 경로의 모든 성분에서 심볼릭 링크를 검사합니다.
프로젝트 내부를 가리키는 링크도 거부하며, 발견한 같은 링크 경로는 한 번만 셉니다. 디렉터리 순회는 따라갔다면 읽었을
소스를 가릴 수 있는 이름의 링크(끊어진 것을 포함한 `*.py` 이름, 확장자가 없고 순회가 건너뛰지 않는 이름)만 링크 대상에
접근하지 않고 이름으로 골라 세므로, `CLAUDE.md -> AGENTS.md`·`README.md`·`.venv` 같은 링크는 한계가 되지 않고 분석
머신에 무엇이 있는지에 따라 수가 달라지지도 않습니다. 확장자가 있는 디렉터리 링크(`conf.d`)는 세지 않고 확장자 없는
파일 링크(`LICENSE`)는 셉니다. 모듈 해석과 선언 파일 읽기에서 만난 링크는 항상 셉니다. 디렉터리 핸들 상대 `O_NOFOLLOW`를 지원하는 운영체제에서는 순회와 소스 읽기 때 각 성분을 링크를 따라가지
않고 열고, 읽기 전에 열린 파일의 신원도 확인합니다.
다른 운영체제에서는 읽기 전에 경로 성분과 파일 신원을 재검사하지만 원자적인 검사는 아닙니다. 변경 중이 아닌 프로젝트를
분석하세요. 파일시스템 스냅샷이나 동시 변경에 대한 샌드박스는 아닙니다. 분석 대상 Python 코드는 import·실행하지 않습니다.

## 보안

pythograph가 띄우는 외부 프로그램은 프로젝트 루트에서 실행하는 `git` 하나다. `--revision` 없이 `graph`·`reach`·`impact`를
실행하고 프로젝트 루트에 `.git`이 있으면 `revision`을 읽으려고 `git config`·`git ls-files`·`git status`·`git rev-parse`를
실행한다. `change-impact`는 비교할 소스를 캡처하려고 사용자가 준 `--base`·`--head`에 `git rev-parse`(`--end-of-options`
포함)를, `--project`가 저장소 루트인지 확인하려고 `git rev-parse --show-toplevel`을, 커밋에는 `git ls-tree`와
`git cat-file --batch` 한 번을, 작업 트리에는
`git ls-files --cached --others --exclude-standard`와 `git rev-parse --show-object-format`을 실행하며, 각 명령 앞에 같은
`git config` 조회를 한다. `PATH`의 절대 경로 항목에서 처음 찾은 `git`을 쓰고, 프로젝트 안이나 현재 디렉터리에 바로 있는 것은 건너뛴다.
압축본·사본과 함께 온 `.git` 디렉터리는 git이 작업 트리를 읽으며 실행할 명령을 정할 수 있다(git(1)의 "SECURITY").
pythograph는 이 git 호출이 그런 명령에 닿는 것으로 아는 경로를 막는다.

- 호출 바로 앞에서 git이 보는 filter 드라이버와 promisor 설정을 모은다(`filter.<드라이버>.clean`·`smudge`·`process`,
  `extensions.partialClone`, `remote.<이름>.promisor`·`partialCloneFilter`를 `git config -z --includes --get-regexp`로
  읽는다. 저장소 설정과 그 include, 사용자 설정, 시스템 설정을 모두 본다). 드라이버마다 `clean`·`smudge`·`process`를 빈
  명령으로, `required`를 `false`로 덮으므로 git은 어느 것도 실행하지 않는다. `.gitattributes`와 `.git/info/attributes`
  어느 쪽에서 붙인 드라이버든 같다.
- 빠진 객체를 받아 오지 않는다. 부분 clone(promisor 원격이 있는 저장소)은 없는 객체를 그때그때 받아 오고, 그 fetch는 원격
  설정(`remote.<이름>.uploadpack`, `core.sshCommand` 등)을 따른다. 모든 호출에 `GIT_NO_LAZY_FETCH=1`을 주고, 모은 설정에
  promisor 키가 있으면 설정 조회를 뺀 모든 호출에 `--no-lazy-fetch`도 붙인다. 둘 다 git 2.45부터 있다. 옛 git은 환경
  변수를 무시하지만 그 옵션은 시작 전에 거부하므로 부분 clone을 읽지 않는다.
- `core.fsmonitor`, untracked cache, `log.showSignature`, 선택 잠금(`GIT_OPTIONAL_LOCKS=0`, 인덱스를 다시 쓰지 않는다)을
  끈다. pythograph는 `git diff`·`git log`를 실행하지 않는다.
- 서브모듈 안에서는 git을 띄우지 않는다. `git status`는 `--ignore-submodules=all`로 돌고, 인덱스에 서브모듈이 있으면 아예
  실행하지 않는다.
- git이 전송을 시작하거나 대체 객체를 따르지 못하게 한다. 모든 호출에 `GIT_ALLOW_PROTOCOL=""`·`-c protocol.allow=never`·
  `GIT_NO_REPLACE_OBJECTS=1`을 준다(`refs/replace/` 항목이 git이 보고하는 커밋·파일 내용을 바꿔치기하지 못한다).
- `revision`을 읽는 동안 git 명령 하나의 출력을 64 MiB까지만 읽고, 넘으면 git을 멈춘다.
- 이 설정을 모으지 못하거나 드라이버 이름에 `=`·제어 문자·UTF-8이 아닌 바이트가 있으면(git의 `-c`는 첫 `=`에서
  나누므로 그런 드라이버는 덮을 수 없다) 다른 git 명령을 실행하지 않는다.

달라지는 점:

- git-lfs처럼 filter로 정규화되는 파일은 원문으로 비교한다. 그 파일의 git stat 캐시가 낡으면(복사·압축 해제한 트리, touch한
  파일) 작업 트리를 바뀐 것으로 보고 `revision`을 싣지 않는다. 확인하지 못한 깨끗한 `HEAD`를 주장하지 않기 위해서다.
  신뢰하는 checkout이면 먼저 `git status`로 stat 캐시를 새로 고친다.
- 서브모듈이 있는 작업 트리는 `revision`을 자동으로 싣지 않는다. pythograph는 서브모듈 안의 소스도 분석하는데, 서브모듈마다
  자기 설정을 따르지 않고는 깨끗한지 알 수 없기 때문이다. 덮을 수 없는 드라이버 이름이 있으면 git을 아예 실행하지 않는다.
  두 경우 모두 `graph` 스냅샷과 `reach`·`impact` 문서에 `revision-unverified:` 한계를 단다.
- 부분 clone은 이미 있는 객체로만 읽는다. 작업 트리를 확인하는 데 빠진 객체가 필요하거나 git이 2.45보다 오래되면
  `revision`을 싣지 않고 같은 `revision-unverified:` 한계로 이유를 단다. 확인에 쓰는 객체를 모두 가진 부분 clone은 git 2.45
  이상에서 `revision`을 그대로 싣는다.
- HEAD가 분석한 소스가 아닐 수 있으면 `revision`을 자동으로 싣지 않고 `revision-unverified:` 한계로 이유를 단다. git이 찾은
  저장소 루트가 프로젝트 디렉터리가 아닌 경우(빈·깨진 `.git`이면 git이 부모 저장소로 올라간다), 인덱스 항목에
  assume-unchanged·skip-worktree 표시가 있는 경우(`git status`가 그 파일의 변경을 보고하지 않는다. sparse checkout은
  `revision`을 자동으로 싣지 않는다), 분석한 파이썬 파일이나 프로젝트 설정 파일(`pyproject.toml`·`setup.cfg`·`setup.py`, 대소문자 무관)을 git이 추적하지 않는 경우(`.gitignore`가 가린 파일 등),
  추적하지 않는 `pyvenv.cfg`가 추적하는 파이썬 파일을 분석에서 뺀 경우(커밋된 `build/__init__.py` 옆의 무시된 `build/pyvenv.cfg`.
  표식은 디스크의 실제 철자로 대조하므로 대소문자를 가리지 않는 파일 시스템에서 추적하는 `build/PYVENV.CFG`는 그대로 HEAD다),
  git 명령이 64 MiB 넘게 쓴 경우다. `change-impact`는 저장소 루트가 아닌 `--project`를 거부한다.
- 나머지 git 설정은 여전히 git이 무엇을 보고할지를 정하고(예: `core.worktree`), 위에서 막은 경로 밖의 설정은 그대로 믿는다.
  그래서 자동 `revision`은 `.git` 디렉터리만큼만 믿을 수 있다. `.git`을 신뢰하지 않는 트리라면 `--revision <id>`를 준다.
  그러면 git을 전혀 실행하지 않는다.

## 개발

```sh
uv sync
uv run ruff check src tests scripts && uv run ruff format --check src tests scripts
uv run mypy
uv run pytest --cov          # 라인·분기 커버리지 게이트 90%
uv run python scripts/verify_cli_contract.py
```

프레임워크 훅 표는 스크래치 가상 환경(Django 5.2.17·DRF 3.18.1·Flask 3.1.3 설치)의 site-packages로
`python experiments/graph/dump_framework_hooks.py --site-packages <경로>`가 다시 만든다(`--check`는 비교만).

## 실제 변경 분석

`pythograph change-impact --project . --base HEAD~1 --head HEAD`로 두 커밋을 비교한다. `--head`를 생략하면
작업 트리 변경을 분석한다. 소스를 따로 고정해 삭제 caller와 각 시점의 경로, 실제 내용 해시, 파일 seed 이유,
검토/테스트 후보, 미매핑 파일과 한계를 보존한다. 항상 불완전한 결과이며 실패 예측이나 테스트 생략 허가가 아니다.
기존 `impact <id>`는 유지한다. [변경 분석](docs/CHANGE-IMPACT.md)에 예산과 남은 framework 공백이 있다.
내부 순회는 원래 프로젝트의 정규 신원을 보존하고 테스트 후보는 일반 그래프와 같은 경로 규칙을 쓴다.
캡처 누락의 경로·사유와 소스 불확실성을 유지하며 작업 파일·Git 출력은 읽는 중 안전 경계와 예산을 검사한다.
캡처는 Git이 선택한 입력만 포함하며 `bound`는 그 소스가 프로그램 전체라고 가정한다. ignored 런타임 writer가
있으면 일반 그래프와 결과가 달라질 수 있다. 임시 파일 시스템에서 경로가 별칭으로 합쳐지는 경우에는 신원을 섞지
않고 입력 실패로 거부한다.

## 라이선스

MIT
