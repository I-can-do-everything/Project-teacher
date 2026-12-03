# Serverless Geo-Matched Hazard Alerts (AWS) — Development Plan (Agent Handoff)

This is the build specification for an autonomous engineering workflow or developer. It turns the Hazard Alerts concept into strict AWS Always-Free guardrails, modules, data contracts, ordered tasks, gates, and invariant tests.

## How to use this plan

Take tasks in dependency order, prove each one with `make check` locally on the Mac, and stop at every **OWNER** checkpoint or **Gate** before deploying infrastructure changes that touch AWS billing boundaries.

**Mission.** Build a zero-server, event-driven public safety system on AWS that monitors global and regional natural hazards—earthquakes, riverine and flash floods, cyclones, extreme heatwaves, and torrential rain—deduplicates evolving events, matches affected geographic zones against subscriber locations in milliseconds, and delivers plain-language alerts (English + optional Urdu) via Telegram for \$0.00/month even after AWS promotional sign-up credits expire.

**Key refinements added to the original concept:**
1. **Riverine Flood Blind-Spot Fix (Pakistan Case):** Checking only local rain misses river floods (like Indus basin floods in Sindh and South Punjab triggered by upstream monsoon melt/rain days earlier). We add **Open-Meteo's free GloFAS Flood API** (Copernicus river discharge in $\text{m}^3/\text{s}$ vs. flood return-period thresholds) alongside USGS, GDACS, and Open-Meteo Weather—free and keyless.
2. **Geohash Cell Batching (Rate-Limit Survival):** Querying Open-Meteo once per user would get the Lambda IP banned (`10,000 calls/day` limit) once a few hundred people sign up. Instead, subscribers are bucketed into **Geohash precision-4 cells (~39 km × 20 km)** in DynamoDB so 5,000 users across 35 cities require only **35 API calls per cycle**.
3. **True Post-Month-6 \$0.00 Architecture:** AWS S3 and API Gateway are *not* permanently Always-Free after promotional credits/12-month windows end. To keep monthly cost at literally \$0.00 past month 6:
   - Static frontend sits behind **CloudFront Always-Free** (`1 TB` transfer + `10M` requests/mo) with aggressive edge caching so S3 origin reads stay near zero (<\$0.01/mo).
   - Sign-up/unsubscribe API uses a **Lambda Function URL** fronted by CloudFront (covered under Lambda's permanent Always-Free `1M` requests/mo), avoiding API Gateway post-trial fees—while keeping an optional HTTP API Gateway toggle in CDK if desired for demos.
4. **Severity-Upgrade Deduplication:** Disasters evolve (`M5.4` revised to `M6.3`, or GDACS `Green -> Red`). Deduplication tracks `(source, event_id, severity_tier)` so duplicates are dropped silently while major escalations still alert people in danger.

---

## Hard Invariants (Enforced by Code & Tests)

| ID | Invariant | Enforced by |
| --- | --- | --- |
| `INV-1` | **Zero Always-On Compute or Networking.** No NAT Gateways, VPC-attached Lambdas (unless VPC-free public egress), RDS, EC2, ALB, Kinesis, or Lambda@Edge may exist in the synthesized CloudFormation template. | `T-COST-1` inspects `cdk synth` JSON and fails the build if any forbidden AWS resource type appears. |
| `INV-2` | **Permanent Free-Tier Ceiling.** Provisioned DynamoDB stays at or below `25 RCU / 25 WCU` total across the account; Lambda memory stays `128–256 MB` ARM64; CloudWatch log groups enforce `7-day` retention (never `Never Expire`). | `T-COST-2` asserts table billing mode, capacity units, log retention, and budget alarms in synthesized template. |
| `INV-3` | **Cell-Batched Polling Only.** Open-Meteo Weather and Flood APIs are queried per *unique active Geohash-4 cell*, never per subscriber row, with a hard circuit breaker at `8,000 calls/day`. | `T-POLL-1` verifies 1,000 simulated subscribers in one city produce exactly 1 weather + 1 flood request. |
| `INV-4` | **Idempotent State-Transition Dedupe.** The exact same `(hazard_id, severity_tier)` can never notify the same `(subscriber_id)` twice, even across SQS retries or duplicate Lambda runs; a *higher* `severity_tier` on the same `hazard_id` MUST notify. | Conditional DynamoDB writes (`attribute_not_exists`) on `deliveries` + `T-DEDUPE-1` and `T-DEDUPE-2`. |
| `INV-5` | **Poison-Message Isolation.** One malformed upstream feed item or blocked Telegram chat never drops alerts for other subscribers. | Batch-item failure reporting (`ReportBatchItemFailures`) on SQS consumers + Dead-Letter Queues (`maxReceiveCount: 3`) + `T-DLQ-1`. |
| `INV-6` | **Deterministic Alert Safety.** Plain-language alert formatting uses deterministic, unit-tested templates (distance, magnitude/discharge/temp, official link, safety action). No LLM sits in the critical alert path where it could hallucinate evacuation orders or numbers. | `T-FMT-1` checks exact numerical fidelity between normalized event data and rendered Telegram/Web text. |
| `INV-7` | **Privacy & Instant Unsubscribe.** Coordinates are rounded to ~1 km (`0.01°`) before storage; `/stop` in Telegram or 1-click web unsubscribe deletes the subscriber record immediately. | `T-PRIV-1` and `T-UNSUB-1`. |

---

## Repository & Commit Rules

- **No GitHub Actions.** All linting, type-checking, unit/invariant tests, and `cdk synth` template audits run locally from the Mac terminal via `Makefile` and `pre-commit` hooks before every `git push` to `main`.
- **Single Stack, Clean Teardown.** `make deploy` deploys from Mac terminal using AWS CDK (Python or TypeScript—Python 3.12 selected below for clean geo/feed math + `uv` reproducibility). `make destroy` tears down cleanly when testing.
- **Secrets.** Only one external secret exists: `TELEGRAM_BOT_TOKEN`, stored in **AWS Systems Manager (SSM) Parameter Store (`Standard`, free)**—never AWS Secrets Manager (which costs \$0.40/secret/month!).

---

## Architecture & AWS Free-Tier Budget Math

```mermaid
flowchart LR
    EB["EventBridge Scheduler (Every 10–30m)"] --> F["Fetcher Lambda"]
    U["USGS GeoJSON"] --> F
    G["GDACS GeoJSON"] --> F
    O["Open-Meteo Weather + GloFAS Flood"] --> F
    F -->|"Normalized Events"| Q1["SQS: RawEventsQueue (+ DLQ)"]
    Q1 --> M["Dedupe & Geo-Matcher Lambda"]
    D[("DynamoDB: Subscribers, Events, Deliveries")] <--> M
    M -->|"Fan-out Match Jobs"| Q2["SQS: NotificationQueue (+ DLQ)"]
    Q2 --> N["Notifier Lambda (Rate-Limited)"]
    N --> T["Telegram Bot API (Free)"]
    W["User Browser / Telegram Webhook"] --> CF["CloudFront CDN (Always Free)"]
    CF --> S3["S3 Static Web UI"]
    CF --> API["Subscription Lambda URL"]
    API <--> D
```

**Monthly Usage vs. AWS Permanent Always-Free Caps (Assuming 1,000 Subscribers Across 40 Cities):**

| AWS Service | Projected Monthly Usage | Permanent Always-Free Allowance | Post-Month-6 Cost |
| --- | --- | --- | --- |
| **EventBridge Scheduler** | ~8,640 runs/mo (every 10m USGS/GDACS, 30m Meteo) | 14,000,000 invocations/mo | **\$0.00** |
| **AWS Lambda (ARM64, 128 MB)** | ~45,000 invocations/mo (~12,000 GB-s) | 1,000,000 reqs + 400,000 GB-s/mo | **\$0.00** |
| **Amazon SQS** | ~90,000 requests/mo (long polling `20s`) | 1,000,000 requests/mo | **\$0.00** |
| **Amazon DynamoDB** | < 50 MB data; Provisioned `5 RCU / 5 WCU` | 25 GB + `25 RCU / 25 WCU` Provisioned | **\$0.00** |
| **Amazon CloudFront** | Web UI + API proxy (< 5 GB, < 100k reqs) | 1 TB egress + 10,000,000 HTTPS reqs/mo | **\$0.00** |
| **SSM Parameter Store** | 1 Standard Parameter (`TELEGRAM_BOT_TOKEN`) | 10,000 Standard Parameters | **\$0.00** |
| **CloudWatch** | 1 Dashboard (up to 50 metrics), 7-day logs (< 1 GB), 5 Alarms | 3 Dashboards, 5 GB logs, 10 Standard Alarms | **\$0.00** |
| **AWS Budgets** | 2 Zero-Spend / \$1 Threshold Email Alerts | First 2 action-free budgets free | **\$0.00** |
| **Amazon S3 (Origin Only)** | ~2 MB static bundle, cached 24h at CloudFront | Credit-covered first 6m; ~\$0.01/mo after | **~\$0.01** |

---

## Public Hazard Feeds & Thresholds

| Feed | Endpoint | Schedule | Trigger Criteria | Keyless? |
| --- | --- | --- | --- | --- |
| **USGS Earthquakes** | `earthquake.usgs.gov/fdsnws/event/1/query?format=geojson` (past 1 hour, `minmagnitude=4.0`) | Every 10 min | Dynamic impact radius: $R_{\text{km}} = \max(30, 10^{0.43 M - 1.2})$; `M >= 4.5` Advisory, `M >= 5.5` Watch, `M >= 6.5` Warning | Yes (No rate cap) |
| **GDACS Disasters** | `gdacs.org/gdacsapi/api/events/geteventlist/SEARCH` (`FL`, `TC`, `EQ`, `VO`) | Every 15 min | GDACS `Orange` or `Red` alert level, or `Green` flood/cyclone intersecting subscriber polygon/radius | Yes (Attribute GDACS) |
| **Open-Meteo Weather** | `api.open-meteo.com/v1/forecast` (active Geohash-4 centroids) | Every 30 min | Heatwave: `apparent_temperature >= 44°C` (or local 99th pct); Extreme Rain: `precipitation >= 50 mm / 24h` or `25 mm / 3h` | Yes (`10k/day` non-commercial) |
| **Open-Meteo GloFAS Flood** | `flood-api.open-meteo.com/v1/flood` (`river_discharge`, `river_discharge_mean`, `river_discharge_max`) | Every 3 hours | Forecast river discharge exceeds `2-year` (Advisory), `5-year` (Watch), or `20-year` (Emergency) historical return threshold | Yes (`10k/day` non-commercial) |

---

## Data Contracts (Single-Table or 3-Table Provisioned DynamoDB)

Using **3 clean tables** inside the free `25 RCU / 25 WCU` pool (allocating `8 RCU / 8 WCU` to `Subscribers`, `4/4` to `HazardEvents`, `4/4` to `Deliveries` = `16/16` total, safely below `25/25`):

1. **`Subscribers` Table**
   - `PK`: `GH4#<geohash4>` (enables single `Query` per affected ~39 km cell—zero full-table scans during matching!)
   - `SK`: `SUB#<subscriber_id>`
   - `GSI1` (`ByChannelUser` — `2 RCU / 2 WCU`): `GSI1PK = CHAN#<telegram_chat_id_or_web_token>` (for `/stop`, `/location`, `/status` lookups)
   - Attributes: `lat_rounded`, `lon_rounded`, `geohash6`, `lang` (`en` | `ur`), `min_severity` (`advisory` | `watch` | `warning`), `place_label`, `created_at`, `active`.

2. **`HazardEvents` Table**
   - `PK`: `EVENT#<source>#<external_id>`
   - `SK`: `VER#<severity_tier>` (`advisory` = 1, `watch` = 2, `warning` = 3, `emergency` = 4)
   - `GSI1` (`RecentByCell`): `GSI1PK = GH4#<geohash4>`, `GSI1SK = TS#<iso_utc>` (powers the public web map & recent-events feed!)
   - Attributes: `hazard_type` (`earthquake` | `river_flood` | `flash_rain` | `heatwave` | `cyclone`), `title`, `metrics_json`, `affected_gh4_cells`, `source_url`, `issued_at`, `ttl` (30 days auto-expiry).

3. **`Deliveries` Table (Idempotency Ledger)**
   - `PK`: `DELIV#<source>#<external_id>#<severity_tier>`
   - `SK`: `SUB#<subscriber_id>`
   - Attributes: `delivered_at`, `channel`, `telegram_msg_id`, `ttl` (14 days auto-expiry so storage stays tiny forever).

---

## Repository Layout

```text
hazard-alerts/
  README.md  pyproject.toml  uv.lock  Makefile  .pre-commit-config.yaml  cdk.json
  infra/
    app.py  stack.py  budgets.py  alarms.py  template_assertions.py
  src/hazards/
    common/         models.py  geohash.py  haversine.py  dynamo.py  logging.py  config.py
    feeds/          usgs.py  gdacs.py  open_meteo_weather.py  open_meteo_flood.py
    handlers/       poll_feeds.py  match_and_dedupe.py  send_telegram.py  subscription_api.py  dlq_redrive.py
    templates/      en.py  ur.py
  web/
    index.html  app.js  styles.css     (Zero-build lightweight map + city/pin signup + live feed)
  tests/
    unit/  integration/  invariants/  fixtures/
  docs/
    PROGRESS.md  API_NOTES.md  COST_PROOF.md  runbook.md  adr/
```

---

## Phased Roadmap & Tasks

| Phase | Scope | Ends at |
| --- | --- | --- |
| **Phase 0 · AWS Safe Setup & Local Harness** | Account MFA, Zero-Spend/\$1 Budgets, local `uv` + CDK + `moto` AWS mock setup | Gate A:Synthesized Stack Proves \$0 Guardrails |
| **Phase 1 · Feed Adapters & Geo-Math Engine** | USGS, GDACS, Open-Meteo Weather & GloFAS Flood normalizers + Geohash-4 polygon/radius cover | All feed & geo property tests green |
| **Phase 2 · Event Pipeline, SQS/DLQ & Telegram Bot** | DynamoDB tables, Dedupe/Matcher, rate-limited Telegram Notifier + `/start`, `/location`, `/stop` webhook | Gate B: End-to-End Simulated Flood & Quake Drill |
| **Phase 3 · Web Map UI, CloudWatch & Production Deploy** | CloudFront + S3 static map UI, public recent-hazards endpoint, CloudWatch dashboard + alarms | Gate C: 7 Days Unattended Live Run + Cost Proof |

### Ordered Task Breakdown

| ID | Task | Depends on | Done when |
| --- | --- | --- | --- |
| `P0-01` | **OWNER:** Create/configure AWS account, enable root MFA, set AWS Budgets alert at \$0.01 forecasted / \$1.00 actual, create Telegram Bot via `@BotFather`, store token locally for SSM upload | None | Budget email confirmed; bot token ready |
| `P0-02` | Scaffold repo (`uv`, `ruff`, `mypy`, `pytest`, `hypothesis`, `aws-cdk-lib`, `moto`, `Makefile`, `pre-commit`) | `P0-01` | `make check` runs clean locally on Mac |
| `P0-03` | Live API verification spike: hit USGS, GDACS, Open-Meteo Weather & GloFAS Flood endpoints for Pakistan coordinates (Karachi, Sukkur/Indus, Islamabad, Swat); save real JSON fixtures and document quirks in `docs/API_NOTES.md` | `P0-02` | Real fixtures saved; `API_NOTES.md` dated |
| `P0-04` | Write CDK stack skeleton (`infra/stack.py`) + cost/security invariant tests (`T-COST-1`, `T-COST-2`) | `P0-02` | `cdk synth` passes `T-COST-1` and `T-COST-2` |
| `P1-01` | Implement `geohash.py` & `haversine.py`: point-to-GH4, circle-to-covering-GH4-cells, and GeoJSON polygon-to-covering-GH4-cells | `P0-02` | Property tests prove zero false negatives for points inside radius/polygon |
| `P1-02` | Build feed adapters (`usgs.py`, `gdacs.py`, `open_meteo_weather.py`, `open_meteo_flood.py`) normalizing all four into canonical `NormalizedHazardEvent` Pydantic models | `P0-03`, `P1-01` | Fixture tests parse real quake, cyclone, heatwave, and Indus flood payloads; `T-POLL-1` passes |
| `P2-01` | Build DynamoDB repository (`dynamo.py`): active Geohash-4 cell index, subscriber CRUD, conditional event/delivery writes | `P0-04`, `P1-01` | `moto` integration tests pass `T-DEDUPE-1`, `T-DEDUPE-2`, `T-PRIV-1`, `T-UNSUB-1` |
| `P2-02` | Build `poll_feeds.py` -> `RawEventsQueue` -> `match_and_dedupe.py` -> `NotificationQueue` with partial batch failure reporting (`ReportBatchItemFailures`) and DLQs | `P1-02`, `P2-01` | `T-DLQ-1` proves 1 poisoned message lands in DLQ while 9 valid siblings succeed |
| `P2-03` | Build `templates/en.py` & `templates/ur.py` + `send_telegram.py` Notifier with SQS `maxConcurrency: 2` rate control and Telegram webhook commands (`/start`, location pin share, `/lang`, `/test`, `/stop`) | `P2-02` | `T-FMT-1` passes; Telegram test message renders cleanly |
| `P3-01` | Build zero-dependency static Web UI (`web/`): interactive Leaflet + OpenStreetMap pin picker (no paid Google Maps key!), severity/language selector, Telegram deep-link handoff, and live 7-day regional hazard map | `P2-03` | Lighthouse score > 95; works on 3G mobile viewport |
| `P3-02` | Add CloudWatch Free Dashboard (invocations, matched alerts, DLQ depth > 0 alarm, Lambda error alarm, DynamoDB throttles) + `docs/runbook.md` | `P2-03`, `P3-01` | `cdk diff` reviewed; **OWNER** approves `make deploy` |
| `P3-03` | Run 7-day live burn-in + synthetic drill injection; capture AWS Cost Explorer screenshot in `docs/COST_PROOF.md` | `P3-02` | Gate C signed off: \$0.00 compute/DB spend, zero DLQ leaks |

---

## Gates

| Gate | Pass Criteria | If It Fails |
| --- | --- | --- |
| **Gate A: Cost & Infra Audit** | `T-COST-1` and `T-COST-2` pass on `cdk synth`; zero NAT/VPC/EC2/SecretsManager resources; DynamoDB provisioned <= `16 RCU / 16 WCU`; logs set to 7 days | Fix CDK stack before first `cdk deploy` |
| **Gate B: Disaster Replay Drill** | Replay historical 2022 Pakistan Indus flood discharge + M6.0 Hindu Kush quake + 47°C Jacobabad heatwave against test subscribers: 100% matched within 60s of poll, 0 duplicate sends on re-poll, severity upgrade fires cleanly | Fix geo-matching or dedupe logic locally |
| **Gate C: Live Burn-In & Cost Proof** | 7 unattended days in AWS with real feeds, zero unhandled DLQ items, `/stop` tested live, AWS Cost Explorer confirms Always-Free bounds | Diagnose bottleneck and patch |
