# 05. Bugs and known gaps

What you will learn:

- The eleven defects found so far, each told as a story with the evidence, the fix and the proof
- Why the first three have no separate fixing commit, and how the later eight are tied to the commit that fixed them
- How strict tooling (warnings as errors, strict types, a property test) finds problems before any real data arrives
- How writing teaching material found seven of the eleven, by forcing every claim to be checked against the code
- The difference between a code defect, a configuration issue, a documentation defect and a process gap, and why we label them honestly
- Why a test that passes can still be wrong (BUG-006), why a property test's generator must follow the data contract (BUG-004), and why a list copied from examples is not the list (BUG-009)
- The known gaps between the build plan and the code at the end of Phase 0: the eight still open, with the task or the owner decision that closes each one, and the six already closed, with the commit that closed them
- The lessons to carry to other projects

Before this, read: [chapter 02](02-point-in-time-data.md) (the store the first two bugs live in) and [chapter 04](04-tech-stack-and-working-rules.md) (the test and type tools that found them).

---

## 1. How to read this chapter

Phase 0 was first built as a run of seven commits, all made before the first push to GitHub. A bug found while writing a module in that run was fixed before the module was committed. So the three bugs of round 1 have no fixing commit of their own: the fix is inside the commit that introduced the module, and the "before" code survives only in the error messages we kept. Where this chapter quotes an old line, it says so and labels it as reconstructed.

Round 2 came later, when this teaching folder was written and the pre-commit hook kept running the property test. Each of those five bugs has a real fixing commit, named in its heading, and its "before" code can be read with `git show`. Round 3 came when [chapter 06](06-the-broker-and-the-service-checks.md) was written on 2026-12-02: three small defects in the new broker and service-check code, all fixed the same day in commit `0a03bda`.

After the bug rounds come the known gaps (section 5): things the build plan asks for that the code does not yet do, or facts about the outside world that the plan did not expect, each with the task or decision that closes it. A gap is not a bug; it is scheduled work or a pending decision, recorded in `docs/PROGRESS.md` or `docs/API_NOTES.md`. When a gap is closed it moves to section 6 with the commit that closed it, and keeps its number. A gap that turns out to be a defect and is fixed becomes a bug story, and section 6 keeps one line pointing to it. The current repository head is commit `0a03bda` (2026-12-02). Every fact below was checked against it.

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

Writing chapters 01 to 04 meant reading every cited line and asking whether it did what the text claimed. Four of the five bugs below were found that way. The fifth was found by the as-of property test, which the pre-commit hook runs before every commit. The same reading also closed a gap that was not a bug: commit `2639e46` added a 27th expected-fail placeholder, `test_broker_start_up_asserts_no_shorting_and_margin_multiplier_one` in `tests/invariants/test_placeholders.py`, after chapter 01 noticed that invariant INV-7 (long-only, no margin) had a start-up check in the plan but no test. Nothing was wrong, something was missing. P0-09 owned it and has since delivered it: commit e78276a deleted that placeholder and added the real test, `tests/invariants/test_broker_account.py` ([chapter 06](06-the-broker-and-the-service-checks.md), section 6), so the count of placeholders is 26 again.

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

**How the fix was proved.** When the gate was added, `make test` reported "Required test coverage of 90% reached. Total coverage: 98.65%" with 80 tests passed and 27 expected failures. At commit 0a03bda on 2026-12-02 the coverage line is the same, with 112 passed, 4 deselected and 26 expected failures.

**Lesson.** Every numeric rule in a plan needs a command that fails when the number is missed, or it will drift.

### Lessons from round 2

1. Writing an explanation is a review: four of five bugs appeared when a sentence about the code had to be checked against the code.
2. A property test is only as honest as its generator; when it is flaky, read the data contract again.
3. Prove that a test can fail before trusting it, especially a test about secrets.

## 4. Round 3: bugs found while writing chapter 06

[Chapter 06](06-the-broker-and-the-service-checks.md) teaches the broker client and the service checks that commit e78276a added. Explaining that code line by line, on the day it was written, turned up three defects. None had done any harm: no job calls the code yet and no order can be sent. They were first recorded in this chapter as GAP-012, GAP-013 and GAP-014, and commit `0a03bda` ("Fix three defects in the broker client and the service checks") fixed all three the same day. Each "before" can be read with `git show 0a03bda`.

### BUG-009. Listing open orders raised on a status the paper account really returns (fixed in 0a03bda)

**What went wrong.** `OrderStatus` in `src/ht/broker/base.py` listed seven states: `accepted`, `new`, `partially_filled`, `filled`, `canceled`, `expired` and `rejected`. `AlpacaBroker.open_orders` in `src/ht/broker/alpaca.py` converted each order's status with `OrderStatus(...)`, and it did so after the `try` block that wraps the SDK call. A status outside the list therefore raised a plain `ValueError`, not a `BrokerError`. The broker has more states than seven: the probe-order table in `docs/API_NOTES.md` (2026-12-02) shows the paper account answering a whole-share order with `pending_new` and then `new`. With a fake trading client returning one open order in that state, `open_orders()` raised "'pending_new' is not a valid OrderStatus".

**How it was found.** While writing chapter 06, section 5, which lists the order states: the list in the code was set beside the probe table in the notes, and the table had a word the list did not. A fake client then confirmed the failure.

**Why it mattered.** Nothing called `open_orders` in a job yet. It would have mattered in P4-01: an order is `pending_new` for a moment right after it is sent, which is exactly when the execution code lists open orders. A crash there would stop a trading job halfway through, with an order at the broker that our side had not recorded. And a bare `ValueError` slips past every handler written for `BrokerError`.

**The fix.** Two parts. `OrderStatus` now mirrors every status the official SDK can report, eighteen in all, and gained a property, `is_open`, that answers the question the execution layer will ask ("can this order still fill, or does it still need cancelling?"). And the conversion moved into one small function that turns an unknown word into a `BrokerError` that names it.

`src/ht/broker/alpaca.py`, function `_status`:

```python
def _status(value: object) -> OrderStatus:
    raw = str(getattr(value, "value", value))
    try:
        return OrderStatus(raw)
    except ValueError:
        raise BrokerError(f"the broker reported an order status we do not know: {raw}") from None
```

An order status is not a secret, so this error, unlike the ones in chapter 06, section 10, says which word was not understood.

**How the fix was proved.** `test_open_orders_understands_every_status_the_sdk_can_return` in `tests/unit/test_broker.py` does two things. It imports the SDK's own status list and asserts that every value in it is also in ours, so an SDK upgrade that adds a status fails the test before it fails a job. And it feeds the client an open order with status `pending_new` and checks the result is `OrderStatus.PENDING_NEW`, that it counts as open, and that `FILLED` does not. `test_an_unknown_order_status_is_a_broker_error_naming_it` feeds it the invented status `brand_new_status` and expects a `BrokerError` containing that word.

**Lesson.** When your code mirrors someone else's list, copy the whole list from its source and let a test compare the two; a list typed from the examples you happened to see is only a sample.

### BUG-010. The clock check counted the time of an earlier request as clock skew (fixed in 0a03bda)

**What went wrong.** The build plan halts trading if our clock and the broker's differ by more than 2 seconds, and `ht doctor` checks that difference. `_service_checks` in `src/ht/cli.py` took the reference time once, then ran the account check (two requests to the broker), and only then ran the clock check with that earlier time.

Before the fix (at 4e0acf8), in `_service_checks`:

```python
            now = datetime.now(tz=UTC)
            results.append(check_broker_account(broker))
            results.append(check_broker_clock(broker, now))
```

The clock check subtracted `now` from the broker's timestamp. So the number it reported was the true skew plus however long the two account requests had taken, plus the travel time of the clock request itself.

**How it was found.** While writing chapter 06, section 14, when the sentence "it subtracts our time from the broker's" had to say which moment "our time" was.

**Why it mattered.** The error could only overstate the skew, so it was on the safe side, and the check only reports today. But on a slow connection the account requests alone could take more than 2 seconds, and `ht doctor` would have printed `FAIL broker clock` and exited 1 with two clocks that agree. Once the scheduler (P4-06) turns this measurement into a reason to halt a trading job, a slow network would have meant a lost trading day.

**The fix.** `check_broker_clock` now takes a clock instead of a moment, reads our time just before and just after the one request, and compares the broker's timestamp with the middle of the two readings.

`src/ht/ops/reach.py`, function `check_broker_clock`:

```python
        before = clock.now()
        theirs = broker.clock().ts
        after = clock.now()
        midpoint = before + (after - before) / 2
        skew = abs((theirs - midpoint).total_seconds())
```

The broker stamps its time somewhere between our two readings. If the trip out and the trip back take about as long as each other, that stamp belongs to the midpoint, so the travel time cancels out. The clock is the injectable `Clock` of [chapter 03](03-configuration-clock-and-the-live-guard.md), section 12: `ht doctor` passes a `SystemClock`, and tests pass a clock they control.

**How the fix was proved.** `test_clock_skew_ignores_the_time_the_read_itself_takes` in `tests/unit/test_reach.py` uses a `SteppingClock` that jumps 3 seconds between the two readings (a read that "took" 3 seconds) and a stub broker whose timestamp sits exactly in the middle. The check is `ok` and reports "0.00 s"; measured against the first reading alone, the same case reads 1.5 seconds. `test_clock_skew_over_two_seconds_fails` still checks that 0.4 seconds passes and 2.5 seconds fails. The real account shows the same effect: in the build environment on 2026-12-02, `ht doctor` printed a difference of 0.42 seconds before the fix and 0.00 seconds after it. Most of the 0.42 had been the account read.

**Lesson.** Measure a difference around the event itself; a reference taken earlier measures everything that happened in between as well.

### BUG-011. A service check raised on a well-formed answer of the wrong shape (fixed in 0a03bda)

**What went wrong.** The docstring of `src/ht/ops/reach.py` promises that each check "returns a `CheckResult` and never raises". The wrapper that keeps the promise, `_safe`, caught `BrokerError`, network errors and `ValueError`. An answer with HTTP 200 whose JSON lacks the expected field raises `KeyError`, which was not on the list. With a fake `get`, `check_fred` given a 200 answer with the body `{}` raised `KeyError: 'seriess'`, while a body that was not JSON at all was handled. `check_edgar` read `["name"]` the same way.

**How it was found.** While writing chapter 06, section 15, by asking of the sentence "never raises" which exceptions the wrapper lets through, and then trying the simplest one.

**Why it mattered.** `ht doctor` would have ended with a traceback at that service and printed nothing for the services after it, on exactly the day a service changed its response, which is a day the report is needed. It harmed nothing else.

**The fix.** `_safe` now has a second group of exceptions for answers that arrive but do not look as expected.

`src/ht/ops/reach.py`, function `_safe`:

```python
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return CheckResult(Level.FAIL, name, f"not reachable ({type(exc).__name__})")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        return CheckResult(Level.FAIL, name, f"unexpected answer ({type(exc).__name__})")
```

The two groups give two different messages, and the difference is useful: "not reachable" points at the network or the key, "unexpected answer" points at a service that changed. `ValueError` moved to the second group, so a body that is not JSON now reads "unexpected answer (JSONDecodeError)".

**How the fix was proved.** `test_a_malformed_answer_is_a_failure_not_an_exception` in `tests/unit/test_reach.py` gives `check_fred` the body `{}` and then a body with an empty `seriess` list (an `IndexError`), and gives `check_edgar` a JSON list where an object is expected (a `TypeError`). Each comes back as a `FAIL` result and none raises.

**Lesson.** "Never raises" is a claim about every input; test it with the ugliest answer you can build, not only with a dead network.

### Lessons from round 3

1. A list that mirrors an outside source is checked against that source by a test, not by eye (BUG-009).
2. A measurement names its own start and end. If either was taken for another purpose, the number means something else (BUG-010).
3. A promise in a docstring is a test waiting to be written (BUG-011).
4. Recording a defect at once, with its evidence, cost a few paragraphs and made the fix a matter of hours. All three went from "found" to "fixed with a test" on the same day.

## 5. Known gaps that are still open

Each gap names the evidence in `docs/PROGRESS.md`, `docs/API_NOTES.md` or the code, and the task or decision that closes it. None of these is a defect; each is a place where the plan is ahead of the code, or where the outside world differs from what the plan assumed. Six gaps are closed and listed in section 6: GAP-001, GAP-002 and GAP-005 as short stories, and GAP-012 to GAP-014 as pointers to the bug stories they became.

### GAP-003. No `pandera` checks

The build plan's tech-stack table names "`pydantic` models and `pandera` checks on every write". `pydantic` is used for the settings and guard models in `src/ht/core/config.py` and `src/ht/core/guard.py`. `pandera` is not a dependency and no table-level check exists. Validation is row-level: `TableSchema.validate_row` in `src/ht/store/schemas.py` checks columns, nulls, timestamps, `version` and `pit_quality` for each row before the writer touches disk. `docs/PROGRESS.md` (P0-08) records this plainly. No task is yet assigned; it is a candidate for the task that first needs column-level statistics.

### GAP-004. "Frozen-clock replay identical twice" is proven only at the clock level

P0-05's done criterion is that a replay with a frozen clock produces identical outputs twice. There is no pipeline to replay yet. What exists is `FrozenClock` in `src/ht/core/clock.py` and `test_frozen_clock_returns_same_moment_twice` in `tests/unit/test_clock.py`, which prove that the clock itself returns the same instant on every call. `ht replay` exits with "not built yet" and names P4-13. The whole-pipeline proof belongs to P4-13.

### GAP-006. The owner has not yet confirmed that the test alert reached his phone

P0-11's first done criterion is "a test alert reaches the owner's phone". Most of this gap closed on 2026-12-02. The owner configured a Slack incoming webhook: `ALERT_BOT_TOKEN` holds its URL, and `alerter_from_env` in `src/ht/ops/alerts.py` picks `SlackAlerter` from the shape of that value. `ht doctor --send-test-alert` then delivered one test alert through the webhook, and one ping to the dead-man URL was accepted with an HTTP 2xx status (`docs/API_NOTES.md`, "Alerts and the dead-man check"). "Delivered" means Slack's server accepted the message. Whether a notification then appeared on the owner's phone is something only he can see, and it is the one part still open: `docs/PROGRESS.md` lists P0-11 as "done, one criterion for the owner to confirm". Closed when the owner says the alert arrived.

### GAP-007. Commits are unsigned

ADR-0001 (`docs/adr/0001-repository-identity-and-tooling.md`) decides "no commit signing until the owner installs a key of his own", because an unrelated signing key would show every commit as unverified on GitHub. All twenty-one commits so far are therefore unsigned and authored under the owner's GitHub no-reply address. Closed when the owner installs a signing key on the build machine; the ADR notes that the identity itself is the owner's to correct.

### GAP-008. The AAOIFI standard text could not be read: the plan's link is dead

The Shariah thresholds in `config/base.yaml` (30% debt, 30% deposits, 5% impermissible income, `standard_version: "SS 21, clauses 3 and 4"`) carry the comment "confirm against the standard text in P0-06". On 2026-11-29 that confirmation failed. The status table in `docs/API_NOTES.md` reads "AAOIFI standard text | no: the plan's source URL returns 404", and its "Still open" list says the thresholds stay marked "from the build plan, not verified" until the owner supplies the standard's text or another official source. The owner's review of 2026-12-02 approved the thresholds as his decision (D-01); that settles who chose them, not whether they match the standard's text. The code that will apply them, `halal/`, is a docstring today (P1-09), so nothing runs on an unverified number yet. The gap closes when the owner supplies a copy of Shariah Standard 21 or names another official source, and the comment in `config/base.yaml` becomes a citation.

### GAP-009. There is no news archive before 2026-04-29, so the news-history plan cannot run as written

The build plan describes the news source as Alpaca's news API with Benzinga articles "since 2015" at "130+ articles/day", and builds two tasks on it: P1-04 backfills all articles since 2015, and P3-01 scores that archive with a frozen local sentiment model (FinBERT) to make historical news features.

The live calls of 2026-12-02 found something else (`docs/API_NOTES.md`, finding 3). The news endpoint returned nothing for any date before 2026-04-29: sample days in 2015, 2018, 2021, 2024 and 2025 were all empty, and the earliest article at all is dated 2026-04-29. Every article from then on has the source `fiscal.ai`; no Benzinga article appeared in any sample. Volume is about 1,500 articles a day (1,640 on 2026-11-18, 1,490 on 2026-11-24). The articles are short, carry no author, and cover non-US tickers too. This is what this account sees; whether another plan or provider has the older archive was not tested.

Why it matters. Working rule 10 says a model may consume only feature families that exist in both training and serving. With no history, the FinBERT news family cannot be part of a model trained on past years. The notes draw the consequence: it becomes a forward-collected family, like the Claude features, earning weight only after enough live history has built up. The Claude cost estimate was redone for the real volume: roughly $6 a month on Haiku 5.5 at list price, still inside the budget.

This is a stop-and-ask item, and the decision is the owner's. The notes give three choices: (a) accept news as a forward-only family and start collecting now; (b) find a licensed historical archive, paid or free; (c) use SEC 8-K filings as the historical event text. Until he decides, P1-04's backfill covers 2026-04-29 onward only and P3-01 is blocked (`docs/PROGRESS.md`, "Phase 1 onward"). No news code exists yet, so nothing was built on the wrong assumption. Closed when the owner chooses; the choice then belongs in an ADR, like every decision the plan left open.

### GAP-010. The paper account allows 4x margin and shorting and must be changed before paper orders

INV-7 forbids borrowing and short selling, and the build plan asks that the broker account itself have both switched off. Read on 2026-12-02, the paper account has `multiplier: "4"`, `shorting_enabled: true`, and in its configuration `max_margin_multiplier: "4"` and `no_shorting: false` (`docs/API_NOTES.md`, finding 9). That is how the broker creates a paper account.

The code already reacts correctly. `assert_account_safe` in `src/ht/broker/base.py` refuses such an account, `test_the_default_alpaca_paper_account_is_refused` in `tests/invariants/test_broker_account.py` proves it with exactly these values, and every run of `ht doctor` prints a `warn` line saying "trading would be refused: account refused: no_shorting is false; max_margin_multiplier is 4, not 1". It is a warning and not a failure only because nothing can send an order yet (ADR-0004, decision 4); from P4-01 the same condition fails `ht doctor` and stops every trading job.

What is open is the account, not the code. Before paper orders are enabled (P4-15) the owner sets `no_shorting: true` and `max_margin_multiplier: "1"` on the paper account's configuration, or asks for it to be done. ADR-0004 records why the code does not change it unasked: it is the owner's account. Closed when `ht doctor` prints `ok` for the broker account. [Chapter 06](06-the-broker-and-the-service-checks.md), section 6, explains margin and shorting in plain words.

### GAP-011. Selling a position worth under $1 is untested

The micro profile will hold positions of a dollar or two, and `config/profiles/micro.yaml` has `close_positions_below_usd: 1.00` with the comment "close in full, never leave dust". So the system plans to sell positions worth less than $1. The broker's documentation states a $1 minimum for buys and says nothing about small sells (`docs/API_NOTES.md`: "Selling under $1. Not stated"). The probe orders of 2026-12-02 showed that a buy worth $0.28 is refused, but they could not test a sell, because the probes were priced so that none would fill and there was never a position to sell.

If the broker refuses such a sale, a small position could be stuck in the account, which matters most for a holding that turns non-compliant. `docs/API_NOTES.md` lists it under "Still open": it "needs a filled probe during market hours". Closed when one small buy is allowed to fill on the paper account and the sale of part of it worth under $1 is tried, with the result recorded in the notes. The owner's hand-placed $1 order before go-live (P5-04) is a second chance to observe it on the live account.

### Lessons from the gaps

1. Record a gap the moment the plan and the code part ways, with the task that closes it; `docs/PROGRESS.md` has an "Unverified or open" column for exactly this.
2. A criterion that cannot be tested yet (a phone, an external service, a pipeline) is stated as unproven, not quietly ticked. GAP-006 shows the fine line: "Slack accepted it" is proven, "it reached the phone" is not.
3. Owner decisions are marked `TBD-...` in config so a tool (`ht doctor`) can list them instead of a person having to remember.
4. A source link in a plan is a claim, not a fact; check it on a date and record the result, dead or alive, before anything depends on it (GAP-008).
5. A plan's description of an outside service is also a claim. A few read-only calls in the first phase found that a whole data source was not what the plan described (GAP-009), months before any work depended on it.
6. When the real world fails a safety check, fix the world, not the check: the paper account is to be changed, and the assertion stays as strict as it was (GAP-010).
7. A gap is allowed to turn out to be a bug. GAP-012 to GAP-014 were written down as gaps the moment they were seen and became BUG-009 to BUG-011 once fixed; the numbering keeps both halves of the history.

## 6. Closed gaps

The first three were listed as open when this folder was first written at commit a8cc94b. They are kept, with their numbers, as short stories: what was missing, what closed it, and how the closing was proved. The last three were defects, so their stories are bug stories in section 4, and one line each stays here so that the numbers can still be looked up.

### GAP-001. The prohibited-business list and the ETF allow-list were drafts (closed in 2b8c907)

**What was missing.** `config/universe.yaml` carries a SIC-code exclusion list and a keyword list for the business screen, together with the ETF allow-list. The file was first marked `owner_approved: TBD-P0-07`. On 2026-11-29, under the owner's delegation, decision D-11 in `docs/decisions-taken-for-the-owner.md` adopted both drafts provisionally and set the marker to `owner_approved: false`, not `true`, so the code still treated the lists as unapproved and the owner's review stayed visible.

**How it was closed.** On 2026-12-02 the owner reviewed the decisions file and approved D-01 to D-17, asking that `owner_approved: true` be kept on the draft ETF list. Commit 2b8c907 set the flag to `true` in `config/universe.yaml`, rewrote the file's header comment to say who approved it and when, and recorded the review, with the owner's message quoted, at the end of the decisions file. The one flag covers both lists held in that file. The same review ended the delegation.

**How the closing was proved.** The flag is in the resolved configuration, so the config hash that `ht doctor` prints changed with that commit, from one beginning `eda9ecd2` to one beginning `d10e81aa` ([chapter 03](03-configuration-clock-and-the-live-guard.md), section 5). `docs/PROGRESS.md` shows P0-07 as "done (free path)".

**Lesson.** Mark a borrowed decision as borrowed in the data itself, so that the approval is one visible change and not a matter of memory.

### GAP-002. `ht doctor` could not reach any service (closed in e78276a)

**What was missing.** The build plan asks `ht doctor` to check "every external service" and to fail on a sandbox screener key. The second half closed first, in commit 85d1828: `cmd_doctor` in `src/ht/cli.py` fails with exit 1 when `HALAL_API_KEY` starts with one of `SANDBOX_KEY_PREFIXES` (decision D-17), and `test_doctor_fails_on_a_sandbox_screener_key` in `tests/unit/test_cli.py` proves it. The first half stayed open: the command contacted no service and ended with a note that the checks would "arrive with P0-06 and P0-09", because the build environment had no keys.

**How it was closed.** The owner added the keys (his review of 2026-12-02 says so), and commit e78276a added `src/ht/ops/reach.py`: one small read each for the broker account, the broker clock, a quote, the broker calendar, FRED and EDGAR. `ht doctor` runs them after its local checks and prints one `ok`, `warn` or `FAIL` line each; `--offline` skips them; a service with no key is skipped with a note. ADR-0004 records the design. [Chapter 06](06-the-broker-and-the-service-checks.md), sections 15 and 16, teaches it.

**How the closing was proved.** `tests/unit/test_reach.py` covers every check with fakes, including an unreachable broker and a timeout. In the build environment on 2026-12-02, all six checks ran against the real services, none failed, and `ht doctor` exited 0. What remains is not a gap in this command but two clients that do not exist yet: the halal screener and the Claude API get a real check when their clients are built (P1-09 and P1-14), and until then their lines say so.

**Lesson.** A health check that only confirms a key is present has not checked the key; make one harmless real call.

### GAP-005. The broker-calendar cross-check waited for the broker client (closed in e78276a)

**What was missing.** The plan wants XNYS sessions from `exchange_calendars` "cross-checked daily against the broker's calendar". Until the broker client existed, the calendar had one source.

**How it was closed.** Commit e78276a added `AlpacaBroker.sessions` in `src/ht/broker/alpaca.py`, which reads the broker's own calendar, and `calendar_mismatches` in `src/ht/broker/checks.py`, which compares it with ours: days only one side has, and days whose open or close time differs. `ht doctor` runs the comparison for the next 14 days.

**How the closing was proved.** `test_broker_sessions_and_calendar_cross_check` in `tests/unit/test_broker.py` builds each kind of disagreement around Thanksgiving 2026 and checks each is reported. Against the real paper account, `test_broker_calendar_agrees_with_ours_for_the_next_month` in `tests/integration/test_alpaca_paper.py` passed on 2026-12-02. One word of the plan is still ahead of the code: "daily". Nothing schedules the comparison yet; it runs when `ht doctor` or `make test-paper` is run, and the scheduler is P4-06. The docstring of `src/ht/core/calendar.py` now says where the cross-check lives (`ht.broker.checks`) and why it is not in `core`: `core` imports nothing above it (updated in 0a03bda).

**Lesson.** Two independent sources that should agree are a free test; compare them before the day one of them is wrong.

### GAP-012, GAP-013 and GAP-014. Three defects in the broker client and the service checks (closed in 0a03bda)

- GAP-012, `OrderStatus` had no `pending_new`, so `open_orders` could raise: fixed, see BUG-009 in section 4.
- GAP-013, the clock check measured from before the account read: fixed, see BUG-010 in section 4.
- GAP-014, a service check could raise on an unexpected answer shape: fixed, see BUG-011 in section 4.

## Where the docs and the code differ

> **Docs and code differ.** The build plan's tech-stack table says every write has `pydantic` models and `pandera` checks. The code (`src/ht/store/schemas.py`) validates rows with its own `validate_row` and has no `pandera`. Row-level validation is what runs (GAP-003).

> **Docs and code differ, nearly closed.** The build plan says `ht doctor` checks every external service and fails on a sandbox screener key. Since 85d1828 the code (`src/ht/cli.py`) fails on a `sandbox-` key, and since e78276a it reads the broker, market data, FRED and EDGAR (GAP-002, closed). The halal screener and the Claude API are not contacted until their clients exist.

> **Docs and code differ.** The build plan describes a Benzinga news archive since 2015. The account's news feed starts on 2026-04-29 and comes from `fiscal.ai` (`docs/API_NOTES.md`, finding 3). No news code exists yet; the plan waits for the owner's decision (GAP-009).

> **Docs and code differ, now closed.** The docstring of `src/ht/ops/reach.py` says a check "never raises". Until commit 0a03bda `_safe` in the same file did not catch `KeyError`, so a 200 answer with an unexpected shape raised. It now reports such an answer as a failed check (BUG-011).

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
| BUG-009 | `OrderStatus` lacked `pending_new`, so `open_orders` raised a bare `ValueError` (0a03bda; was GAP-012) | [Section 4](#bug-009-listing-open-orders-raised-on-a-status-the-paper-account-really-returns-fixed-in-0a03bda) |
| BUG-010 | The clock check counted an earlier request's duration as clock skew (0a03bda; was GAP-013) | [Section 4](#bug-010-the-clock-check-counted-the-time-of-an-earlier-request-as-clock-skew-fixed-in-0a03bda) |
| BUG-011 | A service check raised `KeyError` on a 200 answer of the wrong shape (0a03bda; was GAP-014) | [Section 4](#bug-011-a-service-check-raised-on-a-well-formed-answer-of-the-wrong-shape-fixed-in-0a03bda) |
| GAP-003 | No `pandera` checks; validation is row-level (open) | [Section 5](#gap-003-no-pandera-checks) |
| GAP-004 | Frozen-clock replay proven only at clock level (open, P4-13) | [Section 5](#gap-004-frozen-clock-replay-identical-twice-is-proven-only-at-the-clock-level) |
| GAP-006 | Slack accepted the test alert and the dead-man ping was accepted on 2026-12-02; the owner's confirmation that it reached his phone is open | [Section 5](#gap-006-the-owner-has-not-yet-confirmed-that-the-test-alert-reached-his-phone) |
| GAP-007 | Commits unsigned until the owner installs a key (open, ADR-0001) | [Section 5](#gap-007-commits-are-unsigned) |
| GAP-008 | The AAOIFI standard text could not be read; the plan's link returns 404 (open, owner) | [Section 5](#gap-008-the-aaoifi-standard-text-could-not-be-read-the-plans-link-is-dead) |
| GAP-009 | No news archive before 2026-04-29 and the feed is not Benzinga; the FinBERT history plan cannot run as written (open, owner decision pending) | [Section 5](#gap-009-there-is-no-news-archive-before-2026-04-29-so-the-news-history-plan-cannot-run-as-written) |
| GAP-010 | The paper account is 4x margin with shorting on; to be changed before P4-15 (open, owner) | [Section 5](#gap-010-the-paper-account-allows-4x-margin-and-shorting-and-must-be-changed-before-paper-orders) |
| GAP-011 | Selling a position worth under $1 is untested (open, needs a filled paper probe) | [Section 5](#gap-011-selling-a-position-worth-under-1-is-untested) |
| GAP-001 | Prohibited-business list and ETF allow-list were drafts; approved by the owner on 2026-12-02 (closed, 2b8c907) | [Section 6](#gap-001-the-prohibited-business-list-and-the-etf-allow-list-were-drafts-closed-in-2b8c907) |
| GAP-002 | `ht doctor` had no reachability checks; built in `ops/reach.py` (closed, e78276a) | [Section 6](#gap-002-ht-doctor-could-not-reach-any-service-closed-in-e78276a) |
| GAP-005 | Broker-calendar cross-check waited for the broker client (closed, e78276a) | [Section 6](#gap-005-the-broker-calendar-cross-check-waited-for-the-broker-client-closed-in-e78276a) |
| GAP-012, GAP-013, GAP-014 | Three defects found while writing chapter 06 (closed, 0a03bda; now BUG-009 to BUG-011) | [Section 6](#gap-012-gap-013-and-gap-014-three-defects-in-the-broker-client-and-the-service-checks-closed-in-0a03bda) |

## Check your understanding

1. Why did BUG-001 break every store test and not only the `securities` table?
2. In BUG-002, why did `test_empty_table_has_the_schema` keep passing while eight other store tests failed?
3. What would be lost if the third line of `filterwarnings` were replaced by `ignore::DeprecationWarning`?
4. In BUG-010, `ht doctor` reported 0.42 seconds of clock difference before the fix and 0.00 after it, against the same broker on the same day. Where did the 0.42 come from, and why does comparing with the midpoint of two readings remove it?
5. In BUG-004, why was a hash tie-breaker in `asof` not enough on its own, and what does `_dedupe` add?
6. Sort the open gaps into those that code alone can close and those that need the owner first. Which six gaps were closed, and by which commits?

<details>
<summary>Answers</summary>

1. The `TABLES` dictionary in `src/ht/store/schemas.py` is built when the module is imported, and every store module imports it. The `TypeError` was raised during that import, so `pytest` could not even collect `tests/unit/test_store.py` (BUG-001).
2. `asof` in `src/ht/store/asof.py` returns `schema.arrow_schema().empty_table()` before any DuckDB query when the table has no files, so the deprecated method was never reached. Only tests that wrote rows and read them back hit `_query` (BUG-002).
3. Every deprecation warning in the whole suite would be silenced, including those raised from `ht.*`, which the first line turns into errors. The current third line matches only the one pandas message, so any other deprecation still shows (BUG-003).
4. The reference time was taken before the account check, which makes two requests to the broker, so the number included the time those requests took, plus the travel time of the clock request (`_service_checks` in `src/ht/cli.py` before 0a03bda). The fixed `check_broker_clock` in `src/ht/ops/reach.py` reads our clock just before and just after the one clock request; the broker's stamp falls between the two, so against their midpoint the travel time cancels out. `test_clock_skew_ignores_the_time_the_read_itself_takes` proves it with a clock that jumps 3 seconds during the read (BUG-010).
5. The hash only makes every reader agree on which of two conflicting rows wins; it does not make the data right. `_dedupe` in `src/ht/store/writer.py` refuses a batch with two different rows for one key and version, so the conflict is reported at write time instead of silently resolved at read time (BUG-004).
6. Code alone: GAP-003 (add `pandera` checks next to `validate_row`) and GAP-004 (a pipeline to replay, P4-13). GAP-011 needs no decision but does need one small paper order to fill during market hours. The owner first: GAP-006 (his word that the alert arrived), GAP-007 (a signing key), GAP-008 (a copy of the standard), GAP-009 (the choice about news history) and GAP-010 (two settings on his paper account). Closed: GAP-001 by 2b8c907 (the owner's approval recorded), GAP-002 and GAP-005 by e78276a (the service checks and the calendar cross-check), and GAP-012 to GAP-014 by 0a03bda, where they became BUG-009 to BUG-011 (sections 4 and 6; `docs/PROGRESS.md` and `docs/API_NOTES.md` record the rest).

</details>
