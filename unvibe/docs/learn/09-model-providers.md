# 09. Model providers

What you will learn:

- What job the model has in Unvibe, and why that job is kept small
- The one contract every provider fulfils, and the two providers behind it: Anthropic through its official SDK, and OpenRouter
- What "free" means on OpenRouter, how Unvibe checks it before a request and again after the reply, and why the second check is the one that counts
- How rate limits on free models are handled, and what happens when every free model is busy
- How a reply is turned into JSON that is checked against a schema, and why free models need this most
- Why no host secret may appear in a prompt, and what a free model's host may keep of what you send
- How a provider is chosen, the two `unvibe llm` commands, and why the live check is not part of `make check`

Before this, read: [chapter 01](01-the-big-picture.md) (the four steps and INV-2 to INV-4) and [chapter 02](02-the-sandbox.md), CON-017 (the rule for host secrets that this chapter reuses).

---

## 1. The model's bounded job, and the provider contract (CON-079)

### 1.1 The idea

A model provider is the service that runs a language model and answers requests to it over HTTP. A contract, in code, is the small set of functions a piece of code promises to offer, so the rest of the program can use it without knowing what is behind it.

### 1.2 Why it matters here

The plan gives the model one narrow job: write targeted file patches and design tokens. It never judges a patch. The fence, the diff guard and the no-cheat scan do that ([chapters 04](04-worktrees-and-the-regression-fence.md) and [05](05-the-diff-guard-and-the-no-cheat-scan.md)). Because the model only proposes and something deterministic decides, the contract can be tiny: text in, text out, and enough facts about the answer to know who gave it and what it cost.

The owner chose the provider on 3 December 2026, as the answer to the fourth decision in the Gate A report: the Anthropic API that the plan names, or OpenRouter, running on free models. The layer was built then. The first task that will call it is `P2-01`, the patcher, which is not started.

### 1.3 How this project does it

`packages/core/src/llm/types.ts`, interface `ModelProvider`:

```ts
export interface ModelProvider {
  readonly name: ProviderName;
  /** The model or models this provider will try, in order. */
  readonly models: readonly string[];
  complete(request: CompletionRequest): Promise<CompletionResult>;
}
```

A request is a system text, a prompt, an optional length limit and an optional JSON Schema. A result is the text plus the model that actually answered, token counts in and out, and the cost in US dollars where the provider reports one. Every failure is a subclass of `LlmError`, each with its own meaning: `LlmConfigError` (missing or wrong settings), `NotFreeModelError`, `LlmRateLimitError`, `LlmRefusalError`, `LlmResponseError`, `PromptSecretError`.

### 1.4 What goes wrong without it

Without one contract, the patcher would speak to each provider in its own way, and every safety rule in this chapter would have to be repeated in each place. With it, the patcher of Phase 2 asks for a completion and cannot tell, and does not need to know, which provider answered.

## 2. Two providers: the Anthropic SDK and OpenRouter (CON-080)

### 2.1 The idea

An SDK (software development kit) is the library a company publishes for calling its own API. OpenRouter is a different kind of service: one API in front of hundreds of models from many companies, with one key and one bill. Some of its models are free.

### 2.2 Why it matters here

The two have different strengths. Claude through the Anthropic API is the stronger coder and costs money. OpenRouter's free models cost nothing and are weaker, rate limited, and change from week to week. Unvibe supports both behind the same contract, so the choice is a setting, not a code change.

### 2.3 How this project does it

**Anthropic.** `packages/core/src/llm/anthropic.ts` uses the official `@anthropic-ai/sdk` package, version 1.17.0. The request it sends, in `AnthropicProvider.complete`:

```ts
      response = await this.client.beta.messages.create({
        model,
        max_tokens: request.maxTokens ?? 16000,
        system: request.system,
        messages: [{ role: "user", content: request.prompt }],
        output_config: {
          effort: this.effort,
          ...(request.jsonSchema
            ? { format: { type: "json_schema", schema: request.jsonSchema.schema } }
            : {}),
        },
        betas: ["server-side-fallback-2026-07-01"],
        fallbacks: "default",
      });
```

The default model is `claude-opus-5-5`. Effort is a dial on how hard the model thinks; this model's default is `medium`, and the provider sets `high`, because a patch is code. `output_config.format` asks for structured output: the model's reply is constrained to the JSON Schema given. `fallbacks: "default"` means that if the model declines a request on policy grounds, the API re-runs it on a fallback model of its choosing inside the same call. A reply that still ends in a refusal, or is cut off at the length limit, raises an error instead of returning half an answer. Credentials are whatever the SDK finds: `ANTHROPIC_API_KEY`, or a sign-in made with `ant auth login`.

**OpenRouter.** `packages/core/src/llm/openrouter.ts` calls OpenRouter's chat API with Node's built-in `fetch`. Its default model is `openrouter/free`, OpenRouter's own router over its free models: it picks a free model for each request. That default keeps working as free models come and go, where a hard-coded list would go stale. `docs/API_NOTES.md` records that on 3 December 2026 OpenRouter listed 468 models, of which 13 were free text models.

### 2.4 What goes wrong without it

With only the paid provider, every experiment costs money, which matters on a learning project. With only free models, Unvibe would depend on a service with daily limits and no promises. Having both, with one switch, keeps the cheap path for trying things and the strong path for real runs.

## 3. What "free" means, and the two checks (CON-081)

### 3.1 The idea

On OpenRouter, every model has a price list: a price per input token, per output token, and for some models per request or per image. A model is free when every price it lists is zero. A name ending in `:free` is a naming habit, not a promise.

### 3.2 Why it matters here

You asked for Unvibe to run on the free models. "Runs on free models" is only true if a request can never quietly reach a paid one. There are three ways it could: a paid model named in the settings, a router that picks a paid model, and a model whose name says free while one of its prices is not zero.

### 3.3 How this project does it

The definition of free.

`packages/core/src/llm/openrouter.ts`, function `isFreeModel`:

```ts
export function isFreeModel(m: OpenRouterModel): boolean {
  const prices = Object.values(m.pricing ?? {}).filter((v) => v !== undefined && v !== null);
  if (prices.length === 0) return false;
  const allZero = prices.every((v) => Number(v) === 0);
  const outputs = m.architecture?.output_modalities ?? ["text"];
  return allZero && outputs.length === 1 && outputs[0] === "text";
}
```

Every listed price must be zero, a model with no prices at all is not free, and the model must write only text. The last rule came from the live catalog: two of Google's music models listed zero text prices but also produce audio, and a code patch has no business going to them.

**Check one, before sending.** Every model in the settings must be in OpenRouter's catalog and must be free, or nothing is sent.

`packages/core/src/llm/openrouter.ts`, method `checkConfiguredModels`:

```ts
  private async checkConfiguredModels(): Promise<void> {
    await this.listModels();
    for (const id of this.models) {
      const m = this.catalog!.get(id);
      if (!m) throw new LlmConfigError(`OpenRouter has no model "${id}"`);
      if (this.freeOnly && !isFreeModel(m)) {
        throw new NotFreeModelError(
          `"${id}" is not free on OpenRouter. Use a free model (see \`unvibe llm models\`), or set UNVIBE_OPENROUTER_ALLOW_PAID=1.`,
        );
      }
    }
  }
```

**Check two, after the reply.** A router chooses the model itself, so the model that answered is checked again. The request asks OpenRouter to report what it cost (`"usage": {"include": true}`), and that number is checked too.

`packages/core/src/llm/openrouter.ts`, inside `attempt`:

```ts
    const served = body.model ?? model;
    if (this.freeOnly) {
      const servedModel = this.catalog?.get(served);
      const cost = body.usage?.cost;
      if (typeof cost === "number" && cost > 0) {
        return {
          kind: "fatal",
          reason: `cost ${cost}`,
          error: new NotFreeModelError(
            `OpenRouter billed $${cost} for a reply from "${served}". The reply was discarded.`,
          ),
        };
      }
      // A model in the catalog is judged by its prices. One that is not (new, or renamed) is
      // accepted only when OpenRouter itself reports that the request cost exactly nothing.
      const free = servedModel ? isFreeModel(servedModel) : cost === 0;
      if (!free) {
        return {
          kind: "fatal",
          reason: `served by ${served}`,
          error: new NotFreeModelError(
            `the reply came from "${served}", which is not known to be a free model. The reply was discarded.`,
          ),
        };
      }
    }
```

Three outcomes are refused: any reported cost above zero, a reply from a model the catalog lists with a price, and a reply from an unknown model with no report of zero cost. An HTTP 402 (payment required) also stops everything at once. Paid models are allowed only when `UNVIBE_OPENROUTER_ALLOW_PAID=1` is set, by you, in the environment.

### 3.4 What goes wrong without it

The second check was itself too loose in its first version. A unit test sent a reply from a known paid model with a reported cost of zero, and the reply was accepted, because the rule then trusted the cost over the catalog. It now trusts the catalog first. And the rule was broken on purpose twice, once before and once after the reply: each time a test in `tests/unit/llm_openrouter.test.ts` failed, so the tests do guard it. Without the checks, the first sign of a paid model would be an invoice.

## 4. Rate limits, retries and fallback models (CON-082)

### 4.1 The idea

A rate limit is a cap on how many requests a service accepts from you per minute or per day. When you go over it, the service answers HTTP 429 ("too many requests"), often with a `Retry-After` header saying how many seconds to wait. A fallback model is a second choice, tried when the first cannot answer.

### 4.2 Why it matters here

Free models are rate limited much more tightly than paid ones, per minute and per day, and a single free model may be offline on a given day. A run that stopped at the first 429 would barely run at all.

### 4.3 How this project does it

`packages/core/src/llm/openrouter.ts`, the loop in `complete`:

```ts
    for (const model of this.models) {
      for (let attempt = 1; attempt <= this.opts.attemptsPerModel; attempt++) {
        const outcome = await this.attempt(model, request);
        if (outcome.kind === "ok") return outcome.result;
        failures.push(`${model}: ${outcome.reason}`);
        if (outcome.kind === "fatal") throw outcome.error;
        if (outcome.kind === "next-model") break;
        rateLimited ||= outcome.status === 429;
        if (attempt < this.opts.attemptsPerModel) {
          await this.sleep(outcome.retryAfterMs ?? 2_000 * 2 ** (attempt - 1));
        }
      }
    }
```

Each attempt ends in one of four ways. `ok` returns. `fatal` stops everything: a rejected key, a payment demand, a reply that was not free. `next-model` skips to the next model at once: a 404 (often "no endpoints found matching your data policy", section 6) or a reply cut off at the length limit. `retry` waits and tries the same model again: a 429, a 5xx, a timeout, an empty reply. The wait is what `Retry-After` asks for, at most 60 seconds, or else 2, then 4 seconds. Three attempts per model by default. If every model fails and any of them was rate limited, the error says so in plain words: free models have per-minute and per-day limits.

You can give a list in `UNVIBE_LLM_MODEL`, such as `openrouter/free,google/gemma-4-31b-it:free`, and it is tried in that order.

### 4.4 What goes wrong without it

Retrying without a pause makes a rate limit worse. Retrying forever hangs a run. Stopping silently looks like the model gave an empty patch. The loop does none of these, and `tests/unit/llm_openrouter.test.ts` checks the pauses it takes (7 seconds when asked for 7, then 4), the move to the next model, and the plain error at the end.

## 5. JSON that validates: completeJson (CON-083)

### 5.1 The idea

A schema is a description of the shape data must have: which fields, of which types, with which allowed values. To validate is to check data against it. Zod is the library this project uses to write schemas in TypeScript ([chapter 03](03-evidence-the-scorecard-and-the-run-store.md), CON-028).

### 5.2 Why it matters here

A patch is only useful as data: which file, which lines, what new text. A reply in prose cannot be applied. Strong models with structured output reply in valid JSON almost every time. Free models often wrap the JSON in a sentence, in a code fence, or after a block of reasoning, or leave out a field.

### 5.3 How this project does it

First, find the object inside whatever came back.

`packages/core/src/llm/complete_json.ts`, function `extractJson`:

```ts
export function extractJson(text: string): unknown {
  const cleaned = text
    .replace(/<think>[\s\S]*?<\/think>/gi, "")
    .replace(/```(?:json)?/gi, "")
    .trim();
  const start = cleaned.indexOf("{");
  const end = cleaned.lastIndexOf("}");
  if (start < 0 || end <= start) throw new Error("the reply contains no JSON object");
  return JSON.parse(cleaned.slice(start, end + 1)) as unknown;
}
```

Then validate it, and if it fails, say why and ask again.

`packages/core/src/llm/complete_json.ts`, the loop in `completeJson`:

```ts
  for (let attempt = 1; attempt <= attempts; attempt++) {
    const result = await provider.complete({
      system,
      prompt,
      ...(request.maxTokens ? { maxTokens: request.maxTokens } : {}),
      jsonSchema: { name: request.schemaName, schema: jsonSchema },
    });
    try {
      const parsed = schema.safeParse(extractJson(result.text));
      if (parsed.success) return { value: parsed.data, result, attempts: attempt };
      lastProblem = parsed.error.issues
        .slice(0, 5)
        .map((i) => `${i.path.join(".") || "(root)"}: ${i.message}`)
        .join("; ");
    } catch (e) {
      lastProblem = (e as Error).message;
    }
    prompt = `${request.prompt}

Your previous reply was rejected: ${lastProblem}. Reply again with the JSON object only.`;
  }
```

The schema travels three ways at once: written into the system text, passed to the provider as structured output where the model supports it, and enforced here whatever the model did. `unvibe llm models` shows which of the three each free model can take: `json-schema` (structured output), `json-mode` (any JSON object) or `prompt-only`.

### 5.4 What goes wrong without it

Without validation, the first malformed reply would either crash the patcher or, worse, be applied wrongly. Without the second and third attempts, a free model that wraps its answer in a sentence once would fail a whole task. `tests/unit/llm_json.test.ts` feeds a reply in prose, then one with a wrong value, then a correct one inside a code fence, and checks that each rejection reason is sent back and the third reply is accepted.

## 6. Keeping secrets out of prompts, and what free hosts may keep (CON-084)

### 6.1 The idea

A prompt leaves your machine. Whoever runs the model receives it, and some hosts of free models log prompts or use them to train future models. That is often the price of "free".

### 6.2 Why it matters here

The patcher will send pieces of a target's code. A target may carry secrets, and the host machine certainly does. INV-5 keeps host secrets out of the sandbox ([chapter 02](02-the-sandbox.md)). The same care is needed for what is sent to a model.

### 6.3 How this project does it

`packages/core/src/llm/guard.ts`, function `assertNoHostSecretsInPrompt`:

```ts
export function assertNoHostSecretsInPrompt(
  texts: readonly string[],
  hostEnv: NodeJS.ProcessEnv = process.env,
): void {
  for (const [name, value] of Object.entries(hostEnv)) {
    if (!value || value.length < 12 || !SECRET_NAME.test(name)) continue;
    if (texts.some((t) => t.includes(value))) {
      throw new PromptSecretError(
        `refusing to send: the prompt contains the value of the host's ${name}`,
      );
    }
  }
}
```

Both providers call it first, before any request. `SECRET_NAME` is the same pattern the sandbox uses (names containing `KEY`, `TOKEN`, `SECRET`, `PASSWORD` and the like).

What it does not do is just as important. It catches the host's own secrets. It does not catch a secret written into the target's source, such as the service-role key a fixture app leaks ([chapter 06](06-the-fixture-apps.md)). Leaving such files out of a prompt is the patcher's job in `P2-01`. And it cannot stop a free host from keeping what you did send. ADR 0005 states the consequence: code sent to a free model should be treated as shared with that model's host. That is fine for the fixture apps and for public repositories. For a private repository it is your decision. OpenRouter's account privacy settings can exclude hosts that keep prompts; with them on, fewer free models are available, and a request may get a 404 "no endpoints found matching your data policy", after which the provider tries the next model.

### 6.4 What goes wrong without it

Without the guard, an `.env` value pasted into a prompt by a careless patcher would be sent to a third party and perhaps stored there. Rotating a leaked key is work. Not leaking it is one string comparison.

## 7. Choosing a provider from the environment, and the live check (CON-085)

### 7.1 The idea

Configuration that comes from environment variables lives outside the code and outside the repository. A live check is a test that talks to the real outside service instead of a fake one.

### 7.2 Why it matters here

The model a run uses is your choice and your bill. It must never come from the target repository, which is untrusted. And a test that depends on someone else's service, quota and network can fail for reasons that have nothing to do with the code, so it must not block every commit.

### 7.3 How this project does it

`packages/core/src/llm/config.ts` reads these variables, and nothing else:

| Variable | Meaning |
| --- | --- |
| `UNVIBE_LLM_PROVIDER` | `anthropic` or `openrouter`. If unset: Anthropic when `ANTHROPIC_API_KEY` is set, else OpenRouter when `OPENROUTER_API_KEY` is set, else a clear error |
| `UNVIBE_LLM_MODEL` | The model. For OpenRouter, a comma-separated list tried in order |
| `UNVIBE_LLM_EFFORT` | Anthropic only: `low` to `max` |
| `OPENROUTER_API_KEY` | Required for OpenRouter |
| `UNVIBE_OPENROUTER_ALLOW_PAID` | `1` allows paid OpenRouter models. Off by default |

Two commands use it. `pnpm run unvibe llm models` prints today's free text models with their context size and JSON support. `pnpm run unvibe llm check` sends one small, real review task (a button with an empty click handler) and prints which model answered, the attempts, tokens, time, cost and the validated reply.

`make check-live` runs `tests/live/openrouter.live.test.ts`: the catalog has free models including `openrouter/free`; the review task comes back as valid JSON at zero cost through the router; the same through a list of named free models; and a paid model is refused before anything is sent. It fails, rather than skips, when no key is set, because a live check that silently did nothing would read as a pass. It is not part of `make check`.

The unit tests cover both providers without any network: the Anthropic tests run the real SDK against a fake server (the SDK's constructor takes a `fetch` function), and the OpenRouter tests do the same with a fake catalog and fake replies.

### 7.4 What goes wrong without it

Here is what happened on 3 December 2026, recorded in `docs/API_NOTES.md` and `docs/PROGRESS.md`. The OpenRouter key saved in the cloud environment Unvibe was built in is rejected by OpenRouter with `401 "User not found."`, which is what OpenRouter says about a key whose account no longer exists. The two live tests that only read the public catalog passed. The two that send a prompt stopped at the key with `LlmConfigError`, and so did `unvibe llm check`. That is the right behaviour, and it also means the end-to-end run on free models has not happened yet. It needs a working key:

```bash
OPENROUTER_API_KEY=your-key make check-live
```

No Anthropic key was available either, so the Anthropic provider has been run only against the fake server. Had the live test been part of `make check`, the dead key would have blocked every commit of unrelated work.

---

## Where the docs and the code differ

> **The plan names one provider.** The plan's stack table gives the model role to the Anthropic API. OpenRouter is your addition on 3 December 2026, recorded in ADR 0005.

> **Built before its phase.** The plan's first model task is `P2-01`, in Phase 2, which starts only after Gates A and B. This layer was built at Gate A because you asked for the provider decision. It contains no patcher, and nothing in Unvibe calls it yet except the `llm` commands and the tests.

> **Not yet run end to end.** No live request has completed on either provider (section 7).

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-079 | The model's bounded job, and the one provider contract | [Section 1](#1-the-models-bounded-job-and-the-provider-contract-con-079) |
| CON-080 | Two providers: the Anthropic SDK with refusal fallbacks, and OpenRouter with its free router | [Section 2](#2-two-providers-the-anthropic-sdk-and-openrouter-con-080) |
| CON-081 | Free means every price zero and text only, checked before the request and after the reply | [Section 3](#3-what-free-means-and-the-two-checks-con-081) |
| CON-082 | Rate limits, Retry-After, retries and fallback models | [Section 4](#4-rate-limits-retries-and-fallback-models-con-082) |
| CON-083 | JSON that validates against a schema, with the reason sent back on failure | [Section 5](#5-json-that-validates-completejson-con-083) |
| CON-084 | No host secret in a prompt, and what a free model's host may keep | [Section 6](#6-keeping-secrets-out-of-prompts-and-what-free-hosts-may-keep-con-084) |
| CON-085 | Choosing a provider from the environment, the `llm` commands, and the opt-in live check | [Section 7](#7-choosing-a-provider-from-the-environment-and-the-live-check-con-085) |

## Check your understanding

1. You set `UNVIBE_LLM_MODEL=vendor/coder:free`, and the catalog lists that model with a price of $0.01 per request and zero per token. What happens, and before or after anything is sent?
2. The default model is `openrouter/free`, whose prices are all zero. Why is that not enough to promise that a run is free, and which check covers the gap?
3. Every free model answers 429 for a minute. Walk through what `OpenRouterProvider.complete` does with the default single model, and what error you end up with.
4. A free model replies: "Sure! Here is the JSON: ```json {"pillar": "styling"} ```". The schema allows four pillars and requires `line` and `problem`. What does `completeJson` do?
5. Why does `assertNoHostSecretsInPrompt` not protect the service-role key that the `saas-dashboard` fixture leaks?
6. Why is `make check-live` kept out of `make check`, and why does it fail instead of skipping when no key is set?

<details>
<summary>Answers</summary>

1. It is refused before anything is sent. `isFreeModel` requires every listed price to be zero, and the request price is not. `checkConfiguredModels` throws `NotFreeModelError` naming the model, with the hint to pick a free one or set `UNVIBE_OPENROUTER_ALLOW_PAID=1`. The unit test "refuses to start with a paid model, or one that only looks free" has this case as `vendor/sneaky-request-fee:free`.
2. A router chooses which model answers. Its own price list says nothing about the model it picked. The check after the reply looks up the model that answered (`body.model`) in the catalog and refuses a paid one, and refuses any reply with a reported cost above zero (`attempt` in `packages/core/src/llm/openrouter.ts`).
3. Three attempts on `openrouter/free`, pausing for whatever `Retry-After` asks (at most 60 seconds), or else 2 and then 4 seconds. Then there is no next model, so it throws `LlmRateLimitError`, whose message says free models have per-minute and per-day limits and lists the last errors. More models in `UNVIBE_LLM_MODEL` would be tried in turn first.
4. `extractJson` strips the fence and finds `{"pillar": "styling"}`. The zod schema rejects it: `styling` is not an allowed pillar, and two fields are missing. The prompt is sent again with "Your previous reply was rejected: ..." and the reasons, up to three attempts in all, then `LlmResponseError` with the last reason. `tests/unit/llm_json.test.ts` has this sequence.
5. It compares the prompt with the host's environment variables only. The fixture's key is not a host variable; it is a value the sandbox made up for that run, written into the target's code path. Keeping secret-bearing target files out of a prompt is the patcher's job in `P2-01` (section 6).
6. It depends on a key, the network and someone else's quota, any of which can fail when the code is fine, as the dead key showed on 3 December 2026. Failing instead of skipping means a run without a key can never be mistaken for a passing live check.

</details>
