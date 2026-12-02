# 12. Tech stack and working rules

What you will learn:

- What uv, `pyproject.toml` and `uv.lock` each do, and why the lock file carries a hash for every file
- How the project guards against bad packages: checking names before adding them, a cooling off date, a vulnerability audit, and pinned CI actions
- Why the code sits under `src/`, why PyTorch is a dependency group and not a dependency, and what keeps the package free of training code
- What each of the three CI jobs proves, and what none of them proves
- What ruff, mypy in strict mode and pytest each check in this repository
- Every tool in use today with its exact version, the tools the plan names that are not added yet, the commit rules, and how to run everything

Before this, read: [chapter 01](01-the-big-picture.md) (what is built and what is planned, and the map of the repository).

Checked against commit `b35f6d1` of the code repository on 2026-11-29. Paths are relative to the root of that repository. Every version number below was read from `uv.lock`, `pyproject.toml` or `.github/workflows/ci.yml` at that commit. Of those three files, only `pyproject.toml` has changed since the first version of this chapter (commit `0c7b942`), by two lines in the ruff settings (section 5.3).

---

## 1. uv, pyproject.toml and the lock file with hashes (CON-050)

### 1.1 The idea

A Python project depends on other people's packages. Three questions have to be answered somewhere:

1. **What does the project need?** "numpy, version 2.3 or newer." This is a wish list with ranges.
2. **What exactly gets installed?** "numpy 2.5.5, this file, with this fingerprint." This is a record with no ranges.
3. **Who turns the first into the second, and installs it?** A tool.

In this project the wish list is `pyproject.toml`, the record is `uv.lock`, and the tool is uv.

`pyproject.toml` is the standard file that describes a Python package: its name, version, licence, which Python versions it supports, what it depends on, and the settings of the tools that work on it. People edit it by hand.

uv is a command line tool that manages Python projects. It reads `pyproject.toml`, works out a set of package versions that satisfy every range at once (this is called resolving), writes the result to `uv.lock`, creates a private folder of installed packages for the project (a virtual environment, in `.venv/`), and runs commands inside it.

A lock file is the resolver's answer, written down. Nobody edits it by hand. Its value is that everyone who installs from it gets the same versions: the laptop and the CI machine. (The Colab notebook does not install from it. Section 1.4 says what that means.)

**Hashes.** A hash is a short fingerprint computed from the contents of a file. Change one byte of the file and the fingerprint changes completely. `uv.lock` stores a SHA-256 hash for every file it might download. When uv installs, it computes the hash of what it actually received and refuses the file if it does not match. So a version number says which release you asked for, and the hash proves you got the file that was there when the lock was written.

### 1.2 Why it matters here

Three machines have to agree. The plan trains on a MacBook and on Colab, and tests in CI on Linux (`PLAN.md`, section 2.1). A model trained with one PyTorch version and tested with another is a source of faults that are slow to find. For the laptop and CI the lock enforces that agreement. For Colab it does not (section 1.4).

The project also publishes its dependency list as part of what it is. The plan lists "the hashed lock and its CI checks" among the things that are never cut (section 2.4).

### 1.3 How this project does it

The wish list, in full, is short.

`pyproject.toml`:

```toml
dependencies = ["numpy>=2.3"]
...
[dependency-groups]
dev = ["pytest>=9.2", "ruff>=0.17", "mypy>=2.4"]
# Only needed to train the models. The installed tool never imports these.
train = ["torch>=2.14", "datasets>=5.2"]

[build-system]
requires = ["hatchling>=1.33"]
build-backend = "hatchling.build"
```

Every entry is a range: "this version or newer". Section 3 explains the two groups. The last block names hatchling as the build backend, which is the tool that turns the source folder into an installable package file (a wheel).

The record looks like this for one small package.

`uv.lock` (one entry of 63):

```toml
[[package]]
name = "iniconfig"
version = "2.3.1"
source = { registry = "https://pypi.org/simple" }
sdist = { url = "https://files.pythonhosted.org/packages/01/e1/2069291243c926a2ff1cd706c7f3eeb9b62144bf60f77c9fb9ff2fb26bd3/iniconfig-2.3.1.tar.gz", hash = "sha256:67f4b9c50da0dedf52af349e7749a80a9057a5031199791b906c3bb3ae878960", size = 21209, upload-time = "2026-10-06T22:48:38.076Z" }
wheels = [
    { url = "https://files.pythonhosted.org/packages/56/43/4ca9e49d27a1fcf6bece6f6aec0ea46bb9112489b93d4b688fb415457bdb/iniconfig-2.3.1-py3-none-any.whl", hash = "sha256:9121e2c1fdb355232495be3194c8dfe87ccc2d5dee45947b78e68f499790d7a7", size = 7552, upload-time = "2026-10-06T22:48:36.959Z" },
]
```

Read one line of it: an exact version (`2.3.1`), where it comes from (PyPI, the public Python package index), and for each downloadable file its address, its hash, its size and when it was uploaded. iniconfig is not in `pyproject.toml` at all. It is there because pytest needs it. A lock file records the whole tree, not only the packages you named.

Numbers from parsing `uv.lock` at this commit:

- 63 entries: the project itself and 62 packages from PyPI.
- 838 downloadable files across all platforms and Python versions, every one with a `sha256:` hash.
- One lock serves Python 3.12 and up on Linux, macOS and Windows. That is why a package such as numpy lists many files: one per platform and Python version.

How the ranges resolved:

| In `pyproject.toml` | In `uv.lock` |
|---|---|
| `numpy>=2.3` | 2.5.5 |
| `pytest>=9.2` | 9.2.0 |
| `ruff>=0.17` | 0.17.6 |
| `mypy>=2.4` | 2.4.1 |
| `torch>=2.14` | 2.15.0 |
| `datasets>=5.2` | 5.2.0 |

The commands, as the project uses them:

| Command | What it does |
|---|---|
| `uv sync` | Makes `.venv/` match the lock: the package itself, its dependencies and the `dev` group |
| `uv sync --group train` | The same, plus the `train` group |
| `uv sync --locked` | The same as `uv sync`, but fails instead of quietly rewriting `uv.lock` if the lock no longer matches `pyproject.toml`. CI uses this form |
| `uv run <command>` | Runs a command inside the project's environment |
| `uvx <tool>` | Runs a tool in a throwaway environment of its own, without adding it to the project |

One more small file belongs here: `.python-version` holds the single line `3.13`. uv reads it to pick the Python interpreter for development. The package itself supports more (`requires-python = ">=3.12"` in `pyproject.toml`), and CI tests 3.12, 3.13 and 3.14.

### 1.4 What goes wrong without it

- **No lock file:** `torch>=2.14` means whatever is newest on the day of install. The Mac, Colab and CI can each end up on a different version, and a result from one cannot be trusted on another.
- **A lock without hashes:** the version is fixed but the file is not. If the file behind a version were replaced, nothing would notice.
- **A lock that is not enforced:** someone edits `pyproject.toml`, forgets to update the lock, and installs something the lock never recorded. `uv sync --locked` in CI turns that into a failed job.

**One machine is outside the lock.** The Colab notebook, `notebooks/pretrain_colab.ipynb` (added in commit `b35f6d1`), does not use uv. It installs the package with `pip install -q -e . --no-deps`, and the notebook's own text gives the reason: Colab already has a PyTorch with GPU support, and `--no-deps` stops pip from replacing it. It then runs `pip install -q -U datasets`, which takes the newest release of that library on the day. So on Colab no version is fixed by `uv.lock`, no hash is checked, and the cooling off date of section 2 does not apply. What stands in for the lock there is weaker: the first cell prints the Python and PyTorch versions, and four test files are run before anything long starts. The notebook has not been run on Colab yet (GAP-020 in chapter 13), so which versions it meets there is not known.

Two limits, so the guarantee is not overstated:

- hatchling is not in `uv.lock` (there is no entry for it). uv's lock covers what the project installs, not the tool that builds it, so the build backend is resolved from the range `hatchling>=1.33` when the package is built.
- pip-audit, used in CI, is run with `uvx` and pinned by version only (section 2.3).

## 2. Supply chain care (CON-051)

### 2.1 The idea

Installing a package means running a stranger's code on your machine with your permissions. The route that code travels to you, from its author through a package index into your install, is called the supply chain. It can be attacked at several points, and the project uses a different defence at each.

| Risk | In plain words | Defence here |
|---|---|---|
| A wrong name | You install a package whose name is close to the real one, or a name that an AI assistant made up and an attacker then registered. The first is called typosquatting, the second slopsquatting | Each name is checked before it is added |
| A bad fresh release | A real package publishes a broken or hijacked version. These are usually noticed and withdrawn within days | Nothing newer than a fixed date is resolved (`exclude-newer`) |
| A swapped file | The file behind a version is replaced | Hashes in the lock (section 1) |
| A known hole | A version you use has a published security flaw | `pip-audit` in CI |
| A moved CI action | A third party step in the CI workflow is changed under a tag you trusted | Actions are pinned to commit hashes |

### 2.2 Why it matters here

The plan intends the tool to be installed by other people and pointed at their private data. A compromised dependency would run on their machines. Also, the training group pulls in a lot: by walking the dependency lists in `uv.lock`, the runtime needs 1 package (numpy), the dev tools come to 13 packages, and everything else in the lock is there for PyTorch and the dataset loader. Most of the exposure is on the training side, which is one more reason it is kept out of the installed package (section 3).

### 2.3 How this project does it

**Checking names before adding them.** The plan (section 3) says: "Every name was checked with slopsquatting-guard. All came back OK except uvicorn 0.55.0 (REVIEW, one day old), so 0.54.0 is used until it ages." slopsquatting-guard is the owner's own tool. **It is not in this repository**, so nothing here shows what it checks or how. From the plan's sentence it gives a verdict per package (OK or REVIEW) and takes the age of a release into account. Beyond that its checks are not verified here. Because it lives outside the repository, CI cannot run it. Chapter 13 ([13-bugs-and-known-gaps.md](13-bugs-and-known-gaps.md)) records that as GAP-008.

**A cooling off date.**

`pyproject.toml`:

```toml
[tool.uv]
# Nothing published in the last few days gets resolved. A bad release of a
# real package is usually caught and pulled inside that window.
exclude-newer = "2026-11-26T00:00:00Z"
```

`exclude-newer` tells uv's resolver to behave as if nothing uploaded after that moment exists. The lock was written on 29 November with a cut off of 26 November, so every locked file had been public for at least three days. The same value is recorded inside `uv.lock` under `[options]`. A check for this chapter: the newest `upload-time` among all 838 files in the lock is 2026-11-23.

This is the machine version of what the plan did by hand for uvicorn. It has a cost: the date is fixed text. A security fix released tomorrow will not be picked up until someone moves the date forward and locks again.

**A vulnerability audit.**

`.github/workflows/ci.yml`, job `audit`:

```yaml
      - name: Check locked packages for known vulnerabilities
        run: |
          uv export --locked --all-groups --no-emit-project -o requirements-audit.txt
          uvx pip-audit==2.10.1 --require-hashes --disable-pip -r requirements-audit.txt
```

The first command writes the lock out as a plain requirements file: every package in every group, with its hashes, leaving out the project itself. The second runs pip-audit over that file. pip-audit looks each pinned version up in a database of published security advisories and fails if any match. `--require-hashes` insists that every line carries a hash, and `--disable-pip` tells it to audit exactly the listed versions instead of resolving anything itself.

Note what pip-audit is not: it finds known flaws in honest packages. It does not detect a malicious package nobody has reported yet. That is what the name check and the cooling off date are for.

pip-audit itself is fetched by `uvx` at version 2.10.1. It is pinned by version, not through the lock file, so its own dependencies are resolved when the job runs.

**Actions pinned to commit hashes.**

`.github/workflows/ci.yml`:

```yaml
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: astral-sh/setup-uv@1db35dd8eee11c5894872e0b383ae6c406cf738d # v10.4.0
        with:
          version: "0.13.10"
```

A CI workflow runs steps written by other people (here: check out the code, install uv). The usual way to name one is by tag, such as `@v7`. A tag is a label that its owner can move to different code at any time. A 40 character commit hash names one exact state of the code and cannot be moved. The comment after each hash says which release it corresponds to, for human readers. That the hashes really are those releases is not verified here.

Three more lines in the same file limit what a compromised step could do: `persist-credentials: false` stops the checkout step leaving a GitHub token on disk for later steps, `permissions: contents: read` at the top gives the whole workflow read only access to the repository, and uv itself is pinned to `0.13.10`.

### 2.4 What goes wrong without it

Each defence answers a failure you can picture:

- A mistyped or invented package name in `pyproject.toml` installs an attacker's code on the first `uv sync`.
- A dependency publishes a hijacked release on the morning the lock is regenerated, and it is locked with a perfectly valid hash. Hashes prove the file did not change after locking. They say nothing about whether it was good at the time.
- An action referenced by tag is re-pointed, and the next push runs new code with access to the repository.

And one honest gap: of the five defences, the name check is the only one that depends on a person remembering to do it.

A second gap arrived with the Colab notebook. Three of the five defences (the cooling off date, the hashes and the audit) work through `uv.lock`, and the notebook installs with pip and without the lock (section 1.4). The packages a Colab run uses are protected by none of the three.

## 3. The src layout and dependency groups (CON-052)

### 3.1 The idea

**The src layout.** The package's code does not sit at the top of the repository. It sits one level down, in `src/sentext/`. The reason is subtle. If the folder `sentext/` were at the top, then running Python from the repository root would import it straight from the working folder, whether or not the package was installed properly. Tests would pass even if the built package were missing a file. With `src/`, the only way to import `sentext` is to install it (uv installs it in "editable" mode, which points at the source), so tests exercise the package the way a user's machine will.

**Runtime dependencies against dependency groups.** There are two kinds of "this project needs package X":

- **A dependency** is needed by everyone who installs the package. It is published with the package, and installers fetch it automatically.
- **A dependency group** is a named list that only people working on the repository use. It is never published. A user who installs the package never hears of it.

(There is a third kind, an optional extra, which is published but only installed on request. The plan intends one for the web demo. It is not added yet.)

### 3.2 Why it matters here

This is where "train everything from scratch" (chapter 01) could have gone badly wrong. Training needs PyTorch. If PyTorch were a dependency, every user who only wants a report on a CSV file would download it.

The sizes, from the `size` fields in `uv.lock` for Python 3.13:

| Package | Download size |
|---|---|
| numpy 2.5.5 | 5.5 MB to 17.1 MB, depending on the platform |
| torch 2.15.0, Linux x86_64 | 539.2 MB |
| torch 2.15.0, macOS on Apple silicon | 138.6 MB |

On Linux, torch also brings NVIDIA's GPU libraries as separate packages, several of them hundreds of megabytes each (for example `nvidia-cudnn-cu13` at 519.2 MB).

So the rule is: **training needs PyTorch, the installed tool must not.** Training happens once, in this repository. Users get the trained numbers, not the machinery that produced them. The plan's target for the finished tool is 4 runtime dependencies and about 46 MB installed on Linux (`PLAN.md`, section 3). Today there is 1.

### 3.3 How this project does it

The two top level code folders have different jobs:

| Folder | Role | Installed for users? | May import |
|---|---|---|---|
| `src/sentext/` | The package | Yes | The standard library and the runtime dependencies (numpy is the only one today) |
| `training/` | Everything that produces the models | No | The package, PyTorch, datasets |

The dependency side of that is in the `pyproject.toml` excerpt in section 1.3: `dependencies` holds numpy alone, and `torch` sits in the `train` group under the comment "Only needed to train the models. The installed tool never imports these."

The packaging side is one line.

`pyproject.toml`:

```toml
[tool.hatch.build.targets.wheel]
packages = ["src/sentext"]
```

Only `src/sentext` goes into the wheel. `training/` and `tests/` are not in it. So even by accident, an installed copy of the package could not import training code: the files would not be there.

The direction of imports is one way. `training/` imports the package:

`training/bpe_train.py`:

```python
from sentext.bpe import SPECIAL_TOKENS, Tokenizer, split_words, word_to_symbols
```

This is deliberate sharing, not only convenience. The trainer that learns the vocabulary and the encoder that the installed tool will use both call the same `split_words`, so, as the docstring of `src/sentext/bpe.py` puts it, "the two can never disagree about what a word is". The plan states the principle: "One tokenizer and one TF-IDF featuriser, used by both training and the installed tool, so they cannot drift apart" (section 4).

In the other direction there is nothing. At this commit the package's only module with imports, `src/sentext/bpe.py`, imports `itertools`, `json`, `re`, `unicodedata` and `pathlib`: all from the standard library.

Inside `training/` there is one more careful import, for a similar reason.

`training/data.py`, function `load`:

```python
def load(dataset: HubDataset, split: str):
    from datasets import load_dataset

    return load_dataset(dataset.repo, dataset.config, split=split, revision=dataset.revision)
```

The `datasets` library is imported inside the function, not at the top of the file. So `training/data.py` can be imported, and its pure text functions tested, on a machine that has only the `dev` group installed. That is what lets `tests/test_data.py` run in the CI job that has no training packages.

**What enforces the rule today.** There is no dedicated check yet (see the note in section 10). Three things protect it indirectly:

1. The main CI job installs without the `train` group. If a package module imported torch, any test that imports that module would fail there with an import error.
2. mypy checks `src` in the same job, where torch is not installed.
3. The wheel does not contain `training/`.

These catch the mistake only for modules that a test imports or mypy reads, and only once the bad import exists.

### 3.4 What goes wrong without it

- **Torch as a dependency:** every install downloads hundreds of megabytes that the tool never uses, and the claim of a small local tool is gone.
- **The package importing from `training/`:** it works on the developer's machine, where the repository is the working folder, and fails with `ModuleNotFoundError` for every real user, because `training/` is not in the wheel.
- **No src layout:** a file missing from the built package goes unnoticed, because tests import the folder in front of them instead of the installed package.
- **Two copies of the text splitting code:** the vocabulary is learned on one definition of a word and applied with another. Nothing crashes. The model just sees token sequences it was never trained on.

## 4. Continuous integration (CON-053)

### 4.1 The idea

Continuous integration (CI) means a fresh machine, owned by nobody on the project, checks out the code after every change and runs the checks from nothing. It answers one question that a developer's own laptop cannot: does this work on a clean machine, from only what is in the repository? Here the service is GitHub Actions, and the instructions are one file.

### 4.2 Why it matters here

The project's work is pushed straight to `main` (section 8). CI is the only automatic check between a commit and everyone who clones the repository. It also holds the supply chain rules of section 2 in place: they are enforced by a machine at every push, not by memory.

### 4.3 How this project does it

The file is `.github/workflows/ci.yml`. It starts with when to run and with what rights.

`.github/workflows/ci.yml`:

```yaml
on:
  push:
    branches: [main]
  pull_request:

permissions:
  contents: read

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true
```

It runs on every push to `main` and on every pull request, with read only access. The `concurrency` block says: if a newer run starts for the same branch, cancel the older one. That saves time, with one side effect covered in section 8.

Then come three jobs, which run side by side on separate machines.

**Job 1, `test`: the package is sound on every supported Python.**

`.github/workflows/ci.yml`, job `test`:

```yaml
    strategy:
      fail-fast: false
      matrix:
        python: ["3.12", "3.13", "3.14"]
```

`matrix` runs the whole job three times, once per Python version. `fail-fast: false` lets all three finish even if one fails, so one run shows every broken version.

`.github/workflows/ci.yml`, job `test`, its last five steps:

```yaml
      # --locked fails the job if uv.lock is out of step with pyproject.toml,
      # so nothing gets installed that is not in the lock with its hash.
      # The extras are small and let the tests of the demo and of the
      # encoder runtime run here too.
      - run: uv sync --locked --extra web --extra encoder
      - run: uv run ruff check .
      - run: uv run ruff format --check .
      - run: uv run mypy
      - run: uv run pytest
```

Five steps, each a separate proof:

| Step | Proves |
|---|---|
| `uv sync --locked` | The lock matches `pyproject.toml`, and the environment installs from it with hashes |
| `uv run ruff check .` | No lint errors anywhere in the repository |
| `uv run ruff format --check .` | Every file is formatted the standard way |
| `uv run mypy` | The package passes strict type checking |
| `uv run pytest` | The tests that need no PyTorch pass |

This job installs the `dev` group only, so PyTorch is absent. The four test files that need it (`tests/test_encoder.py`, `tests/test_pretrain.py`, `tests/test_probe.py` and `tests/test_rtd.py`) skip themselves with one line at the top.

`tests/test_encoder.py`:

```python
import pytest

torch = pytest.importorskip("torch")
```

`importorskip` means: import this, and if it is not installed, skip the whole file instead of failing. A run for this chapter at commit `b35f6d1` with torch and datasets blocked from import gave 31 tests passed and 4 files skipped, which is what this job sees.

**Job 2, `train-tests`: the model and the training loop work.**

`.github/workflows/ci.yml`, job `train-tests`:

```yaml
  # The tests for the model and the training loop need PyTorch, which is a
  # large download, so they run once instead of on every Python version.
  train-tests:
    runs-on: ubuntu-latest
    steps:
      ...
      - run: uv sync --locked --group train --extra web --extra encoder
      - run: uv run pytest
```

It installs the `train` group too and runs the full suite once, on Python 3.13. With torch present nothing skips (75 tests when this was first counted with `pytest --collect-only`; the suite has grown a good deal since, with the profiler, the web demo, joint training and export). That includes the tests chapter 04 relies on: the model can memorise one batch, a resumed run ends with identical weights, padding does not leak. It also includes the 15 tests of the second pretraining method in `tests/test_rtd.py`, which starts with the same `importorskip` line and would be skipped in job 1 just as silently.

**Job 3, `audit`: no locked package has a known vulnerability.** Its two commands are shown in section 2.3.

What the three jobs prove together, and what they do not:

| Proven on every push | Not proven by CI |
|---|---|
| The lock is in step and installs with hashes | Anything on a GPU. The runners are CPU only, so the Apple GPU path and half precision on NVIDIA are untested (GAP-002 in chapter 13) |
| Lint, format and strict types on Python 3.12, 3.13 and 3.14 | The model code on Python 3.12 or 3.14: `train-tests` runs on 3.13 only |
| The tests that need no PyTorch, on three Python versions | PyTorch 2.14: the lock pins 2.15.0 (section 10) |
| Every test, with PyTorch, on Python 3.13 on Linux (252 at commit `4a142e0`) | macOS or Windows: every job runs on `ubuntu-latest` |
| No known vulnerability in any locked version on the day of the run | That package names are trustworthy (section 2.3), or that a long training run gives a good model |
| | The Colab notebook. No job opens it, lints it or runs it (section 5.3) |

The same commands were run locally for this chapter at commit `b35f6d1`, in an environment with the train group on Python 3.13: `ruff check` reported no errors, `ruff format --check` reported 18 files already formatted, `mypy` reported no issues in 2 source files, and `pytest` passed 75 tests. The results of the hosted CI runs were not checked for this chapter. Chapter 13 discusses them under GAP-009.

**A second workflow publishes the sample report.** `.github/workflows/pages.yml` runs when the package or the lock file changes. It installs the plain package with `uv sync --locked --no-dev`, runs `sentext profile` on the packaged sample file, and deploys the resulting page to GitHub Pages. Publishing needs Pages switched on in the repository settings, which only the owner can do, so the workflow first asks GitHub whether it is. If not, it stops after building the report and prints a notice, and the run stays green. At commit `4a142e0` that is the state: built, not published (GAP-032 in [chapter 13](13-bugs-and-known-gaps.md)). Even unpublished it is a useful check: it is the only job that runs the command line tool from an install with no extras at all.

### 4.4 What goes wrong without it

The fault CI was added to catch here is written in the history. The second CI commit, `c9dd596`, says in its message: "The model and training tests were being skipped in CI because the main job does not install torch. They now run in their own job on 3.13." Before that commit, CI was green while running none of the model tests, because `importorskip` quietly skipped them. A green tick only means "the tests that ran passed". Job 2 exists so that the ones that matter most do run.

## 5. ruff, mypy in strict mode and pytest (CON-054)

### 5.1 The idea

Three tools read the code for three different kinds of mistake.

- **A linter** reads code without running it and flags patterns that are usually bugs or bad habits: an unused import, a variable that is never defined, a comparison that is always true. **A formatter** rewrites code into one standard layout so that differences between versions show changes in meaning, not in spacing. ruff does both.
- **A type checker** also reads without running. It follows the declared types through the code (this function takes a `str` and returns a `list[int]`) and reports every place where the pieces do not fit. mypy does this. **Strict mode** means it accepts no gaps: every function must declare its types.
- **A test runner** actually runs the code on examples and compares the results with what was expected. pytest does this.

Each finds things the others cannot. A linter will not notice that a function returns the wrong number. A test will not notice an unused import. A type checker will not notice that a correctly typed function computes the wrong average.

### 5.2 Why it matters here

The plan's architecture is many small modules with plain data passed between them (`PLAN.md`, section 4). Types are what keep such pieces fitting together as they are added one a day. And the kinds of fault this project is most exposed to are silent ones: padding leaking into a vector, a resumed run drifting from the original. Only tests catch those.

### 5.3 How this project does it

All three are configured in one place.

`pyproject.toml`:

```toml
[tool.ruff]
line-length = 100
target-version = "py312"
src = ["src", "tests", "."]
# Notebook cells are mostly shell commands, which cannot be wrapped at 100 columns.
extend-exclude = ["notebooks"]

[tool.ruff.lint]
select = ["E", "F", "W", "I", "UP", "B", "SIM", "RUF"]

[tool.mypy]
strict = true
files = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
addopts = "-q"
```

**ruff** (0.17.6). Lines may be up to 100 characters, and the code may use any syntax available in Python 3.12. The `select` list switches on eight families of rules:

| Code | Family | Catches, for example |
|---|---|---|
| `E`, `W` | Style errors and warnings | Bad whitespace, a line that is too long |
| `F` | Logic slips | An unused import, an undefined name |
| `I` | Import order | Imports not sorted into the standard order |
| `UP` | Outdated syntax | An old way of writing something that Python 3.12 does better |
| `B` | Likely bugs | A mutable default argument, a `zip` without `strict=` |
| `SIM` | Needless complexity | An `if` that can be one expression |
| `RUF` | ruff's own rules | Assorted checks |

ruff runs over the package, `training/` and `tests/` (`ruff check .`). One folder is left out on purpose.

**The notebooks folder is excluded.** ruff can read notebooks as well as plain Python files, and it skips some folders by default, such as `.venv` and `.git`. `extend-exclude = ["notebooks"]` adds one more folder to that list. Since commit `b35f6d1` it holds one file, `notebooks/pretrain_colab.ipynb`, which runs the second pretraining method on Colab ([chapter 07](07-pretraining.md), section 16).

Why exclude it: the comment in `pyproject.toml` gives the reason. A notebook cell can hold a shell command, written with a `!` in front, and a long command line cannot be broken to fit 100 columns the way Python code can. Checked for this chapter by pointing ruff at the notebook with the same line length and the same rule families: it reports exactly two problems, both "line too long", and both on shell commands (the test command at 101 columns and the training command at 122). The formatter has no complaint about the file.

What it costs: an exclusion is by folder, not by rule. The Python in the notebook's cells (a little, mostly paths and file copies) is now read by no tool at all. ruff skips it, mypy reads only `src`, and no test opens the file. The only check left for it is running it, and it has not been run on Colab yet (GAP-020 in chapter 13). A narrower setting, such as switching off only the line length rule for that folder, would have kept the other rule families. That is an observation about the choice, not something the project's documents discuss.

Run for this chapter: `ruff check --show-files .` lists 15 Python files and `pyproject.toml`, and nothing under `notebooks/`.

**mypy** (2.4.1), strict. The key line is `files = ["src"]`. mypy checks the package and nothing else. At this commit that is 2 source files, `src/sentext/__init__.py` and `src/sentext/bpe.py`. The training code and the tests are not type checked. You can see the difference in the code itself: every function in `src/sentext/bpe.py` declares what it returns, while `load` in `training/data.py` (shown in section 3.3) has no return type, which strict mode would reject if it looked there.

The empty file `src/sentext/py.typed` is the other half of this. It is a marker that tells type checkers on a user's machine that the package ships its own type information, so the user's code gets checked against it.

**pytest** (9.2.0). Tests live in `tests/`. `pythonpath = ["."]` puts the repository root on the import path, which is what lets a test write `from training.encoder import ...` although `training/` is not an installed package. `-q` keeps the output short.

The 75 tests by file (from `pytest --collect-only` at commit `b35f6d1`):

| File | Tests | Needs PyTorch |
|---|---|---|
| `tests/test_bpe.py` | 26 | No |
| `tests/test_data.py` | 4 | No |
| `tests/test_package.py` | 1 | No |
| `tests/test_encoder.py` | 11 | Yes |
| `tests/test_pretrain.py` | 13 | Yes |
| `tests/test_probe.py` | 5 | Yes |
| `tests/test_rtd.py` | 15 | Yes |

That is 18 more than at commit `0c7b942`: 15 in the new file, 2 more in `tests/test_pretrain.py` (one test was replaced and two added) and 1 more in `tests/test_encoder.py`.

The tests use five techniques worth recognising, because later chapters lean on them:

1. **A slow, obvious version as the referee.** The fast tokenizer trainer is checked against a naive one on the same input (`test_fast_trainer_matches_naive_trainer`, chapter 05). The fast attention is checked against the hand written one (chapter 06).
2. **Invariants.** A statement that must hold whatever the input: a text's vectors do not depend on its batch (chapter 04, section 8).
3. **A tiny end to end run.** A small model on a toy corpus must actually learn (`test_training_learns_the_pattern`, chapter 07).
4. **Do it twice and compare.** A resumed run against an uninterrupted one, bit for bit (chapter 04, section 11).
5. **Swap one part for a stand in.** pytest's `monkeypatch` replaces a function for the length of one test. `tests/test_rtd.py` uses it to replace the function that draws replacement tokens, once with one that always returns the right answer and once with one that returns random tokens, so that the part under test is the only thing that varies (chapter 07, sections 13 and 15).

A sixth habit is not in the test files but in the history: a test is only trusted once it has been seen to fail. Commit `866970a` replaced a test that could not fail, and its message records that the new one does fail when the code is broken by hand (BUG-004 in chapter 13).

### 5.4 What goes wrong without it

- Without the formatter, every change carries layout noise and real changes are harder to see in history.
- Without strict types on the package, a function that sometimes returns `None` gets used as if it never does, and the failure shows up in a user's run.
- Without tests, the silent faults stay silent.

One limit to keep in mind: because mypy reads only `src`, a type mistake in `training/` is caught only if a test happens to run that line.

## 6. Every tool and library in use today

This table lists what is named in `pyproject.toml`, what `uv.lock` pins for those names, and the tools the CI file brings in. Everything is free to use. "Cost" means complexity, size and lock in.

| Tool | Version | What it does | Why it was chosen | What else was considered (per the plan) | Cost |
|---|---|---|---|---|---|
| Python | 3.13 for development (`.python-version`). Supported: 3.12 and up (`pyproject.toml`). CI tests 3.12, 3.13, 3.14 | The language | The plan: 3.13 "because Colab runs 3.13" (section 3) | None named | Three versions to keep working |
| uv | 0.13.10 (pinned in the CI file) | Resolves, locks, installs, runs | The plan lists it under tooling without a stated reason. In practice it is the one tool that creates the environment, writes the hashed lock and enforces it in CI | None named | The lock format belongs to uv. `uv export` writes a standard requirements file as a way out |
| hatchling | 1.33 or newer (`pyproject.toml`). Not in the lock | Builds the wheel | Listed under tooling in the plan, no stated reason | None named | Not pinned by hash (section 1.4) |
| numpy | 2.5.5 | Arrays and arithmetic. The only runtime dependency | The installed tool is planned to do its own maths in numpy: TF-IDF, baseline prediction, k-means (plan, section 4) | pandas, dropped for the standard library's `csv` and `json`. scikit-learn at runtime, dropped because "k-means is about 40 lines of numpy" (section 3) | 5.5 to 17.1 MB download. More code to write and test than with ready made libraries |
| pytest | 9.2.0 | Runs the tests | Plan's dev group, no stated reason | None named | Small |
| ruff | 0.17.6 | Lints and formats | Plan's dev group, no stated reason | None named | Small. One tool where there are often two or three |
| mypy | 2.4.1 | Type checks the package, strict | Plan's dev group, no stated reason | None named | Every package function needs full type hints |
| torch (PyTorch) | 2.15.0 | Tensors, gradients, the encoder and its training | The plan's training group. The plan wants training code to run on 2.14, which it gives as Colab's version, and on 2.15 (section 3) | None named | 539.2 MB on Linux x86_64 plus GPU libraries, 138.6 MB on an Apple silicon Mac. Kept out of the installed tool by being a group |
| datasets | 5.2.0 | Downloads the public datasets from the Hugging Face Hub at pinned revisions | Plan's training group, no stated reason | None named | Needs network access when the corpus is built. Depends, directly or through others, on 25 packages in the lock, pandas and pyarrow among them |
| pip-audit | 2.10.1 (pinned in the CI file, run with `uvx`) | Checks locked versions against published vulnerabilities | Plan's supply chain rules (section 3) | Used alongside slopsquatting-guard, not instead of it | Not in the lock. Finds known flaws only |
| GitHub Actions | `actions/checkout` and `astral-sh/setup-uv`, each pinned to a commit hash (comments say v7.0.1 and v10.4.0) | Runs CI | The repository is hosted on GitHub, and the plan's supply chain rules are written for its CI (section 3) | None named | Tied to GitHub. Action hashes must be updated by hand. The price of CI minutes is not stated in the project's documents |

Standard library modules do work that the plan first gave to third party packages: `argparse` for the command lines of the training scripts (the plan dropped typer), `dataclasses` for configuration objects such as `EncoderConfig` and `TrainConfig` (the plan dropped pydantic as a direct dependency), and `json` for the tokenizer file.

Some packages are in `uv.lock` only because something else needs them, and three are worth knowing about because the plan mentions them in another role:

| In the lock | Version | Why it is there | What the plan says about it |
|---|---|---|---|
| pandas | 3.1.1 | `datasets` depends on it | Dropped as a dependency of the tool. It is in the training environment only |
| jinja2 | 3.1.6 | `torch` depends on it | Planned as a runtime dependency for the HTML report. Not added as one yet |
| httpx2 | 2.16.2 | `huggingface-hub` depends on it | Planned for the dev group, for testing the web app. Not added as one yet |

## 7. Tools the plan names that are not added yet

None of these is in `pyproject.toml`. Versions in this table are the "latest on 2026-11-29" figures from `PLAN.md`, section 3. They are the plan's, not the lock's. One row is no longer "not added": the Colab notebook now exists, and its row says what state it is in.

| Tool | Planned role | Planned as | Plan's version | Status |
|---|---|---|---|---|
| onnxruntime | Runs the exported encoder inside the installed tool | Runtime dependency | 1.32.0 | Not added. No export code exists |
| jinja2 | A template library. The plan's layout has a report template, so it is expected to fill the HTML report | Runtime dependency | 3.1.6 | Not added as a dependency (in the lock through torch) |
| rich | A library for formatted terminal output. Its exact role is not stated in the plan | Runtime dependency | 15.0.0 | Not added |
| fastapi | The demo web app | Optional extra `web` | 0.165.0 | Not added |
| uvicorn | The server that runs the web app | Optional extra `web` | 0.54.0, until 0.55.0 has aged | Not added |
| scikit-learn | Classical models. Its exact role is not stated in the plan, which only rules it out at runtime | Training group | 1.9.1 | Not added. No baseline code exists |
| matplotlib | A plotting library. Its exact role is not stated in the plan | Training group | 3.11.2 | Not added |
| onnx, onnxscript | Exporting the encoder to the ONNX file format | Training group | 1.23.2, 0.7.2 | Not added. No export code exists |
| httpx2 | What the FastAPI test client imports | Dev group | 2.16.2 | Not added as a dev dependency (in the lock through huggingface-hub) |
| pip-audit | Vulnerability audit | Dev group | 2.10.1 | In use, but through `uvx` in CI, not as a dev group member |
| slopsquatting-guard | Audit of the lock in CI | CI step | Not given | Not in the repository, not in CI (GAP-008) |
| Dockerfile | Container for the demo | Repository file | | Not written |
| Render | Hosts the live demo, free tier | Service | | Not set up |
| GitHub Pages | Hosts the sample report | Service | | Not set up |
| Colab notebook | Run B on a free GPU | A notebook under `notebooks/` | | Written: `notebooks/pretrain_colab.ipynb`, commit `b35f6d1`. Not yet run on Colab (GAP-020 in chapter 13). It adds no package to `pyproject.toml` and installs with pip, outside the lock (section 1.4) |
| PyPI trusted publishing | Releases without a stored token | Release workflow | | Not written |

Dropped by the plan after review and not expected to appear: pandas, typer, pydantic as a direct dependency, scikit-learn at runtime, python-multipart, httpx (section 3).

## 8. Commit rules

The rules the project follows for its history, from `PLAN.md` section 10 and from the history itself:

1. **Short plain messages.** The subject line says what changed in ordinary words. A body, when there is one, says why and what to expect.
2. **One topic per commit.** Each commit is one piece of work that stands alone.
3. **Pushed to `main`.** Finished work goes to `main` directly, and the CI run on `main` is the check (section 4).
4. **Dates are never edited.** A commit carries the time the work was finished.
5. **Bugs get their own commits.** A bug is fixed in a commit of its own and written up in chapter 13 with the commit and the evidence.
6. **No em or en dashes in anything a person wrote for the repository.** A search of every tracked file at this commit found the two characters in one place only: `src/sentext/assets/models/tokenizer.json`, where each is an entry of the learned vocabulary, because the training text contains them. No source file, document, notebook or commit message has one.

The rebuild's history so far, from `git log --oneline` (newest first):

```text
b35f6d1 Add the Colab notebook for replaced token detection
d331a8f Add replaced token detection as a second pretraining method
b18bb3a Tie checkpoints and the encoded corpus to their tokenizer and settings
36356f7 Correct two comments that claimed more than was measured
866970a Fix a test that could not fail: validation leak into training batches
0c7b942 Add the training runbook
7c35055 Add a linear probe to check that pretraining is working
c9dd596 Run the PyTorch tests in CI and tidy two things for the Mac
c594e9e Train the 16,000 token vocabulary and drop control characters
2fc8330 Add masked language model pretraining
fb807f9 Add the corpus builder and the dataset list
293b592 Add the transformer encoder
303a2af Add the BPE tokenizer: encoder in the package, trainer under training/
f491e83 Add CI: lint, types and tests on Python 3.12 to 3.14, plus a dependency audit
a57d9cd Start the sentext package: pyproject, lock file, lint and type checks
879987e Remove the prototype and fix .gitignore before the rebuild
```

Reading the list top to bottom in reverse is a fair summary of chapter 01's "what is built". That is the point of rule 1 and rule 2: the history doubles as a table of contents.

The five newest lines show rule 5 at work. Three of them fix something and nothing else: a test (`866970a`), two comments (`36356f7`), and the missing link between a checkpoint and its tokenizer (`b18bb3a`). Chapter 13 tells them as BUG-004, BUG-005 and BUG-007.

Three honest notes on how well the rules hold:

- `c9dd596` carries three changes: a new CI job, the half precision switch, and the GoEmotions label groupings. Its message lists all three, but it is not one topic.
- `b35f6d1` adds the notebook and its runbook section, and also a new command line option of the trainer (`--checkpoint-every`) and the ruff exclusion. Its message names the first three. They belong together, since the notebook uses the option, but it is more than a notebook.
- Rule 3 interacts with the `concurrency` setting in CI (section 4.3). Two pushes close together cancel the first one's CI run. Chapter 13 records a case of this as GAP-009. The practical habit: wait for the run to finish before pushing again.

Why these rules, in terms of what they protect: a history of small, plainly named commits lets the owner study one piece at a time, lets a bug be traced to the commit that introduced it, and lets any single change be undone without unpicking others.

## 9. How to run everything

All commands are from `README.md` and `RUNBOOK.md`, run from the repository root. You need uv and git.

**What you cannot run yet:** the tool itself. There is no `sentext` command at this commit (chapter 01, section 2.3).

### 9.1 Set up and check (from README.md)

```bash
uv sync
```

Creates `.venv/` and installs the package, numpy and the `dev` group.

```bash
uv run pytest
```

Runs the tests. With only the `dev` group, the four PyTorch test files skip.

```bash
uv run ruff check . && uv run mypy
```

Lints the repository and type checks the package.

CI runs slightly more than `README.md` lists. To repeat its `test` job exactly, use `uv sync --locked` in place of `uv sync` and add:

```bash
uv run ruff format --check .
```

### 9.2 Everything, including the model tests (from RUNBOOK.md, section 1)

```bash
uv sync --group train
```

```bash
uv run pytest
```

Now all 75 tests run. On the 4 CPU machine used for this chapter the suite took about 54 seconds at commit `b35f6d1` (about 35 seconds at `0c7b942`, with 57 tests). `RUNBOOK.md` asks for this before any long run: "All tests should pass before anything long is started."

`RUNBOOK.md` gives the clone address as `https://github.com/I-can-do-everything/SenText.git` (see section 10 on the name).

### 9.3 Training, step by step (from RUNBOOK.md, sections 2 to 7)

`RUNBOOK.md` says you need about 8 GB of free disk. Every step can be interrupted and run again.

| Step | Command | What it does (per `RUNBOOK.md`) |
|---|---|---|
| Check the datasets | `uv run python -m training.data check` | Loads a few rows of every dataset |
| Build the corpus | `uv run python -m training.data corpus` | Writes `data/corpus.txt`, about 4 minutes, 1.6 GB |
| Encode it | `uv run python -m training.data encode` | Writes `data/corpus.bin`, 0.7 GB. Expect 3,642,325 documents and 367,018,284 tokens. (The code writes two small files next to it, which the runbook does not name: `data/corpus.offsets.npy` and `data/corpus.meta.json`. Training refuses to start without the second, see chapter 07, section 8) |
| Measure speed | `PYTORCH_ENABLE_MPS_FALLBACK=1 uv run python -m training.pretrain benchmark --objective mlm` | Prints tokens per second and how many steps fit in 3.5, 9, 18 and 24 hours |
| Pretrain, masked language model | `PYTORCH_ENABLE_MPS_FALLBACK=1 caffeinate -i uv run python -m training.pretrain train --objective mlm --steps 100000` | The long run. Checkpoints and the log go to `runs/mlm/`. Logs every 50 steps, evaluates every 1,000, saves every 500. Replace 100000 with the step count chosen from the benchmark |
| Pretrain a second way, replaced token detection | On Colab: open `notebooks/pretrain_colab.ipynb`, set the runtime to a T4 GPU, run the cells from the top. Anywhere else: `PYTORCH_ENABLE_MPS_FALLBACK=1 uv run python -m training.pretrain train --objective rtd --steps 100000` | The second method on the same data and the same encoder shape. The notebook keeps the checkpoints and the encoded corpus on Google Drive. Watch `f1` in the log, not accuracy. Not yet run on Colab |
| Probe | `PYTORCH_ENABLE_MPS_FALLBACK=1 uv run python -m training.probe runs/mlm/last.pt` | Prints PASS when the pretrained encoder is clearly better than an untrained one on both tasks |
| Keep the logs | `mkdir -p benchmarks/logs && cp runs/mlm/log.jsonl benchmarks/logs/mlm.jsonl && cp runs/mlm/probe_step*.json benchmarks/logs/` | Copies the small log files to where git will track them |

Notes on the two unfamiliar parts of those commands, both from `RUNBOOK.md`:

- `PYTORCH_ENABLE_MPS_FALLBACK=1` matters only on a Mac that trains on its Apple GPU. If the GPU backend lacks an operation, PyTorch runs that one on the CPU instead of stopping. On macOS older than 15 the scripts train on the CPU anyway (BUG-009 in [chapter 13](13-bugs-and-known-gaps.md)) and the variable does nothing.
- `caffeinate -i` is a macOS command that keeps the machine awake while the command after it runs. Leave it out on Linux.

The tokenizer does not need training again unless the corpus or the text splitting changes. The command for that is in `RUNBOOK.md`, section 2.

Checkpoints stay on the machine that made them: `.gitignore` excludes `data/`, `runs/`, `checkpoints/` and every `*.pt` file. No `benchmarks/` folder exists in the repository yet, because no long run has been recorded.

One caution that is not from the project's documents and is not verified here: `uv sync` without `--group train` is expected to remove the training packages from `.venv/` again, since it makes the environment match exactly what was asked for. If the model tests start skipping, run `uv sync --group train` again.

## 10. Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` (section 4) says of the rule that the package never imports torch, scikit-learn or anything in `training/`: "A lint rule and a test enforce it." Neither exists. The ruff configuration in `pyproject.toml` selects no import banning rule, and no test checks the package's imports. The rule holds today because `src/sentext/bpe.py` imports only the standard library, with the indirect protection described in section 3.3.

> **Docs and code differ.** `PLAN.md` (section 3) says CI "audits the lock with slopsquatting-guard and pip-audit". The CI file runs pip-audit only. slopsquatting-guard is not in the repository (GAP-008 in chapter 13).

> **Docs and code differ.** `PLAN.md` (section 3) lists the dev group as pytest, ruff, mypy, httpx2 and pip-audit. `pyproject.toml` has pytest, ruff and mypy. pip-audit is run through `uvx` in CI. httpx2 has no use yet, because there is no web app to test.

> **Docs and code differ.** `PLAN.md` (section 3) says training code must run on torch 2.14 and 2.15. The lock pins 2.15.0 and CI tests only that. Nothing has been run on 2.14. The Colab notebook is where another version would be met, because it keeps Colab's own PyTorch (section 1.4), and it has not been run yet.

> **Docs and code differ.** `PLAN.md` calls the code repository `TextSense`. `pyproject.toml` (the `Repository` link), `README.md` and `RUNBOOK.md` use `github.com/I-can-do-everything/SenText`. Which name the hosted repository carries now is not verified here.

Things the code has that the plan does not mention: the `exclude-newer` date, the `persist-credentials: false` and `permissions` lines in CI, and the separate `train-tests` job.

Not verified for this chapter: what slopsquatting-guard checks, that the pinned action hashes match the release tags in their comments, the results of the hosted CI runs (including for the five commits after `0c7b942`), whether `exclude-newer` also applies when uv fetches hatchling or pip-audit, and which versions of Python, PyTorch and `datasets` a Colab session provides.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-050 | uv, `pyproject.toml` and the lock file with hashes | [Section 1](#1-uv-pyprojecttoml-and-the-lock-file-with-hashes-con-050) |
| CON-051 | Supply chain care: name checks, `exclude-newer`, pip-audit, pinned actions | [Section 2](#2-supply-chain-care-con-051) |
| CON-052 | The src layout and dependency groups | [Section 3](#3-the-src-layout-and-dependency-groups-con-052) |
| CON-053 | Continuous integration: the three jobs | [Section 4](#4-continuous-integration-con-053) |
| CON-054 | ruff, mypy in strict mode and pytest | [Section 5](#5-ruff-mypy-in-strict-mode-and-pytest-con-054) |

The full list of concepts across all chapters is in [14-concept-index.md](14-concept-index.md).

## Check your understanding

1. You add `rich>=15` to `dependencies` in `pyproject.toml`, commit and push without running any uv command. Which CI step fails first, and why is that failure useful?
2. `uv.lock` has a valid hash for every file. Name one supply chain problem hashes do not protect against, and the setting or step in this project that addresses it.
3. A new module in the package, `themes.py`, starts with `import torch`. Which checks would catch it today, which planned checks are missing, and what would a user see if it shipped?
4. CI is green on a commit. Can you conclude that half precision training works on a Colab GPU? Which part of the CI file tells you?
5. mypy runs in strict mode, yet `load` in `training/data.py` has no return type and CI passes. Why?
6. Why is PyTorch in a dependency group instead of `dependencies`, and what would the choice of an optional extra have changed?

<details>
<summary>Answers</summary>

1. `uv sync --locked`, the first step of the `test` job (and of `train-tests`) in `.github/workflows/ci.yml`. The lock no longer matches `pyproject.toml`, and `--locked` fails instead of resolving silently. It is useful because it stops anything being installed that is not recorded in `uv.lock` with a hash (section 1.3).
2. A release that was already bad when it was locked: the hash faithfully pins the bad file. `exclude-newer = "2026-11-26T00:00:00Z"` in `pyproject.toml` keeps very fresh releases out, and the name check before adding a package covers wrong names. A known vulnerability in an honest package is a third case, covered by the `audit` job (section 2.3).
3. Today: the `test` job installs no torch, so mypy on `src` and any test importing that module would fail there (section 3.3). If no test imported it, only mypy would stand in the way. Missing: the lint rule and the dedicated test that `PLAN.md` section 4 promises (section 10). A user would get an import error for torch, because torch is not a dependency of the package.
4. No. Every job has `runs-on: ubuntu-latest`, a CPU machine, and the tests build their trainers on `torch.device("cpu")`. The half precision path is switched on only for CUDA, so CI never runs it (section 4.3, GAP-002 in chapter 13).
5. `files = ["src"]` under `[tool.mypy]` in `pyproject.toml`. mypy reads only the package, 2 files at this commit. `training/` and `tests/` are linted by ruff but not type checked (section 5.3).
6. A dependency is installed for every user, and torch is a 539.2 MB download on Linux x86_64 (from `uv.lock`) that the installed tool never imports. A dependency group is not published at all, so users never see it (section 3). An optional extra would be published with the package and installable on request, which would advertise training as a supported feature of the installed tool. The plan keeps training in the repository only: "A dependency group, never published in the wheel" (`PLAN.md`, section 3).

</details>
