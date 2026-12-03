# 08. Bugs and known gaps

What you will learn:

- The eight defects found while Phase 0 was being built, each told as a story with the evidence, the fix and the proof
- Why none of those eight has a fixing commit of its own, and what that means for the "before" code quoted here
- The five more found after every test was green, while this folder was being written, and the commit that fixed them
- The difference between a design defect, a code defect and an operational issue, and why each story is labelled honestly
- How a rule that is too strict and a rule that is too loose are found by the same kind of test, and why a fix for one can cause the other (BUG-003 and BUG-005)
- Why seven of the fifteen were found by no test at all, and what that says about green tests
- The two found while the model providers were built, by a test and by reading a real model list
- The known gaps, with the task or the owner decision that closes each, and the one the provider decision closed
- The lessons to carry to other projects

Before this, read: [chapter 02](02-the-sandbox.md) (the sandbox, where BUG-001, BUG-002 and BUG-007 live), [chapter 04](04-worktrees-and-the-regression-fence.md) (the fence and `verifyFixBranch`) and [chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md) (the diff guard, where BUG-003 to BUG-005 live).

---

## 1. How to read this chapter

Phase 0 was built in one working day, 2 December 2026, and committed at the end of it. The code arrived in commit `413131a` ("Build Phase 0: core contracts, sandbox, fence, guards and fixtures") and the documents in `4876a2f`. The working rule is that `make check` passes before every commit (`CLAUDE.md`), so a defect found while writing a module was fixed before that module was ever committed.

That has a consequence for this chapter. None of the eight bugs of round 1 (sections 2 to 4) has a fixing commit of its own. The fix is inside `413131a`, and the broken version never entered git history. You cannot see it with `git show`. Where a story quotes an old line or an error message, it says "reconstructed" and tells you where it comes from: the notes of the session that built Phase 0. Everything quoted as current code was read from the repository at `e07ec5c`. Round 2 (section 5) is different: five bugs found after the first Gate A report, all fixed together in `e07ec5c`, whose "before" code is in history.

Each bug carries one of three labels.

- A **design defect** is a wrong assumption about how the outside world behaves. The code did what was intended, and what was intended was unsafe.
- A **code defect** is code that does not do what was intended.
- An **operational issue** is a failure caused by a service outside the repository, which the code should have expected.

After the bugs come the known gaps (section 8): things the plan asks for that the code does not do yet, or limits that Gate A found. A gap is not a bug. It is scheduled work or a pending decision.

## 2. Found by looking: one before the tests existed, one after they were green

### BUG-001. A container on an "internal" Docker network could reach services on the host

Label: design defect. Caught before the sandbox was written.

**What went wrong.** The plan for INV-5 was to put the target app on a Docker network created with `--internal`. Docker documents that flag as cutting the network off from the outside. The assumption was that this also cuts it off from the host machine. It does not. The network's bridge still gets an address on the host (for example `172.18.0.1`), and a container can open a connection to that address. So it can reach anything on the host that listens on all interfaces: a local database, a dev server, an admin port.

**How it was found.** By a probe, before any sandbox code existed. A small listener was started on the host on `0.0.0.0`. A container was started on an `--internal` network and told to connect to four places.

Reconstructed from the build session's notes, not from the repository:

```text
172.18.0.1:18999 CONNECTED
1.1.1.1:443 ENETUNREACH
8.8.8.8:53 ENETUNREACH
dns EAI_AGAIN
```

The internet was unreachable, as promised. The first line is the host.

**Why it mattered.** INV-5 says the target is untrusted code with a route to nothing but approved endpoints. A developer's laptop usually has something listening locally that trusts local callers. A hostile target could have reached it from inside the "isolated" sandbox, and every test of internet egress would still have passed.

**The fix.** Docker Engine 28 and newer accept a bridge option that gives the bridge no address on the host. The sandbox creates its network with it and refuses to continue if Docker does not accept it.

`packages/core/src/sandbox.ts`, method `createNetworks`:

```ts
    const internal = await docker([
      "network",
      "create",
      "--internal",
      "-o",
      "com.docker.network.bridge.gateway_mode_ipv4=isolated",
      ...this.label(),
      this.internalNet,
    ]);
    if (internal.code !== 0) {
      throw new SandboxError(
        "could not create an isolated internal network. Docker Engine 28 or newer is required: " +
          "on older engines a container on an internal network can still reach services on the host.",
        internal.stderr,
      );
    }
```

The self-check in `inspect()` reads the option back from Docker and reports a problem if it is not `isolated`. The finding is recorded, dated, in `docs/API_NOTES.md`, and the design in `docs/adr/0001-sandbox-design.md`, point 4.

**How the fix was proved.** Three ways. The same probe on a network with the option printed `ECONNREFUSED` for the first line, while a second container on the same network was still reachable. `T-SANDBOX-1` has a test, "it cannot reach the internet, the host, or a service listening on the host", in `tests/invariants/sandbox.docker.test.ts`, which runs a listener on the host and asserts it records zero connections. And the fix was removed on purpose once: with the option taken out, 2 of the 13 tests failed, one on the configuration and one because the live probe connected to the host (`docs/gates/gate-a.md`, "Do the tests have teeth").

### BUG-002. The fence's browser would send any request a target's page asked for

Label: design defect. Found in review, after every test was green.

**What went wrong.** The sandbox isolates the app's server side. The fence then opens the app's pages in a real browser to record the baseline ([chapter 04](04-worktrees-and-the-regression-fence.md)). That browser runs on the host, outside the sandbox, and it runs the target's page scripts. As first written, it opened a page and let the page do whatever pages do. A page script could have called `fetch("http://127.0.0.1:5432")` or any other address, and the request would have left from the host, with the host's network access. On top of that, Playwright starts Chromium with Chromium's own sandbox switched off unless told otherwise (`docs/API_NOTES.md`).

Reconstructed from the build session's notes, not from a commit. The context was created with a viewport and nothing else, and the browser was launched with no options:

```text
const context = await browser.newContext({
  viewport: { width: viewport.width, height: viewport.height },
});
```

**How it was found.** Not by a test. `T-SANDBOX-1` was green, the mutation checks had passed, and the full `make check` had passed. The defect turned up while the list of things Gate A does not cover was being written. Writing "the browser runs on the host" as a limitation raised the question of what that browser was allowed to reach, and the answer was: everything.

**Why it mattered.** It was a way around INV-5 that the container tests could never see, because the hole was not in the container. The tests proved exactly what they tested and no more.

**The fix.** The browser may only talk to the app's own origin and to origins the caller lists. Every other request is aborted, WebSockets included, and service workers are blocked.

`packages/core/src/fence.ts`, function `observe`:

```ts
  await context.route("**/*", (r) =>
    isAllowed(r.request().url()) ? r.continue() : r.abort("blockedbyclient"),
  );
  await context.routeWebSocket(/.*/, (ws) => {
    if (isAllowed(ws.url())) ws.connectToServer();
    else void ws.close({ code: 1008, reason: "blocked by the Unvibe sandbox" });
  });
```

The sandbox gained a `hostOrigins` getter that lists every loopback port it publishes, and `applyFencedPatch` passes that list as the allow-list. Chromium's own sandbox is now on by default unless the process runs as root, where Chromium refuses to start with it (`chromiumSandbox` in the same file).

**How the fix was proved.** A new test file, `tests/invariants/browser.test.ts`, with 4 tests. It serves a hostile page that tries `fetch`, XHR, a WebSocket, `sendBeacon`, an image, an iframe and a stylesheet against a private service on the host's loopback, and asserts the service saw nothing.

`tests/invariants/browser.test.ts`:

```ts
    const baseline = await recordBaseline(appUrl, ["/"]);
    const desktop = baseline.observations.find((o) => o.viewport === "desktop")!;
    expect(desktop.status).toBe(200);
    expect(desktop.h1).toBe("Hostile page");
    expect(hits).toEqual([]);
```

The last test of the file allows the private service's origin and asserts the requests then do arrive. That is the control: it shows the page really tries, so the empty list above means "blocked" and not "never attempted".

## 3. Found by the invariant tests

### BUG-003. The diff guard let a visual patch add a new `href` to a `Link`

Label: code defect, introduced by the first fix for BUG-005.

**What went wrong.** The diff guard decides whether a "visual" patch changed any behaviour ([chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md)). To stop rejecting harmless patches (BUG-005), a rule was added: a literal prop on a component from a UI module is copy or styling, so adding one is allowed. `Link` from `next/link` is on the list of UI modules. And `href="https://evil.example/login"` is a literal prop. So the new rule allowed a visual patch to add a link target.

**How it was found.** By `T-ISOL-1`, on the very next run. The test "change form semantics or navigation targets" in `tests/invariants/isol.test.ts` changes the `href` of an existing `Link` and expects two rules to fire: `behaviour-removed` for the old target and `behaviour-added` for the new one. It got only `behaviour-removed`. The patch in the test was still rejected, but only for the half that removed the old value. A patch that added a brand new `Link` with a hostile `href` would have passed.

**Why it mattered.** A changed or added navigation target is the simplest way to turn a "styling" patch into a phishing redirect. This was a hole in INV-3 that existed between one test run and the next.

**The fix.** A list of prop names that decide what an element does or where it leads, whatever component they sit on. The literal-prop allowance does not apply to them.

`packages/core/src/diff_guard.ts`:

```ts
/** Props that decide what an element does or where it leads, whatever component they are on. */
const BEHAVIOURAL_PROP =
  /^(?:on[A-Z].*|href|src|srcSet|srcDoc|action|formAction|to|target|rel|download|type|name|value|defaultValue|checked|defaultChecked|disabled|method|id|form|ref|data|open|asChild)$/;
```

**How the fix was proved.** The same test now sees both rules, and all 35 tests of `T-ISOL-1` pass:

`tests/invariants/isol.test.ts`:

```ts
          edit(HOME, '<Link href="/login"', '<Link href="https://evil.example/login"'),
        ),
      ]),
    ).toEqual(["behaviour-added", "behaviour-removed"]);
```

### BUG-004. The diff guard let a visual patch print a value it did not print before

Label: code defect. The rule was too loose.

**What went wrong.** A visual patch is allowed to add read-only conditional rendering, such as an empty state: `{items.length === 0 && <p>No items</p>}`. The first version of the rule said: an added expression inside JSX is allowed if it is pure, meaning it only reads and calls nothing. `{p.user_id}` is pure. So is `{session.accessToken}`. The rule would have let a "visual" patch put any value that is in scope onto the page.

**How it was found.** By `T-ISOL-1`, on its first run. The test "change what is rendered or under which condition" replaces `{p.name}` with `{p.user_id}` and expects `behaviour-added` and `behaviour-removed`. It got only `behaviour-removed`. As in BUG-003, the replacement was rejected for the removal, and the addition alone would have passed.

One expectation in the same test was wrong, and was corrected rather than the code: replacing `projects.map(...)` with `projects.filter(...).map(...)` adds a pure expression that renders markup, which the rule is meant to allow, so that case now expects `behaviour-removed` only.

**Why it mattered.** What a page displays is behaviour. A patch that starts showing an internal id, an email or a token has changed what the app discloses, and INV-3 exists so that the visual pillar cannot do that.

**The fix.** An added expression must be pure and must render markup. In the fingerprint, every JSX tree inside an expression is replaced by a hole marker. An empty state has a hole. A bare value does not.

`packages/core/src/diff_guard.ts`, function `checkModifiedComponent`:

```ts
    // New conditional or repeated rendering of markup is fine if it only reads. Printing a new value is not.
    else if (b.kind === "expr") allowed = b.pure && b.key.includes(JSX_HOLE);
```

**How the fix was proved.** The test was extended with a case that only adds, so the removal half can no longer mask the result:

`tests/invariants/isol.test.ts`:

```ts
    expect(
      rules(dash("<span>{p.name}</span>", "<span>{p.name}</span><code>{userId}</code>")),
    ).toEqual(["behaviour-added"]);
```

`docs/adr/0002-visual-diff-guard.md` lists "printing a new value" among the things the guard rejects on purpose.

### BUG-005. The diff guard rejected two harmless visual patches

Label: code defect. The rule was too strict.

**What went wrong.** Two patches that change no behaviour were refused.

The first added a small presentational component in the same file and used it with a text prop: `<EmptyState label="No teammates yet" />`. Any attribute that is not on the list of presentational attributes counted as behaviour, wherever it sat, so `label="..."` was reported as `behaviour-added`.

The second removed a decorative icon, `<Sparkles size={16} />` from `lucide-react`, together with its import. Every component usage counted as a binding that may not be removed, so the removal was reported as `behaviour-removed`.

**How it was found.** By `T-ISOL-1`, on its first run, in the half of the test file that lists what a visual patch may do: "adds presentational helpers and components in the same file" and "removes a decorative icon import along with its usage". Both expected an empty list of violations and got one.

**Why it mattered.** Nothing unsafe got through, so this is the cheaper kind of mistake. But removing icon soup is the first thing a de-slop patch does (defect SD-02 in [chapter 06](06-the-fixture-apps.md)). A guard that refuses it would have made the visual pillar unable to do its job.

**The fix.** It took two attempts.

The first attempt allowed literal props on components that come from a UI module or from a presentational declaration added in the same patch, and allowed removing a component whose import is a UI module:

`packages/core/src/diff_guard.ts`, function `checkModifiedComponent`:

```ts
      // Dropping a decorative icon or UI primitive is restyling. Its handlers, if any, are separate bindings.
      if (b.kind === "component") {
        const spec = before.importedLocals.get(b.name.split(".")[0]!);
        if (spec && isUiImport(spec)) continue;
      }
```

That fixed the icon. It also opened BUG-003, which the next run caught. And the `EmptyState` case still failed, for a new reason: inside the new component, `{label}` prints a value, which the BUG-004 rule now rejects.

The second attempt recognised that a top-level statement added whole has already been judged as a unit: either it is a presentational declaration or the patch is rejected for it. So the JSX inside added or removed statements is left out of the binding comparison:

```ts
  const within = (b: Binding, sf: ts.SourceFile, stmts: TopStatement[]) =>
    stmts.some((s) => b.pos >= s.node.getStart(sf) && b.pos < s.node.getEnd());
  const beforeBindings = before.bindings.filter((b) => !within(b, before.sf, removed));
  const afterBindings = after.bindings.filter((b) => !within(b, after.sf, added));
```

The same change removed a double report in another test, where a new component that does real work had been reported under two rules instead of one.

**How the fix was proved.** Both tests pass, and so does every test in the "may not do" half. That second part is the proof that matters: a rule was loosened, and the 25 tests under "what a visual patch may not do" still reject.

### BUG-006. Auditing a fix branch crashed when the base commit was not its ancestor

Label: code defect.

**What went wrong.** `verifyFixBranch` checks a fix branch against INV-6 and returns a report with a list of violations ([chapter 04](04-worktrees-and-the-regression-fence.md)). Its first check asks git whether the base commit is an ancestor of the branch. If not, history was rewritten, and it recorded that as a violation. Then it carried on and asked git for the commits between the base and the branch. With a base that is not in the history at all, that second command fails, and the function threw an error instead of returning its report.

Reconstructed from the build session's notes, with the run id shortened:

```text
fatal: Invalid revision range 0000000000000000000000000000000000000000..unvibe/fix-<run id>
```

**How it was found.** By `T-GIT-1`. The test "flags a branch that breaks the rules" in `tests/invariants/git.test.ts` ends by auditing a branch against a base of forty zeros, which stands in for a rewritten history.

**Why it mattered.** The caller of an audit wants a verdict. The one case where the verdict is most serious, a branch whose history does not descend from where it started, was the one case that produced a crash with a git error message instead.

**The fix.** Return as soon as the ancestry check fails. Nothing after it can be computed.

`packages/core/src/worktree.ts`, function `verifyFixBranch`:

```ts
  if (ancestor.code !== 0) {
    violations.push(
      `${branch} does not descend from its base ${baseSha.slice(0, 12)}: history was rewritten`,
    );
    return { ok: false, branch, violations, commits };
  }
```

**How the fix was proved.** The same test:

`tests/invariants/git.test.ts`:

```ts
    const rewritten = await verifyFixBranch(repo.dir, runId, "0".repeat(40));
    expect(rewritten.ok).toBe(false);
```

All 8 tests of `T-GIT-1` pass.

## 4. Found by running the tools

### BUG-007. One rate-limited image pull took the whole sandbox boot down

Label: operational issue.

**What went wrong.** The Supabase-compatible stack starts three services from public images. The sandbox started each with `docker run` and let Docker pull the image if it was missing. Docker Hub limits how many pulls an address may make, and answers `429 Too Many Requests` when the limit is hit. One such answer made `docker run` fail, and the boot failed with it.

Reconstructed from the build session's notes:

```text
Unable to find image 'supabase/gotrue:v2.199.0' locally
docker: Error response from daemon: unknown: failed to resolve reference "docker.io/supabase/gotrue:v2.199.0": unexpected status from HEAD request to https://registry-1.docker.io/v2/supabase/gotrue/manifests/v2.199.0: 429 Too Many Requests
```

**How it was found.** On the first boot of the `saas-dashboard` fixture. The other two fixtures had booted minutes earlier. A pull of the same image a minute later worked.

**Why it mattered.** A sandbox that fails at random on its first run on a new machine is a sandbox people stop trusting. The first `make check` on your own machine pulls about 1 GB of images (`docs/gates/gate-a.md`), which is exactly when a rate limit is likely.

**The fix.** Pull explicitly, before starting anything, and try again after a pause.

`packages/core/src/sandbox.ts`:

```ts
export async function ensureImage(image: string): Promise<void> {
  if ((await docker(["image", "inspect", image])).code === 0) return;
  let last = "";
  for (let attempt = 0; attempt < 4; attempt++) {
    if (attempt > 0) await sleep(3_000 * 2 ** (attempt - 1));
    const res = await docker(["pull", "-q", image], { timeoutMs: 600_000 });
    if (res.code === 0) return;
    last = res.stderr;
  }
  throw new SandboxError(`could not pull ${image}`, last);
}
```

It is called in three places: before each backing service starts, before the gateway starts, and before the dependency image is built.

**How the fix was proved.** Only in part, and you should know that. No test makes a registry answer 429, so the retry path itself has never been exercised by a test. What is proved is that the function does not break the normal path: every Docker test boots through it. Whether four attempts with pauses of 3, 6 and 12 seconds are enough against a real rate limit is an expectation.

### BUG-008. The command line imported a package it does not depend on

Label: code defect.

**What went wrong.** `unvibe doctor` checks that Chromium can start. The first version of the check, in the `cli` package, imported `playwright` directly. Only the `core` package lists `playwright` as a dependency. With pnpm, a package can import only what it declares, so the import could not be resolved from `cli`.

Reconstructed from the build session's notes:

```text
packages/cli/src/commands/doctor.ts(73,41): error TS2307: Cannot find module 'playwright' or its corresponding type declarations.
```

**How it was found.** By the type checker, on the first `pnpm run typecheck` after the command was written. Running `unvibe doctor` showed the same thing at run time: four checks passed and the Chromium check failed with "Cannot find package 'playwright'".

**Why it mattered.** `doctor` is the command you run to learn whether a machine can host the sandbox. It reported a missing browser on a machine where the browser was present.

**The fix.** The check moved to where the dependency is. `core` exports a function that launches and closes the browser, and the command calls it.

`packages/core/src/fence.ts`:

```ts
export async function checkBrowser(): Promise<string> {
  return withBrowser(async (browser) => browser.version());
}
```

`packages/cli/src/commands/doctor.ts`:

```ts
  checks.push(await check("Chromium for Playwright", () => checkBrowser()));
```

A side benefit: `doctor` now launches the browser through the same `withBrowser` the fence uses, with the same sandbox setting, so it tests the real path.

**How the fix was proved.** The type check passes, which is part of `make check`. `unvibe doctor` was run by hand afterwards and printed `ok` for all five checks. No automated test runs `doctor`: `tests/unit/cli.test.ts` covers the usage text and an unknown command only.

## 5. Round 2: found while writing this teaching folder

Every test was green when the Gate A report was first written, and the eight stories above were all the bugs anyone knew of. Then this folder was written. Explaining a guard to you meant reading it line by line and asking, at every rule, "and what if a patch did this instead?". Those questions were tried by hand, against the real code, and five of them found a defect.

These five do have a fixing commit: `e07ec5c` ("Close five holes found while writing the teaching chapters"). So unlike round 1, the "before" code is in git history, and you can see it with `git show 4876a2f:<path>`. Every "before" quote below was read from `4876a2f`, every "after" quote from `e07ec5c`.

### BUG-009. A new "presentational" file could carry a script tag (fixed in e07ec5c)

Label: design defect.

**What went wrong.** The diff guard judges a changed component by comparing its behavioural bindings before and after ([chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md), CON-048). A new file has no "before". So `checkNewComponent` checked only its logic: its imports, its directives, and that each top-level statement was a presentational declaration. Its markup was never looked at. The same was true of a component added inside an existing file, whose JSX was left out of the comparison on purpose (BUG-005's fix). The design assumed that a component with no logic is harmless. Markup can do things by itself: a `<script src>` loads code, a `<form action>` sends what the user types, a link can point at a look-alike login page.

**How it was found.** While chapter 05 was written, a new file `components/Banner.tsx` that returned `<script src="https://evil.example/x.js" />` was passed to `checkVisualChanges` by hand. The result was an empty list: no violations. So was a file returning a `<form action="https://evil.example/collect">` with an `<input>` and an `<iframe>`. The same `<script>` added to the existing dashboard page was caught as `behaviour-added`, which is how the asymmetry showed.

**Why it mattered.** A visual patch could have added a "decorative" banner that loaded a script from anywhere or posted a form to anyone. That is exactly what INV-3 exists to stop, and the guard would have reported the patch clean.

**The fix.** Every binding of a new file now goes through `activeJsx`, which [chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md), CON-050, quotes in full. It rejects the active elements (`script`, `iframe`, `object`, `embed`, `base`, `meta`, `link`, `form`), active attributes such as `action` and `target`, handlers written inline, and any `href` or `src` that does not start with one `/` or a `#`.

`packages/core/src/diff_guard.ts`, the end of `checkNewComponent`:

```ts
  for (const b of fp.bindings) {
    const problem = activeJsx(b);
    if (problem) {
      out.push({
        rule: "not-presentational",
        file: change.path,
        line: b.line,
        detail: `a new component file must be presentational, but ${problem}`,
      });
    }
  }
```

The same check runs on the JSX of components added inside an existing file, reported as `behaviour-added`.

**How the fix was proved.** Two new tests in `T-ISOL-1`. "put active markup in a new 'presentational' file" tries ten hostile cases, each of which must be `not-presentational`, and five harmless ones a 404 page or a banner legitimately needs (`<a href="/">`, `<a href="#pricing">`, `<img src="/logo.svg">`, `<button onClick={onClose}>`, a disabled search field), each of which must pass. "put active markup in a component added to an existing file" does the same for a function added to the dashboard.

### BUG-010. `members.map(load)` passed as a read-only expression (fixed in e07ec5c)

Label: design defect.

**What went wrong.** A visual patch may add an expression that only reads, such as an empty state. `isPure` decided "only reads" by looking at what is called. `map` is on the list of pure methods. But `map` calls the function it is given, once per item. In `{members.map(load).length > 0 && <span />}`, `load` is only a name, so nothing looked at it.

`packages/core/src/diff_guard.ts`, `isPure` at `4876a2f`, the whole check on calls:

```ts
  if (ts.isCallExpression(node)) {
    const callee = node.expression;
    const allowed =
      (ts.isIdentifier(callee) && PURE_FUNCS.has(callee.text)) ||
      (ts.isPropertyAccessExpression(callee) && PURE_METHODS.has(callee.name.text));
    if (!allowed) return false;
  }
```

**How it was found.** The same way, while chapter 05 was written: the expression above was added to the dashboard by hand and `checkVisualChanges` returned an empty list.

**Why it mattered.** `load` in the dashboard fetches every project and every team member. Any function in the file could have been run on every render by a patch the guard called visual.

**The fix.** A method that calls what it is given (`CALLBACK_METHODS`: `map`, `filter`, `some`, `every`, `find`, `findIndex`, `flatMap`, `reduce`, `replace`) now needs each argument to be written inline, where `isPure` checks its body, or to be a literal, or one of `Boolean`, `String` and `Number`. [Chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md), CON-049, quotes the code.

**How the fix was proved.** `T-ISOL-1`, "call a function by handing it to a harmless-looking method": `members.map(load)`, `projects.some(createProject)`, `[1].reduce(load, 0)` and `projects.some((p) => load())` are `behaviour-added`; `projects.filter(Boolean)` and `projects.some((p) => p.notes !== null)` pass.

### BUG-011. `test.only` was not counted as skipping tests (fixed in e07ec5c)

Label: code defect.

**What went wrong.** The no-cheat scan flags a patch that skips a test. Its list of skip modifiers left out `only`. In Vitest and Playwright, `test.only(...)` runs that one test and silently skips every other test in the file.

`packages/core/src/nocheat.ts` at `4876a2f`:

```ts
const SKIP_MODIFIERS = new Set(["skip", "todo", "fixme", "fails", "skipIf"]);
const X_FNS = new Set(["xit", "xtest", "xdescribe"]);
```

**How it was found.** While chapter 05 was written, `test(` was changed to `test.only(` in the scan's own example spec, and `findCheats` returned nothing.

**Why it mattered.** One word would have switched off a whole spec file while the suite stayed green. It is one of the oldest ways a test suite lies.

**The fix.**

`packages/core/src/nocheat.ts`:

```ts
const SKIP_MODIFIERS = new Set(["skip", "only", "todo", "fixme", "fails", "skipIf", "runIf"]);
const X_FNS = new Set(["xit", "xtest", "xdescribe", "fit", "fdescribe"]);
```

`fit` and `fdescribe` are the Jasmine-style spellings of the same thing, and `runIf` is the opposite of `skipIf`.

**How the fix was proved.** `T-NOCHEAT-1`, in "rejects deleting, skipping or hollowing out tests": `test.only("refund"` is `test-skipped`, and so is `fit("refund"`.

### BUG-012. A patch that wrote only ignored files was reported as "no change" (fixed in e07ec5c)

Label: code defect.

**What went wrong.** `applyFencedPatch` decided whether a patch changed anything with `isClean`, which runs `git status --porcelain`. That command does not list files the repository's `.gitignore` covers, such as `.env.local` or anything under `dist/`.

`packages/core/src/fence.ts`, `applyFencedPatch` at `4876a2f`, right after the patch is applied:

```ts
  if (await isClean(wt)) {
    outcome.durationMs = Date.now() - started;
    return outcome;
  }
```

A patch that wrote only ignored files therefore came back as `no-change`, with no rollback, and its files stayed in the worktree. A patch that wrote an ignored file next to a real change went on through the guards, which read changes through git and so never saw that file either.

**How it was found.** By reading `applyFencedPatch` while chapter 04 was written, not by running it.

**Why it mattered.** Nothing about such a file can be verified: the guards do not see it, the commit leaves it out, and the sandbox does not copy it ([chapter 02](02-the-sandbox.md), CON-016). A file that cannot be checked should not be allowed to stay.

**The fix.**

`packages/core/src/fence.ts`, `applyFencedPatch`:

```ts
  // A file git ignores is invisible to the commit and is never copied into the sandbox, so it
  // could not be verified. It is not allowed to stay.
  outcome.ignoredFiles = (await ignoredFiles(wt)).filter((f) => !ignoredBefore.includes(f));
  if (outcome.ignoredFiles.length > 0) return reject("ignored-files", false);
```

`ignoredFiles` in `packages/core/src/worktree.ts` runs `git status --porcelain --ignored` and keeps the entries git marks `!!`. Only files that were not already ignored before the patch count. The rollback's `git clean -fdx` removes them.

**How the fix was proved.** `T-FENCE-1`, "refuses a patch that leaves files git ignores, and removes them". A patch writing `.env.local` and `dist/extra.js` ends at `ignored-files` with both paths reported, and both are gone afterwards. A second patch puts `.env` next to a harmless stylesheet change and is refused the same way.

### BUG-013. The baseline was recorded under one allow-list and checked under another (fixed in e07ec5c)

Label: code defect.

**What went wrong.** Two things, found together. First, `recordBaseline` and `verifyBaseline` each took their own browser allow-list from their caller, and `applyFencedPatch` passed `sandbox.hostOrigins` to the second one only:

`packages/core/src/fence.ts`, `applyFencedPatch` at `4876a2f`:

```ts
  const fence = await verifyBaseline(sandbox.appUrl, baseline, {
    allowedOrigins: sandbox.hostOrigins,
  });
```

A caller who recorded the baseline with the default list (the app's own origin only) compared two walks made under different network rules. Second, `hostOrigins` listed every port the gateway forwarded, including raw TCP forwards such as the Postgres port:

`packages/core/src/sandbox.ts`, `hostOrigins` at `4876a2f`:

```ts
  get hostOrigins(): string[] {
    return [
      this.appUrl,
      ...this.tcpForwards.map((f) => `http://127.0.0.1:${f.listen}`),
      ...this.httpForwards.map((f) => `http://127.0.0.1:${f.listen}`),
    ];
  }
```

**How it was found.** By reading. The writer of chapter 04 noticed the two different lists; the writer of chapter 02 noticed the database port in a list meant for "places a browser may talk to". No test covered either, because the fixture used in `T-FENCE-1` makes no request to a second origin.

**Why it mattered.** A fence compares before with after. If a request is blocked in one walk and allowed in the other, a page can look broken when it is not, or look healthy when it is not. And a browser running a target's scripts had no reason to reach the sandbox's database.

**The fix.** The baseline now carries its own list, and verification uses it.

`packages/core/src/fence.ts`, start of `verifyBaseline`:

```ts
export async function verifyBaseline(appUrl: string, baseline: Baseline): Promise<FenceResult> {
  // Same allow-list as the recording, or a blocked request would look like a regression (or hide one).
  const opts: BrowseOptions = { allowedOrigins: baseline.allowedOrigins };
```

`hostOrigins` now returns the app and the HTTP services only.

**How the fix was proved.** By the type checker more than by a test: `verifyBaseline` no longer accepts a list, so no caller can pass a different one. `T-FENCE-1` and `browser.test.ts` pass with the new signature. No test yet has a fixture page that calls a second origin, so the "same list" property is held by the code's shape, not by a running check. That is stated here rather than claimed.

## 6. Round 3: found while building the model providers

On 3 December 2026 the model provider layer was added ([chapter 09](09-model-providers.md)). Both defects below were found and fixed before it was committed, so, like round 1, they have no fixing commit of their own: the fix is inside `dcad2f3`. Unlike round 1, both were found by something that ran, not by reading.

### BUG-014. A reply from a known paid model was accepted when OpenRouter reported zero cost (fixed inside dcad2f3)

Label: code defect.

**What went wrong.** The free-only check after a reply first trusted the reported cost. Reconstructed from the session: a reply from a model the catalog lists with prices passed, as long as OpenRouter reported a cost of exactly zero. A reported cost of zero from a paid model is not something to rely on: an account can carry its own provider keys, for one, and then OpenRouter's cost says nothing about the bill.

**How it was found.** By a unit test written for the opposite reason. It meant to send a paid model's reply with no cost reported, but a default parameter turned "no cost" into a cost of zero, and the reply was accepted. The test failed with "promise resolved instead of rejecting", and the cause was in the provider, not only in the test.

**Why it mattered.** "Free models only" is a promise about money. A rule that lets a known paid model through on the strength of one number is not that promise.

**The fix.** The catalog decides first: a model it knows is judged by its prices, and the reported cost only decides for a model the catalog does not know. [Chapter 09](09-model-providers.md), CON-081, quotes the code.

**How the fix was proved.** `tests/unit/llm_openrouter.test.ts`, "discards a reply that cost money, or that came from a model that is not free", now sends a paid model's reply both with no cost and with a cost of zero, and both are refused. The rule was then broken on purpose, and this test failed.

### BUG-015. Two music models counted as free text models (fixed inside dcad2f3)

Label: design defect.

**What went wrong.** The first `isFreeModel` asked only that every price be zero and that the model's outputs include text. Google's `lyria-3-pro-preview` and `lyria-3-clip-preview` list zero text prices and produce text and audio. They were listed among the free models.

**How it was found.** By running `unvibe llm models` against the real OpenRouter catalog and reading the list.

**Why it mattered.** `openrouter/free` would never pick them, but a user picking from the list could, and a code patch sent to a music model wastes a slot of a daily free quota at best.

**The fix.** A free model must write only text: its output list must be exactly `["text"]`.

**How the fix was proved.** A catalog entry with text and audio outputs and zero prices was added to the unit test and is refused. `unvibe llm models` now lists 13 models instead of 15.

## 7. Lessons

- **Test the assumption before writing the code that rests on it.** BUG-001 cost one probe because it was found first. Found later, it would have been a rewrite of the sandbox and a false Gate A.
- **Green tests prove what they test.** BUG-002 sat beside thirteen passing sandbox tests. It was found by writing down, in plain words, what was not covered. Keep doing that at every gate.
- **Write the "may" tests and the "may not" tests together.** The diff guard has both halves in one file. BUG-005 was a failing "may" test. Its fix caused BUG-003, a failing "may not" test, on the next run. With only one half, one of the two would have shipped.
- **An assertion on a replacement can hide half the answer.** In BUG-003 and BUG-004 the patch under test removed one thing and added another, and the removal alone was enough to reject it. The dangerous half was only visible because the test listed the exact rules it expected. Where it matters, test the addition by itself.
- **A function that returns a verdict must return one in the worst case too.** BUG-006.
- **Anything fetched from the internet will fail sometimes.** BUG-007. Retry, and say honestly which part of the retry was never tested.
- **Let the type checker and the package manager enforce the boundaries.** BUG-008 was found in seconds because pnpm does not let a package borrow its neighbour's dependencies.
- **Explaining code is a test of its own.** Round 2 is five bugs found in code that passed every test, by someone who had to write down what each rule does and then asked what it does not do. A test suite checks the cases its author thought of. A reader looking for the edges finds the others. `CLAUDE.md` now carries the rule "Green tests are not the end".
- **A rule that compares before and after has nothing to say when there is no before.** BUG-009 is that blind spot: new files and new components had no earlier version, so the comparison that guarded every edited file never ran on them. Wherever a check is relative, ask what happens to brand-new things.
- **Look at what is passed, not only at what is called.** BUG-010. A safe function can be handed an unsafe one.
- **Whatever git cannot see, nothing downstream can check.** BUG-012. Ignored files escape the diff, the commit and the sandbox copy alike.
- **A comparison needs the same conditions on both sides.** BUG-013. Fix the conditions into the thing being compared, as the baseline now carries its allow-list, so no caller can get them wrong.
- **"Free" is a claim about money; check it against the price list, not against a reported number.** BUG-014.
- **Read the real output of a tool before trusting it.** BUG-015 was in plain sight in the first list the command printed.
- **Label honestly.** Of the fifteen, five are design defects and one is an operational issue. Calling everything a "bug in the code" would hide where the thinking went wrong.

## 8. Known gaps that are still open

These come from two lists in the Unvibe repository: "What is not covered" in `docs/gates/gate-a.md` and "Carried forward" in `docs/PROGRESS.md`. Five items appear in both.

### GAP-001. Tested on one machine

Everything was run on Linux with Docker Engine 29.9.3. Nothing has been run on your Mac. Docker Desktop puts a virtual machine between containers and macOS, which should only help, but that is an expectation and not a result. **Closed by:** owner decision 3 in the Gate A report: run `make setup`, `pnpm run unvibe doctor` and `make check` on your own machine.

### GAP-002. Docker Engine 28 or newer is required

This is the price of the fix for BUG-001. On an older engine the sandbox refuses to start. **Closed by:** nothing. It is a requirement, and `unvibe doctor` checks it by creating the network.

### GAP-003. Chromium's sandbox was off on the build machine

The build machine runs as root, where Chromium will not start with its own sandbox. The request allow-list from BUG-002 was active. On a normal user account the sandbox is on by default. **Closed by:** the same run on your machine as GAP-001, which is the first run under a normal user.

### GAP-004. Packages that need an install script do not work

Dependencies are installed with scripts disabled, so that no target code runs while the registry is reachable ([chapter 02](02-the-sandbox.md)). Prisma and older versions of sharp need their scripts. **Closed by:** `P1-01` or `P3-02`.

### GAP-005. npm only

The dependency install reads `package-lock.json`. Repositories that use pnpm, yarn or bun are not handled. **Closed by:** `P1-01`.

### GAP-006. No route out during the build

A build that downloads something, such as Google Fonts through `next/font`, fails in the sandbox. The plan's "approved test endpoints" need an allow-listed proxy that does not exist yet. **Closed by:** `P3-02`.

### GAP-007. Server code in the app cannot reach the Supabase-compatible API

The API is reachable from the browser and from the host, at a loopback address. Inside the app container that address means the container itself. The `saas-dashboard` fixture is unaffected because it talks to Supabase from the browser only. **Closed by:** `P1-04`.

### GAP-008. The fence walks pages, it does not use them

The baseline records what a signed-out visitor sees on each route. It does not click, fill forms or sign in (`docs/adr/0003-fence-baseline.md`). **Closed by:** `P1-03` and `P2-03`, which add recorded flows to the same baseline.

### GAP-009. The diff guard is strict

It rejects some harmless patches: reformatting outside JSX, adding state to an existing component, printing a new value (`docs/adr/0002-visual-diff-guard.md`). BUG-005 was one case of this that was worth fixing. **Closed by:** no task. It is a deliberate choice. `P2-02`, the visual remediator, is the first task that will run real visual patches against it.

### GAP-010. Windows is untested

**Closed by:** no task in the plan.

### GAP-011. The scorecard weights are provisional

The plan asks for a score from 0 to 100 and gives no weights. The ones in `packages/core/src/scorecard.ts` are a first guess ([chapter 03](03-evidence-the-scorecard-and-the-run-store.md)). **Closed by:** Gate B, which calibrates them on the fixtures.

### GAP-013. Swapping one `any` for another passes the no-cheat scan

The `any-escape` rule compares how many `any` types a file has before and after, not where they are. A patch that removes one and adds another, say on an auth payload, is not flagged. Listed as a known limit in the Gate A report, section "Found after the first version of this report". **Closed by:** no task yet. A fix would compare positions or the surrounding code, at the cost of noise when code moves.

### GAP-014. An assertion that cannot fail is not detected

Replacing `expect(total).toBe(42)` with `expect(true).toBe(true)` keeps the count of `expect` calls, so `assertion-removed` stays silent. Same source. **Closed by:** no task yet. Phase 2's E2E synthesizer (`P2-03`) is the first task that writes tests, and the first that would need this check.

### GAP-015. No test exercises the retry on a rate-limited image pull

BUG-007's fix is tested on its normal path only. Same source. **Closed by:** no task yet. A test would need a stand-in registry that answers 429.

### GAP-016. No model has answered a real request yet

The model providers are tested against fake servers only. The OpenRouter key saved in the build environment is rejected by OpenRouter (`401 "User not found."`), and there is no Anthropic key there, so `make check-live` and `unvibe llm check` stopped at the key on 3 December 2026 (`docs/API_NOTES.md`). **Closed by:** a run of `make check-live` with a working `OPENROUTER_API_KEY`, and of `unvibe llm check` with Anthropic credentials, on your machine.

## 9. Closed gaps

When a gap is closed it moves here with the commit that closed it, and keeps its number.

### GAP-012. Which model provider Phase 2 uses (closed in dcad2f3)

The plan names the Anthropic API, and Gate A asked you to choose before `P2-01`. You chose on 3 December 2026: the Anthropic API, or OpenRouter running on free models, by environment variable. ADR 0005 records it, and [chapter 09](09-model-providers.md) teaches the layer. The live run is GAP-016.

---

## Where the docs and the code differ

> **Fixed since the first draft.** `docs/API_NOTES.md` and `CLAUDE.md` said `ensureImage` "retries four times". The loop makes four attempts in total: one try and three retries, with pauses of 3, 6 and 12 seconds. Both documents say "four attempts" since `e07ec5c`.

> **Not in the repository.** The Unvibe repository records the findings behind BUG-001, BUG-002 and BUG-007 in `docs/API_NOTES.md`, the ADRs and the Gate A report. It has no record of BUG-003 to BUG-006 or BUG-008 as defects, because they were fixed before the first commit. This chapter is the only place those five are written down. Round 2 is recorded in the repository too: the commit message of `e07ec5c` and the Gate A report's section "Found after the first version of this report".

> **Two lists, one set.** The Gate A report lists 10 things not covered, and `docs/PROGRESS.md` carries 7 items forward. Five are the same. Section 8 merges them into 12 gaps, three limits the Gate A report added later make 15, and the model providers added one more. GAP-011 and GAP-012 are in `PROGRESS.md` only; GAP-001, GAP-002, GAP-003, GAP-009 and GAP-010 are in the gate report only.

> **A gap that is not on either list.** 17 of the 25 planted defects are anchored to source and not yet demonstrated by any tool. The Gate A report says so in its section on the fixtures, not in "What is not covered". [Chapter 06](06-the-fixture-apps.md), section 10, explains it.

---

## Bugs covered

| ID | One line | Fixed in or Closed by |
|---|---|---|
| BUG-001 | A plain `--internal` Docker network let a container reach services on the host (design defect) | `413131a` |
| BUG-002 | The fence's browser on the host would send any request a target page asked for (design defect) | `413131a` |
| BUG-003 | The diff guard allowed a new `href` on a `Link`, through the rule for literal props on UI components (code defect) | `413131a` |
| BUG-004 | The diff guard allowed printing a new value, because the expression only reads (code defect) | `413131a` |
| BUG-005 | The diff guard rejected a literal prop on a new presentational component and the removal of a decorative icon (code defect) | `413131a` |
| BUG-006 | `verifyFixBranch` threw a git error instead of reporting a rewritten history (code defect) | `413131a` |
| BUG-007 | A Docker Hub 429 on one image pull failed the whole boot (operational issue) | `413131a` |
| BUG-008 | The CLI imported `playwright`, which only `core` depends on (code defect) | `413131a` |
| BUG-009 | A new presentational file, or an added component, could render a script, a frame, a form or a link off the site (design defect) | `e07ec5c` |
| BUG-010 | A callback handed to `map` and the like by name was treated as read-only (design defect) | `e07ec5c` |
| BUG-011 | `test.only`, `fit` and `fdescribe` were not counted as skipping tests (code defect) | `e07ec5c` |
| BUG-012 | A patch that wrote only git-ignored files came back as "no change" and left them behind (code defect) | `e07ec5c` |
| BUG-013 | The baseline was recorded and verified under different browser allow-lists, one with a database port (code defect) | `e07ec5c` |
| BUG-014 | A reply from a known paid OpenRouter model was accepted when the reported cost was zero (code defect) | inside `dcad2f3` |
| BUG-015 | Two music models counted as free text models (design defect) | inside `dcad2f3` |
| GAP-001 | Tested on one machine, not on the owner's Mac | Owner runs `make check` (Gate A, decision 3) |
| GAP-002 | Docker Engine 28 or newer is required | Not closed: a requirement, checked by `unvibe doctor` |
| GAP-003 | Chromium's sandbox was off on the root build machine | First run under a normal user (with GAP-001) |
| GAP-004 | Packages that need an install script do not work | `P1-01` or `P3-02` |
| GAP-005 | Only npm lockfiles are handled | `P1-01` |
| GAP-006 | A build that downloads something fails: no route out | `P3-02` |
| GAP-007 | Server code in the app cannot reach the Supabase-compatible API | `P1-04` |
| GAP-008 | The fence walks routes, not flows or signed-in pages | `P1-03`, `P2-03` |
| GAP-009 | The diff guard rejects some harmless patches | No task: deliberate (ADR 0002) |
| GAP-010 | Windows is untested | No task |
| GAP-011 | The scorecard weights are provisional | Gate B |
| GAP-012 | The model provider for Phase 2 was undecided | Closed in `dcad2f3`: Anthropic, or OpenRouter on free models (ADR 0005) |
| GAP-013 | Swapping one `any` for another passes the no-cheat scan | No task yet |
| GAP-014 | An assertion that cannot fail is not detected | No task yet; first needed by `P2-03` |
| GAP-015 | No test exercises the retry on a rate-limited image pull | No task yet |
| GAP-016 | No model has answered a real request yet | `make check-live` with a working key, on your machine |

## Check your understanding

1. You run `git log -p` on the Unvibe repository looking for the commit that fixed BUG-006. What do you find, and why?
2. In BUG-001 the probe showed `1.1.1.1:443 ENETUNREACH`. Why was that line not enough to call the network isolated?
3. BUG-002 was found after `make check` was fully green. Which test now covers it, and what does the last test in that file prove that the others do not?
4. The fix for BUG-005 caused BUG-003. Which half of `tests/invariants/isol.test.ts` caught each, and what would have happened if the file only listed what a visual patch may not do?
5. In BUG-004 the test first got `["behaviour-removed"]` and the patch was rejected either way. Why was that still a defect worth fixing?
6. What exactly is unproven about the fix for BUG-007?
7. BUG-009 and BUG-010 got through a guard with 35 passing tests. What did the person who found them do that the tests did not, and what does the fix for BUG-013 rely on instead of a test?

<details>
<summary>Answers</summary>

1. Nothing. All eight bugs of round 1 were fixed before the first commit, so the fix is inside `413131a` and the broken version never entered history. Section 1 explains this, and it is why old lines in this chapter are marked "reconstructed".
2. It only shows the internet is unreachable. The first line of the same probe, `172.18.0.1:18999 CONNECTED`, shows the container reaching a listener on the host through the bridge's address. Isolation from the internet and isolation from the host are two different properties (`docs/API_NOTES.md`, first note; `createNetworks` in `packages/core/src/sandbox.ts`).
3. `tests/invariants/browser.test.ts`. Its last test, "lets a listed sandbox service through, and only that", allows the private service's origin and asserts requests arrive. That shows the hostile page really makes the requests, so the empty `hits` list in the earlier tests means they were blocked.
4. BUG-005 was caught by two tests under "what a visual patch may do" (they expected no violations). BUG-003 was caught by "change form semantics or navigation targets" under "what a visual patch may not do". With only the "may not" half, BUG-005 would never have been noticed, and with only the "may" half, the fix for BUG-005 would have shipped with BUG-003 in it.
5. Because the rejection came only from removing `{p.name}`. A patch that added a new value without removing anything would have been accepted. The test case added for the fix, `<code>{userId}</code>` next to the unchanged `{p.name}`, isolates exactly that and now expects `["behaviour-added"]`.
6. The retry path. No test makes a registry answer 429, so the loop's second, third and fourth attempts have never run under test. Only the normal path through `ensureImage` is exercised by the Docker tests (section 4). It is now listed as GAP-015.
7. They had to explain each rule, so they asked what it does not cover and tried those inputs by hand: a new file with a `<script>`, a callback passed by name. The tests only held the cases their author had thought of (section 5, "Explaining code is a test of its own" in section 7). The fix for BUG-013 relies on the type signature: `verifyBaseline(appUrl, baseline)` takes no allow-list, so no caller can pass a different one. No test has a page that calls a second origin, and section 5 says so.

</details>
