# 06. The broker and the service checks

What you will learn:

- Why every module talks to one `Broker` interface, and how that keeps paper, live and backtest on one code path (INV-5)
- Why money and share quantities are `Decimal` and never `float`
- What each value type holds: the account and its configuration, positions, assets, quotes, the market clock, orders and their states
- What a margin multiplier and short selling are, why a new paper account is refused by `assert_account_safe`, and how the invariant test proves it (INV-7)
- What the simulated broker and the Alpaca client can do today, and what waits for P2-08 and P4-01
- How our calendar and clock are checked against the broker's, and why the limit for the clock is 2 seconds
- How `ht doctor` makes one small read per service, what `ok`, `warn` and `FAIL` mean, and why an unsafe account is only a warning for now
- What the probe orders on the paper account taught us on 2026-12-02

Before this, read: [chapter 01](01-the-big-picture.md) (INV-5, INV-6 and INV-7, which this chapter turns into code), [chapter 03](03-configuration-clock-and-the-live-guard.md) (mode and profile, the clock, the calendar, order ids and `ht doctor`) and [chapter 04](04-tech-stack-and-working-rules.md), section 21 (the API notes every fact about the broker comes from).

---

Everything here was built by task P0-09 in commit e78276a and lives in `src/ht/broker/` and `src/ht/ops/reach.py`. Writing this chapter found three defects in that code, all fixed the same day in commit 0a03bda; the chapter describes the code after the fix and points to each story (BUG-009 to BUG-011 in [chapter 05](05-bugs-and-known-gaps.md)). The decisions the build plan left open are recorded in `docs/adr/0004-broker-interface-and-reachability.md` (ADR-0004). Facts about the broker's behaviour come from `docs/API_NOTES.md`, with the date each was read or measured. No order can be sent by any code in this chapter: the two order-sending halves arrive with P2-08 (simulated) and P4-01 (Alpaca).

The running example is the real paper account as it was read on 2026-12-02: $100,000 of simulated cash, and the halal ETF SPUS with a last quote of bid 53.65 and no ask.

## 1. One interface for every broker (CON-072)

### 1.1 The idea

A broker is the company that holds the account and sends orders to the exchange. Our code needs a small number of things from it: what the account holds, what a share costs right now, whether the market is open, and a way to send, look up and cancel orders. An interface is a written list of those things, with the exact shape of each question and answer. Any broker that can answer the list can be plugged in, and the rest of the system never learns which one it is talking to.

Python calls such a list a `Protocol`: a class that only names methods. Any object with those methods fits it, without inheriting from anything.

### 1.2 Why it matters here

INV-5 says paper and live run identical code ([chapter 01](01-the-big-picture.md), section 10). That is only possible if the portfolio, risk and execution code never contain a line such as "if paper, do this". With one interface there are three interchangeable brokers: the simulated one used by the backtester and the shadow ledgers, Alpaca in paper mode, and Alpaca in live mode. A backtest result then says something about live trading, because the same decision code ran against the same questions and answers.

The interface is also where INV-6 is anchored. It has exactly one method that spends money, `submit`, and the architecture test allows exactly one caller for it.

### 1.3 How this project does it

`src/ht/broker/base.py`, class `Broker`:

```python
class Broker(Protocol):
    def account(self) -> Account: ...  # equity, cash, account configuration
    def positions(self) -> list[Position]: ...
    def asset(self, symbol: str) -> AssetInfo: ...  # tradable, fractionable, min order
    def quote(self, symbol: str) -> Quote: ...  # bid, ask, timestamp
    def clock(self) -> MarketClock: ...
    def submit(self, order: Order) -> OrderAck: ...  # idempotent on client_order_id
    def get_order(self, client_order_id: str) -> OrderState: ...
    def cancel(self, client_order_id: str) -> None: ...
    def cancel_all(self) -> None: ...
    def open_orders(self) -> list[OrderState]: ...
    def fills(self, since: datetime) -> list[Fill]: ...
    def stream_fills(self) -> AsyncIterator[Fill]: ...
    def activities(self, since: datetime) -> list[Activity]: ...
```

Thirteen methods, copied from the build plan's C4 section. They fall into two halves. The read half asks questions and changes nothing: `account`, `positions`, `asset`, `quote`, `clock`, `get_order`, `open_orders`, `fills`, `stream_fills`, `activities`. The order half changes the account: `submit`, `cancel`, `cancel_all`. The comment on `submit`, "idempotent on client_order_id", means that sending the same order id twice must never create two orders; [chapter 03](03-configuration-clock-and-the-live-guard.md), section 9, explains how the id is built so that a retry carries the same one.

Two things are deliberately absent. There is no "close position" and no "replace order" method: the build plan says to cancel and resubmit instead, so that every change is a new order with its own id. And nothing in the interface mentions paper or live.

The module's docstring states the rule about `submit`: only the validator in `risk/` may call it. `tests/invariants/test_arch.py` (T-ARCH-1) scans every file under `src/ht/` for a call to something named `.submit` and skips the files under `src/ht/broker/`, because the implementations define `submit` and do not call it on a broker.

Three exception classes come with the interface. `BrokerError` means the broker refused a request or could not be reached. `AccountNotSafe` (section 6) and `DuplicateOrder` are more specific kinds of it. Nothing raises `DuplicateOrder` yet; it is there for P4-01.

### 1.4 What goes wrong without it

Without one interface the backtester would grow its own idea of a fill, the paper code a second and the live code a third, and 13 weeks of paper results would prove nothing about live. T-PARITY-1 (same inputs and the simulated broker give identical targets and orders in every mode) is the planned test for this; it is a placeholder owned by P4-13.

## 2. Money as Decimal, never float (CON-073)

### 2.1 The idea

A computer's ordinary decimal number, a `float`, is stored in binary and cannot hold most decimal fractions exactly. It holds the nearest value it can. For one number the error is invisible. After a few additions it is not:

```python
>>> 0.1 + 0.2
0.30000000000000004
>>> 0.1 + 0.2 == 0.3
False
>>> from decimal import Decimal
>>> Decimal("0.1") + Decimal("0.2") == Decimal("0.3")
True
```

`Decimal` is Python's exact decimal type. It stores the digits as written, the way a person does sums on paper.

### 2.2 Why it matters here

The account will hold about $10 and fractions of a share; the broker takes share quantities with up to nine decimals (`docs/API_NOTES.md`). Every evening the planned reconciliation compares our own ledger with the broker's numbers, within a tolerance of 0.000001 shares and $0.01 (the build plan's C6). A comparison like that only means something if both sides are exact. With floats, a difference of a few billionths could be a rounding artefact or a real missing fill, and nobody could tell which.

### 2.3 How this project does it

ADR-0004, decision 1: money and quantities are `Decimal` in every broker type, and timestamps are timezone-aware UTC datetimes. Every number the Alpaca client reads passes through one small function.

`src/ht/broker/alpaca.py`, function `_dec`:

```python
def _dec(value: object, default: str = "0") -> Decimal:
    if value is None or value == "":
        return Decimal(default)
    return Decimal(str(value))
```

The `str(value)` step matters. The broker's SDK hands some prices over as floats. Converting a float straight to `Decimal` copies its binary error: `Decimal(53.65)` is `53.649999999999998578...`. Going through the text form first gives `Decimal("53.65")`, the number the broker meant. A missing value becomes zero rather than an error, which is how a quote with no ask arrives as an ask of 0 (section 4).

### 2.4 What goes wrong without it

`test_alpaca_reads_positions_assets_clock_orders_and_quote` in `tests/unit/test_broker.py` feeds the client a float bid of `53.65` and checks the result equals `Decimal("53.65")` exactly. `test_alpaca_activities_use_the_raw_endpoint` checks that a fill of 0.02 shares at 55.5 has an amount of exactly `Decimal("1.110")`. With floats, neither equality is safe to write, and the reconciliation in P2-08 would need a fudge factor that could hide a real difference.

## 3. The value types (CON-074)

### 3.1 The idea

A value type is a small record with named fields and no behaviour beyond describing itself: "an account looks like this". Giving every answer from the broker a fixed, typed shape means the rest of the code never handles a raw dictionary from the internet.

### 3.2 Why it matters here

Alpaca's SDK returns its own objects, and a different broker would return different ones. If those leaked into the portfolio or risk code, swapping the broker would mean rewriting them. The value types are the common language: `AlpacaBroker` translates into them, `SimBroker` builds them directly, and everything else reads only them.

### 3.3 How this project does it

All of them are frozen dataclasses in `src/ht/broker/base.py`. Frozen means a field cannot be changed after the record is made, so a quote read at 09:35 cannot be edited by accident at 09:36.

| Type | Fields | What it is for |
|---|---|---|
| `Account` | `account_number`, `status`, `equity`, `cash`, `buying_power`, `multiplier`, `shorting_enabled`, `trading_blocked`, `config` | The account as the broker reports it right now |
| `AccountConfig` | `no_shorting`, `max_margin_multiplier`, `fractional_trading`, `suspend_trade` | The settings on the account that INV-7 cares about (section 6) |
| `Position` | `symbol`, `qty`, `market_value`, `avg_entry_price` | One holding |
| `AssetInfo` | `symbol`, `name`, `exchange`, `status`, `tradable`, `fractionable`, `min_order_usd` | Whether a security can be traded, and in fractions |
| `Quote` | `symbol`, `bid`, `ask`, `bid_size`, `ask_size`, `ts` | The best buying and selling prices (section 4) |
| `MarketClock` | `ts`, `is_open`, `next_open`, `next_close` | The broker's own clock and session times (section 14) |
| `Order`, `OrderAck`, `OrderState` | see section 5 | What we send, the receipt, and the order's current state |
| `Fill` | `fill_id`, `client_order_id`, `symbol`, `side`, `qty`, `price`, `ts` | One execution of part or all of an order |
| `Activity` | `activity_id`, `type`, `amount`, `symbol`, `ts` | Any account event: fill, dividend, fee, interest, corporate action |

`src/ht/broker/base.py`, class `AccountConfig`:

```python
@dataclass(frozen=True)
class AccountConfig:
    """The settings INV-7 cares about, as the broker reports them."""

    no_shorting: bool
    max_margin_multiplier: Decimal
    fractional_trading: bool
    suspend_trade: bool
```

An `Account` carries its `AccountConfig` inside it as the `config` field. The two overlap on purpose. `multiplier` and `shorting_enabled` on the account say what the broker is doing now; `max_margin_multiplier` and `no_shorting` in the configuration say what the account is allowed to do. The safety check in section 6 reads the configuration, because that is the part the owner can set.

Three words in `AssetInfo` are worth knowing. "Tradable" means the broker accepts orders for it. "Fractionable" means it can be bought in pieces smaller than one share, which a $10 account needs. `min_order_usd` is the smallest order in dollars; the Alpaca client sets it to 1.00 for every asset (section 18 shows where that number was measured).

### 3.4 What goes wrong without it

A field read from a raw response by name, such as `acct["equity"]`, fails only at run time and only when that line runs. With typed records, `mypy --strict` ([chapter 04](04-tech-stack-and-working-rules.md), section 8) catches a misspelt field before the code is committed.

## 4. The quote: two-sided, mid and spread (CON-075)

### 4.1 The idea

A stock has no single price. At any moment there is a bid (the most a buyer is offering) and an ask (the least a seller will accept). The gap between them is the spread, and it is a real cost: buy at the ask and sell at once at the bid, and you lose the spread. The midpoint, halfway between the two, is the usual estimate of "the price".

A quote is two-sided when both a bid and an ask exist. Sometimes one side is missing, for example after the close, when nobody on that venue is offering to sell.

### 4.2 Why it matters here

The planned order rule (the build plan's C5) prices every order from the quote: a buy limit is the ask, capped at the midpoint times 1.005. It also says to skip the symbol for the day if "a side is missing, or the spread exceeds 0.5%". So the quote must be able to say "I have no midpoint" loudly, and never return a midpoint computed from a zero.

### 4.3 How this project does it

`src/ht/broker/base.py`, class `Quote`:

```python
    @property
    def two_sided(self) -> bool:
        return self.bid > 0 and self.ask > 0

    @property
    def mid(self) -> Decimal:
        if not self.two_sided:
            raise BrokerError(f"{self.symbol}: quote has a missing side")
        return (self.bid + self.ask) / 2

    @property
    def spread(self) -> Decimal:
        """Spread as a fraction of the midpoint."""
        return (self.ask - self.bid) / self.mid
```

A price of zero means that side is missing (the class docstring says so). `mid` refuses a one-sided quote with a `BrokerError`, and `spread` is built on `mid`, so it refuses too. The spread is a fraction of the midpoint, so it can be compared with the 0.5% rule directly.

Two worked examples from `tests/unit/test_broker.py`. A quote with bid 99.90 and ask 100.10 has a midpoint of 100.00 and a spread of 0.20 / 100.00 = 0.002, which is 0.2% (`test_quote_mid_and_spread`). A quote with bid 53.65 and ask 0 is not two-sided and asking for its `mid` raises "missing side" (`test_one_sided_quote_has_no_mid`). The second example is not invented: it is the real SPUS quote seen after the close on 2026-12-01 (`docs/API_NOTES.md`, finding 12).

### 4.4 What goes wrong without it

Averaging 53.65 and 0 gives a "midpoint" of 26.83. A buy limit priced from that would sit at half the real price and never fill; a sell limit priced from it would give the shares away at half price if anyone took it. Refusing to compute is the safe answer.

## 5. Orders and their states (CON-076)

### 5.1 The idea

An order is an instruction: buy or sell this symbol, at no worse than this price. Its size can be written in two ways. A quantity order names shares ("0.02 shares"). A notional order names dollars ("$1 worth"), and the broker works out the shares. After it is sent, an order moves through states: received, working at the exchange, partly filled, filled, cancelled, expired or rejected.

### 5.2 Why it matters here

With about $10, most buys will be notional: "put $2 into SPUS" is what the portfolio decides, and the share count follows from the price. Sells will usually be quantity orders, for example "sell the 0.0361 shares we hold". An order that named both, or neither, would be ambiguous, and the broker would reject it or, worse, pick one.

### 5.3 How this project does it

`src/ht/broker/base.py`, class `Order`:

```python
@dataclass(frozen=True)
class Order:
    client_order_id: str
    symbol: str
    side: Side
    limit_price: Decimal
    notional: Decimal | None = None
    qty: Decimal | None = None

    def __post_init__(self) -> None:
        if (self.notional is None) == (self.qty is None):
            raise ValueError("an order has exactly one of notional and qty")
```

`__post_init__` runs the moment an `Order` is created. The comparison is true when both are missing and when both are present, so either mistake raises before the order exists. `test_order_needs_exactly_one_of_notional_and_qty` checks all three cases. Note also what the type does not have: there is no market-order option. Every order carries a `limit_price`, which is the plan's rule "never plain market orders" made impossible to break. `Side` is the `buy` or `sell` enum from `src/ht/core/types.py`.

`OrderAck` is the receipt for a submission: our id, the broker's id and a status. `OrderState` is the full current picture: both ids, `symbol`, `side`, `status`, `filled_qty`, `filled_avg_price`, `limit_price` and `submitted_at`.

`src/ht/broker/base.py`, class `OrderStatus`:

```python
class OrderStatus(StrEnum):
    ...
    ACCEPTED = "accepted"  # held by the broker, not yet at the exchange (pre-open)
    PENDING_NEW = "pending_new"  # sent on, not yet acknowledged by the exchange
    ACCEPTED_FOR_BIDDING = "accepted_for_bidding"
    NEW = "new"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    ...
    @property
    def is_open(self) -> bool:
        """True while the order can still fill or still needs cancelling."""
        return self not in _CLOSED_STATUSES
```

The list has eighteen members, in the broker's own words: `accepted`, `pending_new`, `accepted_for_bidding`, `new`, `partially_filled`, `filled`, `done_for_day`, `canceled`, `expired`, `replaced`, `pending_cancel`, `pending_replace`, `pending_review`, `stopped`, `rejected`, `suspended`, `calculated` and `held`. It mirrors the list in the official SDK, and the class docstring gives the reason: "a status we cannot parse is a state we cannot reason about". We do not expect to meet most of them; the list is complete so that meeting one is never a crash.

Eighteen words are too many to reason with, so the class reduces them to the one question the execution layer will ask: is this order still open?

`src/ht/broker/base.py`:

```python
_CLOSED_STATUSES = frozenset(
    {
        OrderStatus.FILLED,
        OrderStatus.CANCELED,
        OrderStatus.EXPIRED,
        OrderStatus.REPLACED,
        OrderStatus.REJECTED,
        OrderStatus.DONE_FOR_DAY,
    }
)
```

Six states are final: nothing more will happen to the order. Every other state is open, and `is_open` is true for it. The rule is written this way round on purpose. An order in a state we have not thought about counts as open, so it still reserves cash and still gets cancelled at the end of the day. Treating an unfamiliar state as closed would be the dangerous mistake.

Two of the open states have been seen on the real paper account. `accepted`: an order sent before the market opens is held by the broker and has not reached the exchange. On 2026-12-02 a $1 notional limit order sent before the open came back with status `accepted`, and `docs/API_NOTES.md` records that such an order "sits as `accepted` until the open". `pending_new`: the same session showed a whole-share order answer `pending_new` and then `new`; the code's comment reads "sent on, not yet acknowledged by the exchange". Both can still fill, so both count against cash and must be cancelled like any other open order.

The Alpaca client turns the broker's word into the enum in one place, `_status` in `src/ht/broker/alpaca.py`. If the broker ever reports a word that is not on the list, the result is a `BrokerError` that names the word, not a crash.

### 5.4 What goes wrong without it

If `accepted` were read as "done" or dropped as unknown, a buy placed at 09:20 would be invisible to `open_orders`, the cash it reserves would be spent twice, and the evening check that no order is left open would pass wrongly.

This section has a bug behind it. As first written in commit e78276a the list had seven members and no `pending_new`, and listing open orders raised a bare `ValueError` on that status. It was found while this section was being written and fixed in commit 0a03bda; the story is BUG-009 in [chapter 05](05-bugs-and-known-gaps.md). Two tests in `tests/unit/test_broker.py` now guard it: `test_open_orders_understands_every_status_the_sdk_can_return` compares our list with the SDK's own and reads back a `pending_new` order as open, and `test_an_unknown_order_status_is_a_broker_error_naming_it` feeds an invented status and expects a `BrokerError` with the word in it.

## 6. Account safety and INV-7 (CON-077)

### 6.1 The idea

Two things a brokerage account can do are forbidden to this project.

Margin is borrowed money. A margin multiplier says how many dollars of buying power the broker gives for each dollar the account really holds. A multiplier of 1 means you can only spend what you have. A multiplier of 4 means that with $100,000 the broker lets you buy $400,000 of stock, lending you the other $300,000.

Short selling is selling shares you do not own. The broker lends you the shares, you sell them, and you hope to buy them back cheaper later. The position is negative, and the loss has no ceiling if the price rises.

Both are loans, and INV-7 rules both out: long-only, no margin, cash behaviour ([chapter 01](01-the-big-picture.md), section 12).

### 6.2 Why it matters here

Our own code will refuse to create a short or a leveraged position: the validator checks every order (T-LONG-1, placeholder, P2-07). But a rule in our code protects only against the mistakes we thought of. If the account itself is set to allow shorting, one bug that sizes a sell from stale positions becomes a real short position at the broker. Switching both features off at the broker adds a second lock that does not depend on our code being right.

The real figures show the lock is needed. `docs/API_NOTES.md`, finding 9, read on 2026-12-02: the paper account has `multiplier: "4"`, `shorting_enabled: true`, and in its configuration `max_margin_multiplier: "4"` and `no_shorting: false`. Its cash and equity are $100,000 and its buying power is 400,000. That is how Alpaca creates a paper account; nobody chose it.

### 6.3 How this project does it

`src/ht/broker/base.py`, function `assert_account_safe`:

```python
    problems = []
    if not account.config.no_shorting:
        problems.append("no_shorting is false")
    if account.config.max_margin_multiplier != Decimal(1):
        problems.append(f"max_margin_multiplier is {account.config.max_margin_multiplier}, not 1")
    if account.config.suspend_trade:
        problems.append("suspend_trade is true")
    if account.trading_blocked:
        problems.append("trading is blocked by the broker")
    if problems:
        raise AccountNotSafe("account refused: " + "; ".join(problems))
```

Four conditions, all collected before anything is raised, so one message lists everything wrong. Shorting must be switched off. The multiplier must be exactly 1: the test is `!= Decimal(1)`, so 2, 4, 1.5 and even 0 are refused. `suspend_trade` (a switch on the account that blocks new orders) must be off, and the broker must not have blocked the account. The last two are not about halal rules; they stop a trading job from starting on an account that cannot trade.

ADR-0004, decision 3, explains why this is a function and not part of the client's constructor: "a read-only client must be able to read an account that is not yet safe, to report it". If creating the client raised, `ht doctor` could not describe the very account that needs fixing.

The invariant test uses the real default account as its main case. `tests/invariants/test_broker_account.py`, function `test_the_default_alpaca_paper_account_is_refused`:

```python
    default = replace(
        SAFE, config=replace(SAFE.config, no_shorting=False, max_margin_multiplier=Decimal(4))
    )
    with pytest.raises(AccountNotSafe) as excinfo:
        assert_account_safe(default)
    assert "no_shorting is false" in str(excinfo.value)
    assert "max_margin_multiplier is 4" in str(excinfo.value)
```

`SAFE` is a cash-like account defined at the top of the file; `replace` copies it with two settings changed to the paper account's defaults. The other tests in the file accept `SAFE` unchanged, refuse each of the multipliers 2, 4, 1.5 and 0, refuse shorting even at a multiplier of 1, and refuse a suspended or blocked account. This file replaced the 27th placeholder (`test_broker_start_up_asserts_no_shorting_and_margin_multiplier_one`), which is why the placeholder count is back to 26 ([chapter 04](04-tech-stack-and-working-rules.md), section 13).

What the owner has to do: before paper orders are enabled (P4-15), set `no_shorting: true` and `max_margin_multiplier: "1"` on the paper account's configuration, or ask for it to be done. ADR-0004 records why the code does not do it unasked: "it changes the owner's account, so it is his to do or to ask for". This is GAP-010 in [chapter 05](05-bugs-and-known-gaps.md).

### 6.4 What goes wrong without it

Picture the first paper week on the account as it stands. A sell of 0.5 shares is sized from a position that was already sold that morning. On a long-only account the broker rejects it. On this account it is accepted as a short sale, and the "halal" paper record now contains a short position that no rule of ours allowed.

Today the function has one caller outside the tests: the account check in `ht doctor` (section 16). There is no trading job to call it at start-up yet; see the notes at the end of the chapter.

## 7. The SimBroker skeleton (CON-078)

### 7.1 The idea

A simulated broker is a pretend account that lives in memory. A test or a backtest tells it how much cash it has, which assets exist and what their quotes are, and it answers the same questions a real broker would. It needs no network and no keys, and it gives the same answer every time.

### 7.2 Why it matters here

The backtester (P2-09) replays years of history through the same portfolio, risk and execution code that will run live. That only works if there is something behind the `Broker` interface that can be driven by historical data. The build plan also runs "shadow ledgers" (pretend portfolios for challengers and for the micro profile) on the same simulated broker.

### 7.3 How this project does it

`src/ht/broker/sim.py` holds a dataclass, `SimBroker`, with a clock, a calendar, `cash` (default 10000), and three dictionaries a test fills in: `holdings`, `assets` and `quotes`. What it answers today:

| Method | Answer |
|---|---|
| `account()` | Equity is cash plus the market value of holdings; `multiplier` 1, shorting off, and a fixed safe configuration (`SAFE_CONFIG`) |
| `positions()` | The holdings, sorted by symbol |
| `asset(symbol)`, `quote(symbol)` | What the test stored, or a `BrokerError` for an unknown symbol |
| `clock()` | Built from the injected clock and calendar (below) |
| `open_orders()`, `fills()`, `activities()` | Empty lists |
| `submit`, `get_order`, `cancel`, `cancel_all`, `stream_fills` | `NotImplementedError` naming P2-08 |

`src/ht/broker/sim.py`, method `clock`:

```python
        now = self.clock_source.now()
        session = self.calendar.session_date_for(now)
        next_open = self.calendar.next_open_after(now)
        if session is not None:
            next_close = self.calendar.session_close(session)
        else:
            next_close = self.calendar.session_close(next_open.date())
        return MarketClock(
            ts=now, is_open=session is not None, next_open=next_open, next_close=next_close
        )
```

The simulated market clock is not a stopwatch of its own. It asks the injectable clock from [chapter 03](03-configuration-clock-and-the-live-guard.md), section 12, what time it is, and the XNYS calendar whether that instant is inside a session. So a backtest that freezes the clock at midday on a half-day gets a market that closes at 13:00. `test_sim_clock_follows_the_calendar_including_a_half_day` checks exactly that for 2026-11-27, the day after Thanksgiving.

The order half is honest about not existing:

`src/ht/broker/sim.py`:

```python
_NOT_BUILT = "SimBroker order handling arrives with task P2-08"
...
    def submit(self, order: Order) -> OrderAck:
        raise NotImplementedError(_NOT_BUILT)
```

What waits for P2-08: accepting an order, filling it against a quote, partial fills, settlement of sale proceeds on the next day, and the activities that record dividends and fees.

### 7.4 What goes wrong without it

Without a simulated broker, the only way to test order logic would be the paper account: slow, dependent on market hours, and different on every run. And a skeleton that returned a fake success from `submit` would be worse than none, because a test could "pass" an order that nothing handled. `test_sim_unknown_symbol_and_unbuilt_orders` pins the refusal.

## 8. The Alpaca client and its injected SDK clients (CON-079)

### 8.1 The idea

An SDK (software development kit) is a library a service publishes so that programs can call it without writing the web requests by hand. Alpaca's is `alpaca-py`. Dependency injection means handing an object the tools it needs from outside, instead of letting it create them. A class that receives its network client as an argument can be handed a fake one in a test.

### 8.2 Why it matters here

The unit tests run on every commit, on a machine that may have no keys and no network. They must never reach the real broker. And the client should depend on as little of the SDK as possible, so that an SDK upgrade that renames something we do not use cannot break us.

### 8.3 How this project does it

`src/ht/broker/alpaca.py` defines two small protocols that name only the SDK methods the module calls.

`src/ht/broker/alpaca.py`, class `TradingApi`:

```python
class TradingApi(Protocol):
    """The part of ``alpaca.trading.client.TradingClient`` this module uses."""

    def get_account(self) -> Any: ...
    def get_account_configurations(self) -> Any: ...
    def get_all_positions(self) -> Any: ...
    def get_asset(self, symbol_or_asset_id: str) -> Any: ...
    def get_clock(self) -> Any: ...
    def get_calendar(self, filters: Any = None) -> Any: ...
    def get_orders(self, filter: Any = None) -> Any: ...
    def get(self, path: str, data: Any = None) -> Any: ...
```

Eight methods of the trading client. The second protocol, `DataApi`, has one: `get_stock_latest_quote`. `AlpacaBroker.__init__(trading, data, mode)` stores whatever it is given. In production those are the real `TradingClient` and `StockHistoricalDataClient`; in `tests/unit/test_broker.py` they are `FakeTrading` and `FakeData`, two short classes that return canned objects.

Each read method does the same three steps: call the SDK inside a `try`, translate the answer into one of the value types from section 3 with `_dec` for numbers and `_utc` for times, and return it. `account()` makes two calls, one for the account and one for its configuration, and combines them into one `Account`; it sets `trading_blocked` if either of the broker's two block flags is set.

What it can read today: the account with its configuration, positions, one asset, the latest quote, the market clock, the broker's session calendar (`sessions`, section 13), open orders, and account activities (section 12).

ADR-0004 lists the alternative that was weighed: calling the broker's web API directly, with no SDK. It would mean one dependency fewer, but the build plan names the official SDK, and the order and streaming code in P4-01 benefits from it.

### 8.4 What goes wrong without it

If `AlpacaBroker` built its own SDK client inside the constructor, every unit test would need real keys or a patched import, and a test run on a train would fail for reasons that have nothing to do with the code. With injected fakes, the 15 tests in `tests/unit/test_broker.py` run in about a second with no network.

## 9. from_env and key names by mode (CON-080)

### 9.1 The idea

Somewhere, real keys must turn into a real client. That place should be one function, it should read the keys from the environment and nowhere else, and it should be the only place that knows which variable names belong to paper and which to live.

### 9.2 Why it matters here

INV-5 allows mode to change keys and nothing else. And [chapter 03](03-configuration-clock-and-the-live-guard.md), section 17, explains that live keys must never be on a machine that is not the live host. Keeping the paper and live variable names apart, and choosing between them by `mode` alone, is what makes a mix-up impossible to write by accident.

### 9.3 How this project does it

`src/ht/broker/alpaca.py`:

```python
KEY_NAMES = {
    Mode.PAPER: ("ALPACA_PAPER_KEY_ID", "ALPACA_PAPER_SECRET"),
    Mode.LIVE: ("ALPACA_LIVE_KEY_ID", "ALPACA_LIVE_SECRET"),
}
```

`src/ht/broker/alpaca.py`, method `from_env`:

```python
        key_name, secret_name = KEY_NAMES[mode]
        key, secret = env.get(key_name, ""), env.get(secret_name, "")
        if not key or not secret:
            raise BrokerError(f"{key_name} and {secret_name} must both be set")
        trading = TradingClient(key, secret, paper=(mode is Mode.PAPER))
        data = StockHistoricalDataClient(key, secret)
        return cls(trading, data, mode)
```

The mode picks the pair of names. If either value is missing, the error names the two variables and shows no value. The mode is used exactly once more: `paper=(mode is Mode.PAPER)` tells the SDK which of Alpaca's two addresses to call. Everything after that line is the same class running the same methods. The environment is passed in as an argument (`env`), so a test hands over a plain dictionary; `test_from_env_needs_both_keys_and_names_them_by_mode` gives it a key id with no secret and expects the refusal.

The two SDK classes are imported inside the function, not at the top of the file. A test that injects fakes never calls `from_env`, so it never builds a real client.

### 9.4 What goes wrong without it

A client that read "the Alpaca key" from one shared variable name would run paper code against the live account the day someone put the live key in that variable. With separate names chosen by mode, a paper process cannot even look for the live key, and `ht doctor` fails if one is present ([chapter 03](03-configuration-clock-and-the-live-guard.md), section 17).

## 10. Errors that carry no cause (CON-081)

### 10.1 The idea

When a network call fails, the error message written by a library often repeats the request: the address, the headers, sometimes the body. If that message is logged or sent as an alert, whatever was in the request goes with it.

### 10.2 Why it matters here

Requests to the broker carry the key id and secret. Logs are kept, alerts go to a chat app, and `ht doctor` prints to a terminal that may be pasted into a message. A secret must not ride along in an error text. [Chapter 03](03-configuration-clock-and-the-live-guard.md), section 8, covers the logger's redaction; this is the same care one layer earlier, where the message is created.

### 10.3 How this project does it

`src/ht/broker/alpaca.py`, function `_wrap`:

```python
def _wrap(exc: Exception, what: str) -> BrokerError:
    return BrokerError(f"{what} failed: {type(exc).__name__}")
```

Every SDK call sits in a `try` whose handler is `raise _wrap(exc, "reading the account") from None`. The new error says what we were doing and the type of the failure, for example "reading the account failed: APIError". It never includes the original message. `from None` also cuts the link to the original exception, so a printed traceback does not show it either. ADR-0004, decision 2, states the rule: errors carry "the operation and the exception type only, never the message, which may echo a request".

`tests/unit/test_broker.py`, function `test_alpaca_errors_do_not_leak_the_cause`:

```python
    broker._trading.fail = True  # type: ignore[attr-defined]
    with pytest.raises(BrokerError) as excinfo:
        broker.account()
    assert "secret-looking" not in str(excinfo.value)
    assert "RuntimeError" in str(excinfo.value)
```

The fake raises `RuntimeError("secret-looking detail that must not leak")`. The test checks the type name is reported and the detail is not. This is the lesson of BUG-006 in [chapter 05](05-bugs-and-known-gaps.md) applied from the start: the test plants a recognisable value and asserts on the raised error, so it can fail.

### 10.4 What goes wrong without it

The cost is real: with only "APIError" to go on, diagnosing a failure takes a second step, such as running the call by hand. That trade is deliberate. A slower diagnosis is cheaper than a key in a chat history.

## 11. IEX quotes and one-sided quotes (CON-082)

### 11.1 The idea

US stocks trade on many exchanges at once. The SIP (the consolidated feed, [chapter 02](02-point-in-time-data.md)) merges them all into one national best bid and ask. IEX is a single exchange. A quote from IEX alone shows only the buyers and sellers resting on IEX; the build plan puts single-venue IEX volume at "a few percent of the market".

### 11.2 Why it matters here

The free market-data plan gives real-time quotes from IEX only (`docs/API_NOTES.md`: paper accounts get IEX data only, and the latest-quote endpoints return IEX on the free plan). A paid plan with the full feed costs $99 a month in the same notes, which a $10 account cannot justify. So the system must work with a thinner view of the market: IEX spreads can be wider than the true national spread, and one side can be empty.

### 11.3 How this project does it

`src/ht/broker/alpaca.py`, method `quote`:

```python
        try:
            request = StockLatestQuoteRequest(symbol_or_symbols=symbol, feed=DataFeed.IEX)
            q = self._data.get_stock_latest_quote(request)[symbol]
        except Exception as exc:
            raise _wrap(exc, f"reading the quote for {symbol}") from None
```

The feed is named in the request, `feed=DataFeed.IEX`, so the code does not depend on what the plan's default happens to be. The answer becomes a `Quote` with `_dec` on every number, so an empty side arrives as 0 and `two_sided` is false (section 4).

The real case, from `docs/API_NOTES.md`, finding 12: after the close on 2026-12-01 the latest IEX quote for SPUS had a bid of 53.65 and an ask of 0, and the notes quote the rule: "0 means the security has no active ask". The same quote was still there when `ht doctor` ran on 2026-12-02 before the open (section 16).

### 11.4 What goes wrong without it

The finding has two consequences recorded in the notes. The order rule "skip the symbol if a side is missing" is needed in practice on the free feed, so it is no longer a theoretical edge case. And the spread model (the cost model's estimate of half the spread per liquidity bucket, P2-03) must drop one-sided samples, or a zero ask would turn into a negative spread in its statistics.

## 12. Activities through the raw endpoint, and what waits for P4-01 (CON-083)

### 12.1 The idea

An account activity is any event that changes cash or holdings: a fill, a dividend, a fee, interest, a cash transfer, a stock split. The list of activities is the broker's own ledger. Reading it is how we explain every dollar that moved, including the ones no order of ours caused.

### 12.2 Why it matters here

The planned evening reconciliation (the build plan's C6) books the broker's activities before comparing positions and cash, so that a dividend or a regulatory fee is an explained difference and not a reason to trip the kill switch. Dividends and interest from the same list also feed the purification table.

### 12.3 How this project does it

The SDK has no method for this endpoint (`docs/API_NOTES.md`; ADR-0004, decision 7). The trading client does have a general `get(path, data)` method, and the module uses that.

`src/ht/broker/alpaca.py`, method `activities`:

```python
            rows = self._trading.get(
                "/account/activities",
                {"after": since.isoformat(), "direction": "asc", "page_size": 100},
            )
```

The answer is a list of plain dictionaries, oldest first. Each becomes an `Activity`. Two details in the translation: a fill has no `net_amount`, so the amount is computed as price times quantity; and some activities carry only a date, not a time, so those get midnight UTC of that date. `test_alpaca_activities_use_the_raw_endpoint` covers both with the two activity types seen so far: `JNLC` (a cash journal; the paper account's opening cash journal was the only activity on the real account on 2026-12-02) and `FILL`.

What is not built until P4-01. `src/ht/broker/alpaca.py`:

```python
_NOT_BUILT = "Alpaca order handling arrives with task P4-01"
...
    def submit(self, order: Order) -> OrderAck:
        raise NotImplementedError(_NOT_BUILT)
```

`submit`, `get_order`, `cancel`, `cancel_all`, `stream_fills` and `fills` all raise this. `test_alpaca_orders_are_not_built_yet` checks that the message names P4-01. P4-01 comes after Gate B, so no order can reach the broker from this code before the backtest gate is signed. The activity reader also takes a single page of up to 100 rows. Paging through a longer history is not built; P4-01 lists activities among the parts it completes.

### 12.4 What goes wrong without it

Without activities, the first dividend paid into the account would look like $0.03 of cash from nowhere, and a reconciliation with a one-cent tolerance would halt trading over it.

## 13. The calendar cross-check (CON-084)

### 13.1 The idea

We know which days the market is open from a library, `exchange_calendars` ([chapter 03](03-configuration-clock-and-the-live-guard.md), section 13). The broker publishes its own list of sessions. They should agree. Comparing them is cheap, and a disagreement found today is a warning, while a disagreement found at 09:35 on the day itself is a missed or misplaced trade.

### 13.2 Why it matters here

The build plan's A1 asks for sessions "cross-checked daily against the broker's calendar". An exchange can change its calendar at short notice, for example with a one-off closure, and a library only knows about it after an update. The broker's calendar is what its systems will actually follow.

### 13.3 How this project does it

Two pieces. `AlpacaBroker.sessions(start, end)` reads the broker's calendar and returns a dictionary from each session date to its open and close times in New York, as text such as `("09:30", "13:00")`. `calendar_mismatches` compares that with our own `TradingCalendar`.

`src/ht/broker/checks.py`, function `calendar_mismatches`:

```python
    our_days = set(ours.sessions_between(start, end))
    their_days = {d for d in broker_sessions if start <= d <= end}
    for day in sorted(our_days - their_days):
        problems.append(f"{day}: a session in our calendar, not in the broker's")
    for day in sorted(their_days - our_days):
        problems.append(f"{day}: a session in the broker's calendar, not in ours")
```

Set arithmetic finds the two kinds of missing day. For every day both sides have, a third loop formats our open and close in New York time and compares them with the broker's pair, which is what catches a half-day one side does not know about. The function returns a list of plain sentences, empty when the calendars agree.

`test_broker_sessions_and_calendar_cross_check` builds all three disagreements around Thanksgiving 2026: a broker calendar that wrongly lists the holiday (26 November), omits the Wednesday before, and gives the half-day (27 November) a 16:00 close. Each produces its own sentence.

Against the real account the calendars agree: on the week checked on 2026-12-02 "including the 13:00 close on 2026-11-27" (`docs/API_NOTES.md`), for the next 14 days each time `ht doctor` runs, and for the next 30 days in the paper test `test_broker_calendar_agrees_with_ours_for_the_next_month` (section 17).

### 13.4 What goes wrong without it

If the exchange closed on a day our library still listed, `prepare` and `decide` would run, `trade` would submit orders into a closed market, and they would sit as `accepted` until the next open, to be filled a day late on stale decisions.

## 14. The clock-skew limit of 2 seconds (CON-085)

### 14.1 The idea

Clock skew is the difference between two clocks that should agree. Our server has a clock; the broker's servers have theirs. If they drift apart, "now" means different things to the two sides.

### 14.2 Why it matters here

Much of the system's safety is written in times. No order in the first 5 minutes after the open. Skip a symbol whose quote is over 60 seconds old. A fact is usable only if its `known_at` is strictly before the decision time ([chapter 02](02-point-in-time-data.md)). An order id contains the session date. A server clock that is 40 seconds fast would treat stale quotes as fresh and could start trading inside the forbidden opening minutes. The build plan's operations rules set the limit: "Halt if the server clock differs from the broker's clock by more than 2 seconds."

### 14.3 How this project does it

`src/ht/ops/reach.py`, function `check_broker_clock`:

```python
MAX_CLOCK_SKEW_SECONDS = 2.0  # E2: halt if our clock and the broker's differ by more
...
        before = clock.now()
        theirs = broker.clock().ts
        after = clock.now()
        midpoint = before + (after - before) / 2
        skew = abs((theirs - midpoint).total_seconds())
        level = Level.OK if skew <= MAX_CLOCK_SKEW_SECONDS else Level.FAIL
        return CheckResult(level, "broker clock", f"differs from ours by {skew:.2f} s (limit 2 s)")
```

Comparing two clocks over a network has a catch: asking takes time. If we note our time, then ask the broker, the answer is already later than our note by however long the question travelled. Measured that way, a slow connection looks like a wrong clock.

The check removes the travel time with a simple device. It reads our clock twice, just `before` the request and just `after` the answer arrives. The broker stamped its time somewhere between those two moments. If the trip out and the trip back take about as long as each other, the stamp belongs to the middle, so the broker's time is compared with the `midpoint` of our two readings. An example: we read 12:00:00.0, the answer arrives at 12:00:03.0, and the broker's stamp says 12:00:01.5. The midpoint is 12:00:01.5, so the skew is zero, although the read took 3 seconds. What remains uncertain is at most half the round trip, and only if the two directions are very unequal.

The absolute value means fast and slow both count. Up to and including 2 seconds is `ok`; anything more is `FAIL`.

`check_broker_clock(broker, clock)` takes a `Clock`, the injectable clock of [chapter 03](03-configuration-clock-and-the-live-guard.md), section 12, not a moment. `ht doctor` passes a `SystemClock`; tests pass a clock they control. `test_clock_skew_over_two_seconds_fails` uses a frozen clock and checks that 0.4 seconds passes and 2.5 seconds fails. `test_clock_skew_ignores_the_time_the_read_itself_takes` is the worked example above as a test: a `SteppingClock` that jumps 3 seconds between the two readings, a broker stamp in the middle, and a result of `ok` with "0.00 s".

On the real paper account on 2026-12-02 the difference was 0.00 seconds. Earlier the same day the same line read 0.42 seconds, and the difference between the two numbers is a bug story: until commit 0a03bda our time was taken once, before the account check, so the "skew" included the time two other requests had taken. That is BUG-010 in [chapter 05](05-bugs-and-known-gaps.md).

### 14.4 What goes wrong without it

Today the check only reports. There are no jobs to halt, so "halt" means a `FAIL` line and exit status 1 from `ht doctor`. The scheduler task (P4-06) lists "clock check" among its parts; that is where a skew over the limit will stop a trading job.

## 15. Reachability checks that never raise (CON-086)

### 15.1 The idea

A reachability check asks one small, harmless question of a service to prove three things at once: the network path works, the key is accepted, and the answer has the shape we expect. It is the difference between "the key is set" and "the key works".

### 15.2 Why it matters here

The build plan's P0-11 asks that `ht doctor` "reaches every service configured so far". The system depends on outside services that can be down, can revoke a key, or can change a response. Finding that out from a health command before the trading day is far better than finding it from a failed job at 08:30. And a health command must itself be dependable: it should report a dead service as a line of text and carry on to the next one, not crash halfway down the list.

### 15.3 How this project does it

`src/ht/ops/reach.py` has six checks. Every one returns the same small record.

`src/ht/ops/reach.py`, classes `Level` and `CheckResult`:

```python
class Level(StrEnum):
    OK = "ok"
    WARN = "warn"
    FAIL = "FAIL"


@dataclass(frozen=True)
class CheckResult:
    level: Level
    name: str
    detail: str

    def line(self) -> str:
        return f"{self.level.value:<4} {self.name}: {self.detail}"
```

Three levels. `ok` means the service answered as expected. `warn` means something a person should know that does not stop today's work. `FAIL` (in capitals so it stands out in a terminal) means the check did not pass, and it is the only level that changes the exit status. `line()` pads the level to four characters so the output lines up.

| Check | The one read it makes | `ok` | `warn` | `FAIL` |
|---|---|---|---|---|
| `check_broker_account` | The account and its configuration | Account passes `assert_account_safe` | Reads work but the account is not safe (section 16) | The broker cannot be read |
| `check_broker_clock` | The broker's clock | Within 2 seconds of ours | | More than 2 seconds apart, or unreadable |
| `check_quote` | The latest quote for one symbol | Two-sided | One-sided | Unreadable |
| `check_calendar` | The broker's sessions for the next 14 days | No mismatch | | Any mismatch (the first three are shown) |
| `check_fred` | The description of one series, VIXCLS | HTTP 200, prints its last-updated time | | Any other status, unreachable, or an answer of the wrong shape |
| `check_edgar` | One company's submissions feed (Apple) | HTTP 200, prints the company name | | No `@` in `SEC_USER_AGENT`, any other status, unreachable, or an answer of the wrong shape |

The broker checks take a `Broker`, so they work with any implementation and are tested with a stub. The two web checks take an injected `get(url, headers)` callable, the same pattern as the alerter's `post` in [chapter 03](03-configuration-clock-and-the-live-guard.md), section 18; `tests/unit/test_reach.py` passes fakes and never touches the network. The EDGAR check refuses before calling if the contact string has no email address in it, because the SEC blocks traffic that does not declare a contact (`docs/API_NOTES.md`).

Every check runs inside one wrapper. `src/ht/ops/reach.py`, function `_safe`:

```python
def _safe(name: str, fn: Callable[[], CheckResult]) -> CheckResult:
    try:
        return fn()
    except BrokerError as exc:
        return CheckResult(Level.FAIL, name, str(exc))
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return CheckResult(Level.FAIL, name, f"not reachable ({type(exc).__name__})")
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        return CheckResult(Level.FAIL, name, f"unexpected answer ({type(exc).__name__})")
```

Three kinds of failure, three kinds of line. A `BrokerError` already has a safe message (section 10), so it is shown. A network failure becomes "not reachable" with the type of the error and nothing else. That matters for FRED in particular: its key travels in the web address, and a network error message can repeat the address. The third group is for an answer that arrives but does not look as expected: text that is not JSON, a missing field, an empty list, the wrong kind of value. It becomes "unexpected answer" with the type of the error. The two wordings point a reader at different causes: "not reachable" at the network or the key, "unexpected answer" at a service that changed what it sends. The checks only read; none changes anything at a service.

### 15.4 What goes wrong without it

`test_unreachable_broker_fails_without_raising` makes the stub broker raise and checks the result is a `FAIL` line containing "APIError", not an exception. `test_fred_and_edgar_checks_use_the_injected_get` ends by making the fake `get` raise `TimeoutError` and checks the same. Without the wrapper, the first dead service would end `ht doctor` with a traceback and hide the state of every service listed after it.

The third group was added in commit 0a03bda. Before it, an answer with status 200 and an unexpected shape (the body `{}` from FRED, for example) raised `KeyError` straight through the wrapper, in spite of the module's promise that a check never raises. It was found while this section was being written; the story is BUG-011 in [chapter 05](05-bugs-and-known-gaps.md). `test_a_malformed_answer_is_a_failure_not_an_exception` now feeds the two web checks three malformed answers and expects a `FAIL` result from each.

## 16. How ht doctor uses the checks (CON-087)

### 16.1 The idea

`ht doctor` is the health command from [chapter 03](03-configuration-clock-and-the-live-guard.md), section 20. Until commit e78276a it looked only at the machine: config, variables, alert settings. Now, after those, it makes one read per configured service and prints one line each.

### 16.2 Why it matters here

The command has two audiences with opposite needs. A person setting up a machine wants every service tried. The unit tests, and a person on a plane, want no network at all. And the command's colour must stay meaningful: a doctor that is red for months for a reason everybody already knows teaches people to ignore red.

### 16.3 How this project does it

`src/ht/cli.py`, function `cmd_doctor`, the last lines:

```python
    if args.offline:
        print("note --offline: no external service was contacted")
    else:
        for result in _service_checks(settings.mode):
            print(result.line())
            failures += 1 if result.level is Level.FAIL else 0
    return 1 if failures else 0
```

`--offline` skips every service check and says so. Every `doctor` test in `tests/unit/test_cli.py` passes it, so `make check` never needs a key. Without the flag, `_service_checks` builds the list for the current mode:

1. If the broker key for this mode is set, build the client with `AlpacaBroker.from_env` and run four checks: account, clock (handing it a `SystemClock`), a quote for SPUS, and the calendar. If the key is not set, print one `warn` line saying the broker was skipped.
2. FRED and EDGAR: run the check if `FRED_API_KEY` or `SEC_USER_AGENT` is set, else a `warn` line saying it was skipped.
3. The halal screener and the Claude API: no check exists yet. With no key the line says "skipped"; with a key it says "key set; its check arrives with the client". Both are `warn`.

A service with no key is skipped with a note, never failed: a development machine may lack several keys on purpose. The exit status is 1 if any line anywhere is `FAIL`, and 0 otherwise. A `warn` never changes it. A config that does not load still exits 1 at once, before any check.

Output of `uv run ht doctor` in the build environment on 2026-12-02 at commit 0a03bda, before the market opened (the service lines only):

```text
warn broker account: status ACTIVE, equity 100000; reads work, but trading would be refused: account refused: no_shorting is false; max_margin_multiplier is 4, not 1
ok   broker clock: differs from ours by 0.00 s (limit 2 s)
warn market data: SPUS quote is one-sided (bid 53.65, ask 0.0)
ok   calendar: agrees with the broker for the next 14 days
ok   FRED: VIXCLS last updated 2026-12-01 08:37:38-06
ok   EDGAR: submissions feed answers (Apple Inc.)
warn halal screener: skipped, HALAL_API_KEY is not set
warn Claude API: skipped, ANTHROPIC_API_KEY is not set
```

Every topic of this chapter is in those eight lines: the unsafe default account (section 6), the clock within its limit (section 14), the one-sided IEX quote (section 11), the calendars agreeing (section 13). The exit status was 0, because nothing is `FAIL`.

The first line is the one that needs explaining. The account fails `assert_account_safe`, yet the line is `warn`.

`src/ht/ops/reach.py`, function `check_broker_account`:

```python
        try:
            assert_account_safe(acct)
        except AccountNotSafe as exc:
            return CheckResult(
                Level.WARN,
                "broker account",
                f"{summary}; reads work, but trading would be refused: {exc}",
            )
```

ADR-0004, decision 4, gives the reason: `ht doctor` reports an unsafe account as a warning, not a failure, "until order handling exists (P4-01). The collectors of Phase 1 only read, and a doctor that is red for months teaches people to ignore it. From P4-01 the same condition fails `ht doctor` and stops every trading job." Nothing built today can send an order, so an account that allows shorting cannot yet be misused by this code. The line still says, in words, that trading would be refused and why, so the owner sees it on every run.

### 16.4 What goes wrong without it

`test_safe_account_is_ok_and_default_paper_account_warns` pins both outcomes: the safe account is `ok`, and the default paper account is `warn` with "trading would be refused" in the text. If that test is still unchanged when P4-01 lands, the ADR's promise has been forgotten; the level must become `FAIL` in the same task that makes `submit` real.

## 17. Tests marked paper and make test-paper (CON-088)

### 17.1 The idea

Most tests should be hermetic: they use fakes, need nothing outside the repository and give the same result anywhere. A few questions can only be answered by the real service, such as "does our client still understand what the broker sends back today". Those tests are kept, but in a separate, clearly labelled group that never runs by accident.

### 17.2 Why it matters here

`make check` runs before every commit ([chapter 04](04-tech-stack-and-working-rules.md), section 12). If it needed the network and a key, a commit on a machine without them would be blocked, and a broker outage would stop all work. But fakes only prove that the client matches our belief about the broker; only a real call proves the belief.

### 17.3 How this project does it

A pytest marker is a label on a test. `pyproject.toml`, section `[tool.pytest.ini_options]`:

```toml
addopts = "-q -p no:cacheprovider --strict-markers -m 'not paper'"
markers = [
    "paper: talks to the broker's paper account; run nightly, never against live",
    ...
]
```

`-m 'not paper'` in the default options means a plain `uv run pytest` leaves out every test labelled `paper`. A separate target selects only them.

`Makefile`, target `test-paper`:

```make
# Reads the real paper account. Needs the paper keys; never run against live.
test-paper:
	uv run pytest -m paper --no-cov
```

The `-m paper` given on the command line replaces the default one. The tests live in `tests/integration/test_alpaca_paper.py`, and the whole file is labelled with one line, `pytestmark = pytest.mark.paper`.

`tests/integration/test_alpaca_paper.py`, the `broker` fixture:

```python
    if not os.environ.get("ALPACA_PAPER_KEY_ID"):
        pytest.skip("paper keys are not set")
    assert not any(k.startswith("ALPACA_LIVE_") for k in os.environ), "live variables present"
    return AlpacaBroker.from_env(Mode.PAPER, os.environ)
```

With no paper key, the tests are skipped, not failed. With any live variable in the environment, they refuse to run. The mode is written as `Mode.PAPER` in the code, so the file cannot be pointed at a live account by configuration. There are four tests and all four only read: the account is active with positive equity; the clock, the SPUS asset (tradable and fractionable) and a quote can be read; the broker's calendar agrees with ours for the next 30 days; and activities can be listed.

Measured on 2026-12-02 at commit 0a03bda in the build environment: `make test-paper` reports 4 passed and 138 deselected in about 2 seconds, and `uv run pytest` reports 112 passed, 4 deselected and 26 xfailed.

### 17.4 What goes wrong without it

Without the marker, either the real-account tests run in `make check` (and every commit depends on the broker being up), or they are not written and the first sign that the SDK changed a field is a failed job. Order tests against the paper account, including the duplicate-id case (T-IDEM-1), join this group with P4-01.

## 18. What the paper account taught us (CON-089)

### 18.1 The idea

Documentation says what a service is meant to do. A probe is a small real request made to see what it does. Where the two disagree, or the documentation is silent, the probe's answer is the fact, as long as it is written down with its date.

### 18.2 Why it matters here

The build plan's fractional-order rule rested on a documentation page that contradicted itself: one passage said limit orders are supported for fractional and notional orders, another said market orders only. The whole execution design (limit orders only, $1 at a time) depended on which passage was true. The plan told P0-06 to settle it on paper, and to stop and ask the owner if limit orders were refused.

### 18.3 What was measured

Everything in this section comes from `docs/API_NOTES.md`, section "Live calls (2026-12-02)", and findings 2, 9, 10 and 11. The probe orders were sent to the paper account on that date. They were limit orders priced at half the last trade so that they could not fill, all were cancelled afterwards, and the account ended with no open order and no position. They were sent straight to the broker's API during P0-06 (commit a1e3f00), before the client in this chapter existed; `AlpacaBroker` cannot send an order.

| Probe order (SPUS unless named) | Answer | What it teaches |
|---|---|---|
| $1 notional, limit, time in force `day` | HTTP 200, status `accepted` | Fractional limit orders are accepted on paper. The execution design stands |
| 0.01 shares, limit, `day` (worth $0.28) | HTTP 403, code 40310000, "cost basis must be >= minimal amount of order 1" | The $1 minimum is on the order's value (its cost basis), and applies to quantity orders too |
| $0.50 notional, limit, `day` | HTTP 422, code 42210000, "notional amount must be >= 1.00" | The same $1 minimum, on notional orders |
| The same `client_order_id` sent again | HTTP 422, code 40010001, "client_order_id must be unique" | A duplicate id is refused, with a code we can recognise |
| $1 notional, limit, time in force `gtc` | HTTP 422, "fractional orders must be DAY orders" | Fractional orders cannot be left open across days |
| $1 notional on MNZL | HTTP 403, "asset \"MNZL\" is not fractionable" | MNZL can only be bought in whole shares |
| 1 whole share, limit, `day` | HTTP 200, status `pending_new` then `new` | Whole-share orders pass through a state our first list of statuses did not have. It was added, with the rest of the SDK's list, in commit 0a03bda (BUG-009; section 5) |
| Sell 0.01 shares with no position | HTTP 422, "fractional orders cannot be sold short" | The broker refuses a fractional short sale even on an account with shorting on |
| Look up an order by our own id | HTTP 200 | The lookup the retry rule needs exists |
| Cancel all orders | HTTP 207 with one status per order | Nothing was left open |

Time in force is how long an order stays alive: `day` means until today's close, `gtc` means "good till cancelled".

### 18.4 What each fact changes

**Fractional limit orders are accepted.** The build plan's C5 design needs no workaround. One caution stays, in the notes' own words: "Paper acceptance does not prove live acceptance", so the owner's one hand-placed $1 order before go-live (P5-04) remains in the plan.

**The minimum is $1 of cost basis.** `min_order_usd: 1.00` in `config/profiles/micro.yaml` is right, and `MIN_ORDER_USD` in `src/ht/broker/alpaca.py` carries the same number into every `AssetInfo`. Before this probe, [chapter 03](03-configuration-clock-and-the-live-guard.md) could only call it "from the build plan".

**A duplicate id is HTTP 422 with code 40010001.** This is the missing half of the idempotency rule. When P4-01 builds `submit`, that exact answer is the signal to fetch the order by its id and adopt the broker's state instead of treating the call as a failure. The `DuplicateOrder` exception in `src/ht/broker/base.py` is waiting for it.

**Fractional orders must be `day` orders.** The plan already uses `day` for everything. The probe shows the broker enforces it, so there is no temptation to "leave it in overnight".

**MNZL is not fractionable.** The broker's asset record says `fractionable: false` for MNZL and `true` for the other seven ETFs on the allow-list. At about $10 of equity the micro profile cannot hold a whole share of MNZL, so its US core sleeve is SPUS or HLAL. MNZL stays the live-report benchmark; a benchmark is something we compare with, and nothing needs it to be held. `config/universe.yaml` still lists MNZL in the `us_core` sleeve, which is correct for a larger account. Nothing reads `fractionable` to choose or size a purchase yet, because no sizing code exists; it is built in Phase 2.

**No fractional shorts.** A small extra lock: even on the paper account as it stands, a fractional sell with no position is refused. It does not replace section 6, because a whole-share sell would not be.

**Still unknown.** Selling a position worth under $1 could not be tested, because no probe filled. For a $10 account that will hold positions of a dollar or two, it matters: if the broker refuses such a sale, a small position could be stuck. It is GAP-011 in [chapter 05](05-bugs-and-known-gaps.md).

## Where the docs and the code differ

> **Docs and code differ.** The build plan's C4 says `alpaca.py` asserts at start-up that the account has shorting off and a margin multiplier of 1, "and refuses to trade otherwise". The code has the assertion as a separate function, `assert_account_safe` in `src/ht/broker/base.py`, which `AlpacaBroker` never calls. Its only caller outside the tests is `check_broker_account` in `src/ht/ops/reach.py`, which turns a refusal into a warning. ADR-0004 (decisions 3 and 4) records this as deliberate until P4-01. What runs today: an unsafe account is reported, and nothing can trade on any account.

> **Docs and code differ.** The build plan's A1 says the calendar is "cross-checked daily against the broker's calendar", and the docstring of `src/ht/broker/checks.py` says the two "are compared daily". The comparison exists and runs whenever `ht doctor` or `make test-paper` runs. Nothing schedules either daily yet; the scheduler is P4-06.

> **Docs and code differ.** The build plan says to halt if our clock and the broker's differ by more than 2 seconds. The code (`check_broker_clock` in `src/ht/ops/reach.py`) reports `FAIL` and `ht doctor` exits 1. There is no job to halt until P4-06.

> **Docs and code differ.** The build plan's command table says `ht doctor` checks "every external service". The code (`_service_checks` in `src/ht/cli.py`) reads the broker, market data, FRED and EDGAR. For the halal screener and the Claude API it prints a `warn` line and contacts nothing; their checks arrive with their clients (P1-09 and P1-14).

> **Docs and code differ.** The build plan's test plan says paper tests "run nightly from a local scheduled job". The marker and `make test-paper` exist; the nightly job does not (it belongs with the host's schedule, P4-06 and P4-12). Until then it is run by hand.

Observations:

- `sessions` is a method of `AlpacaBroker` only. It is not part of the `Broker` protocol and `SimBroker` has no such method, because the simulated broker's sessions are our own calendar by construction.
- `SimBroker.fills` returns an empty list while `AlpacaBroker.fills` raises "not built". Both are honest for a skeleton; they converge when P2-08 and P4-01 land.
- Three small defects were found while writing this chapter and fixed the same day in commit 0a03bda. They are BUG-009 to BUG-011 in [chapter 05](05-bugs-and-known-gaps.md): `OrderStatus` had no `pending_new` (section 5), the clock check's reference time was taken before the account read (section 14), and the check wrapper did not catch an answer of the wrong shape (section 15). The excerpts in this chapter show the code after the fix.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-072 | The `Broker` protocol: one interface for simulated, paper and live (INV-5), one `submit` (INV-6) | [Section 1](#1-one-interface-for-every-broker-con-072) |
| CON-073 | Money and quantities as `Decimal`, never `float` | [Section 2](#2-money-as-decimal-never-float-con-073) |
| CON-074 | The value types: `Account` with `AccountConfig`, `Position`, `AssetInfo`, `MarketClock`, `Fill`, `Activity` | [Section 3](#3-the-value-types-con-074) |
| CON-075 | The quote: bid, ask, `two_sided`, `mid` and `spread` | [Section 4](#4-the-quote-two-sided-mid-and-spread-con-075) |
| CON-076 | Orders with exactly one of notional and quantity; `OrderState`; `OrderStatus` mirroring the SDK's list, with `accepted`, `pending_new` and `is_open` | [Section 5](#5-orders-and-their-states-con-076) |
| CON-077 | `assert_account_safe`: margin multiplier, shorting, and why a new paper account is refused (INV-7) | [Section 6](#6-account-safety-and-inv-7-con-077) |
| CON-078 | The `SimBroker` skeleton: what it answers today, what waits for P2-08 | [Section 7](#7-the-simbroker-skeleton-con-078) |
| CON-079 | The Alpaca client with SDK clients injected through two small protocols | [Section 8](#8-the-alpaca-client-and-its-injected-sdk-clients-con-079) |
| CON-080 | `from_env` and key names chosen by mode | [Section 9](#9-from_env-and-key-names-by-mode-con-080) |
| CON-081 | Broker errors that carry only the operation and the exception type | [Section 10](#10-errors-that-carry-no-cause-con-081) |
| CON-082 | IEX quotes on the free plan and one-sided quotes | [Section 11](#11-iex-quotes-and-one-sided-quotes-con-082) |
| CON-083 | Account activities through the raw endpoint; order handling not built until P4-01 | [Section 12](#12-activities-through-the-raw-endpoint-and-what-waits-for-p4-01-con-083) |
| CON-084 | The calendar cross-check against the broker (A1) | [Section 13](#13-the-calendar-cross-check-con-084) |
| CON-085 | The clock-skew limit of 2 seconds, measured against the midpoint of the read | [Section 14](#14-the-clock-skew-limit-of-2-seconds-con-085) |
| CON-086 | Reachability checks: one read per service, `ok`, `warn`, `FAIL`, never raise ("not reachable" or "unexpected answer") | [Section 15](#15-reachability-checks-that-never-raise-con-086) |
| CON-087 | How `ht doctor` uses the checks: `--offline`, skipped services, an unsafe account as a warning until P4-01 | [Section 16](#16-how-ht-doctor-uses-the-checks-con-087) |
| CON-088 | Tests marked `paper` and `make test-paper` | [Section 17](#17-tests-marked-paper-and-make-test-paper-con-088) |
| CON-089 | What the probe orders on the paper account taught us (2026-12-02) | [Section 18](#18-what-the-paper-account-taught-us-con-089) |

## Check your understanding

1. The paper account holds $100,000 and has never placed a short sale. Why does `assert_account_safe` refuse it, and why does `ht doctor` still exit with status 0?
2. After the close, the latest SPUS quote has a bid of 53.65 and an ask of 0. What does `Quote.mid` return, and what would go wrong if it returned the average?
3. The broker's SDK reports a bid as the float `53.65`. Why does the client convert it with `Decimal(str(value))` and not `Decimal(value)`, and which later job depends on the difference?
4. The trade job sends a buy, the connection drops, and the retry sends the same `client_order_id`. What exactly does the paper account answer, and what must the code built in P4-01 do with that answer?
5. Why is the account safety check a separate function and not part of `AlpacaBroker.__init__`? What would `ht doctor` be unable to do otherwise?
6. Someone adds a test that calls the real paper account and forgets to mark it `paper`. What happens on a machine with no keys, and which line of `pyproject.toml` would have protected `make check` had the marker been there?

<details>
<summary>Answers</summary>

1. The check reads the account's configuration, not its history: `no_shorting` is false and `max_margin_multiplier` is 4 (`docs/API_NOTES.md`, finding 9), and `assert_account_safe` in `src/ht/broker/base.py` refuses anything but shorting off and a multiplier of exactly 1. `check_broker_account` in `src/ht/ops/reach.py` turns that refusal into a `warn`, and only `FAIL` lines change the exit status. ADR-0004, decision 4, keeps it a warning until order handling exists (P4-01). Section 6 and section 16.
2. It returns nothing: it raises `BrokerError` with "quote has a missing side", because `two_sided` is false when either price is zero (`src/ht/broker/base.py`, class `Quote`; `test_one_sided_quote_has_no_mid`). An average would be 26.83, about half the real price, and any order priced from it would either never fill or sell far too cheaply. Section 4.
3. `Decimal(53.65)` copies the float's binary rounding error (53.6499999...), while `Decimal(str(53.65))` is exactly 53.65 (`_dec` in `src/ht/broker/alpaca.py`). The planned reconciliation compares our ledger with the broker's within 0.000001 shares and $0.01, which only works on exact values (ADR-0004, decision 1). Section 2.
4. HTTP 422 with code 40010001, "client_order_id must be unique" (`docs/API_NOTES.md`, the probe-order table, 2026-12-02). The code must treat that as "the first attempt arrived": fetch the order by its id and adopt the broker's state, not report a failure and not send a new id. Section 18 and [chapter 03](03-configuration-clock-and-the-live-guard.md), section 9.
5. A read-only client must be able to read an account that is not yet safe, to report it (ADR-0004, decision 3). If the constructor raised, `ht doctor` could not print the account's status, equity and the exact settings that are wrong, which is the information the owner needs to fix it. Section 6.
6. The test runs in `make check`, tries to build a client with no keys (or reaches the network) and fails, blocking the commit. With `pytestmark = pytest.mark.paper`, the default option `-m 'not paper'` in `addopts` leaves it out, and the fixture in `tests/integration/test_alpaca_paper.py` skips when the key is missing. Section 17.

</details>
