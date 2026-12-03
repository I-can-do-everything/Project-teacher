# Learning Unvibe

This folder teaches the Unvibe project to its owner, from the ideas behind it
to the exact code that implements them. The goal is that when the project is
finished, the owner completely understands the system he built: the problem
it solves, every tool and why it was chosen, the design philosophy, and the
story of every bug.

The code is the source of truth. Every statement here was checked against
the repository at the commit in the stamp at the bottom, and every chapter
cites the files it describes so you can read the code beside the text.
Where the build plan and the code differ, the chapter teaches the code and
says so.

## Reading order

| # | Chapter | What it answers |
| --- | --- | --- |
| 01 | [The big picture](01-the-big-picture.md) | What goes wrong with AI-generated apps, why asking a model to "make it production ready" fails, the four pillars, the six invariants and the test behind each, the four gates, the roadmap, and how the repository is laid out |
| 02 | [The sandbox](02-the-sandbox.md) | Why a target app is treated as hostile, what a container does and does not isolate, how the sandbox removes mounts, environment, network and privileges, the gateway, the backing stacks, the fenced browser, and how the tests prove each claim |
| 03 | [Evidence, the scorecard and the run store](03-evidence-the-scorecard-and-the-run-store.md) | What counts as proof of a defect, the four proof kinds, how a finding is validated in shape and in meaning, how the 0 to 100 score is computed, and where a run's findings and events are stored |
| 04 | [Worktrees and the regression fence](04-worktrees-and-the-regression-fence.md) | How fixes stay off your branches, why git itself is an attack surface, how a fix branch is audited, what the fence records in a real browser, and how a breaking patch is rolled back |
| 05 | [The diff guard and the no-cheat scan](05-the-diff-guard-and-the-no-cheat-scan.md) | How a syntax tree shows that a styling patch changed no logic, what a visual patch may and may not add, and how a patch that silences the checker instead of fixing the code is caught |
| 06 | [The fixture apps](06-the-fixture-apps.md) | The three deliberately broken apps, the 25 planted defects one by one, the security defects explained from zero, and how the boot test proves they are real |
| 07 | [Tech stack and working rules](07-tech-stack-and-working-rules.md) | Every tool in use and why, the version pins, `make check` as the only gate, the documents, the working rules, the branches, and how to run everything |
| 08 | [Bugs and known gaps](08-bugs-and-known-gaps.md) | Every defect found while building Phase 0 and while writing this folder, as a story, and the gaps that are still open with the task or decision that closes each |
| 09 | [Model providers](09-model-providers.md) | The model's narrow job, the Anthropic and OpenRouter providers behind one contract, how "free models only" is checked before and after every request, rate limits and fallbacks, JSON that validates, keeping secrets out of prompts, and the live check |
| 99 | [Concept index](99-concept-index.md) | Every concept with the chapter that teaches it, and a glossary. Numbered 99 so that new chapters never push it along |

Read 01 first. Chapters 02 to 05 each stand on 01 and can be read in any
order, though 04 uses the sandbox from 02 and the guards from 05. Read 06
after 02. Chapter 07 can be read at any point. Chapter 08 assumes 02, 04 and
05. Chapter 09 assumes 01 and 02. Chapter 99 is for looking things up.

## How to use this folder

- **To learn.** Read a chapter in one sitting. Each section explains an idea
  in plain words, says why it matters for this project, shows the real code,
  and says what goes wrong without it. Open the cited file beside the text.
- **To check yourself.** Every chapter ends with "Check your understanding":
  a few questions, then the answers in a collapsed block. Try before opening.
- **To look something up.** The concept index (chapter 99) maps every idea
  and abbreviation to the section that teaches it.
- **When the code changes.** The stamp below names the commit this folder was
  verified against. Changes after it may make a chapter stale until it is
  updated.

## The ID scheme

| Prefix | Meaning | Where it lives |
| --- | --- | --- |
| `CON-nnn` | A concept the owner must understand. Numbered in the order first taught | Chapters 01 to 07 and 09, indexed in 99 |
| `BUG-nnn` | A defect found and fixed, told as a story | Chapter 08 |
| `GAP-nnn` | Something the plan asks for that the code does not do yet, with the task or decision that closes it | Chapter 08 |
| `INV-n` | One of the six invariants of the build plan | Chapter 01 |
| `T-...` | A test named in the build plan (`T-SANDBOX-1`, `T-FENCE-1`, ...) | `tests/invariants/` in the code repository |
| `P0-nn`, `P1-nn`, ... | A task from the build plan's roadmap | `docs/PROGRESS.md` in the code repository |
| `ADR nnnn` | A decision record | `docs/adr/` in the code repository |
| `SD-nn`, `AW-nn`, `MP-nn` | One of the 25 planted defects, by fixture app | `tests/fixtures/planted-defects.json` in the code repository, taught in chapter 06 |

## Where things are

Unvibe is the repository `Unvibe`. Phase 0 is on its branch
`claude/vigilant-dirac-bzazub`; its `main` branch holds only the build plan
until Gate A is signed. This folder lives in the separate `Project-teacher`
repository, under `unvibe/`, so the teaching material never mixes with the
code it describes. Paths in the chapters are relative to the code
repository's root.

<!-- learn: verified-commit=dcad2f3 date=2026-12-03 -->
