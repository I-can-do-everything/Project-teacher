# 04. Tech stack and working rules

What you will learn:

- What every tool in `pyproject.toml` does, why it was chosen for this project, what else was considered and what it costs
- Which tools the build plan names that are not installed yet, and which task brings each one in
- Why `make check` is the only gate before a push and why there is no hosted CI
- How the architecture contracts in `.importlinter` and `tests/invariants/test_arch.py` keep the roles apart
- What a strict expected-fail placeholder is and why "never weaken a test" depends on it
- How decisions are recorded as ADRs, how the gates A to D are defined and who signs them
- How the task log in `docs/PROGRESS.md`, the dated API notes in `docs/API_NOTES.md` and the commit rules keep the history honest
- How to install, check and run the project on your own machine

Before this, read: [chapter 01](01-the-big-picture.md) (the roles, the packages and the eight invariants, which the contracts here protect).

---

## 1. Python 3.12, pinned to one minor version (CON-051)

**The idea.** A programming language changes between releases. Code that runs on one version can fail on the next, and a library built for one version may not have a build for another. Pinning the version means writing down "this project runs on exactly this release" so every machine agrees.

**Why it matters here.** The system will run on the owner's Mac during development and on a server later. A backtest and a live run must give the same orders (INV-5, see [chapter 01](01-the-big-picture.md)). A different Python on the server is one more way for the two paths to drift.

**How this project does it.** `pyproject.toml`:

```toml
requires-python = ">=3.12,<3.13"
```

The upper bound matters as much as the lower one. It says 3.12 and nothing newer, so an upgrade of Python is a deliberate change to this line, not an accident of whatever a machine has installed. `uv.lock` repeats this as `requires-python = "==3.12.*"`. Python 3.12.3 is what runs in the environment used for this chapter.

Why 3.12 and not 3.13: the build plan fixes 3.12, and the numeric libraries (`pyarrow`, `duckdb`, `pandas`) had mature wheels for it when the project started. Cost: none in money; the project will need a deliberate upgrade step one day.

**What goes wrong without it.** Without the pin, a server with a newer Python could install a different `pyarrow` build, and a Parquet file written on the Mac might read back with different types. The pin removes a whole class of "it works on my machine".

## 2. uv and the committed lockfile (CON-052)

### 2.1 The idea

A package manager fetches the libraries a project needs. A lockfile is the exact list of versions (and file hashes) that were resolved on one day, so another install months later gets the same libraries, not the newest ones. `uv` is a fast Python package and project manager that does both.

### 2.2 Why it matters here

The build plan asks for "reproducible installs". A research result that depends on a library version nobody recorded cannot be reproduced, and a trading system that silently upgrades `pandas` on a Tuesday is a risk. The lockfile is 885 lines of exact versions and SHA-256 hashes, committed so a fresh clone installs the same thing.

### 2.3 How this project does it

`uv.lock` is committed. `make install` runs `uv sync --all-groups`, which creates `.venv/` (gitignored) and installs the main dependencies plus the `dev` group below. Every command runs through `uv run ...` so it uses that environment and never the system Python.

`pyproject.toml` lists seven runtime `dependencies` (section 4) and a `dev` dependency group (pytest, pytest-cov, hypothesis, ruff, mypy, import-linter, pre-commit and three stub packages). The `>=` floors there say what the code needs; the exact versions live in `uv.lock`. The `dev` group holds everything a developer needs that the running system does not, so a server install can leave it out.

What else was considered: `pip` with a `requirements.txt` (no real lockfile, slow resolution), `poetry` (works, slower, its own file format), `conda` (heavy, aimed at non-Python binaries this project does not need). Cost: `uv` is a young tool from one company; the lockfile format could change. Lock-in is low because `pyproject.toml` is standard and any tool can read it.

### 2.4 What goes wrong without it

A library update changes a default (for example how `pandas` treats a missing value) and a backtest that passed Gate B last month gives different numbers today, with nothing in git to explain it.

## 3. hatchling, the src layout and the `ht` command (CON-053)

**The idea.** A build backend turns a folder of Python files into an installable package. `hatchling` is a small, standard one that needs almost no configuration.

**Why it matters here.** The code lives in `src/ht/` rather than at the repository root. That is called the src layout. It forces tests to import the installed package, never a file that happens to be in the current folder, so a test cannot pass locally and fail on the server because of an import path.

**How this project does it.** `pyproject.toml`:

```toml
[project.scripts]
ht = "ht.cli:main"
...
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/ht"]
```

`[project.scripts]` makes a console command `ht` that calls `main` in `src/ht/cli.py`. After `make install`, `uv run ht doctor` works. The command set itself is in [chapter 03](03-configuration-clock-and-the-live-guard.md).

Alternatives: `setuptools` (works, more configuration), `flit` (fine, less common). Cost: none worth naming.

## 4. The runtime libraries (CON-054)

These are the eight libraries the running system imports. Each entry: what it does, why it is here, what else was weighed, what it costs. Where to see each one used: `src/ht/core/config.py` (pydantic, PyYAML), `src/ht/store/writer.py` (pyarrow, Parquet), `src/ht/store/asof.py` (DuckDB), `src/ht/core/calendar.py` (exchange_calendars, pandas), `src/ht/core/sshsig.py` (cryptography), `src/ht/broker/alpaca.py` (alpaca-py, the newest, added in commit e78276a).

| Library | What it does | Why here | Also considered | Cost |
| --- | --- | --- | --- | --- |
| `pydantic` | Validates data against typed Python classes and raises a clear error on a bad value | Every config file is loaded into a model, so a typo in `config/base.yaml` fails at start-up, not at 09:35 on a trading day. The build plan names it for schema validation | `dataclasses` with hand checks (no validation), `attrs` (no validation built in), `marshmallow` (slower, older style) | Fast; a strict dependency on its version 2 API |
| `PyYAML` | Reads YAML files into Python dictionaries | The plan keeps all behaviour in versioned YAML under `config/` | TOML (no comments inside lists are harder to read for long risk tables), JSON (no comments at all) | `yaml.safe_load` only; the unsafe loader can run code and is never used |
| `DuckDB` | An in-process SQL engine that queries Parquet files directly | The as-of read (one SQL window function) runs over partitioned Parquet with no server to run. The plan: "free, fast, point-in-time friendly" | SQLite (weak on columnar analytics), PostgreSQL (a server to run and back up; the plan moves to it only if concurrent writers become a problem) | One writer at a time; no stubs, so `mypy` ignores its types |
| `pyarrow` and Parquet | Columnar in-memory tables and the Parquet file format | The store appends Parquet files; Arrow tables are what `asof` returns. Parquet is compressed, typed and readable by every tool | CSV (no types, slow), pickle (Python only, unsafe), HDF5 (less common now) | A large wheel; schema evolution needs care |
| `pandas` | Tabular data frames | The calendar library returns `pandas` timestamps, and features later will be frames. Used lightly so far | `polars` (faster; the plan did not choose it, and `exchange_calendars` needs pandas anyway) | Heavy; the warning filters in `pyproject.toml` silence one known deprecation |
| `exchange_calendars` | Trading sessions, holidays and half-days for XNYS | "Next open after" and the daily decision window need the exchange calendar, not the wall clock ([chapter 03](03-configuration-clock-and-the-live-guard.md)) | `pandas_market_calendars` (similar; the plan picked this one) | Is cross-checked against the broker's calendar since commit e78276a ([chapter 06](06-the-broker-and-the-service-checks.md), section 13); no type stubs |
| `cryptography` | Signature and key primitives | `src/ht/core/sshsig.py` verifies the owner's Ed25519 SSH signature on `LIVE_APPROVED` (ADR-0002) | `pynacl` (fine, narrower), shelling out to `ssh-keygen -Y verify` (depends on the host) | A compiled dependency with regular security releases to track |
| `alpaca-py` | The broker's official SDK: ready-made clients for its trading and market-data web services | The build plan names the official SDK. `src/ht/broker/alpaca.py` uses two of its clients for the read-only calls of P0-09 and receives them from outside, so tests use fakes ([chapter 06](06-the-broker-and-the-service-checks.md), section 8). `uv.lock` pins version 0.45.0 | Calling the web API directly with no SDK (one dependency fewer; ADR-0004 kept the SDK because the order and streaming code of P4-01 benefits from it) | It brings its own dependencies into the lockfile; account activities have no SDK method and go through its raw `get`; `mypy` is told to ignore its types |

`argparse`, the standard library's command-line parser, is the ninth choice. ADR-0001 explains it: the command set is small and fixed by the plan, so `typer` or `click` would be one more thing to pin for eight subcommands. Cost: more hand-written help text.

What goes wrong without typed loading: a risk limit written as `"0.05"` (a string) instead of `0.05` passes silently through a plain dictionary and fails the first time it is compared with a number, which could be mid-session. With `pydantic` it fails in `uv run ht doctor`.

## 5. pytest and pytest-cov (CON-055)

**The idea.** A test runner finds functions named `test_*`, runs them and reports. Coverage measures which lines and branches the tests exercised.

**Why it matters here.** The build plan says every invariant is "enforced by code and a test, never by convention". The test runner is therefore not a convenience; it is the mechanism of the gates. The plan also asks for at least 90% branch coverage on `risk/`, `execution/`, `halal/` and `store/`.

**How this project does it.** `pyproject.toml`:

```toml
[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
addopts = "-q -p no:cacheprovider --strict-markers -m 'not paper'"
markers = [
    "paper: talks to the broker's paper account; run nightly, never against live",
    "invariant: one of the plan's invariant tests (T-*)",
]
filterwarnings = [
    "error::DeprecationWarning:ht.*",
    "ignore:Series.values returning an ndarray:DeprecationWarning",
    "ignore:Series.values returning an ndarray",
]
```

Four details carry weight. `--strict-markers` means a misspelt marker (`@pytest.mark.invarient`) is an error, not a silently unmarked test. The `paper` marker labels tests that talk to the broker's real paper account. Since commit e78276a, `-m 'not paper'` in `addopts` leaves them out of every ordinary run, and `make test-paper` selects only them; the four tests in `tests/integration/test_alpaca_paper.py` carry the marker and only read ([chapter 06](06-the-broker-and-the-service-checks.md), section 17). `error::DeprecationWarning:ht.*` turns any deprecation warning raised from our own code into a failure, so the code never quietly relies on something about to be removed. `-p no:cacheprovider` stops pytest writing a `.pytest_cache/` folder.

`[tool.coverage.run]` sets `branch = true` and `source = ["ht"]`, so `uv run pytest --cov` measures branches, which is what the plan's 90% rule is about.

Alternatives: `unittest` (more boilerplate, no fixtures as functions), `nose` (unmaintained). Cost: none in money.

> **Docs and code differ, now closed.** The build plan requires at least 90% branch coverage on `risk/`, `execution/`, `halal/` and `store/`. Until commit e5e30e9 `make test` ran `uv run pytest` without `--cov`, so nothing enforced it. The `Makefile` now runs `uv run pytest --cov=ht.store --cov-branch --cov-fail-under=90`, measuring the store, the only one of the four packages with code; the others join the flag as they are built. The story is BUG-008 in [chapter 05](05-bugs-and-known-gaps.md).

## 6. hypothesis and property tests (CON-056)

**The idea.** A normal test checks one example you thought of. A property test states a rule that must hold for every input ("sorting twice gives the same result as sorting once") and lets a library generate hundreds of inputs, including the odd ones you did not think of. When it finds a failure it shrinks it to the smallest case that still fails. The library here is `hypothesis`.

**Why it matters here.** The point-in-time store's one promise is that `asof(t)` never sees anything knowable at or after `t`. That is a rule about all possible data, not one example. The build plan asks for property tests "for the store, validator, order IDs and settlement".

**How this project does it.** `tests/unit/test_store_property.py` generates random rows (keys, versions, ingest times) and checks that deleting every row with `known_at` at or after `t` leaves `asof(t)` unchanged. The strategy is explained in [chapter 02](02-point-in-time-data.md). The test uses `@settings(max_examples=40, deadline=None, ...)` because each example writes real Parquet files.

**What goes wrong without it.** This test earned its place while this chapter was being written. At commit 583ab72 it failed on some runs and passed on others. `hypothesis` had generated two rows with the same key, version, `known_at` and `ingested_at` but different `close` values, and `asof` returned whichever the file system happened to list first. The fix (commit c4b787e) adds a final hash tie-breaker to the ordering in `src/ht/store/asof.py` and makes `src/ht/store/writer.py` refuse two different rows that claim the same key and version in one batch. A hand-written example test would never have tried that input. See [chapter 05](05-bugs-and-known-gaps.md) for the full story. Cost of `hypothesis`: slower tests and occasional time spent on inputs that are impossible in practice, which the data contract then has to say out loud.

## 7. ruff, including the security rules (CON-057)

### 7.1 The idea

A linter reads code without running it and flags mistakes: an unused import, a variable compared with `is` to a number, a `print` left in library code. A formatter rewrites spacing and quotes to one style so diffs show only real changes. `ruff` does both, very quickly, and reimplements rules from many older tools.

### 7.2 Why it matters here

With one developer and no reviewer until each gate, the linter is the first reader of every line. The security rules (the `S` set, from the `bandit` tool) catch the kinds of mistakes that matter in a system that holds API keys: a hard-coded password, `yaml.load` without a safe loader, a subprocess call with `shell=True`, a temporary file in a predictable place.

### 7.3 How this project does it

`pyproject.toml`:

```toml
[tool.ruff.lint]
select = ["E", "F", "W", "I", "B", "UP", "N", "S", "T20", "SIM", "RUF"]
ignore = ["RUF012", "N818"]

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101", "S105", "S106", "S108", "T20"]
"src/ht/cli.py" = ["T20"]
```

The letters are rule families: `E`, `W` style errors and warnings, `F` real errors such as undefined names, `I` import ordering, `B` likely bugs, `UP` modern syntax for Python 3.12, `N` naming, `S` security, `T20` no `print`, `SIM` simplifications, `RUF` ruff's own checks. Two rules are switched off everywhere: `RUF012` (mutable class attributes must be annotated `ClassVar`, which fights `pydantic` models) and `N818` (exception class names must end in `Error`). Tests may use `assert` (`S101`), fake passwords (`S105`, `S106`), `/tmp` paths (`S108`) and `print`. `src/ht/cli.py` may print because printing is its job. Everything else that prints is a bug.

`make lint` runs `ruff check .` and `ruff format --check .`, so unformatted code fails the gate rather than being reformatted silently.

Alternatives: `flake8` plus `isort` plus `black` plus `bandit` plus `pyupgrade` (five tools, five configs, much slower). Cost: none; `ruff` is free and the rule set is a superset of the older tools.

### 7.4 What goes wrong without it

A `print(settings)` left in a job would write the whole configuration, including any secret that slipped through redaction, to the server's log. `T20` refuses it before the commit exists.

## 8. mypy strict with the pydantic plugin (CON-058)

### 8.1 The idea

Python does not check types when it runs. A type checker reads the annotations (`def asof(table: str, t: datetime) -> pa.Table`) and proves, before anything runs, that every call matches. `strict` mode turns on every check: no untyped functions, no implicit `Any`, no unused ignores.

### 8.2 Why it matters here

Trading code mixes dates, timestamps with and without time zones, prices as floats and quantities as decimals. Most look-ahead bugs in [chapter 02](02-point-in-time-data.md) are type confusions at heart: a naive datetime compared with an aware one, a date where a session was meant. `mypy --strict` makes a whole class of them impossible to commit.

### 8.3 How this project does it

`pyproject.toml`:

```toml
[tool.mypy]
python_version = "3.12"
strict = true
packages = ["ht"]
mypy_path = "src"
plugins = ["pydantic.mypy"]
warn_unreachable = true

[[tool.mypy.overrides]]
module = ["exchange_calendars.*", "duckdb.*", "alpaca.*"]
ignore_missing_imports = true
```

The `pydantic.mypy` plugin teaches `mypy` how a `pydantic` model's constructor works, so `Settings(mode="live")` is checked against the field types instead of being treated as untyped. `warn_unreachable` flags code after a condition that can never be false, which is usually a logic error. Three libraries are let through without type information: `exchange_calendars` and `duckdb` ship none, and `alpaca.*` joined the list with the broker client, whose two small protocols type the SDK methods it calls as `Any` and translate every answer into our own typed records. The `dev` group installs `types-PyYAML`, `pandas-stubs` and `pyarrow-stubs` so the other three are checked properly.

Alternatives: `pyright` (fast, good, but no `pydantic` plugin and the plan names `mypy`), no checker (the plan requires typed code). Cost: time. Strict typing roughly doubles the thought spent on signatures, and it is paid at every commit. ADR-0001 chose to pay it from the first commit rather than retrofit it.

### 8.4 What goes wrong without it

`known_at < t` with one aware and one naive datetime raises `TypeError` at run time. `mypy` cannot see time zones, which is why `ensure_utc` in `src/ht/core/clock.py` exists, but it does see when a `date` is passed where a `datetime` is required, and refuses the commit.

## 9. import-linter and the architecture contracts (CON-059)

### 9.1 The idea

A package's folders are a promise about who may talk to whom. Nothing in Python enforces that promise. `import-linter` reads a contract file and fails if any module imports a module it must not, directly or through a chain.

### 9.2 Why it matters here

Two invariants are about imports. INV-1 says the LLM is never on the order path: nothing in `llm/` or `nlp/` may reach `broker/` or `execution/`. INV-6 says hard rules beat judgement: only the risk validator may call a broker's `submit`. These must be structural, because a well-meaning change ("let the sanity check cancel a bad order directly") would otherwise be one import away.

### 9.3 How this project does it

`.importlinter`, the first of three contracts:

```ini
[importlinter:contract:llm-and-nlp-never-reach-the-broker]
name = INV-1: llm/ and nlp/ must not import broker/ or execution/
type = forbidden
source_modules =
    ht.llm
    ht.nlp
forbidden_modules =
    ht.broker
    ht.execution
```

The second contract says `ht.features` may not import `pyarrow`, `duckdb` or `ht.store.writer`, so features can only read tables through `store.asof` and can never touch raw files or write anything. The third says `ht.core` imports nothing else in `ht`, which keeps the clock, config and calendar free of upward dependencies. `include_external_packages = True` is what lets a contract name `pyarrow` and `duckdb`.

`make lint` runs `uv run lint-imports`. The same check also runs inside the test suite, and the test adds the `submit` rule, which no import contract can express because it is about a method call, not an import.

`tests/invariants/test_arch.py`, function `_submit_calls`:

```python
def _submit_calls(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "submit":
                lines.append(node.lineno)
    return lines
```

The function parses each source file into a syntax tree and lists every line that calls something named `.submit(`. `test_only_the_validator_calls_submit` runs it over every file under `src/ht/` except `validator.py` in the `risk` package (the one allowed caller) and the `broker` package (which defines `submit` rather than calling it), and asserts the list of offenders is empty. Since commit e78276a the `broker` package exists: `src/ht/broker/sim.py` and `src/ht/broker/alpaca.py` each define a `submit` that raises "not built". The validator does not exist yet (P2-07), and no file anywhere calls `.submit(`, so the list of offenders is empty. The rule is in place before the code that it constrains.

Why both places: ADR-0001 says a broken contract should fail the test suite and not only the lint step, so the invariant cannot be skipped by running `make test` alone.

Alternatives: code review (nobody reviews before a gate), a docs page (not enforced). Cost: a contract that is too broad blocks a legitimate import and has to be loosened with an ADR, which is the right friction.

## 10. pre-commit (CON-060)

**The idea.** Git can run a script before it records a commit and refuse the commit if the script fails. `pre-commit` is a tool that manages such scripts from one YAML file and installs them into `.git/hooks/` on each clone.

**Why it matters here.** Hooks live in `.git/`, which is never committed, so each clone must install them. `make install` does. Without the hook, `make check` is a rule a person has to remember.

**How this project does it.** `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: local
    hooks:
      - id: make-check
        name: make check (ruff, mypy, import-linter, pytest)
        entry: make check
        language: system
        pass_filenames: false
        always_run: true
      - id: no-env-file
        name: refuse to commit .env or key files
        entry: bash -c 'for f in "$@"; do case "$f" in .env|.env.*|*.pem|*.key) echo "refusing to commit $f"; exit 1;; esac; done' --
        language: system
        exclude: '^\.env\.example$'
```

Two hooks. The first runs the whole of `make check` on every commit, not only on the changed files (`pass_filenames: false`, `always_run: true`), because an import contract or a type error can be broken by a file that did not change. The second looks at the names of the files being committed and refuses `.env`, anything starting `.env.`, and any `.pem` or `.key` file; `.env.example` is the one exception because it holds names only. `.gitignore` already excludes the same patterns, so this hook is the second lock on the same door, for the case where someone runs `git add -f`.

Alternatives: a hand-written `.git/hooks/pre-commit` (not shareable), a hosted check (ruled out below). Cost: every commit takes as long as the test suite, about 6 seconds today, and will grow. A slow suite tempts people to bypass the hook, so keeping it fast is part of the design.

## 11. The planned tools that are not used yet (CON-061)

The build plan's stack table names more than is installed. None of these is in `pyproject.toml` today, and none is imported anywhere under `src/ht/`. Adding one is the job of the task that first needs it. `alpaca-py` was on this list until P0-09 brought it in (commit e78276a); it is now in section 4. Only its read-only half is used: orders come with P4-01.

| Tool | What it will do | Introduced by | Notes |
| --- | --- | --- | --- |
| `pandera` | Data-frame level checks (ranges, uniqueness, column types) on every write | Not scheduled by name. `docs/PROGRESS.md` row P0-08 says "`pandera` checks are not yet added; schema validation is row-level in `schemas.py`". The natural home is P1-12 (data quality suite) | See the note below |
| MLflow, local file store | Record every experiment: config hash, metrics, model files, including failures | P2-02 (experiment registry and the promotion rule) | `mlruns/` is already in `.gitignore` |
| LightGBM | Gradient-boosted ranker with the LambdaRank objective, the likely first champion | P3-04 | The plan's rungs 0 and 1 (baselines, ridge) come first, P2-13 and P2-14 |
| PyTorch | The sequence (transformer) and graph (GNN) challengers | P3-08 and P3-09 | Large install; GPU rental for training is the owner's purchase |
| Stable-Baselines3 | Reinforcement learning for position sizing only, built last | P3-11 | The plan warns RL on market data overfits easily |
| `hmmlearn` | Hidden Markov regime model that scales exposure | P3-05 | Shelved with a write-up if it does not beat static weights |
| Hugging Face `transformers` with `ProsusAI/finbert` | Frozen finance-sentiment scoring of every article, historical and live, pinned to a commit hash | P3-01 (history), P4-02 (live) | The pin is what makes it point-in-time safe; the model knows nothing after its training date |
| Prefect | Scheduler with retries and logs | P6-03 | Only after Gate D |
| systemd and cron | First scheduler on the server: units for the stream and each job | P4-06 (jobs), P4-12 (deployment) | The owner's Mac is the host until a VPS is approved (D-06) |
| Telegram or Slack bot | Alerts for every risk event, kill switch, reconciliation difference and the daily summary | P0-11, built; the jobs that will send real alerts come with P4-06 | `src/ht/ops/alerts.py` has both transports and needs no extra library. D-08 named Telegram; in practice the owner configured a Slack webhook, and on 2026-12-02 `ht doctor --send-test-alert` delivered one test alert through it. Only the owner can confirm it reached his phone |

> **Docs and code differ.** The build plan's stack table says "`pydantic` models and `pandera` checks on every write". The code (`src/ht/store/writer.py`, `src/ht/store/schemas.py`) validates each row against a hand-written schema and has no `pandera`. Row-level validation is what runs. `pandera` adds frame-level rules (a column is unique, a ratio is between 0 and 1 across the batch) and is still wanted; it is not a replacement for what exists.

## 12. make check as the only gate, and no hosted CI (CON-062)

**The idea.** Continuous integration (CI) means a server runs the checks on every push. Hosted CI, such as GitHub Actions, is paid for in minutes. This project runs the same checks locally instead, through one command.

**Why it matters here.** The build plan's repository rules say: "No GitHub Actions. The owner has no Actions minutes. Add no workflow files." So nothing may depend on a hosted runner. The consequence is that the local gate must be complete and must run every time, which is why the pre-commit hook runs all of `make check` and not a subset.

**How this project does it.** `Makefile`:

```make
lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run lint-imports

check: lint test
```

`make check` is lint then test: formatting, lint rules, strict types, import contracts, then the whole suite. Working rule 2 of the plan defines a task as done only when its automated criteria "pass locally under make check". `make install` creates the environment and installs the hooks; `make hooks` reinstalls only the hooks; `make clean` removes caches. One target is deliberately outside the gate: `make test-paper` runs the tests that read the real paper account. It needs the paper keys and the network, so it is never part of `make check`; a commit must not depend on the broker being reachable ([chapter 06](06-the-broker-and-the-service-checks.md), section 17).

**What goes wrong without it.** Without a single command, each tool is run from memory and one is forgotten. The one that is forgotten is the one that would have failed. With no hosted CI there is no second chance, so the local gate is the only one.

## 13. Strict expected-fail placeholders and "never weaken a test" (CON-063)

### 13.1 The idea

The plan's test plan names about thirty invariant tests (T-LEAK-1, T-HALAL-1, T-KILL-1 and so on), most of which cannot pass until Phase 2 or 4 builds the code they test. A placeholder is a test that already exists, states the rule in words, and is marked as expected to fail. `pytest` reports it as `x` (xfailed), not as a failure.

`strict=True` adds the important half. A strict expected failure that unexpectedly passes is itself reported as a failure. So the day the feature arrives and the placeholder starts passing, the suite goes red until someone removes the marker in the same commit. The marker cannot be forgotten and quietly hide a real test.

### 13.2 Why it matters here

Working rule 4 of the plan: "Never weaken, skip or delete a test to make it pass. The expected-fail markers created in P0-10 are allowed only until the task each one names." The placeholders make the whole test plan visible in `pytest` output from day one (26 `x` marks today), and strict mode makes each marker self-expiring.

### 13.3 How this project does it

`tests/invariants/conftest.py`, function `not_yet`:

```python
def not_yet(task: str) -> pytest.MarkDecorator:
    return pytest.mark.xfail(
        strict=True, reason=f"made to pass by task {task}", raises=AssertionError
    )
```

`raises=AssertionError` is a third guard: if a placeholder fails for any other reason (an import error, a typo), that is a real failure, not an expected one.

`tests/invariants/test_placeholders.py`, one of the 26 placeholders:

```python
@not_yet("P2-07")
def test_long_1_no_order_makes_a_position_negative_or_exposure_over_100pct() -> None:
    """T-LONG-1: no order can make a position negative or gross exposure exceed 100% (INV-7)."""
    raise AssertionError("no validator yet")
```

Each placeholder names its test ID, the invariant, and the task that will replace it. The real T-ARCH-1 (section 9) and T-LIVE-1 (`tests/invariants/test_live_guard.py`, [chapter 03](03-configuration-clock-and-the-live-guard.md)) are the two already made to pass, so they carry no marker. For a few days there was a 27th placeholder (commit 2639e46) that is not in the plan's test table: it reserved a test for the broker start-up check that shorting is off and the margin multiplier is 1 (INV-7), owned by P0-09, so the invariant had a test before the client existed. It is the first placeholder to be retired the way the mechanism intends. When P0-09 built the check (commit e78276a), the same commit deleted the placeholder and added a real test file, `tests/invariants/test_broker_account.py`, with five test functions. The count went from 27 to 26, and nothing was left marked "expected to fail" that now passes ([chapter 06](06-the-broker-and-the-service-checks.md), section 6).

### 13.4 What goes wrong without strict

With a plain `xfail`, P2-07 could build the validator, see the suite green, and ship with the placeholder still in place. Months later someone would discover that T-LONG-1 had been "passing" without being counted, and if the validator then regressed, the suite would still be green: a failing expected failure is exactly what a non-strict marker hides. "Never weaken a test" has the same logic. The property-test failure in section 6 could have been "fixed" by narrowing the generator so it never produced duplicate rows. The fix taken instead changed the writer and the reader and added two example tests that pin the behaviour. The test described a real ambiguity; the code had to answer it.

## 14. ADRs for every open decision (CON-064)

**The idea.** An Architecture Decision Record is a short file: the question, the decision, the alternatives, the consequences. It is written when the decision is made, not after, and never edited to say something else; a changed mind is a new ADR that supersedes the old one.

**Why it matters here.** Working rule 5: "Record every design decision this plan leaves open as a short ADR in `docs/adr/`." Working rule 9 adds that gate thresholds, `risk.yaml`, the `shariah` block and `llm.clean_from` need the owner's approval. The record is what lets the owner review months of work at a gate without reading every commit.

**How this project does it.** `docs/adr/0000-template.md` fixes the shape: a status line (`proposed | accepted | superseded by ADR-MMMM`), a date, a "Needs owner approval" line, then Context, Decision, Alternatives considered, Consequences. Four ADRs exist: ADR-0001 (commit identity, `argparse`, pre-commit shape, strict tooling from the first commit), ADR-0002 (the live guard, see [chapter 03](03-configuration-clock-and-the-live-guard.md)), ADR-0003 (the gates, next section) and ADR-0004 (`docs/adr/0004-broker-interface-and-reachability.md`, accepted on 2026-12-02). ADR-0004 records what the build plan left open about the broker: `Decimal` for money, SDK clients handed in from outside, account safety as a function run before any order and not in the constructor, an unsafe account as a warning in `ht doctor` until order handling exists, one small read per service, the `paper` test marker, and the raw endpoint for account activities. Its header says "Needs owner approval: no", with one item that asks the owner for an account change. [Chapter 06](06-the-broker-and-the-service-checks.md) teaches each decision where it is used.

A second file, `docs/decisions-taken-for-the-owner.md`, holds decisions D-01 to D-17 taken under the owner's written delegation of 2026-11-29 ("take them for me until I'm here"), each with the choices that were open and how to change it. D-14 to D-17 came out of the API notes (section 21): the `clean_from` dates, `temperature: omit`, the CAT fee on buys as well as sells, and the sandbox-key rule in `ht doctor`. Each was provisional until the owner confirmed it. He did so on 2026-12-02: the section "Owner review, 2026-12-02" at the end of the file quotes his approval of D-01 to D-17 and lists what it changed (D-03 kept conservative, D-08 superseded in practice by a Slack webhook, `owner_approved: true` for D-11, live Claude calls deferred). The delegation ended with that review, so a new owner decision is asked of the owner again. Gate sign-offs, `LIVE_APPROVED`, live keys and anything that costs money were never inside the delegation.

## 15. The gates A to D and who signs them (CON-065)

**The idea.** A gate is a checkpoint with pass criteria written down before anyone measures them. Pre-registration is the point: a threshold chosen after seeing the result is not a test, it is a rationalisation.

**Why it matters here.** The honest outcome "no edge" is acceptable; a leaky backtest that shows an edge is the failure ([chapter 01](01-the-big-picture.md)). Fixed gates are the only defence against moving the goalposts. ADR-0003 says changing a threshold afterwards "needs a new ADR and the owner's approval, made before results are seen".

**How this project does it.** ADR-0003 (`docs/adr/0003-gate-definitions.md`) fixes the criteria. In summary:

| Gate | Passes when | If it fails |
| --- | --- | --- |
| A: data audit | The look-ahead harness (T-LEAK-1 base, P1-13) and T-SURV-1 pass; price coverage at least 99% of expected sessions; the computed halal screen agrees with the live screener (ratio verdicts at least 95%, overall at least 90%, at most 2% names we pass that the vendor fails); `backfill_latest` share reported per table | Fix data; no modelling |
| B: backtest | Information ratio of daily active return above zero against SPUS, the best rung-0 baseline and the policy portfolio, with a 90% stationary-bootstrap interval excluding zero; mean daily rank IC above 0.02 and positive in at least 70% of years; deflated Sharpe above 0.9 counting every logged trial; PBO below 0.3 from 16-block combinatorial cross-validation; holdout rank IC positive (Newey-West t at least 1.65), at least half the walk-forward IC, holdout active return positive | Back to research; never tune on the holdout |
| C: paper | At least 13 weeks after P4-15; cost-adjusted active return no worse than minus one standard deviation of tracking error; paper within 5 basis points a day of a same-day backtest replay; drawdown within the benchmark's plus 5 points; zero risk-rule breaches; zero unreconciled orders | Extend paper or demote |
| D: live micro | At least 13 weeks; mean live shortfall per order within the modelled cost plus 5 basis points of notional (D-12, approved by the owner on 2026-12-02); no operational incident | Back to paper |

The 13-week clock restarts on any change of model family, feature set version, risk config or profile, and on a promotion. Scheduled retraining does not restart it. The thresholds are the plan's defaults; ADR-0003 records that the literature often uses stricter deflated-Sharpe and PBO cut-offs and explains why the defaults are kept for a $10 learning project with a holdout and a bootstrap interval as two more checks.

Who signs. `docs/gates/README.md`:

```markdown
Gate reports (`A.md`, `B.md`, `C.md`, `D.md`) are written here when a gate is
measured. The owner's sign-off for a gate is the file `<gate>.signoff`,
committed by the owner alone. The next phase stays blocked until that file
exists. Thresholds are fixed in advance by the gate-definitions ADR.
```

The report is written by whoever runs the measurement; the sign-off file is the owner's alone. The live guard ([chapter 03](03-configuration-clock-and-the-live-guard.md)) reads these sign-off files: `mode: live` refuses to start without sign-offs for Gates A to C (T-LIVE-1). The delegation in section 14 never covered sign-offs. Gate calibration (P2-12) will later measure how often these exact criteria pass a zero-skill signal and a planted one, which is the honest measure of what they can detect.

> **Docs and code differ, now closed.** The build plan and ADR-0003 as first committed (583ab72) say the owner approves the gate definitions and sets the Gate D margin (`TBD-by-owner`). From commit c4b787e the ADR was accepted provisionally under the delegation in section 14, with a 5 basis point margin (D-12). Since commit 2b8c907 its status line reads "accepted; approved by the owner on 2026-12-02", and adds that a threshold change now needs a new ADR, made before the gate is measured. The plan and the record agree again.

## 16. The task log in PROGRESS.md (CON-066)

**The idea.** A single table, one row per task, that says what state it is in and what proves it. It is the project's memory between sessions and the owner's reading list at each gate.

**Why it matters here.** `docs/PROGRESS.md`:

```markdown
One row per task. Status is one of `todo`, `in progress`, `waiting` (on the
owner, a condition or the calendar), `blocked` (cannot proceed; reason given)
or `done`. Commits are the short hashes that completed the task. Evidence names
the tests or files that prove the "Done when" criteria; anything unverified is
said plainly.
```

The columns are Task, Status, Date, Commits, Evidence, and "Unverified or open". The last column is the one that makes the log honest: P0-11 says Slack accepted the test alert and only the owner can confirm it arrived; P0-06 names the two findings that wait for him; P0-08 says `pandera` is not added; P0-05 says the whole-pipeline replay waits for P4-13. Working rule 8 asks every task to end with "what passed, what failed, what was skipped, what is still unverified", and this column is where it lands. `waiting` and `blocked` are different: `waiting` is on the owner or the calendar and other work continues; `blocked` means a "Done when" cannot be met and the reason is written down (working rule 11).

Since commit e5e30e9 the Commits column holds the short hashes the plan asks for (P0-06 and P0-11, for example, both name 85d1828); before that it read "see git log".

## 17. Commit rules: main only, plain English, one change (CON-067)

**The idea.** A commit history is a document people read. These rules make it readable: one logical change per commit, an imperative subject under about 70 characters that says what changed, a short body when the reason is not obvious.

**Why it matters here.** The owner reviews the code at each gate, not continuously. There are no pull requests to carry discussion, so the commit message is the only place the reason survives. The plan also forbids any attribution to a tool: no co-author trailers, no "generated with" lines, no session links, in commits or in any repository file.

**How this project does it.** From the build plan's repository rules: work directly on `main`, no feature branches, no pull requests, no force-push, no rewriting pushed history; commit as each piece is finished and push at natural stopping points, never a whole phase in one dump; never alter commit dates; subjects in plain English, never a bare task tag such as `P1-03: security master`. ADR-0001 fixes the identity (the owner's GitHub name and no-reply address, no signing key until the owner installs one).

The current log follows the shape: `Add the point-in-time store with as-of reads` (1deec45), `Add architecture contracts and invariant test placeholders` (f97c877). Each subject is imperative, says what changed and maps to a task through `docs/PROGRESS.md`, not through a tag in the subject.

**What goes wrong without it.** A "WIP" commit that mixes a store fix with a config change cannot be reverted alone when the config change turns out wrong. A pushed history that was rewritten breaks every other clone, including the server's.

## 18. Secrets and the files that must never be committed (CON-068)

**The idea.** Keys live in a file git never sees. A committed example file lists the names only, so a new machine knows what to fill in.

**Why it matters here.** `.env.example` lists nine names and no values: `ALPACA_PAPER_KEY_ID`, `ALPACA_PAPER_SECRET`, `ANTHROPIC_API_KEY`, `FRED_API_KEY`, `HALAL_API_KEY`, `SEC_USER_AGENT`, `ALERT_BOT_TOKEN`, `ALERT_CHAT_ID`, `DEADMAN_URL`. Its comment says live keys never live on a development machine. There is no `ALPACA_LIVE_*` name in it on purpose; `ht doctor` refuses live variables outside live mode ([chapter 03](03-configuration-clock-and-the-live-guard.md)).

`.gitignore` has three jobs: secrets (`.env`, `.env.*` except `.env.example`, `*.pem`, `*.key`), data and runtime state (`data/`, `mlruns/`, `*.duckdb`, `*.parquet`), and tool caches. The pre-commit hook in section 10 refuses the secret patterns a second time. Three layers for one rule: ignore, hook, and `ht doctor` refusing live variables.

## 19. The repository as a map of what is built (CON-069)

In Phase 0 the stack is wide but shallow. The runtime libraries are all exercised by real code: `pydantic` and `PyYAML` by `src/ht/core/config.py`, `pyarrow`, Parquet and DuckDB by `src/ht/store/`, `exchange_calendars` and `pandas` by `src/ht/core/calendar.py`, `cryptography` by `src/ht/core/sshsig.py`, `alpaca-py` by `src/ht/broker/alpaca.py`. Every development tool runs on every commit. Fifteen of the nineteen sub-packages under `src/ht/` hold only a docstring (`core/`, `store/`, `broker/` and `ops/` have code), which is why the import contracts and the `submit` scan pass without effort today. They are in place so that the first line written in `features/` or `llm/` is already constrained.

Measured on 2026-12-02 at commit 0a03bda in the build environment with `uv run pytest`: 112 passed, 4 deselected and 26 xfailed in about 5 seconds; `uv run lint-imports` reports "Contracts: 3 kept, 0 broken". The 4 deselected tests are the `paper` ones; `make test-paper` ran them on the same day: 4 passed.

## 20. How to run and test (CON-070)

All commands run from the repository root. Python 3.12 and `uv` must be installed first.

| Step | Command | What to expect |
| --- | --- | --- |
| Install | `make install` | Creates `.venv/`, installs every group from `uv.lock`, installs the two pre-commit hooks |
| Keys | `cp .env.example .env`, then fill in paper and data keys only | Never live keys on a development machine |
| Health | `uv run ht doctor` | Reports config, `TBD` values, which environment variables are present, alert and dead-man configuration, then makes one read per configured service (broker account, broker clock, a quote, the broker calendar, FRED, EDGAR). Exits 1 on any `FAIL` line: a live variable outside live mode, a `sandbox-` screener key, or a service check that fails. A `warn` does not change the exit status |
| Health, no network | `uv run ht doctor --offline` | The same without the service checks; ends with "note --offline: no external service was contacted". This is the form the unit tests use |
| Everything | `make check` | ruff check, ruff format check, mypy strict, import contracts, then the full test suite. This is what the pre-commit hook runs |
| Lint only | `make lint` | The four lint steps without tests |
| Tests only | `make test` or `uv run pytest` | 112 passed, 4 deselected, 26 xfailed today |
| Paper account | `make test-paper` | The 4 tests marked `paper`: they read the real paper account and never place an order. Needs `ALPACA_PAPER_KEY_ID` and `ALPACA_PAPER_SECRET`; skipped without them; never part of `make check` |
| One area | `uv run pytest -k asof` | Every test whose name contains `asof` |
| Invariants | `uv run pytest -m invariant` | T-ARCH-1, T-LIVE-1, the broker account test and the 26 placeholders: 22 passed, 26 xfailed |
| Verbose placeholders | `uv run pytest tests/invariants/test_placeholders.py -rx` | Lists each expected failure with the task that will make it pass |
| Coverage | `make test` (includes `--cov=ht.store --cov-branch --cov-fail-under=90`) | Store branch coverage about 99%; fails below 90% |
| Contracts only | `uv run lint-imports` | "Contracts: 3 kept, 0 broken" |
| Send a test alert | `uv run ht doctor --send-test-alert` | Needs `ALERT_BOT_TOKEN` in `.env`: a Slack webhook URL on its own, or a Telegram bot token together with `ALERT_CHAT_ID` |
| Clean | `make clean` | Removes caches; never touches `data/` |

Commands not yet built (`ht run`, `ht backtest`, `ht replay`, `ht kill`, `ht unfreeze`, `ht sell`, `ht live-verify`) print "not built yet: this command arrives with task ..." and exit with status 2, so a scheduler can never mistake a stub for a run (`src/ht/cli.py`).

If `make check` fails on your machine and passes elsewhere, the first suspects are a Python other than 3.12 or a `.venv/` created by something other than `uv sync`. `rm -rf .venv && make install` resets both.

## 21. The API notes and working rule 3 (CON-071)

**The idea.** An external service does what its current documentation says, not what we remember about it. An API notes file is a dated record of what the documentation said on the day it was read, quoted word for word, with every unanswered question marked as unanswered. It sits between reading the documentation and writing the client: the client is coded against the record, and the record can be re-checked when the service changes.

**Why it matters here.** Working rule 3 of the build plan: "Before coding against any external API, read its current official documentation. Record endpoints, limits and quirks, with the date, in `docs/API_NOTES.md`. Do not code an API from memory." The system depends on outside services that change their rules without asking: the broker and its data feed, EDGAR, FRED, two halal screeners, Anthropic, and the ETF issuers' pages. Task P0-06 is the spike that reads them all, and the file is its output. It was written in two passes: the documentation was read on 2026-11-29, and the live calls followed on 2026-12-02 once the owner had added the keys. `docs/PROGRESS.md` now marks the task done except for the open items the file itself lists.

**How this project does it.** `docs/API_NOTES.md` opens with its own rules:

```markdown
What each external service really does, recorded from its current official
documentation and from calls made against it, with the date. Nothing is
coded against an API from memory (working rule 3). Quotes are verbatim from
the page named. "Not stated" means the pages read do not answer; it is not
a guess at the answer.
```

Then it follows a fixed shape, in five parts.

1. A status table, dated 2026-12-02, says per service whether the documentation was read, whether live calls were made, and what each open item needs. Live calls have now been made for Alpaca trading (paper), Alpaca market data and news, EDGAR, FRED, the alerts and the dead-man check. They have not been made for the two halal screeners (no key) or for Anthropic (by the owner's choice: the client is built against a mock).
2. A numbered list of design-changing findings, because those are what the owner must see first. There are thirteen. Eight came from reading on 2026-11-29. The live calls of 2026-12-02 settled one of them (finding 2), turned another into something much larger (finding 3 began as "the news feed is not Benzinga alone"), and added five more (findings 9 to 13).
3. A section "Live calls (2026-12-02)" with what each call returned, including the table of probe orders sent to the paper account.
4. One section per service headed with the date it was read, for example "Alpaca trading API (read 2026-11-29)", listing the source URLs and quoting the pages.
5. A closing "Still open" list naming every question that is not answered yet.

The thirteen findings, each as recorded in `docs/API_NOTES.md`:

| # | Finding | Source and date | What it changes |
| --- | --- | --- | --- |
| 1 | Alpaca's CAT fee is charged on buys as well as sells | Documentation, 2026-11-29 | The cost model (P2-03) adds a buy-side fee (D-16). The numeric rates are in the broker's fee schedule, still to be supplied |
| 2 | The documentation contradicts itself on fractional limit orders; the paper account accepts them | Documentation, then a live probe on 2026-12-02 | The execution design stands. The owner's one hand-placed $1 order before go-live (P5-04) stays |
| 3 | The news archive does not exist on this account before 2026-04-29, and the feed is `fiscal.ai`, not Benzinga; about 1,500 short articles a day | Documentation on 2026-11-29 (two sources named), then live calls on 2026-12-02 | A stop-and-ask item: the plan to score news history with FinBERT cannot run as written. Owner decision pending (GAP-009 in [chapter 05](05-bugs-and-known-gaps.md)) |
| 4 | The pinned Claude models reject sampling parameters | Documentation, 2026-11-29 | `llm.temperature: omit` (D-15) |
| 5 | Claude Fable 5.2 is a "Covered Model" with 30-day retention of prompts and outputs | Documentation, 2026-11-29 | Bears on the owner's review of provider terms |
| 6 | Halal Terminal has a free live tier of 500 tokens a month | Documentation, 2026-11-29 | Enough to test a live screener client, too small for a daily gate |
| 7 | Zoya's keys carry `sandbox-` or `live-` prefixes | Documentation, 2026-11-29 | The sandbox-key rule in `ht doctor` (D-17) |
| 8 | Alpaca has no `pdt_check` account field | Documentation, 2026-11-29 | The account check uses `no_shorting` and `max_margin_multiplier` |
| 9 | The paper account is a 4x margin account with shorting on | Live call, 2026-12-02 | The INV-7 check refuses it; the owner changes two settings before paper orders (GAP-010) |
| 10 | MNZL is not fractionable | Live call, 2026-12-02 | The micro profile cannot hold MNZL; its US core is SPUS or HLAL |
| 11 | The minimum order is $1 of cost basis, on quantity orders too | Live probes, 2026-12-02 | `min_order_usd: 1.00` in the micro profile is right |
| 12 | IEX quotes can be one-sided | Live call after the close on 2026-12-01 | The "skip if a side is missing" rule is needed in practice; the spread model drops one-sided samples |
| 13 | FRED limits a real-time query to 2,000 vintage dates | Live calls, 2026-12-02 | The FRED ingest (P1-07) must window its queries |

Findings 2 and 9 to 12 are about the broker and are taught in [chapter 06](06-the-broker-and-the-service-checks.md), section 18, with the probe-order table.

The live calls also answered questions that were not design-changing but that Phase 1 depends on, all recorded under "Live calls (2026-12-02)". Daily bars on the consolidated feed start on 2016-01-04. Delisted symbols do return bars (TWTR to its last session, SIVB to 2023-03-09), so the survivorship plan is workable. The broker's corporate-action history starts with the bars, in 2016. FRED's first-release query works: CPIAUCSL for January 2020 was first published as 258.820 and reads 259.127 today, which is the revision problem of [chapter 02](02-point-in-time-data.md) in one number. EDGAR answered every endpoint tried once the owner's contact string was in the User-Agent.

Several findings are already in the code or the config: `llm.models.*.clean_from` and `llm.temperature` in `config/base.yaml` ([chapter 01](01-the-big-picture.md), section 8), the `standard` field of every ETF in `config/universe.yaml`, `SANDBOX_KEY_PREFIXES` in `src/ht/cli.py` ([chapter 03](03-configuration-clock-and-the-live-guard.md), section 20), and, since commit e78276a, the account check, the $1 minimum and the IEX quote handling in `src/ht/broker/` (findings 8, 9, 11 and 12). The others wait for the tasks that build the cost model (P2-03), the ingest (Phase 1), order handling (P4-01) and the Claude client (P1-14).

What the file still cannot answer on 2026-12-02, from its own "Still open" list: selling a position worth under $1 (no probe order filled; GAP-011), the numeric fee rates, which timestamp the news date filter uses, the bulk file `companyfacts.zip` (it answered HTTP 503 that day), the screeners' details, and a few Anthropic test calls for when the owner turns live calls on. The build plan's link to the AAOIFI standard text still returns HTTP 404, so the Shariah thresholds stay "from the build plan, not verified" (GAP-008 in [chapter 05](05-bugs-and-known-gaps.md)).

**What goes wrong without it.** Coded from memory, the Claude client would have sent `temperature` with every request and received a 400 error on each; the cost model would have left out the buy-side CAT fee and flattered every backtest by an amount Gate D exists to catch; and a screener client handed a sandbox key would have gated buys on randomised verdicts. Each was a sentence in the plan that the current documentation contradicted. The live calls add a sharper example: the plan budgets months of work on a news archive "since 2015" that, on this account, starts in April 2026. Finding that out cost a few read-only requests in Phase 0; finding it out in Phase 3 would have cost the phase. GAP-008 to GAP-011 in [chapter 05](05-bugs-and-known-gaps.md) record what the notes could not yet settle.

> **Docs and code differ.** The build plan's `llm` block has `temperature: lowest-allowed` and asks P0-06 to "replace each Claude model ID with a dated snapshot ID if the API offers one". The code (`config/base.yaml`) has `temperature: omit` and keeps the dateless IDs `claude-haiku-5-5` and `claude-fable-5-2`: Anthropic's pages, quoted in `docs/API_NOTES.md`, say no dated snapshot exists for them and that the dateless ID "maps to a single, fixed model snapshot". The code is what runs.

## Where the docs and the code differ

The notes above, in short: `pandera` is required by the plan and not used (section 11); the 90% branch-coverage rule was not measured by `make check` until e5e30e9 (section 5, closed); ADR-0003 was "proposed" for the owner at 583ab72, "accepted provisionally" under his delegation with a 5 basis point Gate D margin from c4b787e, and approved by him on 2026-12-02 (section 15, closed); and the plan's `llm` block has a sampling setting and dated model IDs that the code does not, on the documentation's say-so (section 21). An earlier note here, that `ht doctor` did not fail on a sandbox screener key, closed with 85d1828 (D-17; [chapter 03](03-configuration-clock-and-the-live-guard.md), section 20). One new note: the plan says paper tests "run nightly from a local scheduled job"; the marker and `make test-paper` exist, the nightly job does not yet ([chapter 06](06-the-broker-and-the-service-checks.md)). Observation: at 583ab72 the property test `test_asof_ignores_everything_knowable_at_or_after_t` failed on some runs; c4b787e fixes it (section 6) and the story belongs to [chapter 05](05-bugs-and-known-gaps.md).

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-051 | Python 3.12 pinned to one minor version | [Section 1](#1-python-312-pinned-to-one-minor-version-con-051) |
| CON-052 | uv and the committed lockfile | [Section 2](#2-uv-and-the-committed-lockfile-con-052) |
| CON-053 | hatchling, the src layout and the `ht` command | [Section 3](#3-hatchling-the-src-layout-and-the-ht-command-con-053) |
| CON-054 | The runtime libraries and why each was chosen | [Section 4](#4-the-runtime-libraries-con-054) |
| CON-055 | pytest configuration and pytest-cov | [Section 5](#5-pytest-and-pytest-cov-con-055) |
| CON-056 | hypothesis and property tests | [Section 6](#6-hypothesis-and-property-tests-con-056) |
| CON-057 | ruff with the security rules | [Section 7](#7-ruff-including-the-security-rules-con-057) |
| CON-058 | mypy strict with the pydantic plugin | [Section 8](#8-mypy-strict-with-the-pydantic-plugin-con-058) |
| CON-059 | import-linter and the architecture contracts | [Section 9](#9-import-linter-and-the-architecture-contracts-con-059) |
| CON-060 | pre-commit and the two local hooks | [Section 10](#10-pre-commit-con-060) |
| CON-061 | Planned tools not yet used, and the task that brings each | [Section 11](#11-the-planned-tools-that-are-not-used-yet-con-061) |
| CON-062 | make check as the only gate; no hosted CI | [Section 12](#12-make-check-as-the-only-gate-and-no-hosted-ci-con-062) |
| CON-063 | Strict expected-fail placeholders and "never weaken a test" | [Section 13](#13-strict-expected-fail-placeholders-and-never-weaken-a-test-con-063) |
| CON-064 | ADRs for every open decision | [Section 14](#14-adrs-for-every-open-decision-con-064) |
| CON-065 | The gates A to D and the owner's sign-off | [Section 15](#15-the-gates-a-to-d-and-who-signs-them-con-065) |
| CON-066 | The task log in PROGRESS.md | [Section 16](#16-the-task-log-in-progressmd-con-066) |
| CON-067 | Commit rules: main only, plain English, one change | [Section 17](#17-commit-rules-main-only-plain-english-one-change-con-067) |
| CON-068 | Secrets and the files never committed | [Section 18](#18-secrets-and-the-files-that-must-never-be-committed-con-068) |
| CON-069 | The repository as a map of what is built | [Section 19](#19-the-repository-as-a-map-of-what-is-built-con-069) |
| CON-070 | How to run and test | [Section 20](#20-how-to-run-and-test-con-070) |
| CON-071 | The API notes and working rule 3: dated, quoted, open items marked | [Section 21](#21-the-api-notes-and-working-rule-3-con-071) |

## Check your understanding

1. P2-07 builds the risk validator and T-LONG-1 starts to pass, but the developer forgets to remove its `@not_yet("P2-07")` marker. What does `make check` report, and why?
2. Why does the pre-commit hook run all of `make check` with `always_run: true` instead of checking only the files in the commit?
3. The INV-1 rule "the LLM never reaches the broker" is checked both by `.importlinter` and by `tests/invariants/test_arch.py`. Why both, and which rule in that test can an import contract not express?
4. A hypothesis run finds that two rows with the same key and version but different prices make `asof` non-deterministic. Name one fix that breaks working rule 4 and one that respects it.
5. Why does the project run its checks locally through a hook rather than on GitHub Actions, and what does that force the local gate to be?
6. From 2026-11-29 to 2026-12-02 the owner was away and had delegated his pending decisions. Could Gate A have been signed under that delegation? Where is the answer written?

<details>
<summary>Answers</summary>

1. The suite fails. `not_yet` in `tests/invariants/conftest.py` uses `xfail(strict=True)`, so an expected failure that passes is reported as a failure until the marker is removed in the same commit (section 13).
2. A type error or a broken import contract can be caused by a file that did not change (for example a new import in another module makes a chain reach `ht.broker`). Only the full run proves the whole repository still holds; `.pre-commit-config.yaml` sets `pass_filenames: false` and `always_run: true` for that reason (section 10).
3. ADR-0001 wants a broken contract to fail the test suite, not only the lint step, so `make test` alone cannot miss it. The rule that only `validator.py` in `risk/` may call `.submit(` is about a method call, not an import, so `test_only_the_validator_calls_submit` scans the syntax tree for it (section 9).
4. Breaking it: narrow the hypothesis strategy so it never generates duplicate rows, which makes the test pass by hiding the case. Respecting it: fix the code, which is what commit c4b787e does: a final hash tie-breaker in `src/ht/store/asof.py` and a writer that refuses two different rows with the same key and version, plus example tests that pin both (sections 6 and 13).
5. The owner has no GitHub Actions minutes, so the build plan forbids workflow files. With no second runner, `make check` must be complete (lint, format, types, contracts, tests) and must run on every commit through the hook (section 12).
6. No. `docs/decisions-taken-for-the-owner.md` says gate sign-offs, `LIVE_APPROVED`, live keys and purchases stay with the owner, and `docs/gates/README.md` says `<gate>.signoff` is committed by the owner alone. D-10 also notes Gate A cannot be signed on the free path because it needs real vendor verdicts. The delegation itself ended on 2026-12-02, when the owner approved D-01 to D-17 (sections 14 and 15).

</details>
