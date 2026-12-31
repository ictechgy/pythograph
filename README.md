# pythograph

<img src="https://raw.githubusercontent.com/ictechgy/pythograph/main/icon.png" alt="pythograph's blue tit mascot" width="112" height="112" align="right">

[![PyPI](https://img.shields.io/pypi/v/pythograph)](https://pypi.org/project/pythograph/)
[![Python versions](https://img.shields.io/pypi/pyversions/pythograph)](https://pypi.org/project/pythograph/)
[![CI](https://github.com/ictechgy/pythograph/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ictechgy/pythograph/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/pypi/l/pythograph)](https://github.com/ictechgy/pythograph/blob/main/LICENSE)

[한국어](https://github.com/ictechgy/pythograph/blob/main/README.ko.md)

Static facts for Python services (Django, Django REST framework, Flask, SQLAlchemy), emitted in the
[isthmus](https://github.com/ictechgy/isthmus) bridge-facts exchange format.

pythograph is the Python member of a family of static-analysis CLIs (tsograph for
TypeScript/JavaScript, cartograph for Swift, kartograph for Kotlin, dartograph for Dart, gartograph for
Go, rustograph for Rust, schemagraph for SQL). Each tool reports only what it observes in its own language;
isthmus joins the documents.

The analyzed project is parsed with the standard-library `ast` only. It is never imported or executed,
and pythograph has no runtime dependencies and uses no network. The only program it starts is git at the project root,
to read `revision` for `graph`, `reach`, and `impact`, and to capture the compared sources for `change-impact`; git runs
without the filter commands that the repository's git configuration defines, never fetches the objects that a partial
clone lacks, and never runs inside submodules (see [Security](#security)).

## Status

| Area | State |
|---|---|
| `pythograph routes --role server`: Django URLconf, Django REST framework routers and views, Flask/Werkzeug rules → `route-decl` facts | Implemented |
| `pythograph schema`: Django models and QuerySets, SQLAlchemy 2.x / Flask-SQLAlchemy 3 mappings and queries, SQL text → persistence `relation-use` facts | Implemented |
| `pythograph graph` / `reach` / `impact`: Python call graph → isthmus `language-traversal` v1 (evidence tiers `direct`/`bound`/`candidate`, `unresolvedCalls`, Django/DRF/Flask dispatch) | Implemented |
| `pythograph routes --role client`: requests, httpx, aiohttp, and urllib calls plus declared HTTP wrappers → `route-call` facts | Implemented |
| `pythograph change-impact`: Git base/head (or working tree) captures → separate before/after `language-traversal` reports ([rules](https://github.com/ictechgy/pythograph/blob/main/docs/CHANGE-IMPACT.md), Korean) | Implemented |

isthmus-cli 0.10.0 (npm) is the first release that accepts `platform: "python"` http documents (server `route-decl`
including `registration-order`, and client `route-call`), persistence documents, and python `language-traversal`
analyses (see [isthmus compatibility](#isthmus-compatibility)).

## Requirements and installation

- Python 3.10 or newer (Django 5.x needs 3.10+, and pythograph parses the analyzed code with the running
  interpreter, so run it with the same or a newer Python than the project).
- Linux, macOS, or Windows. CI runs Python 3.10–3.14 on Linux and 3.10 and 3.13 on macOS and Windows. Every command
  writes UTF-8 JSON with LF line endings whatever the locale, console code page, or `PYTHONIOENCODING`, and
  `--roots-from -` reads stdin as strict UTF-8, like a roots file. Windows PowerShell 5.1 re-encodes a native
  command's output (it decodes the bytes with the console code page, and `>` writes UTF-16LE), so redirect through
  `cmd /c` or use PowerShell 7.4 or later, which passes the bytes through.
- Every document's `project` is the project's realpath written with `/`: the POSIX realpath on Linux and macOS, and
  on Windows the drive or UNC form (`C:/work/shop`, `//server/share/shop`, or `//?/C:/work/shop` for a `\\?\`
  path). bridge-facts v1 assumes POSIX paths and leaves Windows normalization (drive-letter case, `\\?\` prefixes) to
  a later agreement, so a join only matches documents whose producers spell the root the same way.

Install from [PyPI](https://pypi.org/project/pythograph/):

```sh
uv tool install pythograph
# or
pipx install pythograph

pythograph --version
```

To try unreleased changes, install from GitHub (`uv tool install git+https://github.com/ictechgy/pythograph`, or pin a
release tag such as `@v0.4.1`). A wheel built from a checkout (`uv build`) installs the same way:
`uv tool install dist/pythograph-<version>-py3-none-any.whl`. The release steps are in
[RELEASING.md](https://github.com/ictechgy/pythograph/blob/main/RELEASING.md) (Korean).

## Quick start

Create a small synthetic Flask source file; the analyzer reads it without importing or running it. No Flask installation is required for this example.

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

Writes a bridge-facts v1 document to stdout: `platform: "python"`, `target: "http"`, `roles: ["server"]`,
`dispatch`, `sourceSets`, and one `route-decl` fact per (route, HTTP method).

- `--project` (required): the project root. `project` is its realpath written with `/` (see
  [Requirements and installation](#requirements-and-installation)) and every `location.path` is relative to it.
- `--framework`: `auto` (default) detects Django (a `DJANGO_SETTINGS_MODULE` default in `manage.py`,
  `wsgi.py`, or `asgi.py`, or `--settings`) and Flask (a `Flask(...)` or `Blueprint(...)` object). A project
  with both is a usage error until you pick one.
- `--settings`: the Django settings module when the entry files do not name it.
- `--include-tests`: also emit routes declared in test sources (`test_*.py`, `*_test.py`, `tests.py`,
  `conftest.py`, files under `tests/` or `test/`) with `testSource: true` and `sourceSets.tests: "included"`.
- `--dispatch specificity`: declare `specificity` for a Django project and omit `order` (see
  [Decisions](#decisions)).
- `--generated-at`: a fixed `generatedAt` for byte-identical output.
- Exit codes: `0` success (zero facts is still success, not proof of completeness), `2` unreadable project,
  more than 100,000 facts, output over 16 Mi characters (UTF-16 code units, as isthmus counts them), or an internal error (the message states the cause
  and a fix, never source text or absolute paths), `64` usage error. `1` is reserved. The document goes straight to
  the file under standard output, so output that cannot be written completely (a reader that closed the pipe, a
  full disk or file size limit, a non-blocking pipe) is `2` also with `python -u` or `PYTHONUNBUFFERED`.

Example (synthetic, compacted; the real output is key-sorted JSON with two-space indentation):

```json
{
  "dispatch": "registration-order",
  "facts": [
    {
      "channel": "/catalog/items/{}/edit/",
      "dynamic": false,
      "kind": "route-decl",
      "location": { "column": 10, "line": 20, "path": "catalog/urls.py" },
      "method": "POST",
      "order": { "group": "django:shop.urls", "index": 7 },
      "paramConstraints": [{ "kind": "int", "segment": 2 }],
      "pathAnchor": "root",
      "symbol": { "qualifiedName": "catalog/views.py#ItemEditView.post", "usr": "catalog/views.py#ItemEditView.post" },
      "trailingSlash": "strict"
    }
  ],
  "format": "bridge-facts",
  "platform": "python",
  "roles": ["server"],
  "target": "http",
  "tool": { "name": "pythograph", "version": "<version>" },
  "version": 1
}
```

### What is modeled

Every rule was checked against the installed package sources (Django 5.2.17, djangorestframework 3.18.1,
Flask 3.1.3, Werkzeug 3.1.9). The full table with source files is in [docs/HTTP-ROUTES.md](https://github.com/ictechgy/pythograph/blob/main/docs/HTTP-ROUTES.md)
(Korean).

- **Django**: `ROOT_URLCONF` from the settings module (star imports of project settings modules are
  followed), `urlpatterns` built with lists, `+`, `+=`, `.append`, `.extend`, `.insert`, `path()`, `re_path()`,
  `include()` (module strings, module objects, lists, `(patterns, app_name)` tuples, nested), default and
  registered path converters, `re_path` regular expressions converted from their syntax tree when possible,
  function views (`ANY`, narrowed by `require_http_methods`/`require_GET`/`require_POST`/`require_safe`/
  `api_view`), class views (`as_view()`, handlers along the class chain, `http_method_names`), and the
  registration order (first match wins).
- **Django REST framework**: `SimpleRouter`/`DefaultRouter` (`trailing_slash`, `use_regex_path`, lookup
  settings, `@action` with `detail`, `methods`, `url_path`, and `.mapping`), the `DefaultRouter` API root and
  format-suffix variants, `format_suffix_patterns`, `APIView`, generic views, and viewsets.
- **Flask**: `Flask(...)` and `Blueprint(...)` objects at module level or in app factories, `@route`,
  `@get`/`@post`/`@put`/`@delete`/`@patch`, `add_url_rule`, `register_blueprint` (nested, `url_prefix`),
  `MethodView`/`View`, Werkzeug converters (`string`, `int`, `float`, `uuid`, `path`, `any`, custom, with
  `part_isolating`),
  `strict_slashes`, and `merge_slashes`.

### How facts are built

- **channel**: the canonical path template. A parameter filling a whole segment is `{}`, a partial segment
  keeps its literal skeleton (`/files/{}.json`), a final parameter that can match `/` is `{**}`, and anything
  else that cannot be proven (a segment with two parameters, a middle catch-all, lookarounds, unanchored
  regular expressions) is `dynamic` with a `route-coverage:` limitation. Literals are in the decoded path
  space, so non-pchar characters are UTF-8 percent-encoded and `%` becomes `%25`.
- **method**: uppercase verbs or `ANY`. `HEAD` next to `GET` and automatic `OPTIONS` are not emitted (isthmus
  matches them with `head-as-get` and `options-any`); an explicitly declared `OPTIONS` is. Verbs outside the
  exchange method set (`GET`, `HEAD`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`, `TRACE`), such as `PURGE` in
  Flask `methods` or Django `http_method_names`, are not emitted and not turned into `ANY`; the registration gets
  a `route-coverage:` limitation scoped to its templates when they are proven.
- **paramConstraints**: `int`, `slug`, `uuid`, `path` (for `{**}`), or `regex` with the pattern. The
  informational `pattern` is left out when the regular expression text contains characters the exchange format
  forbids (control characters, U+2028/U+2029, or an unpaired surrogate).
- **trailingSlash**: Django and strict Flask rules are `strict`; `/?` in a regex and Flask
  `strict_slashes=False` are `optional`; omitted after `{**}`.
- **order** (Django): `{group: "django:<ROOT_URLCONF>", index: <depth-first position>}`.
- **location**: the route string argument (Django `path()`/`re_path()`, Flask decorator or `add_url_rule`), the
  `router.register()` prefix for DRF routes, or the `@action` decorator for extra actions; 1-based line and
  1-based UTF-8 byte column.

### Symbol ids

`symbol.usr` is `<project-relative POSIX path>#<lexical dotted name>`, outermost declaration first and
without `<locals>`: `catalog/views.py#item_list`, `blog/__init__.py#create_app.index`,
`catalog/views.py#ItemEditView.get`, `orders/views.py#OrderViewSet.list`. Class handlers are named after the
class registered in the URL even when the method is inherited; the call graph (`pythograph graph`) has an
inherited-member node with the same id. Views defined outside the project have no usr and are counted under
`missing-route-usrs:`.

### Limitations

When a value cannot be proven, pythograph does not guess: it emits `dynamic`, `pathAnchor: "base"`, or a
limitation with one of the contract's prefixes, and adds `limitationScopes` only when it can prove an upper
bound. Examples: conditional registrations (`if settings.DEBUG:`) become `route-coverage:` scoped to their
templates; unresolved includes and third-party URL modules are scoped to their include prefix; the Django admin,
`static()`, `django.contrib.staticfiles`, and Flask static files are `framework-provided-routes:` with prefix
scopes (Flask static also with `GET`/`HEAD`); `FORCE_SCRIPT_NAME`, `i18n_patterns`, and blueprints whose
registration is not visible use a `base` anchor with `unresolved-route-prefix:`; a project that does not pin
Django 5, DRF 3, or Flask 3 gets `route-framework-version-unknown:`. A module constant or setting that is not
provable (see [Bounded source scanning](#bounded-source-scanning): bound twice, `+=`, assigned inside an `if`, loop,
`try`, `with`, or `match` block, rebound through `global`, or changed in place such as `INSTALLED_APPS.append(...)`)
is unknown: a route string built from it is `dynamic`, a method list from it leaves the view with its known methods
or `ANY` and a scoped `route-coverage:`, a conditional `FORCE_SCRIPT_NAME` gives the `base` anchor, and an
`INSTALLED_APPS` changed this way gives an unscoped `framework-provided-routes:` limitation. A Flask app or blueprint
bound to such a name may be a different object at run time, so the rules and blueprint registrations that go through
that name get the `base` anchor with `unresolved-route-prefix:`. Flask reads a view's `methods` and
`required_methods` attributes ("View Function Options") before its `GET` default, so a view whose methods are not proven
is `ANY` with a scoped `route-coverage:` (with `methods=` the declared verbs keep that limitation): a view wrapped in a
call or held in a rebound or hidden variable, a view from outside the project, a view class with an unknown base, a
view class whose `methods` lookup passes a class (the view class or a base) with `methods` assigned outside its body,
a view class with a project base class whose `__init_subclass__` writes those attributes (or, for a `MethodView`
subclass without its own `methods`, may return before calling `super().__init_subclass__`), a view class whose lookup
passes a project class decorator that is not shown to write no view options and return the class unchanged (every
`return` gives back its argument; a factory must return such a function) or a decorator that cannot be resolved, a view
class with a metaclass other than `type` or `abc.ABCMeta`, a view class that binds `methods` other than by a plain
top-level assignment (inside `if`/`try`/`for`, `+=`, `del`, unpacking) or calls `vars()`, `locals()` or `exec(code)` in
its body, a `MethodView` subclass without its own `methods` whose class chain binds a handler name in such a way, a view
class whose project base binds `__init_subclass__` in such a way, and a function whose
name gets one of those attributes anywhere in the
project (assignment, `setattr`, `__dict__`, `vars`; a write with a computed attribute name or key counts only when its
target is defined in the writing module or imported there from the project, as in `from views import index` or
`views.index`) or that a decorator under the route may set them on: a project decorator function, factory, class
(including `__call__` and a `methods` declaration), class member or lambda that writes them, a method of an object
returned by a project function (`guard = make_guard()` then `@guard.allow(...)`), or a decorator that cannot be
resolved, such as a parameter. Decorators from outside the project, built-ins such as `staticmethod`, and methods of
objects built by outside constructors (`login_required`, `cache.cached`) are assumed not to set them. Writes that
cannot be tied to a project function or class (an alias such as `f = view`, a loop variable, a parameter or local
variable of the enclosing function even when it shares a name with a project function, `functools.wraps` or
`update_wrapper` of a function with those attributes) leave the `GET` facts in place and are counted in one unscoped
`route-coverage:`. An inline `lambda` or `None` is `GET`, and a module variable
bound once to `View.as_view(...)` keeps the class's methods. Otherwise a class view's methods are computed the way
Flask builds them, from plain top-level assignments and definitions only: a `MethodView` subclass that does not assign
`methods` in its body gets the union of its direct bases' `methods` and the handler names it has
(`MethodView.__init_subclass__`), other classes use ordinary attribute lookup, which stops at `View.methods`, and a
`None` or empty `methods` means `GET`. The cases above that this cannot prove are `ANY`; a base class name defined
twice in one module still resolves to the last definition (see `docs/HTTP-ROUTES.md`). Class attributes that Django,
DRF, and converter classes read (`http_method_names`, DRF lookup settings, a converter's `regex`) are read only when the
class chain and body prove them: the chain follows Python's C3 order (a hierarchy C3 rejects makes every attribute
unknown; each unresolved base is a distinct unknown class, a bare `object` the module never binds is `builtins.object`,
and `Generic[T]` is `typing.Generic`), the first project class in it that binds the name wins unless a framework or
unresolved base comes before it (`class V(View, M)` takes `View.http_method_names`, not `M`'s; a framework value such as
`LogoutView.http_method_names` is likewise unknown behind such a base), and in that class's body the last top-level
statement that binds the name decides. If that statement binds it another way (inside a block, `+=`, `del`, unpacking,
import, a walrus in the body, a lambda default, or an annotation), or the name is declared `global`, or the value reads
a name the class body binds, or the body calls `vars()`, `locals()`, `exec`, `eval`, or `sys._getframe()`, the value is
unknown; a converter's `regex` is also unknown when its chain has an unresolved base or a class in it has a decorator, a
metaclass, a base `__init_subclass__`, a `__new__` other than `return super().__new__(cls, ...)`, or an `__init__` that
may set `self.regex` or `self.__class__` or lets the object reach other code (a method call on it, `super().setup()`,
reading a method or property of a project class in the chain, passing it, or binding it to another name; only delegating
to the `__init__` of a class in the chain is allowed). Unknown values make the view `ANY` with a scoped
`route-coverage:`, count the DRF registration instead of emitting it, and make the converter rule `dynamic`. Writes
outside the class body (`V.http_method_names = ...`) and project decorators or base hooks that set `http_method_names`
or lookup settings are not seen. A custom Flask converter whose regular expression can match `/`
matches a single path segment when Werkzeug makes it part-isolating (the default for a subclass whose own `regex` has
no `/`) and no converter that is not part-isolating comes at or before that segment; when `part_isolating` cannot be
proven (a value that is not a literal, a constructor or base hook that may change it, a class decorator or metaclass, a
base outside Werkzeug, a Werkzeug base that sets `regex` per instance, or project code that may write `part_isolating`
outside the class body, including computed `setattr` calls inside functions), the rule is `dynamic` with a
`route-coverage:` limitation. Parameters, local assignments (including walrus targets),
class-body assignments, and names an inner function rebinds through `nonlocal` hide outer apps, blueprints, and views
of the same name, as in Python. `app.route(rule)(view)` and the method shortcuts
called the same way (also nested) are emitted like `add_url_rule`; registrations in class bodies and methods and inside
`match`, `while`, `async with`, `try … except*`, and `for … else` are read like the others, and registrations in
functions or methods that are never called still produce facts (the same design as for app factories). Route
registrations through an object that is not a known Flask app or blueprint (a parameter as in `def register(app)`,
`self.app`, `app = create_app()`, `current_app`, an app imported from another package, a Flask subclass instance) and
uses of a known app outside these shapes (`return app.route(rule)(view)`, a list element or call argument, a walrus,
`x = app.get`, `@app.route` on a class; plain references such as `if app.get:` are not registrations) are not
emitted; they are counted in an unscoped `route-coverage:`. Test
doubles (`mock.patch`) and objects of the unsupported frameworks above (`FastAPI()`, `APIRouter()`, `Quart()`, also in
function locals and `self.X` attributes) are not counted there, because the framework import limitation already covers
them.

### Decisions

- **Django is `registration-order`, Flask is `specificity`**, as verified from the sources. isthmus releases
  before `f9dcd1d` reject `registration-order`; `--dispatch specificity` declares specificity for Django and omits
  `order`. That approximation can only produce false matches (a shadowed pattern matched), never false errors,
  because isthmus filters by method first and reports a method mismatch only when no candidate accepts the
  method, which is also when Django answers 405.
- **Shadowed patterns are still declarations**; shadowing is the consumer's judgement from `order`.
- **Conditional registrations are scoped limitations**, not declarations.

## `pythograph routes --role client`

```sh
pythograph routes --role client --project <root> [--wrappers <file>] [--service <name>]
                  [--include-tests] [--generated-at <timestamp>] [--format json]
```

Writes a bridge-facts v1 document with `platform: "python"`, `target: "http"`, `roles: ["client"]`, and one
`route-call` fact per HTTP request expression. The full rule table with the verified library sources, the oracle
recording, and the end-to-end trace is in
[docs/HTTP-CLIENTS.md](https://github.com/ictechgy/pythograph/blob/main/docs/HTTP-CLIENTS.md) (Korean).

- **Libraries** (resolved by name, never by a same-named project function): requests 2.34 (top-level functions and
  `Session`), httpx 0.28 (top-level functions, `Client`/`AsyncClient` with `base_url`), aiohttp 3.x (`ClientSession`
  with `base_url`, `aiohttp.request`), and `urllib.request.urlopen` (with `Request(method=)` and `data`). Clients are
  followed through single-assignment locals, `with`/`async with`, module variables, instance fields and class
  attributes whose every assignment is a client, client-typed annotations, and project subclasses of a client class.
- **Base joins** use the isthmus style names: `httpx-base-url` (the base always ends in `/` and every leading `/` of
  the path is stripped, so `/x` stays under the base path), `aiohttp-base-url` (RFC 3986: `/x` replaces the base path;
  path-bearing bases and relative paths need aiohttp 3.11+, absolute URLs on a base session need 3.12+, proven from
  the project's lock/requirement files), and none for requests and urllib. `urllib.parse.urljoin` has no vector yet,
  so only its absolute-URL and `/`-rooted forms are claimed.
- **URL strings**: f-strings, `+`, `%` formatting, `str.format`, provable module constants (bound exactly once, never
  rebound, no `global` or module-attribute writes, no same-named attribute write on an unknown receiver such as
  `sys.modules[__name__].API_ROOT = …`, and not in a module that calls `globals()` or module-level `vars()`/`locals()`),
  class attributes and `__init__` fields with one literal value, and proven query-tail locals. An interpolation
  becomes `{}` only when it fills a whole segment; otherwise the fact is `dynamic` with a masked `channelPrefix`
  (`channel` is `null`, so no raw URL text leaves the tool). A literal host gives `root` plus `authority`; a dynamic
  host or an unknown base gives `base`.
- **Wrappers** (`--wrappers`, isthmus `http-wrappers` v1 or v2, at most 1 MiB): `"language": "python"` entries; `owner` is a pythograph class
  id (`api/client.py#Gateway`) for methods and constructors (`name: "__init__"`, dataclasses included) or a module path
  (`api/net.py`) for module functions. `label` is a keyword argument, `index` a positional argument (receiver excluded).
  Unknown fields and malformed entries exit 64; declarations that match nothing report `http-wrapper-unresolved:`.
  A wrapper's `service` goes on its facts in place of `--service`. When it differs from `--service`, the document-level
  `service` is omitted (isthmus rejects a fact service that differs from the document's) and `--service` stays on the
  other facts.
- **symbol.usr** is the enclosing function, method, class body, or module id — the same ids as `graph`/`reach`/`impact`.
- **Limitations**: `route-call-coverage:` (unmodeled request APIs such as urllib3, `http.client`, `send`/`build_request`,
  URL literals passed to receivers whose client type is unknown, scan gaps), `ambiguous-base-join:`,
  `http-wrapper-undeclared:` (functions that pipe a parameter into a request URL), and `http-wrapper-unresolved:`.

## `pythograph schema`

```sh
pythograph schema --project <root> [--include-tests] [--settings <module>] [--generated-at <timestamp>] [--format json]
```

Writes a bridge-facts v1 document with `platform: "python"`, `target: "persistence"` (or `null` when there are no
facts), and one `relation-use` fact per observed relation or column reference. isthmus joins it with a
`platform: "sql"` document (schemagraph `facts --document <catalog>`) under the persistence rules of
`docs/GRAPH-EXCHANGE.md`. The full rule table with source files is in [docs/PERSISTENCE.md](https://github.com/ictechgy/pythograph/blob/main/docs/PERSISTENCE.md)
(Korean).

- **Django**: model classes (abstract, proxy, multi-table inheritance, `Meta` inheritance) → tables
  (`<app_label>_<model>` truncated by `truncate_name` for the backend's `max_name_length`, or `Meta.db_table`), fields →
  columns (`db_column`, `<name>_id` for foreign keys, many-to-many tables and their columns), app labels from
  `INSTALLED_APPS`/`AppConfig`, the `DATABASES` backend, and django.contrib models. Uses: managers and QuerySet chains,
  lookups (`author__profile__city`, reverse relations, `attname`, `pk`), `values`/`order_by`/`F`/`Q`/aggregates,
  `create`/`update` keywords, related managers and forward relations on proven instances, `raw()`, `RawSQL`,
  `extra(tables=)`, and cursor SQL.
- **SQLAlchemy 2.x / Flask-SQLAlchemy 3**: Declarative classes (`DeclarativeBase`, `declarative_base()`, `db.Model`
  with its snake_case names), mixins, single- and joined-table inheritance, `__table_args__`/`MetaData` schemas, Core
  `Table`, `ForeignKey("t.c")`, `relationship(secondary=)`. Uses: statement entities (`select`, `insert`, `update`,
  `delete`, `session.query`, `session.get`, `join`), `Model.column`, `Model.relationship`, `Model.query`, `filter_by`,
  constructors, `table.c.name`, and `text()`.
- **SQL text**: the family's shared lexical extractor (the same vectors as tsograph, dartograph, cartograph, and
  kartograph) for explicit SQL arguments, and uppercase SQL literals elsewhere (docstrings are skipped). Following the
  rules shared by the persistence producers, an unqualified name that is a CTE of the same `;`-separated statement, the
  operand of a `FROM` inside function arguments (`EXTRACT(YEAR FROM created_at)`, `TRIM`, `SUBSTRING`; a subquery there
  still counts), and the operand of `IS [NOT] DISTINCT FROM` are not relation uses. The rules apply as written: a CTE
  named like a real table also hides that table in the same statement (the `users` read by
  `WITH users AS (SELECT * FROM users …)`, an `INSERT INTO users` target), and a DML `FROM` in parentheses after a word
  that is not a clause keyword (`COPY (DELETE FROM t …)`) reads as a function argument.
- **channel** is the relation name as written or mapped (`schema.table` only when qualified; no default schema is
  guessed), **method** is the column, and **symbol.usr** is the enclosing function, method, or model class with the
  same ids as `routes`. A name that depends on an unknown backend, app label, or Flask-SQLAlchemy version, an
  unresolved model or lookup, a module constant that is not provable (`db_table = TABLE` after `TABLE += ...`, a
  `__tablename__` built from a conditionally reassigned prefix), a Core `Table` object reached through a name that is
  not provable (`select(users)`, `__table__ = users`, or `secondary=users` when `users` is reassigned), and SQL built
  at runtime become `dynamic` facts with a `dynamic-relation-names:` limitation instead of guesses; such a constant
  passed to `execute()` is counted under `unresolved-sql-arguments:`.
- Test sources (unless `--include-tests`) and migrations (Django `migrations/`, Alembic `versions/`) are not scanned;
  migrations describe past schemas.

## `pythograph graph` / `reach` / `impact`

```sh
pythograph graph  --project <root> [--include-tests] [--revision <id>] [--generated-at <timestamp>]
pythograph reach  --project <root> [--dispatch direct|bound|candidates] [--max-depth <n>] [--max-reached <n>]
                  [--roots-from <file|->] [--include-tests] [--revision <id>] [--generated-at <timestamp>]
                  [--format json|agent] [--] <id>...
pythograph impact (same options as reach)
```

Builds the project's Python call graph with the standard-library `ast`. `graph` writes pythograph's own snapshot
(`pythograph-graph` v1); `reach` writes the symbols the roots depend on (`dependencies`) and `impact` the symbols that
depend on them (`dependents`) as isthmus
[`language-traversal` v1](https://github.com/ictechgy/isthmus/blob/main/docs/LANGUAGE-TRAVERSAL.md). Ids are the same
strings as `symbol.usr` in `routes` and `schema`. The full rules are in [docs/GRAPH.md](https://github.com/ictechgy/pythograph/blob/main/docs/GRAPH.md) (Korean).
`--format agent` writes a compact text summary for coding agents instead of the JSON document: one line per symbol (at
most 20, with the omitted count) and the number of limitations. It is not an isthmus input; `json` stays the default.

- **Nodes**: modules (`<path>#<module>`), functions, methods, classes, nested definitions, and inherited members
  (`<registered class>.<member>`, for view handlers and for inherited members called on exact receivers).
- **Edges**: `call`, `new` (the project `__init__`, else the class), `callback`, `reference`, `decorator`, `attribute`
  (class-body attributes), `inherit`, and `dispatch`/`framework` (framework dispatch). Resolution follows imports
  (absolute, relative, aliases, `__init__` re-exports, `*`), module attributes, constructors, `self` and `super()`
  through the C3 MRO of project classes, annotated and return-annotated receivers, module-level instances, and
  properties.
- **Evidence tiers**: statically resolved edges are `direct`; overrides in project subclasses for `self`, `cls`, and
  annotated receivers are `candidate`. A method call on a receiver of unknown or overridable type gets `bound` edges
  (followed by `--dispatch bound`) only when every value observed flowing into the receiver is a project class
  instance: constructors, module-level instances, attributes assigned in `__init__` from constructor parameters (DI),
  function parameters whose call sites are all in the project, and factory return values. Open slots get no `bound`
  edge: public functions, classes, and module globals of a library (a project root with `setup.py`/`setup.cfg` or a
  `pyproject.toml` `[project]`/`[tool.poetry]` table), framework-invoked entry points (functions passed as values,
  decorated functions, classes with framework bases), computed `getattr`/`setattr` and module namespaces, `*args`/
  `**kwargs` spreads, wrapping decorators, monkeypatching writes whose value is unknown, `self`/`cls`, and test sources
  (a separate program). Values that leave through library code and computed-name writes to receivers of unknown type
  are not modeled (reported under `bound-assumptions:`). The default stays `direct`: bound linked no calls in the four
  dogfood apps. Module globals and class-body attributes are exact receivers only when nothing rewrites them.
- **No guessing**: calls without a known target are counted by reason (`parameter`, `untyped-receiver`,
  `dynamic-attribute`, `getattr`, `dynamic-callee`, `unresolved-import`, `framework-callback`, …) as each symbol's
  `unresolvedCalls`. A method call on an untyped receiver is proven external only when no project class, module, or
  attribute write defines that name.
- **Framework dispatch**: a table read with `ast` from the installed Django 5.2.17, DRF 3.18.1, and Flask 3.1.3
  sources links the project hooks that the `as_view()` dispatch path (`dispatch`, `initial`, permission checks,
  `__init__`) and framework implementations (`ModelViewSet.retrieve` → `get_object` → `get_queryset`,
  `ModelSerializer.save` → `create`) call. Objects the framework builds from class attributes (`serializer_class`,
  `permission_classes`) count as `framework-callback` unresolved calls. Celery tasks (`@shared_task`, `@app.task`; any
  non-project `@<x>.task` decorator counts, so other task libraries such as Huey or Prefect are included) and
  Django `@receiver` functions are called by workers and signal dispatch, so they have no graph callers and are counted
  under `framework-dispatch:`; queuing a task (`task.delay(...)`, `apply_async`, `s`, `si`) is a `callback` edge to it.
- **Snapshot size**: the `graph` snapshot is not an isthmus input, so it may be up to 256 Mi characters (about 2 bytes
  of extra memory per output character while encoding); `reach` and `impact` keep the 16 Mi isthmus input limit.
  The encoding is unchanged, so raising the cap alone changes no snapshot under 16 Mi characters.
- **Traversal documents**: a `dispatch` declaration, per-root lower-bound `evidence`, `unresolvedCalls`, one
  multi-root pass (compared with a per-root oracle on random graphs), `--max-depth`/`--max-reached` truncation, and
  `rootsTruncated`. Roots that are not graph nodes are listed without `symbol`; the document is written and the
  command exits `64`. `revision` is `--revision` or git `HEAD` when the work tree is clean (omitted, with a
  `revision-unverified:` limitation in the snapshot and the traversal documents, when a clean tree cannot be checked
  without running the repository's git configuration: a work tree with submodules, or a partial clone that lacks
  objects the check reads, and when `HEAD` may not be the analyzed source: index entries marked assume-unchanged or
  skip-worktree, analyzed Python or project configuration files that git does not track, or a `.git` that resolves to another repository, see
  [Security](#security));
  `graphRevision` is a SHA-256 of the graph content.

## Validation

The oracle harness in `experiments/oracle/` imports the synthetic fixtures in a scratch virtual environment
and compares pythograph's facts with Django's resolver traversal, DRF routers, and Flask's `url_map`
(`tests/test_fixtures.py` replays the recorded results offline):

| Target | Precision | Recall |
|---|---|---|
| `fixtures/django/drf-shop` | 69/69 | 58/59 (one intentional dynamic lookahead pattern) |
| `fixtures/flask/blog-app` | 28/28 | 27/27 |
| HackSoftware/Django-Styleguide-Example `a70ef43` (MIT, scratch clone) | 21/21 | 21/22 (the DEBUG-only `static()` route) |

Dogfooding on four public apps (Django-Styleguide-Example, babybuddy, microblog, and netbox, cloned only into a scratch
directory) measured route precision against each framework's resolver, relation-use join rates through schemagraph and
isthmus, handler-to-relation reachability, unresolved-call reasons, and runtime; the results and the fixed issues are in
[DOGFOOD.md](https://github.com/ictechgy/pythograph/blob/main/DOGFOOD.md) (Korean).

The isthmus shared conformance vectors (`conformance/`, vendored from isthmus `c76e105` and locked in
`conformance.lock`) pass 100% of the `producer` and `producer:pythograph` cases (149: `template.grammar`,
`template.normalize`, `scope.validate`, `scope.applies`, `dispatch.validate`, 14 SQL relation cases, and 57 url-compose cases for query tails,
interpolation, normalization, stripping, masking, the `rfc3986`/`httpx-base-url`/`aiohttp-base-url` joins, and wrapper
argument binding); the `dispatch.validate` checker also runs on the routes golden output.

**Client mock-server oracle.** `experiments/client_oracle/` runs the synthetic client `fixtures/client/shop-client`
in a scratch environment against a local `http.server` on 127.0.0.1 (name resolution and connects are redirected, no
external traffic) and records what requests, httpx, aiohttp, and urllib actually send. Recorded 2026-09-30: 35
scenarios, 31 matches, 4 dynamic, 0 mismatches (`tests/test_client_oracle.py` replays it offline).

**Python client × Django server trace.** `experiments/client_e2e/` joins a synthetic Python client
(`fixtures/e2e/py-client`) with the Phase 6 Django server recording through isthmus `trace` (main `3a45450`): all four
selected routes attach the Python call site (exact match) to the server handler, reach the calling screen functions,
and continue to the relation uses and tables (`tests/test_client_e2e.py`).

**Phase 6 exit criterion (Django backend × iOS/Android chain).** `experiments/e2e/` joins a synthetic Django + DRF
server (`fixtures/e2e/shop-api`), a schemagraph catalog of its Django DDL, and route-calls plus reverse traversals of
synthetic iOS (cartograph) and Android (kartograph) clients with isthmus `trace` (workspace). The expected paths of the
three questions match: (a) API → DB tables + DB dependents, (b) API → client call sites → affected client symbols, and
(c) table → API → client. The Android recording needs kartograph `4c09d91` or later (Retrofit route-call usrs and
`baseUrl` joins), which attaches the Android order and checkout calls to the chain. `tests/test_e2e_trace.py` re-checks
the recorded inputs and outputs offline (the table is in
[docs/GRAPH.md](https://github.com/ictechgy/pythograph/blob/main/docs/GRAPH.md#phase-6-종료-조건-django-백엔드--iosandroid-체인)).

Persistence naming vectors (`fixtures/persistence-naming/vectors.json`) are recorded by importing synthetic models
with the real ORMs in a scratch environment (`experiments/persistence/run_naming.py`): Django 5.2.17 `_meta` names
quoted by each backend's `connection.ops` (sqlite3, postgresql, mysql, oracle), and SQLAlchemy 2.0.54 /
Flask-SQLAlchemy 3.1.1 mappers. pythograph matches 100% (Django 136/136 model-backend pairs, SQLAlchemy 9/9 and
Flask-SQLAlchemy 10/10 classes, all tables and columns). Joining `pythograph schema` output for the two persistence
fixtures with schemagraph catalogs of the DDL the ORMs create (`experiments/persistence/run_e2e.py`) gives no isthmus
errors (41 and 20 matches).

## isthmus compatibility

isthmus-cli 0.10.0 (npm, `npm install --global isthmus-cli@0.10.0`) is the released version that accepts
`platform: "python"`: http `route-decl` facts (Django's `registration-order` and `order`, with shadowing diagnostics),
client `route-call` facts (`routes --role client`), persistence `relation-use` facts, and python `forward`/`reverse`
analyses (`language-traversal` v1) in `trace`. Earlier isthmus releases reject python route-decl and route-call
documents as input errors. `--dispatch specificity` remains for those older releases.

## Bounded source scanning

Source reads request at most 4 MiB plus one overflow byte and allocate only for the content that is there (the file's
size, or 64 KiB pieces for pipes and text input), never the whole cap up front; `--wrappers` (1 MiB cap) and
`--roots-from` (16 MiB cap, counted in UTF-8 bytes) read the same way. Directory enumeration consumes at most 200,000 entries plus one overflow
entry, with a maximum depth of 64. An oversized directory is omitted as a whole rather than selecting an arbitrary
filesystem-order subset; files from previously completed directories remain available. Unreadable directory
entries are counted in limitations for routes, schema, and graph output, and prevent closed-world `bound` proofs that
would otherwise rely on missing modules. A successful command with these limitations is still an incomplete analysis.

The walk never enters dot directories (`.git`, `.venv`, `.tox`, …) or directories named `__pycache__`, `node_modules`,
`site-packages`, `htmlcov`, `build`, `dist`, `env`, or `venv`. A `build`, `dist`, `env`, or `venv` directory that
directly contains `__init__.py` and no `pyvenv.cfg` is a project package and is scanned. One of those names that
directly holds other `.py` files, or a regular package one level down (a namespace layout such as
`shop/build/handlers/__init__.py` without `shop/build/__init__.py`), is still skipped (as build output or a virtual
environment) but counted in limitations (`scan-incomplete:` for graph, `route-coverage:` or `route-call-coverage:` for routes, `scan-truncated:` for
schema) and prevents closed-world `bound` proofs; pass a narrower `--project` to analyze it. Packages under setuptools
output directories (`build/lib/…`, `build/lib.<platform>/…`, `build/temp.*`, `build/bdist.*`, `build/scripts-*`) are
copies of sources and are not counted, and an artifact directory with many entries but no Python is not counted.

File paths become every fact's `location.path` and symbol id, so a Python file whose project-relative path is not
valid UTF-8 or contains characters the exchange format forbids (C0/C1 control characters including NEL, U+2028, or
U+2029) is not analyzed. It is counted in limitations instead (`scan-incomplete:` for graph, `route-coverage:` or
`route-call-coverage:` for routes, `unreadable-sources:` for schema) rather than producing a document that isthmus
rejects as a whole.

Directories that contain `manage.py` are module roots, because Django puts them on `sys.path`: imports resolve against
them (shallowest first), then the project root, then `src/`, and a module is named from the deepest of these roots
that contains it. At most 256 `manage.py` directories, the shallowest by depth and then path, become module roots.
Imports that only the remaining directories would resolve are treated as external, so those directories are counted in
limitations (`scan-incomplete:` for graph, `route-coverage:` or `route-call-coverage:` for routes, `scan-truncated:`
for schema) and prevent closed-world `bound` proofs; pass a narrower `--project` to analyze them. Each module root's
entries are read once, so resolving a name touches the filesystem only under roots that contain its first component.
`graph`, `reach`, and `impact` do not treat an absolute import as external when a package or module of that name sits
under the importing module's implicit root (the parent of its outermost package, or its own directory for a plain
script), such as `from app.models import load` in `backend/app/api.py` without a `manage.py`: the call is counted as
`unresolved-import` so the traversal reports that it may be incomplete.

Modules whose syntax tree nests deeper than 128 levels for `graph`, `reach`, and `impact`, or 256 levels for `routes`
and `schema` (whose analysis recurses less), for example very long operator, attribute, call, or subscript chains, or
long `elif` ladders, are not analyzed, so that one generated or crafted file cannot exhaust Python's recursion limit and
abort the whole command. They are reported like files that fail to parse — `unparsed-files:` in graph output,
`route-coverage:` for routes, `unreadable-sources:` for schema — with the reason "source nesting too deep to parse".
Public packages rarely nest beyond 100 levels. Python 3.10's parser crashes the process on extremely long chains instead
of raising an error, so on 3.10 a file with a logical line of more than 50,000 chain tokens (binary operators, `.`, `(`,
`[`) is reported the same way without being parsed, even when the line is a flat list. Chains inside f-string
replacement fields count toward their line (every chain character of the f-string is counted). String annotations
(forward references such as `"Mapped[str]"` or `"Client | None"`) are parsed under the same limits; one that cannot be
parsed (including one with a NUL character) or that nests too deeply is treated as an unknown annotation. Up to Python
3.13 the parser limits nesting by count only, so a source within those limits can still overflow a small C stack (the
Windows main thread has 2 MB): long chains on 3.10, nested f-strings on 3.10 and 3.11 (each replacement field gets a
parser of its own, so their brackets and unary operators stack up), long chains on 3.11 when the caller raised the
recursion limit, and deeply nested unary operators on 3.12 and 3.13. The CLI therefore computes each command on one
thread whose stack covers every accepted source (65 MiB on 3.10, 24 MiB on 3.11, 8 MiB on 3.12 and 3.13; on Windows that
stack is committed), and writes the output and errors on the main thread. Python 3.14's parser checks its stack itself,
so 3.14 uses no thread; there, on a very small caller stack (256 KiB or less), a source with a syntax error can be
reported as nested too deeply instead (the parsed/unparsed split is the same, as in 0.3.1). Exit codes are as before.
Ctrl+C during the computation asks that thread to stop. The thread checks the request before it parses each file, lists
each directory, analyses each definition or module, writes each node and captures or copies each file for
change-impact, and in every 0.1-second slice while it waits
for git or reads `--roots-from`; it then unwinds, so its cleanup runs (for example change-impact's temporary copies),
and the command exits with KeyboardInterrupt. In an interpreter that forbids daemon threads (isolated subinterpreters on
3.12 and later), `--roots-from` is read in place as in 0.3.1, so a read that blocks there does not see Ctrl+C. Nothing
interrupts a C call that holds the GIL: parsing one large file
(about 12 seconds for 4 MiB on the measured host, longer on slower machines) or a cyclic garbage collection of a large
heap (up to about 12 seconds on the standard-library corpus with 3.13) delays even the handling of Ctrl+C until it
returns, as in 0.3.1. After that the main thread waits at most 20 seconds for the next check, which matters only for a
blocking call that releases the GIL; a second Ctrl+C stops waiting at once. On a large project the interpreter's final
garbage collection then still has to walk what the analysis left behind: 8 to 10 seconds late in the standard-library
corpus with 3.13 (17 to 21 seconds with 0.3.1). A second Ctrl+C, or SIGTERM (pythograph
installs no handler), can leave change-impact's `pythograph-change-*` copies in the temporary directory, as in 0.3.1.
Ctrl+C while writing interrupts the write as before. If the computation thread dies without reporting (for example a
MemoryError while it finishes under a tight `ulimit -v`), the main thread notices and exits 2. Compile warnings about
analysed sources are not emitted (Python 3.12's SyntaxWarning for an invalid escape sequence printed the offending
source line, secrets included): the parser always gets the file name `<pythograph-source>`, and one filter installed
when pythograph is imported ignores warnings attributed to that name only. A warnings filter the host adds later takes
precedence, and `warnings.resetwarnings()` removes it. If pythograph is first imported inside `warnings.catch_warnings()`
(pytest runs collection and each test inside one), the filter ends with that block; such a warning is then printed
under `<pythograph-source>` without the source line. When pythograph is used as a library from another thread, every
source longer than 128 characters up to 3.13, every long chain on 3.10, and every source that may contain an f-string on
3.10 and 3.11 is parsed on a thread with a larger stack that is joined at once, and a tree over the limits is discarded
on that thread; up to 3.13 the results are the same. That thread is a daemon thread unless the interpreter forbids
daemon threads (isolated subinterpreters on 3.12 and later): a Ctrl+C that lands inside the standard library's
`Thread.start` can leave the new thread stuck before it takes the work, and as a daemon it cannot block interpreter
exit. A finished parse thread also removes itself from the standard library's set of dangling threads, so that no
weakref callback runs on the caller when it releases the thread object: Python discards exceptions raised in such
callbacks, and a Ctrl+C that arrived during one was lost while the analysis went on (2 of 150 runs of a
`parse_annotation` loop on 3.12 before this change, 0 of 150 now on 3.10 and 3.12, as with 0.3.1). If that thread cannot
be started (threadless builds, isolated subinterpreters on 3.10 and 3.11, resource exhaustion such as a tight
`ulimit -v`), a source is still parsed on the calling thread as in 0.3.1, without waiting, unless it has a logical line with
more than 2,000 chain tokens (3.10), a replacement field whose expression holds another f-string literal, including a
field inside a format spec (3.10 and 3.11; also a source the tokenizer cannot split, and the rest of an f-string from a
field the parser rejects), a logical line whose `ast2obj` estimate exceeds 8 MiB (3.11 at a recursion limit of 10,923 or
more: from 2,769 chain tokens on that line when the source may contain an f-string, 26,769 otherwise), or more than 128
characters while the caller is not the main thread; those are reported with the reason "could not start a parser thread
with a large enough stack" (an annotation becomes unknown). Logical lines end at `\n`, `\r\n` and a lone `\r`, as in the
parser. These rules assume an 8 MiB main thread: on the Windows main thread (2,000,000 B) or under a lowered
`ulimit -s`, a source within them can still crash the process, as in 0.3.1 (for example a 25,000-term chain on 3.11 with a
recursion limit of 10,000). On 3.11, a source whose estimated stack, including the 16 MiB f-string allowance, exceeds
255 MiB (a logical line with about a million chain tokens under a huge recursion limit; grouping and display brackets
count, so a flat literal with a million parentheses on one line is included) is reported as nested too deeply without
parsing, like 3.10's chain limit. The stack size setting is process-wide; pythograph serializes its own stack-size
changes, but a thread the host program starts at the same moment may get the larger stack. Under a tight `RLIMIT_AS`,
the CLI thread's stack and, with glibc, its
malloc arena make the command run out of memory (exit 2) earlier than 0.3.1. The stack guarantee covers parsing only:
on 3.10 the analysis itself recurses through about 870 Python frames at depth 128 (about 560 KiB on Linux; about
800 KiB with the worst string annotation under the earlier 256-character threshold, less now), so give a library
thread at least 1 MiB.

Graph snapshots expose `statistics.sourceAnalysis`: separate file denominators, parse outcomes and reasons for graph
symbols, tests excluded from symbols but read as supplemental context, and all parse attempts. `unparsed-files:` and
`supplemental-test-files:` cover disjoint scopes; `source-budget:` is a run-wide total that can overlap both. Unrequested
tests are counted as not attempted. Actual parser syntax rejections also report the running Python and a bounded, static
reading of `[project].requires-python`. A newer declared minimum remains an environment blocker; parser rejection alone
cannot distinguish invalid syntax from syntax newer than the running Python. See [graph diagnostics](https://github.com/ictechgy/pythograph/blob/main/docs/GRAPH.md).

One run parses at most 64 MiB of Python source in total, counting only the modules it parses successfully. A module
that would push the total past this budget is not parsed and is reported like a file that fails to parse
(`source-budget:` in graph output, `route-coverage:` or `route-call-coverage:` for routes, `unreadable-sources:` for
schema) with the reason "the run's total parsed source would exceed its 64 MiB budget; pass a narrower --project";
the command still succeeds with the other modules. Each command parses in a fixed order (path order, with modules
reached through imports parsed when first needed), so the same input skips the same modules on every run. Parsed syntax
trees stay in memory until the command ends, because name resolution can return to any module: ordinary code peaks
at about 30–55 bytes of memory per source byte (`graph` on sympy, 26 MB of source in 1,532 files, takes about 1 GB),
so a run at the budget needs about 2–4 GB. A module whose syntax tree has more than 1,000,000 nodes (counting context
and operator leaves) is not kept either: it is reported the same way with the reason "syntax tree larger than
1,000,000 nodes". Among the large files measured in installed packages (sympy, torch, NumPy, SciPy, faker, and
others) and the standard library, the largest real module has about 200,000 nodes, while a 4 MiB module of `x = 1`
lines has about 2.8 million and kept about 0.9 GB. So one module keeps at most about 0.45 GB, and parsing one module
peaks at about 2–3 GB, bounded by the 4 MiB file limit. Literal-heavy modules below the node limit (large list
literals, generated tables, thousands of `x = 1` lines) still keep about 220–350 bytes per source byte, so a crafted
repository that spreads such data over many modules can still use 15–25 GB within the budget; pythograph does not
bound that case yet. Analyze untrusted repositories under an operating-system memory limit (a cgroup or container
memory limit, or `ulimit -v` on Linux).

Constant evaluation follows f-strings, `+`, list literals, and module constants for route strings, settings, SQL text,
and client URLs. A short chain that references the same constant many times (`B = f"{A}{A}…"`, `C = f"{B}{B}…"`)
would otherwise grow exponentially, so repeated references are expanded once, values built this way are capped at
64 KiB (characters for strings; elements plus their characters for lists), and client URL expressions at 4,096 parts.
A larger value is treated as unknown: a dynamic route or route-call fact, an unread setting, or for SQL text a
`skipped-sql-literals:` limitation. A single string literal is limited only by the 4 MiB file limit. Route strings
longer than 8 KiB (4 times the 2,048-character template limit; Flask rules after merging slashes, Django `path()` and
`re_path()` strings joined with their include prefixes), and shorter ones whose literal characters alone (outside Flask
converters, outside Django `path()` converters, outside `re_path` groups) exceed the template limit, are not converted
and become dynamic facts like any over-long template.

Route strings, settings, SQL text, and schema names follow only provable module constants, by the same binding rule as
the call graph's stable globals and `routes --role client`: a name bound more than once at module level (`+=`, a second
assignment, a loop variable, an import), bound inside an `if`/`try`/`for`/`while`/`with`/`match` block, declared
`global` in a function, or defined in a module that calls `globals()` (or module-level `vars()`/`locals()`) is unknown
even when it also has an unconditional assignment. They also treat a name changed in place anywhere in its module
(`NAME.append(...)`, `NAME[k] = ...`) as unknown and check every module on an import, star-import, or module-alias
chain, so a settings module that changes a star-imported setting (`from .base import *` followed by
`INSTALLED_APPS += [...]`) makes that setting unknown.

Class hierarchies (view classes for routes and graph, SQLAlchemy mappings for schema) are followed at most 32 levels
deep, and each class is analyzed once per depth, so a diamond-shaped hierarchy costs time proportional to its classes
rather than to its exponentially many paths. A static inheritance cycle, which Python itself cannot build, makes the
result depend on the path taken; when one view class would need more than 1,024 such re-linearizations, its remaining
bases are treated as unknown. Flask blueprint registrations that close a cycle (Flask fails to register them) are not
followed and count as `route-coverage:`. Registering the same blueprints along many paths is expanded per path as
Flask does, up to 200,000 nested registrations (`route-coverage:` beyond that); the expansion stops early once more
than 100,000 route-decl facts make the document impossible, ending with the usual fact-limit error (exit code 2).

Flask-SQLAlchemy 2's automatic table name rule (`([A-Z]+)(?=[a-z0-9])`, kept exactly as Flask-SQLAlchemy writes it)
backtracks over a long run of capitals in time quadratic in the class name's length, so it is not applied to class
names longer than 1,000 characters. When major version 2 is a candidate (declared, or the version is not limited to one
major), such a class's automatic table name becomes a `dynamic` fact with a `flask-sqlalchemy-naming-unverified:`
limitation; set `__tablename__` to name it. The linear Flask-SQLAlchemy 3 rule applies at any length.

Every project-relative path component is checked for symbolic links, including module/package resolution and dependency
manifests. Links to locations inside the project are rejected too; the skipped-link count counts each encountered path
once. The directory walk counts only links whose name could hide sources it would otherwise read, judged from the
name alone without touching the target: links named `*.py` (including broken ones) and extensionless links with a
name the walk would enter. Links such as `CLAUDE.md -> AGENTS.md`, `README.md`, or `.venv` therefore do not become
limitations, and the count never depends on what exists on the analyzing machine. A directory link with an extension
(`conf.d`) is not counted and an extensionless file link (`LICENSE`) is. Links met during module resolution or
manifest reads always count.
On systems supporting descriptor-relative `O_NOFOLLOW`, directory scans and source reads open each component
without following links, and verify the opened file before reading. Other systems recheck components and file identity
before reading, but those checks are not atomic. Analyze a stable project tree; this is not a filesystem snapshot or a
sandbox against concurrent changes to the filesystem. The analyzed Python code is never imported or executed.

## Security

pythograph starts one external program: `git`, at the project root. `graph`, `reach`, and `impact` run it to read the
`revision` when `--revision` is not given and the project root has `.git` (`git config`, `git ls-files`, `git status`,
and `git rev-parse`). `change-impact` runs it to capture the compared sources: `git rev-parse` on the `--base` and
`--head` you give (with `--end-of-options`), `git rev-parse --show-toplevel` to check that `--project` is the
repository root, `git ls-tree` and one `git cat-file --batch` for a commit, and
`git ls-files --cached --others --exclude-standard` and `git rev-parse --show-object-format` for the working tree,
each preceded by the same `git config` listing. It runs the first `git` in an absolute `PATH` entry and skips one that
lives inside the project or directly in the current directory. A `.git` directory that arrives with an archive or a
copy can define commands that git runs while it reads the work tree (see "SECURITY" in git(1)). pythograph closes the
ways it knows these git calls can reach such commands:

- Right before each call, pythograph lists the filter drivers and promisor settings git sees
  (`git config -z --includes --get-regexp` for `filter.<driver>.clean`, `smudge`, and `process`,
  `extensions.partialClone`, and `remote.<name>.promisor` and `partialCloneFilter`, which covers the repository, its
  includes, your own configuration, and the system configuration) and overrides each driver with empty `clean`,
  `smudge`, and `process` commands and `required=false`, so git runs none of them. This holds for drivers named in
  `.gitattributes` and in `.git/info/attributes`.
- It never lets git fetch missing objects. A partial clone (a repository with a promisor remote) fetches objects it
  lacks on demand, and that fetch follows the remote's configuration (`remote.<name>.uploadpack`, `core.sshCommand`,
  and so on). Every call sets `GIT_NO_LAZY_FETCH=1`, and when the listing shows a promisor setting, every call except
  the listing itself also passes `--no-lazy-fetch`. Both need git 2.45 or later: an older git ignores the variable
  but rejects the option before it starts, so it reads no partial clone.
- It turns off `core.fsmonitor`, the untracked cache, `log.showSignature`, and optional locks
  (`GIT_OPTIONAL_LOCKS=0`, so the index is never rewritten). pythograph runs no `git diff` or `git log`.
- It never starts git inside a submodule: `git status` runs with `--ignore-submodules=all`, and does not run at all
  when the index has a submodule.
- It never lets git start a transport or follow replacement objects: every call sets `GIT_ALLOW_PROTOCOL=""`,
  `-c protocol.allow=never`, and `GIT_NO_REPLACE_OBJECTS=1` (a `refs/replace/` entry cannot swap the content git
  reports for a commit or a file).
- It reads at most 64 MiB of output from one git command while reading `revision`, and stops git past that.
- When these settings cannot be listed, or a driver name contains `=`, a control character, or bytes that are not
  UTF-8 (git's `-c` splits at the first `=`, so such a driver cannot be overridden), no other git command runs.

What this changes:

- A file that a filter normalizes (git-lfs and the like) is compared as raw content. When git's stat cache is stale
  for it (a copied or extracted tree, a touched file), the work tree counts as changed and no `revision` is recorded,
  rather than claiming a clean `HEAD` that could not be verified. In a checkout you trust, run `git status` first to
  refresh git's stat cache.
- A work tree with submodules gets no automatic `revision`: pythograph also analyzes the sources inside them, and git
  cannot tell whether they are clean without following each submodule's own configuration. A driver name that cannot
  be overridden stops git altogether. Both cases add a `revision-unverified:` limitation to the `graph` snapshot and
  to the `reach` and `impact` documents.
- A partial clone is read only from the objects it already has. When git needs a missing object to check the work
  tree, or is older than 2.45, no `revision` is recorded and the same `revision-unverified:` limitation says why. A
  partial clone that has every object the check reads keeps its `revision` with git 2.45 or later.
- No automatic `revision` is recorded, and a `revision-unverified:` limitation says why, when `HEAD` may not be the
  analyzed source: git resolved a repository whose root is not the project directory (an empty or broken `.git`
  makes git climb to a parent repository), an index entry is marked assume-unchanged or skip-worktree (`git status`
  does not report changes to those files, so a sparse checkout gets no automatic `revision`), an analyzed Python
  file or project configuration file (`pyproject.toml`, `setup.cfg`, `setup.py`, in any letter case) is not tracked
  (for example a file hidden by `.gitignore`), an untracked `pyvenv.cfg` keeps tracked Python files out of the
  analysis (an ignored `build/pyvenv.cfg` next to a committed `build/__init__.py`; the marker is compared in its
  on-disk spelling, so a tracked `build/PYVENV.CFG` on a case-insensitive file system keeps HEAD), or a git command
  wrote more than 64 MiB. `change-impact` rejects a `--project` that is not the repository root.
- The rest of the git configuration still decides what git reports (for example `core.worktree`), and pythograph
  trusts every setting outside the paths above, so an automatic `revision` is only as trustworthy as the `.git`
  directory. For a tree whose `.git` you do not trust, pass `--revision <id>`: git then does not run at all.

## Development

```sh
uv sync
uv run ruff check src tests scripts && uv run ruff format --check src tests scripts
uv run mypy
uv run pytest --cov          # line and branch coverage gate: 90%
uv run python scripts/verify_cli_contract.py
```

The framework hook table is regenerated from a scratch virtual environment with Django 5.2.17, DRF 3.18.1, and
Flask 3.1.3 installed: `python experiments/graph/dump_framework_hooks.py --site-packages <path>` (`--check` compares
only).

## Analyze an actual change

Run `pythograph change-impact --project . --base HEAD~1 --head HEAD`, or omit `--head` for working-tree
edits. Before/after source captures retain deleted callers and separate propagation paths, with content
digests, file seed reasons, connected review/test candidates, unmapped files and limits. Results are always
incomplete; they do not predict failures or authorize skipping tests. Existing `impact <id>` is unchanged.
Nested traversals preserve the original project's canonical identity. Test candidates use the same filename
policy as ordinary graphs; capture omissions keep source uncertainty open, and working reads and Git output
are checked while reading. These boundaries and explicit omissions are documented below.
Captures use Git-selected inputs; `bound` assumes those selected sources form the whole program. Ignored
runtime writers may therefore change ordinary graph results. Materialization rejects paths that alias on
the destination filesystem instead of merging their identities.
See [change analysis](https://github.com/ictechgy/pythograph/blob/main/docs/CHANGE-IMPACT.md) for the capture budget and remaining framework gaps.

## License

MIT
