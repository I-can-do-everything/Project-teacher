# 01. The big picture

What you will learn:

- What problem halal-trader solves, for whom, and how little money is at stake at first
- What "halal" means at the level of this project, before any screening detail
- Which benchmark the system must beat, and why "no edge" is an acceptable answer
- How one planned trading day runs from the first news item to the evening reconciliation
- The eight invariants that shape every design choice, and which test enforces each one
- What the four gates are and why they are written down before anything is measured
- Which role in a trading desk owns which Python package, and where every file lives
- Where the project stands today (Phase 0) and what the later chapters cover

---

## 1. The problem and the owner (CON-001)

### 1.1 The idea

A trading system is a program that decides, every trading day, which securities to hold and in what amounts, and then sends orders to a broker. halal-trader is such a program with two restrictions that most trading systems do not have: it may only hold securities that pass an Islamic (Shariah) screen, and it must prove, on paper and against a written standard, that it is worth running before it touches real money.

### 1.2 Why it matters here

The owner is one person, technical but new to data analytics, machine learning and finance. The build plan is explicit about the money: the system trades a paper account first (a broker account with simulated cash and real market prices), and only after passing measured gates does it get real money, about $10 at the start. The plan also says the running costs (data, screening, server, Claude API) will be far more than $10 can earn back. So this is a learning project and a portfolio piece. The thing being built is not a money machine; it is a careful, honest measuring instrument, with a small trading account at the end of it.

That framing explains most of the design. When $10 is the prize, the only things worth protecting are correctness, safety and honesty. A bug that sends a double order or a backtest that quietly peeks at the future costs more than the account holds.

### 1.3 How this project does it

The one-line statement lives at the top of the package.

`src/ht/__init__.py`:

```python
"""halal-trader: a long-only, gated trading system for halal US stocks and ETFs."""

__version__ = "0.1.0"
```

Three words in that line each carry a chapter of meaning. "Long-only" is section 2 and INV-7. "Gated" is section 5. "Halal" is section 2 here and a later chapter in full.

The small-account reality also has its own configuration. `config/profiles/micro.yaml` overrides portfolio and risk values for an account of about $10 (at most 3 satellite names, a $1 minimum order, a $15 cap on live equity). It is selected by `profile`, never by `mode`, so the same tiny-account rules are proven on paper before they ever run live. Chapter 03 explains the profile and mode split.

### 1.4 What goes wrong without it

Without a clear owner and a clear stake, a trading project drifts toward "more features" and "more models". With them, every task can be checked against one question: does this make the measurement more honest or the account safer? If not, it waits.

## 2. What "halal" means at the level of this project (CON-002)

### 2.1 The idea

In this project "halal" has two layers. The first is about how the system trades: long-only (it buys and later sells; it never sells what it does not own), no margin (no borrowed money), no short selling, no options and no leverage of any kind. The second is about what it may hold: common stocks that pass a Shariah screen, plus a fixed allow-list of halal exchange-traded funds (ETFs).

A Shariah screen, in plain words, is a set of rules about a company's business and its balance sheet. The business screen excludes companies whose main activity is prohibited (conventional banking, insurance, alcohol, tobacco, gambling, adult entertainment). The financial screen puts ceilings on interest-bearing debt, interest-bearing deposits and impermissible income as a share of the company. The detailed standard, the ratios and how they are computed from filings are a later chapter; here you only need to know they exist and that they are hard rules, not model inputs.

### 2.2 Why it matters here

The halal rules are the one part of the system that is not up for optimisation. A model may learn what to buy; it may never learn its way around the screen. This is why the halal gate is listed under INV-6 (hard rules beat judgement) and why the long-only rule has its own invariant, INV-7.

### 2.3 How this project does it

The starting defaults for the screen are in configuration, not code.

`config/base.yaml`, the `shariah` block:

```yaml
shariah:
  standard: AAOIFI               # owner decision
  standard_version: "SS 21, clauses 3 and 4"   # confirm against the standard text in P0-06
  max_interest_debt_to_market_cap: 0.30
  max_interest_deposits_to_market_cap: 0.30
  max_impermissible_income_to_total_income: 0.05
```

Three ratios and one standard name. The 30%, 30% and 5% ceilings come from the build plan's reading of AAOIFI Shariah Standard 21. Task P0-06 tried to confirm them against the standard text on 2026-11-29 and could not: the build plan's source link returns HTTP 404 (`docs/API_NOTES.md`, status table), so they stay "from the build plan, not verified" until the owner supplies a copy of the standard (GAP-008 in [chapter 05](05-bugs-and-known-gaps.md)). The next line of the block, `market_cap_basis`, was `TBD-by-owner` in the plan and is now `avg_36m` (a 36-month trailing average): decision D-02 in `docs/decisions-taken-for-the-owner.md`, taken on 2026-11-29 while the owner was away and approved by him on 2026-12-02. The ETF allow-list, with each fund's sleeve, fee, inception date and the index it tracks (all confirmed against the fund pages on 2026-11-29, `docs/API_NOTES.md`), is in `config/universe.yaml`, and the prohibited-business list (SEC SIC codes and keywords) is further down the same file. The file carries `owner_approved: true` since the owner approved both lists on 2026-12-02 (D-11 and the review section of the decisions file); that one flag covers both. The code that applies these rules, the `halal/` package, is a docstring today and is built in Phase 1 (task P1-09).

Two rules of the screen are worth knowing now because they shape the whole decision flow. A buy needs a fresh `compliant` verdict. A sell is always allowed: a holding that turns non-compliant is sold at the next rebalance, and a vendor outage (verdict `unknown`) blocks buys but never forces a fire sale.

### 2.4 What goes wrong without it

A system that treats compliance as a feature, something to weigh against expected return, will eventually buy a prohibited stock when the return looks good enough. Making the rule a gate in code (T-HALAL-1: a known non-compliant ticker injected at every stage never reaches a buy order) removes that possibility.

## 3. The benchmark and the honest odds (CON-003)

### 3.1 The idea

A benchmark is the thing you would have done instead. Here it is the simplest halal strategy possible: buy one halal ETF and hold it. The system is a success only if it beats that, after all costs, with no worse drawdown (the largest fall from a peak). Beating zero is not the bar; beating "do nothing clever" is.

### 3.2 Why it matters here

The build plan is blunt: the benchmark is hard to beat, most retail machine-learning strategies fail to beat a cheap index after costs, and a correct finding of "no edge" is an acceptable result. A leaky backtest that shows an edge is a failure. This is unusual. Most trading projects define success as "it made money". This one defines success as "the measurement was honest", and leaves open whether the answer is yes or no.

The plan also quotes one outside fact: over the twelve months to July 2026, five halal equity ETFs (SPUS, HLAL, SPWO, UMMA, SPTE) beat the S&P 500 fund SPY, largely because Shariah screens tilt toward technology. P0-06 read that source on 2026-11-29 (Halal Terminal's "State of Halal ETFs 2026", a snapshot dated 2026-07-20) and `docs/API_NOTES.md` notes that its twelve-month figures are price returns, not total returns; this project has not recomputed the comparison. The number is here to show that the benchmark itself has been a strong performer, which makes beating it harder still.

### 3.3 How this project does it

The benchmark is configuration, with one fund for gate statistics and others reported beside it.

`config/base.yaml`, the `benchmark` block:

```yaml
benchmark:                       # owner decision
  gate: SPUS                     # gate statistics; history since 2019-12-18
  second: HLAL                   # reported beside it; since 2019-07-16
  live_report: MNZL              # since 2025-11-19; too short for backtests
  pre_inception: proxy           # cap-weighted halal universe net of SPUS fee, checked per ADR
```

SPUS (an ETF tracking the S&P 500 Shariah index) is the gate benchmark because it has the longest usable history. HLAL is reported beside it. MNZL is the broadest and cheapest fund but launched in November 2025, so it appears only in live reports. It is also the one fund on the allow-list that the broker does not sell in fractions of a share (`docs/API_NOTES.md`, finding 10, measured on 2026-12-02), so the $10 micro profile cannot hold it and uses SPUS or HLAL for its US core; a benchmark only has to be compared with, not held ([chapter 06](06-the-broker-and-the-service-checks.md), section 18). Before SPUS existed, a proxy (our own halal universe, cap-weighted, net of SPUS's fee) stands in, and the plan requires the proxy to track SPUS and HLAL within 1% a year where they overlap or be rejected by ADR. The inception dates and fees were confirmed against the fund pages on 2026-11-29 (`docs/API_NOTES.md`, ETF core): every value in `config/universe.yaml` matched. The benchmark series itself is computed by `labels/` (task P2-03 onward); today `labels/` is a docstring.

### 3.4 What goes wrong without it

Without a benchmark, a 12% year looks like skill even in a year the ETF made 19%. Without the "no edge is acceptable" rule, there is pressure to keep tuning until something looks like it works, and the thing that eventually "works" is usually a leak. Chapter 04 shows how the gates and the experiment count fight that pressure.

## 4. One planned trading day from end to end (CON-004)

### 4.1 The idea

Everything above is static. A trading day is where it moves. This section walks one day as the build plan schedules it. Almost none of it exists yet; the schedule is task P4-06, and the flow is marked planned throughout. It is here because every later chapter is a piece of this picture.

Times are New York time. The owner is in Pakistan, 10 hours ahead in winter and 9 in summer, so the 09:35 trade window is early evening for him.

### 4.2 The planned flow

```mermaid
flowchart LR
  S[stream: all day] --> P[prepare 08:30]
  P --> D[decide 09:00]
  D --> T[trade 09:35]
  T --> R[risk_monitor: every 15 min]
  R --> C[close_out: close + 30 min]
```

1. `stream` (all day, planned). News articles and prices arrive continuously and are written to the point-in-time store with the moment they became knowable. A frozen local sentiment model scores each article, and Claude extracts structured features from it within minutes. Nothing here decides anything. Run on our example: a new daily bar for security `sec-a` closes on 2 January 2024 at 10.00, stamped with its `known_at`.
2. `prepare` (08:30, planned). Refresh the halal verdicts for every holding and candidate, compute today's features from the store as of now, score the universe. It must finish by 09:00 or there is no trading today.
3. `decide` (09:00, planned). The portfolio and risk engine turns scores into target weights and then into order intents. Claude's sanity check reads the intents and may hold a buy, never add or enlarge one. Must finish by 09:30.
4. `trade` (09:35, planned). Submit marketable limit orders, after the opening rush. The validator in `risk/` is the only code that may call the broker's submit. Never starts after 10:30.
5. `risk_monitor` (every 15 minutes until the close, planned). Check drawdown, halal changes, data freshness and broker health. It may cancel orders, block buys or trip the kill switch. It submits no orders (INV-8).
6. `close_out` (30 minutes after the close, planned). Book the broker's activities, reconcile fills against the ledger, assert no open orders remain, log costs, update returns against the benchmark.

Each job needs its predecessor's success for the same session. If `prepare` fails there is no `decide` and no trading that day. A job that misses its window does not run late. A Saturday `weekly` job and a `monthly` job (retraining, re-screening, reports) complete the loop.

### 4.3 What exists today

Of the pieces above, four are built. The store that `stream` would write to and `prepare` would read from (`src/ht/store/`, chapter 02). The clock and calendar that decide what "08:30 on a session day" means (`src/ht/core/clock.py`, `src/ht/core/calendar.py`, chapter 03). The alert transports and dead-man ping that every job would call on failure (`src/ht/ops/alerts.py`, `src/ht/ops/deadman.py`). And, since commit e78276a, the reading half of the broker that `trade` and `close_out` will talk to: the account, positions, quotes, the market clock and account activities can be read, and no order can be sent yet (`src/ht/broker/`, [chapter 06](06-the-broker-and-the-service-checks.md)). The command that runs a job exists as a stub that refuses honestly.

`src/ht/cli.py`, function `_not_built`:

```python
def _not_built(task: str) -> int:
    print(f"not built yet: this command arrives with task {task}", file=sys.stderr)
    return NOT_BUILT
```

`ht run <job>` prints "not built yet: this command arrives with task P4-06" and exits with status 2. The exit code matters: a scheduler can tell a stub from a run, and a person reading logs never mistakes "not built" for "ran and did nothing".

### 4.4 What goes wrong without it

A day without fixed windows and predecessor checks trades on stale features after a failed `prepare`, or trades twice when a job is retried. The schedule tests (T-SCHED-1, T-HALFDAY-1) are placeholders today, owned by P4-06 and P2-08.

## 5. Invariants as the design philosophy (CON-005)

### 5.1 The idea

An invariant is a rule that holds in every phase, in every mode, for every model: a promise the system makes about itself. The build plan names eight. The design rule that matters most is not any one of them but how they are kept: each is enforced by code and a test, never by convention or by remembering to be careful.

### 5.2 Why it matters here

A one-person project has no reviewer to catch a shortcut. The tests are the reviewer. Putting the eight promises into `tests/invariants/` means a future change that breaks one breaks the test suite, and the pre-commit hook refuses the push.

### 5.3 How this project does it

Today two of the plan's named invariant tests pass: T-ARCH-1 (`tests/invariants/test_arch.py`) and T-LIVE-1 (`tests/invariants/test_live_guard.py`). A third file, `tests/invariants/test_broker_account.py`, passes too: it tests the INV-7 start-up check on the broker account, which the plan describes but gives no test id (section 12). The other 26 tests the plan names exist in `tests/invariants/test_placeholders.py` as strict expected failures, each marked with the task that will make it pass.

`tests/invariants/conftest.py`, function `not_yet`:

```python
def not_yet(task: str) -> pytest.MarkDecorator:
    return pytest.mark.xfail(
        strict=True, reason=f"made to pass by task {task}", raises=AssertionError
    )
```

`xfail` means "we expect this to fail". `strict=True` means that if it ever passes, that is itself a failure. So the day the real behaviour arrives, the marker must be removed in the same commit; a placeholder cannot be quietly forgotten and left green. Chapter 04 covers this mechanism in more depth. The sections below take the eight invariants one at a time.

## 6. INV-1 The market is the judge (CON-006)

**The idea.** The reward the system learns from is realised, cost-adjusted return: what the account actually made. Claude never sets the reward and never places a trade. It reads news and writes structured features; it reads order intents and may hold a buy; it reviews the week and proposes hypotheses. It cannot reach the broker.

**Why it matters here.** A language model that could grade its own trades, or send them, would be an unaudited trader. Keeping it on the input side keeps the market as the only judge.

**How this project does it.** The rule is an import contract and a passing test.

`.importlinter`, first contract:

```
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

T-ARCH-1 runs this contract and adds a second check: an abstract-syntax-tree scan of every file under `src/ht/` finds every call to something named `.submit` and fails if any is outside the one allowed file (section 11). The second half of INV-1, that the sanity check can only hold buys and never add or enlarge, is T-LLM-1, a placeholder owned by P4-05.

**What goes wrong without it.** One helpful import, `from ht.broker import alpaca` inside a prompt module, and a prompt-injected news article could become an order. T-INJ-1 (planted instructions change no prompt's output beyond schema values) is the companion placeholder, owned by P1-15.

## 7. INV-2 Point-in-time everything (CON-007)

**The idea.** Every row in the store records when it became knowable (`known_at`). A feature computed for decision time t may use only rows with `known_at` strictly before t. A backtest for 2019 then sees exactly what a trader could have seen in 2019.

**Why it matters here.** Look-ahead leakage is the most common way a backtest lies. A revised earnings number, a corrected price, an article edited after the fact: each one, if read at its original date, hands the model information nobody had at the time.

**How this project does it.** This is the one invariant whose code is fully built. The store rejects any row without a timezone-aware `known_at`, and `asof(table, t)` returns, per key, the latest version knowable before t. Here is the running example this folder reuses: a bar for `sec-a` on 2 January 2024 closes at 10.0, and three days later a correction arrives with close 10.5.

`tests/unit/test_store.py`, function `test_correction_is_seen_only_from_its_own_known_at`:

```python
def test_correction_is_seen_only_from_its_own_known_at(store: Store) -> None:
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

Read one day after T0, the store returns 10.0; read four days after, it returns 10.5; and both rows are kept forever. The code is `src/ht/store/asof.py` and `src/ht/store/writer.py`; chapter 02 is entirely about them. The pipeline-level tests, T-LEAK-1 (recompute features with all future rows deleted and get the same answer), T-LEAK-3 and T-NULL-1, are placeholders owned by P1-13 and P2-12.

**What goes wrong without it.** A feature that reads the 10.5 correction on 3 January knows something the market did not. Over thousands of rows that is an edge that exists only in the backtest.

## 8. INV-3 No LLM look-ahead (CON-008)

**The idea.** Claude's training data runs to a known date. Ask it to read a 2019 news article and it may "know" how the story ended. So a Claude-produced feature may exist only for text dated on or after a `clean_from` date for the model that produced it (training cutoff plus a safety margin). Older text goes to a frozen local model, or to Claude only when anonymised and used for research, never in a champion's feature set.

**Why it matters here.** This is INV-2 applied to a model's memory instead of a database row. It is the second of the two risks the build plan says are most likely to sink the project (the first is overfitting).

**How this project does it.** The dates live in configuration and were set by task P0-06.

`config/base.yaml`, the `llm` block:

```yaml
llm:
  models:
    extract: {id: claude-haiku-5-5, clean_from: 2026-10-01}
    review:  {id: claude-fable-5-2, clean_from: 2026-10-01}
  # clean_from = that model's training-data cutoff (Jun 2026 for both, see
  # docs/API_NOTES.md) plus 3 months; D-14 in docs/decisions-taken-for-the-owner.md
  temperature: omit            # current models reject sampling parameters (D-15)
```

Both `clean_from` values are `2026-10-01`. They were `TBD-P0-06` until commit 85d1828: Anthropic's model pages, read on 2026-11-29 and quoted in `docs/API_NOTES.md`, give "Training data cutoff | Jun 2026" for both models, and the plan's rule adds three months (decision D-14 in `docs/decisions-taken-for-the-owner.md`). A later date is always safe; an earlier one is not. The same reading changed `temperature` from the plan's `lowest-allowed` to `omit`, because the pages say a non-default `temperature`, `top_p` or `top_k` returns a 400 error on these models (D-15); the planned reproducibility comes from caching each call by prompt version, model ID and input hash, not from a sampling setting. [Chapter 04](04-tech-stack-and-working-rules.md), section 21, explains the notes file these facts come from. The row-level test, T-LEAK-2 (every `claude_live` row's article is dated on or after the `clean_from` of the model recorded for it), is a placeholder owned by P1-15. The `llm/` and `nlp/` packages are docstrings today.

One part of this plan met a fact on 2026-12-02. The "older text goes to a frozen local model" half assumed there is older text: the build plan describes the broker's news feed as Benzinga articles "since 2015". The live calls recorded in `docs/API_NOTES.md` (finding 3) found no article before 2026-04-29 on this account, and every article from then on has the source `fiscal.ai`, not Benzinga, at about 1,500 short articles a day instead of the plan's 130. So there is no news history for the frozen local model (FinBERT) to score, and by working rule 10 (a model may consume only feature families that exist in both training and serving) that family cannot enter a model trained on history as planned. The notes mark it a stop-and-ask item with three choices for the owner; it is GAP-009 in [chapter 05](05-bugs-and-known-gaps.md). The look-ahead rule in this section is unchanged by it.

**What goes wrong without it.** A sentiment feature for 2020 articles produced by a model that has read the 2021 follow-ups would show a striking, and entirely false, predictive power.

## 9. INV-4 Simple before advanced (CON-009)

**The idea.** A ladder of models, from buy-and-hold and momentum baselines through a linear model to a gradient-boosted ranker and, as challengers, a transformer, a graph network and a reinforcement-learning sizer. A rung ships only if it beats the rung below on data it never saw.

**Why it matters here.** Complex models fit noise easily, and a beginner cannot tell a real gain from a lucky one by looking. The ladder makes the comparison mechanical.

**How this project does it.** The promotion rule will live in `registry/` (task P2-02), and the registry is a docstring today. The test is a placeholder.

`tests/invariants/test_placeholders.py`, function `test_promo_1_no_promotion_without_oos_win_and_owner_approval`:

```python
@not_yet("P2-02")
def test_promo_1_no_promotion_without_oos_win_and_owner_approval() -> None:
    """T-PROMO-1: no promotion without an out-of-sample win over the simpler rung and the owner's
    approval (INV-4).
    """
    raise AssertionError("no registry yet")
```

The exact thresholds (a paired daily difference significant at 5% after a Holm correction for every challenger tried, at least 26 weeks on a shadow ledger, the owner's approval) are fixed in `docs/adr/0003-gate-definitions.md`, which the owner approved on 2026-12-02 (D-12).

**What goes wrong without it.** The most complex model wins by default because it fits the training data best, and the forward record disappoints.

## 10. INV-5 One code path (CON-010)

**The idea.** Paper and live run identical code. Switching is a `mode` value plus different API keys. The portfolio size `profile` (standard or micro) is a separate setting, so the micro profile for the $10 account is proven on paper first. The only behaviours allowed to depend on mode are the live-mode guard and one sanity-check failure rule.

**Why it matters here.** If live code differs from paper code, then 13 weeks of paper results prove nothing about live. T-PARITY-1 (same inputs and the simulated broker give identical targets and orders in every mode) is the test; it is a placeholder owned by P4-13.

**How this project does it.** The separation is in the types.

`src/ht/core/types.py`, class `Profile`:

```python
class Profile(StrEnum):
    """Portfolio size profile. Independent of ``Mode`` so micro is proven on paper first."""

    STANDARD = "standard"
    MICRO = "micro"
```

`config/paper.yaml` and `config/live.yaml` each contain one line, `mode: paper` or `mode: live`. Everything else is shared. Chapter 03 covers the loader and the live guard. The broker client follows the same rule: one class serves paper and live, and the mode picks only the key names and the broker's address ([chapter 06](06-the-broker-and-the-service-checks.md), sections 1 and 9).

**What goes wrong without it.** A "small fix for live" that paper never ran is the classic source of a first-day live loss.

## 11. INV-6 Hard rules beat judgement (CON-011)

**The idea.** The halal gate, the position caps, the drawdown breaker and the kill switch are code. Neither the model nor Claude can override them. The halal gate blocks buys; a sell that reduces a position is always allowed.

**Why it matters here.** A limit that a clever component can argue its way around is not a limit.

**How this project does it.** Structurally, there is exactly one door to the broker.

`tests/invariants/test_arch.py`:

```python
ALLOWED_SUBMIT_CALLER = Path("src/ht/risk/validator.py")
```

That file does not exist yet (task P2-07), so today the test passes because nothing calls `.submit` at all. Once the validator exists, every order must pass through it, and it is where the limits in `config/risk.yaml` will be checked.

`config/risk.yaml`:

```yaml
max_gross_exposure: 1.00           # hard block; no leverage ever
max_daily_turnover: 0.25           # cap the order list; forced sells exempt
daily_loss_block: -0.04            # from previous close: cancel open buys, block new buys; sells proceed
```

Note the pattern in the comments: buys are blocked, sells proceed. The tests, T-HALAL-1 to T-HALAL-3, T-RISK-\* (one per row of the hard-limits table), T-PREC-1 (forced sells beat soft rules) and T-KILL-1 (the kill switch survives a restart and clears only through `ht unfreeze`), are placeholders owned by P1-09 and P2-07.

**What goes wrong without it.** A holding turns non-compliant on a day the model still likes it, and the position is kept "for one more day". Or an outage is read as non-compliance and the whole portfolio is sold at the bottom. The three-session rule for `unknown` verdicts (T-HALAL-3) exists for the second case.

## 12. INV-7 Long-only with cash behaviour (CON-012)

**The idea.** No margin, no short selling, no options, no leverage. Buys use settled cash only.

**Why it matters here.** This is the Shariah rule from section 2 made mechanical, and it has a wrinkle the build plan records: the broker (Alpaca) offers no cash accounts, every account is a margin-type account, and under $2,000 of equity it has 1x buying power and may trade on unsettled proceeds. So the system must enforce cash behaviour itself, and whether a 1x margin-type account is acceptable at all is a question for the owner's scholar (task P5-02). Alpaca's own pages, read on 2026-11-29 and quoted in `docs/API_NOTES.md`, confirm these account facts: "No, we do not offer cash accounts. All accounts are set up as margin accounts", and accounts under $2,000 are "restricted to 1x buying power".

**How this project does it.** Two placeholders, both owned by Phase 2: T-LONG-1 (no order can make a position negative or push gross exposure over 100%, P2-07) and T-SETTLE-1 (no buy needs unsettled cash, so a rotation takes two sessions, P2-08). The `max_gross_exposure: 1.00` line above is the configured ceiling. The plan also asks that start-up assert the broker account has shorting off and a margin multiplier of 1. That check is built since commit e78276a: `assert_account_safe` in `src/ht/broker/base.py`, with its own invariant test in `tests/invariants/test_broker_account.py`. It refuses the paper account as it stands today, which Alpaca creates with 4x margin and shorting on (`docs/API_NOTES.md`, finding 9), so the owner changes those two settings before paper orders are enabled (P4-15). [Chapter 06](06-the-broker-and-the-service-checks.md), section 6, teaches the check and what a margin multiplier is.

**What goes wrong without it.** A sell order sized from stale positions turns a holding negative, which is a short position. A buy funded from this morning's sale uses unsettled cash, which is, in effect, a loan.

## 13. INV-8 Real-time in and daily out (CON-013)

**The idea.** News and prices stream in continuously, but the system rebalances once a day and only runs risk checks intraday. The intraday job can cancel orders, block buys and trip the kill switch. It submits no orders. Forced sells go out in the next daily trade window.

**Why it matters here.** The build plan gives three reasons: free data is partial (the free real-time feed is one venue), a $10 account cannot support intraday trading costs, and intraday edges need infrastructure this project does not have. Daily decisions also make replay and reconciliation tractable.

**How this project does it.** The placeholder is short.

`tests/invariants/test_placeholders.py`, function `test_intra_1_intraday_risk_job_submits_no_orders`:

```python
@not_yet("P4-06")
def test_intra_1_intraday_risk_job_submits_no_orders() -> None:
    """T-INTRA-1: the intraday risk job submits no orders (INV-8)."""
    raise AssertionError("no jobs yet")
```

The stream itself is part of `ingest/` (Phase 1), and the schedule is `ops/` (P4-06). Both are docstrings today.

**What goes wrong without it.** An intraday job that can both detect a problem and trade on it will, one day, trade on a false alarm from a stale quote. Splitting detection (any time) from trading (one window) keeps the blast radius small.

## 14. The gates A to D (CON-014)

A gate is a checkpoint with pass criteria written down before anything is measured, measured net of costs on data the model never saw, against the halal ETF benchmark. Only the owner signs, by committing a file `docs/gates/<gate>.signoff`, and the next phase stays blocked until that file exists. Gate A (data audit) asks whether the store is honest: the look-ahead harness passes, price coverage is at least 99%, and our computed historical halal screen agrees with the live screener within stated tolerances. Gate B (backtest) asks whether there is an edge: active return beats the benchmark, the best baseline and the policy portfolio with a bootstrap interval excluding zero, rank IC above 0.02 and stable across years, deflated Sharpe above 0.9, probability of backtest overfitting below 0.3, and a locked holdout no more than 50% worse. Gate C (paper) asks whether the system runs honestly for at least 13 weeks: not materially below the benchmark, drawdown within the benchmark's plus 5 points, zero risk-rule breaches, zero unreconciled orders. Gate D (live micro) asks, after at least 13 weeks with real money, whether live fills stayed within the cost budget and no operational incident occurred. A failed gate follows its "if it fails" rule and never moves forward. The plan is also honest about what the gates cannot prove: 13 weeks cannot separate skill from luck, so Gates C and D prove safe and honest operation, and only a long forward record shows profit. The full definitions are in `docs/adr/0003-gate-definitions.md`, approved by the owner on 2026-12-02 (D-12; a threshold change now needs a new ADR, made before the gate is measured), and chapter 04 explains the ADR process around them.

## 15. Roles to packages and the repository map (CON-015)

### 15.1 The idea

A real trading desk has a data engineer, a quant researcher, an ML engineer, a compliance officer, a portfolio manager, a risk manager, an execution trader and an operations engineer. This project has one owner and one Python package per role, so that each kind of decision lives in one place and the import contracts can say which places may talk to which.

### 15.2 The map

The build plan's role table, joined to the docstring each package carries in its `__init__.py`:

| Role | Packages | What the docstring says it will hold |
|---|---|---|
| Data engineer | `ingest/`, `store/` | Feeds into the store (bars, quotes, corporate actions, assets and listings, news, EDGAR, FRED, ETF holdings). The point-in-time store: every row records when it became knowable, and `asof(t)` returns only what was knowable before t |
| Quant researcher | `features/`, `labels/`, `registry/` | Feature families that read tables only through `store.asof`. Forward labels, residual ranks, triple-barrier labels, sample weights, benchmark series. Experiment registry, champion promotion rule, shadow ledgers |
| ML engineer | `models/`, `validation/`, `backtest/` | The model ladder from baselines to the ranker, challengers and the sizing agent. Walk-forward splits, purging, metrics, deflated Sharpe, PBO, the locked holdout, gate calibration. An event-driven backtester that calls the same portfolio, risk and execution code as live |
| Shariah compliance | `halal/`, `universe/` | The standard and its ratios, the historical and live screeners, the buy gate, purification. The investable universe for any date: ETF core, screened stocks, new-listing discovery |
| Portfolio manager | `portfolio/` | Target weights: ETF core sleeves, satellite stocks, drift rules |
| Risk manager | `risk/` | Hard limits, drawdown breaker, kill switch and the validator, the only caller of `broker.submit` |
| Execution trader | `broker/`, `execution/`, `ledger/` | The Broker interface (simulated, Alpaca, IBKR as fallback). Intents, orders, reconciliation and settlement. Daily ledgers and performance against the benchmark |
| MLOps / SRE | `ops/` | Jobs, schedule, monitoring, alerts, dead-man check, dashboard, reports |
| (no role in the plan's table) | `core/`, `nlp/`, `llm/` | Shared foundations that import nothing else from `ht`. Local NLP models and the Claude news extractor. Every Claude call: client, budget, sanity check, weekly review, theme radar. Neither `nlp/` nor `llm/` imports broker or execution |

Of these 19 packages, four have code today: `core/` (8 modules), `store/` (5 modules), `broker/` (4 modules) and `ops/` (3 modules). The other 15 are a docstring each.

`broker/` is the newest and is no longer only a docstring. Since commit e78276a it holds the `Broker` interface with its value types and the account safety check (`src/ht/broker/base.py`), a simulated broker that answers reads (`src/ht/broker/sim.py`), a read-only Alpaca client (`src/ht/broker/alpaca.py`) and the calendar cross-check (`src/ht/broker/checks.py`). The IBKR fallback named in its docstring is not built; the plan builds it only if Alpaca live turns out to be unavailable to the owner (P4-17). `ops/` gained `src/ht/ops/reach.py`, the service checks behind `ht doctor`. [Chapter 06](06-the-broker-and-the-service-checks.md) teaches both.

### 15.3 Repository map

What is in the repository at the commit this chapter was checked against:

```
Halal-Trading-ML-Model/
  README.md  pyproject.toml  uv.lock  Makefile  .env.example
  .pre-commit-config.yaml  .importlinter  .python-version
  config/
    base.yaml  paper.yaml  live.yaml  risk.yaml  costs.yaml  universe.yaml
    profiles/   standard.yaml  micro.yaml
    vocab/      themes_v1.yaml
  src/ht/
    __init__.py  cli.py
    core/       config.py  clock.py  calendar.py  types.py  ids.py  logging.py
                guard.py  sshsig.py
    store/      pit.py  schemas.py  writer.py  asof.py  securities.py
    broker/     base.py  sim.py  alpaca.py  checks.py
    ops/        alerts.py  deadman.py  reach.py
    (15 more packages, each an __init__.py with a docstring)
  tests/
    unit/        one test file per core module, plus test_store.py, test_store_property.py,
                 test_alerts.py, test_cli.py, test_broker.py and test_reach.py
    invariants/  conftest.py  test_arch.py  test_live_guard.py  test_broker_account.py
                 test_placeholders.py
    integration/ test_alpaca_paper.py (marked paper)   fixtures/ (empty)
  docs/
    PROGRESS.md  API_NOTES.md  runbook.md  decisions-taken-for-the-owner.md
    adr/     0000 template, 0001 identity and tooling, 0002 live guard, 0003 gate definitions,
             0004 broker interface and reachability
    gates/   README.md       reviews/ (empty)
  data/      (gitignored; created on first write)
```

The build plan's layout also lists `config/prompts/` and about 90 module files that do not exist yet; they arrive with their tasks. There is deliberately no `.github/workflows/` folder: checks run locally through `make check` and the pre-commit hook (chapter 04).

## 16. Where the project stands

The project is at the end of Phase 0 (setup) as of 2 December 2026. `docs/PROGRESS.md` is the task log, one row per task.

Two dates explain how the decisions were made. On 2026-11-29 the owner delegated his pending decisions while he was away ("no harmful decisions, nothing that costs, no real money involved"); each one taken under that delegation was recorded with its alternatives in `docs/decisions-taken-for-the-owner.md` as D-01 to D-17. On 2026-12-02 the owner reviewed that file and approved D-01 to D-17, and the delegation ended with that review: new owner decisions are asked of him again. The section "Owner review, 2026-12-02" at the end of the file quotes his message and lists what it changed. D-03 stays conservative (no scholar or body is named yet, and names the screen cannot settle stay `doubtful` and excluded). D-08 named Telegram as the alert channel; in practice the owner set up a Slack webhook, which the alert code already supports. `owner_approved` is `true` in `config/universe.yaml`. Live Claude calls wait by his choice: the Claude client is built against a mock and no `ANTHROPIC_API_KEY` is set. He also added the keys the build environment had been missing.

| Task | What it is | Status |
|---|---|---|
| P0-01 | Owner decisions: standard, benchmark, horizon, hosting, budget, alert channel | done (D-01 to D-09, approved by the owner on 2026-12-02) |
| P0-02 | Keys and repository access | done, except `ANTHROPIC_API_KEY` and `HALAL_API_KEY`, left out by the owner's choice |
| P0-03 | Owner task: live-broker account opening and funding route | waiting on the owner; it blocks nothing yet |
| P0-04 | Repository, tooling, Makefile, README, ADR template | done |
| P0-05 | `core/`: config, clock, calendar, logging, IDs, live guard; T-LIVE-1 | done |
| P0-06 | API verification spike, recorded in `docs/API_NOTES.md` | done except the open items it lists: documentation read on 2026-11-29, live calls made on 2026-12-02, thirteen findings |
| P0-07 | ETF allow-list and prohibited-business list | done on the free path, `owner_approved: true` |
| P0-08 | `store/`: schemas, writer, as-of reads, dated symbols, the as-of property test | done |
| P0-09 | `broker/`: the interface, the simulated skeleton, the read-only Alpaca client, the calendar cross-check | done (e78276a); order handling is P2-08 and P4-01 |
| P0-10 | Import contracts, T-ARCH-1, and all other invariant tests as strict placeholders | done |
| P0-11 | Alerts, dead-man check, `ht doctor` with service checks | done, with one criterion for the owner to confirm: that the test alert reached his phone |
| P0-12 | Gate definitions ADR | done (ADR-0003, approved by the owner on 2026-12-02) |

Two findings from the live calls wait for the owner, and both are in [chapter 05](05-bugs-and-known-gaps.md). The first is a stop-and-ask item: the broker's news feed is not the Benzinga archive the build plan expected. It has no article before 2026-04-29, and its source is `fiscal.ai` (`docs/API_NOTES.md`, finding 3; section 8 above; GAP-009). The second: the paper account is a 4x margin account with shorting on, which the INV-7 check refuses, so its two settings must change before paper orders are enabled (finding 9; GAP-010).

Phase 1 has not started. P0-06, P0-08 and P0-09 are done, so `docs/PROGRESS.md` lists the tasks that can begin: P1-01 to P1-03, P1-06, P1-07, and P1-14 against a mock client. P1-04 backfills news from 2026-04-29 only, and P3-01 waits for the owner's decision on the news archive.

Five configuration values are still `TBD` (`ht doctor` lists them): the holdout dates (P2-01), two cost-model values (P2-03) and the regulatory fee table (P0-06, because the broker publishes the rates in its fee schedule, not in its documentation). The `clean_from` dates and the ETF index names were `TBD-P0-06` until commit 85d1828 filled them from the official pages (`docs/API_NOTES.md`). The loader refuses to run a job that needs one, which is the point of the marker (chapter 03).

At commit `0a03bda`, `uv run pytest` reports 112 passed, 4 deselected and 26 xfailed: every unit test and the 22 invariant tests pass, the 26 strict placeholders are expected failures, and the 4 deselected tests are the ones that read the real paper account, run separately with `make test-paper` ([chapter 06](06-the-broker-and-the-service-checks.md), section 17). Earlier in Phase 0, one commit before `c4b787e`, the as-of property test failed on a case where two rows for `sec-a` with the same key, version and `known_at` came back in a different order from two stores holding the same facts; the fix made the last tie-break a hash of the whole row. Chapter 05 tells that bug's story.

## Where the docs and the code differ

> **Docs and code differ, nearly closed.** The build plan's command table says `ht doctor` "fails on a sandbox screener key" and checks every external service. Since commit 85d1828 the code (`src/ht/cli.py`, function `cmd_doctor`) fails when `HALAL_API_KEY` starts with `sandbox-`, the prefix Zoya documents (D-17). Since commit e78276a it also makes one read of the broker account, the broker clock, a quote, the broker calendar, FRED and EDGAR (`src/ht/ops/reach.py`). The halal screener and the Claude API are not contacted yet; their checks arrive with their clients (P1-09 and P1-14).

> **Docs and code differ.** The build plan describes the news source as Alpaca's Benzinga feed, "since 2015", at about 130 articles a day. The live calls of 2026-12-02 (`docs/API_NOTES.md`, finding 3) found an archive that starts on 2026-04-29, the source `fiscal.ai`, and about 1,500 articles a day. No news code exists yet, so nothing runs on the wrong assumption; the plan for historical news features waits for the owner's decision (GAP-009).

> **Docs and code differ.** The build plan's role table names eight roles and 16 packages. The code has 19 packages: `core/`, `nlp/` and `llm/` have no role in the table. Their docstrings in `src/ht/core/__init__.py`, `src/ht/nlp/__init__.py` and `src/ht/llm/__init__.py` define them.

> **Docs and code differ.** `README.md` says each of the eight invariants "is enforced by code and a test". Today T-ARCH-1, T-LIVE-1 and the broker account test pass, and 26 are strict expected-fail placeholders in `tests/invariants/test_placeholders.py`. The README describes the design; the placeholders describe the state.

> **Docs and code differ, partly closed.** The build plan's INV-7 row says start-up asserts the broker account has shorting off and a margin multiplier of 1. Since commit e78276a the assertion exists (`assert_account_safe` in `src/ht/broker/base.py`) and is tested. It is not yet run at any start-up, because there is no trading job to start: today `ht doctor` runs it and reports an unsafe account as a warning (ADR-0004; [chapter 06](06-the-broker-and-the-service-checks.md), sections 6 and 16).

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-001 | The problem and the owner: a learning project with about $10 at stake after a paper phase | [Section 1](#1-the-problem-and-the-owner-con-001) |
| CON-002 | Halal at the project level: long-only, no margin or shorting or options, screened stocks plus halal ETFs | [Section 2](#2-what-halal-means-at-the-level-of-this-project-con-002) |
| CON-003 | The benchmark (a passively held halal ETF, SPUS for gates) and the honest odds | [Section 3](#3-the-benchmark-and-the-honest-odds-con-003) |
| CON-004 | One planned trading day: stream, prepare, decide, trade, risk_monitor, close_out | [Section 4](#4-one-planned-trading-day-from-end-to-end-con-004) |
| CON-005 | Invariants as design philosophy, enforced by code and tests, with strict placeholders | [Section 5](#5-invariants-as-the-design-philosophy-con-005) |
| CON-006 | INV-1 The market is the judge | [Section 6](#6-inv-1-the-market-is-the-judge-con-006) |
| CON-007 | INV-2 Point-in-time everything | [Section 7](#7-inv-2-point-in-time-everything-con-007) |
| CON-008 | INV-3 No LLM look-ahead | [Section 8](#8-inv-3-no-llm-look-ahead-con-008) |
| CON-009 | INV-4 Simple before advanced | [Section 9](#9-inv-4-simple-before-advanced-con-009) |
| CON-010 | INV-5 One code path | [Section 10](#10-inv-5-one-code-path-con-010) |
| CON-011 | INV-6 Hard rules beat judgement | [Section 11](#11-inv-6-hard-rules-beat-judgement-con-011) |
| CON-012 | INV-7 Long-only with cash behaviour | [Section 12](#12-inv-7-long-only-with-cash-behaviour-con-012) |
| CON-013 | INV-8 Real-time in and daily out | [Section 13](#13-inv-8-real-time-in-and-daily-out-con-013) |
| CON-014 | The gates A to D | [Section 14](#14-the-gates-a-to-d-con-014) |
| CON-015 | Roles to packages and the repository map | [Section 15](#15-roles-to-packages-and-the-repository-map-con-015) |

## Check your understanding

1. The backtest shows a 14% annual return. Why is that, on its own, not a success for this project, and what two further facts would you need?
2. A correction to the 2 January 2024 bar for `sec-a` arrives on 5 January with close 10.5. What does `asof` return for a decision at 09:00 on 3 January, and which test proves it?
3. Why does the micro profile for the $10 account live under `profile` rather than under `mode`, and which invariant does that serve?
4. Someone adds `from ht.broker import alpaca` to a module under `src/ht/llm/`. Which part of the system catches this, and before the code ever runs?
5. The `risk_monitor` job notices at 11:00 that a holding's halal verdict has turned `non_compliant`. What may it do, and what must wait? Which invariant says so?
6. What would be wrong with marking the 26 placeholder tests `skip` instead of `xfail(strict=True)`?

<details>
<summary>Answers</summary>

1. Success is defined against the benchmark (a passively held halal ETF, SPUS for gate statistics, `config/base.yaml`): the system must beat it after costs with no worse drawdown. You would need the benchmark's return over the same period and the system's maximum drawdown against the benchmark's. Section 3 and `docs/adr/0003-gate-definitions.md` (Gate B).
2. It returns the original row with close 10.0 and version 1, because the correction's `known_at` (5 January) is not before the decision time. `tests/unit/test_store.py`, `test_correction_is_seen_only_from_its_own_known_at`, proves the same rule with `sec-a`, reading one day and four days after the first write.
3. INV-5, one code path. Mode (paper or live) changes only keys and the live guard; the profile changes portfolio and risk values. Keeping them independent means the micro values can be run and proven on paper first (`src/ht/core/types.py`, class `Profile`; `config/profiles/micro.yaml`).
4. The import-linter contract `llm-and-nlp-never-reach-the-broker` in `.importlinter`, run by `make lint` and asserted again by T-ARCH-1 in `tests/invariants/test_arch.py`. The pre-commit hook runs `make check`, so the push is refused before anything executes.
5. It may block further buys of that name, alert the owner, and if needed trip the kill switch. The sell must wait for the next daily trade window, because the intraday job submits no orders (INV-8, T-INTRA-1, placeholder owned by P4-06). INV-6 says the sell will then pass the gate.
6. A skipped test stays skipped forever and nobody notices. A strict expected failure turns red the day the behaviour arrives and the marker is still there, so the placeholder must be replaced by a real test in the same commit (`tests/invariants/conftest.py`, `not_yet`; working rule 4 in the build plan).

</details>
