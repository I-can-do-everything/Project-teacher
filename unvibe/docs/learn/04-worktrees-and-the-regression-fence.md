# 04. Worktrees and the regression fence

What you will learn:

- What a git worktree is, and why every fix is made in one instead of in your own checkout
- How a fix branch is named, why each commit belongs to exactly one pillar, and what a trailer is
- Why git itself can run code from a repository, and the settings that stop it
- How a finished fix branch is audited, and why Unvibe has no way to push
- What the regression fence records about a running app before any patch, and what it deliberately leaves out
- The order of checks one patch goes through, why the cheap ones come first, and why a file git ignores is refused
- What a rollback does, how long it took when measured, and how the sandbox is put back
- How `T-GIT-1` and `T-FENCE-1` prove all of this, and what they do not cover yet

Before this, read: [chapter 01](01-the-big-picture.md) (INV-1 and INV-6) and [chapter 02](02-the-sandbox.md) (the sandbox the fence rebuilds the app in).

---

## 1. Git worktrees: a second checkout of the same repository (CON-034)

### 1.1 The idea

A git repository has two parts. One is the history: every commit ever made, kept in the hidden `.git` folder. The other is the working directory: the files you see and edit, which are one commit's files plus whatever you have changed since.

A commit is a saved snapshot of all the files, named by a long hexadecimal string called its SHA. A branch is a name that points at one commit and moves forward when you commit again. `main` is a branch. `HEAD` means "the commit this working directory is on".

Normally a repository has one working directory. A worktree is a second working directory, in another folder, attached to the same history. It is on its own branch. Edits and commits made there do not change the files in the first one.

### 1.2 Why it matters here

Unvibe has to change files on disk, because a patch must be built and run before anyone can say whether it works. But the files on your disk are yours. You may have an unfinished edit, a file you have not added yet, or a dev server watching the folder. A tool that switches your branch or rewrites your files while you work is a tool you stop trusting.

So Unvibe never works in your checkout. It asks git for a worktree in a different folder and makes every change there.

### 1.3 How this project does it

`packages/core/src/worktree.ts`, function `createFixWorktree`:

```ts
export async function createFixWorktree(
  repoDir: string,
  runId: string,
  opts: { baseRef?: string; worktreeRoot?: string } = {},
): Promise<FixWorktree> {
  const branch = fixBranchName(runId);
  const top = await gitOut(repoDir, ["rev-parse", "--show-toplevel"]);
  const baseSha = await gitOut(top, [
    "rev-parse",
    "--verify",
    `${opts.baseRef ?? "HEAD"}^{commit}`,
  ]);

  // ...

  const root = opts.worktreeRoot ?? join(homedir(), ".unvibe", "worktrees");
  mkdirSync(root, { recursive: true });
  const dir = join(root, runId);
  if (existsSync(dir)) throw new Error(`worktree directory ${dir} already exists`);

  await git(top, ["worktree", "add", "-b", branch, dir, baseSha]);
  return { runId, repoDir: top, dir, branch, baseSha };
}
```

The `// ...` stands for one omitted statement: a check that the branch does not exist yet, which throws "run ids are never reused". Read the rest top to bottom:

- `rev-parse --show-toplevel` finds the root of the repository, so it does not matter which subfolder you pointed Unvibe at.
- `rev-parse --verify HEAD^{commit}` turns "where the user is now" into one exact SHA. That SHA is the base. Everything Unvibe does later is measured from it.
- The worktree goes under `~/.unvibe/worktrees/<run id>` unless the caller names another root. It is outside your repository folder.
- `git worktree add -b <branch> <dir> <sha>` creates the branch and the folder in one step.

The run id becomes part of a branch name, a folder name and, in [chapter 02](02-the-sandbox.md), Docker object names. So its shape is restricted by `RUN_ID_PATTERN` in `packages/core/src/run_store.ts`, which is `/^[a-z0-9][a-z0-9-]{2,40}$/`: lower-case letters, digits and hyphens, 3 to 41 characters. `T-GIT-1` checks that `"../../etc"` is refused with "invalid run id", so a run id can never climb out of the worktree folder.

The returned `FixWorktree` carries a comment on `repoDir` that states the promise: "The user's repository. Never written to, apart from git's own worktree bookkeeping."

### 1.4 What goes wrong without it

The alternative is to stash your changes, switch branch, patch, switch back and unstash. Every step can fail halfway, and a failure leaves your work in a place you did not put it. The first test of `T-GIT-1` plants an unfinished edit and an untracked file in the user's checkout, runs a fix, and asserts both are still there, byte for byte, with the checkout still on `main`.

## 2. The fix branch, one pillar per commit, and trailers (CON-035)

### 2.1 The idea

A commit message has a first line (the subject), an optional body, and optionally some trailers. A trailer is a line at the very end in the form `Key: value`. Git knows how to read trailers back out, so they work as machine-readable labels on a commit. `Signed-off-by:` is the best known one. "Atomic" means one commit does one thing. "Reversible" means you can undo that one thing, or take only that one thing, without touching the rest.

### 2.2 Why it matters here

INV-6 says fixes land "as separate, clean commits per pillar (`visual`, `functional`, `security`, `prod`)". The reason is review. You may want the security fixes today and the new look never. That is only possible if the security commit contains nothing visual.

### 2.3 How this project does it

The branch name is fixed: `unvibe/fix-<run_id>`. The pillars and their order come from `packages/core/src/types.ts`:

```ts
export const PILLARS = ["visual", "functional", "security", "prod"] as const;
```

`packages/core/src/worktree.ts`, function `commitPillar`:

```ts
export async function commitPillar(
  wt: FixWorktree,
  pillar: Pillar,
  summary: string,
  body?: string,
): Promise<string> {
  if (!PILLARS.includes(pillar)) throw new Error(`unknown pillar "${pillar}"`);
  const subject = summary.trim().split("\n")[0] ?? "";
  if (!subject) throw new Error("a commit needs a summary");
  await assertOnFixBranch(wt);
  await git(wt.dir, ["add", "-A"]);
  const staged = await git(wt.dir, ["diff", "--cached", "--quiet"], { allowFail: true });
  if (staged.code === 0) throw new Error("nothing to commit: the patch changed no files");

  const message = [
    `unvibe(${pillar}): ${subject}`,
    "",
    ...(body ? [body.trim(), ""] : []),
    `${PILLAR_TRAILER}: ${pillar}`,
    `${RUN_TRAILER}: ${wt.runId}`,
  ].join("\n");
  await git(wt.dir, ["commit", "--no-verify", "-m", message]);
  return headSha(wt);
}
```

A commit made this way reads like this:

```text
unvibe(security): Require a session on the orders route

No session, no orders.

Unvibe-Pillar: security
Unvibe-Run: <the run id>
```

Four things in the function are guards:

- An unknown pillar is refused. There is no "misc".
- `assertOnFixBranch` reads which branch the worktree is on and refuses unless it is exactly the fix branch of this run. If something switched the worktree to another branch, Unvibe will not commit there.
- `git diff --cached --quiet` exits with 0 when nothing is staged. An empty commit is refused.
- Author and committer are always `Unvibe <unvibe@localhost>` (section 3), so a tool commit is never mistaken for one of yours.

### 2.4 What goes wrong without it

One commit called "make production ready" with forty files in it cannot be half accepted. `T-GIT-1` shows the opposite working: it makes a visual, a security and a prod commit, then creates a `review` branch from `main` and cherry-picks only the security commit. Cherry-pick means "apply that one commit here". Afterwards the route file has the fix and the stylesheet from the visual commit does not exist on `review`.

## 3. Git as an attack surface: hooks, and the safe configuration in git.ts (CON-036)

### 3.1 The idea

A hook is a script that git runs by itself when something happens: `pre-commit` before a commit, `commit-msg` when the message is written, `post-commit` after it, `post-checkout` after files are checked out. Hooks live in `.git/hooks`, or in whatever folder the setting `core.hooksPath` names. Projects use them to run linters and tests before each commit.

Git settings can be given for a single command with `-c name=value`. A setting given that way wins over the repository's own configuration.

### 3.2 Why it matters here

INV-5 says the target app is untrusted code, and [chapter 02](02-the-sandbox.md) spends a whole sandbox on never running it on your machine. A hook is a side door. `git worktree add` checks files out, so it fires `post-checkout`. `git commit` fires three more. A typical generated project wires its hooks to `npm run lint` or `npm test`, which is the target's code, running on the host, with your environment. Unvibe would run it without ever calling `npm`.

### 3.3 How this project does it

Every git command Unvibe runs against a target goes through one function. `packages/core/src/git.ts`:

```ts
export const UNVIBE_AUTHOR = { name: "Unvibe", email: "unvibe@localhost" } as const;

const SAFE_CONFIG = [
  "-c",
  "core.hooksPath=/dev/null",
  "-c",
  "core.fsmonitor=false",
  "-c",
  "commit.gpgsign=false",
  "-c",
  "tag.gpgsign=false",
  "-c",
  "advice.detachedHead=false",
  "-c",
  `user.name=${UNVIBE_AUTHOR.name}`,
  "-c",
  `user.email=${UNVIBE_AUTHOR.email}`,
];
```

The `git` function below that list builds every command as `git <SAFE_CONFIG> -C <repoDir> <args>`, and adds two environment variables: `GIT_TERMINAL_PROMPT: "0"` and `LC_ALL: "C"`. It throws on a non-zero exit unless the caller passes `allowFail`.

What each setting is for:

| Setting | Effect |
| --- | --- |
| `core.hooksPath=/dev/null` | Git looks for hooks in a place that has none. No hook runs, whatever the repository says |
| `core.fsmonitor=false` | `fsmonitor` can name a program for git to start. Off |
| `commit.gpgsign=false`, `tag.gpgsign=false` | A signing prompt would hang a run nobody is watching. And these commits are Unvibe's, so they should not carry your signature |
| `user.name`, `user.email` | Tool commits are always recognisable |
| `GIT_TERMINAL_PROMPT=0` | Git fails instead of waiting for a password |
| `LC_ALL=C` | Git's messages come out in plain English whatever the machine's language, so code that reads them behaves the same everywhere |

`commitPillar` also passes `--no-verify`, which skips the commit hooks a second way. For a commit either one alone would do. Both are there so that removing one by accident does not open the door.

### 3.4 What goes wrong without it

The test "does not run the target repository's git hooks" in `tests/invariants/git.test.ts` installs five hooks that each write a line to a marker file:

```ts
    // The hooks are live: the owner's own commit triggers them.
    await ownerGit(repo.dir, "commit", "-q", "--allow-empty", "-m", "owner commit");
    expect(readFileSync(marker, "utf8")).toContain("post-commit");
    writeFileSync(marker, "");

    const wt = await createFixWorktree(repo.dir, testRunId("hooks"), {
      worktreeRoot: repo.scratch,
    });
    writeFiles(wt.dir, { "a.css": "a{}\n" });
    await commitPillar(wt, "visual", "Add a.css");
    await rollback(wt);
    await removeFixWorktree(wt);
    expect(readFileSync(marker, "utf8")).toBe("");
```

The first half is the control: when the owner commits with plain git, the hooks fire and the marker fills. The second half does everything Unvibe does (create a worktree, commit, roll back, remove) and the marker stays empty. Without the control you could not tell "hooks were blocked" from "hooks were never installed properly".

## 4. Auditing a fix branch: verifyFixBranch (CON-037)

### 4.1 The idea

The code that writes commits follows the rules. But "the writer is careful" is a hope. A separate function that reads the finished branch back out of git and checks it against the rules is a proof. [Chapter 02](02-the-sandbox.md) uses the same idea for containers: configure, then read the real configuration back (CON-022).

### 4.2 Why it matters here

A later phase will have a model proposing patches and many commits per run. Something other than `commitPillar` may one day add a commit. The audit does not care who wrote the branch. It only looks at what is there.

### 4.3 How this project does it

`verifyFixBranch(repoDir, runId, baseSha, protectedRefs)` in `packages/core/src/worktree.ts` returns a report with `ok`, a list of `violations` in plain sentences, and the commits it found. It checks, in order:

1. The branch `unvibe/fix-<run_id>` exists.
2. The base commit is an ancestor of the branch. An ancestor is a commit you reach by walking backwards through history. `git merge-base --is-ancestor` answers yes or no. If the answer is no, somebody rewrote history, the report says so, and the audit stops there.
3. Every ref in `protectedRefs` still points at the SHA it had before the run. This is how "your `main` did not move" is checked.
4. Every commit between the base and the tip follows the commit rules.

The per-commit part, shortened between whole statements where marked:

```ts
    if (parentCount !== 1)
      violations.push(`${short} is a merge or root commit: the fix branch must be linear`);
    if (!pillar) {
      violations.push(`${short} must carry exactly one ${PILLAR_TRAILER} trailer naming a pillar`);
    } else {
      if (!subject.startsWith(`unvibe(${pillar}): `)) {
        violations.push(`${short} subject does not start with "unvibe(${pillar}): "`);
      }
      const order = PILLARS.indexOf(pillar);
      if (order < lastOrder) {
        violations.push(
          `${short} (${pillar}) comes after a later pillar: order is ${PILLARS.join(" -> ")}`,
        );
      }
      lastOrder = Math.max(lastOrder, order);
    }
    if (commitRun !== runId) violations.push(`${short} does not carry ${RUN_TRAILER}: ${runId}`);
```

So each commit must have exactly one parent (a straight line, no merges), exactly one `Unvibe-Pillar` trailer that names a real pillar, a subject that starts with the matching `unvibe(<pillar>): `, the run's own `Unvibe-Run` trailer, and it must not come after a commit of a later pillar. Several visual commits in a row are fine. A visual commit after a security commit is not.

The commits are read with one `git log` call. Its `--format` asks git for the SHA, the parents, the subject and the values of the two trailers (`%(trailers:key=...,valueonly)`), separated by two control characters that cannot appear in a commit subject. That avoids guessing where one field ends.

### 4.4 What goes wrong without it

The test "flags a branch that breaks the rules" builds a bad branch on purpose: a security commit, then a visual commit, then a commit made by hand with no trailers, and it moves `main` forward underneath. The report is not ok and contains four different sentences: "comes after a later pillar", "must carry exactly one Unvibe-Pillar trailer", "does not carry Unvibe-Run", and "refs/heads/main moved". The same test passes a base of forty zeros and gets a report that is not ok, where the code's sentence is "history was rewritten", instead of a crash. That case did crash while Phase 0 was being built: the audit went on to `git log` with a base that did not exist, and git aborted. The early `return` after the ancestor check is the fix. The bugs found during the build are collected in [chapter 08](08-bugs-and-known-gaps.md).

## 5. No push at all (CON-038)

### 5.1 The idea

A push sends commits from your machine to a remote such as GitHub. A force push overwrites the remote branch with yours, discarding whatever was there. It is the one everyday git command that destroys other people's work.

### 5.2 Why it matters here

INV-6 ends with "never force-pushed over `main`". There are two ways to keep such a promise. One is to push carefully. The other is to not have a push.

### 5.3 How this project does it

`packages/core/src/worktree.ts` says it in its header comment: "This module has no push at all, so there is nothing that could force-push." The fix branch stays in your local repository. You look at it, keep what you want, and push it yourself with your own git, your own credentials and your own judgement.

The string `--force` does appear once in the module, in `removeFixWorktree`, which runs `git worktree remove --force <dir>` and then `git worktree prune`. That force removes a working folder even if it holds leftover files. It never touches a branch. The comment above it says what survives: "The branch stays, so the commits remain reviewable."

### 5.4 What goes wrong without it

A tool that can push will one day push the wrong thing. The last test of `T-GIT-1` guards the absence. It lists everything `@unvibe/core` exports and asserts no name contains "push". It reads the source of `worktree.ts`, collects the git subcommands it calls, and asserts `push` is not among them and that `--force` appears exactly once. And it asserts the test worktree has no remote at all. If a later phase adds a push anywhere in core, this test fails and the person adding it has to argue with INV-6 in the open.

## 6. How T-GIT-1 proves it (CON-039)

### 6.1 The idea

An invariant test is not a test of a feature. It is a test of a promise. Each case tries one way the promise could be broken.

### 6.2 Why it matters here

`T-GIT-1` is one of the five tests Gate A names. The gate report (`docs/gates/gate-a.md`) lists it as 8 tests, all passing.

### 6.3 How this project does it

`tests/invariants/git.test.ts` needs no Docker. Each case gets a fresh throwaway repository from `tests/helpers/temp_repo.ts`. That helper has its own `ownerGit` function, which runs git as the owner of the repository would: their name, and hooks left on. The code under test uses `git()` from section 3. Keeping the two apart is what makes the hook test meaningful.

| Test | The promise it tries to break |
| --- | --- |
| creates the fix branch in its own worktree and leaves the user's checkout alone | Your unfinished work survives a run |
| writes one labelled commit per pillar and passes its own audit | Commits are atomic, labelled, and one can be cherry-picked alone |
| refuses an empty commit, an unknown pillar, and a commit on any branch but its own | Unvibe commits only to its own branch |
| never reuses a run id or an existing branch | A run id cannot name another path or an old branch |
| rolls back uncommitted and committed work, and keeps the branch when the worktree is removed | Rollback is complete, and removing the folder loses no commit |
| flags a branch that breaks the rules | The audit catches wrong order, missing trailers, a moved `main`, rewritten history |
| does not run the target repository's git hooks | No hook fires |
| offers no way to push at all, so nothing can be force-pushed | There is no push |

### 6.4 What goes wrong without it

One detail in the fourth test is worth noticing. The run id `"main"` is accepted, and the branch becomes `unvibe/fix-main`. That is correct: the prefix is always added, so no run id can ever produce the branch name `main`. The test states this on purpose so that nobody later "fixes" it by banning the word.

## 7. The baseline: what the fence records in a real browser (CON-040)

### 7.1 The idea

A regression is something that worked and then stopped working because of a change. To detect one you need to know what worked before. That record is the baseline.

The record is taken by a real browser driven by a program. Playwright is a library that starts Chromium without a visible window, opens pages, and reports what happened. A viewport is the size of the browser's visible area, for example 375 by 812 pixels for a phone.

### 7.2 Why it matters here

INV-1 is "First, do no harm". The plan calls the classic failure the death spiral: fixing the CSS breaks the login. A build that succeeds says nothing about whether the page still shows anything. Only loading the page does.

### 7.3 How this project does it

`packages/core/src/fence.ts` walks each route at two sizes, held in `FENCE_VIEWPORTS`: `mobile` at 375 by 812 and `desktop` at 1440 by 900.

For each route and viewport it writes down one `RouteObservation`:

| Field | What it holds |
| --- | --- |
| `status` | The HTTP status of the page itself. 0 means the navigation failed |
| `pageErrors` | Uncaught JavaScript errors. Playwright raises a `pageerror` event for each, and the fence keeps the first line of the message |
| `failedRequests` | Responses with status 400 or above from the app's own origin (its scheme, host and port), written as `GET /path -> 404`. A script file that is suddenly missing shows up here |
| `h1` | The text of the first visible `h1`, or `null` |
| `visibleTextLength` | How many characters of text the page shows |
| `interactiveCount` | How many links, buttons and form fields are visible |

The last three are measured by a small script that runs inside the page:

```ts
const OBSERVE_SCRIPT = `(() => {
  const visible = (el) => {
    if (!el) return false;
    const r = el.getBoundingClientRect();
    const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && Number(s.opacity) > 0;
  };
  const bodyVisible = visible(document.body);
  const h1 = bodyVisible ? [...document.querySelectorAll("h1")].find(visible) : null;
  return {
    h1: h1 ? (h1.textContent || "").trim().slice(0, 200) : null,
    visibleTextLength: bodyVisible ? (document.body.innerText || "").trim().length : 0,
    interactiveCount: bodyVisible
      ? [...document.querySelectorAll("a[href],button,input,select,textarea")].filter(visible).length
      : 0,
    links: [...document.querySelectorAll("a[href]")].map((a) => a.href),
  };
})()`;
```

"Visible" here means the element has a size, is not `display: none`, is not `visibility: hidden` and is not fully transparent. The script asks first whether `body` itself is visible, and reports nothing visible if it is not. The comment above the script explains why it is a string: `@unvibe/core` runs in Node, and writing it as a string means the package needs no browser type definitions.

Which routes are walked? The caller passes a list. `discoverRoutes` can build one: it starts at `/`, collects every link on the page that stays on the app's origin, and follows them breadth first up to a limit of 25.

The browser that does this walking executes the target's page scripts, on the host. [Chapter 02](02-the-sandbox.md), CON-024, covers how it is held to the sandbox's own ports. The list of origins it may reach is part of the baseline itself.

`packages/core/src/fence.ts`, function `recordBaseline`:

```ts
export async function recordBaseline(
  appUrl: string,
  routes: readonly string[],
  opts: BrowseOptions = {},
): Promise<Baseline> {
  const observations = await observeAll(appUrl, routes, opts);
  return {
    recordedAt: new Date().toISOString(),
    routes: [...routes],
    allowedOrigins: [...(opts.allowedOrigins ?? [])],
    observations,
    checks: observations.flatMap(checksFor),
  };
}
```

And the start of `verifyBaseline`, which takes no list of its own:

```ts
export async function verifyBaseline(appUrl: string, baseline: Baseline): Promise<FenceResult> {
  // Same allow-list as the recording, or a blocked request would look like a regression (or hide one).
  const opts: BrowseOptions = { allowedOrigins: baseline.allowedOrigins };
```

A comparison only means something if both walks ran under the same rules. Until commit `e07ec5c` the baseline was recorded with whatever list its caller passed and verified with `sandbox.hostOrigins`, so the two walks could differ ([chapter 08](08-bugs-and-known-gaps.md), BUG-013).

### 7.4 What goes wrong without it

Without the browser, "it still builds" would be the only test, and a stylesheet that hides the whole page builds perfectly. Section 11 shows the fence catching exactly that patch.

What the baseline does not record matters as much. It does not record the text of the page (apart from whether an `h1` is visible), colours, positions or sizes. A visual patch is supposed to change those. A fence that compared screenshots would reject every visual fix.

## 8. Only what held is fenced, and why checks are relative (CON-041)

### 8.1 The idea

A fence protects what is inside it. Something that was already broken before the patch is not inside. It is a defect to report, and a later patch may fix it. So the fence is built only from things that were true at baseline.

### 8.2 Why it matters here

The fixture apps are broken on purpose. If the fence demanded "no errors anywhere", no patch could ever pass, because the app starts with errors. If it ignored errors altogether, a patch could add new ones freely.

### 8.3 How this project does it

`packages/core/src/fence.ts`, function `checksFor`, turns one observation into the checks that will be enforced:

```ts
function checksFor(obs: RouteObservation): FenceCheck[] {
  const kinds: FenceCheckKind[] = [];
  if (obs.status >= 200 && obs.status < 400) {
    kinds.push("responds", "no-new-page-errors", "no-new-failed-requests");
    if (obs.visibleTextLength > 0) kinds.push("content-visible");
    if (obs.h1) kinds.push("heading-visible");
    if (obs.interactiveCount > 0) kinds.push("interactive-present");
  }
  return kinds.map((kind) => ({
    id: `${obs.viewport}:${obs.route}:${kind}`,
    route: obs.route,
    viewport: obs.viewport,
    kind,
  }));
}
```

A route that answered with an error status at baseline gets no checks at all. A route with no `h1` gets no heading check. The comment on `Baseline.checks` puts it in one line: "A broken route is a finding, not a fence post."

After a patch, `judge` compares the new observation with the old one:

```ts
    case "no-new-page-errors": {
      const fresh = now.pageErrors.filter((e) => !was.pageErrors.includes(e));
      return fresh.length === 0 ? null : `new uncaught error: ${fresh[0]}`;
    }
    case "no-new-failed-requests": {
      const fresh = now.failedRequests.filter((e) => !was.failedRequests.includes(e));
      return fresh.length === 0 ? null : `new failed request: ${fresh[0]}`;
    }
```

The two error checks are relative: an error that was already there is excused, a new one is a regression. The visibility checks (`content-visible`, `heading-visible`, `interactive-present`) are thresholds, not comparisons: the page must still show some text, some heading, some control. The heading may say something else, because rewriting copy is a legitimate visual fix.

Browsers are not perfectly repeatable. A slow response can make one walk look worse than the next. So `verifyBaseline` gives a failing patch one more look: if the first walk shows any regression it walks every route again and judges only the second result. Its comment reads "One more look before condemning a patch: a real regression fails twice."

### 8.4 What goes wrong without it

An absolute fence ("zero errors") rejects everything on a broken app. A fence with no memory accepts everything. The relative fence is the only one that works on the apps Unvibe exists for.

## 9. The pipeline for one patch: ignored files, cheat scan, diff guard, build, walk, commit (CON-042)

### 9.1 The idea

A patch goes through a series of checks. The cheapest checks run first, so a bad patch is thrown out before anything expensive happens.

### 9.2 Why it matters here

Rebuilding an app in the sandbox takes seconds to minutes. Reading a diff takes milliseconds. A patch that adds `@ts-ignore` does not deserve a build.

### 9.3 How this project does it

A patch is a `FencedPatch`: a pillar, a one-line summary, and an `apply(dir)` function that edits files under the worktree. The interface comment limits what `apply` may do: "Change files under `dir`. Nothing else: no commits, no installs."

`applyFencedPatch(wt, sandbox, baseline, patch)` first requires a clean worktree, remembers the current commit as `pre`, and remembers which files git already ignores. Then, after calling `patch.apply`:

```ts
  // A file git ignores is invisible to the commit and is never copied into the sandbox, so it
  // could not be verified. It is not allowed to stay.
  outcome.ignoredFiles = (await ignoredFiles(wt)).filter((f) => !ignoredBefore.includes(f));
  if (outcome.ignoredFiles.length > 0) return reject("ignored-files", false);

  if (await isClean(wt)) {
    outcome.durationMs = Date.now() - started;
    return outcome;
  }

  outcome.cheats = await scanForCheats(wt.dir, pre);
  if (outcome.cheats.length > 0) return reject("cheat", false);

  if (patch.pillar === "visual") {
    outcome.guard = await checkVisualDiff(wt.dir, pre);
    if (outcome.guard.length > 0) return reject("guard", false);
  }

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

  outcome.sha = await commitPillar(wt, patch.pillar, patch.summary);
  outcome.accepted = true;
  outcome.stage = "accepted";
```

The result names the stage where the patch ended:

| Stage | Meaning | Was the app rebuilt? |
| --- | --- | --- |
| `ignored-files` | The patch wrote a file that git ignores | No |
| `no-change` | The patch changed no tracked or new file | No |
| `cheat` | The no-cheat scan (INV-4) found an escape hatch | No |
| `guard` | A visual patch touched logic (INV-3) | No |
| `build` | The build failed in the sandbox | Yes |
| `start` | The build passed but the app did not come up healthy | Yes |
| `regression` | The app runs, but a baseline check no longer holds | Yes |
| `accepted` | Everything held. The patch is now one commit | Yes |

The first check needs a word of explanation. Every repository has a `.gitignore` file that tells git which files to pretend are not there: `.env.local`, `node_modules/`, build output such as `dist/`. `git status` does not list them and `git add` does not commit them. A patch that wrote one would therefore escape everything after it: the guards read changes through git, the commit leaves the file out, and the sandbox copies only files git knows about ([chapter 02](02-the-sandbox.md), CON-016). Nothing could check it, so it is refused, and the rollback's `git clean -fdx` removes it.

`packages/core/src/worktree.ts`, function `ignoredFiles`:

```ts
export async function ignoredFiles(wt: FixWorktree): Promise<string[]> {
  const out = await git(wt.dir, ["status", "--porcelain", "--ignored", "-z"]);
  return out.stdout
    .split("\0")
    .filter((entry) => entry.startsWith("!! "))
    .map((entry) => entry.slice(3))
    .sort();
}
```

`--ignored` asks git to list ignored files too, each marked with `!!`. Only files that were not already ignored before the patch count, so a worktree that has, say, a leftover build folder from an earlier step is not blamed on this patch. Until commit `e07ec5c` this check did not exist: a patch that wrote only ignored files came back as `no-change`, and the files stayed ([chapter 08](08-bugs-and-known-gaps.md), BUG-012).

Both guards read the patch through `collectChanges` in `packages/core/src/changes.ts`. It compares the worktree with `pre` and returns whole files, before and after, for every changed path: modified, deleted, and brand new. Its comment explains one choice: "Renames are reported as a delete plus an add, so no guard can be dodged by moving a file." The guards themselves are [chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md).

### 9.4 What goes wrong without it

Order matters for more than speed. If the build ran first, a patch that turned type checking off would build beautifully and reach the browser walk looking healthy. Running the cheat scan first means the checker is still switched on when the build is asked for its opinion.

## 10. Rollback and restore: git reset, clean, redeploy, and the 22 ms measurement (CON-043)

### 10.1 The idea

Rolling back means returning the files to exactly the state of an earlier commit. In git that takes two commands. `git reset --hard <sha>` makes every tracked file match that commit and moves the branch back to it. `git clean -fdx` deletes everything git does not track: `-f` to really do it, `-d` for folders, `-x` for ignored files too.

### 10.2 Why it matters here

INV-1 says a breaking patch "is automatically rolled back in its worktree". The next patch must start from known good files and a known good running app. Otherwise one bad patch poisons every patch after it.

### 10.3 How this project does it

`packages/core/src/worktree.ts`, function `rollback`:

```ts
export async function rollback(wt: FixWorktree, toSha?: string): Promise<void> {
  await assertOnFixBranch(wt);
  await git(wt.dir, ["reset", "--hard", toSha ?? "HEAD"]);
  await git(wt.dir, ["clean", "-fdx"]);
}
```

It refuses to run on any branch but the fix branch, for the same reason `commitPillar` does. These are destructive commands. They may only ever run in Unvibe's own folder.

Inside `applyFencedPatch`, every rejection goes through one helper:

```ts
  const reject = async (stage: PatchStage, redeploy: boolean): Promise<PatchOutcome> => {
    const t = Date.now();
    await rollback(wt, pre);
    outcome.rollbackMs = Date.now() - t;
    outcome.rolledBack = true;
    outcome.stage = stage;
    if (redeploy) {
      const restored = await sandbox.deploy();
      if (!restored.ok)
        throw new Error(`could not restore the sandbox after a rollback: ${restored.logs}`);
    }
    outcome.durationMs = Date.now() - started;
    return outcome;
  };
```

Two things are restored, not one. The files go back with `rollback`. And if the bad patch had already been deployed (stages `build`, `start` and `regression`), the sandbox is rebuilt from the restored files, because the container is still holding the bad version. If that rebuild fails, the function throws instead of returning: a fence that cannot get back to the baseline is itself broken, and carrying on would be dishonest.

Measured on 2 December 2026, on the `ai-wrapper` fixture, for the patch that breaks the build: the git part of the rollback took 22 ms, and the whole rejection, including the failed build and the redeploy of the good version, took about 7 seconds. The plan's budget for the revert is 2 seconds, and `T-FENCE-1` asserts `rollbackMs` is under 2,000.

### 10.4 What goes wrong without it

The Gate A report describes what happened when the `git reset` in this path was skipped on purpose: 6 of the 7 tests `T-FENCE-1` had at the time failed. One unreverted patch broke every test that came after it. That is the poisoning this section exists to prevent, and it is the evidence that the test would notice.

## 11. How T-FENCE-1 proves it (CON-044)

### 11.1 The idea

To trust a safety net you throw things at it. `T-FENCE-1` throws breaking patches at a real app and checks that each one bounces.

### 11.2 Why it matters here

The plan describes `T-FENCE-1` in one line: it "injects a breaking CSS/JS patch and verifies automatic rollback". The test in the repository does that and five more things.

### 11.3 How this project does it

`tests/invariants/fence.docker.test.ts` needs Docker. Its setup is the whole Unvibe loop in small: copy the `ai-wrapper` fixture into a temporary git repository, create a fix worktree, boot the sandbox from the worktree's folder, discover the routes, record the baseline.

Before and after every patch it takes a fingerprint of the worktree:

```ts
  const treeState = async () => ({
    head: (await git(wt.dir, ["rev-parse", "HEAD"])).stdout.trim(),
    status: (await git(wt.dir, ["status", "--porcelain", "--ignored"])).stdout.trim(),
    tree: (await git(wt.dir, ["rev-parse", "HEAD^{tree}"])).stdout.trim(),
  });
```

Same commit, no changed, new or ignored files, and the same tree (git's name for the exact contents of every file). If these three match, the worktree is where it was.

| Test | The patch | Where it ends | What is asserted |
| --- | --- | --- | --- |
| records a baseline of what works before any patch | none | | All six kinds of check exist for `/`, the mobile `h1` is "Marketing copy in seconds", and the app passes its own baseline |
| rolls back a patch that breaks the build | An extra `(` in a component | `build` | A build log exists, `rollbackMs` under 2,000, tree state unchanged, app passes the baseline again |
| rolls back a JS patch that builds but crashes the page | First try: a double type cast. Second try: read `.email` of a session that is `null` | `cheat`, then `regression` | The first never reaches a build. The second fails `mobile:/:heading-visible` and `desktop:/:no-new-page-errors`. Tree state unchanged both times |
| rolls back a CSS-only patch that hides the page | `#root { display: none; }` added to the stylesheet | `regression` | The diff guard has no objection. The browser reports no content, no heading, no controls. The CSS line is gone afterwards |
| refuses a 'visual' patch that edits the server, without building it | A CSS tweak plus a change to the password check in `server/index.js` | `guard` | One violation: `forbidden-file@server/index.js` |
| accepts a harmless patch and commits it for its pillar | Remove the fixed width that clips the button label | `accepted` | A new commit exists, the worktree is clean, the branch passes `verifyFixBranch`, the app still passes the baseline |
| refuses a patch that leaves files git ignores, and removes them | First `.env.local` and `dist/extra.js` alone, then `.env` next to a harmless CSS change | `ignored-files`, twice | The ignored paths are reported, both are gone afterwards, tree state unchanged. The harmless CSS change does not save the second patch |
| treats a patch that changes nothing as nothing | An `apply` that does nothing | `no-change` | No rollback, tree state unchanged |

The fourth row is the one to remember. A stylesheet change is always allowed by the diff guard ([chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md)), because CSS cannot change logic. But CSS can make an app unusable. The diff guard and the fence are two different nets, and this patch falls through the first and lands in the second.

### 11.4 What goes wrong without it

Honest limits, all stated in `docs/adr/0003-fence-baseline.md` and the Gate A report. The fence walks routes that a signed-out visitor can load, and it does not sign in. It does not click, type or submit, so a patch that breaks what happens after a click passes the fence today. Flow replay arrives with the flow crawler (task `P1-03`) and the E2E synthesizer (`P2-03`), which will add their recorded flows to the same baseline.

Until then, read "the fence held" as "every page still loads, shows its heading and content, and raises no new error", and nothing stronger.

---

## Where the docs and the code differ

> **The plan promises flows; the code walks pages.** The plan's step 2 is "auto-recording Playwright baseline tests on working flows". `recordBaseline` records route-level observations only. ADR 0003 records this under "Not yet".

> **The plan's test is smaller than the real one.** The plan describes `T-FENCE-1` as one breaking CSS or JS patch. The test has eight cases, including three patches that are refused before any build.

> **"Never force-pushed" became "cannot push".** INV-6 forbids force-pushing over `main`. The code has no push of any kind (section 5).

> **Rolled back in its worktree, and in the sandbox.** INV-1 says a breaking patch is "rolled back in its worktree". The code also redeploys the sandbox from the restored commit, and throws if that fails (section 10).

> **A measurement, two wordings.** ADR 0003 says the git part of the rollback "measured under 50 ms on the fixture". The figure measured on 2 December 2026 was 22 ms.

> **Fixed since the first draft.** This chapter first recorded two problems, read from the code and covered by no test: a patch that wrote only ignored files came back as `no-change` and left them behind, and the baseline could be recorded and verified under different allow-lists. Both were fixed in `e07ec5c`, and the first now has its own test in `T-FENCE-1` (section 11). [Chapter 08](08-bugs-and-known-gaps.md) tells both as bug stories, BUG-012 and BUG-013.

---

## Concepts covered

| ID | Concept | Where |
| --- | --- | --- |
| CON-034 | Git worktrees: a second checkout of the same repository, on its own branch, outside your folder | [Section 1](#1-git-worktrees-a-second-checkout-of-the-same-repository-con-034) |
| CON-035 | The fix branch `unvibe/fix-<run_id>`, one pillar per commit, and the two trailers | [Section 2](#2-the-fix-branch-one-pillar-per-commit-and-trailers-con-035) |
| CON-036 | Git as an attack surface: hooks, and the safe configuration in `git.ts` | [Section 3](#3-git-as-an-attack-surface-hooks-and-the-safe-configuration-in-gitts-con-036) |
| CON-037 | Auditing a fix branch by reading it back: `verifyFixBranch` | [Section 4](#4-auditing-a-fix-branch-verifyfixbranch-con-037) |
| CON-038 | No push at all, guarded by a test | [Section 5](#5-no-push-at-all-con-038) |
| CON-039 | How `T-GIT-1` proves it: eight ways to break the promise | [Section 6](#6-how-t-git-1-proves-it-con-039) |
| CON-040 | The baseline: what the fence records in a real browser, and what it leaves out | [Section 7](#7-the-baseline-what-the-fence-records-in-a-real-browser-con-040) |
| CON-041 | Only what held is fenced; error checks are relative to the baseline | [Section 8](#8-only-what-held-is-fenced-and-why-checks-are-relative-con-041) |
| CON-042 | The pipeline for one patch: ignored files, cheat scan, diff guard, build, walk, commit | [Section 9](#9-the-pipeline-for-one-patch-ignored-files-cheat-scan-diff-guard-build-walk-commit-con-042) |
| CON-043 | Rollback and restore: `git reset`, `git clean`, redeploy, and the 22 ms measurement | [Section 10](#10-rollback-and-restore-git-reset-clean-redeploy-and-the-22-ms-measurement-con-043) |
| CON-044 | How `T-FENCE-1` proves it, and what the fence does not cover yet | [Section 11](#11-how-t-fence-1-proves-it-con-044) |

## Check your understanding

1. You are halfway through editing `app/page.tsx` and have not committed. You run a fix. What happens to your edit, and which line of which function is the reason?
2. A generated project has a `pre-commit` hook that runs `npm test`. Name the two separate things that stop it from running when Unvibe commits, and say why one of them is not enough to cover `git worktree add`.
3. The dashboard route already throws one uncaught error before any patch. A patch leaves that error in place and adds no other. Does the fence reject it? What if the route had answered with status 500 at baseline?
4. A visual patch adds `body { display: none; }` to a stylesheet. Which check lets it through, which check stops it, and at which stage does `applyFencedPatch` end?
5. A patch fails at the `regression` stage. List, in order, everything that happens before the function returns. What happens if the last step fails?
6. A reviewer says: "The fence passed, so the checkout flow still works." What is wrong with that sentence today?

<details>
<summary>Answers</summary>

1. Nothing happens to it. `createFixWorktree` in `packages/core/src/worktree.ts` runs `git worktree add -b <branch> <dir> <sha>` with a folder under `~/.unvibe/worktrees`, so every later change is made in a different working directory. The first test of `T-GIT-1` plants exactly this situation and asserts the edit and an untracked file survive.
2. `SAFE_CONFIG` in `packages/core/src/git.ts` sets `core.hooksPath=/dev/null` for every command, and `commitPillar` passes `--no-verify`. `--no-verify` only skips commit hooks. `git worktree add` fires `post-checkout`, which only the `hooksPath` setting stops. The test "does not run the target repository's git hooks" installs `post-checkout` among its five hooks.
3. It is not rejected for that error: `no-new-page-errors` in `judge` only counts errors that were not in the baseline observation. If the route had answered 500 at baseline, `checksFor` would have created no checks for it at all, so nothing about that route is fenced. It is a finding, not a fence post.
4. The diff guard lets it through, because a stylesheet is always allowed for the visual pillar. The no-cheat scan has nothing to say either. The build passes. `verifyBaseline` then finds `content-visible`, `heading-visible` and `interactive-present` failing, so the stage is `regression`. `T-FENCE-1` runs this case with `#root { display: none; }`.
5. `verifyBaseline` walks the app, finds regressions, and walks once more to confirm. `reject("regression", true)` then runs `rollback(wt, pre)` (`git reset --hard` and `git clean -fdx`), records `rollbackMs`, and calls `sandbox.deploy()` to rebuild the app from the restored files. If that deploy is not ok, the function throws "could not restore the sandbox after a rollback" instead of returning an outcome.
6. The fence loads pages as a signed-out visitor and checks status, errors, a visible heading, visible text and visible controls. It does not click or submit, so it says nothing about a checkout flow. ADR 0003 lists flow replay as not yet built (`P1-03`, `P2-03`).

</details>
