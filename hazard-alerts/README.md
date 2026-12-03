# hazard-alerts

Teaching material for the hazard-alerts project, a system with no server
that watches public feeds for earthquakes, river floods, cyclones, extreme
heat and extreme rain, and sends a short Telegram message, in English or
Urdu, to the people whose chosen place is affected. It is built to run on
AWS for $0.00 a month. The code lives in the private `hazard-alerts`
repository.

- [CHECKLIST.md](CHECKLIST.md) is the list of things only the owner can
  do (the AWS account, the Telegram bot, the deploy, four decisions), as
  tick boxes.
- [PLAN.md](PLAN.md) is the build plan as it was given: mission, the
  seven invariants, data contracts, tasks and gates. Where the code
  departs from it, the code repository's `docs/DECISIONS.md` says where
  and why.
- [docs/learn/README.md](docs/learn/README.md): the teaching folder,
  which explains the system as built and is verified against a named
  commit.

State on 2026-12-02: built and tested locally, 187 tests green, not yet
deployed.
