# 05. Bugs and known gaps

What you will learn:

- The eight defects found so far, each told as a story with the evidence, the fix and the proof
- Why the first three have no separate fixing commit, and how the later five are tied to the commit that fixed them
- How strict tooling (warnings as errors, strict types, a property test) finds problems before any real data arrives
- How writing teaching material found four of the eight, by forcing every claim to be checked against the code
- The difference between a code defect, a configuration issue, a documentation defect and a process gap, and why we label them honestly
- Why a test that passes can still be wrong (BUG-006) and why a property test's generator must follow the data contract (BUG-004)
- The eight known gaps between the build plan and the code at the end of Phase 0, with the task that closes each one
- The lessons to carry to other projects

Before this, read: [chapter 02](02-point-in-time-data.md) (the store the first two bugs live in) and [chapter 04](04-tech-stack-and-working-rules.md) (the test and type tools that found them).

---

## 1. How to read this chapter

Phase 0 was first built as a run of seven commits, all made before the first push to GitHub. A bug found while writing a module in that run was fixed before the module was committed. So the three bugs of round 1 have no fixing commit of their own: the fix is inside the commit that introduced the module, and the "before" code survives only in the error messages we kept. Where this chapter quotes an old line, it says so and labels it as reconstructed.

Round 2 came later, when this teaching folder was written and the pre-commit hook kept running the property test. Each of those five bugs has a real fixing commit, named in its heading, and its "before" code can be read with `git show`. Round 3 holds the known gaps: things the build plan asks for that the code does not yet do, each with the task that closes it. A gap is not a bug; it is scheduled work recorded in `docs/PROGRESS.md`. The current repository head is commit `a8cc94b`. Every fact below was checked against it.

## 2. Round 1: bugs found while building Phase 0

### BUG-001. The schema helper collided with a column called `name`

**What went wrong.** `src/ht/store/schemas.py` builds every table schema through a small helper. As first written, its first parameter was called `name` (the table's name), and it took the column definitions as keyword arguments, so a call looked like `_t("securities", (...), "...", security_id=STR, name=STR, ...)`. The `securities` table has a column called `name` (the company name). Python saw two values for one parameter and refused the call at import time:

Reconstructed from the error, not from a commit:

```text
TypeError: _t() got multiple values for argument 'name'
```

**How it was found.** `pytest` failed to collect `tests/unit/test_store.py`. Collection imports the test module, the test module imports `ht.store.schemas`, and the `TABLES` dictionary is built at import, so the whole store package was unusable, not just one table.

**Why it mattered.** Nothing in the store could be imported, so no as-of read, no writer and no property test could run. Had the helper been used with positional columns instead, the bug would have hidden until the first `securities` row was written.

**The fix.** The parameter was renamed to `table`, which no table uses as a column name. The call sites did not change.

`src/ht/store/schemas.py`, function `_t`:

```python
def _t(
    table: str,
    key: tuple[str, ...],
    desc: str,
    nullable: frozenset[str] = frozenset(),
    **cols: pa.DataType,
) -> TableSchema:
    return TableSchema(name=table, key=key, columns=cols, nullable=nullable, description=desc)
```

The `securities` entry that triggered the clash still has `name=STR` among its columns, which is the right thing: the fix moved the helper out of the way, not the data.

**How the fix was proved.** `tests/unit/test_store.py` collects and its ten tests pass; commit `1deec45` ("Add the point-in-time store with as-of reads") holds the fixed module. A two-line script that defines the old signature and calls it the old way still reproduces the exact `TypeError`, which is how the message above was checked.

**Lesson.** A helper that forwards `**kwargs` shares one namespace with its own parameters, so give those parameters names that no caller could ever want to pass.

### BUG-002. The as-of reader used a DuckDB method we had not checked

**What went wrong.** `src/ht/store/asof.py` runs one SQL query over the Parquet files and needs the result as an Arrow table. The first version called `fetch_arrow_table()` on the DuckDB result. In the installed DuckDB (version 2.0.1, pinned in `uv.lock`) that name is deprecated in favour of `to_arrow_table()`, and calling it emits a `DeprecationWarning` ("fetch_arrow_table() is deprecated, use to_arrow_table() instead"). The project's `pytest` configuration turns deprecation warnings raised from `ht.*` modules into errors (see BUG-003), so every read through DuckDB failed.

**How it was found.** Two ways at once. `mypy --strict` complained about the `_query` helper, and eight store tests failed: every test that writes rows and then reads them back through `asof` or `security_for_symbol`. Tests that return early on an empty store, such as `test_empty_table_has_the_schema`, kept passing, which pointed at the DuckDB call and not at the writer.

> **Observation.** The note that accompanied the fix says the method "does not exist" in DuckDB 2.0.1. On the installed library it does exist, but it is deprecated and warns. The effect on the test run is the same: a failure in every DuckDB read. The exact `mypy` message was not recorded; what the current code shows is the shape of the type fix.

**Why it mattered.** `asof` is the one read rule for backtests and live trading (chapter 02). A reader that fails on every call, or one that warns on every call and is then silenced, would have blocked Phase 1 or hidden the next real warning.

**The fix.** All DuckDB result handling went into one helper that uses the current method name, annotates the result, and refuses a missing table.

`src/ht/store/asof.py`, function `_query`:

```python
def _query(con: duckdb.DuckDBPyConnection, sql: str, params: list[object]) -> pa.Table:
    table: pa.Table | None = con.sql(sql, params=params).to_arrow_table()
    if table is None:  # pragma: no cover - a SELECT always yields a relation
        raise RuntimeError("query returned no result")
    return table
```

DuckDB ships no type information that `mypy` can use, so `pyproject.toml` lists `duckdb.*` under `ignore_missing_imports` and the result of `.to_arrow_table()` is typed `Any`. Under `--strict`, returning `Any` from a function declared to return `pa.Table` is an error. The annotated local variable gives the value a type, and both `asof` and `all_versions` call `_query` so the cast happens in one place.

**How the fix was proved.** All twelve tests in `tests/unit/test_store.py` and `tests/unit/test_store_property.py` pass, and `make lint` (which includes `mypy --strict`) is clean. Commit `1deec45` holds the fixed module.

**Lesson.** Pin the library, read the installed version's documentation, and never code an API from memory; the build plan makes this working rule 3.

### BUG-003. A third-party deprecation warning tripped our warnings-as-errors rule

**What went wrong.** The test run is configured to treat deprecation warnings as errors, so that a library change in our own code is seen on the day it appears. `exchange_calendars`, which supplies the XNYS calendar (chapter 03), calls `Series.values` on a timezone-aware pandas Series. pandas 3.1.1 answers with a `Pandas4Warning`, a subclass of `DeprecationWarning`, whose message begins "Series.values returning an ndarray that drops timezone information for DatetimeTZDtype is deprecated". Under a rule that turns every `DeprecationWarning` into an error, the calendar tests in `tests/unit/test_calendar.py` fail inside the library.

**How it was found.** Running `pytest` on the calendar tests. Re-running them today with the rule widened to `error::DeprecationWarning` (no module filter) still reproduces the failure, and running with only the `ht.*` rule passes, which is how this story was checked.

**Why it mattered.** The warning is real, but it belongs to `exchange_calendars` and pandas, not to us. We cannot fix it, and a rule that fails the suite on it would push us to drop warnings-as-errors altogether, losing the protection we wanted for our own code.

**The fix.** This is a configuration issue, not a code defect: no line of `src/ht` was wrong. The error rule is scoped to warnings raised from our own modules, and the one third-party warning is ignored by its message, so any other deprecation still shows.

`pyproject.toml`, section `[tool.pytest.ini_options]`:

```toml
filterwarnings = [
    "error::DeprecationWarning:ht.*",
    "ignore:Series.values returning an ndarray:DeprecationWarning",
    "ignore:Series.values returning an ndarray",
]
```

The second line ignores the warning when it is reported as a `DeprecationWarning`; the third catches it whatever category pandas assigns it in a future release. Both match on the message, so a different pandas warning is not hidden.

**How the fix was proved.** `uv run pytest -q` passes with no warnings summary; the calendar tests are among them. The three lines are present in the first commit, `9983ebe`, because the scaffold and the calendar were written before the first commit was made.

**Lesson.** Make warnings fatal for your own code and ignore third-party warnings one message at a time, never by category.

### Lessons from round 1

1. Strict tooling finds bugs at import and at type-check time, before a single row is written; keep `mypy --strict` and warnings-as-errors on from the first commit.
2. A bug fixed before its module is committed leaves no trace in history, so write it down somewhere (here) with the error message, or the lesson is lost.

## 3. Round 2: bugs found while writing this teaching folder and by the property test

Writing chapters 01 to 04 meant reading every cited line and asking whether it did what the text claimed. Four of the five bugs below were found that way. The fifth was found by the as-of property test, which the pre-commit hook runs before every commit. The same reading also closed a gap that was not a bug: commit `2639e46` added a 27th expected-fail placeholder, `test_broker_start_up_asserts_no_shorting_and_margin_multiplier_one` in `tests/invariants/test_placeholders.py`, after chapter 01 noticed that invariant INV-7 (long-only, no margin) had a start-up check in the plan but no test. Nothing was wrong, something was missing; P0-09 owns it.

### BUG-004. Two rows with identical timestamps were returned in file order (fixed in c4b787e)

**What went wrong.** `asof` picks one row per key: the highest `version`, then the latest `ingested_at`. The property test in `tests/unit/test_store_property.py` generated two rows for the same key with the same `version`, the same `known_at` and the same `ingested_at`, but a different `close`. Neither ordering rule separated them, so DuckDB returned whichever row it read first from the Parquet files. Two stores holding the same facts, written in a different order, disagreed about the price.

**How it was found.** The property test failed now and then under the pre-commit hook. `hypothesis` reported it as a flaky failure: the same example passed on one run and failed on the next, because file-read order is not stable. The generator was allowed to build such rows, which the data contract forbids: one key and version carries one fact.

**Why it mattered.** The as-of read is the one read rule for backtests and live (chapter 02). A rule that gives different answers on different machines breaks the replay promise behind every gate result (chapter 04).

**The fix.** Three parts. First, `asof` gained a final tie-breaker so every reader agrees even on bad data.

`src/ht/store/asof.py`, function `asof`:

```python
                SELECT *, row_number() OVER (
                    PARTITION BY {key_cols}
                    ORDER BY version DESC, ingested_at DESC, hash(r) DESC
                ) AS rn
                FROM read_parquet(?, hive_partitioning = false) AS r
```

Second, the writer stops the bad data at the door. `_dedupe` in `src/ht/store/writer.py` walks one batch, writes a row that repeats an earlier one exactly only once (keeping the later `ingested_at`), and raises `SchemaError` with "a correction must be a new version" when two rows claim the same key and version with different content, so nothing from that batch is written.

Third, the property test's generator in `tests/unit/test_store_property.py` now derives the fact and `known_at` from the key and version, so it only produces data the contract allows.

**How the fix was proved.** `test_conflicting_rows_with_identical_timestamps_resolve_the_same_way_everywhere` writes the two conflicting rows in opposite orders into two stores and checks both `asof` answers are equal; `test_conflicting_duplicates_in_one_batch_are_refused` in `tests/unit/test_store.py` checks the `SchemaError` and that nothing was written; `test_repeat_in_one_batch_keeps_the_latest_ingest` checks the exact-repeat path. The property test has passed on every run since.

**Lesson.** When a property test is flaky, the generator is lying about the data contract or the code has an order it does not control; fix both, never retry the test.

### BUG-005. News edits were keyed by version, so as-of returned every edit (fixed in f5184b4)

**What went wrong.** The `news` table's key in `src/ht/store/schemas.py` was `("article_id", "version")`. `asof` returns the latest version per key, so with `version` inside the key every edit of an article was its own key and `asof` returned all knowable edits, not the latest one.

**How it was found.** While writing chapter 02, explaining that "a correction is a new version of the same key" and checking each table's key against that sentence.

**Why it mattered.** News feeds the sentiment features of Phase 1 and the Claude features later. Duplicated articles would have inflated event counts for exactly the stocks with the most edits.

**The fix.** The key is `article_id` alone; the version column does its usual job.

`src/ht/store/schemas.py`, table `news`:

```python
        _t(
            "news",
            ("article_id",),  # versions of one article share the key; asof picks the latest
```

**How the fix was proved.** `test_news_versions_share_a_key_so_asof_returns_the_latest_edit` in `tests/unit/test_store.py` writes two versions of one article, reads before and after the edit, and checks one headline comes back each time while `all_versions` still holds both.

**Lesson.** A column that the read rule already orders by must never be part of the key; check every table against the read rule, not only the first one.

### BUG-006. A guard test asserted against the class name instead of the message (fixed in b7b6ac0)

**What went wrong.** `test_paper_mode_refuses_live_variables` in `tests/invariants/test_live_guard.py` is meant to prove that the live guard refuses to start in paper mode when live broker variables are set, and that the refusal names the variable without leaking its value. The old test ended with `assert "k" not in str(LiveStartRefused)`: the string of the exception class, not of the raised exception. That string is the class's repr and never contains a value, so the assertion could not fail.

**How it was found.** While writing chapter 03 on the live guard and reading the test that was cited as its proof.

**Why it mattered.** The check exists so a secret never reaches a log or an alert. A test that cannot fail gives the same green tick as one that proves it.

**The fix.** The test plants a recognisable value and asserts on the raised exception.

`tests/invariants/test_live_guard.py`, function `test_paper_mode_refuses_live_variables`:

```python
    inputs = replace(good, env={"ALPACA_LIVE_KEY_ID": "very-secret-value"})
    with pytest.raises(LiveStartRefused, match="live broker variables are set") as excinfo:
        assert_may_start(settings, inputs)
    assert "ALPACA_LIVE_KEY_ID" in str(excinfo.value)  # the name is reported
    assert "very-secret-value" not in str(excinfo.value)  # the value never appears
```

**How the fix was proved.** The test passes, and making the guard include the value in its message makes it fail, which the old test did not.

**Lesson.** A security test must be shown to fail when the protection is removed; a green test proves nothing on its own.

### BUG-007. The config docstring listed the layers in the wrong order (fixed in b7b6ac0)

**What went wrong.** The module docstring of `src/ht/core/config.py` listed the mounting of `risk.yaml`, `costs.yaml` and `universe.yaml` as step 4, after the profile overlay. The code mounts them before the profile, which is why a profile can override risk values. This is a documentation defect: the code was right and the text was wrong.

**How it was found.** While writing chapter 03 on configuration layering, by stepping through `load_settings` and comparing it with its own docstring.

**Why it mattered.** A wrong order would lead someone to put a risk override in the wrong file and be surprised when it had no effect.

**The fix.** The docstring now lists the mount as step 3 and the profile as step 4, and says what the mode file can and cannot change.

**How the fix was proved.** No test covers prose. Chapter 03 teaches the order from the code and the docstring now agrees with it; `tests/unit/test_config.py` already proved the code's order.

**Lesson.** Treat a docstring that describes an order as a claim to verify, not a comment to trust.

### BUG-008. The 90% store coverage rule was not enforced anywhere (fixed in e5e30e9)

**What went wrong.** The build plan requires at least 90% branch coverage on `risk/`, `execution/`, `halal/` and `store/`. Nothing measured it: `make test` ran plain `pytest`. This is a process gap turned into a gate, not a code defect. When measured, the store stood at 87%, below the rule (the figure comes from the measurement made when the gate was added; it was not re-measured for this chapter).

**How it was found.** While writing chapter 04 on `make check` and listing what each target enforces.

**Why it mattered.** A rule nobody measures is not a rule, and the store's untested branches were its error paths: null keys, unknown tables, dated symbol lookups.

**The fix.** `make test` now fails below the threshold, and new tests in `tests/unit/test_store.py` cover dated symbol lookups, listing dates, the schema's null and key rules and derived-table registration. Only `ht.store` is measured because it is the only one of the four packages with code; the others join as they are built.

`Makefile`, target `test`:

```make
	uv run pytest --cov=ht.store --cov-branch --cov-fail-under=90 --cov-report=term-missing:skip-covered
```

**How the fix was proved.** `make test` at head reports "Required test coverage of 90% reached. Total coverage: 98.65%" with 80 tests passed and 27 expected failures.

**Lesson.** Every numeric rule in a plan needs a command that fails when the number is missed, or it will drift.

### Lessons from round 2

1. Writing an explanation is a review: four of five bugs appeared when a sentence about the code had to be checked against the code.
2. A property test is only as honest as its generator; when it is flaky, read the data contract again.
3. Prove that a test can fail before trusting it, especially a test about secrets.

## 4. Round 3: known gaps at the end of Phase 0

Each gap names the evidence in `docs/PROGRESS.md` or the code and the task that closes it. None of these is a defect; each is a place where the plan is ahead of the code.

### GAP-001. The prohibited-business list is a draft

`config/universe.yaml` carries a SIC-code exclusion list and a keyword list for the business screen, headed "a draft for the owner to edit in P0-07", together with the ETF allow-list. The file was first marked `owner_approved: TBD-P0-07`. On 2026-11-29 the owner delegated pending decisions (recorded at the top of `docs/PROGRESS.md`: nothing harmful, nothing that costs, no real money), and decision D-11 in `docs/decisions-taken-for-the-owner.md` adopted both drafts provisionally on the owner's behalf. The marker is now `owner_approved: false`, not `true`, so the code still treats the lists as unapproved and the review stays visible. `docs/PROGRESS.md` shows P0-07 as done on the owner's behalf. The gap closes when the owner reviews the lists and sets `owner_approved: true`. Decisions that need a formal record go through ADRs (chapter 04); the delegated ones live in that one file so the owner can read them in one sitting.

### GAP-002. `ht doctor` cannot yet reach any service (the sandbox-key half is closed)

The build plan asks `ht doctor` to check "every external service" and to fail on a sandbox screener key. The second half closed in commit 85d1828. Task P0-06 read Zoya's documentation on 2026-11-29 and recorded in `docs/API_NOTES.md` that its keys are prefixed `sandbox-` or `live-` and that sandbox data "is randomized and does not reflect real-world data"; decision D-17 in `docs/decisions-taken-for-the-owner.md` made that prefix the rule. `cmd_doctor` in `src/ht/cli.py` now fails with exit 1 when `HALAL_API_KEY` starts with one of `SANDBOX_KEY_PREFIXES`, and `test_doctor_fails_on_a_sandbox_screener_key` in `tests/unit/test_cli.py` proves both the failure and that a `live-` key passes. The first half is still open: the command contacts no service except with `--send-test-alert` and ends with a printed note that reachability checks "arrive with P0-06 and P0-09". Those checks need the keys P0-02 is waiting on. `docs/PROGRESS.md` lists P0-11 as in progress for this reason.

### GAP-003. No `pandera` checks

The build plan's tech-stack table names "`pydantic` models and `pandera` checks on every write". `pydantic` is used for the settings and guard models in `src/ht/core/config.py` and `src/ht/core/guard.py`. `pandera` is not a dependency and no table-level check exists. Validation is row-level: `TableSchema.validate_row` in `src/ht/store/schemas.py` checks columns, nulls, timestamps, `version` and `pit_quality` for each row before the writer touches disk. `docs/PROGRESS.md` (P0-08) records this plainly. No task is yet assigned; it is a candidate for the task that first needs column-level statistics.

### GAP-004. "Frozen-clock replay identical twice" is proven only at the clock level

P0-05's done criterion is that a replay with a frozen clock produces identical outputs twice. There is no pipeline to replay yet. What exists is `FrozenClock` in `src/ht/core/clock.py` and `test_frozen_clock_returns_same_moment_twice` in `tests/unit/test_clock.py`, which prove that the clock itself returns the same instant on every call. `ht replay` exits with "not built yet" and names P4-13. The whole-pipeline proof belongs to P4-13.

### GAP-005. The broker-calendar cross-check waits for the broker client

The plan wants XNYS sessions from `exchange_calendars` "cross-checked daily against the broker's calendar". The module docstring of `src/ht/core/calendar.py` says the cross-check "is added with the broker client (P0-09)", and `docs/PROGRESS.md` (P0-05) says the same. Until then the calendar has one source.

### GAP-006. No alert has reached the owner's phone

P0-11's done criterion is a test alert on the owner's phone. `alerter_from_env` in `src/ht/ops/alerts.py` picks Telegram or Slack from `ALERT_BOT_TOKEN` and `ALERT_CHAT_ID` and returns `NullAlerter` when neither is set. The build environment has no bot token (P0-02 is waiting on the owner's keys), so `ht doctor` prints "warn alerts: no bot configured" and `--send-test-alert` has never sent anything real. `tests/unit/test_alerts.py` proves the transports with an injected HTTP function, never the network. Closed when P0-02 supplies the keys and `ht doctor --send-test-alert` is run.

### GAP-007. Commits are unsigned

ADR-0001 (`docs/adr/0001-repository-identity-and-tooling.md`) decides "no commit signing until the owner installs a key of his own", because an unrelated signing key would show every commit as unverified on GitHub. All fifteen commits so far are therefore unsigned and authored under the owner's GitHub no-reply address. Closed when the owner installs a signing key on the build machine; the ADR notes that the identity itself is the owner's to correct.

### GAP-008. The AAOIFI standard text could not be read: the plan's link is dead

The Shariah thresholds in `config/base.yaml` (30% debt, 30% deposits, 5% impermissible income, `standard_version: "SS 21, clauses 3 and 4"`) carry the comment "confirm against the standard text in P0-06". On 2026-11-29 that confirmation failed. The status table in `docs/API_NOTES.md` reads "AAOIFI standard text | no: the plan's source URL returns 404 (checked 2026-11-29)", and its "Still open" list says the thresholds stay marked "from the build plan, not verified" until the owner supplies the standard's text or another official source. The code that will apply them, `halal/`, is a docstring today (P1-09), so nothing runs on an unverified number yet. The gap closes when the owner supplies a copy of Shariah Standard 21 or names another official source, and the comment in `config/base.yaml` becomes a citation.

### Lessons from round 3

1. Record a gap the moment the plan and the code part ways, with the task that closes it; `docs/PROGRESS.md` has an "Unverified or open" column for exactly this.
2. A criterion that cannot be tested yet (a phone, an external service, a pipeline) is stated as unproven, not quietly ticked.
3. Owner decisions are marked `TBD-...` in config so a tool (`ht doctor`) can list them instead of a person having to remember.
4. A source link in a plan is a claim, not a fact; check it on a date and record the result, dead or alive, before anything depends on it (GAP-008).

## Where the docs and the code differ

> **Docs and code differ.** The build plan's tech-stack table says every write has `pydantic` models and `pandera` checks. The code (`src/ht/store/schemas.py`) validates rows with its own `validate_row` and has no `pandera`. Row-level validation is what runs (GAP-003).

> **Docs and code differ, partly closed.** The build plan says `ht doctor` checks every external service and fails on a sandbox screener key. Since 85d1828 the code (`src/ht/cli.py`) fails on a `sandbox-` key; otherwise it checks config and variables only and prints a note that reachability arrives with P0-06 and P0-09 (GAP-002).

---

## Bugs covered

| ID | Story | Where |
|---|---|---|
| BUG-001 | Schema helper parameter `name` collided with the `securities` column `name` | [Section 2](#bug-001-the-schema-helper-collided-with-a-column-called-name) |
| BUG-002 | As-of reader called a deprecated DuckDB method | [Section 2](#bug-002-the-as-of-reader-used-a-duckdb-method-we-had-not-checked) |
| BUG-003 | Third-party deprecation warning under warnings-as-errors (configuration) | [Section 2](#bug-003-a-third-party-deprecation-warning-tripped-our-warnings-as-errors-rule) |
| BUG-004 | As-of read non-deterministic under conflicting duplicate versions (c4b787e) | [Section 3](#bug-004-two-rows-with-identical-timestamps-were-returned-in-file-order-fixed-in-c4b787e) |
| BUG-005 | `news` keyed by version, so as-of returned every edit (f5184b4) | [Section 3](#bug-005-news-edits-were-keyed-by-version-so-as-of-returned-every-edit-fixed-in-f5184b4) |
| BUG-006 | Guard test asserted on the class string, could not catch a leak (b7b6ac0) | [Section 3](#bug-006-a-guard-test-asserted-against-the-class-name-instead-of-the-message-fixed-in-b7b6ac0) |
| BUG-007 | Config docstring listed the layers in the wrong order (documentation, b7b6ac0) | [Section 3](#bug-007-the-config-docstring-listed-the-layers-in-the-wrong-order-fixed-in-b7b6ac0) |
| BUG-008 | 90% store coverage rule not enforced (process gap, e5e30e9) | [Section 3](#bug-008-the-90-store-coverage-rule-was-not-enforced-anywhere-fixed-in-e5e30e9) |
| GAP-001 | Prohibited-business list and ETF allow-list adopted provisionally (D-11), await the owner's review | [Section 4](#gap-001-the-prohibited-business-list-is-a-draft) |
| GAP-002 | `ht doctor` has no reachability check; the sandbox-key check landed in 85d1828 (P0-06, P0-11) | [Section 4](#gap-002-ht-doctor-cannot-yet-reach-any-service-the-sandbox-key-half-is-closed) |
| GAP-003 | No `pandera` checks; validation is row-level | [Section 4](#gap-003-no-pandera-checks) |
| GAP-004 | Frozen-clock replay proven only at clock level (P4-13) | [Section 4](#gap-004-frozen-clock-replay-identical-twice-is-proven-only-at-the-clock-level) |
| GAP-005 | Broker-calendar cross-check waits for P0-09 | [Section 4](#gap-005-the-broker-calendar-cross-check-waits-for-the-broker-client) |
| GAP-006 | No alert has reached the owner's phone (P0-02, P0-11) | [Section 4](#gap-006-no-alert-has-reached-the-owners-phone) |
| GAP-007 | Commits unsigned until the owner installs a key (ADR-0001) | [Section 4](#gap-007-commits-are-unsigned) |
| GAP-008 | The AAOIFI standard text could not be read; the plan's link returns 404 (owner) | [Section 4](#gap-008-the-aaoifi-standard-text-could-not-be-read-the-plans-link-is-dead) |

## Check your understanding

1. Why did BUG-001 break every store test and not only the `securities` table?
2. In BUG-002, why did `test_empty_table_has_the_schema` keep passing while eight other store tests failed?
3. What would be lost if the third line of `filterwarnings` were replaced by `ignore::DeprecationWarning`?
4. Why is BUG-003 called a configuration issue rather than a code defect, and why does the distinction matter?
5. In BUG-004, why was a hash tie-breaker in `asof` not enough on its own, and what does `_dedupe` add?
6. Which of GAP-001 to GAP-008 can be closed without any decision or key from the owner, and which part of the code changes?

<details>
<summary>Answers</summary>

1. The `TABLES` dictionary in `src/ht/store/schemas.py` is built when the module is imported, and every store module imports it. The `TypeError` was raised during that import, so `pytest` could not even collect `tests/unit/test_store.py` (BUG-001).
2. `asof` in `src/ht/store/asof.py` returns `schema.arrow_schema().empty_table()` before any DuckDB query when the table has no files, so the deprecated method was never reached. Only tests that wrote rows and read them back hit `_query` (BUG-002).
3. Every deprecation warning in the whole suite would be silenced, including those raised from `ht.*`, which the first line turns into errors. The current third line matches only the one pandas message, so any other deprecation still shows (BUG-003).
4. No line in `src/ht` was wrong; a third-party library warned and our test configuration made the warning fatal. The fix lives in `pyproject.toml`. Calling it a defect would suggest the calendar code needed changing, which would send a future reader to the wrong file.
5. The hash only makes every reader agree on which of two conflicting rows wins; it does not make the data right. `_dedupe` in `src/ht/store/writer.py` refuses a batch with two different rows for one key and version, so the conflict is reported at write time instead of silently resolved at read time (BUG-004).
6. GAP-004 (a pipeline to replay, P4-13) and GAP-005 (the broker client, P0-09) are closed by building code; GAP-003 by adding `pandera` checks next to `validate_row`. GAP-001 (the owner's review of the adopted lists), the open half of GAP-002 (the keys the reachability checks would use), GAP-006 (a bot token), GAP-007 (a signing key) and GAP-008 (a copy of the standard) each need the owner first, as `docs/PROGRESS.md`, `docs/API_NOTES.md` and `docs/decisions-taken-for-the-owner.md` record.

</details>
