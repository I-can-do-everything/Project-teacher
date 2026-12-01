# Part E. Portfolio, risk, execution, operations and going live

(checked 2026-12-01)

This is the part where mistakes cost money. Everything before it produced a
ranking. This part turns a ranking into weights, weights into orders, orders
into fills, fills into a ledger, and the whole loop into something that runs
every trading day at 09:35 New York time while I am asleep or at dinner in
Pakistan. It also teaches me the rules that no model and no language model
may override, how I will know the system is alive, how I will know it is
honest, and how I will decide to put real money behind it, or not.

The build plan sections I serve here are C1 to C8 (portfolio, risk,
execution), D4, D5 and D7 (the weekly review and the sanity check as they
touch orders), E1 to E7 (operations), the tasks P2-06 to P2-08 and P4-06 to
P4-20, and Phases 5 and 6. The repository already holds the foundations I
build on: `src/ht/core/clock.py`, `src/ht/core/calendar.py`,
`src/ht/core/ids.py`, `src/ht/core/logging.py`, `src/ht/core/guard.py`,
`src/ht/core/sshsig.py`, `src/ht/ops/alerts.py`, `src/ht/ops/deadman.py`
and `src/ht/cli.py`. The packages `portfolio/`, `risk/`, `execution/`,
`broker/`, `ledger/` and most of `ops/` are empty `__init__.py` files
today. By the end of this part I can write every one of them and defend it.

Where the teaching folder already explains a thing, I link the chapter and
add only what it lacks. Chapter 03 (`docs/learn/03-configuration-clock-and-the-live-guard.md`)
covers the clock, the calendar, deterministic ids, redaction, the live guard,
alerts and the dead-man ping. Chapter 01 section 4
(`docs/learn/01-the-big-picture.md`) walks the planned trading day that the
closing step of this part revisits.

Two paid books are named once each below, marked "Paid, optional". Nothing
else in this part costs money.

---

### E1. Core-satellite construction and the arithmetic of weights

**What I will learn.** A portfolio is a vector of weights that sums to one.
Ours has three parts: an ETF core split into five sleeves, a satellite of
model-picked stocks, and cash. I will learn how bands (a minimum and a
maximum per sleeve) constrain that vector, what a band midpoint is, why cash
sits outside the core, and how to check by hand that any set of targets is
feasible before code ever sees it.

**Why the system needs it.** Module C1 of the build plan defines
`portfolio/construct.py`: core plus satellite plus cash equals 100%, with US
core 30 to 50%, international 0 to 15%, sukuk 0 to 15%, real estate and tech
0 to 5% each, satellite 0 to 50%, cash 0 to 30%. Until the regime model
exists (B6, P3-05), sleeve weights are the band midpoints (P2-06). The bands
already live in `config/base.yaml` and are validated by the domain checks in
`src/ht/core/config.py` (chapter 03, section 3). The output is one `targets`
row per security with reason codes.

**Resources (free).**
- [Video] Lecture 16: Portfolio Management, MIT 18.S096 Topics in Mathematics with Applications in Finance (MIT OpenCourseWare), 80 minutes: https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/resources/lecture-16-portfolio-management/
- [Course] Portfolio Management lecture notes, MIT 18.S096 (MIT OpenCourseWare), 1 hour to read beside the video: https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/resources/mit18_s096f13_lecnote16/
- [Docs] `docs/learn/01-the-big-picture.md`, section 2 (what halal means for the portfolio) and `docs/learn/03-configuration-clock-and-the-live-guard.md`, section 3 (the band checks), 40 minutes.
- Paid, optional: Grinold and Kahn, Active Portfolio Management, the standard reference for active weights against a benchmark. Not needed to pass this step.

**Do this.**
1. Read the `portfolio` block of `config/base.yaml` and write out the midpoint of every sleeve by hand. Check that the midpoints of the five sleeves sum to a number inside the `etf_core` band. Write down what happens to the sum if I use the top of every band instead, and why the config checks in `src/ht/core/config.py` must reject that.
2. On paper, build one full target vector for a day: five sleeves at midpoints, eight satellite stocks, and cash. Make it sum to exactly 1.0. Then make a second one in which a 2% stock is added from zero and say which other weights had to give way.
3. Write `tests/unit/test_construct_targets.py` as a specification before the module exists: a test that every target vector sums to one within 1e-9, that every sleeve is inside its band, that the satellite has at most `satellite_max_names` names, and that cash is never negative. Mark it with the xfail-until-P2-06 pattern used in `tests/invariants/test_placeholders.py` (chapter 04, section 13).
4. Define the `reason_codes` vocabulary for a `targets` row: at least `midpoint_sleeve`, `score_rank`, `entry_from_zero`, `exit_to_zero`, `forced_sell_halal`, `cap_trim`, `drawdown_action`. Record it as a draft ADR in my own notes, not yet in `docs/adr/`.

**I am done when.** I can take any proposed target vector and say in under a minute whether it is feasible under the bands, and why. My specification test exists and is red for the right reason.

---

### E2. Volatility-scaled sizing from scores

**What I will learn.** A ranker's scores have no fixed scale, so I cannot
turn a score into a dollar amount directly. I will learn the two-step rule
the build plan uses: convert each score to a percentile within the day, keep
only the part above the median, and divide by the stock's volatility so that
every position carries roughly the same risk. I will learn why dividing by
volatility is a form of risk parity, and what it does to turnover when
volatility changes.

**Why the system needs it.** Module B7 of the build plan: a stock's weight is
proportional to (score percentile minus 0.5, floored at zero) divided by
volatility, over the top names. C1 applies this inside the satellite. Task
P2-06 implements it. The meta-labeler (B7) may only scale a position down,
and the regime model (B6) scales total stock exposure, never into shorts.

**Resources (free).**
- [Paper] Volatility Managed Portfolios, Moreira and Muir, NBER Working Paper 22208, 2 hours for the abstract, introduction and the figures: https://www.nber.org/papers/w22208
- [Video] Lecture 14: Portfolio Theory, MIT 18.S096 (MIT OpenCourseWare), the first half on variance and diversification, 45 minutes: https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/resources/lecture-14-portfolio-theory/
- [Docs] pandas Time series / date functionality, for rolling windows and business-day resampling, 45 minutes: https://pandas.pydata.org/docs/user_guide/timeseries.html

**Do this.**
1. With ten made-up scores and ten made-up 20-day volatilities, compute the sizing rule by hand: percentile, minus 0.5, floor at zero, divide by volatility, normalise to the satellite weight. Check that exactly the names below the median get zero.
2. Write `size_satellite(scores, vols, satellite_weight, max_names)` as a pure function in a scratch file with three tests: weights are non-negative, they sum to `satellite_weight` when at least one name is above the median, and doubling every volatility leaves the weights unchanged.
3. Add a cap step after sizing: no single name above `max_single_stock` from `config/risk.yaml` (8%). Decide and document what happens to the excess (I propose redistributing it pro rata, then re-checking the cap, at most three passes).
4. Measure what happens when volatility doubles for one name between two days with identical scores: compute the implied trade, and relate it to the drift thresholds I will learn in E3.

**I am done when.** My sizing function passes its tests, I can state the rule from memory, and I can explain why a stock at the 90th percentile with twice the volatility of a stock at the 70th percentile may receive a smaller weight.

---

### E3. Drift thresholds, minimum hold, turnover and why entries and exits are exempt

**What I will learn.** Targets are recomputed daily but trading every change
would bleed costs. I will learn the drift rule (trade only when the gap to
target is large enough), the minimum hold (do not sell what I bought five
sessions ago), the daily turnover cap, and the exemption that makes it all
work: a buy from zero, a sale to zero and any forced sell ignore the
thresholds. I will learn why a system without that exemption could never
open a 2% position.

**Why the system needs it.** C1 of the build plan: resize an ETF sleeve only
if it is more than 2 points off target; resize a held stock only if it is off
by more than a quarter of its target with a floor of half a point; minimum
hold of 5 trading days. C2 adds a 25% daily turnover cap with forced sells
exempt. P2-06's done-when: targets respect bands, minimum hold and drift
rules, and entries and exits are exempt. T-PREC-1 (P2-07) proves forced sells
go through despite all four soft rules.

**Resources (free).**
- [Paper] Dynamic Trading with Predictable Returns and Transaction Costs, Garleanu and Pedersen, NBER Working Paper 15205, 1.5 hours for the introduction and the "aim in front of the target" idea: https://www.nber.org/papers/w15205
- [Course] Portfolio Management lecture notes, MIT 18.S096, the sections on rebalancing and tracking, 45 minutes: https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/resources/mit18_s096f13_lecnote16/
- [Docs] Hypothesis Quickstart, for the property tests I will write here, 45 minutes: https://hypothesis.readthedocs.io/en/latest/quickstart.html

**Do this.**
1. Evaluate `stock_resize_threshold: max(0.005, 0.25 * target)` by hand for targets of 1%, 2%, 4% and 8%. Write the four thresholds in a table and note at which target the floor stops mattering.
2. Simulate 20 days of a held stock whose target wanders around 3% in a spreadsheet or a short script. Count trades with and without the drift rule. Then count again with a 5-day minimum hold. Record the three turnover numbers.
3. Write a property test with hypothesis: for any current weight and any target, if the current weight is zero and the target is positive, or the target is zero and the current weight is positive, the rule produces a trade regardless of the thresholds. This is the specification of "entries and exits always trade".
4. Write down the precedence I expect between the turnover cap and the minimum hold when the order list is too long: which orders are dropped first, and why forced sells never are. Keep it for E7, where precedence becomes code.

**I am done when.** I can state all four soft rules and the exemption without notes, my property test passes against my scratch implementation, and I can say why a 2% position could never be opened without the exemption.

---

### E4. Mean-variance optimisation and why it is fragile

**What I will learn.** The classical answer to "what weights" is to maximise
expected return for a given variance using a covariance matrix. I will learn
the mathematics of the minimum-variance portfolio, how the inverse of a
covariance matrix amplifies estimation error, and why a small change in
inputs can flip the weights. This is the reason the build plan starts with
rules and treats optimisers as later challengers.

**Why the system needs it.** C1: "Optimiser later: start with these rules.
Later, `optimiser.py` tests mean-variance with a turnover penalty, or
hierarchical risk parity, as challengers." P6-02 runs those challengers on
shadow ledgers after Gate D. I need to understand what I am declining to use
in v1, and why.

**Resources (free).**
- [Video] Lecture 14: Portfolio Theory, MIT 18.S096 (MIT OpenCourseWare), the second half on the efficient frontier and the minimum-variance solution, 45 minutes: https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/resources/lecture-14-portfolio-theory/
- [Course] Portfolio Theory lecture notes, MIT 18.S096 (MIT OpenCourseWare), 1.5 hours to work the derivation: https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/resources/mit18_s096f13_lecnote14/
- [Paper] Nonlinear shrinkage estimation of large-dimensional covariance matrices, Ledoit and Wolf, arXiv 1207.5322, 1 hour for the introduction only, to see why the sample covariance is the problem: https://arxiv.org/abs/1207.5322
- [Paper] An updated review of (sub-)optimal diversification models, arXiv 1811.08255, 1.5 hours; it compares equal weight, minimum variance, risk parity and hierarchical methods out of sample: https://arxiv.org/abs/1811.08255

**Do this.**
1. Derive the minimum-variance weights w = C^-1 1 / (1' C^-1 1) on paper from the lecture notes, for three assets. Compute them with numpy for three ETFs using daily returns from a small CSV I build from the store once P1-01 lands, or from made-up returns before then.
2. Perturb one covariance entry by 5% and recompute. Record how far the weights move. Then do it with twenty assets and one year of data. Write one paragraph on what I saw.
3. Compare three portfolios on the same data: equal weight, inverse volatility (the E2 rule applied to ETFs) and minimum variance. Report realised volatility of each over the next quarter of the data. Note which one needed the most turnover.
4. Write the ADR skeleton for `optimiser.py` as a challenger: the turnover penalty term, the shadow-ledger requirement from E3 of the build plan, and the promotion rule it must satisfy (ADR-0003, "Promotion thresholds").

**I am done when.** I can derive the minimum-variance weights, I have seen weights swing on a small input change with my own numbers, and I can explain in two sentences why the build plan uses rules first.

---

### E5. Hierarchical risk parity

**What I will learn.** Hierarchical risk parity (HRP) avoids inverting the
covariance matrix. It clusters assets by correlation, orders them so similar
assets sit together, and splits weight down the tree by inverse cluster
variance. I will learn the three stages (tree clustering, quasi-diagonal
ordering, recursive bisection), run the author's reference code, and
understand why it is more stable out of sample than mean-variance.

**Why the system needs it.** C1 and P6-02 name HRP as an optimiser challenger
once Gate D is passed. It is also the clearest worked example of "simple and
stable beats optimal and fragile", which is the spirit of INV-4.

**Resources (free).**
- [Paper] Publications page, Marcos López de Prado (quantresearch.org), find the entries "Overcoming Markowitz's Instability with the Help of Hierarchical Risk Parity (HRP): Theoretical Evidence" and the HRP abstract, 45 minutes: https://www.quantresearch.org/Publications.htm
- [Tool] HRP.py, reference implementation of hierarchical risk parity, Marcos López de Prado (quantresearch.org), 2 hours to read and run: https://www.quantresearch.org/HRP.py.txt
- [Tool] HRP_MC.py, the Monte Carlo comparison of HRP against inverse variance and the critical line algorithm, same author, 1 hour: https://www.quantresearch.org/HRP_MC.py.txt
- [Course] Lectures page, Marcos López de Prado (quantresearch.org), the "Machine Learning Asset Allocation" lecture abstract on clustering approaches, 20 minutes: https://www.quantresearch.org/Lectures.htm
- Paid, optional: López de Prado, Advances in Financial Machine Learning, chapter 16, which walks the same code. Not needed to pass this step.

**Do this.**
1. Read `HRP.py` line by line and annotate every function in my own words: `getIVP`, `getClusterVar`, `getQuasiDiag`, `getRecBipart`, `correlDist`. Draw the dendrogram it produces for its generated data.
2. Run `HRP.py` unchanged (it needs `scipy`, `pandas`, `matplotlib`). Then feed it the same ETF returns I used in E4 and compare its weights to the minimum-variance and inverse-volatility weights.
3. Run `HRP_MC.py` and reproduce its finding that HRP's out-of-sample variance is lower than the critical line algorithm's. Record the three numbers it prints.
4. Write the plan for `optimiser.py`'s HRP challenger: inputs (returns through `store.asof` only), the covariance window, how the result maps onto the sleeve bands from E1 (HRP weights must still be clipped to the bands), and the shadow-ledger test from E3 of the build plan.

**I am done when.** I can explain the three stages of HRP without notes, I have run both reference scripts, and I can say what the bands do to an unconstrained HRP result.

---

### E6. Risk limits as code: caps, gross exposure and long-only

**What I will learn.** Every row of the hard-limits table in C2 is a function
that takes targets or orders and returns trimmed targets, blocked orders or
an action. I will learn the difference between a limit that trims at the
next rebalance, one that blocks new buys, and one that is a hard block, and
why a long-only cash-behaviour rule means "no order may make a position
negative or push gross exposure above 100%". I will learn to write one test
per row, which is what T-RISK-* means.

**Why the system needs it.** INV-6 (hard rules beat judgement) and INV-7
(long-only, cash behaviour). C2 lists the limits; `config/risk.yaml` holds
the values; `risk/limits.py` applies caps to targets; `risk/validator.py` is
the only caller of `broker.submit` (T-ARCH-1, already enforced in
`tests/invariants/test_arch.py`). T-RISK-* and T-LONG-1 are owned by P2-07.
The broker has no cash accounts and the system enforces cash behaviour
itself (build plan, "INV-7 and the broker"; `docs/API_NOTES.md`).

**Resources (free).**
- [Docs] `docs/learn/01-the-big-picture.md`, sections 11 and 12 (INV-6 and INV-7), 30 minutes.
- [Standard] Cash Account, Investor.gov glossary (SEC), 15 minutes, for what a cash account is and why I emulate one: https://www.investor.gov/introduction-investing/investing-basics/glossary/cash-account
- [Docs] Can I have a cash account with Alpaca?, Alpaca Support, 10 minutes: https://alpaca.markets/support/alpaca-cash-accounts
- [Docs] Margin and Short Selling, Alpaca, 30 minutes, to know exactly what the account could do if the code let it: https://docs.alpaca.markets/docs/margin-and-short-selling
- [Docs] Get Account Configurations, Alpaca API reference, 20 minutes, for `no_shorting` and `max_margin_multiplier`: https://docs.alpaca.markets/reference/getaccountconfig-1
- [Standard] Frequent Intraday Trading: Understanding the Basics, FINRA, 20 minutes, for the pattern-day-trading rules a daily rebalancer stays clear of: https://www.finra.org/investors/investing/investment-products/stocks/day-trading

**Do this.**
1. Copy the C2 limits table into a test matrix: for each row, the input that trips it, the expected action, and the module that owns it (`limits.py`, `breaker.py`, `kill_switch.py` or `validator.py`). This matrix is the plan for T-RISK-*.
2. Write `tests/unit/test_limits.py` as a specification: a 9% stock target is trimmed to 8%; satellite names in one sector summing to 35% are trimmed to 30%; a new listing at 3% is cut to 2% and a fourth new listing that would push the total over 10% is blocked; a target vector summing to 1.01 is rejected outright.
3. Write a hypothesis property test for T-LONG-1: for any positions, cash and order, the validator never accepts an order that makes a position negative or makes the sum of position values exceed equity. Use `tests/unit/test_store_property.py` as the model for structure.
4. Read `docs/API_NOTES.md`, section "Alpaca trading API", and write the start-up assertion the broker client must make (`no_shorting` true, `max_margin_multiplier` "1"), plus the test that it refuses otherwise (`test_broker_start_up_asserts_no_shorting_and_margin_multiplier_one` in `tests/invariants/test_placeholders.py`).

**I am done when.** My matrix has one row per limit with an owner and a test name, the T-LONG-1 property test is written, and I can say out loud why a sell that reduces a position is never rejected on halal grounds but a buy of a non-compliant name always is.

---

### E7. Breakers, precedence and the kill switch as a durable file

**What I will learn.** Some rules watch the account, not the order: the daily
loss breaker, the drawdown breaker and the kill switch. I will learn how
they interact through a fixed precedence (kill switch, halal sell, drawdown
actions, cap trims, daily-loss block, turnover cap, minimum hold, drift
thresholds), why the kill state must be a file on disk rather than a
variable in memory, how to write that file atomically, what triggers it
automatically, and why only a person at a server login may clear it.

**Why the system needs it.** C2: daily loss of -4% cancels open buys and
blocks new buys; drawdown of -10% halves the satellite; -20% goes to core
ETFs only and alerts me; the kill switch cancels everything and freezes.
Automatic triggers: 3 consecutive order errors, an unexplained
reconciliation difference, or a non-compliant buy reaching the validator.
Kill state is checked on every submit and every job start and a restart never
clears it. `ht kill`, `ht unfreeze` and `ht sell` exist as stubs in
`src/ht/cli.py`. T-PREC-1 and T-KILL-1 are owned by P2-07; the runbook
sections "Kill switch" and "Unfreeze" in `docs/runbook.md` wait for them.

**Resources (free).**
- [Docs] os, Python standard library, the entries for `os.replace` and `os.fsync`, 30 minutes, for an atomic write of the kill file: https://docs.python.org/3/library/os.html
- [Docs] pathlib, Python standard library, 30 minutes: https://docs.python.org/3/library/pathlib.html
- [Docs] fcntl, Python standard library, 20 minutes, for advisory locks when two jobs touch the same file: https://docs.python.org/3/library/fcntl.html
- [Docs] enum, Python standard library, 20 minutes, for a precedence enum whose order is the rule: https://docs.python.org/3/library/enum.html
- [Docs] Stateful tests, Hypothesis, 1 hour, for testing the kill switch as a state machine: https://hypothesis.readthedocs.io/en/latest/stateful.html
- [Book] Addressing Cascading Failures, Google SRE Book, 1 hour, for why a system fails safe and stops trying: https://sre.google/sre-book/addressing-cascading-failures/

**Do this.**
1. Write the precedence list from C2 as an `IntEnum` in a scratch module and a function `resolve(actions) -> ordered actions`. Then write T-PREC-1 as a test: a forced sell (halal, drawdown or cap trim) survives when the minimum hold, drift threshold, turnover cap and daily-loss block would all have stopped it.
2. Implement a `KillSwitch` class with `trip(reason)`, `is_tripped()`, `clear()` backed by a JSON file written to a temporary path and moved into place with `os.replace`. Test that `is_tripped()` is true after a simulated restart (a new instance pointing at the same path) and that `clear()` is the only way back.
3. Write a hypothesis stateful test: random sequences of `trip`, `restart`, `submit_attempt`, `clear`; the invariant is that no `submit_attempt` succeeds while the file exists.
4. Compute the breaker thresholds for a $10,000 paper account and for a $10 micro account: the dollar loss that trips -4%, -10% and -20%. Note that on $10 a single cent of regulatory fee is 0.1%, and write down what that does to the daily-loss number (see E11 and E12).
5. Read `docs/runbook.md` and draft the "Kill switch" and "Unfreeze" sections in full, including the sentence that the chat bot cannot clear it.

**I am done when.** My T-PREC-1 and stateful kill-switch tests pass against the scratch implementation, I can recite the precedence order, and I can explain "hard rules beat judgement" as: the model proposes, the validator disposes, and nothing above the validator can widen what it allows.

---

### E8. Order types, marketable limit orders, quote age and spread checks

**What I will learn.** A market order says "fill me at any price"; a limit
order says "fill me at this price or better"; a marketable limit order is a
limit set at or through the current quote, so it fills like a market order
but with a ceiling. I will learn bid, ask, midpoint and spread, how the
system prices a buy and a sell, why it skips a symbol when the quote is
stale, one-sided or too wide, and what "best execution" means for the broker.

**Why the system needs it.** C5: marketable limit orders with a band of about
plus or minus 0.5%, never plain market orders, time in force `day`. A buy
limit is the ask capped at midpoint times 1.005; a sell limit is the bid
floored at midpoint times 0.995. Skip if the quote is over 60 seconds old, a
side is missing, or the spread exceeds 0.5%. These numbers are the
`execution` block of `config/base.yaml`. Task P2-08 builds
`execution/orders.py`. The quote comes from `ingest/quotes.py` (A3).

**Resources (free).**
- [Standard] Types of Orders, Investor.gov (SEC), 20 minutes: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work/types-orders
- [Standard] Executing an Order, Investor.gov (SEC), 20 minutes, for where an order goes and what price improvement is: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work/executing-order
- [Standard] 5310. Best Execution and Interpositioning, FINRA rulebook, 30 minutes, for the broker's duty: https://www.finra.org/rules-guidance/rulebooks/finra-rules/5310
- [Docs] Placing Orders, Alpaca, 45 minutes, for order types, time in force and what `day` means for extended hours: https://docs.alpaca.markets/docs/orders-at-alpaca
- [Docs] Create an Order, Alpaca API reference, 30 minutes, for every field of `POST /v2/orders`: https://docs.alpaca.markets/reference/postorder
- [Docs] Latest quotes, Alpaca Market Data API reference, 20 minutes, for the fields `bp`, `ap`, `bs`, `as`, `t`: https://docs.alpaca.markets/reference/stocklatestquotes-1

**Do this.**
1. Take a quote with bid 100.00 and ask 100.10 and compute midpoint, spread as a fraction of midpoint, the buy limit and the sell limit under the C5 rules. Repeat with bid 100.00, ask 100.80 and show that the spread check skips the symbol.
2. Write `price_order(quote, side, now, cfg) -> Limit | Skip` as a pure function with tests for each skip reason (age, missing side, wide spread) and for both caps.
3. Read `docs/API_NOTES.md` on fractional and notional orders and list the three contradictions it records about fractional limit orders. Write the paper experiment that P0-06 says settles it, as a `paper`-marked test that P4-01 will run (see pytest markers in E13).
4. Read the `quotes` table definition in chapter 02 and note which columns `orders.py` must store at submission (bid and ask; see E12).

**I am done when.** I can price a buy and a sell from any quote in my head, name the three skip rules, and explain why the system never sends a plain market order even though a marketable limit almost always fills.

---

### E9. Trading windows, half-days and the two clocks

**What I will learn.** Orders may be submitted only inside a window computed
from the exchange calendar: not in the first 5 minutes after the open, not in
the last 10 minutes before the close, never after 10:30 for the `trade` job.
On a half-day the exchange closes early (the calendar gives the exact time;
exercise 1 lists the recent ones) and every window moves with it. I will
learn how `TradingCalendar` answers these questions in UTC, how the broker's
clock is cross-checked, and what to do when the two disagree by more than 2
seconds.

**Why the system needs it.** C5 "Window" and E2 of the build plan. `trade`
runs at 09:35 and never starts after 10:30; `close_out` runs 30 minutes
after the close, whatever time the calendar says the close is that day. T-HALFDAY-1 (P2-08) and T-SCHED-1
(P4-06) prove it. The code exists: `src/ht/core/calendar.py` gives
`session_open`, `session_close`, `is_early_close`, `minutes_after_open` and
`minutes_before_close`. The broker-calendar cross-check waits for P0-09
(chapter 05, GAP-005).

**Resources (free).**
- [Docs] `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 12 to 14 (the injectable clock, the XNYS calendar, `next_open_after`), 45 minutes.
- [Docs] zoneinfo, Python standard library, 30 minutes, for `ZoneInfo("America/New_York")` and why I never hard-code an offset: https://docs.python.org/3/library/zoneinfo.html
- [Docs] datetime, Python standard library, the sections on aware and naive objects, 45 minutes: https://docs.python.org/3/library/datetime.html
- [Docs] Get Market Clock, Alpaca API reference, 15 minutes, for `is_open`, `next_open`, `next_close`: https://docs.alpaca.markets/us/reference/clock-2

**Do this.**
1. In a Python shell, list every early close between 2019 and 2025 with `TradingCalendar.sessions_between` and `is_early_close`. Count them and name the holidays they sit next to.
2. Write `in_trade_window(ts, cal, cfg) -> bool` and test it at 09:34, 09:35, 10:30, 10:31 and at 12:49, 12:50, 12:51 on a half-day. Every input is an aware UTC datetime; a naive one must raise (see `ensure_utc` in `src/ht/core/clock.py`).
3. Write the broker clock cross-check as a function that takes our calendar's open and close and the broker clock's `next_open` and `next_close` and halts if they differ, plus the 2-second server-clock check from E2 of the build plan. Decide what "halt" does on each job (`prepare` refuses to run; `trade` refuses to submit).
4. Read `src/ht/core/calendar.py` `_check_range` and explain in one paragraph why a calendar that silently answers about a date outside its range is how half-day bugs hide.

**I am done when.** My window function passes the seven cases, I can explain in UTC what 09:35 New York means in January and in July, and I can say what the system does when the broker's clock and ours disagree.

---

### E10. Intents, idempotent client order ids, timeouts and adopting the broker's state

**What I will learn.** The most expensive bug in a trading system is a
doubled order. I will learn the pattern that prevents it: persist an intent
before any submit, derive the order id deterministically from the intent so
a retry carries the same id, treat a timeout as "unknown, go and look"
rather than "failed, try again", and on a duplicate rejection fetch the order
by its id and adopt the broker's state as truth. I will learn why a second
`decide` after submission has begun must be refused.

**Why the system needs it.** C5 "Intents and IDs": `intents.py` persists one
intent per account and security per session; the order id is
`ht-{mode}-{account}-{session_date}-{security_id}-{side}-a{attempt}`,
already implemented in `src/ht/core/ids.py` (`order_client_id`); on a
timeout or duplicate rejection, fetch by id and adopt the broker's state.
T-IDEM-1 (P2-08 against `SimBroker`, P4-01 against the paper account) proves
that replaying a run submits zero new orders, including after a timeout that
followed acceptance and after a second `decide`. The build plan says never to
call the broker's replace-order endpoint: cancel and resubmit, which is a
new attempt number.

**Resources (free).**
- [Docs] `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 9 and 10 (deterministic order ids, run ids), 30 minutes.
- [Docs] Working with /orders, Alpaca, 45 minutes, for `client_order_id`, order status values and fetching by client order id: https://docs.alpaca.markets/docs/working-with-orders
- [Docs] Websocket Streaming, Alpaca, 30 minutes, for the `trade_updates` stream that `stream_fills` wraps: https://docs.alpaca.markets/docs/websocket-streaming
- [Book] Handling Overload, Google SRE Book, 45 minutes, for why blind retries make an outage worse: https://sre.google/sre-book/handling-overload/
- [Docs] unittest.mock, Python standard library, 45 minutes, for simulating a broker that times out after accepting: https://docs.python.org/3/library/unittest.mock.html

**Do this.**
1. Draw the state machine of one intent: `planned`, `submitted`, `partially_filled`, `filled`, `cancelled`, `missed`, with the transitions each broker response or timeout causes. Mark the one transition that must never exist: `submitted` back to a fresh `submitted` with the same attempt number.
2. Write a failure matrix with one row per thing that can go wrong between "I decided to buy" and "the fill is in the ledger": network timeout before acceptance, timeout after acceptance, duplicate id rejection, partial fill then cancel, broker reports a fill we never saw. For each, write what the code does and what it must never do.
3. Read `docs/API_NOTES.md` and note that the duplicate `client_order_id` response is "not stated". Write the paper probe that answers it (submit twice with the same id, record status code and body) as the first `paper`-marked test of P4-01.
4. Write the T-IDEM-1 test against a hand-written `SimBroker` stub that records every `submit` call: run `trade` once, kill it after the stub has accepted but before our code recorded the acknowledgement, run `trade` again, and assert the stub saw exactly one submit per intent.

**I am done when.** I can explain why the order id contains the session date, the security id and the attempt number and nothing random; my T-IDEM-1 test passes against the stub; and I can say what "adopt the broker's state" means for a timed-out order that was actually filled.

---

### E11. Settlement, settled cash, rotations and reconciliation with tolerance

**What I will learn.** When I sell a stock the cash is mine but not yet
settled; US equities settle the next business day (T+1) since 28 May 2024,
two days before that. I will learn why the system buys only with settled
cash, why a rotation from one stock to another therefore takes two sessions,
and what a good-faith violation is in a true cash account. I will learn how
to book the broker's activities (fills, dividends, fees, interest, splits)
before comparing, and why reconciliation needs a tolerance of 0.000001
shares and $0.01 of cash.

**Why the system needs it.** INV-7 and C5 "Settled cash only":
`execution/settle.py` computes settled cash from our own fills; a buy may not
exceed the lower of our settled cash and the broker's cash, minus open buys;
the backtester uses the same function. C6: book activities first, tolerance,
only an unexplained difference trips the kill switch. T-SETTLE-1, T-RECON-1
and T-RECON-2 are owned by P2-08. Regulatory fees are rounded up to a cent
per day (B4) and the CAT fee is charged on buys as well as sells (D-16 in
`docs/decisions-taken-for-the-owner.md`, from `docs/API_NOTES.md`).

**Resources (free).**
- [Standard] Understanding Settlement Cycles, FINRA, 20 minutes: https://www.finra.org/investors/insights/understanding-settlement-cycles
- [Standard] Cash Account, Investor.gov glossary (SEC), 10 minutes, read again with settlement in mind: https://www.investor.gov/introduction-investing/investing-basics/glossary/cash-account
- [Docs] Retrieve Account Activities, Alpaca API reference, 45 minutes, for the activity types FILL, DIV, DIVNRA, FEE, INT, SPLIT and the rest: https://docs.alpaca.markets/reference/getaccountactivities-2
- [Docs] What are the regulatory fees?, Alpaca Support, 20 minutes: https://alpaca.markets/support/regulatory-fees
- [Standard] Trading Activity Fee, FINRA, 15 minutes, for the per-share sell-side fee and its cap: https://www.finra.org/rules-guidance/guidance/trading-activity-fee

**Do this.**
1. Build a three-session fixture by hand: day 1 sell $500 of A, buy $300 of B; day 2 sell $200 of B; day 3 nothing. Compute settled cash at the start of each session under T+1 and under T+2 and show on which day the day-1 proceeds may fund a buy. This is the arithmetic of `settle.py`.
2. Write T-SETTLE-1 as a property test: for any sequence of fills, the function never reports settled cash above the cash the broker would show, and a buy sized to settled cash never needs unsettled funds. Then write the two-session rotation test.
3. Build a reconciliation fixture with a dividend, a withholding (DIVNRA), a regulatory fee, a 2-for-1 split and a fractional rounding difference of 0.0000004 shares. Book the activities, compare, and assert no halt (T-RECON-2). Then remove the dividend activity and assert the kill switch trips (T-RECON-1).
4. On a $1 sell, a one-cent fee is 1%. Compute the fee drag for a micro account that rotates two $1 positions a week for 13 weeks. Write the number into my notes for E19.

**I am done when.** I can compute settled cash for any fixture by hand, my three tests pass against a scratch implementation, and I can explain why a vendor dividend I did not book looks like an unexplained difference and must stop the system.

---

### E12. Measuring execution: implementation shortfall and paper versus live

**What I will learn.** The cost of a trade is not the commission, which is
zero here, but the gap between the price I decided at and the price I got,
plus the fees, plus the trades I missed. That gap is implementation
shortfall. I will learn to decompose it into spread, slippage and
opportunity cost, why paper fills are optimistic, and why every order must
store the bid and ask at submission so that the gap can be measured later.

**Why the system needs it.** C7: Alpaca's paper account fills at the quoted
price with random partial fills and simulates neither dividends nor
regulatory fees (`docs/API_NOTES.md`, "Paper vs live"). Every paper result
is reported cost-adjusted (half-spread plus estimated slippage) and the gates
use the adjusted number. P4-09 stores bid and ask at submission and
hand-checks 10 fills. P5-06 produces the daily live-versus-paper slippage
report. Gate D passes only if the mean live shortfall per order is within the
modelled cost plus 5 basis points (ADR-0003, D-12).

**Resources (free).**
- [Paper] David vs Goliath (You against the Markets), a Dynamic Programming Approach to Separate the Impact and Timing of Trading Costs, arXiv 1603.00984, 1 hour for the definition of implementation shortfall as paper return minus real return: https://arxiv.org/abs/1603.00984
- [Paper] Effective Trade Execution, arXiv 1206.5324, 1 hour for the post-trade measures and the delay-cost extension: https://arxiv.org/abs/1206.5324
- [Docs] Paper Trading, Alpaca, 30 minutes, the list of what paper does not account for: https://docs.alpaca.markets/docs/paper-trading
- [Docs] `docs/API_NOTES.md`, "Alpaca trading API", the paper-versus-live quotes, 15 minutes.

**Do this.**
1. Define, in one formula each, for a buy: decision price (midpoint at `decide`), arrival price (midpoint at submission), fill price, and shortfall in basis points of notional. Split shortfall into delay (decision to arrival), spread and slippage (arrival to fill), fees, and opportunity cost for the unfilled remainder.
2. Compute it by hand for three invented orders, one of them a partial fill with a `missed` remainder, and one on a $1 notional where the one-cent fee dominates.
3. Specify the columns `orders.py` must persist for this to be possible later: `bid_at_submit`, `ask_at_submit`, `mid_at_decide`, `limit_price`, `filled_qty`, `fill_price`, `fees`. Check them against the `orders` and `fills` tables in chapter 02 and list what is missing.
4. Design the P5-06 daily report: for each live order, the paper order with the same intent, the two fill prices, the shortfall of each, and the running mean against the Gate D budget. Draft it as a table with invented rows.

**I am done when.** I can compute implementation shortfall from a quote, a limit and a fill without looking anything up, and I can explain why "paper beat the benchmark" means nothing until the cost-adjusted number is in front of me.

---

### E13. The Broker protocol and its two implementations

**What I will learn.** A `Protocol` class in Python describes what an object
can do without saying what it is. I will learn structural typing, why mypy
can check that `SimBroker` and `AlpacaBroker` both satisfy `Broker` without
inheritance, how the backtester, paper and live all run the same
`portfolio/`, `risk/` and `execution/` code with only the broker swapped
(INV-5), and how to test a client against a real paper account without
letting those tests near live.

**Why the system needs it.** C4 defines the `Broker` protocol: `account`,
`positions`, `asset`, `quote`, `clock`, `submit`, `get_order`, `cancel`,
`cancel_all`, `open_orders`, `fills`, `stream_fills`, `activities`. P0-09
builds `broker/base.py`, a `sim.py` skeleton and read-only `alpaca.py`;
P4-01 completes it for paper. The test conventions in the build plan: tests
against the paper account are marked `paper` and run nightly from a local
scheduled job, never against live. T-PARITY-1 (P4-13) proves identical
targets and orders across backtest, paper and live configurations.
`src/ht/core/clock.py` already uses a `Protocol` for `Clock`, so I have a
worked example in the repository.

**Resources (free).**
- [Docs] typing, Python standard library, the `Protocol` section, 1 hour: https://docs.python.org/3/library/typing.html#typing.Protocol
- [Docs] Alpaca-py, the official Python SDK documentation, 1.5 hours for `TradingClient`, orders, positions and account: https://alpaca.markets/sdks/python/
- [Docs] About Trading API, Alpaca, 20 minutes, for the paper and live base URLs: https://docs.alpaca.markets/docs/trading-api
- [Docs] Authentication, Alpaca, 15 minutes, for the two header names: https://docs.alpaca.markets/docs/authentication
- [Docs] How to mark test functions with attributes, pytest, 30 minutes, for the `paper` marker: https://docs.pytest.org/en/stable/how-to/mark.html
- [Docs] How to monkeypatch/mock modules and environments, pytest, 30 minutes, for injecting a fake broker and a clean environment: https://docs.pytest.org/en/stable/how-to/monkeypatch.html

**Do this.**
1. Read `src/ht/core/clock.py` and explain why `SystemClock` and `FrozenClock` satisfy `Clock` without subclassing it. Then write `broker/base.py` from the C4 listing with every method's docstring saying what it returns and what it must never do (`submit` idempotent on `client_order_id`; never a replace or close-position call).
2. Write a minimal `SimBroker` in a scratch file that satisfies the protocol and run `mypy --strict` on a function `run(b: Broker)` called with it. Remove one method and watch mypy name the gap.
3. Write the start-up assertion from E6 as a method on the Alpaca client and a test with a fake `account()` payload for both the passing and the refusing case.
4. Register a `paper` marker in `pyproject.toml` the way the build plan requires, and write the first `paper` test skeleton (read account, read clock), skipped when `ALPACA_PAPER_KEY_ID` is missing. Confirm with `ht doctor` logic in `src/ht/cli.py` that live variables are refused outside live mode (chapter 03, section 17).

**I am done when.** mypy accepts my `SimBroker` against the protocol and rejects an incomplete one, and I can explain INV-5 as "one code path, two broker objects, and a config switch".

---

### E14. Scheduling and jobs: timers, time zones, predecessor checks, idempotency, retries and timeouts

**What I will learn.** A job scheduler starts a process at a time; everything
else is my responsibility. I will learn cron syntax and systemd timers on
Linux and launchd on the Mac that is the host for now, how to schedule in
`America/New_York` so daylight-saving changes need no code, how a job checks
that its predecessor succeeded for the same session, why every job must be
safe to run twice, how to retry with exponential backoff and jitter, and why
every job has a timeout and a window after which it does not run at all.

**Why the system needs it.** E2 of the build plan is the schedule: `stream`
all day; `prepare` 08:30; `decide` 09:00; `trade` 09:35, never after 10:30;
`risk_monitor` every 15 minutes; `close_out` at close plus 30 minutes;
`weekly` Saturday; `monthly`. Each job needs its predecessor's success row in
`runs`; a job that misses its window does not run late; every job is
idempotent, has a timeout, retries with backoff, alerts on failure and pings
the dead-man check. The host is my Mac while the build stays free (D-06),
with systemd units planned for a Linux server (E6). `run_id` in
`src/ht/core/ids.py` is already deterministic per job, session and config
hash, so a rerun reuses it. T-SCHED-1 (P4-06) covers a clock-change week, a
holiday, a half-day and a failed `prepare`.

**Resources (free).**
- [Course] Command-line Environment, The Missing Semester of Your CS Education (MIT), 1.5 hours, for job control, remote machines and dotfiles: https://missing.csail.mit.edu/2020/command-line/
- [Docs] crontab(5), Ubuntu manpages, 30 minutes, the file format and the `CRON_TZ` note: https://manpages.ubuntu.com/manpages/noble/en/man5/crontab.5.html
- [Docs] systemd.timer(5), Ubuntu manpages, 45 minutes, for `OnCalendar`, `Persistent` and `AccuracySec`: https://manpages.ubuntu.com/manpages/noble/en/man5/systemd.timer.5.html
- [Docs] systemd.time(7), Ubuntu manpages, 30 minutes, for calendar expressions with a time zone suffix: https://manpages.ubuntu.com/manpages/noble/en/man7/systemd.time.7.html
- [Docs] Scheduling Timed Jobs (launchd), Apple Developer documentation archive, 30 minutes, for the Mac host: https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/ScheduledJobs.html
- [Docs] subprocess, Python standard library, the `timeout` argument and `TimeoutExpired`, 30 minutes: https://docs.python.org/3/library/subprocess.html

The full systemd documentation site is outside my allowed network, so I read
the man pages on the host: `man systemd.service` for `Restart=`,
`TimeoutStartSec=` and `ExecStart=`, `man systemd-analyze` for
`systemd-analyze calendar`, and `man systemd.timer`, `man systemd.time` and
`man crontab` when the Ubuntu copies above are not enough. Jitter comes from
the standard library's `random` module.

**Do this.**
1. Write the timer and service units for `prepare`: `OnCalendar=Mon..Fri 08:30 America/New_York`, `Persistent=false` (a missed window must not run late), a service with `User=ht`, `TimeoutStartSec=25min` and `ExecStart=... ht run prepare`. Check the next five firings with `systemd-analyze calendar` across the second Sunday in March and the first Sunday in November, and write down what happens to the UTC time.
2. Write the equivalent launchd plist for the Mac with `StartCalendarInterval`, and note the one thing launchd does on a sleeping Mac that systemd does not.
3. Implement `predecessor_ok(job, session_date) -> bool` against a `runs` table fixture, and the window check: `trade` refuses to start after 10:30 New York time even if the scheduler is late. Write T-SCHED-1's four cases as tests with `FrozenClock`: a clock-change Monday, a holiday (no jobs at all), a half-day (windows move), and a failed `prepare` (no `decide`, no `trade`, one alert).
4. Write `retry(fn, attempts, base_seconds)` with exponential backoff and full jitter, and a test that proves the waits grow and never exceed a cap. Decide which calls get retries (reads, pings) and which never do (`submit`: it is idempotent by id, so a retry is a `get_order` first).
5. Make every job idempotent on paper: list for each of the eight jobs what a second run on the same session must do (reuse the `run_id`, skip work already recorded, submit nothing new).

**I am done when.** I can write a systemd timer in New York time from memory and say what it does on the two clock-change weekends, my four T-SCHED-1 tests pass against my scratch scheduler, and I can explain why `submit` is never wrapped in a blind retry.

---

### E15. Observability: structured logs, metrics, alerts, the dead-man check and the dashboard

**What I will learn.** I cannot watch the system, so the system must tell me
what it is doing in a form I can search, graph and be woken by. I will learn
structured logging (one JSON object per line, with redaction), the four
golden signals (latency, traffic, errors, saturation) and how they map onto
our jobs, the difference between a page and a ticket, why alerts must be
actionable and few, why a silent server needs an external dead-man check,
and what belongs on the one dashboard I will actually read.

**Why the system needs it.** E4 lists the monitor's contents (data freshness,
missing features, drift, rolling rank IC, return versus benchmark, drawdown,
order errors, fill rate, quote age, settlement cash, sector look-through, LLM
spend). E5 lists every alert (risk events, kill switch, reconciliation
differences, job failures, sanity-check flags, `unknown` verdicts on a
holding, budget thresholds, the daily summary). The code that exists:
`src/ht/core/logging.py` (JSON lines on stderr with secret redaction),
`src/ht/ops/alerts.py` (Telegram, Slack, `NullAlerter`, injected HTTP) and
`src/ht/ops/deadman.py` (best-effort ping, never fails the job). P4-08 builds
the dashboard and the daily summary. FRED's terms require the dashboard to
carry its attribution notice (`docs/API_NOTES.md`, FRED).

**Resources (free).**
- [Docs] Logging HOWTO, Python documentation, 1 hour: https://docs.python.org/3/howto/logging.html
- [Docs] Logging Cookbook, Python documentation, the recipes on structured logging and filters, 1 hour: https://docs.python.org/3/howto/logging-cookbook.html
- [Book] Monitoring Distributed Systems, Google SRE Book, 1.5 hours: https://sre.google/sre-book/monitoring-distributed-systems/
- [Book] Practical Alerting from Time-Series Data, Google SRE Book, 1 hour: https://sre.google/sre-book/practical-alerting/
- [Book] Alerting on SLOs, Google SRE Workbook, 1 hour, for alert fatigue and burn rates even though our "SLO" is a trading window: https://sre.google/workbook/alerting-on-slos/
- [Docs] `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 8, 18 and 19 (redaction, alerts, the dead-man ping), 30 minutes.

**Do this.**
1. Read `src/ht/core/logging.py` and write a test that logs a message containing the value of a fake `ALPACA_PAPER_SECRET` through `RedactingJsonFormatter` and asserts the output contains `[redacted]` and never the value. Then explain why `_MIN_SECRET_LENGTH` exists.
2. Map the four golden signals onto our jobs: latency is `prepare` finishing before 09:00 and `decide` before 09:30; traffic is articles per hour and orders per day; errors are order rejections, reconciliation differences and job failures; saturation is LLM spend against budget and disk for `data/`. Write the table.
3. Take the E5 alert list and classify each as page (wake me), ticket (read tomorrow) or log only. Assign a `Severity` from `src/ht/ops/alerts.py` to each. Justify the daily summary as the one `INFO` alert I always read (see E23).
4. Write a test for `DeadMan.ping` with an injected `get` that raises, returns 500 and returns 200, and confirm from the code that no case raises out of `ping`. Then write down what my external check must do: expect a ping after every job, alert on a second channel if 20 minutes pass with none during a session day.
5. Sketch the dashboard on one page: the E4 list, ordered by what I would look at first after a bad day. Mark which numbers come from `ledger/`, which from `risk_events`, which from `orders` and which from `llm_calls`.

**I am done when.** My redaction test passes, I can name the four golden signals and one metric of ours for each, and I can say why a dead server cannot report itself and what reports it instead.

---

### E16. Backups, restores and replaying a day from logs

**What I will learn.** A backup I have not restored is a hope, not a backup.
I will learn what to back up (the point-in-time store, ledgers, models,
MLflow, the LLM cache, derived tables and the kill state), what never to back
up (`.env`, key files), how to encrypt and verify a backup with checksums,
how to restore onto a clean machine, and how a replayed day proves the
restore: the same decisions must come out of the logs and the LLM cache with
no new network calls.

**Why the system needs it.** E6: encrypted nightly backup of `data/pit`,
`data/ledgers`, `data/models`, MLflow, the LLM cache, every derived table
and the kill state, to separate storage; never `.env` or key files. P4-12's
done-when: a restore on a clean machine can replay the last day. `ht replay
<date>` re-runs a past day from logs and the LLM cache only, and a cache miss
is an error, never a new call (D1). T-REPLAY-1 (P4-13, P4-14). The runbook
section "Restore from backup" in `docs/runbook.md` is empty today.

**Resources (free).**
- [Book] Data Integrity: What You Read Is What You Wrote, Google SRE Book, 2 hours; the chapter on why backups are not the goal and restores are: https://sre.google/sre-book/data-integrity/
- [Docs] EXPORT DATABASE, DuckDB documentation, 30 minutes, for a consistent export of the derived tables: https://duckdb.org/docs/stable/sql/statements/export.html
- [Docs] tarfile, Python standard library, 30 minutes: https://docs.python.org/3/library/tarfile.html
- [Docs] hashlib, Python standard library, 20 minutes, for a manifest of SHA-256 checksums: https://docs.python.org/3/library/hashlib.html
- [Docs] shutil, Python standard library, 20 minutes, for copying trees and checking disk usage: https://docs.python.org/3/library/shutil.html
- [Docs] `docs/learn/03-configuration-clock-and-the-live-guard.md`, section 12 (the injectable clock and replay), 20 minutes.

Encryption tooling documentation (age, GnuPG, restic) sits on hosts outside
my allowed network. I read `man gpg` or `man age` on the host and record the
exact command in the runbook once I have run it.

**Do this.**
1. Write `backup.py` as a scratch script: take the E6 path list, refuse to run if `.env` or any file matching `*key*` is inside the set, write a tar, compute a SHA-256 manifest, and print the size. Run it against the repository's `data/` fixtures in a temporary directory.
2. Restore the tar into a second temporary directory, recompute the manifest, and diff. Then delete one file from the restore and show the diff catches it.
3. Design `ht replay <date>`: inputs are the `runs` row, the config hash, the store truncated at that session (chapter 02's `asof`), the LLM cache keyed on prompt version, model id and input hash, and a `FrozenClock`. Write the assertion T-REPLAY-1 makes (same targets, intents and orders as the original run) and the error it raises on an LLM cache miss.
4. Fill in the runbook sections "Restore from backup" and "Replay a day" in a draft, each as a numbered list a tired person can follow at midnight.

**I am done when.** My backup round-trips with a verified manifest, I can list from memory what is never backed up, and I can explain why a replay that makes a new LLM call is not a replay.

---

### E17. Secrets and least privilege: two users, file permissions and key hygiene

**What I will learn.** The binding controls on real money are that only I
hold the live keys and only about $10 is in the account. Around that I will
learn the layers that reduce risk: secrets only in environment variables,
never in code, config, logs, prompts or backups; two Unix users so that the
user running the code cannot read the live key file; file permissions and
`sudo` as the tools of least privilege; a systemd unit that runs as the
right user and reads its environment from a protected file; and what the
broker says about key rotation, separate paper and live keys, and IP
allow-listing.

**Why the system needs it.** "Configuration and secrets" in the build plan:
`.env` is gitignored and `.env.example` lists names only; secrets are never
written to logs, prompts, MLflow, backups or the LLM call log; live keys
exist only on the server, in a file readable only by the `ht-live` user,
installed by me. `ht` deploys and runs without sudo. Any non-live mode
refuses to start if an `ALPACA_LIVE_*` variable is set (ADR-0002, point 5;
`live_variables_present` in `src/ht/core/guard.py`; `ht doctor` in
`src/ht/cli.py`). Redaction is in `src/ht/core/logging.py` (chapter 03,
section 8). P5-01 writes the root setup script; P5-04 is me running it. The
risk register names IP allow-listing "where offered".

**Resources (free).**
- [Course] Security and Cryptography, The Missing Semester of Your CS Education (MIT), 1.5 hours, for hashes, key derivation, symmetric and asymmetric keys, and what a secret is: https://missing.csail.mit.edu/2020/security/
- [Docs] `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 7 and 17 (secrets only in the environment, non-live modes refuse live variables), 30 minutes.
- [Docs] useradd(8), Ubuntu manpages, 20 minutes, for creating `ht` and `ht-live` as system users with no password: https://manpages.ubuntu.com/manpages/noble/en/man8/useradd.8.html
- [Docs] chmod(1), Ubuntu manpages, 20 minutes, for `0600` on the key file and what the three digits mean: https://manpages.ubuntu.com/manpages/noble/en/man1/chmod.1.html
- [Docs] systemd.exec(5), Ubuntu manpages, 45 minutes, for `User=`, `EnvironmentFile=`, `ProtectSystem=`, `ProtectHome=` and `NoNewPrivileges=`: https://manpages.ubuntu.com/manpages/noble/en/man5/systemd.exec.5.html
- [Docs] API Key Security Best Practices For Alpaca Builders, Alpaca, 30 minutes, for rotation, separate paper and live keys and what the broker offers: https://alpaca.markets/learn/api-key-security-best-practices-for-alpaca-builders

I also read `man sudo` on the host for how `ht` is kept out of the sudoers
file, and Alpaca's support page "How can Trading API users keep their
platform secure" (https://alpaca.markets/support/how-can-trading-api-users-keep-their-platform-secure) for the short version of the same advice.

**Do this.**
1. Set `ALPACA_LIVE_KEY_ID=x` in a shell and run `uv run ht doctor`. Confirm the FAIL line names the variable and never its value. Explain in one paragraph why finding a live key on a non-live machine is a configuration mistake and not a convenience (ADR-0002, point 5).
2. Grep the repository for every place a secret value could reach a file: `logging.py`, `alerts.py` (the `redact` mapping on errors), the MLflow configuration planned for P2-02, the backup set from E16. Write the test for each that proves the value does not appear, modelled on `tests/unit/test_logging.py` and `tests/unit/test_alerts.py`.
3. Draft the root setup script P5-01 asks for: create `ht` and `ht-live` with `useradd --system`, make the key file `0600` owned by `ht-live`, give `ht` no sudo, and write a systemd unit for the live service with `User=ht-live`, `EnvironmentFile=` pointing at that file, `ProtectSystem=strict` and `NoNewPrivileges=yes`. Test the permissions part in a container or a throwaway VM, never on the real host before P5-04. Prove, as `ht`, that `cat` on the key file is refused.
4. Read Alpaca's key-security pages and record (in my notes, in `docs/API_NOTES.md` style) the rotation advice and whether IP allow-listing is offered for Trading API keys. If the pages do not say, write "not stated" and plan to check the dashboard at P5-04. Then write the rotation procedure into `docs/runbook.md`'s "Rotate keys" section, which already exists in draft.

**I am done when.** I can show a file that `ht-live` can read and `ht` cannot, every secret sink in the repository has a redaction test, and I can list the four places a secret may never appear.

---

### E18. SSH signatures and the live guard: `LIVE_APPROVED`

**What I will learn.** The live process refuses to start unless a file I
signed with my own SSH key, off the server, names the exact commit and
config it may run with. I will learn what a digital signature proves and
what it does not, how `ssh-keygen -Y sign` produces an OpenSSH signature
with a namespace, how Python verifies it with no OpenSSH installed, the
exact four fields of `LIVE_APPROVED`, why the guard also checks the running
commit, the resolved config hash and the three gate sign-offs, and the
honest limit of all of it on a single small server.

**Why the system needs it.** "Live-mode guard (T-LIVE-1)" in the build
plan; ADR-0002 fixes the JSON fields (`commit`, `config_hash`,
`account_number`, `live_max_equity_usd`), the OpenSSH signature format, the
`ht-live` namespace, ed25519 only, and the public key read from a file
outside the repository. The code is `src/ht/core/guard.py`
(`assert_may_start`) and `src/ht/core/sshsig.py`, tested by
`tests/invariants/test_live_guard.py` (T-LIVE-1) and
`tests/unit/test_sshsig.py`. P5-05 is me signing the file and setting
`mode: live` with `profile: micro`. The commits of the project are unsigned
today (chapter 05, GAP-007), so Git signing is the same tool applied to a
different artefact.

**Resources (free).**
- [Docs] `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 15 and 16 (the live guard and `LIVE_APPROVED`, the SSH signature verified in Python), 45 minutes.
- [Docs] Generating a new SSH key and adding it to the ssh-agent, GitHub Docs, 20 minutes: https://docs.github.com/en/authentication/connecting-to-github-with-ssh/generating-a-new-ssh-key-and-adding-it-to-the-ssh-agent
- [Docs] About commit signature verification, GitHub Docs, 20 minutes, for SSH signatures as a concept and how a verifier maps a key to an identity: https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification
- [Docs] PROTOCOL.sshsig, OpenSSH source tree, 45 minutes; the wire format that `src/ht/core/sshsig.py` implements, read beside the code: https://raw.githubusercontent.com/openssh/openssh-portable/master/PROTOCOL.sshsig
- [Docs] ssh-keygen(1), Ubuntu manpages, 30 minutes, the `-Y sign`, `-Y verify`, `-Y check-novalidate` and `-n` namespace options: https://manpages.ubuntu.com/manpages/noble/en/man1/ssh-keygen.1.html
- [Book] Signing Your Work, Pro Git, 30 minutes, for signing commits and tags with the same idea: https://git-scm.com/book/en/v2/Git-Tools-Signing-Your-Work

If I decide to sign commits later, GitHub's pages "Signing commits" and
"Telling Git about your signing key" (https://docs.github.com/en/authentication/managing-commit-signature-verification/signing-commits and https://docs.github.com/en/authentication/managing-commit-signature-verification/telling-git-about-your-signing-key) are the two to follow; that is a separate decision recorded by ADR.

**Do this.**
1. Generate a throwaway ed25519 key pair in a temporary directory. Write a `LIVE_APPROVED` JSON with the four fields from ADR-0002, sign it with `ssh-keygen -Y sign -n ht-live -f <key> LIVE_APPROVED`, and verify the signature with `sshsig.verify` from `src/ht/core/sshsig.py` in a Python shell. Then verify with `ssh-keygen -Y verify` as well and confirm both agree.
2. Read `PROTOCOL.sshsig` beside `src/ht/core/sshsig.py` and annotate the blob layout: magic, version, public key, namespace, reserved, hash algorithm, signature; and the signed message: magic, namespace, reserved, hash algorithm, hash of the file. Say why the namespace prevents a signature made for Git from approving a live start.
3. Break it five ways and watch `assert_may_start` in `src/ht/core/guard.py` refuse each: wrong namespace, an RSA key, a changed `config_hash`, a commit prefix that does not match, a missing `C.signoff`. Read `tests/invariants/test_live_guard.py` and check which of my five it already covers; add any it does not as a new test.
4. Write the P5-05 procedure for `docs/runbook.md` as a numbered list: read the commit hash and the config hash from `ht doctor` on the server, write the JSON on my own machine, sign it there, copy the file and the `.sig` to the server path the guard reads, start the service, and read the first log line. Then write the paragraph from the guard's docstring on what this does not protect against, in my own words.

**I am done when.** I have signed and verified a `LIVE_APPROVED` with my own hands and broken it five ways, I can list what the live guard checks in order, and I can say honestly what it does not protect against.

---

### E19. The paper-to-live path: what paper does not simulate, the micro profile and the go-live checklist

**What I will learn.** Paper trading is a simulation run by the broker, with
known gaps: no market impact, no information leakage, no latency slippage,
no queue position, no price improvement, no regulatory fees, no dividends,
and random partial fills. I will learn how the micro profile adapts the
rules to about $10 (3 positions, a 15% stock cap, a $1 minimum order, a $15
equity ceiling), why it is a `profile` and not a `mode` so it is proven on
paper first, what a launch checklist is, and what restarts the 13-week
clocks.

**Why the system needs it.** C3 and `config/profiles/micro.yaml`; C7 and
`docs/API_NOTES.md` (the quoted list of what paper does not account for);
INV-5 (`profile` is independent of `mode`; chapter 03, section 6). Phase 5
tasks: P5-01 go-live pack and checklist, P5-02 W-8BEN and the scholar's
answer on the margin-type account, P5-03 the data-feed decision, P5-04 my
hand-placed $1 order, P5-05 signing `LIVE_APPROVED`. ADR-0003: the 13-week
clock restarts on any change to model family, feature set version, risk
config or profile, and on a promotion; scheduled weight retraining does not
restart it. P4-14 is the dry-run week with drills.

**Resources (free).**
- [Docs] Paper Trading, Alpaca, 30 minutes, read again with a pen: https://docs.alpaca.markets/docs/paper-trading
- [Docs] Fractional Trading, Alpaca, 30 minutes, the $1 minimum and the notional and quantity decimal limits: https://docs.alpaca.markets/docs/fractional-trading
- [Docs] User Protection, Alpaca, 20 minutes, for what the broker does on its side: https://docs.alpaca.markets/docs/user-protection
- [Book] Reliable Product Launches at Scale, Google SRE Book, 1.5 hours, for the launch checklist as a form and a habit: https://sre.google/sre-book/reliable-product-launches/
- [Docs] `docs/learn/03-configuration-clock-and-the-live-guard.md`, section 6 (mode versus profile), 15 minutes.
- [Docs] `docs/API_NOTES.md`, "Design-changing findings" 1 and 2 and the "Still open" list, 30 minutes.

**Do this.**
1. Copy the paper-trading omissions list into my notes and, for each item, write how the system compensates (cost-adjusted reporting, the micro shadow ledger, the live micro phase) or does not.
2. Evaluate the micro drift threshold `max(0.02, 1.5 * min_order_usd / equity)` for equity of $10, $12 and $15. Then size three positions on $10 under `max_single_stock: 0.15` and show which ones fall under the $1 minimum and must be closed in full rather than left as dust.
3. Draft the go-live checklist for P5-01 as a form with a box per item: Gate C signed; `profile: micro` shadow ledger of at least 4 weeks reviewed; W-8BEN filed; scholar's answer recorded; data-feed decision recorded by ADR; root setup script run; live keys installed by me; `ht live-verify` output (redacted) recorded; one $1 fractional limit order placed by hand and accepted; `LIVE_APPROVED` signed; alert channel tested; dead-man check tested; runbook read end to end.
4. List the events that restart the 13-week clock and the ones that do not, with one example each, from ADR-0003. Then list the P4-14 drills (stream killed, server stopped at 09:34, screener outage, kill switch, restore, clock-change week, half-day) and the test or runbook section each one exercises.

**I am done when.** I can recite what paper does not simulate, compute the micro thresholds for any equity, and hand someone a checklist that would stop a careless go-live.

---

### E20. What 13 weeks can and cannot prove: the statistics of a track record

**What I will learn.** A Sharpe ratio measured over a short window has a
large standard error. I will learn the relation between the Sharpe ratio and
a t statistic, how to compute the standard error of a Sharpe ratio under
simple assumptions, how many years a Sharpe of 1 needs before it is
statistically convincing, how selection among many trials inflates the best
Sharpe (the deflated Sharpe ratio and the probabilistic Sharpe ratio), and
therefore why Gate C tests for "not materially below the benchmark" and
clean operation rather than for outperformance.

**Why the system needs it.** The build plan, "What the gates can't prove":
13 weeks cannot separate skill from luck; a raw 13-week return comparison
would pass a zero-skill model about half the time; Gates C and D prove the
system runs safely and honestly, and only a long forward record shows
profitability. ADR-0003 fixes Gate C as cost-adjusted active return no worse
than minus one standard deviation of tracking error, and Gate B's deflated
Sharpe above 0.9 counts every logged trial (working rule 6). The gate
calibration task P2-12 measures false-pass rates with synthetic signals.

**Resources (free).**
- [Video] The standard error, Clearly Explained!!!, StatQuest, 12 minutes: https://www.youtube.com/watch?v=XNgt7F6FqDU
- [Video] Bootstrapping Main Ideas!!!, StatQuest, 10 minutes, the idea behind the stationary bootstrap interval in Gate B: https://www.youtube.com/watch?v=Xz0x-8-cgaQ
- [Paper] Connecting Sharpe ratio and Student t-statistic, and beyond, arXiv 1808.04233, 2 hours for sections 1 and 2; it gives the Sharpe ratio as a t statistic divided by the square root of the sample size and the standard error that follows: https://arxiv.org/abs/1808.04233
- [Course] Lectures page, Marcos López de Prado (quantresearch.org), the "Deflating the Sharpe Ratio" lecture abstract, 20 minutes: https://www.quantresearch.org/Lectures.htm
- [Tool] PSR.py, the probabilistic Sharpe ratio and minimum track record length, Marcos López de Prado (quantresearch.org), 1 hour to read and run: https://www.quantresearch.org/PSR.py.txt
- [Tool] DSR.py, the deflated Sharpe ratio, Marcos López de Prado (quantresearch.org), 1 hour: https://www.quantresearch.org/DSR.py.txt

**Do this.**
1. From the arXiv paper, write down the relation t = SR times the square root of T for independent returns. For an annual Sharpe of 1.0 the daily Sharpe is about 1 divided by the square root of 252. Compute t for 13 weeks (about 65 sessions) and the T needed for t = 2. Convert T to years. Write the sentence "a Sharpe of 1 needs about N years" with my own N.
2. Simulate 10,000 zero-skill strategies of 65 daily returns with the benchmark's volatility and count how often the strategy beats the benchmark over the window. Compare the share to the build plan's "about half the time".
3. Run `PSR.py` and compute the minimum track record length for a Sharpe of 1 at 95% confidence with the skewness and kurtosis of my simulated series. Run `DSR.py` with 50 trials and see how far the best Sharpe deflates.
4. Read ADR-0003's Gate C criterion and explain, with the standard error from exercise 1, why "no worse than minus one standard deviation of tracking error" is the right kind of test for 13 weeks and "beats the benchmark" is not.

**I am done when.** I can compute the standard error of a 13-week Sharpe ratio on paper, I have my own N for "years to convince", and I can say in one breath what Gates C and D prove and what they do not.

---

### E21. Live incidents, postmortems and the weekly review loop

**What I will learn.** Things will break during the paper and live phases.
I will learn incident response as a role (one person in command, clear
hand-offs, a live document), blameless postmortems with a timeline, impact,
root causes and action items, what counts as an operational incident for
Gate D, and how the weekly review turns losses into hypotheses that become
experiments and, rarely, a new champion. I will learn why Claude's critique
may propose and never ship.

**Why the system needs it.** Gate D's "operational incident" is an unplanned
kill, an unexplained reconciliation difference, a duplicate order or a missed
trade window (ADR-0003). D4: the weekly review runs on Saturday, reads the
ledger, the biggest losses with their features and scores, feature drift and
rolling rank IC, and writes a post-mortem to `docs/reviews/` plus up to 3
hypotheses, each written to `experiments` as `proposed`. D7: hypotheses run
through walk-forward and a shadow ledger and are promoted only if they beat
the champion under the E3 thresholds (ADR-0003). Headlines Claude sees are
cut to 200 characters inside a delimited block, and T-INJ-1 proves planted
instructions change nothing. P4-10 builds the job; P4-14's drills are my
first incidents.

**Resources (free).**
- [Book] Managing Incidents, Google SRE Book, 45 minutes: https://sre.google/sre-book/managing-incidents/
- [Book] Postmortem Culture: Learning from Failure, Google SRE Book, 1 hour: https://sre.google/sre-book/postmortem-culture/
- [Book] Example Postmortem, Google SRE Book, 30 minutes, the template I will copy: https://sre.google/sre-book/example-postmortem/
- [Book] Postmortem Analysis, Google SRE Workbook, 45 minutes: https://sre.google/workbook/postmortem-analysis/
- [Docs] MLflow Documentation, 1 hour for tracking runs, parameters and metrics, which is how every experiment is logged (P2-02): https://mlflow.org/docs/latest/
- [Docs] Mitigate jailbreaks and prompt injections, Claude Platform Docs, 30 minutes, for why article text sits in a delimited data block: https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/mitigate-jailbreaks

**Do this.**
1. Write the postmortem template for `docs/reviews/` from the Example Postmortem: title, date, author, status, summary, impact (orders affected, money at risk, gate clock affected or not), root causes, trigger, detection (which alert, how long after), resolution, timeline in New York time, what went well, what went badly, where I was lucky, action items with owners and test names.
2. Run the "server stopped at 09:34" drill from P4-14 on the dry-run system (or on paper in my head if the system does not exist yet): write the incident as a timeline, then the postmortem. The key question: did `trade` refuse to start after 10:30, and did the runbook section "The server was down at 09:35" exist?
3. Classify ten invented events as Gate D operational incidents or not: a limit that fired and was handled, a kill I tripped on purpose for a drill, a duplicate order, a missed window because of a holiday mis-set, an alert that did not deliver. Justify each from ADR-0003's wording.
4. Trace one hypothesis end to end on paper: the weekly review says "the model ignores guidance cuts"; an `experiments` row with origin `claude` and status `proposed`; a feature added as a new `feature_set_version`; walk-forward with purging and embargo; a shadow ledger for 26 weeks; the paired test with Holm correction; my approval; the Gate C clock restarting. Name the module at each step.
5. Write the three things the weekly review may never do, from D4, D5 and INV-1, and the test that proves each.

**I am done when.** My postmortem template exists and I have filled it once for a drill, I can classify an event as an operational incident from ADR-0003's words, and I can walk a hypothesis from Claude's sentence to a champion change naming every gate it must pass.

---

### E22. Capital scaling rules, and the legal, tax and Shariah limits

**What I will learn.** After Gate D the question is how much money, how fast.
I will learn to write a scaling rule in advance (a fixed small step after
each quarterly review, conditional on the cost budget and zero incidents,
never after a good quarter alone) so that greed has no vote on the day. I
will learn the legal line: my own money only, because managing other
people's money or selling signals usually needs a licence; the tax facts for
a non-US person (withholding on dividends, the W-8BEN); and the Shariah
practice items the code cannot settle (the margin-type account, idle-cash
interest, purification of impermissible dividend income, trading frequency).

**Why the system needs it.** Phase 6: P6-01 produces a quarterly review pack
with a scaling rule proposed in advance, and I alone decide each step; P6-04
keeps live, paper and benchmark side by side. The build plan's "Legal
(OWNER)" and "Shariah practice" sections, P5-02 (W-8BEN, idle-cash interest
opt-out, the scholar's answer), P5-07 (act on the purification log),
`purification.py` (A8) and the `purification` table. The plan says plainly
that it is an engineering design, not financial, legal, tax or religious
advice, and so is this step.

**Resources (free).**
- [Standard] Investment Adviser, Investor.gov glossary (SEC), 15 minutes, for what makes someone an adviser and why I am not one while I trade only my own money: https://www.investor.gov/introduction-investing/investing-basics/glossary/investment-adviser
- [Standard] About Form W-8 BEN, Internal Revenue Service, 20 minutes: https://www.irs.gov/forms-pubs/about-form-w-8-ben
- [Standard] Instructions for Form W-8BEN, Internal Revenue Service, 45 minutes: https://www.irs.gov/instructions/iw8ben
- [Standard] Nonresident aliens, Internal Revenue Service, 30 minutes, for how US-source dividends paid to a non-US person are taxed: https://www.irs.gov/individuals/international-taxpayers/nonresident-aliens
- [Standard] About Publication 519, U.S. Tax Guide for Aliens, Internal Revenue Service, 45 minutes for the chapter on withholding: https://www.irs.gov/forms-pubs/about-publication-519
- [Docs] `docs/learn/01-the-big-picture.md`, section 2 (what halal means at the level of this project), 20 minutes.

Before any scaling step I re-read the arXiv paper from E20: every doubling of
capital is a bet on a track record whose standard error I can compute.

The State Bank of Pakistan's foreign exchange pages and the Federal Board of
Revenue's guidance are outside my allowed network from this session; the
build plan tasks P0-03 and P4-16 make checking them my own job before Gate
C, and anything I write about Pakistani rules stays marked "not verified"
until then.

**Do this.**
1. Write the P6-01 scaling rule as a one-page proposal with numbers: the step size as a fraction of current equity, the conditions (Gate D criteria still holding over the last quarter, zero operational incidents, live shortfall within budget, drawdown within the benchmark's plus 5 points), the cool-down after any kill or incident, and the maximum equity before the rule itself must be rewritten. Include the sentence "a good quarter alone is not a reason".
2. Write the legal limits as a list I will not cross without advice: no money that is not mine, no signals sold or given as advice, no shared accounts. Record where in the build plan each comes from.
3. Read the W-8BEN instructions and list the fields I will fill, the rate the form affects, and when it expires. Note that the broker, not the SEC, receives it.
4. Write the questions for my scholar in one page: the 1x margin-type account, idle-cash interest, dividend purification using the `purification` table columns, holding-period concerns, and what to do with an `unknown` verdict beyond the three-session rule. Record his answers later in `docs/` as P5-02 requires.

**I am done when.** My scaling rule exists with numbers before any real money is in, I can state the legal line in one sentence, and my scholar's question list is written.

---

### E23. The habit layer: the trading journal, the daily summary and when to stop

**What I will learn.** The system runs without me, but I am still the risk
manager of last resort and the person who decides to continue. I will learn
to keep a short daily journal that records what the system did and what I
felt about it, separately; to read the one-line daily summary every day and
the weekly review every Saturday; to leave the system alone when it is
within its rules; and to write down, in advance, the conditions under which I
stop: a gate failed, a rule breached, a cost I cannot justify, or a loss of
interest in the learning that was the point.

**Why the system needs it.** E5 sends a one-line daily summary; E7 produces
the daily, weekly and monthly reports; D4 writes the weekly post-mortem to
`docs/reviews/`. The build plan's costs section says the economics only
change with real capital after a long track record and that this is a
learning and portfolio project. Gate failures follow their "If it fails"
column and never move forward. The `docs/PROGRESS.md` format already
demands an honest row per task with "anything unverified", and the habit
layer is the same honesty applied to myself.

**Resources (free).**
- [Book] Being On-Call, Google SRE Book, 45 minutes, for balance, stress and why a person on call needs rules written before the page arrives: https://sre.google/sre-book/being-on-call/
- [Book] Simplicity, Google SRE Book, 30 minutes, for the discipline of not adding things: https://sre.google/sre-book/simplicity/
- [Docs] `docs/PROGRESS.md` and `docs/decisions-taken-for-the-owner.md` in the trading repository, 30 minutes, as the model for a decision log with choices, reasons and how to undo.

**Do this.**
1. Design the journal as a file per week with one block per session day: the daily summary line pasted verbatim; three facts (equity, active return, any risk event); one line on what I did (nothing, usually); one line on what I felt; one question for Saturday. Keep it outside the repository.
2. Write the reading routine as a calendar: the daily summary within an hour of `close_out` (02:30 or 01:30 Pakistan time, so in practice at breakfast); the weekly review on Saturday evening; the monthly report on the first weekend; the quarterly pack before any scaling decision.
3. Write the stop rules in advance, one page, and sign and date it: a failed gate is reported as failed and the next phase stays blocked; two unplanned kills in a quarter pause live trading; a month where the LLM and data costs exceed the ceiling in `config/base.yaml` without my written decision pauses the paid feeds; and a personal rule about when the project has taught me what it can.
4. Decide what I will not do: no manual orders except `ht sell` while frozen; no changing `risk.yaml` after a bad day without an ADR written the next morning at the earliest; no reading the holdout.

**I am done when.** The journal template, the reading calendar and the signed stop rules exist, and I can say why "do nothing while the system is within its rules" is the hardest rule in this plan.

---

### E-last. Putting it all together: one trading day in the finished system

**What I will learn.** I will walk a single session from the night before to
the close-out and name, at every step, the module that acts, the invariant
it protects, and the step in this study plan that taught me how. Chapter 01
section 4 of the teaching folder (`docs/learn/01-the-big-picture.md`) draws
this day as the build plan schedules it. This step is the same day with the
whole study plan behind it.

**Why the system needs it.** Because the system is the loop, not any one
module. E1 of the build plan lists the flow from sources to feedback; E2 is
the schedule. If I cannot narrate the day, I do not understand the system.

**Resources (free).**
- [Docs] `docs/learn/01-the-big-picture.md`, section 4 (one planned trading day from end to end), 30 minutes.
- [Docs] `docs/learn/06-concept-index.md`, 30 minutes, to check I can explain every concept id it lists.

**Do this.** Narrate the day below aloud, then write it in my own words
without looking. Times are New York. Pakistan is 10 hours ahead in winter and
9 in summer (build plan, E2).

1. **All day, `stream`** (`ingest/news_stream.py`, `ingest/bars.py`, `nlp/finbert.py`, `nlp/claude_extract.py`, `llm/client.py`, `store/writer.py`). Articles and prices arrive and are written with `known_at` (INV-2; Part C, the point-in-time store and the ingestion steps). FinBERT scores every article; Claude extracts schema-validated fields only for articles dated on or after `clean_from` (INV-3; Part D, the NLP and LLM steps), through the one logged, cached client (D1; Part D). Nothing here decides anything (INV-1).
2. **Overnight, the scheduler** (`ops/schedule.py`). systemd timers or launchd fire in `America/New_York` time (E14). Each job pings the dead-man check when it finishes (E15), logs JSON lines with secrets redacted (E15), and reuses its deterministic `run_id` if it is run twice (E14, chapter 03).
3. **08:30, `prepare`** (`halal/screener_live.py`, `halal/gate.py`, `universe/build.py`, `features/pipeline.py`, `models/`). Refresh verdicts (Part B, the Shariah layer), rebuild today's universe (Part B and Part C), compute features only through `store.asof` (Part C), score the universe with the champion (Part D). It must finish by 09:00 or `decide` does not run (E14, predecessor checks).
4. **09:00, `decide`** (`portfolio/construct.py`, `risk/limits.py`, `risk/breaker.py`, `execution/intents.py`, `llm/sanity_check.py`). Scores become satellite weights by percentile over volatility (E2); sleeves sit at midpoints or where the regime model puts them inside the bands (E1); drift thresholds and minimum hold decide what actually trades, with entries, exits and forced sells exempt (E3); caps trim (E6); breakers act on yesterday's drawdown (E7); the precedence order resolves conflicts (E7). One intent per security is persisted before anything else happens (E10). Claude's sanity check reads the intents and may `flag` or `pause` a buy, never a sell, and never adds or enlarges (D5, Part D; T-LLM-1).
5. **09:35, `trade`** (`execution/orders.py`, `risk/validator.py`, `broker/alpaca.py`). The window is open and the broker's clock agrees with ours (E9). Each order is priced from a fresh quote as a marketable limit, or skipped (E8). The validator, the only caller of `submit`, rejects anything short, over a cap, stale, duplicate, outside the window, in the wrong mode, or a buy of a non-compliant name (E6, INV-6, INV-7; T-ARCH-1). Buys use settled cash only (E11). The kill file is checked (E7). Each order carries its deterministic id and stores bid and ask at submission (E10, E12). Ten minutes later unfilled remainders are cancelled, re-priced once, then marked `missed` (E8, E10).
6. **Every 15 minutes, `risk_monitor`** (`risk/breaker.py`, `risk/kill_switch.py`, `ops/monitor.py`). Checks drawdown, daily loss, halal changes, data freshness and broker health. It may cancel orders, block buys or trip the kill switch; it submits nothing (INV-8; E7, E15; T-INTRA-1).
7. **Close plus 30 minutes, `close_out`** (`execution/reconcile.py`, `execution/settle.py`, `ledger/ledger.py`, `ledger/performance.py`, `ops/reports.py`). Book the broker's activities, reconcile with tolerance, trip the kill switch on anything unexplained (E11), assert no order is open (E8), compute settled cash for tomorrow (E11), update the ledgers for the champion and every shadow (E3 of the build plan; Part D's registry steps), compute cost-adjusted return and shortfall against the stored quotes (E12), write the `purification` rows (E22), and send the one-line summary I will read at breakfast (E15, E23).
8. **Overnight again, the backup** (E16). Store, ledgers, models, MLflow, LLM cache and kill state go to separate storage, encrypted, with a manifest. Never `.env`.
9. **Saturday, `weekly`** (`llm/weekly_review.py`, `registry/`, `models/`). The review writes a post-mortem and up to 3 hypotheses to `experiments` as `proposed` (E21); challengers retrain and are re-scored on their shadow ledgers (Part D); the asset diff and theme radar run (Part B and Part D). Nothing ships automatically (D7).
10. **Any day, me.** I read the summary, write three lines in the journal, and do nothing unless a rule says otherwise (E23). If something broke, I run the incident, then the postmortem (E21). If a gate is due, I read the report against ADR-0003 knowing exactly what 13 weeks can and cannot prove (E20), and I sign or I do not. If real money is involved, the live guard has already checked my signature, the commit, the config hash and the three sign-offs before the process started (E17, E18), and only about $10 is at risk (E19, E22).

**I am done when.** I can tell this day aloud in ten minutes without notes, naming each module and each invariant, and for any step I can say which test would catch its failure and which step of this plan taught me to write that test.

---

## Part E checkpoint

I must be able to answer these without notes. The step that teaches each is in brackets.

1. What are the five ETF sleeves, their bands, and the rule for sleeve weights before a regime model exists? (E1)
2. State the satellite sizing rule from scores and volatility, and say why names below the median percentile get zero. (E2)
3. Name the four soft rules that limit turnover and the one exemption that overrides all of them. Why is the exemption necessary? (E3)
4. Why is a mean-variance optimiser fragile, and what does hierarchical risk parity do differently in its three stages? (E4, E5)
5. List the precedence order of risk rules, highest first, and the three automatic kill triggers. Why is the kill state a file? (E7)
6. From bid 50.00 and ask 50.04, compute the buy limit, the sell limit and the spread, and name the three reasons an order is skipped. (E8)
7. On a half-day, when does `trade` stop being allowed and when does `close_out` run? What happens if the broker's clock disagrees with ours? (E9)
8. What does the order id contain, why is nothing in it random, and what does the code do after a timeout that followed acceptance? (E10)
9. Why does a rotation take two sessions, what is the reconciliation tolerance, and what difference trips the kill switch? (E11)
10. Define implementation shortfall and its parts, and name the two quote fields every order must store at submission. (E12)
11. For an annual Sharpe of 1, roughly how many years of daily data does a t statistic of 2 need? What does Gate C therefore test instead of outperformance? (E20)
12. What does the live guard check, in order, and what does it not protect against? Which user may read the live key file, and how is that enforced? (E17, E18)

## Part E time budget

| Step | Topic | Hours |
| --- | --- | --- |
| E1 | Core-satellite construction and the arithmetic of weights | 6 |
| E2 | Volatility-scaled sizing from scores | 5 |
| E3 | Drift thresholds, minimum hold, turnover and the exemption | 6 |
| E4 | Mean-variance and why it is fragile | 8 |
| E5 | Hierarchical risk parity | 6 |
| E6 | Risk limits as code | 8 |
| E7 | Breakers, precedence and the kill switch | 8 |
| E8 | Order types and marketable limits | 5 |
| E9 | Trading windows, half-days and the two clocks | 5 |
| E10 | Intents, idempotent ids, timeouts, adopting the broker's state | 8 |
| E11 | Settlement, settled cash, reconciliation | 8 |
| E12 | Measuring execution | 5 |
| E13 | The Broker protocol and its implementations | 6 |
| E14 | Scheduling and jobs | 10 |
| E15 | Observability | 8 |
| E16 | Backups, restores and replay | 6 |
| E17 | Secrets and least privilege | 5 |
| E18 | SSH signatures and the live guard | 7 |
| E19 | The paper-to-live path | 6 |
| E20 | The statistics of a track record | 7 |
| E21 | Incidents, postmortems and the weekly review loop | 8 |
| E22 | Capital scaling, legal, tax and Shariah limits | 5 |
| E23 | The habit layer | 3 |
| E-last | One trading day in the finished system | 3 |
| | **Total** | **152** |

At 10 to 15 hours a week this is 10 to 15 weeks, which overlaps the build
plan's Phase 4 build weeks (16 to 20) and the dry-run week (21). The 13-week
forward clocks of Phases 4 and 5 are market time, not study time: during
them the work of this part is E21, E23 and the daily reading, about 2 hours
a week.
