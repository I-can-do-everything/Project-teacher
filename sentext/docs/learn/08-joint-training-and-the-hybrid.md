# 08. Joint training and the hybrid

What you will learn:

- Why sentiment, emotion and similarity are trained at the same time and not one after another
- How a contrastive loss teaches the encoder to place similar texts close together, with no labels
- How batches are balanced, and why the weights kept are the best seen and not the last
- What the hybrid is: a blend of the encoder and the baseline, with the share fitted on validation
- What has been run so far, and what has not

Before this, read: [chapter 02](02-text-as-data-and-the-baseline-models.md) (the two heads, the splits, macro F1), [chapter 06](06-the-transformer-encoder.md) (the encoder and mean pooling) and [chapter 07](07-pretraining.md) (where the encoder's starting weights come from).

Checked against commit `fb7d9c4` of the code repository. No real joint training run exists yet: every number in this chapter is from a 30 step smoke run on a CPU, and is there to show the code works, not how good the model is.

---

## 1. Where this sits

Pretraining ([chapter 07](07-pretraining.md)) teaches the encoder the language without any labels. It cannot yet say whether a review is positive. Joint training starts from a pretraining checkpoint and teaches it the jobs the tool needs, using the same labelled data the baseline was trained on ([chapter 02](02-text-as-data-and-the-baseline-models.md)).

Everything is in `training/joint.py`, with the scoring shared with the baseline in `training/evaluate.py`.

## 2. One encoder, three jobs at once (CON-090)

### 2.1 The idea

The tool needs three things from one encoder: a sentiment, a set of emotions, and a vector that puts similar texts close together. Training them one after another does not work: whatever is taught last overwrites what was taught before, because all three reshape the same weights. This is called catastrophic forgetting.

Training them together avoids it. Every step computes a loss for each job and adds them up, so every update is a compromise that serves all three. This is multi task learning.

### 2.2 Why it matters here

The shipped model is one file with one encoder. Three encoders would triple the size and the running time.

### 2.3 How this project does it

The model is the encoder plus two small heads on its averaged token vector.

`training/joint.py`, class `JointModel`:

```python
    def forward(self, ids: Tensor, mask: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        """Sentiment logits (B, 3), emotion logits (B, 7) and the unit length vector (B, H)."""
        pooled = self.embed(ids, mask)
        dropped = self.dropout(pooled)
        return self.sentiment(dropped), self.emotion(dropped), F.normalize(pooled, dim=-1)
```

`embed` is the mean pooled vector from [chapter 06](06-the-transformer-encoder.md) (CON-038). The heads are single linear layers: 3 outputs for sentiment and 7 for emotion, exactly the shapes of the baseline's two models.

One training step, `training/joint.py`, method `JointTrainer.train_step`:

```python
        loss = sentiment_loss + emotion_loss + contrast
```

Three batches go through the encoder in each step, one per job, and the three losses are simply added. Sentiment uses cross entropy, emotion uses a yes or no loss per emotion (binary cross entropy), and the third is the contrastive loss of the next section. No job is weighted above another.

The learning rate is lower than in pretraining (1e-4 against 5e-4). The comment in `JointConfig` gives the reason: the encoder already knows something, and a high rate would shake that loose before the new heads have settled.

### 2.4 What goes wrong without it

`tests/test_joint.py`, test `test_all_three_tasks_are_learned_together`, trains a tiny model on made up data and requires sentiment to be learned, the emotions present in the data to be found, and the contrastive loss to fall, all in the same run.

## 3. The contrastive loss (CON-091)

### 3.1 The idea

How do you teach a model that two texts mean the same thing without anyone labelling pairs? One trick: read the same text twice. In training mode dropout switches off a different random set of units on each read ([chapter 04](04-neural-network-foundations.md), CON-015), so the two readings come out slightly different. They are the same text, so their vectors should be close. Every other text in the batch is a different text, so its vector should be further away.

That turns into a classification problem. For each text in a batch of B, which of the B second readings is its own? The right answer for row i is i.

### 3.2 Why it matters here

The vectors are what the similarity benchmark scores, and what themes could cluster on if they ever beat content words ([chapter 03](03-the-profiler.md), CON-085).

### 3.3 How this project does it

`training/joint.py`, function `contrastive_loss`:

```python
    first, second = F.normalize(first, dim=-1), F.normalize(second, dim=-1)
    similarity = first @ second.T / temperature
    target = torch.arange(len(first), device=first.device)
    # Both directions: each first reading finds its second, and the other way round.
    return (F.cross_entropy(similarity, target) + F.cross_entropy(similarity.T, target)) / 2
```

`first @ second.T` is a B by B table of cosine similarities: row i, column j says how close text i's first reading is to text j's second reading. Dividing by the temperature (0.05) stretches the differences so that "nearly the closest" is not good enough. `cross_entropy` with target `arange` then asks for the diagonal to win in every row. It is applied in both directions and averaged.

Two details in `JointTrainer` matter.

`training/joint.py`, method `JointTrainer.__init__`:

```python
        # For the contrastive loss, each distinct text once. Two copies of
        # "great product" in a batch would be told to move apart.
        distinct: dict[tuple[int, ...], None] = {}
        for ids in [*self._sentiment, *self._emotion]:
            distinct.setdefault(tuple(ids), None)
```

Review data is full of repeats ("great product"). Two copies of the same text in one batch would be told to move apart, which is the opposite of the point.

And the two readings must be made in training mode. `tests/test_joint.py`, test `test_two_readings_differ_in_train_mode_only`, checks that the two readings differ in training mode and are identical in evaluation mode, where the loss would have nothing to learn from.

### 3.4 What goes wrong without it

`test_contrastive_loss_is_low_for_matching_pairs_and_high_for_mismatched` includes the degenerate case: when every vector is the same, the loss is exactly ln(batch size), which is pure guessing. A model whose vectors all collapse to one point sits at that value, so a loss stuck there is the sign to look for.

> **Docs and code differ.** The review of the plan recommended adding labelled sentence pairs as extra positives, because dropout alone teaches a weak encoder little. The strict dataset list ruled that data out (`PLAN.md`, section 6), so only dropout positives are used. How good the resulting vectors are is not known until a real run is scored.

## 4. Balanced batches, and keeping the best weights (CON-092)

### 4.1 The idea

Two small decisions that change results more than they look like they should.

First, which examples go into a batch. If batches are drawn at random and one class is rare, most batches contain little of it and the model learns to ignore it. Drawing each batch a third from each class fixes that at the source.

Second, which weights to keep. A model does not improve steadily to the last step: it can get worse again as it starts to memorise the training data. So the model is scored on validation at intervals, and the weights from the best scoring moment are the ones kept. This is a form of early stopping.

### 4.2 Why it matters here

Neutral sentiment exists only in the Reddit comments, while the 150,000 reviews are all positive or negative.

### 4.3 How this project does it

`training/joint.py`, method `JointTrainer.__init__`:

```python
        # Batches are drawn one class at a time, so each of the three
        # sentiments is a third of every batch however lopsided the data is.
        self._by_sentiment = [
            np.flatnonzero(data.sentiment_labels == index) for index in range(len(SENTIMENTS))
        ]
```

The baseline handled the same imbalance with `class_weight="balanced"` ([chapter 02](02-text-as-data-and-the-baseline-models.md), CON-073). This is the other standard way.

`training/joint.py`, method `JointTrainer.run`:

```python
                # The checkpoint that is kept is the one that does best on
                # the two labelled tasks together, not simply the last one.
                score = (
                    record["validation_sentiment_macro_f1"] + record["validation_emotion_macro_f1"]
                ) / 2
                if score > self.best_score:
                    self.best_score = score
                    self.best_state = {
                        name: value.detach().cpu().clone()
                        for name, value in self.model.state_dict().items()
```

The score is the average of sentiment macro F1 and emotion macro F1 on validation. Similarity is logged but not part of the choice.

As in pretraining, each step's batches depend only on the seed and the step number.

### 4.4 What goes wrong without it

`test_the_best_checkpoint_is_the_one_kept` checks that after `run` the model holds the best state seen, not the final one.

## 5. The hybrid: blending two models (CON-093)

### 5.1 The idea

The baseline and the encoder make different mistakes. The baseline knows exactly which words are in a text and nothing about their order beyond pairs. The encoder reads the whole sentence but was pretrained for a day on one laptop. Averaging their probabilities often beats both, because where one is unsure the other may not be.

The blend has one number per job: the share that comes from the encoder. A share of 1 is the encoder alone, 0 is the baseline alone.

### 5.2 Why it matters here

The review of the plan estimated that the encoder alone would land around the baseline's scores, above or below. The hybrid is the one configuration expected to beat the baseline, and the rule from [chapter 01](01-the-big-picture.md) (CON-003) is that the encoder ships only where it wins.

### 5.3 How this project does it

`training/joint.py`, function `best_mix`:

```python
    for share in np.linspace(0.0, 1.0, 21):
        value = score(share * first + (1 - share) * second)
        if value > best_score:
            best_share, best_score = float(share), float(value)
    return best_share, best_score
```

It tries 21 shares from 0 to 1 and keeps the one that scores best. `finish` calls it once for sentiment and once for emotion, on validation, and then retunes the emotion thresholds for the blended probabilities.

Because a share of 0 is one of the choices, the hybrid can fall back to the baseline entirely. It can only do worse than the baseline on test if validation misled it.

The same function then scores three things on the test sets with `test_scores` from `training/evaluate.py`: the encoder alone, the hybrid, and (already done) the baseline. They are stored side by side in `benchmarks/results.json`, so the table shows honestly which part is doing the work.

### 5.4 What goes wrong without it

`test_best_mix_leans_on_whichever_model_is_right` gives it one model that is always right and one always wrong, in both orders, and checks the share goes the right way.

The smoke run shows the fallback working. A 30 step run from a 120 step pretraining checkpoint, on a CPU, gave:

| | Emotion macro F1 | Sentiment macro F1 | Amazon two way |
|---|---|---|---|
| Encoder alone | 0.250 | 0.321 | 0.479 |
| Hybrid | 0.577 | 0.640 | 0.916 |
| Baseline (chapter 02) | 0.577 | 0.640 | 0.916 |

The encoder had barely trained and is near chance. The fitted share for it was 0 on both jobs, so the hybrid row is the baseline's row exactly. That run was a check of the code and its results were not kept in `benchmarks/results.json`.

## 6. What is and is not known (CON-094)

### 6.1 The idea

A result is only as good as the conditions it was measured under. This section is the list of those conditions for joint training, because the first real numbers will arrive soon and need reading with care.

### 6.2 Why it matters here

The benchmark table in the README will be built from `benchmarks/results.json`. Knowing what each row can and cannot support is the difference between a claim and a guess.

### 6.3 How this project does it

- **One run is one draw.** The same command with `--seed 1` and `--seed 2` gives two more, and the plan is three seeds of the winning model so the table can show a spread.
- **`--from-scratch`** trains the same thing from random weights. The gap between that row and the pretrained rows is what pretraining was worth.
- **Thresholds and shares come from validation, scores from test.** The same rule as in [chapter 02](02-text-as-data-and-the-baseline-models.md) (CON-075).
- **The calibration split is held out here too.** `load_data` removes the same one text in twenty that the baseline set aside.

### 6.4 What goes wrong without it

Not known at this commit, and not to be claimed until measured:

- Whether the encoder alone beats the baseline on anything.
- Whether the hybrid beats the baseline by more than the spread between seeds.
- Whether the replaced token detection checkpoint does better than the masked language model one.
- How long a run takes. The plan said an hour and a quarter on the Apple GPU; that GPU cannot be used (BUG-009 in [chapter 13](13-bugs-and-known-gaps.md)), and on the Mac's processor it is estimated at about two hours.

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` (section 5) says the hybrid adds the two models' logits with one mixing weight. The code mixes their probabilities, with one share per job. Probabilities from the two models are on the same scale; their logits are not.

> **Docs and code differ.** `PLAN.md` (section 5) lists tone probes (intensity, politeness) fitted on the frozen vector after joint training. Not built.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-090 | Multi task learning: one encoder, three losses added | [Section 2](#2-one-encoder-three-jobs-at-once-con-090) |
| CON-091 | The contrastive loss with dropout as the only difference | [Section 3](#3-the-contrastive-loss-con-091) |
| CON-092 | Balanced batches and keeping the best weights | [Section 4](#4-balanced-batches-and-keeping-the-best-weights-con-092) |
| CON-093 | The hybrid: blending two models' probabilities | [Section 5](#5-the-hybrid-blending-two-models-con-093) |
| CON-094 | Reading the results: seeds, the ablation, what is not yet known | [Section 6](#6-what-is-and-is-not-known-con-094) |

## Check your understanding

1. Why are the three jobs trained in the same step and not one after another?
2. In the contrastive loss, what makes the two readings of one text different, and what would the loss be if every vector collapsed to the same point?
3. Why are repeated texts removed before contrastive batches are drawn?
4. The hybrid's share for the encoder came out as 0 in the smoke run. What does that mean, and why is it the right outcome there?
5. Which split are the blend shares fitted on, and why not the test split?

<details>
<summary>Answers</summary>

1. All three reshape the same encoder weights, so training them in turn would let the last one overwrite the others. Adding the losses makes every update serve all three (CON-090, `train_step` in `training/joint.py`).
2. Dropout, which switches off different units on each read in training mode. With every vector the same, the loss is ln(batch size), the value for pure guessing (CON-091, tested in `tests/test_joint.py`).
3. Two copies of the same text in a batch would be treated as different texts and pushed apart, the opposite of what the loss is for (CON-091).
4. The final probabilities came entirely from the baseline. The encoder had trained for 30 steps and was near chance, so any share of it would have made validation scores worse (CON-093, section 5.4).
5. Validation. Fitting them on test would make the test scores flatter the model, since a choice would have been made by looking at them (CON-093 and CON-075 in chapter 02).

</details>
