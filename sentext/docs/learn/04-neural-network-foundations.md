# 04. Neural network foundations

What you will learn:

- How to read the shapes (B, T, H) that appear in every comment of the model code
- What a loss is, what a gradient is, and what the call `backward()` does
- Why an untrained model here starts with a loss of about 9.68, and why that number is a useful alarm
- What the optimizer AdamW does at every step, what weight decay is, and which weights it is applied to
- Why the learning rate climbs for 3,000 steps and then falls in a straight line to zero
- What dropout, padding masks, half precision, gradient clipping and seeds are for, and where each one sits in the code

Before this, read: [chapter 01](01-the-big-picture.md) (the running example and what is built so far).

Checked against commit `b35f6d1` of the code repository on 2026-11-29. Paths are relative to the root of that repository.

This chapter is the groundwork for chapters 05 to 07. It does not explain how the vocabulary is learned ([05-the-tokenizer.md](05-the-tokenizer.md)), how attention works ([06-the-transformer-encoder.md](06-the-transformer-encoder.md)) or how tokens are chosen for hiding ([07-pretraining.md](07-pretraining.md)).

Every number in an example below that is not quoted from a project file was produced by running a few lines in the project's environment (Python 3.13, torch 2.15.0, numpy 2.5.5, on a CPU). The examples were run at commit `0c7b942`. The five commits from there to `b35f6d1` were read for this version, and every line they change that this chapter quotes or describes has been brought up to date.

Since `0c7b942` the trainer has a second pretraining method, replaced token detection, next to the masked language model. This chapter keeps the masked language model as its example, because every idea here (loss, gradients, AdamW, the schedule, dropout, masks, half precision, clipping, seeds) is the same for both. The second method is taught in [07-pretraining.md](07-pretraining.md), sections 11 to 15.

---

## 1. One training step, from top to bottom

Training a neural network is one short routine repeated many thousands of times. Here is the whole routine as this project runs it. Every line maps to one section of this chapter.

`training/pretrain.py`, method `train_step` of class `Trainer`:

```python
    def train_step(self) -> dict[str, float]:
        self.model.train()
        corrupted, mask, chosen, ids = self._prepare(self.step, Corpus.TRAIN)
        with self._precision():
            loss, metrics = self.model(corrupted, mask, chosen, ids)
        self.optimizer.zero_grad(set_to_none=True)
        self.scaler.scale(loss).backward()
        self.scaler.unscale_(self.optimizer)
        nn.utils.clip_grad_norm_(self.model.parameters(), self.config.grad_clip)
        self.scaler.step(self.optimizer)
        self.scaler.update()
        self.scheduler.step()
        self.step += 1
        metrics["tokens"] = float(mask.sum().item())
        return metrics
```

| Line | What it does | Section |
|---|---|---|
| `self.model.train()` | Switches dropout on | 7 |
| `self._prepare(...)` | Builds one batch of token ids and its mask, the same batch every time for the same step number | 2, 8, 11 |
| `with self._precision():` | Uses 16 bit numbers on an NVIDIA GPU, and does nothing elsewhere | 9 |
| `self.model(...)` | Runs the model and returns one number, the loss | 3, 4 |
| `zero_grad` and `backward()` | Works out, for every weight, which way to change it | 3 |
| `unscale_` and `clip_grad_norm_` | Limits the size of the change | 9, 10 |
| `self.scaler.step(self.optimizer)` | Changes the weights | 5 |
| `self.scheduler.step()` | Sets the learning rate for the next step | 6 |

The settings that the routine reads live in one place.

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
    ...
```

Keep these eight values in mind. Each section below explains one or two of them. Seven more fields are cut from the end of the excerpt: `objective` chooses the pretraining method, `discriminator_weight` belongs to the second method, `tokenizer_sha256` records which tokenizer the corpus was encoded with, and the last four set how often the run logs, evaluates and saves. Chapter 07 ([07-pretraining.md](07-pretraining.md)) explains them. The command line sets the step count (`--steps`), the method (`--objective`) and how often a checkpoint is written (`--checkpoint-every`), and the program fills in `tokenizer_sha256` itself. The other values are the defaults shown here.

## 2. Tensors and shapes (CON-010)

### 2.1 The idea

A tensor is a grid of numbers where every row has the same length, every layer has the same number of rows, and so on. A single number is a tensor. So is a list of numbers (a vector), and so is a table (a matrix). A stack of equally sized tables is a tensor with three axes. A spreadsheet is a fair comparison for two axes, and a workbook whose sheets all have the same size for three.

The shape of a tensor is the length of each axis, written as a tuple. A table with 2 rows and 14 columns has shape `(2, 14)`.

A tensor also has a number type (whole numbers for token ids, decimal numbers for everything the model computes) and lives on one device (the CPU or a GPU).

### 2.2 Why it matters here

The model code is almost nothing but operations that change shapes. If you can read the shape at each line, you can read the model. The project fixes three letters for this, and uses them in every comment.

`training/encoder.py`, the module docstring:

```python
"""The transformer encoder, written out module by module.

Shapes used in the comments: B is the batch size, T the number of tokens in
the longest text of the batch, H the hidden size.
"""
```

- **B** is how many texts are processed together. In pretraining it is 128.
- **T** is how many tokens each text has, after padding the short ones (section 8). At most 128.
- **H** is how many numbers describe one token inside the encoder. It is 256.

### 2.3 How this project does it

The running example, "The battery lasts all day and the screen is lovely!!", is 14 token ids (chapter 01). As one text alone, B is 1 and T is 14. Its journey in shapes:

| Stage | Shape | Read as |
|---|---|---|
| Token ids | `(1, 14)` | 1 text, 14 whole numbers |
| After the embedding step | `(1, 14, 128)` | each token is now 128 decimal numbers |
| After the encoder | `(1, 14, 256)` | each token is 256 numbers: `(B, T, H)` |
| After averaging over tokens | `(1, 256)` | one vector for the whole text: `(B, H)` |

(These shapes are printed by the snippet in chapter 01, section 5.2.)

The function that does the middle of that journey states its shapes in its docstring.

`training/encoder.py`, method `forward` of class `Encoder`:

```python
    def forward(self, ids: Tensor, mask: Tensor) -> Tensor:
        """ids: (B, T) token ids. mask: (B, T), 1 for real tokens and 0 for padding.

        Returns (B, T, H).
        """
        keep = mask.bool()[:, None, None, :]
        x = self.project(self.embeddings(ids))
        for block in self.blocks:
            x = block(x, keep)
        return self.norm(x)
```

Two shape tricks in this excerpt come up again and again:

- **Adding axes of length 1.** `mask` has shape `(B, T)`. Indexing it with `[:, None, None, :]` gives shape `(B, 1, 1, T)`: the same numbers, with two new axes of length 1 in the middle.
- **Broadcasting.** When two tensors are combined and one has length 1 on an axis where the other has length 4 or 14, the short one is repeated along that axis to fit. That is why `keep` needs those extra axes: inside attention it is combined with a tensor that has four axes, and the 1s stretch to match. Chapter 06 shows that tensor.

A third trick appears in the pretraining model: choosing positions with a tensor of True and False values.

`training/pretrain.py`, method `forward` of class `MaskedLanguageModel`:

```python
        hidden = self.encoder(corrupted, mask)
        # Pick out the hidden positions before the vocabulary sized layer.
        # Scoring all 16,000 tokens at every position would add about two
        # thirds to the time of a step (0.99 s against 0.59 s on a 4 core
        # CPU at batch size 32), for outputs nobody looks at.
        logits = self.head(hidden[chosen]).float()
        targets = original[chosen]
```

`hidden` has shape `(B, T, H)`. `chosen` has shape `(B, T)` and is True at the positions the model must predict. `hidden[chosen]` keeps only those positions and flattens them into shape `(N, H)`, where N is how many positions were chosen in the whole batch. The batch and token axes are gone. What is left is a plain list of N vectors.

The comment gives the reason for selecting first, with a measurement: on a 4 core CPU at batch size 32, a step took 0.99 seconds when all positions were scored and 0.59 seconds as written. Those two numbers are the comment's, added in commit 36356f7. Chapter 07 (section 7) has its own timing of the same thing, with the same ratio. No GPU timing exists.

A sense of scale: a full pretraining batch is 128 texts of 128 tokens, so the encoder's output for one step is 128 × 128 × 256 = 4,194,304 numbers.

### 2.4 What goes wrong without it

Shape mistakes are dangerous because broadcasting often makes them run without an error. Add a tensor of shape `(T,)` where one of shape `(B, 1)` was meant and PyTorch may stretch it along the wrong axis and return numbers that are simply wrong. The defence in this project is to state shapes in docstrings and to assert them in tests, for example `test_output_shape` in `tests/test_encoder.py`, which checks that 3 texts of 10 tokens come out as `(3, 10, hidden_size)`.

## 3. A loss, gradients and gradient descent (CON-011)

### 3.1 The idea

A model has weights: the numbers that training adjusts. To adjust them you need three things.

1. **A loss.** One number that says how wrong the model is on some examples. Zero is perfect, larger is worse.
2. **A gradient.** For each weight, the answer to: if I nudge this weight up a tiny bit, how much does the loss go up? A positive gradient means "raising this weight makes things worse". A negative one means "raising it helps".
3. **A step.** Move every weight a little in the direction that lowers the loss, which is against its gradient: `weight = weight - learning_rate × gradient`. Doing this over and over is called gradient descent. The comparison people use is walking downhill in fog: you cannot see the valley, but you can feel which way the ground slopes under your feet, so you take a small step that way and feel again.

A model with one weight shows all of it. The model is `prediction = w × x`. One example: `x = 2`, and the right answer is 6. So the perfect weight is 3. Start at `w = 1` and use the squared error as the loss.

| Step | w | Prediction | Loss = (prediction - 6)² | Gradient | New w = w - 0.1 × gradient |
|---|---|---|---|---|---|
| 1 | 1.00 | 2.00 | 16.00 | -16.0 | 2.60 |
| 2 | 2.60 | 5.20 | 0.64 | -3.2 | 2.92 |
| 3 | 2.92 | 5.84 | 0.0256 | -0.64 | 2.984 |

The gradient is negative each time, which says "raise w", and the loss falls from 16 to 0.03 in three steps. (The gradient column was computed by PyTorch's `backward()` on exactly this example.)

**What `backward()` does.** With one weight you can work the gradient out by hand. The encoder has over 5 million weights and the loss depends on them through hundreds of chained operations. PyTorch handles that by recording every operation as the model runs, like a receipt. Calling `loss.backward()` walks the receipt from the loss back to the inputs and, by the chain rule from calculus, fills in one gradient for every weight. The gradient is stored on the weight itself, in its `.grad` field. `backward()` changes no weights. Changing them is the optimizer's job (section 5).

### 3.2 Why it matters here

This loop is the only way any model in this project learns anything: the encoder during pretraining, the small classifier in the probe, and later (planned, not built) the output heads. If the path from the loss back to a weight is broken anywhere, that weight keeps its random starting value for ever, and nothing reports an error.

### 3.3 How this project does it

The plainest complete training loop in the repository is in the probe, where a small linear classifier is fitted on top of frozen vectors.

`training/probe.py`, function `linear_probe_accuracy`:

```python
    for _ in range(steps):
        optimizer.zero_grad()
        nn.functional.cross_entropy(classifier(x), y).backward()
        optimizer.step()
```

Four lines, four jobs:

1. `zero_grad()` clears the gradients left from the previous round. PyTorch adds new gradients onto old ones unless told otherwise, so skipping this line would mix this step's slope with every earlier one.
2. `classifier(x)` runs the model, and `cross_entropy(...)` turns its output and the right answers `y` into the loss (section 4).
3. `.backward()` fills in the gradients.
4. `optimizer.step()` changes the weights.

The pretraining loop in section 1 has the same four jobs in the same order. It adds `set_to_none=True` to `zero_grad`, which drops the old gradient tensors instead of filling them with zeros, and it wraps the calls in a scaler (section 9).

When no learning is wanted, the recording is switched off, because it costs memory and time.

`training/pretrain.py`, method `evaluate` of class `Trainer`:

```python
    @torch.no_grad()
    def evaluate(self) -> dict[str, float]:
        self.model.eval()
```

`@torch.no_grad()` means: inside this function, do not record operations. The same decorator is on `embed` in `training/probe.py`.

### 3.4 What goes wrong without it

Two tests exist because broken gradient paths are silent.

`tests/test_encoder.py`, function `test_gradients_reach_every_parameter`:

```python
    head(encoder(ids, mask)[mask.bool()]).sum().backward()
    missing = [n for n, p in encoder.named_parameters() if p.grad is None or not p.grad.any()]
    assert missing == []
```

It runs the model once, calls `backward()`, and lists every weight tensor whose gradient is missing or all zeros. The list must be empty.

The second is `test_model_can_memorise_one_batch` in `tests/test_pretrain.py`, whose docstring reads "If this fails, something between the loss and the weights is broken." It trains on one fixed batch 300 times and demands a loss under 0.05. A model that cannot even memorise 8 short texts has a wiring fault, not a data problem. Memorising one batch is also the first item of the plan's gate G0 (`PLAN.md`, section 2.3).

## 4. Cross entropy and the starting loss of 9.68 (CON-012)

### 4.1 The idea

The pretraining task is a multiple choice question with 16,000 options: which token belongs at this hidden position? The model answers with 16,000 scores, one per token in the vocabulary. Raw scores are called logits. They can be any number, positive or negative.

Two steps turn scores into a loss.

1. **Softmax** turns the scores into probabilities: all positive, summing to 1, higher score means higher probability.
2. **Cross entropy** looks only at the probability the model gave to the right answer, and takes minus its natural logarithm: `loss = -ln(p_right)`.

A small case with 4 options. Scores `[2, 1, 0, -1]` become probabilities `[0.644, 0.237, 0.087, 0.032]`. If the first option is right, the loss is -ln(0.644) = 0.44. If the last one is right, the loss is -ln(0.032) = 3.44. The model is punished far more for being confidently wrong than it is rewarded for being roughly right:

| Probability given to the right answer | Loss |
|---|---|
| 0.9 | 0.105 |
| 0.5 | 0.693 |
| 0.25 | 1.386 |
| 0.01 | 4.605 |
| 1/16,000 | 9.680 |

The loss for a batch is the average over all the positions being predicted.

**Where 9.68 comes from.** A model that knows nothing spreads its belief evenly: every one of the 16,000 tokens gets probability 1/16,000. Its loss is then -ln(1/16,000) = ln(16,000) = 9.68, whatever the right answer is. This is the loss of pure guessing.

A handy reading of any loss value: `e` raised to the loss is roughly how many options the model is still torn between. e^9.68 is 16,000. A loss of 4.6 means it has narrowed things down to about 100 equally likely candidates.

### 4.2 Why it matters here

The number 9.68 is a free alarm with three settings:

- **Far above 9.68 at step 0.** The untrained model is confidently wrong, which points at a bad initialisation.
- **Stuck near 9.68.** Nothing is being learned. See section 3.4.
- **Falling below 9.68.** The model is learning something. The cheapest thing to learn is which tokens are common, and that alone lowers the loss. Using the neighbouring words is the real goal. `test_training_learns_the_pattern` in `tests/test_pretrain.py` is built around that difference: its comment notes that always answering with the commonest token scores about 8% on its toy data, and it demands more than 25%.

The same rule gives the guessing loss for any classifier: ln(2) = 0.693 for two classes, ln(3) = 1.099 for three. The two class case appears in this project's second pretraining method, where one network answers "original or replaced?" for every token (chapter 07, section 13).

### 4.3 How this project does it

`training/pretrain.py`, method `forward` of class `MaskedLanguageModel`:

```python
        logits = self.head(hidden[chosen]).float()
        targets = original[chosen]
        loss = F.cross_entropy(logits, targets)
        accuracy = (logits.argmax(dim=-1) == targets).float().mean().item()
        return loss, {"loss": loss.item(), "masked_accuracy": accuracy}
```

- `logits` has shape `(N, 16000)`: for each of the N chosen positions, one score per vocabulary token.
- `targets` has shape `(N,)`: the id of the token that was really there.
- `F.cross_entropy` does softmax and the minus logarithm in one call and returns the average over the N positions.
- `accuracy` is the cruder measure next to it: the share of positions where the top score is the right token. Guessing would get 1 in 16,000.

Why does a fresh model start near uniform? Its weights are drawn from a narrow range around zero (`nn.init.normal_(..., std=0.02)` in `training/encoder.py`) and the output bias starts as zeros, so all 16,000 scores are close to each other. A check run for this chapter: a freshly created `MaskedLanguageModel` with the default configuration, given a batch of 32 by 64 random token ids with 15% of positions chosen, returned a loss of 9.71. That is ln(16,000) plus a little noise from the random weights.

`RUNBOOK.md` (section 4) states the expectation for a real run in two sentences: "The loss should fall" and the validation accuracy "should rise". No loss value from a real run is recorded in the plan, `DATA.md` or `RUNBOOK.md` yet.

### 4.4 What goes wrong without it

Without knowing the guessing loss, a first log line of "loss 9.7" looks alarming and a loss stuck at 9.6 after 5,000 steps looks like progress. With it, both read correctly at a glance.

The loss can also stop being a number at all (`nan` or `inf`), usually after one oversized update. The loop refuses to carry on in that case.

`training/pretrain.py`, method `run` of class `Trainer`:

```python
                metrics = self.train_step()
                if not math.isfinite(metrics["loss"]):
                    raise RuntimeError(f"loss is {metrics['loss']} at step {self.step}")
```

Stopping at once matters because checkpoints are overwritten every 500 steps by default. A run that kept going would replace the last good checkpoint with broken weights.

## 5. AdamW and weight decay (CON-013)

### 5.1 The idea

Section 3 used the simplest update rule: `weight = weight - learning_rate × gradient`. It has two weaknesses on a real model. Each batch gives a noisy estimate of the slope, so the weights jitter. And one learning rate has to serve millions of weights whose gradients differ in size by many orders of magnitude.

The optimizer called Adam fixes both by keeping two running averages for every single weight:

- **m**, an average of its recent gradients. This smooths the jitter, like momentum.
- **v**, an average of its recent squared gradients. This measures how large that weight's gradients usually are.

The update is then roughly `weight = weight - learning_rate × m / √v`. Dividing by √v cancels the size of the gradient and keeps only its direction and consistency. A demonstration: three weights were given gradients of 0.001, 1 and -1,000 and one Adam step with learning rate 0.0005. They moved by -0.0005, -0.0005 and +0.0005. Each moved by one learning rate, in the direction against its gradient, although the gradients differed a million times in size.

So with Adam, the learning rate is close to "how far each weight moves per step". That is why section 6 treats it with such care.

**Weight decay** is a second, separate pull: at every step, shrink each weight a little towards zero. It discourages the model from leaning on a few huge weights, which tends to make it behave better on text it has not seen.

**The W in AdamW** says how the shrinking is done: directly on the weight, apart from the gradient machinery: `weight = weight - learning_rate × weight_decay × weight`. With this project's values at the peak learning rate, that multiplies a weight by 1 - 0.0005 × 0.01 = 0.999995 per step. Tiny each time, but it adds up over 100,000 steps for any weight the gradients are not actively holding in place. (Older Adam mixed the decay into the gradient, where the division by √v distorted it.)

### 5.2 Why it matters here

AdamW is the optimizer the plan names for both pretraining tracks (`PLAN.md`, section 5). The detail that needs understanding is that weight decay must not be applied to every weight. Some weights are multipliers and offsets whose natural values are not near zero, and pulling them towards zero only fights the model.

### 5.3 How this project does it

`training/pretrain.py`, function `make_optimizer`:

```python
def make_optimizer(model: nn.Module, config: TrainConfig) -> torch.optim.AdamW:
    # Weight decay pulls weights towards zero. That makes sense for the big
    # matrices and none for biases or normalisation scales.
    decay, no_decay = [], []
    for parameter in model.parameters():
        (decay if parameter.ndim >= 2 else no_decay).append(parameter)
    groups = [
        {"params": decay, "weight_decay": config.weight_decay},
        {"params": no_decay, "weight_decay": 0.0},
    ]
    return torch.optim.AdamW(groups, lr=config.learning_rate)
```

The sorting rule is one expression: `parameter.ndim >= 2`. `ndim` is the number of axes (section 2). A weight tensor with two axes is a matrix. One with a single axis is a plain list of numbers.

| Group | What is in it | Weight decay |
|---|---|---|
| Two axes or more | Every weight matrix of every linear layer, and the two embedding tables (token vectors, position vectors) | 0.01 |
| One axis | Every bias, the scale and shift of every normalisation layer, and the output bias over the vocabulary | 0 |

Counted on the default pretraining model (the masked language model) by listing its parameters: 28 tensors holding 5,275,648 numbers are decayed, and 49 tensors holding 30,720 numbers are not. Together that is 5,306,368, which is the encoder's 5,257,216 plus 49,152 for the prediction head.

Why the exemptions make sense:

- A normalisation scale starts at 1 and multiplies its input. Decaying it towards 0 would steadily turn the layer's output down.
- A bias is an offset. There are few of them and they do not make a model fragile the way large matrix weights can.

The embedding tables are matrices, so they are decayed. That is a consequence of the `ndim` rule, not a separate decision visible in the code.

Everything else about AdamW is left at PyTorch's defaults, since the call passes only the groups and the learning rate. In the installed torch 2.15.0 those defaults are averaging factors of 0.9 for m and 0.999 for v.

Because Adam stores m and v for every weight, the optimizer's state is twice the size of the model. `Trainer.save` writes both into each checkpoint so a resumed run continues with the same averages. That is why a checkpoint is about three times the size of the weights alone: 5,306,368 numbers × 4 bytes × 3 is about 63.7 MB. A checkpoint from a short local run of this code (a file in `runs/`, which git ignores) measured 63,757,796 bytes with `ls -l`.

One contrast inside the repository: the probe uses `torch.optim.Adam(..., weight_decay=1e-4)`, the older form, on a model with one small layer. At that size the difference does not matter.

### 5.4 What goes wrong without it

- With plain gradient descent and one learning rate, either the weights with large gradients overshoot or the ones with small gradients barely move.
- Without weight decay, nothing discourages very large weights. The effect on this model has not been measured in this repository.
- With weight decay on everything, the normalisation scales are dragged towards zero and training gets harder for no benefit. The `ndim` rule prevents that.
- Without the optimizer state in the checkpoint, a resumed run would restart m and v from zero and take different steps from an uninterrupted one. `test_resumed_run_matches_an_uninterrupted_one` in `tests/test_pretrain.py` would catch it (section 11).

## 6. Learning rate warmup and linear decay (CON-014)

### 6.1 The idea

The learning rate is the size of each step. There is no single good value for a whole run:

- **At the start, large steps are dangerous.** The weights are random, the gradients point in rough directions, and Adam's running averages m and v are built from only a handful of batches. Big steps taken on that information can throw the weights somewhere bad that takes a long time to recover from.
- **In the middle, large steps are useful.** They cover ground.
- **At the end, large steps are wasteful.** Near a good solution a big step jumps past it. Small steps let the weights settle.

So the learning rate follows a schedule: climb from almost zero to a peak (warmup), then come back down (decay). This project uses the simplest shape, two straight lines.

```text
learning rate
 0.0005 |    /\
        |   /   \
        |  /       \
        | /           \
        |/               \
      0 +-----+-------------+--> step
        0   3,000        100,000
```

### 6.2 Why it matters here

Two reasons that are specific to this project.

First, the model is trained once, overnight, on a laptop. A run that blows up at step 200 costs a night.

Second, the downward line ends at zero exactly at the planned last step. That ties the schedule to the step count, and it has a practical consequence that `RUNBOOK.md` (section 3) spells out: "The learning rate falls to zero at the last step, so a run that finishes its plan beats a longer plan that gets cut off. Plan short if unsure." A run planned for 200,000 steps and stopped at 100,000 never had its settling phase.

### 6.3 How this project does it

`training/pretrain.py`, function `learning_rate_scale`:

```python
def learning_rate_scale(step: int, warmup_steps: int, total_steps: int) -> float:
    """Climb in a straight line to the peak, then fall in a straight line to zero."""
    if step < warmup_steps:
        return (step + 1) / warmup_steps
    return max(0.0, (total_steps - step) / max(1, total_steps - warmup_steps))
```

The function returns a multiplier between 0 and 1. The real learning rate is the peak, 0.0005, times that multiplier. With the defaults (3,000 warmup steps, 100,000 steps in total):

| Step | Multiplier | Learning rate |
|---|---|---|
| 0 | 1/3,000 | 0.00000017 |
| 1,499 | 0.5 | 0.00025 |
| 2,999 | 1.0 | 0.0005 (the peak) |
| 3,000 | 1.0 | 0.0005 |
| 51,500 | 0.5 | 0.00025 |
| 99,999 | 0.00001 | 0.000000005 |
| 100,000 | 0.0 | 0 |

The `step + 1` in the warmup line means the very first step already moves a little, instead of multiplying by zero and wasting a batch. The two `max` calls guard odd inputs: a step past the end gives 0, not a negative rate, and a run whose warmup is as long as the run does not divide by zero.

The function is attached to the optimizer in the trainer's constructor.

`training/pretrain.py`, method `__init__` of class `Trainer`:

```python
        self.optimizer = make_optimizer(self.model, config)
        self.scheduler = torch.optim.lr_scheduler.LambdaLR(
            self.optimizer,
            lambda step: learning_rate_scale(step, config.warmup_steps, config.steps),
        )
```

`LambdaLR` is PyTorch's scheduler for "call my function with the step number and multiply the learning rate by what it returns". Each `self.scheduler.step()` in the training step advances its counter by one.

Because the schedule depends on the total number of steps, the total cannot change in the middle of a run. Loading a checkpoint enforces that.

`training/pretrain.py`, method `load` of class `Trainer`:

```python
        saved, wanted = state["train_config"], asdict(self.config)
        if saved["steps"] != wanted["steps"]:
            raise ValueError(
                f"checkpoint was planned for {saved['steps']} steps, "
                f"not {wanted['steps']}; the learning rate schedule depends on it"
            )
```

`saved` is the settings stored inside the checkpoint. `wanted` is the settings of the run that is trying to continue from it. If the two step counts differ, the run stops with a message that says why.

The step count has its own message, but it is no longer the only setting compared. Right after these lines `load` refuses every other changed setting that affects training, and names it. The warmup length is one of them, and it shapes this schedule just as the total does. Only the four settings for how often the run logs, evaluates and saves may change between sessions. Chapter 07 (section 8) walks through that check.

### 6.4 What goes wrong without it

- **No warmup:** the first steps are taken at the full rate on random weights. The failure to picture is a loss that jumps up, or turns into `nan`, within the first few hundred steps. This has not been tried on this model, so no measurement is claimed.
- **No decay:** the loss keeps bouncing at the end instead of settling.
- **Changing the step count on resume:** the learning rate would jump to wherever the new line puts it. The check above refuses, and `test_checkpoint_refuses_a_different_schedule` in `tests/test_pretrain.py` proves the refusal. The shape of the schedule has its own test, `test_learning_rate_warms_up_then_decays_to_zero`.
- **Changing the warmup on resume:** the same kind of jump. `test_checkpoint_refuses_settings_that_change_training` in the same file resumes with a warmup of 7 steps where the checkpoint was made with the default and expects an error that names `warmup_steps`.

One side effect to know: the `benchmark` command builds its trainer with `TrainConfig(steps=10**9, objective=objective)`, so its few hundred timing steps all sit at the very start of warmup. That is fine for timing. Its loss values mean nothing.

## 7. Dropout, train mode and eval mode (CON-015)

### 7.1 The idea

Dropout is deliberate damage during training. At a dropout layer, each number passing through is set to zero with some probability (here 0.1, so one in ten), chosen afresh at every step. The survivors are multiplied by 1/0.9 = 1.111 so that the average size of the signal stays the same.

A run on 20 ones with a dropout of 0.1 gave two zeros and eighteen values of 1.1111. The same layer switched to its other mode returned twenty ones, untouched.

Why damage the signal on purpose? A network can learn brittle habits, where one unit only works if a specific other unit is present. If any unit may vanish at any step, the network has to spread what it knows across many units. The comparison is a team where anyone might be off sick on a given day: the work gets shared and written down, and no single absence stops it.

That gives every model two modes:

- **Train mode:** dropout is active. Outputs are noisy on purpose.
- **Eval mode:** dropout does nothing. The same input always gives the same output.

In PyTorch `model.train()` and `model.eval()` flip a flag on every layer in the model. They do nothing else. In particular, eval mode does not switch off gradient recording. That is `torch.no_grad()` (section 3.3), a separate switch. Evaluation code usually wants both.

### 7.2 Why it matters here

This encoder has dropout in three places: on the token vectors as they enter, on the result of each half of each layer before it is added back, and on the attention weights. The rate is `dropout: float = 0.1` in `EncoderConfig`.

Every measurement must be taken in eval mode: the validation numbers during pretraining, the probe, and later the exported model. Otherwise the same sentence gets a different vector each time it is encoded.

### 7.3 How this project does it

The layers are created once and applied inside each block.

`training/encoder.py`, method `forward` of class `Block`:

```python
    def forward(self, x: Tensor, keep: Tensor) -> Tensor:
        x = x + self.dropout(self.attention(self.attention_norm(x), keep))
        x = x + self.dropout(self.feed_forward(self.feed_forward_norm(x)))
        return x
```

`self.dropout` is an `nn.Dropout(config.dropout)`. It reads the mode flag by itself. Attention is a special case, because it passes the rate along as a plain number and so has to consult the flag by hand.

`training/encoder.py`, method `forward` of class `SelfAttention`:

```python
        dropout = self.dropout if self.training else 0.0
```

`self.training` is the flag that `train()` and `eval()` set. In eval mode the rate becomes 0.

The switching itself is two lines in the trainer: `self.model.train()` is the first line of `train_step` (section 1) and `self.model.eval()` is the first line of `evaluate` (section 3.3). Calling `train()` at the top of every step, and not once at the start, means an evaluation in the middle of a run cannot leave the model stuck in eval mode.

The probe puts both encoders in eval mode as soon as they exist.

`training/probe.py`, function `load_encoder`:

```python
    encoder.load_state_dict(weights)
    return encoder.to(device).eval(), int(state["step"])
```

Dropout draws from PyTorch's global random number generator during a training step, which is why that generator's state is saved in checkpoints (section 11). For the masked language model it is the only thing that does. The second pretraining method draws from the same generator once more per step, when it picks its replacement tokens (chapter 07, section 12).

### 7.4 What goes wrong without it

- **Forgetting eval mode when measuring:** the same text gets a different vector on every pass, validation accuracy jumps around, and two runs of the probe on the same checkpoint disagree. No test checks this directly: the encoder and probe tests build their models with a dropout of 0.0, so they would pass in either mode. The protection is the `.eval()` calls themselves: one in `evaluate`, two in the probe.
- **Forgetting train mode when training:** the model trains without dropout. Nothing crashes. It only generalises worse.
- **Dropout while testing whether the model can memorise:** the test would be fighting the noise. `test_model_can_memorise_one_batch` builds its model with `"dropout": 0.0` for that reason.

An observation about the hand written attention function in `training/encoder.py`: it calls `F.dropout(scores.softmax(dim=-1), dropout)`, and `F.dropout` applies dropout unless told otherwise (its `training` argument defaults to True in torch 2.15.0). It is correct here only because its one caller passes a rate of 0.0 in eval mode, as shown above. Anyone calling `attention` directly with a non zero rate gets dropout in every mode.

A later use, planned and not built: the plan's contrastive training passes the same text through the encoder twice in train mode and treats the two differently damaged results as a matching pair (`PLAN.md`, section 5). There dropout is a feature of the method, not only a safeguard. That chapter is not written yet.

## 8. Batches, padding and masks (CON-016)

### 8.1 The idea

**Batches.** The model does not look at one text per step. It looks at many at once, stacked into one tensor of shape `(B, T)`. There are two reasons. A GPU is built to do the same arithmetic on many items in parallel, so 128 texts take far less than 128 times as long as one. And a gradient averaged over 128 texts is a steadier guide than the gradient from one, which may be an odd text.

**Padding.** A tensor is a rectangle (section 2), and texts have different lengths. The fix is to fill the short rows with a filler token that means "nothing here". In this project that token is `[PAD]`, id 0.

**The mask.** The model must not treat filler as text. So every batch travels with a second tensor of the same shape that marks each position: 1 for a real token, 0 for filler. Every part of the model that could be fooled by padding consults it.

The running example (14 ids) batched with a second review, "Lovely screen!" (5 ids):

```text
ids                                                                  mask
[2, 360, 1801, 5947, 455, 769, 367, 360, 1773, 363, 3739, 5, 5, 3]   [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]
[2, 3739, 1773, 5, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0]                     [1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0]
```

Both tensors have shape `(2, 14)`. T is 14 because the longest text has 14 tokens. Nine of the 28 cells are filler.

A warning about the word "mask". It is used for two unrelated things in this code. The **padding mask** (the variable `mask`) marks which positions are real. The **masked** in masked language model refers to tokens hidden on purpose so the model can guess them (the variable `chosen`). This chapter is about the first. Chapter 07 is about the second.

### 8.2 Why it matters here

The installed tool will be handed files where one row is two words and the next is a paragraph. A text's result must not depend on what else happened to be in its batch. If padding leaked into the real tokens, the same review would get different scores in different files. That is the kind of fault nobody notices until two reports disagree.

### 8.3 How this project does it

**Building a padded batch.** Pretraining alternates two kinds of batch (chapter 07 explains why). Even steps are full windows of 128 tokens with no padding, so their mask is all ones. Odd steps are single documents cut to a random length, and those need padding.

`training/pretrain.py`, method `batch` of class `Corpus`:

```python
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

Line by line: start with a rectangle filled entirely with `PAD_ID`. Put `[CLS]` in the first column. Copy each document's tokens into its row and close it with `[SEP]`. Then trim the rectangle to the longest row that is really there, so no column is pure filler. The mask on the last line is not stored anywhere. It is computed from the ids: "every position that is not `PAD_ID`".

**Using the mask.** Four places read it.

1. Attention. The mask becomes `keep` (section 2.3), and padded positions are given no weight when tokens look at each other. Chapter 06 covers how.
2. Averaging. To get one vector per text, only real tokens are averaged.
3. Choosing tokens to hide. `mask_tokens` in `training/pretrain.py` starts from `candidates = mask.bool() & (ids >= FIRST_NORMAL_ID)`, so padding and the special tokens are never picked.
4. Counting. `metrics["tokens"] = float(mask.sum().item())` in the training step counts real tokens for the speed figure.

The averaging function is short enough to read whole.

`training/encoder.py`, function `mean_pool`:

```python
def mean_pool(hidden: Tensor, mask: Tensor) -> Tensor:
    """Average the token vectors of each text, ignoring padding. (B, T, H) to (B, H)."""
    weights = mask.unsqueeze(-1).to(hidden.dtype)
    # clamp: a text with no tokens at all must give zeros, not divide by zero.
    return (hidden * weights).sum(dim=1) / weights.sum(dim=1).clamp(min=1.0)
```

`mask.unsqueeze(-1)` turns `(B, T)` into `(B, T, 1)` so it broadcasts against `(B, T, H)`. Multiplying zeroes out the padded vectors. The sum is then divided by the number of real tokens, not by T. The test `test_mean_pool_ignores_padding` uses three token vectors `[1, 1]`, `[3, 5]`, `[100, 100]` with mask `[1, 1, 0]` and expects `[2, 3]`: the average of the first two, with the 100s ignored.

**Wasting less on padding.** Padding costs compute. The probe sorts texts by length before batching, so each batch holds texts of similar length. Its comment gives the reason: "Batching texts of similar length together wastes far less on padding." The plan intends the same for the installed tool ("batches bucketed by length", `PLAN.md`, section 4). That part is planned, not built.

### 8.4 What goes wrong without it

Three tests in `tests/test_encoder.py` pin down the failures that would otherwise be silent:

- `test_padding_does_not_change_real_tokens`: a text encoded inside a padded batch must give the same vectors as the same text encoded alone.
- `test_padding_content_is_ignored`: writing different ids into the padded positions must not change the real tokens' vectors.
- `test_all_padding_row_gives_finite_numbers`: a row that is nothing but padding must not produce `nan`, and its pooled vector must be all zeros. The `clamp` in `mean_pool` is half of that fix. The other half is inside attention (chapter 06).

Without the mask in `mean_pool`, the second row of the example above would have its 5 real vectors averaged with 9 filler vectors, and "Lovely screen!" would get a different sentence vector depending on its neighbour in the batch.

## 9. Half precision on a GPU and the gradient scaler (CON-017)

### 9.1 The idea

Computers store decimal numbers in a fixed number of bits. The usual choice for neural networks is 32 bits per number (`float32`), which carries about 7 significant digits. Half precision (`float16`) uses 16 bits. It takes half the memory, and GPUs with hardware built for it compute faster with it.

The price is range and detail. The limits of `float16`, read from `torch.finfo(torch.float16)`:

| Property | float16 |
|---|---|
| Largest number | 65,504 |
| Smallest ordinary positive number | about 0.000061 |
| Gap between 1 and the next number up | about 0.00098 |

Three things that happen as a result, each checked in PyTorch:

- 0.00000001 stored as `float16` becomes exactly 0.
- 70,000 stored as `float16` becomes infinity.
- 1 + 0.0001 in `float16` is still 1.

The first is the one that hurts training. Gradients are often tiny numbers. In 16 bits a tiny gradient rounds to zero, and a weight whose gradient is zero does not learn (section 3). This is called underflow.

**Mixed precision** is the practical compromise: keep the weights in 32 bits, and let PyTorch run each operation in 16 bits where that is safe and in 32 bits where it is not. PyTorch calls the switch `autocast`.

**The gradient scaler** deals with underflow using a simple trick. Multiply the loss by a large number before calling `backward()`. Every gradient then comes out larger by the same factor, because the chain rule only multiplies, and tiny gradients stay above the point where they would round to zero. Before the weights are changed, divide the gradients by the same number to undo it. Example: 0.00000001 rounds to zero in `float16`, but 0.00000001 × 65,536 is about 0.00066, which fits.

The scaler has four moves, and all four are in the training step:

| Call | What it does |
|---|---|
| `scaler.scale(loss)` | Multiplies the loss by the current factor |
| `scaler.unscale_(optimizer)` | Divides the gradients by the factor, in place |
| `scaler.step(optimizer)` | Runs the optimizer step, unless a gradient is infinite or not a number, in which case it skips the step |
| `scaler.update()` | Lowers the factor after a skipped step and raises it again after a long clean stretch |

In the installed torch 2.15.0 the factor starts at 65,536, halves after a skipped step, and doubles after 2,000 clean steps in a row (read from the defaults of `torch.amp.GradScaler`). This project does not override them.

### 9.2 Why it matters here

The plan has two machines doing the long runs: a MacBook, and a free Colab session with an NVIDIA T4 GPU, planned at about 3.5 hours (`PLAN.md`, section 2.1). On the T4, every step saved is more training inside a session that will be cut off. The code comment gives the expected gain: "Half precision roughly doubles speed on an NVIDIA GPU." That is the comment's claim. No GPU speed has been measured in this repository, and the plan's own speed numbers are labelled as estimates until the first speed test.

### 9.3 How this project does it

`training/pretrain.py`, method `__init__` of class `Trainer`:

```python
        # Half precision roughly doubles speed on an NVIDIA GPU. The scaler
        # keeps small gradients from rounding to zero in 16 bits.
        self.half_precision = self.device.type == "cuda"
        self.scaler = torch.amp.GradScaler("cuda", enabled=self.half_precision)
```

`cuda` is PyTorch's name for an NVIDIA GPU. The flag is True only there. `pick_device` in the same file chooses `cuda` first, then `mps` (the GPU in an Apple silicon Mac) if the Mac runs macOS 15 or later, then `cpu`. On older macOS it skips the Apple GPU and prints a note, because PyTorch 2.15 crashed on it under macOS 14.4.1 (BUG-009 in [chapter 13](13-bugs-and-known-gaps.md)). `--device` or the `SENTEXT_DEVICE` variable overrides the choice.

`training/pretrain.py`, method `_precision` of class `Trainer`:

```python
    def _precision(self) -> contextlib.AbstractContextManager[object]:
        if self.half_precision:
            return torch.autocast("cuda", dtype=torch.float16)
        return contextlib.nullcontext()
```

On an NVIDIA GPU this returns the `autocast` switch, and the forward pass inside `with self._precision():` runs in mixed precision. Everywhere else it returns `nullcontext()`, which is Python's "a `with` block that does nothing".

**Why it is on only for CUDA, and how one training step still serves all three devices.** The scaler is created with `enabled=False` on a Mac or a CPU. A disabled scaler passes everything straight through: `scale(loss)` returns the loss untouched, `unscale_` does nothing, `step(optimizer)` simply calls `optimizer.step()`, and `update()` does nothing. (Checked on a CPU: a disabled scaler's `scale(loss)` returns the very same object, and its factor reads 1.0.) So `train_step` needs no `if` for the device. On a Mac the run is ordinary 32 bit training.

What the code says about the reason is limited to the comment above: half precision is switched on where the comment expects it to pay, on NVIDIA hardware. The code gives no reason for leaving the Apple GPU at full precision, and whether 16 bit autocast would work or help on `mps` with this PyTorch version is not verified here. The practical result: run A on the Mac trains in `float32`, and a run on Colab trains in mixed precision.

Two more lines in the project exist because of half precision.

The loss is always computed in 32 bits. In section 4.3 the logits are followed by `.float()`, which converts them to `float32` before `F.cross_entropy`. A softmax over 16,000 scores followed by a logarithm is exactly the kind of sum where 3 digits of precision are not enough.

The second pretraining method has the same guard in three more places in `training/pretrain.py`: on the two sets of scores its losses are computed from, and at the top of `sample_tokens`, the function that draws its replacement tokens. Chapter 07 (section 12) shows what goes wrong there in 16 bits.

The hand written attention avoids a hard coded "very negative number".

`training/encoder.py`, function `attention`:

```python
    # Padding gets the most negative number the dtype can hold, not minus
    # infinity: a row that is all padding would otherwise come out as NaN.
    scores = scores.masked_fill(~keep, torch.finfo(scores.dtype).min)
```

`torch.finfo(scores.dtype).min` asks for the most negative number of whatever type the scores currently have: about -3.4 × 10^38 in `float32`, and -65,504 in `float16`. A fixed constant such as -1,000,000,000 would silently become minus infinity in `float16`, which is the very thing the comment says must not happen.

The scaler's factor is part of the training state, so `Trainer.save` stores `"scaler": self.scaler.state_dict()` and `load` restores it.

### 9.4 What goes wrong without it

- **Half precision without a scaler:** small gradients become zero, the affected weights stop learning, and no error is raised. The loss curve only looks a little worse than it should.
- **Clipping before unscaling:** covered in the next section.
- **A gap to be honest about:** every test runs on a CPU (`CPU = torch.device("cpu")` in `tests/test_pretrain.py`), and CI has no GPU. The mixed precision path has never been exercised by a test, and the one time the Apple GPU path ran, on the owner's Mac, it crashed inside PyTorch (BUG-009). Chapter 13 ([13-bugs-and-known-gaps.md](13-bugs-and-known-gaps.md)) records this as GAP-002.

## 10. Gradient clipping (CON-018)

### 10.1 The idea

Now and then one batch produces enormous gradients: an unusual text, an unlucky combination, a model still unstable early in training. One oversized update can undo thousands of careful ones.

Gradient clipping puts a ceiling on the update. Treat all the gradients of the whole model as one long list of numbers and measure its length (the square root of the sum of squares, called the norm). If the length is over the limit, scale every gradient down by the same factor so the length equals the limit. If it is under, change nothing.

With a limit of 1.0:

| Gradients | Length | After clipping |
|---|---|---|
| (3, 4) | 5 | (0.6, 0.8), length 1 |
| (0.3, 0.4) | 0.5 | (0.3, 0.4), unchanged |

All gradients shrink by the same factor, so the direction of the step is kept. Only its size is capped. The comparison is a speed limiter on a vehicle: it does not steer, it only stops the dangerous extremes.

### 10.2 Why it matters here

Adam (section 5) already evens out gradient sizes, so why clip as well? Because Adam's averages have memory. One giant gradient is squared and enters v, the average of squared gradients, which forgets slowly (its factor of 0.999 means a value lingers for on the order of a thousand steps). While it lingers, that weight's steps are divided by an inflated number and it learns too slowly. Clipping stops the spike before it reaches m and v.

For an unattended overnight run, this is cheap insurance.

### 10.3 How this project does it

The limit is `grad_clip: float = 1.0` in `TrainConfig` (section 1). The clipping is three lines of the training step, and their order matters.

`training/pretrain.py`, method `train_step` of class `Trainer`:

```python
        self.scaler.unscale_(self.optimizer)
        nn.utils.clip_grad_norm_(self.model.parameters(), self.config.grad_clip)
        self.scaler.step(self.optimizer)
```

1. `unscale_` divides the gradients by the scaler's factor (section 9), so they are back at their true size.
2. `clip_grad_norm_` measures the length of all gradients of all parameters together, about 5.3 million numbers, and scales them down if that length is over 1.0. The underscore at the end of the name is PyTorch's sign that a function changes its input in place.
3. `step` applies the update.

If step 1 were missing on an NVIDIA GPU, the gradients would still be multiplied by a factor that starts at 65,536. Their length would nearly always be over 1.0, so clipping would fire at every step and the limit would lose its meaning. On a Mac or CPU the scaler is disabled, so `unscale_` does nothing and the other two lines work as written.

### 10.4 What goes wrong without it

One bad batch can throw the weights far enough that the loss becomes `nan`. The guard in section 4.4 would then stop the run, and the night is lost back to the last good checkpoint. Clipping makes that much less likely. How often clipping actually fires on this model is not logged anywhere: `clip_grad_norm_` returns the length it measured, and the code discards it.

## 11. Seeds and determinism (CON-019)

### 11.1 The idea

Training uses random choices everywhere: the starting weights, which texts go into each batch, which tokens are hidden, which units dropout removes. Computers do not produce true randomness for this. They run a formula that turns one starting number, the seed, into a long stream of numbers that look random. The same seed always gives the same stream.

That turns "random" into "repeatable on demand". A run is deterministic when repeating it with the same seed gives exactly the same result.

A small demonstration with the generator this project uses for batches: `np.random.default_rng([0, 0, 7]).integers(0, 100, size=5)` returned `[99 12 1 62 97]`, and the identical call returned `[99 12 1 62 97]` again. Changing the last seed number from 7 to 8 returned `[54 13 67 45 32]`.

### 11.2 Why it matters here

Three uses, in order of how soon the project needs them.

1. **Resuming.** The long run happens on a laptop that may sleep and a Colab session that will disconnect. `RUNBOOK.md` promises: "If a run is interrupted, run the same command again and it carries on from the last checkpoint." For that to be trustworthy, a resumed run has to be the same run, not a similar one.
2. **Debugging.** A failure at step 41,317 can only be investigated if step 41,317 can be reproduced.
3. **Honest measurement.** Two training runs that differ only in seed give slightly different scores. The plan uses this on purpose: the shipped model is to be trained with three seeds and reported as a mean with an interval (`PLAN.md`, section 7). That is planned, not built, and its chapter is not written yet.

### 11.3 How this project does it

There are four sources of randomness in masked language model pretraining, and a fifth in the second method. Each is tied down in its own way.

| Source | How it is fixed | Where |
|---|---|---|
| Starting weights | `torch.manual_seed(config.seed)` runs just before the model is built | `Trainer.__init__` |
| Which texts are in a batch | A fresh generator seeded with the seed, the split and the step number | `Corpus.batch` |
| Which tokens are hidden | A fresh generator seeded from the same three numbers | `Trainer._prepare` |
| Dropout | PyTorch's global generator, whose state is saved in every checkpoint | `Trainer.save`, `Trainer.load` |
| Replacement tokens (replaced token detection only) | The same global generator, so the same saved state covers it | `sample_tokens`, called from `ReplacedTokenDetector.losses` |

The second and third rows share one design idea, and it is the main one in this section: **a batch is a pure function of the step number.** Nothing carries over from one step to the next.

`training/pretrain.py`, method `batch` of class `Corpus`:

```python
        rng = np.random.default_rng([self.seed, split, step])
        first_doc, last_doc = self._doc_range(split)
```

`training/pretrain.py`, method `_prepare` of class `Trainer`:

```python
        ids, mask = self.corpus.batch(step, self.config.batch_size, split)
        generator = torch.Generator().manual_seed(
            (self.config.seed * 1_000_003 + split) * 1_000_003 + step
        )
```

Each call creates a new generator from three numbers: the seed, the split (0 for training, 1 for validation) and the step. With seed 0, training step 7 uses masking seed 7, and validation batch 7 uses 1,000,010, so the two splits do not share a stream.

The ordinary alternative is one generator created at the start and drawn from at every step. Then step 5,000 depends on having drawn steps 0 to 4,999 first, and a resumed run would have to restore that generator's exact position. Here, a run that resumes at step 5,000 just asks for batch 5,000.

The same design gives a fixed exam. `evaluate` always asks for validation batches 0 to 19 (`eval_batches: int = 20` in `TrainConfig`), so every evaluation sees the same texts with the same tokens hidden, and two validation numbers from different points in a run can be compared directly.

For the second pretraining method the exam is fixed in the same two ways, with one difference: the replacement tokens it writes into the hidden positions are drawn afresh at each evaluation, from the global generator. That adds a little noise to its validation numbers, and it means an evaluation uses up random numbers that the training steps after it would otherwise have drawn. Chapter 07 (section 8) measures the consequence.

Dropout is the exception, because it draws from PyTorch's global generator and has no step number to seed from. Its state is put in the checkpoint. The replacement tokens of the second method are drawn from that generator too (`sample_tokens` calls `torch.rand_like` with no generator of its own), so they depend on the same saved state.

`training/pretrain.py`, method `save` of class `Trainer`:

```python
            # Dropout draws from this. Without it a resumed run would drop
            # different units than the uninterrupted one.
            "torch_rng": torch.get_rng_state(),
            "cuda_rng": torch.cuda.get_rng_state_all() if self.device.type == "cuda" else None,
```

The other pieces of state from this chapter are saved in the same dictionary: the weights, the optimizer's averages (section 5), the scheduler's counter (section 6) and the scaler's factor (section 9).

The proof that all of it adds up is a test that trains twice.

`tests/test_pretrain.py`, function `test_resumed_run_matches_an_uninterrupted_one`:

```python
    assert second_half.step == straight.step == 30
    for (name, a), (_, b) in zip(
        straight.model.state_dict().items(), second_half.model.state_dict().items(), strict=True
    ):
        assert torch.equal(a, b), name
```

One trainer runs 30 steps without stopping. Another runs 13 steps, is thrown away, and a third is created from the checkpoint on disk and runs the remaining 17. `torch.equal` demands that every weight tensor is identical in every bit, not merely close. `test_batches_depend_only_on_the_step` covers the batch half alone. `tests/test_rtd.py` has a test of the same name that does the same for the second method, where the comparison also depends on the replacement tokens being drawn identically.

A checkpoint also records the seed, with the rest of the settings. A run that is resumed with a different seed would draw different batches from the first step on, so `load` refuses it (chapter 07, section 8).

Seeds are also fixed outside pretraining: the probe calls `torch.manual_seed(0)` before it builds its untrained comparison encoder, `linear_probe_accuracy` takes `seed: int = 0`, and `amazon_sample` in `training/data.py` draws its sample of reviews with `seed: int = 0`.

### 11.4 What goes wrong without it

- **A batch that depends on history:** the resumed run sees different data from the uninterrupted one. Both may be fine, but they are different runs, and a problem seen in one cannot be reproduced in the other.
- **No saved generator state for dropout:** the weights drift apart from the first step after the resume. The comment in `save` says exactly this, and the test above would fail.
- **A different exam every time:** validation numbers would wobble from the choice of texts alone, and a real improvement of half a point would be invisible.

The limits of the guarantee, so it is not overstated:

- Both tests run on a CPU. Whether a resumed run is bit for bit identical on an NVIDIA or Apple GPU has not been verified (GAP-002 in chapter 13).
- The same seed on different hardware, or with a different PyTorch version, is not expected to give identical weights, because the arithmetic is carried out in a different order. Nothing in the repository claims that it does.
- A fixed seed makes one run repeatable. It does not make its score representative. That is what the plan's three seeds are for.

## 12. Where the docs and the code differ

The settings the plan gives for pretraining match the code: AdamW, a peak learning rate of 5e-4, about 3,000 warmup steps and a batch of 128 (`PLAN.md`, section 5, against `TrainConfig`). The plan does not mention the weight decay of 0.01, the clipping limit of 1.0 or the dropout of 0.1. Those three exist only in the code.

> **Docs and code differ.** `PLAN.md` (section 3) says the training code must run on torch 2.14 and 2.15. `pyproject.toml` allows `torch>=2.14`, but `uv.lock` pins 2.15.0 and that is the only version the tests run against. Nothing in the repository has been run on 2.14.

> **Docs and code differ.** `PLAN.md` (gate G0) asks that a kill and resume "reproduces the loss curve". The code proves something stricter: `test_resumed_run_matches_an_uninterrupted_one` requires the final weights to be identical in every bit, for each of the two pretraining methods. That proof is on a CPU with a small model.

Observations, where nothing disagrees but the reader should know:

- The claim that half precision roughly doubles speed is a code comment. It has not been measured here.
- The reason mixed precision is limited to CUDA is given in the code only as "it pays on an NVIDIA GPU". Its behaviour on the Apple GPU is not verified.
- The hand written `attention` function applies dropout in any mode unless its caller passes a rate of 0 (section 7.4).
- The length that `clip_grad_norm_` measures is thrown away, so there is no record of how often clipping fires (section 10.4).

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-010 | Tensors and shapes: B, T and H | [Section 2](#2-tensors-and-shapes-con-010) |
| CON-011 | A loss, gradients, gradient descent and `backward()` | [Section 3](#3-a-loss-gradients-and-gradient-descent-con-011) |
| CON-012 | Cross entropy and the guessing loss of ln(16,000) = 9.68 | [Section 4](#4-cross-entropy-and-the-starting-loss-of-968-con-012) |
| CON-013 | AdamW, weight decay, and which parameters are decayed | [Section 5](#5-adamw-and-weight-decay-con-013) |
| CON-014 | Learning rate warmup and linear decay | [Section 6](#6-learning-rate-warmup-and-linear-decay-con-014) |
| CON-015 | Dropout, train mode and eval mode | [Section 7](#7-dropout-train-mode-and-eval-mode-con-015) |
| CON-016 | Batches, padding and masks | [Section 8](#8-batches-padding-and-masks-con-016) |
| CON-017 | Half precision on a GPU and the gradient scaler | [Section 9](#9-half-precision-on-a-gpu-and-the-gradient-scaler-con-017) |
| CON-018 | Gradient clipping | [Section 10](#10-gradient-clipping-con-018) |
| CON-019 | Seeds and determinism | [Section 11](#11-seeds-and-determinism-con-019) |

The full list of concepts across all chapters is in [14-concept-index.md](14-concept-index.md).

## Check your understanding

1. A run's log shows a loss of 9.66 at step 50 and 9.65 at step 3,000. What does the number tell you, and which test would you run first?
2. Someone changes `make_optimizer` so that every parameter gets a weight decay of 0.01. Which parameters are newly affected, and why is that a bad idea for the normalisation layers?
3. A run was started with `--steps 100000` and stopped at step 40,000. It is restarted with `--steps 60000` to finish sooner. What happens, and why is the code written that way?
4. On a Colab GPU, what would go wrong if the line `self.scaler.unscale_(self.optimizer)` were deleted from `train_step`? What would deleting it change on a Mac?
5. The probe encodes the same review twice from the same checkpoint and gets two different vectors. Name the most likely cause and the line that normally prevents it.
6. Why can a resumed run ask for "batch 5,000" without replaying steps 0 to 4,999, and what part of the randomness cannot be handled that way?

<details>
<summary>Answers</summary>

1. 9.68 is ln(16,000), the loss of guessing evenly over the vocabulary (section 4.1). A loss still at 9.65 after 3,000 steps means nothing is being learned. Run `test_model_can_memorise_one_batch` and `test_gradients_reach_every_parameter` first: if the model cannot memorise one batch, something between the loss and the weights is broken (section 3.4).
2. The parameters with one axis: every bias, every normalisation scale and shift, and the vocabulary bias in the head, 49 tensors and 30,720 numbers on the default model (section 5.3). A normalisation scale starts at 1 and multiplies its input, so pulling it towards zero steadily turns the layer's output down. The comment in `make_optimizer` in `training/pretrain.py` says decay makes no sense for biases or normalisation scales.
3. It refuses to start: `Trainer.load` raises `ValueError` with "checkpoint was planned for 100000 steps, not 60000; the learning rate schedule depends on it" (section 6.3). The learning rate at each step is computed from the total, so changing the total would make the rate jump. `test_checkpoint_refuses_a_different_schedule` proves it. The same method refuses a changed warmup, batch size or seed as well, each by name.
4. On CUDA the gradients would still be multiplied by the scaler's factor (65,536 at the start) when `clip_grad_norm_` measures them, so their length would nearly always exceed 1.0 and clipping would fire at every step (section 10.3). On a Mac nothing changes: the scaler is created with `enabled=False` there and `unscale_` already does nothing (section 9.3).
5. The encoder is in train mode, so dropout zeroes a different tenth of the values on each pass. `load_encoder` in `training/probe.py` returns `encoder.to(device).eval()`, which switches dropout off (section 7.3).
6. Because `Corpus.batch` and `Trainer._prepare` build a fresh generator from the seed, the split and the step number, so a batch and its hidden tokens depend on nothing that came before (section 11.3). Dropout is the exception: it draws from PyTorch's global generator, so that generator's state is saved in the checkpoint as `torch_rng` and restored on load. In the second pretraining method the replacement tokens are drawn from the same generator and are covered by the same saved state.

</details>
