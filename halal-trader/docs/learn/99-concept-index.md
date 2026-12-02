# 99. Concept index

Every concept taught in this folder, in the order it is first taught, with the
chapter and section that teaches it. Use it to look an idea up, or to check
that you can explain each one. The glossary at the end expands every
abbreviation the chapters use.

Bugs (`BUG-nnn`) and gaps (`GAP-nnn`) are listed in the "Bugs covered" table
of [chapter 05](05-bugs-and-known-gaps.md).

## 1. Concepts by chapter


### Chapter 01: The big picture

| ID | Concept | Where |
| --- | --- | --- |
| CON-001 | The problem and the owner: a learning project with about $10 at stake after a paper phase | [01, Section 1](01-the-big-picture.md#1-the-problem-and-the-owner-con-001) |
| CON-002 | Halal at the project level: long-only, no margin or shorting or options, screened stocks plus halal ETFs | [01, Section 2](01-the-big-picture.md#2-what-halal-means-at-the-level-of-this-project-con-002) |
| CON-003 | The benchmark (a passively held halal ETF, SPUS for gates) and the honest odds | [01, Section 3](01-the-big-picture.md#3-the-benchmark-and-the-honest-odds-con-003) |
| CON-004 | One planned trading day: stream, prepare, decide, trade, risk_monitor, close_out | [01, Section 4](01-the-big-picture.md#4-one-planned-trading-day-from-end-to-end-con-004) |
| CON-005 | Invariants as design philosophy, enforced by code and tests, with strict placeholders | [01, Section 5](01-the-big-picture.md#5-invariants-as-the-design-philosophy-con-005) |
| CON-006 | INV-1 The market is the judge | [01, Section 6](01-the-big-picture.md#6-inv-1-the-market-is-the-judge-con-006) |
| CON-007 | INV-2 Point-in-time everything | [01, Section 7](01-the-big-picture.md#7-inv-2-point-in-time-everything-con-007) |
| CON-008 | INV-3 No LLM look-ahead | [01, Section 8](01-the-big-picture.md#8-inv-3-no-llm-look-ahead-con-008) |
| CON-009 | INV-4 Simple before advanced | [01, Section 9](01-the-big-picture.md#9-inv-4-simple-before-advanced-con-009) |
| CON-010 | INV-5 One code path | [01, Section 10](01-the-big-picture.md#10-inv-5-one-code-path-con-010) |
| CON-011 | INV-6 Hard rules beat judgement | [01, Section 11](01-the-big-picture.md#11-inv-6-hard-rules-beat-judgement-con-011) |
| CON-012 | INV-7 Long-only with cash behaviour | [01, Section 12](01-the-big-picture.md#12-inv-7-long-only-with-cash-behaviour-con-012) |
| CON-013 | INV-8 Real-time in and daily out | [01, Section 13](01-the-big-picture.md#13-inv-8-real-time-in-and-daily-out-con-013) |
| CON-014 | The gates A to D | [01, Section 14](01-the-big-picture.md#14-the-gates-a-to-d-con-014) |
| CON-015 | Roles to packages and the repository map | [01, Section 15](01-the-big-picture.md#15-roles-to-packages-and-the-repository-map-con-015) |

### Chapter 02: Point-in-time data

| ID | Concept | Where |
| --- | --- | --- |
| CON-016 | Look-ahead bias and leakage | [02, Section 1](02-point-in-time-data.md#1-look-ahead-bias-and-leakage-con-016) |
| CON-017 | The point-in-time idea and `known_at`, strictly before t | [02, Section 2](02-point-in-time-data.md#2-the-point-in-time-idea-and-known_at-con-017) |
| CON-018 | Append-only tables and versions | [02, Section 3](02-point-in-time-data.md#3-append-only-tables-and-versions-con-018) |
| CON-019 | `pit_quality` and the backfilled-rows rule | [02, Section 4](02-point-in-time-data.md#4-pit_quality-and-the-backfilled-rows-rule-con-019) |
| CON-020 | The common columns and row validation | [02, Section 5](02-point-in-time-data.md#5-the-common-columns-and-row-validation-con-020) |
| CON-021 | The as-of read rule and the DuckDB window query | [02, Section 6](02-point-in-time-data.md#6-the-as-of-read-rule-and-the-duckdb-query-con-021) |
| CON-022 | Partitioning by the `known_at` date | [02, Section 7](02-point-in-time-data.md#7-partitioning-by-the-known_at-date-con-022) |
| CON-023 | Deterministic tie-breaking (version, ingested_at, row hash) | [02, Section 8](02-point-in-time-data.md#8-deterministic-tie-breaking-con-023) |
| CON-024 | `security_id` as the key, `symbol` as a dated attribute | [02, Section 9](02-point-in-time-data.md#9-security_id-is-the-key-and-symbol-is-a-dated-attribute-con-024) |
| CON-025 | The `Store` object and the read-guard hook for the holdout | [02, Section 10](02-point-in-time-data.md#10-the-store-object-and-the-read-guard-hook-con-025) |
| CON-026 | The as-of property test | [02, Section 11](02-point-in-time-data.md#11-the-as-of-property-test-con-026) |
| CON-027 | Leakage controls: built now and built later | [02, Section 12](02-point-in-time-data.md#12-leakage-controls-built-now-and-built-later-con-027) |
| CON-028 | The source tables | [02, Section 13](02-point-in-time-data.md#13-the-source-tables-con-028) |
| CON-029 | Derived tables and `register` | [02, Section 14](02-point-in-time-data.md#14-derived-tables-and-register-con-029) |
| CON-030 | The audit read and the feature import contract | [02, Section 15](02-point-in-time-data.md#15-the-audit-read-and-the-feature-import-contract-con-030) |

### Chapter 03: Configuration, clock and the live guard

| ID | Concept | Where |
| --- | --- | --- |
| CON-031 | Configuration as layered YAML in a fixed order | [03, Section 1](03-configuration-clock-and-the-live-guard.md#1-configuration-as-layered-yaml-con-031) |
| CON-032 | Deep merge: mappings merge, leaves replace | [03, Section 2](03-configuration-clock-and-the-live-guard.md#2-deep-merge-con-032) |
| CON-033 | Pydantic validation, `extra=forbid`, domain checks (bands, no leverage) | [03, Section 3](03-configuration-clock-and-the-live-guard.md#3-validation-with-pydantic-and-the-domain-checks-con-033) |
| CON-034 | `TBD-<who>` markers and `Settings.require` | [03, Section 4](03-configuration-clock-and-the-live-guard.md#4-tbd-markers-and-settingsrequire-con-034) |
| CON-035 | The resolved config hash | [03, Section 5](03-configuration-clock-and-the-live-guard.md#5-the-resolved-config-hash-con-035) |
| CON-036 | Mode versus profile (INV-5), micro proven on paper | [03, Section 6](03-configuration-clock-and-the-live-guard.md#6-mode-versus-profile-con-036) |
| CON-037 | Secrets only in environment variables, `.env.example` names only | [03, Section 7](03-configuration-clock-and-the-live-guard.md#7-secrets-only-in-the-environment-con-037) |
| CON-038 | Log redaction by secret value | [03, Section 8](03-configuration-clock-and-the-live-guard.md#8-log-redaction-con-038) |
| CON-039 | Deterministic order ids and safe retries | [03, Section 9](03-configuration-clock-and-the-live-guard.md#9-deterministic-order-ids-con-039) |
| CON-040 | Run ids and content hashes | [03, Section 10](03-configuration-clock-and-the-live-guard.md#10-run-ids-and-content-hashes-con-040) |
| CON-041 | `security_id` from the CIK | [03, Section 11](03-configuration-clock-and-the-live-guard.md#11-security_id-from-the-cik-con-041) |
| CON-042 | The injectable clock and replay | [03, Section 12](03-configuration-clock-and-the-live-guard.md#12-the-injectable-clock-con-042) |
| CON-043 | The XNYS calendar and half-days | [03, Section 13](03-configuration-clock-and-the-live-guard.md#13-the-xnys-calendar-and-half-days-con-043) |
| CON-044 | `next_open_after`: when a fact becomes usable | [03, Section 14](03-configuration-clock-and-the-live-guard.md#14-next_open_after-as-the-rule-for-when-a-fact-is-usable-con-044) |
| CON-045 | The live-mode guard, `LIVE_APPROVED` and gate sign-offs | [03, Section 15](03-configuration-clock-and-the-live-guard.md#15-the-live-mode-guard-and-live_approved-con-045) |
| CON-046 | OpenSSH signatures verified in Python | [03, Section 16](03-configuration-clock-and-the-live-guard.md#16-the-ssh-signature-verified-in-python-con-046) |
| CON-047 | Non-live modes refuse `ALPACA_LIVE_*` | [03, Section 17](03-configuration-clock-and-the-live-guard.md#17-non-live-modes-refuse-live-variables-con-047) |
| CON-048 | Alerts: Telegram, Slack (the channel in use), `NullAlerter`, injected HTTP | [03, Section 18](03-configuration-clock-and-the-live-guard.md#18-alerts-to-the-owners-phone-con-048) |
| CON-049 | The dead-man ping | [03, Section 19](03-configuration-clock-and-the-live-guard.md#19-the-dead-man-ping-con-049) |
| CON-050 | `ht doctor`: local checks, then one read per service; `--offline`; exit codes | [03, Section 20](03-configuration-clock-and-the-live-guard.md#20-ht-doctor-con-050) |

### Chapter 04: Tech stack and working rules

| ID | Concept | Where |
| --- | --- | --- |
| CON-051 | Python 3.12 pinned to one minor version | [04, Section 1](04-tech-stack-and-working-rules.md#1-python-312-pinned-to-one-minor-version-con-051) |
| CON-052 | uv and the committed lockfile | [04, Section 2](04-tech-stack-and-working-rules.md#2-uv-and-the-committed-lockfile-con-052) |
| CON-053 | hatchling, the src layout and the `ht` command | [04, Section 3](04-tech-stack-and-working-rules.md#3-hatchling-the-src-layout-and-the-ht-command-con-053) |
| CON-054 | The runtime libraries and why each was chosen | [04, Section 4](04-tech-stack-and-working-rules.md#4-the-runtime-libraries-con-054) |
| CON-055 | pytest configuration and pytest-cov | [04, Section 5](04-tech-stack-and-working-rules.md#5-pytest-and-pytest-cov-con-055) |
| CON-056 | hypothesis and property tests | [04, Section 6](04-tech-stack-and-working-rules.md#6-hypothesis-and-property-tests-con-056) |
| CON-057 | ruff with the security rules | [04, Section 7](04-tech-stack-and-working-rules.md#7-ruff-including-the-security-rules-con-057) |
| CON-058 | mypy strict with the pydantic plugin | [04, Section 8](04-tech-stack-and-working-rules.md#8-mypy-strict-with-the-pydantic-plugin-con-058) |
| CON-059 | import-linter and the architecture contracts | [04, Section 9](04-tech-stack-and-working-rules.md#9-import-linter-and-the-architecture-contracts-con-059) |
| CON-060 | pre-commit and the two local hooks | [04, Section 10](04-tech-stack-and-working-rules.md#10-pre-commit-con-060) |
| CON-061 | Planned tools not yet used, and the task that brings each | [04, Section 11](04-tech-stack-and-working-rules.md#11-the-planned-tools-that-are-not-used-yet-con-061) |
| CON-062 | make check as the only gate; no hosted CI | [04, Section 12](04-tech-stack-and-working-rules.md#12-make-check-as-the-only-gate-and-no-hosted-ci-con-062) |
| CON-063 | Strict expected-fail placeholders and "never weaken a test" | [04, Section 13](04-tech-stack-and-working-rules.md#13-strict-expected-fail-placeholders-and-never-weaken-a-test-con-063) |
| CON-064 | ADRs for every open decision | [04, Section 14](04-tech-stack-and-working-rules.md#14-adrs-for-every-open-decision-con-064) |
| CON-065 | The gates A to D and the owner's sign-off | [04, Section 15](04-tech-stack-and-working-rules.md#15-the-gates-a-to-d-and-who-signs-them-con-065) |
| CON-066 | The task log in PROGRESS.md | [04, Section 16](04-tech-stack-and-working-rules.md#16-the-task-log-in-progressmd-con-066) |
| CON-067 | Commit rules: main only, plain English, one change | [04, Section 17](04-tech-stack-and-working-rules.md#17-commit-rules-main-only-plain-english-one-change-con-067) |
| CON-068 | Secrets and the files never committed | [04, Section 18](04-tech-stack-and-working-rules.md#18-secrets-and-the-files-that-must-never-be-committed-con-068) |
| CON-069 | The repository as a map of what is built | [04, Section 19](04-tech-stack-and-working-rules.md#19-the-repository-as-a-map-of-what-is-built-con-069) |
| CON-070 | How to run and test | [04, Section 20](04-tech-stack-and-working-rules.md#20-how-to-run-and-test-con-070) |
| CON-071 | The API notes and working rule 3: dated, quoted, thirteen findings, live calls, open items marked | [04, Section 21](04-tech-stack-and-working-rules.md#21-the-api-notes-and-working-rule-3-con-071) |

### Chapter 06: The broker and the service checks

| ID | Concept | Where |
| --- | --- | --- |
| CON-072 | The `Broker` protocol: one interface for simulated, paper and live (INV-5), one `submit` (INV-6) | [06, Section 1](06-the-broker-and-the-service-checks.md#1-one-interface-for-every-broker-con-072) |
| CON-073 | Money and quantities as `Decimal`, never `float` | [06, Section 2](06-the-broker-and-the-service-checks.md#2-money-as-decimal-never-float-con-073) |
| CON-074 | The value types: `Account` with `AccountConfig`, `Position`, `AssetInfo`, `MarketClock`, `Fill`, `Activity` | [06, Section 3](06-the-broker-and-the-service-checks.md#3-the-value-types-con-074) |
| CON-075 | The quote: bid, ask, `two_sided`, `mid` and `spread` | [06, Section 4](06-the-broker-and-the-service-checks.md#4-the-quote-two-sided-mid-and-spread-con-075) |
| CON-076 | Orders with exactly one of notional and quantity; `OrderState`; `OrderStatus` mirroring the SDK's list, with `accepted`, `pending_new` and `is_open` | [06, Section 5](06-the-broker-and-the-service-checks.md#5-orders-and-their-states-con-076) |
| CON-077 | `assert_account_safe`: margin multiplier, shorting, and why a new paper account is refused (INV-7) | [06, Section 6](06-the-broker-and-the-service-checks.md#6-account-safety-and-inv-7-con-077) |
| CON-078 | The `SimBroker` skeleton: what it answers today, what waits for P2-08 | [06, Section 7](06-the-broker-and-the-service-checks.md#7-the-simbroker-skeleton-con-078) |
| CON-079 | The Alpaca client with SDK clients injected through two small protocols | [06, Section 8](06-the-broker-and-the-service-checks.md#8-the-alpaca-client-and-its-injected-sdk-clients-con-079) |
| CON-080 | `from_env` and key names chosen by mode | [06, Section 9](06-the-broker-and-the-service-checks.md#9-from_env-and-key-names-by-mode-con-080) |
| CON-081 | Broker errors that carry only the operation and the exception type | [06, Section 10](06-the-broker-and-the-service-checks.md#10-errors-that-carry-no-cause-con-081) |
| CON-082 | IEX quotes on the free plan and one-sided quotes | [06, Section 11](06-the-broker-and-the-service-checks.md#11-iex-quotes-and-one-sided-quotes-con-082) |
| CON-083 | Account activities through the raw endpoint; order handling not built until P4-01 | [06, Section 12](06-the-broker-and-the-service-checks.md#12-activities-through-the-raw-endpoint-and-what-waits-for-p4-01-con-083) |
| CON-084 | The calendar cross-check against the broker (A1) | [06, Section 13](06-the-broker-and-the-service-checks.md#13-the-calendar-cross-check-con-084) |
| CON-085 | The clock-skew limit of 2 seconds, measured against the midpoint of the read | [06, Section 14](06-the-broker-and-the-service-checks.md#14-the-clock-skew-limit-of-2-seconds-con-085) |
| CON-086 | Reachability checks: one read per service, `ok`, `warn`, `FAIL`, never raise ("not reachable" or "unexpected answer") | [06, Section 15](06-the-broker-and-the-service-checks.md#15-reachability-checks-that-never-raise-con-086) |
| CON-087 | How `ht doctor` uses the checks: `--offline`, skipped services, an unsafe account as a warning until P4-01 | [06, Section 16](06-the-broker-and-the-service-checks.md#16-how-ht-doctor-uses-the-checks-con-087) |
| CON-088 | Tests marked `paper` and `make test-paper` | [06, Section 17](06-the-broker-and-the-service-checks.md#17-tests-marked-paper-and-make-test-paper-con-088) |
| CON-089 | What the probe orders on the paper account taught us (2026-12-02) | [06, Section 18](06-the-broker-and-the-service-checks.md#18-what-the-paper-account-taught-us-con-089) |

## 2. Glossary

| Term | Meaning |
| --- | --- |
| AAOIFI | Accounting and Auditing Organization for Islamic Financial Institutions. Its Shariah Standard 21 is the screening standard the project uses (chapter 01, CON-002). |
| ADR | Architecture decision record: a short file in `docs/adr/` recording a decision the build plan left open (chapter 04, CON-064). ADR-0004 covers the broker (chapter 06). |
| ADV | Average daily dollar volume, the liquidity measure in the universe filter (planned, chapter 01). |
| Alpaca | The broker whose paper account the system reads today, through its SDK `alpaca-py` (chapter 06, CON-079). |
| API | Application programming interface: the way one program talks to another, such as the broker's or the SEC's web services. |
| API notes | `docs/API_NOTES.md`: the dated, quoted record of what each external service's documentation says and what live calls returned, written before any client is coded (chapter 04, CON-071). |
| as-of read | A read that returns, for each key, the latest version knowable strictly before a given moment (chapter 02, CON-021). |
| ask, bid | The lowest price a seller will accept and the highest a buyer offers; together they are a quote (chapter 06, CON-075). |
| CAT fee | A regulatory fee the broker deducts on purchases as well as on sales; the plan's cost model had it on sells only (chapter 04, CON-071). |
| CIK | Central Index Key, the SEC's permanent number for a filer; the basis of `security_id` (chapter 03, CON-041). |
| CLI | Command-line interface; here the `ht` command (chapter 03, CON-050). |
| Decimal | Python's exact decimal number type, used for every money amount and share quantity at the broker (chapter 06, CON-073). |
| DuckDB | An in-process SQL database used to query the Parquet files (chapter 02, CON-021; chapter 04, CON-054). |
| ed25519 | A modern elliptic-curve signature scheme; the only SSH key type the live guard accepts (chapter 03, CON-046). |
| EDGAR | The SEC's filing system, the source of fundamentals (planned, chapter 02, CON-028); `ht doctor` already checks that it answers (chapter 06, CON-086). |
| ETF | Exchange-traded fund: a listed fund holding a basket of securities; the portfolio's core (chapter 01, CON-002). |
| FinBERT | A frozen finance-sentiment language model planned for scoring news; its history plan is on hold (chapter 05, GAP-009). |
| fractionable | Said of a security the broker sells in pieces smaller than one share; MNZL is not (chapter 06, CON-074, CON-089). |
| FRED | Federal Reserve Economic Data, the source of macro series (planned, chapter 02, CON-028); `ht doctor` already checks that it answers (chapter 06, CON-086). |
| Gate | A pre-registered checkpoint between phases that only the owner signs (chapter 01, CON-014; chapter 04, CON-065). |
| hypothesis | A Python library that generates test inputs to find counterexamples to a stated property (chapter 04, CON-056). |
| IC | Information coefficient: the rank correlation between predicted and realised returns (planned, chapter 01, CON-014). |
| IEX | One US stock exchange, a single venue; the free data plan gives real-time quotes from IEX only, so a quote can be wide or one-sided (chapter 06, CON-082). |
| INV-n | One of the eight invariants of the build plan (chapter 01, CON-005 to CON-013). |
| known_at | The UTC moment a row's fact first became knowable (chapter 02, CON-017). |
| LLM | Large language model; here Claude, called only through `llm/` (chapter 01, CON-006, CON-008). |
| margin multiplier | How many dollars of buying power the broker gives per dollar of equity; anything above 1 is borrowing and is refused (chapter 06, CON-077). |
| mid, spread | The midpoint between bid and ask, and the gap between them as a fraction of the midpoint (chapter 06, CON-075). |
| mypy | A static type checker for Python, run in strict mode (chapter 04, CON-058). |
| notional | An order size given in dollars instead of shares (chapter 06, CON-076). |
| paper account | A broker account with simulated cash and real market prices; also the label (`paper`) on tests that read it (chapter 06, CON-088). |
| Parquet | A columnar file format; every store table is Parquet files (chapter 02, CON-022). |
| PIT | Point-in-time (chapter 02, CON-017). |
| pydantic | A validation library; every config block and `LIVE_APPROVED` are pydantic models (chapter 03, CON-033). |
| ruff | A fast Python linter and formatter (chapter 04, CON-057). |
| SDK | Software development kit: a library a service publishes for calling it; here `alpaca-py` (chapter 06, CON-079). |
| SEC | The United States Securities and Exchange Commission. |
| SIC | Standard Industrial Classification code, used in the business screen (chapter 01, CON-002). |
| SIP | Securities Information Processor, the consolidated US market data feed (chapter 02, CON-028). |
| short selling | Selling shares one does not own, borrowed from the broker; forbidden by INV-7 (chapter 06, CON-077). |
| SimBroker | The simulated broker used by tests and, later, the backtester (chapter 06, CON-078). |
| skew (clock) | The difference between our clock and the broker's, measured against the midpoint of the read; the limit is 2 seconds (chapter 06, CON-085). |
| SPUS, HLAL, MNZL | Tickers of US-listed halal ETFs; SPUS is the gate benchmark; MNZL cannot be bought in fractions (chapter 01, CON-003; chapter 06, CON-089). |
| sshsig | The OpenSSH signature file format produced by `ssh-keygen -Y sign` (chapter 03, CON-046). |
| TBD-<who> | A config placeholder naming who or what sets the value (chapter 03, CON-034). |
| time in force | How long an order stays alive: `day` until today's close, `gtc` until cancelled; fractional orders must be `day` (chapter 06, CON-089). |
| UTC | Coordinated Universal Time; every stored timestamp is UTC (chapter 02, CON-020). |
| uv | A Python package and environment manager with a lockfile (chapter 04, CON-052). |
| XNYS | The ISO market identifier for the New York Stock Exchange, used for the session calendar (chapter 03, CON-043). |
| YAML | The human-readable file format of everything in `config/` (chapter 03, CON-031). |

## Concepts covered

This chapter teaches no new concept; it indexes CON-001 to CON-089.
