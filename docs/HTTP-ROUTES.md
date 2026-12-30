# HTTP 라우트 선언 규칙 (`pythograph routes --role server`)

pythograph가 Django(+Django REST framework)·Flask 프로젝트에서 isthmus http `route-decl` 사실을 만드는
규칙과, 각 규칙을 확인한 공식 소스를 적는다. 규칙은 추정하지 않고 아래 버전의 설치 패키지 소스를 직접 읽어
확인했다(PyPI에서 스크래치 가상 환경에 설치, 2026-09-29).

| 패키지 | 확인한 버전 | pythograph가 받는 선언 범위 |
|---|---|---|
| Django | 5.2.17 | 메이저 5 |
| djangorestframework | 3.18.1 | 메이저 3 |
| Flask | 3.1.3 | 메이저 3 |
| Werkzeug | 3.1.9 | Flask 3이 요구하는 3.x |

프로젝트의 잠금·요구 파일(`uv.lock`·`poetry.lock`·`pdm.lock`·`Pipfile.lock`·`requirements*.txt`·
`requirements/*.txt`·`pyproject.toml`·`setup.cfg`·`Pipfile`)이 해당 패키지를 위 메이저로 제한하지 않으면
`route-framework-version-unknown:` 한계를 낸다(다른 버전에서는 규칙이 다를 수 있다는 서버 측 공백 신고).

분석 대상 코드는 표준 라이브러리 `ast`로만 읽는다. import·실행·네트워크 접근을 하지 않는다. 정규식은 표준
라이브러리 정규식 파서(3.11+ `re._parser`, 3.10 `sre_parse`)의 구문 트리만 읽고 실행하지 않는다.

## 심볼 id

`symbol.usr`(와 `qualifiedName`)는 `<프로젝트 상대 POSIX 경로>#<어휘적 점 경로>`다. 점 경로는 바깥 선언부터
함수·클래스 이름을 점으로 잇고 `<locals>`는 넣지 않는다. tsograph(`src/lib/jobs.ts#listJobs`)와 같은 모양이다.

| 핸들러 | id 예시 |
|---|---|
| 모듈 수준 함수 뷰 | `catalog/views.py#item_list` |
| 앱 팩토리 안의 함수 | `blog/__init__.py#create_app.index` |
| Django·DRF 클래스 뷰의 method | `catalog/views.py#ItemEditView.get` |
| DRF viewset action | `orders/views.py#OrderViewSet.list`, `…#CartViewSet.set_price` |
| Flask `MethodView` | `blog/views.py#ItemAPI.post` |
| Flask `View`(`methods` 선언) | `blog/views.py#SettingsView.dispatch_request` |

클래스 핸들러 id는 **URL에 등록한 클래스** 기준이다. 메서드를 상속했어도(프로젝트 기반 클래스, DRF
`ModelViewSet.list` 같은 프레임워크 구현) `<등록 클래스 파일>#<등록 클래스>.<메서드>`다. 호출
그래프(`pythograph graph`, [GRAPH.md](GRAPH.md))는 같은 id의 "상속 멤버" 정점을 만들고 정의한 메서드(또는 프레임워크
구현이 부르는 프로젝트 훅)로 잇는다. tsograph가 재수출 이름을 `<파일>#<export 이름>`으로 두고 그래프에 alias 간선을 두는 것과
같은 방식이다. 프로젝트 밖 클래스를 직접 쓴 뷰(`TemplateView.as_view()`)와 API 루트는 usr가 없고
`missing-route-usrs:`(체인 전용)로 센다.

## Django

| 규칙 | 확인한 소스(Django 5.2.17) |
|---|---|
| 루트 resolver는 `URLResolver(RegexPattern(r"^/"), ROOT_URLCONF)`이고 패턴을 목록 순서대로 시도해 처음 맞는 것을 쓴다. include 안에서 맞는 것이 없으면(Resolver404) 다음 패턴으로 넘어간다 → 깊이 우선 순서가 등록 순서 | `django/urls/resolvers.py` `get_resolver`·`URLResolver.resolve` |
| `path()` 문자열은 `^` + 이스케이프한 리터럴 + `(?P<name>변환기 정규식)`이고 endpoint면 끝에 `\Z`를 붙인다. include 접두사는 끝을 열어 둔다 | `resolvers.py` `_route_to_regex`, `django/urls/conf.py` `_path` |
| 기본 변환기: `int` `[0-9]+`, `str` `[^/]+`(생략 시), `slug` `[-a-zA-Z0-9_]+`, `uuid` 소문자 8-4-4-4-12, `path` `.+` | `django/urls/converters.py` `DEFAULT_CONVERTERS` |
| `register_converter(Class, "name")`로 등록한 변환기는 클래스 `regex`를 쓴다. `to_python`의 `ValueError`는 "맞지 않음" | `converters.py` `register_converter`, `RoutePattern.match` |
| `<…>` 안 공백, 식별자가 아닌 이름, 모르는 변환기는 `ImproperlyConfigured` | `_route_to_regex` |
| `re_path()` endpoint는 정규식 텍스트가 `$`로 끝나면 `fullmatch`, 아니면 `search`. include는 항상 `search` | `resolvers.py` `RegexPattern.match` |
| 요청 경로는 퍼센트 디코드한 `path_info`에 맞춘다(라우트 문자열의 `%`는 글자 그대로) | `django/core/handlers/wsgi.py` `get_path_info` |
| `include(arg, namespace=None)`: 모듈 이름 문자열, 모듈 객체, 패턴 목록, `(목록 또는 모듈, app_name)` 튜플. `path(…, (목록, app_name, namespace))`도 include다 | `conf.py` `include`·`_path` |
| 함수 뷰는 모든 method를 받는다. `require_http_methods`·`require_GET`·`require_POST`·`require_safe`(GET·HEAD)가 좁힌다. 이 장식자를 담은 모듈 변수(`only = require_http_methods(["POST"])`)는 증명된 대입을 따라가 읽고, 값에 제한 장식자가 있는데 풀지 못하면 `route-coverage:`를 남긴다. 그 밖의 장식자는 투명하다. 뷰를 겹쳐 감싸면(`only(V.as_view())`) 제한을 모두 적용한 뒤에 GET이 남아 있을 때만 HEAD를 줄인다 | `django/views/decorators/http.py` |
| 클래스 뷰의 `dispatch`에 단 `method_decorator(X)`(클래스 장식자는 `name="dispatch"`)는 `X`가 동사를 좁히면 핸들러와 교집합만 낸다. `X`는 클래스 본문이 그 문장까지 묶은 이름을 먼저 읽고, 본문이 값을 모르게 묶은 이름은 모듈 변수로 대신하지 않는다. 장식자 목록은 목록마다 한 번만 접는다. 물려받은 `dispatch`도 같다. 재정의한 `dispatch`가 부모의 `dispatch`를 부르지 않으면 부모의 제한을 보지 않고, 값을 돌려주는 모든 `return`이 받은 요청을 그대로 넘긴 `super().dispatch(…)`의 응답일 때만 부모의 제한으로 동사를 뺀다. 일부 요청만 부모로 보내거나 모양을 모르면 아는 동사와 `route-coverage:`를 낸다. 인자를 읽지 못하면 아는 동사와 `route-coverage:`를 낸다. 클래스 본문 블록 안에서 묶은 핸들러(`if FLAG: def post`)는 동사를 내지 않고 `route-coverage:`로 남긴다 | `django/utils/decorators.py` `method_decorator`, `View.dispatch` |
| 클래스 뷰: `http_method_names`(기본 get·post·put·patch·delete·head·options·trace) 중 핸들러가 있는 method만 받고 나머지는 405. `get`이 있고 `head`가 없으면 `head = get`. `options`는 `View.options`가 항상 받는다 | `django/views/generic/base.py` `View.setup`·`dispatch`·`options` |
| generic view 핸들러: `TemplateView`·`ListView`·`DetailView`·날짜 뷰 get, `RedirectView` get·head·post·options·delete·put·patch, `FormView`·`CreateView`·`UpdateView` get·post·put, `DeleteView` get·post·delete. 기반 클래스 `BaseDetailView`·`BaseListView`·`Base…ArchiveView`·`BaseDateDetailView` get, `ProcessFormView`·`BaseFormView`·`BaseCreateView`·`BaseUpdateView` get·post·put, `BaseDeleteView` get·post·delete, `DeletionMixin` post·delete. 핸들러가 없는 믹스인(`SingleObjectTemplateResponseMixin`·`MultipleObjectTemplateResponseMixin`·날짜 믹스인)은 투명 | 설치 패키지에서 `hasattr`로 조사 |
| `django.contrib.auth.views`: `LoginView`·`PasswordChangeView`·`PasswordResetView`·`PasswordResetConfirmView` get·post·put, `PasswordChangeDoneView`·`PasswordResetDoneView`·`PasswordResetCompleteView` get, `LogoutView`는 `http_method_names = ["post", "options"]`라 post만(하위 클래스가 `http_method_names`를 다시 선언하면 그 값). `RedirectURLMixin`·`PasswordContextMixin`은 투명 | `django/contrib/auth/views.py`, 설치 패키지에서 `hasattr`로 조사 |
| `APPEND_SLASH`: 경로가 맞지 않고 끝에 `/`를 붙이면 맞을 때만 `CommonMiddleware`가 301로 넘긴다(DEBUG의 POST 등은 RuntimeError). 매칭 자체는 정확하다 | `django/middleware/common.py` `should_redirect_with_slash`·`process_response` |
| `static(prefix, view=serve)`는 `DEBUG`이고 prefix에 host가 없을 때만 `re_path(r"^<prefix>(?P<path>.*)$", serve)`를 더한다. `serve`는 method를 제한하지 않는다 | `django/conf/urls/static.py`, `django/views/static.py` |
| `django.contrib.staticfiles`는 `DEBUG`의 `runserver`에서 `STATIC_URL` 아래 파일을 제공한다 | `django/contrib/staticfiles/handlers.py` `StaticFilesHandlerMixin` |
| `i18n_patterns`는 언어 코드 접두사를 붙인다(설정·활성 언어에 따라 다름) | `resolvers.py` `LocalePrefixPattern` |
| include의 경로 문자열도 앞부분을 소비하는 패턴이라, 맨 앞 include 문자열이 설정값(`path(settings.BASE_PATH, include(...))`)이면 하위 패턴은 그 알 수 없는 접두사 뒤에 붙는다 | `conf.py` `_path`, `resolvers.py` `URLResolver.resolve` |

### 사실로 바꾸는 방법

- **channel**: 루트 `/` 뒤에 include 조각과 endpoint 조각을 순서대로 잇는다(Django가 조각마다 앞부분을 소비하는
  방식과 같다). `path()`는 Django와 같은 정규식으로 바꾼 뒤, `re_path()`는 그대로 정규식 구문 트리로 토큰열을
  만든다. 세그먼트 전체 파라미터는 `{}`, 일부면 리터럴 골격(`files/{}.json`), 한 세그먼트에 둘 이상이면 dynamic과
  `route-coverage:`다. 리터럴은 디코드된 공간의 문자라서 pchar가 아니면 UTF-8로 인코딩하고 `%`는 `%25`가 된다.
- **catch-all**: `/`와 맞을 수 있는 파라미터(`<path:x>`, `.+`)는 마지막 세그먼트 전체일 때만 `{**}`이고 그 밖은
  dynamic이다. Django `path` 변환기는 한 글자 이상이라 `/files`(접두사만)와 맞지 않으므로 0세그먼트 접두사 decl
  (`catchAllPrefix`)을 내지 않는다. `.*`처럼 빈 값을 받으면 빈 값 변형(`/files/`)을 더한다.
- **정규식**: `^`로 시작하지 않는 `search`, 끝이 열린 endpoint, 전후방 탐색, 역참조, `\b` 같은 앵커, 대소문자 무시
  플래그는 dynamic이다. 선택 리터럴(`x?`), 대안(`a|b`), 유한 문자 집합(`[12]`)은 템플릿 여러 개로 펼치고 16개를
  넘으면 dynamic과 `route-template-expansion-capped:`다. 끝 `/?`는 `trailingSlash: "optional"` 하나로 합친다.
  구문 트리 중첩(묶음·대안·반복의 하위 패턴)이 50단을 넘는 정규식은 재귀 변환이 파이썬 재귀 한도를 넘지 않도록
  변환하지 않고 dynamic과 `route-coverage:`("the regular expression nests too deeply")로 낸다.
- **paramConstraints**: `X+` 모양에서 X가 받는 ASCII 문자 집합이 숫자면 `int`, `[-A-Za-z0-9_]`면 `slug`,
  `/`를 뺀 전부면 제약 없음(싣지 않음), 알려진 UUID 정규식이면 `uuid`, `{**}`는 `path`(정보용), 그 밖은 `regex`와
  원문 `pattern`이다. ASCII 밖 문자는 요청에서 퍼센트 인코딩되어 소비자가 평가하지 않으므로 판별에서 뺀다.
  원문에 교환 형식이 금지하는 문자(제어 문자·U+2028/U+2029·짝 없는 서러게이트)가 있으면 `pattern`만 뺀다(소비자가
  문서 전체를 거부하지 않도록). dynamic 사실의 원문 channel도 같은 문자가 있으면 null이다.
- **trailingSlash**: 정적 템플릿은 `strict`(정확 매칭, `APPEND_SLASH`는 넘겨주기일 뿐이라 다른 형태는 핸들러에
  닿지 않는다), 끝 `/?`는 `optional`, `{**}`로 끝나면 생략(unknown)이다.
- **method**: 함수 뷰 `ANY` 또는 장식자가 좁힌 동사, 클래스 뷰는 받는 핸들러 동사다. HEAD는 GET이 있으면
  내지 않고(소비자 `head-as-get`), 클래스 뷰의 자동 OPTIONS도 내지 않는다(`options-any`). 명시한 OPTIONS는 낸다.
  DRF viewset은 같은 연결(`as_view` 사전·라우터 경로)에 GET이 있을 때만 HEAD를 줄이고, 프로젝트 클래스가 직접 정의한
  `options`는 선언으로 남긴다.
  계약 동사 집합(`GET`·`HEAD`·`POST`·`PUT`·`PATCH`·`DELETE`·`OPTIONS`·`TRACE`) 밖 동사(`http_method_names`·viewset
  매핑·장식자 인자의 `purge` 등)는 decl로 내지 않고 한계로 센다(아래 [한계와 스코프](#한계와-스코프)).
- **order**: `dispatch: "registration-order"` 문서의 사실마다 `{group: "django:<ROOT_URLCONF>", index: <깊이 우선
  순번>}`이다. 한 패턴에서 나온 사실(method·펼친 템플릿)은 같은 순번이다. 앞 패턴이 뒤 패턴을 가려도 둘 다
  선언으로 낸다(가림 판정은 소비자의 `route-decl-shadowed` 몫이다).
- **location**: endpoint `path()`·`re_path()`의 경로 문자열 인자(줄, UTF-8 바이트 열). DRF 라우터 경로는
  `router.register()`의 prefix 인자, extra action은 `@action` 장식자, API 루트는 라우터 생성 호출이다.
- **클래스 속성**: 클래스 뷰의 `http_method_names`, DRF viewset의 lookup 속성(`lookup_field`·`lookup_url_kwarg`·
  `lookup_value_regex`·`lookup_value_converter`), `register_converter`·Flask `url_map.converters` 변환기 클래스의 `regex`는
  클래스 사슬과 본문에서 증명할 수 있을 때만 값을 읽는다(`routes/classes.py`).
  - 사슬 순서는 파이썬의 C3 선형화다(외부 클래스와 해석하지 못한 기반은 기반을 모르는 잎이고, 해석하지 못한 기반은 기반을 적은
    자리(클래스, 순번)마다 다른 클래스다. 모듈이 어떻게든 묶지 않은 맨 `object`는 `builtins.object`, `Generic[T]`는
    `typing.Generic`이다. 그 밖의 첨자 기반은 `__class_getitem__`이 무엇을 돌려줄지 몰라 해석하지 못한 기반). C3로 정할 수 없는
    모순 계층(파이썬은 TypeError)은 모든 속성을 모른다. 사슬에서 그 이름을 묶은 첫 프로젝트 클래스가 이기지만, 그 앞에 투명하지
    않은 외부 클래스나 해석하지 못한 기반이 있으면 그 클래스(또는 그 기반)가 먼저 정의할 수 있어 모른다(`class V(View, M)`은
    `View.http_method_names`가 `M`보다 앞선다). 투명한 믹스인(`LoginRequiredMixin` 등)과 표의 `mixin`(`DeletionMixin`, DRF
    `ListModelMixin` 등), `ViewSetMixin`은 가리지 않는다. 프로젝트 클래스가 묶지 않은 이름은 전처럼 프레임워크 기본값(표의
    `LogoutView` 값 포함)이다. 표의 값도 그 앞에 가릴 수 있는 클래스·해석하지 못한 기반이 있으면 모른다. 어느 클래스도 묶지
    않았는데 사슬에 해석하지 못한 기반이 있으면 전처럼 Django 기본값으로 아는 method를 내고 method를 확정하지 못한 뷰로
    센다(아래 한계 표).
  - 한 본문에서는 그 이름을 묶는 마지막 맨 위 문장이 값을 정한다(맨 위 문장은 차례로 모두 실행된다, `class_body_values`).
    그 문장이 이름 대입(값 있는 주석 대입 포함)이면 그 값, 함수·클래스 정의면 리터럴이 아닌 값이다. 그 문장이 조건 없는
    맨 위 `del`이면 그 이름은 이 클래스의 사전에 없어 사슬의 다음 클래스 값을 읽는다(`def post` 뒤 `del post`는 이 클래스의
    핸들러가 아니다). 그 문장이 블록 안 대입·누적 대입·블록 안 `del`·풀어 쓰는 대입·바다코끼리(람다 기본값·매개변수 주석·값 없는 주석 안 포함)·`for` 대상·import이거나,
    이름을 `global`·`nonlocal`로 선언했거나(위치와 무관), 본문이 인자 없는 `vars()`·`locals()`, `exec(…)`·`eval(…)`,
    `sys._getframe()`·`inspect.currentframe()`을 부르면(그 클래스와 사슬에서 그 뒤의 모든 이름) 값을 모른다. 값 식이
    본문이 묶는 이름을 읽어도(`PATTERN = …; regex = PATTERN`, 클래스 사전의 이름이 모듈 상수를 가린다) 모른다. 앞 블록의
    묶음은 뒤의 맨 위 대입이 덮는다. 메서드 본문의 바다코끼리·`exec`는 클래스 사전에 닿지 않아 보지 않는다.
  - 변환기 `regex`는 프레임워크가 만든 객체의 속성을 읽으므로, 사슬에 해석하지 못한 기반이 있거나(그 기반은 프로젝트 클래스의
    하위 클래스일 수 있어 C3에서 어디에 오는지 모른다) 사슬의 프로젝트 클래스가 본문 밖에서 바꿀 수 있으면 모른다
    (`instance_may_set`): 클래스 장식자·클래스 키워드(메타클래스 등)·이름공간 쓰기·`__getattribute__`·기반 클래스의
    `__init_subclass__`, 맨 위 함수 정의가 아닌 방법으로 묶은 생성 메서드, 장식자가 감싼 생성 메서드(`__init__`·`__new__`), `return super().__new__(cls, …)`(나머지 인자는 이름)
    하나가 아닌 `__new__`(다른 객체나 속성을 바꾼 객체를 돌려줄 수 있다), 어떤 객체든 `regex`·`__class__`를 쓰거나
    `setattr`·`__dict__`·`vars`·`exec`·`eval`을 쓰거나 만든 객체를 다른 코드에 닿게 하는 `__init__`. 첫 매개변수(`self`)는
    사슬의 프로젝트 클래스가 리터럴이 아닌 값(함수·property 같은 서술자일 수 있다)으로 묶지 않은 속성의 읽기·쓰기(`self.x`)와
    사슬 안 클래스로의 생성 메서드 위임(`<사슬 클래스>.__init__(self, …)`, `super(<사슬 클래스>, self).__init__(…)`)에만 쓸 수
    있고, 메서드 호출(`self.setup()`), 묶인 메서드 읽기(`register(self.setup)`), property 읽기·쓰기, 다른 호출의
    인자(`configure(self)`, 사슬 밖 `Helper.__init__(self)`), 다른 이름·목록·람다에 담기(`me = self`)는 닿는 것으로 본다.
    `super(…)` 결과도 객체에 묶인 대리자라 `__init__`·`__new__` 밖 속성(`super().setup()`)은 닿는다. 함수나 모듈이 `super`를
    묶었으면(조건부·`global` 포함) 내장 `super`로 보지 않는다.
  - 모르는 `http_method_names`는 `ANY`와 템플릿 스코프의 `route-coverage:`, 모르는 lookup 속성은 그 등록의 경로를 내지
    않는 `route-coverage:`("lookup settings that are not literal"), 모르는 변환기 `regex`는 dynamic이다.

  0.3.1은 본문의 첫 대입만 읽고 사슬을 왼쪽 우선 깊이 우선 근사로 펴서 `http_method_names`를 두 번 대입한 뷰·다이아몬드
  계층에 거짓 method를 내거나 받는 method를 한계 없이 빠뜨렸고, 두 번 대입한 변환기 `regex`·lookup 정규식, 앞선 Werkzeug
  기반이 가린 `regex`로 거짓 템플릿·제약을 냈다(Django 5.2.17·6.1.3 `_allowed_methods()`·resolver, DRF 3.18.3 router,
  Flask 3.1.3 `test_client`로 확인). 본문 밖의 쓰기는 프로젝트 전체에서 찾는다(`routes/class_writes.py`, 테스트 경로 제외):
  `V.http_method_names = …`·`V.http_method_names.remove("post")`·별칭을 거친 변경·`setattr`, 메서드 안
  `self.http_method_names = …`가 있으면 그 클래스의 동사를 확정하지 않고 `ANY`와 한계로 낸다. 읽기만 하는
  쓰임(`len(V.http_method_names)`)은 사실을 그대로 둔다. 수신자가 함수 매개변수면
  (`def narrow(Other): Other.http_method_names.remove("post")`) 이름이 같은 모듈 클래스가 아니라 그 함수에 넘긴 클래스다:
  모듈 수준 함수의 모든 쓰임이 직접 호출이고 인자가 프로젝트 클래스로 풀리면(`narrow(Custom)`) 그 클래스들에, 하나라도
  풀지 못하면(반복 변수 인자, 함수 별칭, 함수 안에서 다시 묶은 이름) 모든 뷰에 닿는다. 호출은 철자가 아니라 풀린 함수로
  찾는다: `from hooks import narrow as restrict` 뒤의 `restrict(Custom)`, `import hooks as h` 뒤의 `h.narrow(Custom)`,
  재수출을 거친 별칭도 같은 함수의 호출이다. 프로젝트 안에서 호출을 찾지 못했거나(설정의 점 경로 문자열·프로젝트 밖에서
  불릴 수 있다), 함수가 그 매개변수를 다시 묶거나, 장식자가 붙었으면 영향 받는 클래스가 없다고 보지 않고 모든 뷰에 닿는
  것으로 본다. 남은 모양: 프로젝트 클래스 장식자·기반 `__init_subclass__`·
  메타클래스가 `http_method_names`·lookup 속성에 쓰는 값은 보지 않는다(변환기 `regex`만 위처럼 본다). 프로젝트 밖 기반 클래스의 값(Werkzeug
  `BaseConverter.regex` 등)은 읽지 않아 `regex`를 정의하지 않은 변환기는 dynamic이다. Flask 클래스 뷰 `methods`는 이 규칙이
  아니라 아래 Flask 절의 판정(사슬 순서는 같은 C3)을 쓴다.

## Django REST framework

| 규칙 | 확인한 소스(DRF 3.18.1) |
|---|---|
| `SimpleRouter(trailing_slash=True, use_regex_path=True)`: 등록마다 목록(`get`→list, `post`→create), `detail=False` action, 상세(`get`→retrieve, `put`→update, `patch`→partial_update, `delete`→destroy), `detail=True` action 순서. viewset에 없는 action은 빼고 남는 동사가 없으면 경로를 만들지 않는다 | `rest_framework/routers.py` `SimpleRouter.routes`·`get_routes`·`get_method_map`·`get_urls` |
| URL 틀: 정규식 모드 `^{prefix}{trailing_slash}$`·`^{prefix}/{lookup}{trailing_slash}$`… prefix는 정규식 조각 그대로, prefix가 비면 앞 `/`를 뗀다. 경로 모드는 `^`·`$`를 뗀 `path()` 문법 | `SimpleRouter.__init__`·`get_urls` |
| lookup: 정규식 모드 `(?P<{lookup_url_kwarg or lookup_field}>{lookup_value_regex, 기본 [^/.]+})`, 경로 모드 `<{lookup_value_converter, 기본 str}:{kwarg}>` | `SimpleRouter.get_lookup_regex` |
| extra action은 `inspect.getmembers` 순서(이름순)이며 `methods` 기본 `["get"]`, `url_path` 기본 함수 이름, `@x.mapping.<method>`로 동사를 더한다 | `rest_framework/viewsets.py` `get_extra_actions`, `rest_framework/decorators.py` `action`·`MethodMapper` |
| viewset `as_view(actions)`는 `get`이 있으면 `head`를 같은 action으로 붙인다 | `viewsets.py` `ViewSetMixin.as_view` |
| `DefaultRouter`는 끝에 API 루트(`path("", APIRootView)`, GET)를 더하고, 모든 패턴 바로 뒤에 형식 접미사 변형을 더한다: 정규식 `\.(?P<format>[a-z0-9]+)/?$`(원본의 끝 `$`·`/`를 뗀 뒤), 경로 모드는 `drf_format_suffix` 변환기(`\.[a-z0-9]+/?`) | `routers.py` `DefaultRouter.get_urls`, `rest_framework/urlpatterns.py` `format_suffix_patterns`·`apply_suffix_patterns` |
| `@api_view(methods)`는 인자가 없으면 `["GET"]`이다 | `rest_framework/decorators.py` `api_view` |
| `APIView`는 `http_method_names` 중 핸들러가 있는 method를 받는다(`allowed_methods`). generic view 핸들러: `ListAPIView` get, `CreateAPIView` post, `RetrieveAPIView` get, `DestroyAPIView` delete, `UpdateAPIView` put·patch, 조합형은 합집합. mixin: `ListModelMixin` list 등 | `rest_framework/views.py`, `generics.py`, `mixins.py`, `viewsets.py`(설치 패키지 조사) |

DRF 사실은 Django 규칙 위에서 같은 방식으로 만든다. `router.urls`는 **처음 접근한 시점**의 등록·속성으로 만든 목록이고
(`BaseRouter.urls`가 `_urls`에 기억한다), `register`만 그 기억을 지운다. 그래서 `first = r.urls` 뒤의
`r.trailing_slash = ""`는 다음 `r.urls`에 보이지 않고(`/x/` 그대로), 그 뒤에 `r.register(...)`가 있으면 새 속성으로 다시
만든다. 대입이 아닌 읽기(`n = len(r.urls)`, `assert r.urls`)도 그때 목록을 만들고, 돌려받는 것은 기억한 목록 객체 자체다:
`first = r.urls; first.clear()`는 다음 `r.urls`도 비우고 `include(r.urls)`도 같은 목록을 문다. 함수에 넘긴 `reset(r.urls)`도
기억한 목록 객체를 넘기므로, 그 함수가 항목을 뺄 수 있으면 그 목록의 경로를 확정하지 않는다. 함수 기본값·장식자
(`def f(a=r.urls)`)는 정의 시점에 평가되는 읽기다. 평가되지 않을 수 있는 자리(조건문, 연쇄 비교의 셋째 피연산자부터 —
`0 > 1 > len(r.urls)`는 `r.urls`를 읽지 않는다 —, 클래스 본문, 매개변수 주석, 값을 모르는 `cond and inspect_urls(r.urls)`의
뒤쪽, 다른 함수에 넘긴 람다의 본문)에서 처음 읽었으면 기억했는지 모르므로 뒤의 속성 대입부터 불투명이다. 함수 인자로 넘긴
`r.urls`도 같은 판정을 따른다. 실행되지 않는 자리의 읽기는 기억을 만들지 않는다: 이름에 묶기만 한 람다의 본문
(`lazy = lambda: inspect_urls(r.urls)`, 기본값은 정의할 때 평가된다)과 앞 피연산자가 정적으로 판정되는 단락 평가·조건식의
건너뛰는 쪽(`DEBUG = False` 뒤의 `DEBUG and inspect_urls(r.urls)`)이 그렇다. 그 뒤의 `r.trailing_slash = ""`는 그대로
반영된다(`/x`). 그 람다를 부르거나(`lazy()`) 그 람다·이 모듈의 함수 이름을 다른 함수에 넘기면(`atexit.register(peek)`)
본문이 읽는 라우터·목록은 불투명이다. 함수를 다른 이름·컨테이너·속성에 옮겨 불러도 같다(`probe = lazy; probe()`,
`fns = [lazy]; fns[0]()`, `holder.cb = lazy; holder.cb()`, `for f in fns: f()`, 다른 함수가 부르는 `def a(): b()`,
인자 안에 담아 넘긴 `run_all([lazy])`). 값 식에 이름이 나오면 받는 이름이 그 함수를 물려받는다고 보는 넓은 판정이고
문장 순서는 따지지 않는다. 길이가 같은 튜플·목록 풀기만 자리끼리 잇는다(`first, second = reset, idle`의 `second()`는
`reset`을 부르지 않는다. 별표가 끼었거나 값이 리터럴이 아니면 모든 자리로 잇는다). 옮기기만 하고 부르지 않으면 읽지 않은 것이다. `urlpatterns.clear()`처럼 항목을 뺄 수 있는
함수를 다른 코드에 넘겼으면(`atexit.register(reset)`) 그 뒤에 더한 항목도 확정하지 않는다. 모르는 기반 클래스를 가진 viewset, 리터럴이 아닌
`trailing_slash`·lookup 속성, 사용자 라우터 하위 클래스는 등록 prefix 아래 `route-coverage:` 스코프로 남긴다.
DefaultRouter의 상세 경로 형식 접미사 변형(`/orders/{}.{}`)은 한 세그먼트에 파라미터가 둘이라 계약대로 dynamic이다.

DRF가 실제로 받는 동사와 URLconf의 최종 모양은 증명한 만큼만 사실로 낸다.

- 라우터 등록과 수동 `ViewSet.as_view({...})`는 같은 판정을 쓴다. 연결한 동사와 `http_method_names`(클래스 사슬,
  `as_view(http_method_names=…)`)의 교집합만 낸다(DRF `dispatch`는 목록에 없는 동사를 405로 거부한다).
  `as_view(**options)`나 읽지 못한 목록이면 연결한 동사 가운데 무엇이 405인지 모르므로 동사를 확정하지 않고 `ANY`와
  `route-coverage:`로 낸다(금지된 POST를 정적 사실로 남기지 않는다). 클래스 본문이 목록을 제자리에서 바꾸면
  (`http_method_names.remove("post")`, 별칭, 첨자 대입, `http_method_names = alias = [...]` 뒤 `alias.remove("post")`)
  처음 적은 리터럴을 최종 값으로 쓰지 않는다(Flask 클래스 뷰 `methods`도 같다). 본문 밖에서 바꿔도 같다
  (`Custom.http_method_names.remove("post")`, 위 "본문 밖의 쓰기"). 연결이 덮지 않은 허용 동사도 viewset이 그 이름의
  메서드를 직접 정의했으면 핸들러다(`ViewSetMixin.as_view`는 연결을 `setattr`로 더할 뿐 `def post`를 지우지 않는다).
- HEAD·OPTIONS: 허용 동사로 거르기 **전에** 프레임워크가 묶는 모양을 채운다. `get`이 있고 `head`가 없으면 `head`도 같은
  핸들러이고(`View.setup`, `ViewSetMixin.as_view`), 프로젝트 클래스가 직접 정의한 `options`는 핸들러다. 거른 뒤 GET이
  남을 때만 HEAD를 GET으로 줄인다. `http_method_names = ["head", "options"]`인 뷰는 GET이 405이므로 HEAD(와 사용자
  OPTIONS)를 그대로 낸다.
- `@action`은 클래스 사전에 남는 정의만 본다. 자식의 일반 메서드·새 `@action`·대입은 부모 action과 그 `.mapping`을
  가린다. `url_path=""`는 DRF처럼 함수 이름이다.
- `DefaultRouter`의 풀지 못한 등록은 스코프를 부모 경로로 넓혀 형식 접미사(`.json`) 요청도 덮는다.
- `urlpatterns` 변경: 이름 대입은 같은 목록을 가리킨다(`extra = urlpatterns; extra.append(...)`). `*=`는 횟수를 정수로
  읽으면 0 이하일 때 목록을 제자리에서 비우고(`urlpatterns *= 0`, 같은 목록을 문 include도 빈다) 2 이상이면 같은 목록에
  항목을 그 횟수만큼 되풀이해 둔다(`[path("old/", v)] * 2` 뒤의 `pop()`·`del urlpatterns[0]`은 하나만 빼므로 `/old/`는
  남는다. 같은 패턴이 되풀이된 만큼 사실을 거듭 내지는 않는다. 되풀이한 자리는 `pop()`·`del`이 셀 때만 따로이고, 펼 때는
  내용(경로 조각·뷰·위치·하위 패턴)이 같은 항목을 한 번만 낸다 — include를 담은 목록을 64번 되풀이하고 그 안의 목록을
  나중에 바꿔도 `/o/i/ok/`는 한 번이고 펼침 예산을 쓰지 않는다. 빈 목록은 몇 번을 되풀이해도 빈 목록이다). 조건 블록이 되풀이한 목록을 잘라 다시 묶으면(`if DEBUG: urlpatterns =
  urlpatterns[:1]`) 빠진 자리의 항목이 조건부라, 그 뒤의 `pop()`·`del urlpatterns[i]`가 뺀 경로를 확정하지 않는다. 남은
  항목의 순서나 횟수까지 달라지면(`urlpatterns[::-1]`) 어느 자리에 무엇이 있는지 모르므로 기존 항목을 모두 조건부로 둔다. 횟수를 읽지 못하거나 되풀이한 항목이 256개를 넘거나
  조건 아래이거나 `+=`·`*=`가 아닌 누적 연산자면 그 목록을 확정하지 않고, 그 뒤의 `pop()`·`del`·조각 대입도 한계를 지우지
  않는다. 리터럴 자리의 원소
  교체·삭제, 전체 조각 대입(`urlpatterns[:] = [...]`은 내용을 통째로 바꾼다), `pop()`·`pop(<정수>)`·`clear()`는 반영하고,
  그 밖의 슬라이스 대입·`del`·`match`·`try*`·반복문 재대입·모르는 함수로의 전달·전역을 쓰는 헬퍼 호출은 닿은
  목록에 불투명 항목(`route-coverage:`)을 남긴다. 그 문장이 항목을 뺄 수 있으면(모르는 자리의 삭제·대입, `remove`, 조건부
  전체 교체) 기존 항목도 조건부 한계로 내린다 — 사라졌을 수 있는 경로를 정적 사실로 남기지 않는다. `include(children)`는
  목록 객체를 물고 있고 Django는 첫 요청 때 읽으므로, include 뒤의 `children.insert(0, …)`·`append`·`clear`·전체 교체는
  모듈이 끝난 시점의 목록으로 include 아래 경로에 반영한다(`format_suffix_patterns`가 복제한 include만 한계로 남긴다). `i18n_patterns(*목록)`의 풀기
  인자를 읽고, `if DEBUG: urlpatterns = [debug] + urlpatterns`는 새 항목만 조건부로 둔다. 중첩 include는 단계마다 자기
  원본 목록과 접두사를 따로 가진다(`include([path("inner/", include(children))])`의 `children` 변경은
  `/outer/inner/…` 아래에 반영한다). 조건부 전체 교체는 두 가지에 공통인 항목만 사실로 두고 나머지를 조건부로 내린다.
  반복문과 헬퍼(전역 읽기, 인자로 받은 목록, 중첩 정의, 메서드)는 본문이 항목을 뺄 수 있으면 기존 항목을 조건부로 내리고,
  더하기만 하면 기존 항목을 사실로 둔다. 목록을 인자로 받는 호출은 호출한 이름이 그 함수 하나만 가리킨다고 증명될 때만
  본문을 본다: 이름에 바로 붙은 정의가 하나이고 모듈이 그 이름을 다시 묶지 않아야 한다(한 번만 묶은 별칭 `run = keep`은
  따라간다). `run = keep` 뒤 `run = list.clear`, `run = keep if DEBUG else list.clear`, 조건 블록·`global`로 다시 묶은
  함수 이름, 반복 변수·컴프리헨션 변수·람다 매개변수로 부른 `run(urlpatterns)`는 모르는 함수로의 전달과 같다.
- 라우터 변경: `SimpleRouter(**kwargs)`와 제3 모듈이 등록한 공유 라우터는 모르는 라우터다. 생성 뒤
  `include_root_view`·`include_format_suffixes`·`trailing_slash` 대입은 반영하고, 그 밖의 속성 대입·`registry` 변경은
  불투명이다.
- 같은 하위 목록을 반복해 펴는 걸음 수(낸 항목과 다시 들어간 include)에 예산을 둔다. 깊은 다이아몬드 include(깊이 22면
  400만 경로)는 끝까지 펴지 않고 예산 밖 패턴을 `route-coverage:`("the expansion budget")로 남긴다. 말단이 빈 목록이라
  아무것도 내지 않는 다이아몬드도 같은 예산에서 멈춘다. `format_suffix_patterns`는 같은 include를 한 번만 변환해 결과를
  함께 쓴다.

## Flask(Werkzeug)

| 규칙 | 확인한 소스(Flask 3.1.3, Werkzeug 3.1.9) |
|---|---|
| `add_url_rule(rule, endpoint=None, view_func=None, provide_automatic_options=None, **options)`: `methods`가 없으면 `view_func.methods` 또는 `("GET",)`. `PROVIDE_AUTOMATIC_OPTIONS`면 OPTIONS를 더한다 | `flask/sansio/app.py` `App.add_url_rule` |
| `@route`는 `add_url_rule`을 부르고 `@get`·`@post`·`@put`·`@delete`·`@patch`(2.0+)는 `methods=[동사]`다 | `flask/sansio/scaffold.py` `route`·`_method_route` |
| Werkzeug `Rule`: `GET`이 있고 `HEAD`가 없으면 `HEAD`를 더한다 | `werkzeug/routing/rules.py` `Rule.__init__` |
| 블루프린트 규칙: `url_prefix.rstrip("/") + "/" + rule.lstrip("/")`, 규칙이 비면 접두사 그대로. 등록 옵션 `url_prefix`가 블루프린트 값보다 앞선다. 중첩은 부모 접두사와 같은 방식으로 잇고, 중첩 블루프린트 자신의 `url_prefix`는 맨 위 블루프린트를 앱에 등록할 때 읽는다 | `flask/sansio/blueprints.py` `BlueprintSetupState.__init__`·`add_url_rule`, `Blueprint.register` |
| `MethodView` 하위 클래스는 본문이 `methods`를 정의하지 않으면 만들어질 때 직접 기반마다 참인 `getattr(base, "methods")`와 `hasattr(cls, 이름)`인 핸들러(get·post·head·options·delete·put·trace·patch) 대문자의 합집합을 `cls.methods`로 둔다(비면 두지 않는다). 본문이 정의하면 그 값이다. 그 밖의 클래스는 보통 속성 조회이고 `View.methods`는 None이다. `as_view`는 `view.methods = cls.methods`로 옮긴다 | `flask/views.py` `MethodView.__init_subclass__`, `View.methods`, `View.as_view` |
| 규칙 문법 `<변환기(인자):이름>`, 인자는 불리언·숫자·따옴표 문자열 | `rules.py` `_part_re`·`parse_converter_args`·`_pythonize` |
| 기본 변환기: `default`·`string`(`[^/]{minlength,maxlength}`, 기본 minlength 1), `int`(`\d+`, signed면 `-?`), `float`(`\d+\.\d+`), `uuid`, `path`(`[^/].*?`, `/`를 넘음), `any(a, b)`, 사용자 변환기는 `url_map.converters` | `werkzeug/routing/converters.py` |
| 규칙은 `/`마다 부분으로 나뉘고 `part_isolating` 변환기만 있는 부분은 요청 경로의 세그먼트 하나에 맞춘다(정규식이 `.+`여도 `/`를 넘지 못한다). `part_isolating`이 아닌 변환기가 있는 부분부터 끝까지는 남은 경로 전체에 맞추는 정규식 하나다. `BaseConverter.part_isolating`은 True, `PathConverter`는 False이고, 하위 클래스 본문이 `regex`를 정의하고 `part_isolating`을 정의하지 않으면 `__init_subclass__`가 `"/" not in regex`로 둔다 | `werkzeug/routing/converters.py` `BaseConverter.__init_subclass__`, `rules.py` `Rule._parse_rule`(`final`), `matcher.py` `StateMachineMatcher.match` |
| `merge_slashes`(기본 True)면 규칙의 연속 `/`를 하나로 합친다 | `rules.py` `Rule.compile` |
| `strict_slashes`(기본 True): 끝 `/` 규칙은 `/` 없는 요청을 308로 넘기고, `/` 없는 규칙은 끝 `/` 요청과 맞지 않는다. False면 양쪽이 규칙에 닿는다 | `werkzeug/routing/matcher.py` `StateMachineMatcher.match` |
| 매칭: 세그먼트마다 정적 전이를 먼저, 동적 전이는 가중치 순으로 시도하고 되돌아간다. method가 맞지 않으면 다른 규칙을 계속 찾고 끝내 없으면 405 | `matcher.py` `StateMachineMatcher.update`·`match` |
| 앱 정적 파일: `static_folder`(기본 `"static"`)가 있으면 `static_url_path`(기본 `/` + 폴더 이름) + `/<path:filename>`을 GET으로 등록한다 | `flask/app.py` `Flask.__init__`, `flask/sansio/scaffold.py` `static_url_path` |

### 사실로 바꾸는 방법

- 문서는 `dispatch: "specificity"`다. isthmus 구체성(리터럴 > 부분 세그먼트 > 제약 있는 `{}` > `{}` > `{**}`)은
  Werkzeug 가중치와 완전히 같지는 않지만, isthmus는 method를 먼저 거르고 경로 후보가 없을 때만 error를 내므로
  차이는 거짓 match 쪽이지 거짓 error가 아니다.
- channel·paramConstraints는 Django와 같은 토큰열 규칙이다. `any(a, b)`는 템플릿 여러 개로 펼치고, `any()` 곱이나
  빈 값 변형이 16개를 넘으면 Django와 같이 dynamic과 `route-template-expansion-capped:`다.
  `string(length=2)` 같은 길이 제약은 `regex`(`[^/]{2}`)다.
- trailingSlash: 규칙 옵션 → `url_map.strict_slashes` 대입 → 기본 True 순서로 정한 값이 True면 `strict`, False면
  `optional`, 리터럴이 아니면 생략이다. `{**}`로 끝나면 생략한다. 대입은 규칙을 맵에 넣는 시점의 값만 쓴다(아래 "등록
  시점").
- method: 선언한 동사에서 GET이 있으면 HEAD를 빼고, 자동 OPTIONS는 목록에 없으므로 내지 않는다. 명시한
  OPTIONS는 낸다(뷰가 직접 처리한다). 계약 동사 집합 밖 동사(`methods=["GET", "PURGE"]`의 `PURGE` 등)는 Django와
  같이 decl로 내지 않고 한계로 센다.
- `methods` 없이 등록한 뷰는 `add_url_rule`이 `view_func.methods`를 먼저 보고 없을 때만 GET을 쓰고, `methods`를 주든
  말든 `view_func.required_methods`를 더한다(Flask 문서 "View Function Options"). 그래서 뷰가 옵션 속성을 달지 않은
  프로젝트 함수(모듈 수준·앱 팩토리 안·클래스 본문의 정의), 클래스 뷰(`Cls.as_view(...)`), 한 번만 묶인 모듈 변수의
  `Cls.as_view(...)`(그 변수에 옵션 속성을 쓰지 않을 때)일 때만 GET이나 클래스의 methods를 낸다. 증명하지 못한 뷰
  식(다시 묶이거나 매개변수·지역 대입이 가린 변수, `login_required(...)`로 감싼 뷰, 프로젝트 밖 함수, `functools.partial`),
  모르는 기반 클래스에서 methods를 받거나 본문 밖에서 `Cls.methods = …`를 대입한 뷰 클래스, 옵션 속성을 다는 함수는
  `ANY`(`methods`를 주면 그 동사) + 템플릿 스코프의 `route-coverage:`다. `provide_automatic_options`는 자동 OPTIONS만
  바꾸고 자동 OPTIONS는 내지 않으므로 보지 않는다. 그 자리에서 만든 `lambda`와 `None`은 속성이 없어 GET이다(한계를
  세지 않는다). 0.3.1은 이런 뷰를 GET으로 냈다.
- 클래스 뷰의 methods는 위 표의 규칙대로 구한다(`routes/flask/view_methods.py`). `MethodView` 하위 클래스가 `methods`를
  정의하지 않으면 직접 기반마다 본문이 정의한 값, `MethodView`가 아닌 기반(믹스인)의 조회 값, 정의하지 않은 `MethodView`
  하위 기반이 물려받은 값을 모으고(클래스마다 한 번 구해 다이아몬드·여러 등록이 다시 쓴다), 등록한 클래스 사슬 전체의 핸들러
  이름을 더한다. 값은 본문 맨 위의 이름 대입(마지막 대입)과 함수 정의만 읽는다. `methods = None`과 빈 모음(`[]`·`set()`)은
  거짓 값이라 GET이고, `View`가 프로젝트 기반보다 앞선 보통 클래스는 `View.methods`에서 조회가 멈춘다. 다음은 값을 모르므로
  `ANY` + 템플릿 스코프의 `route-coverage:`다(쓰는 순서·조건은 따지지 않는다).
  - 조회가 지나는 클래스(기반 포함)에 본문 밖에서 `methods`를 쓴 경우, 옵션 속성을 쓰거나 받은 클래스를 그대로 돌려준다고
    증명하지 못한 프로젝트 클래스 장식자가 있는 경우. 장식한 이름은 장식자가 돌려준 값에 묶이므로, 옵션 속성을 쓰지 않고
    모든 `return`(안쪽 정의 제외)이 첫 매개변수이며 마지막 맨 위 문장도 그것이고 그 매개변수를 다시 묶지 않는 함수만 믿는다
    (팩토리는 그런 안쪽 함수 하나를 돌려줄 때만). 다른 클래스·하위 클래스·None을 돌려줄 수 있는 함수, 프로젝트 클래스(인스턴스를
    돌려준다), 풀지 못한 장식자는 모른다. 프로젝트 밖 장식자(`dataclass` 등)와 다시 묶지 않은 내장 이름은 바꾸지 않는다고
    본다(함수 뷰 장식자와 같은 원칙).
  - 사슬의 프로젝트 클래스가 `type`·`abc.ABCMeta`가 아닌 메타클래스를 준 경우(메타클래스는 상속된다).
  - 본문이 맨 위 대입 밖에서 `methods`를 묶은 클래스의 값(블록 안 대입, 누적 대입, `del`, 풀어 쓰는 대입, 바다코끼리,
    `for` 대상, import, `global`, 맨 위 함수 정의 `methods`), 사슬의 클래스가 블록 안 정의 등으로 핸들러 이름을 묶은
    `MethodView` 하위 클래스의 합집합. 본문이 안쪽 범위 밖에서 인자 없는 `vars()`·`locals()`나 `exec(code)`를 부르면
    클래스 사전의 어떤 이름이든 바뀔 수 있어 위 이름을 모두 모른다. 메서드 안의 지역 변수·`locals()`와 인자 있는 `vars(X)`는
    클래스 사전을 바꾸지 않으므로 보지 않는다.
  - 프로젝트 기반 클래스의 `__init_subclass__`가 옵션 속성을 쓰거나 함수 정의가 아니거나 맨 위 대입 밖에서 묶인 경우,
    본문이 정의하지 않은 `MethodView` 하위 클래스에서 `MethodView`보다 앞선 그 훅이 다음 훅을 반드시 부르지 않는 경우:
    인자 없는 `super()`나 `super(<정의한 클래스>, <첫 매개변수>)`의 `__init_subclass__(…)`를 본문 맨 위 문장에서 부르고 그 앞
    문장에 `return`·`raise`가 없을 때만(안쪽 정의 제외) 부른다고 본다. `super(MethodView, cls)`, 조건 안의 호출, 그 앞의
    `if skip: return`·`try … except: return`, `yield`를 담거나 `async def`인 훅은 부르지 않는다고 본다.

  0.3.1은 기반이 `methods`를 정의하면 그 값만 내서 하위 클래스 핸들러·다른 기반 값을 한계 없이 빠뜨렸고, 기반에 쓴 값·훅·
  장식자·메타클래스·블록 안 묶음을 보지 않아 거짓 method를 냈다. 남은 모양: 같은 모듈에서 다시 묶인 기반 클래스 이름은 마지막
  정의로 푼다(`class B` 두 번, 거짓 사실이 남을 수 있다). 훅이 프로젝트 함수에 클래스를 넘겨 그 함수가 `methods`를 쓰는
  경우(`_fix(cls)`)와 `decorators` 클래스 속성의 장식자가 옵션 속성을 다는 경우는 클래스 뷰 판정이 보지 않는다. 그 쓰기는
  매개변수에 대한 쓰기라 아래 "묶지 못한 옵션 속성 쓰기" 한계가 세지만(그 함수를 다른 곳에서 `@` 장식자로도 쓰면 세지
  않는다) 사실은 그대로다. 받은 클래스를 돌려주는 장식자가 클래스를 프로젝트 함수에 넘겨 그 함수가 `methods`를 쓰는
  경우(`_set(cls)`)도 같다. 상속 깊이 32를 넘는 사슬은 `unknown_bases`로 아는 method + 한계다.
- 옵션 속성 판정은 이름으로만 하고 프로젝트 전체에서 모은다(`routes/flask/view_options.py`, 쓰는 순서는 따지지 않는다).
  - 대상: 어디서든 끝 이름 `X`에 `X.methods`·`X.required_methods`를 대입·주석 대입·누적 대입하거나 `setattr(X, "methods",
    …)`·`X.__dict__["methods"] = …`·`vars(X).update(methods=…)`처럼 리터럴 옵션 이름으로 쓰면 그 이름의 함수·클래스 뷰는
    모른다. 이름이 리터럴이 아닌 `setattr`·`__dict__`·`vars` 쓰기는 대상이 그 모듈에서 정의했거나 그 모듈이 프로젝트에서
    가져온 함수·클래스 이름(`from views import index`의 `index`, `import views` 뒤 `views.index`)일 때만 본다
    (`setattr(user, name, value)` 같은 모델 객체 쓰기를 옵션으로 보지 않는다).
  - 장식자: 등록 장식자 아래(먼저 적용되는) 장식자가 그 속성을 쓰는 프로젝트 함수·장식자 팩토리·클래스(`__call__`·
    `__init__`·`methods` 선언)·클래스 멤버(`Decos.post_only`)·람다이거나, 앱 팩토리 안·클래스 본문의 그런 지역 정의이거나,
    프로젝트 함수가 돌려준 객체의 메서드(`guard = make_guard()` 뒤 `@guard.allow(…)`, 객체의 클래스를 모른다)이거나,
    무엇인지 풀지 못한 장식자(매개변수, 정의를 찾지 못한 이름)면 모른다. 프로젝트 밖 이름, 다시 묶지 않은 내장 이름
    (`staticmethod`·`property`), 프로젝트 밖 생성자로 만든 객체의 메서드(`login_required`, `cache.cached`, 지역
    `limiter = Limiter(app)`의 `limiter.limit`), 겹친 등록 장식자(`@app.route` 아래 `@bp.get`)는 달지 않는다고 본다.
  - 묶지 못한 쓰기: 대상 끝 이름이 프로젝트 함수·클래스가 아니거나 감싼 함수의 매개변수·지역 대입 이름이고(이름이 같은
    프로젝트 함수가 있어도) 장식자로 쓰는 함수·클래스·람다 안도 아닌 쓰기(별칭 `f = view`, 반복 변수, 장식자가 아닌 함수의
    매개변수, 호출 결과)와 옵션을 쓴 대상의 `functools.wraps(X)`·
    `update_wrapper(W, X)`는 어느 뷰에 닿는지 모른다. 모두 `ANY`로 내리면 정밀도를 지나치게 잃으므로 GET 사실은 두고
    스코프 없는 `route-coverage:` 하나로 센다.
- 사용자 변환기(`routes/flask/converter_class.py`·`rules.py`)는 `regex`(위 Django 절의 클래스 속성 규칙)와 `part_isolating`을
  읽는다. 사슬에 Werkzeug 밖 외부 기반·해석하지 못한 기반이 있거나, 인스턴스를 만들 때 `self.regex`를 정할 수 있는 Werkzeug
  변환기(`UnicodeConverter`·`AnyConverter`·`NumberConverter`·`IntegerConverter`·`FloatConverter`)가 있으면 `regex`를 모른다.
  `part_isolating`은 사슬(C3)에서 처음으로 클래스 사전에 값을 둔 클래스가 정한다: `part_isolating`을 본문에 묶은 프로젝트
  클래스, Werkzeug 변환기의 하위 클래스로서 `regex`를 본문에 묶은 프로젝트 클래스(`"/" not in regex`, Werkzeug 변환기를
  상속하지 않는 믹스인의 `regex`에는 훅이 돌지 않는다), 사전에 값이 있는 Werkzeug 변환기(`BaseConverter` True, `PathConverter`
  False, 자기 `regex`가 있는 `IntegerConverter`·`FloatConverter`· `UUIDConverter` True). 값을 물려받는 Werkzeug
  변환기(`UnicodeConverter`·`AnyConverter`·`NumberConverter`)는 그 뒤에 다른 클래스가 없을 때만 True다. 정규식이 `/`와 맞을 수
  있는 변환기가 `part_isolating`이고 그 세그먼트와 앞 세그먼트에 `part_isolating`이 아닌 변환기가 없으면 `/`를 넘지 않는
  `regex` 파라미터(`{}`, 원문 `pattern`)다. 0.3.1은 `regex = ".+"`인 `BaseConverter` 하위 클래스를 `{**}`로 내 Werkzeug가 404로
  거부하는 여러 세그먼트 경로와 맞췄다(Flask 3.1.3 `test_client`로 확인). 다음이면 `part_isolating`을 모르므로 `/`와 맞을 수
  있는 정규식의 규칙은 dynamic과 `route-coverage:`("its part_isolating is not known")다: 리터럴이 아닌 값이나 위 클래스 속성
  규칙의 모르는 묶음, 사슬 순서를 C3로 정하지 못함, 사슬에 Werkzeug 변환기·`object`·`typing.Generic`이 아닌 외부 기반이나
  해석하지 못한 기반이 있거나 Werkzeug 변환기가 없음, 사슬의 프로젝트 클래스가 `part_isolating`을 본문 밖에서 바꿀 수 있음(위
  `instance_may_set`과 같은 조건, 생성 메서드는 `self.part_isolating`), 프로젝트 어디서든 클래스 본문 밖에서 `part_isolating`을
  쓸 수 있는 코드(`scan_part_isolating_writes`). 그 코드는 그 이름의 속성 쓰기, 리터럴 이름의
  `setattr`·`delattr`(`builtins.setattr` 포함)·`__setattr__`, 값으로 넘긴 `setattr`, `exec`·`eval`, 계산한 이름의
  `__setattr__`, 함수·클래스 본문 안이나 대상이 모듈 수준 프로젝트 클래스로 풀리지 않는 계산한 이름의
  `setattr`(매개변수·`cls`·호출 결과 대상, `T = A` 같은 대입 별칭 대상)이면 모든 사용자 변환기에, 모듈 맨 위에서 대상이 모듈
  수준 프로젝트 클래스로 풀리는 계산한 이름의 `setattr(X, name, …)`이면 그 클래스(import 별칭은 풀린 클래스)를 사슬에 둔
  변환기에 닿는다. 프로젝트 밖 코드의 쓰기는 보지 않는다. `part_isolating`을 모르는 변환기가 있는 세그먼트 뒤도 모른다.
  `part_isolating`인데 정규식에 `/`가 있으면 세그먼트가 그 글자를 담을 수 없어 dynamic이다("regex contains /"). `/`와 맞지 않는
  정규식은 `part_isolating`과 무관하게 전과 같다. `part_isolating`이 아니고 정규식에 `/`가 있는 변환기(`[a-z]+/[a-z]+`)는
  전처럼 `{**}`다(두 세그먼트만 받지만 넓게 잡는 쪽이다).
- 장식자를 직접 부른 등록(`app.route(rule)(view)`, `bp.post(rule)(view)` — 문장·대입·주석 대입의 값, 겹친
  `app.route(a)(app.route(b)(view))` 포함)은 수신자가 알려진 앱·블루프린트면 `view_func=view`인 `add_url_rule`과 같다.
  수신자를 모르면 `route`만 한계로 세고, 모르는 수신자의 단축 장식자 모양(`handlers.get(name)(request)`)은 사전 조회 결과
  호출과 구별할 수 없어 보지 않는다.
- 걷개는 함수·클래스 본문(메서드 포함)과 `if`·`try`(`except*` 포함)·`with`·`async with`·`while`·`match`·`for … else`
  블록 안을 모두 걷는다. 호출되지 않는 함수·메서드 안 등록도 사실이 된다(앱 팩토리와 같은 기존 설계). 모듈을 다 걸은
  뒤 이 모양 밖에서 알려진 앱·블루프린트의 등록 메서드를 쓴 곳(`return app.route(rule)(view)`, 목록 원소·호출 인자,
  바다코끼리, `x = app.get`, 클래스에 단 `@app.route` — 부르거나 장식자로 쓰거나 별칭으로 묶은 것만, `if app.get:`·
  `print(app.route)` 같은 단순 참조는 빼고)은 모델링하지 않은 등록으로 센다.
- 이름은 파이썬처럼 가린다: 함수 매개변수·지역 대입(바다코끼리 대상 포함)·클래스 본문 대입과 안쪽 함수가 `nonlocal`로
  다시 묶는 바깥 함수 이름은 같은 이름의 바깥 앱·블루프린트·뷰를 가리고(그 등록은 모르는 수신자로 센다), 클래스 본문의 이름은 그 본문에서만 보이며 메서드에서는 보이지 않는다. 클래스 본문의
  대입(`class C: app = Flask(...)`)은 객체로 두지 않는다.
- `Flask(...)`·`Blueprint(...)`는 모듈 수준과 함수(앱 팩토리) 안 대입에서 찾고, 이름은 반복 변수(리터럴 목록을
  도는 `for`) → 함수 지역 → 바깥 함수 → 모듈 → import 순서로 푼다. 앱 팩토리 안의 import(`from app.auth import bp
  as auth_bp`, `from . import main` 뒤 `main.bp`)도 그 함수와 안쪽 함수의 지역 묶음으로 따라가며, 지역에서 묶은 이름은
  같은 이름의 모듈 수준 import를 가린다.
- 모듈 수준 앱·블루프린트 이름은 상수 평가와 같은 묶음 판정을 지나야 그 객체로 본다(두 번 이상·조건부로 묶이거나
  `global`로 다시 묶이는 이름 등, import·모듈 별칭으로 거쳐 간 묶음도 본다). 지나지 못한 이름은 실행 경로에 따라 다른
  객체를 가리킬 수 있으므로(`bp = Blueprint(…, url_prefix="/api")` 뒤 `if V2: bp = Blueprint(…, url_prefix="/v2")`)
  그 이름에 단 규칙과 그 이름을 거친 블루프린트 등록은 `pathAnchor: "base"`(규칙만)와 `unresolved-route-prefix:`이고,
  그런 앱의 정적 파일은 스코프 없는 `framework-provided-routes:`다. 함수(앱 팩토리) 안에서 같은 이름에 다시 만든
  `Flask`·`Blueprint`는 생성 호출마다 다른 객체로 두고 문장 순서대로 묶는다(다시 만든 객체가 앞 객체의 접두사를 덮거나
  등록하지 않은 객체가 루트로 새지 않는다). 조건 블록에서 다시 묶인 지역 이름은 어느 객체인지 확정하지 않는다.
  `app: Flask = Flask(__name__)` 같은 주석 대입도 객체다.
- 앱에 닿는 등록을 찾지 못한 블루프린트의 규칙은 `pathAnchor: "base"`(규칙만)와 `unresolved-route-prefix:`다.
- 등록 시점: `url_map.strict_slashes`·`merge_slashes`·사용자 변환기(`url_map.converters[...]`)는 규칙을 맵에 넣는 시점의
  값으로 읽는다(Werkzeug `Map.add`가 그때 규칙에 묶는다). 앱 규칙은 규칙을 단 문장, 블루프린트 규칙은 `register_blueprint`
  문장이 그 시점이다. 뒤에 바꾼 설정은 앞서 단 규칙에 닿지 않는다. 조건 블록 안의 쓰기와, 등록과 다른 자리(다른 함수·모듈)에서
  쓴 설정은 한 번뿐이어도 등록과의 앞뒤를 증명하지 못하므로 값을 확정하지 않는다(trailingSlash 생략, 변환기는 dynamic).
  먼저 단 `/strict`에 별도 함수의 `strict_slashes = False`를 소급하지 않는다. `merge_slashes`를 증명하지 못했는데 규칙에
  `//`가 있으면 합친 경로(`/a/b`)만 내지 않고 dynamic과 `route-coverage:`로 낸다. 규칙별 옵션이 맵 기본값보다 앞선다:
  `@app.get("/a//b", merge_slashes=False)`·`add_url_rule(..., merge_slashes=False)`는 `/a//b` 그대로이고(Werkzeug `Rule`은
  옵션이 None일 때만 맵 값을 쓴다), `**options`로 넘긴 옵션은 모르는 값이다. 설정 쓰기는 모양을 가리지 않는다: 값 있는 주석
  대입(`app.url_map.merge_slashes: bool = False`, `child.url_prefix: str = "/new"`)은 보통 대입과 같고, 누적 대입·묶음
  대상·이름이나 값을 모르는 `setattr`·`delattr`·`app.url_map = Map(…)`은 값을 모르는 쓰기라 기본값으로 확정하지 않는다.
  이름이 리터럴인 `setattr(app.url_map, "merge_slashes", False)`는 내장 함수임을 증명했을 때만 보통 대입처럼 읽는다: 모듈이
  어느 범위에서든 `setattr`·`delattr`를 다시 묶었으면(`def setattr(*args): pass`, import·star import, 대입, 매개변수) 그
  호출이 무엇을 하는지 모르므로 값을 모르는 쓰기다. `builtins.setattr(…)`·`import builtins as b`의 `b.setattr(…)`·
  `from builtins import setattr as put`의 `put(…)`은 호출 자리의 범위에서 `builtins` 모듈의 함수로 풀리고 맨 앞 이름을
  모듈이 import 한 번으로만 묶을 때 내장이다. 묶는 자리는 `Name` 대입뿐 아니라 이름을 문자열로 담는 구문도 센다:
  `match` 패턴 캡처(`case {"handler": put}`, `case [*put]`, `case {**put}`), `except … as put`, 함수·클래스 정의,
  `global`·`nonlocal`, 타입 매개변수. `globals()`를 쓰는 모듈과 `global`로 선언한 이름도 증명하지 못한다(맨 이름
  `setattr(…)`도 같다). `def create_app(builtins): builtins.setattr(…)`처럼 매개변수·지역 이름·모듈
  재대입·star import가 그 이름을 가릴 수 있으면, 그리고 증명하지 못한 `<무엇>.setattr(…)`이면 값을 모르는 쓰기다. 블루프린트 자신의 `url_prefix`는 **앱에
  올리는 등록 시점**의 값이다: `parent.register_blueprint(child)` 뒤 `child.url_prefix = "/new"`를 쓰고
  `app.register_blueprint(parent)`를 부르면 `/p/new/x`다(등록 옵션 `url_prefix`가 있으면 그 값). 그 등록과 다른 자리에서 쓴
  접두사는 `pathAnchor: "base"`와 `unresolved-route-prefix:`다.
- `**options`로 넘긴 인자는 기본값으로 두지 않는다. 규칙의 `methods`는 `ANY`와 `route-coverage:`, `strict_slashes`는 생략,
  블루프린트·등록의 `url_prefix`는 base 앵커, 앱의 정적 경로는 스코프 없는 `framework-provided-routes:`다.
- `register_blueprint(blueprint=bp)` 키워드도 읽는다. 풀지 못한 인자(함수 반환값, 모르는 이름)는 `route-coverage:`로 남기고,
  소유자가 증명한 앱이고 접두사가 리터럴이면 그 `templatePrefixes` 스코프로 좁힌다.
- `Cls.as_view(...)`의 클래스 식은 등록 문장의 범위에서 푼다. 매개변수·지역 대입이 가린 이름은 모듈 클래스로 확정하지 않는다.

## 한계와 스코프

| 상황 | 결과 |
|---|---|
| 설정 모듈·`ROOT_URLCONF`를 찾지 못함 | 사실 0건 + `route-coverage:` |
| `FORCE_SCRIPT_NAME` 설정 | 모든 사실 `pathAnchor: "base"` + `unresolved-route-prefix:` |
| 증명하지 못한 모듈 상수·설정: 모듈 수준에서 두 번 이상 묶임(`+=` 포함), `if`·반복문·`try`·`with`·`match` 블록 안 대입, 함수의 `global` 재대입, `globals()`(모듈 수준 `vars()`·`locals()`)를 부르는 모듈, 모듈 어디서든 `NAME.append(…)`·`NAME[k] = …` 같은 제자리 변경. import·star import·모듈 별칭으로 거쳐 간 모듈의 묶음도 본다 | 모르는 값이다(마지막 무조건 대입이 있어도). 경로 문자열은 dynamic 사실 + `route-coverage:`("… is not a literal"), method 목록은 method를 확정하지 못한 뷰와 같고, 설정은 읽지 못한 설정이다(조건부 `FORCE_SCRIPT_NAME`은 base 앵커 + `unresolved-route-prefix:`, `INSTALLED_APPS`는 스코프 없는 `framework-provided-routes:`). 설정 모듈이 star import로 합친 기반 설정을 바꾸면(`INSTALLED_APPS += [...]`) 그 설정도 같다. 그런 이름이 가리키는 Flask 앱·블루프린트에 단 규칙과 그 이름을 거친 블루프린트 등록은 `pathAnchor: "base"` + `unresolved-route-prefix:`, 그런 앱의 정적 파일은 스코프 없는 `framework-provided-routes:`다 |
| 조건문(`if`·`try`) 안 등록 | decl 대신 `route-coverage:`, 템플릿을 확정하면 `templates` 스코프 |
| 반복문으로 만든 목록, 모르는 호출·식, 모르는 호출로 바꾼 목록 | 그 자리에 `route-coverage:`, include 접두사가 정적이면 세그먼트 경계 `templatePrefixes` 스코프 |
| 프로젝트 밖 URL 모듈 include | Django·DRF 모듈이면 `framework-provided-routes:`, 그 밖은 `route-coverage:`, 접두사 스코프 |
| `admin.site.urls` | `framework-provided-routes:` + 접두사 스코프(`/admin`) |
| `static()`(DEBUG 전용) | `framework-provided-routes:` + 접두사 스코프, prefix를 모르면 스코프 없음 |
| `django.contrib.staticfiles` | `framework-provided-routes:` + `STATIC_URL` 접두사 스코프(외부 host면 없음, 모르면 스코프 없음) |
| `INSTALLED_APPS`를 읽지 못함 | `framework-provided-routes:`(스코프 없음) |
| Flask 정적 파일 | `framework-provided-routes:` + `templatePrefixes: [static_url_path]`, `methods: ["GET", "HEAD"]` |
| 라우트를 따로 등록하는 Flask 확장(flask_restful·flask_restx·flask_smorest·connexion·flask_appbuilder·flask_admin) import | `route-coverage:`(스코프 없음) |
| Flask 규칙·블루프린트·`register_blueprint`의 `subdomain`·`host`·`redirect_to`, 앱의 `host_matching`·`subdomain_matching`·`static_host` | 경로 사실은 그대로 내고 등록마다 `route-coverage:`(스코프 없음). 끈 리터럴(`False`·`None`·빈 문자열)로 준 옵션은 Flask 기본값과 같아 세지 않는다. host는 조인 키가 아니라 다른 호스트로 가는 같은 경로 호출과 이어질 수 있고, `redirect_to` 규칙은 핸들러 대신 리다이렉트로 끝날 수 있다 |
| 지원하지 않는 서버 프레임워크(FastAPI·Starlette·Litestar·Sanic·Falcon·Tornado·`aiohttp.web`·Bottle·Pyramid·Quart) import | 그 라우트는 사실이 되지 않고, import한 모듈 수를 `route-coverage:`(스코프 없음)로 센다. Django·Flask 사실은 그대로다 |
| Flask 블루프린트 등록 순환(자기 자신이나 등록 경로의 조상을 다시 등록. Flask는 그런 앱을 등록하다 실패한다) | 순환을 닫는 등록을 따라가지 않고 `route-coverage:`(스코프 없음). 순환에 닿기 전 등록의 사실은 그대로다 |
| 풀지 못한 `register_blueprint` 인자(함수 반환값, 모르는 이름, `**options`로만 준 블루프린트) | 그 블루프린트의 규칙은 사실이 되지 않고 등록마다 `route-coverage:`. 소유자가 증명한 앱이고 접두사가 리터럴이면 `templatePrefixes` 스코프, 아니면 스코프 없음 |
| 모델링하지 않은 `urlpatterns`·라우터 변경(전체가 아닌 슬라이스 대입·모르는 자리의 `del`·`remove`·`match`·`try*`·반복문 재대입·모르는 함수로의 전달·전역을 쓰는 헬퍼, `format_suffix_patterns`가 복제한 include 뒤 변경, `SimpleRouter(**kwargs)`, 제3 모듈이 등록한 공유 라우터) | 닿은 목록마다 `route-coverage:`(include 접두사를 알면 그 스코프). 항목을 뺄 수 있는 문장이면 읽은 패턴도 조건부 한계로 내리고, 더하기만 하는 문장이면 읽은 패턴은 그대로 낸다 |
| 같은 하위 목록을 반복해 펴는 include 격자가 펼침 예산(낸 항목과 다시 들어간 include 걸음)을 넘음 | 예산 밖 패턴을 내지 않고 `route-coverage:`(스코프 없음) |
| 같은 블루프린트를 여러 경로로 등록한 격자(Flask는 경로마다 규칙을 다시 등록한다) | 경로마다 펼친다. 펼친 하위 등록이 200,000개(사실 상한의 두 배)를 넘으면 나머지를 따라가지 않고 `route-coverage:`(스코프 없음). 펼치는 도중 계약 동사 사실이 100,000개를 넘으면 바로 멈추고 사실 상한 오류(종료 2)로 끝난다 |
| method를 확정하지 못한 뷰(모르는 기반 클래스·장식자 인자·뷰 식) | 아는 method 또는 `ANY` + 그 템플릿 `templates` 스코프의 `route-coverage:` |
| 알려진 Flask 앱·블루프린트로 찾지 못한 수신자의 등록(`def register(app)` 같은 함수 매개변수, 매개변수·클래스 본문이 가린 이름, `self.app` 같은 속성, `app = create_app()`처럼 호출 결과를 담은 이름, `current_app`, 다른 패키지에서 import한 앱, Flask 하위 클래스 인스턴스), 수신자를 모르는 `x.route(rule)(view)`, 걷개의 모양 밖에서 쓴 알려진 앱의 등록 메서드 | 사실로 내지 않고 등록마다 `route-coverage:`(스코프 없음, 그 객체가 접두사 있는 블루프린트일 수 있다). 테스트 대역(`mock`·`unittest.mock`)과 지원하지 않는 서버 프레임워크의 이름·그 생성자로 만든 객체(`bottle.route`, 모듈·함수 안과 메서드의 `self.X`에 담은 `FastAPI()`·`APIRouter()`·`bottle.Bottle()`·`Quart()`)는 그 import 한계가 이미 세므로 세지 않는다(`h.web = bottle.Bottle()`·`bottle.default_app().route`는 센다). Flask 하위 클래스(`class MyFlask(Flask)`)는 `route`·`add_url_rule`을 재정의할 수 있어 앱으로 모델링하지 않고 센다 |
| 뷰 함수 옵션 속성(`methods`·`required_methods`)을 다는 함수·클래스 뷰(프로젝트 어디서든 그 이름의 쓰기, 등록 장식자 아래에서 달 수 있는 장식자) | `ANY`(`methods`를 주면 그 동사) + 그 템플릿 `templates` 스코프의 `route-coverage:` |
| 프로젝트 함수·클래스에 묶지 못한 옵션 속성 쓰기(별칭, 반복 변수, 장식자가 아닌 함수의 매개변수, 옵션을 쓴 대상의 `functools.wraps`·`update_wrapper`) | GET 사실은 그대로 두고 쓰기마다 `route-coverage:`(스코프 없음). 다른 이름으로 단 속성(`alias.methods`)은 원래 함수에 이르지 않는다 |
| 뷰 클래스 상속 사슬이 32단을 넘음, 또는 정적 상속 순환이 촘촘해 같은 클래스를 경로마다 1,024번 넘게 다시 펴야 함(파이썬으로는 만들 수 없는 계층) | 넘는 기반을 모르는 기반으로 본다(method를 확정하지 못한 뷰와 같다). 다이아몬드 상속은 (클래스, 깊이)마다 한 번 펴므로 경로 수와 무관하다 |
| 계약 동사 집합 밖 method(`PURGE`·`PROPFIND` 등: Flask `methods`, Django `http_method_names`, viewset 매핑, `require_http_methods`·`api_view`·`@action` 인자) | 그 method의 decl을 내지 않고 등록마다 `route-coverage:`. 템플릿을 확정한 root 앵커 등록이면 그 `templates` 스코프(스코프 `methods`에는 계약 동사만 쓸 수 있어 싣지 않는다), dynamic·base 앵커면 스코프 없음 |
| 템플릿으로 확정할 수 없는 경로 | dynamic 사실 + `route-coverage:`(펼침 상한은 `route-template-expansion-capped:`) |
| 경로 원문(Flask 규칙은 연속 `/`를 합친 뒤, Django는 include 접두사까지 이은 `path()`·`re_path()` 문자열)이 8 KiB(템플릿 상한 2,048자의 4배)를 넘거나, 리터럴 글자(Flask 변환기 밖 글자, Django `path()` 변환기 자리 밖 글자와 `re_path` 묶음 밖에서 반복 기호가 붙지 않은 리터럴)만으로 템플릿 상한을 넘음 | 변환하지 않고 템플릿 상한 초과와 같은 dynamic 사실 + `route-coverage:`("… (too-long)"). 변환 비용이 원문 길이를 따라 늘고, 같은 긴 상수를 경로마다 재사용하면 경로 수만큼 곱해지기 때문이다. 원문은 8 KiB보다 긴데 템플릿은 짧았을 극단(아주 긴 파라미터 이름·변환기 인자·파라미터 정규식)도 dynamic이다. 리터럴만으로 상한을 넘는 경로는 펼침 상한보다 먼저 판정되어 `route-template-expansion-capped:` 대신 이 한계가 될 수 있다 |
| f-string·`+`·목록 리터럴·모듈 상수로 만든 경로 문자열·설정값이 64 KiB를 넘음(같은 상수를 여러 번 참조하는 사슬 `B = f"{A}{A}…"`) | 모르는 값으로 본다. 경로는 리터럴이 아닌 경로처럼 dynamic 사실 + `route-coverage:`("… is not a literal"), 설정값은 읽지 못한 설정과 같다. 같은 상수는 한 번만 펼친다 |
| i18n 접두사 | 그 아래 사실 `pathAnchor: "base"` |
| 맨 앞 include 문자열이 리터럴이 아님(앞 조각이 빈 문자열·`re_path`의 `^`·언어 접두사뿐) | 그 조각을 떼고 하위 사실 `pathAnchor: "base"` + `unresolved-route-prefix:`. 앞에 리터럴 경로가 있으면 dynamic |
| 프로젝트 밖 핸들러(usr 없음) | `missing-route-usrs:`(체인 전용) |
| 파싱 실패(문법 오류·실행 중인 파이썬보다 새 문법·UTF-8 아님·4 MiB 초과·구문 트리 중첩 256단 초과·구문 트리 노드 1,000,000개 초과·실행당 파싱 총량 64 MiB 초과), 교환 형식이 쓸 수 없는 파일 이름(UTF-8 아님·제어 문자·U+2028/2029), 소스를 가릴 수 있는 심볼릭 링크, 순회 상한(200,000 항목, 깊이 64), 모듈 루트로 쓰지 않은 `manage.py` 디렉터리(얕은 순 256개 밖, 그 디렉터리에서만 풀리는 import는 외부로 본다) | `route-coverage:` |
| 버전 선언을 확인하지 못함 | `route-framework-version-unknown:` |

스코프는 그 한계가 가릴 수 있는 모든 요청의 상한일 때만 싣는다. 스코프는 문서 조립 전에 계약 검사
(`scope_problem`, 공유 벡터 `scope.validate`로 검증)를 통과해야 하며, 통과하지 못하면 스코프 없이 남긴다. 루트
`/`만이고 method 제한이 없는 스코프는 문서 전체 효과와 같으므로 싣지 않는다.

## 결정 사항

- **Django는 registration-order, Flask는 specificity.** 계약(GRAPH-EXCHANGE "디스패치 모델")의 추정과 같고 위
  소스로 확인했다. isthmus의 현재 버전은 `registration-order` 문서를 거부하므로, 그 전까지 쓸 수 있게
  `--dispatch specificity`(Django 문서를 specificity로 선언하고 `order`를 싣지 않음)를 둔다. 이 근사의 실패 방향은
  가려진 패턴이 match되는 거짓 match뿐이다. isthmus가 method를 먼저 거르고 경로 후보가 없을 때만 error를 내며,
  method 불일치는 모든 후보가 그 method를 받지 않을 때만인데 Django도 그때는 첫 매치에서 405를 낸다.
- **가려진 패턴도 선언이다.** 등록 순서상 닿지 않는 패턴도 소스의 선언이며, 가림 판정은 소비자
  (`route-decl-shadowed`)가 `order`로 한다.
- **조건부 등록은 decl이 아니라 스코프 있는 한계다.** 설정에 따라 없는 경로를 선언으로 내면 거짓 match가 되고,
  빼면 거짓 error가 되므로, "있을 수 있음"을 템플릿 스코프 한계로 나타낸다.
- **다시 묶는 모듈 상수는 상수가 아니다.** 마지막 무조건 대입을 상수로 쓰면 `PREFIX += "v2/"`의 실제 경로
  `/api/v2/users/`를 `/api/users/`로, 조건부로 바뀌는 접두사를 한 값으로, 두 대입 사이에서 쓴 앞 값을 뒤 값으로 내고
  `INSTALLED_APPS += [...]`·조건부 `FORCE_SCRIPT_NAME`의 한계를 빠뜨린다. 호출 그래프의 안정 전역 판정·client 모듈 상수
  증명과 같은 기준으로 모르는 값을 낸다. routes는 `INSTALLED_APPS`를 persistence처럼 순서대로 읽어 상위 집합으로 두지
  않고 읽지 못한 설정으로 둔다. 스코프 없는 `framework-provided-routes:` 한계라 거짓 error 쪽으로는 틀리지 않는다.
- **HEAD·자동 OPTIONS는 내지 않는다.** tsograph(Next.js)와 같은 결정이다. 소비자의 `head-as-get`·`options-any`가
  처리한다.
- **계약 밖 동사는 `ANY`로 바꾸지 않는다.** isthmus는 route-decl `method`가 계약 동사나 `ANY`가 아니면 문서 전체를
  입력 오류로 거부한다(GRAPH-EXCHANGE http 사실 절). `ANY`로 내면 그 핸들러가 받지 않는 GET·POST 호출까지 거짓
  match가 되므로, 그 동사의 decl은 빼고 등록의 템플릿에 닿는 요청을 가릴 수 있다는 `route-coverage:`로 남긴다.
- **WSGI 마운트 접두사(`SCRIPT_NAME`)는 모델링하지 않는다.** 배포 설정이라 저장소에서 알 수 없다. 설정 파일의
  `FORCE_SCRIPT_NAME`만 base 앵커로 반영한다.
- **파이썬 3.10 이상.** Django 5.x가 3.10 이상을 요구하고, 분석 대상의 3.10 문법(`match` 문)을 파싱하려면 실행
  인터프리터가 3.10 이상이어야 한다. 3.11+ 전용 기능은 쓰지 않는다. 분석 대상이 실행 인터프리터보다 새 문법을
  쓰면 그 파일은 한계가 되므로 pythograph는 프로젝트와 같거나 새 파이썬으로 실행한다.

## 오라클 검증

`experiments/oracle/`의 하네스는 스크래치 가상 환경(Django 5.2.17·DRF 3.18.1·Flask 3.1.3)에서 fixture 앱을 실제로
import해 비교한다. 제품은 분석 대상을 실행하지 않는다.

- Django: `get_resolver()`를 등록 순서대로 순회해 끝점(패턴 사슬·핸들러·허용 method)을 덤프하고, pythograph의
  정적 사실마다 표본 경로를 만들어 **그 사실이 가리키는 끝점의 패턴 사슬**에 맞는지, 핸들러 id와 method 허용이
  같은지, `trailingSlash` 판정이 맞는지 확인한다(가려진 패턴은 `shadowedBy`에 가린 route를 적고 검증). `order`의
  순서가 순회 순서와 같은지도 본다. 클래스 기반 뷰의 허용 method는 프레임워크 계산(`allowed_methods`·
  `_allowed_methods()`·`actions`)으로, 함수 뷰는 `RequestFactory` 탐침(405 여부)으로 구한다.
- Flask: `app.url_map`의 규칙(자동 HEAD·OPTIONS 제외)과 `url_map.bind(...).match(표본, method)`로 같은 확인을 한다.

| 대상 | 정밀도 | 재현율 | 비고 |
|---|---|---|---|
| `fixtures/django/drf-shop` | 69/69 = 100% | 58/59 | 놓친 1건은 전방 탐색 정규식(의도한 dynamic). DRF 형식 접미사 변형 16건 중 10건 일치(상세 변형 6건은 계약상 dynamic) |
| `fixtures/flask/blog-app` | 28/28 = 100% | 27/27 | |
| HackSoftware/Django-Styleguide-Example `a70ef43`(MIT, 스크래치에 복제, 저장소에 넣지 않음) | 21/21 = 100% | 21/22 | 놓친 1건은 DEBUG 전용 `static()` media 경로(`framework-provided-routes:`로 신고) |

기록(`experiments/oracle/recorded/*.json`)은 커밋하고, `tests/test_fixtures.py`가 오프라인으로 지금 출력의 정적
사실이 기록에서 검증된 사실과 정확히 같은지 확인한다. 다시 기록하려면 스크래치 가상 환경의 파이썬으로
`python experiments/oracle/run_all.py`를 실행한다.

## isthmus 호환

isthmus `main`(`78d3dee`)은 `platform: "python"` 문서를 `Unsupported bridge platform.`(종료 코드 2)으로 거부한다.
`src/exchange/parse.ts`의 네 곳(플랫폼 유니온 타입, `bridgePlatforms`, `httpPlatforms`, `routeKindPlatforms`의
`route-decl`)에 `python`을 더하면 Flask 문서와 `--dispatch specificity` Django 문서가 그대로 받아들여지고 check가
method 불일치·선언 없는 호출 error와 스코프 있는 한계의 `-unverified` 강등을 기대대로 낸다(스크래치 사본으로
확인). 기본 Django 문서(`registration-order`와 `order`)는 isthmus가 registration-order 디스패치를 구현해야 받는다.
