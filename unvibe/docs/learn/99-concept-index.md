# 99. Concept index

Every concept taught in this folder, in the order it is first taught, with the
chapter and section that teaches it. Use it to look an idea up, or to check
that you can explain each one. The glossary at the end expands every
abbreviation the chapters use.

Bugs (`BUG-nnn`) and gaps (`GAP-nnn`) are listed in the "Bugs covered" table
of [chapter 08](08-bugs-and-known-gaps.md). The 25 planted defects (`SD-nn`,
`AW-nn`, `MP-nn`) are listed in [chapter 06](06-the-fixture-apps.md).

## 1. Concepts by chapter

### Chapter 01: The big picture

| ID | Concept | Where |
| --- | --- | --- |
| CON-001 | The 80% vibe wall: the four ways a generated app falls short | [01, Section 1](01-the-big-picture.md#1-the-80-vibe-wall-con-001) |
| CON-002 | Why "make this production ready" fails (the death spiral) and Unvibe's four steps | [01, Section 2](01-the-big-picture.md#2-why-make-this-production-ready-fails-and-unvibes-four-steps-con-002) |
| CON-003 | The four pillars: visual, functional, security, production | [01, Section 3](01-the-big-picture.md#3-the-four-pillars-con-003) |
| CON-004 | Invariants as the design philosophy, each enforced by code and a named test | [01, Section 4](01-the-big-picture.md#4-invariants-as-the-design-philosophy-con-004) |
| CON-005 | INV-1 First, do no harm | [01, Section 5](01-the-big-picture.md#5-inv-1-first-do-no-harm-con-005) |
| CON-006 | INV-2 Evidence before opinion | [01, Section 6](01-the-big-picture.md#6-inv-2-evidence-before-opinion-con-006) |
| CON-007 | INV-3 Isolated pillar mutations | [01, Section 7](01-the-big-picture.md#7-inv-3-isolated-pillar-mutations-con-007) |
| CON-008 | INV-4 Zero escape-hatch cheating | [01, Section 8](01-the-big-picture.md#8-inv-4-zero-escape-hatch-cheating-con-008) |
| CON-009 | INV-5 The target app is untrusted code | [01, Section 9](01-the-big-picture.md#9-inv-5-the-target-app-is-untrusted-code-con-009) |
| CON-010 | INV-6 Atomic, reversible commits | [01, Section 10](01-the-big-picture.md#10-inv-6-atomic-reversible-commits-con-010) |
| CON-011 | The gates A to D | [01, Section 11](01-the-big-picture.md#11-the-gates-a-to-d-con-011) |
| CON-012 | The roadmap, the tasks, and where the project stands (Phase 0 at Gate A) | [01, Section 12](01-the-big-picture.md#12-the-roadmap-the-tasks-and-where-the-project-stands-con-012) |
| CON-013 | The repository map: packages, tests, fixtures, docs | [01, Section 13](01-the-big-picture.md#13-the-repository-map-con-013) |

### Chapter 02: The sandbox

| ID | Concept | Where |
| --- | --- | --- |
| CON-014 | Untrusted code and the threat model: what is protected, and the four paths the sandbox closes | [02, Section 1](02-the-sandbox.md#1-untrusted-code-and-the-threat-model-con-014) |
| CON-015 | Containers in one page: image, container, namespaces, and Docker's convenient defaults | [02, Section 2](02-the-sandbox.md#2-containers-in-one-page-image-container-what-docker-isolates-and-what-it-does-not-con-015) |
| CON-016 | No mounts: the source goes in as a tar stream, with an explicit file list and unfollowed symlinks | [02, Section 3](02-the-sandbox.md#3-no-mounts-the-source-goes-in-as-a-tar-stream-con-016) |
| CON-017 | No host environment: nothing inherited, `.env` files left behind, per-run mock values, `assertNoHostSecrets` | [02, Section 4](02-the-sandbox.md#4-no-host-environment-mock-credentials-assertnohostsecrets-and-leaving-env-files-behind-con-017) |
| CON-018 | No route out: a plain internal network still reaches the host, and the isolated gateway mode that stops it | [02, Section 5](02-the-sandbox.md#5-no-route-out-the-internal-network-what-it-still-lets-through-and-the-isolated-gateway-mode-con-018) |
| CON-019 | The gateway container: loopback ports forwarded inward to fixed services | [02, Section 6](02-the-sandbox.md#6-the-gateway-container-the-only-door-opening-inward-con-019) |
| CON-020 | No privileges: user `node`, all capabilities dropped, `no-new-privileges`, memory, CPU and process limits | [02, Section 7](02-the-sandbox.md#7-no-privileges-non-root-user-dropped-capabilities-no-new-privileges-limits-con-020) |
| CON-021 | Dependencies installed in an image build with scripts off, cached by a hash of `package.json` and the lockfile | [02, Section 8](02-the-sandbox.md#8-installing-dependencies-with-scripts-off-and-the-cached-dependency-image-con-021) |
| CON-022 | The self-check: `inspect()` reads the real configuration back and `deploy` fails closed | [02, Section 9](02-the-sandbox.md#9-the-self-check-reading-the-configuration-back-and-failing-closed-con-022) |
| CON-023 | Backing stacks: Postgres, the Supabase-compatible stack, the mock model API | [02, Section 10](02-the-sandbox.md#10-backing-stacks-postgres-the-supabase-compatible-stack-the-mock-model-api-con-023) |
| CON-024 | The browser fence: a request allow-list per context, and Chromium's sandbox on unless root | [02, Section 11](02-the-sandbox.md#11-the-browser-is-fenced-too-the-request-allow-list-and-chromiums-sandbox-con-024) |
| CON-025 | Proving it: a hostile spy app, canaries, controls, and deliberate breaks | [02, Section 12](02-the-sandbox.md#12-how-t-sandbox-1-proves-it-the-spy-app-canaries-and-breaking-the-code-on-purpose-con-025) |

### Chapter 03: Evidence, the scorecard and the run store

| ID | Concept | Where |
| --- | --- | --- |
| CON-026 | Evidence before opinion: a finding needs something a machine can check again | [03, Section 1](03-evidence-the-scorecard-and-the-run-store.md#1-evidence-before-opinion-why-a-finding-needs-proof-con-026) |
| CON-027 | `Finding` and the four proof kinds, told apart by `kind` in a discriminated union | [03, Section 2](03-evidence-the-scorecard-and-the-run-store.md#2-finding-and-the-four-proof-kinds-ast-geometry-trace-exploit-as-a-discriminated-union-con-027) |
| CON-028 | Schemas with zod: parse `unknown` input, derive the type from the schema, reject unknown fields | [03, Section 3](03-evidence-the-scorecard-and-the-run-store.md#3-schemas-with-zod-parsing-instead-of-trusting-and-strict-objects-con-028) |
| CON-029 | Shape is not meaning: the semantic check on each proof kind | [03, Section 4](03-evidence-the-scorecard-and-the-run-store.md#4-shape-is-not-meaning-the-semantic-checks-on-each-proof-kind-con-029) |
| CON-030 | One validator at both doors: `AuditReport.add` and `RunStore.addFinding` | [03, Section 5](03-evidence-the-scorecard-and-the-run-store.md#5-the-report-and-the-storage-boundary-one-validator-two-doors-con-030) |
| CON-031 | The scorecard: per-pillar penalties, weighted sum, the critical-security cap, provisional until Gate B | [03, Section 6](03-evidence-the-scorecard-and-the-run-store.md#6-the-scorecard-deterministic-arithmetic-weights-and-the-critical-security-cap-con-031) |
| CON-032 | The run store: three SQLite tables through `node:sqlite`, and the run id pattern | [03, Section 7](03-evidence-the-scorecard-and-the-run-store.md#7-the-run-store-sqlite-through-nodesqlite-runs-findings-events-run-ids-con-032) |
| CON-033 | How `T-EVID-1` proves it: a control, almost-right inputs, and a reason for every rejection | [03, Section 8](03-evidence-the-scorecard-and-the-run-store.md#8-how-t-evid-1-proves-it-con-033) |

### Chapter 04: Worktrees and the regression fence

| ID | Concept | Where |
| --- | --- | --- |
| CON-034 | Git worktrees: a second checkout of the same repository, on its own branch, outside your folder | [04, Section 1](04-worktrees-and-the-regression-fence.md#1-git-worktrees-a-second-checkout-of-the-same-repository-con-034) |
| CON-035 | The fix branch `unvibe/fix-<run_id>`, one pillar per commit, and the two trailers | [04, Section 2](04-worktrees-and-the-regression-fence.md#2-the-fix-branch-one-pillar-per-commit-and-trailers-con-035) |
| CON-036 | Git as an attack surface: hooks, and the safe configuration in `git.ts` | [04, Section 3](04-worktrees-and-the-regression-fence.md#3-git-as-an-attack-surface-hooks-and-the-safe-configuration-in-gitts-con-036) |
| CON-037 | Auditing a fix branch by reading it back: `verifyFixBranch` | [04, Section 4](04-worktrees-and-the-regression-fence.md#4-auditing-a-fix-branch-verifyfixbranch-con-037) |
| CON-038 | No push at all, guarded by a test | [04, Section 5](04-worktrees-and-the-regression-fence.md#5-no-push-at-all-con-038) |
| CON-039 | How `T-GIT-1` proves it: eight ways to break the promise | [04, Section 6](04-worktrees-and-the-regression-fence.md#6-how-t-git-1-proves-it-con-039) |
| CON-040 | The baseline: what the fence records in a real browser, and what it leaves out | [04, Section 7](04-worktrees-and-the-regression-fence.md#7-the-baseline-what-the-fence-records-in-a-real-browser-con-040) |
| CON-041 | Only what held is fenced; error checks are relative to the baseline | [04, Section 8](04-worktrees-and-the-regression-fence.md#8-only-what-held-is-fenced-and-why-checks-are-relative-con-041) |
| CON-042 | The pipeline for one patch: ignored files, cheat scan, diff guard, build, walk, commit | [04, Section 9](04-worktrees-and-the-regression-fence.md#9-the-pipeline-for-one-patch-ignored-files-cheat-scan-diff-guard-build-walk-commit-con-042) |
| CON-043 | Rollback and restore: `git reset`, `git clean`, redeploy, and the 22 ms measurement | [04, Section 10](04-worktrees-and-the-regression-fence.md#10-rollback-and-restore-git-reset-clean-redeploy-and-the-22-ms-measurement-con-043) |
| CON-044 | How `T-FENCE-1` proves it, and what the fence does not cover yet | [04, Section 11](04-worktrees-and-the-regression-fence.md#11-how-t-fence-1-proves-it-con-044) |

### Chapter 05: The diff guard and the no-cheat scan

| ID | Concept | Where |
| --- | --- | --- |
| CON-045 | Why a "styling" patch is dangerous, and the thirteen rules the guard can report | [05, Section 1](05-the-diff-guard-and-the-no-cheat-scan.md#1-why-a-styling-patch-is-dangerous-con-045) |
| CON-046 | Syntax trees: tokens, nodes, JSX elements and attributes, parsed with the TypeScript compiler without running anything | [05, Section 2](05-the-diff-guard-and-the-no-cheat-scan.md#2-syntax-trees-in-one-page-the-typescript-compiler-api-and-jsx-con-046) |
| CON-047 | Default deny by file type: forbidden paths first, then a short allowed list, then refusal | [05, Section 3](05-the-diff-guard-and-the-no-cheat-scan.md#3-default-deny-by-file-type-con-047) |
| CON-048 | The fingerprint: non-UI imports, token strings of code outside JSX with holes, and behavioural bindings, compared as multisets | [05, Section 4](05-the-diff-guard-and-the-no-cheat-scan.md#4-the-fingerprint-imports-code-outside-jsx-with-holes-behavioural-bindings-con-048) |
| CON-049 | What may be added: purity, the JSX-hole rule, literal props, `key`, and `BEHAVIOURAL_PROP` | [05, Section 5](05-the-diff-guard-and-the-no-cheat-scan.md#5-what-a-visual-patch-may-add-purity-analysis-con-049) |
| CON-050 | Presentational components and new files, and the scope of the JSX comparison | [05, Section 6](05-the-diff-guard-and-the-no-cheat-scan.md#6-presentational-components-and-new-files-con-050) |
| CON-051 | Logic hidden in a styling attribute: a presentational attribute is skipped only when its value is pure | [05, Section 7](05-the-diff-guard-and-the-no-cheat-scan.md#7-logic-hidden-in-a-styling-attribute-con-051) |
| CON-052 | Strict on purpose: a false alarm costs a retry, a miss costs a silent regression | [05, Section 8](05-the-diff-guard-and-the-no-cheat-scan.md#8-strict-on-purpose-the-cheap-direction-to-be-wrong-in-con-052) |
| CON-053 | How `T-ISOL-1` proves it: 8 allowed, 25 refused, 2 through a real worktree | [05, Section 9](05-the-diff-guard-and-the-no-cheat-scan.md#9-how-t-isol-1-proves-it-con-053) |
| CON-054 | Escape hatches: the ways to make a checker look away | [05, Section 10](05-the-diff-guard-and-the-no-cheat-scan.md#10-escape-hatches-what-cheating-looks-like-con-054) |
| CON-055 | The eleven no-cheat rules, counted before and after, and the wider `any` rule | [05, Section 11](05-the-diff-guard-and-the-no-cheat-scan.md#11-the-no-cheat-rules-findcheats-con-055) |
| CON-056 | How `T-NOCHEAT-1` proves it: every rule with a case that fires and a case that does not | [05, Section 12](05-the-diff-guard-and-the-no-cheat-scan.md#12-how-t-nocheat-1-proves-it-con-056) |

### Chapter 06: The fixture apps

| ID | Concept | Where |
| --- | --- | --- |
| CON-057 | Why an answer key: recall, precision, false positives and what Gate B measures | [06, Section 1](06-the-fixture-apps.md#1-why-an-answer-key-recall-precision-and-gate-b-con-057) |
| CON-058 | The three fixture apps, their stacks, and how `registry.ts` starts each one | [06, Section 2](06-the-fixture-apps.md#2-the-three-apps-and-their-stacks-con-058) |
| CON-059 | The manifest: 25 entries with anchors, the hint check, and the 8 known extras | [06, Section 3](06-the-fixture-apps.md#3-the-manifest-planted-defectsjson-anchors-and-no-hints-in-the-source-con-059) |
| CON-060 | The 8 visual defects: slop in source, and geometry that must be measured | [06, Section 4](06-the-fixture-apps.md#4-the-visual-defects-con-060) |
| CON-061 | The 6 functional defects: dead handlers, mock data, double submit, fake loading, lost session | [06, Section 5](06-the-fixture-apps.md#5-the-functional-defects-con-061) |
| CON-062 | Tenants and row level security: why `auth.role() = 'authenticated'` is not an ownership check | [06, Section 6](06-the-fixture-apps.md#6-row-level-security-and-tenants-sd-07-explained-from-zero-con-062) |
| CON-063 | Keys in client bundles: `NEXT_PUBLIC_` and `VITE_` publish whatever they hold | [06, Section 7](06-the-fixture-apps.md#7-keys-in-client-bundles-sd-08-and-aw-06-con-063) |
| CON-064 | Broken access control on plain routes: IDOR, mass assignment, the unsigned webhook, the unthrottled paid route | [06, Section 8](06-the-fixture-apps.md#8-broken-access-control-on-plain-routes-idor-mass-assignment-the-unsigned-webhook-the-unthrottled-model-route-con-064) |
| CON-065 | The 3 production defects: a hidden type error, no environment validation, unindexed foreign keys | [06, Section 9](06-the-fixture-apps.md#9-the-production-defects-con-065) |
| CON-066 | Proving defects are real: the boot test, its 14 tests, and why each attack has a control | [06, Section 10](06-the-fixture-apps.md#10-proving-the-defects-are-real-the-boot-test-and-its-controls-con-066) |

### Chapter 07: Tech stack and working rules

| ID | Concept | Where |
| --- | --- | --- |
| CON-067 | Node.js 22, TypeScript strict, ES modules | [07, Section 1](07-tech-stack-and-working-rules.md#1-nodejs-22-typescript-strict-es-modules-con-067) |
| CON-068 | pnpm workspaces and the two packages | [07, Section 2](07-tech-stack-and-working-rules.md#2-pnpm-workspaces-and-the-two-packages-con-068) |
| CON-069 | Vitest and the test layout: fast tests and Docker tests | [07, Section 3](07-tech-stack-and-working-rules.md#3-vitest-and-the-test-layout-fast-tests-and-docker-tests-con-069) |
| CON-070 | ESLint and Prettier | [07, Section 4](07-tech-stack-and-working-rules.md#4-eslint-and-prettier-con-070) |
| CON-071 | make check as the only gate, and pre-commit | [07, Section 5](07-tech-stack-and-working-rules.md#5-make-check-as-the-only-gate-and-pre-commit-con-071) |
| CON-072 | Dependencies in use and why each: zod, typescript as a library, playwright, tsx | [07, Section 6](07-tech-stack-and-working-rules.md#6-dependencies-in-use-and-why-each-con-072) |
| CON-073 | Version pins and why: TypeScript 5.9.3, Playwright 1.63.0 | [07, Section 7](07-tech-stack-and-working-rules.md#7-version-pins-and-why-con-073) |
| CON-074 | The Docker images in use | [07, Section 8](07-tech-stack-and-working-rules.md#8-the-docker-images-in-use-con-074) |
| CON-075 | The documents: PLAN, PROGRESS, API_NOTES, ADRs, gate reports | [07, Section 9](07-tech-stack-and-working-rules.md#9-the-documents-plan-progress-api_notes-adrs-gate-reports-con-075) |
| CON-076 | Working rules: never weaken an invariant, the mutation check, fixtures are an answer key | [07, Section 10](07-tech-stack-and-working-rules.md#10-working-rules-never-weaken-an-invariant-the-mutation-check-fixtures-are-an-answer-key-con-076) |
| CON-077 | Branches and commits in the Unvibe repository | [07, Section 11](07-tech-stack-and-working-rules.md#11-branches-and-commits-in-the-unvibe-repository-con-077) |
| CON-078 | Running it: setup, doctor, check, local.mk | [07, Section 12](07-tech-stack-and-working-rules.md#12-running-it-setup-doctor-check-localmk-con-078) |

### Chapter 09: Model providers

| ID | Concept | Where |
| --- | --- | --- |
| CON-079 | The model's bounded job, and the one provider contract | [09, Section 1](09-model-providers.md#1-the-models-bounded-job-and-the-provider-contract-con-079) |
| CON-080 | Two providers: the Anthropic SDK with refusal fallbacks, and OpenRouter with its free router | [09, Section 2](09-model-providers.md#2-two-providers-the-anthropic-sdk-and-openrouter-con-080) |
| CON-081 | Free means every price zero and text only, checked before the request and after the reply | [09, Section 3](09-model-providers.md#3-what-free-means-and-the-two-checks-con-081) |
| CON-082 | Rate limits, Retry-After, retries and fallback models | [09, Section 4](09-model-providers.md#4-rate-limits-retries-and-fallback-models-con-082) |
| CON-083 | JSON that validates against a schema, with the reason sent back on failure | [09, Section 5](09-model-providers.md#5-json-that-validates-completejson-con-083) |
| CON-084 | No host secret in a prompt, and what a free model's host may keep | [09, Section 6](09-model-providers.md#6-keeping-secrets-out-of-prompts-and-what-free-hosts-may-keep-con-084) |
| CON-085 | Choosing a provider from the environment, the `llm` commands, and the opt-in live check | [09, Section 7](09-model-providers.md#7-choosing-a-provider-from-the-environment-and-the-live-check-con-085) |

## 2. Glossary

| Term | Meaning |
| --- | --- |
| ADR | Architecture decision record. A short dated note that says what was decided and why. In `docs/adr/` in the code repository |
| API | Application programming interface. Here, usually the HTTP routes an app's server answers |
| AST | Abstract syntax tree. The tree a parser builds from source code, where each node is one construct: a call, an attribute, a statement. Chapter 05 |
| Baseline | The record of what worked in the app before any patch, taken by a real browser. Chapter 04 |
| Bind mount | A folder of the host made visible inside a container. The sandbox uses none. Chapter 02 |
| Bridge network | The virtual network Docker gives a group of containers. Chapter 02 |
| Canary | A unique made-up secret planted where a real one would be, so a test can prove nothing leaked by searching for it. Chapter 02 |
| Capability | One slice of root's power in Linux, such as changing file owners. The sandbox drops all of them. Chapter 02 |
| CLI | Command line interface. Here, the `unvibe` command |
| Container | A process that runs with its own files, network and process list, isolated from the host by the operating system. Chapter 02 |
| CORS | Cross-origin resource sharing. The browser rule that decides whether a page on one origin may read a response from another |
| Discriminated union | A type that is one of several shapes, told apart by one field. A proof is told apart by `kind`. Chapter 03 |
| E2E | End to end. A test that drives the whole app through a browser |
| Fallback model | A second model tried when the first cannot answer: refused, rate limited or offline. Chapter 09 |
| Fixture | A small app written to be tested against. Unvibe has three broken ones. Chapter 06 |
| Gate | A written checkpoint with pass criteria where work stops for the owner's review. Chapter 01 |
| GoTrue | The auth service Supabase uses. It signs users up and issues their tokens. Chapter 02 |
| HMAC | A signature made from a message and a shared secret, used to check that a webhook really came from the sender. Chapter 06 |
| Hook (git) | A script in a repository that git runs on events such as commit or checkout. Unvibe switches them off. Chapter 04 |
| IDOR | Insecure direct object reference. A route that returns or changes a record by its id without checking who owns it. Chapter 06 |
| Image | The packed files a container starts from. Chapter 02 |
| Invariant | A rule that must hold at all times, enforced by code and by a named test. Chapter 01 |
| JSX | The HTML-like syntax inside React components |
| JWT | JSON web token. A signed piece of JSON that says who a request comes from and in what role. Chapters 02 and 06 |
| LLM | Large language model |
| Mass assignment | Writing every field of a request body to the database, so a caller can set fields that were never meant to be theirs. Chapter 06 |
| Mutation check | Breaking the code on purpose to confirm that a test fails. Chapters 02 and 07 |
| OpenRouter | A service with one API in front of hundreds of models from many companies, some of them free. Chapter 09 |
| Pillar | One of the four areas Unvibe audits and fixes: visual, functional, security, production. Chapter 01 |
| PostgREST | The service that turns a Postgres database into a REST API. Supabase's data API is PostgREST. Chapter 02 |
| Precision | Of the things a scanner reported, the share that are real. Chapter 06 |
| Rate limit | A cap on how many requests a service accepts per minute or per day. Going over it returns HTTP 429. Chapter 09 |
| Recall | Of the real defects, the share a scanner found. Chapter 06 |
| RLS | Row level security. Postgres rules, called policies, that decide which rows each user may read or write. Chapter 06 |
| Sandbox | The isolated place a target app is built and run. Chapter 02 |
| Schema | A description of the shape data must have. Zod schemas in this project. Chapters 03 and 09 |
| SDK | Software development kit: the library a company publishes for calling its own API. Chapter 09 |
| Service-role key | The Supabase key that bypasses row level security. It belongs on a server only. Chapter 06 |
| SQL | Structured query language, the language of relational databases |
| Structured output | A model feature that constrains the reply to a given JSON Schema. Chapter 09 |
| Tar | An archive format that packs many files into one stream. The source enters the sandbox as a tar. Chapter 02 |
| Tenant | One customer of an app, whose data must stay apart from every other customer's. Chapter 06 |
| Trailer (git) | A `Key: value` line at the end of a commit message. Unvibe uses `Unvibe-Pillar` and `Unvibe-Run`. Chapter 04 |
| Viewport | The size of the browser window a page is rendered in. Chapter 04 |
| WCAG | Web Content Accessibility Guidelines. The standard behind the contrast and tap-target rules. Chapter 06 |
| Webhook | An HTTP request one service sends another to report an event, such as a completed payment. Chapter 06 |
| Worktree | A second checkout of the same git repository in another folder, on its own branch. Chapter 04 |

## Concepts covered

This chapter introduces no concepts of its own. It indexes the 85 concepts of
chapters 01 to 07 and 09.
