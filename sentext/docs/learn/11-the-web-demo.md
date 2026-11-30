# 11. The web demo

What you will learn:

- Why an upload returns at once with a job id, and the browser asks for progress
- Why one worker and a short queue are the right size for a free demo
- How the limits on an upload are enforced when the sender can lie about its size
- What the demo keeps about a visitor's file, and for how long
- How the browser is told to distrust the report, on top of escaping it
- How the demo is packaged to run on a free host, and what is not done yet

Before this, read: [chapter 03](03-the-profiler.md) (the pipeline the demo calls, the report, and escaping, CON-087).

Checked against commit `fb7d9c4` of the code repository. The demo runs locally with `sentext serve` and was checked in a real browser. It is not deployed anywhere yet.

---

## 1. Where this sits

The command line tool from [chapter 03](03-the-profiler.md) is the product. The web demo is a way to try it without installing anything: choose a file, watch a progress bar, read the report. It adds no analysis of its own. Everything it shows comes from the same `profile` function the command line calls.

What it does add is a new kind of user: a stranger on the internet, with no account, sending a file. Most of this chapter is about what that changes.

The code is `src/sentext/web.py` (the routes), `src/sentext/jobs.py` (the background work) and three small files in `src/sentext/assets/web/` (the page, its script, its style).

## 2. A job, not a long request (CON-110)

### 2.1 The idea

A web request is expected to answer quickly. Analysing a file can take a while, and a request that stays open for a minute fails in many ways: the browser gives up, the host cuts it off, and the user sees nothing in the meantime.

The usual answer is to split it. The upload request does one thing: save the file, create a job, and return the job's id straight away. The work happens in the background. The browser then asks "how is job X doing?" every half second until the answer is "done". This is called polling.

### 2.2 Why it matters here

The pipeline already reports its progress through a callback ([chapter 03](03-the-profiler.md), CON-080). Polling is what carries that to a progress bar.

### 2.3 How this project does it

There are five routes that matter:

| Route | What it does |
|---|---|
| `POST /jobs` | Takes the file as the body of the request, returns a job (status 201) |
| `POST /jobs/sample` | The same, for the built in sample file |
| `GET /jobs/{id}` | The job's status, stage, fraction done and row count |
| `GET /jobs/{id}/report` | The HTML report, once the job is done |
| `GET /jobs/{id}/csv` | The CSV with the new columns |

The browser's side, `src/sentext/assets/web/app.js`:

```javascript
async function follow(job) {
  while (job.status === "queued" || job.status === "running") {
    bar.value = job.fraction;
    statusLine.textContent = job.status === "queued"
      ? "Waiting for another file to finish"
      : `${job.stage}, ${job.rows.toLocaleString()} rows`;
    await new Promise((resolve) => setTimeout(resolve, 500));
    const response = await fetch(`jobs/${job.id}`);
    if (!response.ok) return fail(await readError(response));
    job = await response.json();
```

And what a job tells the browser, `src/sentext/jobs.py`, method `Job.public`:

```python
    def public(self) -> dict[str, object]:
        """What the browser is told. No paths, nothing about the server."""
        return {
            "id": self.id,
            "status": self.status,
            "stage": self.stage,
            "fraction": round(self.fraction, 3),
            "rows": self.rows,
            "error": self.error,
        }
```

A `Job` also holds paths on the server's disk. `public` leaves them out: the browser gets what it needs to draw a progress bar and nothing about the machine.

Asking for the report of a job that is not finished gives status 409 ("not yet"), and for one that does not exist, 404.

### 2.4 What goes wrong without it

`tests/test_web.py`, test `test_sample_job_runs_to_a_report_and_a_csv`, walks the whole path: create, poll until done, fetch both results.

When a job fails, the browser must be told something useful and nothing dangerous. `src/sentext/jobs.py`, method `JobStore._run`:

```python
        except (SourceError, ValueError) as error:
            # These are about the file (no rows, no such column) and are
            # written for the person who uploaded it.
            job.status, job.error = "failed", str(error)
        except Exception:
            # Anything else is a bug. The details go to the server log, not
            # to the browser.
            log.exception("job %s failed", job.id)
            job.status, job.error = "failed", "The file could not be analysed."
```

It is the same split as on the command line ([chapter 03](03-the-profiler.md), CON-088). A wrong column name is the user's to fix and they get the real message. Anything else is a bug: its details go to the server's log, and the browser gets one neutral sentence, because an error message can leak paths and internals. `test_a_bad_column_name_fails_the_job_with_a_plain_message` checks the first half.

## 3. One worker and a short queue (CON-111)

### 3.1 The idea

A server that starts every piece of work the moment it arrives can be brought down by ten people arriving at once: ten analyses share the processor and the memory, and all of them crawl or the process is killed. A queue with one worker does them one at a time, so each runs at full speed and memory use is that of one job.

A queue needs a limit too. Without one, a hundred uploads sit on disk waiting. With one, the hundredth visitor is told "busy, try again in a minute", which is an honest answer that costs nothing.

### 3.2 Why it matters here

The demo is meant for a free host with a small machine. One job at a time is what such a machine can do.

### 3.3 How this project does it

`JobStore` in `src/sentext/jobs.py` owns a `ThreadPoolExecutor` with `max_workers=1`. `submit` counts the jobs that are queued or running, and if there are already 8 (`Settings.max_waiting`) it deletes the upload and raises `QueueFull`, which the route turns into status 429.

There is also exactly one server process. `src/sentext/cli.py`, function `_serve`:

```python
    # One worker process: jobs are kept in memory, so two processes would
    # not see each other's.
    uvicorn.run(create_app(), host=args.host, port=args.port, workers=1)
```

Jobs live in a dictionary in memory. With two processes, the upload could land in one and the next poll in the other, which would answer "no such job".

### 3.4 What goes wrong without it

`test_queue_is_bounded` starts an app that allows nothing to wait and checks that a new job gets 429.

Keeping jobs in memory also means a restart loses them all. For a demo whose results live fifteen minutes anyway, that is acceptable. For a real service it would not be.

## 4. Limits a sender cannot talk their way past (CON-112)

### 4.1 The idea

Anything a client sends about its own request is a claim, not a fact. A request says how long its body is in a header (`Content-Length`), but that header can be missing or false. A file has a name, but the name is chosen by the sender and could be `../../etc/passwd`.

So limits are enforced on what actually arrives, not on what was announced, and anything from the sender that will touch the disk is rebuilt from scratch.

### 4.2 Why it matters here

An upload form on the open internet with no size limit is a way to fill someone's disk.

### 4.3 How this project does it

The size limit is 5 MB (`Settings.max_upload_bytes`). The declared length is checked first, as a cheap early refusal. Then, `src/sentext/web.py`, route `create_job`:

```python
                # The declared length can be missing or wrong, so the bytes
                # are counted as they arrive and the upload is cut off the
                # moment it goes over.
                async for chunk in request.stream():
                    received += len(chunk)
                    if received > settings.max_upload_bytes:
                        raise HTTPException(413, "The file is too large for this demo.")
                    handle.write(chunk)
```

The body is read in pieces and counted. The moment the count passes the limit the request is refused with status 413, and the surrounding `except` deletes the partly written file.

The row limit is 5,000 (`Settings.max_rows`), passed to the pipeline as `Config.max_rows`, which stops reading there.

The file name goes through `_safe_name`: only the last part of the path is kept, every character outside letters, digits, dot, underscore and hyphen becomes an underscore, leading dots are removed, the length is capped at 80, and an extension the readers know is ensured. The file is then created inside a fresh temporary folder that belongs to this job alone.

This is also why the upload is the raw body of the request and not a form upload: there is no multipart format to parse, and one less package to depend on.

### 4.4 What goes wrong without it

`test_upload_limits` sends a body over the limit, an empty body, and a streamed body with no declared length at all. That last case is caught only by counting. `test_safe_name` runs seven hostile or awkward names through the function, including `../../etc/passwd`, which becomes `passwd.csv`.

## 5. Keeping nothing (CON-113)

### 5.1 The idea

The safest way to handle other people's data is not to have it. Whatever must be held is held for the shortest time that lets the feature work, and then deleted by the program, not by a promise.

### 5.2 Why it matters here

People will try the demo with real customer feedback. There are no accounts, so there is no way to say whose file is whose except the job id.

### 5.3 How this project does it

Three things happen, in order.

The upload itself is deleted as soon as the job finishes, in the `finally` block of `_run`. Only the report and the output CSV are still needed.

The job id is the only key to those results. `src/sentext/jobs.py`, method `JobStore.submit`:

```python
            # Long and random, so one visitor cannot guess another's job.
            job = Job(secrets.token_urlsafe(16), folder, input_path, config)
            self._jobs[job.id] = job
```

`token_urlsafe(16)` is 16 random bytes from the operating system's secure source. Ids that counted 1, 2, 3 would let anyone read the report before theirs.

Then the results expire. `src/sentext/jobs.py`, method `JobStore.sweep`:

```python
    def sweep(self) -> None:
        """Delete finished jobs, and their files, once they are old enough."""
        now = time.monotonic()
        with self._lock:
            expired = [
                job
                for job in self._jobs.values()
                if job.finished_at is not None and now - job.finished_at > self.keep_seconds
            ]
            for job in expired:
                del self._jobs[job.id]
        for job in expired:
            shutil.rmtree(job.folder, ignore_errors=True)
```

`keep_seconds` is 900, so fifteen minutes after a job finishes, its record and its whole folder are gone. `sweep` runs whenever a job is submitted or looked up, so no timer or background task is needed. On shutdown, `close` removes whatever is left.

There is no database and no log of uploads.

### 5.4 What goes wrong without it

`test_uploaded_file_is_analysed_and_then_deleted` checks the input file no longer exists after the job. `test_unknown_jobs_and_expiry` sets the keeping time to zero and checks that the job answers 404 and its folder is gone from the disk.

One limit of this design: `sweep` only runs when someone makes a request. On a server nobody visits, the last job's files stay until the next visitor or the shutdown.

## 6. Telling the browser to distrust the report (CON-114)

### 6.1 The idea

The report is a web page built from text a stranger uploaded. [Chapter 03](03-the-profiler.md) (CON-087) covered the first defence: escape every value so it cannot become markup. A second, independent defence is to tell the browser what a page is allowed to do at all, so that if the first one ever fails, the damage is contained. Two defences that fail in different ways are called defence in depth.

The tool for this is a response header, `Content-Security-Policy`. It is a list of rules the browser enforces: where scripts may come from, where styles may come from, and so on.

### 6.2 Why it matters here

On your own laptop a bad report can only attack you. On a shared demo site, a report that ran a script could act on the site as the visitor.

### 6.3 How this project does it

`src/sentext/web.py`:

```python
# The report is made from uploaded text. It is escaped, and on top of that the
# browser is told to treat it as a sandbox: no scripts, no forms, no access
# to anything else on this site, whatever it contains.
REPORT_POLICY = "sandbox; default-src 'none'; style-src 'unsafe-inline'"
```

`sandbox` makes the browser treat the report as if it came from a different, unique site: no scripts, no forms, no access to anything else here. `default-src 'none'` forbids loading anything from anywhere, and the one exception allows the report's own inline styles, which it needs to look like anything.

The demo's own page gets a different policy, `PAGE_POLICY` in the same file: it may load its script and style from this site and nothing from anywhere else. That is why `index.html` contains no inline script and FastAPI's automatic documentation pages are switched off: those load scripts from another site.

The report is shown inside the page in a frame that carries the `sandbox` attribute as well.

### 6.4 What goes wrong without it

`test_html_in_an_upload_cannot_become_markup` uploads a file whose text and whose file name both contain a script tag, and checks the report contains no such tag. That tests the escaping. `test_page_and_its_files_are_served_with_a_strict_policy` checks the page's policy is sent and that the page has nothing inline for it to block, and `test_sample_job_runs_to_a_report_and_a_csv` checks the report's policy starts with `sandbox`. No test can prove a browser honours them; that was checked by hand in Chromium.

## 7. A container, and a free host (CON-115)

### 7.1 The idea

A container image is a packed copy of everything a program needs to run: a small operating system, Python, the packages and the code. A host that runs containers needs to know nothing else about the project. The file that describes how to build the image is the Dockerfile.

### 7.2 Why it matters here

The demo has to be hosted for free. Hosts with a free tier for small web services generally take a Dockerfile.

### 7.3 How this project does it

`Dockerfile`:

```text
# Exactly what the lock file says, with hashes checked. No training
# packages: the image needs numpy, jinja2 and the web server, not PyTorch.
RUN uv sync --locked --no-dev --extra web --no-editable

# Run as an ordinary user, so a bug in the app is not a bug with root.
RUN useradd --create-home app
USER app
```

Three decisions are in those lines:

- **`--locked`** installs exactly the versions in `uv.lock`, with their hashes checked ([chapter 12](12-tech-stack-and-working-rules.md), CON-050). The image cannot quietly pick up a newer package.
- **`--no-dev --extra web`** installs numpy, jinja2 and the web server. No PyTorch, no training packages.
- **`USER app`** runs the server as an ordinary user. If someone finds a bug that lets them run commands, they are not root.

The last line of the file starts `sentext serve` on the port named by the `PORT` variable, which is how hosts such as Render tell a container where to listen.

### 7.4 What goes wrong without it

Nothing in CI builds the image, so a mistake in the Dockerfile would not be caught by a push. The same install steps were run by hand on the build machine, outside Docker, and the server started and served the sample. An actual `docker build` has not been run.

## What is not done

- **Not deployed.** The plan is a free Render web service (`PLAN.md`, section 8). It needs an account, which is on the owner's checklist.
- **No rate limit per visitor.** The queue limit protects the server, but one visitor can keep the queue full.
- **The image has no encoder.** The Dockerfile installs the `web` extra only, so even once a trained encoder is in the package, the hosted demo will use the baseline. That is GAP-028 in [chapter 13](13-bugs-and-known-gaps.md).

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` (section 8) says the hosted demo "limits the encoder to about 500 rows". There is no such limit. The code has one row limit, 5,000, whichever models are in use, and the image does not install the encoder at all.

> **Docs and code differ.** `PLAN.md` (section 8) says files are "deleted after the report". The upload is deleted when the job finishes. The report and the output CSV are kept for fifteen minutes so they can be read and downloaded, then deleted.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-110 | Background jobs and polling | [Section 2](#2-a-job-not-a-long-request-con-110) |
| CON-111 | One worker, a bounded queue, one process | [Section 3](#3-one-worker-and-a-short-queue-con-111) |
| CON-112 | Enforcing limits on what arrives, not what is claimed | [Section 4](#4-limits-a-sender-cannot-talk-their-way-past-con-112) |
| CON-113 | Keeping nothing: unguessable ids and expiry | [Section 5](#5-keeping-nothing-con-113) |
| CON-114 | Content security policy and the sandbox | [Section 6](#6-telling-the-browser-to-distrust-the-report-con-114) |
| CON-115 | The container image and hosting | [Section 7](#7-a-container-and-a-free-host-con-115) |

## Check your understanding

1. Why does `POST /jobs` return before the file has been analysed?
2. The server runs one job at a time and refuses the ninth waiting file. What would go wrong with no limit on either?
3. A request declares a length of 1,000 bytes and then sends 50 MB. What stops it?
4. Why are job ids random and long, when there are no accounts?
5. The report is already escaped. What does the `sandbox` policy add?
6. Why must `sentext serve` run as a single process?

<details>
<summary>Answers</summary>

1. Analysis can take longer than a request should stay open. Returning a job id at once lets the browser poll `GET /jobs/{id}` and show progress (CON-110, `follow` in `app.js`).
2. Many analyses at once would share one small machine's processor and memory, and all would crawl or the process would be killed. Without a queue limit, uploads would pile up on disk (CON-111, `JobStore.submit`).
3. The body is counted as it arrives in `create_job` in `src/sentext/web.py`. The request is refused with 413 as soon as the count passes 5 MB, and the partial file is deleted (CON-112).
4. The id is the only thing protecting a visitor's results. A guessable id would let anyone read someone else's report (CON-113, `secrets.token_urlsafe(16)`).
5. A second defence that does not depend on the first. If an escaping bug ever let markup through, the browser would still refuse to run scripts or let the report touch the rest of the site (CON-114, `REPORT_POLICY`).
6. Jobs are held in one process's memory. A second process would not know about jobs created in the first (CON-111, `_serve` in `src/sentext/cli.py`).

</details>
