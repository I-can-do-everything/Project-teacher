# 09. Benchmarks and calibration

What you will learn:

- How every number in the README is tied to a measurement, so the two cannot drift apart
- What a behaviour check is, and how it differs from a test set score
- What the baseline got on those checks, and the one failure that can be explained from its vocabulary
- How a test can pin down what a model does today
- What calibration is, how one number corrects it, and what it did and did not fix here
- How rows the model is unsure of are marked for a person to look at

Before this, read: [chapter 02](02-text-as-data-and-the-baseline-models.md) (the baseline, its features and its scores, CON-071 to CON-076). [Chapter 08](08-joint-training-and-the-hybrid.md) helps with the rows the table will gain, but is not needed for what exists today.

Checked against commit `32e823c` of the code repository. Only the baseline has been measured: no trained encoder exists yet.

---

## 1. Where this sits

A project that claims its models work has to show numbers, and the reader has to be able to trust that the numbers shown are the numbers measured. This chapter is about that chain: measure, store, publish, and check that the three agree.

The code is in `benchmarks/`: `results.json` holds every score, `table.py` turns it into the README's tables, and `behaviour.py` is a second kind of measurement, described in section 3. The third kind, calibration, is fitted and measured by `training/calibrate.py` (sections 6 to 8).

## 2. One source for every published number (CON-120)

### 2.1 The idea

The easiest way for a README to be wrong is for someone to type a number into it. The model is retrained, the score moves, the sentence stays. Nobody lied; the number just stopped being true.

The fix is to never type them. Scores are written to one file by the code that measures them. The table in the README is generated from that file by a script. A test compares the two and fails when they differ. The file is called the single source of truth.

### 2.2 Why it matters here

This project's whole claim is "trained from scratch, and here is how well it does". A stale number would undercut exactly that.

### 2.3 How this project does it

`benchmarks/results.json` is written by the training scripts: `training/baselines.py` writes the `baseline` entry, and each joint training run adds an `encoder_<name>` entry ([chapter 08](08-joint-training-and-the-hybrid.md), CON-094).

`benchmarks/table.py` reads it. The README has pairs of invisible markers, and the script replaces whatever sits between them:

```python
def with_table(readme: str, table: str, name: str = "benchmarks") -> str:
    start, end = markers(name)
    before, rest = readme.split(start, 1)
    return f"{before}{start}\n{table}\n{end}{rest.split(end, 1)[1]}"
```

The README has three generated tables (test scores, behaviour checks, calibration), each between its own pair of markers. There are three ways to run the script: `python -m benchmarks.table` prints the tables, `--write` puts them into the README, and `--check` fails if the README is out of date.

Runs that differ only in their seed are folded into one row. `benchmarks/table.py`, function `cell`:

```python
def cell(values: Sequence[float | None]) -> str:
    """One run as a number; several seeds as their mean and their range."""
    found = [value for value in values if value is not None]
    if not found:
        return ""
    mean = sum(found) / len(found)
    if len(found) == 1:
        return f"{mean:.3f}"
    return f"{mean:.3f} ({min(found):.3f} to {max(found):.3f})"
```

One run shows as `0.577`. Three seeds will show as the mean and the range, `0.600 (0.500 to 0.700)`, so a reader can see how much of a difference between two rows is luck ([chapter 08](08-joint-training-and-the-hybrid.md), CON-094).

Today the table has one row:

| Model | Emotion, macro F1 | Sentiment, macro F1 | Amazon polarity, accuracy | SST-2, accuracy |
|---|---|---|---|---|
| Baseline | 0.577 | 0.640 | 0.916 | 0.751 |

What each column means, and what it does not show, is in [chapter 02](02-text-as-data-and-the-baseline-models.md) (CON-076).

### 2.4 What goes wrong without it

`tests/test_benchmark_table.py`, test `test_the_readme_tables_match_the_stored_results`:

```python
def test_the_readme_tables_match_the_stored_results() -> None:
    # If this fails after new results: python -m benchmarks.table --write
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    readme = README_PATH.read_text(encoding="utf-8")
    for name, build in TABLES.items():
        assert in_readme(readme, name) == build(results), name
```

It runs in CI on every push. Pushing new results without regenerating the README turns the build red, with the command to run in the comment.

What this does not protect: `results.json` itself. Anyone can edit that file by hand. The protection there is that the commands that produce it are in `RUNBOOK.md` and can be rerun.

## 3. Behaviour checks (CON-121)

### 3.1 The idea

A test set score answers "how often is the model right on text like its training data?" It does not answer "what is the model reacting to?" A model can score well by leaning on something shallow.

A behaviour check is a small experiment. Write two sentences that differ in exactly one thing, and state in advance what should happen to the answer. Sentences built this way are called minimal pairs.

- Swap "great" for "terrible". The sentiment should flip.
- Add "not". The sentiment should move.
- Change "Anna" to "David". The sentiment should stay where it was.

Each group of pairs tests one ability in isolation. A failure points at something specific, where a low test score points at nothing.

### 3.2 Why it matters here

The baseline counts words and pairs of neighbouring words ([chapter 02](02-text-as-data-and-the-baseline-models.md), CON-071). The encoder reads the sentence in order. If the encoder is worth shipping, the place it should show is where word order matters, and negation is the plainest case of that. The test sets do not isolate it. These checks do.

### 3.3 How this project does it

`benchmarks/behaviour.py` holds 66 cases in five groups, all written by hand for this project:

| Group | Cases | The question | Passes when |
|---|---|---|---|
| Opposite words | 16 pairs | One word swapped for its opposite | The first is positive and the second negative |
| Negation | 14 pairs | "not" added | The plain one has the expected sentiment and the negated one does not |
| Unimportant | 12 pairs | A name, number or product changed | Both get the same sentiment |
| Plain facts | 12 sentences | No opinion at all | It is called neutral |
| Emotion words | 12 sentences | An emotion named outright | That emotion is among those found |

The negation group, as scored in `run`:

```python
    plain, _ = label([a for a, _, _ in NEGATION])
    negated, _ = label([b for _, b, _ in NEGATION])
    record(
        "negation",
        [
            (a == want and b != want, f"{case[0]} / {case[1]} ({a}, {b})")
            for case, a, b, want in zip(
                NEGATION, plain, negated, [want for _, _, want in NEGATION], strict=True
            )
        ],
    )

```

Note what counts as a pass for a negated sentence: anything other than the original sentiment. "This is not good" may come out negative or neutral. The check asks only that the model noticed.

`run` takes any function that turns texts into labels. `labeller` builds one from `ShippedModels` in `src/sentext/encoder.py`, which answers the way the tool itself does: the baseline, blended with the encoder when one is in use ([chapter 10](10-export-and-the-runtime.md), CON-103). `python -m benchmarks.behaviour --backend encoder` puts the same cases to that blend and stores its counts next to that model's test scores. No trained encoder exists yet, so today that command reports there is nothing to check, and only the baseline has numbers.

### 3.4 What goes wrong without it

Two tests in `tests/test_behaviour.py` check the scoring itself, with made up models. `test_a_model_that_is_always_right_passes_everything` does what its name says. `test_a_model_that_says_neutral_to_everything_passes_only_the_groups_it_should` is the more useful one: a model that answers "neutral" to everything passes every "unimportant" pair and every plain fact, and nothing else. So a high score on those two groups alone proves little, and they have to be read next to the other three.

## 4. What the baseline got (CON-122)

### 4.1 The idea

Running a check is half the work. The other half is reading the failures one at a time and separating what can be explained from what cannot.

### 4.2 Why it matters here

These counts go in the README. Anyone who looks at them will ask why.

### 4.3 How this project does it

Measured with `python -m benchmarks.behaviour`, on the baseline shipped at this commit:

| Group | Passed |
|---|---|
| Opposite words | 11 of 16 |
| Negation | 8 of 14 |
| Unimportant | 11 of 12 |
| Plain facts | 9 of 12 |
| Emotion words | 10 of 12 |

The cases were written before the first run and have not been changed since.

**One failure that can be explained.** Two negation pairs with the same shape went opposite ways:

| Sentence | Negative | Neutral | Positive |
|---|---|---|---|
| The service was bad. | 0.03 | 0.97 | 0.00 |
| The service was not bad. | 0.07 | 0.21 | 0.72 |
| The wait was terrible. | 0.62 | 0.38 | 0.01 |
| The wait was not terrible. | 0.98 | 0.02 | 0.00 |

"Not bad" moved the answer to positive. "Not terrible" made it more negative. The baseline's vocabulary (`src/sentext/assets/models/baseline_vocab.txt`) explains the difference: the pair "not bad" is one of its 30,000 features, and "not terrible" is not. Where a negated pair was common enough in training to become a feature, the model learned what it means. Where it was not, "not" and "terrible" are scored as two separate words, and "terrible" wins. The same is true of "not annoying", which is also missing and also failed.

That is the limit of counting pairs: it handles the negations it has seen and no others.

**Failures recorded without an explanation.** Five of the opposite word pairs failed because one or both sides were called neutral: "Delivery was fast" and "Delivery was slow" both came out neutral at 0.95 or more. "The service was bad" was called neutral too, as the table shows. Short, flat sentences seem to lean neutral, but that has not been tested and is a guess. "The blue one arrived damaged" was called positive and the green one neutral. Nothing here explains that.

### 4.4 What goes wrong without it

Without the per case output these would be five numbers. `python -m benchmarks.behaviour` prints every failed case with the labels it got, which is where the table above came from.

Sixty six cases is a small set. One case is 6 to 8 points in any group, so a difference of one or two cases between two models means nothing.

## 5. Pinning down what a model does today (CON-123)

### 5.1 The idea

Most tests state what the code should do. Some state what it does now, with no claim that this is right. Their job is to make a change visible: if the behaviour moves, the test fails and someone has to look. These are sometimes called characterisation tests.

### 5.2 Why it matters here

The baseline's behaviour counts are published. If the model file is replaced and the counts change, the README would be wrong in a way the table check alone cannot see, because `results.json` would still hold the old counts.

### 5.3 How this project does it

`tests/test_behaviour.py`, test `test_stored_counts_are_what_the_shipped_baseline_does`:

```python
def test_stored_counts_are_what_the_shipped_baseline_does() -> None:
    # If this fails after retraining the baseline: python -m benchmarks.behaviour --write
    stored = json.loads(behaviour.RESULTS_PATH.read_text(encoding="utf-8"))["baseline"]["behaviour"]
    now = behaviour.run(behaviour.baseline_labeller())
    assert stored == {
        name: {"cases": group["cases"], "passed": group["passed"]} for name, group in now.items()
    }
```

It reruns all 66 cases on the shipped model and compares the counts to the stored ones. Together with the table check from section 2 this closes the chain: the model in the package, the numbers in `results.json` and the table in the README have to agree, or CI fails.

The test does not say 8 of 14 on negation is acceptable. It says that is what is true.

### 5.4 What goes wrong without it

The chain is only this tight for the behaviour checks, because they take a fraction of a second. The test set scores in the main table need the datasets and minutes of computing, so no test reruns them. They are as fresh as the last run of `training/baselines.py`.

## 6. Calibration: can a confidence be believed? (CON-124)

### 6.1 The idea

Next to every sentiment the tool prints a confidence: the largest of the three probabilities. A confidence is only worth printing if it means something. The meaning it should have is simple: of all the rows where the model says 70%, about 70% should be right. A model for which that holds is called calibrated.

Most trained models are not. They are usually overconfident: they say 90% and are right 75% of the time.

The standard measurement is the expected calibration error. Sort the rows into ten groups by confidence (0 to 10%, 10 to 20%, and so on). In each group compare two numbers: the average confidence, and the share the model actually got right. The error is the average gap, weighted by how many rows are in each group. Zero means every confidence can be taken at face value. A model that always says 90% and is right half the time has an error of 0.4.

### 6.2 Why it matters here

`sx_sentiment_confidence` is a column in the output. People will sort by it and filter on it. If 0.90 does not mean 90%, those decisions are made on a number that only looks like a probability.

### 6.3 How this project does it

`training/calibrate.py`, function `calibration_error`:

```python
    confidence = probabilities.max(axis=1)
    correct = probabilities.argmax(axis=1) == labels
    group = np.minimum((confidence * bins).astype(int), bins - 1)
    error = 0.0
    for index in range(bins):
        members = group == index
        if members.any():
            gap = abs(float(confidence[members].mean()) - float(correct[members].mean()))
            error += gap * float(members.mean())
```

Measured on the baseline as it came out of training:

| Texts | Accuracy | Average confidence | Calibration error |
|---|---|---|---|
| GoEmotions test (Reddit comments) | 0.658 | 0.833 | 0.175 |
| Amazon polarity test (reviews) | 0.912 | 0.932 | 0.022 |

On reviews the model is nearly honest: 93% sure, 91% right. On Reddit comments it is 83% sure and 66% right. That is a model that does not know which of its answers are shaky.

### 6.4 What goes wrong without it

`tests/test_calibrate.py`, test `test_calibration_error_is_the_gap_between_confidence_and_accuracy`, checks the two worked cases: always 90% sure and right half the time gives 0.4, and 75% sure with three in four right gives 0.

## 7. One number that corrects it: temperature (CON-125)

### 7.1 The idea

The model's probabilities come from scores pushed through a softmax ([chapter 02](02-text-as-data-and-the-baseline-models.md), CON-073). Divide every score by the same number before the softmax and the probabilities change shape. A number above 1 flattens them: 0.90 might become 0.75. A number below 1 sharpens them. That number is called the temperature.

Two properties make this the standard fix. Dividing all scores by the same positive number never changes which one is largest, so the label never changes, and accuracy and F1 stay exactly where they were. Only the confidence moves. And there is one number to fit, so it cannot memorise anything.

The temperature is chosen as the value that makes the true labels most likely on held out text. It has to be held out: on its own training data a model is right more often than it will be anywhere else, so a temperature fitted there would leave it overconfident. And the validation split has already been used to choose settings. This is the job the calibration split was set aside for before any model was trained ([chapter 02](02-text-as-data-and-the-baseline-models.md), CON-075).

### 7.2 Why it matters here

The baseline is a linear model and cannot be retrained into honesty about text it finds hard. One number fitted afterwards is cheap, and it carries over unchanged to the encoder later.

### 7.3 How this project does it

`training/calibrate.py`, function `fit_temperature`:

```python
    grid = np.exp(np.linspace(np.log(0.25), np.log(8.0), 141))
    losses = [log_loss(temper(probabilities, float(t)), labels) for t in grid]
    return round(float(grid[int(np.argmin(losses))]), 3)
```

It tries 141 temperatures between 0.25 and 8 and keeps the one with the lowest log loss, which is the same thing as the highest likelihood of the true labels. A search this plain is enough for one number.

`python -m training.calibrate` fitted it on the 9,348 held out texts and got **1.641**: the model was overconfident. The number is stored as one more array in `baseline.npz` and used every time the baseline predicts.

`src/sentext/baseline.py`, method `BaselineAnalyzer.predict_rows`:

```python
            sentiment=_softmax(
                (project(rows, self.sentiment_weights) + self.sentiment_bias)
                / self.sentiment_temperature
            ),
```

The effect, measured:

| Texts | Calibration error, as trained | With the temperature | Log loss, as trained | With the temperature |
|---|---|---|---|---|
| Calibration split (where it was fitted) | 0.055 | 0.006 | 0.405 | 0.361 |
| GoEmotions test | 0.175 | 0.084 | 1.027 | 0.829 |
| Amazon polarity test | 0.022 | 0.030 | 0.238 | 0.237 |

Read the rows separately, because they say different things.

The first row is the split the number was fitted on, so near zero is expected and proves little.

On Reddit comments the error halves. It is still 0.084: the confidence there remains about 8 points too high on average.

On reviews the error went up slightly, from 0.022 to 0.030. The fix made the already honest case a little worse.

**Why one temperature cannot serve both.** Fitting a separate temperature to each kind of text shows it. Measured for this chapter, not stored in the repository:

| Texts | Temperature that suits them alone |
|---|---|
| Reddit comments in the calibration split (1,816) | 2.56 |
| Reviews in the calibration split (7,532) | 1.31 |
| GoEmotions test | 2.50 |
| Amazon polarity test | 1.28 |

Reddit comments want about 2.5 and reviews about 1.3. Four in five calibration texts are reviews, so the single fitted value, 1.64, sits between the two and nearer the reviews. With its own temperature the GoEmotions test error would fall to 0.017. But the tool does not know which kind of text it is reading, so it gets one number.

### 7.4 What goes wrong without it

Three tests in `tests/test_calibrate.py`:

- `test_temper_keeps_the_winner_and_one_is_no_change`: a temperature of 1 changes nothing, and any other never changes the winning label.
- `test_fit_temperature_undoes_overconfidence`: honest made up probabilities are sharpened by a factor of 3, and the fit has to find a temperature close to 3 again.
- `test_the_shipped_model_carries_the_temperature_that_was_measured`: the number inside the shipped model file and the one in `results.json` must agree, the same pinning idea as section 5.

Because the label never changes, the test scores in section 2 and the behaviour counts in section 4 are the same before and after. The behaviour test from section 5 was rerun and still passes.

## 8. Marking rows for a person to look at (CON-126)

### 8.1 The idea

Once a confidence roughly means what it says, a line can be drawn with a reason behind it. Below 50%, the model expects to be wrong about that row more often than right. The honest thing to do with such a row is not to hide the label but to say so, and let a person decide.

### 8.2 Why it matters here

Someone using the output to count complaints wants to know which rows not to trust. A flag they can filter on is more useful than a number they have to interpret.

### 8.3 How this project does it

`src/sentext/pipeline.py`, function `profile`:

```python
    needs_review = usable & (confidence < config.review_below)
```

`Config.review_below` is 0.5. Marked rows get `yes` in a new column, `sx_needs_review`, and the report and the command line summary say how many there are. On the packaged sample file it is 12 of the 197 rows analysed.

Does the flag find the right rows? Measured with the temperature applied:

| Texts | Rows marked | Accuracy on marked rows | Accuracy on the rest |
|---|---|---|---|
| GoEmotions test | 10.8% | 43.3% | 68.5% |
| Amazon polarity test | 1.0% | 51.0% | 91.6% |
| SST-2 (no model here was trained on it) | 16.6% | not measured | not measured |

It does separate them: marked rows are right about half the time or less, and the rest clearly more often. It is far from catching every mistake. On Reddit comments the unmarked rows are still wrong almost a third of the time. The flag finds the rows the model itself doubts, and a model can be confidently wrong.

SST-2 has no neutral label, so a three way accuracy cannot be computed for it. The share marked is the only number, and it is the highest of the three, which fits text from somewhere new.

### 8.4 What goes wrong without it

`tests/test_pipeline.py` has `test_rows_the_model_is_unsure_of_are_marked_for_review` (marked rows have a confidence under the line, unmarked ones do not, and the report's count matches the file) and `test_the_review_line_can_be_moved` (at 0 nothing is marked, above 1 everything is).

One wrinkle the first of those tests ran into: the confidence column is rounded to two places, so a row at 0.497 reads `0.50` and is still marked.

## 9. Not built yet

- **Calibration of anything but the baseline's sentiment.** The emotion probabilities are not calibrated; they are never shown, only compared with their thresholds. And when an encoder is in use, the final probabilities are a blend of the calibrated baseline and an uncalibrated encoder, with no temperature of its own. That is GAP-035 in [chapter 13](13-bugs-and-known-gaps.md).
- **Encoder rows.** All three tables have baseline numbers only, until the joint training runs happen.
- **Seeds and intervals.** The table can show a range over seeds. No model has been run with more than one.

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` (section 5) says calibration is "temperature for sentiment, one per class for emotion, fitted on the quantised model". The code fits one temperature, for sentiment, on the baseline.

> **Docs and code differ.** `PLAN.md` (section 5) says rows "under a confidence threshold" get the flag, without saying how the threshold is chosen. The code uses a fixed 0.5 on the calibrated confidence and measures what that catches.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-120 | One source for every published number | [Section 2](#2-one-source-for-every-published-number-con-120) |
| CON-121 | Behaviour checks with minimal pairs | [Section 3](#3-behaviour-checks-con-121) |
| CON-122 | Reading failures: what the baseline got and why | [Section 4](#4-what-the-baseline-got-con-122) |
| CON-123 | A test that pins down current behaviour | [Section 5](#5-pinning-down-what-a-model-does-today-con-123) |
| CON-124 | Calibration and the expected calibration error | [Section 6](#6-calibration-can-a-confidence-be-believed-con-124) |
| CON-125 | Temperature scaling, fitted on held out text | [Section 7](#7-one-number-that-corrects-it-temperature-con-125) |
| CON-126 | Marking unsure rows for review | [Section 8](#8-marking-rows-for-a-person-to-look-at-con-126) |

## Check your understanding

1. A new joint training run adds scores to `results.json`, and the commit is pushed without touching the README. What happens, and what is the fix?
2. What does a behaviour check tell you that a test set score does not?
3. A model answers "neutral" to every sentence. Which groups does it pass, and what does that say about reading the results?
4. Why did "The service was not bad" come out right and "The wait was not terrible" come out wrong?
5. `test_stored_counts_are_what_the_shipped_baseline_does` would still pass if the baseline got 0 of 14 on negation, as long as the stored count said 0. What is the test for, then?
6. The temperature changed the confidence of nearly every row. Why did no test score move?
7. The calibration error on Amazon reviews went up after the fix. Why was the fix kept, and what would a better one need to know?
8. A row has `sx_needs_review` set to `yes`. What exactly does that claim?

<details>
<summary>Answers</summary>

1. `test_the_readme_tables_match_the_stored_results` fails in CI, because the table generated from the new results differs from the one in the README. Running `python -m benchmarks.table --write` and committing the README fixes it (CON-120).
2. What the model reacts to. Each group changes one thing and states what should happen, so a failure points at a specific weakness such as negation (CON-121).
3. Every "unimportant" pair and every plain fact, and nothing else. Those two groups reward consistency and neutrality, so they only mean something next to the groups that require an opinion (CON-121, tested in `tests/test_behaviour.py`).
4. The pair "not bad" is a feature in the baseline's vocabulary, so the model learned its meaning. "Not terrible" is not, so "not" and "terrible" were scored as separate words (CON-122).
5. To make a change visible. If the shipped model's behaviour moves away from the published counts, the test fails and someone has to look and update them. It records what is true, not what is good (CON-123).
6. Dividing all three scores by the same number never changes which is largest, so every label stayed the same. Accuracy and F1 only look at labels (CON-125).
7. It halved the error on Reddit comments, where the model was badly overconfident (0.175 to 0.084), at a small cost on reviews (0.022 to 0.030). The two kinds of text want different temperatures, about 2.5 and 1.3, so a better fix would need to know which kind of text it is reading (CON-125, section 7.3).
8. That the model's calibrated confidence in its sentiment for that row is under 0.5: it expects to be wrong about rows like it more often than right. On the GoEmotions test such rows were right 43% of the time (CON-126).

</details>
