# Part B. Markets, quantitative finance and the Shariah layer

Links in this part were verified on 2026-12-01 (checked 2026-12-01).

This part is the domain knowledge under the code. Part A gave me the tools. Here I learn what a US stock trade actually is, what a price series actually measures, how to score a strategy honestly, and what makes a stock halal under the standard the system enforces. Every step ties back to the build plan and to a real file in the trading repo. Where a chapter in `docs/learn/` already teaches a point, I link to it and add only what it lacks.

Two things to know before I start. First, several official hosts refused automated checks from my build environment on 2026-12-01: sec.gov (every page returned 403), aaoifi.org, ifsb.org, sbp.org.pk, spglobal.com, and the fund issuers' own sites. Where a step needs one of them, I say so and I name the document so I can open it by hand; I do not list an unverified link. Second, the trading repo's `docs/API_NOTES.md` is my record of what each external service really says, with dates and quotes. When a fact below comes from there, I say "(from `docs/API_NOTES.md`)", and the original page is listed beside it where it could be verified.

The order matters. B1 to B5 are the market mechanics behind every order the system will send. B6 to B8 are about the instruments: corporate actions, ETFs and the index methodologies. B9 to B14 are the mathematics of returns, risk, skill and cost. B15 to B17 are the Shariah layer. B18 is tax and legal. B19 closes with the benchmark question that every gate depends on.

## Map of Part B

Where each step lands in the build plan and in the code. Files marked "planned" are named in the build plan's repository layout but do not exist in the repo yet; the ones in backticks without that mark exist today.

| Step | Build plan | Invariant or test | Repo file or config |
| --- | --- | --- | --- |
| B1 | C5 order rules | T-ARCH-1 (`tests/invariants/test_arch.py`) | `config/base.yaml` `execution` block; `risk/validator.py` (planned) |
| B2 | A3 feeds, P5-03 | none yet | `config/base.yaml` `universe.min_adv_usd_20d`; `docs/API_NOTES.md` |
| B3 | INV-7, C5 settled cash, P5-02 | T-SETTLE-1, T-LONG-1 (placeholders) | `execution/settle.py` (planned); `tests/invariants/test_placeholders.py` |
| B4 | B4 costs, INV-8, P2-03 | none yet | `config/costs.yaml`; `config/profiles/micro.yaml`; D-16 |
| B5 | C7, P0-06 finding 2, P5-04 | Gate C and D definitions | `docs/adr/0003-gate-definitions.md`; `orders` table |
| B6 | A3, B1 delistings | property test in `tests/unit/test_store_property.py` | `src/ht/store/securities.py`; `src/ht/store/schemas.py` |
| B7 | C1 sleeves, B4 buy-and-hold check | none yet | `config/universe.yaml`; `config/base.yaml` `portfolio` block |
| B8 | A8 `fund_certified`, D-11 | T-HALAL-1 (placeholder) | `config/universe.yaml` `standard` fields; `halal_status` schema |
| B9 | B1 labels, B4 benchmark equity | none yet | `labels/` (planned); `validation/metrics.py` (planned) |
| B10 | B5 metrics, C2 breaker, Gate C | T-RISK-* (placeholders) | `config/risk.yaml`; `risk/breaker.py` (planned) |
| B11 | B1 `residual_rank`, B5 three references, Gate B | Gate B criterion 1 | `labels` table; `docs/adr/0003-gate-definitions.md` |
| B12 | Honest odds, working rule 6, B5 deflated Sharpe | Gate B threshold 0.9 | `experiments` table; `validation/dsr.py` (planned) |
| B13 | B2 features, B6 rung-0 baselines | T-LEAK-1 (placeholder) | `features/price.py`, `features/quality.py` (planned) |
| B14 | B4 costs, C1 drift and hold rules, Gate D | none yet | `config/costs.yaml`; `config/risk.yaml` `max_daily_turnover` |
| B15 | A8 standard and ratios, P1-08, D-01 to D-03 | none yet | `config/base.yaml` `shariah` block; `config/universe.yaml` `prohibited_business` |
| B16 | A8 gate and verdicts, INV-6, Gate A, P1-17 | T-HALAL-1 to T-HALAL-3 (placeholders) | `halal/gate.py` (planned); `docs/adr/0003-gate-definitions.md` |
| B17 | A8 purification, C6, P5-02 | none yet | `purification` table; `halal/purification.py` (planned) |
| B18 | Legal section, C8, P0-03, P4-16, P5-02 | none yet | `activities` table (DIVNRA) |
| B19 | B1 benchmark and proxy, A9, D-04 | none yet | `config/base.yaml` `benchmark` block; `labels/benchmark.py` (planned) |

### B1. How a US stock trade happens

**What I will learn.** Who the participants are (issuers, investors, brokers, dealers, exchanges and other venues, clearing agencies), what an order is, and how a broker is obliged to handle it. I will learn the three order types the build plan talks about: market, limit and stop. I will learn why a "marketable limit" order is a limit order priced so that it should fill at once, and why the plan forbids plain market orders.

**Why the system needs it.** Module spec C5 says every order is a marketable limit order with `time_in_force: day`, a limit band of about plus or minus 0.5% around the quote midpoint, no orders in the first 5 minutes or last 10 minutes of the session, and a cancel after 10 minutes. Those values sit in `config/base.yaml` under `execution`. I cannot defend them until I know what each order type does and what a broker's best-execution duty is. The validator in `risk/validator.py` (planned, not yet built) is the only caller of `broker.submit`, and T-ARCH-1 in `tests/invariants/test_arch.py` already enforces that.

**Resources (free).**
- [Docs] How Stock Markets Work, SEC Office of Investor Education (investor.gov), 30 minutes: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work
- [Docs] Market Participants, SEC (investor.gov), 30 minutes: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work/market-participants
- [Docs] Types of Orders, SEC (investor.gov), 30 minutes: https://www.investor.gov/introduction-investing/investing-basics/how-stock-markets-work/types-orders
- [Docs] Market Order and Stop Order glossary entries, SEC (investor.gov), 15 minutes: https://www.investor.gov/introduction-investing/investing-basics/glossary/market-order and https://www.investor.gov/introduction-investing/investing-basics/glossary/stop-order
- [Standard] FINRA Rule 5310, Best Execution and Interpositioning, FINRA, 45 minutes (read the rule text and the first supplementary material): https://www.finra.org/rules-guidance/rulebooks/finra-rules/5310
- [Docs] Placing Orders, Alpaca documentation, 45 minutes: https://docs.alpaca.markets/docs/orders-at-alpaca

**Do this.**
1. Read the three investor.gov pages and write, in my own words, one paragraph each on market, limit and stop orders, including what can go wrong with each in a fast market.
2. Read the `execution` block of `config/base.yaml`. For each key, write one sentence on which order-type risk it is protecting against. Check my sentences against C5 of the build plan.
3. Read Alpaca's Placing Orders page and list the time-in-force values and order types it supports for US equities. Compare the list with `docs/API_NOTES.md` (the Alpaca trading API section), which records what was read on 2026-11-29.
4. Read FINRA Rule 5310 and write down what "reasonable diligence" asks of a broker. Then answer: why does the plan still price its own limits instead of relying on the broker's duty?
5. Read the `Broker` protocol in C4 of the build plan and the rule "never call a broker's close-position or replace-order endpoints; cancel and resubmit". Write why a replace could double an order and a cancel plus resubmit with a deterministic `client_order_id` cannot (see `docs/learn/03-configuration-clock-and-the-live-guard.md` section 9 for the id scheme).

**I am done when.**
- I can explain, out loud, why a buy limit set at the ask (capped at midpoint times 1.005) usually fills at once but can never pay more than the cap, and what happens to that order if the quote moves away in the 10 minutes before the cancel.
- I can name the three order types and give one failure mode of each in a fast market.
- I can say what FINRA Rule 5310 obliges a broker to do and why the system still sets its own limit prices.

### B2. The quote: NBBO, the consolidated tape and a single venue

**What I will learn.** What a quote is (bid, ask, sizes, venue and time), what the national best bid and offer means in plain words (the highest bid and lowest ask across all the venues that report), and the difference between the consolidated feed that merges every exchange and a single venue's feed. I will learn what Alpaca's free plan gives and withholds: real-time data from IEX only, consolidated (SIP) history once it is 15 minutes old, and 200 historical calls a minute (from `docs/API_NOTES.md`, quoting Alpaca's About Market Data API page).

**Why the system needs it.** Module spec A3 says to request bars with `feed=sip` for all history, because single-venue IEX volume is a few percent of the market and would break the $10M liquidity filter in `universe.min_adv_usd_20d` (`config/base.yaml`). C5 skips a symbol if its quote is over 60 seconds old, a side is missing, or the spread is over 0.5%. P5-03 is the owner's decision between paying for consolidated real-time data and going live on the free feed with skip rules. I need to understand what a stale or single-venue quote can do to a limit price before I can argue either way.

**Resources (free).**
- [Docs] About Market Data API, Alpaca documentation, 45 minutes: https://docs.alpaca.markets/docs/about-market-data-api
- [Docs] Market Data FAQ, Alpaca documentation, 30 minutes: https://docs.alpaca.markets/docs/market-data-faq
- [Docs] Historical bars (the `feed`, `adjustment` and `asof` parameters), Alpaca API reference, 30 minutes: https://docs.alpaca.markets/reference/stockbars
- [Docs] Stocks FAQs, SEC (investor.gov), 20 minutes, for the vocabulary of quotes and venues: https://www.investor.gov/introduction-investing/investing-basics/investment-products/stocks

**Do this.**
1. From the Alpaca pages, write a two-column table: what the free plan gives for real-time and for history, and what the paid plan adds. Check it against the "Plans" paragraph of `docs/API_NOTES.md`.
2. Read `docs/API_NOTES.md` on quote fields (`ap`, `as`, `ax`, `bp`, `bs`, `bx`, `t`) and write the pydantic model I would use for a quote row in `store/schemas.py`, including the venue code. Compare with the `quotes` table in the build plan's data contracts.
3. Work the liquidity example by hand: a stock trades 2 million shares a day at $20 on the consolidated tape. What is its 20-day average dollar volume? If IEX saw 3% of that volume, would the stock pass the $10M filter on IEX data? Write the answer in a comment above `min_adv_usd_20d` in my notes, not in the config.
4. Explain, in a short note, why the plan samples quotes from 09:35 to 09:45 every day (A3) and what that sample is for (B4's half-spread by liquidity bucket).

**I am done when.**
- I can say what SIP and IEX mean, which of them the backtest uses and which the paper account sees, and why the two differ in volume but should agree closely in price for liquid names.
- I can list the free plan's three limits (IEX real time, SIP history after 15 minutes, 200 calls a minute) from memory.
- I can explain what the 09:35 to 09:45 quote sample is for.

### B3. Settlement, T+1, cash versus margin, and why the code enforces cash behaviour

**What I will learn.** What settlement is, that most US securities trades now settle on the next business day (T+1), what a cash account and a margin account are, what Regulation T and FINRA Rule 4210 govern, and what "trading on unsettled funds" means. I will learn the specific fact that drives INV-7: Alpaca offers no cash accounts, every account is a margin account, and under $2,000 of equity the account is limited to 1x buying power and may trade on unsettled funds (from `docs/API_NOTES.md`, quoting Alpaca's support page).

**Why the system needs it.** INV-7 says long-only, cash behaviour: no margin, short selling, options or leverage. Because the broker cannot give a cash account, the system enforces cash behaviour itself. C5 says `execution/settle.py` computes settled cash from our own fills, sale proceeds settle at the start of the next settlement day, and a buy may not exceed the lower of our settled cash and the broker's cash minus open buys. B4 says the backtester uses two days for trades before 2024-05-28 and one day from then. T-SETTLE-1 and T-LONG-1 are placeholders in `tests/invariants/test_placeholders.py`. P5-02 asks the owner's scholar whether a margin-type account limited to 1x is acceptable at all.

**Resources (free).**
- [Docs] Understanding Settlement Cycles, FINRA, 20 minutes: https://www.finra.org/investors/insights/understanding-settlement-cycles
- [Docs] Cash Account and Margin Account glossary entries, SEC (investor.gov), 15 minutes: https://www.investor.gov/introduction-investing/investing-basics/glossary/cash-account and https://www.investor.gov/introduction-investing/investing-basics/glossary/margin-account
- [Standard] Margin Regulation (key topic page), FINRA, 45 minutes: https://www.finra.org/rules-guidance/key-topics/margin-accounts
- [Standard] FINRA Rule 4210, Margin Requirements, FINRA, 1 hour (skim; read the definitions and the maintenance-margin paragraphs): https://www.finra.org/rules-guidance/rulebooks/finra-rules/4210
- [Standard] All Regulations (find Regulation T, Credit by Brokers and Dealers), Federal Reserve Board, 20 minutes: https://www.federalreserve.gov/supervisionreg/reglisting.htm
- [Docs] Can I have a cash account with Alpaca?, Alpaca support, 10 minutes: https://alpaca.markets/support/alpaca-cash-accounts
- [Docs] Margin and Short Selling, Alpaca documentation, 30 minutes: https://docs.alpaca.markets/docs/margin-and-short-selling

**Do this.**
1. Read the FINRA settlement page and write the T+1 rule in one sentence. Then write the function signature and docstring for `settle.py`'s settled-cash calculation as C5 describes it, with the 2024-05-28 switch date as a named constant.
2. Build a four-day example on paper: day 1 sell $100 of stock A, day 1 try to buy $100 of stock B. Under the plan's rule, when can the buy go out? Why does C5 say "a rotation therefore takes two sessions"?
3. Read the Alpaca support page and `docs/API_NOTES.md` (Cash behaviour). List every account-configuration field the start-up assertion will check (`no_shorting`, `max_margin_multiplier`), and write the test that would fail if either were wrong. Note that `pdt_check` does not exist (API_NOTES finding 8).
4. Write down the question the owner must put to his scholar for P5-02, in one neutral paragraph, with the broker's own words quoted from the support page.

**I am done when.**
- I can state the difference between settled cash, broker cash and buying power, and I can say which of the three the plan lets a buy use and why.
- I can give the T+1 rule and the 2024-05-28 switch date and say where both live in the code's design (`execution/settle.py`, planned).
- I can write the P5-02 question for the scholar in one neutral paragraph.

### B4. Day-trading rules, the intraday margin rule, and the regulatory fees that make a $1 order pay 1%

**What I will learn.** What the pattern day trader rule was, and that Alpaca's documentation says FINRA has replaced it with an intraday margin framework that drops the $25,000 minimum and the round-trip count (Alpaca's page, verified below; the investor.gov glossary still describes the older rule). I will learn the three regulatory fees Alpaca passes through: an SEC fee on sells based on principal, the FINRA trading activity fee on sells per share, and the CAT fee on both buys and sells, each rounded up to the nearest cent per day (from `docs/API_NOTES.md`, quoting Alpaca's regulatory fees page; the numeric rates are in the brokerage fee schedule, not on the page).

**Why the system needs it.** B4 of the build plan: regulatory fees per the broker's current schedule, rounded up to a cent per day, and "on a $1 sell, one cent is 1%". API_NOTES finding 1 and decision D-16 changed the plan: the CAT fee is charged on buys too, so the cost model in P2-03 must add a buy-side fee. `config/costs.yaml` still says `regulatory_fees: TBD-P0-06`. The micro profile in `config/profiles/micro.yaml` sets `min_order_usd: 1.00` and `live_max_order_notional_usd: 5`, so at $10 of capital these fees are the single largest cost the system has. INV-8 (daily out, not intraday) is partly a consequence: the plan says a $10 account cannot support intraday trading.

**Resources (free).**
- [Docs] Pattern Day Trader and Day Trading glossary entries, SEC (investor.gov), 15 minutes: https://www.investor.gov/introduction-investing/investing-basics/glossary/pattern-day-trader and https://www.investor.gov/introduction-investing/investing-basics/glossary/day-trading
- [Docs] Frequent Intraday Trading: Understanding the Basics, FINRA, 20 minutes: https://www.finra.org/investors/investing/investment-products/stocks/day-trading
- [Docs] The Intraday Margin Rule, Alpaca documentation, 30 minutes: https://docs.alpaca.markets/us/docs/the-intraday-margin-rule
- [Docs] User Protection (the account protections Alpaca applies), Alpaca documentation, 20 minutes: https://docs.alpaca.markets/docs/user-protection
- [Docs] What are the regulatory fees?, Alpaca support, 20 minutes: https://alpaca.markets/support/regulatory-fees
- [Standard] Section 1, Member Regulatory Fees (Schedule A to the FINRA By-Laws, where the trading activity fee is defined), FINRA, 30 minutes: https://www.finra.org/rules-guidance/rulebooks/corporate-organization/section-1-member-regulatory-fees

**Do this.**
1. Read the two investor.gov entries, then Alpaca's intraday margin page. Write a short dated note: what the old rule required, what Alpaca says replaced it, and what the plan's start-up assertion checks instead (API_NOTES finding 8).
2. From the Alpaca fee page, write the fee model as pseudocode: three fees, which sides each applies to, how each is rounded, and when it is charged (accrued intraday, charged at end of day). Mark the rates as unknown inputs.
3. Compute by hand, with placeholder rates, the total fee on a $1 sell and a $1 buy, rounded up to a cent, as a percentage of the order. Then do the same for a $500 order. Write one sentence on what this does to the economics of the micro profile.
4. Read `docs/decisions-taken-for-the-owner.md` D-16 and the "Design-changing findings" list in `docs/API_NOTES.md`. Draft the ADR outline that P2-03 will need: the fee model, the source of each rate, and the date verified.

**I am done when.**
- I can explain why a one-cent fee is 1% of a $1 order and 0.002% of a $500 order, and why that makes rounding rules, not rates, the thing to get right in `costs.py`.
- I can name the three fees, the side each applies to, and the finding (D-16) that moved the CAT fee onto buys.
- I can say what Alpaca's page says replaced the pattern day trader rule and which account fields the start-up assertion checks instead.

### B5. Paper trading is not reality: fills, fractional shares and notional orders

**What I will learn.** What a paper account simulates and what it does not. From `docs/API_NOTES.md`, quoting Alpaca's paper trading page: paper does not account for market impact, information leakage, latency slippage, queue position for non-marketable limits, price improvement, regulatory fees or dividends; orders fill only when they become marketable; 10% of eligible fills are random partial fills; paper accounts get IEX data only. I will learn what a fractional share and a notional order are, that `notional` takes 2 decimals and `qty` 9 decimals, and that the minimum is $1 worth of shares for over 2,000 US equities.

**Why the system needs it.** C7, "Paper isn't reality": every paper result is also reported cost-adjusted (half-spread plus estimated slippage), the gates use the cost-adjusted number, and every order stores the bid and ask at submission so that is possible. The `orders` table in the data contracts has `bid and ask at submit` for exactly this reason. API_NOTES finding 2 records that Alpaca's pages contradict themselves on whether fractional limit orders are allowed, which only a paper submission settles; P5-04 has the owner repeat one $1 fractional limit order by hand before go-live. Gate C's "not materially below benchmark" and Gate D's "cost budget" (ADR-0003 in `docs/adr/0003-gate-definitions.md`) are both about the paper-to-live gap.

**Resources (free).**
- [Docs] Paper Trading, Alpaca documentation, 30 minutes: https://docs.alpaca.markets/docs/paper-trading
- [Docs] Fractional Trading, Alpaca documentation, 45 minutes: https://docs.alpaca.markets/docs/fractional-trading
- [Docs] Placing Orders (re-read the fractional and notional sections), Alpaca documentation, 20 minutes: https://docs.alpaca.markets/docs/orders-at-alpaca

**Do this.**
1. Write the list of things paper does not simulate, and beside each, the line in the build plan that compensates for it (C7, B4 costs, Gate C and D definitions).
2. Read the fractional trading page and find the two passages that disagree about limit orders. Write the paper test from P0-06 that settles it: which orders to submit, what responses prove which reading.
3. Work out the smallest order the micro profile can send for a $9 stock and a $900 stock, under the $1 minimum and the 9-decimal `qty` rule. Which one must be a notional order?
4. Read the `orders` and `fills` rows of the data contracts in the build plan and explain why `bid and ask at submit` is on `orders` and `fees` is on `fills`.
5. Read the "Still open from the P0-06 question list" section of `docs/API_NOTES.md`. For each Alpaca item, write the one paper call that would answer it and what each possible response would mean for the design.

**I am done when.**
- I can list, without looking, five things a paper fill ignores, and say which number the gates use instead of the raw paper return.
- I can state the fractional order limits ($1 minimum, 2 decimals on `notional`, 9 on `qty`) and the open question about fractional limit orders.
- I can say why `bid and ask at submit` is stored on every order.

### B6. Corporate actions, and why raw and adjusted prices both matter

**What I will learn.** What a split, a reverse split, a cash dividend, a stock dividend, a spin-off, a name or ticker change and a delisting each do to a price series and a position. I will learn why a raw close is what a trader saw on the day and an adjusted close is a derived series for return calculation, and why storing adjusted prices as if they were observations breaks point-in-time discipline. I will learn Alpaca's corporate action types and date fields (`ex_date`, `record_date`, `payable_date`, `process_date`) and the `adjustment` and `asof` parameters of the bars endpoint (from `docs/API_NOTES.md`).

**Why the system needs it.** A3 of the build plan: backfill bars with `adjustment=raw`, derive split- and dividend-adjusted series on read from `corp_actions`, and for renamed tickers request bars as of the old symbol's dates. The source gives no announcement time, so backfilled actions are knowable from the ex-date session open. The `corp_actions` table in `store/schemas.py` and the dated symbol map in `store/securities.py` (`security_for_symbol`, `symbol_for_security`, `listed_on`) already exist. `docs/learn/02-point-in-time-data.md` section 9 teaches why `security_id` is the key and `symbol` a dated attribute; this step adds the market mechanics behind it. B1 of the plan: a cash acquisition exits at the last price, any other delisting takes a minus 30% return, recorded by ADR.

**Resources (free).**
- [Docs] Stock Split and Reverse Stock Splits, SEC (investor.gov), 20 minutes: https://www.investor.gov/introduction-investing/investing-basics/glossary/stock-split and https://www.investor.gov/introduction-investing/investing-basics/glossary/reverse-stock-splits
- [Docs] Dividend, and Ex-Dividend Dates: When Are You Entitled to Stock and Cash Dividends, SEC (investor.gov), 30 minutes: https://www.investor.gov/introduction-investing/investing-basics/glossary/dividend and https://www.investor.gov/introduction-investing/investing-basics/glossary/ex-dividend-dates
- [Docs] Corporate actions endpoint, Alpaca API reference, 45 minutes: https://docs.alpaca.markets/reference/corporateactions-1
- [Docs] Historical bars (`adjustment`, `asof`), Alpaca API reference, 30 minutes: https://docs.alpaca.markets/reference/stockbars
- [Book] Point-in-time data, chapter 02 of the teaching folder, sections 9 and 13, 30 minutes: `docs/learn/02-point-in-time-data.md`

**Do this.**
1. Take a made-up series: closes of 100, 102, 104 then a 2-for-1 split, then 53, 54. Write the raw series, the split-adjusted series, and the daily returns from each. Show which series gives a false minus 49% return.
2. Add a $1 cash dividend with ex-date on the fourth day. Compute the total-return series by hand and compare it with the price-return series. Write both formulas.
3. Read the Alpaca corporate actions reference and list every action type from `docs/API_NOTES.md`. For each, write one line: what it does to quantity, to price, to cash, and whether the `symbol_map` changes.
4. Read `src/ht/store/securities.py` and write a unit test (in my notes, modelled on `tests/unit/test_store.py`) for a ticker reused by a second company after the first delisted: the same symbol on two dates must resolve to two `security_id` values.
5. Read the META and FB example in `docs/API_NOTES.md` (the `asof` parameter) and explain why bars are requested as of the old symbol's dates.

**I am done when.**
- I can compute a split- and dividend-adjusted return series by hand from raw closes and a list of actions, and I can say why the store keeps the raw series and derives the adjusted one on read.
- I can list Alpaca's corporate action types and say which ones change the symbol map.
- I can explain the `asof` parameter with the META and FB example.

### B7. ETFs: creation and redemption, NAV, expense ratios

**What I will learn.** What an exchange-traded fund is, how shares are created and redeemed in large blocks by authorised participants against a basket of holdings, why that keeps the market price near the net asset value, what NAV is, and what an expense ratio costs the holder each year. I will learn the vocabulary the plan uses for the ETF core: sleeves, drift thresholds and the fee of each fund.

**Why the system needs it.** The portfolio is core-satellite: 50 to 70% in halal ETFs across five sleeves (C1, `portfolio.sleeves` in `config/base.yaml`). The eight funds, their fees, inception dates and indices are in `config/universe.yaml`, confirmed against the fund pages on 2026-11-29 (`docs/API_NOTES.md`, ETF core table). The benchmark is itself an ETF, SPUS, and B4 of the plan requires a buy-and-hold of one ETF in the backtester to match an independent dividend-inclusive calculation within costs plus 2 basis points a year. I cannot write that check without knowing what NAV, distributions and the expense ratio do to the holder's return.

**Resources (free).**
- [Docs] Exchange-Traded Fund (ETF), SEC (investor.gov), 20 minutes: https://www.investor.gov/introduction-investing/investing-basics/glossary/exchange-traded-fund-etf
- [Docs] Exchange-Traded Funds and Products, FINRA, 45 minutes: https://www.finra.org/investors/investing/investment-products/exchange-traded-funds-and-products
- [Docs] Net Asset Value and Expense Ratio, SEC (investor.gov), 15 minutes: https://www.investor.gov/introduction-investing/investing-basics/glossary/net-asset-value and https://www.investor.gov/introduction-investing/investing-basics/glossary/expense-ratio
- [Docs] Mutual Funds (for the contrast with a fund that prices once a day at NAV), SEC (investor.gov), 20 minutes: https://www.investor.gov/introduction-investing/investing-basics/investment-products/mutual-funds-and-exchange-traded-1

**Do this.**
1. Read the FINRA page and write, in my own words, how creation and redemption work and why they keep price and NAV close. Then write what a premium or discount to NAV is and when it appears.
2. Open `config/universe.yaml`. For each of the eight funds, compute the annual fee in dollars on a $1,000 position and on a $5 position (the micro profile). Write what the fee does to a buy-and-hold benchmark over five years, compounding.
3. Design the B4 buy-and-hold check: given SPUS raw closes and its cash distributions from `corp_actions`, write the formula for an independent total-return equity series, and state why "within costs plus 2 basis points a year" is the tolerance.
4. Read the `etf_drift_threshold` rule in `config/base.yaml` and the micro profile's override in `config/profiles/micro.yaml`. Explain in one paragraph why a $10 account needs a wider drift band than a $10,000 one.
5. Read A9's rule that a sleeve has zero weight before its fund's inception and that weight goes to US core. Using the inception dates in `config/universe.yaml`, write the sleeve weights the backtest could hold in 2020, 2022 and 2024, at the band midpoints.

**I am done when.**
- I can explain to someone else why an ETF's price does not drift far from its NAV, and I can state the fee and inception date of SPUS, HLAL and MNZL without opening the config.
- I can write the B4 buy-and-hold check as a formula and say what its tolerance is.
- I can explain why the micro profile widens the drift band.

### B8. Shariah index methodologies and what `fund_certified` means

**What I will learn.** That each halal ETF tracks an index built under its provider's own Shariah screening rules, and that providers differ: FTSE Russell's own page says its IdealRatings indices "predominantly rely on market cap to ascertain debt levels, whereas our Yasaar indices rely on debt as a percentage of asset value" (quoted from the LSEG page below). From `docs/API_NOTES.md`, quoting Halal Terminal's methodology page: AAOIFI measures its 30% screens against market capitalisation, DJIM uses a 24-month and S&P a 36-month trailing-average market cap, and FTSE and MSCI use total assets. I will learn that the S&P Shariah and Dow Jones Islamic Market methodology documents live on spglobal.com and the MSCI Islamic methodology on msci.com, and I will read them by hand because both hosts refused automated checks (spglobal.com returned 403; msci.com returned a bot-challenge page) on 2026-12-01.

**Why the system needs it.** A8: ETFs have no computed verdict and follow their own index standards; they trade only from the owner-approved allow-list in `config/universe.yaml`, stored in `halal_status` with origin `fund_certified` and the fund's stated standard, and are re-checked monthly against the vendor's fund screen where one exists. The `standard` field of each entry in `config/universe.yaml` was filled from the index names on 2026-11-29 (`docs/API_NOTES.md`); UMMA is actively managed under Wahed's own screening and its entry says so. D-11 adopted the list provisionally with `owner_approved: false`. The `halal_status` schema in `src/ht/store/schemas.py` already has the `origin` column.

**Resources (free).**
- [Docs] FTSE Russell's Shariah compliant suite of indices, LSEG, 30 minutes: https://www.lseg.com/en/ftse-russell/indices/shariah-compliant
- [Docs] Islamic finance brochure (FTSE Russell Shariah index series overview, PDF), LSEG, 45 minutes: https://www.lseg.com/content/dam/data-analytics/en_us/documents/brochures/islamic-finance-brochure.pdf
- [Docs] Islamic Indexes, MSCI, 20 minutes (landing page; the methodology PDF is linked from it and must be opened by hand): https://www.msci.com/our-solutions/indexes/islamic-indexes
- [Docs] Shariah Screening Methodology, Halal Terminal, 1 hour (the five standards side by side): https://www.halalterminal.com/methodology
- [Paper] The State of Halal ETFs 2026: Every Fund Screened, Holding by Holding, Halal Terminal Research, 1 hour: https://www.halalterminal.com/research/state-of-halal-etfs-2026
- Not linked, open by hand: "S&P Shariah Indices Methodology" and "Dow Jones Islamic Market Indices Methodology" on spglobal.com, and "MSCI Islamic Index Series Methodology" on msci.com. Record the version date of each in my notes.

**Do this.**
1. Build a table with one row per standard (AAOIFI, S&P, DJIM, FTSE, MSCI) and columns: business screen, debt ratio and its denominator, cash and interest-bearing securities ratio, impermissible income cap, averaging window. Fill it from the Halal Terminal methodology page and `docs/API_NOTES.md` first, then correct it from the provider documents I open by hand, noting each source and date.
2. For each fund in `config/universe.yaml`, write which row of my table governs it, from the `standard` field. Note that UMMA has no index.
3. Write the `halal_status` row the system would store for SPUS today: `origin: fund_certified`, `standard` from the config, `verdict: compliant`, the ratio columns empty. Explain why the ratio columns are empty for a fund and full for a stock.
4. Read the ETF study's holding-by-holding figures. Write one paragraph: if 74.7% of SPUS's covered weight passes all five standards (from `docs/API_NOTES.md`, quoting the study), what does `fund_certified` promise and what does it not promise?

**I am done when.**
- I can explain why two reputable halal funds can hold different stocks while both being "Shariah compliant", and I can say what the owner is certifying when he sets `owner_approved: true`.
- I can fill the five-standard table (denominator, threshold, averaging window) from memory for AAOIFI, S&P, DJIM, FTSE and MSCI, with the source and date beside each cell in my notes.
- I can write the `halal_status` row for an ETF and say why its ratio columns are empty.

### B9. Returns arithmetic: simple and log returns, total and price return, annualising, volatility

**What I will learn.** The simple return (price now over price before, minus one), the log return (the natural log of that ratio), when they are close and when they are not, why log returns add over time and simple returns compound, and why cross-sectional work (averaging across stocks on a date) uses simple returns. Total return includes distributions reinvested; price return does not. Annualising a mean daily return and a daily standard deviation uses different factors (252 and the square root of 252) and only holds under assumptions I should be able to name. I will learn why daily returns have heavy tails and what that does to any estimate of volatility.

**Why the system needs it.** B1 of the plan: labels are computed on total-return prices from the fill bar at or after 09:35 to the same bar `horizon_days` sessions later; close-to-close labels are wrong because they include the overnight move. `fwd_ret` and `fwd_excess` in the `labels` table are returns, and `residual_rank` is built from them. B4: the backtest's benchmark equity is total return entered at the same fill bar. `docs/API_NOTES.md` notes that Halal Terminal's twelve-month ETF figures are price returns, not total returns, which is exactly the distinction this step teaches. Every metric in B5's table (Sharpe, Sortino, drawdown, IC) is computed from these series by `validation/metrics.py` (planned).

**Resources (free).**
- [Video] 1. Introduction, Financial Terms and Concepts (MIT 18.S096, Fall 2013), MIT OpenCourseWare, 1 hour: https://www.youtube.com/watch?v=wvXDB9dMdEo
- [Video] 3. Probability Theory (MIT 18.S096), MIT OpenCourseWare, 1.5 hours: https://www.youtube.com/watch?v=f9XFM8YLccg
- [Course] Topics in Mathematics with Applications in Finance, MIT OpenCourseWare course page and lecture notes, 1 hour to orient: https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/ and https://ocw.mit.edu/courses/18-s096-topics-in-mathematics-with-applications-in-finance-fall-2013/pages/lecture-notes/
- [Course] LLN and CLT, QuantEcon Intermediate Quantitative Economics with Python, 2 hours: https://python.quantecon.org/lln_clt.html
- [Course] Heavy-Tailed Distributions, QuantEcon, 2 hours: https://python.quantecon.org/heavy_tails.html

**Do this.**
1. In a notebook, take a series of ten made-up closes. Compute simple and log returns, sum the log returns, compound the simple returns, and check both give the same ten-day return. Then show a case (a 50% fall then a 100% rise) where the average simple return is misleading.
2. Add a distribution and build the total-return series as in B6. Compute the price return and the total return over the same window and write the gap.
3. Write `annualise_return` and `annualise_vol` functions with docstrings that state the assumptions (independent, identically distributed daily returns). Test them on a synthetic normal series with hypothesis, in the style of `tests/unit/test_store_property.py`.
4. Work through the QuantEcon heavy-tails lecture and reproduce its comparison of a normal and a heavy-tailed sample. Write three sentences on what this means for a volatility estimate from 20 days of returns, which is the window B1 uses for the triple-barrier width.
5. Write the label window of B1 as code comments: decision time 08:30 New York, fill bar at or after 09:35, end bar `horizon_days` sessions later, total-return prices. Say in one line why close-to-close is wrong here.

**I am done when.**
- I can convert between simple and log returns in my head for small moves, I can explain to someone why the square root of 252 appears in the volatility formula and when it is wrong, and I can state the difference between price and total return with a number from my own notebook.
- My `annualise_return` and `annualise_vol` functions pass a hypothesis test on synthetic data.
- I can state B1's label window (08:30 decision, fill bar at or after 09:35, end bar `horizon_days` later, total-return prices) and why close-to-close is wrong.

### B10. Risk-adjusted measures: Sharpe, Sortino, maximum drawdown, hit rate and payoff

**What I will learn.** The Sharpe ratio as William Sharpe defines it on his own page: the mean of a differential return over its standard deviation, with attention to the choice of benchmark and the period. The Sortino ratio replaces the standard deviation with downside deviation (the root mean square of returns below a target). Maximum drawdown is the largest fall from a peak of the equity curve, and recovery time is how long the curve took to regain the peak. Hit rate is the share of trades or days that were positive; payoff ratio is the average win over the average loss. Value at risk is a quantile of the loss distribution and the MIT lecture shows its limits.

**Why the system needs it.** B5's metric table lists net Sharpe and Sortino, maximum drawdown and recovery time, hit rate and payoff ratio. `config/risk.yaml` has `drawdown_halve_satellite: -0.10` and `drawdown_core_only: -0.20`, both measured from peak, and `daily_loss_block: -0.04` from the previous close; `risk/breaker.py` (planned) tracks them. Gate C requires maximum drawdown within the benchmark's plus 5 points (ADR-0003). The mission statement says "with no worse drawdown". Every one of these words must mean one exact computation in `validation/metrics.py` before any gate is measured.

**Resources (free).**
- [Paper] The Sharpe Ratio, William F. Sharpe (author's page at Stanford), 1.5 hours: https://web.stanford.edu/~wfsharpe/art/sr/sr.htm
- [Video] 7. Value At Risk (VAR) Models (MIT 18.S096), MIT OpenCourseWare, 1.5 hours: https://www.youtube.com/watch?v=92WaNz9mPeY
- [Video] 14. Portfolio Theory (MIT 18.S096), MIT OpenCourseWare, 1.5 hours: https://www.youtube.com/watch?v=ywl3pq6yc54
- [Course] Refresher Readings index, CFA Institute, 30 minutes to find the portfolio risk and return readings; some are free to read: https://www.cfainstitute.org/insights/professional-learning/refresher-readings
- Paid, optional: Grinold and Kahn, Active Portfolio Management, for the formal treatment of these measures on active returns.

**Do this.**
1. Read Sharpe's page and write the ratio's definition, then compute it by hand for a synthetic series of 20 daily returns with a zero benchmark. Annualise it and say which factor I used and why.
2. Write `max_drawdown(equity)` returning the depth, the peak date, the trough date and the recovery date. Test it with hypothesis: the drawdown of a monotonically rising series is zero, and adding a constant to every equity value changes nothing.
3. Write `sortino(returns, target=0)` and show on one synthetic series how a strategy with the same Sharpe can have a different Sortino.
4. Compute hit rate and payoff ratio for two made-up strategies: one that wins 70% of days by small amounts and loses big, one that wins 40% by large amounts. Write which the plan's "how does it win: often, or big?" question is asking about.
5. Read `config/risk.yaml` and write the exact arithmetic the breaker needs for `daily_loss_block` (from the previous close) and for the two drawdown limits (from the running peak), including what "peak" means after a deposit of new cash.

**I am done when.**
- I can compute Sharpe, Sortino and maximum drawdown by hand on a short series and get the same answers as my functions, and I can say why Gate C compares drawdowns rather than returns alone.
- My `max_drawdown` passes the two hypothesis properties (zero on a rising series, invariant to adding a constant).
- I can state the three breaker thresholds in `config/risk.yaml` and what each is measured from.

### B11. Beta, residual return, active return, tracking error and the information ratio: measure skill, not the market

**What I will learn.** Beta as the slope of a stock's returns on the benchmark's returns (a regression), the residual as what the benchmark does not explain, and active return as the portfolio's return minus the benchmark's. Tracking error is the standard deviation of active return; the information ratio is mean active return over tracking error. I will learn why total-return Sharpe on a portfolio that is 50 to 70% ETFs mostly measures the ETFs, and why the training target removes beta times benchmark and demeans within sector before ranking.

**Why the system needs it.** This is B5's "measure skill, not the market": gate statistics use daily active return against three references: the benchmark, the best rung-0 baseline, and a policy portfolio with the same sleeve weights and the satellite replaced by the cap-weighted halal universe. Gate B passes only if the information ratio of daily active return is above zero against all three with a 90% stationary-bootstrap interval that excludes zero (ADR-0003). B1 defines `residual_rank`: forward return minus trailing 252-day beta times benchmark return, demeaned within sector, ranked across the universe each date. The `labels` table holds `fwd_excess` and `residual_rank` as separate columns for this reason. Gate C's "not materially below benchmark" is "no worse than minus one standard deviation of tracking error".

**Resources (free).**
- [Course] Linear Regression in Python, QuantEcon, 2 hours: https://python.quantecon.org/ols.html
- [Video] 15. Factor Modeling (MIT 18.S096), MIT OpenCourseWare, 1.5 hours: https://www.youtube.com/watch?v=ro07evEWbCE
- [Video] 16. Portfolio Management (MIT 18.S096), MIT OpenCourseWare, 1.5 hours: https://www.youtube.com/watch?v=8TJQhQ2GZ0Y
- [Course] AR(1) Processes, QuantEcon, 1 hour (for the idea of a time-varying estimate like a rolling beta): https://python.quantecon.org/ar1_processes.html
- Paid, optional: Grinold and Kahn, Active Portfolio Management, chapters on the information ratio and the fundamental law of active management.

**Do this.**
1. Simulate a benchmark series and a stock with beta 1.3 plus noise. Estimate beta by ordinary least squares over 252 days, then by a rolling 252-day window. Plot the rolling estimate and note how much it moves with no change in the true beta.
2. Build three toy portfolios: 100% benchmark, 60% benchmark plus 40% stock picks with zero skill, 60% benchmark plus 40% picks with a little skill. Compute total-return Sharpe and the information ratio of active return for each. Write one paragraph on which number separates the third from the second.
3. Implement `residual_rank` for one date by hand on five made-up stocks in two sectors: subtract beta times benchmark return, demean within sector, rank. Show that subtracting a single benchmark number from every stock would not have changed the rank order, which is the point B1 makes.
4. Write the formula for tracking error and the information ratio, then compute Gate C's threshold ("minus one standard deviation of tracking error") on a synthetic 13-week active series.
5. Read ADR-0003 Gate B criterion 1 and write what a stationary bootstrap is for, in two sentences, with a note to return to it in the validation part.
6. Build the policy portfolio from B5 on paper: the same sleeve weights as the real portfolio, with the satellite replaced by the cap-weighted halal universe. Write why beating this reference is a stricter test than beating SPUS alone.

**I am done when.**
- I can explain why a 60% ETF portfolio with zero stock-picking skill can show a high Sharpe and an information ratio near zero, and I can compute `residual_rank` for a date by hand.
- I can name the three references Gate B's active return is measured against and the bootstrap condition on the information ratio.
- I can define tracking error and compute Gate C's 'not materially below' threshold from an active series.

### B12. Efficient markets and why "no edge" is a respectable finding

**What I will learn.** The efficient-markets argument in plain words: prices already reflect available information, so a predictable pattern is competed away by the people who find it, and after costs most active managers do not beat a cheap index. I will learn the two modern pieces of evidence that matter most here: Berk and Green's model of why rational mutual-fund flows erase measured skill, and Harvey, Liu and Zhu's finding that hundreds of published return factors mean the usual significance thresholds are far too low. I will learn why the honest response is to count every trial, which is what the deflated Sharpe ratio does.

**Why the system needs it.** The build plan's "Honest odds": most retail ML strategies fail to beat a cheap index after costs; a correct finding of no edge is an acceptable result; a leaky backtest that shows an edge is a failure. Working rule 6: log every experiment, including failures, because the count feeds the deflated Sharpe ratio (B5, Gate B threshold 0.9 in ADR-0003). The `experiments` table keeps failures. `docs/learn/01-the-big-picture.md` section 3 teaches the benchmark and the honest odds; this step gives the literature behind them.

**Resources (free).**
- [Paper] Mutual Fund Flows and Performance in Rational Markets, Berk and Green, NBER working paper w9275, 2 hours (read the introduction and conclusion closely): https://www.nber.org/papers/w9275
- [Paper] . . . and the Cross-Section of Expected Returns, Harvey, Liu and Zhu, NBER working paper w20592, 2 hours (introduction, the count of factors, and the proposed t-statistic hurdle): https://www.nber.org/papers/w20592
- [Paper] Quantitative Research (Marcos López de Prado's own site; the papers on backtest overfitting and the probabilistic and deflated Sharpe ratio are listed under Innovations), 1 hour to orient: https://www.quantresearch.org/ and https://www.quantresearch.org/Innovations.htm
- [Book] The big picture, chapter 01 of the teaching folder, section 3, 20 minutes: `docs/learn/01-the-big-picture.md`
- Paid, optional: López de Prado, Advances in Financial Machine Learning, the chapters on backtesting and the deflated Sharpe ratio.

**Do this.**
1. Write the efficient-markets argument in five sentences, then write the strongest objection to it in three. Say where this project sits: it does not assume either; it measures.
2. From Harvey, Liu and Zhu, write down the number of factors they count and the t-statistic hurdle they propose. Then explain, in one paragraph, how running 50 feature sets through a backtest and reporting the best one is the same mistake.
3. Simulate it: generate 50 random daily return series with zero mean over 3 years, compute each one's Sharpe, and report the best. Repeat 200 times and record how often the best Sharpe exceeds 1. Keep the notebook; it is the intuition behind `validation/dsr.py` and the gate-calibration task (B5, `calibration.py`).
4. Read working rule 6 and the `experiments` table in the build plan. Write the one-line rule for what counts as a trial ("any configuration whose out-of-sample result was viewed") on a card above my desk.

**I am done when.**
- I can explain to a friend why a backtest Sharpe of 1.5 from the best of many tries is weak evidence, and I can say what number the project reports instead and why the gate threshold is 0.9.
- My 50-strategies simulation notebook runs and I can quote its result (how often the best of 50 zero-skill strategies shows a Sharpe above 1).
- I can state the project's definition of a trial from working rule 6.

### B13. The factor literature as orientation: size, value, momentum, reversal, quality

**What I will learn.** Just enough of the empirical asset-pricing literature to understand the price and quality features in B2 of the build plan: the Fama and French size and value factors and how they are built from sorted portfolios, the momentum factor (12-month return skipping the most recent month), the one-week and one-month short-term reversal effect, the gross profitability premium behind "quality", and why momentum has crashes. I will use Kenneth French's data library as the reference for how each factor is constructed and as a free source of factor returns to check my own computations against.

**Why the system needs it.** B2's price and volume family: 1, 3, 6 and 12-month momentum, 1-week reversal, volatility, volume surge, overnight gap. The quality and value family: gross profitability, accruals, earnings yield, free-cash-flow yield. Rung 0 of the model ladder (B6) includes top-decile 12-month momentum among halal stocks as a baseline everything must beat. The regime model's features include market breadth and benchmark trend. These are not the system's edge; they are the vocabulary of the features and the baselines, and the literature tells me what sign and size to expect so I can catch a bug when a feature's sign is reversed.

**Resources (free).**
- [Docs] Kenneth R. French Data Library, Tuck School of Business at Dartmouth, 1 hour to orient: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
- [Docs] Description of Fama/French Factors (how SMB, HML, RMW and CMA are built), 45 minutes: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/f-f_5_factors_2x3.html
- [Docs] Detail for Monthly Momentum Factor (Mom), 20 minutes: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/Data_Library/det_mom_factor.html
- [Paper] Profitability of Momentum Strategies: An Evaluation of Alternative Explanations, Jegadeesh and Titman, NBER working paper w7159, 2 hours: https://www.nber.org/papers/w7159
- [Paper] Fads, Martingales, and Market Efficiency, Lehmann, NBER working paper w2533 (the short-term reversal evidence), 1.5 hours: https://www.nber.org/papers/w2533
- [Paper] The Other Side of Value: Good Growth and the Gross Profitability Premium, Novy-Marx, NBER working paper w15940, 1.5 hours: https://www.nber.org/papers/w15940
- [Paper] Momentum Crashes, Daniel and Moskowitz, NBER working paper w20439, 1.5 hours: https://www.nber.org/papers/w20439

**Do this.**
1. From the factor description page, write the construction of SMB and HML as a recipe: the sorting variables, the breakpoints, the rebalancing date. Then write the momentum recipe from the Mom detail page, including the skip month.
2. Download the monthly factor file from the data library and compute the mean, standard deviation and Sharpe of each factor since 1990. Keep the numbers; they are the "expected size" I compare my own features against later.
3. Write the B2 price features as formulas with explicit windows: 12-month momentum skipping the last month, 1-week reversal, 20-day volatility, volume surge against a 60-day average, overnight gap. For each, write the sign the literature predicts for the next 5 days.
4. Read Novy-Marx's definition of gross profitability and write it in XBRL terms I will later map in `halal/standard.py`'s sibling tag map for fundamentals: which income-statement and balance-sheet items, which period.
5. Read Momentum Crashes and write one paragraph on why a regime feature (B2's regime family) might matter for a momentum baseline.
6. Write the B2 rule "winsorised at per-date quantiles and rank-normalised per date, nothing fitted on the full sample" as a function signature and explain, with the factor recipes in mind, why fitting the normalisation on the full sample would leak.

**I am done when.**
- I can state how each of size, value, momentum, reversal and profitability is measured, the sign the literature expects over a short horizon, and I can reproduce one factor's long-run Sharpe from the data library file.
- I can write the B2 price features as formulas with explicit windows.
- I can explain why top-decile 12-month momentum is a rung-0 baseline and not a feature the system takes credit for.

### B14. Transaction costs: spreads, slippage, market impact, and the fee that is 1%

**What I will learn.** The three layers of cost: the half-spread paid by crossing from midpoint to the ask or bid, slippage from the price moving between decision and fill, and market impact from my own order moving the price. I will learn why impact grows with order size relative to volume, which the arXiv survey below documents across markets, and why for a $10 account impact is zero but fees and rounding dominate. I will learn what "cost drag" and "turnover" mean in B5's metric table.

**Why the system needs it.** B4 of the plan: fills at the fill bar's open plus half-spread and slippage, provided the price is inside the limit band; half-spread by liquidity bucket from the sampled 09:35 to 09:45 quotes; volatility-scaled slippage; regulatory fees rounded up to a cent per day. `config/costs.yaml` holds `half_spread_by_liquidity_bucket`, `slippage_vol_scale` and `regulatory_fees`, all `TBD-P2-03` or `TBD-P0-06` today. Gate D's cost budget is the modelled cost plus 5 basis points per order (D-12: "about the free data feed's typical half-spread on a liquid name"). The portfolio rules in C1 (minimum hold of 5 days, trade only on drift, `max_daily_turnover: 0.25` in `config/risk.yaml`) exist to cut these costs.

**Resources (free).**
- [Paper] How markets slowly digest changes in supply and demand, Bouchaud, Farmer and Lillo, arXiv 0809.0822, 3 hours (read sections on the bid-ask spread and on market impact; skip the theory you do not need yet): https://arxiv.org/abs/0809.0822
- [Docs] What are the regulatory fees?, Alpaca support, 15 minutes (re-read from B4): https://alpaca.markets/support/regulatory-fees
- [Video] 16. Portfolio Management (MIT 18.S096), the parts on implementation and turnover, 30 minutes (re-watch from B11): https://www.youtube.com/watch?v=8TJQhQ2GZ0Y
- [Docs] Market Data FAQ, Alpaca documentation, for what quotes the free plan supplies to a spread model, 15 minutes: https://docs.alpaca.markets/docs/market-data-faq

**Do this.**
1. Take a quote: bid 49.98, ask 50.02. Compute the midpoint, the spread in dollars and in basis points, and the half-spread cost of a buy at the ask on $1,000 and on $1. Then add a one-cent fee rounded up and recompute the all-in cost in basis points for both sizes.
2. Write `estimate_cost(notional, half_spread_bps, vol_20d, fees)` as pseudocode matching B4: half-spread by bucket, slippage scaled by volatility, fees rounded up to a cent per day. State what "per day" means when several sells happen on one day.
3. Design the liquidity buckets: given the 20-day average dollar volume, propose three to five buckets and say how the daily 09:35 to 09:45 quote sample (A3) would fill in a half-spread for each. This becomes the ADR P2-03 requires.
4. Compute the annual cost drag of 25% daily turnover at 10 basis points per trade, and compare it with the fee of SPUS from `config/universe.yaml`. Write one sentence on what this says about the satellite's hurdle.
5. Read D-12 in `docs/decisions-taken-for-the-owner.md` and explain why Gate D's margin is 5 basis points and not 1 or 50.

**I am done when.**
- I can estimate the all-in cost of a round trip for a liquid name at two account sizes, and I can explain why minimum hold and drift thresholds are cost controls, not trading signals.
- I can write B4's cost model as pseudocode with the three layers and the per-day rounding rule.
- I can defend the 5 basis point Gate D margin (D-12) in two sentences.

### B15. The Shariah layer I: AAOIFI, Shariah Standard 21, the ratios and the business screen

**What I will learn.** What AAOIFI is (the Accounting and Auditing Organization for Islamic Financial Institutions, the standard-setter whose Shariah standards most screening vendors offer), what its Shariah Standard 21 on financial papers says in the build plan's reading: interest-bearing debt at most 30% of market capitalisation, interest-bearing deposits at most 30% of market capitalisation, prohibited income at most 5% of total income. I will learn that the project has not yet verified these against the standard's text: the plan's source link returned 404 on 2026-11-29 (`docs/API_NOTES.md`), aaoifi.org refused my automated checks on 2026-12-01, and GAP-008 in `docs/learn/05-bugs-and-known-gaps.md` tracks it. I will learn the business screen: a company whose main activity is prohibited fails regardless of ratios, and the system implements it with an SIC code list plus interest income over total income plus segment revenue where tagged.

**Why the system needs it.** The `shariah` block of `config/base.yaml`: `standard: AAOIFI`, `standard_version: "SS 21, clauses 3 and 4"`, the three thresholds, `market_cap_basis: avg_36m` (provisional, D-02), `doubtful_counts_as_excluded: true`, `unknown_blocks_buys: true`, `unknown_forces_sell_after_sessions: 3`. The `prohibited_business.sic_codes` list in `config/universe.yaml` is a draft (D-11, GAP-001). A8: `halal/standard.py` holds the standard, a versioned map from XBRL tags to debt, deposits, interest income and total income, and market cap is cover-page shares outstanding times the unadjusted close, corrected for splits between the two dates. P1-08's done-when is "ratios reproduce by hand for 10 companies". That is the exercise here, on paper first.

**Resources (free).**
- [Docs] Shariah Screening Methodology, Halal Terminal, 1 hour (how AAOIFI, DJIM, FTSE, MSCI and S&P are computed side by side, with a worked example): https://www.halalterminal.com/methodology
- [Docs] Zoya API Reference (the `advancedCompliance.report` fields: businessScreen, financialScreen, debtToMarketCapRatio, securitiesToMarketCapRatio), 45 minutes: https://developer.zoya.finance/docs
- [Docs] FTSE Russell's Shariah compliant suite of indices, LSEG, 20 minutes (re-read: market cap versus asset value as the denominator): https://www.lseg.com/en/ftse-russell/indices/shariah-compliant
- [Book] The big picture, chapter 01 of the teaching folder, section 2 (what "halal" means at the level of this project), 20 minutes: `docs/learn/01-the-big-picture.md`
- Not linked, obtain by hand: AAOIFI Shariah Standard No. 21, Financial Paper (Shares and Bonds), from aaoifi.org or a printed copy of the Shariah Standards. The owner supplies it (GAP-008). Until then every threshold in the config is "from the build plan, not verified".
- Not linked, open by hand: the SEC's Standard Industrial Classification (SIC) code list on sec.gov, which returned 403 to automated checks on 2026-12-01.

**Do this.**
1. Write the three AAOIFI ratios as formulas with named numerator and denominator, and beside each the config key that holds its threshold. Mark the source as "build plan, unverified" until the standard's text is in hand.
2. Pick one real company's latest 10-K (by hand, on EDGAR). Find interest-bearing debt, cash and interest-bearing securities, interest income and total revenue, and the cover-page shares outstanding. Compute the three ratios with a spot market cap. This is one of the ten hand checks P1-08 needs.
3. Recompute the debt ratio with a 36-month average market cap (use month-end closes). Write down how far the verdict is from flipping, which is A8's "distance to each threshold" feature.
4. Read `prohibited_business.sic_codes` in `config/universe.yaml`. For five codes, look up the SIC description by hand and decide whether the code is clearly prohibited, clearly fine, or needs review (the list already flags 7999). Write the review note the owner needs for D-11.
5. Read `docs/decisions-taken-for-the-owner.md` D-01 to D-03 and write, in one paragraph each, what was decided, what was left to the owner, and what the config key is.
6. Read A8's market-cap rule (cover-page shares outstanding times the unadjusted close, corrected for any split between the two dates) and the `shares_outstanding` table in the data contracts. Write the arithmetic for a company that reported 100 million shares on its cover page and then split 3-for-1 before the pricing date, and say which `known_at` governs when the ratio is usable (A5's `usable_from`).

**I am done when.**
- I can compute the three ratios for one company by hand from its filing and say whether it passes under spot and under a 36-month average, and I can explain why the thresholds in the config are still marked unverified.
- I can describe the business screen's three parts (SIC list, interest income over total income, segment revenue) and what `unverified` means for a name.
- I can state D-01, D-02 and D-03 and the config key each touches.

### B16. The Shariah layer II: why screeners disagree, verdicts, and what the scholar decides versus what code decides

**What I will learn.** Why two screeners can disagree on the same stock: different thresholds (30% versus a third), different denominators (market capitalisation versus total assets), different averaging windows (spot, 24 months, 36 months), different revenue classification, and different filing dates. From `docs/API_NOTES.md`, quoting Halal Terminal's ETF study: only 74.7% of SPUS's covered weight passes all five standards, and SPUS and HLAL share 67.6% of portfolio weight. I will learn the four verdicts the system uses (`compliant`, `non_compliant`, `doubtful`, `unknown`) and how the vendors' statuses map to them (Zoya's QUESTIONABLE to `doubtful`, UNRATED to `unknown`; Halal Terminal's Questionable means "treat as review required"). I will learn the division of labour: the scholar chooses the standard, the basis and the edge cases; the code applies them identically every day and never lets a model or Claude override them.

**Why the system needs it.** INV-6, hard rules beat judgement: the halal gate blocks buys, a sell that reduces a position is always allowed, and `risk/validator.py` is the only caller of `broker.submit`. A8's gate: a buy needs today's vendor verdict `compliant` and a computed verdict that is not `non_compliant`; disagreement excludes the symbol and is logged. An `unknown` holding blocks further buys, alerts the owner, and is sold only after 3 consecutive sessions or on the owner's instruction, because a vendor outage must never liquidate the portfolio. T-HALAL-1 to T-HALAL-3 are placeholders in `tests/invariants/test_placeholders.py`. Gate A's agreement criteria (ADR-0003: 95% on financial ratios, 90% overall, at most 2% we pass that the vendor fails) are measured by P1-17. `docs/learn/01-the-big-picture.md` section 11 teaches INV-6.

**Resources (free).**
- [Paper] The State of Halal ETFs 2026: Every Fund Screened, Holding by Holding, Halal Terminal Research, 1.5 hours (the disagreement figures and their method): https://www.halalterminal.com/research/state-of-halal-etfs-2026
- [Docs] Zoya API Reference (statuses COMPLIANT, NON_COMPLIANT, QUESTIONABLE, UNRATED and their meaning), 30 minutes: https://developer.zoya.finance/docs
- [Docs] Shariah Screening Methodology, Halal Terminal, the verdict and "bases disagree" sections, 30 minutes: https://www.halalterminal.com/methodology
- [Book] The big picture, chapter 01 of the teaching folder, section 11 (INV-6), 20 minutes: `docs/learn/01-the-big-picture.md`

**Do this.**
1. Using the table from B8 and the ratios from B15, construct one made-up company that passes AAOIFI on market cap and fails FTSE on total assets. Write the numbers. This is why `bases_disagree` exists in Halal Terminal's output (`docs/API_NOTES.md`).
2. Write the verdict mapping as a Python dictionary for each vendor from `docs/API_NOTES.md`, and the one-line rule for what a buy needs (vendor `compliant` and computed not `non_compliant`). Write the test case where the two disagree.
3. Walk through the `unknown` rule day by day for a vendor outage lasting four sessions: what happens to buys, to holdings, to alerts, and on which session a sale would occur. Compare with the T-HALAL-3 docstring in `tests/invariants/test_placeholders.py`.
4. Write two lists titled "the scholar decides" and "the code decides". Put the standard, the market-cap basis, edge cases, purification practice and the margin-type account question in the first; thresholds applied, verdict storage, gate order, sell-always rule and logging in the second. Check each item against INV-6 and the `shariah` block.
5. Read the Gate A agreement criteria in `docs/adr/0003-gate-definitions.md` and write how P1-17 would classify each disagreement as a data error or a method difference, with one example of each.
6. Read `docs/API_NOTES.md` on the two vendors' free tiers (Halal Terminal: 500 tokens a month at 5 tokens a screen; Zoya: a sandbox with randomised data) and D-10. Write why the free path can build and test the client but cannot sign Gate A, and what `ht doctor` in `src/ht/cli.py` does with a `sandbox-` key (D-17).

**I am done when.**
- I can explain why 74.7% is not a scandal but a consequence of five standards, and I can state the halal gate rule, the sell-always rule and the three-session rule from memory.
- I can map Zoya's and Halal Terminal's statuses onto the four verdicts.
- I can list what the scholar decides and what the code decides without mixing the two.

### B17. Purification, idle-cash interest, zakat basics, and the sukuk sleeve

**What I will learn.** Purification is giving away the share of a dividend that came from impermissible income, and any interest received on idle cash; the screeners report a purification percentage per stock (Halal Terminal: "purification rates are percentages of dividends"; Zoya: `purificationRatio`, from `docs/API_NOTES.md`). Zakat is the annual obligatory charity on wealth above a threshold; its computation for a portfolio is the owner's and his scholar's, and the system's job is only to keep the records they need. A sukuk is a certificate representing an ownership share in an asset or venture, structured to pay returns without interest; the Islamic Development Bank describes itself as an issuer in the sukuk market on its investor relations page, and SPSK tracks the Dow Jones Sukuk Total Return (No Coupon Reinvestment) index (`config/universe.yaml`, confirmed in `docs/API_NOTES.md`).

**Why the system needs it.** A8: `purification.py` records the impermissible share of each dividend, the impermissible income per share held, and any idle-cash interest, for the owner to act on per his scholar. The `purification` table (date, security_id, impermissible dividend share, impermissible income per share held, idle-cash interest) is in the data contracts. C6: dividends and interest from the broker's activities populate it; `docs/API_NOTES.md` lists the activity types DIV, DIVNRA (withholding) and INT. P5-02: the owner opts out of idle-cash interest where possible. The sukuk sleeve is 0 to 15% of the portfolio (`portfolio.sleeves.sukuk` in `config/base.yaml`) and SPSK is one of only three funds with enough history for backtests (A9). On zakat and sukuk I wanted IsDB Institute or IFSB material; both hosts refused automated checks on 2026-12-01, so below I link only what IsDB's main site offers and I mark the rest for the scholar.

**Resources (free).**
- [Docs] Shariah Screening Methodology, Halal Terminal, the purification section, 30 minutes: https://www.halalterminal.com/methodology
- [Docs] Zoya API Reference (`purificationRatio` on `basicCompliance.report`), 15 minutes: https://developer.zoya.finance/docs
- [Docs] Investor Relations (IsDB's sukuk programme and issuance history), Islamic Development Bank, 30 minutes: https://www.isdb.org/investor-relations
- [Docs] About IsDB, Islamic Development Bank, 15 minutes: https://www.isdb.org/about-isdb
- Not linked, obtain by hand: AAOIFI Shariah Standard No. 35 (Zakat) and the IFSB's published standards on sukuk, from aaoifi.org and ifsb.org. Rates and thresholds for zakat are not stated here because no source could be verified; the owner's scholar supplies them.

**Do this.**
1. Write the purification arithmetic: a holding of 10 shares receives a $0.50 dividend with a 3% purification rate. Compute the amount to give away. Then write the `purification` row the system would store, with every column.
2. Read the activity types in `docs/API_NOTES.md` and write the mapping from DIV, DIVNRA and INT activities to the `purification` table and to the ledger's cash. Note what DIVNRA (withholding) means for the amount actually received, and link it to B18.
3. Read the IsDB investor relations page and write, in my own words, what a sukuk is and how it differs from a bond, with one sentence on why a sukuk index fund can sit in a halal portfolio while a bond fund cannot. Mark anything I could not source as "ask the scholar".
4. Write the list of records the owner would need at year end for zakat on this portfolio: positions and cash on the chosen date, their market values, and the ledger's history. Do not compute zakat; write where in the data contracts each record lives.
5. Draft the question for P5-02 on idle-cash interest: what the broker pays, how to opt out, and what to do with any interest received before the opt-out.

**I am done when.**
- I can compute a purification amount from a dividend and a rate, name the ledger and table rows it comes from, and explain what a sukuk is in two sentences without using the word "bond" except to contrast.
- I can name the broker activity types (DIV, DIVNRA, INT) that feed the `purification` table.
- I can list the records the owner needs for zakat and where each lives in the data contracts, without computing zakat.

### B18. Tax and legal basics for a non-US person: W-8BEN, withholding, Pakistan's rules, and the owner's own money only

**What I will learn.** What Form W-8BEN is (the certificate of foreign status an individual gives a US withholding agent such as a broker), what NRA withholding is (tax withheld at source on certain US-source income paid to nonresident aliens, including dividends), how a tax treaty can change the rate, and that the IRS publishes the US and Pakistan treaty documents. I will learn that the build plan's legal section says: trade only the owner's own money, because managing other people's money or selling signals usually needs a licence; file a W-8BEN with the broker; and foreign gains and dividends may also be taxable in Pakistan, so ask a tax adviser. On Pakistan's foreign-exchange rules I wanted the State Bank of Pakistan's own pages; sbp.org.pk refused automated checks on 2026-12-01, so I will read the Foreign Exchange Manual by hand and record only what the page says.

**Why the system needs it.** P5-02 (OWNER): file W-8BEN, opt out of idle-cash interest, settle the margin-type account question. P0-03 and P4-16 (OWNER): the live-broker KYC, the funding route and the SBP check (C8). The `activities` table records DIVNRA, the withholding activity, so the ledger's cash will differ from the gross dividend; the B4 buy-and-hold check must know whether its independent calculation is gross or net. The plan states plainly that it is an engineering design, not financial, legal, tax or religious advice; this step is so that I can ask the right professional the right question.

**Resources (free).**
- [Docs] About Form W-8 BEN, Certificate of Foreign Status of Beneficial Owner for United States Tax Withholding and Reporting (Individuals), IRS, 30 minutes: https://www.irs.gov/forms-pubs/about-form-w-8-ben
- [Docs] Form W-8BEN (PDF) and its instructions (PDF), IRS, 45 minutes: https://www.irs.gov/pub/irs-pdf/fw8ben.pdf and https://www.irs.gov/pub/irs-pdf/iw8ben.pdf
- [Docs] NRA withholding, IRS, 30 minutes: https://www.irs.gov/individuals/international-taxpayers/nra-withholding
- [Docs] Taxation of nonresident aliens, IRS, 30 minutes: https://www.irs.gov/individuals/international-taxpayers/taxation-of-nonresident-aliens
- [Docs] Publication 515, Withholding of Tax on Nonresident Aliens and Foreign Entities, IRS, 1.5 hours (the sections on dividends and on treaty claims): https://www.irs.gov/publications/p515
- [Docs] Tax treaties, and Pakistan tax treaty documents, IRS, 45 minutes: https://www.irs.gov/individuals/international-taxpayers/tax-treaties and https://www.irs.gov/businesses/international-businesses/pakistan-tax-treaty-documents
- Not linked, open by hand: the State Bank of Pakistan's Foreign Exchange Manual, the chapter on investment abroad by residents, at sbp.org.pk. Record the chapter, the paragraph and the date read, and only what it says.

**Do this.**
1. Read the W-8BEN instructions and write what each part of the form establishes, in plain words, and what the broker does with it. Note the form's validity period as the instructions state it.
2. From Publication 515 and the NRA withholding page, write down the statutory withholding rate on US-source dividends paid to a nonresident alien and how a treaty claim on the W-8BEN can change it. Then open the Pakistan treaty documents and record the dividend article's rate as written there. Mark anything I am not sure of as "ask the adviser".
3. Compute the net cash from a $1.00 gross dividend at the statutory rate and at the treaty rate I recorded, and write how the DIVNRA activity should reconcile against the ledger (`docs/API_NOTES.md`, activity types; C6 tolerance $0.01).
4. Read the build plan's Legal section and write the three rules in my own words. Then write what question I would ask a Pakistani tax adviser and what I would ask the bank about the funding route (C8), so that P0-03 and P4-16 have a record.
5. Write a dated note on what the SBP manual chapter says, read by hand, with nothing added.

**I am done when.**
- I can say what W-8BEN does, what withholding does to a dividend before it reaches the ledger, and which two professionals the plan tells the owner to consult before live trading.
- I can quote the statutory dividend withholding rate from Publication 515 and say where the treaty rate is written.
- I have a dated note of what the SBP manual chapter says, read by hand, with nothing added.

### B19. The benchmark question: SPUS for gates, HLAL beside, MNZL live, and the proxy before inception

**What I will learn.** Why a benchmark must be the thing I would have done instead, why it must be investable and halal, and why history length decides which fund can serve as the gate benchmark. From `docs/API_NOTES.md` (ETF core, confirmed 2026-11-29): SPUS tracks the S&P 500 Shariah Industry Exclusions Index, fee 0.45%, inception 2019-12-18; HLAL tracks the FTSE USA Shariah Index, fee 0.50%, inception 2019-07-16; MNZL tracks a Russell Ideal Ratings Manzil Halal USA Broad Market custom index, fee 0.40%, inception 2025-11-19. I will learn what the pre-inception proxy is and how it is checked.

**Why the system needs it.** `benchmark` in `config/base.yaml`: `gate: SPUS`, `second: HLAL`, `live_report: MNZL`, `pre_inception: proxy` (D-04). B1 of the plan: gate statistics use SPUS total return from inception with HLAL beside; MNZL from its inception and in live results; before SPUS existed, `labels/benchmark.py` uses the cap-weighted return of our own historical halal universe net of SPUS's fee, and over the years both exist the proxy's mean gap to SPUS and HLAL must be within 1% a year or the proxy is rejected by ADR. A9: in backtests a sleeve has zero weight before its fund's inception and that weight goes to US core; only HLAL, SPUS and SPSK have enough history for backtests. `docs/learn/01-the-big-picture.md` section 3 teaches the config; this step adds the reasoning and the arithmetic.

**Resources (free).**
- [Book] The big picture, chapter 01 of the teaching folder, section 3 (the benchmark and the honest odds), 20 minutes: `docs/learn/01-the-big-picture.md`
- [Paper] The State of Halal ETFs 2026, Halal Terminal Research, the sections on SPUS, HLAL and MNZL and the overlap figures, 45 minutes: https://www.halalterminal.com/research/state-of-halal-etfs-2026
- [Docs] FTSE Russell's Shariah compliant suite of indices, LSEG (the family HLAL's index belongs to), 15 minutes: https://www.lseg.com/en/ftse-russell/indices/shariah-compliant
- [Docs] Expense Ratio, SEC (investor.gov), 10 minutes (re-read: the fee the proxy must subtract): https://www.investor.gov/introduction-investing/investing-basics/glossary/expense-ratio
- [Video] 14. Portfolio Theory (MIT 18.S096), the parts on benchmarks and the market portfolio, 30 minutes (re-watch from B10): https://www.youtube.com/watch?v=ywl3pq6yc54

**Do this.**
1. Write the four properties a gate benchmark needs for this project (investable, halal, long history, passively held) and score SPUS, HLAL and MNZL against each with the facts from `config/universe.yaml`. Write why SPUS wins and what HLAL and MNZL are each for.
2. Write the proxy as a formula: cap-weighted daily return of the historical halal universe, minus SPUS's fee spread over 252 days. State which tables it needs (`universe`, `bars_daily`, `shares_outstanding`, `corp_actions`) and through which function they are read (`store.asof`).
3. Design the proxy check: over the overlap years, compute the mean annual gap between the proxy and SPUS and between the proxy and HLAL. Write the acceptance rule (within 1% a year) and what happens on failure (pre-inception period reported but excluded from gate statistics, recorded in an ADR).
4. Work out the backtest start date logic from A5 and A9 together: the first date with 12 months of bars, a filed report, the full 36-month market-cap averaging window, and SPUS in existence or the proxy accepted. Write which of these binds.
5. Read the "Honest odds" paragraph of the build plan and the API_NOTES remark that the twelve-month ETF figures are price returns. Write why the gate uses total return and what would go wrong if the benchmark series were price return and the portfolio's were total return.
6. Read the `ledger` table in the data contracts (`benchmark_equity` beside `equity`) and B4's rule that benchmark equity is entered at the same fill bar as the portfolio. Write the first three rows of a ledger for a $10,000 backtest that buys on day one, including the benchmark column, and say why entering the benchmark at the close instead would flatter or punish the strategy.

**I am done when.**
- I can explain in two minutes why SPUS is the gate benchmark, what the proxy is for and how it is checked, and what the ledger's `benchmark_equity` column must contain on a day a dividend is paid.
- I can state the fee and inception date of each of the three benchmark funds and the proxy's 1% a year acceptance rule.
- I can say which condition binds the backtest start date.

## Vocabulary from Part B

One line each, in my own words, with the step that teaches it. If I cannot define a term here without looking, I go back to that step.

| Term | Meaning here | Step |
| --- | --- | --- |
| Marketable limit order | A limit order priced at or through the current quote so it should fill at once, but can never fill worse than its limit | B1 |
| Best execution | A broker's duty under FINRA Rule 5310 to seek the most favourable terms reasonably available for a customer order | B1 |
| Bid, ask, midpoint, spread | The best price a buyer will pay, the best price a seller will take, their average, and their difference | B2 |
| NBBO | The best bid and best ask across all reporting venues at a moment | B2 |
| SIP, consolidated tape | The feed that merges every exchange's quotes and trades; the backtest's source for volume | B2 |
| IEX | A single exchange whose feed is what Alpaca's free plan shows in real time | B2 |
| Settlement, T+1 | The exchange of cash for shares after a trade; most US trades settle the next business day | B3 |
| Settled cash | Cash from sales that has reached settlement; the only cash the plan lets a buy use | B3 |
| Margin account, cash account | An account that may borrow against securities, and one that may not; Alpaca offers only the first | B3 |
| Pattern day trader rule | The older FINRA rule on frequent intraday trading, which Alpaca's page says has been replaced by an intraday margin framework | B4 |
| SEC fee, FINRA TAF, CAT fee | The three regulatory fees the broker passes through, rounded up to a cent per day | B4 |
| Notional order, fractional share | An order for a dollar amount rather than a share count, and the sub-share quantity it buys | B5 |
| Corporate action | A split, dividend, spin-off, merger, name change or delisting that changes quantity, price, cash or symbol | B6 |
| Raw and adjusted price | What a trader saw on the day, and a derived series corrected for later actions so returns are comparable | B6 |
| Ex-dividend date | The first day a buyer no longer receives the declared dividend | B6 |
| NAV, premium, discount | A fund's per-share value of holdings, and the market price's gap above or below it | B7 |
| Creation and redemption | How authorised participants add or remove ETF shares against baskets of holdings, keeping price near NAV | B7 |
| Expense ratio | The fund's annual fee as a fraction of assets, taken from the holder's return | B7 |
| `fund_certified` | The `halal_status` origin for an ETF on the owner-approved allow-list, trusted on its index's standard, not computed | B8 |
| Simple and log return | Price ratio minus one, and the natural log of the price ratio | B9 |
| Total and price return | Return with distributions reinvested, and without | B9 |
| Annualising | Scaling a mean by 252 and a standard deviation by the square root of 252, under assumptions that often fail | B9 |
| Sharpe, Sortino | Mean excess return over standard deviation; the same over downside deviation | B10 |
| Maximum drawdown | The largest fall from a running peak of the equity curve | B10 |
| Hit rate, payoff ratio | Share of winning periods, and average win over average loss | B10 |
| Beta, residual | The slope of a stock on the benchmark, and what the benchmark does not explain | B11 |
| Active return, tracking error, information ratio | Portfolio minus benchmark; its standard deviation; their ratio | B11 |
| `residual_rank` | Forward return minus beta times benchmark, demeaned within sector, ranked per date | B11 |
| Efficient markets | The argument that prices already reflect available information, so patterns are competed away | B12 |
| Trial, deflated Sharpe | Any configuration whose out-of-sample result was viewed; the Sharpe corrected for how many were tried | B12 |
| Size, value, momentum, reversal, quality | The sorted-portfolio factors of the asset-pricing literature behind the B2 features | B13 |
| Half-spread, slippage, market impact | The cost of crossing the spread, of the price moving before the fill, and of my own order moving it | B14 |
| Turnover, cost drag | How much of the portfolio trades, and what that trading costs in return | B14 |
| AAOIFI, Shariah Standard 21 | The standard-setter and the standard the system's screen is configured to follow | B15 |
| Business screen, financial screen | The prohibited-activity test and the ratio tests | B15 |
| Market-cap basis | Whether ratios use spot market capitalisation or a 24 or 36 month average | B15 |
| SIC code | The SEC's industry classification of a filer, used by the business screen | B15 |
| `compliant`, `non_compliant`, `doubtful`, `unknown` | The four verdicts; the last two exclude buys and `unknown` never forces an immediate sale | B16 |
| Purification | Giving away the impermissible share of a dividend and any interest received | B17 |
| Zakat | The annual obligatory charity on wealth above a threshold; computed by the owner and his scholar from the ledger's records | B17 |
| Sukuk | A certificate of ownership in an asset or venture structured to pay returns without interest | B17 |
| W-8BEN, NRA withholding | The form that certifies foreign status to a US broker, and the tax withheld at source on US dividends to a nonresident alien | B18 |
| Gate benchmark, proxy | SPUS total return for gate statistics, and the cap-weighted halal universe net of SPUS's fee before SPUS existed | B19 |

## Part B checkpoint

I must be able to answer these without notes. The step that teaches each is in brackets.

1. What is a marketable limit order, how does the system price a buy and a sell, and what happens to an unfilled order after 10 minutes? (B1)
2. What do SIP and IEX mean, which one does the backtest use for volume, and why would IEX volume break the $10M liquidity filter? (B2)
3. What is T+1, why does the system compute settled cash itself, and why does a rotation take two sessions? (B3)
4. Which three regulatory fees does the broker pass through, on which sides, how are they rounded, and why is a one-cent fee 1% of a $1 order? (B4)
5. Name five things a paper fill does not simulate and the number the gates use instead of the raw paper return. (B5)
6. Given raw closes, a split and a cash dividend, how do I build the total-return series, and why does the store keep raw prices and derive adjusted ones on read? (B6)
7. How do ETF creation and redemption keep price near NAV, and what are the fee and inception date of SPUS, HLAL and MNZL? (B7)
8. Why can two Shariah index providers hold different stocks, and what does `fund_certified` promise? (B8)
9. What is the difference between simple and log returns, price and total return, and when does the square root of 252 rule fail? (B9)
10. Define Sharpe, Sortino, maximum drawdown and the information ratio, and say which of them Gate B and Gate C use. (B10, B11)
11. Why does a 60% ETF portfolio with zero skill show a good Sharpe and an information ratio near zero, and how is `residual_rank` computed for one date? (B11)
12. Why is the best Sharpe of 50 random strategies not evidence, and what does the project report instead? (B12)
13. State the three AAOIFI ratios with their denominators, say which are verified against the standard's text, and explain why 74.7% of SPUS passes all five standards. (B15, B16)
14. What does the halal gate require for a buy, what is always allowed, and what happens on the third session of an `unknown` verdict? (B16)
15. What is purification, which broker activities feed the `purification` table, and what does W-8BEN change about the cash a dividend delivers? (B17, B18)
16. Why is SPUS the gate benchmark, what is the pre-inception proxy, and what rejects it? (B19)

## Part B time budget

| Step | Title | Hours |
| --- | --- | --- |
| B1 | How a US stock trade happens | 5 |
| B2 | The quote: NBBO, consolidated tape and a single venue | 4 |
| B3 | Settlement, T+1, cash versus margin | 6 |
| B4 | Day-trading rules, intraday margin, regulatory fees | 5 |
| B5 | Paper trading is not reality | 4 |
| B6 | Corporate actions, raw and adjusted prices | 7 |
| B7 | ETFs: creation and redemption, NAV, expense ratios | 5 |
| B8 | Shariah index methodologies and `fund_certified` | 7 |
| B9 | Returns arithmetic | 8 |
| B10 | Risk-adjusted measures | 8 |
| B11 | Beta, residual and active return, information ratio | 9 |
| B12 | Efficient markets and "no edge" | 7 |
| B13 | The factor literature as orientation | 10 |
| B14 | Transaction costs | 7 |
| B15 | Shariah layer I: AAOIFI, ratios, business screen | 9 |
| B16 | Shariah layer II: disagreement, verdicts, scholar versus code | 7 |
| B17 | Purification, zakat basics, the sukuk sleeve | 5 |
| B18 | Tax and legal basics for a non-US person | 6 |
| B19 | The benchmark question | 5 |
| | Total | 124 |

At 10 to 15 hours a week, Part B takes about nine to twelve weeks. B9 to B11 are the heart of it and should not be rushed; everything in the validation part builds on them. B15 to B17 can be done while waiting for the owner's copy of the AAOIFI standard, with the thresholds marked unverified until it arrives.
