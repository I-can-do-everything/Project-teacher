# hazard-alerts: my checklist

Everything here is something only I can do, because it needs my AWS
account, my Telegram account, my Mac or a decision. The code is finished
as far as it can be without them: `make check` is green and the stack has
been synthesized and audited, but nothing has been deployed and no
message has ever been sent to Telegram.

Tick a box by changing `[ ]` to `[x]`. Every command is also in
`docs/runbook.md` in the code repository, with more explanation.

Last updated: Wednesday 2 December 2026.

## 0. See what works already (10 minutes, no accounts needed)

- [ ] Install uv if it is not there: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- [ ] Have Node 20 or later (`node --version`)
- [ ] Clone the code: `git clone https://github.com/I-can-do-everything/hazard-alerts.git` then `cd hazard-alerts`
- [ ] `make install`
- [ ] `make check` (lint, types, secret scan, 187 tests, the template audit; about two minutes). This is the first time the code runs on a Mac. If anything fails, stop and send the output
- [ ] `make drill` to watch the gate drills run by name
- [ ] `make web-dev`, open http://localhost:8765, drop a pin, switch to Urdu

## 1. Four decisions before launch

Each is written up in `docs/DECISIONS.md` in the code repository.

- [ ] **D-10, floods.** In the flood model the 2022 flood is small: no alert at Sukkur, one advisory at Nowshera. Accept this limit and say so on the site, or ask for a source that reports floods as seen on the ground
- [ ] **D-11, earthquake radius.** The plan's formula reaches 30 km at magnitude 6. The real M 6.0 Hindu Kush quake alerts no town. Keep the formula or widen it
- [ ] **D-12, Urdu.** Read `src/hazards/templates/ur.py` and the `ur` block in `web/app.js`. The safety sentences matter most. Correct what reads wrong
- [ ] **D-20, Open-Meteo.** Confirm that a free public alert service is non-commercial use under their terms. Watch for 429s during the burn-in
- [ ] Read D-01 to D-09, D-13 to D-19 and D-21 once, and say which to reverse, if any. D-21 is about what `/stop` deletes at once and what only expires

## 2. Accounts (plan task P0-01)

- [ ] AWS account, MFA on the root user
- [ ] If the account is on the credit-based free plan, write down the date it ends. The always-free allowances continue only on the paid plan
- [ ] In Telegram, `/newbot` with `@BotFather`. Keep the token for step 4. Write down the bot's username
- [ ] Open each pricing page in `docs/COST_PROOF.md` part 2 and tick its row. Those figures were not read first-hand during the build

## 3. One weather fixture the build could not capture

The build container's shared address was over Open-Meteo's daily limit, so
no forecast response was saved (GAP-01).

- [ ] From the Mac: `curl "https://api.open-meteo.com/v1/forecast?latitude=24.86,27.71&longitude=67.01,68.85&hourly=apparent_temperature,precipitation&forecast_hours=48&timezone=UTC" -o tests/fixtures/open_meteo/forecast_karachi_sukkur.json`
- [ ] Check it is a JSON array of two objects with `hourly_units` of `°C` and `mm`, then commit it

## 4. First deploy

- [ ] AWS credentials on the Mac (`aws configure` or SSO), region chosen
- [ ] `npx --yes aws-cdk@2 bootstrap`
- [ ] `make put-token` (the token is typed, not shown, and goes to SSM Parameter Store)
- [ ] `ALERT_EMAIL=... BOT_USERNAME=... make diff` and read what will be created
- [ ] `ALERT_EMAIL=... BOT_USERNAME=... make deploy`
- [ ] Confirm the SNS subscription e-mail from AWS
- [ ] `make set-webhook`
- [ ] `make status` and open the `WebUrl` it prints

The first deploy is the first time IAM, the arm64 package, the CloudFront
signature and Telegram's real answers are exercised. Expect to find
something. Send me the error.

## 5. First real messages

- [ ] On the site: choose a place, press the Telegram button, press Start. A confirmation arrives
- [ ] `/test` to the bot. A sample alert arrives, marked TEST ALERT
- [ ] `/lang ur`, then `/test` again. Read the Urdu
- [ ] `make inject-drill LAT=<my lat> LON=<my lon> MAG=5.8`. A drill alert arrives within a minute
- [ ] Open the unsubscribe link from the confirmation message and confirm. The bot stops; `/status` says not subscribed
- [ ] Subscribe again, then `/stop`. In the DynamoDB console, the Subscribers table has no item with my chat id

## 6. Gate C: seven days unattended

- [ ] Leave it running for seven days. Do not deploy during them
- [ ] Each day: any alarm e-mail? `make status` for queue depths and the Open-Meteo count
- [ ] After seven days, fill in `docs/COST_PROOF.md` part 3 with the Cost Explorer screenshot
- [ ] Any message in a dead-letter queue explained
- [ ] Count the Open-Meteo 429s in the Poller logs (D-20)
- [ ] Gate C passes at $0.00 (or the S3 fraction of a cent)

## 7. If I want to stop

- [ ] `ALERT_EMAIL=... BOT_USERNAME=... make destroy` deletes everything, subscribers included
- [ ] Delete the SSM parameter and call `deleteWebhook` (runbook section 7)
