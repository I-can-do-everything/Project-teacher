# 08. Bugs and known gaps

What you will learn:

- The nineteen defects recorded during the build and the reviews after it, each told as a story: what went wrong, how it was found, why it mattered, the fix and the proof
- Which of them reached the repository and which were caught before the faulty version was ever committed, and what counts as evidence in each case
- How a property test, a replay of real history and a review of "what do the tests not exercise" each found a bug that ordinary tests missed
- Why several of the nineteen are about the checks themselves (a test, an audit, a lint command) and not about the product, and how reading the code for these chapters, three times over, found seven more
- The two Gate B findings that are not bugs, and the six places where calling the real feeds overturned the build plan
- The eighteen known gaps, exactly as the code repository lists them, with what closes each one
- The four decisions that wait for you before a public launch
- The lessons to carry to other projects

Before this, read: [chapter 01](01-the-big-picture.md) (what the system is). The stories lean on [chapter 02](02-geohash-and-distance.md), [chapter 03](03-the-feeds.md), [chapter 04](04-the-pipeline-and-the-ledger.md), [chapter 05](05-the-bot-the-web-page-and-privacy.md), [chapter 06](06-aws-and-the-zero-dollar-design.md) and [chapter 07](07-tech-stack-and-working-rules.md).

Checked against commit `23fd2cd` of the code repository.

---

## 1. How bugs are recorded here

The code repository keeps no bug register, so this chapter is the register. Bugs are numbered `BUG-001` to `BUG-019`. Known gaps keep the numbers they have in the code repository's `docs/PROGRESS.md`, `GAP-01` to `GAP-18`. Decisions keep their numbers from `docs/DECISIONS.md`, `D-01` to `D-21`.

The whole system was built in one session on 2026-12-02, and one fix and its loose ends followed the next day. The repository has ten commits (times in UTC, all on 2026-12-02 except the last two):

| Commit | Time | What it added |
|---|---|---|
| `eb8fe0f` | 13:39 | Scaffold, geo-math, feed adapters and pipeline handlers |
| `8b6122c` | 13:51 | The invariant tests and the Gate B replay |
| `62a99ec` | 14:01 | The CDK stack, the Gate A template audit and the operator tooling |
| `9632248` | 14:10 | The web page |
| `5a4bb11` | 14:17 | The documents: decisions, API notes, cost proof, runbook, progress |
| `1f9b81d` | 18:05 | One fix found in review (BUG-011) |
| `047aa1a` | 18:22 | Fixes for what writing these chapters found (BUG-013, BUG-014 and the first list in section 2.9) |
| `abb55c5` | 18:35 | Fixes for what a second read of the code found (BUG-015 to BUG-018 and the second list in section 2.9) |
| `4e9201b` | 12:39 on 2026-12-03 | The fix for a revision that widens an earthquake's circle (BUG-019) and the smaller things in section 2.10 |
| `23fd2cd` | 18:15 on 2026-12-03 | The loose ends of that fix, at the end of section 2.10 |

A bug found while a module was being written was fixed before that module was committed. So for seven of the nineteen stories there is no "before" in git: the fix is inside the commit that introduced the code. For those, the evidence is what was seen while building (an error message, a failing example, a screenshot) and the fixed code you can read today. Each such story says so, and where it quotes an old line it labels the line as reconstructed. The other twelve reached the repository, and their "before" can be read with `git show`. Where a story could be checked again for this chapter, it was: by re-running a calculation, or by running the tests against a throwaway copy of the code with the old line put back. The story says which. Nothing in the code repository was changed to do this.

Keep one more thing in mind through the whole chapter. Nothing has been deployed to AWS and no message has been sent to Telegram (GAP-02). Every sentence below about what Lambda, SQS, CloudFormation or Telegram "would have done" is reasoned from how those services are documented to behave. None of it was observed.

## 2. The bugs

The stories are grouped by the commit that carries the fix, in the order of the commits. That is why the numbers are not in order inside the groups.

### 2.1 Fixed before the first commit (the fix is in eb8fe0f)

#### BUG-001. Two ways of finding a cell disagreed at a cell boundary

**What went wrong.** [Chapter 02](02-geohash-and-distance.md) explains the grid: a precision-4 geohash cuts the world into 1024 columns and 1024 rows. `src/hazards/common/geohash.py` needs the column of a longitude in two places. The encoder, `encode`, finds it by halving the range ten times and comparing. The cover functions, which list every cell a circle or polygon touches, first found it by arithmetic instead.

Reconstructed from the build session, not from a commit:

```python
col = math.floor((lon + 180.0) / GH4_LON_SPAN)
```

On paper the two are the same rule. In floating point they are not. Take a longitude a hair west of the Greenwich meridian, `-3.36e-129`. The encoder's first comparison is `lon >= 0.0`, which is false, so the point goes in the western half: column 511. The arithmetic adds 180 first, and `-3.36e-129 + 180.0` is exactly `180.0`, because the tiny number is far below what a float near 180 can resolve. `180.0 / 0.3515625` is exactly 512, so the arithmetic says column 512. The cover started one column too far east and left out the cell the encoder puts the point in.

**How it was found.** By the property test `test_polygon_cover_has_no_false_negatives` in `tests/unit/test_geo.py`. A property test states a rule ("any point inside the polygon lies in a covered cell") and lets the `hypothesis` library invent inputs, 200 per test here. When an input breaks the rule, the library shrinks it to the simplest one that still does. This is what it reported while the module was being written:

```text
lat=0.0, lon=0.0, second=(-3.3644315676664387e-129, 1.0), third=(1.0, 0.0), u=1.0, v=0.0
AssertionError: assert 'ebpv' in frozenset({'s000', 's001', ...})
```

The triangle has corners at (0, 0), at latitude 1.0 on longitude `-3.36e-129`, and at longitude 1.0 on the equator. With `u=1.0, v=0.0` the tested point is the second corner. `encode(1.0, -3.36e-129)` is `ebpv`, a cell west of the meridian. Every cell in the cover began with `s`, east of it. Checked again for this chapter: with the floor formula put back in a throwaway copy, the candidate columns for this triangle run from 512 to 514, the cover has 12 cells, and `ebpv` is not among them. With the code as committed, the cover has 22 cells and `ebpv` is one of them.

**Why it mattered.** The module's own docstring names the one property everything must keep: "no false negatives". A subscriber is stored under the cell the encoder gives. The matcher only reads cells that are in an event's cover. A cell missing from the cover means the people stored under it are never looked at, so a person inside the danger area gets no alert and nothing reports an error. The failing input looks artificial, but the same disagreement exists at every cell boundary, for any coordinate close enough to one.

**The fix.** The cover functions now find a column or row with the same ten halvings the encoder uses.

`src/hazards/common/geohash.py`, function `_bisect_index`:

```python
def _bisect_index(value: float, low: float, high: float) -> int:
    """Index of the cell holding a value, found by the same ten halvings that
    ``encode`` uses. Computing it as floor((value - low) / span) instead looks
    equivalent but is not: for a value a hair below a cell boundary the
    addition rounds up and names the neighbouring cell, and a cover built on
    that would miss the cell the encoder puts the point in."""
    index = 0
    for _ in range(10):
        mid = (low + high) / 2.0
        if value >= mid:
            index = (index << 1) | 1
            low = mid
        else:
            index <<= 1
            high = mid
    return index
```

As a second safeguard, every candidate range is widened by one row and one column on each side before the exact test runs (for example `col_lo = max(0, _col_of_lon(min(lons) - margin_deg) - 1)` in `cells_covering_geometry`; the `margin_deg` in that line came later, with BUG-013). A spare candidate costs one extra box test. It cannot add a wrong cell to the cover, because each candidate still has to pass the exact test (`_ring_touches_box` for polygons, `min_distance_to_box_km` for circles).

**How the fix was proved.** `test_polygon_cover_has_no_false_negatives` and `test_circle_cover_has_no_false_negatives` pass, each on 200 generated inputs per run, and both compare the cover with `geohash.encode`, the function subscribers are stored by. The faulty version never reached the repository: `eb8fe0f` already holds `_bisect_index`.

**Lesson.** When two pieces of code must agree on a rule, make them share one implementation. Two formulas that are equal in mathematics can differ in floating point exactly at the edges, and the edges are where a property test looks and a hand-written example does not.

#### BUG-002. The weather adapter counted a request that was never sent

**What went wrong.** [Chapter 03](03-the-feeds.md) explains the call budget: before any request to Open-Meteo, `get_locations` in `src/hazards/feeds/open_meteo.py` reserves the request's weight, and if the day's 8,000 calls would be passed it raises `BudgetExceededError` without sending anything. The weather adapter's `fetch` keeps a count, `result.http_requests`, of the requests it made. Its first version added one in a `finally:` clause, which runs whether the `try` block succeeded, failed, or was refused. So a request the budget had refused before sending was counted as sent.

**How it was found.** By reading the function again after writing it. No test failed.

**Why it mattered.** The count is not decoration. It goes into the `feed_polled` log line, and it is the number T-POLL-1 reads to prove that 1,000 subscribers in one city cause one weather request (`assert summary["weather"]["http_requests"] == 1` in `tests/invariants/test_poll_batching.py`). Reasoning from the structure of `fetch`: when every chunk of cells is refused, the function raises and the count is thrown away, so the wrong number would have appeared in one situation only, a poll of more than 50 cells (two or more requests) where the budget runs out part of the way through. That is the day the breaker is doing its job, and the day you would read this log line to see how many requests really left. A counter that is wrong only on the bad day is worse than no counter.

**The fix.** The refusal is caught on its own, before the general case, and is not counted.

`src/hazards/feeds/open_meteo_weather.py`, function `fetch`, the clauses after the `try` around `get_locations`:

```python
        except BudgetExceededError as exc:
            errors.append(exc)  # refused before sending: no request was made
            continue
        except FeedError as exc:
            result.http_requests += 1
            errors.append(exc)
            continue
        result.http_requests += 1
```

The order of the two `except` clauses matters. `BudgetExceededError` is a subclass of `FeedError`, so if the general clause came first it would catch the refusal too. The flood adapter's `fetch` in `src/hazards/feeds/open_meteo_flood.py` has the same shape.

**How the fix was proved.** Two tests pin the half that matters most, that a refusal sends nothing: `test_budget_refusal_sends_nothing` in `tests/unit/test_feeds.py` (run on the flood adapter, which goes through the same `get_locations`: the list of requests stays empty and the budget records one refusal) and `test_circuit_breaker_refuses_before_sending` in `tests/invariants/test_poll_batching.py` (with the budget half a call below the cap, a weather and flood poll sends nothing and the weather summary says `{"error": "budget"}`). Neither test reads the counter in the mixed case, so that was run by hand for this chapter: 60 cells make two requests of weight 50 and 10; with a budget of 55 the second is refused; the result says `http_requests` 1 and exactly one request was sent. The faulty version never reached the repository.

**Lesson.** `finally` means "always", and "always" includes the paths where the thing you are counting did not happen. Count an event on the line after it happened.

### 2.2 Fixed in 8b6122c

#### BUG-003. A flood named by its calendar week alerted again every Monday

**What went wrong.** [Chapter 04](04-the-pipeline-and-the-ledger.md) explains that the ledger allows one alert per hazard, per severity tier, per subscriber. That rule is only as good as the hazard's identity. An earthquake has an id from USGS. A river flood has none: the system makes one up. The first version named a flood after the cell and the ISO week.

`src/hazards/feeds/open_meteo_flood.py`, function `evaluate`, the two lines that changed (`git show 8b6122c`):

```diff
-            week = now.astimezone(UTC).isocalendar()
+            started = episode or now.astimezone(UTC).strftime("%Y%m%d")
 ...
-                external_id=f"flood-{profile.geohash4}-{week.year}W{week.week:02d}",
+                external_id=f"flood-{profile.geohash4}-{started}",
```

With the lines marked `-`, a flood that lasts five weeks had five identities, and the ledger treated each as a new hazard.

**How it was found.** By the Gate B replay in `tests/integration/test_gate_b_drill.py`. It serves the flood API from the saved daily discharge of the Indus at Sukkur, steps a clock through July and August 2010 one day at a time, and runs the real fetcher, matcher and notifier twice a day. With the week in the identity, one subscriber at Sukkur received this:

| Day | Weekday, ISO week | Alert |
|---|---|---|
| 2010-07-19 | Monday, week 29 | ADVISORY |
| 2010-07-25 | Sunday, week 29 | EMERGENCY |
| 2010-07-26 | Monday, week 30 | EMERGENCY |
| 2010-08-02 | Monday, week 31 | EMERGENCY |
| 2010-08-09 | Monday, week 32 | EMERGENCY |
| 2010-08-16 | Monday, week 33 | WATCH |

The first two are right: an advisory, then the upgrade. The next day was a Monday, so the week number changed, the flood got a new name, and the same emergency went out again. It repeated every Monday. The last line is the worst: as the river fell, the new week's first reading was in the watch band, so a "watch" arrived for a flood that was ending. Checked again for this chapter: with the old line put back in a throwaway copy, the replay produces exactly these six alerts.

**Why it mattered.** An emergency alert sent twice on consecutive days reads as "it got worse again". Repeats teach people to ignore the channel, which is the opposite of what an alert service is for. INV-4 ("never twice") was technically intact, because each week really was a different hazard id. The invariant test could not catch it. Only replaying a real flood over real dates did.

**The fix.** A flood is now identified by the cell and the day its episode began: `flood-<cell>-<YYYYMMDD>` (the lines marked `+` above). An episode continues while the forecast has been above the 2-year level within the last seven days (`FLOOD_EPISODE_GAP_DAYS = 7` in `src/hazards/common/config.py`). The adapter cannot know by itself which episode a cell is in, so the poller tells it. The episode is kept on the cell's item in the active-cell index, as two fields: `flood_episode` (the day it began) and `flood_seen` (the last day the forecast was above the lowest level).

`src/hazards/handlers/poll_feeds.py`, function `_poll_flood`, inside its loop over the active cells:

```python
        if entry.flood_episode and entry.flood_seen:
            last = datetime.strptime(entry.flood_seen, "%Y%m%d").replace(tzinfo=UTC).date()
            if (today - last).days <= config.FLOOD_EPISODE_GAP_DAYS:
                episodes[entry.geohash4] = entry.flood_episode
```

The `episodes` map is handed to `open_meteo_flood.fetch`. After the fetch, `set_flood_episode` in `src/hazards/common/dynamo.py` writes both fields back, at most once per cell per day. A cell with no episode on record, or one last seen more than seven days ago, starts a new episode today.

**How the fix was proved.** The same replay, `test_gate_b_2010_indus_flood_escalates_tier_by_tier`, now asserts that the whole flood is two alerts, `[("2010-07-19", "ADVISORY"), ("2010-07-25", "EMERGENCY")]`, and that the episode was tracked to the end: it began on `20100719` and was last seen on `20100820`, the final day of the replay. `test_flood_tiers` in `tests/unit/test_feeds.py` checks the two ways an id is formed: with no episode the id ends in today's date, and with `episode="20261125"` it keeps that date. This bug did reach the repository: `eb8fe0f` holds the week-based identity and `git show 8b6122c` shows the change.

**Lesson.** A deduplication rule is only as good as the identity it is keyed on. If you invent the identity, tie it to the thing (this flood), not to the calendar. And replay real history across real dates: a week boundary does not appear in a test with one fixed clock.

#### BUG-006. The format test compared an escaped link with the raw one

**What went wrong.** This is a bug in a test. T-FMT-1 in `tests/invariants/test_format.py` proves that every number in an alert comes from the event ([chapter 04](04-the-pipeline-and-the-ledger.md)). To do that it removes what is quoted from the feed (the title and the link) from the alert text and collects the numbers that remain. Its first version removed the link by its raw value: `text.replace(event.title, "").replace(event.source_url, "")` (reconstructed from the build session, not from a commit).

Alerts are sent to Telegram as HTML, so the templates escape feed text (`escape(str(text), quote=False)` in `src/hazards/templates/common.py`). A GDACS link contains `&`. In the alert it reads `&amp;`. The raw link was therefore not found in the text, nothing was removed, and the event id inside the link was collected as a number.

**How it was found.** The test failed on its first run, before it was committed:

```text
AssertionError: gdacs#FL1104310: unexplained {'1104310'}
```

The event's link is `https://www.gdacs.org/report.aspx?eventtype=FL&eventid=1104310`. The alert's source line reads `Source (GDACS): https://www.gdacs.org/report.aspx?eventtype=FL&amp;eventid=1104310`.

**Why it mattered.** The failure message says an alert contains a figure the event cannot explain, which is exactly the fault T-FMT-1 exists to catch. There were two ways to make it pass. One was to stop escaping the link in the template, which would have let any feed text with `<` or `&` break or alter a message. The other was to find out which side was wrong. The templates were right.

**The fix.** The test now compares the text as a person sees it in Telegram, with the entities decoded. The two assertions that the link and title are present use the same decoded form.

`tests/invariants/test_format.py`, function `_numbers_in_body`:

```python
    # Telegram shows the text with HTML entities decoded, so check that form.
    body = html.unescape(text).replace(event.title, "").replace(event.source_url, "")
```

**How the fix was proved.** T-FMT-1 passes for all events in both languages. The escaping it could have damaged is pinned separately by `test_feed_text_cannot_inject_markup` in the same file, which feeds a title containing `<b>` and `<a href>` and checks that it arrives as text. Checked again for this chapter with the real event and a distance of 17.4 km: the old comparison leaves the numbers `1104310` and `17`, the new one leaves `17` alone. The failing version of the test never reached the repository.

**Lesson.** When a test fails, there are two suspects, the code and the test. Decide which is wrong before changing either, and make a comparison compare like with like: escaped with escaped, or decoded with decoded.

#### BUG-012. Five new cells per poll, on a cost that was a third too low

**What went wrong.** A cell new to the flood feed is profiled once, with two requests: a search for the river at 28 sample points over the last year, then the river's history since 1997 ([chapter 03](03-the-feeds.md)). `FLOOD_PROFILES_PER_POLL` limits how many cells are profiled in one poll, so that the burst stays under Open-Meteo's cap of 600 weighted calls a minute. The first commit worked the cost out wrongly.

`src/hazards/common/config.py` (`git show 8b6122c`):

```diff
-# New cells profiled per poll. One profile costs about 104 weighted calls
-# (28 samples + 76 for the history), so 5 stay under the 600 per minute cap.
-FLOOD_PROFILES_PER_POLL = 5
+# New cells profiled per poll. One profile costs about 149 weighted calls
+# (73 for a year at 28 sample points + 76 for the history), so 3 stay under
+# the 600 per minute cap.
+FLOOD_PROFILES_PER_POLL = 3
```

The old comment counted the river search as 28 calls, one per point. But Open-Meteo weights a call by its days as well: `call_weight` in `src/hazards/feeds/open_meteo.py` is locations times `max(1, days / 14 x variables / 10)`. A year of one variable at 28 points is 28 x (365 / 14 x 1 / 10) = 73.0. The history, one point over 10,592 days, is 75.66. One profile is 148.66 weighted calls, not 104. Five of them are 743, four are 595, three are 446.

**How it was found.** The build session's account does not say. The trace is in the diff of `8b6122c`, which corrects the comment and the constant next to the flood-identity fix (BUG-003), and it was found there while this chapter was being written. The arithmetic above was redone for the chapter with `call_weight` itself.

**Why it mattered.** The daily budget was never wrong: `find_river_point` and `build_profile` passed the right weight to the budget in `eb8fe0f` too. What was wrong was the comment and the constant taken from it. Reasoning from the numbers: with five or more new cells waiting, the fifth river search would have taken the minute's total past 600 (594.6 + 73). Open-Meteo would be expected to answer 429. `_poll_flood` treats that as "deferred" and stops profiling, but the forecast request of the same run goes to the same host in the same minute, so it could have been refused too, and the next flood poll is three hours later. None of this was observed: no poll has run against the real API.

**The fix.** Three profiles per poll, 446 weighted calls, which leaves room for the forecast (one weighted call per river cell).

**How the fix was proved.** `test_new_cells_are_profiled_a_few_per_cycle` in `tests/invariants/test_poll_batching.py` gives the poller eight new cells and checks that the first poll profiles exactly `FLOOD_PROFILES_PER_POLL` of them and that three more polls finish the rest. `test_call_weight_matches_the_cost_header_seen_live` in `tests/unit/test_feeds.py` checks the weight formula against costs Open-Meteo reported, including 75.65714 for the 10,592-day request. No test ties the constant to the cap of 600; that link is still a comment. The faulty value was in `eb8fe0f` only.

**Lesson.** A constant derived from arithmetic in a comment is only as right as the arithmetic. Do the sum with the function the code uses, here `call_weight`, not from memory of how the service counts.

### 2.3 Fixed in 62a99ec

#### BUG-004. The template audit passed in the tests and failed on the real template

**What went wrong.** [Chapter 06](06-aws-and-the-zero-dollar-design.md) explains the Gate A audit in `infra/template_assertions.py`: it works from an allow-list of resource types, and any type not on the list fails the build. The tests run the audit on a template synthesized inside the test process. The owner will deploy a template made by the `cdk` command line. The two are not identical: the command line adds one resource of type `AWS::CDK::Metadata`, and an in-process synth does not. That type was not on the list.

**How it was found.** By running `make synth` after the tests were green. The audit printed:

```text
VIOLATION  CDKMetadata: AWS::CDK::Metadata is not on the allow-list
Gate A audit: FAILED
```

**Why it mattered.** In this direction the failure was harmless: the audit was too strict, and the owner would have been stopped at the first `make deploy` by a message that has nothing to do with cost. The uncomfortable part is the other direction. The tests had proved the audit on a template that is not the one that ships. If the command line had added something that costs money, the tests would have been green all the same.

**The fix.** The type is on the allow-list, `ALLOWED_TYPES` in `infra/template_assertions.py`, with the reason next to it: "Added by the cdk command line (not by an in-process synth). It creates nothing: CloudFormation records the CDK version in it." And the `synth` target in the `Makefile` runs the audit on the real output every time (`uv run python -m infra.template_assertions $(TEMPLATE)`, straight after `cdk synth`), so the difference between the two templates cannot hide again.

**How the fix was proved.** `test_t_cost_1_no_always_on_compute_or_networking` in `tests/invariants/test_cost.py` asserts `"AWS::CDK::Metadata" in audit.ALLOWED_TYPES`, so the entry cannot be removed by accident. `docs/PROGRESS.md` records that the audit passes on the template from the real `cdk synth` (62 resources). That run was made during the build and was not repeated for this chapter. AWS itself has not checked the template, because nothing was deployed. The faulty version never reached the repository.

**Lesson.** Test the artefact you ship, not a cousin of it. If the tests must use a cousin, run the same check on the real thing in the step that produces it.

#### BUG-005. A budget threshold below what CloudFormation accepts

**What went wrong.** `infra/budgets.py` creates the zero-spend budget, which e-mails you when anything costs money. Its first version asked for a notification at one cent, written as an absolute amount: `threshold=0.01` with `threshold_type="ABSOLUTE_VALUE"`. The smallest threshold the CloudFormation schema accepts is 0.1.

**How it was found.** Synthesis printed a warning:

```text
WARNING NotificationsWithSubscribers.0.Notification.Threshold: 0.01 is less than the minimum of 0.1 (CloudFormation Validate)
```

**Why it mattered.** The budgets are the last line of defence of the whole zero-dollar design: if every other guard fails, an e-mail on the first cent is what tells you. A value below the schema's minimum would either have been refused at deploy or left the first-cent alert in doubt. Which of the two was not tried, because nothing was deployed. Either way it was a warning, not an error, and a warning scrolls past.

**The fix.** The limit is one dollar and the thresholds are percentages of it. One per cent of a dollar is the first cent. In `infra/budgets.py`, `_notification` now sets `threshold_type="PERCENTAGE"`, and the zero-spend budget asks for `_notification(email, threshold=1, kind="ACTUAL")` and the same for `"FORECASTED"`.

**How the fix was proved.** Synthesis no longer prints the warning. Checked again for this chapter with a one-resource stack in a scratch folder: a threshold of 0.01 produces the exact warning above, and the committed form produces none. `test_alarms_dashboard_budgets_and_metrics_stay_free` in `tests/invariants/test_cost.py` checks that there are two budgets, each with a one-dollar limit and an e-mail subscriber. No test reads the threshold values themselves. And whether AWS sends the e-mail at the first cent is unproven until the stack is deployed; the Gate C table in `docs/COST_PROOF.md` has a line for it. The faulty version never reached the repository.

**Lesson.** Read the warnings of the tool that builds your infrastructure as if they were errors. A value the schema calls out of range is a deploy that fails, or a safeguard that is not there.

#### BUG-010. An empty list of feeds polled every feed

**What went wrong.** The poller's handler takes an event such as `{"feeds": ["usgs"]}`. With no `feeds` key it polls all four. The first version wrote that default with `or`.

`src/hazards/handlers/poll_feeds.py`, function `handler` (`git show 62a99ec`):

```diff
-    feeds = event.get("feeds") or list(ALL_FEEDS)
+    # {"feeds": []} polls nothing and only wakes the matcher (used by drills).
+    feeds = event["feeds"] if "feeds" in event else list(ALL_FEEDS)
```

In Python an empty list is falsy, so `{"feeds": []}` took the default too: asking for no feeds polled every feed. There was a second fault next to it. A name that is not a feed raised `ValueError: unknown feed 'none'` inside `_poll`, and `run` only catches feed errors, so one bad name failed the whole invocation.

**How it was found.** While writing the drill command, `inject_drill` in `scripts/ops.py`. A drill puts a labelled test earthquake on the raw queue. That queue has no trigger (decision D-01, [chapter 06](06-aws-and-the-zero-dollar-design.md)), so something has to wake the matcher, and the poller does that at the end of every run. The drill needed a way to say "poll nothing, wake the matcher". Both faults came to light there: an empty list polled everything, and the draft command's `{"feeds": ["none"]}` raised the `ValueError`.

**Why it mattered.** With the `or`, every drill would have polled all four feeds as a side effect, spending calls from the day's Open-Meteo budget outside the schedule. With the made-up name, the invocation would have failed before reaching the line that wakes the matcher, and the test alert would have waited for the next scheduled poll.

**The fix.** The default applies only when the key is absent (the lines marked `+` above). In `run`, a name that is not in `ALL_FEEDS` is now logged as `feed_unknown`, entered in the summary as `{"error": "unknown"}` and skipped, so the other feeds and the wake-up still happen. `inject_drill` sends `{"feeds": []}`.

**How the fix was proved.** No test in the repository pins either behaviour, so both were run by hand for this chapter against the test world: `run(deps, [])` returns an empty summary, sends no HTTP request and wakes the matcher once; `run(deps, ["none"])` returns `{'none': {'error': 'unknown'}}`, logs `feed_unknown` and still wakes the matcher. The drill itself has never run against a deployed stack. The `or` line did reach the repository: it is in `eb8fe0f` and `8b6122c`, and `git show 62a99ec -- src/hazards/handlers/poll_feeds.py` shows the fix. The draft that sent `["none"]` was never committed.

**Lesson.** `x or default` treats every falsy value as missing: an empty list, zero, an empty string. When "empty" is a legitimate answer, test for absence, not for truth.

### 2.4 Fixed before the web page was committed (the fix is in 9632248)

#### BUG-007. A map tooltip would have parsed feed text as HTML

**What went wrong.** The web page draws each recent hazard on a Leaflet map with a tooltip showing its tier and title. The first version passed the tooltip as a string: `shape.bindTooltip(t("tier_" + hazard.severity) + " · " + hazard.title)` (reconstructed from the build session, not from a commit).

Leaflet treats a string as HTML. The vendored library, `web/vendor/leaflet/leaflet.js`, contains this (minified):

```javascript
if("string"==typeof e)t.innerHTML=e;else{for(;t.hasChildNodes();)t.removeChild(t.firstChild);t.appendChild(e)}
```

`hazard.title` comes from a public feed, through the API, into the page. A title containing markup would have been inserted into the page as markup.

**How it was found.** By reviewing every place where text from a feed reaches the page, before the page was committed. In the page as committed, every other place sets `textContent`. The tooltip is the one place where a library does the writing, and the library's default is HTML.

**Why it mattered.** The site's content security policy (`script-src 'self'`, no inline script) should refuse an injected script, so the policy was a second layer here. But markup is more than script: a title could have added a link or reshaped part of the page. USGS and GDACS are not expected to send hostile titles. The point of the rule "feed text is only ever written as text" is that the page does not depend on that expectation.

**The fix.** The tooltip is given an element whose text is set, never a string.

`web/app.js`, function `drawHazard`:

```javascript
    // A text node, never a string: Leaflet would parse a string as HTML, and
    // the title comes from a public feed.
    const label = document.createElement("span");
    label.textContent = t("tier_" + hazard.severity) + " · " + hazard.title;
    shape.bindTooltip(label);
```

There is a second half to this story, and it is about a wrong belief. The same review also replaced Leaflet's default credit in the corner of the map with a plain link, `map.attributionControl.setPrefix('<a href="https://leafletjs.com">Leaflet</a>')`, under a comment saying that "Leaflet's default prefix carries an inline style, which the site's content security policy rightly refuses." That went into `9632248`. Writing this chapter meant checking the sentence, and it is not true of the vendored file: in Leaflet 1.9.4 the default prefix is a link with a small inline SVG flag and no `style` attribute. The page was then loaded in headless Chrome 158 behind the real policy, with and without the replacement, and neither run logged a policy violation, while a separate probe page with a real `style` attribute under the same `style-src 'self'` rule did. Commit `047aa1a` deleted the workaround and its comment, so the map now shows Leaflet's own credit. Nothing had been broken. But a comment had been teaching a false fact about a library, and a workaround had been kept alive by it.

**How the fix was proved.** `test_feed_text_is_never_written_as_html` in `tests/unit/test_web.py` reads `web/app.js` and asserts that it never uses `innerHTML`, `insertAdjacentHTML` or `document.write`, and that the tooltip label is set through `textContent`. This is a check of the source text, not of a running browser. The string tooltip never reached the repository; the untrue comment did, from `9632248` to `047aa1a`.

**Lesson.** When you hand text to a library, find out whether it will treat it as text or as markup. "It takes a string" does not answer that. Review the path of every outside value to the page, including the ones a library writes for you. And before working around a library, open the library and look: a belief about what it contains is one `grep` away from being a fact.

#### BUG-008. Dates and coordinates were reordered in the Urdu page

**What went wrong.** The page has an Urdu version, laid out right to left. A line such as "37 hazards, newest first. Updated 2026-12-02 14:05:00 UTC" was built by putting the values into the sentence as plain text. In the Urdu page the date was displayed as `02-12-2026` and the time as `UTC 14:05:00`.

This is the browser following the rules for mixed-direction text. Inside a right-to-left sentence, a run of digits keeps its own order, but separate runs are laid out from right to left: the three parts of a date split by hyphens, a time and the "UTC" after it, two coordinates split by a comma and a space. So the parts change places. For coordinates that is not cosmetic: "27.70, 68.86" with its halves swapped names a different place.

**How it was found.** By looking at a screenshot of the Urdu page in a mobile-sized window during the build. No test could have seen it: the text in the page's structure was correct, and only its display was wrong.

**Why it mattered.** The line tells a reader how fresh the map is, and the line under the place picker tells them which coordinates they chose. Both were wrong in the language the page exists to serve.

**The fix.** Every value put into a sentence goes into its own `<bdi>` element, which tells the browser to lay that value out by itself. `fill` in `web/app.js` walks the sentence template and, for each `{placeholder}`, creates a `bdi` element, sets its `textContent` to the value and appends it. `fill` is used for the hazard count line (`recent_count`) and for the chosen place (`picked`). Feed titles in the list are handled separately: `eventItem` sets `title.dir = "auto"`, which lets the browser choose the direction from the title's own text.

**How the fix was proved.** A second screenshot of the Urdu page showed `2026-12-02 14:08:02 UTC` in the right order. Neither screenshot is stored in the repository, so this rests on the build session's account. What could be checked for this chapter is the structure: the page served by the development server, loaded in headless Chrome, contains `<bdi>37</bdi> hazards, newest first. Updated <bdi>2026-12-02 18:05:42 UTC</bdi>.` No automated test pins the `<bdi>` elements. The faulty version never reached the repository.

**Lesson.** A right-to-left page has to be looked at, in that language, with real values in it. Anything made of digits and punctuation (dates, times, coordinates, phone numbers) needs isolating from the sentence around it.

### 2.5 Reached the repository in 9632248, fixed in 5a4bb11

#### BUG-009. A lint failure got into a commit because the check ran through a pipe

**What went wrong.** Before the web commit, the checks were not run through `make check`. They were run as one chain of shell commands, shaped like this:

```bash
uv run ruff check . 2>&1 | tail -2 && ... && git commit
```

`| tail -2` keeps the last two lines of the output. But the exit status of a pipeline is the status of its last command, and `tail` succeeds whenever it can print. The linter reported `Found 2 errors`, `tail` printed that line and returned success, `&&` carried on, and the commit was made.

**How it was found.** The words were on the screen all along: the two lines `tail` let through included `Found 2 errors`. The build session's account does not record the moment they were noticed, only that the commit had been made by then. The fix is in the next commit, seven minutes later.

**Why it mattered.** Nothing was broken at run time. The two errors were both in `scripts/dev_server.py`, and both were `# noqa` comments that suppress nothing (the linter's rule RUF100, an unused `noqa` directive). But the working rule of this repository is that `make check` is the only gate and that there is no CI ([chapter 07](07-tech-stack-and-working-rules.md)). A commit that fails the gate means the gate was not what ran. The repository does have a pre-commit configuration with a `ruff check` hook, which `make install` installs. In the build clone no hook was installed (its `.git/hooks` folder holds only git's sample files), so nothing else stood in the way.

**The fix.** Commit `5a4bb11` removed the two comments, `# noqa: S105` and `# noqa: A002` (`git show 5a4bb11 -- scripts/dev_server.py`). The fix to the process is to run the gate as written. In the `Makefile` each check is its own recipe line (`uv run ruff check .` is one of the two lines of the `lint` target), and `make` stops at the first line that fails.

**How the fix was proved.** Checked for this chapter on an export of each commit: at `9632248`, `ruff check .` prints the two RUF100 errors and `Found 2 errors`, and the same command followed by `| tail -2 && echo` goes on to run the `echo`. At `4e9201b` and at `23fd2cd` it prints `All checks passed!`; at `23fd2cd` all 189 tests pass.

The writer of [chapter 07](07-tech-stack-and-working-rules.md) then ran the gate's two lint commands on an export of every commit, with ruff 0.17.6 (the version in `uv.lock`) and each commit's own settings; chapter 07 has the full table. The run was repeated for this chapter and gave the same figures: `eb8fe0f` has 22 lint errors and 15 files that `ruff format --check` would reformat, `8b6122c` has 30 and 19, `9632248` has the 2 errors of this story, and the other six commits are clean on both counts (`4e9201b` was measured last, on its own export: `All checks passed!` and "64 files already formatted"). So three commits fail lint, not one: two from before the gate existed and one after it. `eb8fe0f` and `8b6122c` have no `Makefile`, so there was no `make check` to fail; most of their errors are lines that are too long (rule E501: 16 in the first, 23 in the second), with unused `noqa` comments and one ambiguous `pytest.raises` pattern, and all were gone by `62a99ec`, the commit that brought the `Makefile`. `9632248` is the one this story is about: the only commit made after the gate existed that does not pass it. Every commit from `5a4bb11` on is clean.

**Lesson.** Never judge a check by output that passed through a pipe. A pipe keeps the words and throws away the verdict. Run the one command that is the gate (`make check`) and let its exit status decide.

### 2.6 Found in review, fixed in 1f9b81d

#### BUG-011. A slow Telegram could outlast the notifier's time limit

**What went wrong.** The notifier ([chapter 04](04-the-pipeline-and-the-ledger.md)) receives jobs from the notification queue in batches of up to 10 and sends them one after another. Its Lambda function may run for 30 seconds (`NOTIFIER_TIMEOUT` in `infra/stack.py`). Each send to Telegram may wait up to 8 seconds for an answer (`TELEGRAM_TIMEOUT_SECONDS = 8.0` in `src/hazards/common/config.py`). Ten slow answers need 80 seconds. The handler never looked at the clock. Lambda passes every handler a `context` object that knows how much time is left; in `src/hazards/handlers/send_telegram.py` at `5a4bb11`, `handler` received it and called `handle_batch(get_deps(), event.get("Records", []))` without it.

**How it was found.** By reading the handlers again and asking what the tests do not exercise. The tests' fake Telegram answers at once, so no test run ever took long enough to matter.

**Why it mattered.** When a function passes its time limit, Lambda stops it. Reasoning through what would follow: nothing would have been lost and nothing sent twice, because the ledger covers both. Jobs already sent are recorded as `sent`, so a redelivered copy is answered `duplicate`. The job in flight is a `pending` claim, which another run may take over once it is 120 seconds old (`DELIVERY_CLAIM_STALE_SECONDS`). The harm is elsewhere. A function that is killed returns no answer, so SQS treats the whole batch as failed, including the jobs that succeeded, and every message in it uses up one of its three receives (`max_receive_count=3`). In a long Telegram slowdown, which is what a real disaster may bring, good jobs could have reached the dead-letter queue after three killed batches. The weakness is in every commit before `1f9b81d`: the handler since `eb8fe0f`, the 30-second limit since `62a99ec`.

**The fix.** The handler takes the context and checks the time left before each send. With less than 10 seconds left (one send's 8 seconds plus 2) it stops and hands back what it did not reach.

`src/hazards/handlers/send_telegram.py`, the check at the top of the loop in `handle_batch`, where `MIN_MILLIS_FOR_A_SEND` is `int((config.TELEGRAM_TIMEOUT_SECONDS + 2.0) * 1000)`:

```python
        if (
            not paused
            and context is not None
            and context.get_remaining_time_in_millis() < MIN_MILLIS_FOR_A_SEND
        ):
            # Telegram is answering slowly and the function is about to run
            # out of time. Stop cleanly instead of being killed mid-send.
            log("batch_out_of_time", remaining=len(records) - records.index(record))
            paused = True
```

The jobs not reached are returned as batch item failures, the same mechanism that already handles a rate limit from Telegram. SQS then redelivers those jobs alone. The same commit raised the poller's limit from 120 to 240 seconds in `infra/stack.py`: the flood poll's worst case is three new cells at two requests each plus one forecast request per 50 river cells, each allowed 20 seconds (`HTTP_TIMEOUT_SECONDS`), which is 140 seconds for up to 50 cells.

**How the fix was proved.** `test_a_batch_that_runs_out_of_time_returns_the_rest_untouched` in `tests/invariants/test_dlq.py` gives the handler five jobs and a fake context whose clock reads 29, 20 and then 9 seconds left. Two alerts are sent, the other three jobs come back as failures in order, and a second run sends those three so that every subscriber has exactly one alert. What is not proved is the behaviour on AWS itself: no function has run there, so the 30-second limit, the kill and the redelivery are all from reasoning.

**Lesson.** A fake that always answers at once hides every bug that depends on time. For each outside call, multiply its timeout by the number of times one run can make it, and compare the product with the limit of the thing it runs in.

### 2.7 Found while writing these chapters, fixed in 047aa1a

Writing a chapter means checking every sentence against the code. The writers of [chapter 02](02-geohash-and-distance.md) and of this chapter found the two bugs below and the first list of smaller things in section 2.9 that way.

#### BUG-013. The rounding allowance covered circles but not polygons

**What went wrong.** A subscriber's place is rounded to 0.01 degrees before it is stored (INV-7, [chapter 05](05-the-bot-the-web-page-and-privacy.md)). That can move it by up to 0.79 km. For circles the event model allowed for this from the start: every circle is widened by `ROUNDING_SLACK_KM = 0.8`, "so rounding can add an alert at the very edge of a circle but never remove one". Polygons had no such allowance.

`src/hazards/common/models.py`, in `affected_cells` and `affects` (`git show 047aa1a`):

```diff
-            return geohash.cells_covering_geometry(self.polygon)
+            return geohash.cells_covering_geometry(self.polygon, ROUNDING_MARGIN_DEG)
 ...
-            return geohash.point_in_geometry(lat, lon, self.polygon)
+            return geohash.geometry_near_point(lat, lon, self.polygon, ROUNDING_MARGIN_DEG)
```

A worked case, computed for this chapter: take a square whose eastern edge is at longitude 68.996, and a subscriber who is really at latitude 27.5, longitude 68.9958, inside it. The stored place is 27.5, 69.0, which is outside. With the lines marked `-`, `affects` tests the stored point and says no. Rounding could also move a stored point into a neighbouring cell that the unwidened cover did not contain.

**How it was found.** While chapter 02 was being written: the rule "rounding never removes an alert" was stated for the event model, and then checked for each kind of area. It held for circles only.

**Why it mattered.** It was latent. No feed sends polygons yet: every GDACS event is a circle (D-07, GAP-09). But the polygon path was written and tested so that real footprints could be added later without touching the matcher. On that day, people at the edge of a cyclone's footprint would have been dropped without any error, the same false negative as BUG-001 from a different cause.

**The fix.** `ROUNDING_MARGIN_DEG = 0.005`, half a rounding step on each axis. The new `geometry_near_point` in `src/hazards/common/geohash.py` asks whether any part of the small box around the stored point is inside the polygon (a box wholly inside a hole still counts as outside). `cells_covering_geometry` takes a `margin_deg` and widens each cell's box by it. To make that possible `_ring_touches_box` was split, and the new `_ring_boundary_crosses_box` is shared by both.

**How the fix was proved.** The property test `test_a_subscriber_inside_a_polygon_is_still_matched_after_rounding` in `tests/unit/test_geo.py` picks a point inside a generated triangle, rounds it with the repository's own `round_coordinate`, and asserts that the stored cell is in the cover and that `affects` is true. Checked for this chapter: with the two old lines put back in a throwaway copy, that test fails. `test_the_rounding_margin_does_not_reach_into_a_hole_or_far_outside` checks the other direction: 0.004 degrees outside an edge matches, 0.006 does not, and the middle of a hole does not. No real polygon event has gone through the system, because no feed has one.

**Lesson.** An invariant stated for one shape must be checked for every shape. A rule proved for circles says nothing about polygons until a test says it.

#### BUG-014. The largest earthquakes would have been rejected as malformed

**What went wrong.** `quake_radius_km` in `src/hazards/common/config.py` returned the plan's formula with no upper limit. The event model refuses a radius above 1,000 km (`Field(ge=0.0, le=1000.0)` on `radius_km` in `src/hazards/common/models.py`). The formula passes 1,000 km at magnitude 9.77, and at 9.9 it gives 1,140 km. The USGS adapter would have built an event with that radius, validation would have failed, and `normalize` in `src/hazards/feeds/usgs.py` would have put the quake on its list of rejected items.

**How it was found.** While chapter 02 was being written, by working the formula out at the top of its range and setting the result beside the model's limit.

**Why it mattered.** It needed a magnitude nobody has measured (the comment in `config.py` puts the largest recorded quake at 9.5, which is 767 km here), or a wrong magnitude in the feed. But the way it would have failed is the worst available: a rejected item is logged and counted, and nobody is alerted. A limit meant to guard against corrupt data would have turned the most extreme real event into silence.

**The fix.** A cap that matches the model's limit: `QUAKE_MAX_RADIUS_KM = 1000.0`, and `quake_radius_km` now ends with `return float(min(QUAKE_MAX_RADIUS_KM, radius))`. The magnitude used in the power is also held at 12 at most (`min(magnitude, 12.0)`).

**How the fix was proved.** `test_the_quake_radius_never_exceeds_what_an_event_may_carry` in `tests/unit/test_geo.py`: magnitude 9.5 gives 767.36 km, 9.9 and 50 give 1000.0, and 6.0 still gives 30.0. Checked for this chapter: the model does refuse a radius of 1,140.2 with "Input should be less than or equal to 1000". The uncapped formula was in every commit before `047aa1a`.

**Lesson.** Where a formula feeds a validated field, make the two ranges meet. Otherwise the validator turns the extreme case into the dropped case. And work a formula out at the ends of its range, not only at typical values.

### 2.8 Found in a second read of the code, fixed in abb55c5

When the chapters had been written against `047aa1a`, each writer read the modules again to check every sentence, and reported what did not hold up. The commit message of `abb55c5` begins "The chapter writers read every module to teach it and reported what did not hold up." Four of the findings were bugs, told below; the rest are the second list in section 2.9. All four reached the repository: three were there from the first commit, `eb8fe0f`, and BUG-017 from `62a99ec`, where the stack arrived. For this chapter each was checked again on a `git archive` export of the code in a scratch folder, by putting the old code back and running the new test. Nothing in the code repository was changed to do this.

#### BUG-015. The GDACS bookmark was saved before its events were on the queue

**What went wrong.** [Chapter 03](03-the-feeds.md) explains how the poller reads GDACS. The RSS feed is one static file, and the server sends an `ETag` with it, a fingerprint of that version of the file. The poller keeps the fingerprint as a bookmark and sends it back on the next poll in an `If-None-Match` header; if the file has not changed, GDACS answers `304 Not Modified` with no body, and the poller has nothing to do. The first version saved the new bookmark inside `_poll_gdacs`, the moment the feed had been read, before `run` put the events on the raw queue.

`src/hazards/handlers/poll_feeds.py` before the fix, at `047aa1a`:

```python
def _poll_gdacs(deps: Deps, now: datetime) -> FeedResult:
    state = deps.repo.get_feed_state("gdacs")
    result, etag = gdacs.fetch(deps.http, now, state.get("etag"))
    if etag and etag != state.get("etag"):
        deps.repo.put_feed_state("gdacs", etag=etag)
    return result
```

The events go on the queue afterwards, in `enqueue`, which calls `send_message_batch` ten events at a time and counts the entries the queue accepts. SQS can refuse some entries of a batch (it lists them under `Failed`), or the call can raise. Either way the bookmark was already saved. The next poll sent the new fingerprint, GDACS answered 304, and the poller concluded that there was nothing new. The refused events were not on the queue, and they would not be read again until GDACS changed the file, and its fingerprint with it.

**How it was found.** By the writer of chapters 03 and 04, reading the code to teach it. No test failed: every test queue accepted every message, so the step after the bookmark never failed in a test.

Reproduced for this chapter on an export of `abb55c5` with the old `poll_feeds.py` put back. The saved GDACS fixture was served with the fingerprint `"v1"` and a stand-in queue refused every entry: the first poll read 13 events, enqueued 0, and saved `"v1"` all the same. With the real queue back, and the fake server answering 304 as GDACS does for a file that has not changed, the second and third polls each sent `If-None-Match: "v1"`, got the 304 and read 0 events. Thirteen events were read once, refused once, and never asked for again.

**Why it mattered.** The other three feeds recover by themselves. USGS is asked every time for each quake updated in the last 30 minutes (`USGS_UPDATED_WINDOW_MINUTES`, three of its 10-minute poll periods), so a quake the queue refused is fetched again at the next poll. The weather and flood feeds keep no bookmark and read the forecast afresh at every poll. GDACS was the one feed where a single failed enqueue was remembered as success, and it is the only feed for cyclones and volcanoes. When the file did change, the whole feed would be read again and the lost events enqueued then, if they were still in it and still young enough to alert (6 hours for an earthquake, 24 for a cyclone or a volcano, 48 for a river flood: `ALERT_MAX_AGE_HOURS` in `src/hazards/common/config.py`). Nothing in the repository records how often GDACS changes its file. Nor would anything have reported the loss as a loss: `raw_enqueue_failed` and the `FeedFailures` metric record the refusal, and after that every poll logged an ordinary, successful "not modified". As with every AWS behaviour in this chapter, SQS refusing entries has not been observed: the code handles the response shape the API documents.

**The fix.** Saving the bookmark is now a commit: a function that `_poll_gdacs` hands back instead of calling. Its return type is `tuple[FeedResult, Commit | None]`, and where it used to save the fingerprint it now returns `result, lambda: deps.repo.put_feed_state("gdacs", etag=etag)`. `run` calls the commit only when the queue has accepted every event.

`src/hazards/handlers/poll_feeds.py`, in `run`, straight after the events are sent:

```python
        sent = enqueue(deps, result.events) if result.events else 0
        if commit is not None:
            if sent == len(result.events):
                commit()
            else:
                log("feed_bookmark_held", feed=feed, enqueued=sent, events=len(result.events))
```

`_poll` now returns a pair for every feed, with `None` as the commit for the three feeds that keep no bookmark. If `send_message_batch` raises, `run` stops before reaching the commit, so the bookmark is not saved in that case either. Holding the bookmark costs one full download of the feed at the next poll, and any events that did reach the queue the first time are read again and dropped by the matcher as repeats ([chapter 04](04-the-pipeline-and-the-ledger.md)).

**How the fix was proved.** `test_the_gdacs_bookmark_is_saved_only_after_the_events_are_queued` in `tests/invariants/test_dlq.py` serves the same fixture with the fingerprint `"v1"` behind a queue that refuses every entry. The first poll reads 13 events, enqueues 0 and leaves no bookmark. With the real queue back, the second poll sends no `If-None-Match` header, reads the feed in full and enqueues all 13, and only then is `"v1"` saved. The third poll asks "has it changed?" and gets the 304. Checked for this chapter: with the old `poll_feeds.py` put back in a throwaway copy, the test fails at its first check, because `"v1"` is already saved. Not proved: how the real SQS and GDACS behave, because nothing has been deployed.

**Lesson.** A bookmark says "everything up to here is done". Save it as the last step of the work it marks, and only when that work succeeded. Saved any earlier, a failure in between is remembered as a success.

#### BUG-016. An alert already queued was still sent after /stop

**What went wrong.** INV-7 in the plan says that `/stop` "deletes the subscriber record immediately". `/stop` did that: the subscriber item, the pointer from the chat and the cell's count are removed in one transaction ([chapter 05](05-the-bot-the-web-page-and-privacy.md)). But an alert travels in two stages ([chapter 04](04-the-pipeline-and-the-ledger.md)). The matcher finds the subscribers and puts one job per person on the notification queue. The job carries what the notifier needs (the chat id, the language, the distance), so that the notifier can send without looking the subscriber up. A job made before `/stop` and taken from the queue after it was therefore sent. Nothing between the two stages asked whether the person still wanted alerts.

**How it was found.** By the writer of chapters 05 to 07, reading the code to teach what `/stop` deletes. The test of INV-7 at the time, `test_t_unsub_1_stop_deletes_the_record_immediately` in `tests/invariants/test_privacy.py`, checked that the record was gone and that the next event in that place alerted nobody. It never had a job waiting on the queue at the moment of `/stop`. Its docstring also said "after /stop nothing about the subscriber is left", which was not true either (D-21, below).

**Why it mattered.** Moments earlier the person was told "You are unsubscribed and your location has been deleted." (`stopped` in `src/hazards/templates/en.py`), and then an alert arrives. In the reproduction for this chapter (below), the alert that arrived ends with the line "Send /stop to unsubscribe." Usually a job waits on the queue for seconds. But the wait is longest in exactly the events that reach many people: D-02 estimates that an alert to 5,000 subscribers takes about forty minutes to drain, and a job may wait up to three hours (`JOB_MAX_QUEUE_HOURS`) before the notifier drops it as expired. Someone who sends `/stop` in the middle of a large alert, perhaps because of it, could still receive it.

**The fix.** The notifier asks, immediately before every send, whether the chat is still subscribed. The new method `is_subscribed` in `src/hazards/common/dynamo.py` is "One consistent read of the chat's pointer item": a `get_item` on the chat's pointer key with `ConsistentRead=True`, reading only the key (`ProjectionExpression="PK"`), that returns whether the item exists.

`src/hazards/handlers/send_telegram.py`, in `process_job`, after the claim and the expiry check and before the alert is rendered:

```python
    if not deps.repo.is_subscribed(job.chat_id):
        # They sent /stop after this job was queued. /stop means stop.
        deps.repo.finish_delivery(**ledger, status="unsubscribed", now=now)
        log("alert_dropped_unsubscribed", hazard_id=job.event.hazard_id)
        return "done"
```

The pointer is the item `/stop` deletes, so it is the one to read. The read is consistent (certain to see the latest write) because a `/stop` acknowledged a moment ago must already count; an eventually consistent read could still see the pointer. `"unsubscribed"` is a new final status in the ledger, beside `sent`, `undeliverable` and `expired`. The cost is one read of one small item per send, on the subscribers table; since `4e9201b`, D-02 counts it (section 2.10).

The check asks whether the chat is subscribed, not where: a person who moved their place after the job was queued still receives the alert for the old place. And it is made just before the request to Telegram, so a `/stop` that arrives during that one request does not stop that one alert. D-21 has named both edges since `4e9201b`. Nor does the check make `/stop` erase everything. The delivery ledger rows stay for 14 days and the log lines for 7, under an id derived from the chat id, and a job in the notification dead-letter queue keeps the chat id itself for up to 14 days. That is what D-21, new in `abb55c5` and completed in `4e9201b`, sets out (section 5).

**How the fix was proved.** `test_t_unsub_1_an_alert_already_queued_is_not_sent_after_stop` in `tests/invariants/test_privacy.py` subscribes the test chat and a neighbour in Karachi, runs a magnitude 5.4 quake through the matcher so that two jobs wait on the notification queue, and then sends `/stop` from the test chat. When the notifier runs, the stopped chat receives no earthquake alert, the neighbour receives one, both the queue and its dead-letter queue are empty, and the stopped chat's ledger row says `unsubscribed`. Checked for this chapter: with the old `send_telegram.py` put back in a throwaway copy, the test fails, and the stopped chat's messages contain the advisory, ending "Send /stop to unsubscribe." Not proved: the real DynamoDB read, because nothing has been deployed.

**Lesson.** A message on a queue is a snapshot of the moment it was made. Before acting on it, check whatever may have changed since and matters to the action; here, whether the person still wants to hear from you.

#### BUG-017. The API cache policy did not accept compressed encodings

**What went wrong.** [Chapter 06](06-aws-and-the-zero-dollar-design.md) explains the CloudFront distribution in front of the web page and its API. Both of its behaviours say `compress=True`. The `/api/*` behaviour uses a cache policy of its own, `ApiCache` in `infra/stack.py`, so that CloudFront honours the function's `Cache-Control` for five minutes at most. That policy did not enable the gzip and brotli encodings. CloudFront compresses what a cache policy caches only when the policy enables those encodings, whatever the behaviour's own `compress` setting says. So the list of hazards that the map loads would have left CloudFront uncompressed.

That rule is the one fact in these four stories that was not checked in this build. It came from the chapter writer's knowledge of AWS, not from an AWS page read here, and the comment added with the fix repeats it.

**How it was found.** By the writer of chapters 05 to 07, reading `infra/stack.py` to teach the distribution. Nothing during the build could have shown it: the development server, `scripts/dev_server.py`, compresses the API's answers itself whenever the browser accepts gzip.

**Why it mattered.** Measured for this chapter with the development server's data (the saved feed fixtures pushed through the real pipeline, 37 hazards): the answer to `/api/hazards/recent` is 15,478 bytes as the function sends it, and 2,506 bytes after Python's gzip, about a sixth. The page is meant for phones on slow connections. The Lighthouse result in `docs/PROGRESS.md`, a page weight of 148 KiB, was measured against `make web-dev`, "which compresses and caches as CloudFront will", and with the old policy CloudFront would not have. It would not have cost money: the free allowance for CloudFront is 1 TB out a month (`docs/COST_PROOF.md`), and that allowance is itself one of the claims not yet read first-hand (GAP-03).

**The fix.** Two settings on the policy, with the reason beside them.

`infra/stack.py`, in the `ApiCache` cache policy:

```python
            # Without these two, CloudFront does not compress what this policy
            # caches, whatever the behaviour's own compress setting says.
            enable_accept_encoding_gzip=True,
            enable_accept_encoding_brotli=True,
```

**How the fix was proved.** Only the template is proved. `test_api_responses_are_compressed_at_the_edge` in `tests/invariants/test_cost.py` reads the synthesized template and asserts that the policy has `EnableAcceptEncodingGzip` and `EnableAcceptEncodingBrotli` both `True`, and a `MaxTTL` of 300. Checked for this chapter: with the two lines removed in a throwaway copy, the test fails with `assert False is True`, because the template then says false. What CloudFront does with the template, and the rule itself, are unproven until a deploy: the check then is one request to the API that sends `Accept-Encoding: gzip`, and a look at the answer's `Content-Encoding` (GAP-02).

**Lesson.** When a service has two switches for one behaviour, a setting in one place can be quietly overruled by the other. Check both, then check the result on the real service: a template proves what you asked for, not what you will get.

#### BUG-018. A 1,000 km circle at a pole needed more cells than the limit

**What went wrong.** [Chapter 02](02-geohash-and-distance.md) explains the cover, the list of precision-4 cells an event's area touches. `cells_covering_circle` in `src/hazards/common/geohash.py` refuses to list more than `MAX_COVER_CELLS` cells and raises `CoverTooLargeError` instead, as a guard against a corrupt radius. At `047aa1a` the limit was 50,000. Its comment said that the largest circle the event model allows, 1,000 km, needs about 4,300 cells at the equator and about 8,500 at 60 degrees north, and that "a cover beyond the cap means a corrupt radius or polygon, not a real event" (the lines marked `-` below).

A precision-4 cell is a fixed slice of longitude, and lines of longitude meet at the poles. Near a pole the cells are narrow, so a circle needs many more of them, and a circle centred on a pole reaches every longitude. Computed for this chapter with `cells_covering_circle` and the radius the matcher uses (the event's radius plus the 0.8 km rounding allowance), a 1,000 km circle needs 4,288 cells centred on the equator, 8,522 at 60° N, 48,704 at 85° N, 50,290 at 86° N and 53,248 centred on either pole. From about 85.8 degrees to the pole, north or south, the largest radius the event model accepts raised `CoverTooLargeError`. The largest valid event was treated as a corrupt one, which is exactly what the comment said could not happen. The comment's figures were themselves a correction made in `047aa1a` (the first list in section 2.9), and that correction stopped at the latitudes it named.

**How it was found.** By the writer of this chapter, reading the corrected comment again after `047aa1a`: it named the equator and 60 degrees north, and the question left was what the largest circle needs where the cells are narrowest.

**Why it mattered.** In the matcher, `process_event` in `src/hazards/handlers/match_and_dedupe.py` claims the event and then calls `event.affected_cells()`, which is where the error is raised. The message fails, is tried again, and after three receives goes to the dead-letter queue, with nobody alerted. Reproduced for this chapter on an export with the old limit put back: a magnitude 9.8 quake at 89.5° N and one subscriber at 88.0° N, 10.0° E. Each of the three attempts logged `raw_message_failed` with "CoverTooLargeError: circle of 1000.8 km at (89.5, 0.0) is too large", the message ended in the raw dead-letter queue, and no alert was sent. With the limit at 60,000 the same run sends one alert.

To say it plainly: this needs a magnitude of about 9.8 near a pole. A 1,000 km radius needs magnitude 9.77 or more (BUG-014), and its centre must be within about 4.2 degrees of a pole. At the pole itself the limit was already crossed from magnitude 9.70, a radius of 937 km. The largest quake ever recorded was 9.5 (the comment in `src/hazards/common/config.py`), and GDACS circles are at most 300 km (`GDACS_RADIUS_KM`). The dead-letter alarm would at least have told you. So the practical risk was close to nothing. It was worth fixing because the guard made a promise the code did not keep, the same kind of fault as BUG-014 one commit earlier, and a guard that is wrong at the extreme is wrong exactly when the extreme comes.

**The fix.** A higher limit, and a comment that covers the whole Earth.

`src/hazards/common/geohash.py` (`git show abb55c5`):

```diff
 # Refuse to enumerate covers bigger than this. The largest circle the event
 # model allows (1,000 km) needs about 4,300 cells at the equator and about
-# 8,500 at 60 degrees north; a cover beyond the cap means a corrupt radius or
-# polygon, not a real event.
-MAX_COVER_CELLS = 50_000
+# 8,500 at 60 degrees north. Centred on a pole it reaches every longitude and
+# needs about 53,000, which is the largest cover a valid event can have. A
+# cover beyond the cap means a corrupt radius or polygon, not a real event.
+MAX_COVER_CELLS = 60_000
```

**How the fix was proved.** `test_the_largest_valid_event_can_be_covered_anywhere_on_earth` in `tests/unit/test_geo.py` covers a circle of `1000.0 + ROUNDING_SLACK_KM` centred at latitudes 0, 60, 85, 90 and -90, and asserts that the largest cover is within `MAX_COVER_CELLS` and that the two poles need the same number, more than 60 degrees, which needs more than the equator. Its last two lines check that the guard still guards: `geohash.cells_covering_circle(90.0, 0.0, 1300.0)` must raise `CoverTooLargeError`. Checked for this chapter: with the limit set back to 50,000 in a throwaway copy, the test fails with `CoverTooLargeError: circle of 1000.8 km at (90.0, 0.0) is too large`.

**Lesson.** A limit that guards against bad data must sit above the largest good data, everywhere good data can occur. Work the extreme out over the whole domain, here the whole Earth with its poles, and not only over the examples in a comment.

### 2.9 Smaller things the two reviews found

None of these changed whether a subscriber is alerted in an ordinary case, so they are listed without full stories.

**Found while writing the chapters, fixed in `047aa1a`.** These came out of the reading by the writers of chapters 02 and 08.

- **A test with the wrong expected value.** `test_haversine_known_distances` pinned Karachi to Islamabad at 1143.6 km with a tolerance of 1 km. The function gives 1142.74. The tolerance was wide enough to let the wrong figure pass. The test now expects 1142.74 within 0.01.
- **Two comments with wrong figures.** A test comment gave a cell near the Hindu Kush as about 690 km²; at that latitude it is about 614. The comment on `MAX_COVER_CELLS` spoke of a largest circle of 500 km and about 1,400 cells; the model allows 1,000 km, which needs about 4,300 cells at the equator and about 8,500 at 60 degrees north. The correction stopped there, short of the poles, which is where BUG-018 was.
- **A helper nothing called.** `neighbours_within` in `geohash.py` was removed.
- **The poller's timeout comment.** It now states its assumption: 140 seconds is the worst case for up to 50 river cells, with one more forecast request per further 50, and a run that is cut off loses nothing because profiles are saved one by one.
- **Two distances in `docs/DECISIONS.md`.** D-11 gave Chitral and Peshawar as 130 and 300 km from the Gate B earthquake. From the coordinates the test uses they are 116 and 282 (section 3.2).
- **The poles.** The generated latitudes in the geo property tests stopped at 89.9 degrees. They now reach 90, and `test_circles_at_the_exact_poles_are_covered` was added. No failure at the poles was recorded.

**Found in the second read, fixed in `abb55c5`.** These came from the same reading as BUG-015 to BUG-018.

- **A revision inside one tier never reached the map.** When a known event came back at a tier already fanned out, `claim_event` in `src/hazards/common/dynamo.py` answered `"duplicate"` and wrote nothing except, when it was close, a later expiry. So a quake revised from 5.6 to 5.9, both watch, stayed on the public map as "M 5.6". Staying silent is right for alerts (INV-4: the same tier does not alert twice); keeping the old figure on the map is not. `claim_event` now calls `_refresh_event`, which updates the title, the figures (`metrics_json`) and the place when the title or the figures changed, and pushes the expiry out when it is close; a re-poll with nothing new writes nothing. The extended `test_t_dedupe_2_a_revision_inside_the_same_tier_is_silent` in `tests/invariants/test_dedupe.py` checks that the stored title becomes "M 5.9 - test earthquake" and that the figures say 5.9. Checked for this chapter: with the refresh turned off in a throwaway copy, the test fails on the title. Two limits of the fix were also found while checking it, and both are fixed in `4e9201b` (section 2.10). The test's last check, that a re-poll with nothing new writes nothing, compared the table's item count, which an update does not change: with the refresh made to write every time, the test still passed. And the refresh did not touch the radius. A quake revised from 6.5 to 7.5, both warning, was stored as "M 7.5" with the 39.4 km radius that 6.5 gives, where 7.5 gives 105.9 km, so the map drew the smaller circle; and nobody between those two distances was alerted, because the tier did not change. That second limit is BUG-019.
- **The 2022 Sukkur maximum had the wrong date.** D-10 in `docs/DECISIONS.md` and `docs/API_NOTES.md` dated the model's 2022 peak at Sukkur to 28 August, and section 3.1 of this chapter repeated it. The fixture `tests/fixtures/flood/sukkur_history_1984_2025.json` has the year's largest value, 13,613 m³/s, on 7 July; 28 August, at the height of the floods, has 13,396. Both documents now give both dates. The finding of section 3.1 stands either way: both values are below the 2-year level of 15,985.
- **One ledger write per alert, in fact two.** D-02 and `docs/adr/0002-claim-send-record.md` said that every alert costs one write to `Deliveries`. The notifier makes two, the claim and then the outcome ([chapter 04](04-the-pipeline-and-the-ledger.md)). At the table's 4 write units that halves the steady pace of a large alert, to about 2 alerts a second once the burst allowance is spent. D-02 now estimates about four minutes for 1,000 subscribers and about forty for 5,000, and says that none of it is measured.
- **The LambdaErrors alarm's description.** It said "A function failed three times within fifteen minutes." The alarm in `infra/alarms.py` adds up the errors of all functions in five-minute periods and fires when any one period reaches three (`threshold=3`, `evaluation_periods=3`, `datapoints_to_alarm=1`). The description became "Three or more function errors within five minutes.", and the table in `docs/runbook.md` says "Three or more function errors, all functions together, inside one five-minute period". The new description was still loose, and `4e9201b` corrected it again (section 2.10).
- **The redrive had no test.** `redrive` in `src/hazards/handlers/dlq_redrive.py`, the function behind `make redrive`, was never called by a test. `test_redrive_starts_a_move_for_each_dead_letter_queue` in `tests/invariants/test_dlq.py` checks that it starts one message move per dead-letter queue with no destination, so that SQS returns each message to the queue it came from. The test uses a recording stand-in for SQS; no move has run on AWS.
- **The test tables were more generous than the deployed index.** The public map reads the `RecentEvents` index, which in `infra/stack.py` carries 13 named attributes. The test tables in `tests/support.py` projected `ALL`, so a field the map started to read but the index did not carry would have passed every test and been missing in production. Both now use one tuple, `RECENT_INDEX_ATTRIBUTES` in `src/hazards/common/dynamo.py`, and `test_the_index_carries_every_field_the_public_feed_reads` in `tests/invariants/test_cost.py` checks the template against it.
- **Two timeouts tied only by a comment.** A delivery claim goes stale after 120 seconds (`DELIVERY_CLAIM_STALE_SECONDS` in `src/hazards/common/config.py`), and the comment there says this must stay below the notification queue's visibility timeout, 180 seconds, so that a redelivered job always finds a crashed run's claim stale. If the order were reversed, the retry would find the dead run's claim still fresh and give up, three times, into the dead-letter queue. Nothing checked it. `test_a_redelivered_job_always_finds_an_abandoned_claim_stale` in `tests/invariants/test_cost.py` now reads both numbers, the stale time from the configuration and the timeout from the template, and also checks that the timeout is at least six times the notifier's and that one slow send fits inside the notifier's time.
- **A log line that could quote a person.** When the webhook failed on an update from Telegram, `telegram_update_failed` in `src/hazards/handlers/subscription_api.py` logged the exception as its type and its message. A message can quote what the person typed or shared, and log lines are kept for 7 days (D-21). It now logs the type only. `job_failed` in the notifier and `raw_message_failed` in the matcher still log the message; they handle jobs and events, not what a person sends.

The same commit also corrected figures in comments and documents (a queue trigger polls an idle queue about 670,000 times a month, not 648,000; the functions have 256 MB, not 128; USGS publishes a quake 12 to 20 minutes after it happens, not 10 to 20), and made `make web` refuse to run without `BOT_USERNAME`.

### 2.10 Found by reproducing a fix, fixed in 4e9201b

The last commit came the next day. Checking the stories of section 2.9 meant running their fixes again, and one of them, the in-tier refresh, did not hold up once it was given larger numbers than its own test used. That is BUG-019. The same final read found the smaller things listed after it. Its commit message lists them: "Also from the final read of the code: a test that could not detect the write it was meant to forbid now counts the writes; two docstrings and a rounding comment are corrected; D-02 counts the read per alert; D-21 lists every ledger row, the dead-letter queue and two edges of /stop; GAP-18 records the polygon cover limit; the runbook names every way into the notification DLQ."

#### BUG-019. A revision that widened the circle inside one tier never matched again

**What went wrong.** [Chapter 04](04-the-pipeline-and-the-ledger.md) explains `claim_event` in `src/hazards/common/dynamo.py`: the events table keeps one version item per hazard and tier, the first sight of a tier fans out, and a tier already fanned out answers `"duplicate"`, which the matcher drops. The tier was the whole key. For an earthquake, both the tier and the circle come from the magnitude: the tier from `QUAKE_TIERS` and the radius from `quake_radius_km`, both in `src/hazards/common/config.py`. The warning tier starts at magnitude 6.5 and has no upper end, so inside that one tier the radius runs from 39.4 km at 6.5 through 64.6 km at 7.0, 105.9 km at 7.5 and 173.8 km at 8.0, up to the 1,000 km cap. A revision from 6.5 to 7.5 is the same hazard at the same tier, so it was a `"duplicate"`, and nobody was matched against the larger circle.

`src/hazards/common/dynamo.py` at `abb55c5`, in `claim_event`:

```python
            self._refresh_event(pk, tier, current, event, now, ttl)
            return "duplicate"
```

`_refresh_event` was new in `abb55c5` (section 2.9): it brought the stored title and figures up to date for the map. It did not touch the circle, and its answer was always `"duplicate"`.

**How it was found.** By the writer of this chapter, reproducing the in-tier refresh of `abb55c5` to check the story told about it. The test that came with the refresh revises a quake from 5.6 to 5.9, and both have the minimum radius of 30 km, so the circle could not change in that test. Run with a larger revision on an export of `abb55c5`: a quake at 30.0° N, 70.0° E and three subscribers due east of it at 20, 70 and 150 km. At magnitude 6.5 (warning, 39.4 km) the subscriber at 20 km was alerted. The same quake revised to 7.5 was answered `"duplicate"`; the stored item then read "M 7.5 - test earthquake" with a radius of 39.4 km, and the subscriber at 70 km, well inside the 105.9 km circle of a 7.5, received nothing. Anyone between 39 and 106 km from such a quake would never have been alerted, because the tier did not change. The finding was first written up in section 2.9 as a limit of the refresh, and passed on. The message of `4e9201b` says "The chapter 08 writer found it by reproducing the in-tier refresh."

**Why it mattered.** The people missed would have been exactly those the revision had just placed inside the danger area. The 105.9 km circle covers about seven times the area of the 39.4 km one, so most of the ground inside the revised circle lay in the ring that was never matched. D-15 in `docs/DECISIONS.md` says that a quake's "magnitude is revised for hours or days", and the USGS query asks for every event updated in the last 30 minutes so that revisions are seen at all. The plan's own rule for deduplication is that "duplicates are dropped silently while major escalations still alert people in danger" (`docs/PLAN.md`). Inside the top tier, an escalation was dropped as a duplicate. Nothing would have reported it: `process_event` in `src/hazards/handlers/match_and_dedupe.py` returns at once for a duplicate, before any log line or metric. And the public map drew the old, smaller circle under the new figure. No real USGS revision of this kind has gone through the system; the reproduction used the test helper `quake` in `tests/support.py`.

**The fix.** `claim_event` has a fifth answer, `"widened"`. Its docstring: "this tier was fanned out, but the revision covers ground the first one did not (a larger radius, a moved centre): fan out again, so the people newly inside are alerted; the ledger skips everyone else". `_refresh_event` now returns `True` when the revision widened the area, and `claim_event` then answers `"widened"` where it used to answer `"duplicate"`. The test for a widening is `_area_widened`, in the same file. Its docstring states the geometry: "For two circles on the sphere, the new one lies inside the old one when the distance between the centres plus the new radius is at most the old radius. Anything else may expose someone new." The body:

```python
    if event.cells is not None or event.polygon is not None:
        return False
    old_radius = float(current.get("radius_km", 0.0))
    shift = haversine_km(
        float(current.get("lat", event.lat)),
        float(current.get("lon", event.lon)),
        event.lat,
        event.lon,
    )
    return shift + event.radius_km > old_radius + 1e-6
```

Take the example: the centre has not moved, so the shift is 0, and 0 + 105.9 is more than 39.4, so the circle widened. Back down to 6.8 (53.0 km, still a warning) it is 0 + 53.0 against 105.9: inside, not widened. A centre that moves while the radius stays the same always counts as widened, because the moved circle reaches ground on its far side that the old one did not. The rule is about circles from any feed, so a GDACS event whose point moves at the same alert level is matched again as well. Weather and flood events are defined by cells, and the docstring holds that a polygon keeps its area for a given id, so neither ever widens. The `1e-6` absorbs floating-point noise, so that a re-poll of the same circle is not taken for a widening.

Inside `_refresh_event`, the revised circle is stored whenever it moved or changed size, and a widening also puts the event back to `"matching"`:

```python
        widened = _area_widened(current, event)
        if widened or _area_moved(current, event):
            sets += ["lat = :lat", "lon = :lon", "radius_km = :radius"]
            values |= {":lat": event.lat, ":lon": event.lon, ":radius": event.radius_km}
        if widened:
            # Back to "matching" in the same write, so that a matcher which
            # dies before it has queued every new job is repeated ("resume")
            # instead of finding the wider circle stored and stopping.
            sets.append("#status = :matching")
            names["#status"] = "status"
            values[":matching"] = "matching"
```

The order matters. Were the wider circle stored first and the status reset afterwards, a matcher that died in between would leave a stored circle that already equals the revision and a status of `"fanned_out"`; the retry would find nothing widened and answer `"duplicate"`, and the people in the ring would be lost again. With both in one write, the retry finds `"matching"` and answers `"resume"`.

In the matcher, a widening is handled like a resumed fan-out. The comment in `process_event` in `src/hazards/handlers/match_and_dedupe.py` says so: `"widened" goes on like "resume": everyone inside the new area is matched again, and the delivery ledger drops those who were already told.` So everyone inside the 105.9 km circle gets a job, and the notifier's claim in the delivery ledger answers `"duplicate"` for each person already told for this hazard and tier ([chapter 04](04-the-pipeline-and-the-ledger.md)). INV-4 holds exactly as before: the same hazard and tier never reaches the same subscriber twice. What changed is that a revision inside a tier is no longer always silent. It is silent for everyone already told. The cost is a job on the notification queue, and a refused claim, for each person already told. The six-hour rule of D-15 still applies after the claim: a widening more than six hours after the quake is stored for the map and alerts nobody. D-15 has a new paragraph, "A revision that widens the circle", which says so.

**How the fix was proved.** Two new tests in `tests/invariants/test_dedupe.py`. `test_a_revision_that_widens_the_circle_alerts_the_people_newly_inside` is the reproduction above as a test: it asserts the radii 39.4 and 105.9, places subscribers 301, 302 and 303 at 20, 70 and 150 km, and expects alert counts of `[1, 0, 0]` after the 6.5, `[1, 1, 0]` after the 7.5 (with "7.5" in subscriber 302's alert), the same after two more polls of the 7.5, a stored radius of 105.9, and still `[1, 1, 0]` after a revision back down to 6.8. `test_a_widening_that_crashes_half_way_is_resumed` calls `claim_event` with the revision, gets `"widened"`, then stops as if the matcher had died; the next claim must answer `"resume"`, and the subscriber in the ring then receives exactly one alert. Checked for this chapter on `git archive` exports of both commits in a scratch folder. With the new test file copied into the export of `abb55c5`, the file gives 2 failed and 10 passed: the first test fails with `assert [1, 0, 0] == [1, 1, 0]` (subscriber 302 got nothing), the second with `assert 'duplicate' == 'widened'`. On the export of `4e9201b` all 12 pass, and so do all 187 tests. At `4e9201b` the six-hour rule after a widening had no test of its own (one came in `23fd2cd`, at the end of this section), so it was run by hand on the `4e9201b` export: with the 7.5 arriving seven hours after a 6.5 issued at the start, the stored radius became 105.9 km and the subscriber at 70 km received nothing. Not proved: anything about USGS's real revisions, and the real DynamoDB write, because nothing has been deployed.

**Lesson.** A deduplication key is a summary, and what the summary leaves out can change while the key stands still. Here the tier stood for "how bad", and the area, which decides who is in danger, could grow inside it. For every key that decides "already done", list what else can change under it and decide for each whether it should reopen the work. And reproduce a fix with your own numbers, not only with its test's: a test of 5.6 against 5.9 could not move a circle that starts at the 30 km minimum.

#### Smaller things fixed in the same commit

- **A test that could not fail.** Found separately by the writers of chapters 04, 05 and 08. The last check in `test_t_dedupe_2_a_revision_inside_the_same_tier_is_silent`, "a re-poll with nothing new writes nothing", compared the events table's `ItemCount` before and after. An update changes an item in place and leaves the count as it was, so the check passed whatever the code wrote. It now wraps `update_item`, records every call, and asserts `writes == []`. Checked for this chapter on exports, with the expiry write in `_refresh_event` forced to happen on every call: the old check still passes, and the new one fails with `assert ['SET #ttl = :ttl'] == []`.
- **Two docstrings.** The module docstring of `src/hazards/handlers/send_telegram.py` gave the notifier three steps, Claim, Send and Record, and left out the check between them. It now has four: "**Check** that the job is still worth sending: not older than its deadline, and the chat still subscribed. If not, the outcome is recorded (`expired`, `unsubscribed`) and nothing is sent." And `NotificationJob` in `src/hazards/common/models.py` said that "the notifier never reads the events or subscribers tables", which stopped being true with BUG-016's fix. It now says the notifier "never reads the events table. It reads one thing from the subscribers table: whether the chat is still subscribed (D-21)."
- **The rounding comment gave the wrong cause.** Found by the writer of [chapter 05](05-the-bot-the-web-page-and-privacy.md). `roundCoordinate` in `web/lib.js` said that "An exact half rounds up here and to the nearest even digit in Python.", and the docstring of the first test in `tests/unit/test_web.py` said the same in other words. But 24.865 is not an exact half once it is stored: as a binary float it is 24.864999999999998436805981327779591083526611328125. Python's `round` rounds that stored value, down, to 24.86. JavaScript first multiplies by 100, the product rounds to exactly 2486.5, and `Math.round` rounds that up, to 24.87. (Both figures were computed for this chapter, in Python and in Node.) The comment now says this. The code and the test that pins the behaviour did not change.
- **The alarm description, a second time.** `abb55c5` had changed the `LambdaErrors` description to "Three or more function errors within five minutes." (the second list in section 2.9). That still reads as any five minutes, while the alarm counts per fixed five-minute period, so three errors that straddle two periods do not fire it ([chapter 06](06-aws-and-the-zero-dollar-design.md)). `infra/alarms.py` now says "Three or more function errors inside one five-minute period."
- **D-02 counts the read per alert.** D-02 counted the two ledger writes per alert but not the consistent read of `Subscribers` that BUG-016's fix added. It now ends: "Each alert also costs one strongly consistent read of `Subscribers` (the check that the chat is still subscribed, D-21): one read unit for an item this small. At about 2 alerts a second that is well inside the table's 7."
- **D-21 lists every ledger row and the dead-letter queue.** D-21 spoke of "One row per alert delivered". The notifier writes a row for every alert it handles: sent, refused by Telegram, expired, or dropped after `/stop`, that last row written by the drop itself. D-21 now says so, and adds a line it did not have: the notification dead-letter queue keeps a job that failed three times, with "the chat id, the cell, the distance and the alert", for 14 days. It also names two edges of the `/stop` check: a `/stop` that arrives during the one request to Telegram does not stop that alert, and the check asks whether the chat is subscribed, not where.
- **The runbook names every way into the notification dead-letter queue.** Section 5 of `docs/runbook.md` said "A job Telegram rejected three times, or three rate-limit rounds in a row." It now adds a throttled claim (`job_failed`) and a batch that ran out of time (`batch_out_of_time`), and points at GAP-16.
- **The cover limit, and GAP-18.** The comment above `MAX_COVER_CELLS` in `src/hazards/common/geohash.py` said that about 53,000 cells "is the largest cover a valid event can have", and that a larger one "means a corrupt radius or polygon". That is true of circles only. It now calls 53,000 "the largest cover of any valid circle" and adds: "A polygon has no size limit of its own, so a very large real one could reach the cap (GAP-18)." GAP-18 is new in `docs/PROGRESS.md` (section 4).

#### Loose ends closed in 23fd2cd

The final reports on `4e9201b` named four things that fix still lacked. None changed who is alerted; all four are closed.

- **A moving cyclone was untested and undescribed.** `_area_widened` counts a moved centre as widening, and a GDACS item carries its latest position. So a cyclone reported further along its path at the same level is matched again, and the people its 300 km circle newly reaches are told. That is the wanted behaviour, but D-07 described only a fixed point and no test used a GDACS event. D-07 now has a paragraph, "A moving cyclone", and `test_a_moving_cyclone_alerts_the_people_newly_in_its_path` moves one 250 km north: the subscriber behind it is told once, the one ahead is told when it moves, and a repeat of the same report tells nobody.
- **The six-hour rule for a widening was checked only by hand.** `test_a_widening_after_six_hours_is_stored_but_alerts_nobody` now holds it.
- **`matched_count` shrank.** `mark_fanned_out` replaced the count on every fan-out, so a widening kept only its own round, and the six-hour path wrote 0 over a tier that had alerted people. It now adds up (`ADD matched_count :n`). Nothing reads the number.
- **Two wording slips.** A test docstring said "The second test below pins it" about the last test in the file, and that test was named for a "half way value", although 24.865 is stored a hair below the half; both are corrected, and the test is now `test_a_value_near_a_half_still_reads_back_as_what_the_page_chose`. Section 4 of the runbook still described the `DeadLetters` alarm as "A message failed three times"; it now adds a notification job handed back three times without being tried.

### 2.11 The bugs at a glance

| ID | Bug | Found by | Fixed in | Reached the repository |
|---|---|---|---|---|
| BUG-001 | Cell index by floor arithmetic disagreed with the encoder at a boundary | A property test | eb8fe0f | No |
| BUG-002 | The weather adapter counted a request the budget had refused | Re-reading the function | eb8fe0f | No |
| BUG-003 | Floods named by ISO week alerted again each Monday | The Gate B replay of 2010 | 8b6122c | Yes, in eb8fe0f |
| BUG-006 | The format test compared an escaped link with the raw one | The test's first run | 8b6122c | No |
| BUG-012 | Five profiles per poll on an undercounted cost (104, really 149) | Not recorded; traced in the diff for this chapter | 8b6122c | Yes, in eb8fe0f |
| BUG-004 | The template audit failed on the real `cdk synth` output | Running `make synth` | 62a99ec | No |
| BUG-005 | A budget threshold of 0.01, below the minimum of 0.1 | A synthesis warning | 62a99ec | No |
| BUG-010 | `{"feeds": []}` polled every feed; an unknown name failed the run | Writing the drill command | 62a99ec | The `or` line yes, in eb8fe0f and 8b6122c |
| BUG-007 | A Leaflet tooltip would parse feed text as HTML | Review of feed text reaching the page | 9632248 | The tooltip no; an untrue comment yes, until 047aa1a |
| BUG-008 | Dates and coordinates reordered in right-to-left text | A screenshot | 9632248 | No |
| BUG-009 | A lint failure passed a check that ran through a pipe | The linter's own output, after the commit | 5a4bb11 | Yes, in 9632248 (eb8fe0f and 8b6122c also fail lint, from before the gate) |
| BUG-011 | Ten slow sends could outlast the notifier's 30 seconds | Review of what the tests do not exercise | 1f9b81d | Yes, in every earlier commit |
| BUG-013 | Rounding could take a subscriber out of a polygon | Writing chapter 02 | 047aa1a | Yes, in every earlier commit (latent) |
| BUG-014 | A quake radius above 1,000 km failed validation | Writing chapter 02 | 047aa1a | Yes, in every earlier commit |
| BUG-015 | The GDACS bookmark was saved before its events were enqueued | Writing chapters 03 and 04 | abb55c5 | Yes, in every earlier commit |
| BUG-016 | An alert already queued was still sent after /stop | Writing chapters 05 to 07 | abb55c5 | Yes, in every earlier commit |
| BUG-017 | The API cache policy did not accept compressed encodings | Writing chapters 05 to 07 | abb55c5 | Yes, from 62a99ec |
| BUG-018 | A 1,000 km circle at a pole needed more cells than the limit | Writing chapter 08 | abb55c5 | Yes, in every earlier commit (latent) |
| BUG-019 | A revision that widened the circle inside one tier never matched again | Reproducing the in-tier refresh for chapter 08 | 4e9201b | Yes, in every earlier commit |

## 3. Findings that are not bugs

A bug is the code doing something other than what was intended. The findings in this section are different: the code does what the plan says, and the plan, or the data behind it, turns out not to do what the plan hoped. Hiding them by tuning numbers until a test passes would have been the real defect. They are pinned by tests instead, so they cannot be forgotten, and passed to you as decisions (section 5).

### 3.1 Gate B: the 2022 flood is small in the flood model (D-10)

The plan's Gate B asks for a replay of "the 2022 Pakistan Indus flood discharge", and the flood feed exists to fix what the plan calls the riverine flood blind spot. In the data the feed uses (the GloFAS model, served by Open-Meteo), 2022 is not an extreme year:

| Place | Peak in 2022 | 2-year level | 20-year level | Result of the replay |
|---|---|---|---|---|
| Indus at Sukkur | 13,613 m³/s on 2022-07-07 (13,396 on 2022-08-28, at the height of the floods) | 15,985 | 25,726 | no alert |
| Kabul River at Nowshera | 1,591 m³/s on 2022-08-30 | 1,545 | 2,726 | one advisory |

The year the model sees as extreme is 2010, with 30,478 m³/s at Sukkur. That is why the tier-by-tier replay in BUG-003 uses 2010: it sends an advisory thirteen days before the peak and an emergency seven days before it.

`docs/DECISIONS.md` gives a likely reason, and marks it as from memory and not checked: the 2022 disaster in Sindh came mostly from weeks of rain and from hill torrents, not from a record flow in the Indus itself. The rain feed would not have filled the gap. In the saved weather data, the model gives Karachi 11.9 mm for a day in August 2020 on which far more than 200 mm were reported (again from memory). Model rainfall at one point misses extremes.

Two tests pin the result: `test_gate_b_2022_flood_as_the_model_saw_it_at_sukkur_sends_nothing` and `test_gate_b_2022_kabul_river_at_nowshera_is_an_advisory_only` in `tests/integration/test_gate_b_drill.py`. The thresholds were not tuned to make 2022 fire.

> **Docs and code differ.** The plan's Gate B replays the 2022 Indus flood and expects it to alert and to upgrade. The code replays 2022 as the model saw it (silence at Sukkur, one advisory at Nowshera) and proves the severity upgrade on the 2010 flood instead (D-10). `docs/PROGRESS.md` records Gate B as "passed with two findings".

### 3.2 Gate B: the plan's earthquake radius reaches no town (D-11)

The plan's radius formula is `R = max(30, 10^(0.43 M - 1.2))` km, and `quake_radius_km` in `src/hazards/common/config.py` implements it as written. Worked out, it gives 30 km up to magnitude 6.2, 43 km at 6.6, 65 km at 7.0 and 129 km at 7.7.

The Gate B earthquake is the real magnitude 6.0 in the Hindu Kush on 2023-01-05, 203 km deep. The replay alerts all 36 test subscribers within 30 km and nobody else, which is what the formula asks for. But the nearest town, Jurm, is 44 km away. Chitral and Peshawar, where such quakes are felt, are 116 and 282 km away. The replay (`test_gate_b_hindu_kush_m6_matches_everyone_inside_the_radius`) places a subscriber in each of the three and asserts that none of them receives anything, under the comment "Finding D-11: the towns that felt it are outside the plan's 30 km."

The formula also takes no account of depth. Whether an alert should reach the people who feel a quake, or only those near its centre, is a question about what the product is for. No amount of code settles it.

### 3.3 What the live API spike overturned

Task P0-03 of the plan was to call the real feeds before building on them. That was done on 2026-12-02 and written up in `docs/API_NOTES.md`. Six things the plan assumed turned out to be different:

| Feed | The plan said | What was found | Consequence |
|---|---|---|---|
| USGS | Query the past hour | Magnitudes are revised for days, and ids change. A query for the last hour returned 0 events at a moment when a query by update time returned 59 | Query by update time and keep the old ids as aliases (D-15) |
| GDACS | Use the JSON search API | It took 30 to 90 seconds per call and answered with empty 204s, 400s and timeouts | Read the RSS feed, which answers in about a second (D-06) |
| GDACS | Match a polygon or radius | The feed has one point per event. Its bounding box is always the point plus and minus four degrees | A radius per hazard type (D-07) |
| Open-Meteo | 10,000 calls a day | The limit is per IP address, and calls are weighted by days and variables | A 429 can be caused by somebody else (D-20) |
| Open-Meteo Flood | Compare with return-period thresholds | The API returns discharge and nothing else | The levels are computed here from the model's history (D-08) |
| Open-Meteo Flood | Query the cell | A cell's centre is usually not on the river: of nine points around Sukkur, four read 0.0 | A one-time search for the river in each cell (D-08) |

[Chapter 03](03-the-feeds.md) teaches what was built in each case. The point for this chapter is the order of events. All six were found by a few read-only calls on the first day, before any code depended on the plan's version. Had the adapters been written from the plan and tested against invented responses, each row would have become a bug found after deploy. One row is still not closed by evidence. The weather forecast endpoint answered once and then refused the build container for the rest of the day, so there is no saved forecast response (GAP-01). The weather tests use responses from the archive endpoint, which has the same shape.

## 4. Known gaps

A gap is not a bug. It is something the system does not do, or something that is not yet proved, written down so that nobody mistakes it for done. These are the eighteen in `docs/PROGRESS.md`, as that file lists them, each with what closes it. GAP-15 to GAP-17 were added in `abb55c5`, and GAP-18 in `4e9201b`.

| ID | Gap | Closes when |
|---|---|---|
| GAP-01 | No saved response from the weather forecast endpoint. The shared address of the build container was rate-limited. The tests use the archive endpoint, which has the same shape | The owner captures one from the Mac (`docs/API_NOTES.md`) |
| GAP-02 | Nothing deployed; nothing sent to Telegram. IAM, the arm64 package, the CloudFront signature and Telegram's real answers are unproven | Runbook section 1, step 9 |
| GAP-03 | The AWS allowances in `docs/COST_PROOF.md` were not read first-hand | The owner ticks the table in part 2 of that file |
| GAP-04 | The flood model underestimates the 2022 flood; model rain misses extremes | Owner decision D-10 |
| GAP-05 | Earthquake radius of 30 km at magnitude 6 | Owner decision D-11 |
| GAP-06 | The Urdu wording was not reviewed by a native reader | Owner decision D-12 |
| GAP-07 | Times in alerts are UTC, not local time | A time zone per subscriber, or per cell |
| GAP-08 | A severe earthquake can alert twice: once from USGS, once from GDACS (Orange or Red) | Cross-source matching by time and place |
| GAP-09 | GDACS footprints are circles; cyclone tracks are not used | Polygons from the GDACS geometry API (D-07) |
| GAP-10 | No real GDACS volcano item was available to test against | One appears in the feed |
| GAP-11 | A cell's flood profile is never refreshed, and a cell judged to have no river is never looked at again | A yearly re-profile |
| GAP-12 | A subscriber watches one place | More than one subscription per chat |
| GAP-13 | Open-Meteo 429s caused by other users of Lambda's shared addresses | Measured at Gate C (D-20) |
| GAP-14 | The public webhook URL can be called by anyone who learns it. Such calls are refused but still count as invocations | Rotate the URL by redeploying the function; the budgets alert on the first cent |
| GAP-15 | The 8,000-call budget has a ceiling nobody chose. Each river cell costs 56 calls a day (48 weather polls and 8 flood polls), each other cell 48, so the breaker starts refusing the day's last polls at about 140 cells. The plan speaks of 35 to 40 | Slower polling per cell, or Open-Meteo's paid plan, when the cell count nears 100 |
| GAP-16 | Three rounds in which Telegram rate-limits, DynamoDB throttles a claim, or the notifier runs out of time, put jobs that were never tried into the dead-letter queue. A redrive only helps within the three hours a job stays valid. Telegram's `retry_after` is logged but not used | Delay the retry by `retry_after`, and do not count an untried job as a failed receive |
| GAP-17 | The matcher reads subscribers with eventual consistency. Someone who subscribed a moment before an event is matched can miss that one event | Accepted. A consistent read would double the read cost of every match |
| GAP-18 | A large polygon can exceed the cover limit (60,000 cells) and be treated as corrupt; the polygon cover also refuses on its bounding box alone, where the circle cover allows four times as many candidates. No feed sends polygons yet (D-07) | Before GDACS footprints are used (GAP-09), size the polygon limit from real footprints |

It helps to sort them by who can close them.

**Only you can close these.** GAP-01 needs one request from a machine whose address is not rate-limited. GAP-02 is the first deploy: step 9 of the runbook's first section ends with `make inject-drill` and a test alert on your phone, and until then the permissions, the packaged code, the signed requests between CloudFront and the function, and everything Telegram answers are known only from documentation and fakes. GAP-03 is a table of fourteen claims about AWS's free allowances, each with the page to open; the pricing pages could not be reached from the build environment, and one claim (that index capacity counts against the free 25 units) was found only in an answer on AWS re:Post, with no official sentence behind it. GAP-04, GAP-05, GAP-06 and GAP-13 are the four decisions in section 5.

**More code closes these.** GAP-07, GAP-08, GAP-09, GAP-11 and GAP-12 are features not built, GAP-16 is a retry rule not built, and GAP-18 is a limit to size before polygons arrive. None is scheduled in `docs/PROGRESS.md`. GAP-08 is the one a subscriber would notice soonest: USGS and GDACS give the same earthquake different ids, the ledger sees two hazards, and a severe quake can produce two alerts. GAP-09 depends on the GDACS geometry API, which sits on the same slow host as the JSON API the build abandoned (D-06, D-07). The matcher is ready for it: the polygon cover and the point-in-polygon test are written and tested. GAP-16 is the other side of BUG-011. That fix stops a batch before the notifier runs out of time, but each batch that stops, is rate-limited by Telegram or has a claim throttled by DynamoDB still hands its untried jobs back as failures, and each failure uses one of a job's three receives. Three such rounds put a job that was never tried into the dead-letter queue, and a redrive sends it only within the three hours a job stays valid (`JOB_MAX_QUEUE_HOURS`); after that the notifier records it as expired. Telegram's answer to a rate limit says how long to wait (`retry_after`), and the notifier logs it without using it. GAP-18 is BUG-018's limit seen from the polygon side. `cells_covering_geometry` in `src/hazards/common/geohash.py` refuses as soon as the bounding box of a polygon holds more than `MAX_COVER_CELLS` candidate cells, while `cells_covering_circle` lets the box hold four times that and counts only the cells the circle really touches. A circle can never be larger than 1,000 km, but a polygon has no size limit of its own, so a large real footprint (a cyclone's, say) could be refused as corrupt, and the event would go to the dead-letter queue with nobody alerted. Nothing can trigger it today, because no feed sends polygons (D-07); it has to be settled before GAP-09 is.

**Code or money closes this one.** GAP-15 is a ceiling nobody chose. The breaker of INV-3 stops at 8,000 weighted calls a day, a river cell costs 56 a day and any other cell 48, so at about 140 cells the day's last polls are refused. That is not a fault: the breaker is doing its job. But it means the free design has a size, and `docs/PROGRESS.md` asks for action when the count of cells nears 100: slower polling per cell, which stays at $0.00, or Open-Meteo's paid plan, which does not (D-20).

**The world closes this one.** GAP-10 waits for a volcano to appear in the GDACS feed. Until then volcano items go through the same code path as floods, untested against a real item.

**Accepted.** GAP-17: the matcher reads subscribers with eventual consistency, so someone who subscribed a moment before an event is matched can miss that one event. A consistent read would double the read cost of every match. Compare BUG-016, where the notifier's check is a consistent read: there the read is one small item per send, and the mistake it prevents, an alert after `/stop`, is the worse one.

**Accepted, with a watch on it.** GAP-14 follows from decision D-04: Telegram cannot sign its requests, so the webhook's URL has to be public. It is published nowhere and refuses any request without the secret, but a refused request is still a Lambda invocation. Reserved concurrency would cap that, and decision D-18 explains why it cannot be used on a new account. The budgets from BUG-005 are what would tell you.

## 5. The four decisions waiting for the owner

`docs/DECISIONS.md` lists twenty-one places where the code does something the plan did not say. None is approved yet. Seventeen (D-01 to D-09, D-13 to D-19 and D-21) are choices you can approve or reverse at any time. Four are marked OWNER DECISION and need an answer before a public launch, because each changes what the service promises.

D-21, new in `abb55c5` and completed in `4e9201b`, is not one of the four, but it belongs beside BUG-016. It sets out what `/stop` deletes at once: the subscriber item (place, language, lowest tier), the pointer from the chat and the cell's count, and, since the fix, any alert still waiting on the queue. And it lists what only expires. In `Deliveries`, one row per alert handled, "whether sent, refused by Telegram, expired, or dropped after `/stop` (that last row is written by the drop itself)", for 14 days. In CloudWatch Logs, log lines for 7 days. Both use an id that is the first 16 hex digits of a SHA-256 of `tg:<chat id>` (`subscriber_id_for_chat` in `src/hazards/common/dynamo.py`), never the chat id or a coordinate. That id is not a secret and not anonymous: someone who holds the table and guesses a chat id can compute it. The third line is the one the first version of D-21 left out: the notification dead-letter queue keeps "A job that failed three times: the chat id, the cell, the distance and the alert", for "14 days, or a redrive (a job older than three hours is then recorded as expired, not sent)". That is the only place where a chat id outlives `/stop`. D-21 also names the two edges of the check (BUG-016). If "immediately" in INV-7 must cover the ledger rows as well, D-21 says `/stop` can delete those of the last 14 days, at the cost of one query and some writes per unsubscribe.

**D-10. What to say about floods like 2022.** The flood feed would have said little in 2022 (section 3.1). The code replays it honestly and leaves the thresholds alone. The choice put to you: accept the limit and say so on the site, or add a source that reports a flood as it is seen on the ground. `docs/DECISIONS.md` names the Federal Flood Division's daily bulletin and NDMA advisories as candidates; either would be a new adapter. Closes GAP-04.

**D-11. How far an earthquake alert should reach.** The plan's formula is implemented as written and reaches 30 km at magnitude 6 (section 3.2). If the alert should reach the people who feel the quake, the radius has to be several times larger and should grow with depth. The formula lives in one function, `quake_radius_km`, so the change is small once the decision is made. Closes GAP-05.

**D-12. A native reader for the Urdu.** The Urdu alert texts, bot messages and page texts were written during the build and have not been read by a native speaker. The tests check structure only: the same messages, the same placeholders and the same figures as the English. Read `src/hazards/templates/ur.py` and the `ur` block in `web/app.js` before launch. The safety sentences matter most. Closes GAP-06.

**D-20. Open-Meteo counts calls per IP address.** The system's own breaker stops at 8,000 weighted calls a day, but Lambda functions share their outgoing addresses with other AWS customers, so the free limit can be used up by strangers. The build met this itself: the forecast API refused the build container's second request of the day. A 429 is handled as a skipped cycle and counted in the `FeedFailures` metric, which has an alarm. What is asked of you: watch `FeedFailures` during the Gate C burn-in. If 429s are frequent, the choices are another region, or Open-Meteo's paid plan, which uses a key and is no longer $0.00. The same entry asks you to confirm that a free public alert service counts as non-commercial use under Open-Meteo's terms. Closes GAP-13.

## 6. Lessons that carry over

1. **One rule, one implementation.** The encoder and the cover computed "which cell" in two ways that agree on paper and differ in floating point (BUG-001). The page and the bot avoid the same trap by being tested against each other ([chapter 05](05-the-bot-the-web-page-and-privacy.md)).
2. **Replay real history across real time.** The week-boundary bug (BUG-003) and both Gate B findings (D-10, D-11) came from running saved real data through the whole pipeline with a moving clock. No unit test with a fixed "now" would have shown any of them.
3. **Check the checker.** Three stories are about the checks: a test that compared unlike things (BUG-006), an audit proved on the wrong template (BUG-004), and a lint result lost in a pipe (BUG-009, where measuring every commit found three that fail lint, not one). Section 2.9 adds a test whose tolerance hid a wrong expected value, test tables more generous than the deployed index, and a check that a re-poll "writes nothing" which could not fail, found by three chapter writers separately and fixed in `4e9201b`. A green result is a claim about the check as much as about the code. Break the code on purpose and watch the test fail, as was done for every story in section 2.8.
4. **Test the thing you ship.** The in-process template and the `cdk` template differ by one resource (BUG-004). The fake Telegram and the real one differ by time (BUG-011). The test tables projected every attribute where the deployed index carries 13 (section 2.9). The development server compressed the API's answers and CloudFront would not have (BUG-017). Each stand-in is useful, and each hides exactly the property it does not have.
5. **Time is an input.** Timeouts multiply: ten sends at 8 seconds do not fit in 30 (BUG-011). Write the product down next to the limit.
6. **Absent and empty are different answers.** `or` cannot tell them apart (BUG-010).
7. **Outside text is text.** Escape it where it enters HTML (the alert templates), set it as text where it enters a page (BUG-007), and isolate it where direction matters (BUG-008).
8. **Call the real service before building on a description of it.** Six of the plan's assumptions about the feeds were wrong (section 3.3), and it cost a few read-only requests to learn that on the first day.
9. **Write down a bug that left no trace.** Seven of these nineteen were fixed before their code was committed. Without this chapter the only record of them would be a docstring and a comment or two.
10. **A finding you cannot fix is still a result.** Pin it with a test and hand the decision to the person who owns the product, as with D-10 and D-11. Do not tune a threshold until the drill passes.
11. **Writing the explanation is a review.** Having to state a rule in plain words, and then find the line that keeps it, found two bugs (BUG-013, BUG-014), the trace of a third (BUG-012), a workaround built on a false belief (BUG-007) and the first list in section 2.9, within hours of the build. A second reading of the same code found four more bugs (BUG-015 to BUG-018) and the second list. A third pass, which ran one of those fixes again with larger numbers than its test used, found BUG-019. One reading is not enough.
12. **A rule holds only where it is tested.** "Rounding never removes an alert" was true for circles and untested for polygons (BUG-013). A number or a description in a comment or a document is a claim like any other. Here the wrong ones include a profile's cost (BUG-012), a cell's area, the ledger writes per alert, the alarm's period and the date of the 2022 peak (section 2.9), the comment on the cover limit, wrong once and then corrected only as far as its own examples went (BUG-018) and then once more for polygons (GAP-18), and in `4e9201b` the cause given for a rounding difference, two docstrings that described the notifier as it was before BUG-016, and the alarm's description a second time (section 2.10).
13. **Save a bookmark after the work it marks.** A saved position says "done up to here". Saved before the work is safely done, a single failure is remembered as a success (BUG-015).
14. **A queued message is a snapshot.** Between being queued and being acted on, the world can change. Check what matters at the moment of action: here, whether the person still wants the alert (BUG-016).
15. **Two switches for one behaviour: check both, then the result.** A behaviour said `compress=True`, and a cache policy elsewhere quietly overruled it (BUG-017). A template proves what was asked for; only the real service shows what is done.
16. **Work the extremes out over the whole domain.** BUG-014 and BUG-018 are both the largest earthquake meeting a limit, first in the radius formula and then at a pole. A guard against bad data must sit above every piece of good data, wherever on Earth it can occur.
17. **A key that says "already done" hides whatever it does not contain.** The ledger's key was hazard and tier; the area that decides who is in danger could grow under an unchanged tier (BUG-019). For each such key, list what can change beneath it, and decide which of those changes should reopen the work.

---

## Check your understanding

1. In BUG-001, both formulas give column 512 for longitude 0.0. Why do they disagree for a longitude a hair west of it, and why does the fixed code still add one spare row and column around every candidate range?
2. In the old flood replay (BUG-003), the alert on 2010-07-25 was correct and the one on 2010-07-26 was a bug, although both said EMERGENCY. What is the difference, and where does the system now remember which flood a cell is in?
3. T-FMT-1 failed with "unexplained {'1104310'}" (BUG-006). Two changes would have made it pass. Which one was wrong, and what would it have broken?
4. Why does `scripts/ops.py inject-drill` invoke the poller at all, and what would each of the two faults in BUG-010 have done to a drill?
5. In BUG-011, no alert would have been lost or sent twice. So what was the harm, why did no test catch it, and what about the fix is still unproven?
6. Why are D-10 and D-11 recorded as findings and decisions and not as bugs? What was done in the code so that they cannot be forgotten?
7. BUG-013, BUG-014 and BUG-018 were all latent: no polygon event and no quake of magnitude 9.7 or more has ever gone through the system. Why were they still worth fixing, and what do the three have in common with BUG-001?
8. Sort GAP-01 to GAP-18 into those only the owner can close and those that more code would close. Which do not fit either group, and why?
9. A queue refuses the events of one poll. Before `abb55c5`, why would a quake from USGS have been fetched and enqueued again at the next poll, while a cyclone from GDACS might never have been? What does the fix cost?
10. After BUG-016's fix, what does `/stop` still leave behind, where and for how long? And why does the notifier's check use a consistent read when the matcher's read of subscribers (GAP-17) does not?
11. A quake is reported at magnitude 6.5 and revised to 7.5 an hour later. Before `4e9201b`, who was missed and why did no test notice? After it, who is alerted by the revision, why is nobody alerted twice, and why must the wider circle and the status `"matching"` be written together?

<details>
<summary>Answers</summary>

1. The floor formula adds 180 before dividing, and a number as small as `-3.36e-129` disappears in that addition: the sum is exactly `180.0`, so the result is 512. The encoder compares the longitude with 0.0 directly, finds it smaller, and puts it in column 511. `_bisect_index` in `src/hazards/common/geohash.py` now repeats the encoder's ten halvings, so the two cannot disagree. The spare row and column are a second safeguard against rounding in the other steps (for example the circle's width in degrees); they cost one extra exact test each and cannot add a wrong cell, because every candidate must still pass `_ring_touches_box` or `min_distance_to_box_km` (BUG-001).
2. On 25 July the hazard was the same one that had sent the advisory on 19 July, and its tier had risen, which INV-4 says must alert. On 26 July, a Monday, the ISO week changed, so the id changed and the ledger saw a new hazard at the same tier. The identity is now `flood-<cell>-<day the episode began>`, built in `evaluate` in `src/hazards/feeds/open_meteo_flood.py`. The episode is kept on the cell's index item as `flood_episode` and `flood_seen`, read in `_poll_flood` in `src/hazards/handlers/poll_feeds.py` and written by `set_flood_episode` in `src/hazards/common/dynamo.py`. It ends after seven days without an exceedance (`FLOOD_EPISODE_GAP_DAYS`) (BUG-003).
3. Removing the escaping of the link in the templates would have made the raw link appear in the text and the test pass. It was the wrong change: feed text containing `&` or `<` would then reach Telegram as markup. The right change was in the test: `_numbers_in_body` in `tests/invariants/test_format.py` now decodes the text with `html.unescape` before removing the title and link, so it compares the text as a person sees it (BUG-006).
4. The raw queue has no trigger (D-01), so a message put on it by hand waits until something wakes the matcher. The poller's `run` in `src/hazards/handlers/poll_feeds.py` does that at its end. With `event.get("feeds") or list(ALL_FEEDS)`, the drill's empty list would have polled all four feeds as a side effect. With the first draft's `{"feeds": ["none"]}`, `_poll` raised `ValueError`, the invocation failed before the matcher was woken, and the test alert would have waited for the next scheduled poll. Now `handler` uses the default only when the key is absent, and `run` logs and skips an unknown name (BUG-010).
5. A function killed at its time limit returns nothing, so SQS counts the whole batch as failed and every message in it, including those already sent, uses one of its three receives. In a long slowdown good jobs could reach the dead-letter queue. No test caught it because the tests' fake Telegram answers at once. `handle_batch` in `src/hazards/handlers/send_telegram.py` now checks `context.get_remaining_time_in_millis()` against `MIN_MILLIS_FOR_A_SEND` before each send and returns the rest as batch item failures; `test_a_batch_that_runs_out_of_time_returns_the_rest_untouched` in `tests/invariants/test_dlq.py` proves that with a fake clock. Unproven: everything about real Lambda and SQS behaviour, because nothing has been deployed (BUG-011, GAP-02).
6. Because the code does what the plan says. The flood feed compares the model's discharge with levels fitted to the model's history, and in that data 2022 is below the 2-year level at Sukkur; the radius formula is the plan's own. Changing either is a decision about what the service promises, which is the owner's. Both are pinned by tests in `tests/integration/test_gate_b_drill.py` (the two 2022 replays, and the assertion that Jurm, Chitral and Peshawar receive nothing), recorded in `docs/DECISIONS.md`, and listed as GAP-04 and GAP-05.
7. All three end in the same failure, a person in danger who gets no alert, with at most a log line or an alarm that says nothing about who was missed. That is the one outcome `geohash.py` names as unacceptable ("no false negatives"). In BUG-013 the stored, rounded point could fall outside a polygon the person is in; `affects` in `src/hazards/common/models.py` now calls `geometry_near_point` with `ROUNDING_MARGIN_DEG`, and the cover is widened by the same margin. In BUG-014 the event itself would have failed validation and been rejected; `quake_radius_km` in `src/hazards/common/config.py` is now capped at `QUAKE_MAX_RADIUS_KM`. In BUG-018 the largest valid circle, centred near a pole, needed more cells than `MAX_COVER_CELLS`, so `affected_cells` raised `CoverTooLargeError`, the message went to the dead-letter queue after three attempts and nobody was alerted; the limit in `src/hazards/common/geohash.py` is now 60,000. Like BUG-001 they sit at an edge (of a polygon, of a formula's range, of the Earth, of a cell) where ordinary examples do not go, and each is now pinned by a test that goes there.
8. Only the owner: GAP-01 (capture a forecast response), GAP-02 (the first deploy), GAP-03 (tick the allowances table), and GAP-04, GAP-05, GAP-06 and GAP-13 (decisions D-10, D-11, D-12 and D-20). More code: GAP-07 (local time), GAP-08 (cross-source matching), GAP-09 (polygons), GAP-11 (re-profiling), GAP-12 (several places per chat), GAP-16 (a retry that waits for `retry_after` and does not count untried jobs) and GAP-18 (a polygon limit sized from real footprints, before GAP-09 is closed). Those that fit neither: GAP-10 waits for a volcano item to appear in the GDACS feed; GAP-14 is accepted as a consequence of D-04, with the budgets as the watch on it; GAP-17 is accepted because a consistent read would double the cost of every match; and GAP-15 can be closed by code (slower polling) or by money (Open-Meteo's paid plan), which is a choice for the owner (`docs/PROGRESS.md`).
9. USGS keeps no bookmark: every poll asks for each quake updated in the last 30 minutes (`USGS_UPDATED_WINDOW_MINUTES`), three of its 10-minute periods, so a refused quake is fetched again at the next poll. GDACS sends an ETag, and the old `_poll_gdacs` in `src/hazards/handlers/poll_feeds.py` saved it before `run` enqueued the events. Every later poll sent that ETag, got 304 and read nothing, until GDACS changed the file; by then the event could be too old to alert. Now `_poll_gdacs` returns the save as a commit and `run` calls it only when `enqueue` accepted every event, logging `feed_bookmark_held` otherwise. The cost is one full download at the next poll, and events that did reach the queue are read again and dropped by the matcher as repeats (BUG-015, `test_the_gdacs_bookmark_is_saved_only_after_the_events_are_queued`).
10. Three things only expire (D-21 in `docs/DECISIONS.md`): the rows of the delivery ledger in `Deliveries`, one for every alert handled, for 14 days; log lines in CloudWatch Logs, for 7 days; and any job in the notification dead-letter queue, for 14 days or until a redrive. The first two carry the subscriber id, the first 16 hex digits of a SHA-256 of `tg:<chat id>`, and neither carries the chat id or a coordinate; but the id is not anonymous to someone who holds the table and guesses a chat id. A dead-letter job carries the chat id itself, with the cell and the distance. The notifier's check, `is_subscribed` in `src/hazards/common/dynamo.py`, is a consistent read because a `/stop` acknowledged a moment ago must already count, and sending after `/stop` is the worse mistake; it reads one small item per send. The matcher reads many subscribers per event, where a consistent read would double the cost, and the mistake it allows, missing one event for someone who subscribed a moment before it, is accepted as GAP-17 (BUG-016).
11. Everyone between 39.4 and 105.9 km from the quake. Both magnitudes are in the warning tier, which starts at 6.5 and has no upper end (`QUAKE_TIERS` in `src/hazards/common/config.py`), so `claim_event` in `src/hazards/common/dynamo.py` answered `"duplicate"` and the matcher stopped; the refresh stored the new figure with the old radius. The test of the in-tier refresh used 5.6 and 5.9, which both have the 30 km minimum radius, so its circle could not change. Now `_area_widened` sees that the centre shift plus the new radius exceeds the old radius, `claim_event` answers `"widened"`, and `process_event` in `src/hazards/handlers/match_and_dedupe.py` matches everyone inside the 105.9 km circle; the delivery ledger refuses the claim for each person already told for this hazard and tier, so only the ring is alerted. The two must be one write because a matcher that died after storing the wider circle but before resetting the status would leave a stored circle equal to the revision and the status `"fanned_out"`: the retry would see nothing widened and answer `"duplicate"`. With one write, the retry finds `"matching"` and answers `"resume"` (BUG-019, `test_a_widening_that_crashes_half_way_is_resumed`).

</details>
