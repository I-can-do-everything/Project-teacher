# 10. Export and the runtime

What you will learn:

- Why the trained model is exported to a different format before it ships
- What quantisation is, what it costs, and how a gate decides whether to accept it
- How the tool checks that a model file and a tokenizer belong together before trusting them
- How the encoder runs inside the tool without PyTorch, and what happens when it cannot
- What was measured, and on what

Before this, read: [chapter 08](08-joint-training-and-the-hybrid.md) (the model being exported and the hybrid) and [chapter 06](06-the-transformer-encoder.md) (the two attention paths).

Checked against commit `fb7d9c4` of the code repository. The measurements are from exporting a 30 step smoke model on the 4 vCPU build machine. No real model has been exported yet.

---

## 1. Where this sits

Joint training leaves a PyTorch checkpoint on the training machine. The installed tool must not need PyTorch: on Linux it is a download of hundreds of megabytes ([chapter 12](12-tech-stack-and-working-rules.md)). So the model is converted once, by `training/export.py`, into a file that a much smaller library can run, and `src/sentext/encoder.py` runs it.

## 2. ONNX: a model as a file of plain operations (CON-100)

### 2.1 The idea

A trained network is a fixed sequence of arithmetic: look up these rows, multiply by this matrix, add, normalise. ONNX is a file format that writes that sequence down, together with the weights, in a way that does not depend on the library that trained it. A small runtime (here onnxruntime) reads the file and performs the operations.

### 2.2 Why it matters here

It is what lets the tool's install stay small, and it turns "the model" into one file with a hash that can be checked.

### 2.3 How this project does it

`training/export.py`, function `export_onnx`:

```python
    # The fused attention is a PyTorch shortcut. The version written out by
    # hand does the same sums with plain operations that export cleanly.
    model.encoder.set_fused_attention(False)
    ids = torch.randint(5, model.encoder.config.vocab_size, (2, 8))
    batch, length = torch.export.Dim("batch"), torch.export.Dim("length")
    torch.onnx.export(
        _Exported(model),
        (ids, torch.ones_like(ids)),
        str(path),
        input_names=["ids", "mask"],
        output_names=["sentiment", "emotion", "vector"],
        dynamic_shapes={"ids": {0: batch, 1: length}, "mask": {0: batch, 1: length}},
        dynamo=True,
        # One file, with the weights inside it.
        external_data=False,
        verbose=False,
```

Three things in that call:

- `set_fused_attention(False)` switches to the attention written out by hand ([chapter 06](06-the-transformer-encoder.md), CON-032), which is made of plain operations.
- `dynamic_shapes` marks the batch size and the text length as free, so the same file handles one short text or sixty four long ones.
- `external_data=False` keeps the weights inside the one file.

The outputs are fixed by name: `sentiment` and `emotion` (scores, not yet probabilities) and `vector`.

### 2.4 What goes wrong without it

An exported model that quietly disagrees with the one that was trained is the worst kind of bug, because every score from training would describe a different model from the one shipped. `tests/test_export.py`, test `test_exported_model_matches_pytorch`, exports a small model and requires every output to match PyTorch's to within 0.0001. `test_exported_model_takes_any_batch_and_length_including_all_padding` repeats that for several shapes, including a row that is entirely padding.

On the real model size the check was done with scores: the exported smoke model gave the same three validation scores as PyTorch had (0.3241, 0.2504 and 0.2096).

## 3. Quantisation, and a gate in front of it (CON-101)

### 3.1 The idea

A weight is normally stored as a 32 bit decimal number. Quantisation stores it as an 8 bit whole number plus a shared scale, so the file is about a quarter of the size. The price is precision: 256 possible values in place of billions. Usually the model's answers barely move. Sometimes they move too much, and a small model has less slack than a large one.

So the decision is not taken on faith. Both versions are scored, and the small one is accepted only if it gives up very little. That acceptance rule is the gate.

### 3.2 Why it matters here

The model ships inside the package, so its size is every user's download.

### 3.3 How this project does it

`training/export.py`, function `passes_gate`:

```python
def passes_gate(full: dict[str, float], small: dict[str, float]) -> bool:
    return (
        full["sentiment_macro_f1"] - small["sentiment_macro_f1"] <= MAX_CLASSIFICATION_DROP
        and full["emotion_macro_f1"] - small["emotion_macro_f1"] <= MAX_CLASSIFICATION_DROP
        and full["similarity_spearman"] - small["similarity_spearman"] <= MAX_SIMILARITY_DROP
    )
```

`MAX_CLASSIFICATION_DROP` is 0.01 and `MAX_SIMILARITY_DROP` is 0.02: at most one point lost on sentiment and on emotion, two on similarity. All three are measured on validation, on the encoder alone.

The `export` function builds both versions, scores them, and copies the chosen one into `src/sentext/assets/models/`. It prints both sets of scores, so the decision can be seen and not just trusted.

For the smoke model: 21.3 MB in 32 bit and 5.5 MB in 8 bit. The 8 bit version scored 0.3294, 0.2513 and 0.2087 against 0.3241, 0.2504 and 0.2096, and passed. Since that model is near chance, this shows the mechanism works, not that a trained model will pass.

### 3.4 What goes wrong without it

`tests/test_export.py`, test `test_gate`, checks each of the three limits can refuse on its own, and that a quantised model scoring better is never refused.

> **Docs and code differ.** `PLAN.md` (section 5) expects "about 10.5 MB" if the 8 bit version is rejected. The 32 bit file is 21.3 MB. The plan's figure would need 16 bit weights, which the code does not produce.

## 4. A manifest, and refusing files that do not match (CON-102)

### 4.1 The idea

The model file is useless without things that are not in it: which tokenizer turns text into the ids it expects, how long a text it accepts, where the emotion thresholds sit, what the blend shares are. A manifest is a small file that records all of that next to the model, with a fingerprint (a sha256 hash) of the model and of the tokenizer.

### 4.2 Why it matters here

A model run with the wrong tokenizer does not crash. It returns confident answers about text it has, in effect, never seen. BUG-007 in [chapter 13](13-bugs-and-known-gaps.md) was the same danger on the training side.

### 4.3 How this project does it

`src/sentext/encoder.py`, method `EncoderAnalyzer.__init__`:

```python
        # The manifest records what the files looked like when the model was
        # exported. A model run with the wrong tokenizer gives confident
        # nonsense, so a mismatch stops here.
        if _sha256(model_path) != self.manifest["sha256"]:
            raise EncoderUnavailable("the encoder file does not match its manifest")
        if _sha256(tokenizer_path) != self.manifest["tokenizer_sha256"]:
            raise EncoderUnavailable("the tokenizer is not the one this encoder was trained with")
```

The manifest (`encoder.json`) is written by `write_manifest` in `training/export.py`. Besides the two hashes it holds the model's name, its precision, the maximum length, the label names, the emotion thresholds for the encoder alone and the hybrid's two shares and thresholds.

### 4.4 What goes wrong without it

`tests/test_encoder_runtime.py` has `test_a_changed_model_file_is_refused` (one byte appended to the model) and `test_the_wrong_tokenizer_is_refused` (one vocabulary entry altered). Both must raise `EncoderUnavailable`.

## 5. Running it, and falling back when it cannot run (CON-103)

### 5.1 The idea

An optional part of a tool should never be the reason the tool fails. If the faster or better component is missing, the tool does its job with what it has and says so.

### 5.2 Why it matters here

onnxruntime is an optional extra. Someone who installs the plain package, or whose platform has no build of it, must still get a report.

### 5.3 How this project does it

`src/sentext/encoder.py`, function `load_encoder`, its last lines:

```python
    if backend not in ("auto", "encoder"):
        raise ValueError(f"unknown backend: {backend!r}")
    try:
        return EncoderAnalyzer(folder), None
    except EncoderUnavailable as reason:
        if backend == "auto" and not (folder / MANIFEST).exists():
            return None, None
        return None, f"using the baseline models: {reason}"
```

There are three settings, chosen with `--backend`:

| Setting | Encoder present and usable | Encoder missing or unusable |
|---|---|---|
| `auto` (the default) | Used | Baseline. Silent if nothing is installed, a notice if something is installed but broken |
| `encoder` | Used | Baseline, with a notice saying why |
| `baseline` | Not used | Baseline |

The pipeline always loads the baseline, because its TF-IDF rows also drive keywords and themes ([chapter 03](03-the-profiler.md)). When an encoder is in use, each batch's baseline probabilities are passed to `EncoderAnalyzer.blend`, which mixes in the encoder's by the shares from the manifest ([chapter 08](08-joint-training-and-the-hybrid.md), CON-093).

The same choice is available outside the pipeline. `ShippedModels` in `src/sentext/encoder.py` loads the baseline and, by the same rules, the encoder, and answers for a handful of texts with the blend. `sentext text` uses it, as do the behaviour checks in [chapter 09](09-benchmarks-and-calibration.md) (CON-121).

At this commit no trained encoder is in the repository, so `sentext info` reports `encoder   not in use (no trained encoder is installed)` and every result comes from the baseline.

### 5.4 What goes wrong without it

`tests/test_encoder_runtime.py`, test `test_load_encoder_modes`, covers each cell of that table. `tests/test_pipeline.py`, test `test_the_encoder_is_blended_in_when_one_is_installed`, runs the whole pipeline with a tiny exported model in place.

## 6. Batching by length, and what speed was measured (CON-104)

### 6.1 The idea

Every text in a batch must be padded to the length of the longest ([chapter 04](04-neural-network-foundations.md), CON-016). Put a ten token text in a batch with a hundred token one and nine tenths of the work on it is wasted on padding. Sorting texts by length first, and batching neighbours together, removes most of that waste. The results are put back in the original order afterwards.

### 6.2 Why it matters here

The encoder is the slow part of the tool by a wide margin.

### 6.3 How this project does it

`src/sentext/encoder.py`, method `EncoderAnalyzer.raw`:

```python
        # Texts of similar length go through together. Padding a ten token
        # text out to the length of a hundred token one wastes most of the work.
        order = sorted(range(len(encoded)), key=lambda i: len(encoded[i]))
        sentiment = np.zeros((len(texts), 3), dtype=np.float32)
        emotion = np.zeros((len(texts), 7), dtype=np.float32)
        vectors: np.ndarray | None = None
        for start in range(0, len(order), self.batch_size):
            rows = order[start : start + self.batch_size]
            width = max(len(encoded[i]) for i in rows)
```

`order` is the list of row numbers sorted by token count. Batches are cut from it, and each batch's results are written back to the rows they came from.

Measured on the 4 vCPU build machine, on 2,000 short reviews averaging 21 tokens, with the 8 bit smoke model: 2,929 rows a second for the encoder against 18,531 for the baseline. Longer texts will be slower; that has not been measured.

### 6.4 What goes wrong without it

Batching must never change an answer. `test_a_text_scores_the_same_alone_or_in_any_batch` runs the same texts in one batch, one at a time, and in reverse order, and requires the same outputs each way.

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` (section 4) says model files ship with a sha256 manifest. That is true of the encoder. The baseline model files have no manifest and no hash check.

> **Docs and code differ.** `PLAN.md` (section 3) lists onnxruntime as a runtime dependency. It is an optional extra, `sentext[encoder]`.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-100 | ONNX, and checking the export against the original | [Section 2](#2-onnx-a-model-as-a-file-of-plain-operations-con-100) |
| CON-101 | Quantisation and an accuracy gate | [Section 3](#3-quantisation-and-a-gate-in-front-of-it-con-101) |
| CON-102 | A manifest with hashes | [Section 4](#4-a-manifest-and-refusing-files-that-do-not-match-con-102) |
| CON-103 | Optional components and falling back | [Section 5](#5-running-it-and-falling-back-when-it-cannot-run-con-103) |
| CON-104 | Batching by length | [Section 6](#6-batching-by-length-and-what-speed-was-measured-con-104) |

## Check your understanding

1. Why is the hand written attention used for the export and not the fused one?
2. The 8 bit model is a quarter of the size. What decides whether it ships, and on which data is that decided?
3. Someone replaces `tokenizer.json` with a retrained one and leaves the model alone. What happens when the tool starts, and why is that better than carrying on?
4. With `--backend auto` and nothing installed, the tool says nothing about the encoder. With `--backend encoder` it prints a notice. Why the difference?
5. Why are texts sorted by length before batching, and what guarantees the output order is still right?

<details>
<summary>Answers</summary>

1. The fused attention is a PyTorch shortcut. The hand written version does the same sums with plain operations that the ONNX format can express, and a test proves the two agree (CON-100; chapter 06, CON-032).
2. `passes_gate` in `training/export.py`: it ships only if it loses at most 1 point on sentiment and emotion and 2 on similarity, measured on the validation split (CON-101).
3. `EncoderAnalyzer` compares the tokenizer's hash with the one in the manifest, raises `EncoderUnavailable`, and the tool falls back to the baseline with a notice. Carrying on would give confident answers from token ids that no longer mean what the model learned (CON-102).
4. With `auto`, no encoder installed is the normal state of a plain install and needs no comment. With `encoder` the user asked for it by name, so not getting it has to be explained (CON-103).
5. Padding every text to the longest in its batch wastes work on short texts batched with long ones. `raw` in `src/sentext/encoder.py` writes each result back to the row number it came from, and a test compares batched, one by one and reversed runs (CON-104).

</details>
