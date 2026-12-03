# 06. AWS and the zero-dollar design

What you will learn:

- What "serverless" means, and how an always-free allowance differs from a 12-month trial and from sign-up credits
- Which AWS services the stack uses, what each does here, and how far each is from its allowance
- What CDK, a construct, `cdk synth` and a CloudFormation template are, and why the template is the thing that is audited
- What every block of `infra/stack.py` creates, and the decision behind each number in it
- Why one small table is the speed limit of a large alert, and why only one of the two queues may have a Lambda trigger
- How the template audit works, what each of its checks refuses, and how the audit itself is tested
- What only a real deploy can prove, as a list you can tick off

Before this, read: [chapter 01](01-the-big-picture.md) and [chapter 04](04-the-pipeline-and-the-ledger.md) (the queues, the three tables and the delivery ledger). [Chapter 05](05-the-bot-the-web-page-and-privacy.md) covers the two function URLs from the caller's side.

Checked against commit `23fd2cd` of the code repository.

Read this first. **Nothing has been deployed.** No AWS account has run this stack and no bill exists. In this chapter, "calculated" means arithmetic on numbers in the code and in `docs/COST_PROOF.md`; "proved" means a test or the audit checks it on the synthesized template; "unproven" means only a real deploy can show it. The AWS allowances themselves were not read first-hand during the build (section 2).

---

## 1. Serverless, and three kinds of "free" (CON-120)

### 1.1 The idea

A traditional system rents a computer that is switched on all month and pays for every hour, busy or idle. A **serverless** system rents nothing. It hands AWS a function and a rule for when to run it, and pays per request and per second of running time. When nothing happens, nothing runs and nothing is charged. The same holds for the queue, the database and the scheduler used here: each is billed by use, not by the hour.

AWS uses the word "free" for three different things, and the difference decides whether this project costs money in its second year.

- **Always free.** A monthly amount of a service that costs nothing, for every account, with no end date. Lambda's first million requests a month are of this kind.
- **Free for 12 months.** Free during the first year of an account and billed after that. `docs/DECISIONS.md` (D-04) puts API Gateway here.
- **Sign-up credits.** A sum of money AWS gives a new account. `docs/COST_PROOF.md` notes that accounts opened after 15 July 2025 start on a "free plan" with credits "that ends after six months or when the credits are spent".

### 1.2 Why it matters here

The mission in `docs/PLAN.md` is "$0.00/month even after AWS promotional sign-up credits expire". Only the first kind of free meets that. So the design rule is strict: every resource in the stack must be of a type with an always-free allowance, sized inside that allowance, and nothing may be billed by the hour.

### 1.3 How this project does it

The rule is two of the plan's invariants. INV-1: "Zero Always-On Compute or Networking". INV-2: "Permanent Free-Tier Ceiling". Both are enforced by code that reads the stack's template and fails the build (section 10). The opening comment of `infra/stack.py` says it in one line: "Every choice here is a cost choice."

One step is outside the code. On the credit-based free plan, the always-free allowances "continue on the paid plan, but the account has to be upgraded to the paid plan to keep running. That step is the owner's" (`docs/COST_PROOF.md`).

### 1.4 What goes wrong without it

The classic failure is a system that is free for a year and then starts billing while nobody is looking: a small always-on database, a NAT gateway, an API Gateway after month twelve. A public safety service run by one person on no budget would then be switched off, or would run up a bill until someone noticed.

## 2. The services, and how far each is from its allowance (CON-121)

### 2.1 The idea

A cost proof for a serverless system is a table: for each service, what the system will use in a month, and what is free. The gap between the two is the headroom. The line with the least headroom is the one that needs attention.

### 2.2 Why it matters here

You will run this on your own account. You should know every service by name, what it is doing for you, and which one is closest to costing money.

### 2.3 How this project does it

`docs/COST_PROOF.md`, part 1, for 1,000 subscribers in 40 cells and a 31-day month. The middle column is what the service does in this system.

| Service | What it does here | Projected use | Free for ever | Headroom |
|---|---|---|---|---|
| EventBridge Scheduler | Starts the poller on four timers | 9,176 invocations | 14,000,000 | 1,500 x |
| Lambda (requests) | Runs the six functions | about 20,000 | 1,000,000 | 50 x |
| Lambda (compute) | The same, measured in memory times time | about 10,000 GB-seconds | 400,000 GB-seconds | 40 x |
| SQS | The two queues and their dead-letter queues | about 700,000 requests | 1,000,000 | 1.4 x |
| DynamoDB (capacity) | The three tables and one index | 16 read and 16 write units | 25 and 25 | 9 units |
| DynamoDB (storage) | The same | under 50 MB | 25 GB | 500 x |
| CloudFront | Serves the web page and the API to browsers | under 5 GB and 100,000 requests | 1 TB and 10,000,000 | 100 x |
| CloudWatch | Logs, alarms, the dashboard, custom metrics | 5 alarms, 1 dashboard, 8 metrics, logs kept 7 days | 10 alarms, 3 dashboards, 10 metrics, 5 GB | within |
| SNS | E-mails the owner when an alarm fires | a few e-mails | 1,000 e-mails | within |
| SSM Parameter Store | Holds the bot token | 1 standard SecureString | standard parameters are free | within |
| KMS | Decrypts the token, with the AWS managed key | a few decrypts per cold start | 20,000 requests | within |
| AWS Budgets | E-mails the owner at the first cent | 2 budgets, no actions | budgets without actions are free | within |
| S3 | Holds the web files, behind CloudFront | 0.25 MB | **no permanent free allowance** | see below |

Three lines need a comment.

**SQS is the tight one.** Of the 700,000 requests, 669,600 are made while nothing is happening at all. Section 5 explains where they come from.

**S3 is not free.** The file says so plainly: the charge is "about $0.00001 a month for storage plus a fraction of a cent for requests. It may round to $0.00 on the bill; that is to be seen at Gate C, not promised here." A second bucket is outside the stack: `cdk bootstrap` creates one for deployment files, and each deploy that changes the code adds a 7 MB package to it, about $0.0002 a month for each package kept. The audit cannot see that bucket.

**The projections are calculations.** The scheduler figure is exact arithmetic: a 31-day month has 44,640 minutes, and 44,640 divided by 10, 15, 30 and 180 is 4,464 + 2,976 + 1,488 + 248 = 9,176. The Lambda compute figure rests on estimated durations (about 3 seconds for a poll and 1 second for a matcher run at 0.25 GB, which gives 9,176 GB-seconds); the file says "The durations are estimates; the dashboard shows the real ones."

### 2.4 What goes wrong without it

Two honest warnings come with the table.

The right-hand columns were **not read first-hand**. Part 2 of `docs/COST_PROOF.md` begins: "The AWS documentation and pricing sites were not reachable from the build environment. The figures below were taken from search-result excerpts of the named pages on 2026-12-02, and one detail (marked) could not be confirmed at all." The unconfirmed detail matters: that the capacity of an index counts against DynamoDB's free 25 units rests on a forum answer, "no official sentence". Part 2 is a list of fourteen claims with a box for you to tick after opening each page. That is GAP-03 in [chapter 08](08-bugs-and-known-gaps.md).

And part 3, "Gate C: the real bill", **is empty**. It is a table of ten checks to fill in after seven unattended days: the Cost Explorer total, the real SQS request count, Lambda GB-seconds, throttle events, and so on. Until then the cost is a projection.

## 3. Infrastructure as code: CDK, synth and the template (CON-122)

### 3.1 The idea

AWS resources can be created by clicking in a web console. Nobody can review a click, repeat it exactly, or test it. **Infrastructure as code** means the resources are described in files, and a tool creates what the files describe.

AWS's own format for that is a **CloudFormation template**: a JSON document that lists resources, each with a type such as `AWS::Lambda::Function` and its properties. CloudFormation creates everything in a template as one unit called a **stack**, and can delete the whole stack again.

Templates are long and repetitive. **CDK** (Cloud Development Kit) lets you write an ordinary program, here in Python, that produces the template. Its building block is the **construct**: a class that stands for one or several resources. `dynamodb.Table(...)` is a construct that becomes one resource. `web_api.add_function_url(...)` is one line that becomes several. Running the program to get the template is called **synthesis**, and the command is `cdk synth`.

### 3.2 Why it matters here

A construct hides what it creates. One innocent line, or a library upgrade, can add a resource you did not ask for. So the rules of section 1 cannot be checked by reading `infra/stack.py`. They have to be checked on the template, where every resource is listed by its exact type.

### 3.3 How this project does it

`cdk.json` tells the `cdk` command how to run the program: `"app": "uv run python infra/app.py"`. `infra/app.py` reads two settings from the command line, the owner's e-mail address and the bot's name, and builds one stack named `HazardAlerts`. It refuses to run without them:

```python
    if not email or not bot:
        raise SystemExit(
            "Set the context: -c alert_email=<address> -c bot_username=<bot name without @>"
        )
```

The whole system is the one class `HazardAlertsStack` in `infra/stack.py`, 451 lines. Synthesized with the real `cdk` command on the build machine, it becomes a template of 62 resources:

```text
 7 IAM roles, 7 IAM policies          6 Lambda functions, 6 log groups
 4 Lambda permissions, 2 function URLs, 1 event source mapping
 4 SQS queues                         3 DynamoDB tables
 4 Scheduler schedules                5 CloudWatch alarms, 1 dashboard
 1 SNS topic, 1 SNS subscription      2 budgets
 1 S3 bucket, 1 bucket policy         1 CloudFront distribution, 1 cache policy,
 1 CDK metadata record                2 origin access controls, 1 response headers policy
```

About a third of those (roles, policies, permissions, the bucket policy, the origin access controls) are never created by name in `stack.py`. Constructs made them.

The template is produced in two ways, and both are audited. The tests synthesize the stack inside Python (`_synth` in `tests/invariants/test_cost.py`). `make synth` runs the real `cdk synth` and then the audit on the file it writes, `cdk.out/HazardAlerts.template.json`. The two differ by one resource: the real command adds an `AWS::CDK::Metadata` record (the Python synthesis at this commit has 61). The audit failed on that record the first time the real output was audited, which is BUG-004 in [chapter 08](08-bugs-and-known-gaps.md).

### 3.4 What goes wrong without it

Without code, the stack could not be rebuilt identically or torn down completely. Without auditing the template, the cost rules would be a hope. D-17 (section 11) is a real case: a convenient CDK construct for uploading web files would have added a helper Lambda function and a custom resource that nobody here wrote.

## 4. The tables, capacity units, and the speed limit of a large alert (CON-123)

### 4.1 The idea

DynamoDB can be paid for in two ways. **On demand**: pay for each read and write. **Provisioned**: reserve a fixed rate of reads and writes per second and pay for the reservation. Only provisioned capacity has an always-free allowance, 25 units of each.

The rate is counted in units. By AWS's definition, one **write unit** is one write a second of an item of up to 1 KB, and one **read unit** is one strongly consistent read a second of an item of up to 4 KB (a read that may be slightly out of date costs half). Those item sizes are AWS's published definition and, like the allowances, were not checked first-hand in this build. A table asked for more than its rate **throttles**: it refuses the extra requests.

Throttling is softened by **burst capacity**. D-02 states it as "five minutes of unused capacity": a table that has been idle has saved up to 300 seconds of its rate and can spend that in a rush.

### 4.2 Why it matters here

Sixteen units is very little. The whole design of [chapter 04](04-the-pipeline-and-the-ledger.md) (one query per cell, one query for the map, no scans) exists to live inside it. And one table decides how fast a big alert goes out.

### 4.3 How this project does it

`infra/stack.py`:

```python
# Provisioned capacity, read/write units. 16 of each in total, inside the 25
# that are free for ever. docs/DECISIONS.md D-02 explains the split.
CAPACITY = {
    "Subscribers": 7,
    "HazardEvents": 3,
    "HazardEvents/RecentEvents": 2,
    "Deliveries": 4,
}
```

Each table is made by `_table`, with the same shape: a partition key `PK` and a sort key `SK`, both strings; `billing_mode=dynamodb.BillingMode.PROVISIONED`; the same number for reads and writes; and `removal_policy=RemovalPolicy.DESTROY`, so that deleting the stack deletes the table ("`make destroy` must leave nothing behind that could cost money"). `HazardEvents` and `Deliveries` have a time-to-live attribute named `ttl`, which makes DynamoDB delete old items by itself; `Subscribers` does not. `HazardEvents` has the one index, `RecentEvents`, which carries thirteen attributes: exactly what the public map shows and nothing else. The thirteen names are one tuple, `RECENT_INDEX_ATTRIBUTES` in `src/hazards/common/dynamo.py`, and both the stack (`non_key_attributes=list(RECENT_INDEX_ATTRIBUTES)`) and the test tables in `tests/support.py` use it. The test tables used to copy every attribute into the index, so a field the map started to read but the index did not carry would have passed every test and been missing in production. The comment above the tuple says what sharing it buys: such a field now "fails a test instead of going missing in production". `test_the_index_carries_every_field_the_public_feed_reads` in `tests/invariants/test_cost.py` checks the template's projection is exactly that tuple.

> **Docs and code differ.** `docs/PLAN.md` gives `Subscribers` 8, `HazardEvents` 4 and `Deliveries` 4, "= 16/16 total", plus an index at 2 and another with no number. An index has its own capacity, so the plan's own figures add up to at least 18 and its Gate A limit of 16 could not pass. D-02 keeps the total at 16 with the indexes included: 7 + 3 + 2 + 4. Nine free units are left.

**The speed limit.** For every alert it sends, the notifier writes to `Deliveries` twice: it claims the delivery before sending and records the outcome after ([chapter 04](04-the-pipeline-and-the-ledger.md)). In `src/hazards/common/dynamo.py` those are a `put_item` in `claim_delivery` and an `update_item` in `finish_delivery`. D-02 does the arithmetic: "Each alert sent is two writes, the claim and then the outcome, so the steady pace is about 2 alerts a second." That is 4 write units divided by 2 writes, if each write costs one unit. A table that was idle beforehand has saved up to five minutes of its rate, 4 x 300 = 1,200 writes, which D-02 says "carries the first 600 or so at the notifier's own pace". So an alert to 1,000 subscribers sends about 600 quickly and the other 400 at 2 a second, which is 200 seconds, and D-02 puts the whole at "about four minutes". For 5,000 subscribers the remaining 4,400 take 2,200 seconds, and D-02 says "about forty" minutes. The decision ends: "None of this is measured." No test exercises throttling.

Each alert also costs one read on `Subscribers`: the notifier checks, immediately before sending, that the chat has not sent `/stop` ([chapter 05](05-the-bot-the-web-page-and-privacy.md), D-21). D-02 counts it in its last paragraph: "Each alert also costs one strongly consistent read of `Subscribers` (the check that the chat is still subscribed, D-21): one read unit for an item this small. At about 2 alerts a second that is well inside the table's 7." So the steady pace spends 2 of the table's 7 read units, and during the first fast burst the reads come out of the table's saved capacity, as the writes do. Like the rest of this section it is a calculation; nothing has measured it.

### 4.4 What goes wrong without it

When `Deliveries` throttles, the claim fails, the notifier reports the job as failed, and SQS hands it out again after the queue's visibility timeout. A job that is handed out three times without success goes to the dead-letter queue, whether or not Telegram was ever asked. Section 5 of `docs/runbook.md` lists both ways in: "A job Telegram rejected three times, or one that was handed back three times without being tried: a rate limit, a throttled claim (`job_failed`) or a batch that ran out of time (`batch_out_of_time`) (GAP-16)". So a large enough alert on too small a table shows up as two alarms, `DynamoThrottles` and `DeadLetters` (section 8), and as alerts that arrive late. The runbook's answer: "If it repeats, raise a table in `infra/stack.py` (9 free units are left)". `tests/invariants/test_cost.py`, test `test_dynamodb_is_provisioned_at_16_units_including_the_index`, pins the total, and the audit fails above 16 and, with a different message, above 25.

## 5. The queues, and why only one has a trigger (CON-124)

### 5.1 The idea

A Lambda function can be attached to an SQS queue with a **trigger** (in the template, an event source mapping). Lambda then watches the queue and calls the function with batches of messages. "Watches" means it asks: Lambda keeps a few **pollers** running that each say to SQS "give me messages, and wait up to 20 seconds if there are none". Each of those asks is a billable SQS request, also when the answer is "nothing".

### 5.2 Why it matters here

The arithmetic, from D-01: five pollers, each asking three times a minute.

```text
5 pollers x 3 requests a minute x 60 x 24 x 31 days = 669,600 requests a month, for one idle queue
two triggered queues                                 = 1,339,200
free                                                 = 1,000,000
```

One trigger fits. Two do not: 339,200 requests over the allowance at $0.40 a million is "about 14 cents a month, for ever". D-01 adds that Lambda can drop to two pollers at low traffic, "but not when a maximum concurrency is set", and the notifier needs that setting. Both statements about Lambda's pollers come from the AWS page listed in `docs/COST_PROOF.md` part 2 and are among the claims not read first-hand.

### 5.3 How this project does it

Four queues: `RawEventsQueue` and `NotificationQueue`, each with a dead-letter queue. Both working queues keep a message for 4 days, hide a message for 180 seconds after handing it out (the visibility timeout), and move it to the dead-letter queue after three receives (`max_receive_count=3`). The dead-letter queues keep messages for 14 days.

Only the notification queue has a trigger:

```python
        notifier.add_event_source(
            event_sources.SqsEventSource(
                notify_queue,
                batch_size=10,
                # At most two batches at once: about 20 messages a second,
                # under Telegram's limit of about 30.
                max_concurrency=2,
                report_batch_item_failures=True,
            )
        )
```

It keeps its trigger because it needs what a trigger gives: batches of ten, a limit of two batches at once for Telegram's rate limit, and failure reporting per message. The 180 seconds of its visibility timeout is written as six times the notifier's 30-second timeout, and is deliberately longer than the 120 seconds after which an abandoned delivery claim may be taken over. The order matters. If a notifier dies after claiming a delivery, SQS hands the job out again after 180 seconds, and the next run must find the dead run's claim stale and take it over. Were the timeout the shorter of the two, the retry would find the claim still fresh, give up, and do so three times, and the job would land in the dead-letter queue. The two numbers live in two files (`DELIVERY_CLAIM_STALE_SECONDS` in `src/hazards/common/config.py`, the queue in `infra/stack.py`), so a test ties them: `test_a_redelivered_job_always_finds_an_abandoned_claim_stale` in `tests/invariants/test_cost.py` reads the synthesized template and checks the stale time is 120, the visibility timeout 180 and larger, at least six times the notifier's timeout ("AWS asks for at least six times the function's timeout"), and that the notifier's timeout exceeds one slow send to Telegram plus 2 seconds.

The raw queue has no trigger. After every poll, the poller wakes the matcher with one asynchronous invoke (`MATCHER_FUNCTION` in the poller's environment), and the matcher empties the queue itself: it deletes the messages it handled and leaves the ones that failed.

> **Docs and code differ.** `docs/PLAN.md` gives both queues a trigger and estimates SQS at "~90,000 requests/mo". The estimate left out idle polling. D-01 removes the raw queue's trigger. The plan's design is still there as a switch, `-c raw_queue_trigger=true`, and with it on the audit reports "2 Lambda triggers poll about 1,339,200 times a month while idle, above the free 1,000,000".

### 5.4 What goes wrong without it

The price of the decision is delay for a failed message. With a trigger, a raw message that failed would be retried when its visibility timeout ends. Without one, it waits for the next poll to wake the matcher, "at most ten minutes later". `tests/invariants/test_cost.py`, test `test_only_the_notification_queue_has_a_lambda_trigger`, checks there is exactly one event source mapping, that it is on the notification queue with a maximum concurrency of 2, and that the constant behind the arithmetic is 669,600. The comments that quote it, on `raw_queue_trigger` in `infra/stack.py` and at the top of `src/hazards/handlers/poll_feeds.py`, round it to "about 670,000".

The real number of empty receives is the first thing to read at Gate C. If Lambda polls an idle queue more than five times every 20 seconds, the SQS line has no headroom left.

## 6. The six functions: memory, architecture and logs (CON-125)

### 6.1 The idea

A Lambda function has four settings that touch cost. **Memory** multiplies the bill: compute is charged in GB-seconds, memory times running time. **Timeout** is the longest one run may last before AWS stops it. **Architecture** is the kind of processor, x86 or ARM. And every function writes its output to a **log group** in CloudWatch Logs, which stores it for as long as the group's **retention** says. A log group that Lambda creates on its own has no retention: it keeps everything for ever, and stored logs are billed by size.

### 6.2 Why it matters here

INV-2 fixes three of these: memory between 128 and 256 MB, ARM, and seven-day logs, "never `Never Expire`". A system meant to run for years on its own must not have a store that only grows.

### 6.3 How this project does it

Every function is made by one helper in `infra/stack.py`, so none can differ by accident:

```python
        log_group = logs.LogGroup(
            self,
            f"{name}Logs",
            retention=logs.RetentionDays.ONE_WEEK,
            removal_policy=RemovalPolicy.DESTROY,
        )
        return lambda_.Function(
            self,
            name,
            runtime=lambda_.Runtime.PYTHON_3_12,
            architecture=lambda_.Architecture.ARM_64,
            memory_size=LAMBDA_MEMORY_MB,
            timeout=timeout,
            handler=handler,
            code=code,
            environment=environment,
            log_group=log_group,
        )
```

The log group is created first, explicitly, with one week of retention, and then handed to the function. `LAMBDA_MEMORY_MB` is 256. All six functions share one code package (`build/lambda`, section 11) and differ only in which handler they start.

| Function | Timeout | Started by | May touch |
|---|---|---|---|
| `Poller` | 240 s | The four schedules | Reads and writes `Subscribers` and `HazardEvents`; sends to the raw queue; invokes the matcher |
| `Matcher` | 120 s | The poller's wake-up call | Reads `Subscribers`; reads and writes `HazardEvents`; consumes the raw queue; sends to the notification queue |
| `Notifier` | 30 s | The trigger on the notification queue | Reads and writes `Deliveries` and `Subscribers`; reads the bot token |
| `WebApi` | 10 s | CloudFront | Reads `HazardEvents`; reads and writes `Subscribers` (unsubscribe); reads the bot token |
| `TelegramWebhook` | 15 s | Telegram | Reads and writes `Subscribers`; reads the bot token |
| `DlqRedrive` | 30 s | The owner, by `make redrive` | Moves messages from the two dead-letter queues back |

The right-hand column is each function's permissions, and it is short on purpose. The matcher cannot read the bot token. The poller cannot touch `Deliveries`. A bug or a break-in in one function reaches only what that function was given.

Two timeouts have a reason in the code. The poller's 240 seconds: "The flood poll is the slow one: up to three new cells at two requests each, then one forecast request per 50 river cells, each with a 20 second timeout. That is 140 seconds at worst for up to 50 cells. A run that is cut off loses nothing: profiles are saved one by one and the next run carries on." Six profile requests and one forecast request, each taking its full 20 seconds, is the 140 seconds; the comment states its own assumption, that there are no more than 50 river cells. The notifier's 30 seconds is shorter than ten sends at Telegram's 8-second limit each, so `handle_batch` in `src/hazards/handlers/send_telegram.py` checks the clock before each send and, with under 10 seconds left, returns the rest of the batch to the queue untouched (BUG-011 in [chapter 08](08-bugs-and-known-gaps.md)).

> **Docs and code differ.** The plan's budget table says 128 MB. D-14 chose 256 MB, the top of what INV-2 allows, because every function imports pydantic and boto3, "which leaves little room in 128 MB and makes cold starts slow". The projected compute at 256 MB is about 10,000 of the 400,000 free GB-seconds.

### 6.4 What goes wrong without it

Without the explicit log group, each function's logs would be kept for ever and would be the one part of the system whose cost grows every day. The audit therefore checks two things, not one: every log group in the template has a retention of exactly 7 days, and every function names a log group that is in the template ("no explicit log group, so its logs would never expire"). `test_lambdas_are_small_arm_and_log_for_seven_days` checks there are six functions and six log groups, all `arm64`, all `python3.12`.

ARM has one consequence for the build: the code package must contain ARM builds of anything compiled (section 11).

## 7. The web side: a private bucket, two function URLs, one distribution (CON-126)

### 7.1 The idea

**CloudFront** is a content delivery network: servers around the world that answer browsers, keep copies of answers, and fetch from an **origin** only when they have no fresh copy. Here there are two origins, an S3 bucket with the web files and a Lambda function with the API.

A **function URL** is an HTTPS address AWS gives a Lambda function. It can be open to anyone (`NONE`) or closed to all but signed AWS requests (`AWS_IAM`).

**Origin access control** (OAC) joins the two ideas: CloudFront signs every request it sends to an origin, and the origin is configured to accept requests from this one distribution only. The origin has no public door at all.

### 7.2 Why it matters here

Anything public can be called by anyone, as often as they like, and Lambda bills per request. Behind OAC, "requests that bypass CloudFront are refused by AWS before the function runs, so they cost nothing" (D-04). CloudFront also caches, so most visitors never reach an origin.

### 7.3 How this project does it

**The bucket** blocks all public access, is encrypted with S3's own keys, refuses plain HTTP, and is deleted with the stack.

**The distribution** has two behaviours. Everything by default goes to the bucket through OAC, is redirected to HTTPS, compressed, and cached with CloudFront's standard policy ("A day at the edge by default: the bucket is almost never read"). `/api/*` goes to the web function's URL through OAC, over HTTPS only, with all methods allowed and a cache policy made for it:

```python
        api_cache = cloudfront.CachePolicy(
            self,
            "ApiCache",
            comment="Honour the function's Cache-Control, five minutes at most",
            min_ttl=Duration.seconds(0),
            default_ttl=Duration.seconds(0),
            max_ttl=Duration.minutes(5),
            # Without these two, CloudFront does not compress what this policy
            # caches, whatever the behaviour's own compress setting says.
            enable_accept_encoding_gzip=True,
            enable_accept_encoding_brotli=True,
```

A default of zero means an answer is cached only if the function asks for it. The list of recent hazards asks for 300 seconds; the health check and the unsubscribe answer say `no-store` ([chapter 05](05-the-bot-the-web-page-and-privacy.md)). Both behaviours attach the security headers, including the content security policy.

The last two settings are about **compression**: a browser says in its request which compressed forms it can read (gzip and brotli are the two common ones), and the server may send the answer squeezed in one of them. Both behaviours say `compress=True`, but, as the comment says, CloudFront does not compress what a cache policy caches unless the policy accepts those encodings. Without the two lines the API's answers would have gone out uncompressed, which is BUG-017 in [chapter 08](08-bugs-and-known-gaps.md). `test_api_responses_are_compressed_at_the_edge` checks that the template's policy has both settings and a maximum of 300 seconds. That proves the template, not what CloudFront does with it: whether answers really arrive compressed can only be seen after a deploy.

**Two function URLs.** `web_api.add_function_url(auth_type=lambda_.FunctionUrlAuthType.AWS_IAM)` is private and reachable only through the distribution. `webhook.add_function_url(auth_type=lambda_.FunctionUrlAuthType.NONE)` is public, because Telegram has to call it and cannot sign requests for AWS. The comment above it: "The webhook is the one function that needs the public address."

> **Docs and code differ.** In `docs/PLAN.md` the browser and the Telegram webhook both reach one "Subscription Lambda URL" through CloudFront. D-04 found that a private function URL needs the caller to send a hash of the body for a POST, which a browser can do and Telegram cannot. So there are two functions built from one module. The plan's optional HTTP API Gateway exists as the switch `-c use_http_api=true`, off by default; the audit refuses it unless told to allow it, because API Gateway is free only for the first twelve months.

### 7.4 What goes wrong without it

`tests/invariants/test_cost.py`, test `test_the_web_function_is_private_and_the_webhook_is_the_only_public_url`, checks the two URLs have exactly those two settings, that the permissions letting CloudFront call the web function name a specific source, and that the bucket's four public-access blocks are all on. The audit refuses any public function URL whose name does not contain `TelegramWebhook`.

The public webhook remains the one open door. It refuses any request without the secret ([chapter 05](05-the-bot-the-web-page-and-privacy.md)), but a refused request is still an invocation. That is GAP-14. Whether the signed path really works end to end (the bucket policy, the signature on a POST) is unproven until a deploy.

## 8. Schedules, alarms, the dashboard and the budgets (CON-127)

### 8.1 The idea

A system with no person watching needs three things from the platform: a clock that starts work, an alarm for each way it can fail silently, and an alarm on money. An **alarm** in CloudWatch watches one number over time and changes state when the number crosses a threshold; an action (here an e-mail through SNS) runs when it does. A **budget** is the same idea for the bill.

### 8.2 Why it matters here

CloudWatch gives ten alarms and three dashboards free. Five functions, four queues and three tables each have several numbers worth watching, far more than ten. The alarms have to be combined.

### 8.3 How this project does it

**Schedules.** One loop over `POLL_SCHEDULES` creates four: `usgs` every 10 minutes, `gdacs` every 15, `weather` every 30, `flood` every 3 hours. Each invokes the poller with the input `{"feeds": ["usgs"]}` and so on, with `retry_attempts=0` ("No retries: the next run is minutes away anyway").

**Alarms**, in `infra/alarms.py`. Each adds up several resources with a math expression, "so five alarms watch everything that can silently go wrong".

| Alarm | Fires when | Read as |
|---|---|---|
| `DeadLetters` | The two dead-letter queues together hold more than 0 messages | A message was handed out three times without success; for a notification job that includes one never tried (GAP-16). Runbook section 5 |
| `LambdaErrors` | Five of the six functions (all but `DlqRedrive`) together had 3 or more errors within one five-minute period | Code is failing. Read that function's logs |
| `DynamoThrottles` | 10 or more throttled requests in a five-minute period, in two of the last three periods | Capacity is too small for the load (section 4) |
| `FeedFailures` | The custom metric `FeedFailures` reaches 6 in an hour | A feed is down, or Open-Meteo is refusing (D-20) |
| `PollerSilent` | The poller ran less than once in each of two 30-minute periods, missing data counted as failure | Nobody is watching the feeds |

The last one is the alarm for the alarm system: every other alarm treats missing data as "fine", and this one treats it as "broken", so a scheduler that stopped is noticed. All five send to one SNS topic with one e-mail subscription, which AWS asks you to confirm by e-mail once.

**The dashboard** is one, named `HazardAlerts`, with six graphs: invocations, errors, the pipeline counters, feeds and budget, queue depth, and DynamoDB consumed capacity with throttles.

**Budgets**, in `infra/budgets.py`. Two, each with a limit of one dollar. `ZeroSpendBudget` e-mails when actual or forecast spend passes 1 per cent of the limit, which is the first cent. `OneDollarBudget` e-mails at 100 per cent. The first cent is written as "one per cent of one dollar" because the direct way, a threshold of 0.01, is below what CloudFormation accepts. That was BUG-005.

### 8.4 What goes wrong without it

`test_alarms_dashboard_budgets_and_metrics_stay_free` checks five alarms, each with an action, one dashboard, two budgets that each e-mail the owner's address, and an e-mail-only subscription. The audit refuses an alarm that notifies nobody, an alarm with a period under 60 seconds (not free), an eleventh alarm and a subscription by SMS.

Know what the budgets do not do. They send an e-mail. They do not stop anything. The docstring of `infra/budgets.py` says "Budgets without actions are free", and a budget without an action cannot switch a resource off. If the zero-spend e-mail arrives, the response is yours.

Read `LambdaErrors` exactly. It describes itself in `infra/alarms.py` as "Three or more function errors inside one five-minute period." and `docs/runbook.md` adds who is counted: "Three or more function errors, all functions together, inside one five-minute period". (Until `4e9201b` the description said "within five minutes", which reads as any five minutes; the alarm never worked that way.) It sums the errors of the five functions it watches (`Poller`, `Matcher`, `Notifier`, `WebApi` and `TelegramWebhook`), so three errors in three different functions count. And it counts per period: it looks at the last three five-minute periods and fires if any one of them holds three errors (`evaluation_periods=3`, `datapoints_to_alarm=1`). One error in each of three periods does not fire it, and nor do three errors that straddle the boundary between two periods.

## 9. One secret, in Parameter Store (CON-128)

### 9.1 The idea

A secret should exist in one place, be readable only by the code that needs it, and never appear in a file, a template or a log. AWS offers two services for this. **Secrets Manager** is made for secrets and charges per secret per month. **Systems Manager Parameter Store** is a simple store of named values; its standard parameters are free, and a `SecureString` parameter is stored encrypted with a key held by **KMS**, AWS's key service.

### 9.2 Why it matters here

The bot token is the only secret in the system ([chapter 05](05-the-bot-the-web-page-and-privacy.md) shows how the other two are derived from it). `docs/PLAN.md` rules: Parameter Store, "never AWS Secrets Manager (which costs $0.40/secret/month!)". Forty cents is not zero.

### 9.3 How this project does it

The token is not in the stack at all. The owner stores it with `make put-token`, which asks for it without showing it on screen and writes it as a `SecureString` in the standard tier under the name `/hazard-alerts/telegram-bot-token`. The stack only knows the name, and passes the name to the functions as the environment variable `BOT_TOKEN_PARAMETER`.

Reading it needs two permissions, given by `_grant_bot_token` in `infra/stack.py`:

```python
        function.add_to_role_policy(
            iam.PolicyStatement(
                actions=["kms:Decrypt"],
                resources=["*"],
                conditions={
                    "StringEquals": {"kms:ViaService": f"ssm.{self.region}.amazonaws.com"},
                    "ForAnyValue:StringEquals": {"kms:ResourceAliases": "alias/aws/ssm"},
                },
            )
        )
```

The first statement (not shown) allows `ssm:GetParameter` on that one parameter. This one allows decryption, narrowed by two conditions: only when the request comes through Parameter Store, and only with the AWS managed key for Parameter Store. `docs/COST_PROOF.md` lists AWS managed keys as having no monthly fee. A key of your own would be a new resource of type `AWS::KMS::Key`, which the audit forbids.

At run time, `Deps.bot_token()` in `src/hazards/handlers/deps.py` fetches the token on first use and keeps it in memory for the life of that copy of the function, so it is read once per cold start and not once per message.

### 9.4 What goes wrong without it

`test_the_bot_token_is_the_only_secret_and_lives_in_parameter_store` checks that the template contains no mention of Secrets Manager, that no function has an environment variable with `TOKEN` in its name other than the parameter's name, and that exactly three functions can read the parameter: `Notifier`, `TelegramWebhook` and `WebApi`.

The KMS condition is the single most likely thing to be wrong on first deploy. `docs/runbook.md` section 8 says so: "IAM permissions (the KMS condition for the SecureString is the most likely)". A mock cannot check a permission; only AWS can. If it is wrong, the symptom is the notifier, the webhook and the web API failing with an access error on their first run, and the `LambdaErrors` alarm.

Since the parameter is outside the stack, `make destroy` does not delete it. Remove it by hand if the account is being closed.

## 10. The template audit (CON-129)

### 10.1 The idea

There are two ways to write a rule about what may exist. A **deny-list** names what is forbidden: no EC2, no RDS, no NAT gateway. Everything not named is allowed, including every service that did not occur to the author and every service AWS launches next year. An **allow-list** names what is permitted. Everything else fails, whatever it is.

For a rule whose purpose is "nothing here can cost money", only the allow-list is safe. The unknown must fail.

A second idea: a check that has never failed has not been shown to work. An audit is code, and can be wrong in the direction of always saying yes. So the audit is tested by handing it templates that were broken on purpose.

### 10.2 Why it matters here

This audit is Gate A. It is the only thing that stands between a change to `infra/stack.py` and a deploy, and it is how INV-1 and INV-2 are enforced and not merely stated.

### 10.3 How this project does it

`infra/template_assertions.py` has one entry point, `audit(template)`, which returns a list of violations, empty when the template is safe. It is used by the tests, by `make synth` on the real `cdk synth` output, and by hand as `python -m infra.template_assertions <template.json>`. Run on the build machine it prints `resources: 62, DynamoDB units: 16 read / 16 write, scheduler invocations a month: 9,176` and `Gate A audit: passed`.

`forbidden_resources` (T-COST-1) holds the allow-list: `ALLOWED_TYPES`, 22 resource types. A type not in it fails with "is not on the allow-list". A second list, `FORBIDDEN_PREFIXES`, names the types INV-1 calls out (EC2, RDS, load balancers, Kinesis, Secrets Manager, custom resources and others); the comment says why it exists although the allow-list already excludes them: "naming them gives a clearer message". The function also refuses a Lambda attached to a VPC, Lambda@Edge, a web firewall, and CloudFront logging to S3.

`cost_ceiling_violations` (T-COST-2) checks sizes and settings:

| Area | What is refused |
|---|---|
| DynamoDB | On-demand billing; no provisioned throughput; point-in-time recovery; streams; a table class other than Standard; a customer-managed key; more than 16 units in total (Gate A) or more than 25 (the free limit), reads and writes separately |
| Logs | Any log group whose retention is not exactly 7 days |
| Lambda | Memory outside 128 to 256 MB; an architecture other than `arm64`; a timeout above five minutes; reserved concurrency; no explicit log group; any version or alias |
| SQS | Idle polling above 1,000,000 a month (the number of triggers times 669,600); an encrypted or FIFO queue; a working queue without a dead-letter queue or with a receive count other than 3; a trigger without per-message failure reporting |
| Scheduler | More than 14,000,000 invocations a month, computed from the schedule expressions |
| CloudWatch | More than 10 alarms; an alarm with a period under 60 seconds; an alarm with no action; more than 3 dashboards; more than 50 metrics on a dashboard; more than 10 custom metrics |
| Budgets | Fewer than two; a budget with no e-mail subscriber |
| S3 | Versioning; a bucket that is not fully private |
| SNS | Any subscription that is not e-mail |
| Function URLs | A public URL on anything but the Telegram webhook |

The second half of `tests/invariants/test_cost.py` is the audit of the audit. `test_t_cost_1_fails_on_a_forbidden_or_unlisted_resource` adds one intruder at a time to the real template, eleven kinds, and requires exactly one violation each time. Ten are on the forbidden list. The eleventh, `AWS::Bedrock::Agent`, is on no list at all, and fails because it is not allowed: that case is the allow-list doing its job. Then sixteen mutations each break one thing in the real template (on-demand billing, capacity of 17, a 1 GB function, an x86 function, logs kept a month, logs kept for ever, no budgets, eleven alarms, queues without dead-letter queues, a public web function, 400 extra schedules firing every minute, SMS alarms, and others) and each must produce a violation containing the expected words.

### 10.4 What goes wrong without it

With a deny-list, D-17's helper Lambda would have passed. With an untested audit, a typing mistake in a property name would make a check silently always pass.

The audit's limits are as important as its checks. It reads one template. It cannot see the bootstrap bucket, the parameter, or anything created by hand. And it checks **sizes, not use**: it can prove that Lambda memory is 256 MB, not that fewer than a million requests will arrive. Traffic from outside (the public webhook, the web page) is bounded by nothing in the template. The budgets are the guard for that, after the fact.

## 11. Three build decisions: ARM without Docker, web files outside the stack, no reserved concurrency (CON-130)

### 11.1 The idea

A Lambda code package is a folder: your code plus the libraries it imports. Pure Python libraries are the same files everywhere. A library with a compiled part is built separately for each operating system and processor, and the file for one does not load on another. Lambda here runs Linux on ARM. The owner's machine is a Mac. The usual answer is to build inside a Docker container that imitates Lambda.

### 11.2 Why it matters here

The package has one runtime dependency, pydantic, and pydantic has a compiled core. A package assembled naively on a Mac would deploy without complaint and then fail at import on every invocation of every function.

### 11.3 How this project does it

**Bundling.** `scripts/bundle.sh` asks the package tool for the right files directly, with no Docker:

```bash
uv pip install \
  --target build/lambda \
  --python-platform aarch64-manylinux2014 \
  --python-version 3.12 \
  --only-binary :all: \
  --require-hashes \
  --quiet \
  -r build/requirements.txt
```

`--python-platform aarch64-manylinux2014` says: fetch the builds for Linux on ARM, whatever machine this is. `--only-binary :all:` forbids compiling anything locally, which would produce the wrong kind. `--require-hashes` accepts only the exact files recorded in the lock file ([chapter 07](07-tech-stack-and-working-rules.md)). The script then copies `src/hazards` in, removes caches, and ends with a check of its own: if the compiled part of pydantic in the folder is not an `aarch64` file, it stops with "bundle: pydantic_core is not an aarch64 build". boto3 is not bundled; the Lambda runtime provides it. On the build machine the folder comes to 7.1 MB.

**Web files (D-17).** CDK has a construct that uploads a folder to a bucket during deploy, and an option that empties a bucket on delete. Each "add a helper Lambda and a custom resource to the stack. Those are not arm64, are not on the audit's allow-list, and would be the only resources nobody here wrote." So the stack creates the bucket and nothing more. `make deploy` uploads `web/` after the stack is up (it ends by running `make web`) and tells CloudFront to drop its copies; `make destroy` empties the bucket first, because CloudFormation cannot delete a bucket that has files in it.

The upload also writes one file, `web/config.json`, holding the bot's name, which the page needs to build its sign-up link (`publish_web` in `scripts/ops.py`). `make web` can be run on its own, to republish the page, and it used to accept an empty name. The page would then have been published with its sign-up button left disabled, since `web/app.js` builds the link only when it has a bot name. It now depends on a small check in the `Makefile`, `guard-bot`, which stops with "set BOT_USERNAME (without @)" when the name is missing. `make deploy` and `make synth` already had the same check inside `guard-settings`.

**No reserved concurrency (D-18).** Reserved concurrency caps how many copies of a function may run at once, which would cap what the public webhook can cost. But "a new AWS account has a concurrency quota of 10, AWS requires 10 to stay unreserved, and a stack that reserves anything then fails to deploy". The audit therefore refuses reserved concurrency, and "the budgets alert on the first cent instead".

### 11.4 What goes wrong without it

Each of the three avoids a failure that would appear only at deploy time: a package that cannot be imported, a template the audit rejects, and a stack that a new account cannot create. The cost of D-18 is GAP-14 again: there is no hard ceiling on webhook invocations.

The bundle's own check proves the file is an ARM build. It does not prove the package runs on Lambda; "the Lambda package on a real arm64 runtime" is on the runbook's list of things never run.

## 12. What only a real deploy can prove (CON-131)

### 12.1 The idea

Tests run against stand-ins: a mock of AWS, a fake Telegram, a template that no AWS service has read. A stand-in agrees with the real thing only as far as its authors made it agree. The honest position after a build like this is a list of what the stand-ins cannot show.

### 12.2 Why it matters here

You are the one who will deploy. This list is what to watch, in the order it is likely to bite.

### 12.3 How this project does it

`docs/runbook.md` section 8, in full: "As of 2026-12-02 the stack has been synthesized and audited but **not deployed**, and no message has been sent to Telegram. Expect the first deploy to find things the tests could not: IAM permissions (the KMS condition for the SecureString is the most likely), the Lambda package on a real arm64 runtime, the CloudFront signature on `/api/unsubscribe`, and Telegram's real answers." Step 9 of the first-deploy list (open the site, sign up, send `/test`, run `make inject-drill`) exercises all four.

| What is unproven | Where it is recorded | How it gets proved |
|---|---|---|
| IAM permissions, above all the KMS condition for the token | GAP-02, runbook section 8 | The first `/start` after `make set-webhook` either answers or fails with an access error |
| The code package on a real ARM runtime | GAP-02 | The first invocation of any function |
| The CloudFront signature on a POST to `/api/unsubscribe` | GAP-02 | Use a one-click link once, live |
| Telegram's real answers (blocked, rate limited, errors) | GAP-02, `docs/API_NOTES.md` | Gate C; the client was written from documentation |
| The AWS allowances in the cost table | GAP-03 | Tick the fourteen boxes in `docs/COST_PROOF.md` part 2 |
| That CloudFormation accepts the template at all | Gate A is "passed locally" in `docs/PROGRESS.md` | The first `make deploy` |
| The real number of idle SQS requests | COST_PROOF part 3 | `NumberOfEmptyReceives` after seven days |
| The real Lambda GB-seconds and the S3 fraction of a cent | COST_PROOF part 3 | Cost Explorer after seven days |
| How fast a large alert drains through `Deliveries` | Section 4 of this chapter | The throttle graph during a drill to many subscribers |
| Open-Meteo refusing calls because other AWS customers share Lambda's outgoing addresses | GAP-13, D-20 | The `FeedFailures` total at Gate C |
| What an attacker can cost by calling the public webhook | GAP-14 | Not provable in advance; the budgets report it |
| How many cells the daily call budget can serve: each river cell costs 56 weather and flood calls a day and each other cell 48, so the 8,000-call breaker starts refusing the day's last polls at about 140 cells | GAP-15 | Watch the cell count and `BudgetRefusals` on the dashboard; GAP-15 suggests slower polling per cell, or Open-Meteo's paid plan, when the count nears 100 |
| Whether jobs land in the dead-letter queue without ever being tried, after three rounds of Telegram's rate limit, a throttled claim on `Deliveries` or a notifier out of time | GAP-16 | The `DeadLetters` alarm during a large alert. A redrive helps only within the three hours a job stays valid, and Telegram's `retry_after` is logged but not used |
| That a person who subscribed a moment before an event can miss that one event, because the matcher reads subscribers with eventual consistency | GAP-17 | Accepted in `docs/PROGRESS.md`; a consistent read would double the read cost of every match |
| Whether a large real polygon fits the cover limit: a polygon above 60,000 cells is treated as corrupt, and the polygon cover refuses on its bounding box alone, where the circle cover allows four times as many candidates | GAP-18 | Nothing to watch yet: no feed sends polygons (D-07). Before GDACS footprints are used (GAP-09), size the polygon limit from real footprints |

What **is** proved, by `make check` on every run: the template contains only allowed resource types; capacity is 16 and 16; every function is 256 MB on ARM with seven-day logs; exactly one queue has a trigger; the web function is private; the token is in no template and no environment variable; the index carries exactly `RECENT_INDEX_ATTRIBUTES`; the API cache policy accepts gzip and brotli; the notification queue's visibility timeout outlasts a delivery claim; and the audit rejects each of 28 deliberately broken templates.

### 12.4 What goes wrong without it

The risk in a well-tested build is believing the tests cover the deploy. They do not. Treat the first deploy as an experiment with a checklist, do it when you have an hour to watch it, and fill in part 3 of `docs/COST_PROOF.md` after seven days. Gate C "passes when the total is $0.00 (or the S3 fraction of a cent), no dead-letter message is unexplained, and `/stop` was seen to delete."

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-120 | Serverless billing, and always-free against 12-month and credit-based free | [Section 1](#1-serverless-and-three-kinds-of-free-con-120) |
| CON-121 | The services in the stack and the headroom of each | [Section 2](#2-the-services-and-how-far-each-is-from-its-allowance-con-121) |
| CON-122 | Infrastructure as code: CDK, constructs, synthesis, the CloudFormation template | [Section 3](#3-infrastructure-as-code-cdk-synth-and-the-template-con-122) |
| CON-123 | Provisioned capacity units, burst capacity, and `Deliveries` as the speed limit | [Section 4](#4-the-tables-capacity-units-and-the-speed-limit-of-a-large-alert-con-123) |
| CON-124 | Idle polling by a Lambda trigger, and the one-trigger design | [Section 5](#5-the-queues-and-why-only-one-has-a-trigger-con-124) |
| CON-125 | Function memory, timeout, architecture, and explicit log groups with retention | [Section 6](#6-the-six-functions-memory-architecture-and-logs-con-125) |
| CON-126 | CloudFront, function URLs and origin access control | [Section 7](#7-the-web-side-a-private-bucket-two-function-urls-one-distribution-con-126) |
| CON-127 | Schedules, combined alarms, the dashboard and budgets | [Section 8](#8-schedules-alarms-the-dashboard-and-the-budgets-con-127) |
| CON-128 | One secret in Parameter Store, and why not Secrets Manager | [Section 9](#9-one-secret-in-parameter-store-con-128) |
| CON-129 | Allow-list against deny-list, and testing an audit with broken inputs | [Section 10](#10-the-template-audit-con-129) |
| CON-130 | Bundling for ARM without Docker, web files outside the stack, no reserved concurrency | [Section 11](#11-three-build-decisions-arm-without-docker-web-files-outside-the-stack-no-reserved-concurrency-con-130) |
| CON-131 | What a mock cannot prove: the deploy checklist | [Section 12](#12-what-only-a-real-deploy-can-prove-con-131) |

## Check your understanding

1. API Gateway would have been simpler than a function URL behind CloudFront. Which kind of "free" is it, and why does that rule it out here?
2. The system is completely idle for a month: no events, no subscribers. Which service still makes about 670,000 billable requests, and what makes them?
3. Someone adds a trigger to the raw events queue "to make retries faster". What does `make check` say, and what would the change cost?
4. The plan's capacity numbers were 8, 4 and 4, "= 16". Why could its own Gate A not pass with them?
5. An earthquake alert goes to 3,000 subscribers. Which table limits how fast it is sent, how many writes does each alert cost in the code, and which two alarms might you see?
6. Why does the audit use an allow-list when it also has a list of forbidden types? Name the test case that shows the difference.
7. The audit passes. Name two ways the system could still cost money that the audit cannot see.
8. Why is the bot token not created by the stack, and what are the two permissions a function needs to read it?

<details>
<summary>Answers</summary>

1. Free for the first twelve months only (D-04). The mission is $0.00 after credits and trials end, so only always-free allowances count (CON-120). The audit refuses API Gateway types unless `allow_http_api` is set (`infra/template_assertions.py`).
2. SQS. The Lambda trigger on the notification queue keeps five pollers asking three times a minute each: 5 x 3 x 60 x 24 x 31 = 669,600 (CON-124, `SQS_REQUESTS_PER_IDLE_TRIGGER`). That this is how Lambda polls is one of the claims not read first-hand.
3. The audit fails with "2 Lambda triggers poll about 1,339,200 times a month while idle, above the free 1,000,000". The excess of 339,200 requests would cost about 14 cents a month (CON-124, D-01, `test_the_toggles_are_off_by_default_and_audited_when_on`).
4. The plan also had indexes, and an index on a provisioned table has its own capacity. With an index at 2 the total is at least 18, above the Gate A limit of 16 (CON-123, D-02).
5. `Deliveries`, at 4 write units. Each alert sent costs two writes, the claim in `claim_delivery` and the record in `finish_delivery` (`src/hazards/common/dynamo.py`). `DynamoThrottles` first, and `DeadLetters` if jobs fail three times (CON-123, CON-127).
6. A forbidden list only stops what its author thought of. The allow-list stops everything else too. `AWS::Bedrock::Agent` is on no forbidden list and still fails, in `test_t_cost_1_fails_on_a_forbidden_or_unlisted_resource` (CON-129).
7. Any two of: traffic, since the audit checks sizes and not use (calls to the public webhook, GAP-14); the S3 bucket, which has no free allowance; the bootstrap bucket outside the stack; an allowance in `docs/COST_PROOF.md` being wrong, since none was read first-hand (CON-121, CON-129).
8. A secret created by the stack would have to appear in the template or be generated by a resource the audit forbids; here the owner stores it once with `make put-token` and the stack knows only its name. Reading it needs `ssm:GetParameter` on that parameter and `kms:Decrypt` limited to the AWS managed key used through Parameter Store (CON-128, `_grant_bot_token` in `infra/stack.py`).

</details>
