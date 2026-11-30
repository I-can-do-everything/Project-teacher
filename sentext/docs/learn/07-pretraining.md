# 07. Pretraining

What you will learn:

- How a model can learn a language from plain text with no labels, by filling in hidden words
- How the training text is collected, pinned, cleaned of benchmark text and stored as one flat array of numbers, with a note of which tokenizer produced it
- Why a batch here is a pure function of the step number, how tokens are hidden (15%, then 80/10/10), and why the loss is computed only where something was hidden
- What a checkpoint must hold so that a stopped run continues exactly as if it had never stopped, and which changed settings a resume refuses
- How to measure speed first and size the run to the time you have
- How a linear probe and an untrained twin tell you whether pretraining taught anything useful
- The second method, replaced token detection: a small network writes plausible wrong tokens, and the encoder learns to say, for every token, whether it is the original
- Why its guesses are drawn at random, why its two losses are kept apart, why it is scored with F1 and not accuracy, why its learning test uses a different toy corpus and random replacements, and what that test leaves unproved

Before this, read: [chapter 04](04-neural-network-foundations.md) (loss, gradients, AdamW, warmup, dropout, mixed precision), [chapter 05](05-the-tokenizer.md) (how text becomes token ids, and the five special tokens), [chapter 06](06-the-transformer-encoder.md) (the encoder and the masked token head that are trained here).

Where the numbers come from. Three kinds of number appear in this chapter, and each is marked:

- **Build session numbers.** Measured when the code was written, on a 4 vCPU cloud machine with no GPU. They live in `runs/smoke/`, `runs/smoke_rtd/` and `data/` on that machine (all ignored by git), and the document counts are repeated in `DATA.md` and `RUNBOOK.md`. A few are quoted from commit messages, and the text says which.
- **Checked for this chapter.** Small read only snippets run on the same machine against `data/`, `runs/smoke/last.pt` and `runs/smoke_rtd/last.pt`. Sections 1 to 10 were first checked at commit 0c7b942. Everything the later commits changed, and all of sections 11 to 16, was checked at commit b35f6d1. What commit f9a945b changed (evaluation in section 8, the sampling comment and its test in section 12, the learning test in section 15) was checked again at f9a945b. The text says what was run.
- **Arithmetic.** Derived on the page from the numbers above.

No number from a GPU or from the Mac exists yet.

Two pretraining methods are taught here. Sections 1 to 10 use the first, the masked language model, to teach everything the two share: the corpus, the batches, the masking, the checkpoints, the speed test and the probe. Sections 11 to 15 teach the second, replaced token detection, which reuses all of that. Section 16 is about running it on Colab.

---

## 1. Self supervised learning and the masked language model (CON-040)

### 1.1 The idea

Most machine learning needs an answer key. To learn sentiment you need reviews that somebody marked positive or negative. Answer keys are expensive, and there is far more plain text in the world than marked text.

Self supervised learning makes the answer key out of the text itself. You hide part of the input and ask the model to produce the part you hid. Nobody has to label anything, because you already know what you hid.

The exercise used here is the school fill in the blank test. Take the running example of this chapter, a sentence that is also the first line of the toy corpus in the project's data tests:

```text
text      The battery lasts all day.
tokens    [CLS]  the  battery  lasts  all  day  .  [SEP]
ids       2      360  1801     5947   455  769  18 3
```

(Checked for this chapter by encoding the sentence with the shipped tokenizer, `src/sentext/assets/models/tokenizer.json`.)

Hide one token and ask for it back:

```text
input     [CLS]  the  battery  [MASK]  all  day  .  [SEP]
answer                         lasts
```

To answer "lasts" the model has to use the words around the gap. "battery" before it and "all day" after it make "lasts" likely and "tastes" unlikely. Do this hundreds of millions of times on real text and the encoder is pushed to build, for every token, a vector that carries what the token means in its sentence. That is the whole point: the fill in the blank score itself is thrown away later, the encoder that learned to do it is kept.

This kind of training is called a **masked language model**, often shortened to MLM. Training on it before the real tasks is called **pretraining**.

How the score is kept. For each hidden position the model outputs one number per token in the vocabulary (16,000 of them, see [chapter 05](05-the-tokenizer.md)). The loss is cross entropy, explained in [chapter 04](04-neural-network-foundations.md): the negative logarithm of the probability the model gave to the right token. A model that knows nothing spreads its belief evenly, gives each token probability 1/16000, and scores

```text
loss = -ln(1 / 16000) = ln(16000) = 9.68
```

That number is your reference point. A loss near 9.68 means "guessing". Checked for this chapter: a freshly initialised model on the step 0 batch of the real corpus (batch size 32, seed 0) gave a loss of 9.70.

### 1.2 Why it matters here

sentext has one rule that shapes everything: every model it ships is trained in its own repository ([chapter 01](01-the-big-picture.md)). It may not download an encoder that somebody else pretrained.

So the small encoder from [chapter 06](06-the-transformer-encoder.md) starts with random weights. If it met the labelled tasks in that state it would have to learn English and the task at the same time, from labels alone. Pretraining splits the job: first learn the language from 367 million tokens of unlabelled text, then learn the tasks.

Three honest limits:

- Whether pretraining improves the final benchmark scores is not measured yet. The first evidence is the probe in [section 10](#10-the-linear-probe-and-the-untrained-baseline-con-049).
- The later stage that trains the task heads on top of this encoder is planned and not built at this commit.
- There are two ways to pretrain in this repository, and which of them gives the better encoder is not known. Neither has had its long run.

### 1.3 How this project does it

The whole chapter is one pipeline. Each arrow is one command from `RUNBOOK.md`:

```text
Hub datasets, pinned to exact revisions            (section 2)
        |
        |  python -m training.data corpus          drop benchmark text, repeats, tiny lines (section 3)
        v
data/corpus.txt                                    one document per line
        |
        |  python -m training.data encode          token ids, [SEP] after each document (section 4)
        v
data/corpus.bin + data/corpus.offsets.npy          plus data/corpus.meta.json, which names the tokenizer
        |
        |  python -m training.pretrain train       batch(step) -> hide tokens -> model -> loss
        v     --objective mlm (or rtd)             (sections 5 to 9, and 11 to 15 for rtd)
runs/mlm/last.pt + runs/mlm/log.jsonl              (runs/rtd/ for the second method)
        |
        |  python -m training.probe                frozen encoder, linear classifier (section 10)
        v
runs/mlm/probe_step<N>.json                        PASS or FAIL
```

`--objective` picks the method. It defaults to `mlm`, the masked language model. The run folder defaults to `runs/` followed by the objective's name, so the two methods never write into each other's folder.

Three files hold the code: `training/data.py` (datasets and corpus), `training/pretrain.py` (the training loop) and `training/probe.py` (the check).

One training step is the method `Trainer.train_step` in `training/pretrain.py`. [Chapter 04](04-neural-network-foundations.md) opens with that method and walks through its mechanics (gradients, clipping, the optimizer, the scaler). Here is the same step in this chapter's terms:

1. `_prepare(self.step, Corpus.TRAIN)` builds the batch for this step number and hides tokens in it. It returns four tensors of the same shape: `corrupted` (what the model sees), `mask` (1 for a real token, 0 for padding), `chosen` (True where a token was hidden) and `ids` (the original tokens, which are the answer key). Sections 5 and 6 cover it.
2. The model runs on the corrupted input and returns the loss at the chosen positions. Section 7 covers it.
3. The gradients are computed and clipped, the optimizer changes the weights, the scheduler moves the learning rate along its plan, and `self.step` goes up by one.
4. `metrics["tokens"]` counts the real tokens in the batch (padding excluded, `[CLS]` and `[SEP]` included). The log divides it by time to print tokens per second.

Around that step, `Trainer.run` does the housekeeping: every 50 steps it prints one line and appends it to `log.jsonl`, every 1,000 steps that line also carries the validation numbers, every 500 steps it writes a checkpoint (section 8), and it stops with an error if the loss is ever not a finite number. The log line holds every number the model reports, averaged over the steps since the last line. For the masked language model that is `loss` and `masked_accuracy`. The second method reports more ([section 14](#14-measuring-a-detector-precision-recall-and-f1-con-063)).

The same `train_step` serves both methods. `Trainer.__init__` asks `build_model` for the model, and that function returns a `MaskedLanguageModel` for `mlm`, a `ReplacedTokenDetector` for `rtd`, and raises an error for any other name. Both models take the same four tensors and return a loss and a dictionary of numbers, so nothing else in the trainer needs to know which one it holds.

### 1.4 Where the settings from chapter 04 are set

[Chapter 04](04-neural-network-foundations.md) explains what each of these does. This is where each one lives.

`training/pretrain.py`, class `TrainConfig`:

```python
@dataclass(frozen=True)
class TrainConfig:
    steps: int = 100_000
    batch_size: int = 128
    learning_rate: float = 5e-4
    warmup_steps: int = 3_000
    weight_decay: float = 0.01
    mask_rate: float = 0.15
    grad_clip: float = 1.0
    seed: int = 0
    objective: str = "mlm"
    ...
```

Seven more fields follow `seed`. Here are the last six. (The line `...` stands for the four comment lines above `discriminator_weight`, which [section 13](#13-what-counts-as-replaced-and-keeping-the-two-losses-apart-con-062) quotes.)

`training/pretrain.py`, class `TrainConfig`, the end, and the line after the class:

```python
    discriminator_weight: float = 50.0
    # Hash of the tokenizer file the corpus was encoded with. Empty in tests.
    tokenizer_sha256: str = ""
    log_every: int = 50
    eval_every: int = 1_000
    checkpoint_every: int = 500
    eval_batches: int = 20


RESUMABLE_SETTINGS = {"log_every", "eval_every", "checkpoint_every", "eval_batches"}
```

- `objective` is the method: `"mlm"` or `"rtd"`.
- `discriminator_weight` only matters for `rtd` (section 13).
- `tokenizer_sha256` is a fingerprint of the tokenizer file. [Section 8](#8-checkpoints-and-exact-resume-con-047) explains what it protects.
- The last four say how often the run logs, evaluates and saves. `RESUMABLE_SETTINGS` names exactly those four as the ones that may change when a run is resumed. Section 8 again.

The command line sets four of these fields: `--steps`, `--objective`, `--checkpoint-every`, and `tokenizer_sha256`, which `main` computes from the tokenizer file itself. Everything else is these defaults.

| Setting | Value | Where |
|---|---|---|
| Optimizer | AdamW, peak learning rate 5e-4 | `make_optimizer` |
| Weight decay | 0.01 on matrices, 0 on biases and normalisation scales | `make_optimizer` |
| Warmup and decay | straight line up for 3,000 steps, straight line down to zero at the last step | `learning_rate_scale` |
| Gradient clipping | total gradient length at most 1.0 | `Trainer.train_step` |
| Dropout | 0.1, set in `EncoderConfig` in `training/encoder.py`, on in `train_step`, off in `evaluate` | `self.model.train()` and `self.model.eval()` |
| Half precision | 16 bit floats on NVIDIA only (`self.device.type == "cuda"`), with a gradient scaler | `Trainer.__init__` and `Trainer._precision` |
| Device | NVIDIA GPU if present, else the Apple GPU on macOS 15 or later, else CPU. `--device` overrides | `pick_device` and `apple_gpu_is_usable` |

The masked language model has 5,306,368 weights: the encoder plus the masked token head (counted for this chapter, and the same total [chapter 06](06-the-transformer-encoder.md) adds up). `make_optimizer` decays 5,275,648 of them, the matrices, and leaves 30,720 alone, the biases and normalisation scales. The replaced token detection model has 5,556,161 ([section 11](#11-replaced-token-detection-a-generator-and-a-discriminator-con-060) adds them up), of which 5,521,664 are decayed and 34,497 are not (counted for this chapter).

The learning rate plan is in [section 9](#9-measuring-speed-and-sizing-the-schedule-con-048), because it is the reason the step count must be chosen with care.

### 1.5 What goes wrong without it

Without pretraining the encoder meets the tasks with random weights. How much worse that is for sentext is not measured yet.

What can be shown today is that the training loop itself works, which is the first thing to doubt when a loss will not fall. Two tests in `tests/test_pretrain.py` do that on a toy corpus of 300 documents where each token is the previous one plus one, so a hidden token can be worked out from its neighbours:

- `test_model_can_memorise_one_batch` trains on the same batch 300 times and demands a loss under 0.05 and a masked accuracy of exactly 1.0. A model that cannot memorise one batch has a break somewhere between the loss and the weights.
- `test_training_learns_the_pattern` trains for 1,500 steps and demands that masked accuracy on held back documents goes from under 0.1 to over 0.25. The test's own comment gives the bar: guessing is about 2%, always answering the commonest token is about 8%.

The pair earned its place on the first evening. The second test failed in its first version, and the first one is what showed that the loop was sound and the test was only too short. That story is BUG-003 in [chapter 13](13-bugs-and-known-gaps.md).

The second method has its own pair of learning tests, on a different toy corpus, and the reason for the different corpus is a story of its own ([section 15](#15-why-the-detector-tests-use-grouped-tokens-con-064)).

One trap that did happen: `tests/test_pretrain.py` starts with `pytest.importorskip("torch")` (and so does `tests/test_rtd.py`), so on a machine without PyTorch every test in it is skipped, not failed. The main CI job does not install PyTorch, which meant these tests were not running in CI at all until commit c9dd596 added a separate `train-tests` job in `.github/workflows/ci.yml`. The commit message of c9dd596 says so. It has no bug id in chapter 13.

## 2. Datasets pinned to exact revisions (CON-041)

### 2.1 The idea

A dataset on the Hugging Face Hub is stored like code: a repository with a history of commits. Its owner can fix a typo, drop rows or reorder a file tomorrow. If your code asks for "the Amazon reviews", it gets whatever is there that day.

Pinning means asking for one exact commit of the dataset by its hash, the same way a lock file fixes the exact version of every package ([chapter 12](12-tech-stack-and-working-rules.md)).

### 2.2 Why it matters here

Three things in this project depend on every machine reading the same rows:

- The corpus is not copied between machines. The plan is for the Mac and Colab to each build their own copy with the same script. `RUNBOOK.md` says so directly: "The script is deterministic, so every machine that runs it gets the same file." That is only true if the input rows are the same.
- A batch is computed from token positions in the corpus file ([section 5](#5-batches-that-depend-only-on-the-step-number-con-044)). If one review upstream changes length, every position after it shifts, and "the batch for step 5,000" becomes different text.
- A benchmark number means something only if the test set under it has not changed since the last number.

### 2.3 How this project does it

`training/data.py`, the dataset list and the `load` function:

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
...
def load(dataset: HubDataset, split: str):
    from datasets import load_dataset

    return load_dataset(dataset.repo, dataset.config, split=split, revision=dataset.revision)
```

Each `HubDataset` is a frozen record of three things: the repository name, the 40 character commit hash, and an optional configuration name. `load` always passes `revision=`, and it is the only place in the repository that calls `load_dataset` (checked for this chapter with a search). So nothing here reads a dataset without its pin.

`from datasets import load_dataset` sits inside the function on purpose. The `datasets` library is a training dependency. Importing it only when a dataset is loaded lets the rest of `training/data.py` (the fingerprint, the filter, the encoder) be imported and tested without it.

The four datasets and their roles:

| Name in code | What it is | Role |
|---|---|---|
| `AMAZON` | 3,600,000 training and 400,000 test product reviews with a positive or negative label | pretraining text (train split), probe |
| `GO_EMOTIONS` | 43,410 training, 5,426 validation and 5,427 test Reddit comments with emotion labels | pretraining text (train split), probe |
| `SST2` | 872 validation sentences | evaluation only |
| `STSB` | 1,500 validation and 1,379 test sentence pairs | evaluation only |

(Row counts checked for this chapter by loading each pinned split from the local cache.)

On a new machine the first command to run is the one that proves every pin still resolves:

```bash
uv run python -m training.data check
```

It loads every split and prints its size and its first row.

Licences are in `DATA.md`. The rule there is that only data whose stated licence allows it goes into training, so the trained weights can ship under MIT. `DATA.md` also records one open caveat in the owner's words: the Apache 2.0 tag on the Amazon set "was put there by whoever uploaded the card, not by Amazon".

### 2.4 What goes wrong without it

Picture the Amazon uploader removing 200 broken rows next month. Without a pin:

- The Mac builds a corpus that differs from the one Colab built last week. Two runs you meant to compare trained on different data.
- `amazon_sample` in `training/data.py` picks reviews by row number with a fixed seed. The same row numbers now point at different reviews, so the probe's test sample changes under you.
- The count of held out texts in `DATA.md` (417,081) stops matching, and you cannot tell whether your filter broke or the data moved.

Two limits of the pin. It fixes the data, not the `datasets` library that reads it (that is fixed by `uv.lock`). And it relies on the Hub keeping old commits available, which is not verified here.

> **Docs and code differ.** The build plan (`PLAN.md`, sections 2 and 6) speaks of a "corpus builder with checksums" and of "checksums recorded" for each dataset. The code (`training/data.py`) records no checksum anywhere. It pins the commit hash instead, and `check` prints sizes and first rows. The pin is what runs.

## 3. Leakage, fingerprints and dropped repeats (CON-042)

### 3.1 The idea

A benchmark is an exam. If the exam questions were in the study material, the mark says nothing about what the student can do with a question they have never seen. In machine learning this is called **leakage**: test data reaching training.

Pretraining uses no labels, so it may look harmless to pretrain on test sentences. It is not. The encoder would spend training steps filling in the words of those exact sentences, and would later be scored on them. The score would flatter the model by an amount nobody can measure afterwards.

The fix is to list every text a benchmark number will ever be computed on, and to refuse any matching document on its way into the corpus.

Comparing millions of texts needs a cheap way to ask "have I seen this text?". A **fingerprint** is a short number computed from a text, so that the same text always gives the same number and different texts almost never do. Keeping a set of numbers is far smaller than keeping a set of strings.

### 3.2 Why it matters here

sentext is meant to be a showcase with honest numbers. One leaked test set would make its whole benchmark table worthless, and the leak would be invisible in the scores.

The same fingerprints also remove repeats. A review that appears twice would be weighted twice. Worse, the last 1% of documents is held back as a validation share ([section 4](#4-the-corpus-on-disk-con-043)). A repeated review could land once in training and once in validation, which is a small leak inside the corpus itself.

### 3.3 How this project does it

Step one, the fingerprint.

`training/data.py`, functions `one_line` and `fingerprint`:

```python
def one_line(text: str) -> str:
    return _SPACES.sub(" ", text).strip()
...
def fingerprint(text: str) -> int:
    ...
    key = one_line(text).lower().encode("utf-8")
    return int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), "big")
```

`one_line` turns every run of spaces, tabs and line breaks into one space. `fingerprint` then lowercases, and hashes with BLAKE2b cut to 8 bytes, which is a 64 bit integer. So `"Great  product!\n"` and `"great product!"` get the same fingerprint, and `"great products!"` gets a different one. `test_fingerprint_ignores_case_and_spacing` in `tests/test_data.py` checks exactly those three strings.

Can two different texts collide? Yes, the docstring says so. Arithmetic: with about 4.06 million fingerprints (3,642,325 kept documents plus 417,081 blocked ones) in a space of 2 to the power 64, the chance that any two of them collide is about n squared divided by 2 to the power 65, which is roughly 1 in 2 million. And the cost of a collision is that one harmless review is dropped.

Step two, the list of exam texts.

`training/data.py`, function `held_out_texts`:

```python
def held_out_texts() -> Iterator[str]:
    ...
    for split in ("validation", "test"):
        yield from load(GO_EMOTIONS, split)["text"]
    for row in load(AMAZON, "test"):
        yield amazon_text(row["title"], row["content"])
    yield from load(SST2, "validation")["sentence"]
    for split in ("validation", "test"):
        rows = load(STSB, split)
        yield from rows["sentence1"]
        yield from rows["sentence2"]
```

Note `amazon_text`. A review has a title and a body, and the corpus joins them into one text ("Great CD" and "Lovely voice." become "Great CD. Lovely voice."). The held out list joins test reviews the same way, so that a test review and a training review with the same words produce the same fingerprint. If the two sides were built differently the filter would never match anything.

SST-2 and STS-B are never trained on at all. They are in the list anyway, in case one of their sentences also appears in a review or a comment.

Step three, the filter.

`training/data.py`, function `filter_corpus`:

```python
def filter_corpus(texts: Iterable[str], blocked: set[int], min_chars: int = 10) -> Iterator[str]:
    """Drop held out texts, exact repeats and near empty lines."""
    seen: set[int] = set()
    for text in texts:
        text = one_line(text)
        if len(text) < min_chars:
            continue
        key = fingerprint(text)
        if key in blocked or key in seen:
            continue
        seen.add(key)
        yield text
```

One pass, three reasons to drop a text: it is shorter than 10 characters, its fingerprint is in the blocked set, or its fingerprint was already seen. The first copy of a repeated text is kept. It is a generator, so the 3.6 million reviews stream through it without ever being held in memory together. All it keeps is one 64 bit number per text it let through.

`build_corpus` ties it together: build the blocked set from `held_out_texts`, stream `corpus_texts` (the GoEmotions training comments first, then the Amazon training reviews) through the filter, and write one document per line to `data/corpus.txt`.

The numbers:

| What | Number | Source |
|---|---|---|
| Held out rows read | 417,483 | checked for this chapter |
| Distinct held out fingerprints | 417,081 | build session, `DATA.md`, and checked for this chapter |
| Texts offered to the filter | 3,643,410 (43,410 comments plus 3,600,000 reviews) | arithmetic on the row counts in section 2 |
| Documents kept | 3,642,325 | build session, `DATA.md`, `RUNBOOK.md` |
| Documents dropped | 1,085 | arithmetic. How many for each of the three reasons is not measured |
| Size of `data/corpus.txt` | 1.56 GB (1,559,289,146 bytes) | build session, file size checked for this chapter |
| Time to build | 202 seconds on the 4 vCPU cloud machine | build session |

One more check, run for this chapter: every line of the built `data/corpus.txt` was fingerprinted again and compared with the held out set. Result: 0 of 3,642,325 lines match a held out fingerprint, and 0 lines repeat an earlier line.

### 3.4 What goes wrong without it

Without the blocked set, the 400,000 Amazon test reviews are safe only by luck (they sit in a separate split), and any text that appears in both a training split and a test split goes straight into pretraining. Later, when the benchmark reports sentiment accuracy on the Amazon test split, some of those reviews are ones the encoder practised on.

Know the limits of what is there:

- The match is exact after ignoring case and spacing. A test review with one extra comma, or quoted inside a longer review, has a different fingerprint and passes.
- `test_filter_drops_held_out_repeated_and_tiny_texts` tests the filter on five hand written strings. No test in the repository scans the real corpus. The scan above was done by hand for this chapter.

> **Docs and code differ.** `PLAN.md` (sections 5 and 6) expects the pretraining text to include "the unlabelled text of each task's training split (Reddit comments, requests, short sentences)" and lists DynaSent round 2 and the ConvoKit politeness corpora as training data. The code (`corpus_texts` in `training/data.py`) reads two sources only: GoEmotions train and Amazon polarity train. Those two are what the corpus contains. `DATA.md` agrees with the code and says more datasets are added "as their loaders land". This is GAP-004 in [chapter 13](13-bugs-and-known-gaps.md).

## 4. The corpus on disk (CON-043)

### 4.1 The idea

The trainer needs to pull random pieces of text millions of times, fast. Reading a 1.56 GB text file and tokenizing on the fly would spend most of the time on tokenizing the same text again and again.

So the text is tokenized once and the result is stored as the simplest thing possible: every token id of every document, one after another, in one long row of numbers.

```text
document 0                          document 1                 document 2
the battery lasts all day . [SEP]   returned it ... . [SEP]    works fine . ... [SEP]
360 1801 5947 455 769 18 3          ...                        ...
^                                   ^                          ^
offsets[0] = 0                      offsets[1] = 7             offsets[2]
```

Five decisions make this work:

1. **Two bytes per token.** The vocabulary has 16,000 tokens. A 16 bit unsigned integer (`uint16`) holds values up to 65,535, so it is enough, and it is a quarter of the size of the 64 bit integers Python and PyTorch use by default.
2. **A `[SEP]` after each document.** When a window is cut from the middle of the stream it can cross from one review into the next. The `[SEP]` shows the model where one text stops.
3. **An offsets file.** A second, small array says at which position each document starts, with one last entry for the end. Document `i` is `tokens[offsets[i] : offsets[i + 1]]`.
4. **A memory map.** Instead of reading the file into memory, the program asks the operating system to make the file look like an array. Only the parts that are actually touched get read from disk.
5. **A note of which tokenizer made it.** The number 5947 means "lasts" only in the vocabulary that produced it. A third, tiny file stores a fingerprint of the tokenizer file, so that training can refuse a corpus that was encoded with a different one.

### 4.2 Why it matters here

Arithmetic on the build session's token count, 367,018,284:

| Stored as | Size |
|---|---|
| `uint16`, as built | 734,036,568 bytes, about 734 MB (file size checked for this chapter: exactly 2 bytes per token) |
| 64 bit integers | 2.94 GB |

The long run is meant for a laptop and a free Colab machine. A 734 MB file opened as a memory map costs almost nothing up front, and a batch touches only a few thousand tokens of it.

The offsets file is 3,642,326 entries of 8 bytes, about 29 MB, and is loaded whole.

The fifth decision matters because of how the files travel. The tokenizer is in git. The encoded corpus is not: each machine builds its own and keeps it, and the Colab notebook stores its copy on Google Drive to reuse in later sessions ([section 16](#16-running-replaced-token-detection-on-colab)). So a corpus can easily outlive the tokenizer it was made with. If the tokenizer is ever retrained and the old `corpus.bin` is still lying around, every id in it points at the wrong row of the new vocabulary. The file still opens, the batches still have the right shape, and the loss still falls, because the model will happily learn the statistics of scrambled text. Nothing would fail. The model would simply be useless with the real tokenizer.

### 4.3 How this project does it

Writing. `encode_corpus` reads `data/corpus.txt` in chunks of 5,000 lines and hands the chunks to a pool of worker processes. Each worker runs this.

`training/data.py`, function `_encode_lines`:

```python
def _encode_lines(lines: list[str]) -> tuple[np.ndarray, np.ndarray]:
    assert _worker_tokenizer is not None
    ids: list[int] = []
    lengths: list[int] = []
    for line in lines:
        before = len(ids)
        ids.extend(_worker_tokenizer.encode(line, add_special_tokens=False))
        if len(ids) == before:
            continue
        # Each document ends with [SEP], so a window cut from the stream
        # still shows the model where one text stops and the next starts.
        ids.append(SEP_ID)
        lengths.append(len(ids) - before)
    return np.asarray(ids, dtype=np.uint16), np.asarray(lengths, dtype=np.int64)
```

For each line: encode it without `[CLS]` and `[SEP]` (`add_special_tokens=False`), skip it if it produced no tokens at all, otherwise append one `[SEP]` and record the document's length including that `[SEP]`. The worker returns the ids as `uint16` and the lengths.

Back in `encode_corpus`, three details matter:

- Before anything is written, the function refuses a vocabulary too large for `uint16` with a clear error ("vocabulary too large for uint16 token ids").
- The pool uses `pool.imap`, which hands results back in the order the chunks went in. So the output file is the same whatever the number of workers. The test below runs with 2 workers.
- The lengths are turned into offsets with a running sum, with a 0 in front: `np.concatenate([[0], np.cumsum(...)])`.

The last thing `encode_corpus` writes is the note about the tokenizer.

`training/data.py`, function `encode_corpus`, and the two small helpers below it:

```python
    # Token ids only mean something together with the tokenizer that made
    # them, so its hash is written next to the corpus and checked before training.
    meta = {
        "tokenizer_sha256": file_sha256(tokenizer_path),
        "tokens": total,
        "documents": len(offsets) - 1,
    }
    meta_path(out).write_text(json.dumps(meta, indent=2), encoding="utf-8")
...
def meta_path(corpus_bin: Path) -> Path:
    return corpus_bin.with_suffix(".meta.json")
...
def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
```

- `file_sha256` reads the whole tokenizer file and returns its SHA-256 hash as 64 hexadecimal characters. A hash here is the same idea as the fingerprint of section 3, with a longer and stronger function: change one byte of the file and the result is completely different.
- `meta_path` puts the note next to the corpus: `data/corpus.bin` gets `data/corpus.meta.json`.
- The note also records the token and document counts, which makes it a quick way to see what a `corpus.bin` holds without opening it.

Checked for this chapter, the file on the build machine:

```text
{
  "tokenizer_sha256": "55a6b8abc59df1dd5d30715934a4bde366f59a6bce5f1a8be0bca0277bb62bc8",
  "tokens": 367018284,
  "documents": 3642325
}
```

The hash equals `file_sha256` of the committed `src/sentext/assets/models/tokenizer.json` (computed for this chapter), and the two counts are the ones in `RUNBOOK.md`.

The other half, the check that reads this note before training starts, is `check_corpus_matches_tokenizer` in `training/pretrain.py`. It is shown in [section 8](#8-checkpoints-and-exact-resume-con-047), together with the rest of the chain that ties a run to its tokenizer.

`test_encoded_corpus_can_be_read_back_document_by_document` in `tests/test_data.py` writes four lines, encodes them, and checks three things: the meta file holds the hash of the tokenizer file that was used and a document count of four, each document read back through the offsets ends with `[SEP]`, and each otherwise equals the tokenizer's output for that line.

A corpus encoded before commit b18bb3a has no meta file. Its commit message says what to do: run the encode step again, so the corpus records its tokenizer.

Reading. The trainer opens the two files like this.

`training/pretrain.py`, method `Corpus.__init__`:

```python
    def __init__(self, path: Path, max_length: int, seed: int, validation_share: float = 0.01):
        self.tokens = np.memmap(path, dtype=np.uint16, mode="r")
        self.offsets = np.load(offsets_path(path))
        self.max_length = max_length
        self.seed = seed
        documents = len(self.offsets) - 1
        self.first_validation_doc = documents - max(1, int(documents * validation_share))
        if self.first_validation_doc < 1:
            raise ValueError("corpus is too small to split")
```

`np.memmap(..., mode="r")` is the memory map, read only. `self.tokens` then behaves like a NumPy array of 367 million numbers.

The last three lines make the **validation share**. The last 1% of documents (at least one) is never used for training. It is the text on which progress is measured, because a model can lower its training loss by memorising, and only text it has not trained on shows whether it learned something general.

The built corpus:

| What | Number | Source |
|---|---|---|
| Documents | 3,642,325 | build session, `RUNBOOK.md` |
| Tokens (each document's `[SEP]` included) | 367,018,284 | build session, `RUNBOOK.md` |
| Mean document length | 100.8 tokens | build session, recomputed for this chapter from the offsets |
| Median document length | 89 tokens | same |
| Shortest and longest document | 3 and 756 tokens | checked for this chapter |
| Training documents and tokens | 3,605,902 and 363,341,251 | checked for this chapter |
| Validation documents and tokens | 36,423 and 3,677,033 | checked for this chapter |

One consequence of "the last 1%": the corpus is written with the Reddit comments first and the reviews after. The validation share is therefore all product reviews. Validation accuracy tells you about review text only.

### 4.4 What goes wrong without it

- Without `uint16` the file is four times larger for no gain.
- Without the offsets file, finding where document 2,000,000 starts means scanning the stream for `[SEP]` tokens, and the odd step batches of section 5 need exactly that lookup 128 times per step.
- Without the `[SEP]` tokens a window that covers the end of one review and the start of the next would look like one text, and the model would be taught that "all day." is naturally followed by an unrelated sentence.
- Without a validation share you only have the training loss, and you cannot tell learning from memorising.
- Without the meta file, a corpus encoded with an older tokenizer trains without any error and produces an encoder that does not match the tokenizer that ships.

> **Docs and code differ.** `PLAN.md` (sections 2 and 5) expected "about 250 to 300 million tokens of text (roughly 1.2 GB)" and "about 600 MB of token ids". The built corpus is 367,018,284 tokens, 1.56 GB of text and 734 MB of token ids. `RUNBOOK.md` states the built numbers.

## 5. Batches that depend only on the step number (CON-044)

### 5.1 The idea

The usual way to feed a training loop is to shuffle the dataset and walk through it. That gives the loop a hidden state: where it is in the shuffled order. To continue after a stop you would have to save and restore that position, and get it exactly right.

This project removes the state. The batch for a step is computed from three numbers only: the seed, which share of the corpus (training or validation), and the step number. Think of a book with numbered pages. You do not need to remember where you stopped reading in any special way. "Page 5,000" is always the same page, on any machine, today or next week.

The second idea is that not all batches look alike. There are two kinds, and they alternate:

| Step | What a row is | Length | Why |
|---|---|---|---|
| Even | a window of 126 tokens cut from anywhere in the stream, wrapped in `[CLS]` and `[SEP]` | always 128, no padding | uses every part of every document, no wasted positions |
| Odd | the start of one document, cut to a random length, wrapped in `[CLS]` and `[SEP]` | varies, padded | looks like what the model gets in real use |

### 5.2 Why it matters here

The step number rule is what makes [section 8](#8-checkpoints-and-exact-resume-con-047) possible. A checkpoint only has to record "I am at step 13". The data for step 13 and after follows from that.

It also gives the same data on every machine that built the same corpus ([section 2](#2-datasets-pinned-to-exact-revisions-con-041)), and the same 20 validation batches every time validation runs, so two validation numbers differ because the model changed, not because the sample did.

The two kinds of batch answer a mismatch. Windows are the efficient way to read a stream, but a window usually starts in the middle of one review and ends in the middle of another. When sentext is in use it never sees that. It sees one text, starting right after `[CLS]`, ending with `[SEP]`, often short, padded to the longest text of its batch. The odd steps show the model that shape during pretraining.

### 5.3 How this project does it

The even steps.

`training/pretrain.py`, method `Corpus.batch`, first half:

```python
        rng = np.random.default_rng([self.seed, split, step])
        first_doc, last_doc = self._doc_range(split)
        body = self.max_length - 2
        if step % 2 == 0:
            low, high = int(self.offsets[first_doc]), int(self.offsets[last_doc]) - body
            starts = rng.integers(low, max(high, low + 1), size=batch_size)
            windows = self.tokens[starts[:, None] + np.arange(body)[None, :]]
            ids = np.full((batch_size, self.max_length), SEP_ID, dtype=np.int64)
            ids[:, 0] = CLS_ID
            ids[:, 1:-1] = windows
            return torch.from_numpy(ids), torch.ones(batch_size, self.max_length, dtype=torch.long)
```

- The first line is the whole trick. A new random generator is made from the list `[seed, split, step]`. Nothing carries over from the step before.
- `body` is 126: the model's maximum length of 128 minus one `[CLS]` and one `[SEP]`.
- `low` and `high` are token positions. `high` stops 126 tokens before the end of this share of the corpus, so a training window can never run into validation text.
- `starts` is one random position per row. Adding `np.arange(body)` to each start gives a grid of positions, and indexing the memory map with that grid reads 128 rows of 126 tokens from disk in one go.
- The result is filled with `[SEP]`, the first column is set to `[CLS]`, and the windows go in between. The last column stays `[SEP]`.
- The second return value is the mask of real tokens. It is all ones, because a window has no padding.

A window is picked by token position, so a long review is more likely to be hit than a short one. Arithmetic: with documents of 100.8 tokens on average, a 126 token window contains about 1.25 document boundaries, each marked by its `[SEP]`.

The odd steps.

`training/pretrain.py`, method `Corpus.batch`, second half:

```python
        length = int(rng.integers(8, body + 1))
        docs = rng.integers(first_doc, last_doc, size=batch_size)
        ids = np.full((batch_size, length + 2), PAD_ID, dtype=np.int64)
        ids[:, 0] = CLS_ID
        for row, doc in enumerate(docs):
            # The stored document ends with [SEP]; drop it and add it back
            # after cutting, so a shortened text still ends properly.
            tokens = self.tokens[self.offsets[doc] : self.offsets[doc + 1] - 1][:length]
            ids[row, 1 : 1 + len(tokens)] = tokens
            ids[row, 1 + len(tokens)] = SEP_ID
        ids = ids[:, : int((ids != PAD_ID).sum(axis=1).max())]
        return torch.from_numpy(ids), torch.from_numpy((ids != PAD_ID).astype(np.int64))
```

- `length` is one random number from 8 to 126 for the whole batch.
- `docs` is one random document per row. Here every document is equally likely, short or long.
- Each row takes its document without the stored `[SEP]`, keeps at most `length` tokens, and gets a `[SEP]` put back at the end. A review cut at 20 tokens still ends the way a real 20 token text would.
- Rows shorter than the longest are left as `[PAD]`. The second to last line trims columns that are padding in every row.
- The mask is 1 where the id is not `[PAD]`.

For the running example, an odd step row holding "The battery lasts all day." in a batch whose longest row has 12 tokens looks like this:

```text
ids    2  360 1801 5947 455 769 18  3  0  0  0  0
mask   1  1   1    1    1   1   1   1  0  0  0  0
       [CLS] the battery lasts all day . [SEP] [PAD] [PAD] [PAD] [PAD]
```

Checked for this chapter on the real corpus at batch size 128, over 200 odd steps: an odd batch is 68.5 columns wide on average and holds 7,287 real tokens, against 16,384 on every even step. So an average step processes about 11,800 real tokens. Also checked: 29.7% of documents have more than 126 tokens before their `[SEP]`, so on odd steps those can only ever be seen cut short. The even steps are what reach their later parts.

There are no epochs here. Every step draws fresh random positions, so some text is seen several times and some possibly never. Arithmetic: the default run of 100,000 steps processes about 1.18 billion tokens, a little over 3 times the size of the corpus.

Four tests in `tests/test_pretrain.py` pin the behaviour down:

- `test_window_batch_is_full_and_wrapped`: step 0 gives shape (8, 16) on the toy corpus, `[CLS]` first, `[SEP]` last, no padding.
- `test_document_batch_starts_at_a_document_and_pads`: on step 1 every row ends with `[SEP]`, has no `[SEP]` before its end (so it is one document, not a slice across two), and the mask is 0 exactly where the id is `[PAD]`.
- `test_batches_depend_only_on_the_step`: two separate `Corpus` objects give equal batches for steps 0, 1 and 7. Steps 2 and 4 differ from each other. Seed 1 differs from seed 0.
- `test_training_and_validation_batches_never_share_documents`: builds its own corpus of 200 documents in which every training document is made of token 10 only and every validation document of token 20 only. It then draws 60 training batches and 60 validation batches through `Corpus.batch`, even and odd steps alike, and demands that a training batch contains a 10 and never a 20, and a validation batch the reverse. If either kind of batch ever read across the boundary, the other value would show up.

The last test replaced an earlier one that could not fail, because it never called `Corpus.batch` at all. The commit that replaced it (866970a) records the proof that the new one can fail: with the split check taken out of the batcher by hand, 56 of 60 training batches contained validation tokens. The batcher itself was right all along. The story is BUG-004 in [chapter 13](13-bugs-and-known-gaps.md).

### 5.4 What goes wrong without it

- With a shuffled order and a saved position, one mistake in restoring the position silently repeats or skips data after every resume, and no error tells you.
- With windows only, the model never sees a text that starts at `[CLS]`, never sees padding, and almost never sees a text shorter than 128 tokens. Then real use gives it exactly those. How much the odd steps help sentext is not measured. The reasoning is in the docstring of `Corpus.batch`.
- With whole documents only, most batches would be padded to the longest row, and the later parts of long reviews (past 126 tokens) would never be read.

## 6. Masking (CON-045)

### 6.1 The idea

Masking is the act of hiding tokens to create the exercise. Four rules decide how.

**Rule 1: choose about 15% of the tokens.** Hide too few and each pass over a batch teaches little. Hide too many and there is not enough left to work out the answers from.

**Rule 2: do not always use `[MASK]`.** Of the chosen positions:

| Share | What the model sees there | What it must answer |
|---|---|---|
| 80% | `[MASK]` | the original token |
| 10% | a random other token | the original token |
| 10% | the original token, untouched | the original token |

Why not 100% `[MASK]`? Because `[MASK]` never appears when the model is in real use. If the exercise only ever happened at `[MASK]`, the model could learn "a visible token is always correct, I only need to think where I see `[MASK]`". The random tokens and the untouched ones break that shortcut. As the docstring of `mask_tokens` puts it, the model "cannot assume that a token it can see is the right one". It has to keep a useful opinion about every position.

**Rule 3: never choose a special token.** `[PAD]`, `[UNK]`, `[CLS]`, `[SEP]` and `[MASK]` are ids 0 to 4 ([chapter 05](05-the-tokenizer.md)). Asking the model to predict `[CLS]` at position 0 teaches nothing, and padding is not text.

**Rule 4: always choose at least one position.** The loss is an average over the chosen positions. An average over zero positions is not a number.

The 15% and the 80/10/10 split are the convention from the BERT paper (Devlin and others, 2018). That attribution is from general knowledge. The repository does not cite a source for the numbers, so treat it as not verified by the project.

### 6.2 Why it matters here

Masking is the exercise. Every weight in the encoder is shaped by which positions are chosen and what is put there. It is also the easiest place for a silent mistake: masking a `[PAD]`, or forgetting the answer for the "untouched" 10%, gives a loss that still falls and a model that learned something slightly different from what you meant.

### 6.3 How this project does it

`training/pretrain.py`, function `mask_tokens`:

```python
    candidates = mask.bool() & (ids >= FIRST_NORMAL_ID)
    chosen = (torch.rand(ids.shape, generator=generator) < mask_rate) & candidates
    if not chosen.any():
        first = candidates.flatten().nonzero()[0]
        chosen.view(-1)[first] = True
    corrupted = ids.clone()
    if always_mask_token:
        corrupted[chosen] = MASK_ID
        return corrupted, chosen
    roll = torch.rand(ids.shape, generator=generator)
    corrupted[chosen & (roll < 0.8)] = MASK_ID
    swap = chosen & (roll >= 0.8) & (roll < 0.9)
    random_ids = torch.randint(FIRST_NORMAL_ID, vocab_size, ids.shape, generator=generator)
    corrupted[swap] = random_ids[swap]
    return corrupted, chosen
```

Walk through it with the running example, `[CLS] the battery lasts all day . [SEP]`:

1. `candidates` is True where the token is real (`mask`) and its id is 5 or more. `FIRST_NORMAL_ID` is `len(SPECIAL_TOKENS)`, which is 5. Here the six middle tokens are candidates. `[CLS]` and `[SEP]` are not. That is rule 3.
2. `chosen`: draw a random number between 0 and 1 for every position. Positions where it is under 0.15 and that are candidates are chosen. That is rule 1.
3. If nothing was chosen, choose the first candidate. That is rule 4. Arithmetic for the example alone: the chance that none of 6 candidates is chosen is 0.85 to the power 6, about 38%. For one short text this rule fires often. In a batch of 128 rows it practically never does.
4. `corrupted` starts as a copy of the original ids.
5. `roll` is a second random number per position. Under 0.8: write `[MASK]`. From 0.8 to 0.9: write a random normal token (ids 5 to 15,999, never a special token). From 0.9 up: write nothing, the original stays. That is rule 2.
6. The function returns `corrupted` and `chosen`. The original `ids` are kept by the caller as the answer key, for all chosen positions, including the untouched ones.

Suppose position 3 ("lasts") and position 5 ("day") are chosen, and the rolls are 0.41 and 0.93:

```text
original   [CLS]  the  battery  lasts   all  day  .  [SEP]
chosen      .      .    .        yes     .   yes  .   .
corrupted  [CLS]  the  battery  [MASK]  all  day  .  [SEP]
answers                          lasts       day
```

The model must answer "lasts" at a `[MASK]` and "day" at a token that looks perfectly normal. From its side there is no way to tell that position 5 was chosen, which is the point.

The `always_mask_token` argument turns the 80/10/10 split off (rule 2) and writes `[MASK]` at every chosen position. The masked language model never uses it. The second method does, and the call below shows where.

The randomness has its own source, separate from everything else.

`training/pretrain.py`, method `Trainer._prepare`:

```python
        ids, mask = self.corpus.batch(step, self.config.batch_size, split)
        generator = torch.Generator().manual_seed(
            (self.config.seed * 1_000_003 + split) * 1_000_003 + step
        )
        corrupted, chosen = mask_tokens(
            ids,
            mask,
            generator,
            self.config.mask_rate,
            self.encoder_config.vocab_size,
            # The generator always gets [MASK]: its job is to guess, and a
            # token left visible would give the answer away.
            always_mask_token=self.config.objective == "rtd",
        )
```

The random number generator for masking is seeded from the seed, the share and the step, like the batch. So which tokens are hidden at step 5,000 is also a pure function of the step number.

A warning about one word. In this excerpt "generator" means two different things. The variable `generator` is a `torch.Generator`, a source of random numbers. The comment's "generator" is a small neural network, one half of the second method ([section 11](#11-replaced-token-detection-a-generator-and-a-discriminator-con-060)). The last argument says: when the objective is `rtd`, put `[MASK]` at every chosen position. Rule 2 exists to stop a model from trusting visible tokens. The generator network has a different job. It only has to produce guesses for the hidden positions, and if a chosen token were left visible, as rule 2 does one time in ten, it could copy the answer. Rules 1, 3 and 4 apply to both methods unchanged.

Checked for this chapter on the step 0 batch of the real corpus at batch size 128: 14.6% of all positions were chosen (the count includes the `[CLS]` and `[SEP]` positions, which can never be chosen), and 79.1% of the chosen ones became `[MASK]`. One batch, so expect small deviations from 15% and 80%.

Three tests, the first two in `tests/test_pretrain.py` and the third in `tests/test_rtd.py`:

- `test_masking_leaves_special_tokens_and_padding_alone` builds 64 rows with `[CLS]`, a `[SEP]` and padding, and checks that none of those positions is chosen, that every position not chosen is unchanged, that the chosen share is between 8% and 25%, and that between 60% and 95% of chosen positions show `[MASK]`.
- `test_masking_always_picks_at_least_one_token` masks a four token text at a rate of 1% with 20 different seeds and demands at least one chosen position every time.
- `test_the_generator_only_ever_sees_mask_tokens_at_hidden_positions` builds a trainer with `objective="rtd"`, prepares six batches, and demands that every chosen position holds `[MASK]`.

### 6.4 What goes wrong without it

- Without rule 3, some of the 15% lands on `[CLS]`, `[SEP]` and `[PAD]`. Those are free marks that teach nothing and make the accuracy number look better than it is.
- Without rule 4, a batch with nothing chosen gives a loss that is not a number. `Trainer.run` checks for that (`math.isfinite`) and stops with "loss is nan at step ...". The rule makes sure a small batch cannot end a run that way.
- Without rule 2, the model is trained on inputs that contain `[MASK]` and used on inputs that never do.

## 7. Vocabulary logits only at the masked positions (CON-046)

### 7.1 The idea

The encoder turns every token into a vector of 256 numbers. To turn a vector into a prediction, the masked token head ([chapter 06](06-the-transformer-encoder.md)) produces one score per vocabulary token: 16,000 scores, called **logits**. The highest score is the model's guess.

But the loss only looks at the chosen positions, about 15% of them. Scores for the other 85% would be computed and thrown away. So pick out the chosen vectors first, and run the vocabulary sized layer on those alone.

It is the difference between marking only the exam questions that were set, and writing a full answer for every question in the textbook before looking at which ones were asked.

### 7.2 Why it matters here

Arithmetic for one even step at batch size 128:

| | Positions | Scores (positions times 16,000) | As 32 bit floats |
|---|---|---|---|
| Every position | 16,384 | 262 million | about 1.05 GB |
| Chosen positions only (15% of 128 times 126) | about 2,400 | about 39 million | about 155 MB |

A gigabyte per step for numbers nobody reads is a real cost on a laptop, before the same amount again for the gradients.

Measured for this chapter on the 4 vCPU cloud machine (CPU only, batch size 32, the step 0 batch of 32 by 128 tokens with 591 chosen positions, median of 10 steps after 2 discarded, repeated twice):

| Variant | Seconds per step |
|---|---|
| As written: scores at the chosen positions only | 0.48 to 0.49 |
| Scores at every position, loss told to ignore the rest | 0.79 to 0.83 |
| Encoder alone with a dummy loss, for scale | 0.38 to 0.44 |

So on this CPU, scoring every position makes a step about 1.6 to 1.7 times slower. No GPU number exists.

The code carries its own measurement of the same thing, in the comment shown below: 0.99 seconds against 0.59 seconds per step, on a 4 core CPU at batch size 32. Commit 36356f7, which put those numbers there, does not say how the timing was set up, so the absolute times cannot be compared with the table above. The ratios can: 0.99 divided by 0.59 is 1.68, inside the 1.6 to 1.7 measured here.

### 7.3 How this project does it

`training/pretrain.py`, method `MaskedLanguageModel.forward`:

```python
        hidden = self.encoder(corrupted, mask)
        # Pick out the hidden positions before the vocabulary sized layer.
        # Scoring all 16,000 tokens at every position would add about two
        # thirds to the time of a step (0.99 s against 0.59 s on a 4 core
        # CPU at batch size 32), for outputs nobody looks at.
        logits = self.head(hidden[chosen]).float()
        targets = original[chosen]
        loss = F.cross_entropy(logits, targets)
        accuracy = (logits.argmax(dim=-1) == targets).float().mean().item()
        return loss, {"loss": loss.item(), "masked_accuracy": accuracy}
```

- `hidden` has shape (B, T, 256): one vector per position.
- `hidden[chosen]` uses the True and False grid from masking as an index. It returns only the vectors where `chosen` is True, as a flat list of shape (N, 256), where N is the number of chosen positions in the whole batch.
- `self.head(...)` turns those N vectors into (N, 16000) scores.
- `.float()` converts the scores to 32 bit before the loss. On an NVIDIA GPU the model runs in 16 bit ([chapter 04](04-neural-network-foundations.md)), and the logarithm inside cross entropy is done in 32 bit to stay accurate.
- `original[chosen]` picks the answers in the same order.
- `masked_accuracy` is the share of chosen positions where the top score is the right token. This is the number the log calls `masked_accuracy`, and on validation text `validation_masked_accuracy`.

The loss is the same number either way. Positions that were not chosen never contribute to it, so leaving their scores out changes the cost and not the result.

The second method does the same thing in its generator: `ReplacedTokenDetector.losses` calls `self.generator_head(self.generator(corrupted, mask)[chosen])`. There it has a test. `test_vocabulary_logits_are_computed_only_at_the_hidden_positions` in `tests/test_rtd.py` hooks the generator's head, runs the model once, and demands that the head was called exactly once, with as many vectors as there are chosen positions. The masked language model's own shortcut has no such test.

### 7.4 What goes wrong without it

Nothing breaks. The run is slower and needs more memory, on every one of 100,000 steps.

The comment in the excerpt used to claim more. Until commit 36356f7 it said that scoring every position "would cost far more than the encoder itself". The timing table in 7.2 showed the extra cost to be about the size of the encoder's own cost, not far more, and the comment was rewritten with measured numbers (BUG-005 in [chapter 13](13-bugs-and-known-gaps.md)). The lesson is small and general: a comment that states a size should be a measurement, with its conditions, or it will be believed without being true. On a GPU the ratio may differ, and that is still not measured.

## 8. Checkpoints and exact resume (CON-047)

### 8.1 The idea

A long run will be interrupted. A laptop lid closes, a free Colab session ends, the power goes. A **checkpoint** is a file written every so often that holds everything needed to carry on.

There are two levels of "carry on":

- **Roughly.** Save the weights, start again from them. Training continues, but the optimizer has forgotten its running averages, the learning rate may be at the wrong point of its plan, and the run is now a different run from the one you started.
- **Exactly.** After resuming, every weight ends up bit for bit what it would have been with no interruption. Then an interruption costs time and nothing else, and a result can be reproduced whether or not the run was interrupted.

This project aims for the second, and has a test for it.

Exact resume has a second half that is easy to miss. Saving everything is not enough. The run that resumes must also be the same run: the same data, the same tokenizer, the same batch size, the same method. A checkpoint is a promise about a run, and the settings are part of the promise. So a checkpoint also records the settings it was made under, and loading it compares them with the settings of the run that is asking.

### 8.2 Why it matters here

The plan is for the masked language model to train on a laptop across two nights, and for a second run to train in Colab sessions of a few hours. Interruptions are part of the plan, not an accident.

Exact resume also keeps the project honest. If a number in the benchmark table comes from a run that was stopped four times, it is still the number that the command in `RUNBOOK.md` produces.

The settings check matters for the same reason, and it matters most on Colab. A run there spans several sessions on machines that are thrown away in between, with the checkpoint and the encoded corpus kept on Google Drive ([section 16](#16-running-replaced-token-detection-on-colab)). Days can pass between two sessions, the code is pulled fresh each time, and a default may have changed in between. The check turns "I hope this is still the same run" into an error message when it is not.

### 8.3 How this project does it

**What is saved.**

`training/pretrain.py`, method `Trainer.save`:

```python
        state = {
            "step": self.step,
            "model": self.model.state_dict(),
            "optimizer": self.optimizer.state_dict(),
            "scheduler": self.scheduler.state_dict(),
            "scaler": self.scaler.state_dict(),
            "encoder_config": self.encoder_config.to_dict(),
            "train_config": asdict(self.config),
            # Dropout draws from this. Without it a resumed run would drop
            # different units than the uninterrupted one.
            "torch_rng": torch.get_rng_state(),
            "cuda_rng": torch.cuda.get_rng_state_all() if self.device.type == "cuda" else None,
        }
```

Each entry is there because something in the next step depends on it:

| Entry | What it is | What would differ without it |
|---|---|---|
| `step` | how many steps are done | the batch, the masking and the learning rate, which are all computed from it |
| `model` | the weights | everything |
| `optimizer` | AdamW's two running averages for every weight ([chapter 04](04-neural-network-foundations.md)) | the first steps after a resume would behave like the first steps of a new run |
| `scheduler` | the scheduler's own step counter | the learning rate would restart its plan |
| `scaler` | the gradient scaler's current scale on NVIDIA. Empty on CPU | half precision steps right after a resume |
| `encoder_config`, `train_config` | the shape of the model and every field of `TrainConfig`, the tokenizer's hash among them | nothing in the maths. They exist so that `load` can refuse a mismatch |
| `torch_rng` | the state of PyTorch's main random generator | which units dropout switches off |
| `cuda_rng` | the same for NVIDIA GPUs | same |

What is not saved is as instructive: no position in the data and no state for masking. Both are recomputed from the step number (sections 5 and 6). That is the payoff of making them pure functions.

Checked for this chapter on the smoke run's checkpoint: the file is 63,757,796 bytes. Arithmetic: 5,306,368 weights, each with two AdamW averages, is three 32 bit numbers per weight, 63.7 MB. A checkpoint is three times the size of the model because of the optimizer. The second method's smoke checkpoint is 66,825,092 bytes, and the same arithmetic on its 5,556,161 weights gives 66.7 MB.

**The atomic write.**

`training/pretrain.py`, method `Trainer.save`, the end:

```python
        # Write to a temporary file and rename. A crash halfway through a
        # save then leaves the previous checkpoint intact instead of half a file.
        temporary = path.with_suffix(".tmp")
        torch.save(state, temporary)
        os.replace(temporary, path)
```

Writing 64 MB takes time. If the machine dies in the middle of writing straight to `last.pt`, the old checkpoint is already gone and the new one is half a file: the run is lost at exactly the moment the checkpoint was supposed to protect it. So the code writes `last.tmp` next to it, and only when that is complete does it rename it over `last.pt`. A rename within one folder either happens or does not. At every instant `last.pt` is a complete file, the old one or the new one. "Atomic" means that: it cannot be seen half done.

**When it is saved.** In `Trainer.run`: every 500 steps (`checkpoint_every`), at the end of the plan, when the `--max-hours` limit is reached, and when you press Ctrl-C (the `except KeyboardInterrupt` branch falls through to the final save). The command line option `--checkpoint-every` changes the 500. The Colab notebook passes 2,000, and commit b35f6d1 gives the reason: writing a checkpoint to Google Drive every 500 steps is wasteful. The price is that a session that dies loses up to 2,000 steps, not up to 500.

**How a run resumes.** There is no resume flag. `Trainer.__init__` looks for `last.pt` in the run folder and loads it if it is there. So the same command starts a run or continues it.

**What a resume refuses: the step count.**

`training/pretrain.py`, method `Trainer.load`, the first half:

```python
        state = torch.load(path, map_location=self.device, weights_only=False)
        if state["encoder_config"] != self.encoder_config.to_dict():
            raise ValueError("checkpoint was made with a different model shape")
        saved, wanted = state["train_config"], asdict(self.config)
        if saved["steps"] != wanted["steps"]:
            raise ValueError(
                f"checkpoint was planned for {saved['steps']} steps, "
                f"not {wanted['steps']}; the learning rate schedule depends on it"
            )
```

`saved` is the settings dictionary inside the checkpoint. `wanted` is the settings of the run that is trying to resume, turned into the same kind of dictionary.

The learning rate at a step is computed from the step and the total number of steps ([section 9](#9-measuring-speed-and-sizing-the-schedule-con-048)). The scheduler's saved state holds its counter but not that function. (Checked for this chapter: in the smoke checkpoint the scheduler's entry for its function is empty.) The function is rebuilt from the `--steps` you pass on the command line. Resume a 100,000 step run with `--steps 200000` and the learning rate would jump at the moment of resuming, onto a different line. The run would then follow neither plan. `load` refuses instead, with a message that names the reason. `test_checkpoint_refuses_a_different_schedule` starts a 30 step run, stops it at step 3, tries to continue it as a 60 step run and expects the error "planned for 30 steps".

**What a resume refuses: every other setting that changes training.**

`training/pretrain.py`, method `Trainer.load`, the second half:

```python
        # How often to log or save can change between sessions. Anything that
        # changes what the model sees or how it is updated cannot.
        # A setting the checkpoint does not record at all (it was saved by an
        # older version of this file) is not held against it.
        different = [
            name
            for name in wanted
            if name not in RESUMABLE_SETTINGS and name in saved and saved[name] != wanted[name]
        ]
        if different:
            raise ValueError(f"checkpoint was made with different settings: {', '.join(different)}")
```

The list `different` collects the name of every setting that passes three tests at once:

1. It is not one of the four housekeeping settings in `RESUMABLE_SETTINGS` (shown in section 1.4).
2. The checkpoint records it.
3. The recorded value differs from the wanted one.

If the list is not empty, the run stops and the error names every setting on it. That sorts the fields of `TrainConfig` into three kinds:

| Setting | Changed on resume | Why |
|---|---|---|
| `steps` | refused, with its own message | the learning rate plan depends on it |
| `batch_size`, `learning_rate`, `warmup_steps`, `weight_decay`, `mask_rate`, `grad_clip`, `seed`, `objective`, `discriminator_weight`, `tokenizer_sha256` | refused, named in the error | each changes what the model sees or how it is updated |
| `log_every`, `eval_every`, `checkpoint_every`, `eval_batches` | allowed | they change only what is printed and saved. For the second method that became true with commit f9a945b, and it is tested on a CPU only. See "Evaluating must not change the run" below |

Take `batch_size` as the example. `Corpus.batch(step, batch_size)` draws one random start per row, so the batch for step 5,000 at batch size 64 is different text from the batch for step 5,000 at batch size 128. A run that changed it halfway would be two half runs glued together, and no single command would reproduce it. The same goes for the seed (different batches and different masking) and for the warmup (a different learning rate at every step).

The second test, `name in saved`, is there for old checkpoints. A checkpoint written before a field existed does not have it, and a missing field is not held against it. Checked for this chapter on a real case: `runs/smoke/last.pt` was written before `objective`, `discriminator_weight` and `tokenizer_sha256` existed, and its settings dictionary has none of the three. The code at b35f6d1 loads it without complaint when the other settings match, and refuses it with "checkpoint was made with different settings: batch_size" when asked for batch size 64. The price of this tolerance is that such an old checkpoint is not tied to any tokenizer.

`test_checkpoint_refuses_settings_that_change_training` in `tests/test_pretrain.py` pins the rule from both sides. It stops a run at step 3, then tries to resume it with a batch size of 16 in place of 8, with seed 1, with a warmup of 7, and with a different tokenizer hash. Each must raise an error that names the changed setting. Then it resumes with only `log_every` changed and expects to be at step 3 with no error. `test_a_checkpoint_cannot_be_resumed_under_the_other_objective` in `tests/test_rtd.py` does the same for `objective`.

**Evaluating must not change the run.** The comment in `load` treats the four housekeeping settings as harmless. That is only true if an evaluation leaves no trace on the training steps that follow it. Until commit f9a945b it left one, for the second method. The story is BUG-008 in [chapter 13](13-bugs-and-known-gaps.md). The mechanics are here.

What went wrong. For the masked language model an evaluation draws no random numbers from the stream training uses: dropout is switched off, and the masking has a generator of its own, seeded from the step ([section 6](#6-masking-con-045)). Replaced token detection is different. An evaluation runs the whole model on validation batches, and that includes drawing replacement tokens ([section 12](#12-sampling-the-generators-guesses-con-061)). `sample_tokens` draws from PyTorch's main random number stream, the one that training uses for dropout and for its own draws. So every evaluation moved the stream along, and the training steps after it got different dropout and different replacements.

Run for this chapter on a tiny model (the model and corpus of `tests/test_rtd.py`, 40 steps at batch size 8, CPU), once on the code before the fix and once after. The code before the fix is the `training` folder of commit b35f6d1, copied into a scratch folder with `git archive`.

| Compared, with `objective="rtd"` | Final weights at b35f6d1 | Final weights at f9a945b |
|---|---|---|
| evaluations every 10 steps, against none | differ | identical |
| evaluations every 10 steps, against every 20 | differ | identical |
| stopped at step 20 and resumed with the same settings, against uninterrupted | identical | identical |
| stopped at step 20 and resumed with `eval_every` changed from 10 to 1,000, against uninterrupted | differ, and `load` accepts the resume | identical |

With `objective="mlm"` all four rows are "identical" on both commits.

So before the fix, exact resume held for this method only as long as nothing was changed, evaluations included. But `eval_every`, `eval_batches` and `log_every` (an evaluation only happens on a log line) changed what the model saw, and `RESUMABLE_SETTINGS` let them change. The message of commit f9a945b names both halves: "a run that evaluated every 1,000 steps ended with different weights from one that evaluated every 2,000, and a resume with a different eval_every was accepted and silently diverged". Each of those runs was a valid training run. It was not the run that the same command with another logging habit produces.

The fix.

`training/pretrain.py`, method `Trainer.evaluate`:

```python
        saved = torch.get_rng_state()
        saved_cuda = torch.cuda.get_rng_state_all() if self.device.type == "cuda" else None
        torch.manual_seed(self.config.seed)
        try:
            totals: dict[str, float] = {}
            ...
        finally:
            torch.set_rng_state(saved)
            if saved_cuda is not None:
                torch.cuda.set_rng_state_all(saved_cuda)
```

Three moves around the loop that was already there (the `...` stands for it):

1. **Remember where the stream is.** `saved` is the state of the main stream, and on an NVIDIA GPU `saved_cuda` is the state of the GPU's streams. These are the same two things a checkpoint stores.
2. **Give evaluation a stream of its own.** `torch.manual_seed(self.config.seed)` restarts the stream at the run's seed. Every evaluation therefore draws the same random numbers, whatever training did before it.
3. **Put the stream back.** `finally` runs whether the loop ends normally or with an error, so training always continues from the exact point where it paused.

The fix has a second effect. Evaluating the same weights twice now gives the same numbers. The validation batches depend only on their index ([section 5](#5-batches-that-depend-only-on-the-step-number-con-044)), the hidden positions come from their own generator, and the draws now start from the same seed each time. Before the fix the replacement tokens were drawn afresh at every evaluation. Run for this chapter: two evaluations in a row of one tiny replaced token detection model gave different numbers at b35f6d1 and equal numbers at f9a945b. Two validation lines in a log now differ because the weights changed, and for no other reason.

The test that proves it.

`tests/test_rtd.py`, test `test_evaluating_does_not_change_the_run`:

```python
    quiet = TrainConfig(steps=24, batch_size=8, warmup_steps=5, objective="rtd")
    chatty = dataclasses.replace(quiet, log_every=4, eval_every=4, eval_batches=3)
    ...
    first = Trainer(Corpus(corpus_path, 16, seed=0), TINY, quiet, None, CPU)
    first.run()
    second = Trainer(Corpus(corpus_path, 16, seed=0), TINY, chatty, None, CPU)
    second.run()
    for (name, a), (_, b) in zip(
        first.model.state_dict().items(), second.model.state_dict().items(), strict=True
    ):
        assert torch.equal(a, b), name
    assert second.evaluate() == second.evaluate()
```

- `quiet` is a 24 step run with the default housekeeping: a log line every 50 steps and an evaluation every 1,000. In 24 steps it never evaluates.
- `chatty` is the same run with a log line and an evaluation every 4 steps, so it evaluates six times, on 3 batches each.
- The loop compares every tensor of the two final models with `torch.equal`, as the resume test does. Six evaluations must leave the weights bit for bit the same.
- The last line is the second effect: the same model evaluated twice returns the same dictionary.

The comment that the `...` stands for explains the order of the lines: each trainer is built and run before the next one is built. Building a trainer seeds the stream (`Trainer.__init__` calls `torch.manual_seed(config.seed)` before it creates the weights), so two trainers built side by side would start their runs from different points in it, and the test would fail for a reason that has nothing to do with evaluation.

The message of commit f9a945b says the test "fails on the old code". Run for this chapter: the test from f9a945b, pointed at the `training` folder of b35f6d1, fails at the `torch.equal` line. At f9a945b it passes.

The limit that remains. The comment in `evaluate` states it.

`training/pretrain.py`, method `Trainer.evaluate`:

```python
        # So evaluation gets its own fixed seed and the stream is put back
        # afterwards. (PyTorch offers no way to read the Apple GPU's stream,
        # so there it cannot be put back.)
```

On the Apple GPU `saved_cuda` is `None` and `saved` holds the CPU's stream only. Read in the source of the installed PyTorch 2.15.0 (its module `torch.random`): `torch.manual_seed` seeds every device, the Apple GPU included. So on that device each evaluation restarts the GPU's stream at the run's seed, and nothing puts it back. If dropout and the sampling there draw from that stream, how often a run evaluates still changes its weights on a Mac, and this would hold for the masked language model too, because `evaluate` reseeds for both methods. That is reasoning from the code. Nothing has run on an Apple GPU, so it is not verified (GAP-021 in [chapter 13](13-bugs-and-known-gaps.md)). On an NVIDIA GPU the stream is saved and put back, but no test has run there either (GAP-002).

`checkpoint_every` was never part of this. Saving draws nothing, and it is the only one of the four settings that the command line can change.

**Tying a run to its tokenizer.**

A token id means nothing without the vocabulary it came from. Three things must have been made with the same tokenizer file: the encoded corpus, the checkpoint, and whatever uses the encoder later. The code links the first two with one hash, checked in two places.

```text
tokenizer.json
   |
   |-- sha256, written by `training.data encode` --------> corpus.meta.json
   |                                                            |
   |-- sha256, computed again when training starts              |
   |        |                                                   |
   |        +--- check 1: equal to the one in the meta file? ---+
   |        |    if not, training does not start
   |        v
   |   TrainConfig.tokenizer_sha256 --> stored in every last.pt
   |                                         |
   +-- on resume, computed again             |
            |                                |
            +--- check 2: equal to the one in the checkpoint?
                 if not, the resume is refused
```

Check 1 runs before a single batch is drawn.

`training/pretrain.py`, function `check_corpus_matches_tokenizer`:

```python
def check_corpus_matches_tokenizer(corpus_bin: Path, tokenizer_sha256: str) -> None:
    """Refuse to train on token ids that a different tokenizer produced."""
    meta_file = meta_path(corpus_bin)
    if not meta_file.exists():
        raise SystemExit(
            f"{meta_file} is missing. Encode the corpus again with "
            "`python -m training.data encode` so it records which tokenizer made it."
        )
    encoded_with = json.loads(meta_file.read_text(encoding="utf-8"))["tokenizer_sha256"]
    if encoded_with != tokenizer_sha256:
        raise SystemExit(
            "The corpus was encoded with a different tokenizer file than the one given. "
            "Run `python -m training.data encode` again."
        )
```

Two ways to fail, and each message says what to do. A corpus with no meta file ([section 4](#4-the-corpus-on-disk-con-043)) is refused, because nobody can say which tokenizer made it. A corpus whose recorded hash differs from the hash of the tokenizer file in use is refused too. `SystemExit` ends the program with the message and no traceback, which suits a mistake in how the command was set up.

`training/pretrain.py`, function `main`:

```python
    encoder_config = EncoderConfig(vocab_size=len(Tokenizer.load(args.tokenizer)))
    config = TrainConfig(
        steps=args.steps,
        objective=args.objective,
        tokenizer_sha256=file_sha256(args.tokenizer),
        checkpoint_every=args.checkpoint_every,
    )
    check_corpus_matches_tokenizer(args.corpus, config.tokenizer_sha256)
    corpus = Corpus(args.corpus, encoder_config.max_length, config.seed)
```

`main` hashes the tokenizer file, puts the hash into the settings, and runs check 1. This happens for both commands, `benchmark` and `train`. From then on the hash is an ordinary field of `TrainConfig`: `Trainer.save` writes it into every checkpoint with the rest of `train_config`, and check 2 is nothing special, only the settings comparison shown above. That is why one of the four changes in `test_checkpoint_refuses_settings_that_change_training` is a different `tokenizer_sha256`.

`test_training_refuses_a_corpus_from_another_tokenizer` covers check 1 in three steps: no meta file gives an error containing "missing", a meta file with the same hash passes, and a different hash gives "different tokenizer".

After the checks, `load` puts everything back: weights, optimizer, scheduler, scaler, step, and both random states.

**The test that proves it.**

`tests/test_pretrain.py`, test `test_resumed_run_matches_an_uninterrupted_one`:

```python
    straight = Trainer(Corpus(corpus_path, 16, seed=0), TINY, config, tmp_path / "a", CPU)
    straight.run()

    first_half = Trainer(Corpus(corpus_path, 16, seed=0), TINY, config, tmp_path / "b", CPU)
    first_half.run(stop_at=13)
    assert first_half.step == 13
    second_half = Trainer(Corpus(corpus_path, 16, seed=0), TINY, config, tmp_path / "b", CPU)
    assert second_half.step == 13
    second_half.run()

    assert second_half.step == straight.step == 30
    for (name, a), (_, b) in zip(
        straight.model.state_dict().items(), second_half.model.state_dict().items(), strict=True
    ):
        assert torch.equal(a, b), name
```

Three trainers, two folders:

1. `straight` runs all 30 steps in folder `a`.
2. `first_half` runs in folder `b` and is stopped at step 13, which writes `b/last.pt`.
3. `second_half` is a brand new trainer pointed at folder `b`. Building it finds the checkpoint, so it starts at step 13. It runs to 30.

Then every tensor of the two final models is compared with `torch.equal`, which is true only if every number is identical. Not "close". The tiny model in this test has dropout 0.1, so the comparison does depend on the saved random state.

Checked for this chapter, in a scratch folder: repeating the test's steps with the restore of `torch_rng` switched off gives final weights that are not equal. With it on they are equal. The entry is doing real work.

The second method has the same test under the same name in `tests/test_rtd.py`: 30 steps straight against 13 steps, a stop and 17 more, with `objective="rtd"`, compared tensor by tensor with `torch.equal`. It leans on the saved random state even more than the first. In replaced token detection the generator's guesses are drawn at random on every step ([section 12](#12-sampling-the-generators-guesses-con-061)), and that draw uses PyTorch's main random generator, the same one dropout uses. So the guesses after a resume are the guesses the uninterrupted run would have made only because `torch_rng` is restored. That is a reading of the code (`sample_tokens` calls `torch.rand_like` with no generator of its own) and the test passing on a CPU agrees with it.

### 8.4 What goes wrong without it

- Without the optimizer state, the run continues but is no longer the same run, and it shows as a bump in the loss after every resume.
- Without the atomic write, the worst moment to lose power is during a save, and there is one every 500 steps.
- Without the step count check, a resume with a different `--steps` silently produces a run that follows no single learning rate plan.
- Without the settings check, an edited default (a batch size, a seed, a warmup) between two sessions silently glues two different runs together. Before commit b18bb3a, `load` compared only the model shape and the step count, so this could happen (BUG-007 in [chapter 13](13-bugs-and-known-gaps.md)).
- Without the tokenizer hash, a retrained tokenizer and a corpus left over from the old one train together without any error ([section 4](#4-the-corpus-on-disk-con-043)), and a checkpoint could be resumed on a corpus whose ids mean something else.
- Without an evaluation that puts the random number stream back, the weights of a replaced token detection run depended on how often it stopped to evaluate, and a resume with a different `eval_every` was accepted and diverged. That was the code until commit f9a945b (BUG-008 in [chapter 13](13-bugs-and-known-gaps.md)).

What the checks and the tests do not cover is listed under [Observations](#observations): the resume tests run on a CPU and stop between steps, not in the middle of one. Check 1 lives in `main`, so code that builds a `Trainer` directly never runs it. And the probe does not look at the hash at all.

One safety note. `torch.load(..., weights_only=False)` can run code stored inside the file it opens. That is fine for a checkpoint you wrote yourself. Do not load a `last.pt` from someone you do not trust.

## 9. Measuring speed and sizing the schedule (CON-048)

### 9.1 The idea

The learning rate in this project is not a constant. It is a plan for the whole run: climb for the first 3,000 steps, then fall in a straight line so that it reaches zero exactly at the last step ([chapter 04](04-neural-network-foundations.md) explains why warmup and decay help).

```text
learning rate
 5e-4 |      /\
      |     /  \___
      |    /       \___
      |   /            \___
      |  /                 \___
    0 |_/______________________\__
      0   3,000              last step
```

A plan that ends at "the last step" needs to know which step is the last. So the total has to be decided before the run starts, and to decide it you need to know how many steps this machine does per hour. Measure first, then choose.

### 9.2 Why it matters here

The runs have deadlines. In the plan the laptop run is frozen on the morning of day 3 whatever state it is in. Suppose you plan 100,000 steps and the deadline arrives at step 60,000. Arithmetic with `learning_rate_scale`: the learning rate at that moment is (100,000 minus 60,000) divided by (100,000 minus 3,000), which is 41% of the peak. The weights are still being moved in large steps. The run never reached the slow final part where they settle.

Had you planned 60,000 steps, the same hours would have taken the learning rate all the way to zero. That is what `RUNBOOK.md` means by "a run that finishes its plan beats a longer plan that gets cut off. Plan short if unsure." The reasoning is standard. The size of the difference for this model is not measured.

### 9.3 How this project does it

The plan itself.

`training/pretrain.py`, function `learning_rate_scale`:

```python
def learning_rate_scale(step: int, warmup_steps: int, total_steps: int) -> float:
    """Climb in a straight line to the peak, then fall in a straight line to zero."""
    if step < warmup_steps:
        return (step + 1) / warmup_steps
    return max(0.0, (total_steps - step) / max(1, total_steps - warmup_steps))
```

It returns a number between 0 and 1 that multiplies the peak learning rate of 5e-4. `Trainer.__init__` hands it to PyTorch's `LambdaLR` scheduler together with `config.steps`. `total_steps` is in the formula, which is the whole reason for the check in section 8. `test_learning_rate_warms_up_then_decays_to_zero` checks the shape: 0.1 at step 0 with a warmup of 10, a peak of 1.0, never rising after the warmup, exactly 0.0 at the end.

The measurement.

`training/pretrain.py`, function `benchmark`:

```python
    config = TrainConfig(steps=10**9, objective=objective)
    trainer = Trainer(corpus, encoder_config, config, run_dir=None, device=device)
    print(f"device: {trainer.device}, objective: {objective}")
    for _ in range(10):
        trainer.train_step()
    ...
    started, tokens = time.perf_counter(), 0.0
    for _ in range(steps):
        tokens += trainer.train_step()["tokens"]
    ...
    elapsed = time.perf_counter() - started
    per_second = steps / elapsed
    print(f"{tokens / elapsed:,.0f} tokens/s, {per_second:.2f} steps/s")
    for hours in (3.5, 9, 18, 24):
        print(f"  {hours:>4} hours is about {int(per_second * hours * 3600 * 0.95):,} steps")
```

- It builds a real trainer with the real model, the real corpus and the default batch size of 128, so it times exactly the work the long run will do, even and odd steps alternating.
- `objective` comes from `--objective` on the command line. The two methods do different amounts of work per step, so each has to be timed as itself.
- `run_dir=None` means it writes nothing: no checkpoint, no log.
- `steps=10**9` is a plan so long that the benchmark never gets near its end.
- The first 10 steps are run and not timed. First steps are often slower than the rest while memory is being set up, and they would distort a short timing.
- The two lines left out with `...` wait for an NVIDIA GPU to finish its queued work before the clock is read. A GPU returns control before the work is done, so without the wait the timing would be too good.
- It prints tokens per second and steps per second, then how many steps fit in 3.5, 9, 18 and 24 hours, each multiplied by 0.95. The code does not say what the 5% is for. A sensible reading is that it leaves room for the validation passes and checkpoint writes that the benchmark does not do.

The command, from `RUNBOOK.md`:

```bash
PYTORCH_ENABLE_MPS_FALLBACK=1 uv run python -m training.pretrain benchmark --objective mlm
```

(The variable in front only matters on a Mac. `RUNBOOK.md` explains it. Leaving `--objective` out times `mlm`, the default. The Colab notebook runs the same command with `--objective rtd`.)

Run for this chapter at commit b35f6d1 on the 4 vCPU cloud machine, CPU only, with `--benchmark-steps 30` instead of the default 200 to keep each run short. First `--objective mlm`, then `--objective rtd`:

```text
device: cpu, objective: mlm
8,207 tokens/s, 0.71 steps/s
   3.5 hours is about 8,536 steps
     9 hours is about 21,949 steps
    18 hours is about 43,899 steps
    24 hours is about 58,532 steps
```

```text
device: cpu, objective: rtd
6,939 tokens/s, 0.60 steps/s
   3.5 hours is about 7,217 steps
     9 hours is about 18,560 steps
    18 hours is about 37,120 steps
    24 hours is about 49,493 steps
```

Reading it: on this CPU the default plan of 100,000 steps would take about 39 hours as a masked language model (100,000 divided by 0.71 steps per second) and about 46 hours as replaced token detection. That is why the long runs are meant for a GPU. On this CPU a replaced token detection step takes about 1.18 times as long as a masked language model step (0.71 divided by 0.60), which is the price of running the small generator as well as the encoder. One timing of 30 steps each, so read the ratio as rough. (The same mlm benchmark at commit 0c7b942 gave 7,918 tokens per second and 0.69 steps per second. The difference is within what two short timings on a shared machine give.)

Since commit b18bb3a both commands first check that the encoded corpus was made with the tokenizer in use (section 8), so a corpus encoded before that commit must be encoded again even to run the benchmark.

Then you pick a number from the list for the hours you really have and pass it as `--steps`. If you want a hard stop as well, `--max-hours` ends the run after that long and saves. It does not change the plan: the same command with the same `--steps` continues it later.

**All speed numbers that exist:**

| Machine | Conditions | Speed | Source |
|---|---|---|---|
| 4 vCPU cloud machine, no GPU | mlm, 120 step smoke run, batch size 32 | about 8,000 tokens per second | build session, `runs/smoke/log.jsonl` on that machine |
| Same | mlm, `benchmark`, batch size 128, 30 timed steps | 8,207 tokens per second, 0.71 steps per second | run for this chapter |
| Same | rtd, 80 step smoke run, batch size 32 | 6,280 to 6,918 tokens per second in the first three log lines | build session, `runs/smoke_rtd/log.jsonl` on that machine |
| Same | rtd, `benchmark`, batch size 128, 30 timed steps | 6,939 tokens per second, 0.60 steps per second | run for this chapter |
| Owner's Mac, M1 Pro, on the CPU | mlm, `benchmark`, batch size 128 | 11,503 tokens per second, 0.97 steps per second | sent by the owner on 30 November |
| Same Mac, Apple GPU | mlm, `benchmark` | crashed inside PyTorch before the first step finished (BUG-009 in [chapter 13](13-bugs-and-known-gaps.md)) | same |
| NVIDIA GPU (Colab) | | no measurement yet | |

At 0.97 steps per second, 100,000 steps take about 29 hours. Nothing has trained on a GPU so far, which is GAP-002 in [chapter 13](13-bugs-and-known-gaps.md).

`PLAN.md` uses 20,000 tokens per second for the Mac and 70,000 for a Colab T4 as planning numbers, and calls them estimates until the speed test is run. They are not measurements.

**The smoke run.** A smoke run is a very short real run, to see that the pieces work together before a long one is started. The build session ran one on the real corpus: 120 steps, batch size 32, warmup 20 steps, validation on 4 batches (settings read for this chapter from `train_config` inside the checkpoint. They are not the command line defaults, so it was started with its own `TrainConfig`). Its log:

| Step | Loss | Masked accuracy | Validation loss | Validation masked accuracy | Tokens per second |
|---|---|---|---|---|---|
| 20 | 9.37 | 0.046 | | | 7,964 |
| 40 | 8.29 | 0.063 | | | 8,788 |
| 60 | 7.45 | 0.069 | 7.27 | 0.070 | 8,383 |
| 80 | 7.00 | 0.065 | | | 8,096 |
| 100 | 6.89 | 0.066 | | | 7,900 |
| 120 | 6.80 | 0.069 | 6.90 | 0.0755 | 8,431 |

(Each loss is the average over the 20 steps before it. Source: `runs/smoke/log.jsonl` on the cloud machine, not in git.)

The loss went from about 9.7 (guessing, section 1) to 6.80 in about 43 seconds (0.012 hours in the log), and the model gets 7.55% of hidden tokens right on text it has not trained on. That proves the pipeline runs end to end on real data. It says nothing yet about quality: 120 steps is about one thousandth of the default plan. What the model predicts at this stage was not inspected.

The second method has its own smoke run, of 80 steps. Its log has more columns, and it is read in [section 14](#14-measuring-a-detector-precision-recall-and-f1-con-063), after the sections that explain what the columns mean.

`RUNBOOK.md` (section 7) tells you to copy the long run's log into `benchmarks/logs/` and commit it. No such folder exists at this commit, because no long run has happened.

### 9.4 What goes wrong without it

- Guess too high and the run is cut off with the learning rate still large (41% of peak in the example above).
- Change your mind halfway and pass a different `--steps` on resume: `load` refuses, by design.
- Guess far too low and you finish early with time unused. That is the cheaper mistake, which is why the runbook says to plan short.

## 10. The linear probe and the untrained baseline (CON-049)

### 10.1 The idea

A falling loss says the model is getting better at filling in blanks. It does not say the encoder's vectors are useful for what sentext actually does, such as telling a positive review from a negative one. You need a second check that asks that question directly, and that is cheap enough to run while training is still going.

A **linear probe** is that check:

1. Freeze the encoder. Its weights do not change during the probe.
2. Turn each text into one vector: the average of its token vectors.
3. Train the simplest possible classifier on those vectors: one linear layer, which can only draw a flat boundary through the space.
4. Score it on texts it was not trained on.

Because the classifier is so weak, a good score cannot come from the classifier being clever. It can only mean that the information was already laid out in the vectors in an easy to read form.

A score needs something to compare with. The probe uses two baselines:

- **Majority.** The accuracy of always answering the most common class. Anything at this level has learned nothing.
- **Untrained.** The same probe on an encoder of the same shape with random weights that was never trained.

### 10.2 Why it matters here

The untrained baseline is the important one, and the numbers below show why. An encoder with random weights is not useless. Averaging randomly transformed token vectors still gives a vector that depends on which tokens are in the text, and a linear classifier can pick up on that. On Amazon polarity the untrained encoder scores 0.642 where the majority answer scores 0.512.

So if you compared a pretrained encoder with the majority baseline alone, you would give pretraining credit for 13 points it did not earn. The fair question is: how much better is the pretrained encoder than the same architecture with no training at all? If the answer is "not at all", pretraining is broken, however good its loss curve looks. That sentence is from the docstring of `training/probe.py`, and it is gate G1 in the plan.

### 10.3 How this project does it

The command, which can run while training continues because it only reads the checkpoint:

```bash
PYTORCH_ENABLE_MPS_FALLBACK=1 uv run python -m training.probe runs/mlm/last.pt
```

`load_encoder` opens the checkpoint, keeps the weights whose names start with `encoder.` (the masked token head is left behind) and switches the encoder to evaluation mode. The same line makes the probe work on a checkpoint of the second method without any change: there the kept encoder has the same name, and the generator, its head and the discriminator's head are left behind in the same way ([section 11](#11-replaced-token-detection-a-generator-and-a-discriminator-con-060)). `run` then builds the untrained twin with `torch.manual_seed(0)` followed by `Encoder(pretrained.config)`.

Two tasks are used:

| Task | Probe trains on | Probe is scored on | Classes |
|---|---|---|---|
| `amazon_polarity` | 20,000 random training reviews | 5,000 random test reviews | negative, positive |
| `go_emotions_sentiment` | the first 20,000 training comments that have one clear sentiment | all 4,547 such validation comments | negative, neutral, positive |

(The 20,000 is the default of `--sample`. The 4,547 was counted for this chapter. "One clear sentiment" is decided by `sentiment_of` in `training/data.py`: a comment whose emotion labels all point to the same sentiment, with nothing ambiguous.)

Both scoring sets are in the held out list of section 3, so the encoder has not pretrained on them.

`embed` makes the vectors: tokenize each text with `[CLS]` and `[SEP]`, sort by length so that a batch has little padding, run the encoder with no gradients, average the token vectors with `mean_pool` from `training/encoder.py`, and put each vector back at its text's original position.

The classifier.

`training/probe.py`, function `linear_probe_accuracy`:

```python
    torch.manual_seed(seed)
    mean, scale = train_x.mean(axis=0), train_x.std(axis=0) + 1e-6
    x = torch.from_numpy((train_x - mean) / scale)
    y = torch.tensor(train_y)
    classifier = nn.Linear(x.shape[1], int(y.max()) + 1)
    optimizer = torch.optim.Adam(classifier.parameters(), lr=0.02, weight_decay=1e-4)
    for _ in range(steps):
        optimizer.zero_grad()
        nn.functional.cross_entropy(classifier(x), y).backward()
        optimizer.step()
    with torch.no_grad():
        predicted = classifier(torch.from_numpy((test_x - mean) / scale)).argmax(dim=1)
    return float((predicted == torch.tensor(test_y)).float().mean())
```

- Each of the 256 features is shifted and scaled to mean 0 and spread 1, using the training vectors only. The same shift and scale are then applied to the test vectors. This puts the pretrained and the untrained vectors on equal footing, whatever their raw sizes.
- `nn.Linear(256, classes)` is the entire classifier.
- 300 steps of Adam on all training vectors at once (`steps` defaults to 300).
- The return value is plain accuracy on the test vectors.

The verdict.

`training/probe.py`, function `run`:

```python
        scores["majority"] = majority_share(list(test_y))
        results[name] = scores
        ...
        passed = passed and scores["pretrained"] > scores["untrained"] + 0.02
    results["passed"] = passed
    print("PASS" if passed else "FAIL: pretrained is not clearly better than untrained")
```

The rule: on every task, pretrained must beat untrained by more than 0.02. One task that misses makes the whole probe a FAIL. The margin is there so that noise is not mistaken for progress. Arithmetic: an accuracy near 0.65 measured on 5,000 texts has a standard error of about 0.007, so 0.02 is about three of those. The 0.02 itself is a judgement and not a measured noise level, which [chapter 13](13-bugs-and-known-gaps.md) records as GAP-006.

The results are also written next to the checkpoint as `probe_step<N>.json`.

**The first of the two probe results that exist**, on the masked language model's smoke checkpoint at step 120 (build session, 4 vCPU cloud machine, CPU only, stored as `runs/smoke/probe_step120.json` on that machine):

| Task | Majority | Untrained | Pretrained | Pretrained minus untrained | Clears 0.02? |
|---|---|---|---|---|---|
| `amazon_polarity` | 0.512 | 0.642 | 0.682 | +0.040 | yes |
| `go_emotions_sentiment` | 0.427 | 0.480 | 0.476 | -0.003 | no |

Verdict: FAIL. That is the expected result this early. After 120 steps, about a thousandth of the default plan, the encoder is 4 points ahead of its untrained twin on reviews and level with it on Reddit comments. `RUNBOOK.md` puts the alarm line later: "A FAIL after several thousand steps means something is wrong with pretraining".

One thing to keep in mind when reading the second row: at most 43,410 of the 3,642,325 corpus documents are Reddit comments, about 1.2%. Nearly everything the encoder reads during pretraining is product reviews.

**The second probe result**, on the replaced token detection smoke checkpoint at step 80 (build session, same machine, stored as `runs/smoke_rtd/probe_step80.json`):

| Task | Majority | Untrained | Pretrained | Pretrained minus untrained | Clears 0.02? |
|---|---|---|---|---|---|
| `amazon_polarity` | 0.504 | 0.672 | 0.656 | -0.016 | no |
| `go_emotions_sentiment` | 0.427 | 0.458 | 0.462 | +0.003 | no |

Verdict: FAIL, again the expected result. 80 steps is nothing, and section 14 shows the discriminator had not started to find replaced tokens. What the run proves is the plumbing: the probe opened a checkpoint of the second method and found the encoder in it without any change to `training/probe.py`.

Do not compare this table with the first one. The untrained encoder is built the same way both times, yet it scores 0.672 on Amazon here and 0.642 there, and the majority share is 0.504 here and 0.512 there. So the two probes did not read the same sample of reviews. All three Amazon numbers in this table are whole multiples of 0.008, which fits a test sample much smaller than the default 5,000 reviews, that is, a smaller `--sample`. The result file does not record the sample size, and a rerun for this chapter could not download the dataset. So this is an inference, not verified. If the sample was that small, a difference of 0.016 is inside the noise. Arithmetic: on 500 test reviews an accuracy near 0.66 has a standard error of about 0.02.

`tests/test_probe.py` checks the probe's own parts on made up data: `test_linear_probe_separates_separable_data` demands over 0.95 on points that a straight line can separate, `test_linear_probe_is_at_chance_on_noise` demands under 0.62 on random labels, and `test_embed_keeps_the_order_and_ignores_batching` checks that a text gets the same vector whether it is embedded alone or in a batch.

### 10.4 What goes wrong without it

You train for 18 hours watching the loss fall, and find out on day 3 that the vectors are no better than random ones because of a mistake in how the encoder's output is used. The probe takes minutes and can be run on the first checkpoint.

And without the untrained baseline you would read 0.642 against a majority of 0.512 as proof that something was learned, when it is what an encoder with random weights gives.

## 11. Replaced token detection: a generator and a discriminator (CON-060)

**Status: built and tested on a CPU (the 16 tests of `tests/test_rtd.py` pass at commit f9a945b, run for this chapter). Not yet run on a GPU, and its long run has not started.** The code is in `training/pretrain.py`, the tests in `tests/test_rtd.py`.

### 11.1 The idea

The masked language model has one weakness that is plain arithmetic. It hides about 15% of the tokens and is marked only there. The other 85% of every batch goes through the encoder and teaches it nothing directly.

Replaced token detection changes the exercise so that every token is a question. Think of two kinds of school test. In a fill in the blank test, only the blanks are questions. In a proofreading test, you are handed a text in which someone has swapped a few words, and for every single word you must say: is this the word the author wrote? Every word is a question, and the test is only hard if the swapped words are believable.

So two networks work together:

1. A small masked language model, called the **generator**, gets the text with blanks and writes a guess into each blank. Sometimes it writes the original word. Often it writes something that fits and is wrong.
2. The encoder we actually want, called the **discriminator** here, reads the filled in text and answers one question per token: original, or replaced?

With the running example:

```text
original       [CLS]  the   battery  lasts     all   day   .     [SEP]
hidden         [CLS]  the   battery  [MASK]    all   day   .     [SEP]    the generator reads this
its guess                            works
filled in      [CLS]  the   battery  works     all   day   .     [SEP]    the discriminator reads this
right answers  orig   orig  orig     REPLACED  orig  orig  orig  orig     one per token
```

"The battery works all day" is a perfectly good sentence. To see that "works" is not what the author wrote, the discriminator has to weigh it against "battery" and "all day", which is the same skill the fill in the blank test trains, asked at every position.

The method is known from a paper called ELECTRA. That attribution is general knowledge. The repository names no source for the method, so treat it as not verified by the project, and no result from that paper is claimed here.

### 11.2 Why it matters here

The module docstring of `training/pretrain.py` gives the reason in one line: the discriminator "learns from every position instead of only the hidden 15%".

Arithmetic for one even step at batch size 128: the batch has 16,384 token positions. The masked language model's loss is computed on about 2,400 of them (section 7). The discriminator's loss is computed on all 16,384.

That matters here because the compute is fixed and small. The plan gives this method a free Colab GPU for about 3.5 hours a session (`PLAN.md`, section 2.1). If every step teaches more, the same hours buy a better encoder. That is the hope. **Whether it comes true for sentext is not measured.** Neither method has had its long run. The plan is to train both and pick the better one on development scores (gate G2 in `PLAN.md`).

The price is a second network in every step. On the CPU of the build machine a step of this method took about 1.18 times as long as a masked language model step (section 9, one short timing each).

One more property, read from the code and not measured: the text the discriminator reads has no `[MASK]` in it, because every hidden position has been filled with a guess. The encoder that is kept therefore trains on text that looks like what it will be given in use.

### 11.3 How this project does it

**The generator is the same kind of encoder, made narrow.**

`training/pretrain.py`, function `generator_config`:

```python
def generator_config(config: EncoderConfig) -> EncoderConfig:
    """The generator: same depth, a quarter of the width.

    If the generator were as strong as the discriminator its guesses would be
    too good, and the discriminator would have almost nothing to find.
    """
    return dataclasses.replace(
        config,
        hidden_size=config.hidden_size // 4,
        feed_forward_size=config.feed_forward_size // 4,
        heads=max(1, config.heads // 4),
    )
```

`dataclasses.replace` copies a configuration and changes the named fields. For the default encoder ([chapter 06](06-the-transformer-encoder.md)) the result is: hidden size 64 in place of 256, feed forward size 256 in place of 1,024, 1 attention head in place of 4. The 4 layers, the vocabulary, the maximum length, the embedding size of 128 and the dropout stay the same (checked for this chapter by calling the function).

The docstring gives the reason for the small size. A generator as strong as the discriminator would guess the original most of the time, and a text with almost nothing replaced is a proofreading test with almost no errors in it. How strong is too strong for this model has not been tried here: only the quarter width exists.

**The model has four parts and one shared table.**

`training/pretrain.py`, class `ReplacedTokenDetector`:

```python
    def __init__(self, config: EncoderConfig, discriminator_weight: float = 50.0) -> None:
        super().__init__()
        self.discriminator_weight = discriminator_weight
        self.encoder = Encoder(config)
        small = generator_config(config)
        self.generator = Encoder(small, embeddings=self.encoder.embeddings)
        self.generator_head = MaskedTokenHead(small, self.encoder.embeddings)
        self.discriminator_head = nn.Sequential(
            nn.Linear(config.hidden_size, config.hidden_size),
            nn.GELU(),
            nn.Linear(config.hidden_size, 1),
        )
```

| Part | Name in the code | What it is | Weights of its own |
|---|---|---|---|
| The discriminator's body | `encoder` | the full size encoder of chapter 06, embedding table included | 5,257,216 |
| The generator's body | `generator` | an encoder 64 wide, built on the first one's embedding table | 208,320 |
| The generator's head | `generator_head` | the masked token head of chapter 06, sized for the generator | 24,576 |
| The discriminator's head | `discriminator_head` | 256 numbers in, 256 numbers, then 1 number out | 66,049 |
| Whole model | | | 5,556,161 |

(Counted for this chapter by building the model with the default configuration. The total and the encoder's count are also in the message of commit d331a8f.)

The **shared table** is the `Embeddings` module of [chapter 06](06-the-transformer-encoder.md): the token table (16,000 rows of 128 numbers), the position table and their normalisation, 2,064,640 weights. There is one copy, and it is used in three places. The encoder looks tokens up in it. The generator looks tokens up in the same object, because `Encoder(small, embeddings=self.encoder.embeddings)` hands it over instead of building a new one. And the generator's head uses the token table a third time, turned around, to score the vocabulary (the weight tying of chapter 06).

Two networks of different widths can share one table because the table has a width of its own. Each network starts with its own `project` layer that widens the 128 numbers to its hidden size, 256 for the encoder and 64 for the generator.

`test_generator_is_a_quarter_of_the_width_and_shares_the_embeddings` in `tests/test_rtd.py` checks the sizes on a tiny model and checks the sharing with `is`, which asks whether two names refer to the very same object, not to two equal copies.

**One step, as a flow.** The method `losses` does all of this. Sections 12 to 14 go through its lines.

```text
corrupted            the batch with [MASK] at every chosen position (section 6)
   |
   v
generator -> its vectors at the chosen positions -> generator_head -> scores over 16,000 tokens
                                                                         |
                             generator_loss: cross entropy against  <----+
                             the original tokens (as in section 7)       |
                                                                         v
                                              draw one token per position (section 12)
                                                                         |
filled               the original batch with the drawn tokens written in <+
   |
   v
encoder -> one vector per token -> discriminator_head -> one score per token
                                                              |
                 discriminator_loss: original or replaced, at every real token (section 13)

loss = generator_loss + 50 * discriminator_loss
```

**What is kept afterwards.** Only `encoder`. The generator, its head and the discriminator's head exist to set and mark the exercise, and are dropped when pretraining ends. The class docstring says so, and says why the name matters:

`training/pretrain.py`, class `ReplacedTokenDetector`:

```python
    """Generator and discriminator, sharing one embedding table.

    ``encoder`` is the discriminator and the only part kept after
    pretraining. It has the same name as in MaskedLanguageModel so that
    everything downstream loads either kind of checkpoint the same way.
    """
```

In `MaskedLanguageModel` the encoder is `self.encoder`. Here the discriminator's body is `self.encoder` too, not `self.discriminator`. A checkpoint stores every weight under a name that starts with the name of its part. Checked for this chapter on `runs/smoke_rtd/last.pt`: the names start with `encoder.`, `generator.`, `generator_head.` or `discriminator_head.`. The probe picks the encoder out by that prefix.

`training/probe.py`, function `load_encoder`:

```python
    encoder = Encoder(EncoderConfig(**state["encoder_config"]))
    prefix = "encoder."
    weights = {k[len(prefix) :]: v for k, v in state["model"].items() if k.startswith(prefix)}
    encoder.load_state_dict(weights)
```

These lines are the same as before the second method existed. They take every weight whose name starts with `encoder.` and ignore the rest, whatever the rest is. Today the probe is the only code "downstream" of a checkpoint. The later training stage that will start from a pretrained encoder is planned and not built.

`test_the_shipped_encoder_is_the_same_size_under_either_objective` builds the model with the default configuration and demands that its `encoder` has exactly 5,257,216 weights, the number [chapter 06](06-the-transformer-encoder.md) adds up. So the encoder that ships has the same shape whichever method trained it, and the two can be compared fairly.

### 11.4 What goes wrong without it

- Without a second method the project has one way to pretrain and nothing to compare it with. That is a missing experiment, not a fault.
- If the body were called `self.discriminator`, no weight in the checkpoint would start with `encoder.`. `load_encoder` would collect an empty dictionary and `load_state_dict` would stop with an error about missing weights. Every tool that reads checkpoints would then need to know which method made the file. (Reasoned from the code. The same name is what avoids it.)
- If the generator had a table of its own, the plan's design ("token and position embeddings shared", `PLAN.md` section 5) would not be what runs. What sharing is worth for this model has not been measured here.

## 12. Sampling the generator's guesses (CON-061)

### 12.1 The idea

At each hidden position the generator does not produce a word. It produces a score for every token in the vocabulary, and the scores stand for probabilities ([chapter 04](04-neural-network-foundations.md) explains how). Suppose that for the blank in "the battery [MASK] all day" it believes this (numbers made up for the example, with a vocabulary of three):

| Token | Probability |
|---|---|
| lasts | 70% |
| works | 20% |
| runs | 10% |

There are two ways to turn that into one token.

- **Take the top choice.** Always write "lasts". In code this is `argmax`, the position of the largest score.
- **Draw at random, in proportion.** Write "lasts" 7 times in 10, "works" 2 times in 10, "runs" 1 time in 10. This is called **sampling**.

For a proofreading test the top choice is the wrong way. Wherever the generator's first choice is right, nothing is replaced at all. Wherever it is wrong, the discriminator is shown the same single most obvious mistake for that context every time. Sampling gives variety: the docstring of `sample_tokens` calls it "replacements that range from near misses to clear mistakes".

**How to draw in proportion: the Gumbel max trick.** The obvious way is to turn scores into probabilities and roll a weighted die. This project uses a different way that gives the same result:

1. Add a random number, of one particular kind, to every score.
2. Take the largest.

The random number is made from an ordinary one. Draw `u` evenly between 0 and 1, and compute `-ln(-ln(u))`. It is usually a small number and now and then a large one. A token with a low score wins only when it draws a large one and the favourites do not.

Worked by hand on the three tokens. The scores are the logarithms of the probabilities: `ln(0.7) = -0.357`, `ln(0.2) = -1.609`, `ln(0.1) = -2.303`.

```text
draw 1        lasts    works    runs
score        -0.357   -1.609   -2.303
u             0.30     0.90     0.50
noise        -0.186   +2.250   +0.367
score+noise  -0.542   +0.641   -1.936      largest: works

draw 2        lasts    works    runs
score        -0.357   -1.609   -2.303
u             0.60     0.40     0.70
noise        +0.672   +0.087   +1.031
score+noise  +0.315   -1.522   -1.272      largest: lasts
```

In draw 1 "works" drew a `u` of 0.90, which makes a large noise of 2.25, and overtook "lasts". In draw 2 nobody drew anything unusual and the favourite won. Run for this chapter: 100,000 draws from `sample_tokens` on these three scores gave "lasts" 70.3% of the time, "works" 19.7% and "runs" 10.1%.

That the two methods are exactly the same in the long run is a known mathematical result. The docstring states it ("exactly equivalent to sampling from the softmax") and the repository does not prove it. The test in 12.3 checks it by counting.

### 12.2 Why it matters here

The whole exercise is built from the generator's guesses, so how they are drawn decides what the discriminator practises on. The plan lists this among the "known silent bugs" of the method: "sampling (not argmax) in float32" (`PLAN.md`, section 5). Silent, because the top choice would also produce tokens, a loss, and a falling curve. Nothing would look broken.

### 12.3 How this project does it

`training/pretrain.py`, function `sample_tokens`:

```python
    logits = logits.float()
    uniform = torch.rand_like(logits).clamp(min=1e-9, max=1.0 - 1e-7)
    return (logits - torch.log(-torch.log(uniform))).argmax(dim=-1)
```

`logits` has shape (N, 16000): one row of scores for each of the N hidden positions.

- Line 1 converts the scores to 32 bit numbers. More on this below.
- Line 2 draws one `u` for every score. `clamp` keeps each one a hair away from 0 and from 1, because `ln(0)` is minus infinity.
- Line 3 subtracts `ln(-ln(u))`, which is the same as adding the noise, and takes the position of the largest value in each row. The result is N token ids.

No probabilities are ever computed. The trick works on the raw scores. The docstring gives one more reason for choosing it: it "runs on every device". What a plain weighted draw would not run on is not stated in the code and not verified here.

**Why 32 bit.** On an NVIDIA GPU the model computes in 16 bit numbers ([chapter 04](04-neural-network-foundations.md)), so the scores can arrive as 16 bit floats. `torch.rand_like` makes random numbers of the same type as what it is given, so without line 1 the noise would be made in 16 bits too. The docstring says what goes wrong then.

`training/pretrain.py`, function `sample_tokens`, the end of its docstring:

```python
    from the softmax and runs on every device. The noise is made in 32 bit
    floats whatever the logits are: in 16 bits the random numbers sit on a
    coarse grid and the two bounds below round to exactly 0 and 1, where
    the logarithms are infinite.
```

That sentence holds two facts. Both were checked for this chapter on a CPU.

- **The bounds round away.** Stored in 16 bits, `1e-9` becomes exactly 0 and `1 - 1e-7` becomes exactly 1. A `clamp` to the range 0 to 1 changes nothing, because every `u` is in that range already. The guards of line 2 guard nothing.
- **The grid is coarse.** A 16 bit float has few values between 0 and 1. In 2,000,000 draws of `torch.rand` as 16 bit floats, 487 were exactly 0, which is about 1 in 4,100. The largest was 0.99951, one grid step of 1/2048 below 1, and none was exactly 1.

Put together: in 16 bits a `u` of exactly 0 comes up often and passes the guard. Then `ln(u)` is minus infinity, and the noise `-ln(-ln(u))` works out to minus infinity. A token whose noise is minus infinity can never be drawn at that position, however likely it is. A `u` of exactly 1 would do the opposite: `ln(1)` is 0, `ln(0)` is minus infinity, the noise is plus infinity, and that token would be drawn whatever its score. No draw of exactly 1 turned up on the CPU. Whether a GPU can produce one is not verified.

This is rounding, not size. Until commit f9a945b the docstring said that in 16 bits "the noise overflows to infinity". Nothing overflows. Arithmetic: with the two guards in place, the noise lies between about -3 (at `u = 1e-9`) and about 16 (at the upper guard), and a 16 bit float holds numbers up to 65,504. The infinities come from taking the logarithm of exactly 0. Commit f9a945b corrected the comment.

Run for this chapter on a CPU, with a copy of the function that leaves line 1 out. On 500 rows of 61 half precision scores, 7 of the 30,500 noise values were minus infinity. On 4,000 rows of 8 equal half precision scores, 8 of 32,000 were. None was plus infinity. With line 1 in place, the first input gave noise between -2.48 and 11.13 and nothing infinite.

The caller already converts: `losses` builds `generator_logits` with `.float()`. Line 1 makes the function safe whoever calls it.

Two tests in `tests/test_rtd.py`:

- `test_sampling_follows_the_probabilities_and_is_not_argmax` draws from 4,000 rows of 8 equal scores and demands that every token comes up between 350 and 650 times (500 expected). The top choice would return token 0 all 4,000 times. Then it raises one score to 4.0, which gives that token a probability of about 0.89, and demands that its share of the draws is within 0.03 of that and below 0.95. The top choice would give 1.0.
- `test_sampling_accepts_half_precision_logits` hands the function the same 4,000 rows of 8 equal scores as 16 bit floats and makes the same demand: every token between 350 and 650 times.

The second test is plain about how little it proves.

`tests/test_rtd.py`, test `test_sampling_accepts_half_precision_logits`:

```python
    """Under mixed precision the logits arrive as 16 bit floats.

    This only shows such input is handled and still follows the
    probabilities. It does not prove the 32 bit cast is needed: on a CPU the
    same assertions hold without it.
    """
```

Run for this chapter, and it is so: without line 1, on the test's own input and seed, the eight counts were between 488 and 524, well inside the bars, although 8 noise values were infinite. One score in 4,000 losing its chance at one position is far too small for a counting test to see. So no test fails if the line `logits = logits.float()` is deleted. The line rests on the reasoning above. Until commit f9a945b the test was named `test_sampling_from_half_precision_logits_stays_finite`, and it checked only that the drawn ids were valid tokens and not all the same, which says nothing about the noise being finite. The new name says what it shows.

### 12.4 What goes wrong without it

- With the top choice, every position the generator gets right produces no replacement, and every position it gets wrong produces the same one. The discriminator would practise on a narrow set of errors. How much that would cost this model is not measured. The first test above is what stops it from happening unnoticed.
- With the noise made in 16 bits, about one score in 4,000 (measured on a CPU, 12.3) gets a noise of minus infinity, and that token cannot be drawn at that position. No error is raised, the loss still falls, and no test notices. What the 16 bit path does on an NVIDIA GPU has never been run (GAP-002 in [chapter 13](13-bugs-and-known-gaps.md)).

## 13. What counts as replaced, and keeping the two losses apart (CON-062)

### 13.1 The idea

Two rules keep the exercise honest.

**Rule A: a guess that equals the original is an original.** Sampling often draws the right token. In the example of section 12, 7 draws in 10 give "lasts", which is what the author wrote. The filled in sentence is then word for word the original at that position. If the answer key said "replaced" there, the discriminator would be marked wrong for calling a correct word correct. It would be trained on a question that has no honest answer. So the answer key is made by comparing the filled in text with the original, token by token, and not by remembering which positions were hidden.

**Rule B: each network learns from its own loss.** There are two losses in every step.

| Loss | Question | Answered where |
|---|---|---|
| The generator's | which of 16,000 tokens was here? | at the hidden positions only |
| The discriminator's | original or replaced? | at every real token |

The generator's own layers are adjusted by the generator's loss alone. The discriminator's loss, which is the one that counts 50 times, must not reach back and reshape the generator. The generator's job is to guess the text as well as it can. It is not to make the discriminator's life easier or harder.

The two losses are then added into one number, with the discriminator's multiplied by 50, and that number is what the training step works on.

### 13.2 Why it matters here

Both rules guard against faults that raise no error. The plan names both among its "known silent bugs" (`PLAN.md`, section 5): "no gradient from discriminator to generator" and "a sampled token equal to the original counts as original". With either one wrong, the model trains, the loss falls, and the encoder learns a slightly different task from the one intended.

### 13.3 How this project does it

**Rule A, and the first half of rule B.**

`training/pretrain.py`, method `ReplacedTokenDetector.losses`:

```python
        # The sampled tokens are whole numbers, so no gradient can flow back
        # through them: the discriminator's loss never reaches the generator's
        # own layers. detach() says so explicitly.
        sampled = sample_tokens(generator_logits.detach())
        filled = original.clone()
        filled[chosen] = sampled
        # A guess that happens to be the original token is an original token.
        # Calling it "replaced" would teach the discriminator a falsehood.
        replaced = filled != original
```

- `sampled` is one drawn token for each hidden position.
- `filled` starts as a copy of the original batch, and the drawn tokens are written into the chosen positions. This is the text the discriminator will read.
- `replaced = filled != original` is rule A in one line. It compares the two grids position by position and is True only where the token really differs. A position that was not chosen is equal, so False. A chosen position where the draw hit the original is equal too, so False.

**Why no gradient reaches the generator.** [Chapter 04](04-neural-network-foundations.md) explains that a gradient follows the chain of operations backwards from the loss, and that it needs each operation to be smooth: a small change going in gives a small change coming out. Picking the position of the largest score is not like that. The result is a whole number, a token id, and a whole number cannot change a little. The chain is broken at the moment a token is drawn, and nothing the discriminator does later can be traced back through it.

`detach()` cuts the same chain a second time, on purpose. It hands `sample_tokens` a copy of the scores that is marked as not part of any chain. The comment says it plainly: the cut already exists, and `detach()` "says so explicitly". If someone later replaced the draw with something smooth, the `detach()` would still hold.

**The discriminator's loss.**

`training/pretrain.py`, method `ReplacedTokenDetector.losses`:

```python
        logits = self.discriminator_head(self.encoder(filled, mask)).squeeze(-1).float()
        real = mask.bool()
        discriminator_loss = F.binary_cross_entropy_with_logits(
            logits[real], replaced[real].float()
        )
```

- The encoder reads `filled` and returns one vector per token. The head turns each vector into one number, so `logits` has shape (B, T). A positive number means "I think this was replaced".
- `real` is True at real tokens and False at padding. `logits[real]` and `replaced[real]` keep only the real ones. `[CLS]` and `[SEP]` are real tokens and are included. They are never chosen (section 6), so their right answer is always "original".
- `binary_cross_entropy_with_logits` is the yes or no form of the cross entropy of chapter 04. It turns each number into a probability of "replaced" and charges the negative logarithm of the probability given to the true answer. A detector that says 50% everywhere pays `ln 2 = 0.69` per token.

**The one place where the two losses meet.** The comment above says the discriminator's loss never reaches the generator's *own* layers. The word "own" is doing work, because the embedding table is shared (section 11). The discriminator looks up every token of `filled` in it, so its loss does adjust the table. The generator's loss adjusts the same table by two routes, its lookup going in and its head's scores coming out. The table is therefore trained by both, and that is intended: it is what "sharing" means.

Checked for this chapter on a tiny model. After working backwards from the generator's loss alone, the token table has gradients, and the encoder's `project` layer and the discriminator's head have none. After working backwards from the discriminator's loss alone, the token table has gradients, and the generator's `project` layer and the bias of its head have none.

**Adding them up, and the 50.**

`training/pretrain.py`, method `ReplacedTokenDetector.forward`:

```python
        generator_loss, discriminator_loss, metrics = self.losses(corrupted, mask, chosen, original)
        loss = generator_loss + self.discriminator_weight * discriminator_loss
        return loss, {"loss": loss.item(), **metrics}
```

The weight comes from `TrainConfig`, and its comment gives the reason.

`training/pretrain.py`, class `TrainConfig`:

```python
    # How much the discriminator's loss counts against the generator's in
    # replaced token detection. Saying "original or replaced" is a much easier
    # question than "which of 16,000 tokens", so its loss is far smaller and
    # needs a large weight to matter.
    discriminator_weight: float = 50.0
```

The sizes, as arithmetic and from the smoke run's log (`runs/smoke_rtd/log.jsonl`, build session):

| | Generator's loss | Discriminator's loss | Ratio |
|---|---|---|---|
| Knowing nothing | `ln 16000 = 9.68` | `ln 2 = 0.69` | 14 to 1 |
| Smoke run, steps 61 to 80 | 8.12 | 0.30 | 27 to 1 |

Added without a weight at step 80, the discriminator's 0.30 would be 3.6% of the total, although the discriminator is the network that is kept. With the weight, the log's `loss` column is 8.12 plus 50 times 0.30, which is 23.19, and the discriminator's part is about two thirds of it.

Three honest limits about the number 50:

- Where it comes from. `PLAN.md` (section 5) says "discriminator loss weighted 50" and gives no source. It is the value used in the ELECTRA paper as far as general knowledge goes. Not verified by the project.
- Whether 50 is the best value for this small model. No other value has been tried. It is a field of `TrainConfig`, so trying one is a one line change, and a resume with a different value is refused (section 8).
- How much it changes. For layers that only one of the two losses reaches, AdamW rescales every update by the recent size of that weight's own gradients ([chapter 04](04-neural-network-foundations.md)), so multiplying a loss by a constant matters less than the number suggests. The weight has its say where the two losses meet: in the shared table, and in gradient clipping, which measures all gradients together. This is reasoning from the code and chapter 04, not a measurement.

Three tests in `tests/test_rtd.py`:

- `test_a_guess_equal_to_the_original_is_labelled_original` swaps `sample_tokens` for a function that returns exactly the original tokens, and demands that the share of replaced tokens is 0.0. Then it swaps in a function that returns a different token every time, and demands that the share equals the share of chosen positions. That is rule A from both sides.
- `test_discriminator_loss_does_not_reach_the_generator` works backwards from the discriminator's loss alone and goes through every weight of the generator and its head, the shared table left out. Each must have no gradient or a gradient of all zeros. It then checks that the encoder and the shared token table did receive one.
- `test_generator_loss_does_train_the_generator` is the other direction: after working backwards from the generator's loss alone, the generator's `project` layer has a gradient and the encoder's has none.

### 13.4 What goes wrong without it

- **Without rule A**, every lucky guess becomes a false entry in the answer key, and the better the generator gets, the more of them there are. A generator that guesses one hidden token in three correctly would make one third of all "replaced" labels false. (Arithmetic on a made up rate. The real generator in the 80 step smoke run is far below that.)
- **Without the cut**, the path does not exist today anyway, because tokens are whole numbers. The `detach()` and its test protect against a later change to how tokens are drawn. Then a loss that counts 50 times would start steering the generator. What that would do to the encoder is not measured here.
- **Without the weight**, the discriminator's loss would be a few percent of the number being minimised. See the limits above for how much that would change in practice.

## 14. Measuring a detector: precision, recall and F1 (CON-063)

### 14.1 The idea

The obvious way to score a detector is accuracy: the share of tokens it labels correctly. Here that number misleads badly, because the two answers are far from equally common. Roughly nine tokens in ten are originals.

Take 10 tokens of which 1 was replaced, and three detectors:

| Detector | Accuracy | Precision | Recall | F1 |
|---|---|---|---|---|
| Has given up: always says "original" | 90% | 0 | 0 | 0 |
| Panics: flags every token | 10% | 0.10 | 1.0 | 0.18 |
| Perfect | 100% | 1.0 | 1.0 | 1.0 |

The first detector finds nothing and scores 90%. A training log that showed accuracy would look healthy from the first step.

Two better questions:

- **Precision.** Of the tokens it flagged, what share really were replaced? It punishes false alarms.
- **Recall.** Of the tokens that really were replaced, what share did it flag? It punishes misses.

Each one alone can be gamed. Flag everything and recall is perfect. Flag only the one case you are sure of and precision is perfect. **F1** combines them so that both have to be good: `2 * precision * recall / (precision + recall)`. If either is near zero, F1 is near zero. For the detector that panics: `2 * 0.10 * 1.0 / 1.10 = 0.18`.

### 14.2 Why it matters here

The detector that has given up is not a thought experiment. Early in training it is the easiest thing for the discriminator to become, because "original" is right most of the time. `RUNBOOK.md` (section 5) warns that `f1` "can stay near 0 for the first few thousand steps", and the 80 step smoke run below shows exactly that state. You need a number that reads 0 when nothing is being found, or you will watch a dead run for hours and think it is working.

About "nine in ten". The docstring of `detection_scores` and the runbook use that round figure. In the smoke run's log the share of replaced tokens (`replaced_share`) is 0.143 to 0.146, so there always answering "original" would score between 85% and 86%. The share of replaced tokens falls as the generator gets more guesses right, since a right guess is an original (section 13). Nine in ten is where it ends up if the generator gets about a third right. That is arithmetic, not a measurement of a long run.

### 14.3 How this project does it

`training/pretrain.py`, function `detection_scores`:

```python
    real = mask.bool()
    flagged = (logits > 0) & real
    hits = (flagged & replaced).sum().item()
    precision = hits / max(1, int(flagged.sum().item()))
    recall = hits / max(1, int((replaced & real).sum().item()))
    f1 = 2 * precision * recall / (precision + recall) if hits else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}
```

- `flagged` is True where the discriminator's number is above 0, which means it gives "replaced" more than a 50% chance, and the token is real. Padding is never counted.
- `hits` counts the tokens that were flagged and really were replaced.
- `precision` divides the hits by everything flagged. `recall` divides them by everything really replaced.
- The two `max(1, ...)` guard against dividing by zero. A detector that flags nothing gets a precision of 0, not an error.
- `if hits else 0.0` guards F1 the same way: with no hits, precision plus recall is 0.

`losses` puts these three numbers into the dictionary it returns, next to `generator_loss`, `discriminator_loss`, `masked_accuracy` (the share of hidden positions where the generator's top choice is right) and `replaced_share`. `forward` adds `loss`. The trainer does not know these names. `Trainer.run` and `Trainer.evaluate` average whatever the model reports, so the log of this method simply has more columns, and each also appears with `validation_` in front on the lines that carry validation numbers.

**The smoke run.** The build session ran 80 steps of this method on the real corpus, on the 4 vCPU cloud machine, CPU only. Settings read for this chapter from the checkpoint: batch size 32, warmup 15 steps, a log line every 20 steps, validation on 4 batches. The log, `runs/smoke_rtd/log.jsonl` on that machine (not in git):

| Step | Loss | Generator loss | Discriminator loss | Masked accuracy | Replaced share | Precision | Recall | F1 | Tokens per second |
|---|---|---|---|---|---|---|---|---|---|
| 20 | 30.56 | 9.46 | 0.422 | 0.024 | 0.146 | 0.176 | 0.034 | 0.035 | 6,280 |
| 40 | 23.96 | 8.71 | 0.305 | 0.063 | 0.144 | 0.260 | 0.034 | 0.053 | 6,918 |
| 60 | 23.24 | 8.31 | 0.299 | 0.069 | 0.144 | 0.329 | 0.023 | 0.040 | 6,400 |
| 80 | 23.19 | 8.12 | 0.302 | 0.062 | 0.143 | 0.050 | 0.0001 | 0.0002 | 581 |

(Each number is the average over the 20 steps before it. On validation text, at steps 40 and 80: generator loss 8.49 and 8.14, discriminator loss 0.2937 and 0.2995, precision, recall and F1 all 0.)

How to read it:

- **The generator is learning.** Its loss went from 9.46 to 8.12, against 9.68 for guessing. The masked language model's smoke run was at 7.00 by step 80 (section 9). Slower is what one would expect from a network a quarter as wide, but the two smoke runs had different settings, so this is not a fair comparison of the methods.
- **The discriminator has given up, for now.** F1 never got above 0.053 and is 0 on validation text. By the last 20 steps it flags almost nothing: recall 0.0001.
- **Its loss alone would have fooled you.** 0.30 looks like good progress from 0.69. Arithmetic: a detector that looks at nothing and gives every token the same 14.5% chance of being replaced pays 0.414. So 0.30 means it has picked up something about which tokens are suspicious (what, was not inspected), but not enough to push any token over the 50% line. Only F1 says that it is finding nothing yet.
- **Nothing here is a verdict.** 80 steps is less than a thousandth of the default plan, and the learning rate of an 80 step plan has already fallen to zero by the last line. The run shows that the method runs end to end on real data without an error.

Two things in the table to know about. The last line's 581 tokens per second covers 20 steps that took about 100 seconds (from the `hours` column of the log). The log does not say why, and it was not investigated. And each of precision, recall and F1 is averaged over steps separately. So the F1 in a line is the average of each step's F1, not what the formula gives from the line's averaged precision and recall. On the first line the formula would give 0.057, and the log says 0.035.

Two tests in `tests/test_rtd.py`:

- `test_detection_scores_expose_a_discriminator_that_has_given_up` is the table of 14.1 as code: 10 tokens, 1 replaced. Always "original" must give exactly 0 for all three scores. A perfect detector must give an F1 of 1.0. Flagging everything must give a recall of 1.0 and a precision of 0.1.
- `test_detection_scores_ignore_padding` gives two real tokens and two padding positions with high scores on the padding. F1 must still be 1.0, so padding is neither a hit nor a false alarm.

### 14.4 What goes wrong without it

With accuracy in the log, a discriminator that never flags anything shows 85% to 90% from the first line (the share of originals), and it keeps showing that for as long as you care to wait. With the loss alone you see a number that fell and then went flat, which is also what a healthy early run looks like. The runbook's instruction for this method is therefore one line: watch `f1`.

`PLAN.md` (section 5) asked for exactly this: "Logged metric is F1 on replaced tokens, not accuracy." The code does it.

## 15. Why the detector tests use grouped tokens (CON-064)

### 15.1 The idea

A learning test trains a tiny model on a made up corpus for a few seconds and demands that a score moves. Section 1.5 showed the pair that guards the masked language model. For such a test to mean anything, two things must hold:

1. **The toy task must be easy for a tiny model, for the skill being tested.** A task that suits one skill can be close to impossible for another.
2. **The score must depend only on the part under test.** If it also depends on how far some other part has got, the test passes or fails for reasons that have nothing to do with a bug.

When a learning test fails there are always two suspects, the model and the test. This section is about a case where the test was the guilty one, and where the first explanation of why was only half right. The full story, with what was tried in which order, is BUG-006 in [chapter 13](13-bugs-and-known-gaps.md). Here the point is the two design rules above, how the tests in `tests/test_rtd.py` follow them, and what those tests still leave unproved.

### 15.2 Why it matters here

Replaced token detection has more ways to fail silently than the masked language model (sections 12 and 13), so it needs learning tests even more. And a wrong learning test costs twice. If it fails for no good reason, hours go into hunting a bug that is not there. If it is then loosened until it passes, the next real bug walks through.

### 15.3 How this project does it

**The corpus that suits filling in blanks.** The tests of the masked language model use a corpus in which each token is the previous one plus one (the fixture `corpus_path` in `tests/test_pretrain.py`):

```text
... 17 18 19 20 21 22 ...
```

Filling a blank there is easy to learn: look at a neighbour and add one. Detecting a wrong token is a different job. For every token the model must decide whether it equals its neighbour plus one, and nothing about a token alone makes it look out of place. Every token is as normal as every other.

The message of commit d331a8f records what happened when the detector was first tested on that corpus: "the discriminator barely learned in 4,000 steps, which looked like a bug. It was the test: telling a wrong token there means comparing two arbitrary symbols, which is far harder than filling a blank."

That put the whole failure down to the corpus. The message of commit f9a945b takes it back in part: "That corpus is slower for a detector, but not the whole story: with the real generator the discriminator's F1 stays near zero on both toy corpora, because the generator's mistakes soon become too plausible to spot." Commit 48cc5b9 takes back the rest: measured with random replacements, the plus one corpus is not slower either. "The corpus was never the obstacle."

So there are two things to keep apart, one for each design rule: the corpus and the generator. The rest of this section takes them in that order. The measurements further down show that the generator is the one that decides.

**The corpus that suits detecting.**

`tests/test_rtd.py`, fixture `corpus_path`:

```python
    rng = np.random.default_rng(0)
    tokens: list[int] = []
    offsets = [0]
    for _ in range(400):
        group = int(rng.integers(GROUPS))
        length = int(rng.integers(20, 40))
        members = FIRST_NORMAL_ID + group * GROUP_SIZE + rng.integers(0, GROUP_SIZE, size=length)
        tokens.extend([*members.tolist(), SEP_ID])
        offsets.append(len(tokens))
```

The 56 ordinary tokens are split into 4 groups of 14. Each of the 400 documents picks one group and is 20 to 39 tokens drawn at random from that group alone:

```text
a document of group 0     7 12  5 16  9  9 14 ...        ids 5 to 18 only
a document of group 2    40 33 46 35 41 38 ...           ids 33 to 46 only
with one token replaced   7 12  5 41  9  9 14 ...        41 belongs to group 2
```

(Made up examples in the pattern the fixture produces. Ids 0 to 4 are the special tokens, so the ordinary ones start at 5.)

Now a wrong token can stand out. A token from another group does not belong, and "which group is this token in" is something a tiny model can store in its token vectors. The fixture's docstring says how fast that is learned, and under which condition.

`tests/test_rtd.py`, fixture `corpus_path`:

```python
    """400 documents, each drawn from one of four groups of tokens.

    A token from another group does not belong, which a small detector
    learns in about a thousand steps when the replacements are random.

    The fixture in test_pretrain.py (each token is the last one plus one)
    would have done as well: with random replacements the same detector
    reaches F1 0.64 there in 1,000 steps and 0.91 in 4,000. It was blamed
    for the detector not learning before that had been measured. What
    stops the detector on both corpora is the real generator.
    """
```

Note the condition: "with random replacements". The docstring makes no claim that the detector learns from the generator's own guesses; it says the opposite. Until commit 48cc5b9 this docstring said the detector "needs several thousand" steps on the plus one corpus. The table further down shows why that was taken out.

**Testing the generator on it.** `test_generator_learns_which_tokens_go_together` trains the whole model for 500 steps and looks only at the generator's loss on held back documents. Its comment gives the yardstick: guessing over all 56 tokens costs `ln 56 = 4.03`, and knowing the group narrows it to 14 tokens, `ln 14 = 2.64`. The test demands a start above 3.9 and a fall of more than 0.4. Run for this chapter at f9a945b (the test's own steps with the evaluation numbers printed, on one CPU thread): 4.11 before and 3.50 after.

**Testing the discriminator on it, with the generator taken out.**

`tests/test_rtd.py`, test `test_discriminator_learns_to_spot_tokens_that_do_not_belong`:

```python
    monkeypatch.setattr(
        "training.pretrain.sample_tokens",
        lambda logits: torch.randint(FIRST_NORMAL_ID, VOCAB, (len(logits),)),
    )
    corpus = Corpus(corpus_path, 16, seed=0, validation_share=0.1)
    trainer = Trainer(corpus, TINY, learning_config(1000), None, CPU)
    before = trainer.evaluate()
    trainer.run()
    after = trainer.evaluate()
    # Over three seeds at 1,000 steps: F1 0.62 to 0.82, precision 0.94 to
    # 0.98, loss 0.74 down to 0.15 to 0.24. The bars leave room for that spread.
    assert after["validation_discriminator_loss"] < before["validation_discriminator_loss"] / 2
    assert after["validation_precision"] > 0.8
    assert after["validation_f1"] > 0.4
```

`monkeypatch` is pytest's tool for swapping one function for another during a single test. Here `sample_tokens` is swapped for a function that ignores the generator's scores and returns a token picked evenly at random from the 56. The generator still runs and still learns, but its guesses are thrown away.

The reason is the second design rule. The test's docstring states it, and then states what the test cannot show.

`tests/test_rtd.py`, test `test_discriminator_learns_to_spot_tokens_that_do_not_belong`:

```python
    """With the generator swapped for random guesses, so the task stays the same throughout.

    A real generator soon learns the groups and only makes mistakes inside the
    right group, which nothing can detect. On these toy corpora the
    discriminator's F1 then stays near zero, so a test built on the real
    generator would show nothing. Random replacements land in the wrong
    group three times in four.

    What this does not show: that the discriminator learns from the real
    generator's guesses. Only a run on real text can show that.
    """
```

In a document of group 0, a 12 swapped for a 9 is still a group 0 token in a document of random group 0 tokens. No detector can see it. That is what "too plausible to spot" means on this corpus.

Until commit f9a945b this docstring said something milder: that the real generator made the discriminator's score "depend on how far the generator has got, and a test built on it flaky". Flaky would mean it sometimes passes. The corrected text says the score stays near zero, so such a test would never show anything. The table below agrees with the corrected text.

Arithmetic on what random replacements give, with 56 tokens in 4 groups:

| A random guess is | Chance | Labelled | Can it be detected? |
|---|---|---|---|
| the original token | 1 in 56 | original (section 13) | nothing to detect |
| another token of the same group | 13 in 56 | replaced | no |
| a token of another group | 42 in 56, three in four | replaced | yes |

So a detector that catches every wrong group token and nothing else has a precision of 1.0, a recall of 42 in 55 (0.76) and an F1 of 0.87. That is the ceiling on this corpus, and the test's three bars (loss more than halved, precision above 0.8, F1 above 0.4) sit below it.

**How the bars were set.** The comment above the assertions gives the spread the bars must leave room for: over three seeds at 1,000 steps, F1 from 0.62 to 0.82, precision from 0.94 to 0.98, and a loss that falls from 0.74 to between 0.15 and 0.24. The comment does not say which seeds.

Until commit f9a945b the F1 bar was 0.6, and the message of commit d331a8f said that with random replacements the discriminator "reaches F1 0.81 in 1,000 steps". The message of f9a945b corrects both: "That was one run. Over three seeds it is 0.62 to 0.82, and the test's bar of 0.6 was too close." A bar 0.02 under the worst of three runs will fail one day on another seed or another machine, with nothing wrong in the code. The bar of 0.4 is well under the spread, and still far from 0, which is what a detector that has given up scores (section 14).

Why three bars and not the loss alone. Arithmetic: in these runs about 12.5% of the real tokens are replaced (the `replaced_share` on held back documents was 0.125 in the grouped runs with random guesses below). A detector that looks at nothing and gives every token a 12.5% chance pays a loss of 0.377. Half of the starting loss of 0.74 is 0.37. So the loss bar is passed by a detector that has learned little more than how rare a replacement is. The precision and F1 bars are the ones that demand it finds the right tokens.

Run for this chapter at f9a945b: the test's own steps with the numbers printed, on one CPU thread, with `TrainConfig.seed` set to 0, 1 and 2. Seed 0 is the test as committed.

| Seed | Loss before | Loss after | Precision | Recall | F1 |
|---|---|---|---|---|---|
| 0 | 0.743 | 0.181 | 0.921 | 0.642 | 0.755 |
| 1 | 0.739 | 0.222 | 0.987 | 0.488 | 0.650 |
| 2 | 0.726 | 0.221 | 0.961 | 0.482 | 0.640 |

All three clear the bars with room. They are close to the comment's spread and not inside it everywhere: the precision for seed 0 is 0.921, under the comment's 0.94. Which seeds and which machine gave the comment's numbers is not recorded, so the two sets cannot be compared exactly.

**What a wider look shows.** To put numbers next to the two causes, a tiny model was trained for this chapter at f9a945b on both corpora, with the generator's own guesses and with random ones. One run each, on one CPU thread, a plan of 4,000 steps with the settings of the test's `learning_config`, a tenth of the documents held back, and for each corpus the tiny model of its own test file (the two differ in the number of attention heads, 2 against 4, and by one vocabulary entry). The number is F1 on held back documents:

| Corpus | Replacements come from | Step 1,000 | Step 2,000 | Step 4,000 |
|---|---|---|---|---|
| Plus one | the generator | 0.002 | 0.000 | 0.000 |
| Plus one | random guesses | 0.796 | 0.849 | 0.893 |
| Grouped | the generator | 0.002 | 0.000 | 0.000 |
| Grouped | random guesses | 0.822 | 0.835 | 0.851 |

In the two runs with the generator's own guesses, its top choice on held back documents was right 4%, 41% and 64% of the time on the plus one corpus (at steps 1,000, 2,000 and 4,000), and 9%, 8% and 7% on the grouped corpus, where 1 in 14 is 7.1%.

What can be read from it, with the caution that each cell is a single run:

- **The generator is the decisive cause.** With the generator's own guesses the detector finds nothing on either corpus in 4,000 steps. With random guesses it learns on both. That is the corrected account of commit f9a945b, and it is what the test's docstring now says.
- **Why, on the grouped corpus.** The generator learns the groups: from step 1,000 on its top choice is right about 1 time in 14, which is what knowing the group and nothing more gives. Its mistakes then stay inside the group, where nothing can tell them from an original.
- **Why, on the plus one corpus.** The commit message gives one reason for both corpora: the generator's mistakes "soon become too plausible to spot". On the plus one corpus a wrong token is never truly invisible, because the neighbours fix the right one. What the generator's wrong guesses look like there was not inspected for this chapter. So for this corpus the reason is the commit message's, not verified here.
- **These runs do not show the plus one corpus to be slow.** With random guesses it reaches 0.80 at step 1,000, against 0.82 on the grouped corpus. A second check for this chapter, three seeds per corpus on the test's own 1,000 step plan: F1 from 0.61 to 0.75 on the plus one corpus (precision 0.88 to 0.91), and 0.64 to 0.76 on the grouped corpus (the table above). Before commit 48cc5b9 the fixture's docstring said the detector "needs several thousand" steps on the plus one corpus, and the message of f9a945b calls that corpus "slower for a detector". In plain F1 these runs do not show that, and 48cc5b9 removed the claim from the docstring. There is one reading under which it holds. The ceiling on the grouped corpus is 0.87, and the detector is at 0.82 by step 1,000, so it is nearly done. On the plus one corpus every wrong token can in principle be found, so the ceiling is close to 1.0 (reasoned from the corpus, not measured), and the detector is still climbing at step 4,000. The settings behind the docstring's sentence are not recorded, so which reading was meant cannot be settled from the repository.

### 15.4 What goes wrong without it

- **With the detector tested on the plus one corpus and the real generator**, the test fails although nothing is broken. That is what happened first (BUG-006).
- **With the real generator left in on the grouped corpus**, the table above shows an F1 of 0.00. No bar above zero would pass, and a test with no bar proves nothing.
- **With a bar set just under one run's result**, the test fails sooner or later on a seed or a machine where nothing is wrong. That was the bar of 0.6 until commit f9a945b.
- **With no learning test at all**, every other test in `tests/test_rtd.py` checks one mechanism (a label, a gradient, a count). None of them shows that the discriminator can learn anything.

The limit of what is there, in the docstring's own words: "What this does not show: that the discriminator learns from the real generator's guesses. Only a run on real text can show that." The one test in which the discriminator learns uses random replacements. On both toy corpora its F1 with the real generator stays near zero (the table above). On the real corpus the only evidence is the 80 step smoke run, where F1 is 0 on validation text (section 14), and 80 steps are far too few to judge by. The message of commit f9a945b sums it up: "No run so far shows the discriminator learning from the real generator." Whether real text gives the discriminator more to find than a toy corpus does is not verified. The `f1` column of the first long run will show it (GAP-022 in [chapter 13](13-bugs-and-known-gaps.md)), and it is listed under [Observations](#observations).

## 16. Running replaced token detection on Colab

### 16.1 The idea

Colab is a free hosted notebook service that lends a machine with an NVIDIA GPU for a few hours. The machine is wiped when the session ends, and a free session can end without warning. So the rule for working there is simple: anything you want to keep must live somewhere else. Here that is Google Drive, which Colab can attach to the machine as a folder.

A notebook is a file of cells, some text and some code, that are run from top to bottom. `notebooks/pretrain_colab.ipynb` is built so that the first session and every later one are the same act: open it, run every cell from the top.

**The notebook has not been run on Colab yet** (GAP-020 in [chapter 13](13-bugs-and-known-gaps.md)). It was added in commit b35f6d1 with no stored output (checked for this chapter: none of its 9 code cells has an output or a run number), and the repository holds no GPU log. Everything below describes what the cells say, read against the code. None of it has been watched working.

### 16.2 Why it matters here

The machine this project is built on has no GPU, and on its CPU the default plan would take about 46 hours for this method (section 9). The plan gives the second method to a free Colab T4 GPU in sessions of about 3.5 hours (`PLAN.md`, section 2.1). Everything in sections 5, 6 and 8 that makes a run resumable was built with this in mind: a session that dies must cost time and nothing else.

### 16.3 How this project does it

`RUNBOOK.md`, section 5, gives the steps for a person: open the notebook in Colab from GitHub, set the runtime to a T4 GPU, run the cells from the top, and after a disconnect do the same again. It also says which columns of the log to watch (section 14).

The notebook has 18 cells, 9 of them code. In order:

| Part | What its code does | Where this chapter explains it |
|---|---|---|
| Top | Prints the GPU's name and memory and the Python and PyTorch versions, and stops with a clear message if there is no GPU | section 1.4, the device |
| 1. Drive and code | Attaches Google Drive. Makes the folders `MyDrive/sentext/runs/rtd` and `MyDrive/sentext/data`. Clones the code to `/content/SenText` if it is not there, pulls the newest version and prints the commit it is on | |
| | Installs the package with `pip install -e . --no-deps`, then the `datasets` library | see the note on versions below |
| 2. Tests first | Runs four test files: `tests/test_bpe.py`, `tests/test_encoder.py`, `tests/test_pretrain.py`, `tests/test_rtd.py` | sections 1.5 and 15 |
| 3. The corpus | If `corpus.bin`, `corpus.offsets.npy` and `corpus.meta.json` are all on Drive, copies them to the machine. If not, runs `check`, `corpus` and `encode` and copies the three results to Drive. Prints the meta file | sections 2 to 4 |
| 4. Measure the speed | `python -m training.pretrain benchmark --objective rtd` | section 9 |
| 5. Train | `python -m training.pretrain train --objective rtd --run-dir "$RUN" --steps $STEPS --max-hours 3.4 --checkpoint-every 2000`, with `RUN` set to the Drive folder | sections 8 and 9 |
| 6. Is it learning | `python -m training.probe "$RUN/last.pt"` | section 10 |
| 7. Results | Text only: where the files are, and to download `last.pt` for the next training stage | |

Where each file lives:

| File | Where | Survives the end of a session? |
|---|---|---|
| The code | `/content/SenText`, cloned fresh | No. Cloned again next time |
| The encoded corpus and its meta file | `data/` on the machine, and a copy in `MyDrive/sentext/data/` | The Drive copy does |
| `last.pt`, `log.jsonl`, the probe's result files | `MyDrive/sentext/runs/rtd/`, written there directly | Yes |
| The text corpus `data/corpus.txt` (1.56 GB) | on the machine only | No. It is only needed to encode |

How the earlier sections fit together here:

- **The same command starts and continues.** The train cell passes the Drive folder as `--run-dir`. `Trainer.__init__` finds `last.pt` there in a later session and loads it (section 8).
- **`STEPS` must be chosen once.** The notebook's text says to set it to the total for all sessions and not to change it. If you do change it, `Trainer.load` refuses with the message about the learning rate schedule (section 8).
- **`--checkpoint-every 2000` is allowed to differ** from the default 500, because it is one of the four settings a resume does not compare. A dead session loses at most the steps since the last multiple of 2,000.
- **`--max-hours 3.4`** makes the run stop and save by itself before a session of about 3.5 hours is cut off. It is not a setting of the run, so the next session continues the same plan.
- **The meta file travels with the corpus.** All three corpus files are copied to Drive and back together. In a later session the code is pulled fresh, the tokenizer is hashed again, and check 1 of section 8 compares it with the hash in the meta file from Drive. If the tokenizer in the repository changed in between, training refuses to start, and so does the benchmark. The notebook does not handle that case by itself: its corpus cell would still find the old three files on Drive and copy them. The fix would be to delete them from Drive so that the cell builds them again.

**A note on versions.** On every other machine the packages come from the lock file with hashes ([chapter 12](12-tech-stack-and-working-rules.md)). The notebook does not use it. `--no-deps` installs the package without its dependencies, so that Colab's own PyTorch, which has GPU support, is kept (the notebook's text gives that reason). `pip install -q -U datasets` then installs the newest `datasets` release of that day. So the Colab run trains with whatever versions Colab has, and the first cell prints them. `PLAN.md` (section 3) expects Python 3.13 and torch 2.14.1 there. That is the plan's statement about Colab, not verified here, and the lock pins torch 2.15.0.

### 16.4 What goes wrong without it

- Without Drive, a session that ends takes the checkpoint with it, and every session starts from step 0.
- Without the corpus copy on Drive, every session spends its first minutes rebuilding and encoding the corpus (the notebook's text says around ten minutes; not verified).
- Without the tests cell, a fault introduced by Colab's different versions would show up hours into a run, or never.

What is not verified, because the notebook has not run:

- that the clone address works (`github.com/I-can-do-everything/SenText`, see [chapter 01](01-the-big-picture.md) on the repository's name)
- that the code runs on Colab's versions of Python, PyTorch and `datasets`, and that the corpus built there has the same 367,018,284 tokens
- the times the notebook quotes: about two minutes for the tests, around ten minutes for the corpus
- the speed on a T4, and with it how many steps fit in a session
- half precision. On an NVIDIA GPU the trainer switches to 16 bit numbers ([chapter 04](04-neural-network-foundations.md)). Neither method has ever executed that path, and for this method it is the path that the 32 bit conversions of section 12 exist for (GAP-002 in [chapter 13](13-bugs-and-known-gaps.md))
- that writing a temporary file and renaming it (the atomic write of section 8) behaves the same on a mounted Drive folder as on a local disk

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` expected a corpus of about 250 to 300 million tokens, roughly 1.2 GB of text and about 600 MB of token ids. The code built 367,018,284 tokens, 1.56 GB of text and 734 MB of token ids. The built numbers are what `RUNBOOK.md` states and what is on disk.

> **Docs and code differ.** `PLAN.md` puts DynaSent and politeness text into pretraining. The code (`corpus_texts` in `training/data.py`) uses GoEmotions train and Amazon polarity train only.

> **Docs and code differ.** `PLAN.md` mentions recorded checksums for the datasets. The code has none for the datasets. It pins dataset revisions by commit hash. The one file it does hash is the tokenizer, to tie the encoded corpus and the checkpoints to it (sections 4 and 8).

> **Docs and code differ.** `PLAN.md` says "a test keeps dev and test text out of the pretraining corpus". The code has a test of the filter function on five hand written strings (`tests/test_data.py`), and no test that looks at the real corpus. A one off scan for this chapter found 0 leaked lines.

> **Docs and code differ.** Gate G0 in `PLAN.md` asks for three things: one batch can be memorised, "a kill and resume reproduces the loss curve", and "masked token accuracy rises in a 2,000 step run". The first is a test. The second is tested more strictly than planned (identical weights, not a similar curve, and for both methods) but with a clean stop, not a kill. The third has not been done: the only runs on the real corpus are the 120 step and 80 step smoke runs, and `test_training_learns_the_pattern` runs 1,500 steps on a toy corpus.

> **Docs and code differ.** `PLAN.md` gives the encoder 5,256,704 parameters. The encoder built by the code has 5,257,216, which is 512 more. [Chapter 06](06-the-transformer-encoder.md) adds them up and explains the 512. With the masked token head, the masked language model has 5,306,368. The replaced token detection model has 5,556,161.

> **Docs and code differ.** The message of commit d331a8f says that with random replacements the discriminator "reaches F1 0.81 in 1,000 steps", and it puts the first failure of the detector's test down to the toy corpus. Both statements are corrected by the message of commit f9a945b. The 0.81 was a single run: over three seeds it is 0.62 to 0.82, and the test's F1 bar went from 0.6 to 0.4. And the corpus is "not the whole story": with the real generator the discriminator's F1 stays near zero on both toy corpora. The code and the docstrings in `tests/test_rtd.py` at f9a945b say the corrected version, and that is what [section 15](#15-why-the-detector-tests-use-grouped-tokens-con-064) teaches. A commit message cannot be edited afterwards, so the old one still reads as it did.

> **Docs and code differ.** Until commit f9a945b the docstring of `sample_tokens` said that in 16 bits "the noise overflows to infinity". The code never had an overflow: the two guard values round to exactly 0 and 1 in 16 bits, and the logarithm of 0 is infinite. The docstring now says that ([section 12](#12-sampling-the-generators-guesses-con-061)).

> **Docs and code differ.** `PLAN.md` (section 2.2) expects the second method's checkpoints to be "about 60 MB". The smoke run's checkpoint is 66,825,092 bytes, about 67 MB.

On replaced token detection itself the plan and the code agree. `PLAN.md` (section 5) asks for a generator at a quarter of the width with a hidden size of 64, shared token and position embeddings, a discriminator loss weighted 50, F1 as the logged number, and tests for four silent mistakes. All of that is in `training/pretrain.py` and `tests/test_rtd.py` (sections 11 to 14).

A comment that used to disagree with a measurement no longer does. The claim in `MaskedLanguageModel.forward` that scoring every position costs "far more than the encoder itself" was replaced in commit 36356f7 by measured numbers ([section 7](#7-vocabulary-logits-only-at-the-masked-positions-con-046), BUG-005 in [chapter 13](13-bugs-and-known-gaps.md)).

`DATA.md` says "417,081 held out texts". To be exact, 417,483 rows are read and they have 417,081 distinct fingerprints. This is a matter of wording and not a disagreement.

## Observations

Found while writing this chapter. Where [chapter 13](13-bugs-and-known-gaps.md) has an id for one, it is named. The others are candidates for it.

Three observations from the first version of this chapter led to fixes, and the fixes are now taught above: a test that never called the batcher (BUG-004, section 5), a comment that claimed more than was measured (BUG-005, section 7), and a resume that compared only two settings (BUG-007, section 8).

1. **No run yet shows the discriminator learning from the real generator.** The one test in which it learns swaps the generator's guesses for random ones. With the real generator, F1 stayed near 0 for 4,000 steps on both toy corpora (section 15, one run each) and is 0 after the 80 steps of the smoke run on real text (section 14). Real text has far more structure than a toy corpus, and `RUNBOOK.md` says F1 can stay near 0 for the first few thousand steps. So this is not a sign of a fault. It is the thing to watch first in the real run, with the probe as the judge. Related: GAP-022.
2. **Exact resume is proved on CPU only** (GAP-002, and GAP-021 for the second method). Both resume tests use the CPU. On NVIDIA the GPU's random state is saved too, but no test has run there. On the Apple GPU nothing specific to that device is saved, and whether its dropout and its sampling follow the saved CPU random state is not verified. The data and the masking would be identical on any device, because they are computed on the CPU from the step number.
3. **A stop in the middle of a step** (GAP-018). The tests stop between steps with `stop_at`. Ctrl-C can arrive at any point inside `train_step`, for example after the optimizer has changed the weights and before `self.step += 1`. The checkpoint written right after would then hold weights one update ahead of its step counter. The resumed run would work, and would not be bit for bit the uninterrupted one. This is reasoning from the code, not something observed.
4. **The corpus check runs only from the command line.** `check_corpus_matches_tokenizer` is called in `main`. `Trainer` and `Corpus` do not call it, and a `TrainConfig` built by hand has an empty `tokenizer_sha256` unless one is given (the comment says "Empty in tests"). Code that builds a trainer directly gets neither check.
5. **The probe does not look at the hash.** `training/probe.py` loads the tokenizer from its default path and never compares it with the `tokenizer_sha256` stored in the checkpoint. A checkpoint probed with the wrong tokenizer would give low scores and no error. Its result file also does not record `--sample`, which is why the two probe tables in section 10 cannot be compared.
6. **Evaluation no longer disturbs a run, except on the Apple GPU.** Until commit f9a945b each evaluation of the second method used up random numbers that training would otherwise have drawn, so how often a run evaluated changed its weights (BUG-008, taught in [section 8](#8-checkpoints-and-exact-resume-con-047)). It now runs on its own fixed seed and puts the stream back, which also means two validation lines of this method are on exactly the same filled in text. PyTorch gives no way to read the Apple GPU's stream, so there it cannot be put back (GAP-021).
7. **An old checkpoint is tied to nothing.** `load` skips any setting the checkpoint does not record. That keeps checkpoints from before commit b18bb3a usable, and it means such a checkpoint is never compared with a tokenizer.
8. **The half precision sampling test does not prove the conversion is needed.** Run for this chapter on a CPU: a copy of `sample_tokens` without the line `logits = logits.float()` still returns valid ids on half precision input, though the noise then contains minus infinity now and then (section 12). Since commit f9a945b the test is named `test_sampling_accepts_half_precision_logits` and its docstring says exactly this. Whether the fault would show on an NVIDIA GPU is not verified.
9. **The discriminator's learning test depends on the seed more than its first version allowed for.** Over three seeds at 1,000 steps its F1 is 0.62 to 0.82 (the comment in the test). The bar was 0.6 until commit f9a945b and is 0.4 now, with precision above 0.8 and the loss more than halved (section 15).
10. **A drawn token can be a special token.** The generator's head scores all 16,000 ids, the five special ones included, and nothing removes them before sampling. A `[PAD]` or `[MASK]` could in principle be written into the text the discriminator reads. They are never a right answer, so a trained generator has no reason to pick them. Reasoned from the code, not observed.
11. **The logged F1 is an average of per step F1 values**, not the F1 of the pooled counts (section 14). Two logs are comparable with each other. A logged F1 is not exactly comparable with one computed over a whole evaluation set at once.
12. **The log can hold a step twice** (GAP-018). `log.jsonl` is opened for appending. After a hard kill the run resumes from the last checkpoint (up to 499 steps back, or 1,999 with the notebook's setting) and logs those steps again. Anything that plots the log should keep the last line for each step.
13. **Validation is review text only** (GAP-019), because the validation share is the end of the corpus and the reviews are written last ([section 4](#4-the-corpus-on-disk-con-043)).
14. **Tests that skip instead of fail.** `tests/test_pretrain.py`, `tests/test_rtd.py` and `tests/test_probe.py` are skipped when PyTorch is not installed. They run in CI only in the `train-tests` job added in commit c9dd596.
15. **Reddit text is a small part of the corpus.** At most 43,410 of 3,642,325 documents, about 1.2% (GAP-004). The probe's second task is on Reddit comments.
16. **The Colab run is outside the lock file, and the notebook has not been run** (GAP-020, [section 16](#16-running-replaced-token-detection-on-colab)).

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-040 | Self supervised learning and the masked language model | [Section 1](#1-self-supervised-learning-and-the-masked-language-model-con-040) |
| CON-041 | Datasets pinned to exact revisions | [Section 2](#2-datasets-pinned-to-exact-revisions-con-041) |
| CON-042 | Leakage: keeping benchmark text out of the corpus with fingerprints, and dropping repeats | [Section 3](#3-leakage-fingerprints-and-dropped-repeats-con-042) |
| CON-043 | The corpus on disk: one uint16 array, a [SEP] after each document, an offsets file, a memory map, a meta file naming the tokenizer, the validation share | [Section 4](#4-the-corpus-on-disk-con-043) |
| CON-044 | Batches that depend only on the step number: full windows on even steps, document starts cut to a random length on odd steps | [Section 5](#5-batches-that-depend-only-on-the-step-number-con-044) |
| CON-045 | Masking: 15%, the 80/10/10 rule, special tokens never chosen, at least one position | [Section 6](#6-masking-con-045) |
| CON-046 | Computing vocabulary logits only at the masked positions | [Section 7](#7-vocabulary-logits-only-at-the-masked-positions-con-046) |
| CON-047 | Checkpoints and exact resume: what is saved, the atomic write, which changed settings a resume refuses, the tokenizer hash that ties corpus and checkpoint together, the tests that prove a resumed run matches | [Section 8](#8-checkpoints-and-exact-resume-con-047) |
| CON-048 | Measuring speed and sizing the schedule | [Section 9](#9-measuring-speed-and-sizing-the-schedule-con-048) |
| CON-049 | The linear probe and the untrained baseline | [Section 10](#10-the-linear-probe-and-the-untrained-baseline-con-049) |
| CON-060 | Replaced token detection: a small generator fills the blanks, the encoder (the discriminator) judges every token, and only the encoder is kept | [Section 11](#11-replaced-token-detection-a-generator-and-a-discriminator-con-060) |
| CON-061 | Sampling the generator's guesses: drawn in proportion, not the top choice, with the Gumbel max trick, in 32 bit | [Section 12](#12-sampling-the-generators-guesses-con-061) |
| CON-062 | What counts as replaced, and keeping the two losses apart: a right guess is an original, no gradient from the discriminator into the generator's own layers, the weight of 50 | [Section 13](#13-what-counts-as-replaced-and-keeping-the-two-losses-apart-con-062) |
| CON-063 | Measuring a detector: precision, recall and F1, and why accuracy misleads when nine tokens in ten are originals | [Section 14](#14-measuring-a-detector-precision-recall-and-f1-con-063) |
| CON-064 | Why the detector tests use grouped tokens: a toy task must suit the skill under test, and a test's score must not depend on another part's progress | [Section 15](#15-why-the-detector-tests-use-grouped-tokens-con-064) |

Section 16 (running on Colab) teaches no new concept. It applies CON-043, CON-047 and CON-048.

All concept ids of the project are listed in [chapter 14](14-concept-index.md).

## Check your understanding

1. The checkpoint stores no position in the corpus and nothing about which tokens were hidden. Why can a resumed run still see exactly the data it would have seen?
2. You started a run with `--steps 100000`. At step 40,000 you restart the command with `--steps 60000 --checkpoint-every 2000`. What happens? What would have happened with `--checkpoint-every 2000` alone, and why are the two treated differently?
3. On the smoke checkpoint the probe gave 0.642 for an untrained encoder on Amazon polarity, where always answering the commoner class gives 0.512. What does that tell you about comparing a pretrained encoder with the majority baseline only?
4. At a hidden position whose original token is "lasts", the generator happens to draw "lasts". What answer is the discriminator taught for that token, which line decides it, and which test would fail if the answer key were built from the hidden positions instead?
5. A product review appears word for word in both the Amazon training split and the Amazon test split, except that the test copy has two spaces after the title. Does it get into the pretraining corpus? What if the test copy also had one extra comma?
6. After 80 steps of replaced token detection the log shows a discriminator loss that fell from 0.42 to 0.30 and an `f1` of 0.0002. Is the discriminator finding replaced tokens? What would a column called accuracy have shown at that moment, and why?

<details>
<summary>Answers</summary>

1. Because both are computed from the step number. `Corpus.batch` seeds a new generator from `[self.seed, split, step]`, and `Trainer._prepare` seeds the masking generator from the seed, the share and the step (`training/pretrain.py`). The checkpoint stores `step`, and that is enough. `test_batches_depend_only_on_the_step` checks the batch half of this.
2. The run refuses to start. `Trainer.load` raises "checkpoint was planned for 100000 steps, not 60000; the learning rate schedule depends on it". `learning_rate_scale` uses the total number of steps, so a new total would move the learning rate onto a different line at the moment of resuming, and the run would follow neither plan (`test_checkpoint_refuses_a_different_schedule`). With `--checkpoint-every 2000` alone the run resumes at step 40,000 and saves less often. `checkpoint_every` is one of the four names in `RESUMABLE_SETTINGS`, and writing a checkpoint draws no random numbers and changes nothing about the steps that follow. Every setting outside that list is refused by name when it changes (section 8, `test_checkpoint_refuses_settings_that_change_training`).
3. That the majority baseline is too easy. Random weights already give 13 points over it, because an average of randomly transformed token vectors still depends on which tokens are present. The fair comparison is pretrained against untrained, which is what `training/probe.py` enforces with its rule of more than 0.02 better on every task. On that comparison the smoke checkpoint is 0.040 ahead on Amazon and 0.003 behind on GoEmotions, so the probe says FAIL, as expected after 120 steps.
4. "Original". `replaced = filled != original` in `ReplacedTokenDetector.losses` (`training/pretrain.py`) compares the filled in text with the original token by token, so a drawn token that equals the original gives False. `test_a_guess_equal_to_the_original_is_labelled_original` in `tests/test_rtd.py` forces every guess to be right and demands a replaced share of 0.0. With an answer key built from the hidden positions the share would be the share of hidden positions, and the test would fail. The label matters because "replaced" on a correct word would mark the discriminator wrong for a correct answer (section 13).
5. With two spaces only: no. `fingerprint` in `training/data.py` collapses all runs of whitespace and lowercases before hashing, so both copies have the same fingerprint, the test copy is in the blocked set, and `filter_corpus` drops the training copy. With an extra comma: yes, it gets in. The match is exact apart from case and spacing, so a one character difference gives a different fingerprint. That limit is stated in section 3.4.
6. No. `detection_scores` counts a hit only where the discriminator's number is above 0 at a token that really was replaced, and an F1 of 0.0002 means there are almost no hits: the recall on that log line is 0.0001. The loss fell because the discriminator learned to say "probably original" everywhere, which is cheap and mostly right. A detector that looks at nothing already pays only 0.414 at a replaced share of 14.5%. Accuracy would have shown about 86%, because that is the share of original tokens on that log line (a replaced share of 0.143), and it would show the same for a detector that never flags anything. `test_detection_scores_expose_a_discriminator_that_has_given_up` is this case in small: 10 tokens, 1 replaced, always "original" gives 90% accuracy and an F1 of 0 (section 14). This is the smoke run in `runs/smoke_rtd/log.jsonl`. After 80 steps it is not an alarm: `RUNBOOK.md` says `f1` can stay near 0 for the first few thousand steps.

</details>
