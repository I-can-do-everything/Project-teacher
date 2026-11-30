# Learning sentext

This folder teaches the sentext project to its owner, from the ideas
behind it to the exact code that implements them. The goal is that when
the project is finished, the owner completely understands the system he
built: the machine learning it rests on, every tool and why it was
chosen, and the story of every bug.

The code is the source of truth. Every statement here was checked against
the repository at the commit in the stamp at the bottom, and every chapter
cites the files it describes so you can read the code beside the text.
Where the build plan and the code differ, the chapter teaches the code and
says so.

The project is being built over five days and this folder grows with it.
A chapter is written when its code lands. Chapters 08 to 11 do not exist
yet because their code does not. Chapters 02 and 03 are next: the file
readers, the TF-IDF features and the baseline models are in the code but
not yet taught here.

## Reading order

| # | Chapter | What it answers |
| --- | --- | --- |
| 01 | [The big picture](01-the-big-picture.md) | What the tool is for, why every model is trained from scratch and what that costs, the baseline first rule, one review's journey through the code, what exists today and what does not |
| 04 | [Neural network foundations](04-neural-network-foundations.md) | Tensors and shapes, losses and gradients, cross entropy, AdamW, the learning rate schedule, dropout, padding and masks, half precision, clipping, seeds |
| 05 | [The tokenizer](05-the-tokenizer.md) | Why text is split into pieces of words, how byte pair encoding learns its merges, how the fast trainer works and how it is checked, how text is encoded |
| 06 | [The transformer encoder](06-the-transformer-encoder.md) | Embeddings, attention worked by hand, heads, the mask, residuals, normalisation, pooling, the masked token head, and a parameter count that adds up |
| 07 | [Pretraining](07-pretraining.md) | The masked language model, the pinned datasets, keeping test text out of the corpus, the corpus on disk, deterministic batches, masking, exact resume, the speed benchmark, the linear probe, and the second method: replaced token detection, how its guesses are sampled, how a detector is measured, and running it on Colab |
| 12 | [Tech stack and working rules](12-tech-stack-and-working-rules.md) | uv and the hashed lock file, supply chain care, the src layout and dependency groups, the CI jobs, ruff, mypy and pytest, every tool in use and why |
| 13 | [Bugs and known gaps](13-bugs-and-known-gaps.md) | Every defect found so far as a story (eight), including one where the first explanation was wrong, and the gaps between the plan and the code |
| 14 | [Concept index](14-concept-index.md) | The order to learn the concepts in and what each level needs first, every concept by id, and a glossary |

Read 01 first. After that the order that makes each chapter stand on the
ones before it is 04, 05, 06, 07. Chapter 05 does not need 04, so the two
can be swapped. Chapter 12 can be read at any point. Chapter 14 has the
full learning path with the prerequisites of each level.

## How to use this folder

- **To learn.** Read a chapter in one sitting. Each section explains an
  idea in plain words, says why it matters for this project, shows the
  real code, and says what goes wrong without it. Open the cited file
  beside the text.
- **To check yourself.** Every chapter ends with "Check your
  understanding": a few questions, then the answers in a collapsed block.
  Try before opening.
- **To look something up.** The concept index (chapter 14) maps every idea
  and abbreviation to the section that teaches it.
- **When the code changes.** The stamp below names the commit this folder
  was verified against. Changes after it may make a chapter stale until it
  is updated.

## The ID scheme

| Prefix | Meaning | Where it lives |
| --- | --- | --- |
| `CON-nnn` | A concept the owner must understand. Each chapter has its own block of numbers | The chapters, indexed in 14 |
| `BUG-nnn` | A defect found and fixed, told as a story with its fixing commit | Chapter 13 |
| `GAP-nnn` | A known gap between the build plan and the code | Chapter 13 |

## Where things are

The code is the public repository `SenText` (it was called `TextSense`
when the project started, and the build plan still uses that name). This
folder lives in the separate `Project-teacher` repository, under
`sentext/`, so the teaching material never mixes with the code it
describes. Paths in the chapters are relative to the code repository's
root. The build plan is [PLAN.md](../../PLAN.md).

<!-- learn: verified-commit=48cc5b9 date=2026-11-30 -->
