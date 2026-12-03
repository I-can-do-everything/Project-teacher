# 07. Tech stack and working rules

What you will learn:

- Which language settings Unvibe's own code is held to, and what each strict flag catches
- How one repository holds two packages, and how one package imports the other without a build
- How the tests are laid out, why some need Docker, and how many of each there are
- What the linter and the formatter enforce, and what they are told to leave alone
- Why `make check` is the only gate, what each Makefile target does, and what the pre-commit hook covers and does not cover
- Every dependency in use, why it is there, and which tools the plan names that are not installed
- Why two versions are pinned exactly, and which Docker images a run pulls
- What each document in `docs/` is for and when it must be updated
- The working rules in `CLAUDE.md`, including the rule to break the code on purpose
- Where the work lives in git, and the four commands that set up, check and run the project

Before this, read: [chapter 01](01-the-big-picture.md), for the six invariants and the repository map.

---

## 1. Node.js 22, TypeScript strict, ES modules (CON-067)

### 1.1 The idea

Three choices sit under every file in the repository.

**Node.js** is the program that runs JavaScript outside a browser. Unvibe needs version 22.13 or newer.

**TypeScript** is JavaScript with types: you say what shape each value has, and a program called the type checker refuses code that uses a value the wrong way. "Strict" is a group of settings that make the checker refuse more.

**ES modules** are the standard way for one JavaScript file to use another: `import` at the top, `export` on what is shared. The older way (`require`) is called CommonJS. A project picks one.

### 1.2 Why it matters here

Unvibe judges other people's TypeScript. Its no-cheat scanner rejects a patch that loosens a target's type checking ([chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md)). A tool that does that has to hold its own code to at least the same standard, or the rule is a pose.

The plan also gives a practical reason for the language: the apps Unvibe audits are written in it, and so are the tools that parse and drive them.

### 1.3 How this project does it

The root `package.json` has three lines that set the ground: `"type": "module"` picks ES modules for every `.js` and `.ts` file, `"engines": { "node": ">=22.13" }` declares the Node version, and `"packageManager": "pnpm@10.28.0"` names the package manager. The `engines` line is only a declaration. The check that actually runs is in `unvibe doctor` (section 12).

The compiler settings are shared by everything.

`tsconfig.base.json`:

```json
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "noImplicitOverride": true,
    "noFallthroughCasesInSwitch": true,
```

What these do, in plain words:

- `strict` switches on the whole strict group. The two that matter most: a value that might be `null` or `undefined` must be checked before use, and a value with no declared type is not silently treated as "anything".
- `noUncheckedIndexedAccess` goes further than `strict`. Reading `list[0]` gives you "an item or `undefined`", because the list might be empty. You have to deal with the empty case.
- `module: NodeNext` makes TypeScript follow Node's own ES module rules. One visible effect: an import of a local file is written with a `.js` ending even though the file on disk is `.ts`, as in `import { git } from "./git.js";`. The name is the file the compiler will produce, not the file you edit.

One line of real code shows `noUncheckedIndexedAccess` at work.

`packages/cli/src/commands/doctor.ts`, function `runDoctor`:

```ts
      const [major = 0, minor = 0] = process.versions.node.split(".").map(Number);
```

Splitting `"22.23.5"` on dots gives a list. The checker does not know the list has two items, so `major` and `minor` could be `undefined`. The `= 0` defaults settle it. Without them this line does not compile.

Two more facts. The same file has `"skipLibCheck": true`, which tells the checker not to re-check the type files that ship inside dependencies. And the base config has `"verbatimModuleSyntax": true`, which is why imports of types are written `import type { ... }`: an import that exists only for the checker must say so.

### 1.4 What goes wrong without it

Without strict settings, the classic JavaScript failure comes back: "cannot read properties of undefined" at run time, in a branch nobody tested. In a tool whose job is to run for a long time unattended, inside git repositories that are not its own, that is the wrong place to find out a list was empty.

## 2. pnpm workspaces and the two packages (CON-068)

### 2.1 The idea

A **package manager** downloads the libraries a project depends on. Unvibe uses **pnpm**. A **workspace** is pnpm's name for one repository that holds several packages which can depend on each other directly, without being published anywhere. A **lockfile** records the exact version of every library that was installed, so the next install gets the same ones.

### 2.2 Why it matters here

The plan asks for a monorepo with a package per concern. Only two of those packages exist so far, but the workspace is what will let the Phase 1 packages import `@unvibe/core` the same way the CLI does today.

### 2.3 How this project does it

The workspace is two lines.

`pnpm-workspace.yaml`:

```yaml
packages:
  - "packages/*"
```

Every folder under `packages/` with a `package.json` is a package. There are two: `@unvibe/core` and `@unvibe/cli`. The CLI depends on core with a special version: `"@unvibe/core": "workspace:*"` in `packages/cli/package.json`. It means "the copy in this repository, whatever its version". pnpm links the folder instead of downloading anything.

There is one subtlety worth understanding, because it explains why `make check` needs no build step. Core's `package.json` says its entry point is compiled output:

`packages/core/package.json`:

```json
  "exports": {
    ".": {
      "types": "./dist/index.d.ts",
      "default": "./dist/index.js"
    }
  },
```

The `dist` folder is produced by `pnpm run build` and is not in git. So for everyday work, two config files point the name `@unvibe/core` straight at the source instead.

`tsconfig.json`, for the type checker and for `tsx`:

```json
    "paths": {
      "@unvibe/core": ["./packages/core/src/index.ts"]
    }
```

`vitest.config.ts` has an `alias` entry that does the same for the tests. So tests, type checking and `pnpm run unvibe` all read the `.ts` files directly. The `dist` route is only for a built, installed CLI.

The fixture apps under `tests/fixtures/apps/` are not workspace packages. Each is its own npm project with its own `package-lock.json`. Their dependencies are never installed on your machine: that happens inside the sandbox ([chapter 02](02-the-sandbox.md), CON-021).

### 2.4 What goes wrong without it

Without a workspace you would either copy shared code between packages or publish core to a registry to use it next door. Without a lockfile, two machines install different versions and "it passes for me" stops meaning anything. `make setup` installs with `--frozen-lockfile`, which fails instead of quietly changing the lockfile.

## 3. Vitest and the test layout: fast tests and Docker tests (CON-069)

### 3.1 The idea

A **test** is a small program that runs a piece of the real code and fails if the result is not what it should be. A **test runner** finds the tests, runs them and reports. Unvibe's runner is **Vitest**.

The tests here fall into two speeds. Some only need the code, git and a browser. Others have to start real containers, build a real app inside one and attack it. Those take minutes, not seconds.

### 3.2 Why it matters here

The invariants are only as real as their tests (chapter 01, CON-004). Two of the six, the sandbox and the fence, cannot be tested by pretending. A test of "the container cannot reach the host" that does not start a container tests nothing. So the slow tests are not optional extras. The split exists so that the quick loop while editing stays quick, and the full run still happens before every commit.

### 3.3 How this project does it

The split is by file name. A test that needs Docker ends in `.docker.test.ts`. A test that calls a real outside service, the model provider, ends in `.live.test.ts` and runs only when asked ([chapter 09](09-model-providers.md), CON-085).

`package.json`, scripts:

```json
    "test:fast": "vitest run --exclude '**/*.docker.test.ts' --exclude '**/*.live.test.ts'",
    "test:docker": "vitest run --no-file-parallelism tests/**/*.docker.test.ts",
```

`--no-file-parallelism` makes Vitest run one test file at a time. Each Docker test file boots its own sandbox and builds an app in it, and three of those at once would fight over the processor.

The layout and the counts, from the run of 3 December 2026:

| Folder | File | Tests | Needs |
| --- | --- | --- | --- |
| `tests/unit/` | `scorecard.test.ts` | 4 | nothing |
| | `run_store.test.ts` | 4 | nothing |
| | `cli.test.ts` | 2 | `tsx` |
| | `llm_openrouter.test.ts` | 11 | nothing: a fake OpenRouter |
| | `llm_anthropic.test.ts` | 4 | nothing: the real SDK against a fake server |
| | `llm_json.test.ts` | 7 | nothing |
| `tests/invariants/` | `evid.test.ts` (`T-EVID-1`) | 10 | nothing |
| | `isol.test.ts` (`T-ISOL-1`) | 38 | git |
| | `nocheat.test.ts` (`T-NOCHEAT-1`) | 18 | git |
| | `git.test.ts` (`T-GIT-1`) | 8 | git |
| | `browser.test.ts` (`T-SANDBOX-1`, browser side) | 4 | Chromium |
| | `sandbox.docker.test.ts` (`T-SANDBOX-1`) | 13 | Docker |
| | `fence.docker.test.ts` (`T-FENCE-1`) | 8 | Docker, Chromium |
| `tests/fixtures/` | `planted.test.ts` | 34 | nothing |
| `tests/live/` | `openrouter.live.test.ts` | 4 | the real OpenRouter and a key; only `make check-live` |
| | `boot.docker.test.ts` | 14 | Docker |

That is 144 tests in 12 files without Docker and 35 tests in 3 files with it, and 4 live tests in 1 file that only `make check-live` runs. `docs/PROGRESS.md` gives the times on the build machine: about 15 seconds and about 2 minutes 15 seconds.

"Fast" does not mean "pretend". The git tests create real throwaway repositories with `tests/helpers/temp_repo.ts`, and `browser.test.ts` launches a real browser against a real local server.

The general time limits are in `vitest.config.ts`: `testTimeout: 30_000` and `hookTimeout: 60_000`, in milliseconds. A test may take 30 seconds and a setup step 60. The setup step of `sandbox.docker.test.ts` asks for 600 seconds instead, because the first run has to pull images.

### 3.4 What goes wrong without it

With one slow suite, people stop running it. With only fast tests, the two invariants that matter most for safety would be checked by reading the code and hoping. The file-name convention keeps both: seconds while you edit, minutes before you commit.

## 4. ESLint and Prettier (CON-070)

### 4.1 The idea

A **linter** reads code and flags patterns that are legal but usually wrong. Unvibe uses **ESLint**. A **formatter** rewrites code into one fixed layout, so nobody argues about spacing and so a diff only shows real changes. Unvibe uses **Prettier**.

### 4.2 Why it matters here

One linter rule mirrors an invariant. INV-4 bans a patch from adding `any` to a target's code. Unvibe's own lint config makes `any` an error in Unvibe's code. The tool is held to its own rule.

### 4.3 How this project does it

`eslint.config.js`:

```js
    rules: {
      "@typescript-eslint/no-explicit-any": "error",
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
      "@typescript-eslint/consistent-type-imports": "error",
      "no-console": "off",
      eqeqeq: ["error", "always"],
    },
```

In order: no `any`; no unused variables, except ones whose name starts with `_` (the way to say "unused on purpose"); type-only imports must be written `import type`; `console.log` is allowed, because this is a command-line tool and printing is its job; and `==` is banned in favour of `===`, which never converts types behind your back.

The formatter's whole configuration is one line in `.prettierrc.json`: `{ "printWidth": 100, "trailingComma": "all" }`. Lines wrap at 100 characters, and a list broken over several lines ends with a comma.

Both tools are told to skip the fixture apps. In ESLint that is the `ignores` entry `"tests/fixtures/apps/**"`. In Prettier it is the line `tests/fixtures/apps` in `.prettierignore`, next to `docs/PLAN.md`, which is kept exactly as written.

### 4.4 What goes wrong without it

The fixture exclusion is not a convenience. The fixtures are an answer key (section 10). If the formatter rewrapped one line of a fixture, the exact text that `planted-defects.json` points at could change, and a planted defect would silently stop being where the list says it is.

## 5. make check as the only gate, and pre-commit (CON-071)

### 5.1 The idea

A **gate**, in the everyday sense, is the set of checks code must pass before it is accepted. Many projects run theirs on a server after each push, which is called CI (continuous integration). Unvibe has no server-side checks. Its gate is one command you run on your own machine: `make check`.

`make` is an old, simple tool that runs named lists of commands from a file called `Makefile`. Each name is a target.

### 5.2 Why it matters here

The plan asks for this: "zero reliance on GitHub Actions (`make check` runs locally)". It suits the project. The checks that matter need Docker and a real browser, and a local gate means the result you see is the result there is.

### 5.3 How this project does it

`Makefile`:

```make
check-fast:
	pnpm run format:check
	pnpm run lint
	pnpm run typecheck
	pnpm run test:fast

check-docker:
	@docker info >/dev/null 2>&1 || { echo "Docker is not running. The sandbox tests cannot be skipped: Gate A depends on them."; exit 1; }
	pnpm run test:docker

check: check-fast check-docker
```

`check-fast` is four steps: is the code formatted, does it lint, does it type-check, do the fast tests pass. `check` is `check-fast` followed by `check-docker`. Note what `check-docker` does when Docker is not running: it fails, with a message. It does not skip.

All the targets:

| Target | What it does |
| --- | --- |
| `make setup` | Installs dependencies from the lockfile and downloads the Chromium that Playwright drives |
| `make check-fast` | Format check, lint, type check, the 144 tests that need no Docker |
| `make check-docker` | The 35 tests that need Docker. Fails if Docker is not running |
| `make check` | Both of the above. The default target, so plain `make` runs it |
| `make check-live` | The opt-in tests against the real OpenRouter. Needs `OPENROUTER_API_KEY`. Not part of `make check` ([chapter 09](09-model-providers.md), CON-085) |
| `make gate-a` | Every test in `tests/invariants/`, one file at a time |
| `make format` | Rewrites files into Prettier's layout |
| `make clean-sandbox` | Removes containers and networks a crashed run left behind |

**pre-commit** is a separate small tool that runs a command each time you make a git commit, and blocks the commit if it fails. The repository carries its configuration in `.pre-commit-config.yaml`, with one hook whose command is the line `entry: make check-fast`. Read that closely. The hook runs `make check-fast`, not `make check`. It is also not installed for you: the file's own comment says to run `pre-commit install` once, and `make setup` does not do it.

### 5.4 What goes wrong without it

With no single gate, "did you run the tests?" has many answers. Here it has one. The gap to keep in mind is the one just described: the automatic hook covers the fast half only. The Docker half is held by a written rule (section 10), not by a mechanism.

## 6. Dependencies in use and why each (CON-072)

### 6.1 The idea

A dependency is a library somebody else wrote that your code uses. Each one is code you did not read, running with your program's permissions. So the honest way to describe a stack is to list every dependency and say what it is for.

### 6.2 Why it matters here

Unvibe's whole premise is distrust of unread code. Its own list is short on purpose.

### 6.3 How this project does it

`@unvibe/core` has four runtime dependencies (`packages/core/package.json`), meaning libraries the product itself needs to work: `@anthropic-ai/sdk` at `^1.17.0`, `playwright` at `1.63.0`, `typescript` at `5.9.3`, and `zod` at `^4.6.0`.

| Library | What it is | Where Unvibe uses it |
| --- | --- | --- |
| `zod` | A library for describing the shape of data and checking unknown input against it | `types.ts`: the schemas for `Finding` and the four proof kinds ([chapter 03](03-evidence-the-scorecard-and-the-run-store.md), CON-028) |
| `typescript` | The TypeScript compiler, used here as a library that can parse source code into a syntax tree | `diff_guard.ts` and `nocheat.ts`, both with `import ts from "typescript";` ([chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md), CON-046) |
| `playwright` | A library that launches and drives a real browser | `fence.ts`: walking the app, and the `checkBrowser` function `doctor` calls ([chapter 04](04-worktrees-and-the-regression-fence.md), CON-040) |
| `@anthropic-ai/sdk` | Anthropic's official library for calling Claude | `llm/anthropic.ts`, added on 3 December 2026 with the model providers. OpenRouter needs no library: it is called with Node's own `fetch` ([chapter 09](09-model-providers.md)) |

`typescript` appearing as a runtime dependency looks odd. Usually it is only a development tool. Here the product itself reads other people's code, and the compiler is the reader.

The development dependencies are in the root `package.json`. The versions actually installed are in `pnpm-lock.yaml`:

| Library | Installed | Job |
| --- | --- | --- |
| `typescript` | 5.9.3 | The type checker (`pnpm run typecheck`) and the build |
| `vitest` | 5.1.2 | The test runner |
| `eslint` with `@eslint/js` and `typescript-eslint` | 10.16.0, 10.0.1, 8.74.0 | The linter and its TypeScript rules |
| `prettier` | 3.10.1 | The formatter |
| `tsx` | 4.23.15 | Runs a `.ts` file directly, with no build. It is what `pnpm run unvibe` uses |
| `@types/node` | 22.20.7 | Type descriptions of Node's built-in modules |

What is absent is as informative. There is no SQLite library: the run store uses `node:sqlite`, which is built into Node. There is no Docker library: `sandbox.ts` runs the `docker` command through the small wrapper in `exec.ts`. There is no git library: `git.ts` runs the `git` command the same way.

### 6.4 What goes wrong without it

Each extra library is more code to trust and one more thing that can break on install. `docs/API_NOTES.md` records one concrete case that the built-in SQLite avoids: a native module (one with compiled, non-JavaScript parts) would need a build step that pnpm 10 does not run without approval.

## 7. Version pins and why (CON-073)

### 7.1 The idea

A version in `package.json` can be a range or a pin. `^4.6.0` is a range: "4.6.0 or any later 4.x". `5.9.3` with no symbol is a pin: exactly that version and no other. The lockfile fixes what a range resolved to on the day of install, so day to day both behave the same. The difference shows when someone deliberately updates: a range moves, a pin does not.

### 7.2 Why it matters here

Two of Unvibe's dependencies are pinned exactly, and each pin records a fact about the outside world that cost time to find.

### 7.3 How this project does it

**TypeScript is pinned to 5.9.3**, in both the root `package.json` and core's. The reason is in `docs/API_NOTES.md`, under the heading "The plan says TypeScript 5; the registry's latest is 7": the compiler API that the diff guard and the no-cheat scanner use is the 5.x one. The registry is the public server pnpm downloads from. An unpinned install today would bring a newer major version than the one the plan was written for. Two modules call the compiler's programming interface directly, so a change in that interface is a change in how two invariants are enforced. The pin makes that a decision someone takes, not something an update does.

**Playwright is pinned to 1.63.0.** The note in `docs/API_NOTES.md` says: "Playwright only finds the Chromium build that matches its own version." Playwright and its browser are a matched pair. The machine Phase 0 was built on already had the browser for 1.63.0, so the library was pinned to fit. On your machine `make setup` runs `pnpm exec playwright install chromium`, which downloads the browser that matches the pinned library.

Everything else uses a `^` range, and `make setup` installs with `--frozen-lockfile`, so you get the versions in the table of section 6 unless the lockfile itself is changed.

### 7.4 What goes wrong without it

Without the TypeScript pin, a routine dependency update could change what the diff guard sees in a file, and the first sign would be `T-ISOL-1` failing for no visible reason, or worse, passing while reading the tree differently. Without the Playwright pin, the library updates, the browser does not, and every browser test fails because Playwright cannot find the browser it expects.

## 8. The Docker images in use (CON-074)

### 8.1 The idea

A Docker **image** is a packed filesystem with a program in it: a specific Linux, a specific Node or Postgres. A **container** is a running copy of an image. Images are downloaded ("pulled") from a public registry, mostly Docker Hub, and are named `name:tag`, where the tag says which version.

### 8.2 Why it matters here

These images are the trusted half of the sandbox. The target app is not trusted. The Node it runs on, the database beside it and the gateway in front of it are. You should know exactly which they are.

### 8.3 How this project does it

Each image is one constant in the code.

| Constant | Image | Used for |
| --- | --- | --- |
| `NODE_IMAGE` in `sandbox.ts` | `node:22-slim` | The target app's container, the gateway, and the mock model API |
| `POSTGRES_IMAGE` in `stacks/postgres.ts` | `postgres:16-alpine` | The database, alone or under the Supabase stand-in |
| `GOTRUE_IMAGE` in `stacks/supabase_lite.ts` | `supabase/gotrue:v2.199.0` | Sign-up and sign-in, as Supabase Auth does it |
| `POSTGREST_IMAGE` in `stacks/supabase_lite.ts` | `postgrest/postgrest:v12.2.3` | The REST API over the database, as Supabase does it |

Unvibe also builds images of its own. For each target it builds one that holds the target's installed dependencies, named `unvibe-deps:` followed by 20 characters of a hash of the target's `package.json` and lockfile, so the same dependencies are never installed twice ([chapter 02](02-the-sandbox.md), CON-021).

Pulling can fail for reasons that are not yours, so `ensureImage` in `packages/core/src/sandbox.ts` tries more than once: four attempts, with pauses of 3, 6 and 12 seconds between them. The note behind it is in `docs/API_NOTES.md`: a pull of the GoTrue image was refused with `429 Too Many Requests` during the build and worked a minute later.

Two practical facts. The Gate A report says the first `make check` on a new machine pulls about 1 GB of images and takes several minutes. And `make clean-sandbox` removes leftover containers and networks, not images: the pulled images and the `unvibe-deps` images stay until you remove them with Docker yourself.

### 8.4 What goes wrong without it

If image names were scattered through the code as loose strings, you could not answer "what does this tool run on my machine?" without reading all of it. One more thing to know, which the repository does not discuss: two of the four tags (`node:22-slim`, `postgres:16-alpine`) name a version line, not one exact build, so the image behind them changes when its publisher releases an update.

## 9. The documents: PLAN, PROGRESS, API_NOTES, ADRs, gate reports (CON-075)

### 9.1 The idea

Code says what a system does. It does not say what it was meant to do, what was decided along the way, or what surprised the people building it. Unvibe keeps those in five kinds of document, each with one job.

### 9.2 Why it matters here

Most of this project is built by AI sessions that start with no memory of the last one. The documents are the memory. They are also how you, the owner, can check a claim without reading the code: every "done" in the progress file points at a test.

### 9.3 How this project does it

| Document | Job | Changes when |
| --- | --- | --- |
| `docs/PLAN.md` | The build specification, kept word for word as it was given | Never. It is even excluded from the formatter |
| `docs/PROGRESS.md` | The state of every task, with the evidence, and what was carried forward | A task changes state |
| `docs/API_NOTES.md` | Dated notes on how an outside tool actually behaved | A tool does something that was not expected |
| `docs/adr/` | Decision records: what was decided, why, and what follows from it | A decision departs from the plan, or a later phase depends on it |
| `docs/gates/` | One report per gate, written for you | A phase reaches its gate |

An **ADR** (architecture decision record) is a short dated note with a fixed shape: the context, the decision, the consequences. There are four so far:

- `0001-sandbox-design.md`: how a target app is isolated.
- `0002-visual-diff-guard.md`: what the visual diff guard accepts.
- `0003-fence-baseline.md`: what the regression fence records.
- `0004-departures-from-the-plan.md`: every place Phase 0 differs from the plan. Its status line reads "needs the owner's agreement at Gate A".

The "changes when" column is the rule in `CLAUDE.md`, section "Docs to keep current".

Two more files sit at the root. `README.md` is the front page: status, requirements, the three commands, the invariant table. `CLAUDE.md` is the working rules, covered next. Its name is a convention: Claude Code reads a file of that name at the start of a session.

### 9.4 What goes wrong without it

Take the API notes. The most important discovery of Phase 0 is in there: a Docker network created as "internal" still lets a container reach services on the host ([chapter 02](02-the-sandbox.md), CON-018). Without the note, the one odd-looking option in `sandbox.ts` that closes this hole has no explanation, and the next person to tidy the code might remove it.

## 10. Working rules: never weaken an invariant, the mutation check, fixtures are an answer key (CON-076)

### 10.1 The idea

Working rules are the habits a project insists on, written down. Unvibe's are in `CLAUDE.md`, a file of 37 lines. Four of them carry most of the weight.

### 10.2 Why it matters here

Every tool in this chapter can be satisfied dishonestly. A failing test can be made to pass by weakening the test. A fixture that is awkward to detect can be made easier. The rules name those shortcuts and close them. They are INV-4 turned on the project itself.

### 10.3 How this project does it

**Rule one: never weaken an invariant to get green.** "Green" means all checks passing.

`CLAUDE.md`, section "Never weaken an invariant to get green":

```text
- The six invariants and their tests are in the README table. A change that makes an invariant test pass by loosening the test is a defect.
- After changing `sandbox.ts`, `fence.ts`, `diff_guard.ts`, `nocheat.ts`, `worktree.ts` or `evidence.ts`, break the code on purpose once and confirm the matching test fails, then restore it.
- Target code never runs on the host: no `npm install`, no `npm run`, no `import` of a target file outside the sandbox. Parsing is fine.
- Every git command against a target goes through `packages/core/src/git.ts`, which switches hooks off.
```

**Rule two: the mutation check.** The second bullet above has a name in testing: a mutation check. You change (mutate) the code so that it is wrong, run the test, and expect it to fail. If it still passes, the test was not really testing that thing. The Gate A report records three, done during Phase 0:

| Break | Tests that failed |
| --- | --- |
| Create the network without the isolated gateway mode | 2 of 13 in `T-SANDBOX-1` |
| Pass the host environment into the container, and stop filtering `.env` files | 4 of 13 in `T-SANDBOX-1` |
| Skip the `git reset` in the fence's rollback | 6 of 7 in `T-FENCE-1` |

Each row is evidence that a test can fail. That is not the same as evidence that the test covers everything, and the report does not claim it is.

**Rule three: the fixture apps are an answer key.**

`CLAUDE.md`, section "The fixture apps are an answer key":

```text
- `tests/fixtures/apps/*` are broken on purpose. Do not fix, lint or format them.
- Do not put hints in them (no comments naming a defect, no "planted", no "unvibe"). `tests/fixtures/planted.test.ts` checks this.
- If a fixture changes, update `tests/fixtures/planted-defects.json` in the same commit.
- Do not commit anything that looks like a live credential, even a fake one. The repository host's secret scanning will block the push. Keys reach the fixtures as per-run values from the sandbox.
```

The "no hints" rule protects Gate B. If a fixture said `// planted: SD-07` above its broken database rule, a scanner could score full marks by searching for the comment. `planted.test.ts` searches every fixture file for such words and fails if it finds one ([chapter 06](06-the-fixture-apps.md), CON-059).

**Rule four: green tests are not the end.** This rule was added after Phase 0, because of what happened to it.

`CLAUDE.md`, section "Green tests are not the end":

```text
Phase 0 passed every test and still had five defects, found only when the code was read line by line to explain it. Before calling a guard done, try inputs the tests do not contain, and add each one that gets through as a test.
```

The five were found while this folder was being written. Explaining a guard means asking "and what if someone does this instead?", and the answers were tried by hand. Two of the inputs got straight through the visual diff guard. [Chapter 08](08-bugs-and-known-gaps.md) tells all five stories, round 2. A test suite checks the cases its author thought of. A mutation check shows that a test can fail. Neither shows that the cases are the right ones. Only trying new inputs does.

The remaining rules are the gate itself (section 5) and one about stopping: at every gate in the plan, write the report and do not start the next phase until you have signed (chapter 01, CON-011).

### 10.4 What goes wrong without it

A project with tests and no rule against weakening them drifts toward tests that pass. Nobody decides to do it. Each loosening looks reasonable at the time. The mutation check is the cheap habit that catches it: one deliberate break, one red test, restore.

## 11. Branches and commits in the Unvibe repository (CON-077)

### 11.1 The idea

A **commit** is a saved snapshot of the whole project with a message. A **branch** is a named line of commits. `main` is, by convention, the line that is considered accepted. Work that has not been reviewed lives on another branch until someone merges it.

### 11.2 Why it matters here

This section is about Unvibe's own repository, not about the branches Unvibe creates inside a target. Those are the `unvibe/fix-<run_id>` branches of INV-6 ([chapter 04](04-worktrees-and-the-regression-fence.md)). Keep the two apart: one is how the tool is developed, the other is what the tool does.

### 11.3 How this project does it

At the verified commit there are two branches and five commits.

| Branch | Commit | What it holds |
| --- | --- | --- |
| `main` | `76d6988` "Add the Unvibe build plan" | One file: `docs/PLAN.md` |
| `claude/vigilant-dirac-bzazub` | `413131a` "Build Phase 0: core contracts, sandbox, fence, guards and fixtures" | The monorepo, both packages, the fixtures, every test, the README and `CLAUDE.md` |
| | `4876a2f` "Document Phase 0 and write the Gate A report" | `PROGRESS.md`, `API_NOTES.md`, the four ADRs, `gates/gate-a.md` |
| | `e07ec5c` "Close five holes found while writing the teaching chapters" | Fixes in `diff_guard.ts`, `nocheat.ts`, `fence.ts`, `worktree.ts` and `sandbox.ts`, their tests, and the doc corrections, including a new section of the Gate A report |
| | `dcad2f3` "Add model providers: Anthropic, or OpenRouter on free models" | `packages/core/src/llm/`, the `llm` commands, `make check-live`, ADR 0005 ([chapter 09](09-model-providers.md)) |

So if you open the repository on GitHub and look at the default branch, you see the plan and nothing else. Phase 0 is on the work branch. Nothing has been merged into `main`, which fits the gate: the work is waiting for your review.

Each commit message has a subject line, a body in full sentences saying what the commit contains and why, and two trailer lines at the end: a co-author credit and a link to the Claude Code session that made the commit. The body of `413131a` ends with the numbers the commit was accepted on: "make check: 114 tests without Docker, 34 with, all passing."

The bugs found while building Phase 0 were fixed before the first code commit, so their fixes are inside `413131a` with no separate commit to point at. The five found later, while this folder was written, each have a real fixing commit: `e07ec5c`, which ends "make check: 122 tests without Docker, 35 with, all passing." [Chapter 08](08-bugs-and-known-gaps.md) tells both rounds.

### 11.4 What goes wrong without it

If unreviewed work went straight to `main`, "what is on main" would stop meaning "what the owner accepted", and Gate A would be a formality. With the split, signing the gate has a concrete form: the work branch gets merged.

## 12. Running it: setup, doctor, check, local.mk (CON-078)

### 12.1 The idea

Four things take you from a fresh copy of the repository to a verified one: install, check the machine, run the gate, and, on some machines only, tell the installer how to reach the internet.

### 12.2 Why it matters here

Decision 3 in the Gate A report asks you to do exactly this on your own machine. So far the full gate has run on one machine only: Linux with Docker Engine 29.9.3 and Node 22.23.5.

### 12.3 How this project does it

You need Node.js 22.13 or newer, pnpm 10, git, and Docker Engine 28 or newer, running. Then:

```bash
make setup
```

```bash
pnpm run unvibe doctor
```

```bash
make check
```

**`make setup`** installs the libraries from the lockfile and downloads Chromium.

**`unvibe doctor`** checks the machine by trying things, not by reading version numbers. The header of `packages/cli/src/commands/doctor.ts` puts it this way: "Each check is a real attempt, not a version guess". It runs five checks and prints one line each. This is its output on the build machine on 2 December 2026:

```text
ok    Node.js 22.13 or newer: 22.23.5
ok    git: git version 2.43.0
ok    Docker Engine 28 or newer, running: 29.9.3
ok    isolated internal network (no path from a container to the host): supported
ok    Chromium for Playwright: 158.0.8127.36

This machine can run the Unvibe sandbox.
```

The fourth line is the one that matters most. It creates, then removes, the kind of network the sandbox depends on. If your Docker is too old to offer it, this is where you find out, in a second, instead of inside a failing test. The command exits with 0 when every check passes and 1 otherwise.

**`make check`** is the gate of section 5.

**`local.mk`** is for machines where a Docker image build cannot reach the package registry directly. The `Makefile` has the line `-include local.mk`: read that file if it exists, and carry on if it does not. Git ignores it, so it never leaves your machine. The template explains the three settings.

`local.mk.example`:

```make
# Copy to local.mk (which git ignores) when dependency installs need help reaching the registry.
# These three variables only affect the image build that installs a target's dependencies.
# They are never passed into a sandbox container.
#
# Claude Code cloud sessions need the first two:
# export UNVIBE_INSTALL_NETWORK := host
# export UNVIBE_INSTALL_CA_FILE := /root/.ccr/ca-bundle.crt
# A corporate proxy would need:
# export UNVIBE_INSTALL_HTTPS_PROXY := http://proxy.internal:3128
```

On an ordinary home or office connection you need none of them and should not create the file. The third comment line is the safety property: these settings touch only the step that installs a target's dependencies, which runs with install scripts off, and they are not given to the container the target runs in.

There is one more setting, read by the fence: `UNVIBE_CHROMIUM_SANDBOX`, set to `0` or `1`, forces Chromium's own sandbox off or on. Left unset, it is on unless the process runs as root (`packages/core/src/fence.ts`, function `chromiumSandbox`).

### 12.4 What goes wrong without it

Without `doctor`, an unsuitable machine shows up as a wall of failing tests with no obvious cause. Without `local.mk`, a setting that only one kind of machine needs would have to live in the shared `Makefile`, where it would break everyone else, or in each person's memory.

---

## Where the docs and the code differ

> **Docs and code differ, now recorded.** The plan's stack table names `ts-morph`, `tree-sitter`, `postcss` and `sql-parser-cst` for static analysis. None is a dependency of the repository. The two modules that parse code use the `typescript` package's compiler API directly (section 6). Since `e07ec5c`, ADR 0004 lists this departure with its reason: Phase 0 only parses TypeScript and JSX, and the Phase 1 scanners add the others when they need CSS and SQL.

> **A rule only partly enforced.** `CLAUDE.md` says "`make check` must pass before every commit". The pre-commit hook the repository ships runs `make check-fast`, and nothing installs the hook for you. Since `e07ec5c`, `CLAUDE.md` says so itself: the hook alone is not enough. The Docker half of the gate is still enforced by the written rule only (section 5).

> **Docs and code differ.** The plan says `make check` proves each task. `make check` needs Docker, so `make check-fast` was added as the inner loop (ADR 0004).

> **Docs and code differ.** The plan's run store is SQLite and its sandbox is Docker Compose. The store is SQLite through Node's built-in `node:sqlite`, and the sandbox is plain `docker` commands with no compose file (ADR 0004, [chapter 02](02-the-sandbox.md), [chapter 03](03-evidence-the-scorecard-and-the-run-store.md)).

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-067 | Node.js 22, TypeScript strict, ES modules | [Section 1](#1-nodejs-22-typescript-strict-es-modules-con-067) |
| CON-068 | pnpm workspaces and the two packages | [Section 2](#2-pnpm-workspaces-and-the-two-packages-con-068) |
| CON-069 | Vitest and the test layout: fast tests and Docker tests | [Section 3](#3-vitest-and-the-test-layout-fast-tests-and-docker-tests-con-069) |
| CON-070 | ESLint and Prettier | [Section 4](#4-eslint-and-prettier-con-070) |
| CON-071 | make check as the only gate, and pre-commit | [Section 5](#5-make-check-as-the-only-gate-and-pre-commit-con-071) |
| CON-072 | Dependencies in use and why each: zod, typescript as a library, playwright, tsx | [Section 6](#6-dependencies-in-use-and-why-each-con-072) |
| CON-073 | Version pins and why: TypeScript 5.9.3, Playwright 1.63.0 | [Section 7](#7-version-pins-and-why-con-073) |
| CON-074 | The Docker images in use | [Section 8](#8-the-docker-images-in-use-con-074) |
| CON-075 | The documents: PLAN, PROGRESS, API_NOTES, ADRs, gate reports | [Section 9](#9-the-documents-plan-progress-api_notes-adrs-gate-reports-con-075) |
| CON-076 | Working rules: never weaken an invariant, the mutation check, fixtures are an answer key | [Section 10](#10-working-rules-never-weaken-an-invariant-the-mutation-check-fixtures-are-an-answer-key-con-076) |
| CON-077 | Branches and commits in the Unvibe repository | [Section 11](#11-branches-and-commits-in-the-unvibe-repository-con-077) |
| CON-078 | Running it: setup, doctor, check, local.mk | [Section 12](#12-running-it-setup-doctor-check-localmk-con-078) |

## Check your understanding

1. You change one line in `packages/core/src/worktree.ts` and run `pnpm run unvibe doctor` straight away, without building. The CLI imports `@unvibe/core`, whose `package.json` points at `dist/`. Why does your change take effect?
2. You install the pre-commit hook, edit `packages/core/src/sandbox.ts` so the app container is no longer on an isolated network, and commit. The hook passes. Why, and which rule were you supposed to follow?
3. Someone proposes changing `"typescript": "5.9.3"` to `"typescript": "^5.9.3"` in `packages/core/package.json` "to get fixes automatically". What is the argument against, and which tests would tell you if an update had changed something?
4. A new scanner needs to read a target's Tailwind config, and the quickest way is `await import(pathToTheirConfig)`. Which working rule forbids it, and what is allowed instead?
5. You are on a normal home connection and `make check` fails while installing a fixture's dependencies. A colleague says "just create `local.mk` with the host network line". What do those settings affect, what do they not affect, and should you need them?
6. `make check-docker` is run on a laptop where Docker Desktop is closed. What happens, and why is that the right behaviour?

<details>
<summary>Answers</summary>

1. Because nothing in the everyday path uses `dist/`. `pnpm run unvibe` is `tsx packages/cli/src/index.ts`, and `tsx` follows the `paths` entry in `tsconfig.json`, which maps `@unvibe/core` to `./packages/core/src/index.ts`. The tests do the same through the `alias` in `vitest.config.ts`. The `exports` entry pointing at `dist/` only matters for a built CLI (`pnpm run build`). Section 2.3.
2. The hook's `entry` is `make check-fast` (`.pre-commit-config.yaml`), which excludes every `*.docker.test.ts` file. The test that would catch the change, `T-SANDBOX-1` in `tests/invariants/sandbox.docker.test.ts`, needs Docker and only runs under `make check` or `make gate-a`. The rule is the first line of `CLAUDE.md`'s gate section, "`make check` must pass before every commit", plus the mutation rule for `sandbox.ts`. The Gate A report shows this exact break failing 2 of 13 tests. Sections 5 and 10.
3. `diff_guard.ts` and `nocheat.ts` call the compiler's API directly, so the compiler's version is part of how INV-3 and INV-4 are enforced. `docs/API_NOTES.md` records that the pin exists because the registry's latest major is 7 and the API in use is the 5.x one. A range within 5.x is less dangerous than no pin, but it still lets an update change the parser without a decision. `T-ISOL-1` (35 tests) and `T-NOCHEAT-1` (18 tests) are the ones that exercise the parser. Section 7.
4. "Target code never runs on the host: no `npm install`, no `npm run`, no `import` of a target file outside the sandbox. Parsing is fine." (`CLAUDE.md`). Importing a config file executes it, and a Tailwind config is ordinary JavaScript that can do anything. The scanner may read the file as text and parse it, as `diff_guard.ts` does, or run it inside the sandbox. Section 10.
5. They affect only the Docker image build that installs a target's dependencies: which network that build uses, a certificate file it trusts, and a proxy it goes through (`local.mk.example`, and `installNetworkFromEnv` in `packages/core/src/sandbox.ts`). They are never passed into a sandbox container. On a normal connection you should not need them. The template says they are for Claude Code cloud sessions and corporate proxies. A failure at that step on a home connection is more likely a registry or Docker Hub problem, for example the `429` recorded in `docs/API_NOTES.md`, and worth retrying first. Section 12.
6. It prints "Docker is not running. The sandbox tests cannot be skipped: Gate A depends on them." and exits with an error, so `make check` fails. It does not skip the 35 tests and report success. A gate that quietly passes when its most important checks did not run would be an escape hatch built into the project. `CLAUDE.md` says the same: "The Docker tests are not optional." Section 5.

</details>
