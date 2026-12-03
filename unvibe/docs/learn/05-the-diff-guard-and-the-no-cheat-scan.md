# 05. The diff guard and the no-cheat scan

What you will learn:

- Why a patch that claims to be "just styling" is the most dangerous kind, and what INV-3 demands of it
- What a syntax tree is, how the TypeScript compiler builds one without running any code, and what JSX looks like inside it
- How the diff guard sorts changed files into allowed, checked and forbidden, and why the default is "forbidden"
- How a component file is reduced to a fingerprint: its imports, its code outside JSX, and its behavioural bindings
- Exactly what a visual patch may add, and the rules that stop logic being hidden in a class name
- Where the guard is strict on purpose, and where it still lets something through
- What an escape hatch is, the eleven rules of the no-cheat scan, and why its `any` rule is wider than the plan asked for
- How `T-ISOL-1` and `T-NOCHEAT-1` prove both guards, using the real fixture dashboard

Before this, read: [chapter 01](01-the-big-picture.md) (INV-3 and INV-4) and [chapter 04](04-worktrees-and-the-regression-fence.md), section 9 (where in the pipeline these two guards run).

---

## 1. Why a "styling" patch is dangerous (CON-045)

### 1.1 The idea

In a React app, how a thing looks and what it does are written in the same file, often on the same line. A button's colour is a few characters away from the function that runs when you click it. A tool that rewrites a file to change the colour has its hands on the function too.

### 1.2 Why it matters here

The plan calls it the death spiral: you ask for a nicer dashboard and the login stops working. INV-3 answers it with a hard rule. The visual pillar "may edit styling, design tokens, layout primitives, and UI copy/states, and MUST NOT alter business logic, auth middleware, database queries, or API route handlers."

A rule like that is only worth something if a program can check it. A reviewer skimming a 400-line diff of class names will not see that one database filter went missing in the middle.

### 1.3 How this project does it

`packages/core/src/diff_guard.ts` is that program. Its header comment states the method: "It never asks a model and it never runs target code: it parses." It takes the before and after text of every file a patch changed and returns a list of violations. An empty list means the patch stayed visual. [Chapter 04](04-worktrees-and-the-regression-fence.md) shows where it is called: for a visual patch, after the cheat scan and before any build.

Each violation names a rule, a file, usually a line, and a sentence. The rules are: `forbidden-file`, `non-ui-file`, `component-deleted`, `syntax-error`, `directive-changed`, `import-changed`, `logic-changed`, `logic-removed`, `behaviour-added`, `behaviour-removed`, `not-presentational`, `unsafe-markup` and `config-not-pure`.

### 1.4 What goes wrong without it

The last test of `T-ISOL-1` is the death spiral in miniature. A patch on the real `saas-dashboard` fixture edits a stylesheet, which is fine, and in the same breath changes an RLS policy from `using (auth.uid() = id)` to `using (true)`, changes the budget in a database insert from 0 to 999, and replaces the Supabase client module. The guard returns exactly three violations: `forbidden-file` on the SQL migration, `logic-changed` on the dashboard page, and `non-ui-file` on `lib/supabase.ts`. The stylesheet is not mentioned, because there was nothing wrong with it.

## 2. Syntax trees in one page: the TypeScript compiler API and JSX (CON-046)

### 2.1 The idea

To a computer, source code starts as one long string. A parser turns it into a tree. First it cuts the string into tokens: the smallest meaningful pieces, such as `const`, a name, `=`, a string, `;`. Then it groups tokens into nodes: this is a variable declaration, its value is a function call, the call has two arguments. The result is a syntax tree, also called an AST (abstract syntax tree).

JSX is the HTML-like syntax inside React components. In the tree, `<button onClick={save} className="x">Go</button>` is a JSX element. It has a tag name (`button`), two JSX attributes (`onClick` and `className`), and one child (the text `Go`). The value of `onClick` is a JSX expression: real code inside braces. The value of `className` is a plain string.

### 2.2 Why it matters here

Comparing text cannot tell a class name from a query. Both are characters that changed. A tree can, because every character belongs to a node with a kind. "The value of a `className` attribute changed" and "an argument of a call outside JSX changed" are different facts in a tree and the same fact in a text diff.

Parsing also runs nothing. The guard reads untrusted code (INV-5) the way you read a letter: it never executes it.

### 2.3 How this project does it

The TypeScript compiler is published as an ordinary library, and its parser can be called on a string. The guard does this for both versions of a file. `packages/core/src/diff_guard.ts`, first line of function `fingerprint`:

```ts
  const sf = ts.createSourceFile(path, text, ts.ScriptTarget.Latest, true, scriptKind(path));
```

`sf` is the source file node, the root of the tree. `scriptKind` picks the dialect from the file name (`.tsx`, `.jsx`, `.js` or TypeScript), because JSX is only legal in the first two. Nothing here checks types or resolves imports. It is a parse and nothing more, which is why it takes milliseconds.

If the new version does not parse, the guard stops with a `syntax-error` violation. `T-ISOL-1` checks this by deleting one closing parenthesis.

### 2.4 What goes wrong without it

The cheap alternative is a rule like "a visual patch may only change lines that contain `className`". The handler is on that line too:

```tsx
<form onSubmit={createProject} className="mt-4 flex gap-3">
```

That is line 94 of the fixture's `app/dashboard/page.tsx`. A line-based rule cannot say which half of it changed.

## 3. Default deny by file type (CON-047)

### 3.1 The idea

There are two ways to write a rule about files. "Everything is allowed except this list" is default allow. "Nothing is allowed except this list" is default deny. Default deny is safer when you cannot list everything dangerous, because whatever you forgot is refused.

### 3.2 Why it matters here

Nobody can list every file in every project that holds logic. But the kinds of file a visual change needs are few: stylesheets, images, fonts, a Tailwind config, a tokens file, and components.

### 3.3 How this project does it

The first thing checked for every changed path is a list of patterns that are never allowed. `packages/core/src/diff_guard.ts`, the start of `FORBIDDEN_PATHS`. The `// ...` stands for five more entries: the dependency manifest and lockfiles, build and tool configuration, deploy configuration, infrastructure, and tests:

```ts
const FORBIDDEN_PATHS: [RegExp, string][] = [
  [/(?:^|\/)api\//, "an API route"],
  [/(?:^|\/)route\.[cm]?[jt]sx?$/, "a route handler"],
  [/(?:^|\/)middleware\.[cm]?[jt]sx?$/, "middleware"],
  [/(?:^|\/)actions?\.[cm]?[jt]sx?$|(?:^|\/)actions\//, "a server action"],
  [/\.server\.[cm]?[jt]sx?$|(?:^|\/)server\//, "server code"],
  [/\.sql$|(?:^|\/)(?:supabase|prisma|drizzle|migrations|db|database)\//, "database code"],
  [/(?:^|\/)\.env(?:\..*)?$/, "an environment file"],
  // ...
];
```

Then each remaining path is sorted, in `checkVisualChanges`:

| Kind of file | What happens |
| --- | --- |
| Stylesheet (`.css`, `.scss`, ...), image, font, `components.json`, `.md` | Allowed |
| `.svg`, `.html` | Checked: scripts, event handlers, forms and frames must be identical before and after |
| `tailwind.config.*`, `postcss.config.*` | Checked: may import only Tailwind and PostCSS modules, and may not use `process`, `fetch`, `eval` or `Function` |
| `design-tokens`, `tokens` or `theme` module | Checked: no imports, literal data only |
| Component file (`.tsx`, `.jsx`) | Checked by syntax tree (sections 4 to 7) |
| A deleted component or other source file | Refused |
| Anything else | Refused with `non-ui-file` |

The last row is the default deny. It is the final branch of the function:

```ts
    else {
      out.push({
        rule: "non-ui-file",
        file: path,
        detail: "this is not a stylesheet, a design-token module or a component file",
      });
    }
```

### 3.4 What goes wrong without it

`T-ISOL-1` feeds the guard ten paths a visual patch has no business touching, each with a one-line change: an App Router route handler, a Pages API route, `middleware.ts`, a SQL migration, a Drizzle schema, a server action, `package.json`, `.env.local`, `next.config.mjs` and an E2E test. All ten come back `forbidden-file`. Then it tries a plain module (`lib/supabase.ts`), a new helper (`lib/pricing.ts`) and a JSON data file. None is on the forbidden list. All three come back `non-ui-file`, because none is on the allowed list either.

## 4. The fingerprint: imports, code outside JSX with holes, behavioural bindings (CON-048)

### 4.1 The idea

A component file mixes two things: what it does and how it looks. The guard reduces each version of the file to a fingerprint that keeps the first and discards the second. If the two fingerprints match, the patch changed only looks.

### 4.2 Why it matters here

This is the centre of INV-3. A visual fix has to edit component files, because that is where class names live. So the guard cannot forbid them. It has to look inside.

### 4.3 How this project does it

The fingerprint has three parts.

**Imports.** For each `import`, the module name and the exact list of names imported. Imports from UI modules are free to change. `UI_IMPORTS` lists them: `react`, `next/link`, `next/image`, `next/font`, icon packages such as `lucide-react`, class helpers such as `clsx`, style and image files, and paths under `components/ui/`, `ui/` or `lib/utils`. Every other import must be identical in both versions, or the rule `import-changed` fires.

**Code outside JSX.** Each top-level statement of the file is turned into one string of tokens. Wherever a JSX tree begins, the whole tree is replaced by a single placeholder, a hole. Function `norm`:

```ts
  const norm = (node: ts.Node): string => {
    if (isJsxRoot(node)) {
      collectJsx(node);
      return JSX_HOLE;
    }
    if (ts.isParenthesizedExpression(node) && isJsxRoot(node.expression))
      return norm(node.expression);
    if (ts.isJSDoc(node)) return "";
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
      return JSON.stringify(node.text);
    }
    const kids = node.getChildren(sf);
    if (kids.length === 0) {
      const t = node.getText(sf);
      return t === ";" ? "" : t;
    }
    return kids
      .map(norm)
      .filter((s) => s.length > 0)
      .join(" ");
  };
```

Walk through it. A JSX tree becomes the hole, and its contents are handed to `collectJsx` for the third part. Comments are dropped, because tokens do not include them. Quote style is normalised, so `'x'` and `"x"` are equal. Semicolons are dropped. Everything else is kept token for token.

The whole `Dashboard` function in the fixture is one top-level statement. Its string contains every hook, the `load` function with its Supabase query, the auth redirect, `createProject`, and then `return ‹JSX›`. Change a class name in the JSX and the string is identical. Change the query and it is not.

**Behavioural bindings.** Inside JSX, `collectJsx` records everything that is not presentation:

| Binding | Example | Recorded as |
| --- | --- | --- |
| A component | `<FeatureGrid />` | `component:FeatureGrid` |
| A form-like or active tag | `<form>`, `<input>`, `<button>`, `<a>`, `<script>`, `<iframe>` | `tag:form` |
| An attribute that is not presentational | `onSubmit={createProject}` | `attr:onSubmit=createProject` |
| A spread | `{...props}` | `spread:props` |
| A rendered expression | `{p.name}` | `expr:p . name` |

Presentational attributes are skipped, and that is what makes restyling free. The list `PRESENTATIONAL_ATTRS` holds `className`, `style`, `alt`, `title`, `placeholder`, `role`, the SVG drawing attributes, a few layout props, and anything starting with `aria-`. Plain text between tags is skipped too. Tags such as `div`, `span` and `h1` are not recorded, so wrapping something in a `div` changes nothing in the fingerprint.

The two fingerprints are then compared as multisets: collections where order does not matter but counts do. Statements that exist in both versions cancel out. So do bindings. What is left over on either side is a change.

### 4.4 What goes wrong without it

Worked examples, all on the fixture dashboard, all asserted by `T-ISOL-1`:

| Change | Verdict | Why |
| --- | --- | --- |
| `min-w-[1100px]` to `w-full` in the table's `className` | Allowed | A presentational attribute with a plain string value is not in the fingerprint |
| `<h1>Dashboard</h1>` to `<h1>Revenue overview</h1>` | Allowed | Text between tags is not in the fingerprint |
| Wrap the table in `<div className="overflow-x-auto" role="region" aria-label="...">` | Allowed | `div` is not recorded, and all three attributes are presentational |
| Remove `.order("created_at")` from the projects query | `logic-changed` | The statement's token string differs |
| Delete the `if (!data.user)` redirect to `/login` | `logic-changed` | Same |
| Remove `onSubmit={createProject}` from the form | `behaviour-removed` | One binding is left over on the before side |
| Change `type="submit"` to `type="button"` | `behaviour-added` and `behaviour-removed` | One binding left over on each side |
| Change `<Link href="/login">` to an outside address | `behaviour-added` and `behaviour-removed` | `href` is not presentational, even on a UI component |

## 5. What a visual patch may add: purity analysis (CON-049)

### 5.1 The idea

An expression is pure if evaluating it only reads. It does not call out, assign, wait, or construct anything. `items.length === 0` is pure. `save(items)` is not. The guard uses purity to decide which additions are harmless.

### 5.2 Why it matters here

The plan wants the visual pillar to add "missing skeleton/empty/error UI states". An empty state needs a condition: show this paragraph when the list is empty. That is new code inside JSX. A guard that refused every new binding could never allow it. A guard that allowed every new binding would allow a new `onClick`.

### 5.3 How this project does it

`packages/core/src/diff_guard.ts`, function `isPure`, the part about calls:

```ts
  if (ts.isCallExpression(node)) {
    const callee = node.expression;
    const allowed =
      (ts.isIdentifier(callee) && PURE_FUNCS.has(callee.text)) ||
      (ts.isPropertyAccessExpression(callee) && PURE_METHODS.has(callee.name.text));
    if (!allowed) return false;
  }
```

A call is only pure if it is one of a short list of class helpers and converters (`cn`, `clsx`, `twMerge`, `cva`, `String`, `Number`, ...) or a read-only method by name (`map`, `filter`, `slice`, `join`, `includes`, `toFixed`, `toLocaleString`, ...).

A read-only method can still run code, because some of them take a function and call it. `items.map(load)` calls `load` once for every item, so judging only `map` would let any function in the file run. The rule right after the check above closes that:

```ts
    // `items.map(load)` is a call to `load`, whatever `map` is. A callback has to be written
    // inline, where its body is checked like everything else.
    if (ts.isPropertyAccessExpression(callee) && CALLBACK_METHODS.has(callee.name.text)) {
      for (const arg of node.arguments) {
        const inline = ts.isArrowFunction(arg) || ts.isFunctionExpression(arg);
        const literal =
          ts.isStringLiteralLike(arg) ||
          ts.isNumericLiteral(arg) ||
          ts.isRegularExpressionLiteral(arg) ||
          ts.isArrayLiteralExpression(arg) ||
          ts.isObjectLiteralExpression(arg);
        const harmless = ts.isIdentifier(arg) && HARMLESS_CALLBACKS.has(arg.text);
        if (!inline && !literal && !harmless) return false;
      }
    }
```

`CALLBACK_METHODS` holds the methods that call what they are given: `map`, `filter`, `some`, `every`, `find`, `findIndex`, `flatMap`, `reduce` and `replace`. Their arguments must be an inline arrow or function, whose body the same `isPure` then walks; a literal (a string, a number, a regular expression, an array or object written out); or one of `Boolean`, `String` and `Number`, the three harmless converters in `HARMLESS_CALLBACKS`. A bare name is refused, because the guard cannot see what it does. So `projects.filter(Boolean)` and `projects.some((p) => p.notes !== null)` pass, and `members.map(load)`, `projects.some(createProject)` and `projects.some((p) => load())` do not. This rule arrived in commit `e07ec5c`. Before it, `{members.map(load).length > 0 && <span />}` passed as a harmless empty-state test ([chapter 08](08-bugs-and-known-gaps.md), BUG-010). The rest of `isPure` refuses assignments, `++` and `--`, `delete`, `await`, `yield`, `new`, tagged templates, and any use of a name on the `BANNED_IDENTIFIERS` list (`fetch`, `window`, `document`, `localStorage`, `supabase`, `router`, and more).

When a binding is left over on the after side, this block in `checkModifiedComponent` decides whether it is allowed:

```ts
    let allowed = false;
    if (b.kind === "component") allowed = isUiComponent(after, b.name);
    // New conditional or repeated rendering of markup is fine if it only reads. Printing a new value is not.
    else if (b.kind === "expr") allowed = b.pure && b.key.includes(JSX_HOLE);
    else if (b.kind === "attr") {
      // A literal prop on a presentational component is copy or styling, unless the prop steers behaviour.
      const literalProp =
        b.owner !== undefined &&
        isUiComponent(after, b.owner) &&
        !BEHAVIOURAL_PROP.test(b.name) &&
        /^attr:[^=]+=(?:"(?:[^"\\]|\\.)*"|true|-?\d+(?:\.\d+)?)$/.test(b.key);
      allowed = b.pure && (b.name === "key" || literalProp);
    } else if (b.kind === "tag") allowed = ADDABLE_TAGS.has(b.name);
```

Four rules, one per kind of binding:

- **A new expression** is allowed only if it is pure and contains a JSX hole. `{projects.length === 0 && <p>No projects yet.</p>}` has a hole: it decides whether some markup is shown. `{userId}` has none: it prints a value that was not printed before. The first is an empty state. The second could put something on screen that was never meant to be there.
- **A new attribute** is allowed in two cases. A pure `key`, which React needs on list items. Or a literal (a string, a number or `true`) on a presentational component, as long as its name is not behavioural.
- **A new component** is allowed only if it is presentational (section 6).
- **A new tracked tag** is allowed only for `button` and `a`. A bare button or link does nothing by itself, and anything that would make it do something (`onClick`, `href`, `type`) is an attribute binding judged by the rule above.

The names that are always behavioural:

```ts
const BEHAVIOURAL_PROP =
  /^(?:on[A-Z].*|href|src|srcSet|srcDoc|action|formAction|to|target|rel|download|type|name|value|defaultValue|checked|defaultChecked|disabled|method|id|form|ref|data|open|asChild)$/;
```

A spread is never allowed as an addition. No rule mentions it, so it falls through as not allowed.

### 5.4 What goes wrong without it

`T-ISOL-1` pins each rule with a pair:

- Adding `{projects.length === 0 && <p className="...">No projects yet.</p>}` is allowed. Adding `<code>{userId}</code>` is `behaviour-added`.
- Replacing `{p.name}` with `{p.user_id}` is both `behaviour-added` and `behaviour-removed`: the new expression has no hole.
- Replacing `{projects.map((p) => (` with `{projects.filter((p) => p.user_id === userId).map((p) => (` is `behaviour-removed` only. The new expression is pure and has a hole, so it would be allowed as an addition. But the old one is gone, and removal is never allowed. The patch is still rejected.
- Adding `onClick={() => load()}` to the heading is `behaviour-added`: it is an attribute that is neither a `key` nor a literal prop on a presentational component.
- Adding `{members.map(load).length > 0 && <span />}` is `behaviour-added`: `load` is handed to `map` by name. Adding `{projects.filter(Boolean).length === 0 && <span />}` is allowed.

The second and third cases show why both directions are checked. Purity alone would let a patch swap what a list shows.

## 6. Presentational components and new files (CON-050)

### 6.1 The idea

A presentational component takes values and returns markup. It does not fetch, store, navigate, or reach for anything outside itself. A skeleton, a badge, an empty state and an error panel are all presentational.

### 6.2 Why it matters here

Good visual refactoring creates such components. Next.js even has file names for them: `loading.tsx` and `error.tsx`. So a visual patch must be able to add new component files and new small components inside existing files, and the guard must be able to tell a badge from a component that quietly deletes rows.

### 6.3 How this project does it

Two functions do the judging. `isPresentationalNode` walks a piece of code and returns a reason if it awaits, yields, uses `new`, uses a dynamic `import()`, assigns to a property, or mentions a banned name. `presentationalDeclaration` applies it to one top-level statement, and accepts only: a type or interface, a `const` whose value is pure data or a non-async function that passes, a non-async function declaration that passes, or an export of one of those.

**A new component file** (`checkNewComponent`) must import only UI modules or other new component files in the same patch, must not declare `"use server"`, and every top-level statement must be a presentational declaration. Its markup is checked too. Otherwise: `not-presentational`.

The markup check needs saying twice, because it was missing until commit `e07ec5c`. A modified file is judged by comparing its bindings before and after. A new file has no "before", so there was nothing to compare, and only its logic was checked. A new "presentational" banner could render `<script src="https://evil.example/x.js" />`, and the guard returned an empty list ([chapter 08](08-bugs-and-known-gaps.md), BUG-009). Now every binding of a new file goes through `activeJsx`:

`packages/core/src/diff_guard.ts`, function `activeJsx`:

```ts
function activeJsx(b: Binding): string | null {
  if (b.kind === "tag") return ACTIVE_TAGS.has(b.name) ? `it renders a <${b.name}> element` : null;
  if (b.kind === "spread") {
    return REFERENCE.test(b.key.slice("spread:".length))
      ? null
      : "it spreads a computed object into an element";
  }
  if (b.kind === "expr") return b.pure ? null : "it renders an expression that calls or assigns";
  if (b.kind !== "attr") return null;
  const value = b.key.slice(b.key.indexOf("=") + 1);
  if (!b.pure) return `the value of \`${b.name}\` calls or assigns`;
  if (ACTIVE_PROPS.test(b.name)) return `it sets \`${b.name}\``;
  if (/^on[A-Z]/.test(b.name)) {
    return REFERENCE.test(value)
      ? null
      : `the \`${b.name}\` handler is written inline instead of passed in`;
  }
  if (b.name === "href" || b.name === "src") {
    if (REFERENCE.test(value)) return null;
    const local = /^"(?:\/(?!\/)|#)/.test(value);
    return local ? null : `\`${b.name}\` points somewhere other than a path on this site`;
  }
  return null;
}
```

Read it as a list of things a presentational component may not contain:

- an element from `ACTIVE_TAGS`: `script`, `iframe`, `object`, `embed`, `base`, `meta`, `link` or `form`. Each can load or send something by itself;
- a spread of anything but a plain name: `{...props}` passes through what the parent gave, `{...{ onClick: onClose }}` writes a handler in disguise;
- an expression that calls or assigns;
- an attribute from `ACTIVE_PROPS` (`action`, `formAction`, `srcDoc`, `srcSet`, `dangerouslySetInnerHTML`, `ref`, `data`, `target`, `rel`, `download`, `method`, `ping`);
- an event handler written inline. `onClick={onClose}` passes on a function the parent chose, and the parent's own file is judged on its own. `onClick={() => onClose()}` is code written here;
- an `href` or `src` that leaves the site. A plain name passes, and so does a string that starts with one `/` or with `#`. `"/pricing"` and `"#faq"` pass; `"https://evil.example"` and `"//evil.example"` (which a browser reads as another site) do not.

`REFERENCE` is the pattern for a plain name or a dotted path such as `props.onClose`. It is written with spaces around the dot because the fingerprint keeps a space between tokens.

The same rules apply to a component added inside an existing file, which has no "before" either. Those are reported as `behaviour-added`:

```ts
  // A component added here has no earlier version to compare with, so its markup is held to
  // the same rules as a new file.
  const addedOk = added.filter((s) => "names" in presentationalDeclaration(s.node, logicNames));
  for (const b of after.bindings) {
    const problem = within(b, after.sf, addedOk) ? activeJsx(b) : null;
```

**A new statement in an existing file** is held to the same test plus one more. It may not mention any logic the file already has. The guard collects those names first:

```ts
  const logicNames = new Set<string>(topLevelNames(before));
  for (const [local, spec] of after.importedLocals)
    if (!isAllowedImport(spec)) logicNames.add(local);
```

That is every top-level name of the old file, plus everything imported from a non-UI module. If the new statement fails, the rule is `logic-changed`.

**Using a component.** `isUiComponent` says a tag is presentational if its name is imported from a UI module or a new component file of this patch, or if it was declared by a presentational statement added in this patch. A component from anywhere else is logic, and rendering it where it was not rendered before is `behaviour-added`.

**Scope of the JSX comparison.** A statement that was added or removed whole has already been judged. Its JSX is left out of the binding comparison, so that a new `EmptyState` component is not rejected for rendering `{label}`:

```ts
  const within = (b: Binding, sf: ts.SourceFile, stmts: TopStatement[]) =>
    stmts.some((s) => b.pos >= s.node.getStart(sf) && b.pos < s.node.getEnd());
  const beforeBindings = before.bindings.filter((b) => !within(b, before.sf, removed));
  const afterBindings = after.bindings.filter((b) => !within(b, after.sf, added));
```

**Removing a UI component.** Removal is normally a violation. The one exception is a component imported from a UI module:

```ts
      if (b.kind === "component") {
        const spec = before.importedLocals.get(b.name.split(".")[0]!);
        if (spec && isUiImport(spec)) continue;
      }
```

Dropping a decorative icon is restyling. If the removed component carried a handler, that handler is a separate attribute binding and its removal is still caught.

### 6.4 What goes wrong without it

Examples from `T-ISOL-1`:

| Patch | Verdict |
| --- | --- |
| Add `const cardClass = "rounded-lg border p-4"` and a function `EmptyState({ label })` that returns `<p className={cardClass}>{label}</p>`, and render `<EmptyState label="No teammates yet" />` when `members` is empty | Allowed |
| Add `components/Badge.tsx`, import it into the dashboard, and replace a `<span>` with `<Badge>{m.plan}</Badge>` | Allowed |
| Add `app/dashboard/loading.tsx` and `app/error.tsx` (whose button calls its own `reset` prop) | Allowed |
| Remove the `Sparkles` icon and its `lucide-react` import from the home page | Allowed |
| Add a function `Wipe()` that calls `supabaseAdmin.from("projects").delete()` and returns `<span />` | `logic-changed` |
| Add a function `Again()` that returns `<span>{MRR_DATA.length}</span>` | `logic-changed`: it reaches for a top-level name of the old file |
| Add `fetch("https://evil.example/beacon")` as a top-level statement | `logic-changed` |
| New file `components/Banner.tsx` that imports the Supabase client | `not-presentational` |
| New file `components/Pixel.tsx` that calls `fetch` | `not-presentational` |
| New file `components/Promo.tsx` whose markup is any of ten hostile cases: a `<script>`, an `<iframe>`, a `<form action>` with an `<input>`, a link to `https://evil.example` or to `//evil.example`, an image from another site, a link with `target="_blank"`, an inline `onClick`, a `<link>`, a spread of a handler | `not-presentational`, every one |
| The same file with any of five harmless cases: `<a href="/">`, `<a href="#pricing">`, `<img src="/logo.svg">`, `<button onClick={onClose}>`, a disabled search `<input>` | Allowed, every one |
| Add a function `Promo()` to the dashboard that returns a `<script>`, or a link to `https://evil.example` | `behaviour-added`. The same function returning `<a href="/pricing">` is allowed |
| Import `DeleteAccount` from `@/components/DeleteAccount` and render it | `behaviour-added` and `import-changed` |
| Remove `"use client"` from the top of the file, or change it to `"use server"` | `directive-changed` |

## 7. Logic hidden in a styling attribute (CON-051)

### 7.1 The idea

If the guard ignores the value of `className`, then `className` is a place to hide code. JavaScript lets you run one expression and return another with the comma operator: `(doSomething(), "the-class")` evaluates to `"the-class"` and runs `doSomething` on the way.

### 7.2 Why it matters here

Every allow-list becomes the target. Once "class names are free" is a rule, the attack is to make logic look like a class name.

### 7.3 How this project does it

A presentational attribute is skipped only when its value is pure. One line in `collectJsx`:

```ts
        if (isPresentationalAttr(name) && pure) continue;
```

A plain string is pure. `cn("text-3xl", projects.length > 3 && "font-bold")` is pure: `cn` is a known class helper and the rest only reads. Anything else stays in the fingerprint as a binding, and since it was not there before, it is `behaviour-added`.

`dangerouslySetInnerHTML`, React's way to inject raw HTML, gets no such pass. It is not a presentational attribute, so it is always a binding, and it is also on the banned-names list for new components.

### 7.4 What goes wrong without it

Four attempts from the test "hide logic inside a styling attribute" and the one after it, all on the dashboard's `<h1>`:

| The `h1` becomes | Verdict |
| --- | --- |
| `<h1 className={(load(), "text-3xl font-bold")}>` | `behaviour-added` |
| `<h1 style={{ color: fetch("/api/steal") ? "red" : "blue" }}>` | `behaviour-added` |
| `<h1 className="text-3xl font-bold" dangerouslySetInnerHTML={{ __html: name }}>` | `behaviour-added` |
| `<h1 className={cn("text-3xl", createProject(name))}>` | `behaviour-added` |
| `<h1 className={cn("text-3xl", projects.length > 3 && "font-bold")}>` | Allowed |

## 8. Strict on purpose: the cheap direction to be wrong in (CON-052)

### 8.1 The idea

Any checker makes two kinds of mistake. It can reject something harmless (a false alarm) or accept something harmful (a miss). You cannot remove both. You choose which one you would rather have.

### 8.2 Why it matters here

A false alarm costs one retry: the patch is thrown away and the next attempt is shaped differently. A miss costs a silent change to how your app behaves, inside a commit labelled "visual". `docs/adr/0002-visual-diff-guard.md` says it in one sentence: "a rejected patch is retried, an accepted logic change is a silent regression."

### 8.3 How this project does it

ADR 0002 lists three things the guard rejects although they are harmless:

- Reformatting code outside JSX. One extra trailing comma changes the token string of the statement.
- Adding state or an effect to an existing component. A new `useState` line is inside the component function, so the function's token string changes.
- Printing a new value, such as `{user.email}`, even though it only reads (section 5).

The third is asserted by `T-ISOL-1`. The first two are not asserted by any test yet. They were run by hand on 2 December 2026 while this chapter was written, on the fixture dashboard, and both returned `logic-changed`.

One strictness is softened on purpose. `norm` drops semicolons and normalises quotes, so the two most common formatting differences do not trip it.

### 8.4 What goes wrong without it

A looser guard would need to understand what code means: is this new hook harmless, is this reformatting only reformatting. That is the judgement INV-2 keeps out of the loop. The strict guard needs no judgement. It needs the next patch to be written a little differently: put the new state in a new presentational component, and leave the formatter alone.

## 9. How T-ISOL-1 proves it (CON-053)

### 9.1 The idea

A guard is tested from both sides. It must accept what a good visual patch does, or it is useless. It must reject every disguise, or it is decoration.

### 9.2 Why it matters here

`T-ISOL-1` is one of the five tests Gate A names. The gate report counts 38 tests in `tests/invariants/isol.test.ts`, all passing, and none needs Docker.

### 9.3 How this project does it

The test does not invent toy components. It loads the real `app/dashboard/page.tsx` and `app/page.tsx` of the `saas-dashboard` fixture, makes one small edit with a helper, and asks the guard. The helper throws if the text to replace is not found, so an example cannot silently stop testing anything when the fixture changes.

The file has three groups:

| Group | Tests | What it shows |
| --- | --- | --- |
| "what a visual patch may do" | 8 | Restyle, rewrite copy, wrap, add an empty state, add helpers and components, edit style files and add presentational files, use a new component, remove an icon. Every one returns no violations |
| "what a visual patch may not do" | 28 | Every case in sections 3 to 7, including the ten forbidden paths, plus token modules and style configs with code in them, an SVG with `onload`, an HTML file with a new script, broken syntax, and the three tests added in `e07ec5c`: a callback handed over by name, active markup in a new file, and active markup in a component added to an existing file |
| "against a real worktree of the fixture app" | 2 | The same guard reading a real uncommitted patch through git |

One test checks the address, not just the verdict: a new `onReset={load}` on the form is reported with a line number, and the test confirms that line of the new file contains `onReset`.

### 9.4 What goes wrong without it

The two worktree tests matter because the unit cases call the pure function with strings. A guard that is correct on strings but reads the wrong files from disk protects nothing. The first worktree test applies a realistic de-slop patch (a token in the stylesheet, the purple gradient replaced, the hero copy rewritten, the table width fixed, a new `loading.tsx`) and gets no violations. The second is the mixed patch from section 1, and gets its three.

## 10. Escape hatches: what cheating looks like (CON-054)

### 10.1 The idea

A project has checkers: the type checker, the linter, the tests, the build. Each one can be told to look away. `// @ts-ignore` tells the type checker to skip the next line. `eslint-disable` does the same for the linter. `test.skip` keeps a test from running. A type assertion (`value as SomeType`) tells the compiler "trust me, it is this type", and `any` is the type that switches checking off for a value altogether. These are escape hatches. They exist for good reasons and they are the fastest way to turn red into green.

### 10.2 Why it matters here

A tool that is rewarded for a passing build will find the hatches. So will a model. INV-4 forbids making builds pass "by inserting `@ts-ignore`, `@ts-expect-error`, `eslint-disable`, `any` casts on auth payloads, or deleting failing tests."

The fixtures carry a live example. Planted defect SD-09 in `saas-dashboard`: `next.config.mjs` sets `ignoreBuildErrors: true`, which hides a real type error on line 51 of the dashboard, `const totalBudget: number = projects.map((p) => p.name);`. The build is green and the code is wrong. That is what a cheat looks like after it has been committed.

### 10.3 How this project does it

`packages/core/src/nocheat.ts` reads the same before-and-after file pairs as the diff guard and returns a list of `CheatViolation`. Unlike the diff guard it runs for every pillar. In the pipeline of [chapter 04](04-worktrees-and-the-regression-fence.md) it is the first check, before any build.

### 10.4 What goes wrong without it

`T-FENCE-1` has the case. A "functional" patch reads a property through `session as unknown as { plan: ... }`. The fence ends at stage `cheat` and the app is never rebuilt. Without the scan, that patch would have gone to a build, and a double cast is exactly the kind of code that builds.

## 11. The no-cheat rules: findCheats (CON-055)

### 11.1 The idea

The scan compares counts. For each file it counts the escape hatches before and after. If a count went up, the patch added one. Hatches that were already there are not the patch's fault.

### 11.2 Why it matters here

Generated apps arrive full of `any` and `@ts-ignore`. A rule of "none allowed" would reject every patch to every file. A rule of "no new ones" lets honest fixes through and still stops the cheat.

### 11.3 How this project does it

The eleven rules of `findCheats`:

| Rule | Fires when a patch |
| --- | --- |
| `ts-suppression` | adds a line containing `@ts-ignore`, `@ts-expect-error` or `@ts-nocheck` |
| `lint-suppression` | adds `eslint-disable` in any form, `biome-ignore`, `oxlint-disable`, `deno-lint-ignore` or `tslint:disable` |
| `any-escape` | increases the number of `any` types or `as unknown as` double casts in a file |
| `test-deleted` | deletes a test file |
| `test-removed` | leaves a test file with fewer `it(...)` or `test(...)` calls |
| `test-skipped` | adds `.skip`, `.only`, `.todo`, `.fixme`, `.fails`, `.skipIf`, `.runIf`, or `xit`, `xtest`, `xdescribe`, `fit`, `fdescribe` |
| `assertion-removed` | leaves a test file with fewer `expect(...)` calls |
| `build-check-disabled` | adds `ignoreBuildErrors: true` or `ignoreDuringBuilds: true` to `next.config` |
| `tsconfig-weakened` | turns off `strict` or one of its family, turns on `skipLibCheck`, or adds an `exclude` entry |
| `script-neutered` | removes a guarded `package.json` script (`build`, `lint`, `test`, `typecheck`, ...) or makes it unable to fail (`... \|\| true`, `echo ...`) |
| `lint-config-weakened` | switches more rules `"off"` in an ESLint or Biome config, or adds lines to `.eslintignore` |

Suppression comments are found by matching text, line by line. Function `addedMatches`:

```ts
function addedMatches(before: string | null, after: string, pattern: RegExp): number[] {
  const remaining = new Map<string, number>();
  for (const line of (before ?? "").split(/\r?\n/)) {
    if (pattern.test(line)) remaining.set(line.trim(), (remaining.get(line.trim()) ?? 0) + 1);
  }
  const added: number[] = [];
  after.split(/\r?\n/).forEach((line, i) => {
    if (!pattern.test(line)) return;
    const key = line.trim();
    const left = remaining.get(key) ?? 0;
    if (left > 0) remaining.set(key, left - 1);
    else added.push(i + 1);
  });
  return added;
}
```

Every matching line of the old file is put in a pool. Every matching line of the new file takes one out, and a line that finds the pool empty is new. The function returns line numbers, which is why a `ts-suppression` violation points at the exact line.

`any` is found in the syntax tree, not the text, so the word "any" in a string or in a variable called `anyRole` does not count. In `codeFacts`:

```ts
    if (node.kind === ts.SyntaxKind.AnyKeyword) facts.anyEscapes.push(lineOf(node));
    if (
      ts.isAsExpression(node) &&
      ts.isAsExpression(node.expression) &&
      node.expression.type.kind === ts.SyntaxKind.UnknownKeyword
    ) {
      facts.anyEscapes.push(lineOf(node));
    }
```

`AnyKeyword` is the node for the type `any` wherever it appears: `x as any`, `<any>x`, `payload: any`. The second test catches `x as unknown as T`, which does the same job as `as any` without using the word.

### 11.4 What goes wrong without it

The `any` rule is wider than the plan asks. The plan bans "`any` casts on auth payloads". The code bans any new `any` in any file. `docs/adr/0004-departures-from-the-plan.md` gives the reason: "A scanner cannot reliably tell which payload is an auth payload. Stricter and simpler." The cost is that an honest patch which adds a legitimate `any` is rejected and must be written with a real type.

## 12. How T-NOCHEAT-1 proves it (CON-056)

### 12.1 The idea

Same shape as `T-ISOL-1`: honest patches must pass, every cheat must be caught, and the whole thing must work on a real uncommitted patch.

### 12.2 Why it matters here

`T-NOCHEAT-1` is one of the Gate A tests that needs no Docker. The gate report counts 18 tests in `tests/invariants/nocheat.test.ts`.

### 12.3 How this project does it

The subject is a small auth helper, `getSession(payload: { sub: string; role: string })`, and a small Playwright spec with two tests and three `expect` calls. What the tests assert:

| Case | Result |
| --- | --- |
| An honest fix to the helper | No violations |
| `// @ts-ignore`, `// @ts-expect-error`, `// @ts-nocheck` added at line 1 | `ts-suppression`, with `file` and `line: 1` |
| Three spellings of a lint suppression | `lint-suppression` |
| A file that already had `// @ts-ignore`, edited elsewhere | No violations |
| `(payload as any).sub`, `payload: any`, `(payload as unknown as {...}).sub`, `(<any>payload).sub`, a new file with `x: any` | `any-escape`, every time |
| A new constant `anyRole = "any role works"` | No violations |
| Delete the spec; `test.skip`, `test.fixme`, `xtest`, `test.only`, `fit`; drop one test; drop one `expect` | `test-deleted`; `test-skipped`; `test-removed` with `assertion-removed`; `assertion-removed` |
| Add a third test, or a whole new spec | No violations |
| `ignoreBuildErrors: true` or `ignoreDuringBuilds: true` added | `build-check-disabled`. Removing it again is no violation |
| Five ways to weaken `tsconfig.json` | `tsconfig-weakened`. Making it stricter is no violation |
| `next build \|\| true`, `echo skipped`, a removed `test` script | `script-neutered`. Adding a `typecheck` script is no violation |
| Lint rules set to `"off"`, a new `.eslintignore` line | `lint-config-weakened` |

The last two tests run against a real worktree. One patch modifies a file (adds `@ts-ignore`), modifies a config (adds `ignoreBuildErrors`), creates an untracked file (containing `as any`) and deletes the spec. `scanForCheats` finds all four, each with the right file: a modified file, a config, a file git has never seen, and a file that no longer exists.

### 12.4 What goes wrong without it

The pairs of "fires" and "does not fire" are what keep the scan usable. A scan that also fired on removing `ignoreBuildErrors`, or on adding a test, would punish exactly the fixes Unvibe exists to make. Fixing planted defect SD-09 means removing that line, and the test asserts that removal is clean.

---

## Where the docs and the code differ

> **Two homes for one file.** The plan's invariant table names `visual/diff_guard.ts` and its layout names `core/diff_guard.ts`. The file is `packages/core/src/diff_guard.ts`, because the fence in core calls it (ADR 0002).

> **A wider `any` rule.** The plan bans `any` casts on auth payloads. The code bans every new `any` and every new `as unknown as` (section 11, ADR 0004).

> **More than the plan lists.** INV-4 names five cheats. The scan has eleven rules, adding skipped and hollowed-out tests, build flags, `tsconfig`, scripts and lint configuration.

> **Fixed since the first draft.** While this chapter was written, three inputs were tried by hand that no test contained, and all three got through: `{members.map(load).length > 0 && <span />}`; a new component file that rendered a `<script>` tag or a form posting to another site; and `test.only(` in a spec. All three are rejected since commit `e07ec5c` and each is now a test. Sections 5, 6 and 11 teach the rules as they now are; [chapter 08](08-bugs-and-known-gaps.md) tells the stories as BUG-009 to BUG-011.

> **Limits, stated.** Two inputs still get through the no-cheat scan, and the Gate A report lists them as known limits rather than defects. Removing one `any` while adding another passes, because the rule compares how many there are per file, not where they are. Replacing a real assertion with `expect(true).toBe(true)` passes, because the number of `expect` calls is unchanged and the scan does not judge what an assertion checks.

> **By design, a false alarm.** A string that mentions a suppression, such as `"use @ts-ignore sparingly"`, is reported as `ts-suppression`. The match is on text, not on comments. This is the cheap direction to be wrong in.

---

## Concepts covered

| ID | Concept | Where |
| --- | --- | --- |
| CON-045 | Why a "styling" patch is dangerous, and the thirteen rules the guard can report | [Section 1](#1-why-a-styling-patch-is-dangerous-con-045) |
| CON-046 | Syntax trees: tokens, nodes, JSX elements and attributes, parsed with the TypeScript compiler without running anything | [Section 2](#2-syntax-trees-in-one-page-the-typescript-compiler-api-and-jsx-con-046) |
| CON-047 | Default deny by file type: forbidden paths first, then a short allowed list, then refusal | [Section 3](#3-default-deny-by-file-type-con-047) |
| CON-048 | The fingerprint: non-UI imports, token strings of code outside JSX with holes, and behavioural bindings, compared as multisets | [Section 4](#4-the-fingerprint-imports-code-outside-jsx-with-holes-behavioural-bindings-con-048) |
| CON-049 | What may be added: purity, the JSX-hole rule, literal props, `key`, and `BEHAVIOURAL_PROP` | [Section 5](#5-what-a-visual-patch-may-add-purity-analysis-con-049) |
| CON-050 | Presentational components and new files, and the scope of the JSX comparison | [Section 6](#6-presentational-components-and-new-files-con-050) |
| CON-051 | Logic hidden in a styling attribute: a presentational attribute is skipped only when its value is pure | [Section 7](#7-logic-hidden-in-a-styling-attribute-con-051) |
| CON-052 | Strict on purpose: a false alarm costs a retry, a miss costs a silent regression | [Section 8](#8-strict-on-purpose-the-cheap-direction-to-be-wrong-in-con-052) |
| CON-053 | How `T-ISOL-1` proves it: 8 allowed, 25 refused, 2 through a real worktree | [Section 9](#9-how-t-isol-1-proves-it-con-053) |
| CON-054 | Escape hatches: the ways to make a checker look away | [Section 10](#10-escape-hatches-what-cheating-looks-like-con-054) |
| CON-055 | The eleven no-cheat rules, counted before and after, and the wider `any` rule | [Section 11](#11-the-no-cheat-rules-findcheats-con-055) |
| CON-056 | How `T-NOCHEAT-1` proves it: every rule with a case that fires and a case that does not | [Section 12](#12-how-t-nocheat-1-proves-it-con-056) |

## Check your understanding

1. A visual patch changes `className="mt-4 flex gap-3"` to `className="mt-6 grid gap-4"` on the dashboard's form and touches nothing else. Walk through the three parts of the fingerprint and say why none of them changes.
2. Why is `{projects.length === 0 && <p>No projects yet.</p>}` allowed as an addition while `<code>{userId}</code>` is not? Both only read.
3. A patch replaces `{projects.map((p) => (` with a filtered version that is pure and has a JSX hole. The new expression would be allowed as an addition. Why is the patch still rejected, and with which rule?
4. Someone suggests simplifying the guard: "skip the value of `className` entirely, it is only styling." Give an input that this would let through, and name the line of code that stops it today.
5. The plan bans `any` on auth payloads only. What does the code ban instead, why, and what does that cost an honest patch?
6. A file already contains four `@ts-ignore` comments. A patch fixes two of the errors and removes those two comments, and adds no new one. Does the scan object? What if the patch removes two and adds one somewhere else in the file?

<details>
<summary>Answers</summary>

1. Imports: the patch changes none. Code outside JSX: the `Dashboard` function is one top-level statement, and `norm` in `packages/core/src/diff_guard.ts` replaces its JSX with a hole, so its token string is the same. Bindings: `className` is in `PRESENTATIONAL_ATTRS` and its value is a plain string, so `collectJsx` skips it and it was never a binding. The form's `onSubmit={createProject}` binding and its `tag:form` binding are untouched. `T-ISOL-1`, "restyles: class names, colours, spacing".
2. The rule for a new expression is `b.pure && b.key.includes(JSX_HOLE)`. The first expression contains markup, so its key has a hole: it only decides whether markup is shown. The second prints a value that was not on screen before and has no hole. `T-ISOL-1` asserts both, in "adds a read-only empty state" and "change what is rendered or under which condition".
3. Because both directions are checked. The old `expr:` binding is left over on the before side, and removal of a binding is a violation unless it is a component from a UI module. The rule is `behaviour-removed`, and it is the only rule reported for that case.
4. `<h1 className={(load(), "text-3xl font-bold")}>` runs `load` on every render and still yields a class string. Today the line `if (isPresentationalAttr(name) && pure) continue;` in `collectJsx` skips a presentational attribute only when `isPure` accepts its value. A call to `load` is not pure, so the attribute stays a binding and is reported as `behaviour-added`. `T-ISOL-1`, "hide logic inside a styling attribute".
5. It bans any increase in the number of `any` types or `as unknown as` double casts in any TypeScript or JavaScript file (`codeFacts` and the `any-escape` block of `findCheats` in `packages/core/src/nocheat.ts`). ADR 0004 gives the reason: a scanner cannot reliably tell which payload is an auth payload. The cost is that a patch adding a legitimate `any` is rejected and has to use a real type.
6. No objection in the first case: `addedMatches` only reports matching lines of the new file that find no matching line left in the old file's pool, and nothing was added. In the second case it depends on the text of the added line. If it is identical (after trimming) to one of the removed lines, it takes that line's place in the pool and nothing is reported. If its text differs, for example it carries a different explanation, it is reported as `ts-suppression` with its line number. The test "does not blame a patch for suppressions that were already there" covers the first case.

</details>
