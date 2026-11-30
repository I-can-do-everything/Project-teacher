# 02. Text as data and the baseline models

What you will learn:

- How a piece of text becomes a row of numbers a program can do arithmetic on
- What TF-IDF is, worked through on one real sentence
- Why a linear model is a weighted sum, and how this project runs one in plain numpy
- How sentiment (one answer out of three) and emotion (seven yes or no answers) differ
- What the training, validation, test and calibration splits are each for
- What the baseline scores are, where they come from, and what they do not show

Before this, read: [chapter 01](01-the-big-picture.md) (the baseline first rule, CON-003). This chapter does not need chapters 04 to 07. It is the simplest thing in the project that learns, and reading it first makes [chapter 04](04-neural-network-foundations.md) easier.

Checked against commit `f5917ca` of the code repository. The worked numbers were computed for this chapter from the model files in that commit, with the functions named beside them.

---

## 1. Where this sits

The baseline models are what the whole tool runs on until a trained encoder is installed, and they are the bar the encoder has to clear ([chapter 01](01-the-big-picture.md), CON-003). They are also not thrown away afterwards: the shipped answer is a blend of the two ([chapter 01](01-the-big-picture.md) and, once written, chapter 08).

Three files hold all of it:

| File | What it does |
|---|---|
| `src/sentext/tfidf.py` | Turns text into numbers, and multiplies those numbers by weights |
| `src/sentext/baseline.py` | Loads the trained weights and makes predictions with them |
| `training/baselines.py` | Learns the weights from labelled text, once, and saves them |

The first two are in the installed package. The third is only needed to train, and is the only one that uses scikit-learn.

## 2. Words and word pairs (CON-070)

### 2.1 The idea

A model does arithmetic, and text is not numbers. The oldest way across that gap is to ignore word order, list the words a text contains, and give each known word its own slot in a long row of numbers. This is called a bag of words: the words are all there, their order is gone.

Losing the order loses meaning. "Not good" and "good" contain the same word "good". The cheap fix is to also count each pair of neighbouring words as a term of its own, so "not good" gets a slot that "good" alone does not fill.

### 2.2 Why it matters here

The tool reads reviews and comments, where negation is everywhere. Without pairs the sentiment model would read "not great" as praise.

### 2.3 How this project does it

`src/sentext/tfidf.py`, function `terms`:

```python
def terms(text: str) -> list[str]:
    """The words of a text, then each pair of neighbouring words.

    Pairs let a linear model tell "not good" from "good", which single
    words cannot.
    """
    words = [w for w in split_words(text) if w[0].isalnum() or w in _KEPT_PUNCTUATION]
    return [*words, *(f"{a} {b}" for a, b in itertools.pairwise(words))]

```

`split_words` is the same function the tokenizer uses ([chapter 05](05-the-tokenizer.md), CON-023): it lowercases and separates punctuation. Two kinds of token survive the filter: anything that starts with a letter or digit, and the two punctuation marks in `_KEPT_PUNCTUATION`, which are `!` and `?`. Then every neighbouring pair is added.

For the running example, "The battery lasts all day and the screen is lovely!!", `terms` gives 23 terms: 12 single ones (`the`, `battery`, `lasts`, `all`, `day`, `and`, `the`, `screen`, `is`, `lovely`, `!`, `!`) and 11 pairs (`the battery`, `battery lasts`, and so on up to `lovely !` and `! !`).

### 2.4 What goes wrong without it

`tests/test_tfidf.py`, test `test_terms_are_words_then_neighbouring_pairs`, pins the output for "Not good, at all!". Its expected list contains `not good`. Take the pairs out and that term is gone, along with the model's only way of seeing the negation.

## 3. TF-IDF: how characteristic a term is (CON-071)

### 3.1 The idea

Not every term says as much. "The" is in almost every text and tells you nothing about this one. "Lovely" is in few and tells you a lot. TF-IDF gives each term in a text a weight made of two parts:

- **TF**, term frequency: how often the term appears in this text.
- **IDF**, inverse document frequency: how rare the term is across all texts. Rare is high.

Multiply them and a term scores high when this text uses it and few others do.

### 3.2 Why it matters here

It lets a plain weighted sum work at all. Without the IDF part, every review would be dominated by "the", "and" and "is", and the model would spend its effort learning to ignore them.

### 3.3 How this project does it

The IDF of every term is fixed once, from the training texts.

`src/sentext/tfidf.py`, function `fit_featurizer`:

```python
    counts = np.array([in_documents[term] for term in vocabulary], dtype=np.float64)
    # Rare terms get a large weight, terms found everywhere a weight near 1.
    idf = np.log((1 + len(texts)) / (1 + counts)) + 1.0
    return Featurizer(vocabulary, idf.astype(np.float32))
```

`counts` is the number of training texts each term appears in. A term found in every text gets `log(1) + 1 = 1`. A term found in very few gets a large number. Read from the shipped model: `the` has an IDF of 1.26, `!` 2.24, `battery` 5.66, `lovely` 6.57 and `lasts` 7.24.

Then, for each text:

`src/sentext/tfidf.py`, method `Featurizer.transform`:

```python
            counts = Counter(i for term in terms(text) if (i := self._index.get(term)) is not None)
            if counts:
                indices = np.fromiter(counts.keys(), dtype=np.int32, count=len(counts))
                tf = np.fromiter(counts.values(), dtype=np.float32, count=len(counts))
                # 1 + log(count): the tenth "great" in a review adds much
                # less than the first.
                weights = (1.0 + np.log(tf)) * self.idf[indices]
                # Unit length, so a long review does not outweigh a short one.
                weights /= np.linalg.norm(weights)
                order = np.argsort(indices)
                columns.extend(indices[order].tolist())
                values.extend(weights[order].tolist())
```

Three things happen to the counts:

1. `1 + log(count)` in place of the raw count. A term used once counts 1, twice 1.69, ten times 3.3. The tenth "great" adds far less than the first. This is called sublinear term frequency.
2. Times the IDF.
3. Divided by the length of the whole row, so the squares of a row's values add up to 1. A long review and a short one end up the same size, and only the mix of terms differs.

For the running example, 17 of its 23 terms are in the vocabulary (the vocabulary has 30,000 entries: 8,594 single words and 21,406 pairs). The heaviest are `screen is` at 0.38, `all day` at 0.33, `lasts` at 0.33, `the screen` at 0.30 and `lovely` at 0.30. The lightest are `the` at 0.10, `is` at 0.07 and `and` at 0.06. (Computed with `Featurizer.transform` on that sentence.)

### 3.4 What goes wrong without it

`tests/test_tfidf.py` has one test per property: `test_rare_terms_weigh_more_than_common_ones`, `test_repeating_a_word_adds_less_each_time` and `test_rows_have_unit_length_and_empty_text_gives_an_empty_row`. The last one also covers a text with no known words at all, which must give an empty row and not a division by zero.

## 4. Sparse rows and the weighted sum (CON-072)

### 4.1 The idea

A row has 30,000 slots and a review fills a handful of them: 17 for the running example. Storing the zeros would waste nearly all the memory, so only the filled slots are kept: which slot, and what value. That is a sparse row.

A linear model has one weight per slot for each thing it predicts. Its score for a text is the sum, over the filled slots, of value times weight. Nothing else.

### 4.2 Why it matters here

It is why the baseline needs no machine learning library at run time. A sum over a few dozen numbers per row is a few lines of numpy, and the installed tool stays small.

### 4.3 How this project does it

`src/sentext/tfidf.py`, class `Sparse`:

```python
class Sparse:
    """A batch of sparse rows in the usual compressed layout.

    Row i owns the entries from ``starts[i]`` up to ``starts[i + 1]``:
    ``columns`` says which slots are filled and ``values`` with what.
    """

    starts: np.ndarray  # int64 (rows + 1,)
    columns: np.ndarray  # int32 (entries,)
    values: np.ndarray  # float32 (entries,)
    width: int
```

All rows of a batch share three arrays. Row `i` owns the stretch from `starts[i]` to `starts[i + 1]`.

`src/sentext/tfidf.py`, function `project`:

```python
    out = np.zeros((len(rows), weights.shape[1]), dtype=np.float32)
    if len(rows.columns) == 0:
        return out
    contributions = weights[rows.columns].astype(np.float32) * rows.values[:, None]
    filled = np.flatnonzero(np.diff(rows.starts))
    # reduceat sums each stretch between consecutive starts. It misbehaves on
    # empty stretches, so only the rows that have entries are passed to it.
    out[filled] = np.add.reduceat(contributions, rows.starts[filled], axis=0)
    return out
```

`weights[rows.columns]` picks out the weight row of every filled slot in the batch at once. Multiplying by the values and summing each row's stretch gives the scores. `reduceat` does the summing; it gives wrong answers for an empty stretch, which is why rows with no entries are skipped and left at zero.

Because the score is a plain sum, it can be taken apart. For the running example, the terms pushing hardest towards positive over negative are `lovely` (2.75), `the screen` (0.63), `lasts` (0.50) and `all day` (0.48), and the one pushing hardest the other way is `screen is` (minus 1.04). (Computed as value times the difference of the positive and negative weight columns.) A neural model offers nothing this direct.

### 4.4 What goes wrong without it

`tests/test_tfidf.py`, test `test_project_matches_a_dense_multiplication`, builds the full table with all its zeros and checks `project` gives the same numbers, with empty rows at the start, in the middle and at the end. The empty rows are there because the first version of a sparse sum usually gets exactly those wrong.

## 5. Sentiment: one answer out of three (CON-073)

### 5.1 The idea

Sentiment here is one of negative, neutral or positive. The model produces three scores, one per answer, and they are turned into three probabilities that add up to 1 by a function called softmax: raise e to the power of each score, then divide each by their total. The largest score gets the largest share, and a score that is far ahead gets nearly all of it.

Fitting the weights so that the right answer gets a high probability on labelled examples is logistic regression. [Chapter 04](04-neural-network-foundations.md) explains the loss it minimises (cross entropy, CON-012); the model in this chapter is the simplest case of it.

### 5.2 Why it matters here

Every row in the output file gets `sx_sentiment` and `sx_sentiment_confidence` from this. The confidence is the largest of the three probabilities. The division by `sentiment_temperature` (1.641 in the shipped model) is a correction fitted after training so that the confidence means what it says; it never changes which label wins. [Chapter 09](09-benchmarks-and-calibration.md) (CON-125) explains it.

### 5.3 How this project does it

At run time, `src/sentext/baseline.py`, method `BaselineAnalyzer.predict_rows`:

```python
    def predict_rows(self, rows: Sparse) -> Predictions:
        """The same as predict, for a caller that has already built the TF-IDF rows."""
        embedding = project(rows, self.embedding_weights)
        lengths = np.linalg.norm(embedding, axis=1, keepdims=True)
        return Predictions(
            sentiment=_softmax(
                (project(rows, self.sentiment_weights) + self.sentiment_bias)
                / self.sentiment_temperature
            ),
            emotion=_sigmoid(project(rows, self.emotion_weights) + self.emotion_bias),
            # A text with no known words has an all zero vector; leave it at zero.
            embedding=embedding / np.maximum(lengths, 1e-9),
        )

```

One TF-IDF row goes through `project` three times: against the sentiment weights, the emotion weights and the weights that make the text vector (section 9).

At training time the weights are found by scikit-learn. `training/baselines.py`, function `train`:

```python
    # "balanced" stops the 150,000 reviews from drowning out the neutral
    # class, which only the Reddit comments have.
    best: tuple[float, float, LogisticRegression] | None = None
    for strength in REGULARISATION:
        model = LogisticRegression(C=strength, class_weight="balanced", max_iter=400)
        model.fit(sentiment_x, sentiment_labels)
        score = f1_score(
            validation_sentiment, model.predict(validation_sentiment_x), average="macro"
        )
```

Two things in that excerpt deserve a sentence each.

`class_weight="balanced"`: the training texts are 150,000 Amazon reviews, which are only ever positive or negative, plus GoEmotions comments, which are the only source of neutral. Left alone, the model would rarely say neutral because neutral is rare. Balancing makes a mistake on a rare class cost more.

`C=strength`: how freely the weights may grow. Small values hold them near zero, which stops the model memorising quirks of the training texts but can stop it learning enough. Four values are tried (1, 4, 16 and 64) and the one that scores best on validation is kept. That was 16 for sentiment (validation macro F1 0.585, 0.617, 0.629 and 0.620 across the four) and 1 for emotion.

For the running example the model gives positive 0.948, negative 0.048 and neutral 0.004.

### 5.4 What goes wrong without it

Without the balancing, neutral would be squeezed out. Even with it, the neutral class has a real weakness, which section 8 comes back to: every neutral example the model has seen is a Reddit comment.

## 6. Emotion: seven yes or no answers (CON-074)

### 6.1 The idea

A text can be angry and sad at once, or show no emotion. So emotion is not one answer out of seven. It is seven separate questions, each answered yes or no: is there anger, is there joy, and so on. This is called multi label classification.

Each question gets its own score, turned into a probability between 0 and 1 by the sigmoid function, `1 / (1 + e^-score)`. The seven probabilities do not add up to anything in particular. Each is compared with a threshold: above it, the emotion is present.

### 6.2 Why it matters here

In the GoEmotions training data 8.9% of comments carry more than one of the seven groups (measured in review of the plan, `PLAN.md` in this folder's parent; not rechecked for this chapter). A one answer model would be wrong on all of them by construction.

### 6.3 How this project does it

The seven groups are anger, disgust, fear, joy, sadness, surprise and neutral: the 27 fine grained GoEmotions labels folded together by the dataset's own mapping, plus neutral (`EKMAN_GROUPS` in `training/data.py`).

The thresholds are not 0.5. `training/evaluate.py`, function `best_thresholds`:

```python
def best_thresholds(probabilities: np.ndarray, flags: np.ndarray) -> np.ndarray:
    """For each emotion, the cut off that gives the best F1 on the validation set.

    0.5 is the wrong cut off for rare classes. A model that sees fear in 2%
    of comments rarely gives it more than 50%, so at 0.5 it almost never
    says fear at all.
    """
    grid = np.arange(0.05, 0.96, 0.025)
    chosen = np.full(flags.shape[1], 0.5, dtype=np.float32)
    for column in range(flags.shape[1]):
        scores = [f1_score(flags[:, column], probabilities[:, column] >= t) for t in grid]
        chosen[column] = grid[int(np.argmax(scores))]
    return chosen

```

For each emotion it tries cut offs from 0.05 to 0.95 and keeps the one with the best F1 on validation. The chosen values, from `benchmarks/results.json`: anger 0.175, disgust 0.075, fear 0.075, joy 0.4, sadness 0.15, surprise 0.225, neutral 0.3. The rare emotions get low thresholds, for the reason in the docstring.

For the running example the probabilities are joy 0.55 and neutral 0.42, with everything else under 0.06. Both are over their thresholds. The pipeline then drops neutral when a real emotion is present ([chapter 03](03-the-profiler.md)), so the row shows joy.

### 6.4 What goes wrong without it

With a threshold of 0.5 for every emotion the same kind of model scored 0.43 macro F1 on GoEmotions, against 0.57 with tuned thresholds (measured in review of the plan on a separately trained model; the shipped model was only scored with tuned thresholds). Fear and disgust are almost never found at 0.5.

## 7. Four splits, four jobs (CON-075)

### 7.1 The idea

A model's score on the texts it learned from says little, because it may simply have memorised them. So labelled data is divided up, and each part is used for exactly one thing:

| Split | Used for | Never used for |
|---|---|---|
| Training | Fitting the weights | Anything reported |
| Validation | Choosing settings: the value of C, the thresholds | The numbers in the results table |
| Test | The numbers in the results table, once | Any choice at all |
| Calibration | Tuning confidence scores, later | Fitting weights or choosing settings |

The moment a choice is made by looking at a split, scores on that split flatter the model. That is why the thresholds in section 6 come from validation and are then scored on test.

### 7.2 Why it matters here

The whole point of the baseline is to be an honest bar. A baseline tuned on the test set would be an inflated bar, and an encoder that beat it fairly would look worse than it is.

### 7.3 How this project does it

GoEmotions comes already divided into training, validation and test. The calibration split is carved out of training by this project.

`training/data.py`, function `in_calibration_split`:

```python
def in_calibration_split(text: str) -> bool:
    """One training text in twenty is set aside and never trained on.

    Confidence scores are tuned on these later. They cannot be tuned on the
    training data (the model is overconfident about what it has memorised)
    or on the validation data (already used to pick settings), so a third
    slice is carved out before any training starts. Using a hash of the
    text keeps the choice the same for every model and every run.
    """
    return fingerprint(text) % 20 == 0
```

`fingerprint` is the 64 bit hash from [chapter 07](07-pretraining.md) (CON-042). Taking it modulo 20 puts one text in twenty in the calibration split, and because the hash depends only on the text, every model and every run sets aside the same ones. `training/baselines.py` removes them with `without_calibration` before fitting anything, and `training/joint.py` does the same for the encoder.

The calibration split is used by `training/calibrate.py`, which fits the sentiment temperature on its 9,348 texts ([chapter 09](09-benchmarks-and-calibration.md), CON-125).

### 7.4 What goes wrong without it

If the calibration texts were chosen at random each run, the baseline and the encoder would hold out different texts, and each would have trained on some of the other's calibration data.

## 8. The scores, and how to read them (CON-076)

### 8.1 The idea

Accuracy is the share of answers that are right. It misleads when classes are uneven: a model that never says "fear" loses almost nothing in accuracy, because fear is rare.

F1 for one class combines two questions: of the times the model said this class, how often was it right (precision), and of the times this class was the truth, how often did the model find it (recall). Macro F1 is the plain average of the F1 of every class, so a rare class counts as much as a common one.

### 8.2 Why it matters here

These are the numbers every later model is compared with.

### 8.3 How this project does it

`training/evaluate.py`, function `test_scores`, scores any model that can turn texts into sentiment and emotion probabilities. The baseline, the encoder and the blend of the two all go through it, on the same texts.

The baseline's scores, from `benchmarks/results.json` at this commit:

| Test set | What is measured | Score |
|---|---|---|
| GoEmotions test, emotion (5,427 comments) | Macro F1 over seven emotions | 0.577 |
| GoEmotions test, sentiment (4,539 comments with one clear sentiment) | Accuracy | 0.658 |
| | Macro F1 | 0.640 |
| Amazon polarity, 20,000 test reviews | Three way accuracy | 0.912 |
| | Accuracy when neutral is not allowed as an answer | 0.916 |
| SST-2 validation (872 movie review sentences) | Accuracy when neutral is not allowed | 0.751 |

Per class, emotion ranges from 0.48 (disgust, anger) to 0.78 (joy), and sentiment from 0.54 (negative) to 0.73 (positive).

### 8.4 What the scores do not show

- **The Amazon number flatters.** Reviews are long, plainly worded and from the same source as most of the training text. 0.91 there does not mean 0.91 on your data.
- **Neutral means "sounds like Reddit".** Every neutral training example is a Reddit comment. On SST-2, which is movie reviews with no neutral sentences at all, the model calls 34% of them neutral.
- **SST-2 is a different kind of text**, and nothing here is trained on it. 0.751 is what the model does on text it has never seen the like of, which is closer to what a user will get.
- **Short and unusual wording slips through.** "This makes me furious." gets an anger probability of 0.17 against a threshold of 0.175, so no emotion is reported (computed with `BaselineAnalyzer.predict` while its tests were being written; `tests/test_baseline.py` uses a different sentence for that reason).

## 9. One small vector per text (CON-077)

### 9.1 The idea

Sometimes a text is needed as a short list of numbers that can be compared with another text's: close together when the texts are alike. 30,000 mostly empty slots are a poor fit for that. A method called truncated SVD finds a small number of directions (here 64) that keep as much as possible of the variation between texts, and each text is described by how far it lies along each.

### 9.2 Why it matters here

It was built for themes: group the rows whose vectors are close. That is not how themes work now.

### 9.3 How this project does it

`training/baselines.py` fits `TruncatedSVD(n_components=64)` on a sample of 60,000 training rows and saves the result as `embedding_weights`. `predict_rows` (section 5.3) multiplies a row by it and scales the result to unit length.

> **Docs and code differ.** The vector is still computed and returned in `Predictions.embedding`, but at commit `f5917ca` nothing in the pipeline reads the baseline's vector. Themes cluster on each row's content words instead ([chapter 03](03-the-profiler.md)). The message of commit 845c417 gives the reason: the dense vector "grouped reviews by how positive they were more than by what they were about". The vector slot is used by the encoder, whose vectors are scored on a similarity benchmark.

### 9.4 What goes wrong without it

Nothing, today. It is 30,000 by 64 numbers at 2 bytes each, about 3.8 MB before compression in a model file of 4.2 MB, for an output the tool does not use. That is GAP-024 in [chapter 13](13-bugs-and-known-gaps.md).

## 10. Storing a model as plain arrays (CON-078)

### 10.1 The idea

The usual way to save a scikit-learn model is pickle, Python's format for saving any object. Loading a pickle can run arbitrary code, so a pickled model from the internet is a program you are agreeing to run. A model that is only arrays of numbers can be loaded without that risk.

### 10.2 Why it matters here

The model file ships inside a package that strangers install.

### 10.3 How this project does it

Two files in `src/sentext/assets/models/`: `baseline.npz` (eight arrays, the eighth being the single number `sentiment_temperature` added by calibration) and `baseline_vocab.txt` (one term per line, the line number is the slot).

`src/sentext/baseline.py`, method `BaselineAnalyzer.load`:

```python
    def load(cls, folder: Path = MODELS_DIR) -> BaselineAnalyzer:
        vocabulary = Featurizer.load_vocabulary(folder / "baseline_vocab.txt")
        with np.load(folder / "baseline.npz", allow_pickle=False) as archive:
            arrays = {name: archive[name] for name in archive.files}
        return cls(vocabulary, arrays)
```

`allow_pickle=False` makes numpy refuse anything that is not a plain array. The weights are stored as 16 bit floats to halve the file and converted to 32 bit when loaded.

The same featuriser builds the rows at training time and at run time, because `training/baselines.py` imports `fit_featurizer` from the package. Two implementations would drift apart in some detail of tokenising or weighting, and the model would quietly get worse.

### 10.4 What goes wrong without it

`tests/test_baseline.py`, test `test_nothing_is_unpickled`, loads the file with pickling off and checks no array holds Python objects. The same file has `test_a_text_scores_the_same_alone_or_in_a_batch`, which catches the classic batch bug: a text's score depending on what it was batched with.

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` (section 5) says "each prediction can show its top contributing words". The arithmetic for that is shown in section 4.3 of this chapter, but no command or output column in the tool exposes it at commit `f5917ca`.

> **Docs and code differ.** `PLAN.md` (section 6) lists DynaSent round 2 as a source of neutral examples. `training/baselines.py` does not use it. Neutral comes from GoEmotions alone.

> **Docs and code differ.** `PLAN.md` (section 5) describes tone scores from ridge regression as part of the baseline. No tone model exists yet. The one tone number the tool outputs, positivity, is computed from the sentiment probabilities ([chapter 03](03-the-profiler.md)).

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-070 | Words and word pairs as terms | [Section 2](#2-words-and-word-pairs-con-070) |
| CON-071 | TF-IDF weights | [Section 3](#3-tf-idf-how-characteristic-a-term-is-con-071) |
| CON-072 | Sparse rows and the weighted sum | [Section 4](#4-sparse-rows-and-the-weighted-sum-con-072) |
| CON-073 | Sentiment as one answer out of three, softmax, logistic regression | [Section 5](#5-sentiment-one-answer-out-of-three-con-073) |
| CON-074 | Emotion as seven yes or no answers, sigmoid, tuned thresholds | [Section 6](#6-emotion-seven-yes-or-no-answers-con-074) |
| CON-075 | Training, validation, test and calibration splits | [Section 7](#7-four-splits-four-jobs-con-075) |
| CON-076 | Accuracy, F1 and macro F1, and the baseline's scores | [Section 8](#8-the-scores-and-how-to-read-them-con-076) |
| CON-077 | A small vector per text from truncated SVD | [Section 9](#9-one-small-vector-per-text-con-077) |
| CON-078 | Storing a model as plain arrays | [Section 10](#10-storing-a-model-as-plain-arrays-con-078) |

## Check your understanding

1. The single word "good" is in both "good" and "not good". What lets the linear model tell them apart, and where in the code is that made?
2. `the` and `lasts` each appear once in the running example. Why does `lasts` end up with more than three times the weight?
3. Why is the threshold for fear 0.075 and the one for joy 0.4, and which split were they chosen on?
4. The baseline scores 0.91 on Amazon reviews and 0.75 on SST-2. Which number is closer to what a new user should expect, and why?
5. What would be wrong with choosing the value of C by looking at test scores?
6. The baseline model file is 4.2 MB. Which part is most of that, and what does the tool use it for today?

<details>
<summary>Answers</summary>

1. The pair "not good" is a term of its own with its own weight. `terms` in `src/sentext/tfidf.py` adds every pair of neighbouring words after the single words (CON-070).
2. Both have a term frequency of 1, so the difference is the IDF: 1.26 for `the`, which is in nearly every text, against 7.24 for `lasts`, which is in few (CON-071, section 3.3).
3. Fear is rare, so the model seldom gives it a high probability, and a low cut off is needed to find it at all. Joy is common. `best_thresholds` in `training/evaluate.py` picks each one for the best F1 on the validation split (CON-074).
4. 0.75. SST-2 is text of a kind the model never trained on, like a new user's data. Amazon reviews are the same source as most of the training text (section 8.4).
5. The test scores would then have been used to make a choice, so they would flatter the model, and the baseline would be an inflated bar. Settings are chosen on validation (CON-075).
6. `embedding_weights`, 30,000 by 64 numbers, about 3.8 MB. Nothing in the pipeline reads the baseline's vector at this commit; themes use content words instead (section 9).

</details>
