# sentext: 5 day build plan

Status: approved on 2026-11-29, build started the same evening. The
package is called `sentext`; the code lives in the `TextSense`
repository, which is public. This plan merges four reviews (ML and
compute, data and licences, architecture and stack, product), a fifth
review of the merged plan, and facts checked on 2026-11-29.

## 1. What ships in 5 days

A profiler for text data. One command over a CSV or JSONL file writes:

- an enriched CSV: sentiment, emotions, tone scores and keywords per row
- one self-contained HTML report: themes with example quotes, sentiment
  per theme, trends over time, and a data quality section
- a small demo web app: upload a file, watch progress, read the report

Everything runs locally and for free. Every model is trained in this
repository: the TF-IDF baselines, a BPE tokenizer, and a 5.26 million
parameter transformer encoder that is pretrained here two different ways.

What it is not: it will not match public pretrained models, and the plan
does not promise that the encoder beats TF-IDF on every task. The rule is
"the encoder ships only where it wins", and the README shows every row.

Honest positioning: local text reports already exist (dropoutt covers
duplicates and personal data, Evidently has text descriptors). What was
not found is a maintained tool that puts sentiment, themes, trends and
quality checks in one offline report with no model download.

## 2. Schedule

Day 1 is Monday 30 November 2026, day 5 is Friday 4 December. About 50
commits, 8 to 12 a day, at uneven gaps between about 09:00 and 23:30
Pakistan time. Each commit is made when its work is finished.

Code is always written and rehearsed the day before the run that needs
it. Times are Pakistan time.

| Day | Built, in this order | Working at the end of the day |
|---|---|---|
| 1 Mon | By about 17:00, the path to the first overnight run: prototype removed, `.gitignore` fixed, package skeleton, lock file, CI; BPE trainer and encoder; corpus builder with checksums; the transformer; masked language model loop with its tests; linear probe script; `RUNBOOK.md`. After that: readers, writers, pipeline, CLI on a stub model, TF-IDF featuriser | Run A is training on the Mac. `profile sample.csv` writes an enriched CSV from a stub model |
| 2 Tue | Morning: replaced token detection on top of the masked language model, and the Colab notebook. Then baseline models, quality checks, keywords, themes, trends. Joint training script with a 10 minute smoke run. A tiny random weight model exported to ONNX and run, to prove the export chain | Run B is training on Colab. Real predictions from baseline models trained here |
| 3 Wed | Morning: HTML report. Afternoon: tone probes, hybrid head, calibration, quantised export and its gate, all rehearsed on the first joint checkpoint. Web app: upload, job, progress, limits, cleanup | Upload a file in the browser and get the report. Every day 4 script has run once |
| 4 Thu | Morning: the real probes, calibration and export. Weights frozen at noon. Encoder wired in behind `--backend`. Benchmark script and results. Behaviour tests. Dockerfile | Encoder path runs end to end. Benchmark table exists |
| 5 Fri | README with the benchmark table. Sample report on GitHub Pages. Demo deployed. Release workflow, tag 0.1.0. Teaching folder completed | Version 0.1.0 released |

### 2.1 Training runs

The cloud session has no GPU. It does run everything that fits on a CPU:
the dataset checks, the leak test, baseline training, and the smoke tests
of every training script on a tiny model. The long runs happen on the
MacBook and Colab, each from one command in `RUNBOOK.md`.

| When | Run | Where | Time |
|---|---|---|---|
| Day 1, about 17:00 to 19:30 | Build the corpus, train the tokenizer, 200 step speed test, gate G0 | Mac | 2 to 3 hours |
| Night 1 and night 2 | Run A: masked language model, frozen day 3 09:00 | Mac | about 18 hours |
| Day 2 afternoon or evening | Run B: replaced token detection, one session | Colab T4 | about 3.5 hours |
| Day 3 morning, optional | Run B, second session, frozen day 3 13:00 | Colab T4 | up to 3.5 hours |
| Day 3, 09:30 and 13:30 | Joint training on checkpoint A, then on B | Mac | about 1.25 hours each |
| Night 3 | Three seeds of the winning model, one no pretraining run | Mac | about 5 hours |
| Day 4 morning | Tone probes, calibration, export | Mac CPU | about 30 minutes |

Totals: 3.5 to 7 Colab hours and about 27 Mac hours. All speeds are
estimates until the day 1 speed test (planning numbers: 70,000 tokens a
second on the T4, 20,000 on the Mac). If Colab gives no GPU, run B is
dropped and the project ships on run A.

`RUNBOOK.md` is written on day 1 and holds every command: keeping the Mac
awake with `caffeinate`, the fallback setting for operations the Mac GPU
does not support, mounting Google Drive in Colab, and resuming after a
disconnect.

### 2.2 Where each file lives

| File | Made on | Kept in | How it moves |
|---|---|---|---|
| Tokenizer (`tokenizer.json`, under 1 MB) | Mac, day 1 | git | Committed to `main` from the Mac |
| Corpus (about 600 MB of token ids) | Mac and Colab | local disk, never git | Each machine builds its own copy with the same seeded script |
| Run A checkpoints | Mac | local disk | Stay on the Mac |
| Run B checkpoints (about 60 MB) | Colab | Google Drive | Downloaded to the Mac once, on day 3 |
| Metrics (`benchmarks/results.json`, loss logs) | Mac | git | Committed from the Mac |
| Exported model (5 to 11 MB) | Mac, day 4 | git, inside the package | Committed once |

Colab needs to clone the repository. That is one line if the repository
is public, and needs a GitHub token saved in Colab's secrets if it is
private.

### 2.3 Gates

- G0, day 1: one batch can be memorised, a kill and resume reproduces the
  loss curve, masked token accuracy rises in a 2,000 step run.
- G1, day 2 morning for run A, after the first session for run B: a
  linear probe on the checkpoint beats the same probe on a randomly
  initialised encoder. If not, there is a bug.
- G2, day 3: run A stops at 09:00, run B at 13:00. The winner is chosen
  on dev scores after joint training.
- G3, day 4 noon: weights frozen. Only calibration and export after.

### 2.4 Cut order if time runs out

1. Trends over time
2. Near duplicate detection (exact duplicates stay)
3. JSONL output and text folder input
4. int8 quantisation (ship float)
5. The hosted demo (the local `serve` command, Dockerfile and static sample report stay)
6. Publishing to PyPI (the wheel is attached to a GitHub release)

Never cut: the tone profile, the upload cap, HTML escaping, the CSV
formula sanitiser, temp file cleanup, the hashed lock and its CI checks,
the baseline end to end run.

## 3. Stack

Python 3.13 for development, because Colab runs 3.13 (with torch 2.14.1).
Supported range 3.12 to 3.14. Training code must run on torch 2.14 and
2.15.

Every name was checked with slopsquatting-guard. All came back OK except
uvicorn 0.55.0 (REVIEW, one day old), so 0.54.0 is used until it ages.
`pyproject.toml` holds ranges; `uv.lock` holds exact versions and hashes.

| Group | Packages | Notes |
|---|---|---|
| Runtime | numpy, onnxruntime, jinja2, rich | 4 dependencies, about 46 MB installed on Linux |
| Web extra | fastapi, uvicorn | Upload goes as the raw request body, so no multipart package |
| Training group | torch, scikit-learn, datasets, matplotlib, onnx, onnxscript | A dependency group, never published in the wheel |
| Dev group | pytest, ruff, mypy, httpx2, pip-audit | httpx2 is what the current FastAPI test client imports |
| Tooling | uv, hatchling | |

Dropped after review: pandas (standard library `csv` and `json`), typer
(argparse), pydantic as a direct dependency (dataclasses), scikit-learn at
runtime (k-means is about 40 lines of numpy), python-multipart, httpx.

Latest versions on 2026-11-29: numpy 2.5.5, onnxruntime 1.32.0, jinja2
3.1.6, rich 15.0.0, fastapi 0.165.0, torch 2.15.0, scikit-learn 1.9.1,
datasets 5.2.0, matplotlib 3.11.2, onnx 1.23.2, onnxscript 0.7.2, pytest
9.2.0, ruff 0.17.6, mypy 2.4.1, httpx2 2.16.2, pip-audit 2.10.1, uv
0.13.10, hatchling 1.33.0.

Supply chain rules: CI installs with `uv sync --locked`, audits the lock
with slopsquatting-guard and pip-audit, and pins every GitHub Action to a
commit hash.

## 4. Architecture

Flat layout, one module per job.

```
src/sentext/
  schema.py     Config, Predictions, Report, Progress (dataclasses)
  readers.py    CSV, JSONL; column sniffing; batches
  writers.py    enriched CSV; formula sanitiser
  tfidf.py      tokenise, n-grams, TF-IDF in numpy
  bpe.py        BPE encoder with a capped word cache
  baseline.py   loads .npz weights, predicts in numpy
  encoder.py    ONNX session, batches bucketed by length
  models.py     backend choice, manifest, checksum check
  quality.py    empty, short, duplicate, personal data pattern counts
  keywords.py   TF-IDF keywords
  themes.py     k-means in numpy, labels, example quotes
  pipeline.py   two streaming passes, aggregates, trends
  report.py     Report to HTML
  cli.py        profile, text, serve, info
  web.py        FastAPI app
  jobs.py       one worker thread, in-memory job state, cleanup
  assets/       report template, demo page, sample.csv, models/
training/
  data.py, bpe_train.py, baselines.py, encoder.py,
  pretrain.py, joint.py, probes.py, export.py
benchmarks/     run.py, results.json
notebooks/      pretrain_colab.ipynb
tests/
Dockerfile
```

Rules:

- `training/` imports the package. The package never imports torch,
  scikit-learn or anything in `training/`. A lint rule and a test enforce
  it.
- One tokenizer and one TF-IDF featuriser, used by both training and the
  installed tool, so they cannot drift apart.
- Model files ship inside the wheel with a sha256 manifest. No pickles,
  no downloader.
- If onnxruntime or the encoder file is missing, the tool falls back to
  the baseline and says so.

## 5. Models

**Baselines.** TF-IDF plus logistic regression (ridge for scores),
stored as `.npz` arrays and a vocabulary file. Each prediction can show
its top contributing words.

**Tokenizer.** BPE written here, vocabulary 16,000, lowercased, with a
base alphabet that keeps common emoji. The fast trainer is tested against
a slow, obviously correct one on a small corpus.

**Encoder.** 4 layers, hidden size 256, 4 heads, feed forward 1024,
embedding size 128, max length 128. 5,256,704 parameters.

**Pretraining, two tracks.** About 250 to 300 million tokens of text
(roughly 1.2 GB): product reviews, plus the unlabelled text of each
task's training split (Reddit comments, requests, short sentences).

- Run A, masked language model: the safe run, on the Mac.
- Run B, replaced token detection: the generator is the same masked
  language model at a quarter of the width (hidden 64), token and
  position embeddings shared, discriminator loss weighted 50. Tests cover
  the known silent bugs: sampling (not argmax) in float32, no gradient
  from discriminator to generator, a sampled token equal to the original
  counts as original, the softmax computed only at masked positions.
  Logged metric is F1 on replaced tokens, not accuracy.

Both use AdamW, peak learning rate 5e-4, about 3,000 warmup steps, batch
128, and a schedule sized to a step count that will certainly finish.
Half the batches are full windows and half are single short texts with
the start and end tokens, so pretraining looks like real input.

**Joint training.** One loop trains three things on the shared encoder,
so one stage does not overwrite another:

- contrastive sentence embeddings: dropout positives only (the same
  text passed twice), temperature 0.05, batch 256, duplicates removed
- sentiment: negative, neutral, positive, from the GoEmotions sentiment
  grouping, DynaSent round 2 and review polarity data
- emotion: 7 sigmoid outputs (multi label), thresholds tuned on dev

Equal loss weights. One ONNX file returns every head and the embedding.

**Hybrid head.** The shipped sentiment and emotion scores add the TF-IDF
model's logits to the encoder's with one mixing weight fitted on dev.
The benchmark shows "encoder alone" and "shipped" as separate rows.

**Tone profile.** Three scores, never cut:

| Score | Trained on | Ships when |
|---|---|---|
| Positivity | Derived from sentiment | Correlation with EmoBank valence is at least 0.50 |
| Intensity | Derived from the emotion scores and surface features, no training labels | Correlation with EmoBank arousal is at least 0.35 |
| Politeness | ConvoKit corpora | Accuracy on held out requests is at least 72% |

Each score also has to order at least 80% of its hand written minimal
pairs correctly ("Give me the file." against "Could you please send the
file?"). Politeness is produced by whichever model wins on held out labels: the
TF-IDF baseline, or a ridge probe on the frozen embedding plus about ten
surface features (capital ratio, exclamation marks, elongated words,
contractions, length). EmoBank is used only to check positivity and
intensity, never to train them. A score that misses its bar is
still shown, labelled experimental, with its measured number. Scores are
displayed as percentiles. Formality is out of the first release because
its dataset's origin could not be confirmed.

**Calibration.** A calibration split is carved from train before
training. Temperature for sentiment, one per class for emotion, fitted on
the quantised model. Rows under a confidence threshold get a
`needs_review` flag.

**Export.** ONNX with dynamic axes, int8 dynamic quantisation. int8
ships only if the drop is at most 1 point on each classification metric
and 2 on similarity; otherwise float. Expected size: about 5 to 6 MB
int8, about 10.5 MB otherwise. Speed is measured, not promised.

## 6. Data

The strict list: nothing ShareAlike or non-commercial goes into the
weights, so the weights can ship under MIT with the code. Licence tags
were read from the Hugging Face Hub API or the source repository on
2026-11-29. A tag is the uploader's statement, not a legal opinion.

| Use | Dataset | Licence as stated | Role |
|---|---|---|---|
| Pretraining, sentiment | `fancyzhx/amazon_polarity` | Apache 2.0 (tag) | train |
| Emotion, sentiment | `google-research-datasets/go_emotions` | Apache 2.0 | train, test |
| Neutral sentiment | DynaSent round 2 (GitHub) | CC BY 4.0 | train, test |
| Politeness | ConvoKit politeness corpora | CC BY 4.0 | train, test |
| Positivity and intensity check | EmoBank (GitHub) | CC BY-SA 4.0 | evaluate only |
| Sentiment check | `stanfordnlp/sst2` | unknown | evaluate only |
| Similarity check | `sentence-transformers/stsb` | none stated | evaluate only |

Evaluate only means the data is read to compute a score and is never
trained on or redistributed. The two CC BY sets need a credit line in the
README.

Not used for training: Wikipedia, SNLI and EmoBank (ShareAlike), Yelp
data (including DynaSent round 1), Amazon Reviews 2023, GYAFC, Financial
PhraseBank, IMDB.

What the strict list costs: no trained intensity score (it is derived
instead), and sentence embeddings without supervised pairs, so themes use
whichever vectors cluster better, TF-IDF or the encoder's.

One caveat remains: the Apache 2.0 tag on the Amazon polarity set was put
there by its uploader, not by Amazon. The final licence check on day 5
looks at this again. This is not legal advice.

The cloud session downloads and checks every Hub dataset on day 1 (a 10
row load of each, checksums recorded), and a test keeps dev and test text
out of the pretraining corpus. The politeness corpus host has an expired
certificate, so those two zips are fetched on the Mac and checked against
a recorded sha256.

## 7. Measurement

Fixed dev and test sets. The shipped model is trained with three seeds
and reported as a mean with an interval; other rows are single runs and
are labelled so. "Beats the baseline" means the interval excludes zero.

| Row | Source |
|---|---|
| TF-IDF baseline | measured here |
| Encoder, no pretraining | measured here, one run |
| Encoder, masked language model | measured here |
| Encoder, replaced token detection | measured here |
| Shipped hybrid | measured here, three seeds |
| BERT-base on GoEmotions | published number, cited |

Test sets: GoEmotions test for emotion and sentiment, Amazon polarity
test for review sentiment, EmoBank and a ConvoKit held out split for tone,
STS-B test for similarity. SST-2 is used only as a cross domain check,
since nothing is trained on it.

Measured so far, in review: the TF-IDF baseline scores macro F1 0.57 on
GoEmotions emotion, 0.66 on GoEmotions sentiment, and Spearman 0.64 on
STS-B. The estimate for the encoder alone is 0.52 to 0.60 on GoEmotions
emotion, which straddles the baseline. The table also reports model
size, install size and rows per second.

A behaviour test set of about 50 minimal pairs (negation, intensifiers,
politeness, capitals) runs in CI against the exported model.

## 8. Demo and hosting, all free

- Always on: CI builds the report for `sample.csv` and publishes it on
  GitHub Pages. The sample is 200 short synthetic reviews written for the
  project. Free GitHub Pages needs the repository to be public.
- Live demo: Render free web service from the Dockerfile. It sleeps after
  15 minutes without traffic. Its free instance is small (512 MB of RAM
  is the commonly quoted figure, not confirmed), so the hosted demo
  defaults to the baseline models, limits the encoder to about 500 rows,
  and puts a "Try the sample" button first.
- Hugging Face Spaces is out: its docs now say a Docker Space needs a
  paid plan.
- Training on the Mac and free Colab. Kaggle notebooks are a free
  backup if Colab refuses a GPU.
- Releases on GitHub. PyPI publishing is free and uses trusted
  publishing, with no token stored.

The web app: `POST /jobs` with the file as the request body, `GET
/jobs/{id}` for progress, `GET /jobs/{id}/report` and `/csv`. One worker
thread, size cap, files deleted after the report, the report shown in a
sandboxed frame with no scripts.

## 9. Teaching folder

`textsense/docs/learn/` in the Project-teacher repository, same layout
as `halal-trader/`. A chapter is written the day its code lands, checked
with `check.py`, and stamped with the TextSense commit it describes.

Concept order (each level needs the ones before it):

1. Text as data: tokens, vocabulary, TF-IDF, cosine similarity
2. Classical learning: logistic regression, cross entropy, splits, macro F1, why a baseline comes first
3. Clustering: k-means and labelling a cluster
4. Neural basics: tensors, gradients, AdamW, warmup, dropout, padding and masks
5. Subword tokenization: byte pair encoding
6. Embeddings: token and position vectors
7. Attention: scaled dot product, heads, the mask
8. The transformer block: residuals, layer normalisation, feed forward, pooling
9. Self supervised pretraining: masked language modelling, then replaced token detection
10. Contrastive learning: positive and negative pairs, the InfoNCE loss, temperature
11. Multi task learning: shared encoder, multi label heads, probes on a frozen model
12. Trusting the numbers: calibration, seeds and intervals, ablations, leakage
13. Deployment: ONNX, quantisation, measuring speed

| # | Chapter | Day |
|---|---|---|
| 01 | The big picture and one file's journey | 1 |
| 02 | Text as data and the baseline models | 1 to 2 |
| 03 | The profiler: pipeline, quality checks, themes, report | 2 to 3 |
| 04 | Neural network foundations | 2 |
| 05 | The tokenizer | 2 |
| 06 | The transformer encoder | 2 |
| 07 | Pretraining two ways | 3 |
| 08 | Embeddings, heads and the tone profile | 4 |
| 09 | Benchmarks, calibration and what they show | 4 to 5 |
| 10 | Export and fast inference | 4 |
| 11 | The web demo and how it is hosted | 3 to 5 |
| 12 | Tech stack and working rules | 1, updated daily |
| 13 | Bugs and known gaps | every day |
| 14 | Concept index and glossary | every day |

## 10. Working rules

- Commits are authored as the repository owner, pushed to `main` only,
  with short plain messages and no tool attribution.
- Dates are never edited.
- Bugs that happen are fixed in their own commits and written up in
  chapter 13 with the commit and the evidence.
- No em or en dashes anywhere in the repository.

## 11. Decisions made

1. Name: `sentext` (free on PyPI on 2026-11-29; `textsense` and
   `semantext` were taken).
2. Datasets: the strict list in section 6.
3. The repository is public from the start.
4. Work started on the evening of Sunday 29 November. Day 1 is Monday 30
   November.
