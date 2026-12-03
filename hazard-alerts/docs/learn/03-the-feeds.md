# 03. The feeds

What you will learn:

- Why every feed is turned into one shape, `NormalizedHazardEvent`, and what each check on that shape protects
- How an adapter keeps the good items of a response when one item is broken
- Why the earthquake query asks "what changed" and not "what happened in the last hour", and how an event that changes its name is followed
- Why GDACS is read as a file with a conditional request, and why its bounding box is ignored
- How Open-Meteo counts calls (per IP address, and weighted), and how the call budget stops a request before it is sent
- How heat and rain alerts are worked out from an hourly forecast, and why a weather alert can repeat once a day
- How a river flood is detected: finding the river inside a cell, return periods, and a Gumbel fit worked by hand on the real Indus numbers
- What the real data showed about the floods of 2010 and 2022, and how all of this is tested without a network

Before this, read: [chapter 01](01-the-big-picture.md) (the pipeline and the invariants INV-1 to INV-7) and [chapter 02](02-geohash-and-distance.md) (precision-4 cells, covering a circle with cells, distance).

Checked against commit `23fd2cd` of the code repository. Every number about a feed comes from the saved responses in `tests/fixtures/`, from `docs/API_NOTES.md` (dated 2026-12-02) or from running the code on those fixtures at that commit. Nothing has been deployed, so no feed has yet been polled from AWS.

---

## 1. One shape for every feed, checked at the border (CON-040)

### 1.1 The idea

Four sources report hazards, and no two speak the same language. USGS sends GeoJSON with a magnitude. GDACS sends an RSS file with a colour. Open-Meteo sends rows of hourly numbers for a point, with no "event" in them at all. If the rest of the system had to understand all four, every later stage would need four versions of its logic. The usual answer is a canonical model: one shape that every source is translated into at the door. After the door, nobody knows where an event came from.

A model class can also refuse to exist if its fields are wrong. pydantic is a Python library for that: each field is declared with a type and limits, and creating an object runs the checks. If one fails, pydantic raises `ValidationError` and there is no object. Code further down never asks "is the latitude sane?", because an event with a latitude of 136 cannot be built.

### 1.2 Why it matters here

The matcher, the delivery ledger, the alert templates and the public map all read the same object, so adding a fifth source (D-10 suggests one) means writing one translator and touching nothing else. And the inputs are four services this project does not control, read by an unattended program. The model is the one place where "this is not an event" is decided, before anything reaches a queue, a table or a phone.

### 1.3 How this project does it

`src/hazards/common/models.py`, class `NormalizedHazardEvent` (the fields):

```python
    source: Source
    external_id: str
    aliases: tuple[str, ...] = ()
    hazard_type: HazardType
    severity: Severity
    title: Annotated[str, Field(min_length=1, max_length=200)]
    lat: Annotated[float, Field(ge=-90.0, le=90.0)]
    lon: Annotated[float, Field(ge=-180.0, le=180.0)]
    radius_km: Annotated[float, Field(ge=0.0, le=1000.0)] = 0.0
    cells: tuple[str, ...] | None = None
    polygon: dict[str, Any] | None = None
    metrics: dict[str, Metric] = Field(default_factory=dict)
    source_url: Annotated[str, Field(min_length=8, max_length=400)]
    issued_at: datetime
    place: Annotated[str, Field(max_length=120)] = ""
```

Read it in four groups.

- **Who says so.** `source` is `usgs`, `gdacs`, `meteo`, `glofas` or `drill` (a test alert the owner injects by hand). `external_id` is the source's own name for the event, and `aliases` are other names it has had (section 3). The property `hazard_id` joins them as `f"{self.source}#{self.external_id}"`: the real Hindu Kush earthquake of the drills is `usgs#us7000j2b9`. That string is the identity used everywhere else.
- **What and how bad.** `hazard_type` is one of six words (`earthquake`, `river_flood`, `flash_rain`, `heatwave`, `cyclone`, `volcano`). `severity` is an `IntEnum` with four ordered tiers: `ADVISORY = 1`, `WATCH = 2`, `WARNING = 3`, `EMERGENCY = 4`. They are numbers on purpose, so "is this worse than what we already told people?" is a comparison of two integers ([chapter 04](04-the-pipeline-and-the-ledger.md) relies on it).
- **Where.** Exactly one of three things: a fixed list of precision-4 `cells` (weather and river hazards, which are computed per cell in the first place), a GeoJSON `polygon`, or otherwise the circle of `radius_km` around (`lat`, `lon`). At this commit no adapter produces a polygon; the field is there so real footprints can be added later (D-07).
- **What to tell people.** `title`, `place`, `source_url`, `issued_at`, and `metrics`, which holds the figures an alert quotes. The templates read figures from `metrics` and nowhere else ([chapter 05](05-the-bot-the-web-page-and-privacy.md)).

The class is declared `frozen=True` (an event cannot be changed once built) and `extra="forbid"` (an unknown field is an error, not something carried along). On top of the field limits there are six validators:

| Validator | Rule | What it protects |
|---|---|---|
| `_id_is_key_safe` | `external_id` matches `^[A-Za-z0-9_.:-]{1,96}$` | DynamoDB keys are built by joining parts with `#` (`EVENT#usgs#us7000j2b9`); an id containing `#` would break a key apart |
| `_aliases_are_key_safe` | the same pattern for every alias | aliases become keys too |
| `_url_is_https` | `source_url` starts with `https://` | the link in an alert is tapped on a phone |
| `_issued_at_is_utc` | a time without a zone is refused; others are converted to UTC | "is this older than six hours?" needs every time to mean the same thing |
| `_cells_are_gh4` | `cells`, when given, is not empty and holds only precision-4 geohashes | the matcher looks subscribers up by exactly these strings |
| `_area_is_defined` | not both cells and a polygon; at least one of cells, polygon or a positive radius | an event with no area would match nobody, silently |

Built with one field changed at this commit, the Hindu Kush event is refused with, for example, `external_id is not key-safe: 'us#7000'`, `issued_at must be timezone-aware`, `an event needs cells, a polygon or a positive radius` and `source_url must be an https URL`.

The model is checked twice in an event's life. The adapter builds it. It then travels to the raw queue as JSON, and the matcher rebuilds it with `NormalizedHazardEvent.model_validate_json(body)`. The second check matters because a queue can be written to by something other than the poller: the owner's drill tool, or a mistake.

### 1.4 What goes wrong without it

Without one shape, the rule "a higher tier alerts again" would have to compare a magnitude with a colour, and the rule "old events alert nobody" would have to know that USGS gives milliseconds since 1970 and GDACS gives RFC 822 dates. Each rule would be written four times and be wrong in one of them. Without validation, a body such as `{"source": "usgs", "magnitude": "big"}` would reach the matching code and fail somewhere unpredictable. `test_t_dlq_1_one_poisoned_message_lands_in_the_dlq_nine_siblings_succeed` in `tests/invariants/test_dlq.py` puts exactly that body between nine good events: the matcher recognises at once that it is not an event, and the nine reach the subscriber.

## 2. Adapters and one bad item (CON-041)

### 2.1 The idea

An adapter is the translator for one source: it fetches the response and turns it into canonical events. Two kinds of failure must be kept apart. If the whole response is unusable (the site is down, the body is not JSON), the feed has failed for this cycle. If the response is fine but one item in it is broken, only that item is lost.

### 2.2 Why it matters here

This is one half of invariant INV-5: "One malformed upstream feed item or blocked Telegram chat never drops alerts for other subscribers." The other half is in chapter 04.

### 2.3 How this project does it

Every adapter returns a `FeedResult` (`src/hazards/feeds/base.py`): the feed's name, a list of `events`, a list `rejected` of short reasons for items that could not be normalised, a count of `http_requests`, and a flag `not_modified`. The loop that fills it has the same form in all four adapters. `src/hazards/feeds/usgs.py`, function `normalize`:

```python
    for feature in features:
        try:
            event = normalize_feature(feature)
        except (KeyError, TypeError, ValueError, ValidationError) as exc:
            name = feature.get("id", "?") if isinstance(feature, dict) else "?"
            result.rejected.append(f"usgs:{name}: {type(exc).__name__}")
            continue
        if event is not None:
            result.events.append(event)
```

For one item there are three outcomes, not two. An event goes into `events`. `None` means the item is well-formed but out of scope (a quarry blast, a magnitude below the lowest tier); that is normal and not counted as a problem. An exception means the item is malformed: a reason goes into `rejected` and the loop carries on.

A failure of the whole feed is a different thing, `FeedError`, raised by `fetch` when the site is unreachable, answers with an error status, or sends something that cannot be parsed at all. The poller (`run` in `src/hazards/handlers/poll_feeds.py`) catches it, logs `feed_failed`, counts the `FeedFailures` metric (which has an alarm) and moves on to the next feed. Rejected items are logged one by one as `feed_item_rejected` and counted in `PoisonMessages`. Neither stops anything else.

### 2.4 What goes wrong without it

`test_usgs_skips_what_is_not_an_earthquake_and_isolates_bad_items` in `tests/unit/test_feeds.py` takes the real fixture of 17 Hindu Kush earthquakes and damages five things: one feature becomes a quarry blast, one loses its magnitude, one is marked deleted, one loses its geometry, and a plain string is appended to the list. The first three are out of scope; the last two are malformed. The other 13 earthquakes still come out, and `rejected` has exactly two entries. For GDACS, `test_gdacs_isolates_a_malformed_item` replaces one flood's coordinates with the word `nowhere`: the result is `rejected == ["gdacs:FL1104310: ValueError"]` and one event fewer. For a whole feed, `test_one_failing_feed_does_not_stop_the_others` makes GDACS answer 503 while USGS answers normally: `{"error": "FeedError"}` for GDACS, 27 events enqueued for USGS. Without the split, one earthquake record with a missing field would hide every other earthquake in the response.

## 3. USGS: asking what changed, and names that change (CON-042)

### 3.1 The idea

There are two ways to ask a service for news. "Everything that happened in the last hour" selects by when the thing happened. "Everything whose record changed in the last half hour" selects by when the service last touched it. They behave very differently for anything that is published late or corrected afterwards, and earthquakes are both.

A second surprise: an identifier is supposed to never change, and USGS ids do. An earthquake is first published under the id of the regional network that located it. When another network's solution becomes the preferred one, the event's `id` changes, and the old names are kept in a list.

### 3.2 Why it matters here

The plan's own example of a severity upgrade is an earthquake reported as M 5.4 and later revised to M 6.3. A system that only sees new earthquakes can never see that revision. And everything that prevents duplicate alerts is keyed on identity: if a rename looked like a new event, everyone near the quake would be alerted twice for the same shaking.

> **Docs and code differ.** `docs/PLAN.md` (feed table) says the USGS query covers the "past 1 hour, `minmagnitude=4.0`". The code asks for records updated in the last 30 minutes, with an origin time up to seven days back. This is decision D-15.

### 3.3 How this project does it

What was found on 2026-12-02 (`docs/API_NOTES.md`): at 13:09 UTC a query for origin times in the last hour returned **0** events. At the same moment a query with `updatedafter` set to 24 hours earlier returned **59**, among them quakes two hours old that had first been published 12 to 20 minutes after they happened, and a magnitude 7.4 from 58 hours earlier that was still being revised.

`src/hazards/feeds/usgs.py`, function `build_url`:

```python
                "format": "geojson",
                "starttime": stamp(now - timedelta(hours=config.USGS_LOOKBACK_HOURS)),
                "updatedafter": stamp(now - timedelta(minutes=config.USGS_UPDATED_WINDOW_MINUTES)),
                "minmagnitude": config.USGS_MIN_MAGNITUDE,
                "orderby": "time",
```

With the values in `src/hazards/common/config.py` (a lookback of `7 * 24` hours, a window of 30 minutes, magnitude 4.0), a poll at 13:30 UTC on 2 December 2026 sends `starttime=2026-11-25T13:30:00` and `updatedafter=2026-12-02T13:00:00`. In words: earthquakes of magnitude 4.0 or more that happened in the last seven days and whose record changed in the last 30 minutes.

The feed is polled every 10 minutes (`POLL_SCHEDULES` in `infra/stack.py`) and the window is 30. The comment in `config.py` gives the reason: "It is three poll periods long, so two missed polls in a row lose nothing." The price is that every change is seen about three times. That is harmless, because deciding whether an event is news is not the adapter's job; chapter 04 shows how repeats are dropped.

`normalize_feature` returns `None` unless `type` is `earthquake` (the same service publishes quarry blasts and explosions), the status is not `deleted`, and there is a magnitude. `mag` can be null. So can `alert`, the PAGER colour: it is null for 49 of the 59 events in the fixture, which is why severity is derived from magnitude. `issued_at` is the time of the earthquake itself, not of the last update. That choice later lets the matcher say "this quake is a week old; store it, but alert nobody". D-15 spells out what follows from it: a magnitude raised into a higher tier more than six hours after the quake alerts nobody either. The revised figure is stored and shown on the map, but no message goes out ([chapter 04](04-the-pipeline-and-the-ledger.md), the matcher's age check). Within the six hours, D-15 now has one more case, under the heading "A revision that widens the circle": a revision that stays in its tier but makes the circle larger, or moves it, is matched again, and only the people newly inside are told. Section 4 works the numbers. The six-hour rule applies to it too: a widening more than six hours after the quake alerts nobody.

Now the names. In the fixture, the M 7.4 near Attu Station, Alaska has `id` `us6000uee5` and `properties.ids` `,attpaoox,us6000uee5,aka2026xrhoeg,`: three names for one earthquake. 36 of the 59 events had more than one. The adapter's part is to carry them along:

```python
    event_id = str(feature["id"])
    aliases = tuple(
        name for name in str(props.get("ids") or "").split(",") if name and name != event_id
    )
```

This gives `external_id = "us6000uee5"` and `aliases = ("attpaoox", "aka2026xrhoeg")`. The adapter does not decide which name is "the" name. That needs memory of what was seen before, and adapters have none; the matcher resolves names against a table of aliases (chapter 04).

### 3.4 What goes wrong without it

With the plan's query, a subscriber near an M 5.4 gets an advisory, the magnitude is revised to 6.3 three hours later, and nothing more arrives, because the quake is outside "the last hour". `test_usgs_query_asks_for_updates_not_only_new_quakes` pins both parameters so nobody can quietly go back. Without aliases, `test_a_renamed_usgs_event_is_the_same_hazard` in `tests/invariants/test_dedupe.py` would fail: an M 5.4 arrives as `at00test1`, then as `us7000test` with `at00test1` among its aliases, and three subscribers near the epicentre must each end with one message, not two.

## 4. Magnitude tiers and the radius formula (CON-043)

### 4.1 The idea

A magnitude is one number. An alert needs two decisions from it: how serious is this (a tier), and how far from the epicentre should people be told (a radius). The tier is a table of thresholds; the radius is a formula.

### 4.2 Why it matters here

The tier decides whether a revision counts as an upgrade. The radius decides who is alerted at all, and, since commit `4e9201b`, whether a revision that keeps its tier reaches anyone new. Both come straight from the build plan, and the second produced a finding the owner has to decide on (D-11, GAP-05).

### 4.3 How this project does it

`src/hazards/common/config.py`:

```python
QUAKE_TIERS: tuple[tuple[float, Severity], ...] = (
    (6.5, Severity.WARNING),
    (5.5, Severity.WATCH),
    (4.5, Severity.ADVISORY),
)
QUAKE_MIN_RADIUS_KM = 30.0
```

```python
def quake_radius_km(magnitude: float) -> float:
    """Impact radius from the plan: R = max(30, 10^(0.43 M - 1.2)) km, capped
    at the largest radius an event may have."""
    radius = max(QUAKE_MIN_RADIUS_KM, 10.0 ** (0.43 * min(magnitude, 12.0) - 1.2))
    return float(min(QUAKE_MAX_RADIUS_KM, radius))
```

The tiers are read top down by `tier_for`: the first threshold the value reaches wins. Below 4.5 there is no tier and so no event (the query fetches from 4.0 because that is the plan's parameter; of the 59 features in the fixture, 27 are 4.5 or more and become events). Earthquakes have no emergency tier. The formula, computed with the function above:

| Magnitude | `10^(0.43 M - 1.2)` | Radius used | Tier |
|---|---|---|---|
| 4.5 | 5.4 km | 30 km (the floor) | advisory |
| 5.4 | 13.2 km | 30 km | advisory |
| 6.0 | 24.0 km | 30 km | watch |
| 6.3 | 32.3 km | 32.3 km | watch |
| 6.6 | 43.5 km | 43.5 km | warning |
| 7.0 | 64.6 km | 64.6 km | warning |
| 7.7 | 129.1 km | 129.1 km | warning |
| 9.5 | 767.4 km | 767.4 km | warning |
| 9.9 | 1,140.2 km | 1,000 km (the cap) | warning |

The formula only rises above the floor at magnitude 6.23, so every earthquake from 4.5 to 6.2 has the same 30 km circle.

**A revision inside one tier can widen the circle.** The warning tier runs from 6.5 upwards with no ceiling, and across it the radius grows fast. `quake_radius_km(6.5)` is 39.4 km and `quake_radius_km(7.5)` is 105.9 km, and both magnitudes are a warning. So when USGS revises a 6.5 to a 7.5, the tier, which is what the memory of chapter 01 is keyed on, does not change, but the area does: everyone between 39.4 and 105.9 km from the epicentre is now inside a warning they have not been told about. Until commit `4e9201b` that revision came back as a duplicate and nobody new was alerted (BUG-019 in [chapter 08](08-bugs-and-known-gaps.md)). Now `claim_event` in `src/hazards/common/dynamo.py` answers `widened` when the revised circle reaches any point the stored one did not, and the matcher treats it as it treats an unfinished event: everyone inside the new circle is matched, and the delivery ledger skips those already told for this tier. The people in the ring get one warning, at the new figure; the people inside 39.4 km get nothing more. A revision back down, to 6.8 say, is still a warning with a smaller circle (53.0 km) and alerts nobody. D-15 in `docs/DECISIONS.md` states the rule under "A revision that widens the circle", and `test_a_revision_that_widens_the_circle_alerts_the_people_newly_inside` in `tests/invariants/test_dedupe.py` asserts both figures before it plays the revisions:

```python
    assert round(config.quake_radius_km(6.5), 1) == 39.4
    assert round(config.quake_radius_km(7.5), 1) == 105.9
```

[Chapter 04](04-the-pipeline-and-the-ledger.md) shows the mechanism: how "reaches any point the stored one did not" is decided, and why the wider circle is stored in the same write that puts the event back into matching, so that a crash half way through is resumed and not forgotten.

Below the warning tier this rarely matters for the radius: a watch runs from 5.5 to 6.5, and its circle stays at 30 km up to 6.23 and grows to a little under 39.4 km by the top of the tier. A revision that moves the epicentre without changing the magnitude also counts as a widening, because the moved circle covers some ground the old one did not.

At the other end there is a cap, `QUAKE_MAX_RADIUS_KM = 1000.0`. The event model refuses a radius above 1,000 km (section 1), and the formula passes that at about magnitude 9.8. The comment in `config.py` gives the reason for the cap: without it "a wrong magnitude in the feed, or the largest quake in history, would be rejected as malformed instead of alerting." The `min(magnitude, 12.0)` inside the power keeps an absurd magnitude from overflowing the calculation. `test_the_quake_radius_never_exceeds_what_an_event_may_carry` in `tests/unit/test_geo.py` pins 767.36 km for magnitude 9.5 and exactly 1,000 km for 9.9 and for 50. The first version of the function had no cap; that is BUG-014 in [chapter 08](08-bugs-and-known-gaps.md).

Take the Gate B earthquake: `us7000j2b9`, "M 6.0 - 44 km S of Jurm, Afghanistan", 5 January 2023, 203 km deep. The formula gives 24 km, so the radius is the floor, and the title itself says the nearest town is 44 km away. `test_usgs_hindu_kush_m6_is_a_watch_with_the_minimum_radius` asserts `quake.radius_km == 30.0`, and the drill in `tests/integration/test_gate_b_drill.py` places test subscribers in Jurm, Chitral and Peshawar and asserts that none receives anything. D-11 puts those towns at 44, 116 and 282 km and notes that such quakes are felt in Chitral and Peshawar. The formula also ignores depth, although depth is in the data and is shown in the alert.

This is not a bug in the code. The code implements the plan's formula in one function, and a test pins the consequence so that it cannot be forgotten. Whether the alert should reach the people who feel the quake is a product decision waiting for the owner.

### 4.4 What goes wrong without it

Without tiers, a revision from 5.4 to 6.3 has no way to count as "worse". With tiers alone, and no look at the circle, a revision from 6.5 to 7.5 counts as nothing new, and a subscriber 70 km from the epicentre of what is now a magnitude 7.5 is never told, which is exactly what the test above shows happened before `4e9201b`. Without the floor, a magnitude 4.5 would alert a circle of 5.4 km, smaller than one precision-4 cell. Without the cap, a magnitude typed wrongly at the source as 9.9 would raise a validation error and be thrown away as a malformed item, which is the wrong reaction to what looks like the largest earthquake ever recorded. With the formula as it stands, the failure is the opposite one and it is real: a deep magnitude 6.0 felt across two countries alerts nobody, because nobody lives within 30 km of a point 203 km below the Hindu Kush.

## 5. GDACS: a file, a conditional request and a circle (CON-044)

### 5.1 The idea

A service can publish a list in two ways. One is an API that runs a database query for every caller. The other is a file that the service regenerates now and then and hands to everyone unchanged. The file is less flexible and far more dependable.

A file also allows a conditional request. The server attaches an `ETag` header to the file, a short fingerprint of that exact version. The client keeps it and next time sends it back in an `If-None-Match` header. If the file has not changed, the server answers `304 Not Modified` with an empty body: the client has learned "nothing new" for a few hundred bytes.

A third idea is about area. A hazard has a footprint, the region actually affected. A feed may give it as a shape, or only as a point. With only a point, the system has to assume a shape around it.

### 5.2 Why it matters here

GDACS (the Global Disaster Alert and Coordination System) is the source for cyclones and volcanoes, and a second opinion on floods and earthquakes. It is polled every 15 minutes, 96 times a day, and the feed file is about 500 KB with 165 items. Most polls will find it unchanged.

> **Docs and code differ.** `docs/PLAN.md` names the JSON search API, `gdacs.org/gdacsapi/api/events/geteventlist/SEARCH`, and speaks of events "intersecting subscriber polygon/radius". The code reads `https://www.gdacs.org/xml/rss.xml` (D-06) and draws a circle with a fixed radius per hazard type, because the feed has a point and no usable shape (D-07).

### 5.3 How this project does it

The plan's API was tried first. Eight calls in ten minutes on 2026-12-02 gave two usable answers (one took 29.5 seconds), three errors with status 400 after 51 to 70 seconds, two empty 204s, and one call with no answer in 90 seconds. The 400 body said the server's database connection pool was exhausted; it is kept as a fixture. The RSS file answered in about one second and sent an `ETag`.

`src/hazards/feeds/gdacs.py`, function `fetch`:

```python
    headers = {"If-None-Match": etag} if etag else {}
    try:
        response = http.get(RSS_URL, headers=headers, timeout=30.0)
    except TransportError as exc:
        raise FeedError(f"GDACS unreachable: {exc}") from exc
    if response.status == 304:
        return FeedResult(feed="gdacs", http_requests=1, not_modified=True), etag
```

Otherwise the file is parsed and the function returns the result with the new fingerprint. A Lambda function keeps nothing in memory between runs, so the fingerprint is stored in the events table under the key `STATE#feed#gdacs / STATE`.

When it is stored matters as much as where. The fingerprint is a bookmark: it says "I have everything up to this version of the file". `_poll_gdacs` in `src/hazards/handlers/poll_feeds.py` does not save it. When the fingerprint has changed, it hands back the result together with a small function that will save it:

```python
    if etag and etag != state.get("etag"):
        return result, lambda: deps.repo.put_feed_state("gdacs", etag=etag)
    return result, None
```

`run`, in the same file, calls that function only after putting the events on the raw queue, and only if the queue accepted every one of them:

```python
        if commit is not None:
            if sent == len(result.events):
                commit()
            else:
                log("feed_bookmark_held", feed=feed, enqueued=sent, events=len(result.events))
```

The docstring of `_poll_gdacs` gives the reason: "Saved any earlier, a failed enqueue would be followed by "304, nothing new" on every later poll, and those events would be lost until the feed changed." A held bookmark costs one full download at the next poll, and any events that did reach the queue the first time arrive twice, which the matcher drops as repeats ([chapter 04](04-the-pipeline-and-the-ledger.md)). An earlier version saved the fingerprint as soon as it arrived (BUG-015 in [chapter 08](08-bugs-and-known-gaps.md)). The other three feeds keep no bookmark, and `_poll` returns `None` in place of the function for them.

Each `<item>` is one event. `normalize_item` keeps it only if the type is `EQ`, `TC`, `FL` or `VO` (earthquake, cyclone, flood, volcano; droughts and wildfires are not in the plan), `gdacs:iscurrent` is `true`, and it was modified within the last 72 hours (`GDACS_MAX_AGE_HOURS`: "An item nobody has touched for this long is history, not news"). An unknown alert level is an error, so the item is rejected, not guessed at. Three quirks are handled on purpose, each recorded in `docs/API_NOTES.md`:

- **The start date can be in the future.** Flood `FL1104310`, published on 2 December 2026, has a `gdacs:fromdate` of 7 December. So `issued_at` is taken from `gdacs:datemodified`.
- **The text can contradict the attribute.** For one cyclone the `gdacs:severity` text said "maximum wind speed of 102 km/h" while its `value` attribute said `222.2208`. The adapter reads the attribute.
- **The link is `http://`.** The adapter rewrites it to `https://`, or the model's own check (section 1) would refuse the event.

**Levels to tiers.** `GDACS_LEVELS` in `config.py` maps green to advisory, orange to warning and red to emergency; nothing from GDACS is ever a watch. Green only counts for floods and cyclones (`GDACS_GREEN_TYPES`), so the many small green earthquakes, which USGS covers in better detail, are dropped. The adapter uses the level of the event as a whole (`gdacs:alertlevel`), not of its latest episode, which can be lower. The trimmed live fixture holds 30 items (15 floods, 6 earthquakes, 6 droughts, 3 wildfires, all but one green); run at this commit it gives 13 events, all flood advisories.

**The circle.** The feed has a `gdacs:bbox` field that looks like a footprint. For flood `FL1104310` the point is latitude -4.5702304, longitude 103.9249537, and the box is `99.9249537 107.9249537 -8.5702304 -0.5702304`: the longitude minus and plus 4, then the latitude minus and plus 4. `docs/API_NOTES.md` records that this is always so. A box eight degrees on a side describes where GDACS centres its map, not where the water is, so the adapter ignores it. A GDACS earthquake uses the same radius formula as a USGS one; otherwise `GDACS_RADIUS_KM` gives a cyclone 300 km and a flood or volcano 100 km.

The honest limits (D-07): a cyclone's circle is around its last reported position, not along its forecast track, and a large flood is wider than 100 km (GAP-09). Since `4e9201b` a moved position matters: if GDACS reports the same event at the same level from a new point, the rule of section 4 applies, `claim_event` answers `widened`, and the people newly inside the 300 km circle are alerted once. Since `23fd2cd` D-07 says so in a paragraph of its own, "A moving cyclone", and `test_a_moving_cyclone_alerts_the_people_newly_in_its_path` in `tests/invariants/test_dedupe.py` plays it: a cyclone at the orange level moves 250 km north, a subscriber 200 km south of its first position is told once, a subscriber 200 km north of its second position (450 km from the first) is told when it moves, and the same report polled again tells nobody. Because the time of a GDACS item is its last modification, a cyclone that keeps being updated keeps reaching the people ahead of it. No volcano item was in the feed on the day, so `VO` has never met a real item (GAP-10). A severe earthquake can reach a subscriber twice, once from USGS and once from GDACS, because nothing matches the two sources by time and place (GAP-08). And GDACS revises levels in both directions: earthquake `EQ1573141` was Red on 2026-10-22 and Orange after 2026-11-04, under the same id. An upgrade alerts; a downgrade is silent (chapter 04).

### 5.4 What goes wrong without it

Without the switch to RSS, the poller would wait up to 90 seconds, four times an hour, for an answer that is often an error. Without the conditional request it would parse a 500 KB file 96 times a day to learn nothing; `test_gdacs_fetch_uses_the_etag_and_survives_bad_answers` proves the exchange (a 200 with `etag: "abc"`, then a request carrying `{"If-None-Match": '"abc"'}` answered by 304 and no events), and then feeds the adapter the JSON API's real 400 body and an HTML maintenance page, which must both become a `FeedError`. Without the held bookmark, a short refusal by SQS would silence GDACS until the file next changed. `test_the_gdacs_bookmark_is_saved_only_after_the_events_are_queued` in `tests/invariants/test_dlq.py` serves the real trimmed fixture with `etag: "v1"` to a queue that refuses every entry: the summary shows 13 events and 0 enqueued, and no bookmark is stored. With the real queue back, the next poll sends no `If-None-Match` header, fetches the file in full, enqueues all 13 and only then stores `"v1"`. The poll after that asks "has it changed?" and gets its 304. Had the bounding box been used as the footprint, a green advisory for one river in southern Sumatra would have gone to every subscriber in a square eight degrees on a side. People learn quickly to ignore alerts like that, and then ignore the red one too.

## 6. How Open-Meteo counts calls (CON-045)

### 6.1 The idea

A free service protects itself with a rate limit. Two details of how it counts decide whether you can live inside it. Who is counted: an account (identified by a key) or a network address? And what is one call: one HTTP request, or the amount of data the request asks for?

### 6.2 Why it matters here

Open-Meteo supplies the weather forecast and the river discharge, free and without a key. The plan budgets "10k/day". What was found is that the limit is per IP address and that calls are weighted, and both change the design (D-20).

### 6.3 How this project does it

The module docstring of `src/hazards/feeds/open_meteo.py`: the free tier "allows 10,000 calls a day, 5,000 an hour and 600 a minute, counted **per IP address** and **weighted**".

**Per IP address.** With no key, the only thing the service can count is the address a request comes from. On 2026-12-02 the second request this build ever made to `api.open-meteo.com` was refused with status 429, "Daily API request limit exceeded. Please try again tomorrow.", and a `Retry-After` of 38,585 seconds, because the build container shares its outgoing address with other users. The flood, archive and geocoding hosts kept answering, so hosts count separately. Lambda functions also share outgoing addresses with other AWS customers. So a 429 can arrive when this system has used almost nothing, and nothing in its design can prevent that. How often it happens can only be measured after deployment (GAP-13). The code treats a 429 as an ordinary outcome: `RateLimitedError`, the cycle is skipped, `FeedFailures` is counted, the next cycle tries again. One consequence for this chapter's honesty: because of that 429, **no response from the forecast endpoint was saved** (GAP-01). The weather tests use real responses from the archive endpoint, which has the same shape.

**Weighted.** Every response states what it cost in an `X-RateLimit-Cost` header. One request for 42 years of daily data cost 109.578575 calls. The function that reproduces the weight:

```python
def call_weight(locations: int, days: float, variables: int) -> float:
    """Weighted calls of one request, as Open-Meteo counts them."""
    per_location = max(1.0, (days / 14.0) * (variables / 10.0))
    return float(locations) * per_location
```

A location costs at least one call, and more when the request is long (over 14 days) and wide (many variables). Against the five costs measured that day:

| Request | `days/14 x variables/10` | Formula | Measured |
|---|---|---|---|
| 1 location, 3 variables, 3 days | 0.064 | 1.0 | 1.0 |
| 2 locations, 3 variables, 4 days | 0.086 | 2.0 | 2.0 |
| 9 locations, 1 variable, 2 days | 0.014 | 9.0 | 9.0 |
| 1 location, 1 variable, 10,592 days (1997 to 2025) | 75.657 | 75.657 | 75.65714 |
| 1 location, 1 variable, 15,341 days (1984 to 2025) | 109.579 | 109.579 | 109.578575 |

It fits all five; `test_call_weight_matches_the_cost_header_seen_live` keeps four as assertions. For the recurring polls the same function gives: a weather poll (2 days, 2 variables) is `2/14 x 2/10 = 0.029`, so the floor applies and it costs **1 call per cell**; a flood forecast (7 days, 2 variables) is 0.1, again **1 call per cell**. The one-time river search for a new cell (section 9) is `28 x 2.607 = 73.0` calls and the one-time history (section 10) is 75.66, together about 149.

So putting 50 cells into one HTTP request saves time and connections but nothing against the limit: it costs 50 calls. What saves calls is asking per cell and not per subscriber.

### 6.4 What goes wrong without it

If the system counted HTTP requests, it would believe a poll of 50 cells was one call when Open-Meteo counted 50, and that profiling a new cell was two calls when it was 149. Its own counter would read a few hundred while the service's passed 10,000, and the first sign would be refusals for the rest of the day, perhaps in the middle of a heatwave.

## 7. The call budget as a circuit breaker (CON-046)

### 7.1 The idea

A circuit breaker in a house cuts the power before the wiring overheats. In software the name is used for a check that stops a program from making a call it should not make. Here it is a budget: before every request to Open-Meteo, the request's weight is reserved against a daily allowance. If the reservation would pass the allowance, the request is not sent. The important word is "before". Counting calls after they are made tells you that you went over. Reserving first means you cannot.

### 7.2 Why it matters here

This is invariant INV-3: Open-Meteo is queried per active cell, never per subscriber, "with a hard circuit breaker at `8,000 calls/day`". That is 8,000 of Open-Meteo's 10,000, a margin of 2,000.

### 7.3 How this project does it

Every request to Open-Meteo, from either adapter, goes through `get_locations` in `src/hazards/feeds/open_meteo.py`, which begins:

```python
    if not budget.reserve(weight, now):
        raise BudgetExceededError(f"Open-Meteo budget would be exceeded by {weight:.1f} calls")
    try:
        response = http.get(url)
```

`http.get` is only reached if the reservation succeeded. In production `budget` is `RepositoryBudget` (`src/hazards/handlers/deps.py`), which calls `reserve_budget` on a counter kept in DynamoDB, one item per UTC day (it passes the poll's own clock, which gives both the day and the item's expiry), so each day starts from zero without anyone resetting anything. The counter has to be in a database and not in the program's memory, because several Lambda runs can be alive at once and each has its own memory. Making "check that there is room, then add" safe when two runs do it at the same moment needs a conditional write, which is explained in [chapter 04](04-the-pipeline-and-the-ledger.md) (the section on the call-budget reservation).

Two properties follow from the code. A reservation is never given back: if the request then fails, the weight stays counted, so the counter can read higher than what Open-Meteo counted and never lower. And a refused request is not a request: in `open_meteo_weather.fetch` the branch for `BudgetExceededError` carries the comment `# refused before sending: no request was made` and does not add to `http_requests`. An earlier version counted it (BUG-002 in [chapter 08](08-bugs-and-known-gaps.md)).

How far does 8,000 go? Weather is polled every 30 minutes (48 times a day) and floods every 3 hours (8 times a day), at 1 call per cell. A cell with a river costs `48 + 8 = 56` calls a day. The plan's example of 40 cells is `40 x 56 = 2,240`. The allowance is reached at about `8,000 / 56 = 142` river cells. Beyond it, the last polls of each UTC day would be refused. `docs/PROGRESS.md` records this as GAP-15, "a ceiling nobody chose": each river cell costs 56 calls a day (48 weather polls and 8 flood polls) and each other cell 48, so the breaker starts refusing the day's last polls at about 140 cells, where the plan speaks of 35 to 40. The answer it proposes is slower polling per cell, or Open-Meteo's paid plan, when the cell count nears 100.

### 7.4 What goes wrong without it

`tests/invariants/test_poll_batching.py` is the proof of INV-3 (the plan's `T-POLL-1`). `test_one_city_costs_one_weather_and_one_flood_request` runs with 1 subscriber and again with 1,000 in the same Karachi cell: a steady-state poll makes exactly one weather and one flood request either way. Polled per subscriber, 1,000 people 48 times a day would be 48,000 calls from one city, nearly five times Open-Meteo's daily limit. `test_circuit_breaker_refuses_before_sending` uses up all but 0.5 of the 8,000, then polls:

```python
    assert world.http.requests == []  # nothing left the building
    assert summary["weather"] == {"error": "budget"}
    assert world.repo.budget_used(BUDGET_NAME, day) == cap - 0.5
```

No request was made and the counter did not move. The test then moves the clock to the next day, and the poll goes through.

## 8. Heat and rain from an hourly forecast (CON-047)

### 8.1 The idea

USGS and GDACS announce events. A forecast announces nothing: it is 48 rows of numbers per place, and the adapter has to decide whether they amount to a hazard. For heat that is a peak, the highest value in the window. For rain it is a rolling sum, the largest total over any run of consecutive hours, because 60 mm spread over a day and 60 mm in three hours are different dangers. A small example with a window of three hours:

```text
hour      0    1    2    3    4    5    6    7
rain      0    2   10   20   15    3    0    0

window from hour 0:   0 +  2 + 10 = 12        window from hour 3:  20 + 15 + 3 = 38
window from hour 1:   2 + 10 + 20 = 32        window from hour 4:  15 +  3 + 0 = 18
window from hour 2:  10 + 20 + 15 = 45  max   window from hour 5:   3 +  0 + 0 =  3
```

Each window is the previous one plus the hour that enters and minus the hour that leaves: `32 = 12 + 20 - 0`, then `45 = 32 + 15 - 2`. One addition and one subtraction per hour, however long the window.

The forecast also has no id, and the pipeline needs one, because identity is how it knows whether it has already told people. So the adapter invents an identity, and what goes into it decides how often people are alerted. Only the cell: a heatwave alerts once and never again. The cell and the time of the poll: 48 alerts a day.

### 8.2 Why it matters here

Heat and flash rain are the two hazards where the system is its own judge of danger. A mistake is either silence on a deadly day or a false emergency.

### 8.3 How this project does it

`src/hazards/feeds/open_meteo_weather.py` asks for `apparent_temperature` (the "feels like" temperature, which the plan's heat threshold is written in) and `precipitation`, hourly, for 48 hours (`WEATHER_HORIZON_HOURS`), in UTC, for the centre of every active cell, at most 50 cells per request. `evaluate_cell` then does four things for each cell.

**A guard on units.** Every response says which units its numbers are in. `_hours` raises `ValueError(f"unexpected units: {units}")` unless they are `°C` and `mm`. That rejects the one cell (section 2), which is the right size of failure.

**The horizon.** `_hours` keeps only the hours from the start of the current hour to 48 hours later. Hours already past are not a forecast and must not alert.

**Heat.** The peak apparent temperature is compared with `HEAT_TIERS`: 44 °C advisory (the plan's trigger), 47 watch, 50 warning, 53 emergency (the higher three are build choices, D-13).

**Rain.** `_rolling_max` is the sliding window of 8.1:

```python
    running = sum(clean[:window])
    if running > best:
        best, best_at = running, 0
    for i in range(window, len(clean)):
        running += clean[i] - clean[i - window]
        if running > best:
            best, best_at = running, i - window + 1
```

`clean` is the hourly rain with every missing hour counted as zero, "which can only lower the sum": a gap can hide rain but never invent it. The function is called with a window of 24 hours and of 3 hours, and each has its own tiers:

| Tier | Rain in 24 hours | Rain in 3 hours |
|---|---|---|
| advisory | 50 mm (plan) | 25 mm (plan) |
| watch | 100 mm | 50 mm |
| warning | 150 mm | 75 mm |
| emergency | 250 mm | 100 mm |

One of the two is then chosen: "Highest tier wins; on a tie the short burst, which leaves less time." Run the eight hours of 8.1 (followed by forty dry hours) through the real function. The largest 3-hour sum is 45 mm, an advisory. The largest 24-hour sum is 50 mm, also an advisory. A tie, so the burst wins, and the event that comes out is `rain-tkrt-20260701`, advisory, "Extreme rain: 45 mm in 3 hours", with `window_start_utc` `2026-07-01T02:00Z`.

**Identity.** That id shows the invented identity: `external_id=f"rain-{cell}-{day}"` (and `heat-...` for heat), where `day` is the UTC date of the poll. For the real Jacobabad heatwave evaluated on 13 May 2022 it is `heat-tt08-20220513`. Given the rule of chapter 04 that a hazard alerts once per tier: all 48 polls of one UTC day carry the same id, so the first alerts and the rest are dropped; if the forecast worsens and the tier rises, the same id at a higher tier alerts again; and the next UTC day is a new id. That is decision D-16: "During a ten-day heatwave a subscriber at the advisory tier gets one alert a day. That is intended: each day is dangerous again." The event's area is `cells=(cell,)`, one cell with no circle and no distance.

**A limit to be honest about.** Model rainfall at one point misses extremes. `docs/API_NOTES.md` records that the saved Karachi response covers 27 August 2020, a day on which more than 200 mm was reported in the city (a figure given there from memory, not checked). The model's largest 24-hour total in that file is **11.9 mm**. For Swat in the week of the August 2022 floods it is 42.2 mm, under the trigger. The rain trigger will fire rarely on model output (D-10, GAP-04).

### 8.4 What goes wrong without it

Without the units guard: `test_weather_refuses_unexpected_units` serves 120 "degrees" labelled `°F` (about 49 °C). Read as Celsius, 120 is far above the 53 that means emergency. The test demands no event and `rejected == ["meteo:tkrt: ValueError"]`. Without the horizon, yesterday's heat would alert today (`test_weather_looks_only_at_the_horizon_from_now`). Without the 3-hour window, 60 mm falling inside three hours would be an advisory when it is a watch (`test_rain_uses_the_worse_of_the_day_total_and_the_three_hour_burst`). And for identity, `test_gate_b_jacobabad_heatwave_of_may_2022` replays the real weather through the whole pipeline: a poll at 01:00 UTC on 13 May sends "WATCH · Extreme heat", "Feels like: 47.6 °C"; six more polls half an hour apart send nothing; two polls on 14 May send exactly one more.

## 9. Finding the river inside a cell (CON-048)

### 9.1 The idea

The flood feed exists because, as its module docstring says, "rain where you live says nothing about a river that was filled by rain a thousand kilometres upstream days ago." The measure of a river is discharge: the volume of water passing a point each second, in cubic metres per second (m³/s).

The data is GloFAS, the Copernicus flood model, served by Open-Meteo's Flood API. It divides the land into squares about 5 km across and computes how much water flows through each. A square on a big river carries thousands of m³/s; the square next to it, on dry land, carries nothing. A precision-4 cell is about 39 km by 20 km (chapter 02), so it holds a few dozen model squares, and a river crossing it passes through only a handful.

### 9.2 Why it matters here

The system asks one question per cell. If it asks about the cell's centre and the centre is on dry land, the answer is 0.0 m³/s for ever, while the Indus floods ten kilometres away.

### 9.3 How this project does it

This was found, not assumed. On 2026-12-02 nine points around Sukkur were requested, 0.1 degrees apart. The saved answer (`flood/sukkur_grid9_2026-12-02.json`), as a map, with the discharge of 1 December in m³/s:

```text
                 lon 68.625    lon 68.725    lon 68.875
lat 27.775         2132.05          0.02       2117.36
lat 27.675            0.0        2132.05       2127.14
lat 27.575            0.0           0.0           0.0
```

Four points read exactly 0.0, one reads 0.02, and four read the Indus. The river runs diagonally across the grid; a point picked at random misses it more often than not.

So each new cell is searched once. `find_river_point` in `src/hazards/feeds/open_meteo_flood.py` spreads a grid of 7 columns by 4 rows inside the cell (28 points, `geohash.sample_points`), asks in one request for the daily discharge of all 28 over the last 365 days, and keeps the strongest:

```python
        values = [float(v) for v in location["daily"]["river_discharge"] if v is not None]
        mean = sum(values) / len(values) if values else 0.0
        if best is None or mean > best[2]:
            # The API snaps to its own grid; keep the snapped coordinates so
            # every later request hits the same model cell.
            best = (float(location["latitude"]), float(location["longitude"]), mean)
```

Three choices are in there. A whole year is used, not today, "so that a river that only runs in the monsoon is still found in the dry season". The coordinates kept are the ones the API returned (asking for 27.71, 68.85 returns `27.725006, 68.875015`), so every later request lands in the same model square. And the largest mean wins, so there is one river per cell: "A cell with two rivers watches the larger one" (D-08). If even the best point carries under 5 m³/s on average (`FLOOD_MIN_MEAN_DISCHARGE`), the cell is recorded as having no river and is never polled for floods. The search costs `call_weight(28, 365, 1) = 73.0` calls, once.

### 9.4 What goes wrong without it

`test_river_search_picks_the_strongest_sampled_point` runs the search over the real nine-point answer and checks that the chosen point is one of the two reading 2,132, with a mean of 2,107.77, and never a zero. Without the search, a Sukkur subscriber whose cell centre fell on a dry square would have heard nothing from this feed in 2010, the largest flood in the record. `test_build_profile_for_a_cell_without_a_river_costs_one_request` covers the other side: a cell where every point reads zero is marked `has_river=False` after one request, and later polls make no request for it.

## 10. Return periods and a Gumbel fit by hand (CON-049)

### 10.1 The idea

Knowing that the Indus at Sukkur will carry 21,000 m³/s next week is useless alone. For the Indus that is a notable flood; for a small river it would be beyond anything ever seen. A discharge has to be compared with what is normal for that river at that place.

Hydrologists express "how unusual" as a return period. The **T-year flood** is the discharge that has a 1 in T chance of being exceeded in any one year: 1 in 2 for the 2-year flood, 1 in 5 for the 5-year, 1 in 20 (5 %) for the 20-year. The name misleads. A 20-year flood does not come on a schedule; it is a statement about chance, like a die. Two can come in consecutive years. "Once in 20 years on average" is the careful wording, and the one the code uses.

To estimate these levels, take one number from each year of history, the **annual maximum**: the largest daily discharge of that year. Could the levels then be read off the sorted list? The 2-year level, roughly: it is the middle value. But the 20-year level is exceeded in 1 year of 20, and in 29 years that region holds one or two numbers. So a curve is fitted: assume the maxima follow a known shape, use all the numbers to pin it down, read the levels off the curve. The shape used for "the largest of many values" is the **Gumbel distribution**, a standard choice for annual flood maxima. It has a **location** μ (roughly where the bulk sits) and a **scale** β (how spread out the values are), and says the chance that a year's maximum stays at or below x is `F(x) = exp(-exp(-(x - μ) / β))`. The T-year level is the x where that chance is `1 - 1/T`:

```text
level(T) = μ - β × ln( -ln( 1 - 1/T ) )
```

To get μ and β from data the code uses the **method of moments**. A Gumbel distribution has mean `μ + γβ` (γ is Euler's constant, 0.5772) and standard deviation `β × π / √6`. Set those equal to the mean and the standard deviation s of the data and solve: `β = s × √6 / π` and `μ = mean - γ × β`.

### 10.2 Why it matters here

These three levels are the whole flood trigger, and the owner should be able to recompute them with a calculator.

> **Docs and code differ.** `docs/PLAN.md` describes the feed as "river discharge ... vs. flood return-period thresholds", as if the API supplied thresholds. It returns discharge and nothing else. The levels are computed here, once per cell (D-08).

### 10.3 How this project does it

Once the river point is known, `build_profile` requests its daily discharge from `FLOOD_HISTORY_START = "1997-01-01"` to the end of the last full year (10,592 days in 2026, costing 75.66 calls). The data starts in 1997: the fixture `flood/sukkur_history_1984_2025.json` was requested from 1984 on purpose, and the first 4,749 of its 15,341 days are `null`. `annual_maxima` makes one pass, skipping nulls and keeping the largest value of each year. For the Indus at Sukkur (27.725, 68.875), in m³/s:

```text
1997  18,364.38    2007  17,618.75    2017  17,377.00
1998  26,729.07    2008  12,273.40    2018  13,030.66
1999  16,254.49    2009  19,053.62    2019  15,702.63
2000   8,648.68    2010  30,477.97    2020  13,582.13
2001  11,560.13    2011   9,976.00    2021  18,112.40
2002  14,189.57    2012  12,104.99    2022  13,613.44
2003  18,534.32    2013  18,792.18    2023  17,377.00
2004  10,664.96    2014  23,119.64    2024  17,905.05
2005  21,378.62    2015  19,141.56    2025  17,781.80
2006  18,662.79    2016  14,386.99
```

Look at the list before any mathematics. Most years fall between 12,000 and 19,000. Two stand far above the rest: 1998 and 2010. And 2022, the year of the great flood in Sindh, is an ordinary 13,613 (section 12 returns to that).

The fit is in `return_levels`:

```python
    mean = sum(maxima) / n
    variance = sum((x - mean) ** 2 for x in maxima) / (n - 1)
    if variance <= 0.0:
        return None
    scale = math.sqrt(variance) * math.sqrt(6.0) / math.pi
    location = mean - _EULER_GAMMA * scale

    def level(years: int) -> float:
        return location - scale * math.log(-math.log(1.0 - 1.0 / years))
```

Now by hand, with the 29 numbers (computed from the fixture at this commit).

1. **The mean.** The maxima add up to 486,414.22. Divided by 29: **16,772.90**.
2. **The standard deviation.** Square each year's distance from the mean, add the 29 squares, divide by 28 (one less than the count, the usual correction when the mean comes from the same numbers): a variance of 23,026,700.8. Its square root: **s = 4,798.61**. A typical year's worst day is within about 4,800 of the average worst day.
3. **The scale.** `√6 / π = 0.7797`, so **β = 4,798.61 × 0.7797 = 3,741.46**.
4. **The location.** `0.5772 × 3,741.46 = 2,159.63`, so **μ = 16,772.90 - 2,159.63 = 14,613.27**.
5. **The levels.** The term `-ln(-ln(1 - 1/T))` depends only on T:

| T (years) | `-ln(-ln(1 - 1/T))` | level = μ + β × that | Years above it, of 29 | Predicted |
|---|---|---|---|---|
| 2 | 0.36651 | 14,613.27 + 1,371.30 = **15,985** | 17 | 29 / 2 = 14.5 |
| 5 | 1.49994 | 14,613.27 + 5,611.97 = **20,225** | 4 (1998, 2005, 2010, 2014) | 29 / 5 = 5.8 |
| 20 | 2.97020 | 14,613.27 + 11,112.88 = **25,726** | 2 (1998, 2010) | 29 / 20 = 1.45 |

Those are the numbers pinned in `test_return_levels_for_the_indus_at_sukkur`: `(round(q2), round(q5), round(q20)) == (15985, 20225, 25726)`. The last two columns ask whether the curve agrees with the list it was fitted to. Close, not exact, which is what an honest fit to 29 numbers looks like.

Two guards are in the function. With fewer than `FLOOD_MIN_YEARS = 15` years there is no answer, and with no spread at all (a variance of zero) there is nothing to fit. In both cases the cell gets no levels and never alerts.

**The limits.** D-08: "Twenty-nine years is a short record for a 20-year level." The method is sensitive to single large years: with 2010 left out, the same function gives 15,613, 19,221 and 23,902. And all of this is the model's river, not a gauge in the water. The levels suit the forecast they are compared with, because both come from the same model, but neither is a measurement.

### 10.4 What goes wrong without it

A fixed threshold such as "alert above 10,000 m³/s" would fire at Sukkur in 27 of these 29 years and never on the Kabul River at Nowshera, whose largest flood in the same record is 3,096. Reading the 20-year level off the list would put it somewhere between 26,729 and 30,478, decided entirely by two floods. And without the guards, a river with five years of data would be given a "20-year level" that is a guess presented as a threshold (`test_return_levels_need_enough_years_and_some_spread`).

## 11. The cell profile and flood episodes (CON-050)

### 11.1 The idea

Two ideas, both about memory. First: the river search and the history download are expensive and their results do not change from day to day, so they are done once and remembered. The remembered result is the cell's **profile**.

Second: section 8 showed that a hazard without an id needs an invented one. Heat got one identity per day. A flood is not a daily event: in 2010 the Indus at Sukkur stayed above its 2-year level for weeks. One identity per day would send an emergency every morning for a month. One identity per cell for ever would alert for the first flood and never again. The natural unit is the flood itself, from the day the forecast first crosses the lowest level until the river has stayed below it for a while. The code calls that an **episode**.

### 11.2 Why it matters here

Profiling a cell costs about 149 weighted calls; a recurring poll costs 1. Recomputed on every poll, 40 cells polled 8 times a day would cost `40 x 8 x 149 = 47,680` calls, nearly five times Open-Meteo's daily limit. Stored, the same polls cost 320. And the pipeline's promise is "once per hazard per tier"; for that to mean "once per flood", the identity has to last exactly as long as the flood.

### 11.3 How this project does it

`CellProfile` (`src/hazards/common/models.py`) holds the cell, `has_river`, the river point (`river_lat`, `river_lon`), `mean_discharge`, the three levels `q2`, `q5`, `q20`, `years_of_record` and `computed_at`. For the Sukkur cell `tsbv` the drill's profile has `q2 = 15984.6`, `q5 = 20225.2`, `q20 = 25726.2`, the levels of section 10 rounded to one decimal. It is stored as JSON on the cell's item in the active-cell index (chapter 04), so the poller reads all cells with their profiles in one query.

New cells are rationed. `_poll_flood` in `src/hazards/handlers/poll_feeds.py` profiles at most `FLOOD_PROFILES_PER_POLL = 3` unprofiled cells per run, because `3 x 149 = 446` calls stays under the 600 a minute Open-Meteo allows. The rest wait for the next flood poll three hours later, so at most 24 new cells are profiled in a day, and a subscriber in a brand-new cell is not covered for river floods until that cell's turn comes. A budget refusal or a 429 stops profiling for the run.

The recurring part is one request for all river cells (at most 50 per request), 7 days ahead. `evaluate` takes the largest forecast `river_discharge` in the next seven days and compares it with the profile through `FLOOD_TIERS`: above the 20-year level is an emergency, above the 5-year level a watch, above the 2-year level an advisory. Floods have no warning tier (D-13, following the plan). The second variable, `river_discharge_max`, is the highest member of the model's ensemble of forecasts; it is passed along in `metrics` but does not decide the tier.

The identity is the cell plus the day the episode began: in `evaluate`, `started = episode or now.astimezone(UTC).strftime("%Y%m%d")`, then `external_id=f"flood-{profile.geohash4}-{started}"`. The adapter has no memory, so the poller supplies the episode from two small fields on the cell's index item, `flood_episode` (the day it began) and `flood_seen` (the last day the forecast was above the lowest level):

```python
        if entry.flood_episode and entry.flood_seen:
            last = datetime.strptime(entry.flood_seen, "%Y%m%d").replace(tzinfo=UTC).date()
            if (today - last).days <= config.FLOOD_EPISODE_GAP_DAYS:
                episodes[entry.geohash4] = entry.flood_episode
```

`FLOOD_EPISODE_GAP_DAYS = 7`: a cell is still in its episode if the forecast was above the 2-year level within the last seven days. After the poll, each cell that produced an event has `flood_seen` moved to today (one write per cell per day). Follow 2010 at Sukkur through this, as the Gate B replay does:

- **19 July.** The seven-day window first contains a day above 15,985 (25 July, at 17,021). No episode exists, so one starts: `flood-tsbv-20100719`, advisory. Subscribers are alerted.
- **20 to 24 July.** Same id, same tier, twice a day. All repeats, all dropped.
- **25 July.** The window now reaches 31 July, forecast at 26,423, above the 20-year level. Same id, tier emergency: a higher tier of a known hazard, so subscribers are alerted again.
- **26 July to 20 August.** The river peaks at 30,478 on 1 August and recedes slowly. The id never changes, because `flood_seen` keeps moving forward. Nothing is sent.

Five weeks of flood, polled twice a day, produced two messages. This replaced an earlier design that identified a flood by the cell and the ISO week number. The Gate B replay showed it sending an emergency on a Sunday and again on the Monday, because Monday starts a new ISO week and so a new identity (BUG-003 in [chapter 08](08-bugs-and-known-gaps.md)). Any identity built on a calendar boundary has that flaw somewhere.

**Known gap.** A profile is never refreshed, and a cell judged to have no river is never looked at again (GAP-11).

### 11.4 What goes wrong without it

`test_one_city_costs_one_weather_and_one_flood_request` counts requests to the flood host: 3 in a new cell's first cycle (search, history, forecast), exactly 1 in every later cycle. D-08 says so too: the plan's "exactly 1 weather + 1 flood request" holds from a cell's second cycle on. `test_new_cells_are_profiled_a_few_per_cycle` subscribes people in 8 new cells: 3 are profiled after one poll, all 8 after three more. Unrationed, 8 new cells in one run would cost about 1,190 calls inside a minute, double the per-minute cap. With a per-day identity the 2010 replay would have alerted on each of the 33 days from 19 July to 20 August. With episodes, `test_gate_b_2010_indus_flood_escalates_tier_by_tier` asserts the complete list of what a Sukkur subscriber received:

```python
    assert alerts == [("2010-07-19", "ADVISORY"), ("2010-07-25", "EMERGENCY")]
```

## 12. What the real data showed about 2010 and 2022 (CON-051)

### 12.1 The idea

A design should be tested against the cases it was built for, with real data, and the result reported as it is. The flood feed was added to the plan to fix a named blind spot, the "Riverine Flood Blind-Spot Fix (Pakistan Case)", and Gate B asks for a replay of "historical 2022 Pakistan Indus flood discharge". So that was replayed, and the result was not what the plan expected.

### 12.2 Why it matters here

This is the most important thing for the owner to know about the flood feed before telling anyone it protects them. It is decision D-10, marked OWNER DECISION, and GAP-04.

### 12.3 How this project does it

`tests/integration/test_gate_b_drill.py` replays saved history through the real poller, matcher and notifier, stepping a clock a day at a time and polling twice a day. One caveat about the method: the replay serves the model's recorded discharge for the next seven days as if it were the forecast. That is a perfect forecast, so the lead times below are the best case.

**2010 at Sukkur.** The model sees this flood as extreme: 30,478 m³/s on 1 August, the largest value in 29 years. The replay sends an advisory on 19 July, thirteen days before the peak, and an emergency on 25 July, seven days before it, reading in part "Forecast river flow: 26,423 m³/s" and "Above the 20-year flood level of 25,726 m³/s". There is no watch in between, because the window jumps from the 2-year to the 20-year level in one day. All three Sukkur test subscribers get both alerts and a Karachi subscriber gets none. For a flood like 2010 the feed does what it was built to do.

**2022.** The flood the plan names as the reason for this feed is, in this model at Sukkur, below the level that half of all years exceed.

| Place | Model peak in 2022 | 2-year level | 20-year level | Replay result |
|---|---|---|---|---|
| Indus at Sukkur | 13,613 m³/s on 7 July (13,396 on 28 August, at the height of the floods) | 15,985 | 25,726 | no alert |
| Kabul River at Nowshera | 1,591 m³/s on 30 August | 1,545 | 2,726 | one advisory |

`test_gate_b_2022_flood_as_the_model_saw_it_at_sukkur_sends_nothing` asserts `_replay_river(world, date(2022, 8, 1), date(2022, 9, 15)) == []`: six and a half weeks across the height of the disaster, and not one alert. The year's largest value at Sukkur came early, on 7 July, before the replay window opens; the window holds the 13,396 of 28 August, and both are below the 2-year level. D-10 and `docs/API_NOTES.md` give the same two dates. At Nowshera the peak passes the lowest level by 3 %, and `test_gate_b_2022_kabul_river_at_nowshera_is_an_advisory_only` asserts exactly one alert at the lowest tier. That test's own docstring says the real 2022 flood at Nowshera was a record.

**Why.** D-10 offers an explanation and labels it carefully: the 2022 disaster in Sindh came mostly from weeks of rain and from hill torrents, not from a record flow in the Indus itself, and at Nowshera the real river was far above what the model shows. Both statements are marked there as "from memory and were not checked in this session", and they are repeated here with the same caution. The rain feed would not have filled the gap either (section 8).

**What was not done.** The thresholds were not tuned to make 2022 fire. Lowering the levels until the test passed would have been easy, and would have turned every ordinary year into an alert. The result is pinned in two tests so that it stays visible. The owner's choice (D-10) is to accept the limit and say so on the site, or to add a source that reports floods as seen on the ground; D-10 names the Federal Flood Division's daily bulletin and NDMA advisories. Because of section 1, that would be one new adapter.

### 12.4 What goes wrong without it

Without the replay on real data, the project would have shipped with a synthetic test in which a made-up river crosses a made-up threshold, everything green, and a README saying the riverine blind spot was fixed. The first monsoon like 2022 would have shown otherwise, to people who had been told they were covered. The replay turned a false claim into a known limit with a decision attached.

## 13. Testing adapters without a network (CON-052)

### 13.1 The idea

A test that calls a real web service fails when the service is slow, depends on what happened in the world that morning, and cannot be run on a train. A test that uses made-up responses passes for ever and proves only that the code agrees with its author's imagination. The middle way has two parts. Save real responses once, as files (fixtures). And put a seam in the code: every function that needs the network takes the HTTP client as a parameter, so a test can hand it a fake that serves the saved files.

### 13.2 Why it matters here

Every finding in this chapter (ids that change, a bounding box that is not a footprint, four zeros out of nine, nulls before 1997) came from a real response. The tests run on those same responses, so the code is proved against what the services actually send and not against the plan's idea of them.

### 13.3 How this project does it

The seam is `HttpClient` in `src/hazards/common/http.py`, an interface with `get` and `post_json`. The real one, `UrllibHttpClient`, uses Python's standard library (the Lambda package carries no HTTP dependency) and refuses any URL that is not `https`. An HTTP error status is returned as a response; only "no response at all" raises, as `TransportError`. The fake is `FakeHttp` in `tests/support.py`:

```python
    def get(
        self, url: str, *, headers: Mapping[str, str] | None = None, timeout: float = 0.0
    ) -> HttpResponse:
        self.requests.append(url)
        self.request_headers.append(dict(headers or {}))
        for prefix, response in self.routes:
            if url.startswith(prefix):
                return response(url) if callable(response) else response
        raise AssertionError(f"unexpected GET {url}")
```

It routes by URL prefix (`http.route(usgs.BASE_URL, ...)`), and a route can be a fixed response or a function of the URL, which is how the flood replay answers differently for a river search, a history and a forecast. It remembers every request, which is what lets a test assert "exactly one request" or "no request at all": the proof of INV-3 is a count of `http.requests`. And an unexpected URL fails the test, so no test can reach the real network by accident. The budget has a fake too, `MemoryBudget`, a counter with a limit, so adapter tests need no database.

The fixtures are in `tests/fixtures/`, named with their date, and `docs/API_NOTES.md` says how each was obtained. The failures are saved as carefully as the successes: `usgs/error_400.txt` (USGS answers a bad parameter with status 400 and plain text, not JSON), `gdacs/json_api_pool_timeout_400.json`, and `open_meteo/forecast_429_daily_limit.json`. `test_usgs_fetch_handles_empty_text_errors_and_outages` serves an empty result, then the plain-text 400, then a timeout, and checks that the first gives no events and the other two a `FeedError`. The rule for the future is at the top of `docs/API_NOTES.md`: "When a feed changes, capture a new fixture, date it, and add a section here rather than editing the old one."

What this method cannot prove should be said plainly. The fixtures are one day's answers. No forecast response is among them (GAP-01) and no volcano item (GAP-10). Nothing here shows that the deployed functions can reach these services from AWS, or how often Open-Meteo will refuse a shared Lambda address (GAP-13). Those are answered at Gate C, the seven-day live run, which has not started.

### 13.4 What goes wrong without it

Without the seam, the adapters could only be tested live, and `make check` would fail whenever GDACS was down, which `docs/runbook.md` calls "normal for hours at a time". Without real fixtures, the first version of the flood adapter would have passed every test while asking about a cell centre that reads 0.0 m³/s.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-040 | A canonical event model, validated at the border with pydantic | [Section 1](#1-one-shape-for-every-feed-checked-at-the-border-con-040) |
| CON-041 | Adapters and per-item isolation: a failed feed against a rejected item | [Section 2](#2-adapters-and-one-bad-item-con-041) |
| CON-042 | Querying by update time, and identifiers that change (aliases) | [Section 3](#3-usgs-asking-what-changed-and-names-that-change-con-042) |
| CON-043 | Magnitude tiers and the impact radius formula | [Section 4](#4-magnitude-tiers-and-the-radius-formula-con-043) |
| CON-044 | A static feed file, the conditional request (ETag, 304) with a bookmark saved only once the events are queued, and a circle standing in for a footprint | [Section 5](#5-gdacs-a-file-a-conditional-request-and-a-circle-con-044) |
| CON-045 | Rate limits counted per IP address and by weight | [Section 6](#6-how-open-meteo-counts-calls-con-045) |
| CON-046 | A call budget reserved before sending: the circuit breaker | [Section 7](#7-the-call-budget-as-a-circuit-breaker-con-046) |
| CON-047 | Hazards from a forecast: units guard, horizon, rolling sums, and one identity per cell per day | [Section 8](#8-heat-and-rain-from-an-hourly-forecast-con-047) |
| CON-048 | River discharge on a model grid, and the one-time river search | [Section 9](#9-finding-the-river-inside-a-cell-con-048) |
| CON-049 | Annual maxima, return periods and a Gumbel fit by the method of moments | [Section 10](#10-return-periods-and-a-gumbel-fit-by-hand-con-049) |
| CON-050 | The cell profile (expensive work done once) and flood episodes | [Section 11](#11-the-cell-profile-and-flood-episodes-con-050) |
| CON-051 | Replaying real disasters and reporting the result as found | [Section 12](#12-what-the-real-data-showed-about-2010-and-2022-con-051) |
| CON-052 | Real fixtures and a fake HTTP client | [Section 13](#13-testing-adapters-without-a-network-con-052) |

## Check your understanding

1. A USGS response holds 40 features. One has no geometry, and three are quarry blasts. How many entries does `FeedResult.rejected` have, and why are the quarry blasts not among them?
2. An earthquake is published as M 5.4 twelve minutes after it happens and revised to M 6.3 three hours later. Why would the plan's "past 1 hour" query never report the revision, and which parameter of the real query catches it?
3. A poll asks the weather forecast for 50 cells in one HTTP request. How many calls does Open-Meteo count, and how many does this system reserve? What would go wrong if the system counted HTTP requests?
4. The system has reserved 7,990 of its 8,000 calls today, and a weather poll for 12 cells is due. What happens, in order? On another day Open-Meteo answers 429 although the counter reads 3,000. How can that be?
5. The forecast for one cell shows a peak of 45 °C at every poll for three days, then 48 °C at every poll of the fourth day. How many heat alerts does an advisory-level subscriber receive over the four days, and what decides that number?
6. Why does the code fit a Gumbel curve to 29 annual maxima and not take the 20-year level from the sorted list? With the fitted numbers for Sukkur, what tier does a forecast peak of 21,000 m³/s produce?
7. In the 2010 replay the river is above or near the 20-year level for about two weeks and the feed is polled twice a day. Why does a subscriber receive only one emergency? What did the earlier ISO-week design do?
8. The Gate B replay of 2022 at Sukkur sends no alert. Is that a bug in the adapter? What was deliberately not done about it, and what is the owner asked to decide?

<details>
<summary>Answers</summary>

1. One. The feature without geometry raises an exception inside `normalize_feature`, so `normalize` in `src/hazards/feeds/usgs.py` records a reason in `rejected` and continues. The quarry blasts are well-formed but out of scope: `normalize_feature` returns `None` for them, which is neither an event nor a rejection (CON-041).
2. The plan's query selects by origin time. Three hours after the quake it is no longer in "the last hour", so the revised record is never returned. The real query in `build_url` selects with `updatedafter` (records changed in the last 30 minutes) and allows origin times up to seven days back with `starttime` (CON-042, D-15).
3. Fifty, and fifty: `call_weight(50, 2, 2)` in `src/hazards/feeds/open_meteo.py` is `50 x max(1, 2/14 x 2/10) = 50`, matching how Open-Meteo weights requests according to its `X-RateLimit-Cost` header. Counting HTTP requests, the system would record 1 where the service counts 50, and its own counter would be far too low to protect it (CON-045).
4. `get_locations` calls `budget.reserve(12.0, now)` first. `7,990 + 12` would pass 8,000, so the reservation is refused, `BudgetExceededError` is raised and no request is sent. The poller logs it, counts `BudgetRefusals` and reports `{"error": "budget"}`; the counter stays at 7,990 (CON-046, `test_circuit_breaker_refuses_before_sending`). The 429 is possible because Open-Meteo counts per IP address, and Lambda shares outgoing addresses with other AWS customers whose calls count against the same address (CON-045, D-20).
5. Four: an advisory on each of the first three days and a watch on the fourth. The identity built in `evaluate_cell` is `heat-<cell>-<UTC date>`, so all polls of one day are the same hazard and alert once, and each new UTC day is a new hazard (CON-047, D-16). The fourth day's hazard is first seen at the watch tier, so it alerts once. (Had that day begun at 45 °C and risen to 48 °C, it would have sent two: the advisory and then the upgrade.)
6. The 20-year level is exceeded in 1 year of 20; in 29 years only one or two values lie in that region, so reading it off the list trusts two floods completely. `return_levels` uses the mean and standard deviation of all 29 values to place the whole curve (CON-049). 21,000 is above the 5-year level of 20,225 and below the 20-year level of 25,726, so `evaluate` returns a watch (CON-050, `test_flood_tiers`).
7. The event's identity is `flood-tsbv-20100719`, the cell plus the day the episode began, and it stays the same while the forecast has been above the 2-year level within the last seven days (`_poll_flood` in `src/hazards/handlers/poll_feeds.py`). One hazard alerts once per tier, so the emergency goes out once. The ISO-week design changed the identity every Monday, and the replay showed an emergency on a Sunday repeated on the Monday (CON-050, BUG-003, D-08).
8. No. The adapter compares the model's forecast with levels fitted to the model's own history, and in that data the 2022 maximum at Sukkur (13,613 m³/s) is below the 2-year level (15,985). The thresholds were deliberately not tuned to make 2022 fire; the result is pinned in `test_gate_b_2022_flood_as_the_model_saw_it_at_sukkur_sends_nothing`. The owner is asked (D-10) to accept the limit and say so on the site, or to add a source that reports floods as seen on the ground (CON-051).

</details>
