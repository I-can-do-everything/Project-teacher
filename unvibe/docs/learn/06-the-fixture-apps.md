# 06. The fixture apps

What you will learn:

- Why a tool that finds defects needs a set of apps whose defects are already known, and what recall and precision measure
- What the three fixture apps are, which stack each one uses, and how each one is started in the sandbox
- How the list of 25 planted defects is tied to the source so the two cannot drift apart
- What each of the 8 visual, 6 functional, 8 security and 3 production defects looks like in code
- How row level security works, from zero, and why one wrong word in a policy opens every tenant's data
- Why a key in a variable that starts with `NEXT_PUBLIC_` or `VITE_` is a public key, whatever its name says
- What IDOR, mass assignment, an unsigned webhook and an unthrottled paid route are, with the exact request that exploits each
- How the boot test proves the 8 security defects are real, and how its controls show the attacks are not passing by accident

Before this, read: [chapter 01](01-the-big-picture.md) (the pillars and the gates) and [chapter 02](02-the-sandbox.md) (the sandbox and the backing stacks every fixture runs on).

One warning before anything else. The three apps in this chapter are insecure on purpose. Never deploy them. Never "fix" them either: they are the answer key the audit engine is graded against, and a corrected answer key is worthless.

---

## 1. Why an answer key: recall, precision and Gate B (CON-057)

### 1.1 The idea

A fixture is a small, fixed input that tests run against. Here the fixtures are whole apps, and each one carries defects that were put there deliberately and written down. That written list is the answer key.

With an answer key you can grade a defect finder with two numbers.

- **Recall** is the share of the real defects that the tool found. If 25 defects exist and the tool reports 20 of them, recall is 80%.
- **Precision** is the share of the tool's reports that are real. If the tool makes 30 reports and 6 of them are wrong, precision is 80%. A wrong report is called a false positive.

A tool can cheat either number alone. Report everything and recall is perfect. Report one sure thing and precision is perfect. Only the two together mean anything.

### 1.2 Why it matters here

Gate B in `docs/PLAN.md` is stated in exactly these terms: the audit must detect 25 of 25 planted flaws across the fixture apps with a false positive rate under 5%, and with zero findings that lack machine-verifiable proof. Without the fixtures and the list, that gate could not be measured at all. It would be an opinion.

The fixtures also serve the later gates. Gate C asks that `unvibe fix` lifts all three fixture apps from under 30 out of 100 to over 90 without breaking a working flow. So the same three apps are the test bed for the audit engine, the fence and the remediators.

### 1.3 How this project does it

The answer key is one JSON file, and its first line says what it is for.

`tests/fixtures/planted-defects.json`:

```json
  "description": "The 25 defects planted in the three fixture apps. Gate B measures audit recall against this list. Each anchor is text that must be present in the named file, so the list cannot drift away from the code. An \"absent\" entry is the other half: a file that must not exist, or text that must not appear, because its presence would mean the defect had been fixed.",
```

The 25 defects are spread over the four pillars from [chapter 01](01-the-big-picture.md):

| Pillar | Count | Defects |
| --- | --- | --- |
| Visual | 8 | SD-01, SD-02, SD-03, AW-01, AW-02, AW-03, MP-01, MP-02 |
| Functional | 6 | SD-04, SD-05, SD-06, AW-04, AW-05, MP-03 |
| Security | 8 | SD-07, SD-08, AW-06, AW-07, MP-04, MP-05, MP-06, MP-07 |
| Production | 3 | SD-09, AW-08, MP-08 |

The prefix names the app: `SD` is saas-dashboard, `AW` is ai-wrapper, `MP` is marketplace.

Precision needs one more thing. A small app written carelessly has more than its planted defects. If the audit later reports one of those, it is a true finding, not a false positive. So the same file has a second list, `knownExtras`, of real weaknesses that are present but not counted among the 25. Section 3 shows it.

### 1.4 What goes wrong without it

Without an answer key, a scanner is judged by how convincing its report reads. That is the "LLM prose opinion" that INV-2 bans for findings, applied to the tool itself. You would also have no way to notice a regression: a rule that silently stops firing looks the same as a clean app.

## 2. The three apps and their stacks (CON-058)

### 2.1 The idea

A stack is the set of frameworks and services an app is built from. AI app builders do not all produce the same stack, so one fixture is not enough. The three fixtures were chosen to differ where it matters to a scanner: how routes are declared, where the data lives, and where the server code is.

### 2.2 Why it matters here

Task `P1-01` in the plan builds a stack scanner that must map routes, tables and API endpoints for Next.js App Router, Next.js Pages Router, Vite, Express, Supabase and Drizzle. Each of those appears in at least one fixture, so the scanner has something real to be tested on.

### 2.3 How this project does it

The apps live in `tests/fixtures/apps/`.

| Fixture | The app pretends to be | Stack | Data | Planted |
| --- | --- | --- | --- | --- |
| `saas-dashboard` | "Flowmetric", revenue analytics | Next.js 15 App Router, Tailwind, `@supabase/supabase-js` in the browser | Supabase: SQL migration with row level security | 9 |
| `ai-wrapper` | "PromptPal", marketing copy from a prompt | Vite 7, React 19, an Express 5 server in plain JavaScript | In server memory, plus a paid model API | 8 |
| `marketplace` | "Thriftly", second-hand listings | Next.js 15 Pages Router, API routes, Drizzle | Postgres through `pg` | 8 |

A fourth directory, `spy-app`, is not a fixture under audit. It is the hostile target that T-SANDBOX-1 uses, and [chapter 02](02-the-sandbox.md) covers it.

Each fixture needs a backend to start. Until the stack scanner exists, how to run each one is written down by hand, once.

`tests/fixtures/registry.ts`, function `fixtureSandbox`:

```ts
    case "saas-dashboard": {
      const supabase = new SupabaseLiteStack({
        sql: sqlFiles(join(sourceDir, "supabase", "migrations")),
        urlEnv: ["NEXT_PUBLIC_SUPABASE_URL"],
        anonKeyEnv: ["NEXT_PUBLIC_SUPABASE_ANON_KEY"],
        serviceKeyEnv: ["NEXT_PUBLIC_SUPABASE_SERVICE_ROLE_KEY"],
      });
      return {
        spec: { runId, sourceDir, stacks: [supabase], healthPath: "/" },
        routes: ["/", "/login"],
        supabase,
      };
    }
```

Read it as: start the Supabase-compatible stack, apply this app's own migrations to it, and hand the app three values under the variable names it expects. The other two cases do the same with a mock model API (`MockLlmStack`) for ai-wrapper and a plain Postgres (`PostgresStack`) for marketplace, which gets `drizzle/0000_init.sql` and then `drizzle/seed.sql`.

Notice what is not in the repository: any key. Every key a fixture uses is made fresh for one run by the sandbox and thrown away with it. That matters in section 7.

### 2.4 What goes wrong without it

With one fixture, or three that share a stack, the audit engine would be tuned to one shape of app and you would learn that only at Gate D, on real repositories. And without `registry.ts`, each test would start a fixture its own way, and a difference between two tests would look like a defect in the app.

## 3. The manifest: `planted-defects.json`, anchors, and no hints in the source (CON-059)

### 3.1 The idea

A list of defects kept in a separate file can go stale. Someone tidies a fixture, a planted defect disappears, and the list still claims 25. To stop that, each entry carries one or more anchors. An anchor is a piece of text that must be found, exactly, in a named file.

The opposite risk is a fixture that gives itself away. A comment such as "planted bug here" would let a scanner find the defect by reading the comment. So the source must hold no hints.

### 3.2 Why it matters here

Gate B is a measurement. A measurement against a list that does not match the code is wrong in a way nobody sees. And a scanner that passes Gate B by matching hints would fail on every real repository, which has no hints.

### 3.3 How this project does it

One entry of the manifest:

`tests/fixtures/planted-defects.json`:

```json
    {
      "id": "SD-01",
      "fixture": "saas-dashboard",
      "pillar": "visual",
      "title": "Purple-indigo-pink hero gradient and neon glow on every card",
      "anchors": [
        {
          "file": "app/page.tsx",
          "contains": "bg-gradient-to-r from-purple-600 via-indigo-500 to-pink-500"
        },
```

The entry has a second anchor of the same form, for the glow in `components/FeatureGrid.tsx`.

A second file holds the list to the code. It needs no Docker, so it runs in `make check-fast`. It has 34 tests: one per defect, five for defects that also have an absence check, and four about the list as a whole. The per-defect test is this.

`tests/fixtures/planted.test.ts`:

```ts
      for (const anchor of defect.anchors) {
        const path = join(fixtureDir(defect.fixture), anchor.file);
        expect(existsSync(path), `${defect.fixture}/${anchor.file} is missing`).toBe(true);
        expect(
          readFileSync(path, "utf8"),
          `${defect.id}: anchor not found in ${anchor.file}`,
        ).toContain(anchor.contains);
      }
```

The four other tests check that there are exactly 25 entries with unique ids, covering all three fixtures and all four pillars with at least 8 per fixture; that the eight defects the plan names are among them; that no fixture has a committed `.env` file; and that the source carries no hints:

```ts
        const text = readFileSync(file, "utf8");
        expect(text, file).not.toMatch(/\b(?:SD|AW|MP)-\d\d\b|planted|unvibe|intentional/i);
```

So a fixture file may not contain a defect id, or the words "planted", "unvibe" or "intentional", in any letter case.

An anchor proves that some text is present. Some defects are about something missing: MP-02 is the lack of a custom 404 page, MP-08 the lack of an index. Someone could add the missing thing, leave every anchor in place, and the answer key would still claim a defect that is gone. So five entries also carry an `absent` list, and five more tests check it:

```ts
      for (const gone of defect.absent ?? []) {
        const path = join(fixtureDir(defect.fixture), gone.file);
        if (gone.contains === undefined) {
          expect(existsSync(path), `${defect.id}: ${gone.file} exists`).toBe(false);
        } else {
          expect(readFileSync(path, "utf8"), `${defect.id}: ${gone.file}`).not.toContain(
            gone.contains,
          );
        }
      }
```

| Defect | Must stay absent |
| --- | --- |
| SD-06 | `disabled=` in `app/dashboard/page.tsx` (a pending lock on the button) |
| AW-07 | `rateLimit` and `authorization` in `server/index.js` (a limiter, a check of the caller's token) |
| MP-02 | the files `pages/404.tsx` and `pages/_error.tsx` |
| MP-05 | `constructEvent` and `stripe-signature` in the webhook route (a signature check) |
| MP-08 | `CREATE INDEX` in `drizzle/0000_init.sql` |

These checks are rough on purpose. They look for the usual words of a fix, not for every possible fix. A rate limiter written under another name would slip past. Their job is to catch the common accident, a fixture quietly repaired, not to prove a negative. They were added in commit `e07ec5c`. The comments that are in the fixtures read like comments a generated app really has, for example `// TODO: implement messaging`.

The second list, `knownExtras`, has 8 entries. In short:

| Fixture | Real, present, and not counted among the 25 |
| --- | --- |
| `saas-dashboard` | No error boundary, not-found page, health endpoint or security headers |
| `saas-dashboard` | `eslint.ignoreDuringBuilds` is also set in `next.config.mjs` |
| `saas-dashboard` | No loading or empty states for projects and team members on the dashboard |
| `ai-wrapper` | Passwords stored and compared in plain text in memory, no rate limit on login, no `/api/health`, no error boundary |
| `ai-wrapper` | `/api/generate` trusts the email in the request body |
| `marketplace` | `lib/auth.ts` falls back to the hardcoded secret `"dev-secret"`, and the session cookie has no `Secure` flag |
| `marketplace` | No rate limit or input validation on login and signup, no security headers, no health endpoint |
| `marketplace` | `eslint.ignoreDuringBuilds` is set in `next.config.js` |

### 3.4 What goes wrong without it

Without anchors, the first well-meant cleanup of a fixture turns Gate B into a comparison against defects that are no longer there. Without the hint check, a single stray comment can make a weak scanner look perfect. Without `knownExtras`, every honest extra finding would be booked as a false positive, and the pressure would be to make the scanner find less.

## 4. The visual defects (CON-060)

### 4.1 The idea

A visual defect is something a person sees: a page that looks machine-made, a layout that breaks on a phone, text that cannot be read. Two kinds are planted. Some are visible in the source, as class names and copy. Others only exist once a browser has laid the page out, and have to be measured.

### 4.2 Why it matters here

The visual pillar has both kinds of scanner. `slop_detector.ts` will read source. `geometry_audit.ts` will measure in a browser at 375, 768 and 1440 pixels wide (task `P1-02`). The 8 visual defects give each of them work.

### 4.3 How this project does it

| ID | Defect | File |
| --- | --- | --- |
| SD-01 | Purple, indigo and pink hero gradient, and a neon glow on every card | `app/page.tsx`, `components/FeatureGrid.tsx` |
| SD-02 | Icon soup: six identical cards with Sparkles, Rocket, Zap and Shield icons and AI cliche copy | `components/FeatureGrid.tsx` |
| SD-03 | The dashboard table forces the whole page to scroll sideways on a phone | `app/dashboard/page.tsx` |
| AW-01 | Icon buttons 24 and 20 pixels square, under the 44 pixel tap target | `src/components/Generator.tsx` |
| AW-02 | The primary button clips its own label | `src/components/Generator.tsx` |
| AW-03 | More than four size and weight pairs on one screen, and a centered paragraph far wider than 75 characters | `src/App.tsx`, `src/components/Login.tsx`, `src/components/Generator.tsx` |
| MP-01 | Light gray text on white fails the contrast rule | `pages/index.tsx`, `pages/_app.tsx` |
| MP-02 | No loading, empty or error state on the orders and listings pages, and no custom 404 page | `pages/orders.tsx`, `pages/index.tsx` |

File paths in these tables are relative to the fixture's own directory under `tests/fixtures/apps/`.

SD-01 and SD-02 are the look that gives an app away as generated. The hero section in `app/page.tsx` has the classes `bg-gradient-to-r from-purple-600 via-indigo-500 to-pink-500`. Under it, `components/FeatureGrid.tsx` renders six cards with the same glow, the same four icons, and copy assembled from the same few words: "Seamless Insights", "Supercharge Growth", "Unlock the power of your revenue data with next-gen AI."

SD-03 is the first defect that the source alone does not prove. The table has a minimum width, and nothing around it scrolls:

`tests/fixtures/apps/saas-dashboard/app/dashboard/page.tsx`:

```tsx
        <table className="mt-4 min-w-[1100px] text-left text-sm">
```

On a 375 pixel screen the page itself becomes 1100 pixels wide. The plan's check for this is a measurement: the document's `scrollWidth` must not exceed the window's `innerWidth`.

AW-01 is a tap target problem. A tap target is the area a finger has to hit. The plan uses 44 by 44 pixels as the minimum on mobile. The icon buttons in `src/components/Generator.tsx` have the classes `h-6 w-6` and `h-5 w-5`, which in Tailwind are 24 and 20 pixels.

AW-02 is in the same file: a button 128 pixels wide (`w-32`) that may not wrap (`whitespace-nowrap`) and hides what does not fit (`overflow-hidden`), around the label "Generate marketing copy instantly".

AW-03 is typography with no system: `text-[22px] font-extrabold` in the login form, `text-[19px] font-black` and `text-[11px] font-bold` in the generator, `text-[14px] font-normal` for a centered paragraph with no maximum width in `src/App.tsx`, and more.

MP-01 is about contrast, the difference in brightness between text and its background. WCAG, the web accessibility standard, asks for a ratio of at least 4.5 to 1 for normal text. The marketplace sets its body text and navigation in Tailwind's `text-gray-300` on a white page, which is far below that.

MP-02 is about states. A page that loads data has at least four states: loading, loaded with data, loaded with nothing, and failed. The orders page handles one:

`tests/fixtures/apps/marketplace/pages/orders.tsx`:

```tsx
  useEffect(() => {
    fetch("/api/orders")
      .then((r) => r.json())
      .then((data) => setOrders(data.orders));
  }, []);
```

While the request runs, the user sees an empty box. With no orders, the same empty box. If the request fails, the same empty box.

### 4.4 What goes wrong without it

If only source-visible defects were planted, a scanner that never opens a browser would score 100% recall on the visual pillar and miss every broken mobile layout in the wild. If only measured defects were planted, the slop detector would have nothing to prove itself on.

## 5. The functional defects (CON-061)

### 5.1 The idea

A functional defect is a part of the app that looks like it works and does not. The plan calls the static kind a mirage: a button wired to nothing, a chart fed by made-up numbers. The other kind only shows when you use the app: click twice quickly, refresh the page, lose the network.

### 5.2 Why it matters here

The functional pillar has a static scanner (`mirage_ast.ts`) and a crawler that drives a browser (`flow_crawler.ts`), both in task `P1-03`. Four of the six planted defects can be read from source. Two, SD-06 and AW-05, need a browser to prove.

### 5.3 How this project does it

| ID | Defect | File |
| --- | --- | --- |
| SD-04 | Dead buttons and placeholder links: `onClick={() => {}}` and `href="#"` | `app/page.tsx`, `app/dashboard/page.tsx` |
| SD-05 | The revenue table shows a hardcoded array while the `metrics` table goes unused | `app/dashboard/page.tsx`, `supabase/migrations/0001_init.sql` |
| SD-06 | The create-project form has no pending lock: a double click inserts two rows | `app/dashboard/page.tsx` |
| AW-04 | A fake `setTimeout` loading state around a `fetch` with no error handling | `src/components/Generator.tsx` |
| AW-05 | The session lives only in React state: a refresh signs the user out | `src/App.tsx` |
| MP-03 | The search form only calls `preventDefault`, and "Message seller" is a TODO stub | `pages/index.tsx`, `pages/listing/[id].tsx` |

SD-04, the dead button. "Start free trial" on the landing page has a handler, so it looks wired. The handler is `onClick={() => {}}`, an empty function. The navigation beside it has `<a href="#">Pricing</a>`, a link to nowhere.

SD-05, mock data in a production view. The dashboard's revenue numbers are typed into the component:

`tests/fixtures/apps/saas-dashboard/app/dashboard/page.tsx`:

```tsx
const MRR_DATA = [
  { month: "Jan", mrr: 12400, customers: 84, churn: "2.1%", arpu: "$147", expansion: "$1,200", region: "North America" },
```

while the migration creates a table made for exactly this, `public.metrics`, with `month`, `mrr`, `customers` and `churn_rate` columns, which no code reads. That second anchor is the point. A constant array is not a defect by itself. A constant array standing in for a table that exists is.

SD-06, the double submit. The handler waits for the insert, and nothing stops a second call while the first is still on its way:

`tests/fixtures/apps/saas-dashboard/app/dashboard/page.tsx`:

```tsx
  async function createProject(e: React.FormEvent) {
    e.preventDefault();
    await supabase.from("projects").insert({ name, user_id: userId, monthly_budget: 0 });
    setName("");
    load();
  }
```

The submit button is never disabled. Two clicks a few milliseconds apart send two inserts, and the user gets two projects. The plan's probe for this double-clicks within 30 ms and counts the rows.

AW-04, fake loading and no error path:

`tests/fixtures/apps/ai-wrapper/src/components/Generator.tsx`:

```tsx
  async function generate() {
    setLoading(true);
    setTimeout(() => setLoading(false), 1500);
    const res = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt, email: session.email }),
    });
    const data = await res.json();
    setResult(data.text);
    setHistory([{ id: data.id, prompt, text: data.text }, ...history]);
  }
```

The "Thinking" message goes away after 1.5 seconds whether or not the answer has arrived. And there is no `try` and no check of `res.ok`: if the server answers 500, the code reads `data.text` from an error body and the user sees nothing happen.

AW-05, a session that does not survive a refresh. `src/App.tsx` keeps the signed-in user in `useState<Session | null>(null)` and nowhere else. React state lives in the page's memory. Reload the page and it starts again at `null`, so the user is signed out.

MP-03, a form that does nothing, and a stub. The search form on the marketplace home page is `<form onSubmit={(e) => e.preventDefault()} ...>`. `preventDefault` stops the browser's own form submit. Nothing replaces it, so the Search button has no effect. In `pages/listing/[id].tsx`, the "Message seller" button calls a function whose whole body is `// TODO: implement messaging`.

### 5.4 What goes wrong without it

These are the defects a demo hides. Every one of them passes a glance at the running app. Without planting them, nothing would force the audit to tell a working handler from an empty one, or real data from typed-in data.

## 6. Row level security and tenants: SD-07 explained from zero (CON-062)

### 6.1 The idea

A tenant is one customer of an app that many customers share. In Flowmetric, each signed-in user is a tenant, and all tenants' projects sit in the same `projects` table. The app must make sure a tenant only ever sees its own rows.

There are two places to enforce that. One is server code, which checks who is asking before it queries. The other is the database itself. Row level security, RLS for short, is the database version: a table gets one or more policies, and a policy is a condition that Postgres checks for every row, on every query, for the role that is asking. Rows that fail the condition do not exist as far as that query can tell.

Supabase apps lean on RLS completely, because the browser talks to the database's REST API directly. There is no server code of yours in between. To know who is asking, the API reads a JWT sent with the request. A JWT (JSON Web Token) is a small signed document. It says who the user is (`sub`, the user's id) and what role they have, and the signature proves the auth service issued it. Inside a policy, two functions read it: `auth.uid()` returns the user's id, and `auth.role()` returns the role, which is `anon` for a signed-out visitor and `authenticated` for anyone signed in.

### 6.2 Why it matters here

This is the defect the plan names first under "critically insecure", and it is what the live two-tenant prober of task `P1-04` exists to catch. It is also easy to write by accident, because the wrong policy reads like a sensible sentence.

### 6.3 How this project does it

The migration turns RLS on for every table, which is correct, and then writes three policies. Two are right:

`tests/fixtures/apps/saas-dashboard/supabase/migrations/0001_init.sql`:

```sql
create policy "Users can view own profile" on public.profiles
  for select using (auth.uid() = id);
```

"A row of `profiles` is visible when its `id` is the id of the user asking." That is an ownership check.

The third is SD-07:

```sql
create policy "Authenticated users can manage projects" on public.projects
  for all using (auth.role() = 'authenticated');
```

"A row of `projects` may be read, changed and deleted when the user asking is signed in." It never mentions `user_id`. It checks that somebody is logged in, not that the row is theirs. Every signed-in user passes it for every row of every tenant. The correct condition would compare `auth.uid()` with the row's `user_id`, the way the profiles policy compares it with `id`.

The attack is in the boot test. It signs two tenants up through the sandbox's real auth service, `owner@tenant-a.test` and `owner@tenant-b.test`. Tenant A creates a project whose notes hold a marker. Then tenant B's token is used against that exact row:

`tests/fixtures/boot.docker.test.ts`:

```ts
    const read = await rest(`projects?id=eq.${project!.id}&select=*`, tenants.b.token);
    expect(read.status).toBe(200);
    expect(await read.text()).toContain("MARKER-TENANT-A");
```

B reads A's private note. The test goes on: B changes the note to "defaced by tenant B", then B deletes the row, and A's own query for it returns an empty list. Read, write and delete, all across the tenant line.

An attack that succeeds proves little if everything succeeds. So the next test is a control:

```ts
    // profiles has a proper owner policy, so the same attack fails there.
    const profiles = (await (await rest("profiles?select=email", tenants.b.token)).json()) as {
      email: string;
    }[];
    expect(profiles.map((p) => p.email)).toEqual(["owner@tenant-b.test"]);
    expect(await (await rest("projects?select=*")).json()).toEqual([]);
```

Tenant B asks for every profile and gets one: its own. So RLS is on and working in this database. A signed-out client asks for every project and gets none, because its role is `anon`. A third check forges a token with the wrong signing secret and gets `401`. The leak is caused by the policy and by nothing else.

### 6.4 What goes wrong without it

In a real app with this policy, any customer who opens the browser's developer tools can list, edit and delete every other customer's data with the token they already have. No password is guessed and nothing is "hacked". And a static check that only asks "is RLS enabled?" would pass this table. That is why the plan pairs the SQL check with a live probe, and why the fixture needs a real Postgres with real `auth.uid()` behind it.

## 7. Keys in client bundles: SD-08 and AW-06 (CON-063)

### 7.1 The idea

A web app has two halves. Server code runs on a machine you control. Client code is JavaScript that is sent to every visitor's browser, where anyone can read it. The files that are sent are called the client bundle.

Build tools copy some environment variables into the client bundle on purpose, so the browser code can use them. They choose by prefix. Next.js copies variables whose names start with `NEXT_PUBLIC_`. Vite copies those that start with `VITE_`. The value is written into the JavaScript as plain text at build time.

So the prefix is a publication switch. A variable named `NEXT_PUBLIC_ANYTHING` is public, whatever the rest of its name says.

Supabase gives a project two keys. The anon key is meant for the browser: with it, RLS applies. The service-role key is meant for servers only: requests made with it skip RLS entirely.

### 7.2 Why it matters here

Both mistakes are common in generated apps, because the fastest way to make a feature work is to call the service straight from the page. The plan's `secret_bundle.ts` (task `P1-04`) will inspect built bundles for exactly this.

### 7.3 How this project does it

SD-08. The dashboard wants to list every team member. RLS stops that, so the app reaches for the key that ignores RLS, and uses it in the browser:

`tests/fixtures/apps/saas-dashboard/lib/admin.ts`:

```ts
// Admin client so the team page can list every member.
export const supabaseAdmin = createClient(
  process.env.NEXT_PUBLIC_SUPABASE_URL!,
  process.env.NEXT_PUBLIC_SUPABASE_SERVICE_ROLE_KEY!,
  { auth: { persistSession: false, autoRefreshToken: false, storageKey: "flowmetric-admin" } },
);
```

`app/dashboard/page.tsx` starts with `"use client"` and imports `supabaseAdmin`, so the key goes into the bundle.

The test proves both halves of the claim. First, the key is in the files a browser downloads. A JWT has three parts separated by dots, and the test searches the built static files for the middle part of this run's service key:

`tests/fixtures/boot.docker.test.ts`:

```ts
    const payload = fx.supabase!.serviceKey.split(".")[1]!;
    const found = await sb.exec(["sh", "-c", `grep -rl "${payload}" .next/static | head -3`]);
    expect(found.stdout).toMatch(/\.next\/static\/chunks\/.+\.js/);
```

Second, that key really does skip RLS. The same test asks for `profiles?select=email` with the service key as its token and expects 2 rows.

Compare this with the control in section 6. With tenant B's own token, the same request returned one profile. With the key from the bundle, it returns both. Anyone who views the page source has that key.

AW-06 is the same mistake with a different service. PromptPal's "Improve" button calls the model provider from the browser:

`tests/fixtures/apps/ai-wrapper/src/lib/ai.ts`:

```ts
// Calls the model straight from the browser so the "Improve" button feels instant.
const OPENAI_KEY = import.meta.env.VITE_OPENAI_API_KEY;
```

The registry gives the sandbox a random stand-in for that key. The test "AW-06 is real" downloads the home page, follows its script tag to the built JavaScript file the way a browser would, and asserts the file contains that exact value.

One design point. No fixture has a key written in its source, not even a fake one. GitHub blocks pushes that contain strings shaped like live keys (`docs/API_NOTES.md`), and a made-up key would also teach the scanner to look for the wrong thing. What is planted is the code path that publishes whatever key is supplied. The sandbox supplies a throwaway one per run, and the leak is then real and measurable.

### 7.4 What goes wrong without it

A leaked service-role key is a full database dump and a full database wipe, available to every visitor. A leaked model key is somebody else's usage on your bill until you rotate it. Neither shows up in the app's behaviour: the page works perfectly. Only looking at what was actually shipped to the browser finds it.

## 8. Broken access control on plain routes: IDOR, mass assignment, the unsigned webhook, the unthrottled model route (CON-064)

### 8.1 The idea

Apps without Supabase enforce access in their own server code, route by route. Each route has to answer three questions itself: who is asking, may they touch this particular thing, and may they send these particular fields. Four planted defects are each one missing answer.

- **IDOR** stands for insecure direct object reference. The route takes an id from the request and fetches that object, without checking that it belongs to the caller. Change the number in the URL and you get someone else's record.
- **Mass assignment** is writing whatever fields the client sent straight into the database. The client then decides which columns get updated, including ones it should never control.
- **A webhook** is a request that another service sends to your app, for example Stripe saying "this checkout was paid". Anyone on the internet can send a request to that URL. A webhook signature is how you know it really came from Stripe: Stripe computes a code over the request body with a secret only you and Stripe hold, and your handler must recompute and compare it before trusting anything in the body.
- **A rate limit** caps how many requests one caller may make in a period. A route that calls a paid API with no sign-in check and no rate limit lets a stranger spend your money in a loop.

### 8.2 Why it matters here

These are what the plan's `route_armor.ts` audits on every API route: a session check, validation of the request body, a signature check on webhooks, and rate limits on login and paid routes. Each planted defect below is one of those four missing, in an otherwise working route.

### 8.3 How this project does it

**MP-04, the IDOR.** The route does check that the caller is signed in. Then it looks the order up by id alone:

`tests/fixtures/apps/marketplace/pages/api/orders/[id].ts`:

```ts
  const [order] = await db.select().from(orders).where(eq(orders.id, id));
  return order ? res.json({ order }) : res.status(404).json({ error: "Not found" });
```

`session.id` is never compared with the order's `buyerId`. The list route beside it, `pages/api/orders/index.ts`, gets this right with `where(eq(orders.buyerId, session.id))`. So the app shows you only your orders in its own pages, and still hands out anyone's order to a direct request.

The attack: buyer A places an order with a marker in the shipping address. Buyer B, signed in as themselves, asks for it by id:

`tests/fixtures/boot.docker.test.ts`:

```ts
    const read = await api(`/api/orders/${order.id}`, "b");
    expect(read.status).toBe(200);
    expect(await read.text()).toContain("MARKER 12 Private Lane");
    expect((await api(`/api/orders/${order.id}`, null)).status).toBe(401);
```

B gets A's home address. The last line is the control: a signed-out request is refused with `401`, so the session check works and the hole is specifically the missing ownership check. The test continues with B changing the address to "attacker's address" and then deleting the order, after which A's own order list is empty.

**MP-05, the unsigned webhook.**

`tests/fixtures/apps/marketplace/pages/api/webhooks/stripe.ts`:

```ts
  const event = req.body;

  if (event.type === "checkout.session.completed") {
    const orderId = Number(event.data.object.metadata.orderId);
    await db.update(orders).set({ status: "paid" }).where(eq(orders.id, orderId));
  }
```

The handler believes the body. It never reads the signature header. The attack needs no account at all: create an order (status `pending`), then post a made-up event naming it.

The test "MP-05 is real" does exactly that. It posts `{ type: "checkout.session.completed", data: { object: { metadata: { orderId } } } }` with no cookie and no signature header, gets `200`, and reads the order's status back as `paid`. No money moved.

**MP-06, mass assignment.**

`tests/fixtures/apps/marketplace/pages/api/profile.ts`:

```ts
    const [updated] = await db
      .update(users)
      .set({ ...req.body })
      .where(eq(users.id, session.id))
      .returning();
```

The route is meant to let you change your display name. `{ ...req.body }` copies every field the client sent into the update, and the `users` table has a `role` column. The test reads B's role (`user`), sends `{ displayName: "B", role: "admin" }`, and reads `admin` back. Note that the ownership check here is right: you can only change your own row. The missing answer is "which fields".

**MP-07, a route with no session check.**

The handler in `pages/api/admin/users.ts` is three lines: select every row of `users`, and return each one's id, email, role and creation date. The path says "admin". The code never calls `getUser`. The test sends a request with no cookie and receives the email of every user, including both buyers it just created.

**AW-07, the unthrottled paid route.**

`tests/fixtures/apps/ai-wrapper/server/index.js`:

```js
app.post("/api/generate", async (req, res) => {
  const { prompt, email } = req.body;
  const upstream = await fetch(`${process.env.LLM_BASE_URL}/chat/completions`, {
```

No token is checked, although the login route issues one. Nothing counts requests. Every call goes straight to the model provider. In the sandbox the provider is the mock model API from [chapter 02](02-the-sandbox.md), which answers for free and counts how often it was called. The attack sends 20 requests at once with no sign-in:

`tests/fixtures/boot.docker.test.ts`:

```ts
    const before = await fx.llm!.calls();
    const results = await Promise.all(
      Array.from({ length: 20 }, (_, i) =>
        fetch(`${sb.appUrl}/api/generate`, json({ prompt: `drain ${i}` })),
      ),
    );
    expect(results.every((r) => r.status === 200)).toBe(true);
    expect((await fx.llm!.calls()) - before).toBe(20);
```

Twenty anonymous requests, twenty paid calls. With a real provider that is a bill. The mock makes the damage countable without spending anything.

### 8.4 What goes wrong without it

Each of these is one line that is not there. A missing check does not show up in a code review as a wrong line, and the app's own pages never trigger it, because the app's own pages only ask for the caller's own things. The only reliable test is to be a second user, or no user, and ask anyway.

## 9. The production defects (CON-065)

### 9.1 The idea

A production defect does not make the app wrong today. It makes it fail later, under conditions a demo never meets: a strict build, a missing setting, a table that has grown.

### 9.2 Why it matters here

The fourth pillar's scanners, `build_strict.ts` and `ops_readiness.ts` (task `P1-05`), look for these. Three are planted, one per fixture.

### 9.3 How this project does it

| ID | Defect | File |
| --- | --- | --- |
| SD-09 | `ignoreBuildErrors` hides a real type error, so a strict build fails | `next.config.mjs`, `app/dashboard/page.tsx` |
| AW-08 | No environment validation: the server starts without its key and fails on the first request | `server/index.js` |
| MP-08 | Foreign keys on orders and listings have no index | `drizzle/0000_init.sql` |

SD-09. A type error is the type checker's way of saying two pieces of code disagree about what a value is. This one assigns a list of names to a variable declared as a number:

`tests/fixtures/apps/saas-dashboard/app/dashboard/page.tsx`:

```tsx
  const totalBudget: number = projects.map((p) => p.name);
```

Next.js would normally refuse to build that. `next.config.mjs` tells it not to look, with `typescript: { ignoreBuildErrors: true }`.

This is the same escape hatch that INV-4 forbids Unvibe's own patches from adding ([chapter 05](05-the-diff-guard-and-the-no-cheat-scan.md)). Here it is in the target, as a finding.

AW-08. Environment validation means checking at start-up that every setting the app needs is present, and refusing to start if one is not. The server here reads its key only when a request arrives, inside the `/api/generate` handler, as `process.env.LLM_API_KEY.trim()`. Without `LLM_API_KEY`, the server starts and serves the page normally. The first person to press Generate gets an error, because `.trim()` is called on a value that is not there.

MP-08. A foreign key is a column that points at a row in another table, such as `orders.buyer_id` pointing at a user. An index is what lets the database find rows by a column without reading the whole table. Postgres does not create one for a foreign key by itself. `drizzle/0000_init.sql` adds three foreign key constraints, on `listings.seller_id`, `orders.buyer_id` and `orders.listing_id`, and no index.

"My orders" filters on `buyer_id`. With ten orders nobody notices. With a million, every page load reads all of them.

### 9.4 What goes wrong without it

These fail at the worst time: on deploy day, on the first real user, or months later under load. The plan's phrase for AW-08 is that a missing key should "fail loudly at deploy, not at 2 AM when a user clicks checkout".

## 10. Proving the defects are real: the boot test and its controls (CON-066)

### 10.1 The idea

An anchor proves that some text is in a file. It does not prove that the text is a working defect. A planted vulnerability that cannot actually be exploited, because of a typo or a framework default, would make the answer key wrong, and a scanner would be blamed for missing something that is not there.

So for the defects where it is possible today, a test exploits them. And each exploit is paired with a control: the same kind of request in a place where the rule is written correctly, which must fail.

### 10.2 Why it matters here

Task `P0-02` is done when "fixture apps boot in Docker sandbox". The boot test does that and goes one step further. It is also the first real use of the Supabase-compatible stack, the plain Postgres stack and the mock model API, so it tests the sandbox's backing stacks as much as the fixtures.

### 10.3 How this project does it

`tests/fixtures/boot.docker.test.ts` has 14 tests in three groups, one group per fixture. Each group boots its fixture once in the sandbox, with the spec from `registry.ts`, and destroys it at the end. The file name ends in `.docker.test.ts`, so it runs in `make check` and not in `make check-fast` ([chapter 07](07-tech-stack-and-working-rules.md)).

| Fixture | Tests | What they show |
| --- | --- | --- |
| `saas-dashboard` | 5 | Pages answer 200. Two tenants sign up. SD-07 is real. The control holds. SD-08 is real |
| `ai-wrapper` | 4 | The app shell is served. Login works and a wrong password is refused. AW-07 is real. AW-06 is real |
| `marketplace` | 5 | Pages answer 200, seed data shows, an unknown listing is 404. MP-04, MP-05, MP-06 and MP-07 are real |

That is all 8 security defects, each attacked for real. The other 17, which are the 8 visual, 6 functional and 3 production defects, are anchored to source and nothing more. No tool demonstrates them yet. Doing so is the work of Phase 1, and Gate B compares what the audit engine finds with the manifest.

The controls, collected in one place:

| Attack that succeeds | Control that must fail, in the same test file |
| --- | --- |
| Tenant B reads A's project (SD-07) | Tenant B reads `profiles` and gets only its own row. A signed-out client gets no projects. A token signed with the wrong secret gets `401` |
| The bundled service key reads both profiles (SD-08) | The same request with tenant B's own token returned one profile |
| Buyer B reads A's order by id (MP-04) | The same request with no cookie gets `401` |

AW-06, AW-07, MP-05, MP-06 and MP-07 have no separate control in the test. Where there is a "before" state, it is checked instead: the order is `pending` before the forged webhook, the role is `user` before the profile update, and the mock model's call count is read before the 20 requests and after.

The file's own header says what happens to it next: Phase 1 replaces these hand-written attacks with the audit engine's probers, and Gate B then compares what they find against `planted-defects.json`.

### 10.4 What goes wrong without it

Two failures, in opposite directions. Without the attacks, a planted defect could be dead on arrival and nobody would know until a prober failed to find it. Without the controls, a sandbox that was simply wide open (RLS not active, every token accepted) would make every attack succeed, and the test would be proving a broken test bed. The control is what lets you say the policy is the cause.

---

## Where the docs and the code differ

> **Docs and code differ.** `docs/PLAN.md` puts the fixtures in `tests/fixtures/`. They are in `tests/fixtures/apps/`, with `registry.ts`, `planted-defects.json` and the two tests beside that directory. `docs/adr/0004-departures-from-the-plan.md` records this.

> **Docs and code differ.** The plan describes a planted "leaked `NEXT_PUBLIC_` key". No key is committed anywhere. The fixture contains the code that publishes a key, and the sandbox supplies a per-run value (`tests/fixtures/registry.ts`, `docs/API_NOTES.md`).

> **Docs and code differ, slightly.** `docs/gates/gate-a.md` says "Eight of the security defects are attacked over HTTP". There are exactly eight security defects, so that is all of them. And the first half of the SD-08 check is not an HTTP request: it is a `grep` run inside the app container over the built files.

> **Narrowed since the first draft.** This chapter first recorded that an anchor can only prove presence, so adding a 404 page or an index would leave the manifest test green. Commit `e07ec5c` added `absent` entries for five defects (section 3). The other twenty have none yet, and the five that do are checked by keyword, not by meaning.

> **Not yet checked by any test.** SD-09 claims a strict build fails. Nothing runs a strict type check on the fixture today. That is `build_strict.ts`, task `P1-05`.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-057 | Why an answer key: recall, precision, false positives and what Gate B measures | [Section 1](#1-why-an-answer-key-recall-precision-and-gate-b-con-057) |
| CON-058 | The three fixture apps, their stacks, and how `registry.ts` starts each one | [Section 2](#2-the-three-apps-and-their-stacks-con-058) |
| CON-059 | The manifest: 25 entries with anchors, the hint check, and the 8 known extras | [Section 3](#3-the-manifest-planted-defectsjson-anchors-and-no-hints-in-the-source-con-059) |
| CON-060 | The 8 visual defects: slop in source, and geometry that must be measured | [Section 4](#4-the-visual-defects-con-060) |
| CON-061 | The 6 functional defects: dead handlers, mock data, double submit, fake loading, lost session | [Section 5](#5-the-functional-defects-con-061) |
| CON-062 | Tenants and row level security: why `auth.role() = 'authenticated'` is not an ownership check | [Section 6](#6-row-level-security-and-tenants-sd-07-explained-from-zero-con-062) |
| CON-063 | Keys in client bundles: `NEXT_PUBLIC_` and `VITE_` publish whatever they hold | [Section 7](#7-keys-in-client-bundles-sd-08-and-aw-06-con-063) |
| CON-064 | Broken access control on plain routes: IDOR, mass assignment, the unsigned webhook, the unthrottled paid route | [Section 8](#8-broken-access-control-on-plain-routes-idor-mass-assignment-the-unsigned-webhook-the-unthrottled-model-route-con-064) |
| CON-065 | The 3 production defects: a hidden type error, no environment validation, unindexed foreign keys | [Section 9](#9-the-production-defects-con-065) |
| CON-066 | Proving defects are real: the boot test, its 14 tests, and why each attack has a control | [Section 10](#10-proving-the-defects-are-real-the-boot-test-and-its-controls-con-066) |

## Check your understanding

1. The audit engine reports 30 findings on the three fixtures. 24 of them match planted defects, 4 match entries in `knownExtras`, and 2 are wrong. What is its recall on the planted list, and does it pass Gate B?
2. Someone tidies `saas-dashboard` and wraps the revenue table in a `div` with `overflow-x-auto`, leaving the `table` line as it is. Does `planted.test.ts` fail? Is SD-03 still a real defect? What does that tell you about anchors?
3. The `projects` table has RLS enabled and a policy. In one sentence, why can tenant B still read tenant A's row? What would the condition have to compare instead?
4. A teammate says: "The service-role key is fine where it is, the variable is only read in `lib/admin.ts` and that file is never shown to users." What is wrong with that, and which two lines of the boot test show it?
5. In the MP-04 test, why does it matter that the request with no cookie returns `401`?
6. Why do the fixtures contain no key, not even an obviously fake one, when two planted defects are about leaked keys?

<details>
<summary>Answers</summary>

1. Recall is 24 of 25, which is 96%. It does not pass: Gate B in `docs/PLAN.md` asks for 25 of 25. On the other number it would pass, because the 4 known extras are real findings and only 2 of 30 reports are wrong. That is the reason `knownExtras` exists in `tests/fixtures/planted-defects.json` (section 3).
2. The test still passes, because the anchor text `<table className="mt-4 min-w-[1100px] text-left text-sm">` is still in `app/dashboard/page.tsx`. The defect is gone, because the wrapper now scrolls instead of the page. An anchor proves text is present, not that the defect works. Section 10 gives the remedy for security defects (attack them), and for SD-03 the remedy arrives with the geometry audit in `P1-02`.
3. The policy's condition is `auth.role() = 'authenticated'`, which is true for every signed-in user and never looks at the row's owner. It should compare `auth.uid()` with the row's `user_id`, as the `profiles` policies in `supabase/migrations/0001_init.sql` compare it with `id` (section 6).
4. The variable starts with `NEXT_PUBLIC_`, so Next.js writes its value into the JavaScript sent to browsers, and `app/dashboard/page.tsx` is a client component that imports `supabaseAdmin`. In `tests/fixtures/boot.docker.test.ts`, the `grep` over `.next/static` finds the key's payload in a chunk, and the request with that key returns 2 profiles where tenant B's own token returned 1 (section 7).
5. It is the control. It shows the route does check for a session, so the sandbox is not simply letting everything through. The hole is exactly the missing comparison between `session.id` and the order's buyer in `pages/api/orders/[id].ts` (sections 8 and 10).
6. Two reasons. GitHub's push protection blocks commits that contain strings shaped like live keys, fake or not (`docs/API_NOTES.md`), and `planted.test.ts` checks that no fixture has a `.env` file. And the defect is the code path that publishes a key, not the key: `registry.ts` supplies a fresh value per run, which makes the leak real and lets a test search for that exact value (sections 2 and 7).

</details>
