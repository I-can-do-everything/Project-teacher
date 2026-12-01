# My study plan for building halal-trader

I am building a system that trades halal US stocks and ETFs on live data, in
a paper account first, with about $10 of real money only after it passes
written gates. This plan is how I learn everything the system needs, in the
order I need it, from sources I trust. I wrote it as the engineer I intend to
be at the end: a quant researcher who is honest about edges, a data engineer
who cares about when a fact became knowable, a machine-learning engineer who
distrusts backtests, a Shariah-compliance owner who knows which rules are
code and which are a scholar's, a risk manager, a trader, and the person on
call when the server dies at 09:34.

The build plan is the spec. This plan is the course. The repository
`Halal-Trading-ML-Model` is the lab, and the teaching folder in this
repository (`docs/learn/`) is the record of what the lab taught me so far.

## How this plan is organised

| Part | What it builds in me | Build-plan tasks it serves |
| --- | --- | --- |
| A | The base: tools, Python, testing, the mathematics I cannot skip | P0-04, P0-05, P0-08, P0-10 and every later task |
| B | Markets, quantitative finance and the Shariah layer | P0-01, P0-07, P1-08 to P1-10, Gate A |
| C | Data engineering, point-in-time truth, backtesting and validation | P1-01 to P1-13, P2-01 to P2-12, Gate B |
| D | Statistics, machine learning, NLP and the LLM layer | P2-13 to P3-14, P4-02 to P4-05 |
| E | Portfolio, risk, execution, operations and going live | P2-06 to P2-08, P4-06 to P4-20, Phases 5 and 6 |

The order is deliberate. A comes first because every later part assumes I can
write tested Python, read the repository, and reason about probability. B
comes before C because I cannot design a point-in-time store for data I do
not understand. C comes before D because a model trained on leaky data is
worse than no model. E comes last because risk, execution and operations are
where mistakes cost money, and they rest on everything before them.

## How I will study

1. **Build as I read.** Every step ends with exercises in the repository. A
   concept I have not used in code is a concept I only think I know.
2. **One sitting per step.** A step is sized for one to four sittings of one
   to two hours. I do not start a new step until "I am done when" holds.
3. **Reproduce numbers by hand.** When a step gives a number (a Sharpe ratio,
   a half-spread, a debt ratio) I compute it myself once with a calculator or
   a few lines of Python before I trust the library.
4. **Keep a decision log and a questions log.** Decisions go into
   `docs/adr/` in the trading repository when they touch the system, and into
   my own notes otherwise. Questions I cannot answer go into a list I bring
   to the next study session or to a scholar.
5. **Spaced checkpoints.** Each part ends with a checkpoint of questions. I
   answer them without notes a week after finishing the part, and again a
   month later. A question I fail sends me back to its step.
6. **Teach it back.** After each part I update or extend the teaching folder
   in `docs/learn/` so the explanation exists in my own words and cites the
   code.
7. **Time budget.** About 10 to 15 hours a week. The tables at the end of
   each part add up to roughly the time the build plan allows for its phases,
   and the learning overlaps the building: Part A with Phase 0, Parts B and C
   with Phase 1 and Phase 2, Part D with Phase 3, Part E with Phases 4 and 5.

## Where to start, and what to do first

The perfect base is not finance and it is not machine learning. It is the
ability to write a small, typed, tested Python program, commit it cleanly,
and explain a probability. In order:

1. **Set up the machine** (Part A, steps A2 to A3): a terminal I am fast in,
   an editor, git with my identity, and the repository cloned with
   `make install` passing.
2. **Python until it is boring** (A4 to A7): the course, the book, the
   standard library modules the repository uses. I stop when I can read
   `src/ht/core/config.py` top to bottom and say what every line does.
3. **Testing as a habit** (A8 to A10): pytest, fixtures, hypothesis. I stop
   when I can add a property test to the store and watch it fail for a reason
   I planted.
4. **The mathematics** (A13 to A17): linear algebra for the intuition,
   probability and statistics for the honesty. The one idea to carry
   everywhere: when I try many things and keep the best, the best looks
   better than it is. Every gate in the build plan exists because of that
   idea.
5. **Only then** markets (Part B). By then the questions I ask about markets
   will be the right ones, because I will know what the code needs.

## What "done" means for the whole plan

I can take any file in `src/ht/`, explain what it does, why the build plan
wants it, which invariant it protects, what test proves it, and what would go
wrong without it. I can read a gate report and say whether the numbers mean
skill or luck, and why. I can tell a scholar exactly which rules the code
enforces and which it leaves to him. And I can run the system for a week,
on my own, without anyone to ask.

## Rules I hold myself to while learning

- Sources are the official documentation, university courses, textbooks by
  the people who built the field, primary papers, regulators and standard
  setters. Links were checked on the date each part states. A link that dies
  gets replaced, not trusted.
- Free means free. A paid book is named only where it is the standard
  reference, and marked as optional.
- Nothing in this plan changes a rule of the build plan. Where learning shows
  a rule to be wrong, the change goes through an ADR and the owner's
  decision, which is to say mine, recorded in writing.
