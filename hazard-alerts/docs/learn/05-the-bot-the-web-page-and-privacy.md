# 05. The bot, the web page and privacy

What you will learn:

- What a Telegram bot and a webhook are, and why the webhook answers 200 even when it failed
- How one stored secret becomes three, using a keyed hash called an HMAC
- What the bot replies to every command, and where each reply comes from
- How a place travels from the web page to the bot inside a link, worked by hand for Karachi
- What is stored about a subscriber, what is never stored or logged, what `/stop` removes at once and what only expires
- Why alerts are fixed templates, and how a test proves every figure in them
- How the web page is kept safe from text that arrives in a public feed
- How the one-click unsubscribe link works without a login or a stored token

Before this, read: [chapter 01](01-the-big-picture.md), [chapter 02](02-geohash-and-distance.md) (cells) and [chapter 04](04-the-pipeline-and-the-ledger.md) (the subscriber records and the delivery ledger).

Checked against commit `23fd2cd` of the code repository. Nothing in this chapter has run against Telegram or AWS: no message has been sent to Telegram and nothing is deployed. Every behaviour described here is the behaviour of the code under its tests, against a fake Telegram and a mock of AWS.

---

## 1. A bot and a webhook (CON-100)

### 1.1 The idea

A Telegram bot is an ordinary Telegram account that is driven by a program and not by a person. Telegram gives the program a **bot token** when the bot is created (by talking to an official bot called `@BotFather`). Whoever holds the token can act as the bot: every request to Telegram's Bot API has the token in its address, `https://api.telegram.org/bot<token>/sendMessage` for example.

Sending is the easy half. The other half is hearing what people say to the bot. Telegram calls each thing that happens (a message, a shared location, someone blocking the bot) an **update**. A program can collect updates in two ways. It can ask Telegram again and again whether there is anything new. Or it can give Telegram an address once, and Telegram will send each update to that address as an HTTP POST with a JSON body the moment it happens. That address is a **webhook**.

### 1.2 Why it matters here

The first way needs something that is running all the time to do the asking. This system has nothing that is always running (INV-1, [chapter 06](06-aws-and-the-zero-dollar-design.md)). A webhook fits: a Lambda function that does not exist until Telegram calls it, runs for a fraction of a second and is gone.

### 1.3 How this project does it

The webhook is one Lambda function, `TelegramWebhook`, with a public address called a function URL. The owner tells Telegram about it once, after the first deploy, with `make set-webhook`.

That target runs `set_webhook` in `scripts/ops.py`, which calls Telegram's `setWebhook` method with five settings. `url` is the function URL, read from the deployed stack's outputs. `secret_token` is section 2. `allowed_updates` is `["message", "my_chat_member"]`: Telegram is asked for two kinds of update only, messages, and changes to the bot's membership of a chat (which is how the bot learns it was blocked). `drop_pending_updates` throws away anything that queued up before the webhook existed. `max_connections` is 5, which limits Telegram to five calls at once.

Sending goes through one small class, `TelegramClient` in `src/hazards/common/telegram.py`. Its only method, `send_message`, posts one message in HTML mode and sorts Telegram's answer into five outcomes: `sent`, `blocked`, `rate_limited`, `rejected` and `server_error`. What the notifier does with each is in [chapter 04](04-the-pipeline-and-the-ledger.md).

### 1.4 What goes wrong without it

Without a webhook the bot would be deaf between polls, or something would have to be kept running to listen, which is exactly the standing cost the design forbids. A person who sent `/stop` would wait for the next poll to be unsubscribed, and INV-7 says the record is deleted immediately. One honest limit: `docs/API_NOTES.md` says the client "is written from the documented behaviour and tested against a fake". The first real `/start` is part of Gate C.

## 2. The secret in the webhook, and answering 200 to a failure (CON-101)

### 2.1 The idea

The webhook's address is public. Telegram cannot sign its requests the way AWS services do, so the function cannot tell from the connection who is calling. Telegram offers one tool for this: when the webhook is registered, the owner gives Telegram a secret string, and Telegram sends that string back in a header, `X-Telegram-Bot-Api-Secret-Token`, on every update. A request without the right string did not come from Telegram.

The second idea is about failure. When a webhook answers with an error, Telegram assumes the update was not received and sends it again. That is right for a network fault and wrong for an update the code can never handle: it would be sent again, fail again, and so on.

### 2.2 Why it matters here

An update is an instruction. A forged update saying "chat 5550001 sent `/stop`" would delete a real subscriber. A forged location message would make the bot write to a stranger. The check on the secret is the only thing between the public address and the subscribers table.

### 2.3 How this project does it

`src/hazards/handlers/subscription_api.py`, function `handle_telegram_request`:

```python
    supplied = str(event.get("headers", {}).get(SECRET_HEADER, ""))
    expected = webhook_secret(deps.bot_token())
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        return _response(403, {"ok": False})
    try:
        update = json.loads(_body(event))
    except ValueError:
        return _response(400, {"ok": False})
    try:
        if isinstance(update, dict):
            handle_update(deps, TelegramClient(deps.http, deps.bot_token()), update)
    except Exception as exc:
        # Answer 200 anyway. A 5xx makes Telegram send the same update again
        # and again, which would turn one bad update into a retry storm.
        # Only the kind of error is logged. Its message can quote what the
        # person typed or shared, and that does not belong in a log.
        log("telegram_update_failed", error=type(exc).__name__)
    return _response(200, {"ok": True})
```

Three answers are possible.

- **403** when the header is missing or wrong. Nothing else has happened by then: no table was read and no message was sent. The comparison uses `hmac.compare_digest`, which takes the same time whether the first character is wrong or the last. A plain `==` stops at the first difference, and that tiny difference in timing can be measured and used to guess a secret one character at a time.
- **400** when the body is not JSON. The secret was right, so this came from Telegram or from someone who holds the secret.
- **200** in every other case, including when `handle_update` raised an exception. The failure is written to the log as `telegram_update_failed` and the update is given up. The log line carries only the kind of exception, such as `ValueError`, and not its message: a message can quote what the person typed or shared, a coordinate for instance, and the logging rule of section 6 forbids that.

### 2.4 What goes wrong without it

`tests/integration/test_bot_and_web.py`, test `test_requests_without_the_secret_are_refused_and_do_nothing`, sends a request with the wrong secret and one with no header, and checks both get 403, that no message was sent, and that the bot token was never used. `test_a_failing_update_still_answers_200` sends a location whose latitude is the letter `x`, and an update of a kind the bot does not handle, and checks both get 200.

Two limits. A refused request still starts the function, so it still counts as one Lambda invocation: anyone who learns the address can run up the count. That is GAP-14 in [chapter 08](08-bugs-and-known-gaps.md), and the budgets in [chapter 06](06-aws-and-the-zero-dollar-design.md) are the alarm for it. And keeping only the exception's type is a choice in one line of code: no test checks that a failed update's log line holds no personal data. Other handlers still log an exception's message (`job_failed` and `raw_message_failed`, for example), but what they handle is a queued job or event, not text a person typed.

## 3. One secret, two derived ones (CON-102)

### 3.1 The idea

A **hash** turns any text into a fixed-length string of digits, in a way that cannot be run backwards. SHA-256 gives 64 hexadecimal characters. Anyone can compute a plain hash, so it proves nothing about who made it.

An **HMAC** is a hash with a key. It takes two inputs, a secret key and a message, and gives a tag. Three properties matter: the same key and message always give the same tag; without the key nobody can produce the right tag for a message, even after seeing the tags of other messages; and the tag does not reveal the key. That makes an HMAC a way to turn one secret into many. Use the secret as the key, use a different fixed message for each purpose, and each tag is a new secret that only the holder of the original can recompute.

### 3.2 Why it matters here

The system needs three secret things: the bot token, the webhook secret of section 2, and something unguessable inside each subscriber's unsubscribe link (section 12). The plan allows one stored secret. Deriving the other two means there is nothing more to store, to rotate or to leak (D-19 in `docs/DECISIONS.md`).

### 3.3 How this project does it

`src/hazards/common/telegram.py`:

```python
def _derive(token: str, purpose: str) -> str:
    return hmac.new(token.encode(), purpose.encode(), hashlib.sha256).hexdigest()


def webhook_secret(token: str) -> str:
    """Value for setWebhook's secret_token (1-256 chars of A-Z a-z 0-9 _ -)."""
    return _derive(token, "webhook-secret-v1")


def unsubscribe_token(token: str, chat_id: int) -> str:
    return f"{chat_id}.{_derive(token, f'unsubscribe-v1:{chat_id}')[:32]}"
```

`_derive` is the whole mechanism: the bot token is the key, the purpose is the message, and the result is 64 hexadecimal characters. Hexadecimal uses only `0-9` and `a-f`, which is inside the set of characters Telegram accepts for a webhook secret. The `-v1` in each purpose is a version: if the scheme ever has to change, a new purpose string gives new values without touching the token.

A worked example with the token the tests use, `123456:TEST-TOKEN-not-a-real-one` (computed by running the functions at this commit):

```text
webhook_secret(token)              59487a494e34f8a62177e182bd55c524bd5ba2d36eec8e8d93eff7521b0c9121
unsubscribe_token(token, 5550001)  5550001.6558461b9bb97583379de0e9acf414e6
```

The unsubscribe token has two parts joined by a dot: the chat id in the clear, and the first 32 characters of the HMAC of `unsubscribe-v1:5550001`. The chat id has to be in the clear because the server stores nothing about tokens. `chat_id_from_unsubscribe_token` reads the chat id from the front of the token, recomputes what the whole token should be, and compares the two with `hmac.compare_digest`.

### 3.4 What goes wrong without it

Without a tag, an unsubscribe link would be `?unsub=5550001`, and anyone could unsubscribe anyone by counting. `tests/invariants/test_privacy.py`, test `test_t_unsub_1_one_click_web_unsubscribe`, tries five forgeries, among them the right chat id with a made-up tag, and another chat id with the real tag of this one. All five get 400 and the subscriber is still there.

The cost of deriving is in `docs/runbook.md`: when the bot token is rotated, every old unsubscribe link stops working, because the key changed. `/stop` still works. The token also never expires and is the same every time for the same chat, so whoever can read the confirmation message can unsubscribe that chat. That is all the link can do.

## 4. The conversation, command by command (CON-103)

### 4.1 The idea

A bot conversation is a function from one incoming update to at most one reply. There is no session: each update arrives on its own, possibly in a fresh copy of the function, so everything the bot needs to remember must be in the database.

### 4.2 Why it matters here

The bot is the only place where a person manages a subscription. The web page starts one (section 5) and can end one (section 12); everything else is a message to the bot.

### 4.3 How this project does it

All of it is `handle_update` in `src/hazards/handlers/subscription_api.py`. It looks at the update in this order.

| What arrives | What the bot does | Reply (key in `templates/en.py` and `ur.py`) |
|---|---|---|
| Membership change to `kicked` or `left` | Deletes the subscriber. Blocking the bot is an unsubscribe | none |
| A shared location | Creates the subscriber, or moves an existing one to the new place | `subscribed` |
| `/start` with a valid payload from the web page | Creates or moves the subscriber with the place, lowest tier and language from the link | `subscribed` |
| `/start` with a damaged payload | Nothing is stored | `bad_link`, with a button that shares a location |
| `/start` alone | Nothing is stored | `welcome`, with the same button |
| `/stop` | Deletes the subscriber | `stopped`, or `not_subscribed` if there was none |
| `/help` | Nothing | `help` |
| Anything else from a chat with no subscription | Nothing | `not_subscribed` |
| `/status` | Reads the record | `status`: place, lowest tier, language, date, unsubscribe link |
| `/lang en` or `/lang ur` | Changes the language | `lang_set` in the new language (`lang_usage` for any other argument) |
| `/severity advisory`, `watch` or `warning` | Changes the lowest tier that is sent | `severity_set` (`severity_usage` for any other argument) |
| `/test` | Nothing is stored | a sample alert, labelled as a drill (section 7) |
| Any other text | Nothing | `help` |

Three details are worth knowing. The language of the first reply is a guess from the person's Telegram app (`language_code` beginning with `ur` gives Urdu, anything else English); once a subscriber exists, the stored language wins. A command sent in a group arrives with the bot's name attached, as in `/help@hazard_alerts_test_bot`, and the name is cut off before the command is compared. And `/severity` offers three tiers and not four, because of this table:

```python
# Subscribers choose advisory, watch or warning. Emergencies always arrive.
_CHOOSABLE = {"advisory": Severity.ADVISORY, "watch": Severity.WATCH, "warning": Severity.WARNING}
```

Nobody can set their lowest tier above warning, so nobody can switch emergencies off.

> **Docs and code differ.** `docs/PLAN.md` lists the bot's commands as `/start`, `/location` and `/stop` (Phase 2) and as `/start`, a shared location pin, `/lang`, `/test` and `/stop` (task P2-03). The code has no `/location` command: a place is changed by sharing a location again or by `/start`. D-19 in `docs/DECISIONS.md` records this ("sharing a location with the bot, at any time, sets or moves the place") and records `/status` and `/help` as additions. `/severity` follows from D-13, which lets subscribers choose their lowest tier from advisory, watch and warning.

### 4.4 What goes wrong without it

`tests/integration/test_bot_and_web.py`, test `test_conversation_from_start_to_stop`, walks the whole table in one conversation and checks each reply and what is in the database after it. `test_first_language_follows_the_telegram_client` checks that a person whose app is in Urdu is greeted in Urdu. Both languages must have the same set of messages with the same placeholders; that is `test_both_languages_cover_every_hazard_and_every_message` in `tests/invariants/test_format.py`. A message key missing from one language would be a crash in production for exactly the people using that language.

## 5. A place inside a link (CON-104)

### 5.1 The idea

Telegram has a kind of link called a deep link: `https://t.me/<bot name>?start=<payload>`. Opening it opens the chat with the bot and shows a Start button. When the person presses it, the bot receives the message `/start <payload>`. The payload is the page's one chance to pass something to the bot.

Telegram restricts the payload to at most 64 characters from `A-Z`, `a-z`, `0-9`, `_` and `-`. A coordinate such as `24.86, 67.00` does not fit: there is no dot and no comma, and a minus sign would be confused with the separator. So the coordinate has to be re-expressed as whole numbers that are never negative.

### 5.2 Why it matters here

Because the place travels in the link, signing up needs no request to this system's own server at all. The page never posts a location anywhere. That is D-19, and it is the reason the web API has no sign-up route. It also means the link is built in JavaScript, in the browser, and read in Python, on the server: two implementations of one format, which will drift apart unless something runs both and compares them.

### 5.3 How this project does it

`src/hazards/handlers/subscription_api.py`, function `encode_start_payload`:

```python
    lat_e2 = round((round_coordinate(lat) + 90.0) * 100)
    lon_e2 = round((round_coordinate(lon) + 180.0) * 100)
    return f"v1-{lat_e2}-{lon_e2}-{int(min_severity)}-{lang}"
```

By hand, for the address the tests use in Karachi, latitude 24.8607343 and longitude 67.0011364, with the lowest tier set to watch and the language to Urdu:

```text
latitude    24.8607343   -> rounded to 0.01     24.86
            24.86 + 90   -> never negative      114.86
            114.86 x 100 -> hundredths          11486

longitude   67.0011364   -> rounded to 0.01     67.00
            67.00 + 180  -> never negative      247.00
            247.00 x 100 -> hundredths          24700

tier        watch                               2
language    Urdu                                ur

payload     v1-11486-24700-2-ur                 (19 characters)
```

Adding 90 and 180 moves the ranges from -90..90 and -180..180 to 0..180 and 0..360, so there is never a minus sign. The outer `round` is not decoration. Computers store 0.01 inexactly, so the product is often a hair off a whole number: for latitude -89.98 the expression `(-89.98 + 90.0) * 100` evaluates to 1.999999999999602, and cutting that off would give 1 where 2 is meant. Of the 18,001 possible hundredths of latitude, 4,618 give a product that is not exactly whole.

Reading it back is `decode_start_payload`, which first requires the exact shape:

```python
_PAYLOAD = re.compile(r"^v1-(\d{1,5})-(\d{1,5})-([123])-(en|ur)$")
```

The version `v1`, two numbers of one to five digits, a tier of 1, 2 or 3, and one of two languages. It then divides by 100, subtracts 90 and 180, and refuses anything outside the globe: `v1-99999-24700-2-ur` would be latitude 909.99. A refused payload makes the bot answer `bad_link` and ask for a location in the chat. It never guesses. D-19 uses the same example, `v1-11486-24700-2-ur`, and spells it out as Karachi at 24.86, 67.00, from watch upwards, in Urdu.

The JavaScript twin is `encodeStartPayload` in `web/lib.js`, with the same three lines of arithmetic. `lib.js` holds only pure functions, with no page and no network, and is wrapped so that the same file loads in a browser (as `window.HazardLib`) and in Node (as a module). That is what makes it testable from Python: `tests/unit/test_web.py`, test `test_the_page_and_the_bot_agree_on_the_sign_up_link`, starts Node, loads `lib.js`, and asks it for the payload of ten places (Karachi, Sukkur, Islamabad, Mingora, Sydney, Reykjavik, Ushuaia, the point 0,0 and two points next to the poles) at each of three tiers and two languages, 60 payloads. Each must equal what Python gives for the same input, decode back to the rounded place, and fit Telegram's character rule. A second shared function, `geohashBounds`, gives the corners of a cell so the map can draw it; `test_cell_rectangles_on_the_map_match_the_server` compares it with Python's `geohash.decode_bbox` for seven cells.

### 5.4 What goes wrong without it

If the page wrote the longitude first and the bot read the latitude first, every sign-up would silently subscribe a place on the wrong side of the world, and nothing would crash. `tests/invariants/test_privacy.py`, test `test_the_deep_link_carries_only_the_rounded_location`, pins the Karachi payload to exactly `v1-11486-24700-2-ur`, checks it decodes to (24.86, 67.0, watch, Urdu), and checks five bad payloads are refused: an impossible latitude, version `v2`, tier 4, a fragment of SQL and the empty string. The tier 4 case is the "emergencies always arrive" rule again: a link cannot ask for emergencies only.

The agreement between the two languages is proved for those ten places, not for every number, and on one kind of number they do not agree. Take the input 24.865, 67.005, each written as exactly half way between two hundredths. JavaScript gives `v1-11487-24701-2-en` and Python gives `v1-11486-24700-2-en`. The reason is how a computer stores decimals. The number stored for 24.865 is 24.864999999999998..., a hair below the half. Python's `round` looks at that stored value and goes down, to 24.86. JavaScript first multiplies by 100, the product comes out as exactly 2486.5, and `Math.round` takes a half upwards, to 24.87. Run for this chapter over every value from -180 to 180 that ends in a 5 in the third decimal: the two disagree on 15,706 of them, and JavaScript's answer is the higher one every time.

Nothing breaks, because the bot only ever decodes what the page encoded and never encodes the same place itself, and either answer is within half a hundredth of a degree of the input. The code says so, and gives the same cause as above, in the comment on `roundCoordinate` in `web/lib.js`:

```javascript
  /**
   * Round to 0.01 degrees, about 1 km. Only the rounded value leaves the page.
   * Near a half the two languages can disagree by one hundredth: 24.865 is
   * stored in binary a hair below 24.865, Python rounds that stored value
   * (down) and this function first multiplies by 100, which rounds the
   * product to exactly 2486.5 and then up. The page's choice is what counts:
   * the bot only reads the link.
   */
  function roundCoordinate(value) {
    return Math.round(value * 100) / 100;
  }
```

The cause is the stored value, not a rule about halves. Python's `round` does have a rule for an exact half (it goes to the even digit), but 24.865 never reaches it, because what is stored is not an exact half; and among the 15,706 disagreements above, Python ends on an odd digit 7,494 times. An earlier version of this comment put the difference down to that even-digit rule, and the docstring of `test_the_page_and_the_bot_agree_on_the_sign_up_link` said the two languages "round an exact half differently". Both were corrected at commit `4e9201b`; the docstring now reads "The two languages can round a value near a half differently (24.865 becomes 24.87 in JavaScript and 24.86 in Python, because of how 24.865 is stored in binary), so their encoders can differ by one hundredth on such a value. That is harmless: only the page encodes and only the bot decodes." It ends "The last test in this file pins it", which is `test_a_value_near_a_half_still_reads_back_as_what_the_page_chose` (until `23fd2cd` it said "The second test below" and the test's name spoke of a "half way value", as if 24.865 were stored as an exact half). That test pins the case above: the page's payload is `v1-11487-24701-2-en`, the bot decodes it to (24.87, 67.01, watch, English), and Python's own encoder gives something different, with the comment "Nothing depends on that." The four tests that need Node are skipped, not failed, on a machine without it ([chapter 07](07-tech-stack-and-working-rules.md)).

## 6. Privacy: what is kept and what is not (CON-105)

### 6.1 The idea

The safest personal data is data that was never stored. A location given to the nearest metre says which building someone is in. A location rounded to two decimal places of a degree says which neighbourhood. For deciding whether a flood or an earthquake reaches someone, the neighbourhood is enough. One hundredth of a degree of latitude is 1.11 km, and rounding moves a point by at most half of that on each axis.

### 6.2 Why it matters here

INV-7 has two halves: coordinates are rounded to 0.01 degrees before storage, and `/stop` deletes the record immediately. A system that sends alerts about disasters will be used by people who have reasons to be careful about who knows where they are.

### 6.3 How this project does it

**Rounding happens at every door.** `src/hazards/common/dynamo.py`:

```python
def round_coordinate(value: float) -> float:
    """INV-7: coordinates are rounded to 0.01 degrees before they are stored."""
    return round(float(value), COORDINATE_DECIMALS)
```

`COORDINATE_DECIMALS` is 2. Rounding is done in three places: in the page before the link is built (the JavaScript twin, `roundCoordinate`), in `encode_start_payload`, and in `Repository.upsert_subscriber` before anything is written. The third matters most. When someone shares a location inside Telegram, Telegram sends the bot the precise point; it is in the function's memory for a moment and is rounded before it reaches the table. The Karachi test address moves 0.14 km when rounded.

Rounding must not cost anyone an alert. A point can move by up to 0.79 km (half a step on both axes at the equator), so the matcher widens every circle by `ROUNDING_SLACK_KM`, 0.8 km ([chapter 04](04-the-pipeline-and-the-ledger.md)). Rounding can add an alert at the very edge of a circle and can never remove one.

**What is stored** is one item, shown here as it is in the table after the Karachi sign-up:

```text
PK            GH4#tkrt
SK            SUB#7d9eaba0778c989b
chat_id       5550001
lat_rounded   24.86
lon_rounded   67.0
geohash6      tkrtkt
lang          en
min_severity  advisory
place_label   (empty)
created_at    2026-12-02T13:30:00Z
active        true
```

plus a pointer item from the chat to that item, and a counter of subscribers for the cell. `geohash6` is computed from the rounded point, not from the precise one. The chat id is the one thing that identifies a person, and it has to be there: it is the address alerts are sent to.

**What is not stored**: the precise location, a name, a username, a phone number, or the text of any message. The code never reads those fields of an update. `place_label` exists in the model but no code path fills it at this commit.

**What is never logged** is a rule at the top of `src/hazards/common/logging.py`: "never log a chat id or a coordinate. Log the subscriber id and the cell instead." The sign-up line is `log("subscribed", subscriber_id=sub.subscriber_id, cell=sub.geohash4, via="location")`. The subscriber id is the first 16 characters of the SHA-256 hash of `tg:<chat id>`, and the cell is a rectangle of roughly 39 by 20 km.

**What `/stop` deletes.** `Repository.delete_by_chat` removes the pointer and the subscriber item and lowers the cell's counter, in one transaction, so no half-deleted state can exist. What is left in the subscribers table is the counter item for the cell, now at zero, with no chat id and no coordinate in it. The same deletion runs from three other places: the one-click link, the bot being blocked or removed, and the notifier when Telegram says a chat can no longer be reached.

The plan's words for this (INV-7) are that `/stop` "deletes the subscriber record immediately". D-21 in `docs/DECISIONS.md` sets out exactly what that covers and what it does not. It has two halves: what goes at once, and what is left to expire.

**What goes at once.** Three things, in the one transaction above: the subscriber item (place, language, lowest tier), the pointer from the chat, and the person's share of the cell's count. From that moment the matcher cannot find the person, so no new alert can be made for them.

That leaves alerts that were made a moment before. The matcher puts one job per subscriber on the notification queue, and a job carries the chat id, the language and the distance with it, so that the notifier can render and send without looking the subscriber up ([chapter 04](04-the-pipeline-and-the-ledger.md)). The docstring of `NotificationJob` in `src/hazards/common/models.py` puts it exactly: the notifier "never reads the events table. It reads one thing from the subscribers table: whether the chat is still subscribed (D-21)." A job that was waiting when the person sent `/stop` would once have been sent anyway. That was BUG-016 in [chapter 08](08-bugs-and-known-gaps.md). Now the notifier asks, immediately before every send, whether the chat still has a subscription. `src/hazards/common/dynamo.py`:

```python
    def is_subscribed(self, chat_id: int) -> bool:
        """One consistent read of the chat's pointer item. The notifier asks
        this just before sending, so that an alert already waiting in the
        queue is not sent to someone who has since sent /stop."""
        item = self._db.get_item(
            TableName=self._subs,
            Key=self._pointer_key(chat_id),
            ConsistentRead=True,
            ProjectionExpression="PK",
        ).get("Item")
        return item is not None
```

The pointer is the one item `/stop` deletes that is found by chat id alone, so its absence is the sign. The read is **consistent**: DynamoDB normally may answer a read from a copy that is a moment behind, and `ConsistentRead=True` asks for the latest write instead, so a `/stop` sent a second ago is seen. `ProjectionExpression="PK"` asks for the key only, since only the item's existence matters. The notifier, in `process_job` in `src/hazards/handlers/send_telegram.py`, uses it after the expiry check and before the alert is rendered:

```python
    if not deps.repo.is_subscribed(job.chat_id):
        # They sent /stop after this job was queued. /stop means stop.
        deps.repo.finish_delivery(**ledger, status="unsubscribed", now=now)
        log("alert_dropped_unsubscribed", hazard_id=job.event.hazard_id)
        return "done"
```

The job is recorded in the delivery ledger with the outcome `unsubscribed` and counted as done, so it is not retried. The cost is one read on the subscribers table for each job that gets this far, and D-02 counts it: "one read unit for an item this small. At about 2 alerts a second that is well inside the table's 7."

**What only expires.** Three things can outlive `/stop`, and D-21 tables them:

| What | Where | Gone after |
|---|---|---|
| One row per alert handled, "whether sent, refused by Telegram, expired, or dropped after `/stop` (that last row is written by the drop itself)": the subscriber id, the hazard, the time, Telegram's message number when there is one | `Deliveries` table | 14 days (`DELIVERY_TTL_DAYS`, the table's time to live) |
| A job that failed three times: the chat id, the cell, the distance and the alert | Notification dead-letter queue | 14 days (`retention_period` of `NotificationDlq` in `infra/stack.py`), or a redrive |
| Log lines with the subscriber id and the cell, never the chat id or a coordinate | CloudWatch Logs | 7 days (`RetentionDays.ONE_WEEK` on every function's log group in `infra/stack.py`) |

The second row is the exception to what follows: a dead job is the job as the matcher made it, chat id included, and it exists only if that person's alert failed three times (a rejection by Telegram, or the untried returns of GAP-16, [chapter 04](04-the-pipeline-and-the-ledger.md)). D-21 adds what a redrive does with it: "a job older than three hours is then recorded as expired, not sent". A job younger than that meets the subscription check, finds no pointer, and is recorded as `unsubscribed`; either way nothing is sent.

The other two hold no coordinate and no chat id. Both hold the subscriber id, and D-21 is plain about what that is: the first 16 hex digits of a SHA-256 of `tg:<chat id>`, which "is not a secret and not anonymous: someone who holds the table and guesses a chat id can compute it." It is derived from the chat id on purpose, so that a person who leaves and comes back during a long event is recognised by the ledger and not alerted for that event a second time ([chapter 04](04-the-pipeline-and-the-ledger.md)). A random id would forget them.

Why not delete the ledger rows and logs too? The ledger rows could be deleted: D-21 offers it to the owner, "at the cost of one query and some writes per unsubscribe", and with it the loss of that protection against a second alert. D-21 offers no such step for the logs; they age out after seven days. D-21 is marked "proposed", so whether "immediately" should also cover the ledger is the owner's call.

### 6.4 What goes wrong without it

`tests/invariants/test_privacy.py`, test `test_t_priv_1_only_rounded_coordinates_are_ever_stored`, shares the precise address, pushes an earthquake through the whole pipeline so that every table and both queues have seen the subscriber, then reads back everything stored and checks that none of four fragments of the precise numbers (`24.8607`, `67.0011`, `8607343`, `0011364`) appears anywhere. It also captures the log output and checks that neither the chat id nor the strings `24.86` and `67.0` are in it. A property test checks on 200 random points that rounding moves a point by no more than the matcher's slack. `test_t_unsub_1_stop_deletes_the_record_immediately` checks that three items exist after sign-up, that only the bare counter remains after `/stop`, that the next earthquake in that place alerts nobody, and that a second `/stop` is harmless.

`test_t_unsub_1_an_alert_already_queued_is_not_sent_after_stop` covers the queue. It signs up the test chat and a neighbour at the same rounded place, lets an earthquake through the matcher so that two jobs wait in the notification queue, and then sends `/stop` from the test chat before the notifier runs. The test chat receives no alert, the neighbour receives one, the notification queue and its dead-letter queue both end empty, and the test chat's ledger row says `unsubscribed`. Without the check the stopped chat would have received an earthquake alert seconds after the bot confirmed it was unsubscribed.

Three things are worth knowing about the check, and D-21 states each of them:

- Dropping a queued job writes a ledger row: the claim, then the outcome `unsubscribed`. So `/stop` can be followed by a new row under the person's subscriber id, which expires 14 days later like the rest. That is the "written by the drop itself" of D-21's first row.
- The check and `/stop` can cross. D-21, under "Two edges": "The check is made just before the request to Telegram, so a `/stop` that arrives during that one request does not stop that one alert." The window is the length of one call to Telegram, at most the 8 second timeout of [chapter 04](04-the-pipeline-and-the-ledger.md).
- The check asks whether the chat is subscribed, not where. D-21's second edge: "someone who moved their place after an alert was queued for the old one still gets it." Moving is not leaving, so the job is still sent, for the place the person has left.

Outside this system, two other parties see something. Searching for a city on the page sends the search text from the visitor's browser to Open-Meteo's geocoder, and looking at the map fetches tiles from OpenStreetMap.

## 7. Alerts as fixed templates (CON-106)

### 7.1 The idea

There are two ways to turn an event into a sentence. A language model can be asked to write one. Or the sentence can be written once by a person, with gaps, and the program fills the gaps. The first reads better. The second cannot say anything its author did not write.

One more idea is needed, because the gaps are filled with text from other people's feeds. The alert is sent to Telegram in HTML mode, where `<b>` means bold and `<a href=...>` makes a link. **Escaping** replaces the characters that mean something in HTML with harmless spellings: `<` becomes `&lt;`, `>` becomes `&gt;` and `&` becomes `&amp;`. Telegram then shows the original characters and treats none of them as markup.

### 7.2 Why it matters here

An alert is read by someone deciding what to do in the next minutes. A model that writes "magnitude 7.1" for a 6.1, or adds "evacuate now" because alerts often say that, has done harm that no later correction undoes. INV-6 therefore keeps models out of the path entirely: the words are fixed and every number is copied from the event. Escaping matters for a second reason besides safety: a stray `<` in a title would make Telegram reject the whole message as badly formed, which is an alert not delivered.

### 7.3 How this project does it

The numbers are chosen once, for every language, by `facts` in `src/hazards/templates/common.py`:

```python
def facts(event: NormalizedHazardEvent, distance_km: float | None) -> list[Fact]:
    """The figures of an alert, in display order, the same for every language."""
    m = event.metrics
    out: list[Fact] = []
    if "magnitude" in m:
        out.append(Fact("magnitude", fmt_magnitude(float(m["magnitude"]))))
    if "depth_km" in m:
        out.append(Fact("depth_km", fmt_one_decimal(float(m["depth_km"]))))
```

A `Fact` is a key and an already formatted value. The function walks the event's metrics in a fixed order and formats each one with a small function from the same file: one decimal for magnitude, depth and temperature; whole numbers with thousands separators for wind, rain and river flow; whole kilometres for distance, with `<1` under 500 m; and UTC for the time.

Each language file then supplies only the words around a value. For the key `depth_km`, `_fact_line` in `src/hazards/templates/en.py` returns `f"Depth: {fact.value} km"` and the one in `ur.py` returns `f"گہرائی: {fact.value} km"`. Since both are given the same list of facts, a figure cannot differ between the languages. `ur.py` keeps Western digits and international units (km, m³/s, mm, °C) on purpose, "so a figure reads the same in both languages and matches the official source the alert links to".

The real alert for the magnitude 6.0 Hindu Kush earthquake of 2023-01-05, taken from the saved USGS fixture and rendered at this commit for a subscriber 17.4 km away. English:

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

Urdu, for the same event:

```text
🟠 <b>خبردار · زلزلہ</b>
M 6.0 - 44 km S of Jurm, Afghanistan

شدت: 6.0
گہرائی: 203.0 km
آپ کے مقام سے فاصلہ: 17 km
وقت: 2023-01-05 14:25 UTC

<b>کیا کریں:</b> اگر جھٹکے محسوس ہوں تو جھک جائیں، کسی مضبوط میز کے نیچے پناہ لیں اور اسے تھامے رکھیں۔ مزید جھٹکے آ سکتے ہیں۔ متاثرہ عمارتوں سے دور رہیں۔

ماخذ (USGS): https://earthquake.usgs.gov/earthquakes/eventpage/us7000j2b9
یہ عوامی ڈیٹا سے خودکار اطلاع ہے، سرکاری انتباہ نہیں۔
اطلاعات بند کرنے کے لیے /stop بھیجیں۔
```

The `<b>` tags are Telegram's markup for bold; a subscriber sees bold text, not the tags. Every alert has the same parts in the same order: a heading with the tier and the hazard, the event's title, the facts, one safety action for that kind of hazard, the source with its link, a line saying this is not an official warning, and the way out. The title is the same in both versions, because it is quoted and not translated. That holds for the titles this system writes itself too: a heat event's title is `Extreme heat: feels like 47.6 °C` in an Urdu alert as well. The safety sentences are a fixed table, one per hazard, with a comment above it in `en.py`: "Nothing here tells anyone to evacuate; that call belongs to local authorities."

Escaping is one function in `src/hazards/templates/common.py`:

```python
def safe(text: object) -> str:
    """Escape feed text for Telegram's HTML parse mode."""
    return escape(str(text), quote=False)
```

In `render_alert`, three things pass through `safe`: the title, every fact line and the source link. The headings and the safety sentence do not, because they are constants in the code that contain the intended `<b>` tags. A real consequence: a GDACS link contains `&`, so in the message as sent it reads `...report.aspx?eventtype=FL&amp;eventid=1104310`, and Telegram turns that back into `&` when it displays the link. The format test at first compared the escaped form with the raw link and failed for that reason, which is BUG-006 in [chapter 08](08-bugs-and-known-gaps.md).

A drill is labelled by the first lines of `render_alert`: if `event.source == "drill"`, the alert begins with the line `🧪 <b>TEST ALERT. This is a drill. There is no real hazard.</b>` (or its Urdu counterpart). An event has the source `drill` in two cases only: the sample sent by `/test`, and an event injected by the owner with `make inject-drill` ([chapter 07](07-tech-stack-and-working-rules.md)). The banner depends on the source and on nothing else, so a drill cannot be sent without it and a real event cannot carry it.

### 7.4 What goes wrong without it

`tests/invariants/test_format.py`, test `test_feed_text_cannot_inject_markup`, gives an earthquake the title `M 5.4 <b>bold</b> & <a href='x'>link</a>` and checks that no `<a href` survives in either language. `test_a_drill_is_labelled_as_a_drill_in_both_languages` checks the banner is the first line of a drill in English and in Urdu and is absent from a real alert. An unlabelled test message about a magnitude 5.8 earthquake "near your location" is the kind of mistake that makes people stop believing the service.

What no test can check is whether the Urdu reads well. D-12 is an open owner decision: the Urdu texts "were written during the build and were not read by a native speaker". They are tested for structure only. Read `src/hazards/templates/ur.py` and the `ur` block in `web/app.js` before launch; the safety sentences matter most.

## 8. T-FMT-1: every figure, in both directions (CON-107)

### 8.1 The idea

"The alert shows the right numbers" hides two different claims. One: every number the event has is in the text. Two: every number in the text came from the event. A test of only the first would pass a template that adds a number of its own, "stay 50 km away" for instance. A test of only the second would pass a template that forgot the depth. Checking both directions closes both gaps.

### 8.2 Why it matters here

This is the test behind INV-6. It is what lets the owner change the wording of a template and know from `make check` alone that no figure was lost or invented.

### 8.3 How this project does it

`tests/invariants/test_format.py` first builds the list of events to check: every event the adapters produce from the saved real feed files, plus two flood events and one rain event. That is 74 events: 44 earthquakes from USGS, 26 GDACS items (15 floods, 7 cyclones, 4 earthquakes), 2 river floods, 1 heatwave and 1 extreme rain.

Then `expected_figures` works out what each alert must contain, written a second time and independently of the templates (`f"{float(m['magnitude']):.1f}"` and so on), and `_numbers_in_body` collects every number that is actually in the rendered text, after removing what is quoted from the feed (the title and the link), the timestamps, the unit `m³/s` and the phrase `<1 km`. The core of the test is two lines:

```python
        assert expected <= found, f"{event.hazard_id}: missing {expected - found}"
        assert found <= expected, f"{event.hazard_id}: unexplained {found - expected}"
```

`<=` between two sets means "is contained in". The first line fails if a figure is missing, the second if the text holds a number nobody can account for. The test runs for both languages and for four distances (none, 0.2 km, 17.4 km and 1,234.6 km), so the `<1` case and the thousands separator are both exercised.

Three more tests stand beside it. A property test generates 200 random magnitudes, depths and distances, renders the alert, reads the numbers back out of the text and checks they are within rounding of what went in. Another checks that every alert in both languages has its safety sentence, its tier and hazard labels and `/stop`, is under Telegram's limit of 4,096 characters, and never contains "evacuate now". The last, `test_the_english_alert_reads_as_designed`, pins the whole English text of section 7 character for character.

### 8.4 What goes wrong without it

The limits are worth knowing. The test checks numbers, not words: it cannot tell whether a safety sentence is good advice or whether the Urdu is correct. And it deliberately removes timestamps before the general check, since a date is full of digits. A time in the right format with the wrong value, an hour off for instance, would pass it. The time is compared with its source only in the one pinned alert.

## 9. A page with no build step, and text that stays text (CON-108)

### 9.1 The idea

Many web pages are produced by a build: a program that turns source files into the files a browser receives, pulling in hundreds of packages on the way. A page with **no build step** is the files as written. What is in the repository is what the browser gets.

A script can put a string on a page in two ways. `element.innerHTML = s` hands the string to the browser's HTML parser: if `s` contains tags, they become real elements, scripts included. `element.textContent = s` puts the characters on the page as characters, whatever they are. The first is how cross-site scripting happens. The second cannot cause it.

A **content security policy** (CSP) is the second line of defence, for the day the first one fails. It is a header the server sends with a page. It tells the browser what that page is allowed to load and run, and the browser enforces it. If the policy says scripts may come only from the page's own site, a script injected from anywhere else does not run.

### 9.2 Why it matters here

The page shows event titles, which come from USGS and GDACS, and it handles an unsubscribe token. It should show feed text and never interpret it. It also has to load fast on a weak mobile connection. Few files, text-only writes and a strict policy serve all three.

### 9.3 How this project does it

The whole page is `web/index.html`, `web/styles.css`, `web/lib.js`, `web/app.js`, an icon, and one outside library, Leaflet 1.9.4 (the map), copied into `web/vendor/leaflet/`. No script or stylesheet is fetched from another site when the page loads. `tests/unit/test_web.py`, test `test_the_vendored_map_library_is_the_released_file`, pins the SHA-256 of the copied Leaflet file, so a changed copy fails the build.

`web/app.js` never uses `innerHTML`. Every piece of text is set with `textContent` on an element the script created. The one place where that needed care is the map:

```javascript
    // A text node, never a string: Leaflet would parse a string as HTML, and
    // the title comes from a public feed.
    const label = document.createElement("span");
    label.textContent = t("tier_" + hazard.severity) + " · " + hazard.title;
    shape.bindTooltip(label);
```

Leaflet's `bindTooltip` accepts either a string or an element, and it parses a string as HTML. So the code builds an element, sets its text, and passes the element. That is BUG-007 in [chapter 08](08-bugs-and-known-gaps.md). Links get a separate check, because a link's danger is in its address and not in its text: a source link is made clickable only if `/^https:\/\//.test(hazard.url)`, since an address beginning `javascript:` would run script when clicked.

The policy is one constant in `infra/stack.py`, attached to every response by CloudFront:

```python
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "img-src 'self' data: https://tile.openstreetmap.org; "
    "connect-src 'self' https://geocoding-api.open-meteo.com; "
    "style-src 'self'; script-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
```

| Directive | What it allows | What it forbids |
|---|---|---|
| `default-src 'self'` | Anything not named below, from this site only | Every other origin, by default |
| `img-src` | Images from this site, images embedded as data, and map tiles from OpenStreetMap | Images from anywhere else |
| `connect-src` | Requests from script to this site's API and to Open-Meteo's place search | Sending data anywhere else, which is what a data-stealing script needs |
| `script-src 'self'` | Script files from this site | Scripts from other sites, and all inline script, including `onclick="..."` attributes |
| `style-src 'self'` | Stylesheet files from this site | Inline `<style>` blocks and `style="..."` attributes |
| `frame-ancestors 'none'` | Nothing | Any site showing this page inside a frame, the basis of click-hijacking |
| `base-uri 'none'` | Nothing | A `<base>` tag that would redirect the page's relative links |
| `form-action 'none'` | Nothing | Any form posting anywhere; the search form is handled by script |

The policy contains neither `unsafe-inline` nor `unsafe-eval`, the two words that switch most of its protection off. The same response headers policy adds four more headers: no content type guessing, no framing, no referrer sent to other sites, and HTTPS only for 365 days.

### 9.4 What goes wrong without it

`tests/unit/test_web.py`, test `test_feed_text_is_never_written_as_html`, reads `app.js` as text and fails if `innerHTML`, `insertAdjacentHTML` or `document.write` appears anywhere in it, and requires the tooltip line above to be present. It is a blunt test (it searches the source, it does not run a browser) and it is enough to stop the mistake coming back in a later edit.

A policy and a page can also disagree, and then the page breaks in the browser while every server test passes. `test_the_page_loads_nothing_the_content_security_policy_forbids` reads `index.html` and checks there is no inline script, no `<style>`, no `style=` attribute and no `on...=` attribute; that the scripts and stylesheets are exactly the five local files; and that every outside host `app.js` talks to is named in the policy. The local dev server (`scripts/dev_server.py`, [chapter 07](07-tech-stack-and-working-rules.md)) sends the same policy, "so a CSP mistake shows up here and not after a deploy". The policy as CloudFront will send it has not been seen in a browser, because nothing is deployed.

## 10. Right-to-left text and the bdi element (CON-109)

### 10.1 The idea

Urdu is written from right to left. Numbers and Latin words inside it still run left to right. Browsers decide the order of each run of characters with a standard set of rules, and those rules have to guess about characters that belong to neither direction: spaces, commas, colons, hyphens. In a right-to-left sentence, `2026-12-02 14:05 UTC` is several left-to-right runs separated by neutral characters, and the rules may lay those runs out from right to left, so that the time appears before the date or the parts of a coordinate swap.

The HTML element `<bdi>` (bidirectional isolate) tells the browser: treat what is inside as one unit, work out its direction on its own, and do not let the surrounding text reorder it.

### 10.2 Why it matters here

The page shows dates and coordinates inside Urdu sentences. A coordinate shown as `68.86, 27.70` when the person chose `27.70, 68.86` is a wrong place, shown back to them as confirmation.

### 10.3 How this project does it

Switching language sets two attributes on the whole page, in `applyLanguage` in `web/app.js`: `lang`, and `dir`, which is `rtl` for Urdu. `dir="rtl"` mirrors the layout. `lang="ur"` lets the stylesheet choose an Urdu typeface and a taller line (`:lang(ur)` in `web/styles.css` sets a line height of 2.1, because the Nastaliq script is tall).

Values are inserted by `fill`, which wraps each one:

```javascript
      if (name && values && name in values) {
        const value = document.createElement("bdi");
        value.textContent = values[name];
        node.append(value);
      } else if (part) {
        node.append(part);
      }
```

A translated sentence such as `منتخب مقام: {lat}, {lon}` is split at its placeholders. The fixed parts are appended as text and each value goes into its own `<bdi>`. Event titles, which are usually English even on the Urdu page, get `dir="auto"` so the browser picks the direction from the title's own first letter.

### 10.4 What goes wrong without it

This was BUG-008 in [chapter 08](08-bugs-and-known-gaps.md): dates and coordinates were reordered on the Urdu page, and `fill` is the repair. No automated test covers it, because the reordering happens in the browser's layout and the tests do not run a browser. If it came back, it would be noticed only by someone looking at the Urdu page. Telegram messages have no `<bdi>`. Whether a line such as `گہرائی: 203.0 km` displays in the intended order in Telegram's apps is not known yet, since no message has been sent.

## 11. The public list of recent hazards (CON-110)

### 11.1 The idea

A **cache** keeps a copy of an answer so the next person asking the same question gets the copy and the work is not done twice. A cache at the edge is one run by the content delivery network, in front of the server. The server says how long an answer may be reused with a `Cache-Control` header: `public, max-age=300` means anyone may reuse this for 300 seconds.

### 11.2 Why it matters here

The map of the last seven days is the same for every visitor, and it is the one part of the page that reads the database. Without a cache, each visitor would cost a Lambda invocation and a database read, and a busy day could exhaust an index that has two read units ([chapter 06](06-aws-and-the-zero-dollar-design.md)).

### 11.3 How this project does it

`src/hazards/handlers/subscription_api.py`, function `handle_web_request`:

```python
    if method == "GET" and path == "/api/hazards/recent":
        # Five minutes at the edge: the table is read at most 12 times an
        # hour however many people open the map.
        return _response(200, recent_hazards(deps, deps.clock()), "public, max-age=300")
```

Twelve is 60 minutes divided by 5. `recent_hazards` makes one query for everything issued in the last seven days (`RECENT_FEED_DAYS`), keeps only the highest tier seen of each hazard, and returns the newest first. Its docstring ends "Contains no subscriber data at all": the function reads only the events table. Why the index behind it is keyed by time and not by cell is D-05.

The map shows the stored copy of each tier of an event, so that copy has to follow the feed. A revision into a higher tier is a new item and an alert ([chapter 04](04-the-pipeline-and-the-ledger.md)). A revision inside the same tier, an earthquake going from magnitude 5.6 to 5.9 (both watch), alerts nobody, but the map should still show 5.9. When the matcher meets a known event again, `claim_event` in `src/hazards/common/dynamo.py` calls `_refresh_event`, which rewrites the stored title, figures and place if the title or the figures changed, and the stored centre and radius if the circle changed, so the map draws the revised circle. A circle that grew is also matched again, so that the people it newly reaches are alerted once; that is the answer `widened`, in [chapter 04](04-the-pipeline-and-the-ledger.md). Its docstring ends "Most re-polls need none of this and write nothing": when nothing changed and the expiry is not close, no write is made.

The whole web API is four answers: that list, a health check at `/api/health`, the unsubscribe of section 12, and 404 for everything else. There is no route that lists, counts or looks up subscribers.

On the page, `loadEvents` in `web/app.js` fetches the list, draws each hazard on the map (the cells of a weather or flood event as rectangles, anything else as a circle of its radius) and lists the first eight, with a button to show the rest. If the request fails the page says "The list could not be loaded. Alerts are not affected."

### 11.4 What goes wrong without it

`tests/integration/test_bot_and_web.py`, test `test_recent_feed_shows_each_hazard_once_at_its_highest_tier`, sends one earthquake at magnitude 5.4 and again at 6.3, another elsewhere, and one that is eight days old. The answer must list two hazards, show the first at its higher tier with magnitude 6.3, leave out the old one, carry the cache header, and contain neither the test subscriber's chat id nor the word `subscriber`. `test_web_api_routes` checks that `/api/subscribers` is a 404. `tests/invariants/test_dedupe.py`, test `test_t_dedupe_2_a_revision_inside_the_same_tier_is_silent`, sends magnitude 5.6 and then 5.9, checks that each subscriber had one alert, and reads the stored event back with the title `M 5.9 - test earthquake` and the magnitude 5.9 in its figures. It then asks `claim_event` about 5.9 once more, with `update_item` on the repository's DynamoDB client wrapped so that every call is recorded, and asserts that the answer is `duplicate` and that no write was made. An earlier version compared the table's item count instead, which an update never changes, so it could not have noticed a needless rewrite; the test now counts the writes themselves. Whether CloudFront really serves the copy for five minutes is configuration that has only been checked as text in the template, not observed.

## 12. One-click unsubscribe, and a header the browser must compute (CON-111)

### 12.1 The idea

Leaving should be easier than joining. A link that works without opening Telegram, without a login and without typing anything, is the lowest bar there is. What makes it safe is section 3: the link carries a token only this system could have made for that chat.

### 12.2 Why it matters here

It is the second half of INV-7 for a person who has lost access to the chat or does not want to open it. The link is in the confirmation message and in every `/status` reply.

### 12.3 How this project does it

The link is the site's address with `?unsub=<token>`. Opening it does not unsubscribe. `setUpUnsubscribe` in `web/app.js` sees the token, shows a panel that says what will happen, and waits for the button. A link can be opened by things other than its owner (a preview in a chat app, a mail scanner), and with this design none of them deletes anything.

On the click, the page posts the token:

```javascript
        const response = await fetch("api/unsubscribe", {
          method: "POST",
          // The API only accepts requests that CloudFront signed, and
          // CloudFront can only sign a body whose hash the browser supplies.
          headers: { "content-type": "application/json", "x-amz-content-sha256": await sha256Hex(body) },
          body,
        });
```

The extra header needs explaining. The web API's function URL is private: it accepts only requests that the CloudFront distribution has signed ([chapter 06](06-aws-and-the-zero-dollar-design.md), D-04). The signature covers a hash of the request body, and for a POST the caller must supply that hash in `x-amz-content-sha256`. So the page computes the SHA-256 of the exact body it is about to send, using the browser's built-in `crypto.subtle`. This is also the reason Telegram cannot use the private URL and has its own public one: Telegram cannot be asked to add that header.

On the server, `handle_web_request` passes the token to `chat_id_from_unsubscribe_token`. A forged token gets 400 with `bad_token`. A valid one calls `delete_by_chat` and gets 200, and gets 200 again if used a second time; the comment in the code reads "The same answer whether or not a record existed: the link works once and stays harmless afterwards." Giving the same answer both times also means the response does not reveal whether a chat is currently subscribed. After success the page removes the token from the address bar with `history.replaceState`.

### 12.4 What goes wrong without it

`tests/invariants/test_privacy.py`, test `test_t_unsub_1_one_click_web_unsubscribe`, checks that the link in the confirmation message is the one that works, that five forged tokens are refused and leave the subscriber in place, that the real token deletes the record and empties the cell's counter, and that using it again is harmless.

The header is the least proven part of the whole page. The tests call `handle_web_request` directly, and the dev server has no signature check, so nothing at this commit has shown a browser's POST passing through a signing CloudFront distribution. `docs/runbook.md` section 8 names "the CloudFront signature on `/api/unsubscribe`" among the things the first deploy may find wrong. If it fails, the page tells the person to send `/stop` to the bot, which does not depend on it.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-100 | A Telegram bot, an update and a webhook | [Section 1](#1-a-bot-and-a-webhook-con-100) |
| CON-101 | The webhook secret, constant-time comparison, and answering 200 to a failed update | [Section 2](#2-the-secret-in-the-webhook-and-answering-200-to-a-failure-con-101) |
| CON-102 | HMAC, and deriving secrets from one stored secret | [Section 3](#3-one-secret-two-derived-ones-con-102) |
| CON-103 | The bot's conversation as a stateless function of one update | [Section 4](#4-the-conversation-command-by-command-con-103) |
| CON-104 | The deep link payload, and keeping its JavaScript and Python sides in agreement | [Section 5](#5-a-place-inside-a-link-con-104) |
| CON-105 | Rounding before storage, what is stored and logged, and what `/stop` deletes | [Section 6](#6-privacy-what-is-kept-and-what-is-not-con-105) |
| CON-106 | Alerts from fixed templates: one list of facts, two languages, escaped feed text, the drill banner | [Section 7](#7-alerts-as-fixed-templates-con-106) |
| CON-107 | Checking figures in both directions (T-FMT-1) | [Section 8](#8-t-fmt-1-every-figure-in-both-directions-con-107) |
| CON-108 | No build step, `textContent` against `innerHTML`, and a content security policy | [Section 9](#9-a-page-with-no-build-step-and-text-that-stays-text-con-108) |
| CON-109 | Right-to-left layout and bidirectional isolation | [Section 10](#10-right-to-left-text-and-the-bdi-element-con-109) |
| CON-110 | A public endpoint cached at the edge for five minutes | [Section 11](#11-the-public-list-of-recent-hazards-con-110) |
| CON-111 | One-click unsubscribe and the body hash header | [Section 12](#12-one-click-unsubscribe-and-a-header-the-browser-must-compute-con-111) |

## Check your understanding

1. The webhook function hits a bug while handling an update and raises an exception. What status does it return to Telegram, and what would happen if it returned 500 instead?
2. The bot token is rotated. Which of these still work afterwards, and why: an old one-click unsubscribe link, `/stop`, the webhook?
3. Work out the sign-up payload for latitude 33.6844, longitude 73.0479, lowest tier warning, language English. Why is 90 added to the latitude?
4. Someone shares their exact location with the bot inside Telegram. Where does the precise coordinate exist, and where does it never reach?
5. A new template line reads "Stay at least 50 km from the epicentre." Which assertion in T-FMT-1 fails, and what does the failure message call the number?
6. Why does `drawHazard` build a `<span>` and set its `textContent`, when Leaflet would accept the title as a string?
7. Why does the page compute a SHA-256 before posting the unsubscribe request, and why can Telegram not use the same private address?
8. A person sends `/stop` while an earthquake alert for them is waiting in the notification queue. What stops that alert being sent, and what is still held about the person afterwards, and for how long?

<details>
<summary>Answers</summary>

1. It returns 200 and logs `telegram_update_failed`. A 500 would make Telegram send the same update again and again, and an update the code cannot handle would fail every time (CON-101, `handle_telegram_request` in `src/hazards/handlers/subscription_api.py`).
2. `/stop` works, because it does not depend on any token in a link. The old unsubscribe link stops working, because its tag was an HMAC keyed with the old token and the server now recomputes it with the new one. The webhook works again once `make set-webhook` has given Telegram the new derived secret; until then Telegram sends the old secret and gets 403 (CON-102, `_derive` in `src/hazards/common/telegram.py`).
3. 33.6844 rounds to 33.68; plus 90 is 123.68; times 100 is 12368. 73.0479 rounds to 73.05; plus 180 is 253.05; times 100 is 25305. Warning is tier 3. The payload is `v1-12368-25305-3-en`. Adding 90 keeps the number from ever being negative, because a minus sign could not be told apart from the `-` separator (CON-104, `encode_start_payload`).
4. It exists in Telegram's update and, for a moment, in the memory of the webhook function. `Repository.upsert_subscriber` rounds it with `round_coordinate` before writing, so it never reaches a table, a queue or a log (CON-105, `tests/invariants/test_privacy.py`, test `test_t_priv_1_only_rounded_coordinates_are_ever_stored`).
5. `assert found <= expected` fails with "unexplained {'50'}": the number is in the text and nothing in the event accounts for it (CON-107, `test_t_fmt_1_every_figure_matches_the_event`).
6. Leaflet parses a string as HTML, and the title comes from a public feed. An element whose text was set with `textContent` shows the characters as they are (CON-108, `drawHazard` in `web/app.js`).
7. The web API accepts only requests signed by CloudFront, and for a POST the signature needs the hash of the body in the `x-amz-content-sha256` header, which the caller has to supply. A browser can compute it; Telegram cannot be made to send it, so the webhook has its own public address guarded by a secret (CON-111, D-04, `setUpUnsubscribe` in `web/app.js`).
8. The notifier calls `Repository.is_subscribed` immediately before sending. It is a consistent read of the chat's pointer item, which `/stop` deleted, so it returns false; the job is recorded in the ledger as `unsubscribed` and not sent (BUG-016). The one exception is D-21's first edge: a `/stop` that lands while the request to Telegram is already on its way does not stop that alert. What is still held, as D-21 lists it: delivery ledger rows under the subscriber id, for 14 days (this dropped alert adds one, `unsubscribed`), and log lines with the subscriber id and the cell, for seven days. Neither holds a chat id or a coordinate, but the subscriber id is a hash of the chat id, so someone with the table and a guessed chat id could match them. A third item exists only if an earlier alert for the person failed three times: that job sits in the notification dead-letter queue, chat id included, for up to 14 days, and a redrive would not send it (CON-105, `process_job` in `src/hazards/handlers/send_telegram.py`, D-21 in `docs/DECISIONS.md`).

</details>
