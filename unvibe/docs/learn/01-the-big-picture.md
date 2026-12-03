# 01. The big picture

What you will learn:

- What the "80% vibe wall" is, and the four ways an AI-generated app falls short of production
- Why asking a model to "make this production ready" goes in circles, and the four steps Unvibe takes instead
- What the four pillars are, and how much of each exists today (the list, the order, the scoring weights, and no scanner yet)
- The six invariants that shape every design choice, the module that enforces each one and the test that proves it
- What the four gates are, and why work stops at each one until you sign it
- The thirteen tasks of the roadmap, and the true state of each
- Where every file lives in the repository, as it is on disk today

---

## 1. The 80% vibe wall (CON-001)

### 1.1 The idea

"Vibe coding" means describing an app to an AI tool (Bolt, Lovable, v0, Replit, Cursor) and letting it write the code. It works well up to a point. In an afternoon you get something that looks like a product and runs on your laptop. The build plan calls the point where it stops working the "80% vibe wall": the app is about 80% of the way there, and the last 20% is the part that decides whether real people can use it safely.

The plan names four ways a generated app falls short. This is its own wording, from the mission paragraph.

`docs/PLAN.md`, lines 10 to 13:

```text
1. **Visually distorted & unmistakably AI-generated** (purple-indigo gradients, sparkle-icon soup, broken mobile flexboxes, clipped text, mismatched spacing/radii, missing empty/loading states).
2. **Functionally hollow or fragile** (dead `onClick={() => {}}` buttons, hardcoded mock arrays instead of real DB queries, double-submit race conditions, broken refresh/session state).
3. **Critically insecure** (`USING (auth.role() = 'authenticated')` Supabase RLS leaking every user's private rows, API keys bundled into client JS, missing tenant IDOR checks, unverified Stripe webhooks, unthrottled AI endpoints that attackers can drain).
4. **Unready for real production traffic** (failing strict builds, missing env validation, no error boundaries, missing DB indexes, no E2E regression tests).
```

Some of those words will be new. Each gets a full explanation in a later chapter. For now, in one line each:

- A **dead button** is a button whose click handler is an empty function. It looks finished and does nothing.
- A **mock array** is a list of made-up rows typed into the page, shown where real data from the database should be.
- **RLS** (row level security) is the database feature Supabase uses to decide which rows a signed-in user may see. A wrong rule shows every user everybody's rows.
- **IDOR** (insecure direct object reference) means a route hands over record number 42 to anyone who asks for number 42, without checking who owns it.
- A **webhook** is a request another service (Stripe, for example) sends to your app. "Unverified" means your app believes it without checking who sent it.
- A **strict build** is a build with the type checker and linter switched on and allowed to fail.

### 1.2 Why it matters here

You build web apps with AI tools, so you have met this wall. The four items are also the whole scope of the project. Unvibe does not try to add features to an app or redesign its product. It takes an app that already exists and closes these four gaps, and only these.

One sentence in the mission needs care. The plan says that 90% of generated apps hit the wall. That number is the plan's claim. Nothing in the repository measures it, and no chapter in this folder treats it as a fact. What the repository does contain is three small apps that show every item on the list for real (section 12, and [chapter 06](06-the-fixture-apps.md)).

### 1.3 How this project does it

The one-line statement of the project is the `description` field of the root manifest.

`package.json`:

```json
  "description": "Vibe-coding productionizer: prove defects, fence what works, fix per pillar, re-verify.",
```

"Productionizer" is the word for the whole job: take what exists and make it fit for production. The four phrases after the colon are the four steps of section 2.

The four gaps of the wall are also written into the test bed. `tests/fixtures/planted-defects.json` lists 25 defects planted in three fixture apps, and each one belongs to one of the four gaps: 8 visual, 6 functional, 8 security, 3 production (`docs/gates/gate-a.md`, section "The fixtures").

### 1.4 What goes wrong without it

Without a written list of what "not production ready" means, the phrase means whatever the last person looking at the app noticed. A tool built on that has no finish line. With the list, every later decision has a question to answer: which of the four gaps does this close, and how would we prove it?

## 2. Why "make this production ready" fails, and Unvibe's four steps (CON-002)

### 2.1 The idea

The obvious way over the wall is to ask the same AI tool to finish the job: "make this production ready". The plan calls what happens next the "vibe-coding death spiral, where fixing CSS breaks auth". The model changes many files at once. Nothing tells it what worked before, so nothing tells it what it broke. You notice the break, ask for a fix, and the fix breaks something else.

Three things are missing in that loop. There is no proof: the model says the app has a problem, and nothing checks that the problem is real. There is no record of what works: nobody wrote down which pages loaded before the change. And there is no way back: the change is already in your files, mixed with everything else.

Unvibe supplies those three and puts the model in a small box in the middle.

### 2.2 Why it matters here

This is the central design decision of the project. Unvibe is not a better prompt. The parts that decide what is wrong, what counts as broken, and whether a change is kept are ordinary programs: a parser, a browser, a database, git. They give the same answer every time. A model only proposes a change to a short list of files, and those programs judge it.

### 2.3 How this project does it

The four steps, in the plan's words.

`docs/PLAN.md`, lines 16 to 19:

```text
1. **Prove every defect first** (AST analysis + multi-viewport Playwright DOM geometry + live 2-user cross-tenant exploit probes).
2. **Fence what already works** (auto-recording Playwright baseline tests on working flows).
3. **Apply targeted, atomic fixes per pillar** (Visual -> Functional -> Security -> Production Ops).
4. **Re-verify mathematically in a sandbox** before presenting a clean Before/After visual diff, Readiness Scorecard (`0-100`), and reviewable Git commits.
```

New terms: an **AST** (abstract syntax tree) is source code turned into a tree of its parts, so a program can ask "is this a click handler?" instead of searching text. **Playwright** is a library that drives a real browser from code. A **sandbox** is a sealed place to run a program you do not trust. A **cross-tenant** probe signs in as one customer and tries to read another customer's data.

Here is how much of each step exists at the end of Phase 0:

| Step | What exists today | What does not exist yet |
| --- | --- | --- |
| 1. Prove | The rule that a finding needs proof, and the four kinds of proof (`packages/core/src/evidence.ts`, [chapter 03](03-evidence-the-scorecard-and-the-run-store.md)) | Every scanner that would produce findings. That is Phase 1 |
| 2. Fence | The baseline recorder and the check against it (`packages/core/src/fence.ts`, [chapter 04](04-worktrees-and-the-regression-fence.md)) | Recording of clicks, forms and signed-in pages |
| 3. Fix | The isolated checkout, one commit per pillar (`packages/core/src/worktree.ts`), and the two guards on a patch (`diff_guard.ts`, `nocheat.ts`, [chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md)) | Anything that writes a patch. That is Phase 2 |
| 4. Re-verify | The sandbox (`packages/core/src/sandbox.ts`, [chapter 02](02-the-sandbox.md)) and the scorecard arithmetic (`scorecard.ts`) | The before and after view. That is Phase 3 |

So Phase 0 built the judges and the safety equipment, and none of the players. That order is deliberate, and section 11 explains why.

### 2.4 What goes wrong without it

Skip step 1 and you fix things that were never broken. Skip step 2 and you cannot tell a fix from a regression (a regression is something that worked before a change and does not work after it). Skip the per-pillar order of step 3 and one large change hides a small harmful one. Skip step 4 and you are trusting the model's own report that it succeeded.

## 3. The four pillars (CON-003)

### 3.1 The idea

A pillar is one of the four kinds of work, matching the four gaps of the wall:

- **Visual.** How the app looks and lays out: colours, spacing, text that fits, pages that do not scroll sideways on a phone, loading and empty states.
- **Functional.** Whether what looks like a feature is one: buttons that act, pages that show real data, forms that submit once.
- **Security.** Whether one user can reach another user's data, whether secret keys are sent to browsers, whether paid endpoints can be abused.
- **Production** (written `prod` in code). Whether the app can be operated: a strict build, checked configuration, error pages, a health endpoint, database indexes.

### 3.2 Why it matters here

The pillars do two jobs. They sort findings, so a report can say "security: 3 critical" and a score can weigh security more than looks. And they fence changes: a patch belongs to exactly one pillar, and the rules for what it may touch depend on which one. A visual patch may restyle and may not change logic (INV-3, section 7).

The order matters too. Fixes are applied visual first, then functional, then security, then production. The audit of a fix branch refuses commits that arrive in any other order.

### 3.3 How this project does it

The list is one constant, and its order is the order of work.

`packages/core/src/types.ts`:

```ts
export const PILLARS = ["visual", "functional", "security", "prod"] as const;
export type Pillar = (typeof PILLARS)[number];
```

`as const` tells TypeScript to treat the array as exactly these four strings, in this order, forever. The second line builds a type from it, so `Pillar` can only be one of the four. Misspell a pillar anywhere in the code and the type checker refuses it.

The scorecard gives each pillar a share of the overall score.

`packages/core/src/scorecard.ts`:

```ts
export const PILLAR_WEIGHT: Record<Pillar, number> = {
  visual: 0.2,
  functional: 0.25,
  security: 0.35,
  prod: 0.2,
};
```

Security counts most. These weights are provisional: the plan gives none, and Gate B is where they are tuned against the fixture apps ([chapter 03](03-evidence-the-scorecard-and-the-run-store.md), CON-031).

Now the plain statement of where things stand. **No pillar scanner exists yet.** The plan's layout has a package per pillar (`pillar-visual`, `pillar-functional`, `pillar-security`, `pillar-prod`). None of those directories is in the repository. What Phase 0 built for the pillars is the vocabulary (this constant), the scoring weights, the commit order, and, for the visual pillar only, the guard that checks its patches. The scanners are tasks `P1-02` to `P1-05`.

### 3.4 What goes wrong without it

Without pillars, a "fix everything" change touches styles, handlers, database rules and build settings together. You could not review it, and you could not keep the security part while throwing away a restyle you dislike. With pillars, each commit is one kind of change and can be kept or dropped alone.

## 4. Invariants as the design philosophy (CON-004)

### 4.1 The idea

An invariant is a rule that must hold at all times, whatever else changes. The build plan opens with six of them, before any feature, under the heading "Hard Invariants (Enforced by Code & Tests)". The words in brackets are the point. An invariant here is not a line in a style guide. Each one has a module that makes the wrong thing impossible or refused, and a named test that fails if someone weakens that module.

### 4.2 Why it matters here

Unvibe is a tool that changes other people's code and runs other people's code. The six invariants are the six promises that make that acceptable: it will not break what works, it will not report what it cannot prove, a restyle will not touch logic, it will not cheat to get a green build, it will not let a stranger's code near your machine, and it will not move your branches. Every design choice in the later chapters traces back to one of these.

### 4.3 How this project does it

The whole map is one table. It is the README's table with the test counts from the Gate A report added.

| ID | Invariant | Module in `packages/core/src/` | Test | Tests in it |
| --- | --- | --- | --- | --- |
| `INV-1` | First, do no harm | `fence.ts` | `T-FENCE-1`, `tests/invariants/fence.docker.test.ts` | 7 |
| `INV-2` | Evidence before opinion | `evidence.ts` | `T-EVID-1`, `tests/invariants/evid.test.ts` | 10 |
| `INV-3` | Isolated pillar mutations | `diff_guard.ts` | `T-ISOL-1`, `tests/invariants/isol.test.ts` | 35 |
| `INV-4` | Zero escape-hatch cheating | `nocheat.ts` | `T-NOCHEAT-1`, `tests/invariants/nocheat.test.ts` | 18 |
| `INV-5` | The target app is untrusted code | `sandbox.ts` | `T-SANDBOX-1`, `tests/invariants/sandbox.docker.test.ts` and `browser.test.ts` | 13 and 4 |
| `INV-6` | Atomic, reversible commits | `worktree.ts` | `T-GIT-1`, `tests/invariants/git.test.ts` | 8 |

A test name such as `T-FENCE-1` comes from the plan. In the repository it is the title of a `describe` block (a named group of test cases), and the number in the last column is how many cases the group holds.

There is one more working rule that keeps the table honest. After changing any of these six modules, you break the code on purpose once and confirm the matching test fails, then put it back (`CLAUDE.md`, "Never weaken an invariant to get green"). A test that cannot fail proves nothing. The Gate A report lists three such deliberate breaks and which tests caught them ([chapter 07](07-tech-stack-and-working-rules.md), CON-076).

### 4.4 What goes wrong without it

Rules that live only in a document erode. The first time a deadline is close, someone lets a patch through "just this once". When the rule is a function that throws and a test that goes red, there is no "just this once": the build fails until the rule holds again.

The next six sections take the invariants one at a time. Each is short here, and each points to the chapter that teaches it in depth.

## 5. INV-1 First, do no harm (CON-005)

Every page that worked before a fix must still work after it. The plan's wording: any patch that breaks a baseline check or the build "is automatically rolled back in its worktree".

The mechanism is called the regression fence. Before any change, a real browser loads each page of the running app and writes down what works: the page answers, it shows a heading and text, it shows controls, it raises no error. That record is the baseline. After every patch the app is rebuilt and walked again. The end of the function that applies one patch shows the two places a patch can die after it has been built.

`packages/core/src/fence.ts`, function `applyFencedPatch`:

```ts
  const deploy = await sandbox.deploy();
  if (!deploy.ok) {
    outcome.buildLog = deploy.logs.split("\n").slice(-40).join("\n");
    return reject(deploy.stage === "build" ? "build" : "start", true);
  }

  const fence = await verifyBaseline(sandbox.appUrl, baseline);
  if (!fence.ok) {
    outcome.regressions = fence.regressions;
    return reject("regression", true);
  }
```

`reject` resets the checkout to the commit before the patch and redeploys the app from it. Nobody is asked. The decision is the browser's, not a model's.

Without this rule you get the death spiral of section 2: each fix is judged only by whether it did what it meant to, never by what it broke.

Enforced by `T-FENCE-1`, which throws a build-breaking patch, a page-crashing patch, a page-hiding stylesheet and a patch that leaves behind files git ignores at a fixture app, and checks each is rolled back. Taught in [chapter 04](04-worktrees-and-the-regression-fence.md).

## 6. INV-2 Evidence before opinion (CON-006)

No finding enters a report without something a machine can check. The plan lists four acceptable things: an exact `file:line` in the syntax tree, a browser measurement, a captured error or failed response, or a replayable HTTP exploit. It also says what is not acceptable: "LLM prose opinions alone are banned".

A finding is one reported defect. Every finding in Unvibe passes through one function, and that function has two halves: is the shape right, and does the proof actually show something.

`packages/core/src/evidence.ts`, function `validateFinding`:

```ts
export function validateFinding(input: unknown, ctx: EvidenceContext = {}): Finding {
  const parsed = FindingSchema.safeParse(input);
  if (!parsed.success) {
    throw new EvidenceError(
      parsed.error.issues.map((i) => `${i.path.join(".") || "(root)"}: ${i.message}`),
    );
  }
  const finding = parsed.data;
  if (!finding.ruleId.startsWith(`${finding.pillar}/`)) {
    throw new EvidenceError([
      `ruleId "${finding.ruleId}" does not belong to pillar "${finding.pillar}"`,
    ]);
  }
  const issues = checkProof(finding.proof, ctx);
  if (issues.length > 0) throw new EvidenceError(issues);
  return finding;
}
```

The input type is `unknown`: the function trusts nothing about what it is handed. There is no proof kind called "opinion" for it to accept.

Without this rule a report fills with "this looks insecure" lines that cost you an hour each to disprove, and the one real hole is lost among them.

Enforced by `T-EVID-1`, which feeds the validator findings with no proof, with prose dressed as proof, and with proofs that do not match the file or do not show a violation. Taught in [chapter 03](03-evidence-the-scorecard-and-the-run-store.md).

## 7. INV-3 Isolated pillar mutations (CON-007)

A visual fix may edit styling, design tokens, layout and UI copy. It must not alter business logic, auth, database queries or API handlers. "Mutation" here just means a change to the code.

This is the invariant aimed straight at "fixing CSS breaks auth". The diff guard looks at every file a visual patch changed and decides, by parsing, whether the patch stayed on the visual side. It is default deny: a file is refused unless it is a kind the guard knows how to clear. The first thing it checks is the path.

`packages/core/src/diff_guard.ts`, function `checkVisualChanges`:

```ts
  for (const change of changes) {
    const { path } = change;
    const forbidden = isForbidden(path);
    if (forbidden) {
      out.push({
        rule: "forbidden-file",
        file: path,
        detail: `the visual pillar may not touch ${forbidden[1]}`,
      });
      continue;
    }
    if (STYLE_FILE.test(path) || ASSET_FILE.test(path) || HARMLESS_FILE.test(path)) continue;
```

Route handlers, middleware, SQL, `package.json` and tests are forbidden outright. Stylesheets and images pass. Component files (`.tsx`, `.jsx`) get the careful treatment: the guard compares the syntax trees of the old and new version and requires everything that is not presentation to be unchanged.

Without this rule a "restyle" can quietly remove a sign-in check or widen a database query, and the diff looks like hundreds of harmless class-name edits.

Enforced by `T-ISOL-1`, whose rejected cases are each a way of hiding a logic change inside a styling patch. Taught in [chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md).

## 8. INV-4 Zero escape-hatch cheating (CON-008)

A fix may not make a failing build pass by switching the checker off. An escape hatch is any line that tells a tool to stop complaining: `@ts-ignore` silences the type checker for one line, `eslint-disable` silences the linter, a cast to `any` tells TypeScript to stop checking a value, and deleting a failing test removes the complaint altogether.

Models reach for these constantly, because they do make the error go away. The no-cheat scanner reads what a patch changed and names each kind of cheat it found. The list of names is the clearest summary of what counts.

`packages/core/src/nocheat.ts`, interface `CheatViolation`:

```ts
export interface CheatViolation {
  rule:
    | "ts-suppression"
    | "lint-suppression"
    | "any-escape"
    | "test-deleted"
    | "test-removed"
    | "test-skipped"
    | "assertion-removed"
    | "build-check-disabled"
    | "tsconfig-weakened"
    | "script-neutered"
    | "lint-config-weakened";
  file: string;
  line?: number;
  detail: string;
}
```

The scan runs before the patch is built, so a cheating patch costs no build time.

Without this rule "the build is green" stops meaning anything. One of the fixture apps shows the end state: its build passes only because its config tells Next.js to ignore type errors.

Enforced by `T-NOCHEAT-1`. Taught in [chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md).

## 9. INV-5 The target app is untrusted code (CON-009)

The target is the repository you point Unvibe at. It is somebody's generated code, with dependencies nobody read. To audit it, Unvibe has to build it and run it. The invariant says it runs only inside an isolated container, with mock credentials, and with no path to anything it could harm. A container is a process that Docker runs with its own filesystem and its own network, apart from your machine's.

The settings that make the container a cage are visible in the command that starts it.

`packages/core/src/sandbox.ts`, method `deploy`:

```ts
      "--network",
      this.internalNet,
      "--network-alias",
      "app",
      "--user",
      "node",
      "--workdir",
      APP_DIR,
      "--cap-drop",
      "ALL",
      "--security-opt",
      "no-new-privileges",
      "--memory",
      limits.memory ?? "2g",
      "--cpus",
      limits.cpus ?? "2",
      "--pids-limit",
      String(limits.pids ?? 512),
```

Read it as a list of things the app does not get: no ordinary network (only an internal one), no root user, no special powers (`--cap-drop ALL`), no way to gain any, and a ceiling on memory, processor and process count. What is missing from the command matters as much: there is no `-v` flag, so no folder of your machine is visible inside.

Without this rule, auditing a stranger's repository means running a stranger's install scripts on the laptop that holds your SSH keys and cloud credentials.

Enforced by `T-SANDBOX-1`, which runs a hostile app that tries to read and reach everything, and checks it finds nothing. Phase 0 also produced a real finding here: a standard "internal" Docker network still lets a container reach services on the host. Taught in [chapter 02](02-the-sandbox.md).

## 10. INV-6 Atomic, reversible commits (CON-010)

Fixes land on a dedicated branch named `unvibe/fix-<run_id>`, as separate commits per pillar, and are never force-pushed over `main`. "Atomic" means each commit is one complete change of one kind. "Reversible" means you can undo or drop any one of them without the others.

Unvibe never edits your checkout. It works in a git worktree, which is a second working folder of the same repository on its own branch. Every commit it makes is labelled.

`packages/core/src/worktree.ts`, function `commitPillar`:

```ts
  const message = [
    `unvibe(${pillar}): ${subject}`,
    "",
    ...(body ? [body.trim(), ""] : []),
    `${PILLAR_TRAILER}: ${pillar}`,
    `${RUN_TRAILER}: ${wt.runId}`,
  ].join("\n");
  await git(wt.dir, ["commit", "--no-verify", "-m", message]);
```

A trailer is a `Key: value` line at the end of a commit message that tools can read back. Here every commit says which pillar it belongs to and which run made it. As for force-pushing: the module contains no push of any kind, so there is nothing that could overwrite a branch on a server.

Without this rule you would find the tool's changes mixed into your own unfinished work, on your own branch, with no clean way to take only the part you want.

Enforced by `T-GIT-1`, which also checks that the repository's own git hooks never run. Taught in [chapter 04](04-worktrees-and-the-regression-fence.md).

## 11. The gates A to D (CON-011)

### 11.1 The idea

A gate is a checkpoint at the end of a phase with pass criteria written down before the work starts. At a gate the work stops, the evidence is written up, and you decide whether the next phase may begin.

### 11.2 Why it matters here

The plan is written to be carried out by an autonomous coding session, which means long stretches of work with no person watching. Gates are how you stay in control of that. They also fix the order of risk. Gate A is about safety and comes first: nothing that runs or changes a target may be built on a sandbox that has not been shown to hold. The plan's "if it fails" column for Gate A says exactly that: "Block all execution until container isolation passes".

### 11.3 How this project does it

The four gates, from the plan's table, with their state.

| Gate | Pass criteria (from `docs/PLAN.md`) | State on 2 December 2026 |
| --- | --- | --- |
| A: Sandbox safety | `T-SANDBOX-1` through `T-GIT-1` green. The target cannot read the host's `~/.ssh`, `~/.aws` or `.env` | Criteria met on one machine. **Waiting for your review** |
| B: Audit precision and recall | Detects 25 of 25 planted flaws across the fixture apps, under 5% false positives, zero findings without machine-verifiable proof | Not started |
| C: Fenced remediation | `unvibe fix` lifts all 3 fixture apps from under 30 to over 90 out of 100, 0 regressions, 0 `@ts-ignore` cheats | Not started |
| D: Wild repo validation | Tested on 5 real vibe-coded GitHub repositories without crashing or corrupting git state | Not started |

Two words from Gate B: **recall** is the share of real defects that were found, and a **false positive** is a finding that is not a real defect.

The rule that work stops is in the repository's working rules (`CLAUDE.md`, section "The gate"): "Stop at every Gate in the plan and write `docs/gates/gate-<x>.md` for the owner. Do not start the next phase until the owner has signed the gate."

For Gate A that file is `docs/gates/gate-a.md`. It has the test table, how the claim about `~/.ssh` was tested, the deliberate breaks, ten things not covered, and four decisions for you. The first three of those decisions are: sign the gate or say what is missing, accept or change the departures from the plan, and run `make check` on your own machine, because so far it has only run on the Linux machine it was built on.

### 11.4 What goes wrong without it

Without gates, an unattended build runs on. It would be writing auto-fixers before anyone had confirmed that the sandbox they run in is safe, or that the audit they depend on finds what it should. A defect in an early layer then sits under everything built on top of it.

## 12. The roadmap, the tasks, and where the project stands (CON-012)

### 12.1 The idea

The roadmap is four phases, each ending at a gate, cut into thirteen ordered tasks. Each task has an ID (`P0-01`, `P1-04`), the tasks it depends on, and a "done when" line that can be checked.

### 12.2 Why it matters here

The task IDs are how every other document refers to work. When a chapter says something "arrives in `P1-03`", this is the list it means. The list also tells you honestly how much of Unvibe exists: three tasks out of thirteen.

### 12.3 How this project does it

The task names are shortened from the plan. The states are from `docs/PROGRESS.md`.

| ID | Task | Ends at | State |
| --- | --- | --- | --- |
| `P0-01` | Monorepo, Makefile, pre-commit, SQLite run store, core types | | Done |
| `P0-02` | Three broken fixture apps with 25 planted defects | | Done |
| `P0-03` | `sandbox.ts`, `worktree.ts`, `fence.ts`, `diff_guard.ts` | Gate A | Done |
| `P1-01` | Stack scanner: detect the framework, map routes, tables and endpoints | | Not started |
| `P1-02` | Visual scanners | | Not started |
| `P1-03` | Functional scanners | | Not started |
| `P1-04` | Security scanners, including the two-tenant prober | | Not started |
| `P1-05` | Production scanners and the `unvibe audit` command | Gate B | Not started |
| `P2-01` | The patcher: a model proposes a diff inside a file allow-list | | Not started |
| `P2-02` | Visual remediator and the design-token compiler | | Not started |
| `P2-03` | Functional, security and production remediators, and generated end-to-end tests | Gate C | Not started |
| `P3-01` | The local web UI | | Not started |
| `P3-02` | Trials on 5 real public repositories | Gate D | Not started |

Phase 1 is blocked on your signature at Gate A. `docs/PROGRESS.md` says so in one line: "Not started. Blocked on Gate A."

What "done" means for Phase 0 is recorded as numbers. From `docs/PROGRESS.md`: on 2 December 2026 `make check` ran 122 tests that need no Docker and 35 that do, all passing. From the Gate A report: all three fixture apps boot in the sandbox, and 8 of the security defects planted in them are attacked over HTTP in a test and confirmed real. The other 17 planted defects are tied to exact text in the fixture source but have not yet been found by any tool. Finding them is Phase 1's job and Gate B's measure.

One decision the gate asked of you is already made. On 3 December 2026 you chose the model provider: the Anthropic API as the plan says, or OpenRouter running on free models. The layer that makes that choice a setting was built the same day, ahead of Phase 2 but without any patcher in it ([chapter 09](09-model-providers.md)).

Phase 0 also left work for later tasks, in the "Carried forward" table of `docs/PROGRESS.md`. [Chapter 08](08-bugs-and-known-gaps.md) goes through it.

### 12.4 What goes wrong without it

Without "done when" lines, a task is done when it feels done. Without an honest state column, a repository full of well-named empty folders looks finished. This one creates a folder only when a task fills it, so the tree on disk is the progress report.

## 13. The repository map (CON-013)

### 13.1 The idea

The Unvibe repository is a monorepo: one repository that holds several packages which are versioned and tested together. A package is a folder with its own `package.json` that other code can import by name.

### 13.2 Why it matters here

Every chapter cites files by path. This section is where you learn the shape once, so a path such as `packages/core/src/stacks/supabase_lite.ts` tells you something before you open it.

### 13.3 The map as it is on disk

At commit `dcad2f3`, on the branch `claude/vigilant-dirac-bzazub`:

```text
README.md  CLAUDE.md  Makefile  package.json  pnpm-workspace.yaml  pnpm-lock.yaml
tsconfig.base.json  tsconfig.json  vitest.config.ts  eslint.config.js
.prettierrc.json  .prettierignore  .pre-commit-config.yaml  .gitignore  local.mk.example
packages/
  core/src/
    types.ts            Finding, Proof, Scorecard, the PILLARS constant
    evidence.ts         validateFinding, AuditReport                      INV-2
    scorecard.ts        the 0 to 100 arithmetic
    run_store.ts        the SQLite store of runs, findings and events
    exec.ts             runs a child process, never through a shell
    git.ts              every git call against a target, hooks off
    changes.ts          what a patch changed, as before and after text
    worktree.ts         the fix branch and per-pillar commits             INV-6
    nocheat.ts          the escape-hatch scanner                          INV-4
    diff_guard.ts       the visual diff guard                             INV-3
    sandbox.ts          the Docker sandbox                                INV-5
    gateway_script.ts   the program that runs in the gateway container
    fence.ts            the baseline and the fenced patch                 INV-1
    stacks/             postgres.ts, supabase_lite.ts, mock_llm.ts: the backends a target needs
    llm/                the model providers: Anthropic, or OpenRouter on free models
  cli/src/
    index.ts            the unvibe command
    commands/doctor.ts  checks that this machine can run the sandbox
    commands/llm.ts     unvibe llm models and unvibe llm check
tests/
  unit/                 scorecard, run store, CLI, the model providers
  live/                 the opt-in check against the real OpenRouter (make check-live)
  invariants/           evid, isol, nocheat, git, browser, sandbox.docker, fence.docker
  helpers/temp_repo.ts  throwaway git repositories for tests
  fixtures/
    apps/               saas-dashboard, ai-wrapper, marketplace, spy-app
    registry.ts         how to run each fixture in the sandbox
    planted-defects.json  the 25 planted defects
    planted.test.ts     keeps that list true to the source
    boot.docker.test.ts boots all three and attacks the security defects
docs/
  PLAN.md  PROGRESS.md  API_NOTES.md
  adr/    0001 to 0005
  gates/  gate-a.md
```

Things worth noticing:

- **Two packages, not eight.** `@unvibe/core` holds every invariant. `@unvibe/cli` depends on it and has one command, `doctor`. The pillar packages, the stack scanner and the web UI are not there.
- **One module per invariant.** Five of the six invariants map to one file with the obvious name. The sixth, INV-2, is split between the data shapes in `types.ts` and the checks in `evidence.ts`.
- **A file name ending in `.docker.test.ts`** is a test that needs Docker. `make check-fast` skips those; `make check` runs everything ([chapter 07](07-tech-stack-and-working-rules.md), CON-069 and CON-071).
- **The fixture apps are not part of the workspace.** They are separate npm projects, broken on purpose, and the linter, formatter and type checker are all told to leave them alone. `spy-app` is different from the other three: it is not under audit. It is the hostile program `T-SANDBOX-1` runs.
- **The `main` branch holds only `docs/PLAN.md`.** Everything else is on the work branch until you review it ([chapter 07](07-tech-stack-and-working-rules.md), CON-077).

### 13.4 What goes wrong without it

A layout that mirrors the plan before the code exists misleads in both directions: it suggests work is done that is not, and it buries the few files that matter among stubs. The CLI's own source states the rule the repository follows: "a command that exists should work" (`packages/cli/src/index.ts`).

---

## Where the docs and the code differ

The build plan is `docs/PLAN.md`. Where it and the code disagree, this folder teaches the code. Most of these are recorded in `docs/adr/0004-departures-from-the-plan.md`, which needs your agreement at Gate A.

> **Docs and code differ.** The plan's layout shows eight packages and a `presets/design-systems/` folder. The repository has two packages, `core` and `cli`, and no presets folder. A package is created by the task that fills it (ADR 0004, first row).

> **Docs and code differ.** The plan's CLI has `audit`, `fix`, `verify`, `report` and `ui`. The CLI has `doctor`, which the plan does not mention. Running `unvibe audit` today prints `Unknown command "audit"` and exits with code 2 (`tests/unit/cli.test.ts`).

> **Docs and code differ.** The plan puts the diff guard in two places: `core/diff_guard.ts` in the layout and `visual/diff_guard.ts` in the INV-3 row. It lives in `packages/core/src/diff_guard.ts`, because the fence calls it (ADR 0002).

> **Docs and code differ.** The plan's fixtures are in `tests/fixtures/`. They are one level down, in `tests/fixtures/apps/`, with the registry and the defect list beside them (ADR 0004).

> **Docs and code differ.** INV-5 in the plan allows network egress "restricted to localhost + approved test endpoints". The sandbox as built allows no route out at all, and there is no list of approved endpoints yet. A build that needs to download something fails (Gate A report, "What is not covered", item 6).

> **Docs and code differ.** INV-4 in the plan bans `any` casts "on auth payloads". The scanner bans any new `any` anywhere, because a scanner cannot reliably tell which value is an auth payload (ADR 0004).

> **Docs and code differ, not recorded in an ADR.** The plan's stack table names `ts-morph`, `tree-sitter`, `postcss` and `sql-parser-cst` for static analysis. None of them is a dependency. The two modules that parse code, `diff_guard.ts` and `nocheat.ts`, use the `typescript` package's own compiler API directly. The plan's tools belong to the Phase 1 scanners, which do not exist yet, so this may resolve itself, but ADR 0004 does not list it.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-001 | The 80% vibe wall: the four ways a generated app falls short | [Section 1](#1-the-80-vibe-wall-con-001) |
| CON-002 | Why "make this production ready" fails (the death spiral) and Unvibe's four steps | [Section 2](#2-why-make-this-production-ready-fails-and-unvibes-four-steps-con-002) |
| CON-003 | The four pillars: visual, functional, security, production | [Section 3](#3-the-four-pillars-con-003) |
| CON-004 | Invariants as the design philosophy, each enforced by code and a named test | [Section 4](#4-invariants-as-the-design-philosophy-con-004) |
| CON-005 | INV-1 First, do no harm | [Section 5](#5-inv-1-first-do-no-harm-con-005) |
| CON-006 | INV-2 Evidence before opinion | [Section 6](#6-inv-2-evidence-before-opinion-con-006) |
| CON-007 | INV-3 Isolated pillar mutations | [Section 7](#7-inv-3-isolated-pillar-mutations-con-007) |
| CON-008 | INV-4 Zero escape-hatch cheating | [Section 8](#8-inv-4-zero-escape-hatch-cheating-con-008) |
| CON-009 | INV-5 The target app is untrusted code | [Section 9](#9-inv-5-the-target-app-is-untrusted-code-con-009) |
| CON-010 | INV-6 Atomic, reversible commits | [Section 10](#10-inv-6-atomic-reversible-commits-con-010) |
| CON-011 | The gates A to D | [Section 11](#11-the-gates-a-to-d-con-011) |
| CON-012 | The roadmap, the tasks, and where the project stands (Phase 0 at Gate A) | [Section 12](#12-the-roadmap-the-tasks-and-where-the-project-stands-con-012) |
| CON-013 | The repository map: packages, tests, fixtures, docs | [Section 13](#13-the-repository-map-con-013) |

## Check your understanding

1. A model reads a fixture app and reports: "The orders API looks like it has no ownership check. Severity: critical." Why can that sentence not enter an Unvibe report as it stands, and what would have to come with it?
2. A visual patch changes forty class names in `app/dashboard/page.tsx` and one line in `supabase/migrations/0001_init.sql`. Which invariant is at stake, which rule fires, and does the patch get built?
3. A functional patch fixes a type error by adding `// @ts-ignore` above the line. The build would now pass. What happens to the patch, and at what point?
4. Phase 0 is "done". Can you run `unvibe audit` on one of your own apps today? Say what exists and what does not, in terms of the four steps.
5. Why does Gate A come before any scanner or fixer is written, and what are you being asked to do at it?
6. You look at the `main` branch on GitHub and see one file. Where is everything else, and why?

<details>
<summary>Answers</summary>

1. INV-2, evidence before opinion. The sentence is prose, and `validateFinding` in `packages/core/src/evidence.ts` accepts no proof kind for prose. It would need one of the four proofs. For this defect the fitting one is an exploit: the requests and responses in which one user reads another user's order, with a marker value that only the victim owned. `tests/fixtures/boot.docker.test.ts` does exactly that by hand for the marketplace fixture (the test named "MP-04 is real"). `T-EVID-1` in `tests/invariants/evid.test.ts` has the case "rejects prose dressed up as proof".
2. INV-3, isolated pillar mutations. The forty class-name edits are fine. The SQL file matches a forbidden path, so `checkVisualChanges` in `packages/core/src/diff_guard.ts` reports `forbidden-file`. The patch is rejected at the guard stage and rolled back without being built: in `applyFencedPatch` the guard runs before `sandbox.deploy()`. `T-ISOL-1` has this very case in its last test, and `T-FENCE-1` has the test "refuses a 'visual' patch that edits the server, without building it".
3. INV-4. `scanForCheats` runs first in `applyFencedPatch` (`packages/core/src/fence.ts`), reports a `ts-suppression` violation with the file and line, and the patch is rejected at stage `cheat` and rolled back. It is never built, so the fact that the build would pass never comes into it. `T-NOCHEAT-1` in `tests/invariants/nocheat.test.ts` covers each suppression comment.
4. No. The command does not exist: the CLI has only `doctor`, and `tests/unit/cli.test.ts` checks that `audit` is rejected with exit code 2. What exists is the rule for findings (step 1) with no scanner to produce any, the fence (step 2) for pages a signed-out visitor can load, the worktree and the two patch guards (step 3) with nothing that writes a patch, and the sandbox and scorecard arithmetic (step 4). Section 2.3 has the table.
5. Because everything after it runs or changes a target, and that is only acceptable if the sandbox holds. The plan's "if it fails" entry for Gate A is "Block all execution until container isolation passes". You are asked to sign the gate or say what is missing, to accept or change the departures in ADR 0004, to run `make setup`, `pnpm run unvibe doctor` and `make check` on your own machine, and, later, to choose the model provider for Phase 2 (`docs/gates/gate-a.md`, "Decisions for the owner").
6. On the branch `claude/vigilant-dirac-bzazub`. `main` holds only the first commit, `76d6988`, which adds `docs/PLAN.md`. Phase 0 is three commits on the work branch: `413131a` (the code, fixtures and tests), `4876a2f` (the documents and the Gate A report) and `e07ec5c` (five defects found while writing this folder, fixed and tested). It stays there until you have reviewed it. [Chapter 07](07-tech-stack-and-working-rules.md), CON-077.

</details>
