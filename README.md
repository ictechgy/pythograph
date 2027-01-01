# pythograph

Trace Python calls, HTTP routes and database table usage without running your app.

[![PyPI](https://img.shields.io/pypi/v/pythograph)](https://pypi.org/project/pythograph/)
[![Python versions](https://img.shields.io/pypi/pyversions/pythograph)](https://pypi.org/project/pythograph/)
[![CI](https://github.com/ictechgy/pythograph/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ictechgy/pythograph/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/pypi/l/pythograph)](https://github.com/ictechgy/pythograph/blob/main/LICENSE)
[한국어](https://github.com/ictechgy/pythograph/blob/main/README.ko.md)

## Quick start

**30 seconds in Bash** · Python 3.10+ · For pipx, replace the first line with `pipx install pythograph`.

```bash
uv tool install pythograph
demo=$(mktemp -d)
printf '%s\n' 'def price(): return 10' 'def total(): return price() * 2' > "$demo/shop.py"
pythograph impact --project "$demo" --format agent 'shop.py#price'
```

This line shows that `total` calls `price` directly. `d1` means one step from `price`.

```text
  d1 shop.py:2 total [direct] | def total(): return price() * 2
```

| Tool | Best for | What to keep in mind |
|---|---|---|
| `grep` | Find a name or URL, even in comments | Matches text, so aliases can hide uses. |
| LSP | Jump to definitions and references in your editor | Call hierarchy and framework support vary by language server. |
| pythograph | Trace dependencies and list routes and table uses | Runtime behavior can differ. Check `limitations`. |

**Working across languages?** Start with [isthmus](https://github.com/ictechgy/isthmus). It connects client calls to Python handlers and SQL tables.
pythograph is its Python engine for Django, Django REST framework (DRF), Flask and SQLAlchemy. It detects FastAPI imports but does **not** extract FastAPI routes.

<details>
<summary>Try a Flask route without installing Flask</summary>

Run this in an empty directory. The JSON contains one `route-decl` for `GET /items` in `app.py`.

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

## Choose a command

Run these from the project root. Replace `.` with the path to a different project if needed.
The linked guides are in Korean.

| Question | Command | Result |
|---|---|---|
| Which endpoints does this service declare? | `pythograph routes --role server --project .` | [Django URLconf, DRF routers and views, Flask/Werkzeug](https://github.com/ictechgy/pythograph/blob/main/docs/HTTP-ROUTES.md) → `route-decl` |
| Where does it send requests? | `pythograph routes --role client --project .` | [requests, httpx, aiohttp, urllib and declared wrappers](https://github.com/ictechgy/pythograph/blob/main/docs/HTTP-CLIENTS.md) → `route-call` |
| Which tables and columns does it use? | `pythograph schema --project .` | [Django ORM, SQLAlchemy 2.x, Flask-SQLAlchemy 3 and SQL text](https://github.com/ictechgy/pythograph/blob/main/docs/PERSISTENCE.md) → `relation-use` |
| Which symbols can I trace? | `pythograph graph --project .` | [Call graph](https://github.com/ictechgy/pythograph/blob/main/docs/GRAPH.md) with symbol IDs, edges and unresolved calls |
| What depends on this change? | `pythograph change-impact --project . --base HEAD~1 --head HEAD` | [Separate before and after reports](https://github.com/ictechgy/pythograph/blob/main/docs/CHANGE-IMPACT.md), including deleted callers and candidate tests |

For uncommitted changes, run `pythograph change-impact --project . --base HEAD` at the Git root.
This includes tracked and non-ignored untracked files. Use the results to plan review and testing. They cannot establish that a test is safe to skip.

### Follow a symbol in either direction

Use a graph node ID or copy `symbol.usr` from a route or schema fact. The ID combines a project-relative path and a dotted name, for example `catalog/views.py#ItemView.get`.
Try both directions on the quick start file in the same shell.

```bash
pythograph reach  --project "$demo" 'shop.py#total'
pythograph impact --project "$demo" 'shop.py#price'
```

- `reach` follows dependencies from `total` to `price`. `impact` follows dependents from `price` back to `total`.
- Only `reach` and `impact` accept `--format agent`. The summary shows up to 20 symbols, one per line, with source previews when available. It flags omitted symbols, truncation, missing roots and limitations.
- Use the default `--format json` for the full traversal and its evidence. Check `unresolvedCalls` and truncation before drawing conclusions from an empty result.

<details>
<summary>How to narrow or expand a search</summary>

- The default `--dispatch direct` follows statically resolved edges. Use `--dispatch bound` to include calls where analysis can narrow the receiver to known project instances. `--dispatch candidates` also includes possible subclass overrides.
- Pass several IDs or use `--roots-from` to read a JSON array of IDs or a bridge-facts document from a UTF-8 file or stdin (`-`). Limit traversal with `--max-depth` and `--max-reached`. Use `--include-tests` to include test symbols.
- Server routes default to `--framework auto`. If Django and Flask are both detected, select `--framework django` or `--framework flask`. Use `--settings` to name a Django settings module and `--wrappers` on the client side to describe HTTP helpers.

### Decisions

Django uses `registration-order` and Flask uses `specificity`. A shadowed Django route is still a declaration.
Forcing `--dispatch specificity` on Django drops ordering information. Conditional registrations appear in `limitations`.
A `dynamic` fact marks an uncertain value, and `pathAnchor: "base"` means the path may need a prefix.

</details>

## isthmus compatibility

Use [bridge-facts v1](https://github.com/ictechgy/isthmus/blob/main/docs/GRAPH-EXCHANGE.md) JSON from `routes` and `schema` and
[language-traversal v1](https://github.com/ictechgy/isthmus/blob/main/docs/LANGUAGE-TRAVERSAL.md) JSON from `reach` and `impact` with isthmus.
`isthmus-cli` 0.10.0 was the first npm release to accept these Python documents. Keep the `graph` snapshot and agent text for local inspection.
See the [client → Django → SQL example](https://github.com/ictechgy/pythograph/blob/main/docs/GRAPH.md#phase-6-종료-조건-django-백엔드--iosandroid-체인).

## Requirements and installation

Use Python 3.10 or later on Linux, macOS or Windows. Pick a version that understands your project’s syntax.
Check the installed version with `pythograph --version`. To pin a GitHub release, run
`uv tool install git+https://github.com/ictechgy/pythograph@v0.5.0`.

<details>
<summary>Output, paths and exit codes</summary>

- Output uses UTF-8 and LF. For redirection on Windows, use PowerShell 7.4+ or `cmd /c` to preserve the bytes.
- `project` is the resolved root with `/` separators, including Windows drive or UNC paths. Spell it identically across documents you join. Locations use relative paths and one-based lines and UTF-8 byte columns.
- Exit `0` means the command succeeded, even with zero facts. `2` indicates an input, processing or output error. `64` indicates incorrect usage, including a missing traversal root, which is also reported in the output. `1` is reserved.
- Fact documents allow up to 100,000 facts. The exchange limit is 16 Mi UTF-16 code units per document. A local `graph` snapshot can reach 256 Mi units.

</details>

## Bounded source scanning

If results look sparse, check `statistics.sourceAnalysis` in `graph` and narrow `--project`.
The scanner reads up to 4 MiB per source file, keeps at most 1,000,000 AST nodes per module and counts up to 64 MiB of successfully parsed Python per run.

<details>
<summary>Skipped files, parser limits and memory</summary>

- The walk covers up to 200,000 entries and 64 levels. It skips symlinks, dot directories, `__pycache__`, `node_modules`, `site-packages` and `htmlcov`. It also skips `build`, `dist`, `env` and `venv` unless they contain `__init__.py` and lack `pyvenv.cfg`.
- At most 256 directories containing `manage.py` become import roots. AST nesting is capped at 128 levels for graph analysis and 256 for routes and schema. On Python 3.10, pythograph also limits long expression chains to 50,000 chain tokens per logical line.
- The CLI uses a dedicated stack on Python 3.10 (65 MiB), 3.11 (24 MiB) and 3.12–3.13 (8 MiB). Without a parser thread, some inputs are skipped. Small thread stacks can still overflow in library use. See the [parser notes](https://github.com/ictechgy/pythograph/blob/main/CHANGELOG.md) for changes since 0.3.1.
- The source budget does not cap memory. Literal-heavy inputs can consume 15–25 GB. Use an OS memory limit for untrusted projects and analyze a stable tree.

</details>

## Security

pythograph uses the standard library's `ast`, has no runtime dependencies and uses no network or telemetry.
It never imports or runs the analyzed project. Agent previews can include source text. Check them before sharing.

<details>
<summary>When Git runs and what it can verify</summary>

`graph`, `reach` and `impact` use Git at the project root to identify a clean revision. Pass `--revision <id>` to skip Git for these commands when you distrust the checkout.
`change-impact` needs Git to capture both sides of a change. Use a trusted repository for it.

pythograph disables Git filters, lazy fetching, transports, replacement objects and filesystem monitoring. It avoids running Git inside submodules.
Partial clones require Git 2.45+ and locally available objects. Submodules, sparse checkouts and missing objects can prevent verification. Check for `revision-unverified:`.
Other Git configuration can still affect results. File checks do not protect against concurrent filesystem changes.

</details>

<img src="https://raw.githubusercontent.com/ictechgy/pythograph/main/icon.png" alt="pythograph's blue tit mascot" width="112" height="112" align="right">

## Development

See [Contributing](https://github.com/ictechgy/pythograph/blob/main/CONTRIBUTING.md) for local checks, [DOGFOOD.md](https://github.com/ictechgy/pythograph/blob/main/DOGFOOD.md) for measurements on public projects,
[CHANGELOG.md](https://github.com/ictechgy/pythograph/blob/main/CHANGELOG.md) for release history and [RELEASING.md](https://github.com/ictechgy/pythograph/blob/main/RELEASING.md) for the release process.

<details>
<summary>Reference versions used to check framework rules</summary>

Route rules were checked against Django 5.2.17, DRF 3.18.1, Flask 3.1.3 and Werkzeug 3.1.9.
The persistence fixtures also cover SQLAlchemy 2.0.54 and Flask-SQLAlchemy 3.1.1. The client tests replay requests recorded on `127.0.0.1`.

</details>

## License

[MIT](https://github.com/ictechgy/pythograph/blob/main/LICENSE)
