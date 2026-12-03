# Learning hazard-alerts

This folder teaches the hazard-alerts project to its owner, from the ideas
behind it to the exact code that implements them. The goal is that when the
project is live, the owner completely understands the system he owns: the
geometry and the statistics it rests on, every AWS service and why it was
chosen, how an alert is kept from being sent twice, and the story of every
bug.

The code is the source of truth. Every statement here was checked against
the repository at the commit in the stamp at the bottom, and every chapter
cites the files it describes so you can read the code beside the text.
Where the build plan and the code differ, the chapter teaches the code and
says so.

The system was built in one session on 2 December 2026. It has been tested
on a development machine and its infrastructure has been synthesized and
audited. **It has not been deployed, and no message has been sent to
Telegram.** The chapters say which statements are proved by a test, which
are calculations, and which only a real deploy can show.

## Reading order

| # | Chapter | What it answers |
| --- | --- | --- |
| 01 | [The big picture](01-the-big-picture.md) | What the system is for, the four feeds, the four severity tiers, one real earthquake's journey through the code, the seven invariants and the test behind each, the three gates and where they stand, what exists today and what does not |
| 02 | [Geohash and distance](02-geohash-and-distance.md) | Latitude and longitude, great-circle distance worked by hand, how a geohash is computed bit by bit, why subscribers are stored under a map cell, covering a circle or a polygon with cells so that nobody inside is missed, and what a property test found |
| 03 | [The feeds](03-the-feeds.md) | One event shape for four sources, what each feed really returned on the day it was probed, how Open-Meteo counts calls and how the call budget stops at 8,000, extreme heat and rain from a forecast, and river floods: finding the river, return periods, the Gumbel fit worked on the Indus at Sukkur, and what the model shows for 2010 and 2022 |
| 04 | [The pipeline and the ledger](04-the-pipeline-and-the-ledger.md) | Queues that deliver at least once, dead-letter queues, why only one queue has a Lambda trigger, the three DynamoDB tables and their keys, conditional writes and transactions, deciding whether an event is news, matching subscribers, and the ledger that keeps an alert from being sent twice |
| 05 | [The bot, the web page and privacy](05-the-bot-the-web-page-and-privacy.md) | The Telegram webhook and its secret, one secret and two derived from it, the bot's commands, a sign-up link that carries the place, rounding to about 1 km and what `/stop` deletes, alerts from fixed templates in two languages, and a page that treats feed text as text |
| 06 | [AWS and the zero-dollar design](06-aws-and-the-zero-dollar-design.md) | What always-free means, each service and its allowance, the stack block by block, provisioned capacity, the idle-polling arithmetic, the audit of the template and how the audit is tested, and what only a deploy can prove |
| 07 | [Tech stack and working rules](07-tech-stack-and-working-rules.md) | Every tool in use and why, `make check` as the only gate, why there is no CI, how the handlers are built so that every invariant can be tested without a network, logs and metrics, the operator commands |
| 08 | [Bugs and known gaps](08-bugs-and-known-gaps.md) | Every defect found so far as a story, the findings of the replay drill, the gaps between the plan and the code, and the decisions waiting for the owner |
| 99 | [Concept index](99-concept-index.md) | Every concept with the chapter that teaches it, and a glossary. Numbered 99 so that new chapters never push it along |

Read 01 first. Chapter 02 needs nothing else. Chapter 03 uses the cells of
02, and chapter 04 uses the events of 03. Chapters 05, 06 and 07 can be
read in any order after 04. Chapter 08 assumes the rest. Chapter 99 is for
looking things up at any point.

## How to use this folder

- **To learn.** Read a chapter in one sitting. Each section explains an idea
  in plain words, says why it matters for this project, shows the real code,
  and says what goes wrong without it. Open the cited file beside the text.
- **To check yourself.** Every chapter ends with "Check your understanding":
  a few questions, then the answers in a collapsed block. Try before opening.
- **To look something up.** The concept index (chapter 99) maps every idea
  and abbreviation to the section that teaches it.
- **Before you deploy.** Read chapter 06 and then follow
  [CHECKLIST.md](../../CHECKLIST.md).
- **When the code changes.** The stamp below names the commit this folder was
  verified against. Changes after it may make a chapter stale until it is
  updated.

## The ID scheme

| Prefix | Meaning | Where it lives |
| --- | --- | --- |
| `CON-nnn` | A concept the owner must understand. Each chapter has its own block of numbers | Chapters 01 to 07, indexed in 99 |
| `BUG-nnn` | A defect found and fixed, told as a story with its fixing commit | Chapter 08 |
| `GAP-nn` | A known gap between the plan and what is built or proved | Chapter 08, and `docs/PROGRESS.md` in the code repository |
| `INV-n` | One of the seven invariants of the build plan | Chapter 01 |
| `T-...` | A test named in the build plan (`T-COST-1`, `T-DEDUPE-2`, ...) | `tests/invariants/` in the code repository |
| `P0-nn`, `P1-nn`, ... | A task from the build plan's roadmap | `docs/PROGRESS.md` in the code repository |
| `D-nn` | One of the twenty-one decisions taken on the owner's behalf during the build. D-10, D-11, D-12 and D-20 need his answer | `docs/DECISIONS.md` in the code repository |
| `ADR-nnnn` | A decision record | `docs/adr/` in the code repository |

## Where things are

The system is the private repository `hazard-alerts`. This folder lives in
the separate `Project-teacher` repository, under `hazard-alerts/`, so the
teaching material never mixes with the code it describes. Paths in the
chapters are relative to the code repository's root. The build plan is
[PLAN.md](../../PLAN.md).

<!-- learn: verified-commit=23fd2cd date=2026-12-02 -->
