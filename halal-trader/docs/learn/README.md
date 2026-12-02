# Learning halal-trader

This folder teaches the halal-trader project to its owner, from the ideas
behind it to the exact code that implements them. The goal is that when the
project is finished, the owner completely understands the system he built:
the domain it serves, every tool and why it was chosen, the design
philosophy, and the story of every bug.

The code is the source of truth. Every statement here was checked against
the repository at the commit in the stamp at the bottom, and every chapter
cites the files it describes so you can read the code beside the text.
Where the build plan and the code differ, the chapter teaches the code and
says so.

## Reading order

| # | Chapter | What it answers |
| --- | --- | --- |
| 01 | [The big picture](01-the-big-picture.md) | What the system is for, who it is for, what "halal" means here, the benchmark and the honest odds, the planned trading day, the eight invariants, the gates, and how the repository is laid out |
| 02 | [Point-in-time data](02-point-in-time-data.md) | Why a backtest must only see what was knowable at the time, and how the store enforces it: `known_at`, versions, `asof`, the symbol map, the property test |
| 03 | [Configuration, clock and the live guard](03-configuration-clock-and-the-live-guard.md) | How behaviour comes from layered YAML, how secrets stay out of code and logs, deterministic IDs, the injectable clock and calendar, what has to be true before live mode may start, and what `ht doctor` checks on this machine |
| 04 | [Tech stack and working rules](04-tech-stack-and-working-rules.md) | Every tool in use and why, the tools still to come, `make check` as the only gate, the architecture contracts, the gates and ADRs, the commit rules, how to run and test, the dated API notes |
| 05 | [Bugs and known gaps](05-bugs-and-known-gaps.md) | Every defect found so far as a story, the open gaps between the plan and the code with the task or owner decision that closes each, and the gaps already closed |
| 06 | [The broker and the service checks](06-the-broker-and-the-service-checks.md) | Why every module talks to one `Broker` interface, why money is `Decimal`, how the account safety check enforces long-only on the broker's side, what the simulated broker and the read-only Alpaca client can do today, how `ht doctor` checks each outside service, and what the probe orders on the paper account taught us |
| 99 | [Concept index](99-concept-index.md) | Every concept with the chapter that teaches it, and a glossary of abbreviations. Numbered 99 so that new chapters never push it along |

Read 01 first. Chapters 02 to 04 can be read in any order after that; 05
assumes 02 and 04; 06 assumes 01, 03 and section 21 of 04. Chapter 99 is for
looking things up at any point.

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
| `CON-nnn` | A concept the owner must understand. Numbered in the order first taught | Chapters 01 to 04 and 06, indexed in 99 |
| `BUG-nnn` | A defect found and fixed, told as a story with its fixing commit | Chapter 05 |
| `GAP-nnn` | A gap between the build plan and the code, with the task that closes it | Chapter 05 |
| `INV-n` | One of the eight invariants of the build plan | Chapter 01 |
| `T-...` | A test named in the build plan's test plan (`T-ARCH-1`, `T-LIVE-1`, ...) | `tests/invariants/` in the trading repo |
| `P0-nn`, `P1-nn`, ... | A task from the build plan's roadmap | `docs/PROGRESS.md` in the trading repo |
| `ADR-nnnn` | A decision record | `docs/adr/` in the trading repo |
| `D-nn` | A decision taken on the owner's behalf while he was away; D-01 to D-17 were approved by him on 2026-12-02 | `docs/decisions-taken-for-the-owner.md` in the trading repo |

## Where things are

The trading system is the repository `Halal-Trading-ML-Model`. This folder
lives in the separate `Project-teacher` repository, under `halal-trader/`,
so the teaching material never mixes with the code it describes. Paths in
the chapters are relative to the trading repository's root.

<!-- learn: verified-commit=0a03bda date=2026-12-02 -->
