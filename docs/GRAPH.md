# 호출 그래프와 순회 (`pythograph graph`·`reach`·`impact`)

pythograph가 파이썬 프로젝트의 호출 그래프를 만들고 isthmus [`language-traversal` v1](https://github.com/ictechgy/isthmus/blob/main/docs/LANGUAGE-TRAVERSAL.md)
순회 문서를 내는 규칙이다. 분석은 표준 라이브러리 `ast`로만 한다. 분석 대상 프로젝트와 프레임워크를 import·실행하지
않는다. 정점 id는 `routes`·`schema`가 싣는 `symbol.usr`와 같은 문자열이라 isthmus `trace`가 문자열 일치로 잇는다.

```sh
pythograph graph  --project <root> [--include-tests] [--revision <id>] [--generated-at <ts>] [--format json]
pythograph reach  --project <root> [--dispatch direct|bound|candidates] [--max-depth <n>] [--max-reached <n>]
                  [--roots-from <file|->] [--include-tests] [--revision <id>] [--generated-at <ts>]
                  [--format json|agent] [--] <id>...
pythograph impact (reach와 같은 옵션)
```

- `graph`: pythograph 자체 형식 `pythograph-graph` v1 스냅샷(isthmus 입력이 아니다). 정점(`id`·`kind`·`location`,
  미해석 호출이 있으면 모드별 `unresolvedCalls`와 이유별 `unresolvedReasons`), 간선(`from`·`to`·`kinds`·`evidence`),
  `statistics`, `direct` 모드 `limitations`(revision을 확인하지 않았으면 끝에 `revision-unverified:`), `graphRevision`,
  `revision`.
- `reach`: root가 기대는 정점(`direction: "dependencies"`), `impact`: root에 기대는 정점(`"dependents"`).
- `--format agent`(`reach`·`impact`만): 문서 대신 압축 텍스트를 쓴다(isthmus 입력이 아니다). 머리 줄(root 두 개까지, 도달 수,
  관찰한 최대 깊이, 모드, 잘림 이유), 심볼마다 `d<깊이> <경로>:<줄> <이름> [<근거 등급>] | <소스 줄 72자까지>`(문서의 `reached`
  순서로 최대 20줄, 나머지는 생략 수), 정점이 아닌 root의 `not-found:`, 한계 수의 `unknown:`(0이면 생략). 모듈 정점은 줄이 없어
  경로만 쓴다. 정점마다의 `unresolvedCalls`와 한계 문구는 싣지 않으므로 필요하면 `json`을 쓴다. 종료 코드는 `json`과 같다.
- 종료 코드: 0 성공, 2 읽을 수 없는 프로젝트·출력 상한 초과(부분 문서 없음 — `graph` 스냅샷 256 Mi 문자, `reach`·
  `impact` 16 Mi 문자), 64 사용법 오류(표준 출력 비어 있음) 또는 root-not-found(문서를 쓴 뒤 64). 1은 예약이다.
- `--dispatch` 기본값은 `direct`다(아래 [기본 모드](#기본-모드-direct를-유지한-이유)).

## 정점

| 종류 | id | 뜻 |
|---|---|---|
| `module` | `<경로>#<module>` | 모듈 수준 문장(정의 본문 밖). 위치는 경로만 싣는다(줄·열을 1로 채우지 않는다) |
| `function`·`method`·`class` | `<경로>#<어휘적 점 경로>` | 모든 함수·메서드·클래스와 중첩 정의(`create_app.index`, `Model.Meta`). 람다·컴프리헨션은 감싼 정의의 일부다 |
| `inherited-method` | `<등록 클래스 id>.<멤버>` | 클래스가 정의하지 않고 물려받은 멤버. 위치는 그 클래스다 |

- 같은 점 경로를 두 번 정의하면(조건부 정의, property setter, `@overload` 스텁과 구현, `singledispatch`의 `@f.register def _`) 한
  정점이다. 위치는 첫 정의를 쓰고, 간선·이름 묶음·장식자 간선은 모든 정의의 본문에서 모은다(`typing`·`typing_extensions`의
  `@overload` 스텁은 구현이 따로 있으면 뺀다 — 출처를 모듈 import로 확인하므로 plum의 `overload`나 프로젝트의 등록 장식자는 구현으로
  본다). 정의마다 같은 위치·주석인 매개변수(getter/setter의 `self`)는 한 묶음이다. 일부 정의에서만 묶이거나 `global`·`nonlocal`로
  선언된 이름은 어느 정의의 참조인지 모르므로 모르는 값(`local-value`)이다 — 한 정의의 지역 `helper = Alt`가 다른 정의의 전역
  `helper()`를 `Alt`로 풀지 않는다.
- 상속 멤버 정점은 두 곳에서 만든다. (1) 뷰 클래스의 핸들러 이름(아래 [프레임워크 디스패치](#프레임워크-디스패치)) — routes가
  클래스 핸들러를 URL에 등록한 클래스 기준 id(`catalog/views.py#BrandView.get`)로 내므로 그 id가 정점이어야 한다. (2) 정확한
  수신자(생성자로 만든 인스턴스)의 물려받은 멤버 호출(`Plain("p").describe()` → `Plain.describe`).
- 테스트 소스(routes와 같은 규칙)는 기본으로 정점이 아니다. `--include-tests`로 더한다. 마이그레이션은 정점이다(relation-use
  사실이 없으므로 체인에 영향이 없다).

## 간선

모든 간선은 `evidence`(`direct`·`bound`·`candidate`)를 싣는다. 같은 두 정점 사이에는 등급마다 간선 하나이고, 더 강한 간선이
종류를 모두 싣는 약한 간선은 뺀다(어느 모드의 순회도 바뀌지 않는다, tsograph와 같은 규칙).

| 종류 | 뜻 |
|---|---|
| `call` | 호출(함수·메서드·`super()`·리터럴 `getattr(x, "m")()`), property·프레임워크 property 읽기, property setter 쓰기 |
| `new` | 클래스 호출. `__init__`을 MRO로 찾아 프로젝트 정의면 그 정의(정확한 수신자가 물려받았으면 상속 멤버 정점), 프레임워크 구현이면 상속 멤버 정점, 없거나 외부면 클래스 정점 |
| `callback` | 인자로 넘긴 함수·클래스·메서드 값(`sorted(items, key=slugify)`, `router.register("x", ViewSet)`) |
| `reference` | 그 밖의 값 참조(대입·반환·컨테이너 원소). 장식자 식도 감싼 범위의 참조다 |
| `decorator` | 장식한 정의 → 프로젝트 장식자(팩토리 호출이면 팩토리). 장식한 함수를 부르면 장식자 래퍼를 거친다 |
| `attribute` | 프로젝트 클래스 본문 속성 읽기(`self.queryset`, 프레임워크가 읽는 `serializer_class`) → 그 클래스 정점. 클래스 본문의 relation-use 사실(`queryset = Order.objects.all()`)은 클래스 id를 싣는다 |
| `inherit` | 클래스 → 프로젝트 기반 클래스, 상속 멤버 정점 → 물려받은 정의 |
| `dispatch` | 뷰 핸들러 → 프레임워크 디스패치 경로가 부르는 프로젝트 훅 |
| `framework` | 프레임워크가 구현한 상속 멤버 → 그 구현이 부르는 프로젝트 훅 |

- 모듈 정점을 import하는 쪽에서 잇지 않는다(import 시점 부작용은 모듈 정점에 남는다).
- 클래스 이름을 속성 수신자로만 쓴 경우(`Order.objects.filter(...)`)는 참조 간선이 아니다. 그 질의의 relation-use는 감싼
  함수에 이미 실리고, 참조로 이으면 모델 선언 전체(모든 컬럼·외래 키 대상 모델)로 넓어지기 때문이다. 모델을 값으로 넘기거나
  (`get_object_or_404(Order, …)`) 생성하면(`Order(...)`) 클래스 정점에 닿는다.

## 이름과 수신자 해석

- 이름은 파이썬 LEGB 규칙이다: 함수 지역 → 바깥 함수(클래스 범위는 건너뛴다) → 모듈 전역 → 내장 이름. 클래스 본문은 자기
  본문 이름을 먼저 본다. `global`·`nonlocal`을 따른다.
- 모듈 전역: 정의, import(절대·상대·`from x import y as z`, 조건문 안 포함), 모듈 속성 접근(`models.Base`), `__init__` 재수출,
  단순 대입 값(`orders = OrderService()`는 정확한 인스턴스 — 아래 다시 쓰기 규칙), 프로젝트 모듈의 `from x import *`(뒤의 것이 앞의 것을 덮는다. 패키지 `__init__`의 `*`를 거듭 따라가고, 대상 모듈의 리터럴 `__all__` 또는 밑줄 없는 이름만 내보낸 것으로 본다 — 외부 모듈이나 `__all__`을 확정하지 못한 모듈의 `*`에 닿으면 그 모듈이 이름·내장 이름을 가릴 수 있어 `star-import`다). 풀지 못한 프로젝트 import
  (`from .missing import x`)는 외부로 보지 않고 `unresolved-import`다. 모듈 루트(`manage.py` 디렉터리·프로젝트 루트·`src/`)로
  풀지 못한 절대 import도 쓰는 모듈의 암묵 루트(그 모듈을 담은 가장 바깥 패키지의 부모, 패키지가 아니면 그 디렉터리) 아래에
  같은 이름의 패키지·모듈이 있으면 `unresolved-import`다(`manage.py` 없는 `backend/app/api.py`의 `from app.models import load`).
- 지역 이름은 흐름을 따지지 않는다. 한 범위에서 두 번 이상 묶이거나 반복 변수·`with … as`·예외·풀기·match 캡처로 묶인 이름은
  모르는 값(`local-value`)이다. 같은 정의를 조건부로 다시 정의한 것은 한 묶음이다.
- 모듈 수준 이름도 문장 순서를 따지지 않는다. 정의·import·대입이 같은 이름을 두 번 이상 묶으면(`def fast` 뒤
  `from x import run as fast`, `try: from a import run as fast except ImportError: def fast(): …`) 어느 쪽이 실행되는지 고르지
  않고 모르는 값(`local-value`)이다. 정의·import 묶음이 모두 같은 대상을 가리키고 다른 곳에서 다시 쓰지 않으면 그 값이고,
  모두 외부 값이면(`try: import simplejson as json except ImportError: import json`,
  `try: from django.views.generic import ListView except ImportError: ListView = object`) 프로젝트 간선이 없으므로 평소 해석
  (정의 → import → 대입 순)을 그대로 쓴다 — 외부 기반 클래스의 프레임워크 정점과 routes usr가 유지된다. 다른 모듈이 그 이름을
  import하거나(`from pkg import parse`) 모듈 속성으로 읽어도(`pkg.parse()`), 재수출 사슬의 어느 모듈이든 그 이름을 다시 묶었으면
  같은 판정을 쓴다. 경유 모듈의 이름을 밖에서 다시 써도(`helper.target = other`) 그 모듈의 함수가 `global target`으로 다시
  묶어도 같다 — 정의 모듈뿐 아니라 이름이 거친 모듈마다 쓰기를 본다. 한 번 대입한 별칭(`send = go`)은 그 이름의 후보를
  모두 물려받으므로, 여러 대상으로 묶인 이름의 별칭도 대상 하나로 확정하지 않는다.
- 클래스 본문 안의 람다 본문과 컴프리헨션 본문(첫 반복 대상 식 제외)은 파이썬처럼 클래스 이름공간을 보지 못한다.
  `rows = [load() for _ in [1]]`의 `load`는 클래스의 `load`가 아니라 모듈의 `load`다. `nonlocal`도 사이의 클래스 본문을
  건너뛰어 바깥 함수의 이름을 다시 묶는다.
- 수신자: 메서드 첫 매개변수(`self`는 그 클래스 또는 하위 클래스, `classmethod`의 `cls`), 프로젝트 클래스 주석
  (`Optional[X]`·`X | None`·`Annotated[X, …]`·문자열 주석 포함), 생성자 결과(정확한 클래스), 프로젝트 클래스 반환 주석,
  `type(self)`, 인자 없는 `super()`.
- MRO는 파이썬 `type.mro()`와 같은 C3 선형화다. 프로젝트 클래스, 알려진 프레임워크 클래스(`framework_table`의 선형화), 표에 없는
  외부 클래스(멤버를 모른다), 해석하지 못한 기반(프로젝트 클래스일 수도 있다)을 항목으로 둔다. 병합이 실패하거나 순환하면 왼쪽
  우선 깊이 우선으로 근사하고 `mro-approximated:`로 센다. 멤버 조회는 표에 없는 외부 클래스를 건너뛰되 기억하고, 뒤에서
  프로젝트·프레임워크 정의를 찾으면 그것을 쓴다(외부 클래스가 같은 이름을 가리는 경우는 근사다).
- **다시 쓰는 값은 모른다.** 모듈 전역·클래스 본문 속성의 값은 다시 쓰이지 않을 때만 정확한 값이다: 모듈 수준 묶음이 둘
  이상(조건부 대입 포함)이거나, 함수가 `global`로 다시 묶거나, 모듈이 `globals()`(모듈 수준 `vars()`·`locals()`)를 쓰거나,
  프로젝트 어딘가에 같은 이름의 속성 쓰기(`wiring.repo = …`, `Holder.repo = …`, `obj.repo = …`, 리터럴 `setattr`)가 있거나,
  클래스 본문이 그 이름에 두 번 대입하면 모르는 값(`local-value`·`dynamic-attribute`)이다. 메서드를 정의한 뒤 같은 본문이
  그 이름을 다시 묶거나 지워도(`m = staticmethod(other)`·`del m`·`from b import m`) `dynamic-attribute`이고, 자기 자신을
  감싼 대입(`m = decorator(m)`)만 정의로 잇는다. 그렇게 다시 묶은 뷰 핸들러도 routes가 id를 내므로 정점과 `dispatch` 간선은
  두고, 옛 정의로 가는 `inherit` 간선 대신 `dynamic-attribute`를 센다(프레임워크가 부르는 훅도 같다). 클래스 본문 값이 서술자(`__get__`을
  정의한 프로젝트 클래스 인스턴스)여도 모른다. 이름 기준이라 보수적이다(같은 이름의 무관한 쓰기도 막는다). 이런 수신자의
  호출은 `bound` 값 흐름이 모든 쓰기를 합쳐 다시 본다. `bound` 건전성 탐침이 찾은 direct 등급의 구멍(한 번 대입한 전역·클래스
  속성의 몽키패치·`global` 대입)을 막으려고 더했다.
- 정확한 수신자(`Plain("p")`, 모듈 수준 인스턴스, 프레임워크가 만든 뷰 인스턴스)의 메서드 호출은 그 클래스의 멤버 정점(정의 또는
  상속 멤버)으로 간다. 상속 멤버 정점은 물려받은 정의로 `inherit` 간선을 두고, 그 본문의 `self.X` 사용을 정확한 수신자 MRO로 다시
  풀어 잇는다(다이아몬드의 `Diamond.describe`는 `Left.label`과 `Right.suffix`에 닿는다).
- `self`·`cls`·주석처럼 하위 클래스일 수 있는 수신자는 정적으로 찾은 정의에 `direct` 간선, 프로젝트 하위 클래스가 재정의한 같은
  이름의 메서드에 `candidate` 간선을 둔다. 수신자 클래스에는 없고 하위 클래스에만 있는 메서드도 `candidate`다. `super()` 호출은
  정의한 클래스 다음 MRO 항목이라 후보가 없다.

### 외부로 확정하는 호출과 이름 필터

외부 이름으로 푼 호출(표준 라이브러리·설치 패키지·프레임워크 멤버, 외부 기반 클래스에서 물려받은 멤버 `Order.objects`)은 외부다.
타입을 모르는 수신자(매개변수, 외부 호출 결과)의 메서드 호출 `x.m()`은, 프로젝트의 어떤 클래스·모듈도 `m`을 정의하지 않고 어떤
속성 쓰기(`obj.m = …`, 리터럴 `setattr`)도 `m`을 대입하지 않으면 프로젝트 코드에 닿을 수 없으므로 외부로 확정한다. 그 이름을
프로젝트가 쓰면 `untyped-receiver`로 센다. 프로젝트 클래스가 `__getattr__`·`__getattribute__`를 정의하면 필터를 끈다(모듈 수준 PEP 562 `__getattr__`은 모듈 속성으로 따로 풀므로 끄지 않는다). 계산된 이름의
`setattr`로 붙인 함수는 필터가 보지 못하므로 `dynamic-attribute-writes:`로 센다. 외부 코드가 프로젝트로 되돌아오는 호출(시그널,
콜백을 받은 라이브러리)은 따라가지 않는다 — 콜백을 넘긴 곳의 `callback` 간선만 있다.

## 미해석 호출 (`unresolvedCalls`)

정점 **자신의** 호출 지점(람다·컴프리헨션 포함, 중첩 정의 본문 제외) 중 대상을 잇지 못한 수다. 모드별로 센다: `direct`는
재정의 후보가 있는 호출(`overridden-method`)과 하위 클래스 전용 메서드 호출(`subclass-method`)을 포함한다. `bound`는 거기서
`bound` 간선으로 이은 호출(타입 모르는 수신자·인스턴스 속성 수신자·재정의 후보)을 빼고, `candidates`는 재정의 후보 호출과
`bound`로 이은 호출을 모두 뺀다(등급이 포개지므로 `direct` ≥ `bound` ≥ `candidates`). 외부 호출은 미해석이 아니다. 이유
(`unresolvedReasons`는 `direct` 기준):

| 이유 | 뜻 |
|---|---|
| `parameter` | 매개변수(콜백)나 람다 매개변수를 호출 |
| `local-value` | 값을 모르는 이름을 호출(재대입한 지역 이름·다시 쓰는 모듈 전역·반복 변수·`with`·풀기·match 캡처) |
| `untyped-receiver` | 타입 모르는 수신자의 메서드 호출인데 그 이름을 프로젝트가 쓴다 |
| `dynamic-attribute` | 프로젝트 클래스에 없는 속성(인스턴스 속성 `self.repo.save()`, 함수 속성)이나 다시 쓰는 클래스 속성·서술자 호출 |
| `dynamic-callee` | 피호출 식이 호출 결과·첨자·람다 등이다(`handlers[k]()`, `factory()()`) |
| `getattr` | 계산된 이름의 `getattr(x, name)()` |
| `unresolved-name`·`unresolved-import`·`star-import` | 정의를 찾지 못한 이름·프로젝트 import·외부 `*` import 뒤 이름 |
| `unknown-base` | 해석하지 못한 기반 클래스를 지나 멤버를 찾지 못했다 |
| `excluded-source` | 테스트 소스(정점이 아님)의 정의를 호출 |
| `overridden-method`·`subclass-method` | 위 재정의 후보(`direct`, `bound`로 잇지 못한 것만 `bound`) |
| `framework-callback` | 프레임워크가 클래스 속성 값으로 만들어 부르는 프로젝트 코드(아래) |
| `framework-implementation` | 핸들러 이름이 프레임워크 표 밖의 구현이다 |

`unresolvedCalls`가 0인 정점도 완전성의 증거가 아니다. 연산자 메서드(`__add__`)·문맥 관리자(`__enter__`)·반복자·서술자
암묵 호출은 호출 지점으로 세지 않는다.

## 프레임워크 디스패치

`experiments/graph/dump_framework_hooks.py`가 Django 5.2.17, djangorestframework 3.18.1, Flask 3.1.3 설치본 소스를 `ast`로 읽어
`src/pythograph/graph/framework_table.py`를 만든다. 알려진 기반 클래스(Django generic view·auth 믹스인, DRF `APIView`·generic
view·viewset·mixin·serializer, Flask `View`·`MethodView`)마다 C3 선형화, 메서드가 `self`/`cls`로 **호출하는** 이름(`cls(...)`는
`__init__`), 호출하지 않고 읽는 이름, `super().X` 이름, property 여부, 클래스 속성을 담는다. 런타임은 표만 읽는다.

- **핸들러 정점**: 모듈 수준 뷰 클래스(routes와 같은 `analyze_class`)의 HTTP 핸들러 이름(`get`·`post`·…), DRF viewset 표준
  action(`list`·`create`·`retrieve`·`update`·`partial_update`·`destroy`)과 `@action`·`mapping` 메서드, Flask `View`의
  `dispatch_request`마다, 클래스가 정의했으면 그 정의, 물려받았으면 상속 멤버 정점이다. drf-shop·blog-app·persistence fixture의
  모든 routes·schema usr가 정점임을 테스트로 확인한다.
- **프레임워크 구현 따라가기**: 이름을 수신자 클래스 MRO로 푼다. 프로젝트 메서드면 훅, 프로젝트 클래스 속성이면 속성 간선,
  프레임워크 메서드면 그 메서드가 호출하는 이름으로 계속 따라간다(`super().X`는 정의한 클래스 다음부터 찾아 믹스인 뒤의 프로젝트
  클래스에 닿는다). 호출하지 않고 읽기만 하는 메서드(`View.setup`의 `self.head = self.get`)는 훅이 아니다. 수신자는 프레임워크가
  `as_view()`로 만든 인스턴스라 정확한 클래스다.
- **디스패치 경로**: `as_view()`(Django `setup`·`dispatch`, DRF `initial`·권한·스로틀·콘텐츠 협상, 인스턴스 생성 `__init__`, Flask
  `dispatch_request`)가 부르는 훅을 그 클래스의 모든 핸들러 정점에서 `dispatch` 간선으로 잇는다.
- **프레임워크 구현 멤버**: `ModelViewSet.retrieve` → `get_object` → 프로젝트 `get_queryset`, `ListAPIView.get` → `get_queryset`,
  `ModelSerializer.save` → 프로젝트 `create`처럼 상속 멤버 정점에서 `framework` 간선으로 잇는다. `super()`로 닿은 프레임워크 구현이
  부르는 훅은 호출한 정점에서 직접 잇는다.
- **프레임워크 콜백**: 프레임워크가 클래스 속성 값으로 인스턴스를 만들어 부르는 프로젝트 코드(값이 프로젝트 클래스·함수이거나 그
  목록인 속성 — `serializer_class`, `permission_classes`, `pagination_class` 등)는 따라가지 않는다. 그 속성을 읽는 경로마다
  `framework-callback` 미해석 호출로 센다(속성 간선으로 클래스 정점에는 닿는다). 시그널·미들웨어·설정에 이름으로 적은 클래스는
  모델링하지 않는다(`framework-dispatch:` 한계).
- **태스크와 시그널 수신자**: Celery 태스크(`celery.shared_task`·`celery.task`로 풀리는 장식자, 또는 프로젝트 값이 아닌 `@x.task`·
  `@x.shared_task`)와 Django `@receiver`(`django.dispatch.receiver`) 함수는 워커·시그널 발송이 부르므로 호출자가 없다. 수를
  `statistics.frameworkEntries`(종류별)와 `framework-dispatch:` 한계로 싣는다. 프로젝트 값이 아닌 `@x.task`는 이름만 보는
  휴리스틱이라 Huey·Prefect 같은 다른 태스크 라이브러리의 장식자도 같이 센다(`celery-task` 키·한계의 "task-queue functions"). 장식한 프로젝트 함수의 `delay`·`apply_async`·`s`·
  `si`·`signature`·`map`·`starmap`·`chunks` 호출은 태스크면 그 함수로 가는 direct `callback` 간선이고, 태스크로 확인하지 못한
  장식 함수면 `framework-callback` 미해석 호출이다.
- Django ORM 매니저 호출(`Order.objects.filter`)은 외부 호출이다. 그 relation-use 사실의 usr가 감싼 함수라서 순회가 그 함수에
  닿으면 trace가 사실을 잇는다.

## 근거 등급과 디스패치 모드

| 모드 | 따라가는 간선 | 문서 |
|---|---|---|
| `direct`(기본) | `direct` | 재정의 후보가 있는 호출과 타입 모르는 수신자 호출은 미해석으로 센다 |
| `bound` | `direct`·`bound` | 수신자 흐름이 닫힌 호출을 관찰된 구현마다 `bound`로 잇고 미해석에서 뺀다 |
| `candidates` | 모든 간선 | 하위 클래스 재정의 후보를 `candidate`로도 싣는다 |

### `bound` 간선 (tsograph `bound`와 같은 계약)

타입을 모르는 수신자(매개변수, 재대입한 지역 이름, 인스턴스 속성 `self.repo`, 팩토리 결과)나 프로젝트 하위 클래스가
재정의한 메서드를 가진 주석 수신자(`repo: Repo`)의 메서드 호출은, **수신자 자리로 들어오는 관찰된 모든 값이 알려진 프로젝트
클래스 인스턴스**이고 각 클래스에서 그 이름이 프로젝트 메서드(정의 또는 물려받은 상속 멤버 정점)나 프레임워크 구현(상속 멤버
정점)으로 풀릴 때만 그 구현마다 `bound` 간선을 둔다. 하나라도 열리면 간선이 없다(미해석으로 남는다). 구현은
`graph/exposure.py`(열린 자리·호출 지점·속성 쓰기), `graph/flow.py`(값 흐름), `graph/bound.py`(대상)다.

**따라가는 흐름**(전체 프로그램, 문맥·경로 무관, 테스트 소스 제외):

- 생성자: `K(...)`는 정확한 K, `cls(...)`·`type(self)(...)`는 K와 프로젝트 하위 클래스. 장식한 클래스·메타클래스(기반에서
  물려받은 것 포함)·프로젝트 `__new__`(메서드, 클래스 본문 대입, `Repo.__new__ = …` 쓰기)·프레임워크 `__new__`(DRF 직렬화기
  `many=True`는 `ListSerializer`)·표에 없는 외부 기반 클래스는 결과를 모른다.
- 지역 이름: 모든 대입을 합친다(`repo = SqlRepo()` 뒤 `if …: repo = MemRepo()`는 둘 다). 조건식·`or`/`and`·바다코끼리도 합친다.
  반복 변수·`with … as`·풀기·예외·match 캡처는 모른다. 안쪽 함수가 `nonlocal`로 다시 묶으면 모른다.
- 모듈 전역(모듈 수준 인스턴스): 모듈 수준 대입 전부(조건부 포함), `global`로 다시 묶는 함수의 대입, 그 모듈이나 타입 모르는
  수신자(모듈 객체일 수 있다)에 대한 같은 이름 속성 쓰기(몽키패치 `wiring.repo = MemRepo()`). `from m import name`·별 import도
  정의한 모듈까지 따라간다.
- 함수 매개변수: 기본값 + 모든 호출 지점의 같은 자리 실인자(위치·키워드, 위치 전용·키워드 전용 구분). 호출 지점은 이름·
  속성으로 푼 호출, 리터럴 `getattr` 호출, 타입 모르는 수신자의 같은 이름 호출(`module.store(x)` — 모듈 객체일 수 있다)이다.
- `__init__` 매개변수: 그 정의로 생성되는 모든 클래스의 생성 지점(`K(...)`, `cls(...)`, 이름으로 닿는 `x.K(...)`),
  `super().__init__(...)`, `K.__init__(self, ...)`, `type(h)(...)`·`h.__class__(...)`(h의 클래스를 알 때).
- 인스턴스 속성(`__init__`에서 생성자 매개변수로 받은 속성, DI `self.repo = repo`): 수신자가 가리킬 수 있는 클래스들(정확하지
  않으면 하위 클래스 포함)의 클래스 본문 값 + 그 클래스들의 인스턴스·클래스 객체(또는 타입 모르는 수신자)에 대한 같은 이름
  쓰기 전부(리터럴 `setattr`·`object.__setattr__`·`super().__setattr__` 포함). 수신자 흐름이 닫혔으면 그 클래스들로 좁힌다(`svc.repo.save()`). 값에 서술자가 있으면 모른다.
- 호출 결과: 프로젝트 함수·정확한 수신자 메서드의 모든 `return` 값(합성 루트의 팩토리). 장식한 함수·제너레이터·코루틴은 모른다.
- `None` 상수는 흐름에 넣지 않는다(`None`의 메서드 호출은 프로젝트 코드를 부르지 않는다). 그 밖의 식(첨자·연산·리터럴)은 모른다.

**열린 자리**(흐름을 모름으로 두어 `bound`를 내지 않는다):

| 이유 | 자리 |
|---|---|
| `library-public` | 라이브러리의 공개 함수 매개변수·공개 클래스 생성자·`cls(...)`·인스턴스 속성·공개 모듈 전역. **라이브러리 판정**: 프로젝트 루트에 `setup.py`·`setup.cfg`가 있거나 `pyproject.toml`에 `[project]`·`[tool.poetry]`가 있으면 배포 가능한 패키지다(`[build-system]`이 없어도 pip는 setuptools로 설치한다). `[tool.poetry] package-mode = false`·`[tool.uv] package = false`는 설치하지 않는 앱이다. `pyproject.toml`을 읽지 못하면 라이브러리로 본다. 세 파일은 루트 목록의 실제 이름을 대소문자를 접어 찾는다(`PYPROJECT.TOML`·`SETUP.CFG`·`SETUP.PY`도 같은 설정이다 — 대소문자를 가리지 않는 파일 시스템에서 설치 도구가 읽는 파일이고, 어느 파일 시스템에서나 change-impact 스냅숏과 같은 판정을 낸다). 공개 = 경로·점 경로에 밑줄 이름이 없고 함수 안에 중첩되지 않음. 판정은 `statistics.boundDispatch.program`에 싣는다 |
| `referenced` | 값으로 새어 나간 함수·클래스·`__init__`(인자·대입·반환·컨테이너·장식자 위치): URLconf에 넘긴 뷰, `signal.connect(handler)`, `functools.partial`, `map`, 콜백. `isinstance`·`issubclass`·`except`·비교·기반 클래스 위치는 새지 않는다 |
| `decorated`·`decorated-class`·`metaclass` | 감싸는 장식자(`@shared_task`·`@receiver`·`@app.route`·사용자 래퍼)가 붙은 함수(매개변수·반환), 장식한 클래스(`@dataclass`의 생성된 `__init__` 포함), 메타클래스 |
| `framework-base` | 프레임워크·외부 기반 클래스(뷰·직렬화기·모델·관리 명령)는 프레임워크가 생성하고 속성을 쓴다(`self.request`). MRO가 프로젝트 클래스로만 이뤄져야 닫힌다 |
| `string-reference` | 이름이 문자열 리터럴(식별자·점 경로의 마지막 조각)에 나온 함수·클래스: 설정의 `"app.middleware.Audit"`, `import_string`, Celery 작업 이름. docstring·`__all__`은 뺀다 |
| `no-call-site` | 호출 지점이 없는 함수·생성자(프레임워크·도구가 관례로 부르는 진입점 — 관리 명령 `handle`, gunicorn 훅 등) |
| `method-parameter`·`self-receiver`·`variadic-parameter` | `__init__` 밖의 메서드 매개변수(호출자를 열거할 수 없다, tsograph와 같다), `self`·`cls`(프레임워크·ORM·DI가 하위 클래스 인스턴스를 만든다), `*args`·`**kwargs` |
| `argument-spread` | 호출 지점의 `*args`·`**kwargs` 펼치기(어느 매개변수든 채울 수 있다) |
| `module-namespace` | 모듈 멤버를 계산된 이름으로 가져갈 수 있다: 그 모듈을 계산된 이름으로 훑거나(`getattr(module, name)`, `inspect.getmembers`, `vars(module)`, `globals()`), 모듈 이름공간이 새어 나간 뒤(`sys.modules[...]`, 동적 import, 모듈을 값으로 씀) 타입 모르는 값을 계산된 이름으로 훑음 |
| `untyped-reference`·`untyped-init-call`·`super-with-arguments` | 타입 모르는 수신자의 `x.f`·`x.K` 값 사용(같은 이름 함수·클래스가 새어 나갈 수 있다), `x.__init__(...)`(모든 `__init__`), 인자 있는 `super(X, y).__init__`(MRO의 `__init__`) |
| `dynamic-construction`·`dynamic-subclass`·`code-execution` | 타입 모르는 값의 `type(x)(...)`·`x.__class__(...)`(모든 생성자), 세 인자 `type(...)`·`types.new_class`(하위 클래스 목록이 완전하지 않아 `cls(...)`·모든 `__init__` 매개변수·인스턴스 속성 자리를 연다), `exec`·`eval`·`compile`(모든 함수·생성자) |
| `computed-attribute-write`·`attribute-hook`·`shadowed-method`·`descriptor`·`property` | 계산된 이름의 쓰기(`setattr(x, name, v)`, `object.__setattr__`·`x.__setattr__`, `x.__dict__`, `vars(x)`, `x.__class__ = …`) 대상 클래스(정적 값이나 닫힌 수신자 흐름으로 안다), `__getattr__`·`__getattribute__`·`__setattr__`·`__delattr__` 훅, 인스턴스·클래스에 같은 이름을 써서 메서드를 가릴 수 있음(`SqlRepo.save = fake`), 서술자 값, property 호출 |
| `redefined`·`rebound-attribute` | 같은 점 경로를 조건부로 다시 정의한 함수·클래스(정의마다 장식자·매개변수가 다를 수 있다), 클래스 본문이 두 번 또는 멤버 표가 모르는 방식(반복 변수·`with`·import)으로 묶은 속성 |
| `test-source` | 테스트 소스의 호출 지점(별도 프로그램). 테스트 소스가 넘기는 목은 제품 흐름을 막지 않는다. 테스트가 아닌 모듈이 테스트 소스를 import하면 테스트 소스도 프로그램으로 훑는다(`wholeProgramTests`) |
| `scan-incomplete` | 파싱하지 못한 파일·교환 형식이 쓸 수 없는 이름(UTF-8 아님·제어 문자·U+2028/2029)의 파일·소스를 가릴 수 있는 심볼릭 링크·파일 수 상한·모듈 루트로 쓰지 않은 `manage.py` 디렉터리(얕은 순 256개 밖, 그 디렉터리에서만 풀리는 import는 외부로 본다): 읽지 못한 코드가 모듈 수준 이름을 무엇이든 부를 수 있어 모듈 수준 함수·클래스·전역을 모두 연다(함수 안에 중첩된 정의는 닫힌 채다) |
| `flow-budget`·`flow-cycle`·`flow-depth`·`lambda-scope` | 질의 단계 예산(20,000)·순환(`self.repo = self.repo or …`)·깊이(64)·람다·컴프리헨션 변수 |
| `call-result`·`class-attribute`·`not-instance`·`dynamic-expression` 등 | 흐름이 프로젝트 인스턴스로 끝나지 않는다(외부 호출 결과·클래스 객체 속성·함수 값·첨자) |

**보장과 가정.** `bound`는 스캔한 프로젝트가 프로그램 전체라는 가정 아래 호출 지점에서 실행될 수 있는 구현을 빠뜨리지
않는다(연결한 구현은 모두 그 자리로 흐르는 것이 관찰됐다). 문맥을 가리지 않으므로 합성 루트 두 곳에서 다른 저장소로 만든 서비스는
두 구현에 모두 잇는다. **모델링하지 않은 틈**: 라이브러리 코드로 나갔다 돌아오는 값, 라이브러리 코드가 쓰는 속성, 수신자
흐름이 열린(대상을 모르는) 계산된 이름의 쓰기(`setattr(obj, name, value)`에서 obj를 모를 때 — Django 서비스의
`setattr(instance, field, value)` 모양이 흔해서 막으면 `bound`가 전부 사라진다; tsograph도 계산된 키 쓰기를 모델링하지 않는다).
그 수는 `bound-assumptions:` 한계와 `statistics.boundDispatch.unknownTargetWrites`에 싣는다.

**direct 등급의 남은 가정**(이 PR 밖, 기록만 한다): 생성자 결과 `K(...)`는 `__new__`·메타클래스와 무관하게 정확한 K로 보고,
정확한 수신자의 메서드 호출은 인스턴스 속성이 메서드를 가리는 경우(`obj.save = fake`)를 보지 않는다. 계산된 이름의
`setattr`로 모듈 전역을 쓰는 경우도 direct는 보지 않는다.

**집계와 한계.** `statistics.boundDispatch`: `linked`(원래 미해석 이유별로 `bound`로 이은 호출 수), `open`(열린 이유별 후보 수),
`program`(`application`·`library`), `scanIncomplete`, `wholeProgramTests`, `unknownTargetWrites`. `bound`·`candidates` 모드
문서는 `bound-dispatch:`(이은 수·열린 수와 이유·프로그램 판정)와 `bound-assumptions:`(모델링하지 않은 틈) 한계를 싣는다.

### 기본 모드: `direct`를 유지한 이유

tsograph는 기본이 `bound`지만 pythograph는 `direct`를 유지한다. [DOGFOOD.md](../DOGFOOD.md)의 공개 앱 네 개에서 `bound`로 이은
호출이 0건이었다(Django-Styleguide-Example 30개 후보, babybuddy 210개, microblog 12개, netbox 10,002개가 모두 열렸다 — 대부분
프레임워크가 만든 객체(`request`·`validated_data`·직렬화기·ORM 결과)의 호출이라 `call-result`·`method-parameter`·
`framework-base`이고, netbox는 라이브러리 판정·불완전한 스캔·`exec`로 모듈 수준 이름이 모두 열린다). 기본을 바꾸면 모든 순회
문서의 `dispatch` 선언과 한계 문구가 바뀌지만 도달·등급은 네 앱에서 그대로다. 합성 DI 코드(생성자 주입·팩토리·모듈 수준
인스턴스)에서는 `bound`가 잇는다 — `--dispatch bound`로 켠다. 측정이 바뀌면 다시 판단한다.

## 스냅샷 크기

`graph` 스냅샷은 isthmus 입력이 아니므로 isthmus 입력 상한(16 Mi 문자)이 아니라 메모리 예산으로 정한 256 Mi 문자까지 쓴다
(`graph/document.py#MAX_SNAPSHOT_LENGTH`). 직렬화 봉우리는 ASCII 출력 문자당 약 2바이트(JSON 문자열 + 인코더 조각 목록 — 합성
88 Mi 문자 그래프에서 측정)라 상한에서 그래프 자체에 더해 약 0.5 GiB다. 형식·키 순서·들여쓰기는 그대로라 16 Mi 문자 이하의
스냅샷은 바이트가 같다. 넘으면 부분 문서 없이 2로 끝나고 `reach`·`impact`를 안내한다. `reach`·`impact` 문서는 isthmus가
읽으므로 16 Mi 상한을 그대로 둔다. 스트리밍·`--compact`·조각 나누기 대신 상한을 올린 이유: netbox 규모 스냅샷이 21 Mi 문자로
상한을 조금 넘을 뿐이고(그래프 생성이 봉우리의 대부분이다), 형식을 바꾸는 선택지는 기존 소비자와 바이트 동일성을 깬다.

## 순회 문서 (`language-traversal` v1)

- `dispatch`를 항상 싣는다. 계약상 모든 도달 정점의 `evidence`를 분류하고(항상 싣는다) 미해석 호출이 1개 이상인 모든 root·도달
  정점에 `unresolvedCalls`(1~1,000,000, 넘으면 상한과 `unresolved-calls-capped:`)를 싣는다는 선언이다. 다른 root에서 닿은 root는
  `roots[]`와 `reached[]`에 같은 값을 싣는다.
- `roots[]`: 요청 순서(위치 인자 다음 `--roots-from`, 중복은 처음 나온 것만). `reached[]`는 (depth, usr) 순(UTF-16 코드 단위).
  `depth`는 가장 가까운 root까지 거리, `via`는 가장 가까운 root(같으면 작은 인덱스)에서 depth-1인 선행 정점 중 가장 작은 id, `roots`는
  닿는 모든 root 인덱스(자기 제외, 64개 초과면 작은 64개와 `rootsTruncated`), `relationships`는 via 간선 종류(모드가 허용하는 등급을
  합친다). 모두 모드가 허용하는 전체 그래프 기준이다.
- `evidence`는 **root별 하한**이다: 정점에 깊이 상한 안에서 닿는 모든 root 각각의 가장 강한 등급 중 가장 약한 것. 약한 간선 출발점에
  닿지 못하는 root는 비교에서 빼고, 나머지는 root당 비트 하나로 정확히 비교한다. 메모리가 64 MiB를 넘을 것 같으면 약하게 적을 수는
  있어도 부풀리지 않는 근사로 바꾸고 `evidence-approximated:`를 싣는다.
- 한 번의 단계 동기 다중 출발 패스다. 정점이 자기 자신이 아닌 더 작은 인덱스 root를 65개 이상 가지면 더 큰 인덱스 root는 거기서
  전파를 멈춘다. `tests/test_traversal_oracle.py`가 무작위 그래프 120개(UTF-16 정렬이 코드 포인트와 다른 id 포함)와 root 80개
  그래프에서 root별 너비 우선 오라클과 도달·via·depth·roots·relationships·등급·잘림을 비교한다.
- 상한: `--max-depth` 1~128(기본 128), `--max-reached` 1~100,000(기본 100,000). 잘리면 `truncated: true`와 `truncationReasons`
  (`depth`·`max-reached`). root는 10,000개까지.
- **정점이 아닌 root**(root-not-found): 원문을 `id`에 두고 `symbol`·`unresolvedCalls`를 생략하며 `truncated: true`,
  `truncationReasons`의 `root-not-found`, `root-not-found:` 한계를 싣는다. 나머지 root로 순회한 문서를 쓰고 64로 끝난다(표준 오류에는
  수만 쓴다). 제어 문자·빈 id, 10,000개 초과, 읽지 못하는 `--roots-from`은 문서 없는 64다.
- `--roots-from <file|->`: JSON 문자열 배열 또는 bridge-facts 문서(사실의 `symbol.usr`), `-`는 표준 입력, 16 MiB까지(UTF-8 바이트로
  잰다. 표준 입력도 바이트로 읽고 UTF-8로 엄격하게 푼다).
  파일은 일반 파일과 파이프(셸 프로세스 치환 `<(…)`)만 읽는다(마지막 심볼릭 링크는 따라간다). 디렉터리·장치는 내용을 읽지 않고
  64다. 쓰는 쪽이 없는 FIFO는 기다리지 않고 빈 입력(64)으로 읽는다.
- `revision`: `--revision`, 없으면 프로젝트 루트 git의 HEAD — 작업 트리가 깨끗할 때만(추적하지 않는 파일도 더럽다). git은 프로젝트
  루트에 `.git`이 있을 때만 `GIT_OPTIONAL_LOCKS=0`·`core.fsmonitor=false`로 60초 제한을 두고 실행한다(isthmus capture와 같은 설정).
  git 실행 파일은 `PATH`의 절대 경로 항목에서만 찾아(빈·상대 항목은 건너뛴다, Windows는 `git.exe`만) 그 절대 경로로 실행하고,
  실제 위치가 프로젝트 안이거나 현재 디렉터리에 바로 있는 것은 쓰지 않는다(디렉터리는 경로 문자열이 아니라 파일 신원으로 비교해
  대소문자·유니코드 정규화만 다른 철자도 같은 디렉터리로 본다). 찾지 못하면 revision을 싣지 않는다.
  분석 대상 코드와, 분석 대상 `.git`(과 사용자·시스템) 설정이 정한 명령은 실행하지 않는다([README 보안](../README.ko.md#보안)).
  - git 호출(`ls-files --stage`·`status`·`rev-parse`)마다 바로 앞에서 `git config -z --includes --get-regexp
    '^(filter\..*\.(clean|smudge|process)|extensions\.partialclone|remote\.(.*\.)?(promisor|partialclonefilter))$'`로
    filter 드라이버 이름(`filter.`과 마지막 `.<키>` 사이 전체, 대소문자 보존)과 promisor 키를 모은다. 이름마다
    `-c filter.<이름>.clean=`·`smudge=`·`process=`·`required=false`로 덮고, 공통으로 `log.showSignature=false`를 붙인다.
    조회의 종료 1(출력 없음)은 드라이버·promisor 없음이고, 그 밖의 실패나 형식이 다른 출력이면 그 호출을 하지 않는다.
    status는 `--ignore-submodules=all`로 돈다. diff·log 계열 호출은 없다.
  - 부분 clone의 지연 fetch(빠진 객체를 원격에서 받아 오며 `remote.<이름>.uploadpack`·`core.sshCommand` 같은 원격 설정을
    따른다)를 띄우지 않는다. 모든 호출에 `GIT_NO_LAZY_FETCH=1`을 주고, 모은 키에 promisor 키(`extensions.partialclone`,
    `remote.<이름>.promisor`·`partialclonefilter`, 이름 없는 `remote.promisor`, 값은 보지 않는다)가 있으면 설정 조회가
    아닌 호출의 하위 명령 앞에 `--no-lazy-fetch`도 붙인다. 둘 다 git 2.45부터다. 옛 git은 변수를 무시하지만 옵션은 시작
    전에 거부(129)하므로 promisor 저장소에서는 아무것도 읽지 않는다. promisor 저장소에서 이렇게 붙인 호출이 실패하면(빠진
    객체, 옛 git) revision을 싣지 않고 `revision-unverified:` 한계를 단다. promisor 키가 없는 저장소는 옵션을 붙이지 않아
    어느 git에서나 그대로다.
  - git-lfs처럼 filter로 정규화되던 파일은 stat 캐시가 낡으면 원문이 기록된 blob과 달라 바뀐 것으로 보이므로 revision을
    싣지 않는다(fail-safe).
  - 인덱스에 서브모듈(gitlink, mode 160000)이 있으면 status를 실행하지 않는다. 서브모듈 작업 트리가 깨끗한지는 그 저장소
    자신의 설정을 따라야만 알 수 있고, 그래프는 서브모듈 디렉터리의 소스도 분석하기 때문이다. revision을 싣지 않고
    `revision-unverified:` 한계(센 서브모듈 수)를 단다.
  - 드라이버 이름에 `=`·제어 문자·UTF-8이 아닌 바이트가 있으면 `-c`로 덮을 수 없어(git은 `-c`를 첫 `=`에서 나눈다) git
    명령을 더 실행하지 않고 같은 접두사의 한계를 단다(이름 원문은 싣지 않는다). `GIT_CONFIG_COUNT` 환경 변수로 넘기는 대안은
    옛 git이 조용히 무시해 드라이버가 실행되므로 쓰지 않는다.
  - HEAD가 분석한 소스를 가리키지 않을 수 있는 경우도 revision을 싣지 않고 `revision-unverified:` 한계를 단다. git이 찾은
    저장소 루트(`rev-parse --show-toplevel`)가 프로젝트 루트가 아닌 경우(빈·깨진 `.git` 아래에서 git이 부모 저장소로 올라간다),
    인덱스 항목에 assume-unchanged·skip-worktree 표시가 있는 경우(status가 그 파일의 변경을 보고하지 않는다. sparse checkout도
    여기에 든다), 분석한 파이썬 파일이나 탐색·라이브러리 판정에 쓴 설정 파일(`pyproject.toml`·`setup.cfg`·`setup.py`, 인덱스의 실제 철자와
    대조하므로 추적하는 `PYPROJECT.TOML`은 그대로 HEAD다)이 인덱스에 없는 경우(`.gitignore`가
    가린 파일은 status에 나오지 않는다. 가려진 `pyproject.toml`의 `[project]`도 그래프를 바꾼다), 추적하지 않는 가상 환경
    표식이 추적하는 파이썬 파일을 분석에서 뺀 경우(`build/__init__.py`는 커밋에 있고 `build/pyvenv.cfg`만 무시되면 작업
    트리의 그래프는 `build`를 건너뛰지만 HEAD의 그래프는 읽는다. 추적하는 파이썬 파일이 없는 보통의 `venv/`는 해당하지 않는다.
    표식도 디렉터리 목록의 실제 철자로 대조한다: 대소문자를 가리지 않는 파일 시스템에서 추적하는 `build/PYVENV.CFG`는
    표식이면서 추적 파일이라 그대로 HEAD다), git 출력이
    64 MiB를 넘은 경우다. 인덱스 목록은 통째로 나누지 않고 항목 하나씩 훑는다.
  - 모든 git 호출에 `GIT_NO_REPLACE_OBJECTS=1`(대체 참조 `git replace`를 따르지 않는다)과 `GIT_ALLOW_PROTOCOL=""`·
    `-c protocol.allow=never`(어떤 전송도 시작하지 않는다)를 준다.
  - git이 없거나, promisor 저장소가 아닌데 git이 실패했거나, 더러운 트리는 지금처럼 한계 없이 revision만 생략한다(isthmus가
    `analysis-revision-unknown`으로 드러낸다). 나머지 설정(`core.worktree` 등)은 git이 무엇을 보고할지를 정하고 위에서 막은
    경로 밖의 설정은 그대로 믿으므로, 신뢰하지 않는 `.git`이면 `--revision`을 준다.
- `graphRevision`: 정점 id·종류·모드별 미해석 수와 간선(등급 포함)의 SHA-256(`sha256:`), 위치 제외. 같은 그래프의 `graph`·`reach`·
  `impact`는 모드와 무관하게 같은 값이다.
- `limitations`: 모드의 그래프 한계(`unresolved-calls:`, `overridden-methods:`/`candidate-dispatch:`, `bound-dispatch:`·
  `bound-assumptions:`(`bound`·`candidates`),
  `external-calls:`, `framework-dispatch:`, `dynamic-attribute-writes:`, `mro-approximated:`, `unparsed-files:`, `scan-incomplete:`)와
  문서 한계(`root-not-found:`, `evidence-approximated:`, `unresolved-calls-capped:`, 끝에 `revision-unverified:`).
- `unparsed-files:`는 그래프 정점 대상 파일을 분모로 읽거나 파싱하지 못한 수와 원인을 싣는다(실행 파서의 문법 거부,
  UTF-8 아님, 4 MiB 초과, 구문 트리 중첩 128단 초과, 구문
  트리 노드 1,000,000개 초과, 실행당 파싱 총량 64 MiB 초과, 필요한 큰 스택 스레드를 만들지 못했고 부른 스레드에서 파싱하면
  안전하지 않음(긴 사슬 줄, 치환 필드 안의 f-string 등. 규칙은 README의 스택 단락) — "could not start a parser thread with
  a large enough stack"). 깊은 모듈 하나가 재귀 분석의 파이썬 재귀 한도를 넘겨 명령
  전체를 끝내지 않도록, 노드가 많은 모듈 하나가 구문 트리를 명령 끝까지 메모리에 남기지 않도록 그 모듈만 뺀다.
  파싱 총량 때문에 빠진 파일은 `source-budget:`에 실행 전체 수와 이유("could not be analyzed: the run's total parsed
  source would exceed its 64 MiB budget; pass a narrower --project")를 싣는다. 이 전체 수는 범위별 누락 수와 겹치므로 더하지
  않는다. 기본 정점에서 제외한 테스트를 import·프로그램 흐름 문맥으로 읽다가 실패한 수는 별도 분모의
  `supplemental-test-files:`다. 빠진 파일에는 정점이 없고 필요한 흐름의 누락은 `bound`를 `scan-incomplete`로 연다.
- `statistics.sourceAnalysis`는 `scannedPythonFiles`, `includeTests`, `graphFiles`(정점 대상),
  `supplementalTestFiles`(정점에서 제외한 테스트), `outsideScanFiles`(순회 밖에서 추가로 읽은 import 경로),
  `allParseAttempts`(캐시된 전체 시도), `sourceBudget`(`limitBytes`, `parsedBytes`, `skippedFiles`)를 싣는다.
  각 범위는 `files` 분모, `attempted`, `parsed`, `unparsed`, `notAttempted`, `failureReasons`다.
  `parsed + unparsed + notAttempted = files`, 이유별 합은 `unparsed`다. 앞 세 범위는 배타적이며 전체 시도와는 겹친다.
  기본 제외 테스트의 미시도는 파싱 실패가 아니다. `unparsedFiles`는 호환성을 위해 기존 정점 대상 누락 수를 유지한다.
- 실제 파서 문법 거부가 있으면 `sourceAnalysis.parser`와 모든 순회 모드의 `python-parser:` 한계에 실행 구현·버전과
  거부 수를 싣는다. 거부는 문법 오류와 새 Python 문법을 구분하지 못한다. `pyproject.toml`의 `[project].requires-python`은
  링크를 따라가지 않고 최대 64 KiB만 읽는다. Python 3.11 이상에서는 표준 TOML 파서로 읽고, 쉼표로 이은 PEP 440 조건
  중 하한(`>=V`, `~=V`, `==V`·`==V.*`, 배타적인 `>V`)만 실행 버전과 비교한다(`>=3.11,<4`, `~=3.11`, `>3.10`). 상한
  (`<`·`<=`, `==V`, `==V.*`·`~=V`의 접두사 끝)은 최소 버전을 정하지 않아 실행 버전과 비교하지 않고, 하한과 겹치지 않아
  만족할 수 없는 요구(`>=3.10,<3.9`)인지만 본다. 버전은 숫자 세 자리까지의 최종 릴리스만 읽는다.
  `runtime-below-minimum`은 대상 요구 버전으로 다시 실행해야 한다는 환경 진단이다.
  `minimum-not-newer`도 전체 호환 판정은 아니며, 하한이 없거나 만족할 수 없는 요구이거나 실행 버전이 `!=` 조건에
  걸리거나(실제 최소 버전이 더 새로울 수 있다) 사전 릴리스·epoch·로컬 버전·`===`·`==`·`!=` 밖의 `.*`처럼 읽지 않는
  조건이 하나라도 있으면 `not-evaluated`, Python 3.10은 `metadata-parser-unavailable`, 없거나 읽지 못한·잘못된 메타데이터는 `not-declared`·`metadata-unreadable`·`metadata-invalid`다.
  진단은 새 소스를 파싱하지 않고 사실·`graphRevision`·교환 형식 버전을 바꾸지 않는다.
- 같은 입력·실행 파서이면 같은 바이트다(`--generated-at`으로 시각 고정).

## 검증

- `tests/test_graph_resolution.py`: 해석 fixture(`fixtures/graph/resolution`)의 기대 간선·미해석 이유, golden 스냅샷, 기존
  fixture의 모든 routes·schema usr가 정점인지.
- `tests/test_graph_cases.py`: 디스패치 경로 훅(믹스인 뒤 `super().dispatch`), DRF 콜백 속성·직렬화기 훅, Flask `MethodView`, C3 실패·
  순환 계층, 이름 필터, 지역 이름 규칙, 주석 변형, 한계 문구.
- `tests/test_traversal_oracle.py`: 단일 패스 = root별 오라클(무작위 그래프, 전파 중단, 결정성, 근사가 부풀리지 않음),
  `bound` 간선이 많은 그래프의 `bound` 모드, 모드 사이 등급 포개짐(direct ⊆ bound ⊆ candidates), 실제로 만든 그래프(bound·
  candidate 간선 포함)의 모든 모드·방향.
- `tests/test_graph_bound.py`·`tests/test_graph_bound_rules.py`: `bound` 양성 사례(재대입 지역 이름, 조건부 모듈 수준 인스턴스,
  `__init__` DI, 함수 매개변수, 팩토리·합성 루트, 재정의 후보 좁히기, 상속 멤버)와 열린 자리 음성 사례(라이브러리 공개 함수,
  Celery·시그널·뷰·관리 명령·DRF 뷰, 계산된 `getattr`·`setattr`, 몽키패치, `**kwargs`, 감싸는 장식자, 테스트 소스, 동적 생성·
  `exec`, 클래스 불투명성, 예산·순환), 라이브러리 판정.
- `tests/test_graph_bound_probes.py`: 건전성 탐침. 흐름을 숨기는 기법(펼치기·`partial`·`map`·고차 함수·`sys.modules`·
  `globals()`·`exec`·장식자·`global`·몽키패치·리터럴·계산된 `setattr`·`__dict__`·`vars()`·`type(h)(…)`·`nonlocal`)을 섞은 합성
  프로그램 150개를 **테스트 안에서만** 실행해 런타임 수신자 클래스를 모으고, `bound`로 이었거나 direct로 확정한 호출이 그 구현을
  모두 잇는지 본다. 로컬에서 3,000개(연결 6,797곳) 위반 0건을 확인했다(direct 다시 쓰기 규칙을 빼면 600개 중 126건 위반).
- `tests/test_e2e_trace.py`와 `experiments/e2e/`: Phase 6 종료 조건(아래).
- 공개 샘플(HackSoftware/Django-Styleguide-Example, encode/django-rest-framework, pallets/flask, 스크래치 복제)에서 충돌 없이
  스냅샷을 만든다.

## Phase 6 종료 조건: Django 백엔드 × iOS/Android 체인

`experiments/e2e/run_trace.py`가 합성 서버(`fixtures/e2e/shop-api`, Django 5.2 + DRF 3.18)와 합성 클라이언트(`experiments/e2e/clients/`,
SwiftPM iOS와 Kotlin/JVM Retrofit)를 실제 도구로 잇는다: pythograph `routes`·`schema`·`reach`·`impact`, schemagraph(`shop-api.sql` —
Django가 만드는 SQLite DDL과 합성 뷰 `store_open_orders`)의 `facts`·`impact --format language-traversal`, cartograph·kartograph의
route-call과 역방향 순회(`record_clients.py`가 기록), isthmus `trace`(workspace: 서버·iOS·Android member와 host link). 입력과 출력은
`experiments/e2e/recorded/`에 있고(절대 경로 없음, project는 `/e2e/...` 합성 경로), `tests/test_e2e_trace.py`가 지금의 pythograph
출력이 기록과 같은지와 세 질문의 기대 경로를 오프라인으로 확인한다.

기록에 쓴 도구 판: kartograph 0.17.0 `4c09d91` 이상(Android — #122 Retrofit route-call usr·상속 인터페이스 호출 간선, #123
Retrofit baseUrl 결합), cartograph 0.22.0(iOS), schemagraph 0.6.0 `703a21f`, isthmus `f9dcd1d`. Android 기록은 kartograph
`4c09d91`보다 오래된 판으로 다시 만들면 안 된다 — 주문·결제 호출이 host link에 귀속되지 않아 기대 경로가 깨진다. 한 클라이언트만
다시 기록할 때는 `record_clients.py --client android --kartograph <launcher> --java-home <JDK 17/21>`처럼 고르고, 그다음
`run_trace.py --record`로 trace를 다시 만든다(도구는 스크래치에서 빌드).

| 질문 | 선택 | 기대 경로(기록한 trace와 일치) |
|---|---|---|
| (a) API → DB 테이블 + DB 의존자 | `GET /api/orders/{}/`, `POST /api/orders/{}/cancel/`, `GET /api/products/`, `POST /api/checkout/` | `OrderViewSet.retrieve`(상속 멤버) → `framework` → `get_queryset` → `selectors.orders_for_customer` → `store_order`(·`customer_id`) → 의존자 `store_open_orders`(뷰)·`store_orderline`(FK). `POST …/cancel/` → `OrderService.cancel` → `store_order` 그리고 `audit.record` → `store_auditentry`. `GET /api/products/` → `ListAPIView.get` 훅 `get_queryset` → `active_products` → `store_product`. `POST /api/checkout/` → `CheckoutView.post` → `OrderService.place` → `store_order`(의존자 `store_open_orders`·`store_orderline`)·`store_orderline`(의존자 없음)과 그 컬럼들 |
| (b) API → 클라이언트 호출부 → 영향 심볼 | 같은 route | 주문 조회는 iOS `OrdersAPI.fetchOrder` → `OrderDetailViewModel.load`(1) → `OrderDetailScreen.appear`(2)와 Android `OrdersService.getOrder` → `OrderRepository.load`(1) → `OrderViewModel.refresh`(2), 취소는 iOS `cancelOrder` → `cancel`(1) → `tapCancel`(2)(Android 호출 없음), 상품 목록은 iOS `ProductsAPI.list` → `CatalogViewModel.refresh`와 Android `ProductsClient.list` → `CatalogViewModel.refresh`, 결제는 Android `OrdersService.checkout` → `CheckoutRepository.submit`(1) → `CheckoutViewModel.pay`(2)(iOS 호출 없음) |
| (c) 테이블 → API → 클라이언트 | `store_auditentry`, `store_product` | `audit.record` ← `OrderService.cancel` ← `OrderViewSet.cancel` → `POST /api/orders/{}/cancel/` → iOS `cancelOrder` → `cancel` → `tapCancel`; `active_products` ← `get_queryset` ← `ProductListView.get` → `GET /api/products/` → iOS·Android 목록 호출 |

기대 gap(개수까지 고정): route 선택은 `reach-possibly-incomplete` 2개(`retrieve`·`ProductListView.get`의 `serializer_class`
`framework-callback`), relation 선택은 `non-http-entry` 3개(모델 선언 사실의 usr인 모델 클래스는 핸들러에서 닿지 않는다)뿐이다.
kartograph `4c09d91`부터 Retrofit route-call이 인터페이스 메서드 usr와 `baseUrl`에서 푼 authority·`pathAnchor: root` 템플릿을
실어 Android 주문·결제 호출이 host link에 귀속된다. 그 전 기록에 있던 `unattributed-calls-omitted`(route 3개·relation 2개)는
사라졌다. 합성 Android 클라이언트의 `java.net.URL` 호출(상품 목록)은 Retrofit이 아닌 호출 모양을 함께 확인하려고 그대로 둔다.
