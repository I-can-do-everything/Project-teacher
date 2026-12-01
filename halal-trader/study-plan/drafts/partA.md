# Part A. The base: tools, Python, testing and the mathematics I cannot skip

Links checked 2026-12-01.

This part is the ground everything else stands on. Before I touch a price series, a Shariah ratio or a model, I need to be able to run the repository, read its code without guessing, change it without breaking it, prove the change with a test, and follow the mathematics that Parts B to F will lean on. The build plan assumes all of this in its first task: P0-04 scaffolds the repository with `uv`, `ruff`, `mypy`, `pytest`, `hypothesis` and `pre-commit`, and working rule 2 says a task is done only when its checks pass under `make check`. If I cannot read a failing `mypy` line or a red `pytest` report, I cannot defend a single later decision.

The order below is a dependency order. Each step names what comes before it. I do not skip ahead to the mathematics because it looks more interesting; the Python and the tests are what let me check the mathematics against the code.

Two things apply to every step:

- I work in a scratch copy of the trading repository, never in the live checkout. `git clone` of my own repository into a second folder is enough. The exercises read the repository and write throwaway tests; they do not change `src/ht` unless a step says so, and nothing from the scratch copy is ever pushed.
- Everything I learn in Part A is already taught in part by the teaching chapters at `docs/learn/`. Where a chapter covers a topic, I read it first and the step adds only what it lacks.

---

### A1. How I study this plan

**What I will learn.** How to turn a long reading list into a habit that sticks: short daily sessions, spaced review, building while reading instead of after, and a written log of every decision I make and why. I will also learn to tell "I recognise this" from "I can do this without notes", which is the only test that matters.

**Why the system needs it.** The build plan is roughly nine months of work before real money, with four gates the owner signs (Gates A to D). At each gate I review code I did not write that day. The plan's working rule 5 records every open design choice as an ADR in `docs/adr/`, and `docs/PROGRESS.md` keeps a row per task with what is unverified. Those are decision logs. I keep the same kind of log for my own learning, so a month later I can say why I chose a method and what I did not understand at the time.

**Resources (free).**
- [Course] The Missing Semester of Your CS Education, course overview, MIT, 1 hour to read the structure: https://missing.csail.mit.edu/
- [Course] Weeks page of CS50's Introduction to Programming with Python, Harvard, 30 minutes to read how the problem sets are organised: https://cs50.harvard.edu/python/weeks/
- [Docs] The teaching folder's reading order, `docs/learn/README.md` in the Project-teacher repository, 30 minutes
- [Docs] The ADR template, `docs/adr/0000-template.md` in the trading repository, 20 minutes

**Do this.**
1. Make a study notebook (a plain Markdown file in my own notes, not in either repository). Give it three sections: "Decisions", "Open questions", "Review queue".
2. Copy the shape of `docs/adr/0000-template.md` into the Decisions section: Context, Decision, Alternatives considered, Consequences. Every time this plan offers a choice (which editor, which course, which order), I write one entry. Five lines is enough.
3. Set a schedule I can keep: about 10 to 15 hours a week, in blocks of 45 to 90 minutes, at least four days a week. Write the schedule at the top of the notebook. Missing a block is fine; two missed weeks means I re-read this step.
4. Decide my review rule and write it down. Mine: every Friday I close the notebook and answer the "I am done when" criteria of the steps I finished that week, out loud, without notes. Anything I cannot answer goes into the Review queue and is retried a week later and then a month later.
5. Read `docs/learn/README.md` and note, for each of the six chapters, which Part A step points at it. I will read each chapter at the step that needs it, not all at once.

**I am done when.**
- The notebook exists with its three sections, a schedule and a review rule.
- I can say, without looking, what an ADR records and why the build plan wants one for every open decision.

---

### A2. The machine, the terminal, an editor and a debugger

**What I will learn.** How to move around a Unix machine from the shell: paths, pipes, redirection, environment variables, `grep`, `find`, `sed` and `awk` well enough to answer questions about a codebase in one line. How to write a small shell script. How to drive an editor without the mouse, and how to stop a Python program at a line and look at its variables instead of adding print statements. The Mac is the system's host in Phase 1 (decision D-06 in `docs/decisions-taken-for-the-owner.md`), so the terminal is also the operating console.

**Why the system needs it.** Every command the repository offers is a shell command: `make install`, `make check`, `uv run ht doctor`. Secrets arrive through environment variables only (the build plan's Configuration and secrets section, and `src/ht/core/config.py`, whose docstring says secrets "are never part of the resolved config"). The runbook (`docs/runbook.md`) will be a list of shell commands for start, stop, kill switch and restore. The `T20` rule in `pyproject.toml` forbids `print` in `src/ht`, so a debugger is the tool I have.

**Resources (free).**
- [Course] Course Overview + The Shell, Missing Semester, MIT, 2 hours with exercises: https://missing.csail.mit.edu/2020/course-shell/
- [Course] Shell Tools and Scripting, Missing Semester, MIT, 3 hours: https://missing.csail.mit.edu/2020/shell-tools/
- [Course] Command-line Environment, Missing Semester, MIT, 2 hours (job control, dotfiles, SSH): https://missing.csail.mit.edu/2020/command-line/
- [Course] Data Wrangling, Missing Semester, MIT, 2 hours (grep, sed, awk on real logs): https://missing.csail.mit.edu/2020/data-wrangling/
- [Course] Editors (Vim), Missing Semester, MIT, 2 hours, even if I settle on another editor: https://missing.csail.mit.edu/2020/editors/
- [Course] Debugging and Profiling, Missing Semester, MIT, 2 hours: https://missing.csail.mit.edu/2020/debugging-profiling/
- [Docs] pdb, The Python Debugger, Python documentation, 1 hour: https://docs.python.org/3/library/pdb.html

**Do this.**
1. In the trading repository, answer these with one shell line each and paste the lines into my notebook: how many Python files are under `src/ht`; how many of them contain only a docstring (hint: `wc -l`, then sort); every file that mentions `known_at`; every test function name in `tests/invariants/`.
2. Count the expected-fail placeholders in `tests/invariants/test_placeholders.py` with `grep -c '@not_yet'`. Then confirm the number with `uv run pytest tests/invariants/test_placeholders.py -rx` after A7 gives me a working environment.
3. Write a ten-line shell script that prints the names of the environment variables listed in `.env.example` and, for each, whether it is set in my shell, without ever printing a value. This is the rule `src/ht/core/guard.py` follows: names, never values.
4. Pick an editor and write an ADR entry for the choice. Learn to: open a file by name, jump to a line, search the project, rename a symbol, run the tests from inside the editor.
5. Put a `breakpoint()` call at the start of `deep_merge` in a scratch copy of `src/ht/core/config.py`, run `uv run python -c "from ht.core.config import load_settings; load_settings()"`, and step through the first three merges with `n`, `s` and `p`. Remove the breakpoint. Note in the notebook which file overrode which key.
6. Profile the test suite once: `uv run python -m cProfile -o prof.out -m pytest -q` and look at the top ten entries with `pstats`. Write down which single test file takes the most time and why (the property test writes real Parquet files).

**I am done when.**
- I can answer a "where in the code is X" question in under a minute from the shell.
- I can stop `load_settings` in the debugger and name the four configuration layers from what I see, in the order `src/ht/core/config.py` documents.

---

### A3. Git properly, and this repository's rules

**What I will learn.** What a commit, a tree and a ref are, so that `git log`, `git diff`, `git show` and `git blame` are tools and not rituals. How to stage part of a change, write a commit message a stranger can use, and undo safely. How to read someone else's history to understand why code looks the way it does. And the repository's own rules, which are stricter than most: main branch only, plain English subjects, one logical change per commit, no secrets, no tool attribution, no rewriting pushed history.

**Why the system needs it.** The build plan's Repository and commit rules section says all work lands on `main`, with "a history a person would be glad to read", one logical change per commit, an imperative subject under about 70 characters, and never a bare task tag such as `P1-03: security master`. Working rule 7 adds "run make check before every push". There are no pull requests and no hosted CI, so the commit message is the only place a reason survives (`docs/learn/04-tech-stack-and-working-rules.md`, section 17). The live guard in `src/ht/core/guard.py` compares the running commit to the one named in `LIVE_APPROVED`, so a commit hash is also a safety control.

**Resources (free).**
- [Course] Version Control (Git), Missing Semester, MIT, 2 hours, the data model first: https://missing.csail.mit.edu/2020/version-control/
- [Book] Pro Git, chapter 1, About Version Control, Scott Chacon and Ben Straub, 1 hour: https://git-scm.com/book/en/v2/Getting-Started-About-Version-Control
- [Book] Pro Git, chapter 2, Recording Changes to the Repository, 2 hours: https://git-scm.com/book/en/v2/Git-Basics-Recording-Changes-to-the-Repository
- [Book] Pro Git, chapter 2, Undoing Things, and Working with Remotes, 2 hours: https://git-scm.com/book/en/v2/Git-Basics-Undoing-Things and https://git-scm.com/book/en/v2/Git-Basics-Working-with-Remotes
- [Book] Pro Git, chapter 3, Branches in a Nutshell, 2 hours, so I understand what the repository chooses not to use: https://git-scm.com/book/en/v2/Git-Branching-Branches-in-a-Nutshell
- [Tool] Learn Git Branching, the interactive game, levels in the "Main" tab, 3 hours: https://learngitbranching.js.org/
- [Book] Pro Git, chapter 5, Contributing to a Project, the Commit Guidelines section, 1 hour: https://git-scm.com/book/en/v2/Distributed-Git-Contributing-to-a-Project
- [Docs] git-commit documentation, 30 minutes, for `-p`, `--amend` (and why I will not use `--amend` after a push): https://git-scm.com/docs/git-commit

**Do this.**
1. Run `git log --oneline --reverse` in the trading repository and read every subject. Mark in my notebook the ones that read like a sentence a teammate would write and any that do not. Compare with the example commit message in the build plan's Repository and commit rules section.
2. Run `git show c4b787e --stat` and `git show c4b787e` and write, in three sentences, what that commit changed and why. The story is in `docs/learn/05-bugs-and-known-gaps.md` (BUG-004); check my sentences against it.
3. Run `git log -L :deep_merge:src/ht/core/config.py` to see the history of one function. Then `git blame src/ht/store/asof.py` and find the commit that added `hash(r) DESC` to the ordering.
4. In a scratch repository of my own, practise the repository's commit shape ten times: make two unrelated edits, stage only one with `git add -p`, commit with an imperative subject under 70 characters and a two-line body, then commit the other. Check each with `git log --format='%s%n%b'`.
5. Write down the rules in `.gitignore` and `.pre-commit-config.yaml` that stop a `.env` or `*.key` file being committed. Explain to myself why there are two layers plus `ht doctor` (`docs/learn/04-tech-stack-and-working-rules.md`, section 18 calls it three locks on one door).
6. Read `docs/adr/0001-repository-identity-and-tooling.md` and the GAP-007 entry in `docs/learn/05-bugs-and-known-gaps.md`. Note that commits are unsigned today and that signing them is a decision for me, taken up again in A19.

**I am done when.**
- Given a diff, I can write a commit subject and body that pass the repository's rules on the first try.
- I can explain what `git log`, `git show`, `git blame` and `git log -L` each answer, and I can say why a rewritten pushed history would break the server's clone.

---

### A4. Python from zero to fluent

**What I will learn.** The language itself: values, names, functions, conditionals, loops, exceptions, lists, dictionaries, sets, tuples, files, classes, modules, iterators, generators, comprehensions, and how to read a traceback. By the end I write Python that does what I mean and I can read the standard library's documentation for anything I do not know.

**Why the system needs it.** The whole system is one Python package, `src/ht`, with 19 sub-packages (`README.md`). Phase 0 alone is about 2,500 lines of Python across `src/ht/core`, `src/ht/store` and `tests/unit`. The teaching chapters assume I can read a function and say what it returns. Every later step in this plan is a Python exercise.

**Resources (free).**
- [Course] CS50's Introduction to Programming with Python, Harvard, David Malan, weeks 0 to 9 with every problem set, about 50 hours: https://cs50.harvard.edu/python/
- [Book] Think Python, third edition, Allen Downey, Green Tea Press, read alongside the course, chapters 1 to 17, about 25 hours: https://greenteapress.com/wp/think-python-3rd-edition/
- [Docs] The Python Tutorial, Python documentation, sections 1 to 9 after the course, 6 hours: https://docs.python.org/3/tutorial/index.html
- [Docs] Errors and Exceptions, The Python Tutorial, 1 hour, because the repository's error types matter: https://docs.python.org/3/tutorial/errors.html
- [Docs] Classes, The Python Tutorial, 2 hours: https://docs.python.org/3/tutorial/classes.html
- [Docs] Modules, The Python Tutorial, 1 hour, for packages and `__init__.py`: https://docs.python.org/3/tutorial/modules.html

**Do this.**
1. Do every CS50P problem set in order. Do not look at solutions until my own version passes `check50`. Week 5 (Unit Tests) is where A9 begins; do it with care.
2. After week 4, read `src/ht/core/types.py` and `src/ht/core/clock.py` top to bottom. Write in the notebook, in plain words, what `StrEnum`, `Protocol`, a class with `__init__`, and a method that returns `self._at` each mean. Anything unclear goes in the Review queue.
3. After week 6, rewrite `redact` from `src/ht/core/logging.py` from memory, then compare. Then explain why `secret_values` sorts the secrets longest first.
4. After week 8, read `src/ht/core/ids.py`. Reproduce `run_id("doctor", date(2026, 1, 2), "abc")` by hand in a Python shell using `hashlib.sha256`, without importing `ht`. Match the first ten hex digits.
5. Read the exception hierarchy in `src/ht/core/config.py` (`ConfigError`, `ConfigNotSet`) and in `src/ht/core/sshsig.py` (`SignatureError`). Explain why `ConfigNotSet` is a subclass of `ConfigError`, and why `load_settings` re-raises pydantic's `ValueError` as `ConfigError`.
6. Write, as a plain script, a tiny version of `deep_merge` that merges two nested dictionaries. Test it by hand on the example in `docs/learn/03-configuration-clock-and-the-live-guard.md`, section 2. Then compare with the real function.

**I am done when.**
- Every CS50P problem set passes.
- I can read any file in `src/ht/core` and say, for each function, what it takes, what it returns and what it raises, without running it.

---

### A5. The standard library the repository leans on, part 1: paths, time, data shapes and types

**What I will learn.** `pathlib` for files and folders; `datetime` and `zoneinfo` for aware timestamps and the New York trading day; `dataclasses` and `enum` for small value types; `typing` for the annotations `mypy` checks; `json` and `hashlib` for canonical hashing; `struct`, `base64` and `uuid` for the binary formats in `sshsig.py` and `ids.py`; `decimal` for why money is not a float.

**Why the system needs it.** The build plan's clock discipline says "Store everything in UTC; convert to New York time only for market-hours logic". `src/ht/core/clock.py` refuses a naive datetime in `ensure_utc`, and `src/ht/core/calendar.py` turns UTC into New York session times. The config hash in `Settings.config_hash` is SHA-256 of canonical JSON with sorted keys. Order ids, run ids and security ids (`src/ht/core/ids.py`) are deterministic strings, so a retry can never double an order (module C5, and the idempotency test T-IDEM-1). The live guard verifies an OpenSSH signature parsed with `struct` (`src/ht/core/sshsig.py`).

**Resources (free).**
- [Docs] pathlib, Python documentation, 1 hour: https://docs.python.org/3/library/pathlib.html
- [Docs] datetime, Python documentation, 3 hours, read "Aware and Naive Objects" twice: https://docs.python.org/3/library/datetime.html
- [Docs] zoneinfo, Python documentation, 1 hour: https://docs.python.org/3/library/zoneinfo.html
- [Docs] dataclasses, and enum, Python documentation, 2 hours together: https://docs.python.org/3/library/dataclasses.html and https://docs.python.org/3/library/enum.html
- [Docs] typing, Python documentation, 2 hours, the sections on `Protocol`, `Annotated`, `TypeVar` and generics: https://docs.python.org/3/library/typing.html
- [Docs] json, hashlib, struct and uuid, Python documentation, 2 hours together: https://docs.python.org/3/library/json.html , https://docs.python.org/3/library/hashlib.html , https://docs.python.org/3/library/struct.html , https://docs.python.org/3/library/uuid.html
- [Docs] decimal, Python documentation, 1 hour, for the reason prices and quantities will not be plain floats everywhere: https://docs.python.org/3/library/decimal.html

**Do this.**
1. In a Python shell, build `datetime(2024, 3, 8, 9, 30)` naive, then the same with `ZoneInfo("America/New_York")`, then convert to UTC. Repeat for a date inside daylight saving and one outside. Write down the two UTC offsets. Then pass the naive one to `ensure_utc` from `src/ht/core/clock.py` and read the error.
2. Read `tests/unit/test_calendar.py`. For `test_half_day_closes_at_one` and `test_next_open_after_handles_evening_and_early_morning`, work out the expected UTC times on paper before running the test. Chapter `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 13 and 14, explains `next_open_after`.
3. Reproduce `Settings.config_hash()` by hand: call `settings.resolved()`, dump it with `json.dumps(..., sort_keys=True, separators=(",", ":"))`, hash with `hashlib.sha256`, and compare with `settings.config_hash()`. Then change one value and watch the hash change. This is the hash `LIVE_APPROVED` must name (`src/ht/core/guard.py`).
4. Read `PublicKey.from_blob` and `_Reader` in `src/ht/core/sshsig.py`. Using only `struct.unpack(">I", ...)` and slicing, parse the public key line in a `.pub` file I generate with `ssh-keygen -t ed25519` into its two length-prefixed strings. Confirm the second is 32 bytes.
5. Rebuild `security_id(cik=320193, name="x", listed_from=date(1980, 12, 12))` by hand with `uuid.uuid5` and the namespace constant from `src/ht/core/ids.py`. Explain in the notebook why a ticker is not the key (`docs/learn/02-point-in-time-data.md`, section 9).
6. Write a `@dataclass(frozen=True)` of my own for an order intent (security id, side, notional) and show that assigning to a field raises. Compare with `GuardInputs` in `src/ht/core/guard.py` and `_Model` in `src/ht/core/config.py`, which gets the same effect from pydantic's `frozen=True`.

**I am done when.**
- I can state the UTC offset of New York in January and in July and explain why `known_at < t` with a naive `t` is a `TypeError` and not a silent wrong answer.
- My hand-computed config hash and `run_id` match the repository's values.

---

### A6. The standard library, part 2: logging, command lines, subprocesses, mocks and concurrency basics

**What I will learn.** How `logging` loggers, handlers and formatters fit together and how to add structured fields; how `argparse` builds a command with sub-commands; how `subprocess.run` calls another program and captures its output; how `unittest.mock` replaces a network call in a test; what a thread, a process and an event loop are, and why the repository's first version has none of them in its own code.

**Why the system needs it.** `src/ht/core/logging.py` writes one JSON object per line and redacts every secret value, because the build plan says "Secrets are never written to logs, prompts, MLflow, backups or the LLM call log". `src/ht/cli.py` is an `argparse` program with the sub-commands the `README.md` lists, and unbuilt commands exit with status 2 so a scheduler can never mistake a stub for a run. `tests/invariants/test_arch.py` runs `import-linter` through `subprocess.run`. `src/ht/ops/alerts.py` and `src/ht/ops/deadman.py` call `urllib.request.urlopen`, which tests must replace with a fake. Later, the news stream and the 15-minute risk monitor (modules E2 and E5) will need concurrency, so I learn the vocabulary now.

**Resources (free).**
- [Docs] Logging HOWTO, Python documentation, 2 hours: https://docs.python.org/3/howto/logging.html
- [Docs] Logging Cookbook, Python documentation, the sections on adding contextual information and on JSON, 1 hour: https://docs.python.org/3/howto/logging-cookbook.html
- [Docs] Argparse Tutorial, Python documentation, 1 hour, then the sub-commands section of the module reference: https://docs.python.org/3/howto/argparse.html and https://docs.python.org/3/library/argparse.html
- [Docs] subprocess, Python documentation, the `run` function and the security considerations, 1 hour: https://docs.python.org/3/library/subprocess.html
- [Docs] unittest.mock, Python documentation, `patch` and `MagicMock`, 2 hours: https://docs.python.org/3/library/unittest.mock.html
- [Docs] Concurrent Execution, then threading, concurrent.futures and asyncio overviews, Python documentation, 3 hours, and the glossary entry for the global interpreter lock: https://docs.python.org/3/library/concurrency.html , https://docs.python.org/3/library/concurrent.futures.html , https://docs.python.org/3/library/asyncio.html , https://docs.python.org/3/glossary.html

**Do this.**
1. Read `src/ht/core/logging.py` and `tests/unit/test_logging.py`. Then run a two-line script that calls `configure_logging()` with `ALPACA_PAPER_SECRET=abcdefgh` set in the environment, logs the string `"key=abcdefgh"`, and shows the output on stderr reads `[redacted]`. Then set the secret to `abc` and explain why it is not redacted (`_MIN_SECRET_LENGTH`).
2. Read `build_parser` in `src/ht/cli.py`. Run `uv run ht --help`, `uv run ht doctor --help`, and `uv run ht replay 2026-01-02; echo $?`. Write down the exit status and why 2 was chosen (`docs/learn/04-tech-stack-and-working-rules.md`, section 20).
3. Write my own `argparse` program with two sub-commands in a scratch file, each returning an int, with a `main(argv)` that returns the result the way `src/ht/cli.py` does. Call it from a test with a list of arguments instead of the real command line.
4. Read `test_import_linter_contracts_hold` in `tests/invariants/test_arch.py`. Explain why it passes `sys.executable` rather than the string `python`, and why `check=False` with an explicit assertion on `returncode` is clearer than `check=True`.
5. Read `tests/unit/test_alerts.py` and find how the HTTP call is replaced: a `FakePost` callable is injected in place of `_default_post`, with no mock library at all. Then write one test the file does not have, using `unittest.mock.patch` on `urllib.request.urlopen` so that `_default_post` itself runs, raises `urllib.error.URLError`, and is seen to turn it into `AlertError` with the bot token replaced by `[bot-token]`. Write one sentence on when injection beats patching and when patching is the only way.
6. In the notebook, define thread, process, event loop and the global interpreter lock in one sentence each, and state which one Python's `asyncio` uses. Then find the one place in the build plan where a stream runs continuously (INV-8: "News and prices stream in continuously") and note that this is where concurrency will enter in Phase 4.

**I am done when.**
- I can add a structured field to a log line with `log_fields` and show it redacted when it holds a secret.
- I can write a test that replaces a network call with a mock and asserts on the request that was made.

---

### A7. Modern Python engineering as the repository uses it: uv, the lockfile, pyproject, the src layout, Makefiles and pre-commit

**What I will learn.** What a virtual environment is and why `uv` manages it; what `pyproject.toml` declares and what `uv.lock` pins; why the package lives under `src/` and how `ht = "ht.cli:main"` becomes a command; what a Makefile target is and how `make check` chains the checks; how `pre-commit` installs scripts into `.git/hooks/` so the checks run before every commit.

**Why the system needs it.** The build plan's tech stack table asks for "Python 3.12, uv with a committed lockfile" for "reproducible installs", and the repository rules say there is no hosted CI, so "make check and the pre-commit hooks run locally and must pass before every push". `pyproject.toml` pins `requires-python = ">=3.12,<3.13"`, builds with `hatchling` from `packages = ["src/ht"]`, and separates a `dev` dependency group a server install can leave out. The `Makefile` has six targets: `install`, `test`, `lint`, `check`, `hooks`, `clean`. The two hooks in `.pre-commit-config.yaml` run `make check` and refuse `.env` or key files.

**Resources (free).**
- [Docs] Working on projects, uv guides, Astral, 1 hour: https://docs.astral.sh/uv/guides/projects/
- [Docs] Projects, Structure and files, and Locking and syncing, uv concepts, Astral, 3 hours together: https://docs.astral.sh/uv/concepts/projects/ , https://docs.astral.sh/uv/concepts/projects/layout/ , https://docs.astral.sh/uv/concepts/projects/sync/
- [Docs] venv, Python documentation, 30 minutes, to see what `uv` is doing underneath: https://docs.python.org/3/library/venv.html
- [Course] Metaprogramming, Missing Semester, MIT, 2 hours, the part on build systems and `make`: https://missing.csail.mit.edu/2020/metaprogramming/
- [Tool] pre-commit, the project's own documentation, 1 hour: https://pre-commit.com/
- [Docs] Chapter 04 of the teaching folder, `docs/learn/04-tech-stack-and-working-rules.md`, sections 1 to 3, 10 and 12, 2 hours

**Do this.**
1. In my scratch clone run `make install`, then `ls .venv/bin | head`, `uv run python -c "import ht, sys; print(ht.__file__, sys.version)"`. Confirm the import resolves inside `.venv` and the version is 3.12.
2. Open `uv.lock` and find the entry for `duckdb`. Note its exact version and that it carries hashes. Then open `pyproject.toml` and note the floor `duckdb>=1.1`. Write one sentence on which file the server obeys and which one I edit.
3. Read `[project.scripts]` and `[tool.hatch.build.targets.wheel]` in `pyproject.toml`. Explain, in the notebook, how `uv run ht doctor` reaches `main` in `src/ht/cli.py`, and why `pythonpath = ["src"]` appears under `[tool.pytest.ini_options]`.
4. Read the `Makefile`. Draw the dependency: `check` runs `lint` then `test`. Run `make lint` and `make test` separately and time each. Note that `make test` enforces 90% branch coverage on `ht.store` and why only that package today (BUG-008 in `docs/learn/05-bugs-and-known-gaps.md`).
5. Run `uv run pre-commit run --all-files` and read the two hook names. Then create an empty file named `.env` in the scratch clone, `git add -f .env`, try to commit, and read the refusal. Delete the file. Never do this in the real checkout.
6. Add a throwaway dependency with `uv add --group dev rich`, look at the diff in `pyproject.toml` and `uv.lock`, then revert both files with `git checkout`. I now know what a dependency change looks like in a commit.

**I am done when.**
- `make check` passes in my scratch clone and I can say what each of its five commands checks.
- I can explain to someone else why `uv.lock` is committed and `.venv/` is not.

---

### A8. Lint, types and contracts: ruff, mypy strict, pydantic v2 and import-linter

**What I will learn.** What a linter catches and what it does not; the rule families the repository enables and why; how type annotations let `mypy --strict` refuse a `date` passed where a `datetime` is needed; how pydantic v2 turns a dictionary from YAML into validated, frozen objects with `extra="forbid"`; and how `import-linter` turns an architecture rule into a failing check.

**Why the system needs it.** `pyproject.toml` selects the ruff families `E, F, W, I, B, UP, N, S, T20, SIM, RUF` at line length 100, and lets tests use `assert` (`S101`). `mypy` runs with `strict = true`, the pydantic plugin and `warn_unreachable`. `src/ht/core/config.py` is pydantic end to end: every section is a `_Model` with `extra="forbid", frozen=True`, so an unknown YAML key stops the run, and `model_validator` methods check that the sleeve bands can reach the ETF core band and that `max_gross_exposure` never exceeds 1.0 (INV-7). `.importlinter` holds three contracts, one of which is INV-1: `llm/` and `nlp/` must not import `broker/` or `execution/` (T-ARCH-1, task P0-10).

**Resources (free).**
- [Docs] Ruff Tutorial, then the Rules index, Astral, 2 hours, reading the one-line description of each selected family: https://docs.astral.sh/ruff/tutorial/ and https://docs.astral.sh/ruff/rules/
- [Docs] mypy Getting started, Type hints cheat sheet, and The mypy command line (the `--strict` section), 3 hours: https://mypy.readthedocs.io/en/stable/getting_started.html , https://mypy.readthedocs.io/en/stable/cheat_sheet_py3.html , https://mypy.readthedocs.io/en/stable/command_line.html
- [Docs] pydantic, the project page on PyPI, which links to the official documentation site, 3 hours in the documentation on models, fields, validators and the mypy plugin: https://pypi.org/project/pydantic/
- [Docs] Chapter 04 of the teaching folder, `docs/learn/04-tech-stack-and-working-rules.md`, sections 7 to 9, 1 hour
- [Docs] ast, Python documentation, 1 hour, for the `submit` scan in `tests/invariants/test_arch.py`: https://docs.python.org/3/library/ast.html

**Do this.**
1. In the scratch clone, add `print(settings)` inside `load_settings` and run `uv run ruff check .`. Read the `T20` message. Then add an unused import and an `except:` with no type; find the rule ids ruff names and look each up in the Rules index. Revert.
2. Change the return annotation of `ensure_utc` in a scratch copy to `-> date` and run `uv run mypy`. Then call `cal.session_open(datetime.now(UTC))` where a `date` is required. Read both messages until each is obvious. Revert.
3. Append `mystery_knob: 1` to `config/base.yaml` in the scratch clone and run `uv run ht doctor`. Read the `ConfigError`. Find the test that already covers this (`test_unknown_key_is_rejected` in `tests/unit/test_config.py`). Revert.
4. Read every `Field(...)` constraint in `src/ht/core/config.py` and write, for ten of them, the invalid value that would be refused and the invariant or plan value it protects. Start with `RiskConfig.max_gross_exposure` (INV-7) and `EtfEntry.fee`.
5. Read `.importlinter`. Then, in the scratch clone, add `import ht.broker` to `src/ht/llm/__init__.py` (both packages exist but hold only a docstring today) and run `uv run lint-imports`. Read the broken contract. Revert. This is T-ARCH-1 failing on purpose.
6. Read `_submit_calls` in `tests/invariants/test_arch.py`. Write a five-line script with `ast.walk` that lists every function name called in `src/ht/core/config.py`. I now understand how the test finds `.submit(` without importing anything.

**I am done when.**
- `make lint` passes in my scratch clone and I can explain each of the three contracts in `.importlinter` and which invariant each protects.
- I can predict, before running it, whether a given pydantic model will accept a given dictionary.

---

### A9. Testing as a discipline: pytest, fixtures, parametrize, markers, monkeypatch, and the strict expected-fail convention

**What I will learn.** How pytest discovers tests, what a fixture is and how scopes work, how to run one test against many inputs, how markers group tests and `--strict-markers` forbids typos, how `monkeypatch` and `tmp_path` keep tests away from the real environment and the real disk, and what `xfail(strict=True)` means. I will also learn the habit the repository asks for: a test is written to fail first, and a test is never weakened to pass.

**Why the system needs it.** Working rule 4: "Never weaken, skip or delete a test to make it pass. The expected-fail markers created in P0-10 are allowed only until the task each one names." `tests/invariants/conftest.py` defines `not_yet(task)` as `xfail(strict=True, reason=..., raises=AssertionError)`, and `tests/invariants/test_placeholders.py` holds one placeholder per invariant test in the plan's Test plan (27 when `docs/learn/04-tech-stack-and-working-rules.md` was written). `pyproject.toml` registers two markers, `paper` and `invariant`, and turns any `DeprecationWarning` from `ht.*` into an error. `tests/conftest.py` gives every test a session-scoped `repo_root` and `settings`. `tests/invariants/test_live_guard.py` is the model of a well-built test file: three fixtures, one `parametrize` over the gates A, B and C, and throwaway keys in `tmp_path`.

**Resources (free).**
- [Course] Week 5, Unit Tests, CS50's Introduction to Programming with Python, Harvard, 3 hours: https://cs50.harvard.edu/python/weeks/5/
- [Docs] Get Started, and Anatomy of a test, pytest documentation, 2 hours: https://docs.pytest.org/en/stable/getting-started.html and https://docs.pytest.org/en/stable/explanation/anatomy.html
- [Docs] How to use fixtures, pytest documentation, 3 hours, including scope and `conftest.py`: https://docs.pytest.org/en/stable/how-to/fixtures.html
- [Docs] How to parametrize fixtures and test functions, and How to mark test functions with attributes, pytest documentation, 2 hours: https://docs.pytest.org/en/stable/how-to/parametrize.html and https://docs.pytest.org/en/stable/how-to/mark.html
- [Docs] How to monkeypatch/mock modules and environments, and How to use temporary directories and files in tests, pytest documentation, 2 hours: https://docs.pytest.org/en/stable/how-to/monkeypatch.html and https://docs.pytest.org/en/stable/how-to/tmp_path.html
- [Docs] How to use skip and xfail to deal with tests that cannot succeed, pytest documentation, 1 hour, the `strict` parameter: https://docs.pytest.org/en/stable/how-to/skipping.html

**Do this.**
1. Run `uv run pytest -q`, then `-m invariant`, then `-k asof`, then `tests/invariants/test_placeholders.py -rx`. Write down what each selection runs and what `x` means in the output.
2. Read `tests/conftest.py`, `tests/invariants/conftest.py` and the three fixtures in `tests/invariants/test_live_guard.py`. Draw the fixture graph: which fixture uses which. Say why `settings` is session-scoped and `good` is not.
3. Write a new test file in the scratch clone, `tests/unit/test_deep_merge_mine.py`, with a parametrized test of `deep_merge` over five base and overlay pairs, including a nested mapping that merges and a list that replaces. Run it. Then make one expectation wrong on purpose and read the assertion diff pytest prints.
4. Write a test that uses `monkeypatch.setenv("ALPACA_LIVE_KEY_ID", "x")` and asserts `live_variables_present(os.environ)` returns that name and only that name. Compare with `test_live_variables_present_reports_names_only`, which avoids the environment entirely by passing a dictionary. Write one sentence on which style is better here and why.
5. In the scratch clone, delete the `@not_yet("P2-07")` line above `test_long_1_no_order_makes_a_position_negative_or_exposure_over_100pct` and run the suite. Then put it back and change the body to `pass`. Read what `strict=True` does in the second case. Revert. Now I know why "an expected failure that passes is itself a failure".
6. Add a marker `@pytest.mark.slow` to one test without registering it and run pytest. Read the `--strict-markers` error. Revert.
7. Read `docs/learn/04-tech-stack-and-working-rules.md`, section 13, and write down the two things that must happen in the same commit when a placeholder's behaviour arrives.

**I am done when.**
- I can write a parametrized test with a fixture and a marker, and run only it, without looking anything up.
- I can explain `xfail(strict=True)` and working rule 4 in two sentences, and say what the `raises=AssertionError` argument adds.

---

### A10. Property-based testing with hypothesis

**What I will learn.** The difference between an example test and a property test: a property is a rule that must hold for every input, and the library generates inputs, including the strange ones, and shrinks any failure to the smallest case. I will learn strategies (`integers`, `lists`, `sampled_from`, `fixed_dictionaries`), the `@given` decorator, and `settings` such as `max_examples` and `deadline`.

**Why the system needs it.** The store's one promise is the build plan's "Done when" for P0-08: "a property test shows `asof(t)` is unchanged after every row with `known_at` at or after t is deleted". That test is `tests/unit/test_store_property.py`, and it found BUG-004: two rows with the same key, version and timestamps but different content were returned in file order, which led to the `hash(r) DESC` tie-breaker in `src/ht/store/asof.py` (`docs/learn/05-bugs-and-known-gaps.md`). The plan asks for property tests "for the store, validator, order IDs and settlement", so I will write more of them in Parts C and E.

**Resources (free).**
- [Docs] Quickstart, Hypothesis documentation, 1 hour: https://hypothesis.readthedocs.io/en/latest/quickstart.html
- [Docs] What you can generate and how, Hypothesis documentation, 2 hours, the strategies used in the repository first: https://hypothesis.readthedocs.io/en/latest/data.html
- [Docs] Settings, Hypothesis documentation, 1 hour, `max_examples`, `deadline`, health checks: https://hypothesis.readthedocs.io/en/latest/settings.html
- [Docs] Chapter 02 of the teaching folder, `docs/learn/02-point-in-time-data.md`, sections 8 and 11, 1 hour
- [Docs] Chapter 04 of the teaching folder, `docs/learn/04-tech-stack-and-working-rules.md`, section 6, 30 minutes

**Do this.**
1. Read `tests/unit/test_store_property.py` top to bottom. Write, in words, the property, the generator, and why `known_at` and `close` are derived from the key and version rather than generated (the comment above `row_strategy` says what the data contract requires).
2. Run `uv run pytest tests/unit/test_store_property.py -v` and then with `--hypothesis-show-statistics`. Note how many examples ran and how long each took.
3. Write a property test for `deep_merge` from `src/ht/core/config.py`: for any dictionary `d` of strings to integers, `deep_merge(d, {}) == d` and `deep_merge({}, d) == d`. Then a second property: for nested dictionaries, every key of the overlay appears in the result with the overlay's value. Use `st.dictionaries` and `st.recursive`.
4. Write a property test for `redact` from `src/ht/core/logging.py`: for any text and any list of secrets of length at least six, no secret appears in the output. Run it. If hypothesis finds a case where it fails, do not narrow the generator; write the case in the notebook and work out whether the code or my property is wrong. (Think about a secret that is a substring of another, and about the longest-first ordering.)
5. Write a property test for `order_client_id` in `src/ht/core/ids.py`: the same inputs always give the same string, and two different attempts never give the same string.
6. Read the BUG-004 story in `docs/learn/05-bugs-and-known-gaps.md` and `test_conflicting_rows_with_identical_timestamps_resolve_the_same_way_everywhere`. Write down the two fixes (reader and writer) and why narrowing the generator would have been the wrong fix.

**I am done when.**
- My three property tests pass under `make check` in the scratch clone.
- I can explain shrinking, and I can say what the as-of property is and why deleting future rows is the right experiment.

---

### A11. Reading other people's code top down: `src/ht/core/config.py` and `src/ht/store/asof.py`

**What I will learn.** A method for reading a module I did not write: start with the module docstring, then the public names, then the one function everything else serves, then the helpers, then the tests. I will practise on the two modules the whole system depends on, and I will learn to draw a data-flow sketch instead of reading line by line.

**Why the system needs it.** Everything in Phase 1 onward is built on these two modules. `load_settings` is called by every job and by the live guard; `asof` is the one read rule for backtests and live (its docstring: "A backtest for 2019 therefore sees exactly what a trader could have seen in 2019"). The import contract in `.importlinter` says `features/` may read tables only through `store.asof`. If I misread either module, I misread the system.

**Resources (free).**
- [Docs] Chapter 03 of the teaching folder, `docs/learn/03-configuration-clock-and-the-live-guard.md`, sections 1 to 6, 2 hours
- [Docs] Chapter 02 of the teaching folder, `docs/learn/02-point-in-time-data.md`, sections 2, 3, 6, 7 and 8, 2 hours
- [Docs] Data model, The Python Language Reference, Python documentation, 2 hours, the sections on special method names and on `__init__`, `__eq__` and `__hash__`, so frozen models and `signer != public_key` in `sshsig.py` make sense: https://docs.python.org/3/reference/datamodel.html
- [Docs] Descriptor Guide, Python documentation, 1 hour, optional, for how `@property` and `@classmethod` work: https://docs.python.org/3/howto/descriptor.html

**Do this.**
1. Read the docstring of `src/ht/core/config.py` and write the four-layer resolution order on paper. Then read `load_settings` and check every line against the docstring. The docstring was once wrong (BUG-007 in `docs/learn/05-bugs-and-known-gaps.md`), so this is a real check.
2. List the public names of `config.py` (`load_settings`, `Settings`, `deep_merge`, `ConfigError`, `ConfigNotSet`, `default_config_dir`) and, for each, which test in `tests/unit/test_config.py` exercises it. Any public name without a test goes in the notebook as a question.
3. Trace `Settings.require("validation.holdout_start")` by hand: `resolved` to `_find_tbd` to `unresolved` to the exception message. Then run it and compare the message with `test_tbd_values_are_listed_and_refused`.
4. Read `asof` in `src/ht/store/asof.py` and draw the query as a picture: the Parquet glob, the `WHERE known_at < ?`, the `row_number()` window partitioned by the key and ordered by `version DESC, ingested_at DESC, hash(r) DESC`, the `rn = 1` filter, the `cast` back to the registered schema. Then explain why `t` is passed as a bound parameter and the identifiers are quoted with `_quote`.
5. Explain the `con` argument: who passes a connection, who owns closing it, and what the `try/finally` guarantees. Then explain why `all_versions` exists and why its docstring says "Never for features".
6. Write a one-page summary of each module in the notebook, in my own words, with one diagram each. Check it against the chapters. Where I disagree with a chapter, I check the code, because "the code is the source of truth" (`docs/learn/README.md`).

**I am done when.**
- I can explain, without the file open, how a value in `config/profiles/micro.yaml` ends up in `settings.risk.max_single_stock` and why `mode` can never be changed by a profile (INV-5).
- I can write the `asof` SQL from memory and say what each clause does for point-in-time correctness.

---

### A12. SQL and DuckDB: SELECT, window functions, QUALIFY and read_parquet

**What I will learn.** Enough SQL to read and write the queries the store uses: `SELECT`, `WHERE`, `GROUP BY`, joins, `ORDER BY`, window functions with `PARTITION BY` and `ORDER BY`, and DuckDB's `QUALIFY` clause for filtering on a window result. How DuckDB reads a folder of Parquet files directly with `read_parquet`, how it runs inside Python, and how it queries a pandas frame.

**Why the system needs it.** The build plan's storage choice is "Parquet + DuckDB", with files "partitioned by date and queried through DuckDB views" (module A2). `src/ht/store/asof.py` is one DuckDB query over `read_parquet` with a `row_number()` window. Data-quality reports, universe building (A9) and every feature table (B2) will be SQL over the same store. The `features/` contract bans direct DuckDB imports there, so features reach data only through `store.asof`, but I still have to read and debug the SQL inside the store.

**Resources (free).**
- [Course] CS50's Introduction to Databases with SQL, Harvard, weeks 0 to 3 (Querying, Relating, Designing, Writing), about 15 hours: https://cs50.harvard.edu/sql/
- [Docs] SQL Introduction, DuckDB documentation, 1 hour: https://duckdb.org/docs/2.0/sql/introduction.html
- [Docs] SELECT Clause, DuckDB documentation, 30 minutes, including `EXCLUDE`, which `asof` uses: https://duckdb.org/docs/2.0/sql/query_syntax/select.html
- [Docs] Window Functions, DuckDB documentation, 2 hours: https://duckdb.org/docs/2.0/sql/functions/window_functions.html
- [Docs] QUALIFY Clause, DuckDB documentation, 30 minutes: https://duckdb.org/docs/2.0/sql/query_syntax/qualify.html
- [Docs] Reading and Writing Parquet Files, DuckDB documentation, 1 hour: https://duckdb.org/docs/2.0/data/parquet/overview.html
- [Docs] Python API, Relational API, and SQL on Pandas, DuckDB documentation, 2 hours together: https://duckdb.org/docs/2.0/clients/python/overview.html , https://duckdb.org/docs/2.0/clients/python/relational_api.html , https://duckdb.org/docs/2.0/guides/python/sql_on_pandas.html

**Do this.**
1. Do the CS50 SQL problem sets for weeks 0 to 3. They use SQLite, and the SQL carries over.
2. In a Python shell with `duckdb`, build a small table by hand: three securities, two dates, versions 1 to 3, with `known_at` and `ingested_at` columns. Write the `asof` query from `src/ht/store/asof.py` against it with a literal `t`. Then rewrite it with `QUALIFY row_number() OVER (...) = 1` and no subquery. Check both give identical rows.
3. Insert two rows with the same key, version, `known_at` and `ingested_at` but different `close`, run the query without `hash(r) DESC`, and run it several times after shuffling the input order. Then add the hash tie-breaker. This is BUG-004 reproduced by hand.
4. Use `Store` from `src/ht/store/pit.py` in a temporary folder to write ten `bars_daily` rows (copy the row shape from `_materialise` in `tests/unit/test_store_property.py`). Then open DuckDB directly on the `date=*/*.parquet` glob with `read_parquet(..., hive_partitioning = false)` and count rows per partition folder. Explain why the partition is by the `known_at` date (`docs/learn/02-point-in-time-data.md`, section 7).
5. Write three window queries over the same toy data: the previous close per security (`lag`), a 3-row moving average, and the rank of each security's close within a date. These are the shapes of the price features in module B2.
6. Convert the result of `asof` to pandas with `.to_pandas()` and back into a DuckDB query with `duckdb.sql("SELECT ... FROM df")`. Note where time zones survive and where they do not.

**I am done when.**
- I can write a window query with `PARTITION BY`, `ORDER BY` and `QUALIFY` from memory and explain what `row_number`, `rank` and `lag` each return.
- I can reproduce BUG-004 and fix it in SQL by hand.

---

### A13. Numerical Python: NumPy arrays and pandas time series and groupby

**What I will learn.** What an array is and why vectorised code replaces loops; shapes, dtypes, broadcasting, boolean masks, and the random `Generator`. Then pandas: `Series`, `DataFrame`, indexing, missing values, `groupby`, resampling, rolling windows, time-zone-aware indexes, and `merge_asof`, which is pandas's version of the store's as-of rule.

**Why the system needs it.** Features (module B2) are rolling and cross-sectional calculations: returns over 5 and 20 sessions, 20-day average dollar volume (`universe.min_adv_usd_20d` in `src/ht/core/config.py`), volatility, ranks within a date. Labels (module B1, `labels/`) are forward returns over `horizon_days` (5, decision D-05). Gate statistics (B5) are daily active-return series. `pandas` and `pyarrow` are already runtime dependencies in `pyproject.toml`, and `src/ht/core/calendar.py` returns `pd.Timestamp` values converted to UTC. If I cannot align two time series correctly, every backtest number is wrong.

**Resources (free).**
- [Docs] NumPy: the absolute basics for beginners, NumPy documentation, 3 hours: https://numpy.org/doc/stable/user/absolute_beginners.html
- [Docs] Broadcasting, and Random Generator, NumPy documentation, 2 hours together: https://numpy.org/doc/stable/user/basics.broadcasting.html and https://numpy.org/doc/stable/reference/random/generator.html
- [Book] Python for Data Analysis, 3E, chapter 4, NumPy Basics, and chapter 5, Getting Started with pandas, Wes McKinney, open edition, 6 hours: https://wesmckinney.com/book/numpy-basics and https://wesmckinney.com/book/pandas-basics
- [Book] Python for Data Analysis, 3E, chapter 7, Data Cleaning and Preparation, 3 hours: https://wesmckinney.com/book/data-cleaning
- [Book] Python for Data Analysis, 3E, chapter 10, Data Aggregation and Group Operations, and chapter 11, Time Series, 6 hours, the heart of this step: https://wesmckinney.com/book/data-aggregation and https://wesmckinney.com/book/time-series
- [Docs] Time series / date functionality, Windowing operations, and `pandas.merge_asof`, pandas documentation, 3 hours together: https://pandas.pydata.org/docs/user_guide/timeseries.html , https://pandas.pydata.org/docs/user_guide/window.html , https://pandas.pydata.org/docs/reference/api/pandas.merge_asof.html

**Do this.**
1. With `numpy.random.default_rng(0)`, simulate 500 daily log returns for 10 securities as a 500 by 10 array. Compute the mean, standard deviation and the 10 by 10 correlation matrix, first with a loop and then without one. Time both.
2. Put the array in a `DataFrame` with a `DatetimeIndex` of New York sessions from `TradingCalendar.sessions_between` in `src/ht/core/calendar.py`, localised to `America/New_York`, then convert to UTC. Compute 5-session and 20-session rolling means and a 20-session rolling standard deviation. Check by hand that the first 19 rows of the 20-window are missing.
3. Compute the forward 5-session return for each security with `shift(-5)`. Mark in the notebook why this column is a label and may never be a feature (INV-2), and what `embargo_trading_days` in `ValidationConfig` is for.
4. Add a `sector` column and compute, per date, the rank of each security's 20-session return within its sector with `groupby(...).rank()`. Then compute the mean return per sector per month with `resample`.
5. Build two frames: a prices frame indexed by session, and a "facts" frame with `known_at` timestamps at odd hours. Join them with `merge_asof(..., allow_exact_matches=False)` so that every price row sees only facts strictly before it. Compare the rule with `known_at < t` in `src/ht/store/asof.py`. Then show one wrong join (`allow_exact_matches=True`, or joining on a date instead of a timestamp) and explain the leak it creates.
6. Save the prices frame to Parquet with `to_parquet`, read it back with DuckDB's `read_parquet`, and check the dtypes and time zone on both sides.

**I am done when.**
- I can compute rolling, forward and cross-sectional quantities on a time-zone-aware frame without a loop and say which of them would leak if misaligned.
- I can explain `merge_asof` with `allow_exact_matches=False` as the same rule as the store's `known_at < t`.

---

### A14. Linear algebra

**What I will learn.** Vectors, matrices and what a matrix does to space; linear combinations, span and rank; dot products as projections; matrix multiplication as composition; inverses and when they fail; determinants; eigenvectors and eigenvalues; least squares as projection; the covariance matrix as a quadratic form; the singular value decomposition at the level of what it separates.

**Why the system needs it.** A portfolio is a weight vector, and its variance is a quadratic form with the covariance matrix (module C1, portfolio construction, and the risk limits in C2 that cap single-stock and single-sector weights). Linear regression and the rank-0 baselines the plan insists on before any complex model (INV-4, "Simple before advanced") are least squares. PCA, embeddings from the sentiment model (B3) and the attention layers in the transformer (module B6, the model ladder) are all matrices acting on vectors. Mathematics for Machine Learning, the bridge to Part D, assumes this chapter.

**Resources (free).**
- [Video] Essence of linear algebra, 3Blue1Brown, playlist, about 3 hours of video, watch each twice: https://www.youtube.com/playlist?list=PLZHQObOWTQDPD3MizzM2xVFitgF8hE_ab
- [Course] Linear Algebra, 18.06SC, MIT OpenCourseWare, Gilbert Strang, units 1 and 2 with the problem sets, about 25 hours: https://ocw.mit.edu/courses/18-06sc-linear-algebra-fall-2011/
- [Video] Gilbert Strang lectures on Linear Algebra (MIT), the MIT OpenCourseWare playlist, lectures 1 to 22, used with the course above: https://www.youtube.com/playlist?list=PL49CF3715CB9EF31D
- [Book] Mathematics for Machine Learning, Deisenroth, Faisal and Ong, chapters 2 to 4 (Linear Algebra, Analytic Geometry, Matrix Decompositions), about 15 hours: https://mml-book.github.io/
- [Docs] Linear algebra routines, NumPy documentation, 1 hour, to check every hand result: https://numpy.org/doc/stable/reference/routines.linalg.html

**Do this.**
1. After the 3Blue1Brown playlist, write one page in the notebook with a picture for each of: a linear transformation, a determinant, an eigenvector, a projection. No formulas on this page.
2. Work the 18.06SC problem sets for units 1 and 2 by hand, then check every answer with `numpy.linalg`. Keep the hand work; the point is that the hand result and the machine agree.
3. Take the 10 by 10 correlation matrix from A13. Compute its eigenvalues and eigenvectors. Check that the eigenvalues sum to 10, that they are all at least zero, and that the first eigenvector's loadings have the same sign when the returns share a common factor. Explain what the first eigenvalue measures about a market.
4. Build an equal-weight vector `w` of 10 entries summing to one and compute `w.T @ Sigma @ w` with the sample covariance `Sigma`. Then set one weight to 0.5 and the rest to 0.5 divided by 9 and recompute. Relate the change to `risk.max_single_stock` in `config/risk.yaml` (0.08 in the standard profile, from `tests/unit/test_config.py`).
5. Fit a straight line of one security's returns on another's with the normal equations `(X.T @ X)^-1 @ X.T @ y`, by hand with NumPy, then with `numpy.linalg.lstsq`. Draw the projection picture. This is beta, and it is the rung-0 model shape.
6. Do the end-of-chapter exercises for MML chapters 2 and 4 that involve rank, eigenvalues and SVD. Write down in one sentence what the SVD of a returns matrix separates.

**I am done when.**
- I can explain eigenvectors and least squares with a picture and compute both for a small matrix by hand, matching NumPy.
- I can say what the first eigenvalue of a correlation matrix of returns tells me and why a covariance matrix is always positive semi-definite.

---

### A15. Calculus intuition

**What I will learn.** What a derivative is as a rate and as a slope; the chain rule as composition; what a gradient is and why it points uphill; integrals as accumulation; Taylor approximation; and the one application I will use constantly: gradient descent minimising a loss. I also learn why finance uses log returns: the log turns products of growth factors into sums.

**Why the system needs it.** Every model the plan trains, from logistic regression to LightGBM to the PyTorch transformer (module B6), minimises a loss by following a gradient, and the reinforcement-learning sleeve (Stable-Baselines3) does the same with a policy. The reward in INV-1 is "realised, cost-adjusted return", a sum of log returns minus costs. Volatility scaling in the cost model (B4: "volatility-scaled slippage") is a derivative-like sensitivity. Part D's optimisation chapter in Mathematics for Machine Learning assumes this step.

**Resources (free).**
- [Video] Essence of calculus, 3Blue1Brown, playlist, about 3 hours of video: https://www.youtube.com/playlist?list=PLZHQObOWTQDMsr9K-rj53DwVRMYO3t5Yr
- [Book] Mathematics for Machine Learning, chapter 5, Vector Calculus, Deisenroth, Faisal and Ong, 6 hours, sections 5.1 to 5.6: https://mml-book.github.io/book/mml-book.pdf
- [Docs] NumPy quickstart, NumPy documentation, 1 hour, for the numerical checks below: https://numpy.org/doc/stable/user/quickstart.html

**Do this.**
1. Take prices `p_0, p_1, ..., p_n` from the simulation in A13. Show by hand that the sum of log returns `log(p_t / p_{t-1})` equals `log(p_n / p_0)`, and that the sum of simple returns does not equal the total simple return. Write down which one the ledger will add up and which one a report will show.
2. Differentiate the squared-error loss `L(a, b) = sum (y_i - a x_i - b)^2` by hand with respect to `a` and `b`. Set both derivatives to zero and show that the solution is the least-squares line from A14. Check numerically with a finite difference `(L(a + h) - L(a)) / h`.
3. Implement gradient descent for the same loss in 20 lines of NumPy. Plot (or print) the loss every 100 steps. Try a learning rate that diverges and one that converges. Write down the picture: a bowl and a ball.
4. Differentiate `log(1 + r)` and write its Taylor expansion to second order. Explain why, for small `r`, log and simple returns agree, and why they do not for a large loss (a 50% loss is a log return of about minus 0.69).
5. Work MML exercises 5.1 to 5.5. For each, check the gradient numerically.

**I am done when.**
- I can derive the least-squares solution from the loss and implement gradient descent that finds it.
- I can explain to someone why daily log returns add across days and why the ledger will not simply add simple returns.

---

### A16. Probability, random variables, the normal distribution and sampling error

**What I will learn.** Probability as long-run frequency and as degree of belief; random variables, expectation and variance; independence; the binomial, uniform and normal distributions; the law of large numbers and the central limit theorem; why the average of many noisy observations is itself a random variable, and how its spread (the standard error) shrinks with the square root of the sample size. Then I will connect this to the one quantity the plan keeps asking about: the Sharpe ratio is a mean divided by a standard deviation, and a mean estimated from 13 weeks of daily returns is very noisy.

**Why the system needs it.** The build plan's gates section says plainly: "13 weeks can't separate skill from luck: a strategy with a Sharpe of 1 takes years of track record to be statistically convincing. A raw 13-week return comparison would pass a zero-skill model about half the time." T-NULL-1 checks that, with labels shuffled within each date, rank IC is "within 2 standard errors of zero" (P2-12). I cannot read that test, let alone defend a gate report, without this step.

**Resources (free).**
- [Course] Introduction to Probability and Statistics, 18.05, MIT OpenCourseWare, Spring 2022, the probability half, from counting and conditional probability up to and including the central limit theorem, about 25 hours with problem sets: https://ocw.mit.edu/courses/18-05-introduction-to-probability-and-statistics-spring-2022/
- [Video] The Normal Distribution, Clearly Explained!!!, StatQuest with Josh Starmer, 6 minutes: https://www.youtube.com/watch?v=rzFX5NWojp0
- [Video] But what is the Central Limit Theorem?, 3Blue1Brown, 31 minutes: https://www.youtube.com/watch?v=zeJD6dqJ5lo
- [Video] The Central Limit Theorem, Clearly Explained!!!, and Standard Deviation vs Standard Error, Clearly Explained!!!, StatQuest, 15 minutes together: https://www.youtube.com/watch?v=YAlJCEDH2uY and https://www.youtube.com/watch?v=A82brFpdr9g
- [Video] Binomial distributions | Probabilities of probabilities, part 1, 3Blue1Brown, 12 minutes, and the rest of the "Probabilities of probabilities" playlist, for how belief updates with evidence: https://www.youtube.com/watch?v=8idr1WZ1A7Q and https://www.youtube.com/playlist?list=PLZHQObOWTQDOjmo3Y6ADm0ScWAlEXf-fp
- [Book] Think Stats, third edition, Allen Downey, Green Tea Press, chapters 1 to 6, in Python with real data, about 10 hours: https://greenteapress.com/wp/think-stats-3e/
- [Course] Statistics and probability, Khan Academy, used only to drill whichever topic above does not stick, 5 hours at most: https://www.khanacademy.org/math/statistics-probability

**Do this.**
1. With `default_rng`, draw 10,000 samples from a uniform distribution, from an exponential, and from a two-point coin. For each, take means of groups of 1, 5, 30 and 200 draws and look at the histogram of the means. Write down what happens to the shape and to the spread, and check the spread against `sigma / sqrt(n)`.
2. Simulate 5 years (about 1,260 sessions) of daily returns for a strategy with a true mean of 0.0004 and a standard deviation of 0.01 per day. Compute its annualised Sharpe ratio (mean over standard deviation, times the square root of 252). Repeat 1,000 times and look at the spread of the estimated Sharpe. Then do it for 13 weeks (65 sessions). Write both spreads in the notebook next to the plan's sentence about 13 weeks.
3. Simulate a strategy with a true mean of zero over 65 sessions, 1,000 times, and count how often its return beats a benchmark with the same distribution. Compare with "would pass a zero-skill model about half the time" in the build plan's gates section.
4. Compute the standard error of a mean daily return from one simulated series and show that "within 2 standard errors of zero" holds for about 95% of zero-mean simulations. This is T-NULL-1's criterion.
5. Read `test_null_1_shuffled_labels_give_zero_ic` in `tests/invariants/test_placeholders.py` and write, in words, what the real test will compute when P2-12 arrives, and why shuffling labels within each date is the right null.
6. Do the 18.05 problem sets for the probability half. Keep the solutions in the notebook.

**I am done when.**
- I can state the central limit theorem in one sentence and show it with a simulation, and I can compute a standard error and say what it means.
- I can reproduce, by simulation, why 13 weeks of returns cannot separate a Sharpe of 1 from zero skill.

---

### A17. Confidence intervals, hypothesis tests, the bootstrap, and the multiple-comparisons problem

**What I will learn.** What a confidence interval does and does not promise; what a p-value is and is not; the logic of a null hypothesis and a test statistic; the bootstrap as "resample what I have to see how much my estimate moves", including why time series need a block or stationary bootstrap; and the multiple-comparisons problem: if I try many strategies and keep the best, the usual significance threshold no longer means what it says. This last idea is the seed of the deflated Sharpe ratio, which Part D (validation) grows in full. Here I only plant it.

**Why the system needs it.** Gate B requires "deflated Sharpe above 0.9; PBO below 0.3" and the gate ADR measures "Active return beats" as an "information ratio of daily active return above zero ... with a 90% stationary-bootstrap interval that excludes zero" (the build plan's gates section). Working rule 6 says every experiment, including failures, is logged because "the count feeds the deflated Sharpe ratio", and the `experiments` table in module E3 keeps failures for that reason. Task P2-11 builds PBO, deflated Sharpe and combinatorial purged cross-validation. I will not understand any of it without first feeling, by simulation, how trying 100 strategies and picking the best manufactures a significant result.

**Resources (free).**
- [Course] Introduction to Probability and Statistics, 18.05, MIT OpenCourseWare, Spring 2022, the statistics half (null hypothesis significance testing, confidence intervals, bootstrap), about 25 hours with problem sets: https://ocw.mit.edu/courses/18-05-introduction-to-probability-and-statistics-spring-2022/
- [Video] Hypothesis Testing and The Null Hypothesis, Clearly Explained!!!, and p-values: What they are and how to interpret them, StatQuest, 25 minutes together: https://www.youtube.com/watch?v=0oc49DyA3hU and https://www.youtube.com/watch?v=vemZtEM63GY
- [Video] Confidence Intervals, Clearly Explained!!!, StatQuest, 7 minutes: https://www.youtube.com/watch?v=TqOeMYtOc1w
- [Video] Bootstrapping Main Ideas!!!, and Using Bootstrapping to Calculate p-values!!!, StatQuest, 25 minutes together: https://www.youtube.com/watch?v=Xz0x-8-cgaQ and https://www.youtube.com/watch?v=N4ZQQqyIf6k
- [Video] False Discovery Rates, FDR, clearly explained, StatQuest, 18 minutes, the multiple-comparisons problem in its simplest form: https://www.youtube.com/watch?v=K8LQSvtjcEo
- [Paper] . . . and the Cross-Section of Expected Returns, Campbell Harvey, Yan Liu and Heqing Zhu, NBER Working Paper 20592, read the introduction and the conclusion only, 2 hours: https://www.nber.org/papers/w20592
- Paid, optional: Marcos López de Prado, Advances in Financial Machine Learning, chapters 11 to 14, is the standard reference for backtest overfitting and the deflated Sharpe ratio; his publication list is at https://www.quantresearch.org/ . Not needed before Part D.

**Do this.**
1. From one simulated 65-session series with a true mean of zero, compute a 95% confidence interval for the mean return using the normal approximation. Then repeat the whole experiment 1,000 times and count how many intervals contain zero. Write down what the 95% refers to (the procedure, not one interval).
2. Bootstrap the same mean: resample the 65 returns with replacement 2,000 times, compute the mean each time, and take the 2.5th and 97.5th percentiles. Compare with the normal interval. Then bootstrap the Sharpe ratio, which has no simple formula for its interval, and note that the bootstrap did not care.
3. Make the simulated returns autocorrelated (each day's return is 0.3 times yesterday's plus noise). Show that the plain bootstrap interval for the mean is too narrow by checking its coverage over 1,000 experiments. Implement a block bootstrap with blocks of 10 sessions and check coverage again. Write down why the gate ADR says "stationary-bootstrap" and not "bootstrap".
4. The multiple-comparisons experiment. Simulate 100 strategies, each 1,260 sessions of pure noise with zero mean. Compute each one's annualised Sharpe and its p-value against zero. Record the best Sharpe and the smallest p-value. Repeat 200 times. Write down how often the best of 100 noise strategies has a p-value below 0.05, and the typical best Sharpe. Then repeat with 10 strategies and with 1,000. Plot or tabulate best Sharpe against the number tried.
5. Read the introduction of the Harvey, Liu and Zhu paper and write, in two sentences, what it says about the threshold a new factor should clear once hundreds have been tried. Then read working rule 6 and the `experiments` table in the build plan and explain why the registry logs failures.
6. Watch the FDR video and write down the Benjamini-Hochberg idea in my own words. Then write one paragraph titled "Why the number of trials must be counted" and keep it for Part D, where the deflated Sharpe ratio formalises it.

**I am done when.**
- I can produce a bootstrap confidence interval for a Sharpe ratio and explain when a plain bootstrap is wrong for a time series.
- I can show, by simulation, that the best of 100 noise strategies usually looks significant, and I can explain in one paragraph why the build plan counts every experiment.

---

### A18. Mathematics for Machine Learning as the bridge to Part D

**What I will learn.** How the pieces from A14 to A17 fit together in the notation Part D will use: probability distributions as objects with parameters, maximum likelihood, the Gaussian in many dimensions and its covariance, optimisation with and without constraints, and the shape of a learning problem: data, model, loss, optimiser, generalisation. I will read the book's part I end to end and skim its first two model chapters so that Part D's courses are not the first time I see the words.

**Why the system needs it.** INV-4 says a complex model ships only if it beats the simpler one on data it never saw, and the plan's model ladder goes from rank-0 baselines through LightGBM to transformers, graph networks, a regime model (`hmmlearn`) and reinforcement learning (modules B6 and B5). Each of those is a distribution, a loss and an optimiser. The validation design (walk-forward windows, embargo days, a sealed holdout in `ValidationConfig`) is about generalisation. This book is the one place all of that is written down compactly and for free.

**Resources (free).**
- [Book] Mathematics for Machine Learning, companion page with chapter list, exercises and errata, Deisenroth, Faisal and Ong, 30 minutes to plan: https://mml-book.github.io/
- [Book] Mathematics for Machine Learning, the full PDF, chapters 6 (Probability and Distributions), 7 (Continuous Optimization), 8 (When Models Meet Data) and 9 (Linear Regression), about 25 hours: https://mml-book.github.io/book/mml-book.pdf
- [Video] Bayes theorem, the geometry of changing beliefs, 3Blue1Brown, 15 minutes, before chapter 6: https://www.youtube.com/watch?v=HZGCoVF3YvM
- [Video] But what is a neural network? | Deep learning chapter 1, 3Blue1Brown, 19 minutes, after chapter 8, as a first look at what Part D builds: https://www.youtube.com/watch?v=aircAruvnKk

**Do this.**
1. Read chapter 6 and, for the Gaussian, derive the maximum-likelihood estimates of the mean and variance from a sample. Check them against `numpy.mean` and `numpy.var` (note the divisor).
2. Build a two-dimensional Gaussian from the returns of two securities in the A13 simulation: estimate the mean vector and covariance matrix, draw 1,000 samples from it with `default_rng().multivariate_normal`, and compare the sample correlation with the input. Draw the ellipse direction and connect it to the first eigenvector from A14.
3. Read chapter 7 and redo the gradient descent from A15 in the chapter's notation. Then add a constraint (weights sum to one, none negative) and write, in words, why the portfolio problem in module C1 is a constrained optimisation and what INV-7 (no weight below zero, no leverage) means for the feasible set.
4. Read chapter 8 and write a one-page map: for each of data, model, loss, optimiser and generalisation, name the thing in the build plan that plays that role (the point-in-time store, the model ladder, cost-adjusted return, training schedules in `TrainingConfig`, the walk-forward and holdout in `ValidationConfig`).
5. Read chapter 9 (linear regression) and implement it with the normal equations and with gradient descent on the A13 data, predicting the forward 5-session return from the trailing 20-session return. Report the in-sample fit and the fit on the last 20% of dates. Write down, without any hedging, whether the result looks like skill or like noise, and why I cannot tell yet.
6. Write the Part D reading list into the notebook: which MML chapter each Part D step will assume.

**I am done when.**
- I can derive the Gaussian maximum-likelihood estimates and explain the covariance matrix as both a statistical and a geometric object.
- I can name, for a learning problem, the data, model, loss, optimiser and generalisation check, and map each to a part of the build plan.

---

### A19. Secrets hygiene and SSH keys

**What I will learn.** How a key pair works and why the private half never leaves my machine; how to generate an `ed25519` key, add it to the agent, and use it for GitHub; what signing a file or a commit proves and what it does not; how to keep secrets out of a repository, out of logs and off the wrong machine; and what to do if a secret ever lands in a commit.

**Why the system needs it.** The build plan's Configuration and secrets section: live keys exist "only on the server, in a file readable only by the `ht-live` user, installed by the owner", and "Secrets are never written to logs, prompts, MLflow, backups or the LLM call log". The live guard (T-LIVE-1, `src/ht/core/guard.py`) verifies that `LIVE_APPROVED` was signed by my SSH key "off the server", in the `ht-live` namespace, and `src/ht/core/sshsig.py` verifies that OpenSSH signature in Python with no `ssh-keygen` dependency. `.env.example` lists nine variable names and no values; `.gitignore` and the `no-env-file` pre-commit hook refuse `.env`, `*.pem` and `*.key`; `src/ht/core/logging.py` redacts any value whose variable name ends in `_KEY`, `_SECRET`, `_TOKEN`, `_KEY_ID`, `_PASSWORD` or `_URL`. GAP-007 in `docs/learn/05-bugs-and-known-gaps.md` records that commits are unsigned until I install a signing key.

**Resources (free).**
- [Course] Security and Cryptography, Missing Semester, MIT, 2 hours, hashes, key derivation, symmetric and asymmetric keys, signatures: https://missing.csail.mit.edu/2020/security/
- [Docs] Connecting to GitHub with SSH, and Generating a new SSH key and adding it to the ssh-agent, GitHub Docs, 1 hour: https://docs.github.com/en/authentication/connecting-to-github-with-ssh and https://docs.github.com/en/authentication/connecting-to-github-with-ssh/generating-a-new-ssh-key-and-adding-it-to-the-ssh-agent
- [Docs] About commit signature verification, and Telling Git about your signing key, GitHub Docs, 1 hour, the SSH signing sections: https://docs.github.com/en/authentication/managing-commit-signature-verification/about-commit-signature-verification and https://docs.github.com/en/authentication/managing-commit-signature-verification/telling-git-about-your-signing-key
- [Book] Pro Git, chapter 7, Signing Your Work, 1 hour: https://git-scm.com/book/en/v2/Git-Tools-Signing-Your-Work
- [Standard] PROTOCOL.sshsig, the OpenSSH signature format, OpenSSH portable source, 30 minutes, read beside `src/ht/core/sshsig.py`: https://raw.githubusercontent.com/openssh/openssh-portable/master/PROTOCOL.sshsig
- [Docs] Removing sensitive data from a repository, GitHub Docs, 30 minutes, so I know the cost of a mistake before I make one: https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository

**Do this.**
1. Generate a dedicated `ed25519` key pair for this project with a passphrase, add it to the agent, and add the public half to GitHub. Confirm with `ssh -T git@github.com`. Record in the notebook where the private key lives and that it is backed up nowhere else.
2. Sign a throwaway file with `ssh-keygen -Y sign -f ~/.ssh/<key> -n ht-live file.json`, then verify it in Python with `sshsig.verify` from `src/ht/core/sshsig.py`, passing the public key line and the namespace `ht-live`. Change one byte of the file and verify again; read the `SignatureError`. Change the namespace to `ht-test` and read that error too.
3. Read `tests/invariants/test_live_guard.py`. For each of its ten test functions (twelve test items, because one is parametrized over the gates A, B and C), write one line: what it changes in the "good" approval and which refusal it expects. Then read `assert_may_start` in `src/ht/core/guard.py` and confirm the order of the checks matches the docstring.
4. Configure git to sign commits with the SSH key in my scratch clone only (`gpg.format ssh`, `user.signingkey`, `commit.gpgsign`), make one signed commit, and check it with `git log --show-signature` after setting up an allowed-signers file as the GitHub page describes. Write an ADR entry on whether to turn signing on in the real repositories, with GAP-007 as the context.
5. Audit my own machine: `git log -p | grep -i -E 'secret|token|key_id'` in both repositories, `env | grep -E '_KEY|_SECRET|_TOKEN'` in a fresh shell, and the list of files in `.gitignore`. Confirm no live variable (`ALPACA_LIVE_*`) is set anywhere on a development machine, which is exactly what `test_paper_mode_refuses_live_variables` checks in code.
6. Read the GitHub page on removing sensitive data and write down the rule I will follow if a key is ever committed: rotate the key first, then clean the history, because the history clean does not undo the exposure.

**I am done when.**
- I can sign a file with `ssh-keygen -Y sign` and verify it with the repository's own `sshsig.verify`, and I can explain what the signature proves about `LIVE_APPROVED` and what it cannot prove.
- I can list the three layers that keep secrets out of the repository and the one that keeps them out of logs, and name the file and function for each.

---

## How Part A maps to the repository

Part A is not a detour from the build. Every step lands on a file I will read or extend from Phase 1 onward.

| Repository piece | What it is | Part A steps that make me fluent in it |
| --- | --- | --- |
| `src/ht/core/config.py` | Layered YAML to frozen pydantic models, `TBD` markers, the config hash | A4 (Python), A5 (json, hashlib), A8 (pydantic, mypy), A11 (reading it top down) |
| `src/ht/core/clock.py`, `src/ht/core/calendar.py` | Aware UTC time, injectable clocks, XNYS sessions and half-days | A5 (datetime, zoneinfo), A13 (pandas time series) |
| `src/ht/core/logging.py` | JSON lines with secret redaction | A6 (logging), A10 (property test for `redact`), A19 (secrets) |
| `src/ht/core/ids.py` | Deterministic order, run and security ids | A5 (hashlib, uuid), A10 (property test) |
| `src/ht/core/guard.py`, `src/ht/core/sshsig.py` | The live-mode guard and OpenSSH signature verification | A5 (struct, base64), A9 (the guard's test file as a model), A19 (keys and signing) |
| `src/ht/store/asof.py`, `src/ht/store/writer.py`, `src/ht/store/pit.py` | The point-in-time store and its one read rule | A11 (reading), A12 (SQL, DuckDB, Parquet), A13 (`merge_asof` as the same rule) |
| `tests/conftest.py`, `tests/unit/` | Shared fixtures and the unit tests | A9 (pytest), A10 (hypothesis) |
| `tests/invariants/` | T-ARCH-1, T-LIVE-1 and the strict expected-fail placeholders | A8 (import-linter, ast), A9 (xfail strict), A16 (T-NULL-1's criterion) |
| `Makefile` | `install`, `test`, `lint`, `check`, `hooks`, `clean` | A2 (shell), A7 (make, uv, pre-commit) |
| `pyproject.toml`, `uv.lock` | Dependencies, build, ruff, mypy, pytest and coverage settings | A7 (uv, hatchling, src layout), A8 (ruff, mypy), A9 (markers, filterwarnings) |
| `.importlinter`, `.pre-commit-config.yaml`, `.gitignore`, `.env.example` | Architecture contracts and the three locks on secrets | A3 (git rules), A8 (contracts), A19 (secrets) |
| `docs/adr/`, `docs/PROGRESS.md`, `docs/learn/` | Decision records, the task log, the teaching chapters | A1 (how I study and log), every step's reading |

The mathematics (A14 to A18) has no file yet. It lands in Part B (returns, costs and the benchmark), Part D (features, models and validation) and Part E (portfolio and risk), and the simulations I wrote in A16 and A17 become the first tests of the gate statistics in `validation/` when task P2-11 arrives.

---

## Part A checkpoint

I must be able to answer these without notes. The step that teaches each is in brackets.

1. What are the four configuration layers, in order, and which file may change `mode`? (A2, A11)
2. Write a commit subject and body for "add a `hash(r)` tie-breaker to the as-of ordering" that passes the repository's commit rules, and say why a bare task tag is forbidden. (A3)
3. Why does `ensure_utc` refuse a naive datetime instead of assuming UTC, and what would go wrong in `known_at < t` otherwise? (A5)
4. How does `uv run ht doctor` find `main`, and why is `uv.lock` committed while `.venv/` is not? (A7)
5. Name the three contracts in `.importlinter` and the invariant each protects; explain how `test_only_the_validator_calls_submit` finds a `.submit(` call without importing the module. (A8)
6. What does `xfail(strict=True)` do when the test starts passing, and what must happen in the same commit? (A9)
7. State the as-of property, say how the property test builds its two stores, and explain why narrowing the generator would have been the wrong fix for BUG-004. (A10, A12)
8. Write the `asof` query from memory, then rewrite it with `QUALIFY`. What do `version DESC, ingested_at DESC, hash(r) DESC` each decide? (A11, A12)
9. Compute a 20-session rolling standard deviation and a forward 5-session return on a time-zone-aware frame; say which one is a label and which rule stops it leaking into features. (A13)
10. Explain an eigenvector of a correlation matrix of returns and the least-squares line as a projection, and compute a portfolio variance from a weight vector and a covariance matrix. (A14)
11. State the central limit theorem and show, by simulation, why 13 weeks cannot separate a Sharpe of 1 from zero skill; define the standard error T-NULL-1 uses. (A16)
12. Produce a bootstrap confidence interval for a Sharpe ratio, say when a block bootstrap is needed, and explain why the best of 100 noise strategies usually looks significant and why the plan therefore counts every experiment. (A17)
13. Sign a file with `ssh-keygen -Y sign` and verify it with `sshsig.verify`; list the checks `assert_may_start` makes before a live process may start, in order. (A19)

---

## Part A time budget

Hours are for a careful pass with every exercise done, not for reading alone. At 10 to 15 hours a week, Part A takes about 20 to 28 weeks. The mathematics steps may run alongside the Python steps from A9 onward, two blocks of each per week, which is how I keep both moving.

| Step | Title | Hours |
| --- | --- | --- |
| A1 | How I study this plan | 3 |
| A2 | The machine, the terminal, an editor and a debugger | 14 |
| A3 | Git properly, and this repository's rules | 12 |
| A4 | Python from zero to fluent | 80 |
| A5 | Standard library, part 1: paths, time, data shapes and types | 14 |
| A6 | Standard library, part 2: logging, command lines, subprocesses, mocks, concurrency | 12 |
| A7 | uv, the lockfile, pyproject, the src layout, Makefiles and pre-commit | 8 |
| A8 | ruff, mypy strict, pydantic v2 and import-linter | 12 |
| A9 | pytest and the strict expected-fail convention | 14 |
| A10 | Property-based testing with hypothesis | 8 |
| A11 | Reading `config.py` and `asof.py` top down | 8 |
| A12 | SQL and DuckDB | 22 |
| A13 | NumPy and pandas | 24 |
| A14 | Linear algebra | 45 |
| A15 | Calculus intuition | 12 |
| A16 | Probability, the normal distribution and sampling error | 35 |
| A17 | Confidence intervals, tests, bootstrap and multiple comparisons | 35 |
| A18 | Mathematics for Machine Learning as the bridge to Part D | 30 |
| A19 | Secrets hygiene and SSH keys | 8 |
| | **Total** | **396** |

If time is short, the steps that may be thinned without breaking later parts are A2 (stop after the shell and debugger exercises), A14 (MIT 18.06SC unit 2 can wait until Part D needs decompositions) and A18 (chapter 9 can move into Part D). Nothing in A3, A5, A8, A9, A10, A11, A13, A16, A17 or A19 can be thinned: those are the steps the build plan's working rules and invariants rely on directly.
