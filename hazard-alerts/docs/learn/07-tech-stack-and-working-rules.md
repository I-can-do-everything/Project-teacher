# 07. Tech stack and working rules

What you will learn:

- What each tool in the repository does and why it was chosen: uv, ruff, mypy, pytest, hypothesis, moto and pre-commit
- Why `make check` is the only gate, why there is no CI, and what each Makefile target does
- How handlers receive the outside world as one object, and why that makes every invariant testable without a network
- What a mock of AWS can show and what it cannot
- How logs and metrics are written so that metrics cost nothing, and why they carry no dimensions
- How the JavaScript is tested from Python, and what the local dev server and the operator commands do
- What the commit history shows, and why a check must never be run inside a shell pipe

Before this, read: [chapter 01](01-the-big-picture.md). [Chapter 06](06-aws-and-the-zero-dollar-design.md) covers the template audit that `make check` runs.

Checked against commit `23fd2cd` of the code repository. Counts of tests, and the results of running the linter on older commits, come from running the tools at that commit on the build machine.

---

## 1. uv, the lock file and the layout of the project (CON-150)

### 1.1 The idea

A Python project depends on other people's packages, and those depend on more. "Install pydantic" means something different each month, because new versions come out. A **lock file** ends that: it records the exact version and the checksum of every package, direct or indirect, that the project was last tested with. Installing from the lock file gives the same files on every machine and on every day.

**uv** is the tool that does this here. It reads the project's wishes from `pyproject.toml`, resolves them into `uv.lock`, creates a private environment in `.venv`, and runs commands inside it with `uv run`.

### 1.2 Why it matters here

Three places must run the same code: the build machine, your Mac, and AWS Lambda. The lock file is what makes "it passed here" mean something there. It is also what the Lambda package is built from ([chapter 06](06-aws-and-the-zero-dollar-design.md), `scripts/bundle.sh` installs with `--require-hashes`).

### 1.3 How this project does it

`pyproject.toml`:

```toml
requires-python = ">=3.12,<3.13"
# Runtime dependencies are bundled into the Lambda package. boto3 is not
# listed: the Lambda Python runtime provides it. Keep this list short, every
# megabyte here is cold-start time on a 256 MB function.
dependencies = [
    "pydantic>=2.9,<3",
]
```

The code that runs on AWS has **one** dependency, pydantic, which validates every event and job that crosses a queue. Python is held to 3.12, the version the Lambda functions run. HTTP is done with the standard library (`src/hazards/common/http.py`), so no HTTP package is shipped. The comment's 256 MB is the memory every function has (D-14).

Everything else is in a **dependency group** named `dev`, which is installed on a developer's machine and never bundled: boto3, moto, pytest, hypothesis, ruff, mypy, the CDK libraries and pre-commit.

The layout is the "src layout": the importable package is `src/hazards/`, not a folder at the top level. A test run therefore cannot import the code by the accident of standing in the right directory; the path is stated once, in the pytest settings (`pythonpath = ["src", "."]`).

```text
src/hazards/   the code that runs on Lambda        infra/     the CDK stack and its audit
tests/         unit, integration, invariants       scripts/   bundle, operator commands, dev server, secret scan
web/           the static page                     docs/      plan, decisions, runbook, cost proof
```

### 1.4 What goes wrong without it

Without a lock file, a deploy next year would silently pick up whatever versions exist then, untested. With runtime and development packages in one list, the Lambda package would carry the test tools, the linter and the CDK libraries to every function.

## 2. ruff: one formatter and one linter (CON-151)

### 2.1 The idea

A **formatter** rewrites code into one fixed layout, so that nobody argues about layout and a change shows only what changed. A **linter** reads code without running it and reports patterns that are usually mistakes: a variable never used, a time without a time zone, a call that is unsafe.

### 2.2 Why it matters here

Most of this code was written quickly, in one day. A linter is a second reader that does not get tired, and some of its rule families match this system's own risks exactly.

### 2.3 How this project does it

ruff does both jobs. `make lint` runs `ruff format --check .` and `ruff check .`; `make fmt` applies the fixes. The line length is 100. The linter's rule families are chosen in `pyproject.toml`:

```toml
select = ["E", "F", "W", "I", "B", "UP", "SIM", "C4", "PIE", "RET", "S", "DTZ", "T20", "PT", "RUF"]
```

| Family | What it looks for | Why it earns its place here |
|---|---|---|
| `E`, `W`, `F` | Style errors, and plain mistakes such as unused imports and undefined names | The base set |
| `I` | Import order | Stable diffs |
| `B` | Likely bugs, such as a mutable default argument | Cheap to catch early |
| `UP`, `SIM`, `C4`, `PIE`, `RET` | Old-fashioned or needlessly complicated code | Keeps the code short enough to read whole |
| `S` | Security: unsafe calls, things that look like passwords | The code opens URLs and handles a token |
| `DTZ` | A date or time made without a time zone | Every event time here is UTC; one naive time would shift alerts by hours |
| `T20` | A `print` call | Output must go through `log()` (section 9), or it is not structured |
| `PT` | pytest style | Uniform tests |
| `RUF` | ruff's own checks, among them a `# noqa` comment that no longer silences anything | See section 12 |

Four rules are switched off, each with its reason in the file: `S101` because "assert is how pytest works", and `RUF001` to `RUF003` (characters that look like other characters) because "Urdu templates contain non-ASCII punctuation on purpose". Tests and scripts get a few more exemptions; scripts may `print`.

A rule can be silenced on one line with `# noqa: <rule>`, and each use in the code says why. `src/hazards/common/http.py` calls `urlopen`, which `S310` flags because it can open local files; the line carries `# noqa: S310`, and the line above it refuses any address that does not start with `https://`.

### 2.4 What goes wrong without it

The practical case is section 12: a lint failure did reach a commit, and why it did is a lesson about how the check was run, not about the linter.

## 3. mypy in strict mode (CON-152)

### 3.1 The idea

Python does not check types before running. `send_message(chat_id, text)` called with the arguments swapped fails only when that line runs, perhaps in production during an earthquake. A **type checker** reads the annotations (`chat_id: int`, `text: str`) and proves, without running anything, that every call fits. **Strict mode** means nothing may be left unannotated: every function states what it takes and what it returns.

### 3.2 Why it matters here

The pipeline passes the same few shapes (an event, a job, a subscriber) through four functions and two queues. A type checker follows a shape through all of them.

### 3.3 How this project does it

`pyproject.toml`:

```toml
[tool.mypy]
python_version = "3.12"
strict = true
files = ["src", "infra", "tests", "scripts"]
mypy_path = ["src", "."]
explicit_package_bases = true
plugins = ["pydantic.mypy"]
```

Strictness covers everything, the tests and the scripts included. `mypy_path` and `explicit_package_bases` tell mypy where packages start, the same two folders pytest is given, so that `hazards` and `infra` are found as packages. The pydantic plugin lets mypy understand the models, so that building a `NormalizedHazardEvent` with a missing field is a type error and not only a run-time one.

One exemption is declared: boto3, botocore and moto have no type information, so mypy is told to skip them. The effect is visible in `src/hazards/handlers/deps.py`, where the AWS clients are typed `Any`:

```python
    sqs: Any = None
    lambda_client: Any = None
    ssm: Any = None
```

The types also carry design. `HttpClient` in `src/hazards/common/http.py` is a `Protocol`: a description of two methods, `get` and `post_json`. Anything with those two methods counts as an `HttpClient`. That is how the test double `FakeHttp` (section 6) can stand in for the real client and still pass the type checker, without inheriting from anything.

### 3.4 What goes wrong without it

Calls to AWS are the gap: because the clients are `Any`, a misspelt argument to `send_message_batch` is not caught by mypy. It is caught only by a test that makes the call against moto (section 5).

## 4. pytest, markers and property tests (CON-153)

### 4.1 The idea

A test is a small program that runs a piece of the system and asserts what must be true afterwards. pytest finds every function named `test_...` and runs it. A **marker** is a label on a test, so that a group can be run alone.

An ordinary test checks examples its author thought of. A **property test** states a rule that must hold for all inputs, and a library, here hypothesis, generates hundreds of inputs trying to break it, including the awkward ones: zero, the poles, the date line. When it finds a failure it shrinks it to the smallest input that still fails.

### 4.2 Why it matters here

The plan defines the system by seven invariants, each with a named test (T-COST-1 to T-UNSUB-1). The tests are not an afterthought to the design; they are how the design is stated.

### 4.3 How this project does it

At this commit `uv run pytest` collects 189 tests in three folders: `tests/unit/` (79: geo-maths, feed adapters, the web page), `tests/integration/` (12: the bot conversation, the web API, the Gate B drill) and `tests/invariants/` (98: one file per invariant). The four newest are in `tests/invariants/test_dedupe.py`. Two came with `4e9201b` and prove that a revised earthquake whose circle grows reaches the people newly inside it (BUG-019 in [chapter 08](08-bugs-and-known-gaps.md)); two came with the last commit, `23fd2cd`, and hold the six-hour rule for such a widening and follow a cyclone that GDACS reports at a new position. The settings in `pyproject.toml`:

```toml
addopts = "-q --strict-markers"
markers = [
    "invariant: enforces one of the hard invariants INV-1 to INV-7",
    "gate: part of a gate drill (Gate A or Gate B)",
]
filterwarnings = [
    "error",
```

Two markers exist. `invariant` is on every test in `tests/invariants/`. `gate` is on the template audit and the disaster replay, 48 tests, and `make drill` runs those alone, verbosely. `--strict-markers` makes a misspelt marker an error, so a test cannot drop out of a group through a typing mistake. `filterwarnings = ["error", ...]` turns any warning into a failure, with four named exceptions for deprecation notices from the AWS and CDK libraries: a library announcing that something will stop working is treated as a problem today.

hypothesis is set up once, in `tests/conftest.py`:

```python
settings.register_profile(
    "default", max_examples=200, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)
```

Every property test runs 200 generated examples. A real one, from `tests/invariants/test_privacy.py`: for any latitude and longitude, rounding to two decimals moves the point by no more than the 0.8 km the matcher allows for ([chapter 05](05-the-bot-the-web-page-and-privacy.md)). The geohash covers are tested the same way ([chapter 02](02-geohash-and-distance.md)), and that is how BUG-001 was found: a cell index computed by arithmetic disagreed with the encoder exactly on a cell boundary, a case no hand-written example had included.

### 4.4 What goes wrong without it

The whole run takes about two minutes on the build machine. That is too long to sit through at every commit, which fits where the hooks put it: the tests run before a push, and only the quick checks run at every commit (section 7). A suite nobody waits for is a suite that gets skipped, so the two-minute figure is worth watching as tests are added.

A green test proves something only if it could have been red. One assertion in `tests/invariants/test_dedupe.py` was meant to show that a re-poll with nothing new writes nothing, and it compared the events table's `ItemCount` before and after. An update changes an item in place and leaves the count as it was, so the assertion would have passed whatever the code wrote. Three chapter writers found it separately, and since `4e9201b` the test wraps `update_item` and asserts that no write was made ([chapter 08](08-bugs-and-known-gaps.md)). The habit it teaches: when you write a test that says "nothing happened", break the code on purpose once and watch the test fail.

## 5. moto: a mock of AWS, and its limits (CON-154)

### 5.1 The idea

A **mock** is a stand-in that answers like the real thing. moto is a mock of AWS: inside a `with mock_aws():` block, the ordinary AWS library (boto3) talks to an imitation DynamoDB, SQS and Parameter Store held in memory. Tables can be created, written with conditions and queried; queues deliver, redeliver and dead-letter. Nothing leaves the machine.

### 5.2 Why it matters here

The invariants about "never twice" and "one bad message costs only itself" live in conditional writes and queue behaviour. They cannot be tested with a hand-made dictionary pretending to be a database. They need something that implements DynamoDB's conditions and SQS's receive counts.

### 5.3 How this project does it

`tests/conftest.py`:

```python
# Fake credentials before anything imports boto3: no test may reach AWS.
os.environ.update(
    {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_SESSION_TOKEN": "testing",
        "AWS_DEFAULT_REGION": "us-east-1",
    }
)
```

```python
@pytest.fixture
def world() -> Iterator[World]:
    with mock_aws():
        yield build_world()
```

The fake credentials are a safety catch: even if a test escaped the mock, it could not act on a real account. A **fixture** is something pytest builds for each test that asks for it by name; a test that takes `world` gets a fresh set of three tables, two queues with their dead-letter queues, and the bot token as a parameter, and they vanish when the test ends.

The mock tables must have the shape of the deployed ones, or the tests prove something about a system that will not exist. `tests/invariants/test_cost.py`, test `test_the_tables_in_the_tests_have_the_deployed_shape`, compares the key schema used in `tests/support.py` with the synthesized template and checks the attributes the public map needs are in the deployed index. A second test, `test_the_index_carries_every_field_the_public_feed_reads`, checks the template's index copies exactly the attributes named in `RECENT_INDEX_ATTRIBUTES` in `src/hazards/common/dynamo.py`, and the mock tables in `tests/support.py` are built from the same tuple.

### 5.4 What goes wrong without it

Know where the imitation stops. Three things were never exercised by any test, and each is on the deploy checklist in [chapter 06](06-aws-and-the-zero-dollar-design.md):

- **Permissions.** The tests call the code directly with clients that may do anything. Whether each function's role allows what it does is checked by AWS alone. `docs/runbook.md` names IAM first among the things the first deploy may find.
- **Capacity.** No test throttles. How the pipeline behaves when a table of 4 write units is asked for more is a calculation.
- **Time.** The test queues have a visibility timeout of zero "so a failed message is handed out again at once and three attempts take no waiting". `docs/PROGRESS.md` is exact about what Gate B's "within 60 seconds" means: "measured on a laptop-class machine against moto".

One difference used to exist and is worth knowing about as a pattern. Until `abb55c5` the mock index in `tests/support.py` copied every attribute, while the deployed index copies thirteen named ones. A field the map started to read but the deployed index did not carry would have been present in every test and missing in production. Now the stack and the mock both take the list from `RECENT_INDEX_ATTRIBUTES`, so a mock that is more generous than the real thing cannot hide that mistake. The general lesson: where a mock is set up by hand to match a deployed resource, make both read one definition.

## 6. Dependency injection: the outside world as one object (CON-155)

### 6.1 The idea

A function that reads the clock, calls a web address and writes to a database is hard to test: the clock moves, the web address is somebody else's, the database is in a data centre. **Dependency injection** means the function does not reach out for those things. It is handed them. In production it is handed the real ones. In a test it is handed a clock that stands still, a web client that answers from saved files, and a database in memory. The function cannot tell the difference, and that is the point.

### 6.2 Why it matters here

Every invariant is a statement about behaviour across time and failure: a retry after a crash, a second poll, a blocked chat, a 429 from a feed. To test those, the test has to control time and failure. With everything injected, it can.

### 6.3 How this project does it

The container is `Deps` in `src/hazards/handlers/deps.py`:

```python
@dataclass
class Deps:
    settings: Settings
    repo: Repository
    http: HttpClient
    sqs: Any = None
    lambda_client: Any = None
    ssm: Any = None
    clock: Callable[[], datetime] = utc_now
```

Settings, the database, HTTP, three AWS clients, and the clock. Every handler module then has two layers. `src/hazards/handlers/send_telegram.py`:

```python
def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    return handle_batch(get_deps(), event.get("Records", []), context)
```

`handler` is the thin function Lambda calls. It does one thing: fetch the real `Deps` (built once per copy of the function by `get_deps` and kept) and pass them on. `handle_batch` is the plain function with all the logic, and it never touches a global.

Tests build their own `Deps`. The doubles are in `tests/support.py`:

| Double | Stands in for | What it lets a test do |
|---|---|---|
| `FakeHttp` | The internet | Serves saved feed responses by URL prefix and remembers every request. An address with no prepared answer raises an error, so no test can reach the network unnoticed |
| `FakeTelegram` | Telegram's Bot API | Records every message; a chat can be told to be blocked, rate limited, broken, or to vanish without an answer |
| `FixedClock` | The clock | Time is 2026-12-02 13:30 UTC until the test changes it |
| `RecordingLambda` | The Lambda client | Records the poller's wake-up calls to the matcher |
| moto clients | DynamoDB, SQS, Parameter Store | Section 5 |

`World` bundles them with helpers that stand in for the plumbing AWS provides. `World.run_notifier` plays the part of the queue trigger: receive a batch, call the notifier, delete what it did not report as failed. `deliver(world, event)` pushes an event through the whole pipeline in three lines.

### 6.4 What goes wrong without it

Take T-POLL-1, the proof that 1,000 subscribers in one city cost one weather request. It works because `FakeHttp` counts requests (`count(prefix)`). Or the test that came with the notifier's time guard (BUG-011), `test_a_batch_that_runs_out_of_time_returns_the_rest_untouched` in `tests/invariants/test_dlq.py`: it hands the notifier a made-up Lambda clock that reads 29, 20 and then 9 seconds remaining, and checks that two messages were sent and three were returned. Neither could be written against real services. The second cannot even be produced on demand in production.

The limit is the same as in section 5, seen from the other side: the thin `handler` functions and `get_deps` are the only code no test runs, because they build the real clients.

## 7. `make check`: the only gate, and why there is no CI (CON-156)

### 7.1 The idea

A **gate** is a set of checks a change must pass before it goes further. Most projects run theirs on a server after each push (continuous integration, CI). The alternative is to run the same checks on the developer's own machine before the push, behind one command.

### 7.2 Why it matters here

`docs/PLAN.md` decides it under "Repository & Commit Rules": "**No GitHub Actions.** All linting, type-checking, unit/invariant tests, and `cdk synth` template audits run locally from the Mac terminal via `Makefile` and `pre-commit` hooks before every `git push` to `main`." A project whose aim is a bill of zero and one owner keeps its gate where the owner is. The consequence is discipline: nothing checks the code unless a person runs the command.

### 7.3 How this project does it

The first lines of the `Makefile`: "Everything runs from this file on the owner's machine. There is no CI." The gate is one line:

```make
check: lint type secrets test  ## the only gate: run before every push
	@echo "make check: all green"
```

Four steps in order: ruff (format and lint), mypy, the secret scan (section 8), and all 189 tests, which include the audit of the template synthesized in process. make stops at the first step that fails, so "all green" is printed only if all four passed.

| Target | What it does |
|---|---|
| `make install` | `uv sync`, then installs the git hooks |
| `make fmt` | Formats and applies automatic lint fixes |
| `make check` | The gate |
| `make drill` | The gate tests only (Gate A and Gate B), verbosely |
| `make bundle` | Builds the Lambda package for ARM into `build/lambda` |
| `make synth` | Bundles, runs the real `cdk synth`, then audits the real template |
| `make diff` | The same, then shows what a deploy would change |
| `make deploy` | `check`, then `synth`, then `cdk deploy`, then `make web`. Owner only |
| `make web` | Uploads `web/` to the bucket and clears CloudFront's copies. Refuses to start without `BOT_USERNAME` |
| `make web-dev` | Serves the page locally (section 10) |
| `make put-token`, `set-webhook` | Store the bot token; point Telegram at the webhook. Owner only |
| `make status`, `redrive`, `inject-drill` | Operator commands (section 10) |
| `make destroy` | Empties the bucket and deletes the stack. Owner only |

`make deploy` depends on `check` and `synth`, so a deploy cannot happen without the gate and the audit of the real template passing first. `synth`, `diff`, `deploy` and `destroy` refuse to start unless `ALERT_EMAIL` and `BOT_USERNAME` are set (the target `guard-settings`), and `make web` refuses to start without `BOT_USERNAME` (the target `guard-bot`).

**pre-commit** is the second line. `.pre-commit-config.yaml` defines five hooks, all run from the project's own environment, "so the versions are the ones pinned in uv.lock and nothing is fetched from the network at commit time". Four run at every commit: ruff format, ruff lint, mypy and the secret scan. The fifth, the full test suite, runs before a push.

### 7.4 What goes wrong without it

Git hooks live in a clone, not in the repository. They exist only where `make install` has been run. On the build machine's clone no hook was installed at the time of writing, which means that there nothing ran at commit time and the gate depended entirely on running `make check` by hand. Section 12 shows what that allowed.

One more thing to know: `make check` does not run the real `cdk synth`, which needs Node and the two settings. It audits the template synthesized inside Python. The audit of the real output is `make synth`, and BUG-004 ([chapter 08](08-bugs-and-known-gaps.md)) is a failure that only the real output showed. The README says the same: `make check` runs "the audit of the CloudFormation template as the tests synthesize it", and "`make synth` audits the real `cdk synth` output as well." So before a deploy both have to pass, which `make deploy` arranges by depending on both.

## 8. The secret scan (CON-157)

### 8.1 The idea

The most common way a secret leaks is the dullest: someone pastes it into a file to try something, and commits the file. Once pushed, it is in the history for good. A **secret scan** searches the files for text shaped like a credential and fails if it finds any.

### 8.2 Why it matters here

The system has one secret, the bot token, and whoever has it can message every subscriber as the bot. It belongs in Parameter Store and nowhere else.

### 8.3 How this project does it

`scripts/check_no_secrets.py`:

```python
PATTERNS = {
    "Telegram bot token": re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b"),
    "AWS access key id": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
```

Three shapes: a bot token (eight to ten digits, a colon, 35 characters), an AWS access key id, and the first line of a private key file. The script asks git for every file that is tracked or that would be added (`git ls-files --cached --others --exclude-standard`), so a new file is scanned before its first commit and ignored files are left alone. Its docstring says so: "every tracked file and every new file that is not ignored, so a token is caught before `git add`, not after." Files over 2 MB and files that are not UTF-8 text are skipped. It prints the file and line of each finding and exits with a failure.

The token used in tests, `123456:TEST-TOKEN-not-a-real-one`, is built not to match: six digits, not eight. `.gitignore` adds a second layer by ignoring `.env`, `.env.*`, `*.token` and `web/config.json`.

### 8.4 What goes wrong without it

The scan knows three shapes. A secret of another shape (a password, another service's key) passes. It reads the files as they are now, not the history. It is the last check before a push, and no more than that.

## 9. Structured logs, and metrics that cost nothing (CON-158)

### 9.1 The idea

A log line can be a sentence for a person, or a record for a program. **Structured logging** writes every line as JSON with named fields, so that "show me every `alert_send_failed` for this subscriber id" is a query and not a search through prose.

A **metric** is a number over time. The usual way to record one in CloudWatch is an API call per data point. The **embedded metric format** (EMF) is a different route: write a log line with a particular `_aws` block in it, and CloudWatch reads the number out of the log on its own. No call is made.

Metrics can carry **dimensions**, labels such as `feed=usgs`. Each distinct combination of labels is counted as a separate metric.

### 9.2 Why it matters here

CloudWatch gives ten custom metrics free ([chapter 06](06-aws-and-the-zero-dollar-design.md)). The module's docstring: "Metrics carry no dimensions on purpose. Each distinct dimension combination would be its own custom metric, and only ten are free." One metric with a `feed` dimension would be four metrics; with a cell dimension, hundreds.

### 9.3 How this project does it

All of it is `src/hazards/common/logging.py`, 61 lines. Two functions. `log("subscribed", subscriber_id=..., cell=..., via="link")` writes:

```text
{"event":"subscribed","subscriber_id":"7d9eaba0778c989b","cell":"tkrt","via":"link"}
```

and `metric("AlertsSent")` writes (the timestamp is the moment of the call, in milliseconds):

```text
{"_aws":{"Timestamp":1796235767435,"CloudWatchMetrics":[{"Namespace":"HazardAlerts","Dimensions":[[]],"Metrics":[{"Name":"AlertsSent","Unit":"Count"}]}]},"AlertsSent":1.0}
```

`"Dimensions":[[]]` is the empty set of labels. The complete list of metrics is a constant, and the function refuses any other name:

```python
METRICS = (
    "EventsNormalized",
    "EventsNew",
    "AlertsMatched",
    "AlertsSent",
    "AlertsFailed",
    "FeedFailures",
    "BudgetRefusals",
    "PoisonMessages",
)
```

Eight, two under the limit. A call such as `metric("Oops")` raises "unknown metric 'Oops'; add it to METRICS first". The audit is given `len(METRICS)` and fails above ten, so a ninth, tenth and eleventh metric each have to pass through a list that a test counts.

The detail that a feed failed, and which one, is not lost. It is in the log line beside the metric (`log("feed_failed", feed=feed, ...)`), where it costs nothing. The metric says how many; the log says which.

### 9.4 What goes wrong without it

With dimensions, the first busy day would create more than ten metrics and the first charge. That EMF metrics count as custom metrics is one of the claims in `docs/COST_PROOF.md` part 2 not read first-hand. The same docstring holds the privacy rule from [chapter 05](05-the-bot-the-web-page-and-privacy.md): never log a chat id or a coordinate.

## 10. The dev server and the operator commands (CON-159)

### 10.1 The idea

Two kinds of tooling sit beside the code. A **dev server** runs the system on your own machine so that you can look at it. **Operator commands** act on the deployed system: the handful of things a person has to do from outside, written once so that they are not improvised under pressure.

### 10.2 Why it matters here

The web page can only be judged by looking at it, in both languages, on a phone-sized screen. And the first deploy has steps (store the token, register the webhook) that must be done exactly right, once.

### 10.3 How this project does it

**`make web-dev`** runs `scripts/dev_server.py` and serves the page on `http://localhost:8765`. It is not a mock-up. It starts moto, builds the same `World` the tests use, pushes saved real feed data through the real pipeline (re-dated to the last few days so the seven-day list has content), and answers `/api/...` with the real `handle_web_request`. Pages are sent with the same content security policy as in production, and with the same compression and cache lifetimes, which is why the Lighthouse scores in `docs/PROGRESS.md` were measured against it. It listens on `127.0.0.1` only. What it does not have is CloudFront: there is no signature check on the unsubscribe request.

**`scripts/ops.py`** holds the operator commands. Its docstring states the rule that keeps them safe: "Every command reads what it needs from the stack's outputs, so nothing about the deployment is typed in or kept in a local file."

| Command | What it does |
|---|---|
| `make put-token` | Asks for the bot token without showing it, checks it looks like one, stores it as a SecureString |
| `make set-webhook` | Reads the token and the webhook URL, calls Telegram's `setWebhook` with the derived secret |
| `make web` | Writes `web/config.json` with the bot's name, uploads every file with its cache lifetime (five minutes for the page and its settings, a day for the rest), clears CloudFront's copies |
| `make status` | Prints the stack's outputs, the depth of each queue, and today's Open-Meteo calls against the limit of 8,000 |
| `make redrive` | Invokes the redrive function, which moves dead-letter messages back |
| `make inject-drill LAT=.. LON=.. MAG=..` | Puts a labelled test earthquake on the live raw queue and wakes the matcher |
| `make destroy` | Empties the web bucket, then deletes the stack |

`inject-drill` is the live end-to-end test. The event has the source `drill`, so every alert it causes begins with the TEST ALERT banner ([chapter 05](05-the-bot-the-web-page-and-privacy.md)), and it goes to every real subscriber inside its radius. It wakes the matcher by invoking the poller with `{"feeds": []}`, an empty list that means "poll nothing". The poller's handler tells that apart from no list at all:

```python
    # {"feeds": []} polls nothing and only wakes the matcher (used by drills).
    feeds = event["feeds"] if "feeds" in event else list(ALL_FEEDS)
```

An earlier version treated an empty list like a missing one and polled every feed; that is BUG-010 in [chapter 08](08-bugs-and-known-gaps.md).

### 10.4 What goes wrong without it

None of the operator commands has ever been run, because there is nothing deployed to run them against. They are type-checked and linted, and no test calls them. Read `set_webhook` and `publish_web` once before using them. `make web` checks that `BOT_USERNAME` is set before it uploads anything (the `guard-bot` target, added in `abb55c5`). Without that check, running it alone would have published a page whose Telegram button stays disabled, because `web/app.js` builds the sign-up link only when it has a bot name.

## 11. Testing JavaScript from Python (CON-160)

### 11.1 The idea

A project in two languages usually ends up with two test systems, two sets of tools and two gates. If the second language is small, there is a cheaper way: let the first language's tests start the second language's interpreter, hand it a short script, and read the answer.

### 11.2 Why it matters here

The web page has about 600 lines of JavaScript and no build step. A JavaScript test framework would bring a package manager and a folder of dependencies into a project that has avoided both. But the page and the bot share a format ([chapter 05](05-the-bot-the-web-page-and-privacy.md)), and that must be tested.

### 11.3 How this project does it

`tests/unit/test_web.py`:

```python
def _node(script: str) -> str:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    result = subprocess.run(  # noqa: S603
        [node, "-e", script], capture_output=True, text=True, check=True, cwd=WEB
    )
    return result.stdout
```

The helper finds Node, runs one script in the `web/` folder, and returns what it printed. A test builds the script as a string: load `lib.js`, call a function on a list of inputs, print the results as JSON. Python parses the JSON and compares it with its own answer. Data crosses the language boundary as JSON in both directions.

This works because of how `web/lib.js` is written: pure functions only, "No DOM, no network", wrapped so that the same file becomes `window.HazardLib` in a browser and a module in Node.

Four of the eight tests in the file use Node: the sign-up payload, the refusal of bad inputs, the cell rectangles, and one value, 24.865, that looks exactly half way between two hundredths but is stored in binary a hair below it, so that Python rounds it down and JavaScript (which multiplies by 100 first and gets exactly 2486.5) rounds it up; the test pins that the bot reads back what the page chose ([chapter 05](05-the-bot-the-web-page-and-privacy.md)). The other four need no interpreter at all. They read `index.html` and `app.js` as text and check properties of the text: no inline script, no `innerHTML`, every outside host named in the security policy, both languages with the same keys, and the checksum of the copied Leaflet file.

### 11.4 What goes wrong without it

`pytest.skip` is a quiet outcome. On a machine without Node, those four tests are reported as skipped and `make check` is still green. The README lists Node 20 or later as a requirement, and `cdk` needs it too, so your machine will have it; but read the test summary once to see that nothing was skipped. And none of this runs a browser: layout, the right-to-left behaviour and the map are checked by eye.

## 12. The commit history, and a check that ran inside a pipe (CON-161)

### 12.1 The idea

A commit history is the project's memory: what changed, in what order, and, if the messages are written properly, why. The rule followed here is one subject line saying what the commit does, then a body saying why.

The second idea is a small fact about shells that cost a clean history. In a shell, `a | b` runs two commands and joins the output of the first to the input of the second. The **exit status** of the whole line, the thing that says "succeeded" or "failed", is the status of the **last** command alone. If `a` fails and `b` succeeds, the line succeeded.

### 12.2 Why it matters here

With no CI, a check is a command a person runs and whose result a person reads. If the command is wrapped so that its failure is hidden, the gate is open.

### 12.3 How this project does it

The history at this commit, oldest last:

```text
23fd2cd Close the loose ends of the widening fix
4e9201b Alert the people a widened circle newly reaches
abb55c5 Fix what the second read of the code found
047aa1a Fix what writing the teaching chapters found
1f9b81d Stop a notifier batch before it runs out of time; give the flood poll room
5a4bb11 Document the build: decisions, API notes, cost proof, runbook, progress
9632248 Add the web UI: place picker, Telegram hand-off and the 7-day hazard map
62a99ec Add the CDK stack, the Gate A template audit and the operator tooling
8b6122c Prove the invariants and replay Gate B on real data
eb8fe0f Scaffold, geo-math, feed adapters and pipeline handlers
```

Ten commits: the first eight on 2026-12-02, the last two on 2026-12-03. The bodies carry the reasons. The second, for instance, records why floods are identified by episode: "The drill showed that a flood identified by ISO week alerts twice across a week boundary" (BUG-003). The sixth explains a change by its consequence: "A batch of ten sends, each allowed eight seconds, could outlast the notifier's thirty." The last three list what was found while these chapters were being written. `047aa1a` begins "Reading the code to teach it turned up six things." `abb55c5` begins "The chapter writers read every module to teach it and reported what did not hold up", and lists, among others, a GDACS bookmark saved before its events were on the queue, an alert already queued that was still sent after `/stop`, and a 1,000 km circle at a pole that exceeded the cover limit (BUG-015, BUG-016 and BUG-018 in [chapter 08](08-bugs-and-known-gaps.md)). `4e9201b` names its bug in the first lines of the body: "A revision that stays in its tier but makes the circle larger (M 6.5 to M 7.5 is a warning both times; 39 km becomes 106 km) never matched again, so everyone between the two circles was missed." (BUG-019.)

Now the lint record. For this chapter each commit was exported to a scratch folder and ruff (0.17.6, the version in `uv.lock`) was run on it with that commit's own settings:

| Commit | `ruff check` | `ruff format --check` | Has a `Makefile` |
|---|---|---|---|
| `eb8fe0f` | 22 errors | 15 files would be reformatted | no |
| `8b6122c` | 30 errors | 19 files would be reformatted | no |
| `62a99ec` | clean | clean | yes |
| `9632248` | 2 errors | clean | yes |
| `5a4bb11` | clean | clean | yes |
| `1f9b81d` | clean | clean | yes |
| `047aa1a` | clean | clean | yes |
| `abb55c5` | clean | clean | yes |
| `4e9201b` | clean | clean (64 files) | yes |
| `23fd2cd` | clean | clean (64 files) | yes |

The first two commits predate the gate: the `Makefile` and `make check` arrive in the third, which is also the first clean one. The fourth is the instructive one. `make check` existed, and a commit with two lint errors was made anyway. Both are rule `RUF100` in `scripts/dev_server.py`: a `# noqa` comment that silences nothing. The next commit removes the two comments.

That is BUG-009 in [chapter 08](08-bugs-and-known-gaps.md): the check had been run inside a shell pipe. The mechanism, shown on the build machine with `false`, a command that does nothing and fails:

```text
$ false | tail -1; echo "status: $?"
status: 0
$ bash -c 'set -o pipefail; false | tail -1; echo "status: $?"'
status: 1
```

A line such as `make check | tail -20`, written to keep the output short, reports success whenever `tail` succeeds, which is always. Whatever the linter printed may be above the last twenty lines, and the status says green either way.

### 12.4 What goes wrong without it

The errors that got through were harmless: two stale comments. The same mistake would have let a failing invariant test through in exactly the same way, and the commit would have looked identical.

Three rules follow, and the repository already holds the pattern for each.

- Run the gate bare: `make check`, with nothing after it. If the output is too long, send it to a file and look at the file afterwards.
- If a pipe is unavoidable in a script, turn on `pipefail`, which makes a pipeline fail when any part of it fails. `scripts/bundle.sh` begins with `set -euo pipefail` for that reason.
- Do not rely on memory. Run `make install` once in your clone, so that the hooks run ruff, mypy and the secret scan at every commit and the tests at every push. A hook calls the tool directly and reads its real status.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-150 | A lock file, uv, dependency groups and the src layout | [Section 1](#1-uv-the-lock-file-and-the-layout-of-the-project-con-150) |
| CON-151 | Formatting and linting with ruff, and the rule families in use | [Section 2](#2-ruff-one-formatter-and-one-linter-con-151) |
| CON-152 | Static type checking in strict mode, and protocols | [Section 3](#3-mypy-in-strict-mode-con-152) |
| CON-153 | pytest, markers, warnings as errors, and property tests with hypothesis | [Section 4](#4-pytest-markers-and-property-tests-con-153) |
| CON-154 | A mock of AWS, fixtures, and what a mock cannot show | [Section 5](#5-moto-a-mock-of-aws-and-its-limits-con-154) |
| CON-155 | Dependency injection: `Deps`, thin handlers and test doubles | [Section 6](#6-dependency-injection-the-outside-world-as-one-object-con-155) |
| CON-156 | A local gate in place of CI, the Makefile targets and pre-commit hooks | [Section 7](#7-make-check-the-only-gate-and-why-there-is-no-ci-con-156) |
| CON-157 | A secret scan by pattern | [Section 8](#8-the-secret-scan-con-157) |
| CON-158 | Structured logs, the embedded metric format, and metrics without dimensions | [Section 9](#9-structured-logs-and-metrics-that-cost-nothing-con-158) |
| CON-159 | A dev server on the real handlers, and operator commands that read the stack's outputs | [Section 10](#10-the-dev-server-and-the-operator-commands-con-159) |
| CON-160 | Testing JavaScript from Python through Node | [Section 11](#11-testing-javascript-from-python-con-160) |
| CON-161 | Commit messages that say why, and the exit status of a shell pipe | [Section 12](#12-the-commit-history-and-a-check-that-ran-inside-a-pipe-con-161) |

## Check your understanding

1. boto3 is used by every function on Lambda, yet it is not in `dependencies`. Where is it listed, and why is that correct?
2. A colleague adds `print(chat_id)` to the notifier to debug something. Which rule family reports it, and which rule of the project (not of the linter) does the line also break?
3. Why can `FakeHttp` be passed where an `HttpClient` is expected, although it does not inherit from it?
4. The tests pass against moto. Name two things about the deployed system that this does not show, and say why a mock cannot show them.
5. A test needs the notifier to believe it has 9 seconds left. How does it arrange that, and what would make this impossible in a design without injected dependencies?
6. Someone wants a metric per feed, `FeedFailures` with a dimension `feed`. What would that do to the count of custom metrics, and where does the per-feed detail live now?
7. You run `make check | tail -5` and see "make check: all green" is absent, but your shell prompt shows success. What happened, and what are two ways to prevent it?
8. `make check` is green on a machine without Node. What was not tested?

<details>
<summary>Answers</summary>

1. In the `dev` dependency group in `pyproject.toml`. The Lambda Python runtime provides boto3, so bundling it would only make the package bigger; it is needed on a developer's machine for tests and scripts (CON-150).
2. `T20`, which flags `print`. It also breaks the privacy rule at the top of `src/hazards/common/logging.py`: never log a chat id or a coordinate (CON-151, CON-158).
3. `HttpClient` is a `Protocol` in `src/hazards/common/http.py`: anything with matching `get` and `post_json` methods satisfies it, and mypy checks that structurally (CON-152).
4. Any two of: IAM permissions, because the tests call the code with clients that are allowed everything; throttling, because no test limits capacity; real timing, because the test queues have a visibility timeout of zero and nothing waits (CON-154).
5. It passes its own object with a `get_remaining_time_in_millis` method as the `context` argument of `handle_batch`, in `test_a_batch_that_runs_out_of_time_returns_the_rest_untouched`. If the function fetched the Lambda context or the clock itself, a test could not substitute them (CON-155).
6. Each distinct value of the dimension counts as its own custom metric, so one metric would become four, and only ten are free. The feed's name is in the `feed_failed` log line written beside the metric (CON-158, `src/hazards/common/logging.py`).
7. A step of `make check` failed, so the final line was never printed, but the pipe's exit status is that of `tail`, which succeeded. Run the gate without a pipe, or use `set -o pipefail`; and install the hooks with `make install` so the tools run directly at commit and push (CON-161, BUG-009).
8. The four tests in `tests/unit/test_web.py` that start Node were skipped: the agreement of the page and the bot on the sign-up payload, the page's refusal of bad inputs, the cell rectangles, and the value near a half (24.865) that the two languages round differently (CON-160).

</details>
