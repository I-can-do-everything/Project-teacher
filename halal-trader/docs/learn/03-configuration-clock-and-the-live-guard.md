# 03. Configuration, clock and the live guard

What you will learn:

- How every behaviour comes from versioned YAML files merged in one fixed order, and why an unknown key stops the run
- What a `TBD-<who>` value is, and how a job that needs one fails before doing any work
- Why every run prints a 64-character config hash, and what that hash later unlocks and refuses
- The difference between `mode` (which account) and `profile` (how big the portfolio is), and why the $10 micro profile is proven on paper first (INV-5)
- Where secrets live, where they never live, and how the logger scrubs them
- Why order ids, run ids and security ids are computed rather than generated, and how that stops a retry from doubling an order
- How the injectable clock and the XNYS calendar decide "what time is it" and "when does a filing become usable"
- What the live-mode guard checks before `mode: live` may start, how the owner's SSH signature is verified without `ssh-keygen`, and what `ht doctor` checks today

Before this, read: [chapter 01](01-the-big-picture.md) (the eight invariants, the roles of the packages, and the Phase 0 state this chapter describes).

---

Everything here lives in `src/ht/core/`, `src/ht/cli.py` and `src/ht/ops/`. Task P0-05 built config, clock, calendar, logging, ids and the guard; P0-11 built alerts, the dead-man check and `ht doctor`; the service checks that `ht doctor` gained with the broker client are taught in [chapter 06](06-the-broker-and-the-service-checks.md). It is the plumbing every later package stands on: the store from [chapter 02](02-point-in-time-data.md) already uses the clock's `ensure_utc`, and the future `execution/` package will use the order ids and the calendar.

## 1. Configuration as layered YAML (CON-031)

**The idea.** A trading system has hundreds of numbers that shape what it does: caps, windows, thresholds, model ids. In code, a change is a code change and nobody can see at a glance what the system was told. In files committed to git, every value has a history, a reviewer and a date. Several files let different kinds of values be owned separately; a fixed layering order says which file wins when two name the same key.

**Why it matters here.** The build plan says the owner changes behaviour "through config and an ADR, never to make a gate pass". That only works if config is the single source of behaviour. It also makes INV-5 possible: paper and live can run identical code only if the sole difference between them is one small file.

**How this project does it.** The files in `config/`:

| File | Holds | Mounted at |
|---|---|---|
| `config/base.yaml` | Defaults for everything: benchmark, Shariah thresholds, universe filters, portfolio bands, execution, training, validation, LLM | top level |
| `config/paper.yaml`, `config/live.yaml` | One line each: `mode: paper` or `mode: live` | top level |
| `config/risk.yaml` | Hard limits: caps, loss blocks, drawdown rules, the kill-switch trigger | `risk` |
| `config/costs.yaml` | Backtest cost model (all still TBD) | `costs` |
| `config/universe.yaml` | ETF allow-list and prohibited-business list | `lists` |
| `config/profiles/standard.yaml`, `config/profiles/micro.yaml` | Portfolio size profile; micro overrides portfolio and risk values | top level |

`src/ht/core/config.py`, function `load_settings`:

```python
    cfg = config_dir or default_config_dir()
    merged = _read_yaml(cfg / "base.yaml")

    chosen_mode = mode or Mode(merged.get("mode", "paper"))
    merged = deep_merge(merged, _read_yaml(cfg / f"{chosen_mode.value}.yaml"))

    merged["risk"] = _read_yaml(cfg / "risk.yaml")
    merged["costs"] = _read_yaml(cfg / "costs.yaml")
    merged["lists"] = _read_yaml(cfg / "universe.yaml")

    chosen_profile = profile or Profile(merged.get("profile", "standard"))
    merged = deep_merge(merged, _read_yaml(cfg / "profiles" / f"{chosen_profile.value}.yaml"))
```

Read top to bottom, this is the layering order:

1. `base.yaml` is read first.
2. The mode comes from the argument, else from `base.yaml` (`mode: paper` today). `paper.yaml` or `live.yaml` is merged over the base.
3. `risk.yaml`, `costs.yaml` and `universe.yaml` are mounted under `risk`, `costs` and `lists`. Note the plain assignment: these are not merged, they replace whatever was under those keys. A mode overlay therefore cannot change a risk limit.
4. The profile comes from the argument, else from the merged config (`profile: standard`). `profiles/<profile>.yaml` is merged last, so a profile can override risk values. That is what `micro.yaml` does with `risk.max_single_stock: 0.15`.

`ht --mode live --profile micro doctor` passes both arguments; `load_settings()` with none gives paper and standard.

**What goes wrong without it.** Without a fixed order, two people reading the same files would disagree on what the system does. `test_live_overlay_only_changes_mode` in `tests/unit/test_config.py` pins the most important consequence: the resolved paper config with `mode` flipped to `live` equals the resolved live config exactly. Add a second line to `live.yaml` and INV-5 has a witness.

## 2. Deep merge (CON-032)

**The idea.** Overlaying one nested dictionary on another can mean two things. "Shallow" replaces a whole top-level key, so a profile setting `portfolio.satellite_max_names` would wipe out every other portfolio value. "Deep" descends into nested mappings and replaces only the leaves that are named. Lists and scalars are leaves.

**How this project does it.** `src/ht/core/config.py`, function `deep_merge`:

```python
def deep_merge(base: Mapping[str, Any], overlay: Mapping[str, Any]) -> dict[str, Any]:
    """Return ``base`` with ``overlay`` applied; nested mappings merge, everything else replaces."""
    out: dict[str, Any] = dict(base)
    for k, v in overlay.items():
        if isinstance(v, Mapping) and isinstance(out.get(k), Mapping):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out
```

When both sides hold a mapping at `k`, recurse; otherwise the overlay wins. `test_deep_merge_replaces_scalars_and_merges_maps` shows both rules: `{"a": {"x": 1, "y": 2}, "b": [1]}` overlaid with `{"a": {"y": 3}, "b": [2]}` gives `{"a": {"x": 1, "y": 3}, "b": [2]}`. The list was replaced, not appended.

**What goes wrong without it.** `micro.yaml` names three portfolio keys and six risk keys; the other 30 or so must survive. A shallow merge would drop `portfolio.sleeves`, and the validator would then reject the config as incomplete. That is the good outcome; the bad one is a merge that keeps the sleeves but loses a cap, unnoticed until the cap is needed.

## 3. Validation with pydantic and the domain checks (CON-033)

**The idea.** A YAML file is text. Validation turns it into typed Python objects and refuses anything that does not fit: a string where a number belongs, a probability above 1, a key nobody declared. The library is pydantic: declare a class with typed fields and it checks a dictionary against them.

**Why it matters here.** The build plan: "Config is validated by pydantic at start-up. An unknown or missing key stops the run." A typo like `max_singel_stock` must not quietly leave the real cap at its default.

**How this project does it.** Every config class inherits one base. `src/ht/core/config.py`, class `_Model`:

```python
class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
```

`extra="forbid"` is the unknown-key rule. `frozen=True` means a loaded `Settings` cannot be changed in place, so no job can nudge a cap after start-up. Missing keys fail because fields without a default are required.

On top of types come domain checks, which encode what a value means. `src/ht/core/config.py`, class `RiskConfig`:

```python
    @model_validator(mode="after")
    def _ordering(self) -> RiskConfig:
        if self.max_gross_exposure > 1.0:
            raise ValueError("gross exposure above 100% would be leverage (INV-7)")
        if self.drawdown_core_only > self.drawdown_halve_satellite:
            raise ValueError("drawdown_core_only must be deeper than drawdown_halve_satellite")
        return self
```

The first check is INV-7 (long-only, no leverage) written into the loader: a config allowing 150% exposure cannot load. The second says the "core only" drawdown must be deeper than the "halve the satellite" drawdown, or the milder action could never fire. `PortfolioConfig._bands` checks every band is `0 <= low <= high <= 1` and that the sleeve bands can reach the `etf_core` band. `Settings._sleeves_match_etfs` checks every ETF in `universe.yaml` names a sleeve that exists.

**What goes wrong without it.** `test_unknown_key_is_rejected` appends `mystery_knob: 1` to a copy of `base.yaml` and expects a `ConfigError` naming it; `test_leverage_is_rejected` edits `max_gross_exposure` to `1.5` and expects a refusal. Without them the first is ignored and the second is a margin account waiting to happen.

## 4. TBD markers and Settings.require (CON-034)

**The idea.** Some values are not known yet: a person must decide them or a later task must measure them. A guess would hide that; leaving the key out would block everything else. The middle path is a marker that loads but refuses to be used: `TBD-<who>`, where `<who>` names the owner or the task that sets it.

**Why it matters here.** Phase 0 has five such values today (`ht doctor` lists them): the holdout dates are `TBD-P2-01`, two cost-model values are `TBD-P2-03`, and `costs.regulatory_fees` is `TBD-P0-06` because the broker's fee rates are in its fee schedule, not on its documentation pages (`docs/API_NOTES.md`). There were 13 at commit e5e30e9; commit 85d1828 filled eight of them, the two `clean_from` dates (D-14) and the six ETF `standard` fields, from the official pages. A backtest that silently ran with no holdout would be worthless, so the gap must become loud exactly when a job reaches for it.

**How this project does it.** The marker is a typed string pattern, `TBD = Annotated[str, StringConstraints(pattern=r"^TBD-[A-Za-z0-9-]+$")]`, and fields that may be pending are unions such as `holdout_start: date | TBD`. Then `src/ht/core/config.py`, class `Settings`:

```python
    def require(self, *paths: str) -> None:
        """Refuse to continue if any of the dotted ``paths`` is still TBD."""
        pending = self.unresolved()
        missing = {p: pending[p] for p in paths if p in pending}
        if missing:
            detail = ", ".join(f"{p} is {who}" for p, who in sorted(missing.items()))
            raise ConfigNotSet(f"configuration not set: {detail}")
```

`unresolved()` walks the resolved dictionary and returns dotted paths like `validation.holdout_start` with their marker. `require(...)` raises `ConfigNotSet` naming the path and who owns the gap. The contract for every future job: call `require` for the values you need at the top, before any work. `test_tbd_values_are_listed_and_refused` in `tests/unit/test_config.py` proves both halves, and since 85d1828 also asserts that `llm.models.extract.clean_from` is no longer pending and reads `2026-10-01`.

**What goes wrong without it.** A `None` or `0` default for a holdout date would let the validation code run and produce a number that looks like evidence.

## 5. The resolved config hash (CON-035)

**The idea.** After layering, the full configuration is one dictionary. Serialise it canonically (sorted keys, no whitespace) and take its SHA-256. Any change to any value in any of the seven files changes the 64-character hash. It is a fingerprint of "what the system was told".

**Why it matters here.** The build plan: "Every run logs the hash of its full resolved config." Every backtest will be logged as an experiment with its hash, every `run_id` is derived from it (section 10), and the live guard refuses to start if the hash the owner signed is not the hash that is running (section 15).

**How this project does it.** `src/ht/core/config.py`, class `Settings`:

```python
    def config_hash(self) -> str:
        """SHA-256 of the canonical JSON of the resolved config. Logged on every run."""
        canonical = json.dumps(self.resolved(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()
```

`resolved()` is `model_dump(mode="json")`, so dates become ISO strings and enums their values. On this checkout (0a03bda) `ht doctor` prints `d10e81aa...` for paper and standard. The hash began `1020c628` at e5e30e9 and `eda9ecd2` at a8cc94b: the first change is commit 85d1828 setting the `clean_from` dates and the ETF index names, the second is commit 2b8c907 turning `owner_approved` to `true` in `config/universe.yaml`. One changed value, a different hash: that is the fingerprint doing its job. `--mode live` prints a different hash because `mode` is in the dictionary. That is deliberate: the owner signs the live hash, not the paper one. `test_config_hash_is_stable` checks two loads give the same 64 characters.

**What goes wrong without it.** Two backtests with different caps would be indistinguishable in the experiment log, and an approval for one config could start a process running another.

## 6. Mode versus profile (CON-036)

**The idea.** Two questions get confused easily. "Which account am I talking to?" is `mode`: paper (fake money at the broker) or live (real money). "How big is the portfolio?" is `profile`: standard (about $10,000 in backtests) or micro (about $10). They are independent axes; the useful combinations are paper standard, paper micro and live micro.

**Why it matters here.** INV-5: "Paper and live run identical code. Switching is `mode` plus new API keys. The portfolio `profile` (standard or micro) is a separate setting, so the micro profile is proven on paper first." If the $10 rules were tied to `mode: live`, their first run would be with real money.

The micro profile exists because the standard caps cannot work at $10: 8% is $0.80, below the broker's $1 minimum order (measured on the paper account on 2026-12-02: an order worth less than $1 is refused, `docs/API_NOTES.md`, finding 11; [chapter 06](06-the-broker-and-the-service-checks.md), section 18). So `config/profiles/micro.yaml` raises `max_single_stock` to 0.15, lowers `satellite_max_names` to 3, forbids new listings, and adds `min_order_usd`, `close_positions_below_usd`, `live_max_equity_usd: 15` and `live_max_order_notional_usd: 5`.

**How this project does it.** `Mode` and `Profile` are two separate `StrEnum`s in `src/ht/core/types.py`; the `Profile` docstring reads "Independent of ``Mode`` so micro is proven on paper first." The loader applies the mode overlay in step 2 and the profile in step 4 of section 1, and neither file names the other's key. `test_micro_profile_overrides_risk_and_portfolio` ends with `assert s.mode is Mode.PAPER  # profile never changes mode (INV-5)`.

**What goes wrong without it.** Imagine `live.yaml` carrying the micro caps: paper would trade with standard caps, and the first live day would be the first day the micro caps ever met real quotes. Instead Phase 4 runs a micro shadow ledger on paper (P4-07), Gate C reports at least four weeks of it, and only then does P5-05 set `mode: live` with `profile: micro`.

## 7. Secrets only in the environment (CON-037)

**The idea.** A secret (API key, bot token, webhook URL) must never be in a file git tracks, because git never forgets. Secrets come from environment variables; a gitignored `.env` holds them on one machine; a committed `.env.example` lists the names with empty values so a new machine knows what to fill in.

**Why it matters here.** The build plan's table says where each variable may exist. Paper and data keys may be on the Mac and the server. `ALPACA_LIVE_KEY_ID` and `ALPACA_LIVE_SECRET` may exist only on the server, in a file readable by the `ht-live` user alone, installed by the owner. The code that builds the system must never see a live key.

**How this project does it.** `.env.example` at the repository root starts with "Names only. Copy to .env and fill in. .env is gitignored." and lists nine names, from `ALPACA_PAPER_KEY_ID` to `DEADMAN_URL`. `src/ht/cli.py` keeps the same nine as `ENV_VARS` so `ht doctor` can report which are set. No `Settings` field is a key, so the resolved config and its hash never contain one. ADR-0001 adds a pre-commit hook that refuses to stage `.env` or key files, and `docs/runbook.md` says live keys go in the `ht-live` key file "which only the owner edits".

**What goes wrong without it.** A key committed once is in every clone forever and must be revoked. A live key on a development machine means a bug in paper code could reach the real account; section 17 is the code that refuses that situation.

## 8. Log redaction (CON-038)

**The idea.** Even with secrets in the environment, a careless `log.info("key=%s", key)` prints one. A redacting formatter knows the secret values and replaces each occurrence in every log line with `[redacted]` before it is written.

**Why it matters here.** The build plan: "Secrets are never written to logs, prompts, MLflow, backups or the LLM call log." Logs are where a value most likely slips, because every module writes them.

**How this project does it.** `src/ht/core/logging.py` builds the secret list from the environment by name shape:

```python
SECRET_SUFFIXES = ("_KEY", "_SECRET", "_TOKEN", "_KEY_ID", "_PASSWORD", "_URL")
_MIN_SECRET_LENGTH = 6  # shorter values would redact innocent substrings
```

`secret_values(env)` returns the value of every variable ending in one of those suffixes, longest first, skipping values under six characters so a string like `ab` is not scrubbed out of `table`. The suffixes cover every name in `.env.example` except `ALERT_CHAT_ID` (an address, not a credential) and `SEC_USER_AGENT`. `_URL` is there because a Slack webhook URL and the dead-man URL are themselves the secret.

`RedactingJsonFormatter.format` builds one JSON object per line (`ts`, `level`, `logger`, `msg`, plus any `fields` passed through `log_fields(...)`), dumps it, then runs `redact` over the whole line, so a secret hidden inside a nested value is still caught. `configure_logging()` installs it on the root logger; `ht` calls it first thing in `main`.

**What goes wrong without it.** `test_formatter_redacts_secrets_in_message_and_fields` logs `key=%s` with a fake Anthropic key and checks the output reads `key=[redacted]` while `symbol: AAPL` survives. The alert transports (section 18) add their own redaction for error text, because a failed HTTP call echoes the URL that holds the token.

## 9. Deterministic order ids (CON-039)

**The idea.** A deterministic id is computed from the facts of the thing it names, so the same facts always give the same id. A random id (UUID4) differs every time you ask. For orders, that difference decides whether a retry is safe.

**Why it matters here.** Picture the planned trade job: it submits a buy, the network drops before the broker answers, and the job retries. With a random id the broker sees two orders and fills both. With a deterministic id the broker sees the same `client_order_id` twice, rejects the duplicate, and the job fetches the order by id and adopts the broker's state. The build plan's C5: "so a retry can never double an order", tested later as T-IDEM-1 (P2-08).

**How this project does it.** `src/ht/core/ids.py`, function `order_client_id`:

```python
    """``ht-{mode}-{account}-{session_date}-{security_id}-{side}-a{attempt}`` (C5)."""
    if attempt < 1:
        raise ValueError("attempt starts at 1")
    return (
        f"ht-{mode.value}-{_safe(account, 'account')}-{session_date.isoformat()}"
        f"-{_safe(security_id, 'security_id')}-{side.value}-a{attempt}"
    )
```

Every part that could differ between two legitimate orders is in the id: mode, account, session date, security, side, attempt. The result is readable, `ht-paper-acct1-2026-03-02-sec-abc123-buy-a1`, pinned exactly by `test_order_id_has_the_documented_shape`. `_safe` refuses parts with spaces or capitals, so the id is safe as a file name and a broker field. `attempt` is for a deliberate second try after a cancelled first; a plain retry of the same attempt reuses the id.

**What goes wrong without it.** Two $5 orders where one was intended, in a $10 account. `test_order_id_changes_with_every_field` proves that changing any one input changes the id, so two different orders never collide either. The planned intents module in `execution/` that will use this arrives with P2-08.

## 10. Run ids and content hashes (CON-040)

**The idea.** The same principle one level up. A run is one job on one session day under one config, and `run_id(job, session_date, config_hash)` in `src/ht/core/ids.py` derives its id from those three facts: `run-decide-2026-03-02-` plus ten hex characters of a SHA-256 over them. Two runs of `decide` on the same day with the same config share an id, so a rerun lands on the same records instead of beside them.

**Why it matters here.** The build plan: "Each run has a `run_id` that ties together its config hash, features, predictions, targets, intents, orders and fills." Including the config hash means a rerun with changed caps is a different run, which is right: it would produce different orders. `test_run_id_is_deterministic_and_config_sensitive` checks both properties.

`content_hash(*parts)` in the same file hashes text parts with a `\x00` separator, so `("ab", "c")` and `("a", "bc")` differ. It is the planned cache key for Claude calls (prompt version, model id, input hash), so that `ht replay` can read the cache and never make a new call.

**What goes wrong without it.** A rerun with a fresh random run id would write a second set of intents for the same day, and the build plan's rule that "a second `decide` after submission has begun is refused" would have nothing to key on.

## 11. security_id from the CIK (CON-041)

**The idea.** Tickers are not identities. Companies rename them, exchanges reuse them, and a merged company trades under a new symbol. The SEC gives every filer a permanent Central Index Key (CIK). An internal id derived from the CIK survives every ticker change.

**Why it matters here.** [Chapter 02](02-point-in-time-data.md) explains the dated symbol map: every store table joins on `security_id` and the ticker is looked up as of a date. The id must be stable across runs and machines, so it cannot be an autoincrement from a database.

**How this project does it.** `src/ht/core/ids.py`, function `security_id`:

```python
    key = f"cik:{cik:010d}" if cik is not None else f"name:{name.strip().lower()}|{listed_from}"
    return "sec-" + uuid.uuid5(_NAMESPACE, key).hex[:16]
```

With a CIK the key is the ten-digit zero-padded CIK, so Apple (CIK 320193) gets one id whether its name is written `Apple Inc.` or `APPLE INC`. Without one (some ETFs, foreign issuers) the fallback is the lower-cased legal name plus first listing date. `uuid5` is a name-based UUID, a hash of a fixed namespace and the key, so it is deterministic. `test_security_id_prefers_cik_and_is_stable` covers both branches.

**What goes wrong without it.** A reused ticker merges two companies' histories; a rename splits one company in two. Both are leakage or lost history that no later model could detect.

## 12. The injectable clock (CON-042)

**The idea.** Code that calls `datetime.now()` can only run "now". If every component instead asks a `Clock` object it was handed, a replay can hand it a clock stopped at 09:35 on a past day and the code behaves as it did then. "Injectable" means passed in, not reached for.

**Why it matters here.** The build plan's A1: "One injectable clock for the whole system, so any past day can be replayed. Done when: a replay with a frozen clock produces identical outputs twice." Replay is how a bad decision day is investigated (`ht replay <date>`, P4-13) and how T-REPLAY-1 reproduces last week from logs and the LLM cache. Clock discipline also fixes time zones: "Store everything in UTC; convert to New York time only for market-hours logic."

**How this project does it.** `src/ht/core/clock.py`:

```python
def ensure_utc(ts: datetime) -> datetime:
    """Return ``ts`` as a timezone-aware UTC datetime. Naive timestamps are refused."""
    if ts.tzinfo is None or ts.utcoffset() is None:
        raise ValueError("timestamps must be timezone-aware; naive datetime given")
    return ts.astimezone(UTC)
```

`Clock` is a protocol: anything with `now()` returning an aware UTC datetime qualifies. `SystemClock` returns `datetime.now(tz=UTC)` for live runs. `FrozenClock(at)` returns the same moment until `set` or `advance` is called; it is the replay clock. `SteppingClock(start, step)` moves forward by a fixed step on each read, for tests that need ordered, distinct timestamps. The broker clock check in `src/ht/ops/reach.py` is a small example of why the clock is injected: it takes a `Clock`, so `ht doctor` hands it a `SystemClock` and a test hands it a `SteppingClock` to imitate a slow network ([chapter 06](06-the-broker-and-the-service-checks.md), section 14). All three pass through `ensure_utc`, so a naive datetime is refused at the door rather than misread as local time later. The store in chapter 02 uses the same function for `known_at`.

**What goes wrong without it.** A module reading the wall clock would make a replayed day produce different outputs at 10:00 and 15:00, and no test could pin it. `test_frozen_clock_returns_same_moment_twice` checks 13:30 New York becomes 18:30 UTC and stays there. What is proven today is the clock itself: `docs/PROGRESS.md` says the whole-pipeline "identical twice" criterion needs a pipeline, which is P4-13.

## 13. The XNYS calendar and half-days (CON-043)

**The idea.** The New York Stock Exchange (code XNYS) does not open every weekday. It closes on about nine holidays a year and closes early, at 13:00 New York time, on a few half-days such as the day after Thanksgiving. A "session" is one trading day with an open and a close. Code assuming 09:30 to 16:00 Monday to Friday would place orders into a closed market or run a job after a half-day close.

**Why it matters here.** The planned order window is "no orders in the first 5 minutes after the open or the last 10 minutes before the close", enforced "from the calendar, so half-days work" (T-HALFDAY-1, P2-08). Daily jobs run only on session days (P4-06). Nothing trades yet, but every one of those rules will call this module.

**How this project does it.** `src/ht/core/calendar.py` wraps the `exchange_calendars` library in a `TradingCalendar` with a fixed range (2014 through five years from today by default). `is_session`, `next_session`, `previous_session`, `sessions_between`, `session_open` and `session_close` answer in UTC. Half-days need no special case: `session_close` already returns 13:00 New York in UTC, and `is_early_close` just compares to 16:00. `session_date_for(ts)` is the one place New York local time is used, to find which date a UTC instant belongs to; `minutes_after_open` and `minutes_before_close` build on it and return `None` outside hours, which is how the order window will say "not now".

Two refusals are deliberate. `src/ht/core/calendar.py`, class `TradingCalendar`:

```python
    The range defaults to 2014 through five years from today. Dates outside the
    range raise, which is deliberate: silently answering about a date the
    calendar does not cover is how half-day bugs hide.
```

And `session_open` on a non-session day raises `not an XNYS session` rather than inventing a time.

**What goes wrong without it.** `test_half_day_closes_at_one` checks Black Friday 2024 closes at 13:00 while the Wednesday before closes at 16:00; `test_holidays_and_weekends_are_not_sessions` checks 4 July and Martin Luther King Day. The build plan also asks for a cross-check against the broker's own calendar. It was built with the broker client (P0-09, commit e78276a) and lives outside this module: `calendar_mismatches` in `src/ht/broker/checks.py` compares the two, and `ht doctor` runs it for the next 14 days. [Chapter 06](06-the-broker-and-the-service-checks.md), section 13, teaches it.

## 14. next_open_after as the rule for when a fact is usable (CON-044)

**The idea.** Many facts arrive outside market hours or carry only a date. A filing accepted at 18:00 cannot be traded on until the next morning; a macro series with a vintage date has no time of day at all. The safe rule: a fact becomes usable at the first session open strictly after the moment it arrived.

**Why it matters here.** This is the point-in-time principle (INV-2, [chapter 02](02-point-in-time-data.md)) applied to time of day. The build plan's data contracts say the `filings` table's `usable_from` "is the next XNYS open after" the acceptance time, and macro rows are usable from the "next XNYS open after the vintage date, never the observation date". One session wrong and a model learns from a filing hours before the market could react to it.

**How this project does it.** `src/ht/core/calendar.py`, method `next_open_after`:

```python
        ts = ensure_utc(ts)
        day = ts.astimezone(NEW_YORK).date()
        candidate = day if self.is_session(day) else self.next_session(day)
        while self.session_open(candidate) <= ts:
            candidate = self.next_session(candidate)
        return self.session_open(candidate)
```

Start from the New York date of the instant. If that day is a session and its open is still ahead, that open is the answer (a filing accepted at 02:00 Friday is usable at 09:30 Friday). If the open has passed, or the day is a holiday, step forward session by session. The comparison is `<=`, so a fact arriving at exactly 09:30:00 waits for the next session; `test_next_open_after_handles_evening_and_early_morning` pins that edge with the Thursday-evening and Friday-midday cases.

**What goes wrong without it.** Using the acceptance date would mark a Friday 18:00 filing usable on Friday, a full session early. Using calendar days instead of sessions would mark a Friday-night filing usable on Saturday, which no price series can honour. The ingest tasks that call this arrive in Phase 1.

## 15. The live-mode guard and LIVE_APPROVED (CON-045)

**The idea.** Starting a process that can trade real money should need more than editing one line of YAML. The guard is a start-up check that demands a signed approval from the owner, made on a machine the server never touches, and refuses unless that approval matches exactly what is about to run.

**Why it matters here.** The people and tools that build and deploy the system must never hold live keys. The build plan's "Live-mode guard (T-LIVE-1)" rules and ADR-0002 make the owner the only person who can bring a live process up, and tie the approval to one commit and one config. The honest limit, stated in the plan and in `guard.py`: on a single small server this reduces risk, it does not make misuse impossible. The binding controls are that only the owner holds the live keys and only about $10 is in the account.

**How this project does it.** The approval is JSON with exactly four fields (ADR-0002, decision 1). `src/ht/core/guard.py`, class `LiveApproval`:

```python
    commit: str = Field(min_length=7, max_length=40, pattern=r"^[0-9a-f]+$")
    config_hash: str = Field(min_length=64, max_length=64, pattern=r"^[0-9a-f]+$")
    account_number: str = Field(min_length=1)
    live_max_equity_usd: float = Field(gt=0)
```

`commit` is a prefix of the git commit (7 to 40 hex characters). `config_hash` is the hash from section 5, as `ht --mode live doctor` prints it. `account_number` and `live_max_equity_usd` are the broker account and the equity ceiling the owner approved. The class uses `extra="forbid"`, so unknown fields are rejected.

The check itself, `src/ht/core/guard.py`, function `assert_may_start`:

```python
    approval = _read_approval(inputs)
    _verify_signature(inputs)

    if not inputs.repo_head.startswith(approval.commit):
        raise LiveStartRefused(
            f"LIVE_APPROVED names commit {approval.commit} but the running commit is "
            f"{inputs.repo_head[:12]}"
        )
    actual_hash = settings.config_hash()
    if approval.config_hash != actual_hash:
        raise LiveStartRefused("LIVE_APPROVED names a different resolved config hash")

    missing = [g for g in REQUIRED_SIGNOFFS if not (inputs.gates_dir / f"{g}.signoff").is_file()]
    if missing:
        raise LiveStartRefused(f"missing gate sign-offs: {', '.join(missing)}")
    return approval
```

Four refusals in order: the file is missing or malformed; the signature does not verify (section 16); the commit or config hash differs from what is running; one of `A.signoff`, `B.signoff`, `C.signoff` is missing from the gates directory. The sign-off files are the owner's record that Gates A to C passed; `docs/gates/README.md` says each is "committed by the owner alone", and the build plan reserves creating or editing one to the owner. Everything the guard reads arrives in a `GuardInputs` dataclass (repo head, four paths, environment), so tests can use throwaway files.

**What goes wrong without it.** T-LIVE-1 in `tests/invariants/test_live_guard.py` exercises each refusal: `test_missing_approval_file` ("not found"), `test_edited_approval_breaks_signature` (change the ceiling from 15 to 15000 after signing: "does not verify"), `test_wrong_commit`, `test_wrong_config_hash` (re-signed with a wrong hash: "config hash"), and `test_each_gate_signoff_is_required`, parametrised over A, B and C. `test_valid_approval_lets_live_start` shows the happy path returns the approval with `live_max_equity_usd == 15`.

Not wired yet: `assert_may_start` has no caller outside the tests. The `ht run` command that will call it at job start arrives with P4-06, and the real paths for `LIVE_APPROVED`, its signature and the owner's public key (all outside the repository) are fixed by the go-live pack, P5-01.

## 16. The SSH signature, verified in Python (CON-046)

**The idea.** A digital signature proves who signed (only the private key's holder could) and what was signed (any change to the bytes breaks it). OpenSSH can sign arbitrary files with the key pair people already use to log in: `ssh-keygen -Y sign -n <namespace> -f <key> <file>`. The namespace is a label baked into the signature so one made for one purpose cannot be reused for another.

**Why it matters here.** ADR-0002 chose SSH over GPG because the owner already has SSH keys, and chose to verify in Python rather than shell out to `ssh-keygen -Y verify` for two reasons: the guard would otherwise trust whatever `ssh-keygen` binary is on the server's path, and the build machine has no `ssh-keygen`, so the guard could not be tested where it is built. Only `ssh-ed25519` keys are accepted, which keeps the parser small.

**How this project does it.** `src/ht/core/sshsig.py` implements the OpenSSH `PROTOCOL.sshsig` layout directly. Its docstring gives the format:

```text
    armored:   -----BEGIN SSH SIGNATURE----- base64(blob) -----END SSH SIGNATURE-----
    blob:      "SSHSIG" || uint32 version(1) || string publickey || string namespace
               || string reserved || string hash_algorithm || string signature
    signed:    "SSHSIG" || string namespace || string reserved || string hash_algorithm
               || string H(message)
```

`verify(message, armored_signature, public_key, namespace)` strips the armor, reads each length-prefixed string with a small `_Reader`, and refuses at every step that could be wrong: missing magic, wrong version, trailing bytes, a signer that is not the owner's key ("signature was made with a different key"), a namespace other than `ht-live`, an unsupported hash, a non-ed25519 signature blob. Only then does it rebuild the `signed` bytes from the message hash and call the `cryptography` library's `Ed25519PublicKey.verify`. The owner's public key is read with `PublicKey.from_openssh_line`, the one-line `authorized_keys` format, from a file the owner installs outside the repository.

`sign(...)` exists in the same module so tests can make real signatures with throwaway keys, in the layout `ssh-keygen -Y sign` writes, with SHA-512. The live path only ever verifies.

**What goes wrong without it.** `test_signature_by_another_key` in T-LIVE-1 signs a valid `LIVE_APPROVED` with a stranger's key and expects "different key". `tests/unit/test_sshsig.py` adds `test_wrong_namespace_and_wrong_key_fail` (namespace `other` is refused) and `test_malformed_inputs_fail_cleanly` (an `ssh-rsa` line is refused). If the owner's key is not ed25519, ADR-0002 says the ADR is revisited before go-live rather than the check loosened.

## 17. Non-live modes refuse live variables (CON-047)

**The idea.** A rule that runs only in live mode protects live. This one runs in every other mode: if a variable named `ALPACA_LIVE_*` is set and non-empty, refuse to start, whatever the config says.

**Why it matters here.** ADR-0002, decision 5: "Live keys never belong on a machine that is not the live host, so finding one is treated as a configuration mistake, not a convenience." Paper and live can never be mixed by accident, and the development machine can never quietly hold a live key.

**How this project does it.** `src/ht/core/guard.py`, function `live_variables_present`:

```python
    """Names (never values) of live broker variables that are set."""
    return sorted(k for k, v in env.items() if k.startswith(LIVE_ENV_PREFIX) and v)
```

`assert_may_start` calls this first, before anything else; in a non-live mode it raises `LiveStartRefused` listing the names (never the values, ADR-0002 decision 6), and returns `None` when the environment is clean. `ht doctor` runs the same function and prints `FAIL live broker variables present in paper mode` with exit status 1.

**What goes wrong without it.** `test_paper_mode_refuses_live_variables` and `test_paper_mode_without_live_variables_starts` cover both outcomes; `test_live_variables_present_reports_names_only` shows an empty `ALPACA_LIVE_KEY_ID=` does not count. `test_doctor_fails_when_live_variables_leak_into_paper` in `tests/unit/test_cli.py` proves the CLI path.

## 18. Alerts to the owner's phone (CON-048)

**The idea.** A system that trades while its owner sleeps must be able to interrupt them. An alerter takes a short message with a severity and delivers it to a chat app. The transport (Telegram or Slack) is a detail; the interface is one method, `send(alert) -> bool`, that never raises.

**Why it matters here.** The build plan's E5 lists what gets an alert: every risk event, kill-switch activation, reconciliation difference, job failure, sanity-check flag, an `unknown` halal verdict on a holding, budget thresholds, and a one-line daily summary. An alerter that could raise would turn a failed notification into a failed trading job, worse than the thing it reported.

**How this project does it.** `src/ht/ops/alerts.py` has three `Alerter`s. `TelegramAlerter(bot_token, chat_id)` posts JSON to `https://api.telegram.org/bot<token>/sendMessage`. `SlackAlerter(webhook_url)` posts to an incoming-webhook URL and refuses anything not under `https://hooks.slack.com/`. `NullAlerter` records alerts in a list, logs a warning and returns `False`; it is what a machine with no bot gets, and what tests use. The transport is chosen from the shape of the secrets, `src/ht/ops/alerts.py`, function `alerter_from_env`:

```python
    token = env.get("ALERT_BOT_TOKEN", "")
    chat = env.get("ALERT_CHAT_ID", "")
    if token.startswith("https://hooks.slack.com/"):
        return SlackAlerter(token, post)
    if token and chat:
        return TelegramAlerter(token, chat, post)
    return NullAlerter()
```

Two details carry weight. HTTP goes through an injectable `post(url, headers, body, redact)` callable, so tests pass a `FakePost` and never touch the network; the real `_default_post` is one small function with a 10-second timeout. And the `redact` mapping (`{token: "[bot-token]"}` or `{url: "[webhook]"}`) scrubs the secret from any network error text, because a URL error message echoes the URL. Alert text is sent as plain text, never markup, so a news headline cannot format itself into something else. Every alert is also logged with its severity, so the log is complete even when delivery fails.

In practice the channel is Slack. Decision D-08 named Telegram, and the owner then configured a Slack incoming webhook instead: `ALERT_BOT_TOKEN` holds the webhook URL, so the first branch above picks `SlackAlerter`, and `ALERT_CHAT_ID` is not needed. The alert code did not change (`docs/decisions-taken-for-the-owner.md`, the review of 2026-12-02). `ht doctor` now prints "alerts: SlackAlerter configured" and, since commit 0a03bda, "ALERT_CHAT_ID: not needed for a Slack webhook". The Telegram transport stays in the code and in the tests.

**What goes wrong without it.** `test_failures_return_false_and_never_raise` checks that an HTTP 500 and a transport exception both come back as `False`. `test_telegram_sends_plain_text_to_the_chat` pins the exact URL, body and redaction map. On 2026-12-02 `ht doctor --send-test-alert` delivered one test alert through the Slack webhook (`docs/API_NOTES.md`, "Alerts and the dead-man check"). "Delivered" means Slack accepted it; whether it reached the owner's phone is his to confirm, and that confirmation is the one open part of P0-11 (`docs/PROGRESS.md`; GAP-006 in [chapter 05](05-bugs-and-known-gaps.md)).

## 19. The dead-man ping (CON-049)

**The idea.** An alerter cannot report that the server is dead, because the server would send the alert. A dead-man check inverts the direction: each job pings an external URL when it finishes, and the external service alerts the owner on a second channel if pings stop.

**Why it matters here.** The build plan's risk table: "A silent server" is mitigated by "External dead-man check on a second channel". A server that stopped at 09:34 would otherwise be noticed only when the owner looked.

**How this project does it.** `src/ht/ops/deadman.py`, class `DeadMan`, method `ping`:

```python
        if self._url is None:
            log.debug("dead-man check not configured", extra=log_fields(job=job))
            return False
        try:
            status = self._get(self._url)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            log.warning("dead-man ping failed", extra=log_fields(job=job, error=type(exc).__name__))
            return False
        ok = 200 <= status < 300
```

The URL comes from `DEADMAN_URL` through `deadman_from_env`. Pinging is best-effort: no URL gives a quiet `False`, a network error is logged by exception type only and never propagates. The `get` callable is injectable like the alerter's `post`. The jobs that will call `ping` arrive with the scheduler (P4-06); which service hosts the URL is an owner decision (the build plan's P0-11: "a free tier or a local disk"). The owner has set `DEADMAN_URL`, and on 2026-12-02 one ping to it was accepted with an HTTP 2xx status (`docs/API_NOTES.md`).

**What goes wrong without it.** `test_deadman_network_error_is_swallowed` raises `TimeoutError` from the fake `get` and checks `ping` returns `False` instead of failing the job. A ping that could fail a job would make the safety net the thing that tears the net.

## 20. ht doctor (CON-050)

**The idea.** A doctor command is a read-only health check a person runs before trusting a machine: does the config load, which keys are present, is anything misconfigured, and does each outside service answer. It changes nothing, on this machine or at any service.

**Why it matters here.** The runbook's "Rotate keys" ends with "Run `ht doctor`". It is also how the owner obtains the config hash to put in `LIVE_APPROVED`. And a key that is set is not yet a key that works: only a real call shows that.

**How this project does it.** `src/ht/cli.py`, function `cmd_doctor`, prints one line per check, prefixed `ok`, `warn` or `FAIL`. It works in two parts. The first part looks only at this machine:

1. The config loads for the chosen mode and profile (a `ConfigError` is `FAIL` and exit 1 at once), and prints the config hash.
2. Which values are still TBD, by dotted path and owner (`warn`; five today).
3. Each name in `ENV_VARS` is set or missing (`warn` only; a development machine may lack several). One name is treated with more care: when `ALERT_BOT_TOKEN` is a Slack webhook URL, a missing `ALERT_CHAT_ID` prints `ok` with "not needed for a Slack webhook" (since commit 0a03bda).
4. `HALAL_API_KEY` starting with a sandbox prefix: `FAIL` (since commit 85d1828, decision D-17).
5. Live broker variables outside live mode: `FAIL` (section 17).
6. Alerts: `warn` if no bot is configured, else the transport class; with `--send-test-alert` it sends one `INFO` alert and counts a failure if it is not delivered.
7. Dead-man check: configured, or `warn`.

The second part, new in commit e78276a, contacts the outside world: one small read per configured service, each printed as one line. In order: the broker account (and whether it is safe to trade on), the broker's clock against ours (limit 2 seconds), a quote for SPUS, our calendar against the broker's for the next 14 days, FRED, and EDGAR. A service whose key is not set is skipped with a `warn` line. The halal screener and the Claude API have no check yet; their lines say so. The checks themselves live in `src/ht/ops/reach.py`, and [chapter 06](06-the-broker-and-the-service-checks.md), sections 15 and 16, teaches them one by one, including why an account that fails the safety check is a `warn` and not a `FAIL` until order handling exists (ADR-0004).

The flag `--offline` skips the second part. `src/ht/cli.py`, function `cmd_doctor`:

```python
    if args.offline:
        print("note --offline: no external service was contacted")
    else:
        for result in _service_checks(settings.mode):
            print(result.line())
            failures += 1 if result.level is Level.FAIL else 0
    return 1 if failures else 0
```

The exit status follows one rule. A config that does not load exits 1 immediately. Otherwise the command runs every check, counts the `FAIL` lines from both parts, and exits 1 if there is at least one and 0 if there is none. A `warn` never changes the exit status.

Output of `uv run ht doctor --offline` in the build environment on 2026-12-02 at commit 0a03bda (the hash shortened here):

```text
ok   config loads (mode=paper, profile=standard)
ok   config hash d10e81aa...
warn 5 value(s) still TBD:
       costs.half_spread_by_liquidity_bucket: TBD-P2-03
       costs.regulatory_fees: TBD-P0-06
       costs.slippage_vol_scale: TBD-P2-03
       validation.holdout_end: TBD-P2-01
       validation.holdout_start: TBD-P2-01
ok   ALPACA_PAPER_KEY_ID: set
ok   ALPACA_PAPER_SECRET: set
warn ANTHROPIC_API_KEY: missing
ok   FRED_API_KEY: set
warn HALAL_API_KEY: missing
ok   SEC_USER_AGENT: set
ok   ALERT_BOT_TOKEN: set
ok   ALERT_CHAT_ID: not needed for a Slack webhook
ok   DEADMAN_URL: set
ok   no live broker variables on this machine
ok   alerts: SlackAlerter configured (--send-test-alert to try it)
ok   dead-man check: configured
note --offline: no external service was contacted
```

It exited 0. Only names appear, never a value. The two missing keys are missing by the owner's choice (`docs/decisions-taken-for-the-owner.md`, the review of 2026-12-02). `ALERT_CHAT_ID` is not set either, and the line says why that is fine. Until commit 0a03bda that line read `warn ALERT_CHAT_ID: missing`, because step 3 was a plain presence check that did not know which alert transport was in use; a warning that is always there and never means anything teaches people to skim warnings, so it was removed. Without `--offline`, the same run adds eight service lines; they are shown in [chapter 06](06-the-broker-and-the-service-checks.md), section 16.

Check 4 is the first finding from the API notes ([chapter 04](04-tech-stack-and-working-rules.md), section 21) to reach the code. Zoya's documentation says its keys are prefixed `sandbox-` or `live-` and that sandbox data "is randomized and does not reflect real-world data"; a sandbox key must never gate a buy. `src/ht/cli.py`, constant `SANDBOX_KEY_PREFIXES` and function `cmd_doctor`:

```python
SANDBOX_KEY_PREFIXES = ("sandbox-",)
...
    halal_key = os.environ.get("HALAL_API_KEY", "")
    if halal_key.startswith(SANDBOX_KEY_PREFIXES):
        print("FAIL HALAL_API_KEY is a sandbox key; the live gate needs a live key")
        failures += 1
```

The prefixes are a tuple so a second vendor's prefix can be added without touching the check. Halal Terminal, the other screener P0-06 read, has one key type and no sandbox, so the rule is harmless there. A missing key is not a failure: that is check 3's `warn`.

The other subcommands (`run`, `backtest`, `replay`, `kill`, `unfreeze`, `sell`, `live-verify`) print "not built yet: this command arrives with task ..." and exit with status 2, so a scheduler can never mistake a stub for a run (`test_unbuilt_commands_say_so`).

**What goes wrong without it.** `test_doctor_runs_clean_in_paper_mode`, `test_doctor_fails_when_live_variables_leak_into_paper` and `test_doctor_fails_on_a_sandbox_screener_key` in `tests/unit/test_cli.py` pin the exit codes that matter. All three call `main(["doctor", "--offline"])`, so the unit tests never touch the network and `make check` needs no key. The last one sets `HALAL_API_KEY` to `sandbox-abc123`, expects exit 1 and the words "sandbox key" in the output, then sets `live-abc123` and expects exit 0. Without the check, a screener client handed a sandbox key would return randomised verdicts and the halal gate would pass names on noise. The service checks have their own tests with fakes in `tests/unit/test_reach.py`. [Chapter 04](04-tech-stack-and-working-rules.md) covers how `make check` runs these tests.

## Where the docs and the code differ

> **Docs and code differ, nearly closed.** `README.md` says `ht doctor` "Checks config, keys and every configured external service", and the build plan adds that it fails on a sandbox screener key. Since commit 85d1828 the code (`src/ht/cli.py`, `cmd_doctor`) fails on a `sandbox-` key (D-17), and since commit e78276a it reads the broker, market data, FRED and EDGAR. Two configured services would still get no real check: with a key set, the halal screener and the Claude API lines read "key set; its check arrives with the client" (P1-09, P1-14). The checks listed in section 20 are what runs.

> **Docs and code differ.** The build plan says `mode: live` "refuses to start" unless the guard passes. The code has `assert_may_start` in `src/ht/core/guard.py` with no caller outside the tests. It is wired later: the start-up call with the scheduler (P4-06) and the go-live pack (P5-01).

> **Docs and code differ, partly closed.** The build plan's A1 says the calendar is "cross-checked daily against the broker's calendar". Since commit e78276a the comparison exists (`src/ht/broker/checks.py`) and runs whenever `ht doctor` runs. Nothing runs it daily yet; that needs the scheduler (P4-06). The docstring of `src/ht/core/calendar.py` now points at `ht.broker.checks` and says why the cross-check is not in `core`: `core` imports nothing above it.

> **Docs and code differ.** The docstring of `src/ht/core/config.py` numbers the mounting of `risk.yaml`, `costs.yaml` and `universe.yaml` as step 4, after the profile, while saying it happens "before the profile overlay". The code in `load_settings` does base, mode overlay, mount, profile, and mounting replaces rather than merges. The code order is what runs.

Observations:

- `test_paper_mode_refuses_live_variables` in `tests/invariants/test_live_guard.py` once ended with `assert "k" not in str(LiveStartRefused)`. That is the string form of the exception class, not of the raised message, so it could not catch a value leaking into the message. Commit b7b6ac0 replaced it with an assertion on the raised exception and a planted value; the story is BUG-006 in [chapter 05](05-bugs-and-known-gaps.md).
- Redaction works by variable name shape. A secret under a name ending in none of the six suffixes would not be scrubbed; `configure_logging(extra_secrets=...)` exists for that case.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-031 | Configuration as layered YAML in a fixed order | [Section 1](#1-configuration-as-layered-yaml-con-031) |
| CON-032 | Deep merge: mappings merge, leaves replace | [Section 2](#2-deep-merge-con-032) |
| CON-033 | Pydantic validation, `extra=forbid`, domain checks (bands, no leverage) | [Section 3](#3-validation-with-pydantic-and-the-domain-checks-con-033) |
| CON-034 | `TBD-<who>` markers and `Settings.require` | [Section 4](#4-tbd-markers-and-settingsrequire-con-034) |
| CON-035 | The resolved config hash | [Section 5](#5-the-resolved-config-hash-con-035) |
| CON-036 | Mode versus profile (INV-5), micro proven on paper | [Section 6](#6-mode-versus-profile-con-036) |
| CON-037 | Secrets only in environment variables, `.env.example` names only | [Section 7](#7-secrets-only-in-the-environment-con-037) |
| CON-038 | Log redaction by secret value | [Section 8](#8-log-redaction-con-038) |
| CON-039 | Deterministic order ids and safe retries | [Section 9](#9-deterministic-order-ids-con-039) |
| CON-040 | Run ids and content hashes | [Section 10](#10-run-ids-and-content-hashes-con-040) |
| CON-041 | `security_id` from the CIK | [Section 11](#11-security_id-from-the-cik-con-041) |
| CON-042 | The injectable clock and replay | [Section 12](#12-the-injectable-clock-con-042) |
| CON-043 | The XNYS calendar and half-days | [Section 13](#13-the-xnys-calendar-and-half-days-con-043) |
| CON-044 | `next_open_after`: when a fact becomes usable | [Section 14](#14-next_open_after-as-the-rule-for-when-a-fact-is-usable-con-044) |
| CON-045 | The live-mode guard, `LIVE_APPROVED` and gate sign-offs | [Section 15](#15-the-live-mode-guard-and-live_approved-con-045) |
| CON-046 | OpenSSH signatures verified in Python | [Section 16](#16-the-ssh-signature-verified-in-python-con-046) |
| CON-047 | Non-live modes refuse `ALPACA_LIVE_*` | [Section 17](#17-non-live-modes-refuse-live-variables-con-047) |
| CON-048 | Alerts: Telegram, Slack, `NullAlerter`, injected HTTP | [Section 18](#18-alerts-to-the-owners-phone-con-048) |
| CON-049 | The dead-man ping | [Section 19](#19-the-dead-man-ping-con-049) |
| CON-050 | `ht doctor` and what it checks today | [Section 20](#20-ht-doctor-con-050) |

## Check your understanding

1. The owner signs `LIVE_APPROVED` using the hash printed by `ht doctor` run without `--mode live`. What happens at live start-up, and which line refuses it?
2. A future `live.yaml` gains the line `risk: {max_single_stock: 0.05}`. Does the live process trade with a 5% cap? Why?
3. The trade job submits a buy, the connection drops before the broker answers, and the job runs again with the same inputs. Why does the account not end up with two buys?
4. A 10-K is accepted by EDGAR at 17:45 New York time on Wednesday 3 July 2024. From which instant may a feature use it, and which calendar facts decide that?
5. Why does `sshsig.verify` check the signer's key and the namespace before any cryptography, and what would an attacker gain if the namespace check were dropped?
6. The paper machine has `ALPACA_LIVE_SECRET` set to an empty string. Does `ht doctor` fail? What if it holds one character?

<details>
<summary>Answers</summary>

1. The paper and live hashes differ because `mode` is in the resolved dictionary (`Settings.config_hash` in `src/ht/core/config.py`). `assert_may_start` in `src/ht/core/guard.py` compares `approval.config_hash` to `settings.config_hash()` and raises `LiveStartRefused("LIVE_APPROVED names a different resolved config hash")`. `test_wrong_config_hash` in T-LIVE-1 covers the path.
2. No. `load_settings` merges the mode overlay in step 2, then assigns `merged["risk"] = _read_yaml(cfg / "risk.yaml")` in step 3, replacing the whole `risk` key. Only the profile layer (step 4) can override risk values. `test_live_overlay_only_changes_mode` would also fail, since the resolved live config would no longer equal paper with `mode` flipped.
3. `order_client_id` in `src/ht/core/ids.py` builds the id from mode, account, session date, security, side and attempt, so the retry carries the same `client_order_id`. The broker rejects the duplicate (on the paper account, with HTTP 422 and code 40010001, measured on 2026-12-02 and recorded in `docs/API_NOTES.md`), and the planned execution code (P2-08 and P4-01, T-IDEM-1) fetches the order by id and adopts the broker's state. A random id would have produced a second order.
4. From the open on Friday 5 July 2024, 09:30 New York time, as a UTC instant. `next_open_after` in `src/ht/core/calendar.py` takes the New York date (3 July), finds its open has passed, and steps to the next session, which skips 4 July because `is_session` says it is a holiday (`test_holidays_and_weekends_are_not_sessions`). That 3 July 2024 was itself an early close does not matter here; only that its open was before 17:45.
5. Checking the signer against the owner's key and the namespace against `ht-live` is cheap and catches the two likeliest wrong signatures (someone else's key, or the owner's signature made for another purpose) with a precise message. Without the namespace check, any file the owner had ever signed with that key for any other tool, over the same bytes, would count as a live approval. `test_wrong_namespace_and_wrong_key_fail` in `tests/unit/test_sshsig.py` covers both.
6. An empty value does not fail: `live_variables_present` keeps only names whose value is truthy (`test_live_variables_present_reports_names_only`). One character is non-empty, so the name is reported, `cmd_doctor` prints `FAIL live broker variables present in paper mode` and exits 1 (`test_doctor_fails_when_live_variables_leak_into_paper`). The value never appears in the output.

</details>
