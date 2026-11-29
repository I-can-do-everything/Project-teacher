# 02. Point-in-time data

What you will learn:

- What look-ahead bias is, and why a leaky backtest is the project's worst failure
- What `known_at` means and why the as-of rule is "strictly before t"
- Why rows are never updated or deleted, and how a correction becomes a new `version`
- What `pit_quality` says about a row, and the rule for data loaded today about the past
- How `asof()` is one DuckDB query over Parquet files, and how ties are broken
- Why `security_id` is the key and a ticker like `FB` is only a dated attribute
- What the property test proves, and which leakage controls are built now versus later
- Which tables exist today and which derived tables are still planned

Before this, read: [chapter 01](01-the-big-picture.md) (the eight invariants, especially INV-2, and the Phase 0 state of the project).

---

## 1. Look-ahead bias and leakage (CON-016)

**The idea.** Look-ahead bias is using a fact before you could have known it. Imagine grading a weather forecaster by letting them read tomorrow's newspaper first: every forecast is perfect and the grade means nothing. In trading research the "newspaper" is any number that was published, corrected or filled in after the moment a decision was made. Leakage is the general word for any path by which future information reaches a model that is supposed to be deciding in the past.

**Why it matters here.** Chapter 01 set the honest odds: most retail strategies do not beat a cheap index after costs. The build plan says a correct finding of "no edge" is acceptable and a leaky backtest that shows an edge is a failure. Leaks are the usual way a backtest shows a fake edge. Prices get adjusted for later splits, companies restate earnings, news articles get edited, and a dataset downloaded today describes the past as it looks today. A model trained on that sees the future and looks brilliant until real money is on the line.

**How this project does it.** The whole of `src/ht/store/` exists to close this door. Its package docstring is the shortest statement of the design:

`src/ht/store/__init__.py`:

```python
"""Point-in-time store: every row records when it became knowable, and asof(t) returns only what
was knowable before t.
"""
```

The rest of this chapter is those two sentences in detail. They implement invariant INV-2 ("Point-in-time everything") from the build plan, listed with the other invariants in chapter 01.

**What goes wrong without it.** Picture a daily-bar table where the vendor silently replaced a bad close of 10.0 with a corrected 10.5 three days later. A plain table keeps only 10.5. A backtest "deciding" on the evening of the bad print uses 10.5, a number no trader had. Multiply that by thousands of corrections, restatements and edits and the backtest is fiction. The test `test_correction_is_seen_only_from_its_own_known_at` in `tests/unit/test_store.py` is exactly this scenario; section 3 shows how the store passes it.

## 2. The point-in-time idea and known_at (CON-017)

**The idea.** A point-in-time table does not ask "what is the value?" but "what was the value as far as anyone could know at moment t?". To answer that, every row carries a timestamp for when the fact first became knowable. The project calls it `known_at`.

**Why it matters here.** With `known_at` on every row, a backtest for 2019 can be given the data exactly as a trader in 2019 could have seen it. Live trading uses the same column: at decision time the clock says t, and only rows with `known_at` before t exist.

**How this project does it.** The rule is "strictly before t", not "at or before". A row whose `known_at` equals t is not yet knowable at t. The test pins the boundary to a microsecond:

`tests/unit/test_store.py`, function `test_known_at_boundary_is_strict`:

```python
def test_known_at_boundary_is_strict(store: Store) -> None:
    store.write("bars_daily", [bar("sec-a", date(2024, 1, 2), 10.0, T0)])
    assert store.asof("bars_daily", T0).num_rows == 0
    assert store.asof("bars_daily", T0 + timedelta(microseconds=1)).num_rows == 1
```

`T0` is 21:00 UTC on 2 January 2024, which is 16:00 New York time, the session close. A daily bar is knowable at the close, so it is readable one microsecond after the close and not at the close itself.

`known_at` must be a timezone-aware datetime. `validate_row` in `src/ht/store/schemas.py` refuses a naive one, and `ensure_utc` in `src/ht/core/clock.py` (see [chapter 03](03-configuration-clock-and-the-live-guard.md)) converts t to UTC before the query. This is the "clock discipline" control of the build plan: everything in the store is UTC.

**What goes wrong without it.** If the rule were "at or before t", a daily bar stamped at the close would be visible to a decision made at the close, and a model could use the closing price to decide a trade executed at that same close. A small leak, but systematic, and systematic small leaks are what make a backtest look better than it is.

## 3. Append-only tables and versions (CON-018)

**The idea.** Nothing in the store is ever updated or deleted. When a fact changes, a new row with the same key is appended with a higher `version` and its own `known_at`. The old row stays. Think of a ledger written in ink: a mistake is fixed by a new entry, never by rubbing out the old one.

**Why it matters here.** Corrections and restatements are facts too, each with a date. A backtest must see version 1 until the day version 2 became knowable, then version 2. Keeping every version is the only way to answer "what did it look like on that day?" for every day.

**How this project does it.** The writer appends a new Parquet file for each write and never opens an old one:

`src/ht/store/writer.py`, function `write`:

```python
    for day, day_rows in sorted(by_day.items()):
        part = table_dir(root, table) / f"date={day.isoformat()}"
        part.mkdir(parents=True, exist_ok=True)
        columns = {name: [r[name] for r in day_rows] for name in arrow_schema.names}
        try:
            batch = pa.Table.from_pydict(columns, schema=arrow_schema)
        except (pa.ArrowInvalid, pa.ArrowTypeError) as exc:
            raise SchemaError(f"{table}: {exc}") from exc
        path = part / f"part-{uuid.uuid4().hex}.parquet"
        pq.write_table(batch, path, compression="zstd")
        written.append(path)
```

Each file gets a random name (`part-<uuid>.parquet`), so two writes can never collide or overwrite. The correction test shows the effect:

`tests/unit/test_store.py`, function `test_correction_is_seen_only_from_its_own_known_at`:

```python
    store.write("bars_daily", [bar("sec-a", date(2024, 1, 2), 10.0, T0)])
    store.write(
        "bars_daily", [bar("sec-a", date(2024, 1, 2), 10.5, T0 + timedelta(days=3), version=2)]
    )
    before = store.asof("bars_daily", T0 + timedelta(days=1)).to_pylist()
    after = store.asof("bars_daily", T0 + timedelta(days=4)).to_pylist()
    assert before[0]["close"] == 10.0 and before[0]["version"] == 1
    assert after[0]["close"] == 10.5 and after[0]["version"] == 2
    assert store.all_versions("bars_daily").num_rows == 2
```

Same key (`sec-a`, 2 January), two versions, two `known_at` values. A read one day after the original sees 10.0; a read after the correction sees 10.5; the audit read `all_versions` sees both rows.

One rule follows from "a correction is a new version": one key and version carry one fact. The writer enforces it within a batch with `_dedupe`: an exact repeat of a (key, version) row is written once, keeping the latest `ingested_at` (`test_exact_duplicates_in_one_batch_are_written_once`), and two different rows claiming the same key and version make the whole batch fail with "a correction must be a new version" (`test_conflicting_duplicates_in_one_batch_are_refused`). Across batches the writer cannot see earlier files; the build plan's data-quality suite (task P1-12) is to report such conflicts.

**What goes wrong without it.** An update-in-place store keeps only 10.5 and loses the information that 10.0 was ever believed. The backtest at day one uses 10.5, the leak from section 1. There is also no way to audit what the system knew when it traded, which matters when a live decision has to be explained later.

## 4. pit_quality and the backfilled-rows rule (CON-019)

**The idea.** Not every `known_at` is equally trustworthy. A row captured live has a `known_at` that is literally when we saw it. A row loaded today about 2018 has a `known_at` reconstructed from the source's own event time, and the source only shows us its latest state. `pit_quality` labels which kind a row is.

**Why it matters here.** Most of the history the models will train on is backfilled. Backfilled rows cannot carry the corrections history: if a 2018 close was corrected in 2018, today's download shows only the corrected value with a `known_at` of the original session close. That is a small, unavoidable leak. Labelling the rows lets the Gate A report (the gates are in [chapter 04](04-tech-stack-and-working-rules.md)) state the `backfill_latest` share per table, so the owner knows how much of the history is reconstructed rather than observed.

**How this project does it.** The two values are an enum:

`src/ht/core/types.py`, class `PitQuality`:

```python
class PitQuality(StrEnum):
    """How trustworthy a row's ``known_at`` is.

    ``exact`` rows were captured live, so ``known_at`` is when we really saw them.
    ``backfill_latest`` rows were loaded later about the past and show only the
    source's latest state, with ``known_at`` set to the source's own event time.
    """

    EXACT = "exact"
    BACKFILL_LATEST = "backfill_latest"
```

`validate_row` rejects any other string (`test_unknown_columns_and_bad_quality_are_rejected` tries `"guessed"`). The backfilled-rows rule from the build plan: `known_at` is the source's own event time (bar close, filing acceptance, article `updated_at` when later than `created_at`), `ingested_at` is now, and `pit_quality` is `backfill_latest`. The table descriptions in `schemas.py` repeat the event time per table, for example `corp_actions`: "Backfilled rows are knowable from the ex-date session open." Applying the rule to real feeds is the job of the ingest tasks P1-01 to P1-07; nothing is ingested yet.

**What goes wrong without it.** Exact and reconstructed rows look the same, and nobody can later tell how much of a model's apparent skill rests on history that was tidied up after the fact. With the label, the question can at least be measured.

## 5. The common columns and row validation (CON-020)

**The idea.** Every table shares five columns in addition to its own. They are the metadata that makes the as-of rule possible.

**Why it matters here.** If one table lacked `known_at`, the as-of rule could not apply to it and it would become the leak. Putting the columns in one place, and validating every row against them before anything touches disk, makes the rule uniform.

**How this project does it.**

`src/ht/store/schemas.py`, `COMMON_COLUMNS`:

```python
COMMON_COLUMNS: dict[str, pa.DataType] = {
    "known_at": pa.timestamp("us", tz="UTC"),
    "ingested_at": pa.timestamp("us", tz="UTC"),
    "source": pa.string(),
    "version": pa.int32(),
    "pit_quality": pa.string(),
}
```

| Column | Meaning |
|---|---|
| `known_at` | UTC moment the fact became knowable. The as-of rule filters on it. |
| `ingested_at` | UTC moment the row was written. Second tie-breaker in `asof`. |
| `source` | Which feed or process produced the row (the plan asks bar ingest to record the feed here). |
| `version` | Integer, 1 is first seen. A correction is a higher version of the same key. |
| `pit_quality` | `exact` or `backfill_latest` (section 4). |

A `TableSchema` declares a table's `key`, its own `columns` and which columns may be null. `validate_row` checks, in order: no missing columns, no unknown columns, no null key column, no null in a non-nullable column, `known_at` and `ingested_at` timezone-aware, `version` an integer of at least 1, and `pit_quality` one of the two values. The writer validates every row before creating any file, so a bad row in the middle of a batch leaves nothing on disk (`test_rows_without_known_at_are_rejected` ends with `store.tables_present() == []`). `pyarrow` then enforces the column types when the batch is built.

> **Docs and code differ.** The build plan's tech stack lists "`pydantic` models and `pandera` checks on every write". The code (`src/ht/store/schemas.py`) validates rows with its own `validate_row` and lets `pyarrow` enforce types. `pandera` is not in `pyproject.toml` and no pandera check exists; `docs/PROGRESS.md` says the same under P0-08. Row-level validation is what runs.

**What goes wrong without it.** A row with a naive datetime would be read as some unknown local time; a row with `known_at` null could never be placed in time. Both are refused at the door, which is the plan's store rule "a write without `known_at` is rejected".

## 6. The as-of read rule and the DuckDB query (CON-021)

**The idea.** `asof(table, t)` returns, for every key, the single latest version whose `known_at` is strictly before t. It is the only read rule for backtests and live.

**Why it matters here.** One rule used everywhere is easier to prove right than many ad-hoc filters. The import contract `features-read-only-through-the-store` in `.importlinter` forbids `ht.features` from importing `pyarrow`, `duckdb` or `ht.store.writer`, so features can only get data through this function.

**How this project does it.** The whole rule is one SQL statement run by DuckDB over the Parquet files:

`src/ht/store/asof.py`, function `asof`:

```python
        sql = f"""
            SELECT * EXCLUDE (rn) FROM (
                SELECT *, row_number() OVER (
                    PARTITION BY {key_cols}
                    ORDER BY version DESC, ingested_at DESC, hash(r) DESC
                ) AS rn
                FROM read_parquet(?, hive_partitioning = false) AS r
                WHERE {where}
            ) WHERE rn = 1
            ORDER BY {key_cols}
        """  # noqa: S608 - identifiers come from the registered schema, values are bound
        result = _query(own, sql, [_glob(root, table), *params])
```

Reading it from the inside out:

1. `read_parquet(?)` opens every file matching `<root>/<table>/date=*/*.parquet`; the relation is named `r`.
2. `WHERE known_at < ?` keeps rows knowable before t (and, when `keys` is given, rows whose first key column is in the list).
3. `row_number() OVER (PARTITION BY <key columns> ORDER BY ...)` numbers the surviving rows within each key, best first (section 8 explains the order).
4. `WHERE rn = 1` keeps one row per key; `EXCLUDE (rn)` drops the helper column.

Key column names come from the registered schema and are quoted by `_quote`; t and the keys are bound parameters, never pasted into the SQL. When the table has no files yet, or `keys` is an empty list, an empty Arrow table with the right schema is returned (`test_empty_table_has_the_schema`), so callers need no special case. The result is cast to the schema's Arrow types so every read has the same column types.

**What goes wrong without it.** Without the window function, every caller would filter on `known_at`, group by key, pick the max version and break ties in Python. Each copy is a chance to get the boundary or the tie-break wrong. Here it is written once and tested once.

## 7. Partitioning by the known_at date (CON-022)

**The idea.** Files on disk are grouped into folders by the UTC date of `known_at`: `<root>/bars_daily/date=2024-01-02/part-....parquet`.

**Why it matters here.** The as-of filter is always on `known_at`. Grouping files by that date means a future optimisation can skip whole folders after t without reading them. It also makes the store browsable: the folder name says when its rows became knowable.

**How this project does it.**

`src/ht/store/schemas.py`, function `partition_date`:

```python
def partition_date(row: dict[str, Any]) -> date:
    """Files are partitioned by the date of ``known_at`` (UTC)."""
    ts: datetime = row["known_at"]
    return ts.date()
```

`write` groups the validated rows with this function and writes one file per day per call. Two honest details. First, `asof` reads with `hive_partitioning = false`, so the `date=` folder name is not turned into a column and is not used to prune files today: every file of the table is opened and the filter runs on the `known_at` column itself. Pruning is a later optimisation; the layout is ready for it. Second, a day with many writes has many small files; compaction is not built.

> **Docs and code differ.** The build plan says files are "partitioned by date and queried through DuckDB views". The code (`src/ht/store/asof.py`) runs `read_parquet` on a glob in a per-call connection and creates no views. The glob query is what runs.

**What goes wrong without it.** Nothing today; the layout is a cost paid now so that reads over years of minute bars can skip the future later. Partitioning by any other date (the bar's own `date`, say) would not help the as-of filter, because a correction about 2 January can become knowable in March.

## 8. Deterministic tie-breaking (CON-023)

**The idea.** Two rows with the same key can both be knowable before t. The store must pick one, and must pick the same one every time, on every machine, whatever order the files were written in.

**Why it matters here.** The build plan wants a replay with a frozen clock to produce identical outputs twice ([chapter 03](03-configuration-clock-and-the-live-guard.md)). If `asof` could return either of two tied rows depending on file order, replays would differ for no reason and a bug would be impossible to reproduce.

**How this project does it.** The order in the window function (section 6) is `version DESC, ingested_at DESC, hash(r) DESC`: highest version wins; among equal versions, the row ingested latest; and if even those are equal, a hash of the whole row decides, so the choice depends on content, not on which file DuckDB happened to read first.

`tests/unit/test_store_property.py`, function `test_asof_picks_highest_version_then_latest_ingest`:

```python
def test_asof_picks_highest_version_then_latest_ingest(tmp_path: Path) -> None:
    store = Store(tmp_path / "pit")
    store.write("bars_daily", [_row(1, 1, 1.0)])
    store.write("bars_daily", [_row(2, 5, 2.0)])
    store.write("bars_daily", [_row(2, 9, 3.0)])
    got = store.asof("bars_daily", BASE + timedelta(hours=1, minutes=1)).to_pylist()
    assert len(got) == 1 and got[0]["close"] == 3.0
```

`_row(version, ingested_hours, close)` builds a bar for `sec-a` on 2 January knowable at hour 1. Version 2 beats version 1, and among the two version-2 rows the one ingested at hour 9 beats hour 5, so the single result has close 3.0.

The third tie-breaker was added after the property test (section 11) found a case the first two could not settle: two rows with the same key, version, `known_at` and `ingested_at` but different content came back in whichever order the files were read. `test_conflicting_rows_with_identical_timestamps_resolve_the_same_way_everywhere` writes such a pair in both orders into two stores and asserts the two `asof` results are equal. Such a pair is a data error (the writer refuses it inside one batch, section 3), but even then every reader now sees the same row. This is a bug story for [chapter 05](05-bugs-and-known-gaps.md).

**What goes wrong without it.** A re-run of an ingest task (the plan asks for idempotent re-runs) writes the same version again. Without the `ingested_at` tie-break the choice between the two files would be arbitrary; without the hash, a conflicting pair would make two machines disagree about history.

## 9. security_id is the key and symbol is a dated attribute (CON-024)

**The idea.** A ticker is a label a company wears for a while. Companies rename themselves, and a ticker given up by one company can be given to another. The store gives every security an internal `security_id` and records tickers in a dated table, `symbol_map`, with `valid_from` and `valid_to`.

**Why it matters here.** Every other table joins through `security_id`. If bars, news and filings were keyed by ticker, two companies could be stitched into one history, or one company's history would break at a rename. The build plan's rule is blunt: `symbol` is a dated attribute and never a key.

**How this project does it.** The test uses the rename of Facebook's ticker to META, then imagines an unrelated company later taking `FB`:

`tests/unit/test_store.py`, function `test_symbol_resolution_is_dated`:

```python
            _symbol_row("sec-old", "FB", date(2012, 5, 18), date(2022, 6, 9)),
            _symbol_row("sec-old", "META", date(2022, 6, 9), None),
            _symbol_row("sec-new", "FB", date(2023, 1, 1), None),
        ],
    )
    t = T0 + timedelta(hours=1)
    assert security_for_symbol(store.root, "FB", date(2020, 1, 1), t) == "sec-old"
    assert security_for_symbol(store.root, "FB", date(2024, 1, 1), t) == "sec-new"
    assert security_for_symbol(store.root, "META", date(2022, 6, 9), t) == "sec-old"
    with pytest.raises(UnknownSymbol):
        security_for_symbol(store.root, "FB", date(2022, 6, 9), t)
```

(The dates are test data, not verified facts about the real rename.) `security_for_symbol` in `src/ht/store/securities.py` first reads `symbol_map` through `asof(t)`, so even the ticker history is point-in-time, then keeps rows where `valid_from <= on` and `on < valid_to` (or `valid_to` is null). `valid_to` is exclusive: on 9 June 2022 `FB` maps to nothing and `META` already applies. One match returns the id; none raises `UnknownSymbol`; more than one raises `AmbiguousSymbol` (`test_ambiguous_symbol_raises`), because a silent guess would be a wrong join waiting to happen.

Two related helpers: `symbol_for_security` goes the other way, and `listed_on(securities, on)` lists the ids whose `listed_from <= on` and `delisted_at` is null or `on <= delisted_at`. Note the asymmetry: `delisted_at` is inclusive (the last listed day counts), `valid_to` is exclusive. Keep it in mind when P1-03 fills the security master.

**What goes wrong without it.** Keyed by ticker, "FB bars in 2024" would return the new company's bars attached to the old company's filings. Worse for survivorship: a delisted company's ticker gets recycled and its history vanishes into the new owner's. T-SURV-1 (past universes contain later-delisted names, task P1-10) depends on this table being right.

## 10. The Store object and the read-guard hook (CON-025)

**The idea.** `Store` is one small object that binds a data root (a folder) to the write and as-of rules, and gives the project a single place to refuse a read.

**Why it matters here.** The build plan locks a holdout period: research code may not read data inside it without the owner's token, and every such read is logged. That protects the final out-of-sample test from being peeked at. The holdout dates do not exist yet (they are `TBD` in config and set by task P2-01), but if the hook were not in the store from day one, every call site would have to be retrofitted later.

**How this project does it.**

`src/ht/store/pit.py`, class `Store`:

```python
@dataclass
class Store:
    root: Path
    read_guard: ReadGuard | None = None

    def write(self, table: str, rows: Iterable[Mapping[str, Any]]) -> list[Path]:
        return _writer.write(self.root, table, rows)

    def asof(self, table: str, t: datetime, *, keys: Sequence[str] | None = None) -> pa.Table:
        t = ensure_utc(t)
        if self.read_guard is not None:
            self.read_guard(table, t)
        return _asof.asof(self.root, table, t, keys=keys)
```

`ReadGuard` is a callable taking the table name and t; it raises to refuse. `test_read_guard_can_refuse` installs a guard that always raises `PermissionError` and checks that `store.asof` propagates it. No real guard exists yet: T-HOLDOUT-1 in `tests/invariants/test_placeholders.py` is an expected-fail placeholder owned by P2-01 ([chapter 04](04-tech-stack-and-working-rules.md) explains placeholders). `all_versions` deliberately bypasses the guard and the as-of rule; its docstring says "never for features".

**What goes wrong without it.** A researcher, or the weekly review job, reads holdout data "just to check", and the one clean test of the strategy is spent. The hook makes the refusal mechanical rather than a matter of discipline.

## 11. The as-of property test (CON-026)

**The idea.** A property test does not check one example; it generates many random inputs and checks that a rule holds for all of them. The rule here: deleting every row with `known_at` at or after t must leave `asof(t)` unchanged.

**Why it matters here.** This is the build plan's "Done when" for the store (A2) and the base of the look-ahead test T-LEAK-1. If future rows can change an as-of result, there is a leak by definition. If they cannot, every consumer of `asof` inherits that guarantee.

**How this project does it.**

`tests/unit/test_store_property.py`, function `test_asof_ignores_everything_knowable_at_or_after_t`:

```python
    full = Store(full_root)
    for chunk in (materialised[::2], materialised[1::2]):  # two writes, like two ingest runs
        full.write("bars_daily", chunk)
    cut = Store(cut_root)
    cut.write("bars_daily", [r for r in materialised if r["known_at"] < t])

    assert _canonical(full.asof("bars_daily", t)) == _canonical(cut.asof("bars_daily", t))

    # Each key appears at most once, and nothing future leaks through.
    result = full.asof("bars_daily", t).to_pylist()
    keys = [(r["security_id"], r["date"]) for r in result]
    assert len(keys) == len(set(keys))
    assert all(r["known_at"] < t for r in result)
```

Hypothesis generates 1 to 25 rows over three securities and two dates, with versions 1 to 4, random `ingested_at` within 120 hours of a base time, and a random t. The fact (`close`) and `known_at` are derived from the key and version, because the data contract says one key and version carry one fact knowable at one moment. Two stores are built: `full` holds every row, written in two chunks to mimic two ingest runs landing in different files; `cut` holds only the rows with `known_at < t`. The test asserts that `asof(t)` on both gives the same rows, that no key repeats, and that no returned row has `known_at >= t`. It runs 40 examples per test run. The 16 tests in the two store test files passed under `uv run pytest -q` when this chapter was written.

**What goes wrong without it.** An example-based test can miss the one ordering of files, versions and ties where the future leaks. This test already earned its place: an earlier version of its generator produced the identical-timestamp conflict that led to the hash tie-breaker (section 8). Hypothesis shrinks any failure to the smallest example, which is what makes a store bug findable.

## 12. Leakage controls: built now and built later (CON-027)

**The idea.** The build plan lists five leakage controls that apply to every module. The store delivers some of them now; the rest need data and modules that do not exist yet.

**Why it matters here.** Knowing exactly which controls are live keeps the owner from trusting a guarantee the code does not yet make.

**How this project does it.**

| Control (build plan) | What it says | Built now | Built later |
|---|---|---|---|
| As-of joins only | A feature for decision time t uses only rows with `known_at` before t | `asof()` and the import contract that forces `features/` through it | Features themselves (P2-05); the store-level look-ahead harness and T-LEAK-1 (P1-13) |
| Fundamentals lag | Filing data is usable from the next XNYS open after acceptance (`usable_from`) | `filings` has a `usable_from` column; "next open after" exists in `core/calendar.py` ([chapter 03](03-configuration-clock-and-the-live-guard.md)) | Filling the column (P1-06) and requiring `usable_from <= t` in features (P2-05) |
| Survivorship | Delisted tickers stay in the store; past universes come from listing history | `securities`, `symbol_map` and `listed_on` | Listing history and `symbol_map` data (P1-03), the universe builder and T-SURV-1 (P1-10) |
| Restatements and edits | Keep every version; a backtest sees a version only from its own `known_at` | Append-only writer, versions, `asof` | Ingest tasks that write versions: bars and corporate actions (P1-01, P1-02), news (P1-04, P1-05), EDGAR (P1-06), FRED vintages (P1-07) |
| Clock discipline | Store everything in UTC | `validate_row` refuses naive timestamps; `ensure_utc` on every read | Nothing more at the store level |

**What goes wrong without it.** Each row names a known failure: joins on future data, using a 10-K the morning it was filed but before the market could react, universes drawn from today's survivors, restated earnings projected backwards, or a timestamp read in the wrong zone. The store removes the mechanism for each; the later tasks remove the opportunity.

## 13. The source tables (CON-028)

**The idea.** The store knows fourteen source tables today. Each is defined once in `schemas.py` with its key, its own columns, its nullable columns and a one-line description of what `known_at` means for it.

**Why it matters here.** The descriptions are where the backfilled-rows rule becomes concrete per feed, so each ingest task can be checked against its table.

**How this project does it.**

`src/ht/store/schemas.py`, `TABLES` (the daily bars entry):

```python
        _t(
            "bars_daily",
            ("security_id", "date"),
            "Raw, unadjusted daily bars from the consolidated feed. known_at is session close.",
            nullable=frozenset({"vwap"}),
            security_id=STR,
            date=DATE,
            open=F64,
            high=F64,
            low=F64,
            close=F64,
            volume=F64,
            vwap=F64,
        ),
```

The full set, from the code:

| Table | Key | `known_at` is (from the schema description) |
|---|---|---|
| `securities` | `security_id` | Audit only; query by listing dates |
| `symbol_map` | `security_id`, `symbol`, `valid_from` | Dated ticker history; a symbol is an attribute, never a key |
| `assets` | `security_id`, `snapshot_date` | Daily snapshot of the broker's tradable-asset list |
| `bars_daily` | `security_id`, `date` | Session close; raw, unadjusted, consolidated feed |
| `bars_minute` | `security_id`, `ts` | Bar end |
| `quotes` | `security_id`, `ts` | Sampled quotes for limit pricing, staleness and the spread model |
| `corp_actions` | `security_id`, `ex_date`, `type` | Backfilled rows knowable from the ex-date session open |
| `news` | `article_id`, `version` | `created_at`, `updated_at` when later, or `received_at` live |
| `filings` | `cik`, `accession` | Acceptance time; `usable_from` is the next XNYS open after it |
| `fundamentals` | `cik`, `accession`, `tag` | Same as its filing; a later, different value is a restatement version |
| `shares_outstanding` | `security_id`, `accession` | Cover-page shares outstanding per filing |
| `macro` | `series_id`, `obs_date`, `vintage` | Next XNYS open after the vintage date |
| `halal_status` | `security_id`, `as_of`, `standard`, `standard_version`, `origin` | Screening verdicts with the standard that produced them |
| `activities` | `activity_id` | Broker account activities |

`SOURCE_TABLES` is the tuple of these names. `schema_for(name)` raises `SchemaError("unknown table ...")` for anything else, so a typo in a table name fails at write time instead of silently creating a folder. The plan's table of source tables and the code agree on every key; the columns match closely (the news source column is `news_source`, because `source` is already a common column).

One observation on `news`: its key includes `version`, which is also a common column. Because the window function partitions by the key, each article version is its own key and `asof` returns every version knowable before t, not one row per article. That matches the plan's wish to keep every version seen, but a consumer wanting "the latest text of article X at t" has to pick it.

**What goes wrong without it.** Without one registry, each ingest task would invent its own columns and the as-of query could not be generic. A table missing from the registry cannot be written at all, which is the safe failure.

## 14. Derived tables and register (CON-029)

**The idea.** The build plan also lists derived tables: `universe`, `news_features`, `features`, `labels`, `predictions`, `targets`, `intents`, `orders`, `fills`, `ledger`, `runs` and `risk_events`. None exists in `schemas.py` today. The tasks that create them add their schemas through `register`.

**Why it matters here.** Derived tables are point-in-time too. The plan says `features` is "built only through `store.asof`" and `news_features` has a `known_at` equal to the article's plus the processing lag. Registering them in the same registry gives them the same common columns, validation and as-of read for free.

**How this project does it.**

`src/ht/store/schemas.py`, function `register`:

```python
def register(schema: TableSchema) -> None:
    """Add a derived table's schema. Later phases register their tables here."""
    if schema.name in TABLES:
        raise SchemaError(f"table {schema.name} is already registered")
    TABLES[schema.name] = schema
```

A duplicate name is refused, so two modules cannot silently fight over one table. The first derived tables to arrive will be `universe` (P1-10) and `features` (P2-05); the broker-side tables (`intents`, `orders`, `fills`) come with Phase 4.

**What goes wrong without it.** If derived tables lived outside the store, the as-of guarantee would stop at the source tables, and a feature table computed with tomorrow's bars could be joined into training without anyone noticing.

## 15. The audit read and the feature import contract (CON-030)

**The idea.** There are two ways to read the store: `asof` for anything that feeds a decision, and `all_versions` for audits and data-quality reports. Only the first is allowed in feature code.

**Why it matters here.** An audit needs every version to report duplicates, gaps and the `backfill_latest` share (task P1-12). A feature must never see every version, because the newest version of an old row is exactly the future.

**How this project does it.**

`src/ht/store/asof.py`, function `all_versions`:

```python
def all_versions(
    root: Path, table: str, *, con: duckdb.DuckDBPyConnection | None = None
) -> pa.Table:
    """Every row ever written, for audits and data-quality reports. Never for features."""
```

The import contract `features-read-only-through-the-store` in `.importlinter` forbids `ht.features` from importing `pyarrow`, `duckdb` and `ht.store.writer`; `tests/invariants/test_arch.py` (T-ARCH-1) checks it, see [chapter 04](04-tech-stack-and-working-rules.md). It does not, today, stop `ht.features` from calling `Store.all_versions`; that is a convention backed by the docstring, and the look-ahead harness of P1-13 is what will catch a feature that breaks it.

**What goes wrong without it.** A feature author reaches for `all_versions` because it is simpler and gets a table that includes every later correction. The backtest improves, and the improvement is a leak.

## Where the docs and the code differ

> **Docs and code differ.** The build plan lists `pandera` checks on every write. The code (`src/ht/store/schemas.py`) does row-level validation in `validate_row` plus `pyarrow` type checks; `pandera` is not a dependency. Row-level validation is what runs (also recorded in `docs/PROGRESS.md`, P0-08).

> **Docs and code differ.** The build plan says Parquet files are "queried through DuckDB views". The code (`src/ht/store/asof.py`) runs `read_parquet` over a glob with `hive_partitioning = false` in a per-call connection and creates no views; the `date=` folders are not yet used to prune files. The glob query is what runs.

> **Docs and code differ.** The build plan says ties are broken by `version`; the store's own docstring once said `version` then `ingested_at`. The code (`src/ht/store/asof.py`) now adds a third tie-breaker, `hash(r)`, after the property test found a case the first two could not settle. The three-step order is what runs.

Observations, not conflicts: `asof` on `news` returns every knowable version rather than one per article, because `version` is in that table's key (section 13); `delisted_at` is inclusive while `valid_to` is exclusive (section 9); the `usable_from` lag is a column, not yet an enforced rule (section 12).

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-016 | Look-ahead bias and leakage | [Section 1](#1-look-ahead-bias-and-leakage-con-016) |
| CON-017 | The point-in-time idea and `known_at`, strictly before t | [Section 2](#2-the-point-in-time-idea-and-known_at-con-017) |
| CON-018 | Append-only tables and versions | [Section 3](#3-append-only-tables-and-versions-con-018) |
| CON-019 | `pit_quality` and the backfilled-rows rule | [Section 4](#4-pit_quality-and-the-backfilled-rows-rule-con-019) |
| CON-020 | The common columns and row validation | [Section 5](#5-the-common-columns-and-row-validation-con-020) |
| CON-021 | The as-of read rule and the DuckDB window query | [Section 6](#6-the-as-of-read-rule-and-the-duckdb-query-con-021) |
| CON-022 | Partitioning by the `known_at` date | [Section 7](#7-partitioning-by-the-known_at-date-con-022) |
| CON-023 | Deterministic tie-breaking (version, ingested_at, row hash) | [Section 8](#8-deterministic-tie-breaking-con-023) |
| CON-024 | `security_id` as the key, `symbol` as a dated attribute | [Section 9](#9-security_id-is-the-key-and-symbol-is-a-dated-attribute-con-024) |
| CON-025 | The `Store` object and the read-guard hook for the holdout | [Section 10](#10-the-store-object-and-the-read-guard-hook-con-025) |
| CON-026 | The as-of property test | [Section 11](#11-the-as-of-property-test-con-026) |
| CON-027 | Leakage controls: built now and built later | [Section 12](#12-leakage-controls-built-now-and-built-later-con-027) |
| CON-028 | The source tables | [Section 13](#13-the-source-tables-con-028) |
| CON-029 | Derived tables and `register` | [Section 14](#14-derived-tables-and-register-con-029) |
| CON-030 | The audit read and the feature import contract | [Section 15](#15-the-audit-read-and-the-feature-import-contract-con-030) |

## Check your understanding

1. A daily bar for 2 January 2024 has `known_at` at 21:00 UTC that day. What does `asof("bars_daily", t)` return for t equal to exactly 21:00 UTC, and why is that the right answer?
2. A vendor corrects that bar three days later. What has to be written to the store, and what does a backtest reading at day one versus day four see?
3. Why is `symbol` not allowed to be a key, and what does `security_for_symbol` do when two securities carried the same symbol on the same date?
4. Two rows share a key, a version and an `ingested_at` but differ in content. Which one does `asof` return, and what would break if the last tie-breaker were removed?
5. What does the property test in `tests/unit/test_store_property.py` prove, and which planned test builds on it?
6. The build plan says `pandera` validates every write. Is that true of the code today? What validates a row instead?

<details>
<summary>Answers</summary>

1. Nothing: the rule is `known_at < t`, strictly before. A fact that becomes knowable at the close is not usable for a decision made at that same instant. `test_known_at_boundary_is_strict` in `tests/unit/test_store.py` checks zero rows at `T0` and one row at `T0` plus one microsecond.
2. A new row with the same key (`sec-a`, 2 January), `version` 2 and its own `known_at` three days later. Nothing is updated or deleted. A read at day one sees version 1 (close 10.0); a read at day four sees version 2 (close 10.5); `all_versions` sees both. Proof: `test_correction_is_seen_only_from_its_own_known_at`.
3. Tickers are renamed and reused, so a ticker does not identify one company over time; `security_id` does, and `symbol_map` records which symbol a security wore between `valid_from` and the exclusive `valid_to`. With two matches, `security_for_symbol` raises `AmbiguousSymbol` rather than guessing (`src/ht/store/securities.py`, `test_ambiguous_symbol_raises`).
4. The one whose row hash sorts highest, because the window orders by `version DESC, ingested_at DESC, hash(r) DESC` in `src/ht/store/asof.py`. Without the hash the choice would depend on file read order, so two machines (or two runs) could disagree about history. Proof: `test_conflicting_rows_with_identical_timestamps_resolve_the_same_way_everywhere`. Such a pair is a data error; the writer refuses it inside one batch.
5. That for random rows, versions, ingest times and a random t, `asof(t)` on the full store equals `asof(t)` on a store holding only rows with `known_at < t`, with one row per key and no row at or after t. It is the build plan's "Done when" for A2 and the base of T-LEAK-1 (store-level look-ahead harness, P1-13), which will apply the same deletion check to computed features.
6. No. `pandera` is not in `pyproject.toml` and no pandera check exists. `TableSchema.validate_row` in `src/ht/store/schemas.py` checks columns, nulls, timezone-aware timestamps, `version >= 1` and `pit_quality`, and `pyarrow` enforces column types when the writer builds the table. `docs/PROGRESS.md` (P0-08) records the gap.

</details>
