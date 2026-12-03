# 03. Evidence, the scorecard and the run store

What you will learn:

- Why Unvibe refuses a finding that comes with an opinion and no proof
- What a `Finding` is, and the four kinds of proof it may carry
- What a schema is, why Unvibe parses data instead of trusting it, and what a strict object buys
- Why a proof with the right shape can still prove nothing, and the second set of checks that catches that
- The two places a finding can enter the system, and why both run the same validator
- How the 0 to 100 score is computed, and which parts of it are still provisional
- Where runs, findings and events are stored, and why the run id has such a strict format
- How `T-EVID-1` proves the rule, and what it does not cover yet

Before this, read: [chapter 01](01-the-big-picture.md), section 6 (INV-2). This chapter is the long version of that invariant.

One thing to know before you start: at the commit this chapter was checked against, no scanner exists yet. Nothing in Unvibe produces a real finding. What exists is the contract every future scanner must meet, and the tests that hold the contract in place. Phase 1 builds the scanners.

---

## 1. Evidence before opinion: why a finding needs proof (CON-026)

### 1.1 The idea

A finding is one claimed defect in an app: "this button does nothing", "this table leaks other users' rows". Evidence is something a machine can check again later and get the same answer. An opinion is a sentence that sounds right.

### 1.2 Why it matters here

You have seen what happens when you ask an AI tool to review code. It answers with confident prose: "the authentication looks weak", "this may cause performance issues". Some of it is right. Some of it describes code that is not there. You cannot tell which without doing the work yourself.

Unvibe is going to change your code on the strength of its findings. A wrong finding leads to a wrong fix. So the plan makes it a hard rule, INV-2: no finding enters the audit report without a deterministic artifact, and it lists the four that count: an exact `file:line` syntax node, a browser measurement, a captured error or failed request, or a reproducible HTTP exploit trace. It ends with: "LLM prose opinions alone are banned."

### 1.3 How this project does it

The rule is the opening comment of the types module.

`packages/core/src/types.ts`, the module comment:

```ts
/**
 * Core data contracts: Finding, Proof, Scorecard.
 *
 * INV-2 (Evidence Before Opinion) lives here. A Finding cannot be constructed
 * without a Proof, and a Proof is one of four machine-checkable artifacts. There
 * is deliberately no "opinion" or free-text proof kind: prose may ride along in
 * `detail`, but it is never what makes a finding valid.
 */
```

Note the last clause. Prose is not forbidden. A finding has an optional `detail` field where a person or a model may explain things. What is forbidden is prose doing the job of proof.

### 1.4 What goes wrong without it

A report full of plausible sentences cannot be measured. Gate B asks for 100% recall on the planted defects and under 5% false positives. You can only count a false positive if each finding points at something checkable.

## 2. Finding and the four proof kinds (ast, geometry, trace, exploit) as a discriminated union (CON-027)

### 2.1 The idea

A union type says "a value is one of these shapes". A discriminated union adds one field that every shape has, with a different fixed value in each, so a program can look at that one field and know which shape it holds. Here the field is `kind`.

### 2.2 Why it matters here

The four pillars prove things in different ways. A dead button is proved by pointing at source code. A page that overflows on a phone is proved by a measurement. A crash is proved by the captured error. A data leak is proved by the requests that leaked the data. One loose "evidence" blob would let any of them be vague. Four exact shapes make each one say precisely what it has.

### 2.3 How this project does it

A finding is seven fields.

`packages/core/src/types.ts`, constant `FindingSchema`:

```ts
export const FindingSchema = z.strictObject({
  id: nonEmpty,
  pillar: z.enum(PILLARS),
  /** "<pillar>/<rule-name>", for example "security/rls-role-authenticated". */
  ruleId: z.string().regex(/^[a-z]+\/[a-z0-9-]+$/, 'expected "<pillar>/<rule-name>"'),
  severity: z.enum(SEVERITIES),
  title: nonEmpty,
  /** Optional explanation. May be written by a person or a model. It is never evidence. */
  detail: z.string().optional(),
  proof: ProofSchema,
});
```

`PILLARS` is `visual`, `functional`, `security`, `prod`. `SEVERITIES` is `critical`, `high`, `medium`, `low`. `proof` has no `.optional()`, so a finding without one does not parse.

The proof is the union.

`packages/core/src/types.ts`, constant `ProofSchema`:

```ts
export const ProofSchema = z.discriminatedUnion("kind", [
  AstProofSchema,
  GeometryProofSchema,
  TraceProofSchema,
  ExploitProofSchema,
]);
```

| `kind` | What it holds | The plan's wording | Typical pillar |
| --- | --- | --- | --- |
| `ast` | `file`, `line`, the kind of syntax node, and the `snippet` of source found there | "an exact `file:line` AST node" | Any static scanner |
| `geometry` | `route`, `viewport`, `selector`, the element's `rect`, and a `metric` with `measured`, `comparator`, `threshold` | "a Playwright viewport bounding-box measurement" | Visual |
| `trace` | `route`, an `event` (`pageerror`, `console-error` or `http`), the message or the request and status, and when it was captured | "a captured `4xx/5xx`/console trace" | Functional |
| `exploit` | `actor`, `victim`, `effect` (`read`, `write` or `delete`), every request and response as `steps`, and a `leakedMarker` | "a reproducible HTTP exploit trace" | Security |

AST stands for abstract syntax tree, the structure a parser builds from source code. [Chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md) explains it. As an example of one kind in full, here is the simplest.

`packages/core/src/types.ts`, constant `AstProofSchema`:

```ts
export const AstProofSchema = z.strictObject({
  kind: z.literal("ast"),
  /** Path relative to the target repository root, with forward slashes. */
  file: nonEmpty,
  line: z.number().int().positive(),
  endLine: z.number().int().positive().optional(),
  column: z.number().int().positive().optional(),
  /** The syntax node that was matched, for example "JsxAttribute" or "CreatePolicyStatement". */
  nodeKind: nonEmpty,
  /** The source text at `file:line`. Must match the file when a repository root is supplied. */
  snippet: nonEmpty,
});
```

`z.literal("ast")` is the discriminator: the field must be exactly that string.

### 2.4 What goes wrong without it

There is no fifth kind. A test tries `{ kind: "opinion", text: "This code looks insecure to me." }` and it is rejected, because `"opinion"` is not one of the four values `kind` may take. If a future scanner cannot express its evidence as one of the four, the right move is to argue for a new kind with its own checks, not to stretch an existing one.

## 3. Schemas with zod: parsing instead of trusting, and strict objects (CON-028)

### 3.1 The idea

TypeScript types exist only while you write code. They are erased before the program runs. So a type like `Finding` is a promise the compiler checks about your own code, and it says nothing about data that arrives at runtime: JSON from a file, output from a model, a row from a database.

A schema is a description of a shape that exists at runtime and can check a value against itself. zod is the library used here. You describe the shape once, and get two things from it: a checker that runs on real data, and the TypeScript type, derived from the same description so the two cannot drift.

Parsing, in this sense, means: take a value you know nothing about, check all of it, and return either a value you can trust or a list of what is wrong.

### 3.2 Why it matters here

Findings will come from many producers, and in Phase 2 some structured output will come from a model. The validator cannot assume its input is well formed. So its input type is `unknown`, the TypeScript type for "I know nothing about this", and the only way to get a `Finding` out is through the schema.

### 3.3 How this project does it

The type is derived from the schema, not written twice.

`packages/core/src/types.ts`:

```ts
export type Finding = z.infer<typeof FindingSchema>;
```

And the validator parses.

`packages/core/src/evidence.ts`, function `validateFinding` (first half):

```ts
export function validateFinding(input: unknown, ctx: EvidenceContext = {}): Finding {
  const parsed = FindingSchema.safeParse(input);
  if (!parsed.success) {
    throw new EvidenceError(
      parsed.error.issues.map((i) => `${i.path.join(".") || "(root)"}: ${i.message}`),
    );
  }
```

`safeParse` never throws. It returns either `{ success: true, data }` or `{ success: false, error }` with one issue per problem, each carrying the path to the bad field. The validator turns those into an `EvidenceError`, whose message starts "Finding rejected, no verifiable proof (INV-2)".

Every object in these schemas is built with `z.strictObject`, not `z.object`. The difference: a plain object schema ignores fields it does not know. A strict one rejects them.

Small building blocks keep the fields honest too.

`packages/core/src/types.ts`:

```ts
const nonEmpty = z.string().trim().min(1);
const sha256Hex = z.string().regex(/^[a-f0-9]{64}$/, "expected a lowercase sha256 hex digest");
const finite = z.number().refine(Number.isFinite, "expected a finite number");
```

`nonEmpty` trims first, so a title of three spaces is empty. `finite` rejects `NaN` and infinity, which are numbers in JavaScript and would make a measurement meaningless.

### 3.4 What goes wrong without it

Without strict objects, prose comes back in through a side door: a producer adds `reasoning: "trust me"` to an otherwise valid proof, and a report viewer later shows it as if it were evidence. `T-EVID-1` tries exactly that.

`tests/invariants/evid.test.ts`:

```ts
  it("rejects unknown extra fields, so prose cannot be smuggled into a proof", () => {
    rejects({ ...base, proof: { ...ast, reasoning: "trust me" } }, /proof/);
    rejects({ ...base, confidence: 0.9, proof: ast }, /confidence|Unrecognized/i);
  });
```

The second line is worth a thought. A `confidence: 0.9` field looks harmless and even useful. It is rejected because a number a model made up about its own certainty is an opinion with a decimal point.

## 4. Shape is not meaning: the semantic checks on each proof kind (CON-029)

### 4.1 The idea

A value can have exactly the right shape and still say nothing. "The page is 375 pixels wide and the limit is 375" is a well-formed measurement of no defect. Checking shape is called syntactic validation. Checking that the content actually demonstrates the claim is semantic validation.

### 4.2 Why it matters here

The schema guarantees a proof is complete. It cannot guarantee the proof is about anything. If only shape were checked, a lazy or confused producer could attach a tidy, valid, empty proof to any claim, and INV-2 would be satisfied on paper only.

### 4.3 How this project does it

After the schema passes, `validateFinding` runs two more checks. The first ties the rule to its pillar: a `ruleId` of `security/...` filed under pillar `visual` is rejected. The second dispatches on `kind`.

`packages/core/src/evidence.ts`, function `checkProof`:

```ts
function checkProof(proof: Proof, ctx: EvidenceContext): string[] {
  switch (proof.kind) {
    case "ast":
      return checkAst(proof, ctx);
    case "geometry":
      return checkGeometry(proof);
    case "trace":
      return checkTrace(proof);
    case "exploit":
      return checkExploit(proof);
  }
}
```

This is the discriminated union paying off. Inside `case "ast"` TypeScript knows `proof` has `file` and `line`. Inside `case "geometry"` it knows there is a `measured`. And because the `switch` covers all four values, adding a fifth kind without a check would be a compile error.

What each check demands:

| Kind | The proof must | Example of a well-formed proof that is rejected |
| --- | --- | --- |
| `ast` | Name a path inside the repository (no absolute path, no `..`). When a repository root is given: the file exists, `line` is within it, and every line of `snippet` is found at that position | `line: 1` when the snippet is really on line 3 |
| `geometry` | Show a violation: `measured comparator threshold` must be false | `scrollWidth 375 <= 375` |
| `trace` | For `http`: carry the request and a status of 400 or above. For the other events: carry the captured message | An `http` trace with status 200 |
| `exploit` | Have different `actor` and `victim`, redact sensitive headers, and demonstrate the `effect` | A trace where every response is 403 |

The geometry rule is short enough to read whole.

`packages/core/src/evidence.ts`, function `checkGeometry`:

```ts
function checkGeometry(proof: GeometryProof): string[] {
  if (holds(proof.measured, proof.comparator, proof.threshold)) {
    return [
      `geometry proof shows no violation: ${proof.metric} ${proof.measured} ${proof.comparator} ${proof.threshold} holds`,
    ];
  }
  return [];
}
```

The proof states the rule that should hold (`scrollWidth <= 375`) and the number measured. If the rule does hold with that number, there is no defect, and the finding is refused.

The exploit check is the most careful, because an exploit claim is the most serious.

`packages/core/src/evidence.ts`, function `checkExploit` (second half):

```ts
  if (proof.effect === "read" || proof.effect === "write") {
    if (!proof.steps.some((s) => ok(s) && shows(s))) {
      issues.push(
        `no 2xx response in the trace contains the marker "${proof.leakedMarker}", so the ${proof.effect} is not demonstrated`,
      );
    }
  } else {
    const seenBefore = proof.steps.slice(0, -1).some((s) => ok(s) && shows(s));
    if (!seenBefore) {
      issues.push("a delete exploit must first show the marker present in an earlier 2xx response");
    }
    if (shows(last)) {
      issues.push("a delete exploit must end with a response where the marker is gone");
    }
  }
```

`ok(s)` means the response status is 2xx. `shows(s)` means the response body excerpt contains the marker. The marker is a value tied to the victim's record, such as a note only tenant A wrote. For a read or a write, some successful response must contain it. For a delete, it must be visible in an earlier successful response and absent from the last one: before and after.

The first half of the same function enforces redaction. A header named `authorization`, `cookie`, `set-cookie`, `apikey` or `x-api-key` must have a value that starts with `[redacted`. Proofs are stored and shown in reports, and a report should not carry a working token, even a sandbox one.

### 4.4 What goes wrong without it

Three limits of these checks, so you do not credit them with more than they do:

- The AST check against the file only runs when the caller supplies `repoRoot`. Without it, the path is checked for safety and the content is taken on trust.
- `bodySha256` must look like a SHA-256 digest (a fingerprint of the full response body). Nothing compares it with anything, because the proof keeps only an excerpt of the body.
- The `screenshot` path of a geometry proof is not checked to exist.

Each is a place where a Phase 1 scanner must be honest on its own, or where the validator should grow.

## 5. The report and the storage boundary: one validator, two doors (CON-030)

### 5.1 The idea

A boundary is a place where data crosses from "might be anything" to "the rest of the program relies on it". The discipline is to validate at every boundary and nowhere else, and to use the same validator at each, so there is one definition of valid.

### 5.2 Why it matters here

A finding can enter Unvibe's results in two ways: into the in-memory report of one audit, and into the database that keeps runs. If only one of them validated, the other would be the way around INV-2.

### 5.3 How this project does it

The first door is the report.

`packages/core/src/evidence.ts`, class `AuditReport` (its state and its `add` method):

```ts
export class AuditReport {
  private readonly items: Finding[] = [];
  constructor(private readonly ctx: EvidenceContext = {}) {}

  add(input: unknown): Finding {
    const finding = validateFinding(input, this.ctx);
    if (this.items.some((f) => f.id === finding.id)) {
      throw new EvidenceError([`duplicate finding id "${finding.id}"`]);
    }
    this.items.push(finding);
    return finding;
  }
```

The list is `private`, `add` takes `unknown`, and the only way in is through `validateFinding`. The getter that exposes the list returns it as `readonly`.

The second door is the store.

`packages/core/src/run_store.ts`, method `RunStore.addFinding` (first lines):

```ts
  /** INV-2 at the storage boundary: a finding without a valid proof is never written. */
  addFinding(runId: string, input: unknown, ctx: EvidenceContext = {}): Finding {
    const finding = validateFinding(input, ctx);
```

Same function, same rules. The `INSERT` comes after it, so a rejected finding never reaches the database.

### 5.4 What goes wrong without it

`tests/unit/run_store.test.ts` checks the second door: a finding with its `proof` removed makes `addFinding` throw `EvidenceError`, and the run's list of findings stays empty. `T-EVID-1` checks the first: after one good finding, one opinion and one duplicate, the report holds exactly one.

Be clear about the state of things: at this commit nothing outside the tests calls either door. The scanners that will are Phase 1. Also note that the two doors treat a repeated id differently: the report throws an `EvidenceError`, while the store has no such check of its own and leaves a repeat to the table's primary key. No test covers that path yet.

## 6. The scorecard: deterministic arithmetic, weights, and the critical-security cap (CON-031)

### 6.1 The idea

A function is deterministic when the same input always gives the same output. The scorecard turns a list of findings into one number from 0 to 100 plus a number per pillar, by arithmetic alone. No model, no judgement, no randomness.

### 6.2 Why it matters here

The score is how progress is judged. Gate C asks that `unvibe fix` lifts the fixture apps from under 30 to over 90. A score that could shift between two runs on the same findings would make that gate meaningless, and would let a tool flatter itself.

### 6.3 How this project does it

Three constants hold every number.

`packages/core/src/scorecard.ts`:

```ts
export const SEVERITY_PENALTY: Record<Severity, number> = {
  critical: 40,
  high: 20,
  medium: 10,
  low: 4,
};

export const PILLAR_WEIGHT: Record<Pillar, number> = {
  visual: 0.2,
  functional: 0.25,
  security: 0.35,
  prod: 0.2,
};

/** An app with a confirmed critical security hole is not production ready, whatever else is true. */
export const CRITICAL_SECURITY_CAP = 40;
```

The computation has three steps:

1. **Per pillar.** Start at 100, subtract the penalty of each finding in that pillar, and stop at 0. The code is `Math.max(0, 100 - penalty)`.
2. **Overall.** Multiply each pillar score by its weight, add the four, and round. The weights sum to 1, so a clean app scores 100.
3. **The cap.** If the security pillar has at least one critical finding and the overall is above 40, the overall becomes 40, and `cappedBy` records why.

Work one example by hand. An app has a single finding: critical, security. The security pillar is 100 - 40 = 60. The other three are 100. Weighted: 100 x 0.2 + 100 x 0.25 + 60 x 0.35 + 100 x 0.2 = 20 + 25 + 21 + 20 = 86. Then the cap applies, and the overall is 40. That is the test in `tests/unit/scorecard.test.ts`:

```ts
  it("caps the overall score when there is a critical security finding", () => {
    const card = computeScorecard([finding("security", "critical", 1)]);
    expect(card.pillars.security.score).toBe(60);
    expect(card.overall).toBe(CRITICAL_SECURITY_CAP);
    expect(card.cappedBy).toMatch(/critical security/);
  });
```

The cap exists because the weighted sum alone says something false. An app that hands every user's data to every other user would score 86, which reads as "nearly ready".

The same file tests the floor (eight high findings in one pillar give 0, not -60), the clean case (100, no cap), and determinism: the same findings in reverse order give an identical scorecard.

### 6.4 What goes wrong without it

Do not read too much into the numbers yet. The module's own comment says so:

```ts
 * Deterministic arithmetic over validated findings. The weights below are
 * provisional: Gate B calibrates them against the fixture apps, which must land
 * under 30 before remediation and over 90 after.
```

The plan asks for a 0 to 100 scorecard and gives no weights. The penalties, the weights and the cap of 40 were chosen in Phase 0 so that the type and its tests could exist. No fixture has been scored, because no scanner produces findings yet. One thing the arithmetic already tells you: the cap alone brings an app to 40, not under 30, so landing under 30 needs heavy penalties in several pillars. Whether the three fixtures do that is exactly what Gate B will measure, and the constants may change then.

## 7. The run store: SQLite through node:sqlite, runs, findings, events, run ids (CON-032)

### 7.1 The idea

SQLite is a database that lives in one ordinary file, with no server to install or start. A run is one invocation of Unvibe against one target. The run store is the file that remembers runs.

### 7.2 Why it matters here

The plan pairs a local dashboard with a "SQLite run store": a scorecard, before and after views, an exploit replay viewer. For that, results have to outlive the process that produced them. And the run needs a name that is safe to use in three other places: a git branch, Docker object names and a directory.

### 7.3 How this project does it

`packages/core/src/run_store.ts` uses `node:sqlite`, the SQLite module built into Node.js 22. `docs/API_NOTES.md` gives the reason: it avoids a native module (a package with compiled C code), which pnpm 10 would not build without explicit approval. The cost is one line of noise: Node prints an `ExperimentalWarning` when it loads.

There are three tables.

| Table | One row is | Key columns |
| --- | --- | --- |
| `runs` | One run | `id`, `target`, `command`, `status`, `started_at`, `finished_at` |
| `findings` | One validated finding of a run | `run_id`, `id`, `pillar`, `rule_id`, `severity`, and the whole finding as `json` |
| `events` | One thing that happened during a run | `seq` (an increasing number), `run_id`, `at`, `kind`, `json` |

`findings` and `events` refer to `runs` with `ON DELETE CASCADE`, so deleting a run deletes what belongs to it. The constructor switches foreign keys on, which SQLite leaves off by default. A finding is stored whole as JSON text, with four of its fields copied into columns so they can be filtered and sorted without unpacking it.

The default path is `":memory:"`, a database that lives in RAM and vanishes when closed. The unit tests use that.

The run id has a format and a pattern.

`packages/core/src/run_store.ts`:

```ts
export const RUN_ID_PATTERN = /^[a-z0-9][a-z0-9-]{2,40}$/;

/** A short, sortable, lowercase id that is safe in branch names and Docker object names. */
export function newRunId(now: Date = new Date()): string {
  return `${now.getTime().toString(36)}-${randomBytes(3).toString("hex")}`;
}
```

The id is the current time in base 36 (digits and lowercase letters), a hyphen, and six random hex characters. Time first means ids sort in the order they were made. The pattern allows only lowercase letters, digits and hyphens, 3 to 41 characters, not starting with a hyphen.

The pattern is checked in three places: here in `createRun`, in `fixBranchName` in `worktree.ts` (the branch is `unvibe/fix-<run_id>`), and in `Sandbox.prepare` in `sandbox.ts` (containers are `unvibe-<run_id>-app`).

### 7.4 What goes wrong without it

The run id is put into shell-free but name-sensitive places. An id like `../../etc` would become a directory path. An id with a space or a capital letter is not a valid Docker name. `T-SANDBOX-1` passes `"../escape"` to the sandbox and `T-GIT-1` passes `"../../etc"` to the worktree code, and both are refused with "invalid run id" before anything is created.

And again the honest state, which the store's own comment now states: the event log is meant for fence results, rollbacks and sandbox boots, and nothing writes to it yet except a unit test. The fence in [chapter 04](04-worktrees-and-the-regression-fence.md) returns its outcome to its caller and does not record it. Wiring the two together belongs to the commands that Phase 1 and Phase 2 add.

## 8. How T-EVID-1 proves it (CON-033)

### 8.1 The idea

A rule that says "reject bad input" is tested mostly with bad input. The interesting cases are not garbage. They are inputs that are almost right: a real proof with one thing wrong. A good negative test also checks why the input was rejected, so it cannot pass by accident for a different reason.

### 8.2 Why it matters here

The plan names the test: `T-EVID-1` "rejects any `Finding` object missing a verifiable `proof` payload". The word that needs testing is "verifiable". Missing is easy. Present but empty of meaning is where a validator fails.

### 8.3 How this project does it

`tests/invariants/evid.test.ts` builds one valid example of each proof kind and a helper.

`tests/invariants/evid.test.ts`, function `rejects`:

```ts
function rejects(input: unknown, pattern: RegExp, ctx = {}) {
  try {
    validateFinding(input, ctx);
  } catch (e) {
    expect(e).toBeInstanceOf(EvidenceError);
    expect((e as EvidenceError).issues.join(" | ")).toMatch(pattern);
    return;
  }
  throw new Error("expected the finding to be rejected");
}
```

It demands three things: the validator threw, what it threw is an `EvidenceError`, and the list of issues matches a pattern that names the reason. If the validator accepts the input, the helper itself throws.

The file has ten tests.

| Test | What it shows |
| --- | --- |
| accepts each of the four proof kinds when the proof holds up | The control: valid findings do pass |
| rejects a finding with no proof at all | Missing, `null` and `{}` |
| rejects prose dressed up as proof | A `kind: "opinion"` object, a bare string, and prose in `detail` next to a proof that has only its `kind` |
| rejects unknown extra fields | `reasoning` inside a proof, `confidence` on the finding |
| rejects an AST proof that does not match the repository | See below |
| rejects a geometry proof whose numbers show no violation | `measured` equal to the limit, a contrast ratio above its minimum, `NaN` |
| rejects a trace with nothing captured | Status 200, no request, no message |
| rejects an exploit trace that does not demonstrate the exploit | No steps, attacker equals victim, marker not in any response, a 403, an unredacted `Authorization` header, a "delete" with no before and after |
| rejects a rule filed under the wrong pillar | A `security/...` rule under `visual` |
| keeps rejected findings out of a report | `AuditReport` ends with one finding after three attempts |

The AST test is the clearest example of "almost right". It writes a real five-line file to a temporary directory, with `onClick={() => {}}` on line 3, and then varies one thing at a time.

`tests/invariants/evid.test.ts` (four of its seven assertions; `// ...` marks one left out):

```ts
    const ok = { ...ast, file: "page.tsx" };
    expect(validateFinding({ ...base, proof: ok }, { repoRoot: repo }).id).toBe("f1");
    // ...
    rejects({ ...base, proof: { ...ok, line: 99 } }, /past the end/, { repoRoot: repo });
    rejects({ ...base, proof: { ...ok, line: 1 } }, /does not match/, { repoRoot: repo });
    rejects({ ...base, proof: { ...ok, snippet: "onClick={handleDelete}" } }, /does not match/, {
      repoRoot: repo,
    });
```

The right file and line pass. A line past the end of the file fails. The right snippet on the wrong line fails. A snippet that is not in the file fails. The remaining assertions cover a missing file and two attempts to point outside the repository (`../../etc/passwd` and `/etc/passwd`).

Eight further tests sit in `tests/unit`: four for the scorecard (section 6) and four for the run store (sections 5 and 7), one of which repeats the INV-2 check at the storage door.

### 8.4 What goes wrong without it

Without the control in the first test, a validator that rejects everything would pass the other nine. Without the reason patterns, a test for "status 200 is not a failure" could pass because of an unrelated typo in the test's own input.

What `T-EVID-1` does not show: that any scanner produces good evidence. It tests the gate, not what will come through it. Whether real findings carry real proof is measured at Gate B, whose pass criteria include "zero findings without machine-verifiable proof".

---

## Where the docs and the code differ

> **Plan and code agree, with one addition.** The plan's INV-2 row lists four artifacts and the code has exactly four proof kinds. The semantic checks (a geometry proof must show a violation, an exploit must demonstrate its effect, sensitive headers must be redacted) are not spelled out in the plan. They are this project's reading of the word "verifiable".

> **Plan and code differ.** The plan asks for a `0-100` Readiness Scorecard and gives no formula. The penalties, weights and the cap in `scorecard.ts` are provisional. `docs/adr/0004-departures-from-the-plan.md` lists this, and `docs/PROGRESS.md` carries "the scorecard weights are provisional" forward to Gate B.

> **Plan and code differ.** The plan lists `scorecard.ts` and a "SQLite run store" without naming a library. The code uses Node's built-in `node:sqlite` (ADR 0004).

> **Fixed since the first draft.** Two comments this chapter first recorded as overstating the code were corrected in `e07ec5c`. The module comment of `run_store.ts` now says the event log is meant for fence results, rollbacks and sandbox boots, and that nothing writes to it yet. The comment on `AstProofSchema` now says the proof is checked against the file "when a repository root is given".

> **Limits, stated.** Three things remain true and are worth knowing. `RunStore.addFinding` defaults to an empty context, so a caller that forgets `repoRoot` stores AST proofs unchecked against their files. `bodySha256` in an exploit step and `screenshot` in a geometry proof are checked for shape only: nothing recomputes the hash or opens the image. And the store has no duplicate check of its own beyond the primary key on `(run_id, id)`, which makes a second insert fail, with no test of that yet.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-026 | Evidence before opinion: a finding needs something a machine can check again | [Section 1](#1-evidence-before-opinion-why-a-finding-needs-proof-con-026) |
| CON-027 | `Finding` and the four proof kinds, told apart by `kind` in a discriminated union | [Section 2](#2-finding-and-the-four-proof-kinds-ast-geometry-trace-exploit-as-a-discriminated-union-con-027) |
| CON-028 | Schemas with zod: parse `unknown` input, derive the type from the schema, reject unknown fields | [Section 3](#3-schemas-with-zod-parsing-instead-of-trusting-and-strict-objects-con-028) |
| CON-029 | Shape is not meaning: the semantic check on each proof kind | [Section 4](#4-shape-is-not-meaning-the-semantic-checks-on-each-proof-kind-con-029) |
| CON-030 | One validator at both doors: `AuditReport.add` and `RunStore.addFinding` | [Section 5](#5-the-report-and-the-storage-boundary-one-validator-two-doors-con-030) |
| CON-031 | The scorecard: per-pillar penalties, weighted sum, the critical-security cap, provisional until Gate B | [Section 6](#6-the-scorecard-deterministic-arithmetic-weights-and-the-critical-security-cap-con-031) |
| CON-032 | The run store: three SQLite tables through `node:sqlite`, and the run id pattern | [Section 7](#7-the-run-store-sqlite-through-nodesqlite-runs-findings-events-run-ids-con-032) |
| CON-033 | How `T-EVID-1` proves it: a control, almost-right inputs, and a reason for every rejection | [Section 8](#8-how-t-evid-1-proves-it-con-033) |

## Check your understanding

1. A scanner reports: pillar `visual`, rule `visual/mobile-overflow`, and a geometry proof with `metric: "scrollWidth"`, `measured: 360`, `comparator: "<="`, `threshold: 375`. Every field is present and well typed. Is the finding accepted? Why?
2. A model returns a finding with a perfect `ast` proof and one extra field on the proof: `explanation: "This handler is clearly a stub."`. What happens, and which design choice causes it?
3. An exploit proof has `effect: "delete"` and a single step: a `DELETE` request answered with 204. Why is it rejected, and what would a valid one look like?
4. An app has two findings: one critical in `security` and one medium in `visual`. Compute each pillar score, the weighted overall, and the final overall.
5. Why does `validateFinding` take `unknown` instead of `Finding`?
6. Someone calls `store.addFinding(runId, finding)` with an `ast` proof whose `line` points at the wrong line of a real file. Is it stored? What would have to change in the call for the mistake to be caught?

<details>
<summary>Answers</summary>

1. No. The shape is valid, so the schema passes, but `checkGeometry` in `packages/core/src/evidence.ts` evaluates `360 <= 375`, finds that the rule holds, and returns "geometry proof shows no violation". A proof has to show the rule being broken. `T-EVID-1`, "rejects a geometry proof whose numbers show no violation", covers the same case with `measured: 375`.
2. It is rejected with an `EvidenceError`. Every object in `packages/core/src/types.ts` is a `z.strictObject`, which refuses fields the schema does not name. The explanation belongs in the finding's `detail` field, which is allowed and is never evidence. `T-EVID-1`, "rejects unknown extra fields, so prose cannot be smuggled into a proof".
3. `checkExploit` requires a delete to show before and after: the marker present in an earlier 2xx response, and absent from the last response. One step has no "earlier", so the issue "a delete exploit must first show the marker present in an earlier 2xx response" is raised. A valid trace has at least a read that returns the marker with a 2xx status, and ends with a response whose body excerpt no longer contains it.
4. Security: 100 - 40 = 60. Visual: 100 - 10 = 90. Functional and prod: 100. Weighted: 90 x 0.2 + 100 x 0.25 + 60 x 0.35 + 100 x 0.2 = 18 + 25 + 21 + 20 = 84. There is a critical security finding and 84 is above 40, so the final overall is 40 and `cappedBy` is set (`packages/core/src/scorecard.ts`).
5. Because TypeScript types are erased at runtime and the input may come from anywhere, including a model. Taking `unknown` forces the function to parse everything with `FindingSchema.safeParse` before it can use any field, and makes the schema the only route to a value of type `Finding`.
6. Yes, it is stored. `addFinding` defaults its context to `{}`, and `checkAst` only compares the snippet with the file when `ctx.repoRoot` is set. Passing `{ repoRoot: "/path/to/target" }` as the third argument makes it read the file and reject the finding with "proof.snippet does not match". `T-EVID-1`, "rejects an AST proof that does not match the repository", always passes the root.

</details>
