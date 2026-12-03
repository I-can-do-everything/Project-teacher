# 99. Concept index

Every concept taught in this folder (87 in all), with the chapter and
section that teaches it, and a glossary of the terms and abbreviations the
chapters use. Use it to look an idea up, or to check that you can explain
each one.

Bugs (`BUG-nnn`) and gaps (`GAP-nn`) are listed in
[chapter 08](08-bugs-and-known-gaps.md). Decisions (`D-nn`) are in
`docs/DECISIONS.md` in the code repository.

## 1. The learning path

Each level needs the ones named under "Needs first". Inside a chapter, read
the concepts in order.

| Level | Chapter | What you can do after it | Needs first |
|---|---|---|---|
| 1 | [01. The big picture](01-the-big-picture.md) | Say what the system does, for whom, what it promises and where it stands | Nothing |
| 2 | [02. Geohash and distance](02-geohash-and-distance.md) | Compute a distance and a geohash on paper; explain why nobody inside a circle or polygon is missed | Level 1 |
| 3 | [03. The feeds](03-the-feeds.md) | Explain what each feed returns, how calls are counted and capped, and how a flood level is computed from history | Level 2 |
| 4 | [04. The pipeline and the ledger](04-the-pipeline-and-the-ledger.md) | Follow an event from queue to message, and explain why nothing is sent twice and nothing is lost | Level 3 |
| 5 | [05. The bot, the web page and privacy](05-the-bot-the-web-page-and-privacy.md) | Explain how a person signs up and leaves, what is stored, and how an alert is written | Level 4 |
| 5 | [06. AWS and the zero-dollar design](06-aws-and-the-zero-dollar-design.md) | Read the stack, say what each service costs, and know what only a deploy can prove | Level 4 |
| 5 | [07. Tech stack and working rules](07-tech-stack-and-working-rules.md) | Run, test and change the code the way the project does | Level 4 |
| 6 | [08. Bugs and known gaps](08-bugs-and-known-gaps.md) | Tell the story of every defect and name what is still open | Levels 1 to 5 |

## 2. Concepts by chapter

### Chapter 01. The big picture

| ID | Concept | Where |
|---|---|---|
| CON-001 | The purpose: alerts for a chosen place, from public data, not official warnings | [01, section 1](01-the-big-picture.md#1-what-the-system-is-for-and-who-it-serves-con-001) |
| CON-002 | The four public feeds and what each contributes | [01, section 2](01-the-big-picture.md#2-the-four-public-feeds-con-002) |
| CON-003 | River floods against local rain | [01, section 3](01-the-big-picture.md#3-why-a-river-flood-feed-exists-con-003) |
| CON-004 | Severity tiers and alerting again on a higher tier | [01, section 4](01-the-big-picture.md#4-severity-tiers-and-a-higher-tier-alerts-again-con-004) |
| CON-005 | One normalised event record for every feed | [01, section 5](01-the-big-picture.md#5-one-shape-for-every-hazard-con-005) |
| CON-006 | Poll, match, notify: the journey of one event | [01, section 6](01-the-big-picture.md#6-the-journey-of-one-earthquake-file-by-file-con-006) |
| CON-007 | Invariants, each held by a named test | [01, section 7](01-the-big-picture.md#7-the-seven-invariants-and-the-tests-that-hold-them-con-007) |
| CON-008 | Gates A, B and C | [01, section 8](01-the-big-picture.md#8-the-three-gates-and-where-they-stand-con-008) |
| CON-009 | Always-free allowances, and nothing always on | [01, section 9](01-the-big-picture.md#9-zero-dollars-a-month-and-the-always-free-allowance-con-009) |
| CON-010 | Written, tested, deployed, proven: the real state | [01, section 10](01-the-big-picture.md#10-what-exists-today-and-what-does-not-con-010) |
| CON-011 | The repository layout | [01, section 11](01-the-big-picture.md#11-how-the-repository-is-laid-out-con-011) |

### Chapter 02. Geohash and distance

| ID | Concept | Where |
|---|---|---|
| CON-020 | Latitude and longitude, and the shrinking degree of longitude | [02, section 1](02-geohash-and-distance.md#1-latitude-and-longitude-con-020) |
| CON-021 | Great-circle distance and the haversine formula | [02, section 2](02-geohash-and-distance.md#2-great-circle-distance-and-the-haversine-formula-con-021) |
| CON-022 | Geohash encoding by alternate halving | [02, section 3](02-geohash-and-distance.md#3-a-geohash-names-a-rectangle-by-halving-the-world-con-022) |
| CON-023 | Base 32, precision, and the precision-4 grid of 1024 by 1024 cells | [02, section 4](02-geohash-and-distance.md#4-base-32-precision-and-the-size-of-a-cell-con-023) |
| CON-024 | Subscribers filed under their cell: a query per cell, not a scan | [02, section 5](02-geohash-and-distance.md#5-filing-subscribers-under-their-cell-con-024) |
| CON-025 | Covering a circle with cells, and the no false negatives rule | [02, section 6](02-geohash-and-distance.md#6-covering-a-circle-and-the-no-false-negatives-rule-con-025) |
| CON-026 | Exact minimum distance from a point to a latitude/longitude box | [02, section 7](02-geohash-and-distance.md#7-the-exact-distance-from-a-point-to-a-cell-con-026) |
| CON-027 | The antimeridian and the poles | [02, section 8](02-geohash-and-distance.md#8-the-antimeridian-and-the-poles-con-027) |
| CON-028 | Covering a GeoJSON polygon, ignoring holes | [02, section 9](02-geohash-and-distance.md#9-covering-a-polygon-con-028) |
| CON-029 | Point in polygon by the even-odd rule, honouring holes | [02, section 10](02-geohash-and-distance.md#10-point-in-polygon-and-why-holes-count-here-con-029) |
| CON-030 | The rounding allowance: 0.8 km for circles, 0.005 degrees for polygons | [02, section 11](02-geohash-and-distance.md#11-the-rounding-slack-privacy-must-never-remove-an-alert-con-030) |
| CON-031 | Property-based testing with hypothesis | [02, section 12](02-geohash-and-distance.md#12-property-based-testing-with-hypothesis-con-031) |
| CON-032 | One method for the cell index (the boundary bug, BUG-001) | [02, section 13](02-geohash-and-distance.md#13-the-boundary-bug-one-way-to-find-a-cell-con-032) |

### Chapter 03. The feeds

| ID | Concept | Where |
|---|---|---|
| CON-040 | A canonical event model, validated at the border with pydantic | [03, section 1](03-the-feeds.md#1-one-shape-for-every-feed-checked-at-the-border-con-040) |
| CON-041 | Adapters and per-item isolation: a failed feed against a rejected item | [03, section 2](03-the-feeds.md#2-adapters-and-one-bad-item-con-041) |
| CON-042 | Querying by update time, and identifiers that change (aliases) | [03, section 3](03-the-feeds.md#3-usgs-asking-what-changed-and-names-that-change-con-042) |
| CON-043 | Magnitude tiers and the impact radius formula | [03, section 4](03-the-feeds.md#4-magnitude-tiers-and-the-radius-formula-con-043) |
| CON-044 | A static feed file, the conditional request (ETag, 304) with a bookmark saved only once the events are queued, and a circle standing in for a footprint | [03, section 5](03-the-feeds.md#5-gdacs-a-file-a-conditional-request-and-a-circle-con-044) |
| CON-045 | Rate limits counted per IP address and by weight | [03, section 6](03-the-feeds.md#6-how-open-meteo-counts-calls-con-045) |
| CON-046 | A call budget reserved before sending: the circuit breaker | [03, section 7](03-the-feeds.md#7-the-call-budget-as-a-circuit-breaker-con-046) |
| CON-047 | Hazards from a forecast: units guard, horizon, rolling sums, and one identity per cell per day | [03, section 8](03-the-feeds.md#8-heat-and-rain-from-an-hourly-forecast-con-047) |
| CON-048 | River discharge on a model grid, and the one-time river search | [03, section 9](03-the-feeds.md#9-finding-the-river-inside-a-cell-con-048) |
| CON-049 | Annual maxima, return periods and a Gumbel fit by the method of moments | [03, section 10](03-the-feeds.md#10-return-periods-and-a-gumbel-fit-by-hand-con-049) |
| CON-050 | The cell profile (expensive work done once) and flood episodes | [03, section 11](03-the-feeds.md#11-the-cell-profile-and-flood-episodes-con-050) |
| CON-051 | Replaying real disasters and reporting the result as found | [03, section 12](03-the-feeds.md#12-what-the-real-data-showed-about-2010-and-2022-con-051) |
| CON-052 | Real fixtures and a fake HTTP client | [03, section 13](03-the-feeds.md#13-testing-adapters-without-a-network-con-052) |

### Chapter 04. The pipeline and the ledger

| ID | Concept | Where |
|---|---|---|
| CON-070 | Message queues and at-least-once delivery | [04, section 1](04-the-pipeline-and-the-ledger.md#1-queues-and-at-least-once-delivery-con-070) |
| CON-071 | Visibility timeout, `maxReceiveCount` and dead-letter queues | [04, section 2](04-the-pipeline-and-the-ledger.md#2-visibility-timeout-and-dead-letter-queues-con-071) |
| CON-072 | A queue trigger against a wake-up call, and the cost of idle polling | [04, section 3](04-the-pipeline-and-the-ledger.md#3-one-queue-with-a-trigger-and-one-emptied-on-a-wake-up-call-con-072) |
| CON-073 | Partial batch failure reporting | [04, section 4](04-the-pipeline-and-the-ledger.md#4-reporting-the-failures-of-a-batch-one-by-one-con-073) |
| CON-074 | Partition key and sort key, item layouts, Query against Scan | [04, section 5](04-the-pipeline-and-the-ledger.md#5-dynamodb-keys-and-the-three-tables-con-074) |
| CON-075 | Strong and eventual consistency; a pointer item in place of an index | [04, section 6](04-the-pipeline-and-the-ledger.md#6-strong-and-eventual-consistency-and-the-pointer-item-con-075) |
| CON-076 | Conditional writes, transactions, and a counter that cannot drift | [04, section 7](04-the-pipeline-and-the-ledger.md#7-conditional-writes-and-transactions-con-076) |
| CON-077 | A budget reservation as one conditional update | [04, section 8](04-the-pipeline-and-the-ledger.md#8-the-call-budget-as-a-conditional-update-con-077) |
| CON-078 | Deduplication by hazard and tier (new, resume, widened, duplicate, superseded), and a widened circle matched again | [04, section 9](04-the-pipeline-and-the-ledger.md#9-is-this-event-news-con-078) |
| CON-079 | Matching as a funnel, and old events that are stored but alert nobody | [04, section 10](04-the-pipeline-and-the-ledger.md#10-the-matcher-step-by-step-con-079) |
| CON-080 | Idempotency and the delivery ledger: claim, send, record | [04, section 11](04-the-pipeline-and-the-ledger.md#11-idempotency-and-the-delivery-ledger-con-080) |
| CON-081 | Stale claims, and the send with an unknown outcome | [04, section 12](04-the-pipeline-and-the-ledger.md#12-stale-claims-and-the-send-nobody-can-account-for-con-081) |
| CON-082 | Sorting a service's answers into permanent and temporary failures | [04, section 13](04-the-pipeline-and-the-ledger.md#13-what-telegram-can-answer-con-082) |
| CON-083 | Job expiry, the last check against `/stop`, and the dead-letter redrive | [04, section 14](04-the-pipeline-and-the-ledger.md#14-job-expiry-and-the-dead-letter-redrive-con-083) |

### Chapter 05. The bot, the web page and privacy

| ID | Concept | Where |
|---|---|---|
| CON-100 | A Telegram bot, an update and a webhook | [05, section 1](05-the-bot-the-web-page-and-privacy.md#1-a-bot-and-a-webhook-con-100) |
| CON-101 | The webhook secret, constant-time comparison, and answering 200 to a failed update | [05, section 2](05-the-bot-the-web-page-and-privacy.md#2-the-secret-in-the-webhook-and-answering-200-to-a-failure-con-101) |
| CON-102 | HMAC, and deriving secrets from one stored secret | [05, section 3](05-the-bot-the-web-page-and-privacy.md#3-one-secret-two-derived-ones-con-102) |
| CON-103 | The bot's conversation as a stateless function of one update | [05, section 4](05-the-bot-the-web-page-and-privacy.md#4-the-conversation-command-by-command-con-103) |
| CON-104 | The deep link payload, and keeping its JavaScript and Python sides in agreement | [05, section 5](05-the-bot-the-web-page-and-privacy.md#5-a-place-inside-a-link-con-104) |
| CON-105 | Rounding before storage, what is stored and logged, and what `/stop` deletes | [05, section 6](05-the-bot-the-web-page-and-privacy.md#6-privacy-what-is-kept-and-what-is-not-con-105) |
| CON-106 | Alerts from fixed templates: one list of facts, two languages, escaped feed text, the drill banner | [05, section 7](05-the-bot-the-web-page-and-privacy.md#7-alerts-as-fixed-templates-con-106) |
| CON-107 | Checking figures in both directions (T-FMT-1) | [05, section 8](05-the-bot-the-web-page-and-privacy.md#8-t-fmt-1-every-figure-in-both-directions-con-107) |
| CON-108 | No build step, `textContent` against `innerHTML`, and a content security policy | [05, section 9](05-the-bot-the-web-page-and-privacy.md#9-a-page-with-no-build-step-and-text-that-stays-text-con-108) |
| CON-109 | Right-to-left layout and bidirectional isolation | [05, section 10](05-the-bot-the-web-page-and-privacy.md#10-right-to-left-text-and-the-bdi-element-con-109) |
| CON-110 | A public endpoint cached at the edge for five minutes | [05, section 11](05-the-bot-the-web-page-and-privacy.md#11-the-public-list-of-recent-hazards-con-110) |
| CON-111 | One-click unsubscribe and the body hash header | [05, section 12](05-the-bot-the-web-page-and-privacy.md#12-one-click-unsubscribe-and-a-header-the-browser-must-compute-con-111) |

### Chapter 06. AWS and the zero-dollar design

| ID | Concept | Where |
|---|---|---|
| CON-120 | Serverless billing, and always-free against 12-month and credit-based free | [06, section 1](06-aws-and-the-zero-dollar-design.md#1-serverless-and-three-kinds-of-free-con-120) |
| CON-121 | The services in the stack and the headroom of each | [06, section 2](06-aws-and-the-zero-dollar-design.md#2-the-services-and-how-far-each-is-from-its-allowance-con-121) |
| CON-122 | Infrastructure as code: CDK, constructs, synthesis, the CloudFormation template | [06, section 3](06-aws-and-the-zero-dollar-design.md#3-infrastructure-as-code-cdk-synth-and-the-template-con-122) |
| CON-123 | Provisioned capacity units, burst capacity, and `Deliveries` as the speed limit | [06, section 4](06-aws-and-the-zero-dollar-design.md#4-the-tables-capacity-units-and-the-speed-limit-of-a-large-alert-con-123) |
| CON-124 | Idle polling by a Lambda trigger, and the one-trigger design | [06, section 5](06-aws-and-the-zero-dollar-design.md#5-the-queues-and-why-only-one-has-a-trigger-con-124) |
| CON-125 | Function memory, timeout, architecture, and explicit log groups with retention | [06, section 6](06-aws-and-the-zero-dollar-design.md#6-the-six-functions-memory-architecture-and-logs-con-125) |
| CON-126 | CloudFront, function URLs and origin access control | [06, section 7](06-aws-and-the-zero-dollar-design.md#7-the-web-side-a-private-bucket-two-function-urls-one-distribution-con-126) |
| CON-127 | Schedules, combined alarms, the dashboard and budgets | [06, section 8](06-aws-and-the-zero-dollar-design.md#8-schedules-alarms-the-dashboard-and-the-budgets-con-127) |
| CON-128 | One secret in Parameter Store, and why not Secrets Manager | [06, section 9](06-aws-and-the-zero-dollar-design.md#9-one-secret-in-parameter-store-con-128) |
| CON-129 | Allow-list against deny-list, and testing an audit with broken inputs | [06, section 10](06-aws-and-the-zero-dollar-design.md#10-the-template-audit-con-129) |
| CON-130 | Bundling for ARM without Docker, web files outside the stack, no reserved concurrency | [06, section 11](06-aws-and-the-zero-dollar-design.md#11-three-build-decisions-arm-without-docker-web-files-outside-the-stack-no-reserved-concurrency-con-130) |
| CON-131 | What a mock cannot prove: the deploy checklist | [06, section 12](06-aws-and-the-zero-dollar-design.md#12-what-only-a-real-deploy-can-prove-con-131) |

### Chapter 07. Tech stack and working rules

| ID | Concept | Where |
|---|---|---|
| CON-150 | A lock file, uv, dependency groups and the src layout | [07, section 1](07-tech-stack-and-working-rules.md#1-uv-the-lock-file-and-the-layout-of-the-project-con-150) |
| CON-151 | Formatting and linting with ruff, and the rule families in use | [07, section 2](07-tech-stack-and-working-rules.md#2-ruff-one-formatter-and-one-linter-con-151) |
| CON-152 | Static type checking in strict mode, and protocols | [07, section 3](07-tech-stack-and-working-rules.md#3-mypy-in-strict-mode-con-152) |
| CON-153 | pytest, markers, warnings as errors, and property tests with hypothesis | [07, section 4](07-tech-stack-and-working-rules.md#4-pytest-markers-and-property-tests-con-153) |
| CON-154 | A mock of AWS, fixtures, and what a mock cannot show | [07, section 5](07-tech-stack-and-working-rules.md#5-moto-a-mock-of-aws-and-its-limits-con-154) |
| CON-155 | Dependency injection: `Deps`, thin handlers and test doubles | [07, section 6](07-tech-stack-and-working-rules.md#6-dependency-injection-the-outside-world-as-one-object-con-155) |
| CON-156 | A local gate in place of CI, the Makefile targets and pre-commit hooks | [07, section 7](07-tech-stack-and-working-rules.md#7-make-check-the-only-gate-and-why-there-is-no-ci-con-156) |
| CON-157 | A secret scan by pattern | [07, section 8](07-tech-stack-and-working-rules.md#8-the-secret-scan-con-157) |
| CON-158 | Structured logs, the embedded metric format, and metrics without dimensions | [07, section 9](07-tech-stack-and-working-rules.md#9-structured-logs-and-metrics-that-cost-nothing-con-158) |
| CON-159 | A dev server on the real handlers, and operator commands that read the stack's outputs | [07, section 10](07-tech-stack-and-working-rules.md#10-the-dev-server-and-the-operator-commands-con-159) |
| CON-160 | Testing JavaScript from Python through Node | [07, section 11](07-tech-stack-and-working-rules.md#11-testing-javascript-from-python-con-160) |
| CON-161 | Commit messages that say why, and the exit status of a shell pipe | [07, section 12](07-tech-stack-and-working-rules.md#12-the-commit-history-and-a-check-that-ran-inside-a-pipe-con-161) |

## 3. Glossary

| Term | Meaning |
|---|---|
| Advisory, watch, warning, emergency | The four severity tiers, ordered. A higher tier of the same hazard alerts again; the same or a lower tier never does (01, CON-004). |
| Alias | Another id under which USGS has published the same earthquake. Kept so a renamed event is not mistaken for a new one (03, CON-042). |
| Always-free allowance | An AWS allowance that does not end after twelve months or when sign-up credits run out, such as 1 million Lambda requests a month (06, CON-120). |
| Annual maximum | The largest daily river discharge of one year. The flood levels are fitted to these (03, CON-049). |
| arm64 | The processor architecture of AWS Graviton. Every function runs on it, and the package is built for it (06, CON-125, CON-130). |
| At-least-once delivery | A queue's promise that a message arrives, possibly more than once. Everything after the queue must cope with repeats (04, CON-070). |
| Base 32 | The 32-character alphabet a geohash is written in, five bits per character (02, CON-023). |
| `bdi` | An HTML element that isolates a value's text direction, so a date inside Urdu text is not reordered (05, CON-109). |
| Burst capacity | Unused DynamoDB capacity, up to five minutes of it, that a table may spend in a rush (06, CON-123). |
| CDK | AWS Cloud Development Kit: the stack written as Python code, which produces a CloudFormation template (06, CON-122). |
| Cell | One precision-4 geohash rectangle, about 39 by 19.5 km at the equator. Subscribers are stored under their cell (02, CON-022 to CON-024). |
| Circuit breaker | The daily cap of 8,000 weighted Open-Meteo calls, reserved before a request is sent (03, CON-046; 04, CON-077). |
| Claim | A `pending` row in the delivery ledger, written before a send so that only one run can send (04, CON-080, CON-081). |
| CloudFormation | The AWS service that creates resources from a template. The audit checks the template (06, CON-122). |
| CloudFront | AWS's content delivery network. It serves the page and signs requests to the private web API (06, CON-126). |
| CON-nnn | A concept id. Each chapter has its own block (this index). |
| Conditional write | A DynamoDB write that happens only if a stated condition holds, checked and applied as one step (04, CON-076). |
| Content security policy | A response header that tells the browser which scripts, styles and hosts the page may use (05, CON-108). |
| Cover | The set of cells that together hold every point of a circle or polygon (02, CON-025, CON-028). |
| D-nn | A decision taken on the owner's behalf during the build, in `docs/DECISIONS.md` (01, CON-010). |
| Dead-letter queue, DLQ | Where SQS moves a message after three failed receives, so it stops blocking the rest (04, CON-071). |
| Deep link | A `t.me` link whose `start` parameter carries the chosen place, tier and language to the bot (05, CON-104). |
| Delivery ledger | The `Deliveries` table: one row per alert per subscriber, the record that stops a second send (04, CON-080). |
| Discharge | The volume of water a river carries past a point, in m³/s (03, CON-048). |
| DynamoDB | AWS's key-value database. Three provisioned tables hold subscribers, events and deliveries (04, CON-074). |
| Embedded metric format, EMF | A log line that CloudWatch turns into a metric, with no API call (07, CON-158). |
| Episode | One continuous flood in one cell. Each tier alerts once per episode (03, CON-050). |
| ERA5 | The weather reanalysis behind Open-Meteo's archive API, used for the heat and rain fixtures (03). |
| ETag | A version label a server sends with a file. Sent back, it lets the server answer "not changed" (03, CON-044). |
| Eventual consistency | A read that may not yet see a write made a moment ago. Strong consistency always does (04, CON-075). |
| Fixture | A saved real response used by the tests in place of the network (03, CON-052; 07, CON-154). |
| GAP-nn | A known gap between the plan and what is built or proved (08). |
| GDACS | The Global Disaster Alert and Coordination System: earthquakes, cyclones, floods and volcanoes with a colour level (01, CON-002; 03, CON-044). |
| Geohash | A short string that names a rectangle of the Earth by halving longitude and latitude in turn (02, CON-022). |
| GeoJSON | The standard JSON format for points and polygons, with positions as [longitude, latitude] (02, CON-028). |
| GloFAS | The Copernicus Global Flood Awareness System, the river model behind Open-Meteo's flood API (01, CON-003; 03, CON-048). |
| Gumbel distribution | The distribution fitted to annual maxima to estimate the 2, 5 and 20-year flood levels (03, CON-049). |
| Haversine formula | The great-circle distance between two points on a sphere (02, CON-021). |
| HMAC | A keyed hash. The webhook secret and the unsubscribe token are HMACs of the bot token (05, CON-102). |
| Hypothesis | The Python library that generates test inputs to look for a counterexample to a stated property (02, CON-031; 07, CON-153). |
| Idempotent | Giving the same result however many times it is done. The pipeline is, per hazard, tier and subscriber (04, CON-080). |
| INV-n | One of the seven invariants of the build plan, each held by a named test (01, CON-007). |
| Lambda | AWS's function service: code that runs per request, billed per request and per GB-second (06, CON-121, CON-125). |
| Lambda trigger | An event source mapping: Lambda polls a queue and calls a function with batches. It polls even an empty queue (04, CON-072). |
| moto | A library that imitates AWS services in memory for tests (07, CON-154). |
| mypy | A static type checker, run in strict mode (07, CON-152). |
| Origin access control, OAC | CloudFront signing its requests so that the bucket and the web function accept nobody else (06, CON-126). |
| Open-Meteo | A free weather API, also serving flood and geocoding data (01, CON-002; 03, CON-045). |
| Parameter Store | AWS Systems Manager's store for settings and secrets. It holds the bot token (06, CON-128). |
| Partition key, sort key | The two parts of a DynamoDB item's key. Items with one partition key are read together by a Query (04, CON-074). |
| Point in polygon | The even-odd test of whether a point is inside a polygon (02, CON-029). |
| Poison message | A message that can never be processed. It must not block the others (03, CON-041; 04, CON-071, CON-073). |
| Property test | A test that states a rule and checks it on many generated inputs (02, CON-031; 07, CON-153). |
| Provisioned capacity | DynamoDB read and write units reserved per second. 25 of each are free for ever; the stack uses 16 (06, CON-123). |
| pydantic | The library that validates every event against the canonical model (03, CON-040). |
| Return period | How often, on average, a flow is reached or exceeded: a 20-year flood has a 1 in 20 chance each year (03, CON-049). |
| ruff | The formatter and linter (07, CON-151). |
| Serverless | Code that runs only when called, with no machine to keep on (06, CON-120). |
| SQS | Simple Queue Service: the two queues between the stages (04, CON-070). |
| Synthesis, `cdk synth` | Turning the CDK code into a CloudFormation template (06, CON-122). |
| T-... | A test named in the build plan, such as `T-DEDUPE-2` (01, CON-007). |
| Template audit | The allow-list check of the synthesized template, which is Gate A (06, CON-129). |
| Transaction | Several DynamoDB writes that all happen or none do (04, CON-076). |
| TTL | Time to live: DynamoDB deletes an item after the time it carries (04, CON-074). |
| USGS | The United States Geological Survey, the earthquake feed (01, CON-002; 03, CON-042). |
| uv | The Python package and environment manager, with a hashed lock file (07, CON-150). |
| Visibility timeout | How long a received message stays hidden before SQS hands it out again (04, CON-071). |
| Webhook | A URL that Telegram calls with each update for the bot (05, CON-100). |
| Weighted call | Open-Meteo's unit of use: one request counts as more than one call when it asks for many locations, days or variables (03, CON-045). |
