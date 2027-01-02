# pythograph

앱을 실행하지 않고 Python 함수의 호출 관계와 HTTP 라우트, 데이터베이스 테이블 사용처를 추적합니다.

[![PyPI](https://img.shields.io/pypi/v/pythograph)](https://pypi.org/project/pythograph/)
[![Python versions](https://img.shields.io/pypi/pyversions/pythograph)](https://pypi.org/project/pythograph/)
[![CI](https://github.com/ictechgy/pythograph/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ictechgy/pythograph/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/pypi/l/pythograph)](https://github.com/ictechgy/pythograph/blob/main/LICENSE)
[English](README.md)

## 빠른 시작

**Bash에서 30초 만에 시작하기** · Python 3.10 이상 · pipx를 쓴다면 첫 줄을 `pipx install pythograph`로 바꾸세요.

```bash
uv tool install pythograph
demo=$(mktemp -d)
printf '%s\n' 'def price(): return 10' 'def total(): return price() * 2' > "$demo/shop.py"
pythograph impact --project "$demo" --format agent 'shop.py#price'
```

아래는 `price`를 직접 호출하는 `total`을 찾은 결과 중 한 줄입니다. `d1`은 시작점에서 한 단계 떨어져 있다는 뜻입니다.

```text
  d1 shop.py:2 total [direct] | def total(): return price() * 2
```

| 도구 | 언제 쓰면 좋을까요? | 주의할 점 |
|---|---|---|
| `grep` | 주석까지 포함해 이름이나 URL을 찾을 때 | 문자열을 찾으므로 별칭으로 쓴 곳은 놓칠 수 있습니다. |
| LSP | 편집기에서 정의나 참조 위치로 이동할 때 | 호출 계층과 프레임워크 지원은 언어 서버마다 다릅니다. |
| pythograph | 의존 관계를 추적하고 라우트와 테이블 사용처를 찾을 때 | 실행 시점에는 결과가 달라질 수 있습니다. `limitations`를 확인하세요. |

**여러 언어를 함께 분석하려면 [isthmus](https://github.com/ictechgy/isthmus)에서 시작하세요.** isthmus가 클라이언트 호출과 Python 핸들러, SQL 테이블을 연결합니다.
Python 엔진인 pythograph는 Django, Django REST framework(DRF), Flask, SQLAlchemy를 지원합니다. FastAPI는 import를 감지하지만 **라우트는 추출하지 않습니다**.

<details>
<summary>Flask를 설치하지 않고 라우트 찾기</summary>

빈 디렉터리에서 실행하세요. JSON에 `app.py`의 `GET /items`가 `route-decl` 한 건으로 나옵니다.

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

</details>

## 목적에 맞는 명령 고르기

프로젝트 루트에서 실행하세요. 다른 프로젝트를 분석하려면 `.`을 해당 경로로 바꾸세요.

| 궁금한 점 | 명령 | 결과 |
|---|---|---|
| 이 서비스가 제공하는 엔드포인트는? | `pythograph routes --role server --project .` | [Django URLconf, DRF 라우터와 뷰, Flask/Werkzeug](docs/HTTP-ROUTES.md) → `route-decl` |
| 어디로 요청을 보내나? | `pythograph routes --role client --project .` | [requests, httpx, aiohttp, urllib, 직접 지정한 래퍼](docs/HTTP-CLIENTS.md) → `route-call` |
| 어떤 테이블과 열을 쓰나? | `pythograph schema --project .` | [Django ORM, SQLAlchemy 2.x, Flask-SQLAlchemy 3, SQL 문자열](docs/PERSISTENCE.md) → `relation-use` |
| 어디서부터 추적할 수 있나? | `pythograph graph --project .` | 심볼 ID, 연결 관계, 대상을 찾지 못한 호출이 담긴 [호출 그래프](docs/GRAPH.md) |
| 이번 변경이 어디까지 영향을 주나? | `pythograph change-impact --project . --base HEAD~1 --head HEAD` | 삭제된 호출부와 테스트 후보를 포함한 [변경 전후 보고서](docs/CHANGE-IMPACT.md) |

아직 커밋하지 않은 변경은 Git 루트에서 `pythograph change-impact --project . --base HEAD`로 확인하세요.
Git이 추적하는 파일과 무시하지 않은 새 파일을 함께 비교합니다. 결과는 리뷰와 테스트 범위를 정할 때 참고하세요. 이 결과만으로 테스트를 생략해도 안전한지는 알 수 없습니다.

### 한 심볼에서 양방향으로 추적하기

그래프의 노드 ID를 쓰거나 라우트나 스키마 결과에서 `symbol.usr`를 복사하세요. ID는 `catalog/views.py#ItemView.get`처럼 프로젝트 상대 경로와 점으로 구분한 이름을 합친 값입니다.
빠른 시작을 실행한 셸에서 두 방향으로 추적해 보세요.

```bash
pythograph reach  --project "$demo" 'shop.py#total'
pythograph impact --project "$demo" 'shop.py#price'
```

- `reach`는 `total`이 호출하는 `price`를 찾습니다. `impact`는 반대 방향으로 `price`를 호출하는 `total`을 찾습니다.
- `--format agent`는 `reach`와 `impact`에서만 쓸 수 있습니다. 심볼을 한 줄에 하나씩 최대 20개까지 표시하고 가능하면 소스 한 줄도 보여 줍니다. 생략한 개수, 탐색이 중단된 이유, 찾지 못한 시작점, 분석 한계도 알려 줍니다.
- 전체 탐색 결과와 근거는 기본값인 `--format json`으로 확인하세요. 결과가 비었다면 대상을 찾지 못한 호출(`unresolvedCalls`)이 있는지, 탐색이 중간에 끊겼는지 먼저 살펴보세요.

<details>
<summary>분석 범위 조절하기</summary>

- 기본값인 `--dispatch direct`는 정적으로 확인한 연결만 따라갑니다. `--dispatch bound`를 쓰면 메서드를 호출하는 객체를 프로젝트 안의 인스턴스로 좁힐 수 있는 경우도 포함합니다. `--dispatch candidates`는 하위 클래스가 재정의한 메서드 후보까지 따라갑니다.
- ID를 여러 개 넘기거나 `--roots-from`으로 ID의 JSON 배열이나 bridge-facts 문서를 읽으세요. UTF-8 파일이나 표준 입력(`-`)을 지정할 수 있습니다. `--max-depth`와 `--max-reached`로 깊이와 심볼 수를 제한하고 `--include-tests`로 테스트 심볼을 포함할 수 있습니다.
- 서버 라우트는 기본적으로 `--framework auto`로 찾습니다. Django와 Flask가 모두 감지되면 `--framework django`나 `--framework flask`를 선택하세요. Django 설정 모듈은 `--settings`로, 클라이언트의 HTTP 래퍼는 `--wrappers`로 지정합니다.

### 결정 사항

Django는 등록 순서(`registration-order`), Flask는 구체성(`specificity`)을 따릅니다. 앞선 패턴에 가려지는 Django 라우트도 선언으로 기록합니다.
Django에 `--dispatch specificity`를 지정하면 순서 정보가 빠집니다. 조건부 등록은 `limitations`에 표시합니다.
`dynamic`은 값을 확정할 수 없다는 뜻이고 `pathAnchor: "base"`는 경로 앞에 접두사가 더 붙을 수 있다는 뜻입니다.

</details>

## isthmus 호환

isthmus에는 `routes`와 `schema`가 출력하는 [bridge-facts v1](https://github.com/ictechgy/isthmus/blob/main/docs/GRAPH-EXCHANGE.md) JSON과
`reach`와 `impact`가 출력하는 [language-traversal v1](https://github.com/ictechgy/isthmus/blob/main/docs/LANGUAGE-TRAVERSAL.md) JSON을 전달하세요.
npm의 `isthmus-cli`는 0.10.0부터 이 Python 문서를 받습니다. `graph` 스냅샷과 에이전트용 텍스트는 로컬에서 확인할 때 씁니다.
[클라이언트 → Django → SQL 추적 예시](docs/GRAPH.md#phase-6-종료-조건-django-백엔드--iosandroid-체인)에서 연결 과정을 볼 수 있습니다.

## 요구 사항과 설치

Linux, macOS, Windows에서 Python 3.10 이상을 사용하세요. 분석할 코드의 문법을 지원하는 버전이 필요합니다.
설치한 버전은 `pythograph --version`으로 확인하세요. GitHub 릴리스를 지정하려면
`uv tool install git+https://github.com/ictechgy/pythograph@v0.6.0`을 실행하세요.

<details>
<summary>출력 형식, 경로, 종료 코드</summary>

- 출력은 UTF-8과 LF를 씁니다. Windows에서 출력 바이트를 그대로 파일에 저장하려면 PowerShell 7.4 이상이나 `cmd /c`를 사용하세요.
- `project`는 실제 루트 경로입니다. Windows 드라이브와 UNC 경로에도 `/`를 씁니다. 연결할 문서끼리는 경로 표기가 같아야 합니다. 소스 위치는 상대 경로로 표시하고 줄과 UTF-8 바이트 열은 1부터 셉니다.
- `0`은 명령이 성공했다는 뜻입니다. 결과가 0건이어도 성공할 수 있습니다. `2`는 입력, 처리 또는 출력 오류입니다. `64`는 사용법 오류입니다. 탐색 시작점을 찾지 못할 때도 결과에 해당 ID를 남기고 `64`로 종료합니다. `1`은 예약된 값입니다.
- `bridge-facts` 문서 하나에 최대 100,000건까지 담습니다. 교환 문서는 UTF-16 코드 단위로 최대 16 Mi, 로컬 `graph` 스냅샷은 최대 256 Mi입니다.

</details>

## 소스 읽기 상한

결과가 예상보다 적다면 `graph`의 `statistics.sourceAnalysis`를 확인하고 `--project` 범위를 좁혀 보세요.
파일당 최대 4 MiB를 읽고 모듈당 AST 노드를 최대 1,000,000개까지 보관합니다. 한 번 실행할 때 파싱에 성공한 Python 소스의 합계는 최대 64 MiB입니다.

<details>
<summary>건너뛰는 파일, 파서 제한과 메모리 사용량</summary>

- 최대 200,000개 항목을 깊이 64까지 탐색합니다. 심볼릭 링크, 점으로 시작하는 디렉터리, `__pycache__`, `node_modules`, `site-packages`, `htmlcov`는 건너뜁니다. `build`, `dist`, `env`, `venv`는 바로 아래에 `__init__.py`가 있고 `pyvenv.cfg`가 없을 때만 탐색합니다.
- `manage.py`가 있는 디렉터리 중 최대 256개를 모듈 검색 경로로 씁니다. AST 중첩 깊이 상한은 그래프 분석에서 128, 라우트와 스키마 분석에서 256입니다. Python 3.10에서는 긴 표현식도 논리적 한 줄당 연산자 등 연결 토큰 50,000개로 제한합니다.
- CLI는 Python 3.10에서 65 MiB, 3.11에서 24 MiB, 3.12–3.13에서 8 MiB의 전용 스택을 씁니다. 파서 스레드를 만들 수 없으면 일부 입력을 건너뜁니다. 라이브러리로 호출할 때는 작은 스레드 스택이 넘칠 수 있습니다. 0.3.1 이후 변경은 [파서 변경 이력](CHANGELOG.md)을 참고하세요.
- 소스 크기를 제한해도 메모리 사용량은 더 클 수 있습니다. 리터럴이 많으면 15–25 GB까지 쓸 수 있습니다. 신뢰하지 않는 프로젝트에는 운영체제의 메모리 제한을 적용하고 분석 도중에 파일이 바뀌지 않게 하세요.

</details>

## 보안

pythograph는 표준 라이브러리의 `ast`를 사용합니다. 별도 런타임 의존성이 없고 네트워크를 쓰거나 사용 정보를 수집하지 않습니다.
분석 대상 프로젝트를 import하거나 실행하지 않습니다. 에이전트용 출력에는 소스 코드가 들어갈 수 있으니 공유하기 전에 확인하세요.

<details>
<summary>Git을 실행하는 시점과 검증 범위</summary>

`graph`, `reach`, `impact`는 프로젝트 루트에서 Git을 실행해 작업 트리가 커밋과 일치하는지 확인합니다. 저장소를 신뢰할 수 없다면 세 명령에 `--revision <id>`를 지정해 Git 실행을 건너뛰세요.
`change-impact`는 변경 전후의 소스를 읽을 때 Git이 필요하므로 신뢰하는 저장소에서 사용하세요.

Git 필터, 지연 가져오기, 전송, 대체 객체, 파일 시스템 모니터를 끄고 서브모듈 안에서는 Git을 실행하지 않습니다.
부분 복제본에는 Git 2.45 이상과 분석에 필요한 로컬 객체가 있어야 합니다. 서브모듈, 부분 체크아웃, 누락된 객체 때문에 검증할 수 없다면 `revision-unverified:`를 확인하세요.
다른 Git 설정은 여전히 결과에 영향을 줄 수 있습니다. 파일 검사만으로는 분석 도중의 변경을 막을 수 없습니다.

</details>

<img src="https://raw.githubusercontent.com/ictechgy/pythograph/main/icon.png" alt="pythograph의 푸른박새 마스코트" width="112" height="112" align="right">

## 개발

로컬 검증은 [기여 안내](CONTRIBUTING.md), 공개 프로젝트 측정 결과는 [DOGFOOD.md](DOGFOOD.md),
버전별 변경은 [CHANGELOG.md](CHANGELOG.md), 릴리스 절차는 [RELEASING.md](RELEASING.md)를 참고하세요.

<details>
<summary>프레임워크 규칙을 확인한 버전</summary>

라우트 규칙은 Django 5.2.17, DRF 3.18.1, Flask 3.1.3, Werkzeug 3.1.9에서 확인했습니다.
데이터베이스 매핑 예제에는 SQLAlchemy 2.0.54와 Flask-SQLAlchemy 3.1.1도 사용했습니다. 클라이언트 테스트는 `127.0.0.1`에서 기록한 요청을 다시 검증합니다.

</details>

## 라이선스

[MIT](LICENSE)
