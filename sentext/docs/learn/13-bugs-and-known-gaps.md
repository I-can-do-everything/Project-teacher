# 13. Bugs and known gaps

What you will learn:

- Every defect found so far (nine), as a story: what went wrong, how it was found, why it mattered, the fix and the proof
- Which of them reached the repository and which were caught before a commit
- The gaps between what the plan promises and what the code does today
- The lessons that carry over to other projects

Before this, read: [chapter 01](01-the-big-picture.md) (what the project is). The stories lean on [chapter 05](05-the-tokenizer.md) and [chapter 07](07-pretraining.md).

---

## 1. How bugs are recorded here

The repository keeps no bug register, so this chapter is the register. Bugs are numbered `BUG-001` onward in the order they were written up, and each story names the commit that fixed it. Problems that are known and not fixed are numbered `GAP-001` onward in section 4.

Some of the stories below are about defects that were caught before the faulty version was committed. They are told anyway, and marked, because how they were caught is the useful part. For those the evidence is the output seen while building, not a commit, and the story says so.

## 2. Round 1: the first evening (29 November 2026)

### BUG-001. A `.gitignore` line would have hidden the package from git

**What went wrong.** The prototype's `.gitignore` had the line `textsense/`, put there to ignore a virtual environment of that name. A pattern like that matches a folder with that name at any depth. The rebuild was going to put the code in `src/textsense/`, so git would have treated the whole package as ignored.

`.gitignore` before the fix, at 9e39ceb:

```
# Virtual / Conda / Mamba environments
.env/
.venv/
env/
venv/
textsense/
*.conda
*.mamba
```

**How it was found.** In review of the build plan, before any code was written. Nothing had failed yet.

**Why it mattered.** `git add` skips ignored files without saying anything. The first commit of the package would have looked fine locally and contained no source. CI checks out what git tracks, so it would have failed on a missing import with nothing obvious pointing at `.gitignore`.

**The fix.** Commit 879987e removed the line and added the paths the rebuild really needs ignored (build output, tool caches, `data/`, `checkpoints/`, `runs/`, `*.pt`). The package was later named `sentext`, so the old line would no longer have matched, but it was a trap for anyone creating a `textsense` folder and had no reason to stay.

**How the fix was proved.** `git ls-files` lists `src/sentext/__init__.py` and `src/sentext/bpe.py`, and the CI job in `.github/workflows/ci.yml` installs the package from the repository and imports it in `tests/test_package.py`.

**Lesson.** An ignore pattern without a leading slash matches at every depth. Anchor it (`/textsense/`) when you mean one folder at the top.

### BUG-002. Control characters took vocabulary slots in the tokenizer

**What went wrong.** The first tokenizer trained on the corpus had about a dozen base symbols that were control characters: `\x02`, `\x03`, `\x04`, `\x05`, `\x08`, `\x0f`, `\x10`, `\x16`, `\x17`, `\x18`, `\x19` and `\x1b`, each with the end of word marker. These are stray bytes in the scraped review text (escape codes, leftovers from encoding problems). They carry no meaning.

**How it was found.** By printing the first few hundred vocabulary entries after training and reading them. No test failed. The tokenizer encoded and decoded correctly; it was just spending slots on noise.

**Why it mattered.** The base alphabet is capped at the 300 most common characters ([chapter 05](05-the-tokenizer.md), CON-025). Every slot taken by a control character is one a real character or emoji does not get, and that character then encodes as `[UNK]`. It also meant the model would have had to learn vectors for tokens that mean nothing.

**The fix.** Commit c594e9e changed `normalize` so that control characters become spaces before anything else happens to the text.

`src/sentext/bpe.py`:

```python
_CONTROL_TO_SPACE = {code: " " for code in [*range(0x20), *range(0x7F, 0xA0)]}


def normalize(text: str) -> str:
    """Fold compatibility characters (full width letters and so on) and lowercase."""
    return unicodedata.normalize("NFKC", text).translate(_CONTROL_TO_SPACE).lower()
```

The two ranges are the control codes below the space character and the block from delete up to just before the non-breaking space. Tabs and newlines are in the first range, which is fine: they were already treated as whitespace by the word splitter. The tokenizer was then retrained and that retrained file is the one in the repository.

The faulty tokenizer never reached the repository. The fix and the retrained vocabulary are in the same commit, so this story is told from what was seen while building, not from a diff of two tokenizer files.

**How the fix was proved.** `tests/test_bpe.py`, test `test_split_words_drops_control_characters`, checks that `"good\x02 product\x1b[0m\ttoday"` splits into `good`, `product`, `[`, `0m`, `today`. After retraining, a count of vocabulary entries whose first character is below the space character gave zero.

**Lesson.** Look at what a trained artefact actually contains before building on it. A tokenizer, a vocabulary or a label map can be wrong in ways no test of its behaviour will show.

### BUG-003. A test that said the model could not learn, when it only needed longer

**What went wrong.** The first version of `test_training_learns_the_pattern` trained a tiny model for 400 steps on a made up corpus where every token is the previous one plus one, and expected more than 80% of hidden tokens to be predicted correctly. It got 8.9%, and the loss sat near 3.0.

**How it was found.** The test failed on its first run, before the pretraining code was committed.

**Why it mattered.** A failure like this has two very different explanations. Either the model or the training loop is broken (attention cannot see neighbouring positions, gradients do not reach some weights), or the test is asking for too much too soon. The first would have cost a night of GPU time if it had been missed. Guessing which one it is, and loosening the test until it passes, is how real bugs get waved through.

**The fix.** The cause was pinned down before the test was touched. Three things were checked:

1. The separate test `test_model_can_memorise_one_batch` already passed, so the path from loss to weights worked.
2. The same tiny model was trained for 2,000 steps. Validation accuracy at each quarter was 0.18, 0.29, 0.41 and 0.58, still rising. So it does learn the pattern, slowly.
3. The run was repeated with the hand written attention in place of the fused one, and gave identical numbers, which ruled out the attention path.

Only then was the test changed to 1,500 steps with a bar of 25%. Guessing is about 2% on this corpus and always answering with the commonest token about 8%, so 25% cannot be reached without using the neighbouring tokens.

**How the fix was proved.** `tests/test_pretrain.py`, tests `test_training_learns_the_pattern` and `test_model_can_memorise_one_batch`, both pass in the CI job `train-tests`. The numbers in step 2 and 3 came from a throwaway script and are not stored in the repository.

This version of the test never reached the repository either: commit 2fc8330 contains the corrected one.

**Lesson.** When a learning test fails, find out whether the model cannot learn or has not had time to, before changing the test. A memorise one batch test answers the first question in seconds.

### Lessons from round 1

- Read what you trained. Two of three defects were visible only by looking at an artefact or a curve, not from a failing assertion.
- Keep a slow, obviously correct version next to a fast one and test them against each other. That is how the BPE trainer and the attention code are both checked.
- A check with a baseline beats a check with a threshold. The probe in [chapter 07](07-pretraining.md) compares against an untrained encoder, which already scores 64% on one task with random weights.

## 3. Round 2: found while writing this folder (30 November 2026)

Writing the chapters meant checking every sentence against the code, and that turned up more defects within hours of the first evening's work. BUG-004, 005, 007 and 008 had reached the repository and were fixed in their own commits. BUG-006 came up while building the next piece; its test was caught before commit, but the explanation written for it was not right the first time.

### BUG-004. A test that could not fail

**What went wrong.** `test_validation_documents_never_appear_in_training_batches` was meant to prove that text held back for validation never ends up in a training batch. It never called the batcher. It drew its own random document numbers with the same seed recipe and checked those.

`tests/test_pretrain.py` before the fix, at 0c7b942:

```python
    for step in range(1, 40, 2):
        generator = np.random.default_rng([0, Corpus.TRAIN, step])
        generator.integers(8, 15)
        rng_docs.update(generator.integers(0, corpus.first_validation_doc, size=8).tolist())
    assert max(rng_docs) < corpus.first_validation_doc
```

The numbers it checks are drawn with an upper limit of `first_validation_doc`, so the assertion that they are below `first_validation_doc` is true by construction.

**How it was found.** While writing chapter 07, by reading the test to see what exactly it proved.

**Why it mattered.** The batcher was correct, so nothing was leaking. But the test would have stayed green if someone later broke the split, and a leak of validation text into training makes every validation number in the log too good without any other symptom.

**The fix.** Commit 866970a replaced it with `test_training_and_validation_batches_never_share_documents`. It builds a corpus where training documents are all token 10 and validation documents all token 20, then looks at 60 real batches of each kind from `Corpus.batch`.

**How the fix was proved.** A test is only worth something if it fails when the code is wrong, so that was checked directly: with the split check removed from the batcher by hand, 56 of 60 training batches contained validation tokens. The scan of the real corpus for chapter 07 had already found no leak.

**Lesson.** After writing a test, break the code on purpose and watch the test fail. A test that has never been seen to fail has not been tested.

### BUG-005. Two comments that claimed more than was measured

**What went wrong.** A comment in `MaskedLanguageModel.forward` said that scoring all 16,000 tokens at every position "would cost far more than the encoder itself". The docstring of `training/bpe_train.py` said "16,000 merges".

**How it was found.** While writing chapters 05 and 07. The first claim was timed; the second was compared with the shipped tokenizer.

**Why it mattered.** Neither changes what the program does. Both are the kind of sentence a reader repeats. Timed on a 4 core CPU at batch size 32, forward and backward, a step takes 0.59 s with logits at the hidden positions only and 0.99 s with logits everywhere, against 0.59 s for the encoder alone. So the shortcut saves about two thirds of a step, which is worth having and is not "far more than the encoder". And 16,000 is the vocabulary size; the tokenizer has 15,642 merges.

**The fix.** Commit 36356f7 rewrote both with the measured numbers.

**How the fix was proved.** The timing came from a throwaway script and is quoted in the comment with its conditions. The merge count is `len(tokenizer.merges)` for the file in the repository.

**Lesson.** A number in a comment is a claim like any other. Measure it or leave it out.

### BUG-006. The detector looked broken, and the first explanation was wrong

**What went wrong.** The first training test for replaced token detection ([chapter 07](07-pretraining.md), CON-060) reused the toy corpus from BUG-003, where every token is the previous one plus one. After 1,500 steps the generator's accuracy was 5% and the discriminator's F1 was 0.01. After 4,000 steps the generator reached 57% but the discriminator's F1 was 0.00.

**How it was found.** The test failed on its first run, before commit.

**Why it mattered.** An F1 of zero after 4,000 steps looks exactly like a broken discriminator, and replaced token detection has several ways to break without an error. Each failed attempt on the real corpus would cost a GPU session.

**The fix, first version.** A separate measure showed the discriminator was learning, slowly: how often it scores a replaced token above an original one rose from 0.57 to 0.63 over 4,000 steps, and to 0.76 with gradient clipping off. The loss weight was not the cause; a weight of 1 was no better. The conclusion drawn was that the corpus was to blame: filling a blank there means "take the neighbour and add one", while spotting a wrong token means comparing two arbitrary symbols, which is harder. The tests in commit d331a8f moved to a corpus of 400 documents, each drawn from one of four groups of 14 tokens, and swapped the generator for random guesses in the discriminator test.

**What that explanation missed.** Checking the story for chapter 07 meant running the combination that had not been run: the plus one corpus with random guesses in place of the generator. There the discriminator reaches F1 0.64 in 1,000 steps and 0.91 in 4,000, as good as on the grouped corpus. So the corpus was never the obstacle. With the real generator the discriminator's F1 stays near zero on both corpora: once the generator has learned a little, its mistakes are too plausible for a detector this small to spot. On the grouped corpus that is by construction, since a wrong token from the right group cannot be told apart from a right one.

The same check found that the commit message overstated a number. It said the discriminator "reaches F1 0.81 in 1,000 steps" with random replacements. That was a single run. Over three seeds it is 0.62 to 0.82.

It took two corrections to get the record straight. Commit f9a945b fixed the number and named the generator as the cause, but still called the plus one corpus "slower for a detector", which the measurement above contradicts. Commit 48cc5b9 removed that too.

**The fix, second version.** Commits f9a945b and 48cc5b9 corrected the docstrings and the test's bars (precision above 0.8, loss more than halved, F1 above 0.4). The test now says what it does not show.

**How the fix was proved.** `tests/test_rtd.py`, tests `test_generator_learns_which_tokens_go_together` and `test_discriminator_learns_to_spot_tokens_that_do_not_belong`. The measurements came from throwaway scripts and are not stored in the repository. The first failing version of the test never reached the repository; the overstated message and docstrings did.

What is still open is the question that matters: no run so far shows the discriminator learning from the real generator's guesses. Toy corpora cannot settle it. The real run's `f1` column will (GAP-022).

**Lesson.** A first explanation that fits the numbers is a hypothesis. Run the case that would prove it wrong, here the old corpus with random guesses, before writing it down as the cause.

### BUG-007. Nothing tied a checkpoint to its tokenizer or its settings

**What went wrong.** Token ids only mean something together with the tokenizer that produced them. Nothing recorded which tokenizer an encoded corpus or a checkpoint belonged to. Separately, resuming a run checked only the model shape and the total step count: a run restarted with a different batch size, warmup or seed would have carried on without complaint.

**How it was found.** While writing chapters 05 and 07, by looking for the check and not finding one.

**Why it mattered.** Retrain the tokenizer and forget to encode the corpus again, and training proceeds on ids that now point at different tokens. The loss would still fall, and the encoder would be useless with the shipped tokenizer. Nothing would say why.

**The fix.** Commit b18bb3a. `encode_corpus` in `training/data.py` writes the tokenizer file's sha256 to `corpus.meta.json` next to the corpus. `check_corpus_matches_tokenizer` in `training/pretrain.py` refuses to train when it differs or is missing. The hash is part of the training settings and so is stored in every checkpoint, and `Trainer.load` now refuses any changed setting that affects training while still allowing a change to how often the run logs or saves. Checkpoints saved before this change stay resumable.

**How the fix was proved.** `tests/test_pretrain.py`, tests `test_checkpoint_refuses_settings_that_change_training` and `test_training_refuses_a_corpus_from_another_tokenizer`, and the meta file assertions in `tests/test_data.py`.

**Lesson.** When two files only make sense together, store a fingerprint of one inside the other and check it on load.

### BUG-008. Evaluating a run changed its weights

**What went wrong.** In replaced token detection, evaluation also asks the generator for random guesses. Those came from the same random number stream that training uses for dropout and for its own guesses. Every evaluation moved the stream on, so a run that evaluated every 1,000 steps ended with different weights from the same run evaluating every 2,000. The resume check from BUG-007 treats how often a run evaluates as safe to change, so a resume with a different `eval_every` was accepted and quietly diverged.

**How it was found.** While checking chapter 07's claims about exact resume against the new code, one commit after replaced token detection landed (d331a8f).

**Why it mattered.** Nothing crashes and no number looks wrong. But "this run is reproducible" was false for one of the two pretraining methods, and the comparison between the two methods depends on being able to say exactly what each run did.

**The fix.** Commit f9a945b. `Trainer.evaluate` in `training/pretrain.py` saves the stream, runs the evaluation on its own fixed seed, and puts the stream back afterwards. A side effect is that evaluating the same checkpoint twice now gives the same numbers. PyTorch offers no way to read the Apple GPU's stream, so on a Mac it cannot be put back (GAP-021).

**How the fix was proved.** `tests/test_rtd.py`, test `test_evaluating_does_not_change_the_run`, trains the same short run with no evaluations and with one every 4 steps and compares the weights. It was run against the old code first and failed there.

The first draft of that test failed for a reason of its own: it built both trainers before running either, and building a trainer seeds the stream, so the two runs started from different points. The test now builds and runs one, then the other, and says why in a comment.

**Lesson.** Anything that draws random numbers while a run is paused belongs on its own stream. Measuring should not change what is being measured.

### Lessons from round 2

- Checking documentation against code is a review. Five of these stories came out of writing this folder, including a correction to one of the earlier stories.
- Four of the eight stories so far (BUG-003 to BUG-006) are about tests or comments, not about the model. What you use to check the code needs checking too.

## 4. Round 3: the first run on the Mac (30 November 2026)

### BUG-009. The Apple GPU crashed on its first operation, and the first fix was a wrong guess

**What went wrong.** The first command run on the owner's MacBook, the speed benchmark, killed the process before a single step:

```text
*** Terminating app due to uncaught exception 'NSInvalidArgumentException', reason:
'-[MPSNDArray arrayViewWithShape:strides:]: unrecognized selector sent to instance ...'
```

"Unrecognized selector" means PyTorch asked macOS for a function that this macOS does not have. It is not a Python error, so nothing could catch it. The stack under it named PyTorch's routine for linear layers on the Apple GPU.

**How it was found.** By running it. GAP-002 had said since the first evening that nothing had been run on a GPU and that the Apple GPU path was untested. It broke on first contact.

**Why it mattered.** Every training step on the Mac was planned for the Apple GPU. With it unusable, the run that the whole schedule waits on could not start.

**The fix, first version, which was wrong.** Two commits went out before the cause was known. 44a67ff added `--device cpu` so the owner was not blocked, which was sound. c2b14c8 then guessed, from the stack naming linear layers, that only linear layers were affected, and replaced every linear layer in the model with a subclass that computes the same thing as a matrix product plus a bias on Apple GPUs. Its message said plainly that it was a best guess and untested on a Mac.

**What settled it.** Three things the owner ran on the Mac, each a single line: the macOS version, one matrix product on the GPU, and one linear layer on the GPU. macOS was 14.4.1. Both one liners crashed, with the same missing function. A bare matrix product failing means the Apple GPU code of PyTorch 2.15 does not work at all on macOS 14, and rewriting linear layers as matrix products could never have helped.

**The fix, second version.** Commit fb7d9c4 removed the subclass again and changed the rule for choosing a device.

`training/pretrain.py`, function `apple_gpu_is_usable`:

```python
    release = platform.mac_ver()[0]
    try:
        return int(release.split(".")[0]) >= 15
    except ValueError:
        return False
```

`pick_device` now leaves the Apple GPU alone on macOS older than 15, prints why, and uses the processor. `--device mps` still forces the GPU for anyone who wants to try.

**How the fix was proved.** `tests/test_pretrain.py`, test `test_apple_gpu_is_skipped_on_macos_versions_where_it_crashes`, pretends to be on several macOS versions and checks the choice and the printed note. On the Mac itself the benchmark then ran on the processor at 11,503 tokens a second, 0.97 steps a second (the owner's terminal output; the machine is an M1 Pro). At that speed the planned 100,000 steps take about 29 hours, close to what the plan had assumed for the GPU.

Not verified: that macOS 15 and later are actually fine. The code assumes so.

**Lesson.** A stack trace shows where something broke, not how widely. Before fixing the operation it names, run the simplest neighbouring operation and see if that breaks too. Here that was one line and one minute, and it was asked for only after a fix had already been pushed.

## 5. Bugs covered

| ID | Bug | Fixed in | Reached the repository |
|---|---|---|---|
| BUG-001 | A `.gitignore` line would have hidden the package | 879987e | Yes, inherited from the prototype |
| BUG-002 | Control characters in the tokenizer vocabulary | c594e9e | No, caught before commit |
| BUG-003 | A learning test with too few steps | 2fc8330 | No, caught before commit |
| BUG-004 | A test that could not fail | 866970a | Yes |
| BUG-005 | Two comments that claimed more than was measured | 36356f7 | Yes |
| BUG-006 | A detector that looked broken, and a first explanation that was wrong | d331a8f, corrected in f9a945b and 48cc5b9 | The test no; the explanation yes |
| BUG-007 | Nothing tied a checkpoint to its tokenizer or settings | b18bb3a | Yes |
| BUG-008 | Evaluating a run changed its weights | f9a945b | Yes |
| BUG-009 | The Apple GPU crashed on its first operation; the first fix was a wrong guess | fb7d9c4 (after 44a67ff and c2b14c8) | Yes, the wrong guess was pushed and then removed |

## 6. Known gaps

Each of these is a difference between what the plan (`PLAN.md` in this folder's parent) or the README says and what the code at the verified commit does.

| ID | Gap | Evidence | Closed by |
|---|---|---|---|
| GAP-002 | No training has run on a GPU. The Apple GPU turned out to be unusable on the owner's Mac (BUG-009), so the Mac trains on its processor. The half precision path on an NVIDIA GPU, which Colab would use, is still untried | No GPU log in the repository | The first Colab session |
| GAP-004 | The corpus is narrower than the plan describes. It is Amazon reviews plus GoEmotions comments only, about 99% reviews by document count. DynaSent and the politeness text are not in it | `corpus_texts` in `training/data.py` | Not planned to close before pretraining; a limit to state in the README |
| GAP-005 | The tokenizer was trained on the first 1,500,000 documents, not the whole corpus | `RUNBOOK.md`, section 2 | Accepted; common words are well covered by then |
| GAP-006 | The probe passes when the pretrained encoder is more than 2 points ahead on both tasks. That margin is a judgement, not a measured noise level | `run` in `training/probe.py` | Repeating the probe over seeds, if it ever gives a borderline result |
| GAP-007 | The Apache 2.0 tag on the Amazon polarity dataset was set by its uploader, not by Amazon | `DATA.md` | The licence check before release |
| GAP-008 | CI does not run the slopsquatting check on the lock file, because that tool is not part of this repository. It is run by hand before each dependency change. CI does run `pip-audit` | `.github/workflows/ci.yml` | Not planned |
| GAP-009 | Commit c9dd596 has no CI result of its own. Its run was cancelled when the next commit was pushed seconds later, because the workflow cancels a run that is superseded. The next commit, 0c7b942, passed with the same code plus a document | The Actions history | Nothing to fix; a reason not to push twice in a row |
| GAP-015 | Three safeguards the plan describes are not built: checksums on the downloaded data (revisions are pinned by commit hash instead), a sha256 manifest for the baseline model files (the encoder has one, [chapter 10](10-export-and-the-runtime.md), CON-102), and a lint rule plus a test that stop the package importing training code | `PLAN.md` sections 2 and 4 against the code | Open |
| GAP-017 | The build backend (hatchling) and `pip-audit` are fetched by version, outside the hashed lock file | `pyproject.toml`, `.github/workflows/ci.yml` | Open |
| GAP-018 | Stopping with Ctrl-C in the middle of a step may save weights one update ahead of the step counter, and a hard kill followed by a resume logs some steps twice in `log.jsonl`. Both are reasoned from the code, not observed | `Trainer.run` in `training/pretrain.py` | Open; neither changes the result of a run that finishes |
| GAP-019 | The validation share of the corpus is the last 1% of documents, which is all Amazon reviews. Validation accuracy says nothing about the GoEmotions style text | `Corpus.__init__` in `training/pretrain.py`, `corpus_texts` in `training/data.py` | Open |
| GAP-020 | The Colab notebook has not been run on Colab. Its cells were written against the same commands that run here, but the Drive mount, Colab's own PyTorch and the GPU path are untried. It also installs with pip against whatever versions Colab has, outside the hashed lock file | `notebooks/pretrain_colab.ipynb` | The first Colab session |
| GAP-021 | A replaced token detection run is only proved reproducible on the CPU. The generator's guesses are drawn on the training device. The checkpoint stores that device's random state for CUDA but not for the Apple GPU, and evaluation cannot put the Apple GPU's stream back (BUG-008) | `sample_tokens`, `Trainer.save` and `Trainer.evaluate` in `training/pretrain.py` | Open; the run still resumes, it just may not match bit for bit |
| GAP-022 | No run shows the discriminator learning from the real generator's guesses. On both toy corpora its F1 stays near zero once the generator has learned a little (BUG-006), and the only run on real text is an 80 step smoke test | Measured for BUG-006 | The `f1` column of the first real run. The masked language model run is the fallback if it stays at zero |
| GAP-023 | The probe does not check that a checkpoint's tokenizer hash matches the tokenizer file it loads | `training/probe.py` | Open |
| GAP-024 | The baseline model file carries a 30,000 by 64 table of weights (about 3.8 MB before compression, in a 4.2 MB file) that turns a text into a small vector, and the pipeline no longer reads that vector. Themes moved to content words ([chapter 03](03-the-profiler.md)) | `predict_rows` in `src/sentext/baseline.py`, `profile` in `src/sentext/pipeline.py` | Dropping the table at the next baseline retrain, unless something comes to need it |
| GAP-025 | The part of reservoir sampling that replaces a kept row has never run in a test, because no test file has more than 20,000 rows | `profile` in `src/sentext/pipeline.py` | A test with the sample size made small |
| GAP-028 | The demo's container image installs the `web` extra only, so the hosted demo cannot use the encoder even once a trained one is in the package. The plan's "limit the encoder to about 500 rows" on the hosted demo is not built either | `Dockerfile`, `Settings` in `src/sentext/web.py` | Decided once a real encoder exists and its memory use on the free host is known |
| GAP-029 | Nothing in CI builds the container image, and `docker build` has never been run. The same install steps were run by hand outside Docker | `.github/workflows/ci.yml` | A build on the host at deployment |
| GAP-035 | Calibration covers the baseline's sentiment only. Emotion probabilities are not calibrated (they are never shown, only compared with thresholds), and the encoder blend has no temperature of its own, so with an encoder in use the confidence mixes a calibrated and an uncalibrated model. One temperature also cannot suit both kinds of text: Reddit comments stay about 8 points overconfident | `training/calibrate.py`, `EncoderAnalyzer.blend` in `src/sentext/encoder.py`; measured in [chapter 09](09-benchmarks-and-calibration.md), section 7 | A temperature for the blend when a trained encoder exists |
| GAP-032 | The sample report is built on every push but not published, because GitHub Pages is not switched on for the repository. The workflow skips the publishing step until it is | `.github/workflows/pages.yml` | The owner's checklist |
| GAP-033 | The message of commit 4a142e0 says the behaviour checks have 72 cases. There are 66 (16, 14, 12, 12 and 12). The code, the README and chapter 09 have the right number | `git show 4a142e0`, `benchmarks/behaviour.py` | Left as it is: fixing it would mean rewriting history on main |
| GAP-030 | No joint training run on a real pretraining checkpoint exists. Every joint training, export and runtime number in chapters 08 and 10 is from a 30 step smoke model | `benchmarks/results.json` holds the baseline only | The runs on Wednesday |


### Closed gaps

| ID | Gap | Closed by |
|---|---|---|
| GAP-001 | The profiler did not exist | Commits c886524 to 7a704cd. Taught in [chapter 02](02-text-as-data-and-the-baseline-models.md) and [chapter 03](03-the-profiler.md) |
| GAP-003 | Replaced token detection was not built | Commit d331a8f. Taught in [chapter 07](07-pretraining.md) |
| GAP-010 | A test that did not call the batcher | BUG-004 |
| GAP-011 | An overstated comment about the cost of scoring every position | BUG-005 |
| GAP-012 | "16,000 merges" in a docstring | BUG-005 |
| GAP-013 | Nothing tied a checkpoint or corpus to its tokenizer, and resume checked little | BUG-007 |
| GAP-016 | The plan expected a float export of "about 10.5 MB" | Export is built and the 32 bit file is 21.3 MB, as 5,257,216 weights at 4 bytes each predict. The plan's figure was wrong. [Chapter 10](10-export-and-the-runtime.md), CON-101 |
| GAP-026 | The first benchmark on the Mac crashed in PyTorch's Apple GPU code | BUG-009 |
| GAP-031 | Calibration was not built and nothing read the calibration split | Commit 3606f72: a temperature for the baseline's sentiment and the `sx_needs_review` column. [Chapter 09](09-benchmarks-and-calibration.md), CON-124 to CON-126. What it leaves open is GAP-035 |
| GAP-034 | The behaviour checks and `sentext text` always used the baseline | Commit 32e823c: both go through `ShippedModels` and take `--backend` |
| GAP-027 | Chapters 08, 10 and 11 were not written though their code existed | Written: [08](08-joint-training-and-the-hybrid.md), [10](10-export-and-the-runtime.md), [11](11-the-web-demo.md) |
| GAP-014 | No test covered the fused attention path on an all padding row | Commit b18bb3a added `test_both_attention_paths_agree_around_an_all_padding_row` in `tests/test_encoder.py` |

---

## Check your understanding

1. `git status` shows a new folder as untracked on your machine, but a colleague who cloned the repository does not have it and CI cannot import it. What is the first file to look at, and what would you look for?
2. The tokenizer in BUG-002 passed every test. Why was it still wrong, and what would have been lost by leaving it?
3. A learning test fails with accuracy near the level of always guessing the commonest token. Name the two explanations and one quick check that separates them.
4. Why is "the pretrained encoder scores 68%" not enough to say pretraining works, and what does the probe compare it with?
5. BUG-004 was a test that passed. What was wrong with it, and what was done to show the replacement is better?
6. In BUG-006 the first explanation blamed the toy corpus. Which experiment showed that was wrong, and what is still unknown?

<details>
<summary>Answers</summary>

1. `.gitignore`. Look for a pattern with no leading slash that matches the folder's name at any depth, as `textsense/` did in BUG-001. `git check-ignore -v <path>` prints the line responsible.
2. It behaved correctly but spent about a dozen of its 300 base alphabet slots on control characters that carry no meaning. Real characters pushed out of the alphabet encode as `[UNK]`, and the model would have learned vectors for noise (BUG-002, fixed in c594e9e by `normalize` in `src/sentext/bpe.py`).
3. Either the model or training loop is broken, or it has not trained long enough. `test_model_can_memorise_one_batch` in `tests/test_pretrain.py` separates them: if the model can drive the loss to near zero on one fixed batch, the path from loss to weights works, and the next thing to try is more steps (BUG-003).
4. An untrained encoder with random weights already scores 64% on that task, because averaged random projections of the tokens still carry which words are present. The probe in `training/probe.py` trains the same linear classifier on both and passes only if the pretrained one is clearly ahead on both tasks.
5. It never called `Corpus.batch`; it checked numbers it had drawn itself, so it could not fail. The replacement inspects real batches, and it was shown to fail when the split check was removed from the batcher by hand: 56 of 60 training batches then contained validation tokens (BUG-004, commit 866970a).
6. Running the old corpus with random guesses in place of the generator: the discriminator then learns there just as well (F1 0.64 at 1,000 steps), while with the real generator its F1 stays near zero on both corpora. So the generator's increasingly plausible mistakes are the decisive factor. Still unknown: whether the discriminator learns from the real generator on real text. No run shows it yet (BUG-006, GAP-022).

</details>
