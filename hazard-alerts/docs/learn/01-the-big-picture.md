# 01. The big picture

What you will learn:

- What the system is for, who it serves, and what it deliberately is not
- What each of the four public feeds contributes, and why a river-flood feed exists at all
- What the four severity tiers are, what "a higher tier alerts again" means, and why a revision inside one tier can still reach people who were not told
- How one real earthquake travels through the code, file by file, to the exact text a subscriber would read
- What the seven invariants promise, and which test holds each one
- What the three gates are and where each stands today
- What "$0.00 a month" means, and what is built, what is unproven and what is still yours to decide

Before this, read: Nothing.

Checked against commit `23fd2cd` of the code repository. The state described is that of 2026-12-02: built and tested on one machine, not deployed.

---

## 1. What the system is for, and who it serves (CON-001)

### 1.1 The idea

A person chooses one place on a map. When an earthquake, a river flood, a cyclone, extreme heat or extreme rain threatens that place, they get one short message on Telegram, in English or Urdu. The message says what is happening, how big it is, how far away, one thing to do, and where the information came from.

Three parties are involved, and this folder keeps their names apart:

- **The feeds**: four public data services that publish hazards (section 2).
- **A subscriber**: a person who receives alerts for a place.
- **The owner**: you. You hold the AWS account and the Telegram bot, and you answer for what the system sends.

### 1.2 Why it matters here

The build plan (`docs/PLAN.md` in the code repository) states the mission as a system that "monitors global and regional natural hazards", "deduplicates evolving events, matches affected geographic zones against subscriber locations" and "delivers plain-language alerts (English + optional Urdu) via Telegram for $0.00/month even after AWS promotional sign-up credits expire". Pakistan is the worked case throughout: the plan's flood example is the Indus, the second language is Urdu, and the saved test data is for Karachi, Sukkur, Nowshera, Jacobabad and the Hindu Kush. The feeds are global, and a subscriber may choose any place.

### 1.3 How this project does it

A subscriber picks a place on the web page or shares a location with the bot, and chooses the lowest severity they want to hear about. The place is rounded to 0.01 degrees, about 1 km, before it is stored (INV-7). Sending `/stop` deletes the record at once, and an alert for that person that was already waiting in the queue is dropped rather than sent (section 6). Two things are not deleted at once: the row kept for each alert delivered, which expires after 14 days, and the log lines, which expire after 7. Both carry an id derived from the chat id, not the chat id itself. Decision D-21 lists them, and [chapter 05](05-the-bot-the-web-page-and-privacy.md) explains them.

What the system is not is written into every alert. `src/hazards/templates/en.py`, function `render_alert`, ends each message with:

```python
    lines.append("Automated alert from public data. It is not an official warning.")
    lines.append("Send /stop to unsubscribe.")
```

And the safety advice is fixed text, one sentence per hazard type, with this comment above it in the same file: "Nothing here tells anyone to evacuate; that call belongs to local authorities." A test checks that the words "evacuate now" appear in no alert (`tests/invariants/test_format.py`).

### 1.4 What goes wrong without it

A system that sounded official, or that wrote its own advice, could tell people to do the wrong thing in an emergency. Keeping to public data, fixed wording and a stated source means a subscriber can always check the alert against the agency it came from. The limits that remain are real and are listed in section 10: one place per chat (GAP-12), times in UTC and not local time (GAP-07).

## 2. The four public feeds (CON-002)

### 2.1 The idea

The system measures nothing itself. It reads four services that anyone may call without an account or a key, and turns what they publish into alerts.

| Feed | What it contributes | Asked how often | Area of one event |
|---|---|---|---|
| USGS | Earthquakes worldwide, from magnitude 4.5 | every 10 minutes | a circle around the epicentre |
| GDACS | Cyclones, floods, volcanoes and large earthquakes, graded Green, Orange or Red | every 15 minutes | a circle around one reported point |
| Open-Meteo weather | Extreme heat and extreme rain in the next 48 hours | every 30 minutes | one map cell |
| Open-Meteo flood (Copernicus GloFAS) | River flow forecast for the next 7 days | every 3 hours | one map cell |

A map cell is a rectangle of about 39 by 20 km. [Chapter 02](02-geohash-and-distance.md) explains cells. [Chapter 03](03-the-feeds.md) explains each feed.

### 2.2 Why it matters here

The first two feeds report events that have happened somewhere: the system asks "who is near this". The last two are forecasts for a place: the system asks "what is coming here", and it asks once per cell that has subscribers, never once per subscriber. That difference is INV-3, and it is what keeps the system inside Open-Meteo's free limit.

### 2.3 How this project does it

One function polls, and its input says which feed. `src/hazards/handlers/poll_feeds.py`:

```python
ALL_FEEDS = ("usgs", "gdacs", "weather", "flood")
```

Each feed has an adapter module in `src/hazards/feeds/` that fetches, and turns every item into the one common shape of section 5. The four schedules are in `infra/stack.py`:

```python
POLL_SCHEDULES = {
    "usgs": Duration.minutes(10),
    "gdacs": Duration.minutes(15),
    "weather": Duration.minutes(30),
    "flood": Duration.hours(3),
}
```

> **Docs and code differ.** The plan reads GDACS from its JSON search API. On 2026-12-02 that API was slow and failing, so the code reads GDACS's RSS file (D-06). The plan asks USGS for "past 1 hour"; the code asks for events *updated* in the last 30 minutes with an origin time up to seven days back, because magnitudes are revised for hours or days (D-15). The plan has GDACS areas as polygons; the feed gives one point, so a radius per type stands in: 300 km for a cyclone, 100 km for a flood or a volcano (D-07).

### 2.4 What goes wrong without it

Each feed sees what the others cannot. USGS has no floods. GDACS grades only larger events. A weather forecast for your town knows nothing of a river filled far upstream (section 3). The run is also built so that feeds fail alone: `tests/invariants/test_dlq.py`, function `test_one_failing_feed_does_not_stop_the_others`, takes one feed down and checks the others still deliver. One known overlap is not handled: a severe earthquake can arrive from both USGS and GDACS and alert twice (GAP-08).

## 3. Why a river-flood feed exists (CON-003)

### 3.1 The idea

There are two kinds of flood. One comes from rain falling where you are. The other comes down a river, from rain or snowmelt hundreds of kilometres upstream, days after the sky above you cleared. A weather forecast for your own place can warn of the first kind and says nothing about the second.

### 3.2 Why it matters here

The plan calls this the "Riverine Flood Blind-Spot Fix (Pakistan Case)": "Checking only local rain misses river floods (like Indus basin floods in Sindh and South Punjab triggered by upstream monsoon melt/rain days earlier)." So a fourth feed was added: Open-Meteo's flood service, which publishes the river flow that the Copernicus GloFAS model forecasts, in cubic metres per second.

### 3.3 How this project does it

The module docstring of `src/hazards/feeds/open_meteo_flood.py` opens with the reason in one sentence:

```python
This feed exists because rain where you live says nothing about a river that
was filled by rain a thousand kilometres upstream days ago.
```

A flow number alone means nothing: 13,000 cubic metres per second is ordinary for the Indus and a catastrophe for a small river. So each cell's forecast is compared with that river's own history. The code works out, once per cell, the flow that is exceeded on average once in 2, in 5 and in 20 years, and alerts when the forecast passes one of them. [Chapter 03](03-the-feeds.md) covers how.

> **Docs and code differ.** The plan compares the forecast with return-period thresholds as if the service supplied them. It does not: it returns flow only. The thresholds are computed in this project from the model's history since 1997 (D-08).

### 3.4 What goes wrong without it

Without this feed a subscriber beside the Indus hears nothing until water arrives. With it, the replay of the 2010 flood from saved data sends an advisory thirteen days before the peak and an emergency seven days before it (D-10).

The honest limit is in the same decision. The 2022 flood, the one the plan names, hardly appears in the model's data: at Sukkur the model's 2022 peak is 13,613 cubic metres per second on 2022-07-07, weeks before the height of the floods (13,396 on 2022-08-28), and both are below the 2-year level of 15,985, so the replay sends nothing. At Nowshera it sends one advisory. Whether to accept that and say so on the site, or add another source, is one of the four decisions waiting for you (D-10, GAP-04).

## 4. Severity tiers, and a higher tier alerts again (CON-004)

### 4.1 The idea

Every event carries one of four tiers: advisory, watch, warning, emergency. They are ordered. A subscriber is told about a given hazard at a given tier once, and never a second time. If the same hazard later reaches a higher tier, they are told again. If it is revised downwards, or reported again unchanged, they hear nothing.

The reason is that disasters are reported before they are understood. An earthquake first published at magnitude 5.4 may be revised to 6.3 an hour later. Repeating every report would bury people in messages. Staying silent after the first would hide the one revision that matters.

One more case follows from "once per person" rather than "once per hazard". A revision can stay in its tier and still make the affected area larger. An earthquake of magnitude 6.5 is a warning with a circle of 39.4 km; revised to 7.5 it is still a warning, but the circle is now 105.9 km. Everyone inside the first circle has been told about this warning and hears nothing more. Everyone between the two circles has never been told, and is told once. A revision inside the same tier is therefore silent for everyone already told, not silent for everyone.

### 4.2 Why it matters here

This is INV-4 in the plan's words: the same hazard and tier "can never notify the same (subscriber_id) twice", and "a higher severity_tier on the same hazard_id MUST notify". The widened circle does not bend that rule: the people newly inside have not been notified for this hazard and tier at all.

### 4.3 How this project does it

`src/hazards/common/models.py`:

```python
class Severity(IntEnum):
    """Severity tiers, ordered. A higher tier on the same hazard re-alerts."""

    ADVISORY = 1
    WATCH = 2
    WARNING = 3
    EMERGENCY = 4
```

What puts an event in a tier is a table of thresholds per hazard in `src/hazards/common/config.py`:

| Hazard | Advisory | Watch | Warning | Emergency |
|---|---|---|---|---|
| Earthquake, magnitude | 4.5 | 5.5 | 6.5 | none |
| Heat, apparent temperature | 44 °C | 47 °C | 50 °C | 53 °C |
| Rain in 24 hours | 50 mm | 100 mm | 150 mm | 250 mm |
| Rain in 3 hours | 25 mm | 50 mm | 75 mm | 100 mm |
| River flood, return period | 2 years | 5 years | none | 20 years |
| GDACS level | Green (flood and cyclone only) | none | Orange | Red |

A hazard has an identity that does not change when its tier does: the source and the source's own id, for example `usgs#us7000j2b9`. The system remembers each (hazard, tier) it has handled, and each (hazard, tier, subscriber) it has sent. A new report is checked against that memory. The five possible answers are named in `claim_event` in `src/hazards/common/dynamo.py`: `new` (first sight of this tier, go ahead), `resume` (seen, but the earlier attempt never finished), `widened` (this tier was already handled, but the revised circle "covers ground the first one did not (a larger radius, a moved centre)", so match again and let the record of what was sent skip everyone already told), `duplicate` (already done, alert nobody; if the title or the figures changed inside the tier, a quake going from 5.6 to 5.9 say, the stored copy is updated so the public map shows the new figure) and `superseded` (a higher tier is already known, "a downgrade never alerts"). The quake from 5.6 to 5.9 is a duplicate and not a widening because both magnitudes give the floor radius of 30 km; the circle has not grown. [Chapter 04](04-the-pipeline-and-the-ledger.md) explains the memory.

A subscriber chooses the lowest tier they want from advisory, watch and warning. Emergency cannot be switched off.

> **Docs and code differ.** The plan gives one trigger for heat (44 °C) and two for rain. The higher tiers in the table are choices made during the build (D-13).

### 4.4 What goes wrong without it

`tests/invariants/test_dedupe.py`, function `test_t_dedupe_2_magnitude_revised_upwards_alerts_again`, plays the whole story: a magnitude 5.4 (advisory) alerts once; revised to 6.3 (watch) it alerts again; the same 6.3 polled again, and later reports of 5.4 and 4.6, alert nobody; a revision to 6.6 (warning) alerts a third time. Without tiers in the identity, one of two things breaks: either the 6.3 is "the same event" and is dropped, or every poll is "a new event" and the subscriber gets a message every ten minutes.

Until commit `4e9201b` a revision inside the same tier never matched again, so the people between a 39.4 km circle and a 105.9 km circle were never told about a warning that covered them (BUG-019 in [chapter 08](08-bugs-and-known-gaps.md)). `test_a_revision_that_widens_the_circle_alerts_the_people_newly_inside` in the same file pins the fix with three subscribers, 20, 70 and 150 km east of the epicentre: at 6.5 only the first is told; at 7.5 the second is told once; polled again, nobody; revised back to 6.8, still a warning with a smaller circle, nobody. [Chapter 04](04-the-pipeline-and-the-ledger.md) shows how the event is put back into matching.

## 5. One shape for every hazard (CON-005)

### 5.1 The idea

The four feeds speak four formats. Rather than teach every later step all four, each feed's adapter translates its items into one common record, and nothing after the adapter knows or cares where an event came from. Adding a fifth feed then means writing one adapter and nothing else.

### 5.2 Why it matters here

The matcher, the memory of what was sent, the message templates and the public map all read this one record. The module docstring of `src/hazards/common/models.py`: "From there on, nothing in the pipeline knows which feed an event came from."

### 5.3 How this project does it

The record is `NormalizedHazardEvent` in `src/hazards/common/models.py`. Its main fields: `source` and `external_id` (the identity), `hazard_type`, `severity`, `title`, a point (`lat`, `lon`), `metrics` (the figures, such as magnitude and depth), `source_url` and `issued_at`. Its docstring says how the affected area is described:

```python
    The affected area is exactly one of three things:

    * ``cells``: a fixed list of precision-4 cells (weather and river hazards,
      which are computed per cell in the first place),
    * ``polygon``: a GeoJSON Polygon or MultiPolygon,
    * otherwise the circle of ``radius_km`` around (``lat``, ``lon``).
```

The record checks itself when it is built. It refuses an id containing characters that would break a database key, a link that is not `https`, a time without a time zone, and an event with no area at all. It is also frozen: once built it cannot be changed.

### 5.4 What goes wrong without it

Without a common record, a quirk of one feed (USGS sends a null magnitude now and then) would have to be handled in the matcher, the templates and the map. With it, a malformed item is rejected inside its adapter, counted, and skipped, and the rest of that feed's items go on. That is part of INV-5.

## 6. The journey of one earthquake, file by file (CON-006)

### 6.1 The idea

Three steps: **poll** (read a feed, make events), **match** (decide whether an event is news, and who it affects), **notify** (send each person one message). Between the steps sit two queues. A queue is a waiting line of messages: one step puts work in, the next takes it out, and if the next step fails the work is still in the line.

```text
schedule -> poller -> [raw events queue] -> matcher -> [notification queue] -> notifier -> Telegram
                                               |                                  |
                                          events table                     deliveries table
                                          subscribers table
```

### 6.2 Why it matters here

Every other chapter is a close look at one box in that line. This section walks one real event through all of them, so the later chapters have somewhere to hang.

The event is the magnitude 6.0 earthquake of 5 January 2023 in the Hindu Kush, USGS id `us7000j2b9`. Its record is saved in `tests/fixtures/usgs/hindu_kush_m5.8_2015_2026.json` with, among other fields: `"mag": 6`, `"place": "44 km S of Jurm, Afghanistan"`, `"time": 1672928753019` (milliseconds, which is 14:25:53 UTC) and coordinates `[70.7455, 36.4738, 203]`: longitude, latitude, and a depth of 203 km.

### 6.3 How this project does it

**Step 1. The schedule fires.** Every 10 minutes a schedule (`infra/stack.py`) starts the poller with the input `{"feeds": ["usgs"]}`.

**Step 2. The poller reads USGS.** `src/hazards/handlers/poll_feeds.py` calls `usgs.fetch`. In `src/hazards/feeds/usgs.py`, function `normalize_feature` turns the record into an event. Two lines decide the most:

```python
    severity = config.tier_for(magnitude, config.QUAKE_TIERS)
```

Magnitude 6.0 is at least 5.5 and below 6.5: tier **watch**.

```python
        radius_km=config.quake_radius_km(magnitude),
```

The radius is the plan's formula, `max(30, 10^(0.43 M - 1.2))` km, with a ceiling of 1,000 km, the largest radius an event record may carry. For M = 6.0 the power is `10^1.38`, about 24, so the floor of 30 wins: **30 km**. The record's other names (`usauto7000j2b9`, `pt23005000`) are kept as aliases, because USGS renames events and a rename must not look like a new earthquake.

**Step 3. Onto the first queue.** The poller writes the event as JSON to the raw events queue (`enqueue` in `poll_feeds.py`) and wakes the matcher.

**Step 4. The matcher decides.** `src/hazards/handlers/match_and_dedupe.py`, function `process_event`, in order:

1. Has this hazard at this tier been handled before? `claim_event` answers `new`. (A later revision at the same tier answers `duplicate`, or `widened` if its circle reaches further, in which case the steps below run again and only the people newly inside are sent anything.)
2. Is it old news? An earthquake alerts only within 6 hours of happening (`ALERT_MAX_AGE_HOURS` in `config.py`). That holds for revisions too: a magnitude raised into a higher tier more than six hours after the quake is stored and shown on the map, and alerts nobody (D-15).
3. Which map cells does the circle touch? Thirteen, around the epicentre's own cell `tw6r` ([chapter 02](02-geohash-and-distance.md), section 6).
4. Which of those cells have subscribers? Only those are read from the database.
5. For each subscriber there: do they want this tier, and are they inside the circle? The test is precise, by distance.
6. For each one who passes, a job goes onto the notification queue, carrying the event, the chat to write to, the language and the distance.

**Step 5. The notifier sends, once.** `src/hazards/handlers/send_telegram.py`, function `process_job`. The module docstring gives the order, and the order is the point:

```python
1. **Claim** the (hazard, tier, subscriber) in the delivery ledger with a
   conditional write. Only one run can win a claim.
2. **Check** that the job is still worth sending: not older than its
   deadline, and the chat still subscribed. If not, the outcome is recorded
   (`expired`, `unsubscribed`) and nothing is sent.
3. **Send.**
4. **Record** the outcome on the claim.
```

Claiming before sending is what stops a retried job from sending twice.

Step 2 holds two checks. A job carries a deadline, three hours after the matcher queued it (`JOB_MAX_QUEUE_HOURS` in `match_and_dedupe.py`); a job past it is recorded as `expired` and not sent, because an alert hours late is worse than none. Then, just before every send, the notifier asks whether the subscriber is still subscribed:

```python
    if not deps.repo.is_subscribed(job.chat_id):
        # They sent /stop after this job was queued. /stop means stop.
        deps.repo.finish_delivery(**ledger, status="unsubscribed", now=now)
        log("alert_dropped_unsubscribed", hazard_id=job.event.hazard_id)
        return "done"
```

`is_subscribed` in `src/hazards/common/dynamo.py` makes one consistent read (a read certain to see the latest write) of the small item that points from the chat to its subscriber record. `/stop` deletes that item, so a job queued before `/stop` and taken from the queue after it is recorded as `unsubscribed` and dropped. Until commit `abb55c5` there was no such check, and such a job was still sent (BUG-016 in [chapter 08](08-bugs-and-known-gaps.md)).

**Step 6. The text.** The message is built from a fixed template and the event's own figures. For a subscriber 17.4 km from the epicentre the English text is pinned, character for character, by `test_the_english_alert_reads_as_designed` in `tests/invariants/test_format.py`:

```text
🟠 <b>WATCH · Earthquake</b>
M 6.0 - 44 km S of Jurm, Afghanistan

Magnitude: 6.0
Depth: 203.0 km
Distance from your location: 17 km
Time: 2023-01-05 14:25 UTC

<b>What to do:</b> If shaking starts: drop, take cover under sturdy furniture and hold on. Expect aftershocks. Stay out of damaged buildings.

Source (USGS): https://earthquake.usgs.gov/earthquakes/eventpage/us7000j2b9
Automated alert from public data. It is not an official warning.
Send /stop to unsubscribe.
```

`<b>` marks bold text in Telegram. Every number in it comes from the event: 6.0, 203.0, 17, the time. None was written by the template.

> **Docs and code differ.** The plan has both queues start their consumer automatically. In the code only the notification queue does. The raw queue is emptied by the matcher when the poller wakes it, because two automatically polled queues would use more than the free allowance of queue requests (D-01).

### 6.4 What goes wrong without it

This journey has been run, as the Gate B replay (`tests/integration/test_gate_b_drill.py`, function `test_gate_b_hindu_kush_m6_matches_everyone_inside_the_radius`). It places 36 test subscribers at 5, 20 and 29 km from the epicentre in twelve directions, and more at 33 and 120 km. All 36 get exactly one alert. Nobody outside gets one. Polling three more times sends nothing more. Then the record is revised to magnitude 6.6: everyone gets a second alert, now a warning, and the ring at 33 km gets its first, because the radius has grown to 43.5 km.

Two honest notes. First, the replay ran on one machine against stand-ins: an in-memory imitation of AWS (the `moto` library) and a fake Telegram. The clock was set to 20 minutes after the earthquake, since the real one is years past the 6-hour limit. Nothing ran on AWS and no message reached a phone. Second, the replay found something the plan did not expect: at 30 km this alert reaches no town. The nearest, Jurm, is 44 km away, and the test pins that it gets nothing. Whether the radius should be larger is a decision for you (D-11, GAP-05).

## 7. The seven invariants and the tests that hold them (CON-007)

### 7.1 The idea

An invariant is a promise that must hold whatever else changes. The plan lists seven. A promise in a document is easily broken by the next edit, so each has a named test that fails the build when the promise is broken.

### 7.2 Why it matters here

The seven are the system's design in miniature: two about cost, one about the free limit of a feed, and four about being safe to rely on.

### 7.3 How this project does it

| | Promise | Test id | Where, and what it does |
|---|---|---|---|
| INV-1 | Nothing that runs, and bills, all the time: no VPC, NAT gateway, EC2, RDS, load balancer, Kinesis | T-COST-1 | `tests/invariants/test_cost.py`, `test_t_cost_1_no_always_on_compute_or_networking`: reads the generated infrastructure template and fails on any forbidden resource type, or any type not on an allow-list |
| INV-2 | Inside the permanent free allowances | T-COST-2 | same file, `test_t_cost_2_everything_inside_the_permanent_free_tier`: database capacity, function memory, log retention, budgets, alarms |
| INV-3 | Open-Meteo is asked per cell, at most 8,000 weighted calls a day | T-POLL-1 | `tests/invariants/test_poll_batching.py`, `test_one_city_costs_one_weather_and_one_flood_request`: 1,000 subscribers in one cell cost the same one request as 1 subscriber; `test_circuit_breaker_refuses_before_sending` covers the cap |
| INV-4 | One alert per hazard and tier per person; a higher tier alerts again | T-DEDUPE-1, T-DEDUPE-2 | `tests/invariants/test_dedupe.py`, `test_t_dedupe_1_same_event_polled_again_and_again` and `test_t_dedupe_2_magnitude_revised_upwards_alerts_again`; since `4e9201b` also `test_a_revision_that_widens_the_circle_alerts_the_people_newly_inside` (a widened circle reaches the people newly inside, once) |
| INV-5 | One bad message or blocked chat costs only itself | T-DLQ-1 | `tests/invariants/test_dlq.py`, `test_t_dlq_1_one_poisoned_message_lands_in_the_dlq_nine_siblings_succeed`: ten messages, one malformed; nine are processed and the bad one is set aside |
| INV-6 | Alerts come from fixed templates; no language model writes them | T-FMT-1 | `tests/invariants/test_format.py`, `test_t_fmt_1_every_figure_matches_the_event`: every figure of the event is in the text, and every number in the text is accounted for by the event |
| INV-7 | Places rounded to about 1 km; `/stop` deletes at once | T-PRIV-1, T-UNSUB-1 | `tests/invariants/test_privacy.py`, `test_t_priv_1_only_rounded_coordinates_are_ever_stored`, `test_t_unsub_1_stop_deletes_the_record_immediately`, and `test_t_unsub_1_an_alert_already_queued_is_not_sent_after_stop`: two subscribers have a job waiting, one sends `/stop`, and only the other is sent the alert |

All nine named tests are green at this commit, among 189 tests in all (`docs/PROGRESS.md`). They are run by `make check`, which is the only gate: there is no CI server, by the plan's own rule.

Three of the promises have a stated edge:

> **Docs and code differ.** INV-4 says "never twice". One case cannot be decided by any record-keeping: the request to Telegram left, and no answer came back. The code retries, because "a repeated alert is a smaller harm than a missing one" (D-09). INV-3's test in the plan expects "exactly 1 weather + 1 flood request". That holds from a cell's second cycle on. Its first cycle makes three flood requests, two of them the one-time study of the cell's river, and `T-POLL-1` asserts both (D-08). INV-7 says `/stop` "deletes the subscriber record immediately". The record, the pointer from the chat and the cell's count are deleted at once, and a queued alert is dropped, but the ledger rows of alerts already delivered expire after 14 days and the log lines after 7, under an id derived from the chat id that is not anonymous (D-21).

### 7.4 What goes wrong without it

Each test names its failure. Without T-COST-1, one added resource (a NAT gateway is the classic) turns $0.00 into a monthly bill that nobody chose. Without T-FMT-1, a template edit could print a number that is in no feed. Without T-UNSUB-1, `/stop` could leave a person's place in the database after they were told it was gone, or an alert already in the queue could still reach them after it.

"Green" has a boundary. These tests prove the code against imitations of AWS and Telegram. They do not prove the deployed system, which does not exist yet.

## 8. The three gates and where they stand (CON-008)

### 8.1 The idea

A gate is a checkpoint with a pass condition, placed before a step that is costly to undo. The plan has three, in order of rising cost: before the first deploy, before trusting the matching, and before calling the system live.

### 8.2 Why it matters here

The gates are the honest progress bar. Tasks can all be "done" while a gate is still closed.

### 8.3 How this project does it

From `docs/PROGRESS.md`:

| Gate | What it asks | State on 2026-12-02 |
|---|---|---|
| A: cost and infrastructure audit | The generated template has nothing forbidden and stays inside the free allowances | **Passed locally.** The audit passes on the real generated template: 62 resources, 16 read and 16 write units, 7-day logs, no forbidden types. It has not been checked by AWS, because nothing was deployed |
| B: disaster replay | Real past disasters replayed against test subscribers: everyone matched, no duplicates, the upgrade fires | **Passed with two findings.** The 2010 Indus flood, the Hindu Kush earthquake and the Jacobabad heat of May 2022 behave as designed. The findings: the 2022 flood barely registers in the flood model (D-10), and the plan's radius reaches no town for the magnitude 6.0 (D-11) |
| C: live burn-in and cost proof | Seven unattended days on AWS with real feeds, no unexplained failures, `/stop` tested live, the bill at $0.00 | **Not started.** It needs the deployed system, and deploying is the owner's step |

`make drill` runs gates A and B on their own.

### 8.4 What goes wrong without it

Gate B is the proof that gates find things. It was the replay, not a code review, that showed a flood alerting twice across a week boundary (BUG-003 in [chapter 08](08-bugs-and-known-gaps.md)), and that turned "the 2022 flood" from a selling point into an open question. Skipping Gate C would mean learning about a wrong permission, or a real cost, from subscribers or from an invoice.

## 9. Zero dollars a month and the always-free allowance (CON-009)

### 9.1 The idea

AWS gives things away in three different ways, and only one of them lasts:

1. **Sign-up credits.** Money to spend when the account is new. When it is spent or expires, the bill starts.
2. **Twelve-month offers.** Some services are free for the first year only.
3. **Always-free allowances.** A monthly quantity of a service that costs nothing, for every customer, with no end date. For example, the first million requests to a function service each month.

"$0.00 a month" in this project means: use only services with an always-free allowance, and stay inside each allowance. It does not mean "free while the credits last". A second requirement follows: nothing may run all the time, because an idle server bills by the hour whether or not it does anything. Everything here runs only when triggered, and is paid (or not) per use.

### 9.2 Why it matters here

A public alert service that costs its owner money every month has an end date. The plan's wording is "even after AWS promotional sign-up credits expire".

### 9.3 How this project does it

`docs/COST_PROOF.md` sets the projected use against each allowance, for 1,000 subscribers in 40 cells in a 31-day month. Four lines give the flavour:

| Service | Projected use | Free for ever | Headroom |
|---|---|---|---|
| Function runs (Lambda requests) | about 20,000 | 1,000,000 | 50 times |
| Queue requests (SQS) | about 700,000 | 1,000,000 | 1.4 times |
| Database capacity (DynamoDB) | 16 read and 16 write units | 25 and 25 | 9 units |
| Schedule runs (EventBridge Scheduler) | 9,176 | 14,000,000 | 1,500 times |

The queue line is the tight one, and it shaped the design (D-01, section 6). The promise is enforced before anything is deployed: the audit in `infra/template_assertions.py` reads the generated template and refuses it if a resource or a quantity would leave the free allowances. That is what T-COST-1 and T-COST-2 run.

Three honest qualifications, all from `docs/COST_PROOF.md`:

- **It is a calculation, not a bill.** Nothing is deployed.
- **The allowances were not read first-hand.** The AWS pricing pages could not be reached from the build environment, and the figures came from search-result excerpts. The file has a table for you to tick off against the real pages (GAP-03).
- **One service has no permanent allowance.** File storage (S3) for the web page costs a fraction of a cent a month. "It may round to $0.00 on the bill; that is to be seen at Gate C, not promised here."

[Chapter 06](06-aws-and-the-zero-dollar-design.md) goes through every service.

### 9.4 What goes wrong without it

The plan itself warns that a common choice for holding a secret (AWS Secrets Manager) "costs $0.40/secret/month", and that an API gateway is free only for a limited time. Each is a small, reasonable-looking default. A system built from such defaults works for the first months and then costs money for ever, and by then it has subscribers.

## 10. What exists today and what does not (CON-010)

### 10.1 The idea

Software can be finished in four different senses: written, tested, deployed, and proven in use. They are easy to blur, and a project's real state is which of the four each part has reached.

### 10.2 Why it matters here

You own this system. What you can rely on today, and what you cannot yet, differs from what a quick reading of "all tests pass" suggests.

### 10.3 How this project does it

`docs/PROGRESS.md` puts it in one line: "everything that can be built and proved without an AWS account or a bot token is done and `make check` is green. Nothing has been deployed. The steps that remain are the owner's."

| | State |
|---|---|
| Written and tested locally | The four feed adapters, the matcher, the notifier, the bot, the web page, the infrastructure definition, 189 tests, the operator commands |
| Generated and audited, not deployed | The infrastructure template (Gate A) |
| Replayed on saved real data | Two floods, one earthquake, one heatwave (Gate B) |
| Never run | Anything on AWS. Any message to Telegram. The 7-day burn-in. A real bill |

`docs/runbook.md` says what to expect from that last row: "Expect the first deploy to find things the tests could not", and names the likeliest: permissions, the packaged code on the real processor type, the signed route from the web page, and Telegram's real answers.

Four decisions need your answer before a public launch (`docs/DECISIONS.md`):

| ID | The question |
|---|---|
| D-10 | The flood model barely sees the 2022 flood. Accept and say so, or add a source that reports floods as seen on the ground? |
| D-11 | The plan's earthquake radius is 30 km at magnitude 6, which reached no town in the replay. Make it larger, and grow it with depth? |
| D-12 | The Urdu wording was written during the build and has not been read by a native speaker |
| D-20 | Open-Meteo counts calls per network address, and AWS functions share addresses with other customers. Watch the failures during the burn-in, and confirm that this use counts as non-commercial |

`docs/DECISIONS.md` has twenty-one entries in all. The other seventeen (D-01 to D-09, D-13 to D-19 and D-21) are choices made on your behalf that you can approve or reverse. None is approved yet. The newest, D-21, says exactly what `/stop` deletes at once and what only expires (section 1).

`docs/PROGRESS.md` also lists eighteen known gaps, GAP-01 to GAP-18, retold in [chapter 08](08-bugs-and-known-gaps.md). Three of them are worth knowing from the start. GAP-15: the daily budget of 8,000 Open-Meteo calls has a ceiling nobody chose; each river cell costs 56 calls a day and each other cell 48, so the budget starts refusing the day's last polls at about 140 cells. GAP-16: when Telegram rate-limits, DynamoDB throttles a claim, or the notifier runs out of time, three such rounds put jobs that were never tried into the dead-letter queue, and a redrive helps only within the three hours a job stays valid. GAP-17: the matcher reads subscribers with eventual consistency, so someone who subscribed a moment before an event is matched can miss that one event; this is accepted. The newest, GAP-18, concerns areas drawn as polygons, which no feed sends yet ([chapter 02](02-geohash-and-distance.md), section 6).

The code was built in ten commits: `eb8fe0f`, `8b6122c`, `62a99ec`, `9632248`, `5a4bb11`, `1f9b81d`, `047aa1a`, `abb55c5`, `4e9201b` and `23fd2cd`. The last four fix what writing this folder and further reads of the code found; `4e9201b` is the one that lets a widened circle reach the people newly inside it (section 4), and `23fd2cd` adds the tests and the notes it still lacked, among them a cyclone that moves.

### 10.4 What goes wrong without it

Treating "tested" as "live" leads to announcing a service whose first real message has never been sent. The order that avoids it is in the runbook: create the account and the bot, deploy, send yourself a labelled test alert, run seven days, read the bill, and only then invite anyone.

## 11. How the repository is laid out (CON-011)

### 11.1 The idea

The folders follow the three kinds of thing in the system: the code that runs for each alert, the definition of the cloud resources that code runs on, and the tests and documents that say whether it is right.

### 11.2 Why it matters here

When something goes wrong you need to know which folder to open. A wrong alert text is a template. A missed subscriber is geometry or matching. A surprise on the bill is infrastructure.

### 11.3 How this project does it

```text
infra/            the cloud resources as code, the alarms, the budgets, and the template audit
src/hazards/
  common/         the event record, geohash, distance, the database layer, HTTP, Telegram, settings
  feeds/          one adapter per feed: usgs, gdacs, open_meteo_weather, open_meteo_flood
  handlers/       the entry points: poll_feeds, match_and_dedupe, send_telegram,
                  subscription_api (the bot and the web API), dlq_redrive
  templates/      the alert and bot texts: en, ur, and the shared number formatting
web/              the static page, with no build step, and a bundled copy of the map library
scripts/          packaging, operator commands, a local server for the page, a secret scan
tests/            unit, integration (the Gate B replay), invariants, fixtures (saved real feed answers)
docs/             PLAN, PROGRESS, DECISIONS, API_NOTES, COST_PROOF, runbook, adr
```

Every task is a `make` target, and `make help` lists them. `make check` runs formatting, lint, type checks, the secret scan, all tests and the template audit. `make deploy` is the owner's.

Where each part is taught:

| If you want to understand | Read |
|---|---|
| Cells, distance, who is "near" | [chapter 02](02-geohash-and-distance.md) |
| What each feed returns and how it becomes an event | [chapter 03](03-the-feeds.md) |
| Queues, the database, never sending twice | [chapter 04](04-the-pipeline-and-the-ledger.md) |
| The bot, the web page, what is stored about a person | [chapter 05](05-the-bot-the-web-page-and-privacy.md) |
| Each AWS service and its free allowance | [chapter 06](06-aws-and-the-zero-dollar-design.md) |
| The tools and the working rules | [chapter 07](07-tech-stack-and-working-rules.md) |
| What went wrong during the build, and what is still open | [chapter 08](08-bugs-and-known-gaps.md) |

### 11.4 What goes wrong without it

The split between `feeds/`, `handlers/` and `common/` is what lets one part be tested without the others. Each handler is a thin function that AWS calls, around a plain function that takes its outside world (database, queues, HTTP, clock) as an argument (`src/hazards/handlers/deps.py`). The tests hand it imitations. Without that seam, nothing in section 6 could have been replayed without an AWS account, and the project's state today would be "written", not "tested".

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-001 | The purpose: alerts for a chosen place, from public data, not official warnings | [Section 1](#1-what-the-system-is-for-and-who-it-serves-con-001) |
| CON-002 | The four public feeds and what each contributes | [Section 2](#2-the-four-public-feeds-con-002) |
| CON-003 | River floods against local rain | [Section 3](#3-why-a-river-flood-feed-exists-con-003) |
| CON-004 | Severity tiers and alerting again on a higher tier | [Section 4](#4-severity-tiers-and-a-higher-tier-alerts-again-con-004) |
| CON-005 | One normalised event record for every feed | [Section 5](#5-one-shape-for-every-hazard-con-005) |
| CON-006 | Poll, match, notify: the journey of one event | [Section 6](#6-the-journey-of-one-earthquake-file-by-file-con-006) |
| CON-007 | Invariants, each held by a named test | [Section 7](#7-the-seven-invariants-and-the-tests-that-hold-them-con-007) |
| CON-008 | Gates A, B and C | [Section 8](#8-the-three-gates-and-where-they-stand-con-008) |
| CON-009 | Always-free allowances, and nothing always on | [Section 9](#9-zero-dollars-a-month-and-the-always-free-allowance-con-009) |
| CON-010 | Written, tested, deployed, proven: the real state | [Section 10](#10-what-exists-today-and-what-does-not-con-010) |
| CON-011 | The repository layout | [Section 11](#11-how-the-repository-is-laid-out-con-011) |

## Check your understanding

1. A subscriber in Sukkur sees a clear sky and a forecast of no rain all week. Which feed could still alert them, and why can the weather feed not?
2. USGS publishes an earthquake at magnitude 5.4, then revises it to 5.3, then to 5.6. How many alerts does a subscriber inside the radius get, and at which tiers?
3. The matcher covers an event's area with map cells and then tests each subscriber by distance. Why two stages and not only the second?
4. The notifier records a claim in the database before it sends, not after. What would go wrong the other way round?
5. Gate A has "passed locally". What exactly has been shown, and what has not?
6. Someone says the system is free because AWS gave the account credits. Why is that not what "$0.00 a month" means here?
7. All 189 tests pass. Name two things about the system that this does not establish.

<details>
<summary>Answers</summary>

1. The river-flood feed (Open-Meteo's GloFAS flow forecast). A river can be filled by rain far upstream days earlier, and a forecast for Sukkur's own sky carries no information about that (CON-003, the docstring of `src/hazards/feeds/open_meteo_flood.py`).
2. Two. 5.4 is an advisory and alerts. 5.3 is the same tier, and its circle is the same 30 km floor, so it is a duplicate and silent, though the stored copy and the map now show 5.3. (Had a same-tier revision made the circle larger, a subscriber already inside would still hear nothing; only someone newly inside would be told.) 5.6 reaches the watch tier, which is higher, so it alerts again (CON-004, `QUAKE_TIERS` in `src/hazards/common/config.py` and `claim_event` in `src/hazards/common/dynamo.py`).
3. Testing every subscriber against every event means reading the whole subscriber list each time. The cells let the matcher read only the subscribers filed under the few cells the event touches. The precise test is still needed, because a cell is a rectangle and the area is a circle (CON-006, `process_event` in `src/hazards/handlers/match_and_dedupe.py`; chapter 02 has the detail).
4. If the job were retried or picked up by a second run after the message went out but before the record was written, the second run would find no record and send again. Claiming first means only one run can win, so a retry finds the claim taken (CON-006, the docstring of `src/hazards/handlers/send_telegram.py`; the one undecidable case is D-09).
5. That the template generated from `infra/` contains no forbidden resource type and stays within the audited quantities (62 resources, 16 and 16 capacity units, 7-day logs). Not that AWS accepts it, that the permissions are right, or what it costs: nothing has been deployed (CON-008, `docs/PROGRESS.md`).
6. Credits run out. The design uses only allowances that have no end date and stays inside each one, and has nothing that runs, and bills, while idle (CON-009, INV-1 and INV-2, `docs/COST_PROOF.md`). The allowance figures themselves still need checking against AWS's pages (GAP-03).
7. Any two of: that it deploys and runs on AWS; that a message really arrives on Telegram; that the bill is $0.00; that the Urdu wording is right (D-12); that the flood model or the earthquake radius alerts the people who should be alerted (D-10, D-11). The tests run against imitations of AWS and Telegram and against saved data (CON-010).

</details>
