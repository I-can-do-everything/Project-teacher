# 14. Concept index

What you will learn:

- The order to learn the concepts in, and what each level needs before it
- Where every concept is taught, by id
- What every abbreviation in the chapters stands for
- What existing chapters will gain once more is built and measured

Bugs (`BUG-nnn`) and gaps (`GAP-nnn`) are listed in [chapter 13](13-bugs-and-known-gaps.md).

---

## 1. The learning path

Each level builds on the ones named under "Needs first". Inside a level, the concepts are listed in the order to read them, which is the order the chapter teaches them and not always the order of their ids.

### Level 1: what is being built and why

Chapter: [01. The big picture](01-the-big-picture.md).

Needs first: Nothing.

| ID | Concept | Where |
|---|---|---|
| CON-001 | What profiling a text dataset means and who needs it | [01, section 2](01-the-big-picture.md#2-what-profiling-a-text-dataset-means-and-who-needs-it-con-001) |
| CON-002 | Training everything from scratch | [01, section 3](01-the-big-picture.md#3-training-everything-from-scratch-con-002) |
| CON-003 | Baseline first | [01, section 4](01-the-big-picture.md#4-baseline-first-con-003) |

### Level 2: text as numbers, and the simplest model that learns

Chapter: [02. Text as data and the baseline models](02-text-as-data-and-the-baseline-models.md).

Needs first: Level 1. Nothing else. Read this before the neural network chapters: a linear model trained on labelled text is the simplest case of everything they explain.

| ID | Concept | Where |
|---|---|---|
| CON-070 | Words and word pairs | [02, section 2](02-text-as-data-and-the-baseline-models.md#2-words-and-word-pairs-con-070) |
| CON-071 | TF-IDF: how characteristic a term is | [02, section 3](02-text-as-data-and-the-baseline-models.md#3-tf-idf-how-characteristic-a-term-is-con-071) |
| CON-072 | Sparse rows and the weighted sum | [02, section 4](02-text-as-data-and-the-baseline-models.md#4-sparse-rows-and-the-weighted-sum-con-072) |
| CON-073 | Sentiment: one answer out of three | [02, section 5](02-text-as-data-and-the-baseline-models.md#5-sentiment-one-answer-out-of-three-con-073) |
| CON-074 | Emotion: seven yes or no answers | [02, section 6](02-text-as-data-and-the-baseline-models.md#6-emotion-seven-yes-or-no-answers-con-074) |
| CON-075 | Four splits, four jobs | [02, section 7](02-text-as-data-and-the-baseline-models.md#7-four-splits-four-jobs-con-075) |
| CON-076 | The scores, and how to read them | [02, section 8](02-text-as-data-and-the-baseline-models.md#8-the-scores-and-how-to-read-them-con-076) |
| CON-077 | One small vector per text | [02, section 9](02-text-as-data-and-the-baseline-models.md#9-one-small-vector-per-text-con-077) |
| CON-078 | Storing a model as plain arrays | [02, section 10](02-text-as-data-and-the-baseline-models.md#10-storing-a-model-as-plain-arrays-con-078) |

### Level 3: the tool itself

Chapter: [03. The profiler](03-the-profiler.md).

Needs first: Level 2, mainly TF-IDF rows (CON-071, CON-072). It does not need any of the neural network levels.

| ID | Concept | Where |
|---|---|---|
| CON-080 | One file, two passes | [03, section 1](03-the-profiler.md#1-one-file-two-passes-con-080) |
| CON-081 | Reading files that were not made for you | [03, section 2](03-the-profiler.md#2-reading-files-that-were-not-made-for-you-con-081) |
| CON-082 | A cell that runs as a formula | [03, section 3](03-the-profiler.md#3-a-cell-that-runs-as-a-formula-con-082) |
| CON-083 | Quality flags as bits | [03, section 4](03-the-profiler.md#4-quality-flags-as-bits-con-083) |
| CON-084 | Keywords | [03, section 5](03-the-profiler.md#5-keywords-con-084) |
| CON-085 | Themes: grouping rows by their content words | [03, section 6](03-the-profiler.md#6-themes-grouping-rows-by-their-content-words-con-085) |
| CON-086 | A fair sample from a file of unknown length | [03, section 7](03-the-profiler.md#7-a-fair-sample-from-a-file-of-unknown-length-con-086) |
| CON-087 | The report, and text that must never become markup | [03, section 8](03-the-profiler.md#8-the-report-and-text-that-must-never-become-markup-con-087) |
| CON-088 | The command line | [03, section 9](03-the-profiler.md#9-the-command-line-con-088) |

### Level 4: how a neural network learns

Chapter: [04. Neural network foundations](04-neural-network-foundations.md).

Needs first: Levels 1 and 2. Python and a little linear algebra (what a vector and a matrix are).

| ID | Concept | Where |
|---|---|---|
| CON-010 | Tensors and shapes | [04, section 2](04-neural-network-foundations.md#2-tensors-and-shapes-con-010) |
| CON-011 | A loss, gradients and gradient descent | [04, section 3](04-neural-network-foundations.md#3-a-loss-gradients-and-gradient-descent-con-011) |
| CON-012 | Cross entropy and the starting loss of 9.68 | [04, section 4](04-neural-network-foundations.md#4-cross-entropy-and-the-starting-loss-of-968-con-012) |
| CON-013 | AdamW and weight decay | [04, section 5](04-neural-network-foundations.md#5-adamw-and-weight-decay-con-013) |
| CON-014 | Learning rate warmup and linear decay | [04, section 6](04-neural-network-foundations.md#6-learning-rate-warmup-and-linear-decay-con-014) |
| CON-015 | Dropout, train mode and eval mode | [04, section 7](04-neural-network-foundations.md#7-dropout-train-mode-and-eval-mode-con-015) |
| CON-016 | Batches, padding and masks | [04, section 8](04-neural-network-foundations.md#8-batches-padding-and-masks-con-016) |
| CON-017 | Half precision on a GPU and the gradient scaler | [04, section 9](04-neural-network-foundations.md#9-half-precision-on-a-gpu-and-the-gradient-scaler-con-017) |
| CON-018 | Gradient clipping | [04, section 10](04-neural-network-foundations.md#10-gradient-clipping-con-018) |
| CON-019 | Seeds and determinism | [04, section 11](04-neural-network-foundations.md#11-seeds-and-determinism-con-019) |

### Level 5: turning text into token ids

Chapter: [05. The tokenizer](05-the-tokenizer.md).

Needs first: Level 1. It does not need the level before it, so the two can be swapped.

| ID | Concept | Where |
|---|---|---|
| CON-020 | Subword tokenization | [05, section 2](05-the-tokenizer.md#2-subword-tokenization-con-020) |
| CON-023 | Normalisation and word splitting | [05, section 3](05-the-tokenizer.md#3-normalisation-and-word-splitting-con-023) |
| CON-021 | Byte pair encoding: how merges are learned | [05, section 4](05-the-tokenizer.md#4-byte-pair-encoding-how-merges-are-learned-con-021) |
| CON-025 | The alphabet cap and [UNK] | [05, section 5](05-the-tokenizer.md#5-the-alphabet-cap-and-unk-con-025) |
| CON-022 | The fast trainer | [05, section 6](05-the-tokenizer.md#6-the-fast-trainer-con-022) |
| CON-024 | Special tokens and their fixed ids | [05, section 7](05-the-tokenizer.md#7-special-tokens-and-their-fixed-ids-con-024) |
| CON-026 | Encoding | [05, section 8](05-the-tokenizer.md#8-encoding-con-026) |

### Level 6: the transformer encoder

Chapter: [06. The transformer encoder](06-the-transformer-encoder.md).

Needs first: Levels 4 and 5. From level 4 mainly tensors and shapes (CON-010), dropout (CON-015) and padding and masks (CON-016). From level 5 the special tokens (CON-024).

| ID | Concept | Where |
|---|---|---|
| CON-030 | Token and position embeddings | [06, section 2](06-the-transformer-encoder.md#2-token-and-position-embeddings-con-030) |
| CON-031 | The narrow embedding table projected up to the hidden size | [06, section 3](06-the-transformer-encoder.md#3-the-narrow-embedding-table-projected-up-to-the-hidden-size-con-031) |
| CON-032 | Scaled dot product attention: queries, keys, values, the scaling, the softmax | [06, section 4](06-the-transformer-encoder.md#4-scaled-dot-product-attention-queries-keys-values-the-scaling-the-softmax-con-032) |
| CON-033 | Several attention heads | [06, section 5](06-the-transformer-encoder.md#5-several-attention-heads-con-033) |
| CON-034 | The attention mask: padding, the finite large negative number, the all padding row | [06, section 6](06-the-transformer-encoder.md#6-the-attention-mask-padding-the-finite-large-negative-number-the-all-padding-row-con-034) |
| CON-035 | Residual connections | [06, section 7](06-the-transformer-encoder.md#7-residual-connections-con-035) |
| CON-036 | Layer normalisation and why it comes before each sub-layer here | [06, section 8](06-the-transformer-encoder.md#8-layer-normalisation-and-why-it-comes-before-each-sub-layer-here-con-036) |
| CON-037 | The feed forward network and GELU | [06, section 9](06-the-transformer-encoder.md#9-the-feed-forward-network-and-gelu-con-037) |
| CON-038 | Mean pooling: one vector per text | [06, section 10](06-the-transformer-encoder.md#10-mean-pooling-one-vector-per-text-con-038) |
| CON-039 | The masked token head and sharing the embedding table (weight tying) | [06, section 11](06-the-transformer-encoder.md#11-the-masked-token-head-and-sharing-the-embedding-table-weight-tying-con-039) |

### Level 7: pretraining

Chapter: [07. Pretraining](07-pretraining.md).

Needs first: Levels 4, 5 and 6. All of level 4 is used here: this is where the loss, the optimizer, the schedule and the seeds come together. CON-040 to CON-049 are the masked language model and everything around a long run. CON-060 to CON-064 are the second method, replaced token detection, and need the first ten.

| ID | Concept | Where |
|---|---|---|
| CON-040 | Self supervised learning and the masked language model | [07, section 1](07-pretraining.md#1-self-supervised-learning-and-the-masked-language-model-con-040) |
| CON-041 | Datasets pinned to exact revisions | [07, section 2](07-pretraining.md#2-datasets-pinned-to-exact-revisions-con-041) |
| CON-042 | Leakage, fingerprints and dropped repeats | [07, section 3](07-pretraining.md#3-leakage-fingerprints-and-dropped-repeats-con-042) |
| CON-043 | The corpus on disk | [07, section 4](07-pretraining.md#4-the-corpus-on-disk-con-043) |
| CON-044 | Batches that depend only on the step number | [07, section 5](07-pretraining.md#5-batches-that-depend-only-on-the-step-number-con-044) |
| CON-045 | Masking | [07, section 6](07-pretraining.md#6-masking-con-045) |
| CON-046 | Vocabulary logits only at the masked positions | [07, section 7](07-pretraining.md#7-vocabulary-logits-only-at-the-masked-positions-con-046) |
| CON-047 | Checkpoints and exact resume | [07, section 8](07-pretraining.md#8-checkpoints-and-exact-resume-con-047) |
| CON-048 | Measuring speed and sizing the schedule | [07, section 9](07-pretraining.md#9-measuring-speed-and-sizing-the-schedule-con-048) |
| CON-049 | The linear probe and the untrained baseline | [07, section 10](07-pretraining.md#10-the-linear-probe-and-the-untrained-baseline-con-049) |
| CON-060 | Replaced token detection: a generator and a discriminator | [07, section 11](07-pretraining.md#11-replaced-token-detection-a-generator-and-a-discriminator-con-060) |
| CON-061 | Sampling the generator's guesses | [07, section 12](07-pretraining.md#12-sampling-the-generators-guesses-con-061) |
| CON-062 | What counts as replaced, and keeping the two losses apart | [07, section 13](07-pretraining.md#13-what-counts-as-replaced-and-keeping-the-two-losses-apart-con-062) |
| CON-063 | Measuring a detector: precision, recall and F1 | [07, section 14](07-pretraining.md#14-measuring-a-detector-precision-recall-and-f1-con-063) |
| CON-064 | Why the detector tests use grouped tokens | [07, section 15](07-pretraining.md#15-why-the-detector-tests-use-grouped-tokens-con-064) |

### Level 8: one encoder for the tool's jobs

Chapter: [08. Joint training and the hybrid](08-joint-training-and-the-hybrid.md).

Needs first: Level 7 (where the encoder's starting weights come from), Level 6 (mean pooling, CON-038) and from level 2 the two heads, the splits and macro F1 (CON-073 to CON-076). Dropout (CON-015) is what the contrastive loss is built on.

| ID | Concept | Where |
|---|---|---|
| CON-090 | One encoder, three jobs at once | [08, section 2](08-joint-training-and-the-hybrid.md#2-one-encoder-three-jobs-at-once-con-090) |
| CON-091 | The contrastive loss | [08, section 3](08-joint-training-and-the-hybrid.md#3-the-contrastive-loss-con-091) |
| CON-092 | Balanced batches, and keeping the best weights | [08, section 4](08-joint-training-and-the-hybrid.md#4-balanced-batches-and-keeping-the-best-weights-con-092) |
| CON-093 | The hybrid: blending two models | [08, section 5](08-joint-training-and-the-hybrid.md#5-the-hybrid-blending-two-models-con-093) |
| CON-094 | What is and is not known | [08, section 6](08-joint-training-and-the-hybrid.md#6-what-is-and-is-not-known-con-094) |

### Level 9: from a checkpoint to something the tool can run

Chapter: [10. Export and the runtime](10-export-and-the-runtime.md).

Needs first: Level 8, the two attention paths from level 6 (CON-032), and padding (CON-016). Storing a model as plain arrays (CON-078) is the same idea for the baseline.

| ID | Concept | Where |
|---|---|---|
| CON-100 | ONNX: a model as a file of plain operations | [10, section 2](10-export-and-the-runtime.md#2-onnx-a-model-as-a-file-of-plain-operations-con-100) |
| CON-101 | Quantisation, and a gate in front of it | [10, section 3](10-export-and-the-runtime.md#3-quantisation-and-a-gate-in-front-of-it-con-101) |
| CON-102 | A manifest, and refusing files that do not match | [10, section 4](10-export-and-the-runtime.md#4-a-manifest-and-refusing-files-that-do-not-match-con-102) |
| CON-103 | Running it, and falling back when it cannot run | [10, section 5](10-export-and-the-runtime.md#5-running-it-and-falling-back-when-it-cannot-run-con-103) |
| CON-104 | Batching by length, and what speed was measured | [10, section 6](10-export-and-the-runtime.md#6-batching-by-length-and-what-speed-was-measured-con-104) |

### Level 10: the tool on the open internet

Chapter: [11. The web demo](11-the-web-demo.md).

Needs first: Level 3 only. Escaping (CON-087) and the split between user mistakes and bugs (CON-088) are both extended here. None of the neural network levels are needed, so this can be read straight after chapter 03.

| ID | Concept | Where |
|---|---|---|
| CON-110 | A job, not a long request | [11, section 2](11-the-web-demo.md#2-a-job-not-a-long-request-con-110) |
| CON-111 | One worker and a short queue | [11, section 3](11-the-web-demo.md#3-one-worker-and-a-short-queue-con-111) |
| CON-112 | Limits a sender cannot talk their way past | [11, section 4](11-the-web-demo.md#4-limits-a-sender-cannot-talk-their-way-past-con-112) |
| CON-113 | Keeping nothing | [11, section 5](11-the-web-demo.md#5-keeping-nothing-con-113) |
| CON-114 | Telling the browser to distrust the report | [11, section 6](11-the-web-demo.md#6-telling-the-browser-to-distrust-the-report-con-114) |
| CON-115 | A container, and a free host | [11, section 7](11-the-web-demo.md#7-a-container-and-a-free-host-con-115) |

### Level 11: trusting the numbers

Chapter: [09. Benchmarks and calibration](09-benchmarks-and-calibration.md).

Needs first: Level 2 only, for what exists today: the baseline's features (CON-071), softmax (CON-073), the calibration split (CON-075) and the scores (CON-076). It can be read straight after chapter 02. The rows the tables will gain come from Level 8 (CON-094).

| ID | Concept | Where |
|---|---|---|
| CON-120 | One source for every published number | [09, section 2](09-benchmarks-and-calibration.md#2-one-source-for-every-published-number-con-120) |
| CON-121 | Behaviour checks | [09, section 3](09-benchmarks-and-calibration.md#3-behaviour-checks-con-121) |
| CON-122 | What the baseline got | [09, section 4](09-benchmarks-and-calibration.md#4-what-the-baseline-got-con-122) |
| CON-123 | Pinning down what a model does today | [09, section 5](09-benchmarks-and-calibration.md#5-pinning-down-what-a-model-does-today-con-123) |
| CON-124 | Calibration: can a confidence be believed? | [09, section 6](09-benchmarks-and-calibration.md#6-calibration-can-a-confidence-be-believed-con-124) |
| CON-125 | One number that corrects it: temperature | [09, section 7](09-benchmarks-and-calibration.md#7-one-number-that-corrects-it-temperature-con-125) |
| CON-126 | Marking rows for a person to look at | [09, section 8](09-benchmarks-and-calibration.md#8-marking-rows-for-a-person-to-look-at-con-126) |

### Alongside: the tools the project is built with

Chapter: [12. Tech stack and working rules](12-tech-stack-and-working-rules.md).

Needs first: Level 1. Read it whenever you want to run something; nothing else depends on it.

| ID | Concept | Where |
|---|---|---|
| CON-050 | uv, pyproject.toml and the lock file with hashes | [12, section 1](12-tech-stack-and-working-rules.md#1-uv-pyprojecttoml-and-the-lock-file-with-hashes-con-050) |
| CON-051 | Supply chain care | [12, section 2](12-tech-stack-and-working-rules.md#2-supply-chain-care-con-051) |
| CON-052 | The src layout and dependency groups | [12, section 3](12-tech-stack-and-working-rules.md#3-the-src-layout-and-dependency-groups-con-052) |
| CON-053 | Continuous integration | [12, section 4](12-tech-stack-and-working-rules.md#4-continuous-integration-con-053) |
| CON-054 | ruff, mypy in strict mode and pytest | [12, section 5](12-tech-stack-and-working-rules.md#5-ruff-mypy-in-strict-mode-and-pytest-con-054) |

## 2. Still to come

Every chapter now has text. What is still to be added to existing chapters, once it is built or measured:

| Chapter | What it will gain | Waits for |
|---|---|---|
| 08 | Real scores for the encoder and the hybrid, in place of the smoke run | The joint training runs |
| 09 | Results over several seeds, the behaviour checks and calibration on the encoder blend | The same runs |
| 10 | The gate's decision on a real model, and speed on longer texts | The export of the winning model |
| 11 | The hosted demo and what the free host can carry | Deployment |

## 3. Every concept by id

| ID | Concept | Where |
|---|---|---|
| CON-001 | What profiling a text dataset means and who needs it | [01, section 2](01-the-big-picture.md#2-what-profiling-a-text-dataset-means-and-who-needs-it-con-001) |
| CON-002 | Training everything from scratch | [01, section 3](01-the-big-picture.md#3-training-everything-from-scratch-con-002) |
| CON-003 | Baseline first | [01, section 4](01-the-big-picture.md#4-baseline-first-con-003) |
| CON-010 | Tensors and shapes | [04, section 2](04-neural-network-foundations.md#2-tensors-and-shapes-con-010) |
| CON-011 | A loss, gradients and gradient descent | [04, section 3](04-neural-network-foundations.md#3-a-loss-gradients-and-gradient-descent-con-011) |
| CON-012 | Cross entropy and the starting loss of 9.68 | [04, section 4](04-neural-network-foundations.md#4-cross-entropy-and-the-starting-loss-of-968-con-012) |
| CON-013 | AdamW and weight decay | [04, section 5](04-neural-network-foundations.md#5-adamw-and-weight-decay-con-013) |
| CON-014 | Learning rate warmup and linear decay | [04, section 6](04-neural-network-foundations.md#6-learning-rate-warmup-and-linear-decay-con-014) |
| CON-015 | Dropout, train mode and eval mode | [04, section 7](04-neural-network-foundations.md#7-dropout-train-mode-and-eval-mode-con-015) |
| CON-016 | Batches, padding and masks | [04, section 8](04-neural-network-foundations.md#8-batches-padding-and-masks-con-016) |
| CON-017 | Half precision on a GPU and the gradient scaler | [04, section 9](04-neural-network-foundations.md#9-half-precision-on-a-gpu-and-the-gradient-scaler-con-017) |
| CON-018 | Gradient clipping | [04, section 10](04-neural-network-foundations.md#10-gradient-clipping-con-018) |
| CON-019 | Seeds and determinism | [04, section 11](04-neural-network-foundations.md#11-seeds-and-determinism-con-019) |
| CON-020 | Subword tokenization | [05, section 2](05-the-tokenizer.md#2-subword-tokenization-con-020) |
| CON-021 | Byte pair encoding: how merges are learned | [05, section 4](05-the-tokenizer.md#4-byte-pair-encoding-how-merges-are-learned-con-021) |
| CON-022 | The fast trainer | [05, section 6](05-the-tokenizer.md#6-the-fast-trainer-con-022) |
| CON-023 | Normalisation and word splitting | [05, section 3](05-the-tokenizer.md#3-normalisation-and-word-splitting-con-023) |
| CON-024 | Special tokens and their fixed ids | [05, section 7](05-the-tokenizer.md#7-special-tokens-and-their-fixed-ids-con-024) |
| CON-025 | The alphabet cap and [UNK] | [05, section 5](05-the-tokenizer.md#5-the-alphabet-cap-and-unk-con-025) |
| CON-026 | Encoding | [05, section 8](05-the-tokenizer.md#8-encoding-con-026) |
| CON-030 | Token and position embeddings | [06, section 2](06-the-transformer-encoder.md#2-token-and-position-embeddings-con-030) |
| CON-031 | The narrow embedding table projected up to the hidden size | [06, section 3](06-the-transformer-encoder.md#3-the-narrow-embedding-table-projected-up-to-the-hidden-size-con-031) |
| CON-032 | Scaled dot product attention: queries, keys, values, the scaling, the softmax | [06, section 4](06-the-transformer-encoder.md#4-scaled-dot-product-attention-queries-keys-values-the-scaling-the-softmax-con-032) |
| CON-033 | Several attention heads | [06, section 5](06-the-transformer-encoder.md#5-several-attention-heads-con-033) |
| CON-034 | The attention mask: padding, the finite large negative number, the all padding row | [06, section 6](06-the-transformer-encoder.md#6-the-attention-mask-padding-the-finite-large-negative-number-the-all-padding-row-con-034) |
| CON-035 | Residual connections | [06, section 7](06-the-transformer-encoder.md#7-residual-connections-con-035) |
| CON-036 | Layer normalisation and why it comes before each sub-layer here | [06, section 8](06-the-transformer-encoder.md#8-layer-normalisation-and-why-it-comes-before-each-sub-layer-here-con-036) |
| CON-037 | The feed forward network and GELU | [06, section 9](06-the-transformer-encoder.md#9-the-feed-forward-network-and-gelu-con-037) |
| CON-038 | Mean pooling: one vector per text | [06, section 10](06-the-transformer-encoder.md#10-mean-pooling-one-vector-per-text-con-038) |
| CON-039 | The masked token head and sharing the embedding table (weight tying) | [06, section 11](06-the-transformer-encoder.md#11-the-masked-token-head-and-sharing-the-embedding-table-weight-tying-con-039) |
| CON-040 | Self supervised learning and the masked language model | [07, section 1](07-pretraining.md#1-self-supervised-learning-and-the-masked-language-model-con-040) |
| CON-041 | Datasets pinned to exact revisions | [07, section 2](07-pretraining.md#2-datasets-pinned-to-exact-revisions-con-041) |
| CON-042 | Leakage, fingerprints and dropped repeats | [07, section 3](07-pretraining.md#3-leakage-fingerprints-and-dropped-repeats-con-042) |
| CON-043 | The corpus on disk | [07, section 4](07-pretraining.md#4-the-corpus-on-disk-con-043) |
| CON-044 | Batches that depend only on the step number | [07, section 5](07-pretraining.md#5-batches-that-depend-only-on-the-step-number-con-044) |
| CON-045 | Masking | [07, section 6](07-pretraining.md#6-masking-con-045) |
| CON-046 | Vocabulary logits only at the masked positions | [07, section 7](07-pretraining.md#7-vocabulary-logits-only-at-the-masked-positions-con-046) |
| CON-047 | Checkpoints and exact resume | [07, section 8](07-pretraining.md#8-checkpoints-and-exact-resume-con-047) |
| CON-048 | Measuring speed and sizing the schedule | [07, section 9](07-pretraining.md#9-measuring-speed-and-sizing-the-schedule-con-048) |
| CON-049 | The linear probe and the untrained baseline | [07, section 10](07-pretraining.md#10-the-linear-probe-and-the-untrained-baseline-con-049) |
| CON-050 | uv, pyproject.toml and the lock file with hashes | [12, section 1](12-tech-stack-and-working-rules.md#1-uv-pyprojecttoml-and-the-lock-file-with-hashes-con-050) |
| CON-051 | Supply chain care | [12, section 2](12-tech-stack-and-working-rules.md#2-supply-chain-care-con-051) |
| CON-052 | The src layout and dependency groups | [12, section 3](12-tech-stack-and-working-rules.md#3-the-src-layout-and-dependency-groups-con-052) |
| CON-053 | Continuous integration | [12, section 4](12-tech-stack-and-working-rules.md#4-continuous-integration-con-053) |
| CON-054 | ruff, mypy in strict mode and pytest | [12, section 5](12-tech-stack-and-working-rules.md#5-ruff-mypy-in-strict-mode-and-pytest-con-054) |
| CON-060 | Replaced token detection: a generator and a discriminator | [07, section 11](07-pretraining.md#11-replaced-token-detection-a-generator-and-a-discriminator-con-060) |
| CON-061 | Sampling the generator's guesses | [07, section 12](07-pretraining.md#12-sampling-the-generators-guesses-con-061) |
| CON-062 | What counts as replaced, and keeping the two losses apart | [07, section 13](07-pretraining.md#13-what-counts-as-replaced-and-keeping-the-two-losses-apart-con-062) |
| CON-063 | Measuring a detector: precision, recall and F1 | [07, section 14](07-pretraining.md#14-measuring-a-detector-precision-recall-and-f1-con-063) |
| CON-064 | Why the detector tests use grouped tokens | [07, section 15](07-pretraining.md#15-why-the-detector-tests-use-grouped-tokens-con-064) |
| CON-070 | Words and word pairs | [02, section 2](02-text-as-data-and-the-baseline-models.md#2-words-and-word-pairs-con-070) |
| CON-071 | TF-IDF: how characteristic a term is | [02, section 3](02-text-as-data-and-the-baseline-models.md#3-tf-idf-how-characteristic-a-term-is-con-071) |
| CON-072 | Sparse rows and the weighted sum | [02, section 4](02-text-as-data-and-the-baseline-models.md#4-sparse-rows-and-the-weighted-sum-con-072) |
| CON-073 | Sentiment: one answer out of three | [02, section 5](02-text-as-data-and-the-baseline-models.md#5-sentiment-one-answer-out-of-three-con-073) |
| CON-074 | Emotion: seven yes or no answers | [02, section 6](02-text-as-data-and-the-baseline-models.md#6-emotion-seven-yes-or-no-answers-con-074) |
| CON-075 | Four splits, four jobs | [02, section 7](02-text-as-data-and-the-baseline-models.md#7-four-splits-four-jobs-con-075) |
| CON-076 | The scores, and how to read them | [02, section 8](02-text-as-data-and-the-baseline-models.md#8-the-scores-and-how-to-read-them-con-076) |
| CON-077 | One small vector per text | [02, section 9](02-text-as-data-and-the-baseline-models.md#9-one-small-vector-per-text-con-077) |
| CON-078 | Storing a model as plain arrays | [02, section 10](02-text-as-data-and-the-baseline-models.md#10-storing-a-model-as-plain-arrays-con-078) |
| CON-080 | One file, two passes | [03, section 1](03-the-profiler.md#1-one-file-two-passes-con-080) |
| CON-081 | Reading files that were not made for you | [03, section 2](03-the-profiler.md#2-reading-files-that-were-not-made-for-you-con-081) |
| CON-082 | A cell that runs as a formula | [03, section 3](03-the-profiler.md#3-a-cell-that-runs-as-a-formula-con-082) |
| CON-083 | Quality flags as bits | [03, section 4](03-the-profiler.md#4-quality-flags-as-bits-con-083) |
| CON-084 | Keywords | [03, section 5](03-the-profiler.md#5-keywords-con-084) |
| CON-085 | Themes: grouping rows by their content words | [03, section 6](03-the-profiler.md#6-themes-grouping-rows-by-their-content-words-con-085) |
| CON-086 | A fair sample from a file of unknown length | [03, section 7](03-the-profiler.md#7-a-fair-sample-from-a-file-of-unknown-length-con-086) |
| CON-087 | The report, and text that must never become markup | [03, section 8](03-the-profiler.md#8-the-report-and-text-that-must-never-become-markup-con-087) |
| CON-088 | The command line | [03, section 9](03-the-profiler.md#9-the-command-line-con-088) |
| CON-090 | One encoder, three jobs at once | [08, section 2](08-joint-training-and-the-hybrid.md#2-one-encoder-three-jobs-at-once-con-090) |
| CON-091 | The contrastive loss | [08, section 3](08-joint-training-and-the-hybrid.md#3-the-contrastive-loss-con-091) |
| CON-092 | Balanced batches, and keeping the best weights | [08, section 4](08-joint-training-and-the-hybrid.md#4-balanced-batches-and-keeping-the-best-weights-con-092) |
| CON-093 | The hybrid: blending two models | [08, section 5](08-joint-training-and-the-hybrid.md#5-the-hybrid-blending-two-models-con-093) |
| CON-094 | What is and is not known | [08, section 6](08-joint-training-and-the-hybrid.md#6-what-is-and-is-not-known-con-094) |
| CON-100 | ONNX: a model as a file of plain operations | [10, section 2](10-export-and-the-runtime.md#2-onnx-a-model-as-a-file-of-plain-operations-con-100) |
| CON-101 | Quantisation, and a gate in front of it | [10, section 3](10-export-and-the-runtime.md#3-quantisation-and-a-gate-in-front-of-it-con-101) |
| CON-102 | A manifest, and refusing files that do not match | [10, section 4](10-export-and-the-runtime.md#4-a-manifest-and-refusing-files-that-do-not-match-con-102) |
| CON-103 | Running it, and falling back when it cannot run | [10, section 5](10-export-and-the-runtime.md#5-running-it-and-falling-back-when-it-cannot-run-con-103) |
| CON-104 | Batching by length, and what speed was measured | [10, section 6](10-export-and-the-runtime.md#6-batching-by-length-and-what-speed-was-measured-con-104) |
| CON-110 | A job, not a long request | [11, section 2](11-the-web-demo.md#2-a-job-not-a-long-request-con-110) |
| CON-111 | One worker and a short queue | [11, section 3](11-the-web-demo.md#3-one-worker-and-a-short-queue-con-111) |
| CON-112 | Limits a sender cannot talk their way past | [11, section 4](11-the-web-demo.md#4-limits-a-sender-cannot-talk-their-way-past-con-112) |
| CON-113 | Keeping nothing | [11, section 5](11-the-web-demo.md#5-keeping-nothing-con-113) |
| CON-114 | Telling the browser to distrust the report | [11, section 6](11-the-web-demo.md#6-telling-the-browser-to-distrust-the-report-con-114) |
| CON-115 | A container, and a free host | [11, section 7](11-the-web-demo.md#7-a-container-and-a-free-host-con-115) |
| CON-120 | One source for every published number | [09, section 2](09-benchmarks-and-calibration.md#2-one-source-for-every-published-number-con-120) |
| CON-121 | Behaviour checks | [09, section 3](09-benchmarks-and-calibration.md#3-behaviour-checks-con-121) |
| CON-122 | What the baseline got | [09, section 4](09-benchmarks-and-calibration.md#4-what-the-baseline-got-con-122) |
| CON-123 | Pinning down what a model does today | [09, section 5](09-benchmarks-and-calibration.md#5-pinning-down-what-a-model-does-today-con-123) |
| CON-124 | Calibration: can a confidence be believed? | [09, section 6](09-benchmarks-and-calibration.md#6-calibration-can-a-confidence-be-believed-con-124) |
| CON-125 | One number that corrects it: temperature | [09, section 7](09-benchmarks-and-calibration.md#7-one-number-that-corrects-it-temperature-con-125) |
| CON-126 | Marking rows for a person to look at | [09, section 8](09-benchmarks-and-calibration.md#8-marking-rows-for-a-person-to-look-at-con-126) |

## 4. Glossary

| Term | Meaning |
|---|---|
| AdamW | The optimizer used for pretraining: Adam with weight decay applied separately from the gradient. [Chapter 04](04-neural-network-foundations.md), CON-013 |
| B, T, H | Batch size, number of tokens in the longest text of the batch, hidden size. The shape letters used in `training/encoder.py`. [Chapter 04](04-neural-network-foundations.md), CON-010 |
| BPE | Byte pair encoding, the method the tokenizer uses to split words into pieces. [Chapter 05](05-the-tokenizer.md), CON-021 |
| Calibration | Whether a model's stated confidence matches how often it is right. [Chapter 09](09-benchmarks-and-calibration.md), CON-124 |
| ECE | Expected calibration error: the average gap between confidence and accuracy. [Chapter 09](09-benchmarks-and-calibration.md), CON-124 |
| CI | Continuous integration: the checks that run on every push. [Chapter 12](12-tech-stack-and-working-rules.md), CON-053 |
| `[CLS]` | The token put at the start of every text. Id 2. [Chapter 05](05-the-tokenizer.md), CON-024 |
| CPU, GPU | The general processor and the graphics processor. Training is much faster on a GPU |
| CSP | Content security policy: a response header telling the browser what a page may load and do. [Chapter 11](11-the-web-demo.md), CON-114 |
| CUDA | The software layer PyTorch uses to run on NVIDIA GPUs, such as the T4 on Colab |
| GELU | The activation function inside the feed forward network. [Chapter 06](06-the-transformer-encoder.md), CON-037 |
| Hybrid | The blend of the encoder's and the baseline's probabilities. [Chapter 08](08-joint-training-and-the-hybrid.md), CON-093 |
| `[MASK]` | The token that stands in for a hidden token during pretraining. Id 4. [Chapter 07](07-pretraining.md), CON-045 |
| Minimal pair | Two sentences that differ in exactly one thing, used to test what a model reacts to. [Chapter 09](09-benchmarks-and-calibration.md), CON-121 |
| MLM | Masked language model: pretraining by hiding tokens and predicting them. [Chapter 07](07-pretraining.md), CON-040 |
| MPS | The software layer PyTorch uses to run on Apple GPUs. Not used on the owner's Mac: BUG-009 in [chapter 13](13-bugs-and-known-gaps.md) |
| NFKC | A Unicode normalisation form that folds look alike characters (full width letters, for example) into their ordinary form. [Chapter 05](05-the-tokenizer.md), CON-023 |
| ONNX | A file format for trained models that runs without PyTorch. [Chapter 10](10-export-and-the-runtime.md), CON-100 |
| Polling | Asking a server again and again whether a piece of work is finished. [Chapter 11](11-the-web-demo.md), CON-110 |
| `[PAD]` | The filler token that brings every text in a batch to the same length. Id 0. [Chapter 04](04-neural-network-foundations.md), CON-016 |
| Quantisation | Storing weights as 8 bit whole numbers in place of 32 bit decimals, for a file a quarter of the size. [Chapter 10](10-export-and-the-runtime.md), CON-101 |
| `[SEP]` | The token put at the end of every text, and after every document in the corpus. Id 3. [Chapter 07](07-pretraining.md), CON-043 |
| Temperature | One number the scores are divided by before the softmax, fitted after training to make confidence honest. [Chapter 09](09-benchmarks-and-calibration.md), CON-125 |
| TF-IDF | A way of scoring how characteristic a word is of a text. [Chapter 02](02-text-as-data-and-the-baseline-models.md), CON-071 |
| `[UNK]` | The token for anything the tokenizer cannot represent. Id 1. [Chapter 05](05-the-tokenizer.md), CON-025 |
| uv | The tool that manages the Python environment and the lock file. [Chapter 12](12-tech-stack-and-working-rules.md), CON-050 |

---

## Concepts covered

This chapter teaches no new concept. It indexes CON-001 to CON-003, CON-010 to CON-019, CON-020 to CON-026, CON-030 to CON-039, CON-040 to CON-049, CON-050 to CON-054, CON-060 to CON-064, CON-070 to CON-078, CON-080 to CON-088, CON-090 to CON-094, CON-100 to CON-104, CON-110 to CON-115 and CON-120 to CON-126, which are taught where the tables above say.

## Check your understanding

1. You want to understand the pretraining loop. Which levels do you need first, and which one can you skip for now?
2. Why can the tokenizer chapter be read before the neural network foundations chapter?
3. Why does chapter 02 sit before chapter 04 in the reading order?
4. Which three special tokens appear in every encoded text or batch, and what is each for?

<details>
<summary>Answers</summary>

1. Levels 4, 5 and 6: how a network learns, the tokenizer and the encoder (section 1). The tools chapter can wait; nothing depends on it.
2. The tokenizer involves no neural network. It counts pairs of symbols and merges the commonest, which needs only level 1 (section 1, level 5).
3. It teaches a linear model trained with a loss, which is the simplest case of everything chapter 04 explains for a deep network (section 2).
4. `[CLS]` starts every text, `[SEP]` ends it, and `[PAD]` fills shorter texts up to the length of the longest in a batch (section 4, and chapter 05, CON-024).

</details>
