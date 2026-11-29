# 07. Pretraining

What you will learn:

- How a model can learn a language from plain text with no labels, by filling in hidden words
- How the training text is collected, pinned, cleaned of benchmark text and stored as one flat array of numbers
- Why a batch here is a pure function of the step number, and what the two kinds of batch are for
- How tokens are hidden (15%, then 80/10/10) and why the loss is computed only where something was hidden
- What a checkpoint must hold so that a stopped run continues exactly as if it had never stopped, and the test that proves it
- How to measure speed first and size the run to the time you have
- How a linear probe and an untrained twin tell you whether pretraining taught anything useful
- What the plan promised that the code does not do yet

Before this, read: [chapter 04](04-neural-network-foundations.md) (loss, gradients, AdamW, warmup, dropout, mixed precision), [chapter 05](05-the-tokenizer.md) (how text becomes token ids, and the five special tokens), [chapter 06](06-the-transformer-encoder.md) (the encoder and the masked token head that are trained here).

Where the numbers come from. Three kinds of number appear in this chapter, and each is marked:

- **Build session numbers.** Measured when the code was written, on a 4 vCPU cloud machine with no GPU. They live in `runs/smoke/` and `data/` on that machine (both folders are ignored by git), and the document counts are repeated in `DATA.md` and `RUNBOOK.md`.
- **Checked for this chapter.** Small read only snippets run on the same machine against `data/corpus.bin`, `data/corpus.txt` and `runs/smoke/last.pt` at commit 0c7b942. The text says what was run.
- **Arithmetic.** Derived on the page from the numbers above.

No number from a GPU or from the Mac exists yet.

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

Two honest limits:

- Whether pretraining improves the final benchmark scores is not measured yet. The first evidence is the probe in [section 10](#10-the-linear-probe-and-the-untrained-baseline-con-049).
- The later stage that trains the task heads on top of this encoder is planned and not built at this commit.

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
data/corpus.bin + data/corpus.offsets.npy
        |
        |  python -m training.pretrain train       batch(step) -> hide tokens -> encoder -> loss
        v                                          (sections 5 to 9)
runs/mlm/last.pt + runs/mlm/log.jsonl
        |
        |  python -m training.probe                frozen encoder, linear classifier (section 10)
        v
runs/mlm/probe_step<N>.json                        PASS or FAIL
```

Three files hold the code: `training/data.py` (datasets and corpus), `training/pretrain.py` (the training loop) and `training/probe.py` (the check).

One training step is the method `Trainer.train_step` in `training/pretrain.py`. [Chapter 04](04-neural-network-foundations.md) opens with that method and walks through its mechanics (gradients, clipping, the optimizer, the scaler). Here is the same step in this chapter's terms:

1. `_prepare(self.step, Corpus.TRAIN)` builds the batch for this step number and hides tokens in it. It returns four tensors of the same shape: `corrupted` (what the model sees), `mask` (1 for a real token, 0 for padding), `chosen` (True where a token was hidden) and `ids` (the original tokens, which are the answer key). Sections 5 and 6 cover it.
2. The model runs on the corrupted input and returns the loss at the chosen positions. Section 7 covers it.
3. The gradients are computed and clipped, the optimizer changes the weights, the scheduler moves the learning rate along its plan, and `self.step` goes up by one.
4. `metrics["tokens"]` counts the real tokens in the batch (padding excluded, `[CLS]` and `[SEP]` included). The log divides it by time to print tokens per second.

Around that step, `Trainer.run` does the housekeeping: every 50 steps it prints one line and appends it to `log.jsonl`, every 1,000 steps that line also carries the validation numbers, every 500 steps it writes a checkpoint (section 8), and it stops with an error if the loss is ever not a finite number.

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
    log_every: int = 50
    eval_every: int = 1_000
    checkpoint_every: int = 500
    eval_batches: int = 20
```

The command line can change only `steps` (`--steps`). Everything else is these defaults.

| Setting | Value | Where |
|---|---|---|
| Optimizer | AdamW, peak learning rate 5e-4 | `make_optimizer` |
| Weight decay | 0.01 on matrices, 0 on biases and normalisation scales | `make_optimizer` |
| Warmup and decay | straight line up for 3,000 steps, straight line down to zero at the last step | `learning_rate_scale` |
| Gradient clipping | total gradient length at most 1.0 | `Trainer.train_step` |
| Dropout | 0.1, set in `EncoderConfig` in `training/encoder.py`, on in `train_step`, off in `evaluate` | `self.model.train()` and `self.model.eval()` |
| Half precision | 16 bit floats on NVIDIA only (`self.device.type == "cuda"`), with a gradient scaler | `Trainer.__init__` and `Trainer._precision` |
| Device | NVIDIA GPU if present, else the Apple GPU, else CPU | `pick_device` |

The model being trained has 5,306,368 weights: the encoder plus the masked token head (counted for this chapter, and the same total [chapter 06](06-the-transformer-encoder.md) adds up). `make_optimizer` decays 5,275,648 of them, the matrices, and leaves 30,720 alone, the biases and normalisation scales.

The learning rate plan is in [section 9](#9-measuring-speed-and-sizing-the-schedule-con-048), because it is the reason the step count must be chosen with care.

### 1.5 What goes wrong without it

Without pretraining the encoder meets the tasks with random weights. How much worse that is for sentext is not measured yet.

What can be shown today is that the training loop itself works, which is the first thing to doubt when a loss will not fall. Two tests in `tests/test_pretrain.py` do that on a toy corpus of 300 documents where each token is the previous one plus one, so a hidden token can be worked out from its neighbours:

- `test_model_can_memorise_one_batch` trains on the same batch 300 times and demands a loss under 0.05 and a masked accuracy of exactly 1.0. A model that cannot memorise one batch has a break somewhere between the loss and the weights.
- `test_training_learns_the_pattern` trains for 1,500 steps and demands that masked accuracy on held back documents goes from under 0.1 to over 0.25. The test's own comment gives the bar: guessing is about 2%, always answering the commonest token is about 8%.

The pair earned its place on the first evening. The second test failed in its first version, and the first one is what showed that the loop was sound and the test was only too short. That story is BUG-003 in [chapter 13](13-bugs-and-known-gaps.md).

One trap that did happen: `tests/test_pretrain.py` starts with `pytest.importorskip("torch")`, so on a machine without PyTorch every test in it is skipped, not failed. The main CI job does not install PyTorch, which meant these tests were not running in CI at all until commit c9dd596 added a separate `train-tests` job in `.github/workflows/ci.yml`. The commit message of c9dd596 says so. It has no bug id in chapter 13.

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

Four decisions make this work:

1. **Two bytes per token.** The vocabulary has 16,000 tokens. A 16 bit unsigned integer (`uint16`) holds values up to 65,535, so it is enough, and it is a quarter of the size of the 64 bit integers Python and PyTorch use by default.
2. **A `[SEP]` after each document.** When a window is cut from the middle of the stream it can cross from one review into the next. The `[SEP]` shows the model where one text stops.
3. **An offsets file.** A second, small array says at which position each document starts, with one last entry for the end. Document `i` is `tokens[offsets[i] : offsets[i + 1]]`.
4. **A memory map.** Instead of reading the file into memory, the program asks the operating system to make the file look like an array. Only the parts that are actually touched get read from disk.

### 4.2 Why it matters here

Arithmetic on the build session's token count, 367,018,284:

| Stored as | Size |
|---|---|
| `uint16`, as built | 734,036,568 bytes, about 734 MB (file size checked for this chapter: exactly 2 bytes per token) |
| 64 bit integers | 2.94 GB |

The long run is meant for a laptop and a free Colab machine. A 734 MB file opened as a memory map costs almost nothing up front, and a batch touches only a few thousand tokens of it.

The offsets file is 3,642,326 entries of 8 bytes, about 29 MB, and is loaded whole.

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

`test_encoded_corpus_can_be_read_back_document_by_document` in `tests/test_data.py` writes four lines, encodes them, and checks that each document read back through the offsets ends with `[SEP]` and otherwise equals the tokenizer's output for that line.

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
- `test_validation_documents_never_appear_in_training_batches`: see the observation at the end of this chapter. This test does not check what its name says.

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

The `always_mask_token` argument turns the 80/10/10 split off and writes `[MASK]` at every chosen position. Nothing in the repository calls it with `True` at this commit. It is most likely there for the planned second method ([section 11](#11-planned-not-built-replaced-token-detection)). That is a reading of the code, not something a comment states.

The randomness has its own source, separate from everything else.

`training/pretrain.py`, method `Trainer._prepare`:

```python
        ids, mask = self.corpus.batch(step, self.config.batch_size, split)
        generator = torch.Generator().manual_seed(
            (self.config.seed * 1_000_003 + split) * 1_000_003 + step
        )
        corrupted, chosen = mask_tokens(
            ids, mask, generator, self.config.mask_rate, self.encoder_config.vocab_size
        )
```

The generator for masking is seeded from the seed, the share and the step, like the batch. So which tokens are hidden at step 5,000 is also a pure function of the step number.

Checked for this chapter on the step 0 batch of the real corpus at batch size 128: 14.6% of all positions were chosen (the count includes the `[CLS]` and `[SEP]` positions, which can never be chosen), and 79.1% of the chosen ones became `[MASK]`. One batch, so expect small deviations from 15% and 80%.

Two tests in `tests/test_pretrain.py`:

- `test_masking_leaves_special_tokens_and_padding_alone` builds 64 rows with `[CLS]`, a `[SEP]` and padding, and checks that none of those positions is chosen, that every position not chosen is unchanged, that the chosen share is between 8% and 25%, and that between 60% and 95% of chosen positions show `[MASK]`.
- `test_masking_always_picks_at_least_one_token` masks a four token text at a rate of 1% with 20 different seeds and demands at least one chosen position every time.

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

### 7.3 How this project does it

`training/pretrain.py`, method `MaskedLanguageModel.forward`:

```python
        hidden = self.encoder(corrupted, mask)
        # Pick out the hidden positions before the vocabulary sized layer.
        # Scoring all 16,000 tokens at every position would cost far more
        # than the encoder itself, for outputs nobody looks at.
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

### 7.4 What goes wrong without it

Nothing breaks. The run is slower and needs more memory, on every one of 100,000 steps.

> **Docs and code differ.** The comment in `MaskedLanguageModel.forward` says scoring every position "would cost far more than the encoder itself". The measurement above, on one CPU at batch size 32, shows the extra cost to be about the same size as the encoder's own cost, not far more. The saving is real (a step is 1.6 to 1.7 times faster as written). The comment's wording is stronger than this one measurement supports. On a GPU the ratio may differ, and that is not measured.

## 8. Checkpoints and exact resume (CON-047)

### 8.1 The idea

A long run will be interrupted. A laptop lid closes, a free Colab session ends, the power goes. A **checkpoint** is a file written every so often that holds everything needed to carry on.

There are two levels of "carry on":

- **Roughly.** Save the weights, start again from them. Training continues, but the optimizer has forgotten its running averages, the learning rate may be at the wrong point of its plan, and the run is now a different run from the one you started.
- **Exactly.** After resuming, every weight ends up bit for bit what it would have been with no interruption. Then an interruption costs time and nothing else, and a result can be reproduced whether or not the run was interrupted.

This project aims for the second, and has a test for it.

### 8.2 Why it matters here

The plan is for the masked language model to train on a laptop across two nights, and for a second run to train in Colab sessions of a few hours. Interruptions are part of the plan, not an accident.

Exact resume also keeps the project honest. If a number in the benchmark table comes from a run that was stopped four times, it is still the number that the command in `RUNBOOK.md` produces.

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
| `encoder_config`, `train_config` | the shape of the model and the settings | nothing in the maths. They exist so that `load` can refuse a mismatch |
| `torch_rng` | the state of PyTorch's main random generator | which units dropout switches off |
| `cuda_rng` | the same for NVIDIA GPUs | same |

What is not saved is as instructive: no position in the data and no state for masking. Both are recomputed from the step number (sections 5 and 6). That is the payoff of making them pure functions.

Checked for this chapter on the smoke run's checkpoint: the file is 63,757,796 bytes. Arithmetic: 5,306,368 weights, each with two AdamW averages, is three 32 bit numbers per weight, 63.7 MB. A checkpoint is three times the size of the model because of the optimizer.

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

**When it is saved.** In `Trainer.run`: every 500 steps (`checkpoint_every`), at the end of the plan, when the `--max-hours` limit is reached, and when you press Ctrl-C (the `except KeyboardInterrupt` branch falls through to the final save).

**How a run resumes.** There is no resume flag. `Trainer.__init__` looks for `last.pt` in the run folder and loads it if it is there. So the same command starts a run or continues it.

**Why the step count is fixed.**

`training/pretrain.py`, method `Trainer.load`:

```python
        state = torch.load(path, map_location=self.device, weights_only=False)
        if state["encoder_config"] != self.encoder_config.to_dict():
            raise ValueError("checkpoint was made with a different model shape")
        if state["train_config"]["steps"] != self.config.steps:
            raise ValueError(
                f"checkpoint was planned for {state['train_config']['steps']} steps, "
                f"not {self.config.steps}; the learning rate schedule depends on it"
            )
```

The learning rate at a step is computed from the step and the total number of steps ([section 9](#9-measuring-speed-and-sizing-the-schedule-con-048)). The scheduler's saved state holds its counter but not that function. (Checked for this chapter: in the smoke checkpoint the scheduler's entry for its function is empty.) The function is rebuilt from the `--steps` you pass on the command line. Resume a 100,000 step run with `--steps 200000` and the learning rate would jump at the moment of resuming, onto a different line. The run would then follow neither plan. `load` refuses instead. `test_checkpoint_refuses_a_different_schedule` starts a 30 step run, stops it at step 3, tries to continue it as a 60 step run and expects the error "planned for 30 steps".

After the two checks, `load` puts everything back: weights, optimizer, scheduler, scaler, step, and both random states.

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

### 8.4 What goes wrong without it

- Without the optimizer state, the run continues but is no longer the same run, and it shows as a bump in the loss after every resume.
- Without the atomic write, the worst moment to lose power is during a save, and there is one every 500 steps.
- Without the step count check, a resume with a different `--steps` silently produces a run that follows no single learning rate plan.

What the test does not cover is listed under [Observations](#observations): it runs on CPU, it stops between steps and not in the middle of one, and `load` checks only two of the settings.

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
    trainer = Trainer(corpus, encoder_config, TrainConfig(steps=10**9), run_dir=None)
    print(f"device: {trainer.device}")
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
- `run_dir=None` means it writes nothing: no checkpoint, no log.
- `steps=10**9` is a plan so long that the benchmark never gets near its end.
- The first 10 steps are run and not timed. First steps are often slower than the rest while memory is being set up, and they would distort a short timing.
- The two lines left out with `...` wait for an NVIDIA GPU to finish its queued work before the clock is read. A GPU returns control before the work is done, so without the wait the timing would be too good.
- It prints tokens per second and steps per second, then how many steps fit in 3.5, 9, 18 and 24 hours, each multiplied by 0.95. The code does not say what the 5% is for. A sensible reading is that it leaves room for the validation passes and checkpoint writes that the benchmark does not do.

The command, from `RUNBOOK.md`:

```bash
PYTORCH_ENABLE_MPS_FALLBACK=1 uv run python -m training.pretrain benchmark
```

(The variable in front only matters on a Mac. `RUNBOOK.md` explains it.)

Run for this chapter on the 4 vCPU cloud machine, CPU only, with `--benchmark-steps 30` instead of the default 200 to keep it to about a minute:

```text
device: cpu
7,918 tokens/s, 0.69 steps/s
   3.5 hours is about 8,235 steps
     9 hours is about 21,176 steps
    18 hours is about 42,352 steps
    24 hours is about 56,470 steps
```

Reading it: on this CPU the default plan of 100,000 steps would take about 40 hours (100,000 divided by 0.69 steps per second). That is why the long run is meant for a GPU.

Then you pick a number from the list for the hours you really have and pass it as `--steps`. If you want a hard stop as well, `--max-hours` ends the run after that long and saves. It does not change the plan: the same command with the same `--steps` continues it later.

**All speed numbers that exist:**

| Machine | Conditions | Speed | Source |
|---|---|---|---|
| 4 vCPU cloud machine, no GPU | 120 step smoke run, batch size 32 | about 8,000 tokens per second | build session, log on that machine |
| Same | `benchmark`, batch size 128, 30 timed steps | 7,918 tokens per second, 0.69 steps per second | run for this chapter |
| Mac (Apple GPU) | | no measurement yet | |
| NVIDIA GPU (Colab) | | no measurement yet | |

Nothing has run on a GPU at all so far, which is GAP-002 in [chapter 13](13-bugs-and-known-gaps.md).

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

`RUNBOOK.md` tells you to copy the long run's log into `benchmarks/logs/` and commit it. No such folder exists at this commit, because no long run has happened.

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

`load_encoder` opens the checkpoint, keeps the weights whose names start with `encoder.` (the masked token head is left behind) and switches the encoder to evaluation mode. `run` then builds the untrained twin with `torch.manual_seed(0)` followed by `Encoder(pretrained.config)`.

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

**The one probe result that exists**, on the smoke checkpoint at step 120 (build session, 4 vCPU cloud machine, CPU only, stored as `runs/smoke/probe_step120.json` on that machine):

| Task | Majority | Untrained | Pretrained | Pretrained minus untrained | Clears 0.02? |
|---|---|---|---|---|---|
| `amazon_polarity` | 0.512 | 0.642 | 0.682 | +0.040 | yes |
| `go_emotions_sentiment` | 0.427 | 0.480 | 0.476 | -0.003 | no |

Verdict: FAIL. That is the expected result this early. After 120 steps, about a thousandth of the default plan, the encoder is 4 points ahead of its untrained twin on reviews and level with it on Reddit comments. `RUNBOOK.md` puts the alarm line later: "A FAIL after several thousand steps means something is wrong with pretraining".

One thing to keep in mind when reading the second row: at most 43,410 of the 3,642,325 corpus documents are Reddit comments, about 1.2%. Nearly everything the encoder reads during pretraining is product reviews.

`tests/test_probe.py` checks the probe's own parts on made up data: `test_linear_probe_separates_separable_data` demands over 0.95 on points that a straight line can separate, `test_linear_probe_is_at_chance_on_noise` demands under 0.62 on random labels, and `test_embed_keeps_the_order_and_ignores_batching` checks that a text gets the same vector whether it is embedded alone or in a batch.

### 10.4 What goes wrong without it

You train for 18 hours watching the loss fall, and find out on day 3 that the vectors are no better than random ones because of a mistake in how the encoder's output is used. The probe takes minutes and can be run on the first checkpoint.

And without the untrained baseline you would read 0.642 against a majority of 0.512 as proof that something was learned, when it is what an encoder with random weights gives.

## 11. Planned, not built: replaced token detection

**Status: planned. Nothing in this section is in the repository at commit 0c7b942.** No file implements it and no test covers it (GAP-003 in [chapter 13](13-bugs-and-known-gaps.md)). This section explains the idea and what the plan says, and stops there.

### 11.1 The idea

The masked language model learns from about 15% of the positions in each batch, the ones that were chosen. The other 85% pass through the encoder and produce no learning signal.

Replaced token detection changes the exercise so that every position counts. Two networks are used:

1. A small masked language model, the **generator**, fills each hidden position with a plausible token. Sometimes it gets the original right, often it writes something that fits but is wrong ("the battery works all day").
2. The main model, the **discriminator**, reads the filled in sentence and answers one yes or no question per token: is this the original token, or was it replaced?

```text
original    the  battery  lasts   all  day
masked      the  battery  [MASK]  all  day
generator   the  battery  works   all  day
main model   ok   ok      replaced ok   ok
```

The main model gets a question at every position, and the questions are hard because the replacements are plausible. This is the method known from the ELECTRA paper (attribution from general knowledge, not from a project source, and no result from that paper is claimed here).

### 11.2 What the plan says

From `PLAN.md`, section 5 and section 2:

- It is "Run B", meant for a free Colab GPU, next to "Run A", the masked language model on the Mac. The better of the two is chosen later on development scores.
- The generator is the same masked language model at a quarter of the width (hidden size 64), sharing the token and position embeddings with the main model. The main model's loss is weighted 50.
- Tests are planned for the known silent mistakes: sampling the replacement (not taking the top score), no gradient flowing from the main model back into the generator, a sampled token that happens to equal the original counting as original, and the vocabulary scores computed only at masked positions (section 7 again).
- The logged number is F1 on replaced tokens, not accuracy.
- If Colab gives no GPU, run B is dropped and the project ships on run A.

### 11.3 What the code already prepares

Two things in the repository point at it, and nothing more:

- `training/encoder.py`: the docstring of `Embeddings` says it is "kept as its own module because the two networks in replaced token detection share one copy of it", and `Encoder` accepts an existing `embeddings` object.
- `training/pretrain.py`: `mask_tokens` has the `always_mask_token` argument described in section 6, which nothing uses yet.

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` expected a corpus of about 250 to 300 million tokens, roughly 1.2 GB of text and about 600 MB of token ids. The code built 367,018,284 tokens, 1.56 GB of text and 734 MB of token ids. The built numbers are what `RUNBOOK.md` states and what is on disk.

> **Docs and code differ.** `PLAN.md` describes two pretraining methods. The code (`training/pretrain.py`) has one, the masked language model. Replaced token detection is planned and not built ([section 11](#11-planned-not-built-replaced-token-detection)).

> **Docs and code differ.** `PLAN.md` puts DynaSent and politeness text into pretraining. The code (`corpus_texts` in `training/data.py`) uses GoEmotions train and Amazon polarity train only.

> **Docs and code differ.** `PLAN.md` mentions recorded checksums for the datasets. The code has none. It pins dataset revisions by commit hash.

> **Docs and code differ.** `PLAN.md` says "a test keeps dev and test text out of the pretraining corpus". The code has a test of the filter function on five hand written strings (`tests/test_data.py`), and no test that looks at the real corpus. A one off scan for this chapter found 0 leaked lines.

> **Docs and code differ.** Gate G0 in `PLAN.md` asks for three things: one batch can be memorised, "a kill and resume reproduces the loss curve", and "masked token accuracy rises in a 2,000 step run". The first is a test. The second is tested more strictly than planned (identical weights, not a similar curve) but with a clean stop, not a kill. The third has not been done: the only run on the real corpus is the 120 step smoke run, and `test_training_learns_the_pattern` runs 1,500 steps on a toy corpus.

> **Docs and code differ.** `PLAN.md` gives the encoder 5,256,704 parameters. The encoder built by the code has 5,257,216, which is 512 more. [Chapter 06](06-the-transformer-encoder.md) adds them up and explains the 512. With the masked token head, the model trained in this chapter has 5,306,368.

> **Docs and code differ.** A comment in `MaskedLanguageModel.forward` says scoring every position would cost "far more than the encoder itself". One CPU measurement for this chapter shows a cost of about the same size as the encoder's ([section 7](#7-vocabulary-logits-only-at-the-masked-positions-con-046)).

`DATA.md` says "417,081 held out texts". To be exact, 417,483 rows are read and they have 417,081 distinct fingerprints. This is a matter of wording and not a disagreement.

## Observations

Found while writing this chapter. None has a bug or gap id in [chapter 13](13-bugs-and-known-gaps.md) yet, except where one is named. They are candidates for it.

1. **A test that does not test its subject.** `test_validation_documents_never_appear_in_training_batches` in `tests/test_pretrain.py` never calls `Corpus.batch`. It builds its own random generator, draws document numbers below `first_validation_doc` itself, and then asserts that they are below `first_validation_doc`. It would still pass if `Corpus.batch` were changed to read validation documents. The property does hold in the code today (`_doc_range` and the `high` bound in section 5), but by reading, not by this test.
2. **Exact resume is proved on CPU only** (part of GAP-002). The resume test uses the CPU. On NVIDIA the GPU's random state is saved too, but no test has run there. On the Apple GPU nothing specific to that device is saved, and whether its dropout follows the saved CPU random state is not verified. The data and the masking would be identical on any device, because they are computed on the CPU from the step number. Only dropout could differ.
3. **A stop in the middle of a step.** The test stops between steps with `stop_at`. Ctrl-C can arrive at any point inside `train_step`, for example after the optimizer has changed the weights and before `self.step += 1`. The checkpoint written right after would then hold weights one update ahead of its step counter. The resumed run would work, and would not be bit for bit the uninterrupted one. This is reasoning from the code, not something observed.
4. **`load` checks two settings out of many.** It compares the model shape and `steps`. It does not compare `batch_size`, `warmup_steps` or `seed`. The command line cannot change those, so it only matters if the defaults in `TrainConfig` are edited between a save and a resume. Then the batches or the warmup would silently change.
5. **The log can hold a step twice.** `log.jsonl` is opened for appending. After a hard kill the run resumes from the last checkpoint (up to 499 steps back) and logs those steps again. Anything that plots the log should keep the last line for each step.
6. **Validation is review text only**, because the validation share is the end of the corpus and the reviews are written last ([section 4](#4-the-corpus-on-disk-con-043)).
7. **Tests that skip instead of fail.** `tests/test_pretrain.py` and `tests/test_probe.py` are skipped when PyTorch is not installed. They run in CI only in the `train-tests` job added in commit c9dd596.
8. **Reddit text is a small part of the corpus.** At most 43,410 of 3,642,325 documents, about 1.2% (GAP-004). The probe's second task is on Reddit comments.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-040 | Self supervised learning and the masked language model | [Section 1](#1-self-supervised-learning-and-the-masked-language-model-con-040) |
| CON-041 | Datasets pinned to exact revisions | [Section 2](#2-datasets-pinned-to-exact-revisions-con-041) |
| CON-042 | Leakage: keeping benchmark text out of the corpus with fingerprints, and dropping repeats | [Section 3](#3-leakage-fingerprints-and-dropped-repeats-con-042) |
| CON-043 | The corpus on disk: one uint16 array, a [SEP] after each document, an offsets file, a memory map, the validation share | [Section 4](#4-the-corpus-on-disk-con-043) |
| CON-044 | Batches that depend only on the step number: full windows on even steps, document starts cut to a random length on odd steps | [Section 5](#5-batches-that-depend-only-on-the-step-number-con-044) |
| CON-045 | Masking: 15%, the 80/10/10 rule, special tokens never chosen, at least one position | [Section 6](#6-masking-con-045) |
| CON-046 | Computing vocabulary logits only at the masked positions | [Section 7](#7-vocabulary-logits-only-at-the-masked-positions-con-046) |
| CON-047 | Checkpoints and exact resume: what is saved, the atomic write, why the step count is fixed, the test that proves a resumed run matches | [Section 8](#8-checkpoints-and-exact-resume-con-047) |
| CON-048 | Measuring speed and sizing the schedule | [Section 9](#9-measuring-speed-and-sizing-the-schedule-con-048) |
| CON-049 | The linear probe and the untrained baseline | [Section 10](#10-the-linear-probe-and-the-untrained-baseline-con-049) |

All concept ids of the project are listed in [chapter 14](14-concept-index.md).

## Check your understanding

1. The checkpoint stores no position in the corpus and nothing about which tokens were hidden. Why can a resumed run still see exactly the data it would have seen?
2. You started a run with `--steps 100000`. At step 40,000 you realise you only have time for 60,000 in total, so you restart the command with `--steps 60000`. What happens, and why is that the right behaviour?
3. On the smoke checkpoint the probe gave 0.642 for an untrained encoder on Amazon polarity, where always answering the commoner class gives 0.512. What does that tell you about comparing a pretrained encoder with the majority baseline only?
4. What would break if the line `"torch_rng": torch.get_rng_state(),` were removed from `Trainer.save`, and which test would catch it?
5. A product review appears word for word in both the Amazon training split and the Amazon test split, except that the test copy has two spaces after the title. Does it get into the pretraining corpus? What if the test copy also had one extra comma?
6. Why do odd steps exist, when even steps already use every token position and waste nothing on padding?

<details>
<summary>Answers</summary>

1. Because both are computed from the step number. `Corpus.batch` seeds a new generator from `[self.seed, split, step]`, and `Trainer._prepare` seeds the masking generator from the seed, the share and the step (`training/pretrain.py`). The checkpoint stores `step`, and that is enough. `test_batches_depend_only_on_the_step` checks the batch half of this.
2. The run refuses to start. `Trainer.load` raises "checkpoint was planned for 100000 steps, not 60000; the learning rate schedule depends on it". `learning_rate_scale` uses the total number of steps, so a new total would move the learning rate onto a different line at the moment of resuming, and the run would follow neither plan. `test_checkpoint_refuses_a_different_schedule` covers it. The lesson of section 9 is to measure with `benchmark` and choose a total you can finish before starting.
3. That the majority baseline is too easy. Random weights already give 13 points over it, because an average of randomly transformed token vectors still depends on which tokens are present. The fair comparison is pretrained against untrained, which is what `training/probe.py` enforces with its rule of more than 0.02 better on every task. On that comparison the smoke checkpoint is 0.040 ahead on Amazon and 0.003 behind on GoEmotions, so the probe says FAIL, as expected after 120 steps.
4. Dropout would switch off different units after a resume than in an uninterrupted run, because the resumed process would start from the random state left after building the model, not the state after the steps already done. The weights would end up different. `test_resumed_run_matches_an_uninterrupted_one` would fail, since it compares every tensor with `torch.equal` and its tiny model has dropout 0.1. Checked for this chapter by switching the restore off in a scratch copy of the test's steps: the weights no longer matched.
5. With two spaces only: no. `fingerprint` in `training/data.py` collapses all runs of whitespace and lowercases before hashing, so both copies have the same fingerprint, the test copy is in the blocked set, and `filter_corpus` drops the training copy. With an extra comma: yes, it gets in. The match is exact apart from case and spacing, so a one character difference gives a different fingerprint. That limit is stated in section 3.4.
6. Because a window usually starts and ends in the middle of documents, is always exactly 128 tokens, and never has padding, while real input to sentext is one text that starts right after `[CLS]`, ends with `[SEP]`, is often short and is padded. Odd steps show the model that shape during pretraining (docstring of `Corpus.batch`). How much it helps the final scores is not measured.

</details>
