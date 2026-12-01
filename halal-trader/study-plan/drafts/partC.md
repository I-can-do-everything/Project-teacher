# Part C. Data engineering, point-in-time truth, backtesting and validation

(checked 2026-12-01)

This part makes me the data engineer and the validation scientist of halal-trader. The build plan gives those two roles the modules `ingest/`, `store/`, `backtest/` and `validation/`, and it gives them the tasks P1-01 to P1-13 (Phase 1, the data foundation) and P2-01 to P2-12 (Phase 2, the backtest harness). Those tasks are the thread of this part. I follow them in order, because that is the order the dependencies allow.

The idea that holds the whole part together is one sentence from the build plan: a correct finding of "no edge" is an acceptable result, and a leaky backtest that shows an edge is a failure. Every step below either stops a leak or measures how much I should trust a number.

Before this part I need Part A (Python, pandas, the repository tooling) and Part B (the market and Shariah background). The teaching chapters in the Project-teacher repository already explain the code that exists today; I link to them instead of repeating them, above all `docs/learn/02-point-in-time-data.md`, which teaches the store. Where I say "the trading repo" I mean the halal-trader repository, and paths in backticks are relative to its root.

Two honesty notes about links. First, every URL below was checked on 2026-12-01 through the project's link checker, and only pages that answered are listed. Second, the FRED and ALFRED documentation pages, the SEC's own developer pages on www.sec.gov, the SSRN copies of the López de Prado papers and the arrow.apache.org pages could not be reached from the checker's network. Where a step needs their content I say so and lean on `docs/API_NOTES.md` in the trading repo, which quotes them with dates, or on the EDGAR data endpoints themselves, which did answer.

---

### C1. Data modelling for time series: keys, versions, append-only, idempotency

**What I will learn.** What a key is, and why every table in the store names one. The difference between a fact and the versions of a fact. Why an append-only table never updates or deletes, and how a correction becomes a new row. What "idempotent" means for an ingest job that re-runs, and why a deterministic identifier is the tool that makes a re-run harmless.

**Why the system needs it.** The build plan's Data contracts say that every table is append-only Parquet, that a correction is a new `version` of the same key, and that tickers are never keys because they are renamed and reused. Task P1-01's "Done when" is "re-runs add no rows", and T-IDEM-1 later demands that replaying a run submits zero new orders. The code that exists today is `src/ht/store/schemas.py` (the `TableSchema` with its `key` and the five `COMMON_COLUMNS`), `src/ht/store/writer.py` (the `_dedupe` rule inside one batch) and `src/ht/core/ids.py` (the deterministic `order_client_id`, `run_id` and `security_id`). Chapter `docs/learn/02-point-in-time-data.md`, sections 3, 5 and 8, explains them.

**Resources (free).**
- [Book] Python for Data Analysis, 3E, chapter 8, Data Wrangling: Join, Combine, and Reshape, Wes McKinney, 3 hours: https://wesmckinney.com/book/data-wrangling
- [Book] Python for Data Analysis, 3E, chapter 11, Time Series, Wes McKinney, 3 hours: https://wesmckinney.com/book/time-series
- [Docs] hashlib: Secure hashes and message digests, Python documentation, 30 minutes: https://docs.python.org/3/library/hashlib.html
- [Book] Data Integrity: What You Read Is What You Wrote, Google SRE book, 1.5 hours: https://sre.google/sre-book/data-integrity/

**Do this.**
1. Read `src/ht/store/schemas.py` end to end. For each of the fourteen source tables write one line: its key, its own columns, and what `known_at` means for it. Compare my list with the "Source tables" table in the build plan and note every difference (for example the news source column is `news_source` because `source` is a common column).
2. Read `_dedupe` in `src/ht/store/writer.py`. Write down its three cases in my own words: an exact repeat of a key and version, two different rows claiming the same key and version, and a new version. Run `uv run pytest tests/unit/test_store.py -k duplicates -q` and read the two tests it selects.
3. In a notebook, build a toy pandas table of five facts for two securities, each with a `version`, a `known_at` and an `ingested_at`, including two corrections. Implement "latest version per key" with `sort_values` and `drop_duplicates(keep="last")`, then again with `groupby` and `idxmax`. Keep this notebook: C3 reproduces it in SQL and C5 compares it with the store.
4. Write the same five facts to a temporary `Store` twice, as two ingest runs would. Call `all_versions` and `asof`. Explain what each shows, and why "re-runs add no rows" (P1-01) therefore has to be enforced by the ingest job before it calls `write`, not by the writer. Sketch a function that drops rows whose key and version already exist, and a test for it.
5. Read `src/ht/core/ids.py`. Write out by hand the `client_order_id` for a paper buy of one security on one session, attempt 1, and explain which part of the string changes on a retry and which never does.

**I am done when.**
- I can say, without notes, why `symbol` cannot be a key and what `security_id` is derived from.
- My pandas "latest version per key" gives the same rows as `Store.asof` on the toy table.
- I can explain what a second identical write does to `all_versions` and to `asof`, and where idempotency must live.

### C2. Apache Arrow and Parquet

**What I will learn.** How a columnar file differs from a row file, and why analytics over years of bars want columns. What a Parquet file holds: row groups, column chunks, a schema in the footer, compression per column. What Apache Arrow is: an in-memory columnar format shared by pandas, DuckDB and pyarrow, so tables move between them without copying. Why the writer builds an Arrow table with an explicit schema and lets pyarrow refuse a wrong type.

**Why the system needs it.** The build plan's storage choice is "Parquet + DuckDB: free, fast, point-in-time friendly". `src/ht/store/writer.py` turns each day's rows into `pa.Table.from_pydict(columns, schema=arrow_schema)` and writes it with `pq.write_table(..., compression="zstd")`; `src/ht/store/asof.py` returns `pa.Table` objects. `TableSchema.arrow_schema()` in `src/ht/store/schemas.py` is where the column types live. Every ingest task from P1-01 to P1-07 writes through this path.

**Resources (free).**
- [Docs] Apache Arrow README (the project's own description of the format and its libraries), Apache Arrow, 20 minutes: https://raw.githubusercontent.com/apache/arrow/main/README.md
- [Tool] pyarrow on PyPI (the Python package the store uses; read the project links to the API reference from here), Apache Arrow, 20 minutes: https://pypi.org/project/pyarrow/
- [Docs] IO tools (text, CSV, HDF5, ...), the Parquet section, pandas documentation, 1 hour: https://pandas.pydata.org/docs/user_guide/io.html
- [Book] Python for Data Analysis, 3E, chapter 6, Data Loading, Storage, and File Formats, Wes McKinney, 2 hours: https://wesmckinney.com/book/accessing-data
- [Docs] Reading and Writing Parquet Files, DuckDB documentation, 1 hour: https://duckdb.org/docs/stable/data/parquet/overview
- [Docs] Querying Parquet Metadata, DuckDB documentation, 30 minutes: https://duckdb.org/docs/stable/data/parquet/metadata

**Do this.**
1. With pyarrow, build a table that matches `schema_for("bars_daily").arrow_schema()` from the trading repo and write it to a temporary file. Try to put a string in `close` and watch `pa.ArrowInvalid` or `pa.ArrowTypeError` appear; find the `except` clause in `writer.py` that turns that into a `SchemaError`.
2. Open the file with DuckDB's `parquet_metadata()` and `parquet_schema()` functions. Find the row group count, the compression codec and the logical type of `known_at`. Write down what "timestamp with time zone, microseconds" looks like in the footer.
3. Write the same 100,000 synthetic bar rows three times: uncompressed, `snappy` and `zstd`. Compare file sizes and the time DuckDB takes to run `SELECT avg(close)` over each. One paragraph: which would I choose for a store that is written once and read thousands of times, and does the repo agree?
4. Read a Parquet file back with `pq.read_table`, convert it to pandas with `to_pandas()`, and check that `known_at` arrives as a timezone-aware UTC column. Then convert the pandas frame back to Arrow and confirm the schema is unchanged. This round trip is what every feature function will rely on.
5. Read the "Performance guide: file formats" page linked from the DuckDB Parquet overview. Note the advice about row group size and about many small files, then look at how `writer.py` names files (`part-<uuid>.parquet`, one per day per write). Write down the compaction problem the teaching chapter `docs/learn/02-point-in-time-data.md`, section 7, points out, and when it would start to matter.

**I am done when.**
- I can draw a Parquet file (row groups, column chunks, footer) from memory and say which part DuckDB reads first.
- I can reproduce one of the store's files with pyarrow alone and read it with DuckDB.
- I can explain why the store writes with an explicit Arrow schema rather than letting pandas infer types.

### C3. DuckDB in depth: SQL, the Python API, read_parquet, relations, windows and QUALIFY

**What I will learn.** Enough SQL to read and write the store's queries: `SELECT`, `WHERE`, `GROUP BY`, joins, common table expressions, window functions with `PARTITION BY` and `ORDER BY`, and DuckDB's `QUALIFY` and `EXCLUDE` shortcuts. How DuckDB reads a glob of Parquet files directly, how Hive partitioning turns folder names into columns, and what an `ASOF JOIN` is. The Python API: a connection, `con.sql` with bound parameters, the relational API, and moving results to Arrow.

**Why the system needs it.** The one read rule of the system is a single DuckDB query. `src/ht/store/asof.py` runs `read_parquet(?, hive_partitioning = false)` over `<root>/<table>/date=*/*.parquet`, numbers rows per key with `row_number() OVER (PARTITION BY ... ORDER BY version DESC, ingested_at DESC, hash(r) DESC)`, keeps `rn = 1` and drops the helper column with `EXCLUDE (rn)`. The data-quality suite (P1-12), the universe builder (P1-10) and every report will be DuckDB too. Chapter `docs/learn/02-point-in-time-data.md`, sections 6 to 8, walks through the query.

**Resources (free).**
- [Docs] SQL Introduction, DuckDB documentation, 2 hours: https://duckdb.org/docs/stable/sql/introduction
- [Docs] Python API overview, then Data Ingestion and the Relational API, DuckDB documentation, 2 hours: https://duckdb.org/docs/stable/clients/python/overview , https://duckdb.org/docs/stable/clients/python/data_ingestion , https://duckdb.org/docs/stable/clients/python/relational_api
- [Docs] Window Functions, then the QUALIFY clause and the SELECT clause (for EXCLUDE), DuckDB documentation, 2 hours: https://duckdb.org/docs/stable/sql/functions/window_functions , https://duckdb.org/docs/stable/sql/query_syntax/qualify , https://duckdb.org/docs/stable/sql/query_syntax/select
- [Docs] Hive Partitioning, and the COPY statement's PARTITION_BY, DuckDB documentation, 1 hour: https://duckdb.org/docs/stable/data/partitioning/hive_partitioning , https://duckdb.org/docs/stable/sql/statements/copy
- [Docs] AsOf Join, DuckDB documentation, 45 minutes: https://duckdb.org/docs/stable/guides/sql_features/asof_join
- [Docs] Timestamp types, Timestamp with Time Zone functions, and SQL on Arrow, DuckDB documentation, 1 hour: https://duckdb.org/docs/stable/sql/data_types/timestamp , https://duckdb.org/docs/stable/sql/functions/timestamptz , https://duckdb.org/docs/stable/guides/python/sql_on_arrow

**Do this.**
1. Copy the SQL out of `asof()` in `src/ht/store/asof.py` into a notebook and run it against a temporary store built with the toy facts from C1. Rewrite it with `QUALIFY rn = 1` instead of the subquery, then a third time as an `ASOF JOIN` between a one-row table holding `t` and the facts. Check all three give identical rows. Explain to myself why the repo version uses `EXCLUDE (rn)`.
2. Find every `?` in the repo's query and the list passed as `params`. Write one paragraph on why `t` and the keys are bound parameters while the key column names go through `_quote`. Try to pass a table name as a parameter and see why that cannot work.
3. Write 30 days of synthetic bars into the store layout, then query with `hive_partitioning = true`. Note what DuckDB does with the folder name `date=...` when the table already has a column called `date`. Measure, with `EXPLAIN ANALYZE`, whether a `WHERE known_at < ?` filter skips files. Write down the result as the honest state of the "pruning is a later optimisation" note in `docs/learn/02-point-in-time-data.md`, section 7.
4. Using the relational API, express `asof` for one security without writing SQL: `con.read_parquet(glob).filter(...).order(...)` and finish with `to_arrow_table()`. Decide which style I prefer for the data-quality suite and why.
5. Reproduce the `hash(r)` tie-breaker: write two rows with the same key, version, `known_at` and `ingested_at` but different `close` into two stores in opposite order (as `test_conflicting_rows_with_identical_timestamps_resolve_the_same_way_everywhere` in `tests/unit/test_store_property.py` does) and show both stores return the same row.

**I am done when.**
- I can write the as-of rule three ways (window with `row_number`, `QUALIFY`, `ASOF JOIN`) and they agree on the repo's test fixtures.
- I can explain each clause of the repo's query from the inside out without reading the chapter.
- I can state what the `date=` folder is for today and what it is not yet used for.

### C4. Time zones and market calendars

**What I will learn.** The difference between a naive and an aware datetime, and why the store refuses naive ones. How IANA zones such as `America/New_York` handle daylight saving, and why "08:30 New York" is a different UTC hour in March and in November. What a market calendar gives me: sessions, holidays, half-days, opens and closes. How the repo turns "a fact dated only by a day" into a usable moment with `next_open_after`.

**Why the system needs it.** The Data contracts say "All timestamps are UTC. Convert to New York time only for market-hours logic." The schedule (E2) runs `prepare` at 08:30, `decide` at 09:00 and `trade` at 09:35 New York time, only on XNYS session days, with timers set in `America/New_York` so clock changes need no code. The tests T-SCHED-1 (a clock-change week, a holiday, a half-day) and T-HALFDAY-1 depend on this. The code is `ensure_utc` in `src/ht/core/clock.py` and the `TradingCalendar` class in `src/ht/core/calendar.py`, with its tests in `tests/unit/test_calendar.py`. Chapter `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 12 to 14, teaches them.

**Resources (free).**
- [Docs] datetime: Basic date and time types (read "Aware and Naive Objects" first), Python documentation, 1.5 hours: https://docs.python.org/3/library/datetime.html
- [Docs] zoneinfo: IANA time zone support, Python documentation, 30 minutes: https://docs.python.org/3/library/zoneinfo.html
- [Docs] Time series / date functionality, the "Time zone handling" section, pandas documentation, 1 hour: https://pandas.pydata.org/docs/user_guide/timeseries.html
- [Docs] exchange_calendars README (the calendar library the repo uses for XNYS), Gerry Manoim and contributors, 1 hour: https://raw.githubusercontent.com/gerrymanoim/exchange_calendars/master/README.md

**Do this.**
1. In Python, build `datetime(2024, 3, 8, 8, 30, tzinfo=ZoneInfo("America/New_York"))` and the same for 2024-03-11, convert both to UTC and explain the one-hour difference. Repeat around the November change. Write the four UTC results in a table I keep.
2. Read `tests/unit/test_calendar.py`. Run it. Then write a script with `TradingCalendar` that lists every early-close session from 2016 to today and prints its close in both New York time and UTC.
3. Take the `acceptanceDateTime` example quoted in `docs/API_NOTES.md` (`2026-11-27T18:06:41.000Z`). Compute by hand the next XNYS open after it, then confirm with `TradingCalendar.next_open_after`. Do the same for a filing accepted at 02:00 UTC on a session day and for one accepted on a Saturday. This is `usable_from` for the `filings` table.
4. Compute `minutes_after_open` and `minutes_before_close` for 09:35 and 15:50 New York on a full day and on a half-day. State which of the two would be blocked by the execution window rules in the build plan (C5: no orders in the first 5 minutes or the last 10).
5. Write a small property test with hypothesis: for any aware timestamp between 2016 and 2030, `next_open_after(ts)` is strictly after `ts` and equals `session_open` of some session. Keep it as a candidate for `tests/unit/test_calendar.py`.

**I am done when.**
- I can say why `validate_row` rejects a naive `known_at` and what would go wrong if it did not.
- I can compute the UTC moment of 09:35 New York on any date, in both daylight-saving regimes, by hand.
- I can explain what a half-day does to the order window and to `close_out`.

### C5. Point-in-time truth: look-ahead, survivorship, restatements and backfilled rows

**What I will learn.** The four ways a backtest sees the future: look-ahead bias (using a value before it was published), survivorship bias (a universe made of today's survivors), restatements and edits (a later version shown as if it were the first), and backfilled rows (data loaded today about the past, which shows only its latest state). What `known_at`, `version` and `pit_quality` do about each. Why the as-of rule is "strictly before t". Why a large language model is a fifth leak, and how `clean_from` closes it.

**Why the system needs it.** This is INV-2, "Point-in-time everything", and the leakage controls listed at the end of Module specs A. The teaching chapter `docs/learn/02-point-in-time-data.md` already explains the store in detail, so this step is about reading it properly, proving the rule by hand, and adding the two things it leaves out: how the rule applies to each real feed (P1-01 to P1-07) and the LLM look-ahead problem (INV-3, Module specs B3, decision D-14 in `docs/decisions-taken-for-the-owner.md`). Files: `src/ht/store/asof.py`, `src/ht/store/writer.py`, `src/ht/store/pit.py`, `tests/unit/test_store_property.py`.

**Resources (free).**
- [Docs] Common pitfalls and recommended practices, the "Data leakage" section, scikit-learn documentation, 45 minutes: https://scikit-learn.org/stable/common_pitfalls.html
- [Paper] Assessing Look-Ahead Bias in Stock Return Predictions Generated By GPT Sentiment Analysis, Paul Glasserman and Caden Lin, read the abstract, the introduction and the design of the anonymisation test, 2 hours: https://arxiv.org/abs/2309.17322
- [Docs] Quickstart, Hypothesis documentation, 1 hour: https://hypothesis.readthedocs.io/en/latest/quickstart.html
- [Docs] How to use fixtures, and How to use temporary directories and files in tests, pytest documentation, 1 hour: https://docs.pytest.org/en/stable/how-to/fixtures.html , https://docs.pytest.org/en/stable/how-to/tmp_path.html

**Do this.**
1. Read `docs/learn/02-point-in-time-data.md` from start to end and answer its six "Check your understanding" questions out loud before opening the answers.
2. Reproduce `test_correction_is_seen_only_from_its_own_known_at` from `tests/unit/test_store.py` in a notebook with my own numbers: version 1 known at the close, version 2 known three days later. Read at day one and at day four. Then add a version 3 with a `known_at` earlier than version 2's and predict what `asof` returns at each moment before running it.
3. Run the property test with `uv run pytest tests/unit/test_store_property.py -q --hypothesis-show-statistics` and read the statistics. Change `max_examples` to 400 locally (do not commit) and watch the run time. Explain in one paragraph what the test proves and what it cannot prove (it checks the store, not a feature built on it).
4. Build the backfilled-rows table for the seven feeds in Module specs A: for each of bars, minute bars, corporate actions, news, filings and fundamentals, macro, and halal status, write the event time that becomes `known_at` on a backfill, the `pit_quality` value, and the one case where the backfill cannot be honest (for example a 2018 price correction made in 2018 is invisible today). Check each line against the table descriptions in `src/ht/store/schemas.py`.
5. Note one place where the chapter and the code differ today: the chapter's section 13 lists the `news` key as `article_id, version`, while `src/ht/store/schemas.py` keys `news` on `article_id` alone, so `asof` returns the latest knowable edit of each article (see `test_news_versions_share_a_key_so_asof_returns_the_latest_edit` in `tests/unit/test_store.py`). Write down which behaviour the build plan's Data contracts ask for and which the code gives.
6. Read the Glasserman and Lin paper's abstract and introduction. Write half a page connecting it to INV-3: why Claude cannot score a 2022 headline honestly, what `clean_from` (2026-10-01 for both models, decision D-14) protects, and why the plan's anonymisation needs its own leakage test (B3).

**I am done when.**
- I can name the five leaks (look-ahead, survivorship, restatement, backfill, LLM knowledge) and the control for each, pointing at a file or a task for every one.
- I can predict `asof` output for three versions with out-of-order `known_at` values and be right.
- I can explain to someone else why `known_at < t` and not `<= t`.

### C6. Ingestion engineering, part 1: REST pagination, rate limits, retries with backoff, idempotent re-runs

**What I will learn.** How a REST API hands back a long result in pages, and how a page token or cursor works. What a rate limit is, how servers signal it (status codes, headers), and why a client that retries immediately makes an outage worse. Exponential backoff with jitter. How to make an ingest job that can be killed at any moment and re-run without creating duplicate rows.

**Why the system needs it.** Task P1-01 backfills daily bars since 2016 for every asset on a free plan of 200 calls a minute, and must be re-runnable with "re-runs add no rows". P1-04 backfills every news article since 2015 "by REST, with pagination" at 50 articles a page (`docs/API_NOTES.md`, news REST). P1-06 must "stay under the SEC's limit of 10 requests a second" (A5). Working rule 3 says to read the current documentation before coding against an API, and `docs/API_NOTES.md` is where those readings live. The schedule (E2) says every job "is idempotent, has a timeout, retries with backoff, and alerts on failure".

**Resources (free).**
- [Docs] HOWTO Fetch Internet Resources Using The urllib Package, then the urllib.request reference, Python documentation, 1.5 hours: https://docs.python.org/3/howto/urllib2.html , https://docs.python.org/3/library/urllib.request.html
- [Docs] Using pagination in the REST API (a clean worked example of link headers and page cursors, from a well-documented API), GitHub Docs, 45 minutes: https://docs.github.com/en/rest/using-the-rest-api/using-pagination-in-the-rest-api
- [Docs] Rate limits for the REST API, and Best practices for using the REST API (the backoff advice), GitHub Docs, 1 hour: https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api , https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api
- [Book] Handling Overload (client-side throttling) and Addressing Cascading Failures (why retries amplify), Google SRE book, 2.5 hours: https://sre.google/sre-book/handling-overload/ , https://sre.google/sre-book/addressing-cascading-failures/
- [Docs] Historical bars (the `page_token`, `limit`, `feed`, `adjustment` and `asof` parameters), Alpaca Market Data API reference, 1 hour: https://docs.alpaca.markets/reference/stockbars

**Do this.**
1. Read the Alpaca sections of `docs/API_NOTES.md`: plan limits (200 calls a minute, 30 streamed symbols, SIP history once 15 minutes old), bars parameters, the `X-RateLimit-*` headers, and the news REST page size. Write the request plan for P1-01: how many calls a full backfill needs, how long it takes under the limit, and in what order symbols and years are fetched.
2. Write a tiny client with `urllib.request` against a local fake server (a few lines of `http.server`) that returns pages with a `next_page_token` and sometimes answers 429. Implement: follow tokens until none; on 429 or a 5xx, sleep `min(cap, base * 2**attempt)` plus random jitter and retry up to N times; give up with an error that names the last status. Test every branch with pytest.
3. Add a token-bucket limiter so the client never exceeds a configured number of calls a minute. Prove it with a test that counts calls in a fake minute (use `FrozenClock` or `SteppingClock` from `src/ht/core/clock.py`).
4. Make the job idempotent: a checkpoint file per symbol and year, written only after the store write succeeds, and a pre-write filter that drops keys and versions already present (from C1, exercise 4). Kill the job half way with an exception and re-run; assert `all_versions` row counts equal a clean single run.
5. Write the entry for `docs/API_NOTES.md` I would add after the first real run with the owner's keys: which quirks appeared, with the date. Keep it as a draft; working rule 3 says the notes are written from real documentation and real calls, not memory.

**I am done when.**
- My fake-server client passes tests for pagination, 429 backoff, a hard failure and a rate cap.
- A killed-and-restarted backfill produces the same `all_versions` as a clean run.
- I can explain why immediate retries can turn a hiccup into an outage, using the cascading failures chapter.

### C7. Ingestion engineering, part 2: websockets, asyncio basics and gap recovery

**What I will learn.** What a WebSocket is and how it differs from a REST call. The asyncio model: coroutines, tasks, an event loop, and a queue between a reader and a writer. How a live stream fails: disconnects, missed heartbeats, the client falling behind. The pattern that makes a stream safe: reconnect with backoff, remember the last message time, backfill the gap by REST, and de-duplicate on a key.

**Why the system needs it.** Task P1-05 is the live news stream "with gap recovery and `received_at`", and its "Done when" is that "a 10-minute stream outage loses no articles" (A4). The stream stamps each article with `received_at` and stores every version seen, and on reconnect "backfill the gap by REST and de-duplicate on `article_id` and `version`". `docs/API_NOTES.md` records the stream URL, the ten-second authentication window, the subscribe message and the one-connection limit. The `Broker` protocol in the build plan (C4) also has `stream_fills`, so the same pattern returns in Phase 4.

**Resources (free).**
- [Docs] asyncio: Asynchronous I/O, then Coroutines and Tasks, then Queues, Python documentation, 3 hours: https://docs.python.org/3/library/asyncio.html , https://docs.python.org/3/library/asyncio-task.html , https://docs.python.org/3/library/asyncio-queue.html
- [Docs] websockets README, then the first tutorial, the websockets library, 1.5 hours: https://raw.githubusercontent.com/python-websockets/websockets/main/README.rst , https://raw.githubusercontent.com/python-websockets/websockets/main/docs/intro/tutorial1.rst
- [Docs] websockets FAQ for clients (how to reconnect, how to handle a dropped connection), the websockets library, 45 minutes: https://raw.githubusercontent.com/python-websockets/websockets/main/docs/faq/client.rst
- [Docs] Real-time News (the stream the system subscribes to), Alpaca documentation, 45 minutes: https://docs.alpaca.markets/docs/streaming-real-time-news
- [Docs] Websocket Streaming (the trade-updates stream used later for `stream_fills`), Alpaca documentation, 30 minutes: https://docs.alpaca.markets/docs/websocket-streaming

**Do this.**
1. Write an asyncio program with two tasks and a queue: a producer that puts one number a second, a consumer that writes each number to a list. Add a third task that cancels the producer after ten seconds. Draw the event loop's schedule by hand for the first three seconds.
2. With the websockets library, run a local server that sends a fake article every second as JSON with `id`, `created_at`, `updated_at` and a `version` counter that sometimes repeats an earlier `id` with a higher version (an edit). Write a client that reconnects with backoff when the server drops it, and stamps each message with `received_at` from an injected clock.
3. Make the server drop the connection for ten minutes of simulated time (use a stepping clock, not a real wait). On reconnect, the client must ask the fake REST endpoint for everything between the last `received_at` and now, then merge both sources by `(article_id, version)`. Assert no article is lost and none is written twice. This is P1-05's "Done when" in miniature.
4. Map the fake fields to the `news` table in `src/ht/store/schemas.py`: which field becomes `known_at` for a live row (`received_at`), and which for a backfilled row (`created_at`, or `updated_at` when later), and what `pit_quality` each gets.
5. Read the Alpaca real-time news page and `docs/API_NOTES.md` together. Write the five-line checklist a reconnect must satisfy against the real service: authenticate within ten seconds, subscribe to `*`, respect the single-connection rule, log the gap, backfill with the REST `start` and `end` parameters.

**I am done when.**
- My local stream survives a simulated ten-minute outage with zero lost and zero duplicated articles, and a test proves it.
- I can explain the difference between a task, a coroutine and the loop, and where a blocking call would freeze everything.
- I can state which timestamp becomes `known_at` for a live article and for a backfilled one.

### C8. Alpaca market data as a source: bars, corporate actions, news, quotes and assets

**What I will learn.** What each Alpaca data endpoint returns and what it does not say. Why the consolidated (SIP) feed, not IEX, is used for history. What "raw" prices are and how split and dividend adjustments are derived on read from `corp_actions`. How a renamed ticker's history is fetched with the `asof` parameter. What a quote snapshot is and why the system samples quotes from 09:35 to 09:45. Why the broker's asset list describes today only.

**Why the system needs it.** Tasks P1-01 (daily bars since 2016, consolidated feed, raw prices), P1-02 (corporate actions and adjusted series: "no jumps on split dates for 20 checked symbols"), P1-04 (news backfill) and P1-11 (minute bars and the quote sampler) are the feeds of Module specs A3 and A4. `docs/API_NOTES.md` already records, with quotes, the plan limits, the `feed`, `adjustment`, `limit` and `asof` parameters, the corporate-action types and fields, the news fields and the quote fields; it also lists what is still unknown without keys (delisted-symbol behaviour, news history depth, the timestamp the news filter uses). The tables are `bars_daily`, `bars_minute`, `quotes`, `corp_actions`, `news` and `assets` in `src/ht/store/schemas.py`.

**Resources (free).**
- [Docs] About Market Data API (plans, feeds, limits), Alpaca documentation, 45 minutes: https://docs.alpaca.markets/docs/about-market-data-api
- [Docs] Historical bars, Alpaca Market Data API reference, 1 hour: https://docs.alpaca.markets/reference/stockbars
- [Docs] Corporate actions, Alpaca Market Data API reference, 1 hour: https://docs.alpaca.markets/reference/corporateactions-1
- [Docs] News articles (REST), Alpaca Market Data API reference, 45 minutes: https://docs.alpaca.markets/reference/news-3
- [Docs] Snapshots and Latest quotes, Alpaca Market Data API reference, 45 minutes: https://docs.alpaca.markets/reference/stocksnapshots-1 , https://docs.alpaca.markets/reference/stocklatestquotes-1
- [Docs] Retrieve All Assets (the tradable-asset list that `assets` snapshots daily), Alpaca Trading API reference, 30 minutes: https://docs.alpaca.markets/reference/getassets

**Do this.**
1. Read the market data section of `docs/API_NOTES.md` beside the bars reference. Write the exact query the P1-01 backfill sends for one symbol and one year: `feed=sip`, `adjustment=raw`, the `limit` rule ("1 to 10000 total data points, not per symbol"), and how `page_token` continues. Say why IEX volume would break the universe's $10M liquidity filter (A3).
2. Take the META and FB example quoted in `docs/API_NOTES.md` (the `asof` parameter and the rename date it quotes). Write out the two requests that fetch the old symbol's history under the old name, and the `symbol_map` rows that result (`valid_from`, exclusive `valid_to`). Check them against `test_symbol_resolution_is_dated` in `tests/unit/test_store.py`.
3. Build a synthetic series with a 2-for-1 `forward_split` on an ex-date and a $0.50 `cash_dividend`. Write the "adjust on read" function the plan asks for (A3: derive split- and dividend-adjusted series from `corp_actions`). Check that the adjusted close shows no jump across the split and that the raw close does. Decide what `known_at` a backfilled corporate action gets (the plan: the ex-date session open) and why.
4. Design the quote sampler of P1-11: every session, between 09:35 and 09:45 New York, one multi-symbol snapshot call per batch of symbols, stored in `quotes` with `ts` as `known_at`. Compute how many calls a 500-symbol universe needs per day and check it against the plan's limit.
5. Read the `assets` endpoint and the plan's A7 note that "the broker has no historical asset list, and it renames delisted symbols". Write one paragraph on why the `assets` table has `snapshot_date` in its key and why past universes can never come from it. This sets up C11.
6. Without keys, build the bars and news clients against recorded fixtures (JSON files in `tests/fixtures/`), as the plan's free path allows. Keep the open questions from `docs/API_NOTES.md` ("Still open from the P0-06 question list") as a checklist for the first run with keys.

**I am done when.**
- I can compute a split-adjusted close by hand for a 2-for-1 split and show no jump.
- I can list the parameters of a correct P1-01 bar request and explain each.
- I can say why `assets` is a daily snapshot and not a history.

### C9. SEC EDGAR as a data source: submissions, company facts, XBRL, acceptance time, bulk files and Form 25

**What I will learn.** What EDGAR is and what the three JSON APIs give me: `submissions` (every filing of one company with its acceptance time), `companyfacts` (every XBRL fact a company has reported, by taxonomy and tag), and `frames` (one tag across all companies for one period). What XBRL is: tagged numbers with a context (period, unit), organised in taxonomies, `dei` for cover-page facts such as shares outstanding and `us-gaap` for the financial statements. Why acceptance time, not filing date or quarter end, is the point-in-time moment. How restatements show up. What the bulk files are for. How the full-text search finds Form 25 delisting notices.

**Why the system needs it.** Task P1-06 ingests filings, fundamentals, shares outstanding and SIC codes; its "Done when" is "20 hand-checked filings match on value and `known_at`" (A5). The `filings`, `fundamentals` and `shares_outstanding` tables in `src/ht/store/schemas.py` carry `cik`, `accession` and `usable_from`. The computed halal screen (P1-08) and the quality and value features (P2-05) are built on these facts, so a wrong `known_at` here leaks straight into the model. `docs/API_NOTES.md` records the User-Agent rule, the 10 requests a second limit, and the `acceptanceDateTime` field it found in the submissions feed. The SEC's developer pages on www.sec.gov refused the link checker, so this step reads the data endpoints themselves and the notes.

**Resources (free).**
- [Docs] The submissions API, one company's filing history as JSON (open it in a browser with the owner's contact string, or save it and read it with Python), SEC EDGAR, 1 hour: https://data.sec.gov/submissions/CIK0000320193.json
- [Docs] The company facts API, every XBRL fact for one company (large; read it with `json` and explore the keys), SEC EDGAR, 2 hours: https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json
- [Docs] The frames API, one tag for all companies for one period, SEC EDGAR, 30 minutes: https://data.sec.gov/api/xbrl/frames/us-gaap/Revenues/USD/CY2023.json
- [Docs] EDGAR full-text search, the query for "Form 25" (the search engine behind the delisting lookup), SEC EDGAR, 30 minutes: https://efts.sec.gov/LATEST/search-index?q=%22Form%2025%22
- [Docs] Merge, join, concatenate and compare, and `merge_asof` (for joining facts to the prices knowable at the same time), pandas documentation, 1 hour: https://pandas.pydata.org/docs/user_guide/merging.html , https://pandas.pydata.org/docs/reference/api/pandas.merge_asof.html

**Do this.**
1. Read the EDGAR section of `docs/API_NOTES.md` first: the block page text, the rate rule, the fields of `filings.recent`. Then open the submissions file (with the owner's `SEC_USER_AGENT`, never without it). Find the latest 10-K: its `accessionNumber`, `filingDate`, `reportDate` and `acceptanceDateTime`. Compute `known_at` (the acceptance time) and `usable_from` (the next XNYS open after it, with `TradingCalendar.next_open_after` from C4). Write down why `reportDate` would be a leak of months and `filingDate` a leak of hours.
2. Open the company facts file. Describe its shape in a short note: top-level keys, then taxonomies (`dei`, `us-gaap`), then tags, then units, then a list of facts each carrying a period, a value, an accession number, a form type and a filed date. Find the cover-page shares outstanding under `dei` and the revenue tag the company uses under `us-gaap` (companies use different tags; list the ones present). This is the raw material of `shares_outstanding` and `fundamentals`.
3. Join facts to acceptance times by accession number, as A5 says ("Company facts alone carry only a filing date"). For one tag and one fiscal period, list every accession that reported it. Where a later accession reports a different value for the same period, that is a restatement: write it as `version` 2 with the later filing's `known_at`. Write the pandas code and a test with a hand-made example.
4. Run the frames query for revenue in one calendar year. Explain what a frame is and why it is handy for a cross-sectional check (every company, one period) but useless for point-in-time features (it shows the latest value only).
5. Read the plan's A5 on the bulk files (`companyfacts.zip`, `submissions.zip`) and write the backfill plan: bulk first, API for updates, rate limited to 10 a second, idempotent on `(cik, accession, tag)`. Note the plan's warning that the shared egress address of a cloud session may be throttled, so EDGAR ingest may need to run on the owner's Mac.
6. Hand-check three filings (P1-06 asks for 20; do three now, the rest when the ingest exists): for each, the value of one tag, the shares outstanding and the `known_at`, compared against the filing page on EDGAR in a browser.

**I am done when.**
- For three filings I can produce value, shares outstanding, `known_at` and `usable_from`, and explain why the filing date is not enough.
- I can explain what a restatement looks like in company facts and how it becomes a new version.
- I can describe the company facts JSON shape from memory down to the fact level.

### C10. FRED and ALFRED vintages: first-release values, revisions and real-time periods

**What I will learn.** That macro series are revised: the CPI number published for a month is changed later, so a backtest that uses today's series knows things that were not known then. What a vintage is (the series as it looked on a date), what ALFRED is (the archive of vintages), and how the FRED API exposes this through real-time periods, `output_type` and `vintage_dates`. Why a vintage date has no time of day, and what the system does about it.

**Why the system needs it.** Task P1-07 ingests rates, the yield curve, CPI and VIX "with vintages", and its "Done when" is that a revised observation returns its first-published value for dates before the revision and the revised value after (A6). The `macro` table in `src/ht/store/schemas.py` is keyed by `series_id, obs_date, vintage` and its `known_at` is "the next XNYS open after the vintage date, never the observation date". The regime features of B2 (VIX level, yield-curve slope) are built on it. `docs/API_NOTES.md` records the FRED facts: `realtime_start` and `realtime_end`, the four `output_type` values, the `vintage_dates` parameter and its limits, the `series/vintagedates` endpoint, the first-release query example, and the series notes for `VIXCLS`, `CPIAUCSL`, `DGS10` and `T10Y2Y`, including the "Copyrighted: Citation Required" flags and the terms of use.

The FRED and ALFRED documentation pages could not be reached by the link checker on this network, so none is linked here. I read their content as quoted in `docs/API_NOTES.md` and open the pages themselves from my own machine.

**Resources (free).**
- [Docs] H.15 Selected Interest Rates (the Federal Reserve release that `DGS10` comes from; read the release notes about how the daily rates are produced), Federal Reserve Board, 30 minutes: https://www.federalreserve.gov/releases/h15/
- [Docs] `merge_asof` (the join that attaches the latest vintage knowable before each decision time), pandas documentation, 30 minutes: https://pandas.pydata.org/docs/reference/api/pandas.merge_asof.html
- [Docs] Group by: split-apply-combine (for "first value per observation date" and "latest value per vintage"), pandas documentation, 1 hour: https://pandas.pydata.org/docs/user_guide/groupby.html

**Do this.**
1. Read the FRED section of `docs/API_NOTES.md` twice. Write the two requests P1-07 needs for `CPIAUCSL`: one for first-release values only (`output_type=4` with the wide real-time range quoted in the notes) and one for all vintages (`output_type=2`), and explain the difference between "observations by real-time period" and "observations by vintage date".
2. Build a synthetic CPI history in pandas: 24 monthly observations, each revised once a month later and once more a year later. Store it as `macro` rows with `series_id, obs_date, vintage, value`, `known_at` equal to the next XNYS open after the vintage date (C4). Then write "value of the March observation as of date d" with `Store.asof` and check it returns the first release before the revision and the revised value after. This is P1-07's "Done when" on synthetic data.
3. Explain, in one paragraph, why `known_at` uses the vintage date and never the observation date, and why it is the next open after the vintage date rather than the vintage date itself (a vintage date has no time of day; `docs/API_NOTES.md` confirms the observation dates carry no time zone).
4. Read the H.15 release page and note how the daily series is described there. Then write the regime-feature definitions that will consume `macro`: VIX level, 10-year minus 2-year slope, and the lag each one carries by construction.
5. Write the FRED terms line the dashboard must carry (quoted in `docs/API_NOTES.md`) into my notes for P4-08.

**I am done when.**
- My synthetic vintage test passes: first-release before the revision, revised value after.
- I can explain vintage, real-time period and first release without notes.
- I can say what `known_at` is for a macro row and why.

### C11. Listing history and delistings: why the asset list is not history

**What I will learn.** Where companies come from and go: IPOs, spin-offs, uplistings, name and ticker changes, mergers, bankruptcies and other delistings. Why a universe built from today's tradable list is survivorship-biased, and how large that bias can be. The sources that rebuild history: filings around each date, Form 25 delisting notices, dated former names, the broker's inactive assets and their bars, and corporate-action records of name changes and mergers. How an index provider treats these events, which is the model for the backtester's treatment.

**Why the system needs it.** Task P1-03 builds the security master and `symbol_map` and must resolve "50 known delistings from 2017 to 2024, with bars to their last trading day", with the method in an ADR; if no source combination achieves that, the plan says stop and ask the owner (A7). Task P1-10 rebuilds the universe for every past date and T-SURV-1 checks that delisted names appear until their last session. B1 fixes the delisting return in backtests: a cash acquisition exits at the last price, any other delisting takes minus 30 percent, recorded in an ADR. The code is `src/ht/store/securities.py` (`security_for_symbol`, `listed_on`, inclusive `delisted_at`, exclusive `valid_to`) and the `securities`, `symbol_map` and `assets` schemas. Chapter `docs/learn/02-point-in-time-data.md`, section 9, teaches the dated symbol map.

**Resources (free).**
- [Docs] Retrieve All Assets (status, tradable, fractionable: today's list only), Alpaca Trading API reference, 20 minutes: https://docs.alpaca.markets/reference/getassets
- [Docs] Corporate actions (the `name_change`, `cash_merger`, `stock_merger`, `worthless_removal` and other types with `old_symbol` and `new_symbol`), Alpaca Market Data API reference, 45 minutes: https://docs.alpaca.markets/reference/corporateactions-1
- [Docs] The submissions API (the `form` array of a company's filings, where the exchange's delisting notice appears as a Form 25 entry), SEC EDGAR, 45 minutes: https://data.sec.gov/submissions/CIK0000320193.json
- [Docs] EDGAR full-text search for "Form 25", SEC EDGAR, 30 minutes: https://efts.sec.gov/LATEST/search-index?q=%22Form%2025%22
- [Standard] Corporate Actions and Events Guide for Market Capitalisation Weighted Indices (how an index provider times and treats mergers, spin-offs, delistings and name changes), FTSE Russell, 2 hours: https://www.lseg.com/content/dam/ftse-russell/en_us/documents/policy-documents/corporate-actions-and-events-guide.pdf

**Do this.**
1. Simulate survivorship bias. Generate 500 synthetic stocks with random-walk prices over ten years; make the worst 10 percent delist half way. Compute the equal-weight return of (a) all 500 including the delisted ones at the plan's minus 30 percent rule, and (b) only the survivors. Report the gap. This number is why T-SURV-1 exists.
2. Read `src/ht/store/securities.py`. Write `symbol_map` rows for a rename (old symbol ends, new symbol starts the same day) and for a recycled ticker (a new company takes a symbol a delisted one dropped). Check `security_for_symbol` on the day of the change and the day before, and explain the exclusive `valid_to`.
3. Read the FTSE Russell guide's sections on timing and on the treatment of mergers, spin-offs and delistings. Write a one-page mapping from each event type to what the backtester must do to a position (C15) and to `securities.delisted_at` and `delisting_reason`.
4. Design the listing-history method for the P1-03 ADR, with the plan's three source families: EDGAR (companies filing annual and quarterly reports around each date, Form 25 notices found through full-text search, dated former names in the submissions file), the broker's inactive assets and their bars, and the broker's corporate actions (name changes, mergers, removals). Write how a conflict between sources is resolved and how the result is dated so that `symbol_map` itself can be read through `asof`.
5. Write the T-SURV-1 test design: a fixture of ten known delistings with last sessions, a universe rebuilt for a date before each, and the assertion that each appears until its last session and not after.

**I am done when.**
- I can state the survivorship gap from my simulation and explain why a survivors-only universe inflates a backtest.
- I can resolve a recycled ticker correctly on three dates using `symbol_map` logic.
- I can name the three source families for listing history and the delisting return rules of B1.

### C12. Data-quality suites: coverage, gaps, duplicates, outliers and timestamp sanity

**What I will learn.** The checks every feed needs before anyone trusts it: coverage against the expected sessions, gaps, duplicates across batches, impossible values (high below low, zero volume on a session day, a 50 percent one-day move), and timestamp sanity (`known_at` before `ingested_at`, `known_at` at or after the event time, nothing in the future). How to turn checks into a daily report with a breach that alerts. How monitoring thinking (symptoms versus causes, what deserves a page) applies to data.

**Why the system needs it.** Task P1-12 is "Data quality suite: coverage, gaps, duplicates, outliers, timestamp sanity, daily report", done when "the report runs daily and alerts on a breach". Gate A requires at least 99 percent price coverage and a `backfill_latest` share per table. The writer only de-duplicates within one batch; the chapter `docs/learn/02-point-in-time-data.md`, section 3, says cross-batch conflicts are for this suite to find, through `Store.all_versions` (the audit read that features must never use). Alerts go through `src/ht/ops/alerts.py`. Great Expectations is not in the stack, so the suite is pandas, DuckDB and pytest-style checks.

**Resources (free).**
- [Docs] Working with missing data, pandas documentation, 1 hour: https://pandas.pydata.org/docs/user_guide/missing_data.html
- [Docs] `DataFrame.duplicated`, pandas documentation, 20 minutes: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.duplicated.html
- [Docs] Windowing operations (rolling statistics for outlier scores), pandas documentation, 1 hour: https://pandas.pydata.org/docs/user_guide/window.html
- [Book] Think Stats 2e, chapter 2, Distributions (histograms, outliers, what a tail looks like), Allen Downey, 1.5 hours: https://greenteapress.com/thinkstats2/html/thinkstats2003.html
- [Book] Monitoring Distributed Systems (the four golden signals, symptoms versus causes, what should page), Google SRE book, 1.5 hours: https://sre.google/sre-book/monitoring-distributed-systems/
- [Book] Service Level Objectives (how to state a freshness or coverage target), Google SRE book, 1 hour: https://sre.google/sre-book/service-level-objectives/

**Do this.**
1. Coverage: for a fixture store with ten securities over one year, compute per security the number of sessions with a bar divided by the sessions it was listed (`TradingCalendar.sessions_between` and `listed_on`). Report the 99 percent threshold pass or fail. Then list the gaps as date ranges.
2. Duplicates across batches: write two batches with the same `(key, version)` but different `close` into a store (the writer cannot see across batches). Detect it from `all_versions` with a `groupby` on key and version and a count of distinct fact hashes. This is the conflict `asof` resolves deterministically but the suite must report.
3. Outliers: compute daily returns per security and flag returns beyond a rolling z-score of 8, plus `high < low`, `low <= 0` and `volume == 0` on a session day. Check each flag against `corp_actions` before calling it an error: a 2-for-1 split in raw prices looks like a minus 50 percent day.
4. Timestamp sanity: for every table present, assert `known_at <= ingested_at`, `known_at` not in the future relative to the injected clock, and, where the table has an event time (bar `date` close, `accepted_at`, `created_at`), `known_at` at or after it. Report the `backfill_latest` share per table for the Gate A report.
5. Write the suite as functions that return a small result record (check name, table, value, threshold, pass) and a runner that prints a Markdown report and calls the alert function on any failure. Plant one gap in the fixture and watch the alert fire. Then read the monitoring chapter and decide which failures deserve an immediate alert and which belong only in the daily summary.

**I am done when.**
- The suite runs on a fixture store, prints a report and alerts on a planted gap.
- I can tell a split from a bad print and explain how.
- I can state a coverage SLO and a freshness SLO for bars and news in one sentence each.

### C13. Proving no leak: the store-level look-ahead harness and property tests with hypothesis

**What I will learn.** How to test a rule rather than an example: generate many random inputs and check an invariant for all of them, let the framework shrink a failure to its smallest case. How to build the "delete the future and recompute" harness that the plan calls the base of T-LEAK-1. Why strict expected-fail placeholders exist and what "never weaken a test" means in practice.

**Why the system needs it.** Task P1-13 is the "Store-level look-ahead harness, the base of T-LEAK-1", done when "deleting future rows changes no `asof` result". T-LEAK-1 then applies the same harness to every feature (P2-05, P3-01, P3-02), and T-LEAK-3 (P2-12) applies it to the whole pipeline for one date. The existing property test `tests/unit/test_store_property.py` proves the rule for `asof` on one table; the placeholder for T-LEAK-1 sits in `tests/invariants/test_placeholders.py` as a strict expected-fail owned by its tasks (chapter `docs/learn/04-tech-stack-and-working-rules.md`, section 13, explains why strict). The build plan's conventions ask for property tests on the store, the validator, order IDs and settlement.

**Resources (free).**
- [Docs] Quickstart, then What you can generate and how (strategies), Hypothesis documentation, 2.5 hours: https://hypothesis.readthedocs.io/en/latest/quickstart.html , https://hypothesis.readthedocs.io/en/latest/data.html
- [Docs] Stateful tests (rule-based state machines, for sequences of writes and reads), Hypothesis documentation, 1.5 hours: https://hypothesis.readthedocs.io/en/latest/stateful.html
- [Docs] How to use skip and xfail to deal with tests that cannot succeed (strict xfail), pytest documentation, 30 minutes: https://docs.pytest.org/en/stable/how-to/skipping.html
- [Docs] How to parametrize fixtures and test functions, pytest documentation, 45 minutes: https://docs.pytest.org/en/stable/how-to/parametrize.html
- [Docs] How to monkeypatch/mock modules and environments (for injecting a clock or a store root), pytest documentation, 45 minutes: https://docs.pytest.org/en/stable/how-to/monkeypatch.html

**Do this.**
1. Read `tests/unit/test_store_property.py` line by line: the strategy, `_materialise`, the two stores, the three assertions. Write down why the fact and `known_at` are derived from the key and version (the data contract: one key and version carry one fact knowable at one moment).
2. Write the harness as a function: given a store root and a time `t`, create a truncated copy that holds only rows with `known_at < t` (filter `all_versions` per table and write to a temporary root), then run any function `f(store, t)` on both and compare results. Make the comparison canonical (sorted rows) as the repo's `_canonical` does.
3. Apply the harness to `asof` on every table in `SOURCE_TABLES` with random rows generated per schema from `schema_for(table)`. This generalises the existing test from `bars_daily` to all fourteen tables and is the P1-13 deliverable.
4. Write a toy feature, "20-day mean close per security as of t", once correctly through `asof` and once wrongly through `all_versions`. Run the harness on both and watch it pass the first and fail the second. Keep the wrong version as a negative test (a test that asserts the harness catches a planted leak).
5. Write a stateful hypothesis test: rules are "write a batch", "advance the clock", "read asof"; the invariant is that a read never returns a row with `known_at` at or after the clock. Compare the bugs this finds with the example-based tests in `tests/unit/test_store.py`.
6. Read the T-LEAK-1 and T-LEAK-3 placeholders in `tests/invariants/test_placeholders.py`. Write what each must assert once a feature pipeline exists, and why a placeholder that unexpectedly passes should fail the suite.

**I am done when.**
- The harness passes for `asof` on all source tables and fails on the planted `all_versions` leak.
- I can explain shrinking and why a derived fact per key and version matters for the generator.
- I can say what makes an xfail strict and why the repo wants it strict.

### C14. The cost model: half-spread, slippage and regulatory fees on buys and sells

**What I will learn.** The three costs a trade pays: half the bid-ask spread (I buy at the ask and sell at the bid), slippage (the price moves while my order works, more when volatility is high), and regulatory fees. Which fees hit sells, which hit buys, and how rounding up to a cent per day turns a tiny rate into a large percentage on a $1 order. How to estimate half-spread per liquidity bucket from sampled quotes. Why paper fills are optimistic and every paper result is also reported cost-adjusted.

**Why the system needs it.** Task P2-03 builds `backtest/costs.py` and `config/costs.yaml`, done when "costs on a sample trade match a hand calculation" and the spread source has an ADR checked against a quote sample. B4 says: half-spread by liquidity bucket from the 09:35 to 09:45 quotes, volatility-scaled slippage, regulatory fees per the broker's schedule rounded up to a cent per day, and "On a $1 sell, one cent is 1%". `docs/API_NOTES.md`, finding 1, corrects the plan: the CAT fee is charged on purchases as well as sales, so the cost model must add a buy-side fee (decision D-16). The notes also record that the SEC fee is principal-based on sells and rounded up to the nearest penny, that the FINRA TAF is per share on sells, rounded up and capped, and that the numeric rates are in the owner's brokerage fee schedule, not on the documentation pages. `config/costs.yaml` today holds `TBD-P2-03` values, and the loader refuses to run a job that needs a TBD value.

**Resources (free).**
- [Docs] What are the regulatory fees? (which fee applies to which side, rounding, when they are charged), Alpaca Support, 30 minutes: https://alpaca.markets/support/regulatory-fees
- [Standard] Trading Activity Fee (the FINRA rule and its current rates and cap), FINRA, 30 minutes: https://www.finra.org/rules-guidance/guidance/trading-activity-fee
- [Standard] Consolidated Audit Trail (CAT) (what the CAT is and why there is a fee), FINRA, 30 minutes: https://www.finra.org/rules-guidance/key-topics/consolidated-audit-trail-cat
- [Docs] decimal: Decimal fixed-point and floating-point arithmetic (money and round-up-to-a-cent without float surprises), Python documentation, 1 hour: https://docs.python.org/3/library/decimal.html
- [Docs] Paper Trading (what the paper account does not simulate: fees, dividends, market impact, latency), Alpaca documentation, 30 minutes: https://docs.alpaca.markets/docs/paper-trading
- [Docs] Fractional Trading (the $1 minimum and the decimal limits on `qty` and `notional`), Alpaca documentation, 30 minutes: https://docs.alpaca.markets/docs/fractional-trading

**Do this.**
1. Write the fee function with `decimal`: inputs are side, shares, notional and the three rates (SEC fee rate on sell principal, TAF per share on sells with its cap, CAT per share on both sides), each accrued per day and rounded up to the cent with `ROUND_CEILING`. Take the rates from the owner's fee schedule when he supplies it; until then use placeholder values clearly marked so, as `config/costs.yaml` does with `TBD-P2-03`. Compute the fee on a $1 sell and on a $1 buy and show the percentage.
2. Reproduce B4's warning: on a $1 sell, one cent is 1 percent. Then compute what the same rounding does to a $10,000 order. Write one paragraph on why the micro profile (C3 in the plan) cannot survive the standard caps.
3. From a synthetic `quotes` table sampled 09:35 to 09:45, compute spread over midpoint per security per day, assign each security to a liquidity bucket by 20-day average dollar volume, and take the median half-spread per bucket. This is the spread model of `costs.yaml`. Write the ADR draft for the spread source (P2-03) and the check "against a quote sample" that proves the buckets.
4. Design volatility-scaled slippage: a coefficient times the 20-day daily volatility of the security, applied to the fill price in the direction against me. Decide what coefficient to start with and record it as a starting default that only config and an ADR may change (working rule 9).
5. Hand-calculate the total cost of one sample trade (half-spread plus slippage plus fees) and make the test that P2-03's "Done when" asks for: the code must match the hand number to the cent.
6. Read the paper trading page and C7 of the build plan. Write how a paper fill (filled at the quoted price, random partial fills ten percent of the time per `docs/API_NOTES.md`) is converted to a cost-adjusted result using the bid and ask stored at submission.

**I am done when.**
- My fee function matches a hand calculation on a $1 sell, a $1 buy and a $10,000 order.
- I can state which fees hit buys and cite where that came from (`docs/API_NOTES.md`, finding 1).
- I can explain how the half-spread buckets are built and how they are checked against quotes.

### C15. Building the backtest engine: event-driven design, fills at the fill bar, settlement, fractional shares, corporate actions, delistings and the benchmark

**What I will learn.** What an event-driven simulator is: a clock that steps through sessions and, within a session, through the same jobs the live system runs, with the same code. How a fill is decided at the fill bar. How settlement works and why a rotation takes two sessions. How fractional shares, splits, dividends and delistings change positions and cash. How a benchmark's total return is computed so the comparison is fair. The two acceptance checks that prove the engine's arithmetic.

**Why the system needs it.** Task P2-09 builds `backtest/engine.py` and `backtest/report.py`; P2-08 builds the execution pieces it calls (`intents.py`, `orders.py`, `settle.py`, `reconcile.py`, the ledger) against `SimBroker`. B4 fixes the rules: an order fills at the fill bar's open plus half-spread and slippage if that price is inside the limit band around the prior bar's close, otherwise unfilled; settlement is two days for trades before 2024-05-28 and one day from then; `backtest.capital_usd` for the standard profile and about $10 for the micro profile; fractional shares, corporate actions and delistings are modelled; benchmark equity is total return entered at the same fill bar. B1 fixes the label window from the fill bar (the first minute bar at or after 09:35) and the delisting returns. The "Done when": a no-trade strategy ends with exactly its starting cash, and buy-and-hold of one ETF matches an independent dividend-inclusive calculation to within costs plus 2 basis points a year. The injectable clock already exists in `src/ht/core/clock.py` (`FrozenClock`, `SteppingClock`), and the calendar in `src/ht/core/calendar.py`.

**Resources (free).**
- [Docs] heapq: Heap queue algorithm (a priority queue of timed events), Python documentation, 45 minutes: https://docs.python.org/3/library/heapq.html
- [Docs] dataclasses, and collections (deque for FIFO lots), Python documentation, 1.5 hours: https://docs.python.org/3/library/dataclasses.html , https://docs.python.org/3/library/collections.html
- [Standard] Corporate Actions and Events Guide for Market Capitalisation Weighted Indices (how dividends, splits and removals enter a total-return index), FTSE Russell, 1.5 hours for the sections on dividends, splits and deletions: https://www.lseg.com/content/dam/ftse-russell/en_us/documents/policy-documents/corporate-actions-and-events-guide.pdf
- [Docs] Glossary: Settlement, and Glossary: T+1 Settlement (the regulator's plain-language definitions), Investor.gov, 20 minutes: https://www.investor.gov/introduction-investing/investing-basics/glossary/settlement , https://www.investor.gov/introduction-investing/investing-basics/glossary/t1-settlement
- [Video] 16. Portfolio Management, MIT 18.S096 Topics in Mathematics with Applications in Finance, MIT OpenCourseWare, 1.5 hours (for how a practitioner thinks about turnover, costs and benchmarks): https://www.youtube.com/watch?v=8TJQhQ2GZ0Y

**Do this.**
1. Design the loop on paper first: for each session, events at 08:30 (`prepare`: features via `asof` at that moment), 09:00 (`decide`: targets and intents), 09:35 (`trade`: fills at the fill bar), every 15 minutes (`risk_monitor`), and close plus 30 minutes (`close_out`: activities, reconcile, ledger). Each event reads the clock, never the wall. Implement it with a heap of `(time, order, event)` tuples and a `SteppingClock`.
2. Implement the fill rule of B4 as a pure function: inputs are the minute bar at or after 09:35, the prior bar's close, the limit band (`execution.limit_band`, 0.005 in `config/base.yaml`), half-spread and slippage; output is a fill price or `None`. Test the boundary: a price exactly on the band edge, a gap open outside the band, a sell versus a buy.
3. Implement `settle.py`'s core: sale proceeds settle at the start of the next settlement day; the number of days is two before 2024-05-28 and one from then, per the build plan (B4 and C5), with the investor.gov glossary as the plain-language reference for what settlement means. A buy may not exceed the lower of settled cash and the broker's cash, minus open buys. Write the T-SETTLE-1 test: sell on day one, try to buy the full proceeds the same day, be refused, succeed the next day.
4. Model positions with fractional quantities (`qty` to 9 decimals, the $1 minimum, per `docs/API_NOTES.md`), using `Decimal`. Apply a 2-for-1 split (quantity doubles, cost basis halves), a cash dividend (cash in, an `activities` row, a `purification` note), a cash acquisition (position exits at the last price) and another delisting (minus 30 percent, B1). Reconcile positions and cash after each to the cent, as C6 of the build plan asks.
5. Compute benchmark total return for one ETF: start at the same fill bar as the strategy, reinvest each cash dividend at the next fill bar, and compare with an independent calculation done in a separate notebook from raw closes and dividends. Read the FTSE Russell guide's dividend and deletion sections to see how an index does the same.
6. Run the two acceptance checks on a fixture: the no-trade strategy ends with exactly its starting cash, and buy-and-hold matches the independent total return within costs plus 2 basis points a year. Log the backtest as an experiment (C21) with its config hash.

**I am done when.**
- Both B4 acceptance checks pass on a fixture and I can explain each cent of any difference.
- I can describe the fill rule, the settlement rule and the delisting rule from memory with their sources.
- I can draw the event loop for one session with the five jobs in order.

### C16. One code path: INV-5, the Broker protocol and SimBroker

**What I will learn.** Why the backtester, the paper account and the live account must run the same `portfolio/`, `risk/` and `execution/` code and differ only in the injected `Broker`. What a Python `Protocol` is and how it defines an interface without inheritance. How a simulated broker behaves like a real one: idempotent `submit` on `client_order_id`, order states, fills, activities, cancel. Why `mode` and `profile` are separate settings. How architecture tests enforce all this.

**Why the system needs it.** INV-5, "One code path", is enforced by T-PARITY-1 (P4-13): given the same inputs and the simulated broker, the backtest, paper and live configurations produce identical targets and orders. The `Broker` protocol is written out in Module specs C4, with `sim.py` for the backtester and every shadow ledger and `alpaca.py` for paper and live. The dependency rules say only `risk/validator.py` may call `broker.submit`, checked by `.importlinter` and `tests/invariants/test_arch.py` (T-ARCH-1). T-IDEM-1 (P2-08, P4-01) requires that replaying a run submits zero new orders, including after a timeout that followed acceptance. `Mode` and `Profile` are separate enums in `src/ht/core/types.py`; chapter `docs/learn/03-configuration-clock-and-the-live-guard.md`, section 6, explains why.

**Resources (free).**
- [Docs] typing: Support for type hints, the `Protocol` section, Python documentation, 1 hour: https://docs.python.org/3/library/typing.html
- [Docs] abc: Abstract Base Classes (the older alternative, so I can say why the plan chose `Protocol`), Python documentation, 30 minutes: https://docs.python.org/3/library/abc.html
- [Docs] Create an Order (the `client_order_id` field and the documented responses), Alpaca Trading API reference, 45 minutes: https://docs.alpaca.markets/reference/postorder
- [Docs] Working with /orders (order states and lifecycle), Alpaca documentation, 45 minutes: https://docs.alpaca.markets/docs/working-with-orders
- [Docs] unittest.mock (for a fake broker in tests when a full SimBroker is too much), Python documentation, 1 hour: https://docs.python.org/3/library/unittest.mock.html
- [Book] Testing for Reliability (why the simulated path must be tested like production), Google SRE book, 1 hour: https://sre.google/sre-book/testing-reliability/

**Do this.**
1. Copy the `Broker` protocol from Module specs C4 into a scratch file and write a `SimBroker` that implements it over the fixture store: `quote` returns the latest sampled quote, `submit` is idempotent on `client_order_id` (a second call with the same id returns the same acknowledgement and creates nothing), `fills` returns what the fill rule from C15 produced, `activities` returns dividends and fees.
2. Write the T-IDEM-1 test in miniature: run `trade` for a session, then run it again with the same intents; assert zero new orders. Add the hard case the plan names: a timeout after the broker accepted the order, where the retry must fetch the order by its id and adopt the broker's state instead of resubmitting.
3. Read `.importlinter` and `tests/invariants/test_arch.py`. Explain each contract in one line, then add a deliberately wrong import in a scratch module and watch `make lint` fail. Remove it.
4. Read the documented order responses on the Create an Order page and the "duplicate `client_order_id` response: not stated" line in `docs/API_NOTES.md`. Write the probe that P0-06 and T-IDEM-1 must run on paper to learn the real behaviour, and what the code does for each possible answer.
5. Write the parity test design for T-PARITY-1: one fixture, three configurations (`mode: paper`, `mode: live` with the guard satisfied by test fixtures, and the backtest), the same `SimBroker`, and an assertion that targets and orders are identical. List the only differences the plan allows between modes: the live-mode guard and the sanity-check failure rule (D5).

**I am done when.**
- My `SimBroker` passes an idempotency test including the accepted-then-timeout case.
- I can recite what may differ between backtest, paper and live, and what may not.
- I can explain the three import-linter contracts and which invariant each serves.

### C17. Validation, part 1: train and test leakage, walk-forward with purging and embargo, the stitched series, cross-sectional versus time-series splits

**What I will learn.** Why random K-fold splits lie on time series: neighbouring days are nearly the same sample, and a label that ends inside the test window has leaked the test period into training. Walk-forward: train up to a month, skip an embargo, test the next months, roll forward. Purging: drop training samples whose label window overlaps the test window. Embargo: a buffer after the test window. Why overlapping test windows double count, and how the stitched out-of-sample series avoids it. Why a cross-section (many stocks per date) must be split by date, never by row.

**Why the system needs it.** Task P2-10 builds `validation/splits.py` and the metrics, done when "split tests prove no train/test label overlap and no day counted twice". B5 fixes the scheme: train at least 36 months, skip an embargo of 10 trading days, test 3 months, roll one month, and use only the first month after each fit in the stitched series; months 2 and 3 feed a staleness report. The values live in `config/base.yaml` under `validation`. Second-stage learners train only on inner walk-forward predictions, never on K-fold predictions. Labels carry `label_end_ts` (B1) so purging can be computed.

**Resources (free).**
- [Docs] Cross-validation: evaluating estimator performance, including "Cross validation iterators for grouped data" and "Cross validation of time series data", scikit-learn documentation, 2 hours: https://scikit-learn.org/stable/modules/cross_validation.html
- [Docs] TimeSeriesSplit (read its `gap` parameter: a built-in embargo), scikit-learn documentation, 30 minutes: https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html
- [Video] Machine Learning Fundamentals: Cross Validation, StatQuest, 10 minutes: https://www.youtube.com/watch?v=fSytzGwwBVw
- [Docs] Common pitfalls and recommended practices (the leakage section again, now for preprocessing fitted on the full sample), scikit-learn documentation, 30 minutes: https://scikit-learn.org/stable/common_pitfalls.html
- [Course] Pandas for Panel Data (a panel is exactly the stock-by-date table the splits must respect), QuantEcon, 1.5 hours: https://python.quantecon.org/pandas_panel.html
- Paid, optional: Marcos López de Prado, Advances in Financial Machine Learning, chapter 7 on purged K-fold and embargo.

**Do this.**
1. Build a synthetic panel: 200 securities, ten years of sessions, a `decision_ts`, a 5-session `fwd_excess` label and its `label_end_ts`. Show the leak: fit a model with random K-fold by row and report an inflated score, then split by date and watch it fall.
2. Implement the walk-forward generator with the config values: an expanding training window of at least 36 months, an embargo of 10 trading days (count sessions with `TradingCalendar`, not calendar days), a 3-month test window, a 1-month roll. Yield `(train_dates, test_dates)`.
3. Implement purging: remove from the training set every sample whose `[decision_ts, label_end_ts]` overlaps the test window or the embargo after it. Write the test P2-10 asks for: no training `label_end_ts` falls at or after the test window's start minus zero, and no training sample starts inside the test window plus embargo.
4. Build the stitched out-of-sample series: for each fit keep only the first test month's predictions; assert each date appears exactly once ("no day counted twice"). Separately collect months 2 and 3 into the staleness report and compute how the rank IC decays by month since fit.
5. Explain in one paragraph why cross-sectional rank normalisation (B2: winsorised and rank-normalised per date, nothing fitted on the full sample) is leak-free by construction, while a z-score fitted on all dates is not. Point at the scikit-learn pitfalls page for the general rule.
6. Write the inner walk-forward for second-stage learners: within each outer training window, run a smaller walk-forward to produce out-of-sample predictions of the first-stage model, and train the stacker on those only. Explain why K-fold predictions would leak here.

**I am done when.**
- My split tests prove no label overlap and no double counting on the synthetic panel.
- I can explain purging, embargo and the stitched series in a minute each, with the config values.
- I can say why splitting a panel by row is a leak even when the dates look random.

### C18. Validation, part 2: multiple testing, the probability of backtest overfitting, the deflated Sharpe ratio, the false strategy theorem and combinatorial purged cross-validation

**What I will learn.** Why trying many strategies and reporting the best is a multiple-testing problem: with enough trials the best backtest looks good by luck alone. The false strategy theorem: the expected maximum Sharpe ratio of N zero-skill strategies grows with N. The deflated Sharpe ratio: compare the observed Sharpe against that expected maximum, adjusted for non-normal returns and the number of effectively independent trials. The probability of backtest overfitting (PBO) by combinatorially symmetric cross-validation: split the return matrix into blocks, form every half-and-half combination, and count how often the in-sample winner ranks below the median out of sample. Combinatorial purged cross-validation (CPCV): many test paths for one configuration.

**Why the system needs it.** Task P2-11 builds `validation/pbo.py`, `validation/dsr.py` and `validation/cpcv.py`, done when "known-answer tests pass on synthetic data". B5 specifies CSCV with 16 blocks on the matrix of daily active out-of-sample returns of every logged configuration, and the deflated Sharpe on the active series using the number of clusters of correlated trials and the variance of their Sharpe ratios. Gate B (ADR-0003 in `docs/adr/0003-gate-definitions.md`) requires a deflated Sharpe above 0.9 and PBO below 0.3, and the ADR says why the literature's stricter cut-offs were not adopted. Working rule 6 feeds the trial count: "A trial is any configuration whose out-of-sample result was viewed."

The original papers are "The Probability of Backtest Overfitting" (Bailey, Borwein, López de Prado and Zhu) and "The Deflated Sharpe Ratio" (Bailey and López de Prado). Their public copies are on SSRN, which refused the link checker, so they are named here without links; López de Prado's site below lists them under Publications.

**Resources (free).**
- [Book] An Introduction to Statistical Learning (second edition, with Python), chapter 13, Multiple Testing (family-wise error rate, false discovery rate, why the best of many is biased), James, Witten, Hastie, Tibshirani and Taylor, 4 hours: https://www.statlearning.com/
- [Video] p-hacking: What it is and how to avoid it!, StatQuest, 15 minutes: https://www.youtube.com/watch?v=HDCOUXE3HMM
- [Paper] Determining Optimal Trading Rules without Backtesting, David H. Bailey and Marcos López de Prado (the argument for why backtest tuning overfits, from the same authors as PBO), 2 hours: https://arxiv.org/abs/1408.1159
- [Paper] Avoiding Backtesting Overfitting by Covariance-Penalties, Adriano Koshiyama and Nick Firoozye (its review section explains PBO and CSCV and cites the originals), 2 hours: https://arxiv.org/abs/1905.05023
- [Docs] Quantitative Research, Marcos López de Prado's own site (the Publications page lists the PBO, deflated Sharpe and false-strategy papers with their SSRN identifiers), 30 minutes: https://www.quantresearch.org/
- Paid, optional: Marcos López de Prado, Advances in Financial Machine Learning, chapters 11 to 14 (the dangers of backtesting, CPCV, backtest statistics).

**Do this.**
1. Simulate the false strategy theorem: draw N independent zero-mean daily return series for one year, compute the annualised Sharpe of each, and record the maximum. Repeat for N in (1, 10, 100, 1000) over many runs. Plot the expected maximum against log N. This is why the experiment count must be honest.
2. Implement CSCV for PBO: take a matrix of T daily active returns by N configurations, cut T into 16 blocks, enumerate every choice of 8 blocks as in-sample (the rest out of sample), pick the configuration with the best in-sample Sharpe, find its out-of-sample rank among the N, convert the relative rank to a logit, and report PBO as the share of combinations with a logit at or below zero. Known-answer test one: N random strategies give PBO near 0.5. Known-answer test two: add one configuration with a real planted edge and watch PBO fall.
3. Implement the deflated Sharpe ratio: from the N trial Sharpe ratios compute their variance; compute the expected maximum Sharpe under no skill from N and that variance (the formula uses the standard normal quantiles at 1 minus 1 over N and 1 minus 1 over N e, and the Euler-Mascheroni constant); then compute the probabilistic Sharpe ratio of the observed Sharpe against that threshold, adjusting for skewness and kurtosis of the returns and the sample length. Known-answer test: with N equal to 1 the threshold is zero and the result is the plain probabilistic Sharpe ratio.
4. Count trials honestly: cluster the correlation matrix of the N configurations' return series and use the number of clusters as the effective N, as B5 asks. Show how the deflated Sharpe moves when 100 near-identical configurations collapse into 3 clusters.
5. Implement CPCV: split the dates into G groups, choose k groups as test, purge and embargo as in C17 for each split, and assemble the test predictions into many full out-of-sample paths. Count the paths for G equal to 6 and k equal to 2, and explain what extra information they give over one walk-forward path.
6. Read ADR-0003's Gate B section and write a half page defending or attacking the 0.9 and 0.3 thresholds using my simulations.

**I am done when.**
- The known-answer tests for PBO and the deflated Sharpe pass on synthetic data (P2-11).
- I can explain in one minute why a Sharpe of 1 from 100 tried configurations is unimpressive.
- I can say how the trial count is obtained and why clusters, not raw configurations, are counted.

### C19. Validation, part 3: statistics of the active series, rank IC, Newey-West standard errors and bootstrap confidence intervals

**What I will learn.** What the active return is and why gate statistics use it rather than total return (with 50 to 70 percent in ETFs, total-return Sharpe mostly measures the benchmark). The rank information coefficient: the Spearman correlation between scores and forward excess returns across the universe on each date. Why daily statistics on overlapping 5-day labels are autocorrelated, so the ordinary standard error is too small, and how the Newey-West heteroskedasticity and autocorrelation consistent estimator fixes it. What a bootstrap is, why time series need block or stationary bootstraps, and how to read a 90 percent interval that must exclude zero.

**Why the system needs it.** B5 says gate statistics use daily active return against three references: the benchmark, the best rung-0 baseline and the policy portfolio. ADR-0003 measures "active return beats" as an information ratio above zero with a 90 percent stationary-bootstrap interval that excludes zero, "stable across years" as yearly rank IC positive in at least 70 percent of years, and "holdout no more than 50 percent worse" as holdout mean daily rank IC positive with a Newey-West t-statistic of at least 1.65, at least half the walk-forward IC, and positive holdout active return. Task P2-10 implements `validation/metrics.py` with these active-return statistics.

**Resources (free).**
- [Paper] A Simple, Positive Semi-Definite, Heteroskedasticity and Autocorrelation Consistent Covariance Matrix, Whitney Newey and Kenneth West, NBER Technical Working Paper 55 (read the abstract and the estimator's definition), 1.5 hours: https://www.nber.org/papers/t0055
- [Course] Lecture Notes 2: Limit Theorems, OLS, and HAC, and Lecture Notes 3: More HAC and Intro to Spectrum, MIT 14.384 Time Series Analysis, MIT OpenCourseWare, 4 hours: https://ocw.mit.edu/courses/14-384-time-series-analysis-fall-2013/resources/mit14_384f13_lec2/ , https://ocw.mit.edu/courses/14-384-time-series-analysis-fall-2013/resources/mit14_384f13_lec3/
- [Course] Lecture Notes 9: Bootstrap, MIT 14.384 Time Series Analysis, MIT OpenCourseWare, 2 hours: https://ocw.mit.edu/courses/14-384-time-series-analysis-fall-2013/resources/mit14_384f13_lec9/
- [Video] Bootstrapping Main Ideas!!!, StatQuest, 10 minutes, then An Introduction to Statistical Learning chapter 5, Resampling Methods, 2 hours: https://www.youtube.com/watch?v=Xz0x-8-cgaQ , https://www.statlearning.com/
- [Video] 8. Time Series Analysis I, MIT 18.S096, MIT OpenCourseWare, 1.5 hours (stationarity and autocorrelation, the reason ordinary standard errors fail): https://www.youtube.com/watch?v=uBeM1FUk4Ps
- [Docs] `DataFrame.corr` (method `spearman`) and `DataFrame.rank`, pandas documentation, 30 minutes: https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.corr.html , https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.rank.html

**Do this.**
1. On the synthetic panel from C17, compute the daily rank IC: for each date, the Spearman correlation between scores and `fwd_excess` across securities. Report the mean, the naive standard error and the naive t-statistic. Then compute the yearly ICs and the share of positive years (the "stable across years" criterion).
2. Implement the Newey-West variance of a mean: the sample autocovariances up to lag L weighted by the Bartlett kernel (1 minus lag over L plus 1), summed, divided by T. Choose L at least the label horizon minus one (overlapping 5-day labels share four days). Compare the Newey-West t-statistic with the naive one on the IC series. Known answers: on independent data the two agree; on an AR(1) series with positive autocorrelation the Newey-West standard error is larger.
3. Compute the active return series of a toy strategy against a toy benchmark, its information ratio, and a 90 percent confidence interval for the mean active return with a stationary bootstrap: resample blocks whose lengths are random with a chosen mean block length, wrap around the end of the series, repeat a few thousand times, and take the 5th and 95th percentiles. Compare with an ordinary iid bootstrap and explain why the intervals differ on autocorrelated data.
4. Reproduce the Gate B "holdout no more than 50 percent worse" arithmetic on synthetic walk-forward and holdout IC series: positive holdout mean, Newey-West t at least 1.65, at least half the walk-forward IC, positive active return. Write it as one function that returns pass or fail with each component.
5. Write a paragraph on why gate statistics are computed against three references (B5) and what each one protects against: measuring the market, measuring a trivial baseline, measuring sleeve allocation instead of stock selection.

**I am done when.**
- I can reproduce all three Gate B statistics on a synthetic series and name the source of each rule in ADR-0003.
- I can explain why overlapping 5-day labels break independence and how Newey-West repairs the standard error.
- I can explain why a stationary bootstrap is used instead of resampling single days.

### C20. The locked holdout, the read guard, gate calibration with synthetic signals, T-NULL-1 and T-LEAK-3

**What I will learn.** Why a final test set must be sealed before modelling starts, used once, and treated as spent after one read. How the store refuses research reads inside the holdout without a token and logs every read. What gate calibration is: run a signal with no skill and a signal with a small planted skill through the whole harness many times and record how often each gate passes them. This gives the false-pass rate and the true-pass rate (the power) of every gate. What the null test and the truncated-store test prove.

**Why the system needs it.** Task P2-01 seals the holdout: `validation.holdout_start` and `holdout_end` in `config/base.yaml` (both `TBD-P2-01` today), enforced in the store on `label_end_ts`, with T-HOLDOUT-1 passing and a backtest over holdout dates raising an error. B5 says the owner issues one token per Gate B attempt, every read is logged, and "a read burns the holdout": after any read it joins the training data and the next attempt needs forward evidence (a 26-week shadow ledger or a fresh holdout). Task P2-12 is gate calibration (`validation/calibration.py`): a zero-skill signal and a planted signal with rank IC 0.02, 200 runs each, with each gate's false-pass and true-pass rates reported, plus T-LEAK-3 and T-NULL-1. The hook already exists: `Store.read_guard` in `src/ht/store/pit.py`, tested by `test_read_guard_can_refuse` in `tests/unit/test_store.py`; chapter `docs/learn/02-point-in-time-data.md`, section 10, explains it. The placeholders for T-HOLDOUT-1, T-NULL-1 and T-LEAK-3 are in `tests/invariants/test_placeholders.py`.

**Resources (free).**
- [Docs] Random Generator (seeded generators for reproducible synthetic signals), NumPy documentation, 45 minutes: https://numpy.org/doc/stable/reference/random/generator.html
- [Book] Think Stats 2e, chapter 9, Hypothesis testing (test statistics, p-values, power, and the error rates a test has), Allen Downey, 2 hours: https://greenteapress.com/thinkstats2/html/thinkstats2010.html
- [Video] Hypothesis Testing and The Null Hypothesis, Clearly Explained!!!, then p-values: What they are and how to interpret them, StatQuest, 30 minutes: https://www.youtube.com/watch?v=0oc49DyA3hU , https://www.youtube.com/watch?v=vemZtEM63GY
- [Docs] How to monkeypatch/mock modules and environments (to install a read guard and a token in tests), pytest documentation, 30 minutes: https://docs.pytest.org/en/stable/how-to/monkeypatch.html
- [Docs] logging: Logging facility for Python (every holdout read must be logged), Python documentation, 1 hour: https://docs.python.org/3/library/logging.html

**Do this.**
1. Design the holdout read guard as a `ReadGuard` callable for `Store`: it receives the table and `t`; if `t` falls where a label could end inside `[holdout_start, holdout_end]` and no valid token is present, it raises; whether or not it raises, it logs the table, `t`, the caller and the token state. Write T-HOLDOUT-1: a read without the token raises, a read with the token is logged, and the log has exactly one entry after one read.
2. Write the "a read burns it" rule as a checklist the Gate B report must carry: the holdout access log shows exactly one read (P3-13), and any later attempt cites forward evidence dated after that read.
3. Build the zero-skill signal: per date, random scores from a seeded generator. Build the planted signal: scores equal to a small multiple of the rank of the future `fwd_excess` plus noise, tuned until the realised rank IC is 0.02 on average. Verify the realised IC of each over many seeds.
4. Run both signals through the whole harness from C17 to C19 (walk-forward, stitched series, metrics, PBO, deflated Sharpe) 200 times each, with the trial count set honestly, and record for every Gate B criterion how often it passes. Report false-pass rates (the zero-skill signal passing) and true-pass rates (the planted signal passing). Write the paragraph the Phase 2 report (P2-15) needs: what the gates can and cannot detect, with the build plan's own warning that 13 weeks cannot separate skill from luck.
5. Implement T-NULL-1: shuffle labels within each date and check that walk-forward rank IC is within two standard errors of zero (with Newey-West standard errors from C19). Implement T-LEAK-3 with the harness from C13: run the pipeline for a date D on a store truncated at D and on the full store, and compare.

**I am done when.**
- T-HOLDOUT-1 passes in my design: refused without a token, logged with one, one entry per read.
- I have a table of false-pass and true-pass rates per Gate B criterion on synthetic signals.
- T-NULL-1 and T-LEAK-3 pass on the synthetic pipeline, and I can say what each would catch.

### C21. Experiment tracking with MLflow and the experiment registry

**What I will learn.** What an experiment tracker records: parameters, metrics, artifacts and the code version of every run, in a store I can query later. How MLflow does it with a local file backend. Why the system also keeps its own `experiments` table: the registry is the honest count of trials, including failures, that feeds the deflated Sharpe ratio, and it is where Claude's weekly hypotheses land as `proposed` and never ship on their own. What the promotion rule is and why it is a test.

**Why the system needs it.** Task P2-02 builds the experiment registry, MLflow tracking and the `champion.py` promotion rule, done when "every run writes an `experiments` row" and T-PROMO-1 passes. The stack table chooses "MLflow with a local file store: every run, metric and model artifact recorded". Working rule 6: "Log every experiment in the registry, including failures. A trial is any configuration whose out-of-sample result was viewed. The count feeds the deflated Sharpe ratio." The `experiments` table (Data contracts) has hypothesis, origin (owner, agent, claude), status, config_hash, data_range, metrics and verdict. INV-4, "Simple before advanced", is enforced by the promotion rule in `registry/champion.py`: no promotion without an out-of-sample win over the simpler rung and the owner's approval. Every run already has a config hash from `src/ht/core/config.py` and a `run_id` from `src/ht/core/ids.py`.

**Resources (free).**
- [Docs] MLflow Documentation (home; read the concepts overview), MLflow, 45 minutes: https://mlflow.org/docs/latest/
- [Docs] ML Experiment Tracking (runs, experiments, parameters, metrics, artifacts), MLflow, 1.5 hours: https://mlflow.org/docs/latest/ml/tracking/
- [Docs] MLflow Tracking Quickstart, MLflow, 1 hour hands-on: https://mlflow.org/docs/latest/ml/tracking/quickstart/
- [Docs] MLflow Tracking APIs (`start_run`, `log_param`, `log_metric`, `log_artifact`, searching runs), MLflow, 1 hour: https://mlflow.org/docs/latest/ml/tracking/tracking-api/
- [Docs] Backend Stores and Artifact Stores (the local file store the plan chose, and what a backup must include), MLflow, 45 minutes: https://mlflow.org/docs/latest/ml/tracking/backend-stores/ , https://mlflow.org/docs/latest/ml/tracking/artifact-stores/
- [Docs] ML Model Registry (what MLflow's registry does, and how it differs from the plan's `experiments` table and champion rule), MLflow, 45 minutes: https://mlflow.org/docs/latest/ml/model-registry/

**Do this.**
1. Do the MLflow quickstart with a local file store under `data/` (gitignored). Log one run of the C15 backtest: the resolved config hash as a parameter, the C19 metrics as metrics, the report as an artifact. Open the UI and find the run by its config hash.
2. Write the registry design for `registry/experiments.py`: one `experiments` row per run with the Data contracts columns, the MLflow run id as a link, and a `status` that moves from `proposed` to `run` to `viewed`. Decide exactly when a configuration becomes a trial (when its out-of-sample result is viewed, per working rule 6) and implement the counter the deflated Sharpe ratio (C18) reads.
3. Write T-PROMO-1 as a test: a `promote(challenger, champion)` call fails without an out-of-sample paired win over the simpler rung and fails without a recorded owner approval; with both it writes a promotion record with evidence and keeps the old champion's ledger (E3).
4. Record a failed experiment on purpose (a strategy that lost) and check it stays in the registry with its verdict. Explain why deleting it would corrupt the deflated Sharpe ratio.
5. Add the MLflow directory and the registry table to the backup list of E6 and to the secrets rule: nothing in a run's parameters may be a key (Configuration and secrets: "Secrets are never written to logs, prompts, MLflow, backups"). Write a test that fails if a parameter name matches an environment-variable name from the plan's table.

**I am done when.**
- Every backtest I run writes an MLflow run and an `experiments` row, and I can list the trial count the deflated Sharpe uses.
- T-PROMO-1 passes in my design and I can state INV-4 from memory.
- I can explain the difference between MLflow's model registry and the plan's champion rule.

### C22. The data-engineering mindset: monitoring, alerting, data integrity and postmortems

**What I will learn.** How a site reliability engineer thinks about a system that runs unattended: measure the four golden signals, alert on symptoms that need a human, keep alerts rare and actionable, back up what cannot be regenerated and test the restore, and write blameless postmortems so the same failure does not repeat. Why a data pipeline is a production system with the same needs, and why the collectors must be deployed early.

**Why the system needs it.** Module specs E6 deploys the data collectors to the always-on host in Phase 1 (task P1-16) "because vendor verdicts, asset snapshots and article versions are lost for any day not captured", with "five unattended days with no gap" as the proof. E4 lists what the monitor shows: data freshness per feed, missing features, drift, order errors, reconciliation status, quote age, LLM spend. E5 and `src/ht/ops/alerts.py` send alerts; `src/ht/ops/deadman.py` pings an external check so a dead server is noticed (chapter `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 18 to 20). E6 asks for encrypted nightly backups of `data/pit`, ledgers, models, MLflow, the LLM cache and the kill state, and P4-12 requires that "a restore on a clean machine can replay the last day". The dry-run drills of P4-14 (stream killed, server stopped at 09:34, screener outage, kill switch, restore) are postmortem material.

**Resources (free).**
- [Book] Monitoring Distributed Systems, Google SRE book, 1.5 hours: https://sre.google/sre-book/monitoring-distributed-systems/
- [Book] Practical Alerting from Time-Series Data, Google SRE book, 1 hour: https://sre.google/sre-book/practical-alerting/
- [Book] Service Level Objectives, Google SRE book, 1 hour: https://sre.google/sre-book/service-level-objectives/
- [Book] Data Integrity: What You Read Is What You Wrote (backups versus archives, the restore test, defence in depth), Google SRE book, 2 hours: https://sre.google/sre-book/data-integrity/
- [Book] Postmortem Culture: Learning from Failure, Google SRE book, 1 hour: https://sre.google/sre-book/postmortem-culture/
- [Book] Table of contents of the SRE book (to pick further chapters when Part F on operations arrives), Google SRE book, 10 minutes: https://sre.google/sre-book/table-of-contents/

**Do this.**
1. For the five collectors of P1-16 (news stream, daily asset snapshot, daily vendor verdicts, quote sampler, data-quality report) write the four golden signals each one exposes, and a freshness SLO in one sentence: for example, the last live article `received_at` is under ten minutes old during market hours, and the asset snapshot for today exists by 09:00 New York.
2. Classify every alert in E5 as "page now" or "daily summary" using the monitoring chapter's rule that a page must be urgent, actionable and about a symptom. Write the result as the alert policy section of `docs/runbook.md` in draft.
3. Design the backup for `data/pit` and the MLflow store: what is copied, how it is encrypted, where it goes (separate storage, never `.env` or key files), and the monthly restore drill that replays the last day on a clean machine (P4-12). Read the data integrity chapter's distinction between a backup and an archive and say which this is.
4. Read `src/ht/ops/deadman.py` and the chapter's section on it. Explain in one paragraph why a server cannot report its own death and what a second channel adds.
5. Write a blameless postmortem template for `docs/reviews/` with the fields the postmortem chapter recommends (impact, timeline, root cause, what went well, what went badly, action items with owners). Fill it in for an imagined P4-14 drill: the server stopped at 09:34 and `trade` never ran. Include what the system should have done (a job that misses its window does not run late, E2) and what the owner should have seen on his phone.

**I am done when.**
- I have a one-page monitor spec with a freshness SLO and an alert class for every collector.
- I have a backup and restore plan that names what is copied, how it is encrypted and how the restore is tested.
- I can explain the dead-man check and write a postmortem for a missed trade window without notes.

---

## Part C checkpoint

I must be able to answer these without notes. The step that teaches each is in brackets.

1. Why can `symbol` never be a key, what is `security_id` derived from, and where must "re-runs add no rows" be enforced? (C1)
2. Write the as-of rule as a window query with `row_number`, then with `QUALIFY`, and name the three tie-breakers in order. (C3)
3. What is the UTC time of 09:35 New York in July and in January, and what does a half-day do to the order window? (C4)
4. Name the five leaks and the control for each, and say why the rule is `known_at < t` and not `<= t`. (C5)
5. After a ten-minute stream outage, what does the client fetch, how does it de-duplicate, and which timestamp becomes `known_at` for a live article? What does the REST client do on a 429? (C6, C7)
6. In EDGAR, why is acceptance time the point-in-time moment rather than the filing date or the period end, and how does a restatement become a new version? What is `known_at` for a FRED vintage row? (C9, C10)
7. Why is the broker's asset list not a history, what three source families rebuild listing history, and what return does a non-acquisition delisting take in a backtest? (C11)
8. Which fees hit a buy and which a sell, and why does one cent on a $1 order matter? (C14)
9. State the fill rule, the settlement rule and the two acceptance checks of the backtest engine, and say what may differ between backtest, paper and live and what may not. (C15, C16)
10. Explain purging, embargo and the stitched out-of-sample series, with the values from `config/base.yaml`. (C17)
11. What does PBO measure, what does the deflated Sharpe ratio correct for, how is the trial count obtained, and why do overlapping 5-day labels need Newey-West standard errors? (C18, C19, C21)
12. What does "a read burns the holdout" mean, what do the false-pass and true-pass rates of a gate tell me, and why can a server not report its own death? (C20, C22)

## Part C time budget

| Step | Topic | Hours |
| --- | --- | --- |
| C1 | Data modelling: keys, versions, append-only, idempotency | 8 |
| C2 | Apache Arrow and Parquet | 6 |
| C3 | DuckDB in depth | 10 |
| C4 | Time zones and market calendars | 6 |
| C5 | Point-in-time truth | 8 |
| C6 | REST ingestion: pagination, rate limits, backoff, idempotency | 9 |
| C7 | Streams: websockets, asyncio, gap recovery | 9 |
| C8 | Alpaca market data as a source | 8 |
| C9 | SEC EDGAR | 10 |
| C10 | FRED and ALFRED vintages | 5 |
| C11 | Listing history and delistings | 8 |
| C12 | Data-quality suite | 8 |
| C13 | Look-ahead harness and property tests | 8 |
| C14 | Cost model | 7 |
| C15 | Backtest engine | 14 |
| C16 | One code path and SimBroker | 8 |
| C17 | Walk-forward, purging, embargo, stitched series | 10 |
| C18 | PBO, deflated Sharpe, false strategy theorem, CPCV | 14 |
| C19 | Rank IC, Newey-West, bootstrap intervals | 10 |
| C20 | Holdout, read guard, gate calibration | 9 |
| C21 | MLflow and the experiment registry | 6 |
| C22 | Monitoring, alerting, data integrity, postmortems | 7 |
| | **Total** | **188** |

At 10 to 15 hours a week this part takes 13 to 19 weeks. The Phase 1 steps (C1 to C13) are about seven to ten weeks and should finish before the Gate A report (P1-18) is written; the Phase 2 steps (C14 to C22) run alongside tasks P2-01 to P2-12.
