# sentext: my checklist

Everything here is something only I can do, because it needs my Mac, my
Google account or a decision. The code side carries on without it, but
the training runs are what the whole schedule waits on, so sections 1 to
4 come first.

Tick a box by changing `[ ]` to `[x]`. Every command is also in
`RUNBOOK.md` in the code repository, with more explanation.

Last updated: Monday 30 November 2026, 20:10.

## 0. Optional: see what works already (5 minutes)

The tool runs end to end on the baseline models. None of this is needed
for the training runs.

- [ ] After step 1 below: `uv run sentext profile src/sentext/assets/sample.csv --date-column date -o out/` and open `out/sample.sentext.html`
- [ ] The web demo: `uv sync --extra web --group train`, then `uv run sentext serve`, open http://127.0.0.1:8000 and press "Try the sample"

## 1. Set up the Mac (once, about 20 minutes)

- [ ] Install uv if it is not there: `curl -LsSf https://astral.sh/uv/install.sh | sh`
- [ ] Have about 8 GB of free disk
- [ ] Clone the code: `git clone https://github.com/I-can-do-everything/SenText.git` then `cd SenText`
- [ ] Install the training environment: `uv sync --group train`
- [ ] Run the tests: `uv run pytest` (everything should pass; this is the first time the code runs on a Mac)

If any test fails, stop and send the output.

## 2. Build the corpus (about 10 minutes)

- [ ] `uv run python -m training.data check`
- [ ] `uv run python -m training.data corpus`
- [ ] `uv run python -m training.data encode`
- [ ] The last command should report 3,642,325 documents and 367,018,284 tokens

## 3. Start the Mac run: masked language model

The Apple GPU cannot be used: PyTorch 2.15 crashes on it under macOS
14.4.1. The scripts now notice that and train on the processor, which
measured 11,503 tokens a second on this Mac (0.97 steps a second). That
is enough if the run starts on Monday evening.

- [x] Measure the speed (done on Monday: 0.97 steps a second on the CPU)
- [ ] `git pull`
- [ ] Plug the Mac in and start the run: `caffeinate -i uv run python -m training.pretrain train --objective mlm --steps 100000`
- [ ] It should print a note about not using the Apple GPU, then a line every 50 steps. 100,000 steps is about 29 hours at the measured speed, so it should finish early on Wednesday with hours to spare before the 09:00 cut off. Using the Mac for other things slows it down
- [ ] After about an hour, check it is learning: in a second terminal, `uv run python -m training.probe runs/mlm/last.pt`. It should print PASS. Send the table it prints (this takes a while on the CPU and slows the run while it works)

Good to know: Ctrl-C stops it cleanly and the same command resumes it.
The step count cannot be changed once the run has started. If it has not
finished by Wednesday 09:00, stop it then; it saves on the way out.

## 4. Start the Colab run: replaced token detection

- [ ] Open https://colab.research.google.com, File, Open notebook, GitHub, and find `I-can-do-everything/SenText`, then `notebooks/pretrain_colab.ipynb`
- [ ] Runtime, Change runtime type, T4 GPU
- [ ] Run the cells from the top. Allow the Google Drive mount when asked
- [ ] When the benchmark cell prints, note the tokens per second and send it
- [ ] In the training cell, set `STEPS` to the benchmark's "3.5 hours" figure for one session, or the total for two sessions if you plan two. Do not change it later
- [ ] Let the session run (about 3.5 hours). Keep the browser tab open
- [ ] Optional second session on Tuesday or Wednesday morning: open the notebook again and run every cell. This run has to stop by **Wednesday 2 December, 13:00**
- [ ] Run the probe cell after a session and send the table

This notebook has not been run on Colab yet. If a cell fails, send the
error and carry on with the Mac run, which does not depend on it.

## 5. Small things, any time before Wednesday

- [ ] Download the two politeness datasets (plain http, the host's certificate has expired):
  - `curl -L -O http://zissou.infosci.cornell.edu/convokit/datasets/wikipedia-politeness-corpus/wikipedia-politeness-corpus.zip`
  - `curl -L -O http://zissou.infosci.cornell.edu/convokit/datasets/stack-exchange-politeness-corpus/stack-exchange-politeness-corpus.zip`
- [ ] Get their checksums and send both lines: `shasum -a 256 wikipedia-politeness-corpus.zip stack-exchange-politeness-corpus.zip`
- [ ] Turn on GitHub Pages so the sample report is published: in the SenText repository, Settings, Pages, and under Source choose "GitHub Actions". Then Actions, "Sample report", "Run workflow". The report should appear at https://i-can-do-everything.github.io/SenText/ a minute later. Tell me when it is on and I will link it from the README
- [ ] Add the two skill zips (project-teacher, slopsquatting-guard) to Claude: claude.ai, Settings, Capabilities, Skills, upload each zip

## 6. Send the logs when a run has been going a while

- [ ] From the Mac, in the SenText folder: `mkdir -p benchmarks/logs && cp runs/mlm/log.jsonl benchmarks/logs/mlm.jsonl && cp runs/mlm/probe_step*.json benchmarks/logs/`
- [ ] `git add benchmarks/logs && git commit -m "Add the masked language model training log" && git push`

## 7. Wednesday 2 December: joint training

The code for this is in the repository now (`RUNBOOK.md`, section 7).
Start with `git pull` in the SenText folder so the Mac has it. This
matters: the baseline model file changed on Monday evening (its
confidence is now calibrated) and joint training blends with it.

- [ ] 09:00: stop the Mac run if it has not finished (Ctrl-C; it saves on the way out)
- [ ] Joint training on the Mac's checkpoint, about two hours on the CPU (an estimate from the measured speed, not timed): `caffeinate -i uv run python -m training.joint --checkpoint runs/mlm/last.pt --name mlm`
- [ ] 13:00: stop the Colab run if it has not finished
- [ ] Download `last.pt` from Google Drive (`MyDrive/sentext/runs/rtd/`) and put it at `runs/rtd/last.pt` in the SenText folder
- [ ] Joint training on the Colab checkpoint: `caffeinate -i uv run python -m training.joint --checkpoint runs/rtd/last.pt --name rtd`
- [ ] Send the last three lines each run prints (encoder alone, hybrid, similarity)
- [ ] Put the new numbers into the README table: `uv run python -m benchmarks.table --write` (a test fails in CI if this step is skipped)
- [ ] Push the numbers: `git add benchmarks README.md && git commit -m "Add joint training results" && git push`
- [ ] Overnight, three more runs one after the other (about 6 hours together on the CPU): the same command with `--from-scratch --name scratch` in place of the checkpoint, then the winner's command twice more with `--seed 1` and `--seed 2` added

If Colab never gave a GPU, skip the two Colab lines. Everything else
still works on the Mac's checkpoint alone.

## 8. Thursday 3 December: export the winner

The code for this is in the repository too (`RUNBOOK.md`, section 8).

- [ ] `git pull`, then look at `benchmarks/results.json`: the run whose `hybrid` scores are best is the winner
- [ ] Export it (replace `mlm` with the winner's name): `uv run python -m training.export runs/joint/mlm/model.pt`
- [ ] It prints the scores of the 32 bit and the 8 bit version and which one it kept. Send those lines
- [ ] Check the tool uses it: `uv run sentext info` should show the encoder, and `uv run sentext profile src/sentext/assets/sample.csv -o out/` should say `models: encoder (...)`
- [ ] Put the behaviour checks to the new model: `uv run python -m benchmarks.behaviour --backend encoder --write`. Send what it prints: negation is the line to watch (the baseline gets 8 of 14)
- [ ] Refresh the README tables: `uv run python -m benchmarks.table --write`
- [ ] Commit the model and the numbers: `git add benchmarks README.md src/sentext/assets/models && git commit -m "Add training results and the exported encoder" && git push`

## 9. Friday 4 December

- [ ] Make a free Render account (render.com) and connect it to the SenText repository, for the live demo
- [ ] Optional: make a PyPI account (pypi.org) to publish the package

## 10. Study, in the gaps

In `sentext/docs/learn/` of this repository. Each chapter ends with a
quiz.

- [ ] 01 The big picture
- [ ] 02 Text as data and the baseline models
- [ ] 03 The profiler
- [ ] 09 Benchmarks and calibration (needs only 02; short, and explains the two tables in the README)
- [ ] 11 The web demo (needs only 03)
- [ ] 04 Neural network foundations
- [ ] 05 The tokenizer
- [ ] 06 The transformer encoder
- [ ] 07 Pretraining
- [ ] 08 Joint training and the hybrid (read before Wednesday's runs)
- [ ] 10 Export and the runtime (read before Thursday's export)
- [ ] 12 Tech stack and working rules
- [ ] 13 Bugs and known gaps
- [ ] 14 Concept index (the learning path and glossary)

## What to send, in one place

1. Tokens per second from the Mac benchmark and from the Colab benchmark
2. The probe table from each run
3. Any error, with the full output
4. The two politeness checksums
