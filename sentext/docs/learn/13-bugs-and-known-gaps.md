# 13. Bugs and known gaps

What you will learn:

- Every defect found so far, as a story: what went wrong, how it was found, why it mattered, the fix and the proof
- Which of them reached the repository and which were caught before a commit
- The gaps between what the plan promises and what the code does today
- The lessons that carry over to other projects

Before this, read: [chapter 01](01-the-big-picture.md) (what the project is). The stories lean on [chapter 05](05-the-tokenizer.md) and [chapter 07](07-pretraining.md).

---

## 1. How bugs are recorded here

The repository keeps no bug register, so this chapter is the register. Bugs are numbered `BUG-001` onward in the order they were fixed, and each story names the commit that fixed it. Problems that are known and not fixed are numbered `GAP-001` onward in section 4.

Two of the three stories below are about defects that were caught before the faulty version was committed. They are told anyway, and marked, because how they were caught is the useful part. For those the evidence is the output seen while building, not a commit, and the story says so.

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

## 3. Bugs covered

| ID | Bug | Fixed in | Reached the repository |
|---|---|---|---|
| BUG-001 | A `.gitignore` line would have hidden the package | 879987e | Yes, inherited from the prototype |
| BUG-002 | Control characters in the tokenizer vocabulary | c594e9e | No, caught before commit |
| BUG-003 | A learning test with too few steps | 2fc8330 | No, caught before commit |

## 4. Known gaps

Each of these is a difference between what the plan (`PLAN.md` in this folder's parent) or the README says and what the code at the verified commit does.

| ID | Gap | Evidence | Closed by |
|---|---|---|---|
| GAP-001 | The profiler does not exist yet. There is no reader, pipeline, baseline model, report, command line or web app. `README.md` describes the finished tool | `git ls-files` shows only `bpe.py` in the package | Days 1 to 3 of the plan |
| GAP-002 | Nothing has been run on a GPU. The Apple GPU path and the half precision path on CUDA are untested; every number so far is from a 4 vCPU cloud machine | No GPU log in the repository | The first benchmark on the Mac and on Colab |
| GAP-003 | Replaced token detection, the second pretraining method in the plan, is not built | `training/pretrain.py` has only `MaskedLanguageModel` | Day 2 of the plan |
| GAP-004 | The corpus is narrower than the plan describes. It is Amazon reviews plus GoEmotions comments only, about 99% reviews by document count. DynaSent and the politeness text are not in it | `corpus_texts` in `training/data.py` | Not planned to close before pretraining; a limit to state in the README |
| GAP-005 | The tokenizer was trained on the first 1,500,000 documents, not the whole corpus | `RUNBOOK.md`, section 2 | Accepted; common words are well covered by then |
| GAP-006 | The probe passes when the pretrained encoder is more than 2 points ahead on both tasks. That margin is a judgement, not a measured noise level | `run` in `training/probe.py` | Repeating the probe over seeds, if it ever gives a borderline result |
| GAP-007 | The Apache 2.0 tag on the Amazon polarity dataset was set by its uploader, not by Amazon | `DATA.md` | The licence check before release |
| GAP-008 | CI does not run the slopsquatting check on the lock file, because that tool is not part of this repository. It is run by hand before each dependency change. CI does run `pip-audit` | `.github/workflows/ci.yml` | Not planned |
| GAP-009 | Commit c9dd596 has no CI result of its own. Its run was cancelled when the next commit was pushed seconds later, because the workflow cancels a run that is superseded. The next commit, 0c7b942, passed with the same code plus a document | The Actions history | Nothing to fix; a reason not to push twice in a row |
| GAP-010 | The test meant to show that validation documents never reach a training batch does not call the batcher. It draws its own random numbers and checks those, so it would pass even if `Corpus.batch` were wrong. The property does hold: a scan of the built corpus for chapter 07 found no leak | `test_validation_documents_never_appear_in_training_batches` in `tests/test_pretrain.py` | A rewrite of the test that inspects real batches |
| GAP-011 | A comment in `MaskedLanguageModel.forward` says scoring every position "would cost far more than the encoder itself". Timed on CPU for chapter 07, a step took about 0.48 s with logits at masked positions only and about 0.8 s at all positions, against about 0.4 s for the encoder alone. The saving is real but the comment overstates it | `training/pretrain.py` | Rewording the comment with the measured numbers |
| GAP-012 | The module docstring of the trainer says "16,000 merges". 16,000 is the vocabulary size; the shipped tokenizer has 15,642 merges | `training/bpe_train.py` | Rewording |
| GAP-013 | Nothing ties a checkpoint or an encoded corpus to the tokenizer file it was made with, and a resumed run only checks the model shape and the step count, not the batch size, warmup or seed. Retraining the tokenizer means encoding the corpus and pretraining again, and today that rule is kept by hand | `Trainer.load` in `training/pretrain.py` | Storing a hash of the tokenizer and the full training settings in the checkpoint and comparing on load |
| GAP-014 | The hand written attention and the fused one give different vectors for a row that is all padding (both finite; mean pooling returns zeros either way). No test covers the fused path for that case. No caller produces such a row today, because every encoded text has `[CLS]` and `[SEP]` | Measured while writing chapter 06 | A test that pins the behaviour, before export uses the hand written path |
| GAP-015 | Three safeguards the plan describes are not built: checksums on the downloaded data (revisions are pinned by commit hash instead), a sha256 manifest for the model files, and a lint rule plus a test that stop the package importing training code | `PLAN.md` sections 2 and 4 against the code | The manifest and the import rule arrive with the model loader; data checksums are open |
| GAP-016 | The plan expects a float export of "about 10.5 MB". 5,257,216 weights at 4 bytes each are 21 MB, so that figure only fits 2 bytes per weight | `PLAN.md` section 5 | Settled when export is built |
| GAP-017 | The build backend (hatchling) and `pip-audit` are fetched by version, outside the hashed lock file | `pyproject.toml`, `.github/workflows/ci.yml` | Open |
| GAP-018 | Stopping with Ctrl-C in the middle of a step may save weights one update ahead of the step counter, and a hard kill followed by a resume logs some steps twice in `log.jsonl`. Both are reasoned from the code, not observed | `Trainer.run` in `training/pretrain.py` | Open; neither changes the result of a run that finishes |
| GAP-019 | The validation share of the corpus is the last 1% of documents, which is all Amazon reviews. Validation accuracy says nothing about the GoEmotions style text | `Corpus.__init__` in `training/pretrain.py`, `corpus_texts` in `training/data.py` | Open |

---

## Check your understanding

1. `git status` shows a new folder as untracked on your machine, but a colleague who cloned the repository does not have it and CI cannot import it. What is the first file to look at, and what would you look for?
2. The tokenizer in BUG-002 passed every test. Why was it still wrong, and what would have been lost by leaving it?
3. A learning test fails with accuracy near the level of always guessing the commonest token. Name the two explanations and one quick check that separates them.
4. Why is "the pretrained encoder scores 68%" not enough to say pretraining works, and what does the probe compare it with?
5. GAP-009 says a commit has no CI result. Why did that happen, and is the code in that commit untested?

<details>
<summary>Answers</summary>

1. `.gitignore`. Look for a pattern with no leading slash that matches the folder's name at any depth, as `textsense/` did in BUG-001. `git check-ignore -v <path>` prints the line responsible.
2. It behaved correctly but spent about a dozen of its 300 base alphabet slots on control characters that carry no meaning. Real characters pushed out of the alphabet encode as `[UNK]`, and the model would have learned vectors for noise (BUG-002, fixed in c594e9e by `normalize` in `src/sentext/bpe.py`).
3. Either the model or training loop is broken, or it has not trained long enough. `test_model_can_memorise_one_batch` in `tests/test_pretrain.py` separates them: if the model can drive the loss to near zero on one fixed batch, the path from loss to weights works, and the next thing to try is more steps (BUG-003).
4. An untrained encoder with random weights already scores 64% on that task, because averaged random projections of the tokens still carry which words are present. The probe in `training/probe.py` trains the same linear classifier on both and passes only if the pretrained one is clearly ahead on both tasks.
5. The workflow cancels a run when a newer commit arrives on the same branch, and the next commit was pushed seconds later. The code is tested: the following commit, 0c7b942, contains everything in c9dd596 plus one document, and its run passed (GAP-009).

</details>
