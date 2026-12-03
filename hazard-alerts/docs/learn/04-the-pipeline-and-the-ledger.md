# 04. The pipeline and the ledger

What you will learn:

- What a message queue is, what "at least once" delivery means, and what a visibility timeout and a dead-letter queue do
- Why one of the two queues has no Lambda trigger and is emptied on a wake-up call, with the arithmetic behind that choice
- How DynamoDB is used here: partition and sort keys, the item layouts of the three tables, Query against Scan, and strong against eventual consistency
- What a conditional write is ("check and write in one step"), and how it makes a counter that cannot drift and a budget that cannot be overshot
- How the matcher decides whether an event is news (new, resume, widened, duplicate or superseded), and why a revision that widens the circle is matched again
- How the delivery ledger makes sending idempotent (claim, send, record), what is checked between the claim and the send, and the one case no ledger can decide
- What Telegram can answer and what the notifier does with each answer, and how failed messages are recovered

Before this, read: [chapter 01](01-the-big-picture.md) (the pipeline in one picture, INV-4 and INV-5), [chapter 02](02-geohash-and-distance.md) (cells and covers) and [chapter 03](03-the-feeds.md) (`NormalizedHazardEvent`, severity tiers, aliases, the call budget).

Checked against commit `23fd2cd` of the code repository. Everything here was proved against moto, a library that imitates AWS inside the test process. **Nothing has been deployed and no message has been sent to Telegram.** What SQS, Lambda, DynamoDB and Telegram really do under load is unproven until Gate C. The statements about how AWS bills and polls queues come from `docs/COST_PROOF.md`, which says they were not read first-hand.

---

## 1. Queues and at-least-once delivery (CON-070)

### 1.1 The idea

A message queue is a waiting line for work, kept by a service that is not any of your programs. One program puts a message in ("here is an earthquake"). Another takes it out later and does the work. The two never talk to each other directly, so neither has to be running when the other is, and a burst of messages waits in line and is not lost.

The queue has to survive the worker crashing halfway. So taking a message does not remove it. The worker receives the message, does the work, and then tells the queue to delete it. If the delete never comes, the queue hands the message out again. The consequence has a name: **at-least-once delivery**. Every message is delivered one or more times. A crash after the work but before the delete means the work is done twice. A standard SQS queue can also, rarely, hand the same message to two workers at once.

### 1.2 Why it matters here

This system has three programs in a row (chapter 01): the poller, the matcher and the notifier. Two SQS queues sit between them: `RawEventsQueue` (events from the feeds, waiting to be matched) and `NotificationQueue` (one job per subscriber to alert). ADR-0002 states the problem in three sentences: "SQS delivers at least once. Lambda can run the same batch twice. A send to Telegram can succeed, fail, or end without an answer." Most of this chapter is about making repeated delivery harmless.

### 1.3 How this project does it

The poller puts events on the raw queue as JSON. `src/hazards/handlers/poll_feeds.py`, function `enqueue`:

```python
    for offset in range(0, len(events), 10):
        batch = events[offset : offset + 10]
        response = deps.sqs.send_message_batch(
            QueueUrl=deps.settings.raw_queue_url,
            Entries=[
                {"Id": str(i), "MessageBody": event.model_dump_json()}
                for i, event in enumerate(batch)
            ],
        )
```

Messages go ten at a time, and the answer is checked entry by entry: one the queue refused is logged as `raw_enqueue_failed` and counted, "never silent". The matcher sends notification jobs the same way (`_send_jobs` in `src/hazards/handlers/match_and_dedupe.py`), with a stricter reaction that section 10 explains.

The receiving side follows the receive, work, delete pattern. In the matcher's `drain`, the `delete_message` call comes after `process_body` returned without an exception, and only then. A message whose processing raised is left alone, and the queue will hand it out again.

### 1.4 What goes wrong without it

Without a queue, the poller would call the matcher directly and the matcher the notifier. One slow Telegram answer would hold up the next earthquake, and a crash anywhere would lose whatever was in flight. With a queue but without respect for at-least-once, every retry would be a second alert. `test_t_dedupe_1_same_event_polled_again_and_again` in `tests/invariants/test_dedupe.py` sends the same M 5.4 through the whole pipeline once, then three more times with each message doubled, and three subscribers near the epicentre still have exactly one message each.

## 2. Visibility timeout and dead-letter queues (CON-071)

### 2.1 The idea

When a worker receives a message, the queue hides it from everyone else for a while. That period is the **visibility timeout**. If the worker deletes the message in time, it is gone. If not, the message becomes visible again and the next receive gets it. That is the whole retry mechanism: no delete means try again later.

Some messages can never succeed, because the message itself is broken. Left alone it would come back for ever. So the queue counts how often each message has been received, and when the count passes a limit, **`maxReceiveCount`**, it moves the message to a second queue, the **dead-letter queue** (DLQ), where it waits for a person. Such a message is called a poison message.

### 2.2 Why it matters here

This is the queue half of invariant INV-5, "Poison-Message Isolation": dead-letter queues with `maxReceiveCount: 3`. One bad message must cost nothing but itself.

### 2.3 How this project does it

`infra/stack.py`:

```python
        raw_dlq = sqs.Queue(self, "RawEventsDlq", retention_period=Duration.days(14))
        raw_queue = sqs.Queue(
            self,
            "RawEventsQueue",
            visibility_timeout=Duration.seconds(180),
            retention_period=Duration.days(4),
            dead_letter_queue=sqs.DeadLetterQueue(queue=raw_dlq, max_receive_count=3),
        )
```

`NotificationQueue` is set up the same way: a visibility timeout of 180 seconds (written as six times the notifier's 30 second timeout), four days of retention, its own DLQ after three receives. Both DLQs keep messages for 14 days. An alarm, `DeadLetters`, e-mails the owner as soon as either DLQ holds anything.

In the matcher a poison message gets no special exit. `parse_event` raises `PoisonMessageError` when the body is not a valid event; `drain` counts the `PoisonMessages` metric, logs `raw_message_poison` with the message id, and moves on without deleting. The message is then received twice more, fails twice more, and SQS moves it. It is not deleted on the spot because the DLQ is where the owner can read it and find out which feed produced it.

How long that takes differs between the tests and the deployed system. In the tests the visibility timeout is zero, "so a failed message is handed out again at once and three attempts take no waiting" (`create_queue_with_dlq` in `tests/support.py`). Deployed, a failed raw message stays hidden for 180 seconds and is tried again when the matcher is next woken, at most ten minutes later (D-01). By that arithmetic a poison message reaches the DLQ after about half an hour.

### 2.4 What goes wrong without it

`test_t_dlq_1_one_poisoned_message_lands_in_the_dlq_nine_siblings_succeed` in `tests/invariants/test_dlq.py` is the plan's test `T-DLQ-1`. Ten messages are on the raw queue: nine earthquakes and the body `{"source": "usgs", "magnitude": "big"}`. After one drain:

```python
    assert result["processed"] == 9
    assert result["jobs"] == 9
    assert world.queue_depth(raw) == 0
    assert world.queue_depth(world.raw_dlq_url) == 1
```

Nine processed, the tenth in the DLQ with its body intact, and the subscriber then receives all nine alerts. Without a DLQ the bad message would be received every few minutes for four days. Without the per-message handling, a design that fails the whole batch would have taken the nine good earthquakes down with it.

## 3. One queue with a trigger and one emptied on a wake-up call (CON-072)

### 3.1 The idea

A Lambda function does nothing until something invokes it. For a queue, AWS offers a **trigger** (its formal name is an event source mapping): the Lambda service itself keeps asking the queue "anything there?", and when there is, it invokes the function with a batch of messages and deletes them afterwards if the function succeeds. It is convenient, and it has a hidden cost: asking is a request to SQS whether or not anything is there.

The other way is to invoke the function yourself at the moment you know there is work, and let it empty the queue by hand.

### 3.2 Why it matters here

The mission is $0.00 a month, and SQS gives one million requests a month free. The arithmetic of an idle trigger is in D-01. With long polling of 20 seconds, one poller makes 3 receives a minute, and Lambda runs five pollers at low traffic:

```text
5 pollers x 3 receives a minute x 60 x 24 x 30 days = 648,000 requests a month
                                    (31 days: 669,600)
```

That is for one queue on which nothing happens. Two triggered queues idle at about 1.34 million, above the free million; D-01 puts the cost at about 14 cents a month, for ever. Lambda can drop to two pollers, D-01 adds, but not when a maximum concurrency is set, and the notifier needs one. (These facts about Lambda's pollers are among those `docs/COST_PROOF.md` lists as not read first-hand.)

> **Docs and code differ.** `docs/PLAN.md` has both queues feed a Lambda through a trigger and estimates SQS at "~90,000 requests/mo". The code gives only `NotificationQueue` a trigger; nothing polls `RawEventsQueue`. This is decision D-01 and `docs/adr/0001-one-triggered-queue.md`. The CDK flag `raw_queue_trigger=true` restores the plan's design, and the template audit then reports the cost.

### 3.3 How this project does it

The notification queue keeps its trigger because it needs what a trigger gives (ADR-0001): batches, a concurrency limit of two for Telegram's rate limit, and per-message failure reporting (section 4). The raw queue needs none of that, and the poller always knows when it has put something there. So at the end of every run, `run` in `src/hazards/handlers/poll_feeds.py` does this:

```python
    # Wake the matcher even when nothing new was sent: messages that failed
    # earlier are waiting in the queue for their next attempt.
    if deps.lambda_client is not None and deps.settings.matcher_function:
        deps.lambda_client.invoke(
            FunctionName=deps.settings.matcher_function,
            InvocationType="Event",
            Payload=json.dumps({"drain": True}).encode(),
        )
```

`InvocationType="Event"` is an asynchronous invoke: the poller does not wait for the matcher. The matcher then empties the queue. `src/hazards/handlers/match_and_dedupe.py`, function `drain`:

```python
        response = deps.sqs.receive_message(
            QueueUrl=deps.settings.raw_queue_url, MaxNumberOfMessages=10, WaitTimeSeconds=0
        )
        messages = response.get("Messages", [])
        if not messages:
            break
```

It receives up to ten messages without waiting, handles each (deleting the successes, section 1), and repeats until the queue answers with nothing. Two limits stop the loop early: `DRAIN_MAX_MESSAGES = 500` per run, and a check that at least 15 seconds are left on the Lambda clock (`DRAIN_SAFETY_MILLIS`). Whatever is left waits for the next wake-up, and the feeds are polled every 10, 15 and 30 minutes and every 3 hours, so the next one is never far away.

The costs of the decision are stated in ADR-0001. A failed raw message is retried at the next poll, up to ten minutes later, and not after its visibility timeout. And the matcher has two entry shapes: `{"drain": true}`, and an SQS batch (`handle_sqs_batch`), which is only used if the flag is switched on.

### 3.4 What goes wrong without it

With two triggers the stack would quietly cost money every month while doing nothing, which breaks the one promise in the project's mission. The template audit counts triggers and fails the build at two (chapter 06). And if the poller did not wake the matcher when it had nothing new, a message that failed once would wait until some later poll happened to bring news. `test_one_failing_feed_does_not_stop_the_others` checks that a run sends exactly one wake-up, also when one of its feeds failed.

## 4. Reporting the failures of a batch one by one (CON-073)

### 4.1 The idea

A trigger hands the function a batch, here up to ten messages. By default the function's answer is all or nothing: return normally and all ten are deleted, raise and all ten come back. So one failing message drags nine good ones into a retry. **Partial batch failure reporting** (`ReportBatchItemFailures`) changes the contract: the function returns a list of the ids of the messages that failed. Only those come back; the rest are deleted.

### 4.2 Why it matters here

INV-5 again, this time on the notification queue: "One ... blocked Telegram chat never drops alerts for other subscribers."

### 4.3 How this project does it

The trigger is declared in `infra/stack.py` with `batch_size=10`, `max_concurrency=2` and `report_batch_item_failures=True`. The function's side is the return value of `handle_batch` in `src/hazards/handlers/send_telegram.py`:

```python
        if outcome != "done":
            failures.append({"itemIdentifier": record["messageId"]})
        if outcome == "retry_and_pause":
            paused = True
    return {"batchItemFailures": failures}
```

Each record is handled inside its own `try`, so an exception in one job becomes the outcome `"retry"` for that job and nothing more. A job whose body cannot be parsed is reported as failed as well, which sends it to the DLQ after three receives.

On the raw queue the same isolation is kept by other means, because failure reporting is a feature of triggers: `drain` deletes only the messages that succeeded. If the trigger flag is on, `handle_sqs_batch` returns the same `batchItemFailures` list. The plan's test covers both forms.

One thing about the tests should be said plainly. Nothing in them is a real trigger. `World.run_notifier` in `tests/support.py` stands in for it: "receive a batch, call the notifier, delete what it did not report as failed". That proves the function's half of the contract. AWS's half is unproven until the stack is deployed.

### 4.4 What goes wrong without it

`test_t_dlq_1_one_job_telegram_rejects_does_not_drop_the_others` has ten subscribers and makes Telegram reject the message for one of them with status 400. Nine receive the alert. The tenth job is tried three times and ends in the notification DLQ. Without per-item reporting, all ten jobs would return to the queue each time. The ledger (section 11) would stop the nine from being sent twice, but every return counts against `maxReceiveCount`, so after three rounds nine jobs that had already succeeded would sit in the DLQ beside the one that failed, and the owner could not tell them apart.

## 5. DynamoDB keys and the three tables (CON-074)

### 5.1 The idea

DynamoDB is a database that stores **items** (a bag of named values) in **tables**. It is not a SQL database: you cannot ask it arbitrary questions. Every item has a key, and almost everything you can do efficiently is by key. Here the key has two parts.

- The **partition key** (PK) decides where the item lives. All items with the same PK are stored together.
- The **sort key** (SK) orders the items inside one partition. PK and SK together identify exactly one item.

There are two ways to read many items. A **Query** names one partition key, and optionally a condition on the sort key ("begins with `SUB#`"); DynamoDB goes straight to that partition and reads only it. A **Scan** reads the whole table and throws away what you did not want. A Query costs in proportion to what it returns, a Scan in proportion to the size of the table. So the design work is done before any code: decide which questions will be asked, and build the keys so that each one is a Query.

### 5.2 Why it matters here

The tables have small provisioned capacity inside the permanent free allowance (16 read and 16 write units in total, D-02; chapter 06 explains capacity). The matcher's question "who lives in this cell?" is asked for every affected cell of every event. It has to be cheap.

### 5.3 How this project does it

The layout is in the module docstring of `src/hazards/common/dynamo.py`, "The only module that talks to DynamoDB":

```python
``Subscribers``
    ``GH4#<cell> / SUB#<id>``    one subscriber, stored under its cell, so the
                                 matcher reads a cell with one Query
    ``CHAN#tg#<chat> / PTR``     pointer from a chat to its subscriber item,
                                 read consistently (see docs/DECISIONS.md D-03)
    ``CELL#INDEX / GH4#<cell>``  the active-cell index: how many subscribers a
                                 cell has, and what the flood feed knows of it

``HazardEvents``
    ``EVENT#<source>#<id> / VER#<tier>``  one item per severity tier seen
    ``ALIAS#<source>#<id> / ALIAS``       other names of the same event
    ``STATE#... / ...``                   call budget and feed bookmarks

``Deliveries``
    ``DELIV#<source>#<id>#<tier> / SUB#<id>``  the idempotency ledger
```

Each line is written `PK / SK`. One table holds several kinds of item, told apart by the prefix of the key, and each kind answers one question:

| Question | Key used | Operation |
|---|---|---|
| Who lives in cell `tsbv`? | PK `GH4#tsbv`, SK begins with `SUB#` | one Query (`subscribers_in_cell`) |
| Which subscriber belongs to this Telegram chat? | `CHAN#tg#<chat> / PTR`, then the item it points to | two reads by key (`get_by_chat`) |
| Which cells have subscribers at all? | PK `CELL#INDEX` | one Query (`cell_entries`) |
| Which tiers of `usgs#us7000j2b9` have we seen? | PK `EVENT#usgs#us7000j2b9`, SK begins with `VER#` | one Query (`claim_event`) |
| Was the watch for that quake sent to this subscriber? | `DELIV#usgs#us7000j2b9#2 / SUB#<id>` | one read or conditional write |
| How many Open-Meteo calls today? | `STATE#budget#open-meteo / DAY#2026-12-02` | one conditional update |

The subscriber id in those keys is not the chat id. It is the first 16 hex characters of a SHA-256 hash of `tg:<chat id>` (`subscriber_id_for_chat`); for chat 101 it is `2175ac6fc402a568`. Being derived from the chat it is stable, "so that the delivery ledger survives a user who unsubscribes and comes back while an event is still running".

Two tables clean up after themselves. Event items carry a `ttl` attribute 30 days ahead and delivery items one 14 days ahead (`EVENT_TTL_DAYS`, `DELIVERY_TTL_DAYS`), and DynamoDB deletes expired items on its own. The subscribers table has no expiry: a subscriber stays until they leave.

There is no Scan anywhere in `src/`. The one index, `RecentEvents` on the events table, serves the public map (D-05, [chapter 05](05-the-bot-the-web-page-and-privacy.md)). An index holds its own copies of the attributes it is told to carry, and a query on it can return nothing else. Which attributes is decided in one place, the tuple `RECENT_INDEX_ATTRIBUTES` in `dynamo.py`: 13 names, from `source` and `external_id` to `metrics_json`, `source_url` and `issued_at`. The comment above it: "The stack projects exactly these, and so do the test tables, so a field the public feed starts to read but the index does not carry fails a test instead of going missing in production." `infra/stack.py` builds the index from that tuple, the test tables in `tests/support.py` do the same (they used to copy every attribute, which would have hidden a missing one), and `test_the_index_carries_every_field_the_public_feed_reads` in `tests/invariants/test_cost.py` checks that the template projects exactly that list. Section 9 relies on three of those names: `title`, `metrics_json` and `place`.

### 5.4 What goes wrong without it

Had subscribers been keyed by their own id, "who lives in cell `tsbv`?" would be a Scan of every subscriber for every affected cell of every event. A cyclone's 300 km circle covers about 500 cells (D-05). The table's few read units would be spent many times over and the matcher would be throttled exactly when a large event arrives. The plan says it in its own words: the cell key "enables single `Query` per affected ~39 km cell", with no full-table scans during matching.

## 6. Strong and eventual consistency and the pointer item (CON-075)

### 6.1 The idea

DynamoDB keeps several copies of every item. A write is acknowledged before all copies have it. So a read can be asked for in two ways. An **eventually consistent** read may be answered by a copy that is a moment behind: usually current, occasionally stale. A **strongly consistent** read always reflects every write acknowledged before it. Strong reads are available on a table by key. They are not available on a global secondary index (a second set of keys that DynamoDB maintains for you): an index is always updated a moment after the table.

### 6.2 Why it matters here

The bot must find a subscriber by Telegram chat for `/stop`, `/status` and a new location. The table is keyed by cell, not by chat, so the plan added an index for it.

> **Docs and code differ.** `docs/PLAN.md` gives the `Subscribers` table a global secondary index `ByChannelUser`. The code has no such index; each chat has a pointer item in the same table. This is decision D-03.

D-03 gives the reason: "A subscriber written a moment ago can be missing from it. INV-7 says `/stop` deletes the record immediately; a `/stop` sent right after signing up could find nothing and leave the record in place. Two location messages in quick succession could also create two records for one chat."

### 6.3 How this project does it

`src/hazards/common/dynamo.py`, function `get_by_chat`:

```python
        pointer = self._db.get_item(
            TableName=self._subs, Key=self._pointer_key(chat_id), ConsistentRead=True
        ).get("Item")
        if not pointer:
            return None
        ptr = _de(pointer)
        found = self._db.get_item(
            TableName=self._subs,
            Key=self._sub_key(ptr["geohash4"], ptr["subscriber_id"]),
            ConsistentRead=True,
        ).get("Item")
```

The pointer `CHAN#tg#<chat> / PTR` holds the cell and the subscriber id, which together are the key of the real item. Both reads say `ConsistentRead=True`. The pointer is written in the same transaction as the subscriber (section 7), so the two cannot disagree.

Strong consistency is used wherever a decision depends on the answer: the tiers of an event in `claim_event`, the alias lookup, the state of a delivery claim, and the notifier's last look at the chat's pointer before it sends (`is_subscribed`, section 14). It is not used where a moment's delay is acceptable: the matcher's Query of a cell and of the active-cell index are ordinary reads. A person who subscribed a fraction of a second before an event was matched may therefore miss that one event. `docs/PROGRESS.md` records this as GAP-17 and accepts it: "A consistent read would double the read cost of every match". The tests do not exercise it.

### 6.4 What goes wrong without it

With the index: someone subscribes, changes their mind and sends `/stop` at once. The lookup runs against an index that has not caught up, finds nobody and deletes nothing, while the record stays in the table and that person keeps getting alerts for a place they asked to forget. That would break INV-7, the privacy promise. The tests for it (`T-PRIV-1`, `T-UNSUB-1`) are in chapter 05.

## 7. Conditional writes and transactions (CON-076)

### 7.1 The idea

Suppose two copies of a program run at the same moment and each wants to do something only if nobody has done it yet. The obvious code is: read, see that nothing is there, write. The gap between the read and the write is the bug. Both read "nothing there", both write, and both believe they were first.

A **conditional write** closes the gap by making the database do both steps as one: "write this item, but only if no item with this key exists". The check and the write cannot be separated by anyone else's write. Of two racing writers exactly one succeeds, and the other receives an error, `ConditionalCheckFailedException`, which here is not a failure but an answer: somebody else got there first.

A **transaction** extends this to several items: a list of writes, each with an optional condition, that all happen or none do.

### 7.2 Why it matters here

The docstring of `dynamo.py` gives the rule the whole design follows: "Every write that decides something (is this event new, may this alert be sent) is a conditional write, so two Lambda runs racing each other cannot both win." Sections 8, 9 and 11 are three uses of it. This section shows a fourth: a counter that cannot drift.

### 7.3 How this project does it

The poller needs to know which cells have subscribers (INV-3: ask per cell, never per subscriber). Counting them by reading every subscriber would be a Scan. So there is one small item per cell, `CELL#INDEX / GH4#<cell>`, with a number `sub_count`, and one Query of the partition `CELL#INDEX` returns every cell. `active_cells` keeps those with a count above zero.

A counter kept beside the things it counts is a classic source of bugs: add the subscriber, crash before adding one to the counter, and the count is wrong for ever. Here the subscriber, the pointer and the counter change in one transaction. `_upsert_transaction` builds the list:

```python
        actions: list[dict[str, Any]] = [
            {"Put": pointer_put},
            {"Put": {"TableName": self._subs, "Item": self._subscriber_item(sub)}},
        ]
        if existing is None or existing.geohash4 != sub.geohash4:
            actions.append(self._counter_action(sub.geohash4, +1))
```

For a new subscriber that is three writes: the pointer, the subscriber, and plus one on the cell. For someone moving to another cell there are five: the list goes on to delete the old subscriber item and take one off the old cell. For someone who moves inside the same cell the counter is not touched.

The pointer's write carries the condition. For a new subscriber it is `attribute_not_exists(PK)`: there must be no pointer yet. For a move it is `geohash4 = :old`: the pointer must still name the cell that was read a moment ago. If two messages from the same chat race, one transaction commits and the other fails its condition, with nothing half-written; `upsert_subscriber` then reads again and tries once more. The decrement has its own guard, `sub_count >= :one`, so a count can never go below zero. Unsubscribing (`delete_by_chat`) is the mirror image: delete the pointer, delete the subscriber, minus one, in one transaction.

### 7.4 What goes wrong without it

A count that reads zero while a subscriber is in the cell means the cell is never polled for weather or floods, and that person silently gets no heat, rain or flood alert. A count that reads one for an empty cell wastes calls for ever. `test_a_cell_stops_being_polled_when_its_last_subscriber_leaves` in `tests/invariants/test_poll_batching.py` puts two subscribers in a cell, removes one (a request is still made), removes the other (no request). `test_a_blocked_chat_is_removed_and_never_retried` ends by asserting the cell's count is 4 after one of five subscribers was removed by the notifier.

## 8. The call budget as a conditional update (CON-077)

### 8.1 The idea

A conditional write can do more than "only if absent". The condition can be about a number, and the write can be arithmetic: "add 150 to this counter, but only if the counter is at most 7,850". That one request is a complete budget check. No reader ever sees a value that is about to be overtaken.

### 8.2 Why it matters here

Chapter 03 described the Open-Meteo call budget as a circuit breaker and left the mechanism for here. Several Lambda runs can be alive at once (the weather poll and the flood poll are on separate schedules), so the counter cannot live in a program's memory, and a read-then-write counter would let two runs both read 7,800, both see room for 150 more, both add it, and leave 8,100 where the limit is 8,000.

### 8.3 How this project does it

`src/hazards/common/dynamo.py`, function `reserve_budget`:

```python
        if units > limit:
            return False
        try:
            self._db.update_item(
                TableName=self._events,
                Key=_ser({"PK": f"STATE#budget#{name}", "SK": f"DAY#{day}"}),
                UpdateExpression="ADD used :units SET #ttl = if_not_exists(#ttl, :ttl)",
                ConditionExpression="attribute_not_exists(used) OR used <= :room",
```

with `:room` set to `limit - units`. Read it as one sentence: add `units` to `used`, provided that `used` does not exist yet (the first call of the day) or is at most `limit - units`. If the condition fails, DynamoDB changes nothing and the function returns `False`. If it holds, the addition has already happened. There is no moment at which two runs can both be told yes for the same remaining room.

The key holds the UTC day, so each day has its own item and starts from nothing. The item expires three days later through `ttl`, set by the day's first reservation (`if_not_exists`). Those three days are counted from the time the caller gives: `reserve_budget` takes an optional last argument `now`, and `RepositoryBudget.reserve` in `src/hazards/handlers/deps.py` passes the poll's own clock, the same moment the day in the key is taken from. Only without it does the function read the real clock. Every Open-Meteo request passes through this function before it is sent (`get_locations`, chapter 03).

### 8.4 What goes wrong without it

`test_budget_reservations_stop_exactly_at_the_cap` in `tests/invariants/test_poll_batching.py` asks for 150 units eighty times against a limit of 8,000:

```python
    granted = sum(world.repo.reserve_budget(BUDGET_NAME, day, 150.0, 8000.0) for _ in range(80))
    assert granted == 53  # 53 x 150 = 7950; the 54th would pass 8000
    assert world.repo.budget_used(BUDGET_NAME, day) == 7950.0
```

Exactly 53 are granted and the counter stops at 7,950. The test's name and docstring are precise about what this proves: "One reservation after another, as fast as they come. That the same holds for reservations made at the same moment rests on DynamoDB applying each conditional update atomically; moto cannot show that part." So the test shows that the condition does the arithmetic correctly. That the check and the add cannot be separated by another run is DynamoDB's guarantee for a single update, and it is not exercised against real concurrency here.

## 9. Is this event news (CON-078)

### 9.1 The idea

The feeds repeat themselves. USGS returns every changed earthquake for half an hour, the weather feed describes the same heatwave 48 times a day, and the queue may deliver any of it twice. So before anything else the matcher has to ask of each event: is this news? "Have I seen this event?" is not enough, because events get worse. The plan's rule (INV-4) is about a pair: the same `(hazard_id, severity_tier)` must never notify the same subscriber twice, and "a *higher* `severity_tier` on the same `hazard_id` MUST notify". So the question becomes: have I seen this hazard at this tier, or at a higher one?

One more question hides inside the first. The rule counts per subscriber: what must not happen twice is one hazard, at one tier, reaching one person. "Have I seen this tier?" answers for the people who were inside the event's area when the tier was first seen. If a revision keeps the tier but makes the area larger, people who were outside it are now inside, and nobody has told them anything. For them the tier is news. So the full question is: have I seen this hazard at this tier or a higher one, and does this version reach anyone the stored one did not?

### 9.2 Why it matters here

The answer decides whether anyone's phone buzzes. Too strict, and a revision from M 5.4 to M 6.3 is swallowed as a repeat. Too loose, and every poll is an alert. And with the second question missing, a quake revised from M 6.5 to M 7.5, a warning both times, keeps its first circle of 39.4 km while the revised one is 105.9 km, and everyone between the two is left out. Until commit `4e9201b` that is what happened (BUG-019 in [chapter 08](08-bugs-and-known-gaps.md)).

### 9.3 How this project does it

The memory is the events table: one item per hazard per tier seen, `EVENT#<source>#<id> / VER#<tier>`. `claim_event` in `src/hazards/common/dynamo.py` reads all tiers of the hazard with one strongly consistent Query and gives one of five answers, listed in its docstring:

```python
        ``new``         first sight of this tier: fan out
        ``resume``      seen, but the earlier fan-out never finished: fan out
                        again (the delivery ledger stops repeats)
        ``widened``     this tier was fanned out, but the revision covers
                        ground the first one did not (a larger radius, a
                        moved centre): fan out again, so the people newly
                        inside are alerted; the ledger skips everyone else
        ``duplicate``   this tier was already fanned out: drop silently
        ``superseded``  a higher tier of the same hazard is already known:
                        a downgrade never alerts
```

"Fan out" means turning one event into one job per affected subscriber. The decision in code:

```python
        tier = int(event.severity)
        if any(known > tier for known in versions):
            return "superseded"
        ttl = int((now + timedelta(days=EVENT_TTL_DAYS)).timestamp())
        if tier in versions:
            current = versions[tier]
            if current.get("status") != "fanned_out":
                return "resume"
            if self._refresh_event(pk, tier, current, event, now, ttl):
                return "widened"
            return "duplicate"
```

If the tier is known and its status is `fanned_out`, `_refresh_event` brings the stored copy up to date (below) and reports whether the revision reaches ground the stored copy did not. If it does, the answer is `widened`; otherwise it is `duplicate`. If the tier is not known, the item is written with status `matching` and the condition `attribute_not_exists(PK)`, the conditional write of section 7. Success is `new`. A failed condition means another run wrote it a moment ago, and the answer is `resume`.

Follow the plan's example through this, as `test_t_dedupe_2_magnitude_revised_upwards_alerts_again` does. Magnitude 5.4 is an advisory (tier 1), 6.3 a watch (tier 2), 6.6 a warning (tier 3):

| What arrives | Tiers already stored | Answer | Messages per subscriber so far |
|---|---|---|---|
| M 5.4 | none | `new`, writes `VER#1` | 1 |
| M 6.3 | 1 | `new`, writes `VER#2` | 2 |
| M 6.3 again | 1, 2 | `duplicate` | 2 |
| M 5.4 again | 1, 2 | `superseded` | 2 |
| M 4.6, a downgrade | 1, 2 | `superseded` | 2 |
| M 6.6 | 1, 2 | `new`, writes `VER#3` | 3 |

Three alerts for three real changes, and silence for everything else. (Every quake in this test has the same epicentre, and no revision in it makes the circle of a known tier larger, so the answer `widened` does not appear. It is explained below.)

**Why two statuses.** The item is written as `matching` before the fan-out and changed to `fanned_out` after it (`mark_fanned_out`). If the matcher dies in between, the event is on record but nobody was told. The next delivery of the same message finds `matching` and answers `resume`, so the fan-out is done again. If some jobs had already gone out, the ledger of section 11 stops them from being sent twice. ADR-0002: "a matcher that died half-way is repeated, not skipped."

**A known tier is refreshed.** A revision inside one tier, such as 5.6 to 5.9 (both a watch), alerts nobody who was already told. But the public map reads the stored item, and it should show 5.9, not the figure first seen, and the circle of the revision, not the first one. So before it answers, `claim_event` calls `_refresh_event`. Its docstring:

```python
        """Keep a known event's stored copy current. Returns True if the
        revision's area reaches beyond what was stored, so that the caller
        matches again.

        Three things can need a write. A revision inside the same tier (a
        quake going from 6.5 to 7.5 is still a warning) must show on the
        public map, figures and circle both. If that revision widens the area
        (at 6.5 the radius is 39 km, at 7.5 it is 106 km), the people between
        the two circles have never been told, and must be. And a long-running
        event (a flood that stays in the feed for two months) must not expire
        and then look new, so its expiry is pushed out when it gets close.
        Most re-polls need none of this and write nothing.
        """
```

The heart of it:

```python
        metrics_json = json.dumps(event.metrics, sort_keys=True)
        if current.get("title") != event.title or current.get("metrics_json") != metrics_json:
            sets += ["title = :title", "metrics_json = :metrics", "place = :place"]
            values |= {":title": event.title, ":metrics": metrics_json, ":place": event.place}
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
        if int(current.get("ttl", 0)) - int(now.timestamp()) < 7 * 86400:
            sets.append("#ttl = :ttl")
            names["#ttl"] = "ttl"
            values[":ttl"] = ttl
        if not sets:
            return False
```

Read it as a list of parts of one update, each added only when needed:

1. **The figures.** If the title or the figures differ from what is stored, the title, the figures and the place are replaced.
2. **The area.** If the centre or the radius differs from what is stored (`_area_moved`, which ignores a difference of up to 0.000001, in degrees for the centre and kilometres for the radius, so that floating-point noise does not count as a change), the latitude, longitude and radius are replaced. This happens whether the new circle is larger or smaller. These attributes, like the figures, are among those the `RecentEvents` index carries (section 5), so the map draws the revised circle.
3. **The status.** If the new circle reaches beyond the stored one (`_area_widened`, below), the status goes back to `matching`.
4. **The expiry.** An event item expires after 30 days, while a flood can stay in a feed longer and would then look new; so when the item has less than seven days left, its expiry is pushed out again.

All the parts go in one `update_item`, and the function returns the value of `widened`: `True` only when the circle grew. When no part applies, `sets` is empty, nothing is written and the answer is `False`. The docstring expects that of "most re-polls": USGS, for example, returns each changed quake for half an hour (chapter 03), and the second and third sight of the same record change nothing.

`test_t_dedupe_2_a_revision_inside_the_same_tier_is_silent` sends M 5.6 and then M 5.9. Both have the formula's smallest radius, 30 km, at the same epicentre, so the area is unchanged. The message counts stay at one each, and the item the map reads has the title "M 5.9 - test earthquake" and a magnitude of 5.9 in its figures. The test then checks that a re-poll with nothing new writes nothing, and it counts the writes themselves: it replaces `update_item` on the repository's DynamoDB client with a wrapper that records each call, asks `claim_event` about M 5.9 once more, expects `duplicate`, and asserts that the list of writes is empty. Its comment says why it was changed: "an update leaves the table's item count as it was, so the count cannot show one." An earlier version compared the table's item count before and after, which an update to an existing item never changes, so that check could not fail.

**When the circle grows.** Take the quake of `_refresh_event`'s docstring. M 6.5 is a warning (`QUAKE_TIERS` in `src/hazards/common/config.py` starts the warning tier at 6.5), and `quake_radius_km` gives it a circle of 39.4 km. USGS revises it to M 7.5: still a warning, but the circle is now 105.9 km. Before commit `4e9201b` the refresh stored the new figures, left the circle as it was, and answered `duplicate`. Everyone between 39.4 and 105.9 km from the epicentre, inside a warning they had never heard of, was told nothing. That is BUG-019 in [chapter 08](08-bugs-and-known-gaps.md), found by reproducing this refresh.

The test of whether a circle reaches new ground is `_area_widened` in `src/hazards/common/dynamo.py`:

```python
def _area_widened(current: dict[str, Any], event: NormalizedHazardEvent) -> bool:
    """Does the revised circle reach any point the stored circle did not?

    For two circles on the sphere, the new one lies inside the old one when
    the distance between the centres plus the new radius is at most the old
    radius. Anything else may expose someone new. Events defined by cells
    or polygons keep their area for a given id, so they never widen here.
    """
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

Why "shift plus new radius" is the right measure: take any point inside the new circle. Its distance from the new centre is at most the new radius, and the new centre is `shift` away from the old centre, so going via the new centre, the point is at most `shift + new radius` from the old centre. If that sum is at most the old radius, every point of the new circle is inside the old one, and nobody new is reached. If the sum is larger, the point of the new circle that lies straight on from the old centre through the new one is `shift + new radius` away, which is outside the old circle: someone there may be newly inside. The distance is `haversine_km`, the great-circle distance of [chapter 02](02-geohash-and-distance.md). The `1e-6` on the right (one millionth of a kilometre) keeps rounding noise from turning an unchanged circle into a "wider" one.

With the real figures, centres unchanged so the shift is 0:

| Stored | Revision | Shift + new radius | Old radius | Widened? | What is written |
|---|---|---|---|---|---|
| M 6.5, 39.4 km | M 7.5 | 0 + 105.9 = 105.9 | 39.4 | yes | figures, circle, status `matching` |
| M 7.5, 105.9 km | M 7.5 again | 0 + 105.9 = 105.9 | 105.9 | no | nothing |
| M 7.5, 105.9 km | M 6.8 | 0 + 53.0 = 53.0 | 105.9 | no | figures and the smaller circle (`_area_moved`) |

The last row is a narrowing: M 6.8 is still a warning, its circle of about 53 km lies inside the stored 105.9 km one, and nobody is alerted, because everyone inside it was inside the larger circle already. The map now draws the smaller circle. A move of the centre with the radius unchanged always counts as widening, since any shift above the tolerance makes `shift + r` larger than `r`.

**Why matching again is safe.** `widened` does not try to work out who lies between the two circles. `process_event` in `src/hazards/handlers/match_and_dedupe.py` treats it exactly like `resume`, and says so in a comment:

```python
    # "widened" goes on like "resume": everyone inside the new area is matched
    # again, and the delivery ledger drops those who were already told.
```

So the whole funnel of section 10 runs on the 105.9 km circle, and everyone inside it gets a job, including the people within 39.4 km who were alerted for M 6.5. Their jobs reach the notifier, whose claim in the delivery ledger (section 11) finds a row for this hazard and this tier already there, answers `duplicate`, and sends nothing. The ledger's key is the hazard, the tier and the subscriber; it does not care which circle produced the job. That is why one line of code ("treat it like resume") is enough, and why INV-4 holds exactly as before: the same hazard at the same tier still never reaches the same subscriber twice. What has changed is the meaning of "a revision inside the same tier is silent": it is silent for everyone already told, and it reaches the people who were not. The price is that every person already told costs a job on the queue and a claim attempt in the ledger once more.

Those already told are not told again with the new figure: someone 20 km from the epicentre who received the warning at M 6.5 hears nothing about M 7.5, because they are already warned. Only a higher tier would reach them again.

**Why `matching` in the same write.** The wider circle has to be stored, or the next poll would find it wider again and match again for ever. But storing it creates a trap. Suppose the refresh stored the 105.9 km circle and left the status at `fanned_out`, and the matcher then died before it had queued every job. The message comes back, `claim_event` finds `fanned_out`, calls `_refresh_event`, sees that the stored circle is already 105.9 km, answers `duplicate`, and the people between the circles are lost again. Putting the status back to `matching` in the same update as the circle removes the gap: there is no moment at which the wider circle is stored and the item says the work is done. After a crash the retry finds `matching` and answers `resume`, which fans out again; `mark_fanned_out` sets `fanned_out` at the end as it does for a new tier. This is the "two statuses" idea above, applied to a widening.

**Why cells and polygons never widen.** The first line of `_area_widened` returns `False` for an event defined by cells or by a polygon. The docstring's reason: such events "keep their area for a given id". A heat or rain event is identified by its cell and its UTC date (D-16), and a river flood by its cell and the day its episode started (`flood-<cell>-<start>` in `src/hazards/feeds/open_meteo_flood.py`), so a different area would be a different hazard id and a `new` claim anyway. No feed sends polygons yet (D-07 makes every GDACS event a circle; GAP-18). The events that can widen are circles: USGS earthquakes and every GDACS event.

**The six-hour rule still applies.** `widened` goes on to the age check of section 10 like any other fan-out. A widening that arrives more than six hours after the quake is stored and drawn on the map, and alerts nobody. D-15 in `docs/DECISIONS.md` now has a paragraph, "A revision that widens the circle", which begins "Within six hours, a revision that stays in its tier but makes the circle larger, or moves it, is matched again". Since `23fd2cd` a test holds this: `test_a_widening_after_six_hours_is_stored_but_alerts_nobody` revises M 6.5 to M 7.5 seven hours on, and the subscriber 70 km away hears nothing while the stored circle becomes 105.9 km.

**The count of a tier adds up.** `mark_fanned_out` records `matched_count`, the jobs a fan-out queued. Until `23fd2cd` it replaced the number, so a widening left only its own round (or 0, on the six-hour path). It now uses `ADD matched_count :n`, and its docstring says why: "``matched_count`` adds up the jobs queued by every fan-out of the tier (a widening queues a second round), so it never shrinks; the ledger, not this count, says who was actually sent an alert." Nothing in the code reads the number; it is for a person looking at the table.

**Two tests.** Both are in `tests/invariants/test_dedupe.py`, and both fail on the code before `4e9201b`. `test_a_revision_that_widens_the_circle_alerts_the_people_newly_inside` puts an epicentre at latitude 30, longitude 70 and three subscribers due east of it, at 20, 70 and 150 km. It first asserts the two radii, 39.4 and 105.9 km. M 6.5 alerts only the subscriber at 20 km. The revision to M 7.5 alerts the one at 70 km, whose alert contains "7.5", and nobody else: the person at 20 km still has one message and the one at 150 km none. The revision then goes through the pipeline again, as two copies at once: nothing changes for anyone, and the stored radius reads 105.9. Last, a revision to M 6.8 narrows the circle and alerts nobody. `test_a_widening_that_crashes_half_way_is_resumed` puts one subscriber 70 km north of the same epicentre, delivers M 6.5 (outside the circle, no alert), then calls `claim_event` for M 7.5 directly and gets `widened`, and stops there, as if the matcher had died. A second call gets `resume`. Delivering the revision then gives that subscriber exactly one alert. Its docstring: "The wider circle is stored in the same write that puts the event back to "matching", so a matcher that dies before queueing every job is repeated instead of skipped."

**Names first.** Before the claim, the matcher resolves renamed events (chapter 03). `canonical_external_id` keeps one small item per name, `ALIAS#usgs#<name> / ALIAS`, holding the name the event was first stored under. When an event arrives with aliases, all its names are looked up; if any is known, the event is given that first name before it is claimed, and the names not yet known are recorded. In `test_a_renamed_usgs_event_is_the_same_hazard`, `at00test1` is stored first; when `us7000test` arrives listing `at00test1` among its aliases, it is treated as `at00test1`, finds `VER#1` already fanned out, and is a `duplicate`. A later M 6.3 under the new name is still recognised as an upgrade.

### 9.4 What goes wrong without it

Keyed on the hazard alone, the revision to M 6.3 would be a repeat and the people nearest a strong earthquake would keep an advisory that understates it. Keyed on hazard and tier but without the `superseded` rule, GDACS revising an earthquake from Red back to Orange (the real `EQ1573141` of chapter 03) would send "warning" to people who were told "emergency" two weeks before. Without the refresh, a quake revised from 5.6 to 5.9 would stay at 5.6 on the public map for as long as it is shown, and a flood that outlived its 30 days would come back as a new hazard and alert everyone again. Without the `widened` answer, a quake revised from M 6.5 to M 7.5 would warn the people within 39.4 km and nobody between there and 105.9 km, which is the code before `4e9201b` and BUG-019; the first of the two new tests fails on it with the subscriber at 70 km never alerted. Without the status going back to `matching` in the same write, a matcher that died during that second fan-out would leave the same people out for good, and `test_a_widening_that_crashes_half_way_is_resumed` would get `duplicate` where it expects `resume`. Without the `matching` status, `test_t_dedupe_1_matcher_crash_between_claim_and_fan_out_is_recovered` would fail: it records the event, stops as if the matcher had crashed, and then checks that the retry still alerts all three subscribers, once.

## 10. The matcher step by step (CON-079)

### 10.1 The idea

Matching is a funnel. An event names an area. The area is covered with cells. Most cells on Earth have no subscribers. The few that have are read, and each subscriber in them is tested precisely. Each stage is cheap because the one before it removed almost everything.

### 10.2 Why it matters here

The plan's mission statement asks for matching "in milliseconds", on tables with a handful of read units. The funnel is how a 300 km cyclone circle is matched without reading subscribers who are nowhere near it.

### 10.3 How this project does it

The module docstring of `src/hazards/handlers/match_and_dedupe.py` lists the steps; `process_event` is their code. After resolving the name and claiming the tier (section 9, where a `duplicate` or `superseded` answer ends the work, and `new`, `resume` and `widened` go on), the next check is for age:

```python
    max_age = timedelta(hours=config.ALERT_MAX_AGE_HOURS[event.hazard_type.value])
    if now - event.issued_at > max_age:
        # Old news, for example a week-old quake whose record was edited
        # today. It is stored for the map but nobody is alerted.
        deps.repo.mark_fanned_out(event, 0)
        log("event_stale", hazard_id=event.hazard_id, issued_at=event.issued_at.isoformat())
        return 0
```

The limits are 6 hours for an earthquake, 48 for a river flood and 24 for a cyclone, volcano, flash rain or heatwave. The reason is the USGS query of chapter 03, which reaches seven days back and returns any record that was edited. D-15: "Every event is stored for the map, but only quakes less than six hours old alert anyone, so an edit to a week-old record pages nobody." The check comes after the claim on purpose: the event is written to the table first (the map reads it from there) and marked as fanned out to zero subscribers, so the next poll finds a `duplicate`. D-15 states the consequence under "What follows from it": "A magnitude raised into a higher tier more than six hours after the quake alerts nobody either. The revised figure is stored and shown on the map, as is a revision inside the same tier, but no message goes out." The same holds for a widening (section 9): it reaches this check like any fan-out, so a circle that grows more than six hours after the quake is stored and drawn, and alerts nobody.

Then the funnel:

```python
    for cell in sorted(event.affected_cells() & active_cells):
        for subscriber in deps.repo.subscribers_in_cell(cell):
            if subscriber.min_severity > event.severity:
                continue
            if not event.affects(subscriber.lat, subscriber.lon, subscriber.geohash4):
                continue
```

1. `event.affected_cells()` is the cover: the event's own cells, or the cells covering its polygon or circle (chapter 02).
2. `& active_cells` intersects that with the cells that have subscribers. `active_cells` is read once per drain, from the index of section 7. An earthquake under the open ocean ends here, having read nothing.
3. `subscribers_in_cell(cell)` is one Query per remaining cell.
4. A subscriber who asked for higher tiers only is skipped (`min_severity`).
5. `event.affects(...)` is the precise test: for a circle, the real distance against the radius (plus the slack for coordinate rounding explained in chapter 02). A cell is a rectangle and a circle is not, so a subscriber can be in a covering cell and still outside.

Each survivor becomes a `NotificationJob`: the whole event, the subscriber's id, cell, chat id and language, the distance, and a deadline `not_after` three hours ahead (section 14). The docstring of `NotificationJob` in `src/hazards/common/models.py` says what the job is for and what that leaves the notifier to read: "The job carries everything the notifier needs to render and send, so the notifier never reads the events table. It reads one thing from the subscribers table: whether the chat is still subscribed (D-21)." That one read is the last check before sending (section 14).

The last lines are ordered with care. `_send_jobs` puts the jobs on the notification queue, and if the queue refuses any of them it raises: "Fail the whole event. It stays "matching" in the events table, so the retry fans out again and the ledger removes repeats." Only when every job is on the queue does `mark_fanned_out` record the event as done.

### 10.4 What goes wrong without it

Without the age check, the first poll after any outage, or any day on which USGS tidies old records, would page people about earthquakes from last week. `test_old_news_is_stored_but_alerts_nobody` sends an M 5.4 that is seven hours old: the drain reports `{"processed": 1, "failed": 0, "jobs": 0}`. Without the precise test, everyone in a covering cell would be alerted, also those outside the circle. The Gate B drill places twelve test subscribers 29 km from the Hindu Kush epicentre and twelve at 33 km, with a radius of 30 km: all of the first group get the alert and none of the second. Without `min_severity`, `test_t_dedupe_2_min_severity_filters_then_the_upgrade_arrives` would fail: a subscriber who asked for warnings only gets nothing for the M 5.4 and one message when it becomes M 6.7.

## 11. Idempotency and the delivery ledger (CON-080)

### 11.1 The idea

An operation is **idempotent** if doing it twice has the same effect as doing it once. Setting a light switch to "on" is idempotent; pressing a toggle is not. Sending a message is a toggle: send twice and the person gets two. Since the queue may deliver a job twice (section 1), sending has to be made idempotent from outside.

The tool is a **ledger**: a record of what has been done, consulted before doing it. The order of the steps is everything. "Send, then write it down" has a gap: two runs holding the same job both look, both see nothing, both send. "Write it down, then send" closes the gap if the writing is a conditional write, because only one run can be the first to write.

### 11.2 Why it matters here

INV-4: the same hazard and tier "can never notify the same `(subscriber_id)` twice, even across SQS retries or duplicate Lambda runs". Section 9 guards the event. This is the guard on each single message, and section 9 leans on it twice: `resume` and `widened` both fan out again on purpose, knowing that the ledger will stop every job for someone already told.

### 11.3 How this project does it

The module docstring of `src/hazards/handlers/send_telegram.py` names four steps:

```python
1. **Claim** the (hazard, tier, subscriber) in the delivery ledger with a
   conditional write. Only one run can win a claim.
2. **Check** that the job is still worth sending: not older than its
   deadline, and the chat still subscribed. If not, the outcome is recorded
   (`expired`, `unsubscribed`) and nothing is sent.
3. **Send.**
4. **Record** the outcome on the claim.
```

The claim is `claim_delivery` in `dynamo.py`:

```python
            self._db.put_item(
                TableName=self._deliveries,
                Item={
                    **key,
                    **_ser({"status": "pending", "claimed_at": epoch, "channel": "telegram"}),
                    "ttl": _serializer.serialize(ttl),
                },
                ConditionExpression="attribute_not_exists(PK)",
            )
            return "claimed"
```

The key is `DELIV#<source>#<id>#<tier> / SUB#<subscriber>`: one possible item for each alert a person could receive. Writing it with `attribute_not_exists(PK)` means the first run to arrive gets `claimed` and every other gets a failed condition. The function then looks at the item that beat it and answers `duplicate` (its status is no longer `pending`: the alert was handled) or `busy` (another run holds a fresh claim).

In `process_job` the answers map directly to actions:

```python
    if claim == "duplicate":
        return "done"
    if claim == "busy":
        return "retry"
```

`done` lets the queue delete the job. `retry` reports it as a failed item so it comes back after the visibility timeout, by which time the other run has finished or died (section 12).

The docstring's second step is two checks in `process_job`, and the code adds the rendering before the send. The whole order is:

1. **Claim.** `duplicate` ends the job as done; `busy` sends it back to the queue.
2. **Expiry.** A job past its deadline is recorded as `expired` and not sent (section 14).
3. **Still subscribed.** A chat that has sent `/stop` since the job was queued is recorded as `unsubscribed` and not sent (section 14).
4. **Render** the text in the subscriber's language.
5. **Send.**
6. **Record** the outcome on the claim, or give the claim back (sections 12 and 13).

Recording is `finish_delivery`, which sets the status to `sent` (with Telegram's message id), `undeliverable`, `expired` or `unsubscribed`. Any of those is final: a later copy of the job finds it and answers `duplicate`. If the send certainly did not happen, `release_delivery` deletes the claim instead, on the condition that it is still `pending`, "so the retry can claim it again".

So an alert that is sent costs two writes to `Deliveries`, the claim (`put_item`) and the outcome (`update_item`). D-02 and ADR-0002 count it that way, and it makes the table's 4 write units the speed limit of a large alert: in D-02's words, "the steady pace is about 2 alerts a second". DynamoDB's burst allowance (up to five minutes of unused capacity, 1,200 writes here) carries the first 600 or so at the notifier's own pace. D-02 therefore puts an event that reaches 1,000 subscribers at about four minutes and one that reaches 5,000 at about forty, and adds: "None of this is measured." The `DynamoThrottles` alarm reports it when it happens, and D-02 notes 9 free units left to add. The check against `/stop` (section 14) adds a read to every alert, and D-02 counts that too: "Each alert also costs one strongly consistent read of `Subscribers` (the check that the chat is still subscribed, D-21): one read unit for an item this small. At about 2 alerts a second that is well inside the table's 7."

### 11.4 What goes wrong without it

`test_t_dedupe_1_duplicate_notification_jobs_send_once` takes three real jobs from the queue and hands the notifier the list twice in one batch, and then the list again as a second run:

```python
    first = send_telegram.handle_batch(world.deps, records + records)
    second = send_telegram.handle_batch(world.deps, records)
    assert first == {"batchItemFailures": []}
    assert second == {"batchItemFailures": []}
    assert _counts(world) == {101: 1, 102: 1, 103: 1, 104: 0}
```

Nine attempts, three messages. Without the ledger that is nine messages. With a ledger written after the send it is three in this test and six on the day two runs overlap.

## 12. Stale claims and the send nobody can account for (CON-081)

### 12.1 The idea

Claiming before sending creates a new problem. A run claims, and then dies before it sends: Lambda stops it, or it runs out of memory. The claim says `pending` for ever, every retry is told `busy`, and the alert is never sent. A lock that can be abandoned needs an expiry: after some time a `pending` claim is called **stale** and another run may take it over.

And one case remains that no bookkeeping can settle. The request to Telegram left, and no answer came back. Perhaps Telegram never received it. Perhaps it delivered the message and the answer was lost. The sender cannot tell. A ledger records what you know, and here you do not know.

### 12.2 Why it matters here

Both cases come down to a choice between two harms, a possible second alert or a possible missing one. For a hazard alert the project chooses the second alert, and says so (D-09).

### 12.3 How this project does it

**Stale claims.** `DELIVERY_CLAIM_STALE_SECONDS = 120` in `src/hazards/common/config.py`, with this comment: "It must stay below the notification queue's visibility timeout, so a redelivered message always finds the old claim stale." Three numbers work together:

| Number | Value | Where |
|---|---|---|
| The notifier's time limit | 30 seconds | `NOTIFIER_TIMEOUT` in `infra/stack.py` |
| A pending claim is stale after | 120 seconds | `config.py` |
| A job reappears on the queue after | 180 seconds | the queue's visibility timeout |

Take a run that receives a job at second 0, claims it, and is killed. It cannot live past second 30, so the claim is at most 30 seconds younger than the receive. The job reappears at second 180, when the claim is at least 150 seconds old. That is over 120: stale, and the new run takes it over. Now take a duplicate handed to a second run while the first is still working. The claim is seconds old, the second run is told `busy`, and when its copy returns 180 seconds later the claim reads `sent` and the answer is `duplicate`. Were the stale limit above 180, a redelivered job would find the dead run's claim still fresh and be told `busy`. Each such round delays the alert by another three minutes and uses up one of the job's three receives; with a limit long enough, the job would land in the DLQ unsent.

The two numbers live in two files, so a test ties them together. ADR-0002: "The stale time (120 seconds) must stay below the queue's visibility timeout (180 seconds)." `test_a_redelivered_job_always_finds_an_abandoned_claim_stale` in `tests/invariants/test_cost.py` reads the queue and the notifier from the synthesized template and asserts:

```python
    assert config.DELIVERY_CLAIM_STALE_SECONDS == 120
    assert notify["VisibilityTimeout"] == 180
    assert notify["VisibilityTimeout"] > config.DELIVERY_CLAIM_STALE_SECONDS
    # AWS asks for at least six times the function's timeout.
    assert notify["VisibilityTimeout"] >= 6 * notifier["Timeout"]
    # And one slow send must fit inside what is left of the function's time.
    assert notifier["Timeout"] > config.TELEGRAM_TIMEOUT_SECONDS + 2
```

The third line is the ordering of the table above. The last two keep the other numbers of this chapter in step: the visibility timeout is derived from the notifier's 30 seconds in `infra/stack.py`, and section 13 needs room for one 8 second send plus 2 inside those 30. Change one number in one file and the test says which rule broke.

The takeover is itself a conditional write, so two rescuers cannot both win:

```python
                UpdateExpression="SET claimed_at = :now",
                ConditionExpression="#status = :pending AND claimed_at = :old",
```

"Move the claim's time to now, but only if it is still pending and still carries the old time I read."

**The unknown outcome.** In `process_job`:

```python
    try:
        result = telegram.send_message(job.chat_id, text)
    except TransportError as exc:
        deps.repo.release_delivery(**ledger)
        metric("AlertsFailed")
        log("alert_outcome_unknown", subscriber_id=job.subscriber_id, error=str(exc))
        return "retry"
```

`TransportError` means no HTTP response was received (`src/hazards/common/http.py`: "For a Telegram send it means the message may or may not have been delivered"). The claim is given back and the job retried. If Telegram had in fact delivered the first attempt, the subscriber gets the alert twice. D-09 gives the reason: "In a disaster Telegram is slow. Refusing to retry would lose alerts exactly then. A repeated alert is the smaller harm." A stale takeover carries the same risk, since the dead run may have sent before it died. ADR-0002 calls this "the one accepted exception" to INV-4.

> **Docs and code differ.** INV-4 in `docs/PLAN.md` says the same hazard and tier "can never" notify a subscriber twice. The code guarantees that against retries, duplicate deliveries and duplicate runs. It does not, and cannot, guarantee it when a send ends without an answer. This is decision D-09.

### 12.4 What goes wrong without it

`test_t_dedupe_1_a_fresh_claim_by_another_run_blocks_and_a_stale_one_is_taken` claims a delivery as if another run held it. The notifier, given the job, reports it as failed and sends nothing. The test then moves the clock forward 120 seconds and runs the notifier twice more: the first takes the claim over and sends, the second finds `sent`, and the subscriber has exactly one message. Without the stale rule that alert would never be sent. `test_an_unanswered_send_is_retried` makes the fake Telegram raise a timeout for one chat; the job comes back, and once Telegram answers again the subscriber gets the alert. Without the retry, a slow Telegram on the day of a disaster would mean silently dropped alerts.

## 13. What Telegram can answer (CON-082)

### 13.1 The idea

"The send failed" is not one thing. A message refused because the person blocked the bot will be refused for ever, and retrying is waste. One refused because the service is busy will go through in a minute. One refused because the text is malformed will fail until someone fixes the code. Good handling starts by sorting failures into kinds, and the useful question for each kind is whether the same request can ever succeed later.

### 13.2 Why it matters here

The notifier is where the system touches the outside world for every subscriber. It is also the part that has never run for real. `docs/API_NOTES.md`: "**Nothing was sent to Telegram in this build.** ... The client is written from the documented behaviour and tested against a fake." The first live message is part of Gate C (GAP-02).

### 13.3 How this project does it

`TelegramClient.send_message` in `src/hazards/common/telegram.py` turns every HTTP answer into one of five outcomes, and `process_job` acts on each. No answer at all is the sixth case, from section 12.

| Telegram answers | Outcome | What the notifier does | The job |
|---|---|---|---|
| 200 with `"ok": true` | `sent` | records `sent` with the message id | done |
| 429, too many requests | `rate_limited` | gives the claim back, stops the batch | retried later |
| 403, or 400 saying the chat is gone | `blocked` | records `undeliverable`, deletes the subscriber | done, never retried |
| 500 or above | `server_error` | gives the claim back | retried |
| anything else, such as 400 "can't parse entities" | `rejected` | gives the claim back | retried, then the DLQ |
| no answer | (`TransportError`) | gives the claim back, logs `alert_outcome_unknown` | retried |

Three rows deserve a closer look.

**Blocked means unsubscribed.** A 403 is always treated as permanent. So is a 400 whose description contains "chat not found", "user is deactivated", "bot was kicked" or "chat was deleted". The comment in `process_job`: "The chat is gone or the user blocked the bot. That is an unsubscribe: forget the subscriber, and never retry this job." `delete_by_chat` runs the transaction of section 7, so the cell's counter goes down too. (The wording Telegram uses for a blocked bot is, according to `docs/API_NOTES.md`, not in its official documentation.)

**A rate limit stops the whole batch.** Telegram allows about 30 messages a second in total and 1 a second per chat. The first defence is the trigger's `max_concurrency=2`: at most two batches of ten at a time. If a 429 arrives anyway, the outcome is `retry_and_pause`, and `handle_batch` reports every job still left in the batch as failed without attempting it. Telegram's answer says how many seconds to wait (`retry_after`). The notifier logs that number but does not wait on it; the jobs return when the queue's 180 seconds are up (GAP-16, below).

**Running out of time.** A send may take up to 8 seconds (`TELEGRAM_TIMEOUT_SECONDS`), a batch holds ten jobs and the function is stopped after 30 seconds. So before each job, `handle_batch` asks the Lambda clock:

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

`MIN_MILLIS_FOR_A_SEND` is 10,000: the 8 second timeout plus 2. With less than that left, the rest of the batch goes back to the queue untouched, the same path as a rate limit.

One limit of all this: every return to the queue counts as a receive, also for a job that was never attempted. `docs/PROGRESS.md` records it as GAP-16: "Three rounds in which Telegram rate-limits, DynamoDB throttles a claim, or the notifier runs out of time, put jobs that were never tried into the dead-letter queue. A redrive only helps within the three hours a job stays valid. Telegram's `retry_after` is logged but not used." (A throttled claim is an exception inside `process_job`, which `handle_batch` turns into `"retry"` for that job.) The fix it names is to delay the retry by `retry_after`, and not to count an untried job as a failed receive. Neither is built. Section 5 of `docs/runbook.md` lists these untried jobs among the ways into the notification DLQ, and names the log event for two of them: `job_failed` for a throttled claim and `batch_out_of_time` for a batch that ran out of time.

### 13.4 What goes wrong without it

Treat every failure as "retry": a person who blocked the bot costs three sends and a DLQ entry for every alert, for ever. `test_a_blocked_chat_is_removed_and_never_retried` checks that one pass is enough, the DLQ is empty and the subscriber is gone. Ignore rate limits and a large alert becomes a storm of refused requests: in `test_rate_limit_returns_the_rest_of_the_batch_untouched`, six jobs meet a rate limit, exactly one request is made, all six are back on the queue, and all six are delivered once the limit lifts. Without the time check, `test_a_batch_that_runs_out_of_time_returns_the_rest_untouched` would fail: with five jobs and a clock that runs low after two sends, two messages go out, three jobs are reported back, and the retry sends those three and nobody twice.

## 14. Job expiry and the dead-letter redrive (CON-083)

### 14.1 The idea

A queue will keep a message for days. That is right for work that must be done whenever possible, and wrong for an alert, whose value falls quickly. "Take cover, an earthquake struck near you" delivered nine hours late is worse than nothing: it frightens people about something that is over. So each job carries its own deadline, and a job past it is closed without being sent.

The other half of living with failure is repair. Messages in a dead-letter queue are not lost; they are parked. Once the cause is fixed, a **redrive** moves them back to the queue they came from to be tried again. That is only safe if replaying a message cannot do harm, which is exactly the property the last five sections built.

### 14.2 Why it matters here

A queue backlog, a long Telegram outage, or a redrive hours after a failure must not turn into a burst of stale alerts.

### 14.3 How this project does it

The matcher stamps each job with `not_after = now + timedelta(hours=JOB_MAX_QUEUE_HOURS)`, and `JOB_MAX_QUEUE_HOURS = 3`: "an alert that arrives hours late is worse than none." The notifier checks it right after winning the claim:

```python
    if now > job.not_after:
        deps.repo.finish_delivery(**ledger, status="expired", now=now)
        log("alert_expired", hazard_id=job.event.hazard_id, subscriber_id=job.subscriber_id)
        return "done"
```

The expiry is recorded in the ledger as a final state, so any other copy of the job finds a `duplicate` and stops at once.

A job can also outlive the person's wish to receive it. The matcher read the subscriber when it built the job; between that moment and the send, the person may have sent `/stop`. `/stop` removes the subscriber, the pointer and the cell's count in one transaction (section 7), so the matcher can no longer find them, but a job already waiting on the notification queue carries its own copy of the chat id. So the next check in `process_job`, after the expiry and before the text is rendered, asks whether the chat is still there:

```python
    if not deps.repo.is_subscribed(job.chat_id):
        # They sent /stop after this job was queued. /stop means stop.
        deps.repo.finish_delivery(**ledger, status="unsubscribed", now=now)
        log("alert_dropped_unsubscribed", hazard_id=job.event.hazard_id)
        return "done"
```

`is_subscribed` in `dynamo.py` is "One consistent read of the chat's pointer item", the same pointer of section 6, and strongly consistent for the same reason: a `/stop` acknowledged a moment ago must already count. The job is closed as `unsubscribed` in the ledger, a final state like `expired`. An earlier version had no such check and sent an alert already queued after `/stop` (BUG-016 in [chapter 08](08-bugs-and-known-gaps.md)). D-21 sets out what `/stop` deletes at once and what is left to expire, and this ledger row is among the latter: its table lists a row for every alert handled, "dropped after `/stop` (that last row is written by the drop itself)" included, and the row stays in `Deliveries` for its 14 days, under the subscriber id derived from the chat ([chapter 05](05-the-bot-the-web-page-and-privacy.md)). D-21 also names "Two edges" of the check. It is made just before the request to Telegram, so a `/stop` that arrives during that one request does not stop that one alert. And it looks only at whether the chat is subscribed, not where: a person who moved their place after the job was queued still receives the alert for the old one.

The redrive is a small function of its own. `src/hazards/handlers/dlq_redrive.py`:

```python
    for arn in dlq_arns:
        # Without a destination, SQS sends each message back to the queue it
        # came from.
        response = sqs.start_message_move_task(SourceArn=arn)
```

The owner runs it with `make redrive` after fixing whatever caused the failures. `docs/runbook.md` explains why it is safe to run at any time, even twice: "an event already handled is dropped by the events table, a delivery already made is dropped by the ledger, and a job older than three hours is recorded as expired instead of sent."

Read that last clause from the owner's side. A notification job that sat in the DLQ overnight will not be delivered by a redrive; it will be closed as expired. The redrive recovers alerts only when the cause is fixed within three hours of the event being matched. For raw events the age rule of section 10 does the same: a redriven earthquake more than six hours old is stored for the map and alerts nobody. After a long outage the redrive tidies the queues and fills the map. It does not send late alerts, and that is intended. GAP-16 says the same of the jobs that rate limits and time-outs push into the DLQ: "A redrive only helps within the three hours a job stays valid."

What the tests prove of the redrive comes in two parts. `test_redrive_starts_a_move_for_each_dead_letter_queue` in `tests/invariants/test_dlq.py` calls `redrive` with a fake SQS client that records its calls, and checks that it starts one move task per dead-letter queue, each with only a `SourceArn` and no destination. Separately, the tests show that a dead message put back on its queue by hand behaves correctly. What connects the two, that a move task without a destination returns each message to the queue it came from, is AWS's documented behaviour and is unproven here.

### 14.4 What goes wrong without it

`test_a_job_that_waited_too_long_is_dropped_not_sent` queues three jobs, moves the clock forward three hours and one minute, and runs the notifier: nobody receives anything and the queue is empty. Without the deadline, those three people would be told about an earthquake hours after it happened, as if it were now. Without the subscription check, `test_t_unsub_1_an_alert_already_queued_is_not_sent_after_stop` in `tests/invariants/test_privacy.py` would fail: two people in Karachi are subscribed, an M 5.4 is matched and two jobs wait on the queue, and then one of them sends `/stop`. When the notifier runs, that person receives no alert, the neighbour receives one, both queues are empty, and the ledger row for the person who left reads `unsubscribed`. Someone who has just said stop would otherwise get one more alert, which is the opposite of what `/stop` promised. And without idempotent replay, a redrive would be a dangerous button, re-sending whatever had half-succeeded before the failure. The end of `test_t_dlq_1_one_job_telegram_rejects_does_not_drop_the_others` shows the safe version: the job Telegram rejected "left no claim behind", so when the cause is removed and the dead message is put back on the queue, that one subscriber gets the alert and the other nine get nothing more. The test's comment adds the condition from above: "as long as it happens inside the three hours a job stays valid."

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-070 | Message queues and at-least-once delivery | [Section 1](#1-queues-and-at-least-once-delivery-con-070) |
| CON-071 | Visibility timeout, `maxReceiveCount` and dead-letter queues | [Section 2](#2-visibility-timeout-and-dead-letter-queues-con-071) |
| CON-072 | A queue trigger against a wake-up call, and the cost of idle polling | [Section 3](#3-one-queue-with-a-trigger-and-one-emptied-on-a-wake-up-call-con-072) |
| CON-073 | Partial batch failure reporting | [Section 4](#4-reporting-the-failures-of-a-batch-one-by-one-con-073) |
| CON-074 | Partition key and sort key, item layouts, Query against Scan | [Section 5](#5-dynamodb-keys-and-the-three-tables-con-074) |
| CON-075 | Strong and eventual consistency; a pointer item in place of an index | [Section 6](#6-strong-and-eventual-consistency-and-the-pointer-item-con-075) |
| CON-076 | Conditional writes, transactions, and a counter that cannot drift | [Section 7](#7-conditional-writes-and-transactions-con-076) |
| CON-077 | A budget reservation as one conditional update | [Section 8](#8-the-call-budget-as-a-conditional-update-con-077) |
| CON-078 | Deduplication by hazard and tier (new, resume, widened, duplicate, superseded), and a widened circle matched again | [Section 9](#9-is-this-event-news-con-078) |
| CON-079 | Matching as a funnel, and old events that are stored but alert nobody | [Section 10](#10-the-matcher-step-by-step-con-079) |
| CON-080 | Idempotency and the delivery ledger: claim, send, record | [Section 11](#11-idempotency-and-the-delivery-ledger-con-080) |
| CON-081 | Stale claims, and the send with an unknown outcome | [Section 12](#12-stale-claims-and-the-send-nobody-can-account-for-con-081) |
| CON-082 | Sorting a service's answers into permanent and temporary failures | [Section 13](#13-what-telegram-can-answer-con-082) |
| CON-083 | Job expiry, the last check against `/stop`, and the dead-letter redrive | [Section 14](#14-job-expiry-and-the-dead-letter-redrive-con-083) |

## Check your understanding

1. The matcher handles a raw message correctly and crashes before it calls `delete_message`. What does the queue do, and why does no subscriber get a second alert?
2. Both queues could have a Lambda trigger, as the plan says. Why does only one, and what does the poller do at the end of every run because of it?
3. An earthquake arrives as M 5.4, then M 6.3, then M 5.9, then M 6.4, every version at the same epicentre and all within six hours. For each arrival, what does `claim_event` answer and why, and who does the M 6.4 alert? What would the answer to the M 5.9 have been if the M 6.3 had never arrived?
4. Two Lambda runs want to reserve 150 Open-Meteo calls at the same moment while the counter stands at 7,800. Describe what happens with a read-then-write counter, and with `reserve_budget`.
5. Why is the delivery claimed before the message is sent and not recorded after? Give the sequence of events that goes wrong with the other order.
6. A claim goes stale after 120 seconds and the queue's visibility timeout is 180 seconds. What would go wrong if the stale limit were 600 seconds? And what is the risk that comes with any takeover?
7. Telegram answers one job in a batch of ten with 403, and another with 429. What happens to each of those two jobs, to the subscriber of the first, and to the jobs after the second?
8. A bug in a template makes Telegram reject every alert for one event. The owner fixes it the next morning and runs `make redrive`. What is delivered, and why?

<details>
<summary>Answers</summary>

1. The message was received but never deleted, so after the visibility timeout it becomes visible again and is handed out once more (CON-070, CON-071). The second time, `claim_event` in `src/hazards/common/dynamo.py` finds the tier already `fanned_out` and answers `duplicate`, so nothing is fanned out (CON-078). Had the crash come before `mark_fanned_out`, the answer would be `resume`, the jobs would be queued again, and `claim_delivery` would stop each repeat (CON-080).
2. A trigger polls its queue all the time, also when it is empty, and those receives count against SQS's free million: about 648,000 a month for one idle queue by D-01's arithmetic, so two would not fit (CON-072). Only `NotificationQueue` has a trigger. At the end of every run, `run` in `src/hazards/handlers/poll_feeds.py` invokes the matcher asynchronously with `{"drain": true}`, also when nothing new was sent, because messages that failed earlier wait for their next attempt.
3. M 5.4 is tier 1 (advisory, 30 km) and nothing is stored: `new`. M 6.3 is tier 2 (watch, 32.3 km), higher than anything stored: `new`, and subscribers are alerted again. M 5.9 is also tier 2, which is stored and fanned out. Its circle is 30 km, the formula's minimum, and 0 + 30 is less than the stored 32.3, so `_area_widened` says no; `_area_moved` says the radius changed, so `_refresh_event` writes the new title, figures and the smaller circle, and the answer is `duplicate`: nobody is alerted. M 6.4 is still a watch (the warning tier starts at 6.5), with a circle of 35.6 km. The stored circle is now the 30 km one, so 0 + 35.6 is more than 30: the refresh stores the larger circle, puts the status back to `matching` in the same write, and answers `widened`. The matcher fans out over the 35.6 km circle (plus the 0.8 km slack of chapter 02). Everyone within the 32.3 km circle of the M 6.3 already has a watch row in the ledger for this hazard, so their jobs end as `duplicate` in the notifier; only the people between the M 6.3 circle and the M 6.4 circle receive the watch, once. Note that the widening was measured against the 30 km circle, yet nobody between 30 and 32.3 km is told twice: the ledger is keyed by hazard, tier and subscriber, not by circle. Without the M 6.3, the M 5.9 would be the first sight of tier 2 and so `new` (CON-078, CON-080, `claim_event` and `_area_widened` in `src/hazards/common/dynamo.py`, `test_t_dedupe_2_magnitude_revised_upwards_alerts_again`, `test_a_revision_that_widens_the_circle_alerts_the_people_newly_inside`).
4. Read-then-write: both read 7,800, both conclude that 150 more fits, and both go ahead. 300 calls are made, taking the true total to 8,100, past the limit, and if both write back 7,950 the counter does not even show it. With `reserve_budget` each run sends one update, "add 150 if `used` is at most 7,850". Both conditions are checked by DynamoDB against the stored value at the moment of each write: the first makes it 7,950, the second sees 7,950, fails its condition and returns `False` (CON-077).
5. With "send, then record", two runs holding the same job (a duplicate delivery, or a retry while the first is slow) both look in the ledger, both find nothing, and both send before either records. Claiming first with `attribute_not_exists(PK)` lets exactly one run win, and the other is told `busy` or `duplicate` before it sends (CON-080, `claim_delivery`; ADR-0002).
6. A job whose run died at second 0 would come back at second 180 and at second 360, find the dead run's claim still younger than 600 seconds both times, and be told `busy`. Those were its second and third receives, so at the next attempt SQS moves it to the DLQ and the alert is never sent. The limit must stay below the visibility timeout so a redelivered job always finds the old claim stale (CON-081, `DELIVERY_CLAIM_STALE_SECONDS`); `test_a_redelivered_job_always_finds_an_abandoned_claim_stale` would fail on such a change. The risk of any takeover is that the dead run did send before it died, so the subscriber gets the alert twice; D-09 accepts that.
7. The 403 is `blocked`: the delivery is recorded as `undeliverable`, `delete_by_chat` removes the subscriber (and lowers the cell's counter), and the job is done and never retried. The 429 is `rate_limited`: its claim is released, it is reported as failed, and `handle_batch` sets `paused`, so every later job in the batch is reported as failed without being attempted and returns after the visibility timeout (CON-082, `process_job` and `handle_batch` in `src/hazards/handlers/send_telegram.py`).
8. Nothing is delivered. The rejected jobs released their claims, so nothing in the ledger blocks them, but each job carries `not_after`, three hours after it was matched. By the next morning that has passed, so the notifier records each as `expired` and sends nothing. The redrive empties the DLQ safely; it does not send late alerts (CON-083, `JOB_MAX_QUEUE_HOURS`, `docs/runbook.md` section 5, GAP-16).

</details>
