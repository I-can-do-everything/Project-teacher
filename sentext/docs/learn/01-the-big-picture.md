# 01. The big picture

What you will learn:

- What it means to profile a text dataset, who needs that, and what the finished tool is planned to write
- What a pretrained model is, why this project trains its own models instead, and what that choice costs and buys
- The rule that the whole tool works on simple models first, and that the neural model ships only where it measures better
- How one review sentence travels through the code that exists today, and where the journey stops
- The 5 day schedule and how far the code has come
- What every tracked file in the repository is for

Checked against commit `b35f6d1` of the code repository on 2026-11-29. Paths are relative to the root of that repository. The build plan is `PLAN.md`, one folder above this teaching folder. The status table in section 1 was brought up to date at commit `c2b14c8` on 2026-11-30; the rest of this chapter (the repository map, the commit count) still describes the earlier state.

---

## 1. Where the project stands today

Read this first, because the rest of the chapter mixes two things: what is built and what is planned.

The package is called `sentext`. Its goal is a tool that reads a file of texts (reviews, survey answers, support tickets) and writes a report about them. At commit `b35f6d1` the tool itself does not exist yet. What exists is the first half of the machinery that will train its neural model.

| Part | Status | Where |
|---|---|---|
| Tokenizer: text to token ids | Built, trained, committed | `src/sentext/bpe.py`, `training/bpe_train.py`, `src/sentext/assets/models/tokenizer.json` |
| Transformer encoder: token ids to vectors | Built, not trained yet | `training/encoder.py` |
| Corpus builder: the text the encoder learns from | Built | `training/data.py` |
| Masked language model pretraining | Built, long run not started | `training/pretrain.py` |
| Replaced token detection (second pretraining method) | Built and tested on a CPU. Not yet run on a GPU, long run not started | `training/pretrain.py`, `tests/test_rtd.py` |
| Linear probe: a check that pretraining taught something | Built. Works on checkpoints of either method | `training/probe.py` |
| Colab notebook for the second method's long run | Written. Not yet run on Colab | `notebooks/pretrain_colab.ipynb` |
| Training instructions | Written | `RUNBOOK.md` |
| Lock file, lint, types, tests, CI | Built | `pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml` |
| Readers, writers, pipeline, command line | Built ([chapter 03](03-the-profiler.md)) | `src/sentext/readers.py`, `writers.py`, `pipeline.py`, `cli.py` |
| TF-IDF baseline models | Built and trained; scores in `benchmarks/results.json` ([chapter 02](02-text-as-data-and-the-baseline-models.md)) | `src/sentext/tfidf.py`, `baseline.py`, `training/baselines.py` |
| Quality checks, keywords, themes, trends, HTML report | Built ([chapter 03](03-the-profiler.md)) | `src/sentext/quality.py`, `keywords.py`, `themes.py`, `report.py` |
| Web demo | Built, not hosted ([chapter 11](11-the-web-demo.md)) | `src/sentext/web.py`, `jobs.py`, `Dockerfile` |
| Joint training | Built and smoke tested on a CPU, no real run yet ([chapter 08](08-joint-training-and-the-hybrid.md)) | `training/joint.py` |
| Calibrated sentiment confidence and the `needs_review` column | Built for the baseline's sentiment ([chapter 09](09-benchmarks-and-calibration.md)) | `training/calibrate.py`, `src/sentext/pipeline.py` |
| Tone scores beyond positivity | Planned, not built | |
| Export to ONNX, quantisation, the runtime that runs the encoder | Built and proved on a smoke model ([chapter 10](10-export-and-the-runtime.md)) | `training/export.py`, `src/sentext/encoder.py` |
| The benchmark tables and behaviour checks | Built, with baseline numbers only ([chapter 09](09-benchmarks-and-calibration.md)) | `benchmarks/table.py`, `benchmarks/behaviour.py` |

No trained encoder weights are in the repository. The folder `runs/`, where checkpoints go, is ignored by git (see `.gitignore`).

The history is 18 commits: two from an old prototype (December 2025), then 16 commits of the rebuild. Of those, 11 are dated the evening of 29 November 2026 and 5 are dated the first half hour of 30 November (from `git log`, which shows them in the time zone five hours ahead of UTC). The first rebuild commit, `879987e`, deletes the prototype.

The five newest commits are what changed since the first version of this folder: a test that could not fail was replaced (`866970a`), two comments were corrected to what was measured (`36356f7`), checkpoints and the encoded corpus were tied to their tokenizer and settings (`b18bb3a`), replaced token detection was added (`d331a8f`), and the Colab notebook was added (`b35f6d1`). Chapter 07 ([07-pretraining.md](07-pretraining.md)) teaches all five.

Chapter 13 ([13-bugs-and-known-gaps.md](13-bugs-and-known-gaps.md)) lists the same gaps with ids.

## 2. What profiling a text dataset means and who needs it (CON-001)

### 2.1 The idea

Suppose you have a spreadsheet with 20,000 rows, and one column holds free text: product reviews, answers to "anything else to tell us?", support tickets. You cannot read 20,000 texts. You still need to know what is in there.

Profiling means computing a summary of a dataset before you do anything else with it. For a column of numbers a profile is easy: minimum, maximum, average, how many are missing. For a column of text the useful questions are different:

- Are people happy or unhappy (sentiment), and which feelings show up (emotion)?
- How do they write: polite or blunt, calm or intense (tone)?
- What are they talking about (themes), and how does each theme feel?
- Does any of that change over time (trends)?
- Is the data itself in good shape: empty rows, very short rows, the same text many times, things that look like personal data (data quality)?

A text profiler answers all of those in one pass and puts the answers in one place.

### 2.2 Why it matters here

The users, as `README.md` describes them, are people who have "a CSV of reviews, survey answers or support tickets" and want to understand it on their own machine. Two constraints follow from that, and they shape every later decision:

1. **The data stays local.** Reviews and tickets often contain names, emails and complaints. The plan (`PLAN.md`, section 1) says "Everything runs locally and for free". There is no API key and no upload to a service.
2. **Nothing to download at run time.** `README.md` says "No API key and no model download". The models are planned to ship inside the installed package.

The plan is also plain about what already exists elsewhere. Section 1 says local text reports exist (it names dropoutt for duplicates and personal data, and Evidently for text descriptors), and that what was not found is "a maintained tool that puts sentiment, themes, trends and quality checks in one offline report with no model download". That is the plan's own survey, dated 2026-11-29. It is not verified here.

### 2.3 How this project does it

**Planned, not built.** One command over a CSV or JSONL file is planned to write three things (`PLAN.md`, section 1):

| Output | What it holds | Status |
|---|---|---|
| An enriched CSV | The input rows, plus sentiment, emotions, tone scores and keywords for each row | Planned |
| One HTML report in a single file | Themes with example quotes, sentiment per theme, trends over time, a data quality section | Planned |
| A small demo web app | Upload a file, watch progress, read the report | Planned |

The planned details behind those words, from sections 4 and 5 of the plan:

- Sentiment is one of negative, neutral, positive.
- Emotion is 7 scores, and a text can have more than one.
- Tone is three scores: positivity, intensity, politeness.
- Themes come from grouping similar texts (k-means clustering), each group with a label and example quotes.
- Data quality counts empty rows, short rows, duplicates and patterns that look like personal data.
- Rows the model is unsure about get a `needs_review` flag.

None of that code is in the repository. What the repository states today is the intent, in the package metadata.

`pyproject.toml`:

```toml
[project]
name = "sentext"
version = "0.1.0.dev0"
description = "Profile a text dataset on your own machine: sentiment, emotion, tone, themes and data quality in one report."
```

The version `0.1.0.dev0` and the classifier `Development Status :: 2 - Pre-Alpha` in the same file say the same thing as section 1: this is a start. There is no `[project.scripts]` section, so installing the package today gives you no `sentext` command.

The one piece of the future tool that already lives inside the package is the tokenizer, `src/sentext/bpe.py`, because the installed tool will need it to turn text into token ids. Section 5 follows a sentence through it.

### 2.4 What goes wrong without it

Without a profile, the first look at a text dataset is a sample of rows chosen by scrolling. That misses the rows that are the same complaint pasted again and again, the theme that only started last month, and the empty rows that will break a later step. The other common route is to send every row to a hosted model, which costs money per row and moves private text off the machine. The plan's answer to both is one offline report.

Chapters 02 and 03, which will teach the baseline models and the profiler pipeline, are not written yet, because that code does not exist yet.

## 3. Training everything from scratch (CON-002)

### 3.1 The idea

A model, in this project, is a recipe plus a large table of numbers. The recipe says how to combine the numbers with an input. The numbers, called weights or parameters, start out random. Training is the process of adjusting them, a little at a time, until the outputs are useful. Chapter 04 ([04-neural-network-foundations.md](04-neural-network-foundations.md)) teaches how that adjustment works.

A pretrained model is one where somebody else already did the training, usually on a very large amount of text and a lot of hardware, and published the resulting file of weights. You download the file and reuse it. For most text projects that is the normal starting point, because the downloaded model already "knows the language".

Training from scratch means not doing that. Every number in every model comes from a training run that this repository can repeat: the tokenizer's vocabulary, the encoder's weights, and (planned) the baseline models and the output heads.

### 3.2 Why it matters here

The prototype this project replaces did the usual thing. `README.md` says it "wrapped four pretrained models", and commit `879987e` removed it. The plan gives the reasons for going the other way, and it is just as direct about the price.

**What it costs (planned figures, from `PLAN.md`):**

- Accuracy. Section 1: "it will not match public pretrained models, and the plan does not promise that the encoder beats TF-IDF on every task."
- A real chance that the neural model is no better than word counting. Section 7 reports a TF-IDF baseline measured during the plan's review at macro F1 0.57 on GoEmotions emotion, 0.66 on GoEmotions sentiment, and Spearman 0.64 on STS-B. The estimate for the encoder alone on GoEmotions emotion is 0.52 to 0.60, "which straddles the baseline". The baseline code is not in the repository yet, so those three numbers cannot be reproduced from it today.
- Compute time. Section 2.1 budgets about 27 hours on a MacBook and 3.5 to 7 hours on a free Colab GPU.
- Narrower training data. Section 6 keeps to datasets whose stated licence allows the weights to be shipped under MIT. The plan names what that rules out: no trained intensity score, and sentence vectors learned without labelled sentence pairs.

The plan's benchmark table (section 7) will include a row for a public pretrained model, BERT-base on GoEmotions, as a published number. The plan does not give that number, so it is not stated here.

**What it buys:**

- Size. The encoder has 5,257,216 parameters (`tests/test_encoder.py`, `test_default_model_size`). The plan expects the exported model file to be 5 to 11 MB (section 2.2). The tokenizer file is 491,854 bytes (measured with `ls -l` at this commit).
- A small install. The plan's target is 4 runtime dependencies and about 46 MB installed on Linux (section 3). Today the package has one runtime dependency, numpy.
- Speed. The plan promises nothing here: "Speed is measured, not promised" (section 5). No speed has been measured for the finished tool.
- Ownership. The weights are planned to ship inside the package under the same MIT licence as the code, with no downloader. Every dataset is listed in `DATA.md` with the licence its source states, and pinned to an exact revision in code.

### 3.3 How this project does it

Two short excerpts show "from scratch" in concrete terms: the raw material, and the empty model.

The raw material is public text, pinned so that a rerun reads the same rows.

`training/data.py`:

```python
AMAZON = HubDataset("fancyzhx/amazon_polarity", "9d9c45c18f8c3cf1b23a3c27917b60cbf28f3289")
GO_EMOTIONS = HubDataset(
    "google-research-datasets/go_emotions",
    "add492243ff905527e67aeb8b80c082af02207c3",
    config="simplified",
)
# Evaluation only. Nothing is ever trained on these two.
SST2 = HubDataset("stanfordnlp/sst2", "8d51e7e4887a4caaa95b3fbebbf53c0490b58bbb")
STSB = HubDataset("sentence-transformers/stsb", "ab7a5ac0e35aa22088bdcf23e7fd99b220e53308")
```

Each line names a dataset on the Hugging Face Hub and a 40 character revision, which is the id of one exact version of that dataset. Two are trained on. Two are only ever used to compute a score.

The model is a shape with no knowledge in it until it is trained.

`training/encoder.py`, class `EncoderConfig`:

```python
@dataclass(frozen=True)
class EncoderConfig:
    vocab_size: int = 16_000
    max_length: int = 128
    # Token vectors are narrower than the hidden size and projected up. The
    # embedding table is the biggest single block of weights, so this halves it.
    embedding_size: int = 128
    hidden_size: int = 256
    layers: int = 4
    heads: int = 4
    feed_forward_size: int = 1024
    dropout: float = 0.1
```

Those eight numbers fix the size of the encoder. Chapter 06 ([06-the-transformer-encoder.md](06-the-transformer-encoder.md)) explains each one. Chapter 07 ([07-pretraining.md](07-pretraining.md)) explains how the weights get their values from the corpus.

The steps a from scratch model goes through, with their status:

1. Learn a vocabulary from the corpus. Built and done: chapter 05 ([05-the-tokenizer.md](05-the-tokenizer.md)).
2. Pretrain the encoder on unlabelled text, so it learns the language. Code built for two methods, a masked language model and replaced token detection. Neither long run has started.
3. Train output heads for sentiment, emotion and the rest on labelled data. Planned.
4. Measure against the baseline, export, ship. Planned.

### 3.4 What goes wrong without it

"Without it" here means the ordinary route: download a pretrained model. That gives better accuracy for less work, and for most projects it is the right call. What it takes away is what this project is for: an install with no download step, weights whose training data and licence are listed line by line, and a system small enough to be understood completely.

The risk on the chosen route is the opposite one: spending the compute and ending with a neural model that loses to word counts. The plan does not hide from that. It turns it into a rule, which is the next concept.

## 4. Baseline first (CON-003)

### 4.1 The idea

A baseline is the simplest method that could reasonably work. For text classification the classic one is: count the words in each text, give rare words more weight than common ones (this weighting is called TF-IDF), and fit a linear model on those counts. It trains in seconds on a laptop and is often hard to beat.

"Baseline first" is two promises:

1. The whole tool, from reading a file to writing the report, works end to end on the baseline models before the neural encoder is involved.
2. The encoder replaces the baseline only for the tasks where it measures better. Where it does not, the baseline ships.

### 4.2 Why it matters here

It does three jobs.

- **A working tool early and always.** If the encoder is late, weak or broken, the tool still works. In the plan's list of things that are never cut, "the baseline end to end run" is one (section 2.4).
- **A number to beat.** A score means nothing alone. An encoder at 0.55 next to a baseline at 0.57 has lost, and without the baseline nobody would know. The plan defines winning strictly: the shipped model is trained with three seeds, and "beats the baseline" means the interval around the difference excludes zero (section 7).
- **A fallback at run time.** Planned: if the encoder file or its runtime library is missing, the tool falls back to the baseline and says so (section 4).

### 4.3 How this project does it

**Planned, not built.** There is no baseline code in the repository. `README.md` states the order as the project's status:

> 1. The whole tool working end to end on simple TF-IDF models.
> 2. A small transformer encoder, pretrained here, measured against those models and used only where it does better.

The plan adds that the README will show every row of the benchmark table, including the rows where the encoder loses (section 1), and that the shipped scores may add the baseline's output to the encoder's with one mixing weight (the "hybrid head", section 5).

A fair question: if the rule is baseline first, why is all the code so far on the encoder side? Because the encoder needs a night of training before anything can be measured, and the baseline needs seconds. The schedule (section 6 below) builds the path to the first overnight run first, then the baseline tool while that run trains. The rule is about what the tool depends on and what ships, not about which file was typed first.

The same way of thinking is already in the code at small scale. The linear probe does not trust a falling loss. It compares the pretrained encoder with the same network holding random weights, and prints the score of always guessing the commonest label next to both.

`training/probe.py`, function `run`:

```python
        scores["majority"] = majority_share(list(test_y))
        results[name] = scores
        print(
            f"{name:<24}{scores['majority']:>10.3f}"
            f"{scores['untrained']:>11.3f}{scores['pretrained']:>12.3f}"
        )
        passed = passed and scores["pretrained"] > scores["untrained"] + 0.02
```

The last line is the rule in miniature: pretraining passes only if it beats the cheap alternative by a clear margin (2 points of accuracy) on every task. Chapter 07 covers the probe in full.

### 4.4 What goes wrong without it

Picture the project without the rule. Day 4 arrives, the encoder scores, say, 0.55 on emotion, and there is nothing to compare it with. It ships, the README quotes the number, and nobody knows that counting words would have scored higher at a fraction of the size. Or the encoder's training fails on night 2 and there is no tool at all on day 5. A baseline makes both failures visible and survivable.

Chapter 02 (text as data and the baseline models) is not written yet.

## 5. The running example: one review's journey

Every chapter uses the same sentence:

> The battery lasts all day and the screen is lovely!!

It is a short product review. A person would call it positive, a little excited (two exclamation marks), and about two things: battery and screen. The same sentence, with a full stop, is the first line of the test data in `tests/test_bpe.py`.

Here is how far the code carries it today.

```text
Text: The battery lasts all day and the screen is lovely!!
   |
   v
Step 1. Normalise and split into 12 words
   |
   v
Step 2. Look up token ids: 14 integers
   |
   v
Step 3. Embeddings: 14 vectors of 128 numbers
   |
   v
Step 4. Encoder: 14 vectors of 256 numbers
   |
   v
Step 5. Average: 1 vector of 256 numbers
   :
   v
Planned: heads for sentiment, emotion, tone
   :
   v
Planned: one row of the enriched CSV, counted in the report
```

Solid arrows (`|`) are code that exists. Dotted arrows (`:`) are planned.

### 5.1 Steps 1 and 2: words, then token ids (built)

A model cannot read letters. It needs integers. The tokenizer first cleans and splits the text.

`src/sentext/bpe.py`:

```python
def normalize(text: str) -> str:
    """Fold compatibility characters (full width letters and so on) and lowercase."""
    return unicodedata.normalize("NFKC", text).translate(_CONTROL_TO_SPACE).lower()


def split_words(text: str) -> list[str]:
    """Normalise ``text`` and split it into the words that merges are learned within."""
    return [word[:MAX_WORD_CHARS] for word in _WORD_RE.findall(normalize(text))]
```

`normalize` lowercases, so "The" becomes "the". `split_words` then cuts the text into runs of letters and digits, and makes every punctuation mark a word of its own. So "lovely!!" becomes three words.

Then each word is looked up in the trained vocabulary of 16,000 tokens. You can run this from the repository root after `uv sync`, inside `uv run python`:

```python
from sentext.bpe import Tokenizer, split_words

text = "The battery lasts all day and the screen is lovely!!"
tokenizer = Tokenizer.load("src/sentext/assets/models/tokenizer.json")
print(split_words(text))
ids = tokenizer.encode(text)
print(ids)
print([tokenizer.vocab[i] for i in ids])
```

The output, run at this commit:

```text
['the', 'battery', 'lasts', 'all', 'day', 'and', 'the', 'screen', 'is', 'lovely', '!', '!']
[2, 360, 1801, 5947, 455, 769, 367, 360, 1773, 363, 3739, 5, 5, 3]
['[CLS]', 'the</w>', 'battery</w>', 'lasts</w>', 'all</w>', 'day</w>', 'and</w>', 'the</w>', 'screen</w>', 'is</w>', 'lovely</w>', '!</w>', '!</w>', '[SEP]']
```

Things to see:

- 12 words became 14 ids. The extra two are `2` at the start and `3` at the end. They are special tokens, `[CLS]` and `[SEP]`, that mark where a text begins and ends.
- "the" appears twice and gets the same id, 360, both times. Each "!" is id 5.
- Every word in this sentence is common enough to be a single token. The `</w>` on each one marks the end of a word. A rarer word is cut into pieces: with this vocabulary, "unputdownable" encodes as `un`, `pu`, `t`, `down`, `able</w>` (run the same way).
- The capital T and the exact spacing are gone. Decoding the ids gives back `the battery lasts all day and the screen is lovely ! !`.

Chapter 05 ([05-the-tokenizer.md](05-the-tokenizer.md)) teaches how the vocabulary was learned and how a word is cut into pieces.

### 5.2 Steps 3 to 5: vectors (built, but the weights are random until trained)

An id is only a row number. The encoder swaps each id for a list of numbers (a vector), then lets the 14 vectors exchange information over four layers, so that the vector for "lasts" ends up reflecting that it is a battery that lasts. With the train group installed (`uv sync --group train`), from the repository root:

```python
import torch
from training.encoder import Encoder, EncoderConfig, mean_pool

ids = torch.tensor([[2, 360, 1801, 5947, 455, 769, 367, 360, 1773, 363, 3739, 5, 5, 3]])
mask = torch.ones_like(ids)
encoder = Encoder(EncoderConfig()).eval()
with torch.no_grad():
    print(encoder.embeddings(ids).shape)
    hidden = encoder(ids, mask)
print(hidden.shape, mean_pool(hidden, mask).shape)
```

Output, run at this commit:

```text
torch.Size([1, 14, 128])
torch.Size([1, 14, 256]) torch.Size([1, 256])
```

Read the shapes as: 1 text, 14 tokens, 128 numbers per token after the embedding step; then 256 numbers per token after the encoder; then one vector of 256 numbers for the whole sentence after averaging. Chapter 04 explains shapes, and chapter 06 ([06-the-transformer-encoder.md](06-the-transformer-encoder.md)) explains what happens between them.

**The honest part.** `Encoder(EncoderConfig())` creates the network with random weights. The shapes above are right, and the numbers inside them mean nothing yet. They get meaning from pretraining, where the model sees sentences like this one with some tokens hidden (for instance "the [MASK] lasts all day") and learns to fill them in. That code exists (`training/pretrain.py`, chapter 07), and so does a second method in the same file, in which a small helper network fills the gaps with plausible words and the encoder learns to say which words were swapped. Neither long run has been started, and no trained checkpoint is in the repository.

### 5.3 After that (planned, not built)

Once the rest exists, the plan has the sentence continue like this:

1. The encoder's output feeds small output layers called heads: one for sentiment (negative, neutral, positive), one for 7 emotion scores (section 5 of the plan).
2. Three tone scores are computed: positivity, intensity, politeness. The two exclamation marks are the kind of surface feature the plan lists as an input to those scores.
3. In parallel the baseline looks at the same sentence as word counts, and the shipped score may mix the two.
4. The row is written to the enriched CSV with its new columns and keywords.
5. Across the whole file, the sentence is grouped with similar texts into a theme and counted in the report's charts.

What values the tool will print for this sentence is unknown until it exists. Whether "positive" comes out is exactly what the benchmarks are for.

## 6. The 5 day schedule in brief

All of this is the plan (`PLAN.md`, section 2). Day 1 is Monday 30 November 2026 and day 5 is Friday 4 December. Work started the evening before day 1.

| Day | Planned work | Planned state at the end of the day |
|---|---|---|
| 1 Mon | The path to the first overnight run (skeleton, lock file, CI, tokenizer, corpus, encoder, pretraining loop, probe, runbook). Then readers, writers, pipeline, command line on a stub model, TF-IDF features | Run A is training on the Mac. `profile sample.csv` writes an enriched CSV from a stub model |
| 2 Tue | Replaced token detection and the Colab notebook. Baseline models, quality checks, keywords, themes, trends. Joint training script. A tiny model exported to prove the export chain | Run B is training on Colab. Real predictions from baseline models |
| 3 Wed | HTML report. Tone probes, hybrid head, calibration, quantised export. Web app | Upload a file in the browser and get the report |
| 4 Thu | The real probes, calibration and export. Weights frozen at noon. Encoder wired in. Benchmarks. Dockerfile | Encoder path runs end to end. Benchmark table exists |
| 5 Fri | README with the benchmark table. Sample report published. Demo deployed. Release 0.1.0. Teaching folder completed | Version 0.1.0 released |

**Where the code is against that table.** Everything in the first sentence of day 1 is in the repository at `b35f6d1`. So is the first item of day 2, ahead of the plan: replaced token detection and the Colab notebook. Nothing else is: no readers, writers, pipeline, command line, TF-IDF code or baseline models. And "built" is not "run". Run A is not training on the Mac and run B is not training on Colab. Every number so far comes from a cloud machine with 4 CPU cores and no GPU.

The long training runs are planned for machines with a GPU, each started from one command in `RUNBOOK.md`:

| Run | What | Where | Planned time |
|---|---|---|---|
| A | Masked language model pretraining (built, not yet run on a GPU) | MacBook | About 18 hours over two nights |
| B | Replaced token detection pretraining (built, not yet run on a GPU) | Colab T4 GPU | About 3.5 hours, with an optional second session |
| Joint | Sentiment, emotion and sentence vectors on one encoder (not built) | MacBook | About 1.25 hours for each checkpoint |
| Seeds | Three seeds of the winner and one run without pretraining (not built) | MacBook | About 5 hours |

The plan also sets four checkpoints it calls gates. G0: the model can memorise one batch, a killed and resumed run reproduces the same curve, and accuracy on hidden tokens rises. G1: a probe on the checkpoint beats the same probe on a random encoder. G2: runs stop at fixed times and the winner is chosen on dev scores. G3: weights are frozen at noon on day 4. The tests behind G0 and the probe behind G1 are built (chapter 07). The gates themselves are passed on the real model, which has not been trained yet. G2 and G3 lie further ahead.

If time runs out, the plan cuts in a fixed order (trends first, then near duplicate detection, and so on) and names what is never cut, including the tone profile, the upload cap, HTML escaping and the baseline end to end run (section 2.4).

## 7. A map of the repository

Every tracked file at `b35f6d1`, from `git ls-files`. There are 27.

| File | What it is |
|---|---|
| `.github/workflows/ci.yml` | The checks that run on every push: lint, types and tests on three Python versions, the model tests once, and a vulnerability audit. Chapter 12 |
| `.gitignore` | What git must not track: caches, virtual environments, and the training folders `data/`, `runs/`, `checkpoints/` and any `*.pt` file |
| `.python-version` | One line, `3.13`: the Python version used for development |
| `DATA.md` | Every dataset, what it is used for, the licence its source states, and how test text is kept out of training |
| `LICENSE` | The MIT licence |
| `README.md` | What the tool is for, its status, and the three development commands |
| `RUNBOOK.md` | Step by step commands for building the corpus, measuring speed, pretraining by both methods (the second one on Colab) and probing |
| `notebooks/pretrain_colab.ipynb` | A notebook that runs replaced token detection pretraining on a free Colab GPU and keeps the checkpoints and the encoded corpus on Google Drive. Not yet run on Colab. Chapter 07 |
| `pyproject.toml` | The package's name, version, dependencies and dependency groups, plus the settings for ruff, mypy and pytest. Chapter 12 |
| `src/sentext/__init__.py` | The package's docstring and `__version__ = "0.1.0.dev0"` |
| `src/sentext/assets/models/tokenizer.json` | The trained tokenizer: 16,000 tokens and 15,642 merges (counted by loading it), as one JSON document |
| `src/sentext/bpe.py` | Turns text into token ids with the trained merges. The only real module in the package so far. Chapter 05 |
| `src/sentext/py.typed` | An empty marker file that tells type checkers the package ships type hints |
| `tests/test_bpe.py` | 26 tests of text splitting, the tokenizer, and the fast trainer against the slow one |
| `tests/test_data.py` | 4 tests of the corpus builder: joining review text, the leak filter, the encoded file and its note of which tokenizer made it |
| `tests/test_encoder.py` | 11 tests of the encoder: shapes, parameter count, padding, attention, gradients |
| `tests/test_package.py` | 1 test that the package imports and has a version |
| `tests/test_pretrain.py` | 13 tests of pretraining: batches, masking, the learning rate, memorising, resuming, and what a resume refuses |
| `tests/test_probe.py` | 5 tests of the probe and the sentiment grouping |
| `tests/test_rtd.py` | 15 tests of replaced token detection: the generator's size and the shared table, sampling, what counts as replaced, where gradients go, the F1 score, learning, resuming |
| `training/__init__.py` | Empty. Makes `training` importable, so `python -m training.pretrain` works |
| `training/bpe_train.py` | Learns the tokenizer's merges from a corpus: a fast trainer and a slow reference one. Chapter 05 |
| `training/data.py` | Pinned datasets, the pretraining corpus, the filter that keeps test text out, and encoding the corpus to token ids on disk with a note of which tokenizer made them |
| `training/encoder.py` | The transformer encoder, the averaging function `mean_pool`, and the head used in pretraining. Chapter 06 |
| `training/pretrain.py` | Pretraining by two methods, a masked language model and replaced token detection: batches, masking, both models, the training loop, checkpoints, a speed benchmark. Chapters 04 and 07 |
| `training/probe.py` | The check that a pretrained encoder beats an untrained one on two small tasks. Chapter 07 |
| `uv.lock` | The exact version and file hashes of every package the project installs. Chapter 12 |

The test counts are from `pytest --collect-only` at this commit, with the train group installed: 75 in total.

Two things about the layout matter for every later chapter:

- `src/sentext/` is the package: what a user will install. `training/` is everything needed to produce the models, and is never installed. Code in `training/` imports from the package (four of its five modules import `sentext.bpe`; `training/encoder.py` needs only PyTorch). The package imports nothing from `training/`. Chapter 12 ([12-tech-stack-and-working-rules.md](12-tech-stack-and-working-rules.md)) explains why.
- The planned modules will sit next to `bpe.py` in the package, one per job. From `PLAN.md`, section 4 (planned layout, only `bpe.py` exists):

```text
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
```

## 8. Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` (sections 1 and 5) gives the encoder 5,256,704 parameters. The code has 5,257,216: `test_default_model_size` in `tests/test_encoder.py` asserts that number and its comment lists the parts, the last being 512 for the final normalisation layer. 5,257,216 is what runs.

> **Docs and code differ.** `PLAN.md` (sections 2.2 and 5) expects a pretraining corpus of about 250 to 300 million tokens, roughly 1.2 GB of text and about 600 MB of token ids, drawn from product reviews plus the unlabelled text of each task's training split. `RUNBOOK.md` records what the builder produces: 3,642,325 documents and 367,018,284 tokens, 1.6 GB of text and 0.7 GB of token ids. The code (`corpus_texts` in `training/data.py`) reads two sources only, the GoEmotions training split and the Amazon polarity training split. `DATA.md` says more datasets are added as their loaders land.

> **Docs and code differ.** `PLAN.md` says the code lives in the `TextSense` repository. `README.md`, `RUNBOOK.md` and `pyproject.toml` use the address `github.com/I-can-do-everything/SenText`. Which name the hosted repository carries now is not verified here.

> **Docs and code differ.** `PLAN.md` (day 1 and section 6) describes a corpus builder "with checksums" and dataset checks with "checksums recorded". The code pins each dataset to a revision id and its `check` command prints each dataset's size and first row. No checksum of dataset files is computed or stored.

> **Docs and code differ.** The plan's file tree lists `probes.py` under `training/`. The file that exists is `training/probe.py`, and it holds the pretraining check only.

> **Docs and code differ.** `PLAN.md` (section 2.2) has the tokenizer made on day 1. It is already in the repository, added by commit `c594e9e` on 29 November.

> **Docs and code differ.** `PLAN.md` (section 2) puts replaced token detection and the Colab notebook on the morning of day 2. Both are in the repository by commit `b35f6d1`, dated the first half hour of day 1. The plan's "Run B is training on Colab" is a different matter: the notebook has not been run.

> **Docs and code differ.** `PLAN.md` (section 9) places this teaching folder at `textsense/docs/learn/`. It is at `sentext/docs/learn/`.

One figure could not be reconciled and is left as not verified: the plan expects the exported model to be about 10.5 MB when it is not quantised to 8 bit integers. 5,257,216 parameters stored as 32 bit floats take about 21 MB (4 bytes each). The plan does not say what format gives 10.5 MB. The export code does not exist yet, so there is nothing to measure.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-001 | What profiling a text dataset means and who needs it | [Section 2](#2-what-profiling-a-text-dataset-means-and-who-needs-it-con-001) |
| CON-002 | Training everything from scratch | [Section 3](#3-training-everything-from-scratch-con-002) |
| CON-003 | Baseline first | [Section 4](#4-baseline-first-con-003) |

The full list of concepts across all chapters is in [14-concept-index.md](14-concept-index.md).

## Check your understanding

1. Someone installs `sentext` from commit `b35f6d1` and wants a report on their CSV of reviews. What happens, and which line of which file tells you so?
2. The plan estimates the encoder alone at 0.52 to 0.60 on GoEmotions emotion and reports the TF-IDF baseline at 0.57. Under the project's rule, what ships for emotion if the encoder measures 0.58 with an interval that includes the baseline's score?
3. The running example has 12 words and becomes 14 token ids. Where do the two extra ids come from, and why does "the" get the same id twice?
4. `Encoder(EncoderConfig())` turns the running example into a tensor of shape (1, 14, 256). Why is that tensor useless for deciding whether the review is positive, and what has to happen first?
5. Why does the repository contain an encoder and a pretraining loop but no baseline model, when the rule is "baseline first"?
6. Give two things the project gives up by not downloading a pretrained model, and two things it gains. Where does the plan say each?

<details>
<summary>Answers</summary>

1. Nothing useful: there is no command to run. `pyproject.toml` has no `[project.scripts]` section, and the package holds only `src/sentext/bpe.py` and `src/sentext/__init__.py` as code. The readers, pipeline and report are planned (section 1 of this chapter, GAP-001 in chapter 13).
2. The baseline ships. "Beats the baseline" means the interval excludes zero (`PLAN.md`, section 7), and "the encoder ships only where it wins" (section 1). A higher average that is inside the noise is not a win.
3. `Tokenizer.encode` in `src/sentext/bpe.py` adds `[CLS]` (id 2) at the start and `[SEP]` (id 3) at the end. A token id is a row number in the vocabulary, so the same token always has the same id: "the" is 360 both times. Position is added later, inside the encoder (chapter 06).
4. The weights are random at creation, so the 256 numbers per token carry no knowledge. Pretraining (`training/pretrain.py`, chapter 07) has to run first, and after that a head has to be trained on labelled data, which is planned and not built.
5. The rule is about what the tool depends on and what ships. The encoder needs an overnight training run before it can be measured, so the plan's day 1 builds the path to that run first and the baseline tool while it trains (`PLAN.md`, section 2). Baseline code is planned for days 1 and 2.
6. Gives up: accuracy ("it will not match public pretrained models", section 1), and about 27 Mac hours plus 3.5 to 7 Colab hours of compute (section 2.1); also a trained intensity score and supervised sentence pairs (section 6). Gains: a small model (5 to 11 MB expected, section 2.2) with no download step, and weights that can ship under MIT because every training dataset is on the strict list (section 6, `DATA.md`).

</details>
