# 06. The transformer encoder

What you will learn:

- How a list of token ids becomes one vector per token, and then one vector per text
- What every module in `training/encoder.py` does, and what would break if it were removed
- How attention works, with one example small enough to do on paper
- Why padding is hidden with a very large negative number and not with minus infinity
- Why the layer norm sits before each sub-layer here, and why that needs one extra norm at the end
- Where each of the 5,257,216 parameters lives, added up line by line
- What has been tested, and what has not been run yet

Before this, read: [chapter 04](04-neural-network-foundations.md) (tensors, gradients, dropout, padding and masks) and [chapter 05](05-the-tokenizer.md) (where token ids come from). [Chapter 01](01-the-big-picture.md) shows where the encoder sits in the whole tool.

---

## 1. The whole encoder in one picture

The encoder is the part of sentext that reads. It takes the token ids of a text and returns one vector of 256 numbers for every token. Each of those vectors describes its token in the context of the whole text, because every token can look at every other token, on both sides.

All of it is one file, `training/encoder.py`, 201 lines. The shapes in this chapter use the file's own letters: B is the number of texts in the batch, T is the number of tokens in the longest text of the batch, H is the hidden size (256).

```mermaid
flowchart TD
    ids["token ids (B, T)"] --> emb["Embeddings: token vector + position vector, layer norm, dropout<br/>(B, T, 128)"]
    emb --> proj["project: Linear 128 to 256<br/>(B, T, 256)"]
    proj --> blocks["4 blocks, each: attention, then feed forward<br/>(B, T, 256)"]
    blocks --> norm["final layer norm<br/>(B, T, 256)"]
    norm --> pool["mean_pool: one vector per text<br/>(B, 256)"]
    norm --> head["MaskedTokenHead: a score for each of 16,000 tokens<br/>(N, 16000), pretraining only"]
    mask["mask (B, T): 1 real, 0 padding"] --> blocks
    mask --> pool
```

Every size in the picture comes from one small class.

`training/encoder.py`, class `EncoderConfig`:

```python
@dataclass(frozen=True)
class EncoderConfig:
    vocab_size: int = 16_000
    max_length: int = 128
    # Token vectors are narrower than the hidden size and projected up. The
    # embedding table is the biggest single block of weights, so this halves it.
    embedding_size: int = 128
    hidden_size: int = 256
    layers: int = 4
    heads: int = 4
    feed_forward_size: int = 1024
    dropout: float = 0.1
```

`frozen=True` means a config cannot be changed after it is made, so the shape saved in a checkpoint is the shape the model was built with. The whole forward pass is five lines.

`training/encoder.py`, method `Encoder.forward`:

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

The rest of this chapter walks through those five lines in order.

**How the numbers in this chapter were produced.** Every number called "measured" below was run for this chapter on 29 November 2026, with `uv run python` in the repository at commit 0c7b942, PyTorch 2.15.0, on a 4 core CPU machine with no GPU. They are small read only snippets, not files in the repository. Section 14 lists what has not been run at all.

The running example is the three word text from the docstring of a test in `tests/test_encoder.py`: "dog bites man". To keep the arithmetic small, this chapter pretends that each word is one token. The real tokenizer also adds `[CLS]` at the start and `[SEP]` at the end (see [chapter 05](05-the-tokenizer.md)).

## 2. Token and position embeddings (CON-030)

### 2.1 The idea

A token id is only a row number. Id 7 is not "more" than id 6, so the network cannot do arithmetic on ids directly. The fix is a table with one row per token in the vocabulary. Each row is a list of numbers (a vector) that training adjusts until tokens used in similar ways have similar rows. Looking up a token's row is called an **embedding**.

That alone loses the order of the words. Attention (section 4) treats its input as a bag of vectors: shuffle the tokens and each one gets the same result as before. So a second table has one row per position (first token, second token, and so on up to 128), and the two rows are added together. The vector for "dog" in position 1 is then different from the vector for "dog" in position 3.

### 2.2 Why it matters here

"dog bites man" and "man bites dog" contain the same tokens. A profiler that reports sentiment and tone must be able to tell "not good, just expensive" from "not expensive, just good". Position vectors are the only place where word order enters this model.

### 2.3 How this project does it

`training/encoder.py`, class `Embeddings`:

```python
        self.token = nn.Embedding(config.vocab_size, config.embedding_size)
        self.position = nn.Embedding(config.max_length, config.embedding_size)
        self.norm = nn.LayerNorm(config.embedding_size)
        self.dropout = nn.Dropout(config.dropout)
        nn.init.normal_(self.token.weight, std=0.02)
        nn.init.normal_(self.position.weight, std=0.02)

    def forward(self, ids: Tensor) -> Tensor:
        positions = torch.arange(ids.shape[1], device=ids.device)
        x = self.token(ids) + self.position(positions)
        return self.dropout(self.norm(x))
```

Step by step:

1. `self.token` is a table of 16,000 rows by 128 columns. `self.token(ids)` picks one row per token id and gives a tensor of shape (B, T, 128).
2. `self.position` is a table of 128 rows by 128 columns: one row for each position a token can be in. `torch.arange(ids.shape[1])` is the list 0, 1, 2, up to T minus 1, so `self.position(positions)` has shape (T, 128).
3. The `+` adds them. The position tensor has no batch dimension, so the same position rows are added to every text in the batch (broadcasting, from [chapter 04](04-neural-network-foundations.md)).
4. The sum goes through a layer norm (section 8) and dropout ([chapter 04](04-neural-network-foundations.md)).

Three details that are easy to miss:

- **The positions are learned, not a formula.** Row 5 of the position table starts as random noise and is trained like any other weight.
- **There is no row 128.** A text of 129 tokens fails. Measured: calling the default encoder with 129 tokens raises `IndexError: index out of range in self`. The callers prevent it. `training/probe.py` calls `tokenizer.encode(text, max_length=encoder.config.max_length)`, which cuts the text, and `training/pretrain.py` cuts windows of exactly `max_length`. The consequence is a real limit: the encoder reads at most 128 tokens of a text, including `[CLS]` and `[SEP]`.
- **Padding has an ordinary row.** The table is built without PyTorch's `padding_idx` option, so `[PAD]` (id 0) gets a vector like any other token. That is harmless because the mask keeps every real token from looking at it (section 6).

The class is separate from `Encoder` for a reason given in its docstring: "the two networks in replaced token detection share one copy of it". That second pretraining method is built: the class `ReplacedTokenDetector` in `training/pretrain.py` makes one full size `Encoder` and hands its `Embeddings` object to a second, narrower `Encoder` and to that encoder's head. [Chapter 07](07-pretraining.md) teaches the method (CON-060). So the sharing is used in both pretraining models: by the masked token head (section 11), and by the second network of replaced token detection.

The two `nn.init.normal_` lines are covered in section 12.

### 2.4 What goes wrong without it

`test_order_of_tokens_matters` in `tests/test_encoder.py` reverses a text and asserts that the pooled vector changes. To see what the position table contributes, I set it to zero in the tiny test model and ran the same comparison. Measured: with positions, the pooled vectors of a 10 token text and its reverse differ by up to 0.21. With the position table zeroed, they agree to within 0.0000001, and each token's output vector matches its vector in the reversed text to within 0.0000004. Without positions, "dog bites man" and "man bites dog" are the same text to this model.

## 3. The narrow embedding table projected up to the hidden size (CON-031)

### 3.1 The idea

The blocks work with vectors of 256 numbers. The obvious design gives the token table 256 columns too. This project gives it 128 columns and then multiplies every vector by one small matrix that turns 128 numbers into 256.

The reasoning: a row of the token table describes a token before it has seen its context ("bank", not yet river bank or savings bank). The blocks then build the meaning in context. The first job needs fewer numbers than the second, and the token table is paid for 16,000 times over, once per row.

### 3.2 Why it matters here

The whole model is about 5.26 million parameters, and the tool is meant to be installed and run locally with its weights inside the package. The token table is the largest single piece of the model. Halving its width is the cheapest size cut available.

There is a second use. Replaced token detection, the second pretraining method, has two networks of different widths (256 and 64, plan section 5) that share one embedding table. That only works if the table has a width of its own and each network projects it to its own hidden size. `Encoder.__init__` accepts a shared table through its `embeddings` argument, and the second network uses it.

`training/pretrain.py`, class `ReplacedTokenDetector`:

```python
        self.encoder = Encoder(config)
        small = generator_config(config)
        self.generator = Encoder(small, embeddings=self.encoder.embeddings)
```

`generator_config` in the same file returns a copy of the configuration at a quarter of the width. Checked for this chapter by calling it on the default configuration: hidden size 64, feed forward size 256 and 1 attention head, with the embedding size still 128. So the second network's `project` layer turns 128 numbers into 64, where the encoder's turns 128 into 256. What the two networks do, and why the second one is small, is [chapter 07](07-pretraining.md) (CON-060).

### 3.3 How this project does it

`training/encoder.py`, class `Encoder`:

```python
        self.embeddings = embeddings if embeddings is not None else Embeddings(config)
        self.project = nn.Linear(config.embedding_size, config.hidden_size)
...
        x = self.project(self.embeddings(ids))
```

`self.project` is a linear layer: a 256 by 128 matrix plus 256 bias numbers. It is applied to every token vector separately, so (B, T, 128) becomes (B, T, 256).

What it saves, as arithmetic on the default config:

| | Token table | Position table | Embedding norm | Projection | Total |
|---|---|---|---|---|---|
| Width 256, no projection | 16,000 × 256 = 4,096,000 | 128 × 256 = 32,768 | 2 × 256 = 512 | none | 4,129,280 |
| Width 128, projected (the code) | 16,000 × 128 = 2,048,000 | 128 × 128 = 16,384 | 2 × 128 = 256 | 128 × 256 + 256 = 33,024 | 2,097,664 |

The saving is 4,129,280 minus 2,097,664 = 2,031,616 parameters. The model as built has 5,257,216 (section 13), so the full width design would be 7,288,832, about 39% larger.

What it costs: one extra matrix multiplication per token, and every token's starting vector has to fit into 128 numbers. Whether that narrower start hurts accuracy has not been measured in this project. No model with a 256 wide table has been trained here.

### 3.4 What goes wrong without it

Nothing breaks. The model would be 2 million parameters larger, with the extra weights spent on the part of the model that knows least about context. The weight tying in section 11 would also change shape, because the output layer reuses this same table.

## 4. Scaled dot product attention: queries, keys, values, the scaling, the softmax (CON-032)

### 4.1 The idea

After the embeddings, each token has a vector that knows nothing about its neighbours. Attention is the step where tokens exchange information.

Picture every token doing three things at once:

- It asks a question: "what am I looking for?" That is its **query** vector.
- It advertises what it has: "this is what I can be found by." That is its **key** vector.
- It holds the content it will hand over if chosen. That is its **value** vector.

For one token, the procedure is:

1. Compare its query with every token's key. The comparison is the dot product: multiply the two vectors number by number and add up. A large result means "this key matches my question".
2. Divide every score by the square root of the vector length (the scaling, section 4.5).
3. Turn the scores into weights that are all positive and add up to one. This is the **softmax**: raise e to the power of each score, then divide each result by their total. Large scores get most of the weight.
4. The output is the weighted average of all the value vectors.

So each token's new vector is a blend of the other tokens' content, and the token itself decides the proportions. Queries, keys and values are all computed from the same input vectors by three different learned matrices, which is why this is called self attention.

### 4.2 Why it matters here

Every other part of the block handles each token on its own: the embedding lookup, the layer norm, the feed forward network. Attention is the only step where one token's vector can change because of another token. In "not good", the vector for "good" can only learn that it is negated by attending to "not".

### 4.3 A worked example: 3 tokens, 2 dimensions

Take "dog bites man" with made up vectors of 2 numbers each. Assume the three learned matrices have already produced these:

| Token | Query | Key | Value |
|---|---|---|---|
| dog | [2, 0] | [1, 0] | [1, 0] |
| bites | [0, 2] | [0, 1] | [0, 1] |
| man | [1, 1] | [1, 1] | [2, 2] |

Here is the new vector for "dog", by hand:

```text
query of dog = [2, 0]
                      against dog      against bites    against man
1. dot product        2*1 + 0*0 = 2    2*0 + 0*1 = 0    2*1 + 0*1 = 2
2. divide by 1.4142   1.4142           0                1.4142        (1.4142 is the square root of 2)
3. e to that power    4.1133           1.0000           4.1133        (total 9.2265)
4. divide by total    0.4458           0.1084           0.4458        (adds up to 1)

5. weighted average of the values:
   0.4458 * [1, 0] + 0.1084 * [0, 1] + 0.4458 * [2, 2] = [1.3374, 1.0000]
```

"dog" asked a question that matched its own key and the key of "man" equally, and matched "bites" poorly. Its new vector is mostly a blend of its own value and the value of "man".

Doing the same for all three tokens gives a 3 by 3 table of weights. Each row is one token's question and adds up to one:

| Asking token | Weight on dog | Weight on bites | Weight on man | New vector |
|---|---|---|---|---|
| dog | 0.4458 | 0.1084 | 0.4458 | [1.3374, 1.0000] |
| bites | 0.1084 | 0.4458 | 0.4458 | [1.0000, 1.3374] |
| man | 0.2483 | 0.2483 | 0.5035 | [1.2552, 1.2552] |

Measured: I passed exactly these vectors to the project's `attention` function and to PyTorch's `F.scaled_dot_product_attention`. Both returned the numbers in the last column.

### 4.4 How this project does it

`training/encoder.py`, function `attention`:

```python
    scores = query @ key.transpose(-2, -1) / math.sqrt(query.shape[-1])
    # Padding gets the most negative number the dtype can hold, not minus
    # infinity: a row that is all padding would otherwise come out as NaN.
    scores = scores.masked_fill(~keep, torch.finfo(scores.dtype).min)
    weights = F.dropout(scores.softmax(dim=-1), dropout)
    return weights @ value
```

Four lines of arithmetic, matching the steps above:

1. `query @ key.transpose(-2, -1)` is every dot product at once. `@` is matrix multiplication. With queries of shape (B, heads, T, 64) and keys flipped to (B, heads, 64, T), the result has shape (B, heads, T, T): for every text and every head (section 5), a T by T table like the one in section 4.3. Row i, column j is "how well does token i's query match token j's key". The division by `math.sqrt(query.shape[-1])` is the scaling.
2. `masked_fill` hides padding. Section 6 is about this line.
3. `scores.softmax(dim=-1)` turns each row into weights that add up to one. `F.dropout` then switches off a random share of the weights during training.
4. `weights @ value` is the weighted average of the values, for all tokens at once.

One trap in line 3: `F.dropout` applies dropout whenever its rate is above zero, even when the model is in evaluation mode. The function relies on its caller to pass a rate of zero outside training. The caller does, in `SelfAttention.forward`: `dropout = self.dropout if self.training else 0.0`.

### 4.5 The scaling

Why divide by the square root of the vector length? The dot product is a sum with one term per dimension. The more dimensions, the larger the sum tends to be, in both directions. For two random vectors whose numbers each have a spread of 1, the dot product has a spread equal to the square root of the number of dimensions. Measured over 100,000 random pairs: a spread of 1.414 for 2 dimensions, 8.00 for 64 and 15.95 for 256.

Large scores make the softmax lopsided, because it works with e to the power of the score. A gap of 8 between two scores becomes a ratio of about 2,981 to 1 between their weights. One token takes nearly all the weight, and the gradient that reaches the others is close to zero, so the model cannot easily change its mind.

Dividing by the square root brings the spread back to about 1 whatever the size. In this model each head works with 64 numbers (section 5), so `math.sqrt(query.shape[-1])` is 8.

The worked example shows the direction of the effect even at 2 dimensions. Measured: without the division, the weights for "dog" would be 0.4683, 0.0634, 0.4683. With it they are 0.4458, 0.1084, 0.4458. The scaled version is a little less extreme.

### 4.6 The hand written attention and the fused one

PyTorch has a built in function that does the same four lines in one call, `F.scaled_dot_product_attention`. The project has both paths and a switch between them.

`training/encoder.py`, method `SelfAttention.forward`:

```python
        dropout = self.dropout if self.training else 0.0
        if self.use_fused:
            mixed = F.scaled_dot_product_attention(
                query, key, value, attn_mask=keep, dropout_p=dropout
            )
        else:
            mixed = attention(query, key, value, keep, dropout)
```

`use_fused` is `True` by default, so training and the probe use PyTorch's version. `Encoder.set_fused_attention(False)` switches every block to the hand written one.

Why keep both? The comment in the code gives the reasons: the fused version "is faster on a GPU", and "export and the tests can turn it off". Two honest notes on that comment. The speed claim has not been measured here, because nothing has run on a GPU (GAP-002 in [chapter 13](13-bugs-and-known-gaps.md)). And there is no export code yet: at this commit, the only callers of `set_fused_attention` are two tests. What the hand written version does today is serve as a readable statement of what the model computes, one that a test can hold the fast version against.

`tests/test_encoder.py`:

```python
def test_hand_written_attention_matches_the_fused_one() -> None:
    ids, mask = batch()
    model = Encoder(TINY).eval()
    fused = model(ids, mask)
    model.set_fused_attention(False)
    by_hand = model(ids, mask)
    assert torch.allclose(fused, by_hand, atol=1e-5)
```

The test builds one small model, runs the same batch through it twice (once per path) and requires every output number to agree to within 0.00001. The batch has three texts with 10, 6 and 3 real tokens, so the mask is exercised too. It passes. I also ran the same comparison on the full size default model. Measured: the largest difference was 0.0000017, on outputs as large as 4.3.

What the test does not cover:

- **Training mode.** The test model has dropout 0.0 and is in evaluation mode. With dropout on, the two paths draw different random numbers, so they cannot be compared number for number.
- **A row with no real token.** There the two paths give different answers. Section 6.5 has the measurement.
- **GPU and half precision.** Not run.

### 4.7 What goes wrong without it

Without attention, every token's output would depend only on that token and its position. The model would be a lookup table: "good" in position 2 would get the same vector in "not good" and in "very good". Without the scaling, nothing crashes, but the softmax starts out sharper than it needs to be. How much that would slow training of this model has not been measured.

## 5. Several attention heads (CON-033)

### 5.1 The idea

One round of attention gives each token one set of weights that add up to one. A token may need several things at once: "bites" might want its subject, its object, and any "not" nearby. One set of weights has to split itself between them.

The answer is to run several attentions side by side, each with its own queries, keys and values. Each one is called a **head**. Their results are placed next to each other and mixed by one more linear layer.

### 5.2 Why it matters here

It costs nothing in parameters. The 256 numbers are cut into 4 slices of 64, and each head works on its own slice. Four different patterns of looking for the price of one. The trade is that each head compares vectors of 64 numbers and not 256.

### 5.3 How this project does it

`training/encoder.py`, class `SelfAttention`:

```python
    def _split(self, x: Tensor) -> Tensor:
        batch, length, hidden = x.shape
        return x.view(batch, length, self.heads, hidden // self.heads).transpose(1, 2)

    def forward(self, x: Tensor, keep: Tensor) -> Tensor:
        query, key, value = (
            self._split(self.query(x)),
            self._split(self.key(x)),
            self._split(self.value(x)),
        )
...
        batch, _, length, _ = mixed.shape
        return self.out(mixed.transpose(1, 2).reshape(batch, length, -1))
```

Follow the shapes for the default config:

1. `self.query(x)` is a linear layer from 256 to 256. Input and output are (B, T, 256). The same goes for `self.key` and `self.value`.
2. `_split` relabels the 256 numbers as 4 groups of 64 with `view`, giving (B, T, 4, 64), then swaps two axes with `transpose(1, 2)` to get (B, 4, T, 64). Now "head" sits next to "batch".
3. The `attention` function (or the fused one) sees (B, 4, T, 64). Matrix multiplication in PyTorch treats all leading axes as "do this separately for each", so the 4 heads are computed in one call with no loop. This is also why the scaling uses `query.shape[-1]`: it is 64, the size one head works with.
4. The result `mixed` is (B, 4, T, 64). `transpose(1, 2)` puts it back to (B, T, 4, 64) and `reshape(batch, length, -1)` glues the 4 slices into (B, T, 256). It is `reshape` and not `view` because a transposed tensor is no longer stored in one contiguous run, and `view` refuses those.
5. `self.out`, a last linear layer from 256 to 256, mixes the heads' results together.

There are no separate weights "per head" in the code. One 256 by 256 matrix for the queries is the same thing as four 64 by 256 matrices stacked. The heads exist only in how the output is sliced.

### 5.4 What goes wrong without it

With `heads=1` the model has exactly the same number of parameters and each token gets a single set of weights per layer. Whether 4 heads beat 1 for this model has not been measured.

The split needs the hidden size to divide evenly, and the constructor checks it. Measured: `Encoder(EncoderConfig(heads=3))` raises `ValueError: hidden_size must be divisible by heads`.

What the four heads of each layer end up looking at in this model is unknown. No trained model has been inspected.

## 6. The attention mask: padding, the finite large negative number, the all padding row (CON-034)

### 6.1 The idea

Texts in a batch are padded to the same length ([chapter 04](04-neural-network-foundations.md)). Padding tokens are not part of any text, so no token should take content from them.

The softmax always gives every score some weight, however small. The way to get a weight of exactly zero is to change the score before the softmax to a number so negative that e to its power is zero.

### 6.2 Why it matters here

A text must get the same vectors whether it is processed alone or next to a longer text. If padding leaked in, a row of a user's file would get different sentiment and tone scores depending on which rows happened to share its batch. Two tests pin this down:

- `test_padding_does_not_change_real_tokens`: a 3 token text gives the same vectors alone as in a batch padded to 10, within 0.00001.
- `test_padding_content_is_ignored`: replacing the padding ids with a different token id changes nothing at the real positions, within 0.000001.

### 6.3 How this project does it

The mask arrives as (B, T) with 1 for real tokens and 0 for padding. `Encoder.forward` reshapes it once, with the line `keep = mask.bool()[:, None, None, :]` shown in section 1.

`.bool()` turns 1 and 0 into True and False. The two `None` entries insert axes of size 1, giving (B, 1, 1, T). The scores have shape (B, heads, T, T). Broadcasting stretches `keep` across the heads and across the rows, so the mask blocks whole **columns**: for every head and for every asking token, padding positions cannot be chosen.

Then, in the `attention` function, `scores.masked_fill(~keep, torch.finfo(scores.dtype).min)` replaces the score at every padding column. `~keep` is "not keep": True where the token is padding.

Back to the worked example. Say "man" is padding. The row for "dog":

```text
                      against dog      against bites    against man (padding)
scaled score          1.4142           0                -340282346638528859811704183484516925440
e to that power       4.1133           1.0000           0             (total 5.1133)
weight                0.8044           0.1956           0

new vector for dog = 0.8044 * [1, 0] + 0.1956 * [0, 1] + 0 * [2, 2] = [0.8044, 0.1956]
```

Measured: both the hand written and the fused function return [0.8044, 0.1956] for this row. The value [2, 2] of the padding token has no effect at all.

Note what is not masked: rows. A padding token still asks its own question and gets an output vector. That vector is junk, and two things keep it out of the results: `mean_pool` multiplies it by zero (section 10), and the pretraining loss only looks at chosen real positions ([chapter 07](07-pretraining.md)).

### 6.4 Why a finite number and not minus infinity

Minus infinity looks like the natural choice: e to the power of minus infinity is exactly zero. It works as long as each row has one real token.

The trouble is a row where every column is padding. All scores are minus infinity, e to each is 0, the total is 0, and the softmax divides 0 by 0. The result is NaN ("not a number"). Measured: the softmax of three minus infinities is `[nan, nan, nan]`.

NaN does not stay put. Any arithmetic with NaN gives NaN, including multiplying by zero. So `mean_pool` could not rescue the row: it multiplies padded positions by 0, and NaN times 0 is NaN.

`torch.finfo(scores.dtype).min` is the most negative number the number type can hold. For 32 bit floats that is about -3.4 times 10 to the power 38. It behaves like minus infinity in a normal row, because e to that power underflows to exactly 0. In an all padding row, every score is the same finite number, and the softmax of equal numbers is an even split. Measured: the softmax of three copies of that number is `[0.3333, 0.3333, 0.3333]`. The row's output is the plain average of some junk vectors: meaningless, but finite. Finite times 0 is 0, so `mean_pool` returns zeros for that text.

Asking the number type for its own minimum, and not writing a constant such as -1e9, also matters. On an NVIDIA GPU, training uses 16 bit floats (`training/pretrain.py`, [chapter 07](07-pretraining.md)). Their most negative value is -65504. Measured: -1e9 stored as a 16 bit float becomes `-inf`, which brings the NaN problem back. `torch.finfo(scores.dtype).min` gives the right number for whichever type the scores have. The hand written path has not been run in 16 bit, so that last sentence is a reading of the code and not a test result.

### 6.5 The all padding row

`tests/test_encoder.py`:

```python
def test_all_padding_row_gives_finite_numbers() -> None:
    ids, mask = batch()
    mask[0] = 0
    model = Encoder(TINY).eval()
    model.set_fused_attention(False)
    hidden = model(ids, mask)
    assert torch.isfinite(hidden).all()
    assert torch.equal(mean_pool(hidden, mask)[0], torch.zeros(TINY.hidden_size))
```

The test marks the whole first text as padding, runs the model, and asserts two things: no output number is NaN or infinite, and the pooled vector for that text is exactly zero.

Look at the line `model.set_fused_attention(False)`: the test switches to the hand written attention first. So it proves the property for the hand written path only. I checked what the fused path does with the same kind of input. Measured, on PyTorch 2.15.0 on CPU:

| | Hand written | Fused |
|---|---|---|
| The 3 token example with all three marked as padding: new vector of every token | [1, 1], the plain average of the three values | [0, 0] |
| Full size model, first text all padding: every output finite | yes | yes |
| Full size model: pooled vector of the all padding text | zeros | zeros |

In the full size model, the token vectors of the all padding text differed between the two paths by up to 0.90. The other texts in the same batch agreed to within 0.0000014.

So on this machine both paths are safe, and they disagree only about junk that is thrown away. The fused path's behaviour here is PyTorch's choice, not the project's. Whether it is the same on a GPU or in another PyTorch version is not verified, and no test in the repository would notice if it changed.

Can an all padding row happen today? Not through the current callers. The tokenizer wraps every text in `[CLS]` and `[SEP]` (`src/sentext/bpe.py`, method `encode`), so an empty string still has two real tokens, and the pretraining batches always contain both. The guard is there for callers that do not exist yet.

### 6.6 What goes wrong without it

Without the mask, real tokens would average in the vector of `[PAD]`, more of it the more padding a batch has. The two tests in section 6.2 would fail, and results would depend on batch size. With minus infinity in place of the finite number, everything would work until the first text with no real token, and then NaN would reach that text's pooled vector.

## 7. Residual connections (CON-035)

### 7.1 The idea

Each sub-layer does not replace a token's vector. It computes a correction, and the correction is added to the vector that came in:

```text
new x = x + sublayer(x)
```

The plain `x` on the right is called the **residual connection** (or skip connection). Think of the token vector as a document passed down a line of editors. Each editor writes changes in the margin, and the changes are merged in. No editor retypes the document from scratch.

### 7.2 Why it matters here

Two things follow from the addition.

First, information survives. Position enters the model once, at the embeddings. With addition, what the embeddings wrote is still part of the vector at block 4 unless a block actively cancels it. Without addition, each block would have to rebuild everything it wants to keep. The attention sub-layer makes this concrete: its output for a token is a blend of **other** tokens' values, so without the `x +` a token would keep its own identity only to the extent that it attends to itself.

Second, there is a direct route for the gradient. The derivative of `x + f(x)` with respect to `x` is 1 plus the derivative of `f`. The "1" means the learning signal always has a path straight back to earlier layers that does not pass through any weight matrix. The docstring of `Block` gives this as the reason: "Adding back (the residual) is what lets gradients reach the early layers."

### 7.3 How this project does it

`training/encoder.py`, method `Block.forward`:

```python
    def forward(self, x: Tensor, keep: Tensor) -> Tensor:
        x = x + self.dropout(self.attention(self.attention_norm(x), keep))
        x = x + self.dropout(self.feed_forward(self.feed_forward_norm(x)))
        return x
```

Two lines, one per sub-layer, both with the same wrapping: normalise, transform, drop out, add back.

```text
x --+--> attention_norm --> attention --> dropout ----+
    |                                                 v
    +----------------------------------------------> (+) --> x
                                                       
x --+--> feed_forward_norm --> feed_forward --> dropout --+
    |                                                     v
    +--------------------------------------------------> (+) --> x
```

The addition forces a rule on the whole design: whatever goes into a sub-layer must come out with the same shape, or it cannot be added. That is why attention ends with a 256 to 256 layer, why the feed forward network goes up to 1024 and back down to 256, and why the 128 wide embeddings are projected to 256 before the first block and not inside it.

With 4 blocks of 2 additions each, the vector that leaves the last block is the projected embedding plus 8 corrections.

### 7.4 What goes wrong without it

The honest answer for this model is: not measured over a training run. No version without residuals has been trained.

I did test the narrow claim in the docstring, and it did not show up at the start of training. Measured: with freshly initialised weights, one batch of 8 texts of 64 random tokens, and the masked token loss, the size of the gradient at `encoder.project.weight` (the first layer the signal reaches after travelling back through all blocks) was 1.25 with residuals and 1.54 with the two `x +` removed. With 12 layers it was 1.54 with and 1.24 without. The gradient reaches the early layers either way. A likely reason is that the layer norm in front of every sub-layer rescales the signal, but that was not investigated.

So this measurement does not support "gradients vanish without residuals" for this model at step 0. It says nothing about how training would go after that. What can be said from the structure alone is the first point in section 7.2: without the addition, token identity and position are no longer carried forward for free.

## 8. Layer normalisation and why it comes before each sub-layer here (CON-036)

### 8.1 The idea

As vectors pass through layer after layer, their numbers can drift: all large in one layer, all small in the next. Each layer then has to cope with inputs on a scale it cannot predict.

Layer normalisation resets the scale of one vector at a time. Take a token's vector, subtract the mean of its numbers, and divide by their spread (standard deviation). The result has mean 0 and spread 1. Then multiply by a learned scale and add a learned shift, one of each per dimension, so the network can choose a different scale if it wants.

Measured with `nn.LayerNorm`, fresh from PyTorch (scale 1, shift 0):

```text
[2, 4, 6, 8]   mean 5, spread 2.236   ->   [-1.3416, -0.4472, 0.4472, 1.3416]
[1, 3]                                ->   [-1, 1]
[10, 30]                              ->   [-1, 1]
```

The last two lines are the point: a vector and the same vector ten times larger come out identical.

It works on each token's vector separately. It never looks at other tokens or other texts, so it cannot leak padding or make a text depend on its batch.

### 8.2 Why it matters here

There are two places to put the norm relative to the residual addition.

| Name used here | Formula | Where the norm sits |
|---|---|---|
| Norm after | `x = norm(x + sublayer(x))` | On the main path, after every addition |
| Norm before (the code) | `x = x + sublayer(norm(x))` | On the side branch, in front of the sub-layer |

This project uses the second. The main path from the embeddings to the output is then a chain of plain additions with nothing in between. Each sub-layer reads a normalised copy and adds its correction to the untouched original.

The usual argument for this arrangement is that it trains more stably. That claim is not verified here: no "norm after" version of this model has been trained.

It has one consequence that can be seen in the code. With the norm on the side branch, nothing ever normalises the main path itself. Eight corrections are added and the total is never rescaled. So the encoder needs one more norm at the very end.

### 8.3 How this project does it

`training/encoder.py`, class `Block` and class `Encoder`:

```python
        self.attention_norm = nn.LayerNorm(config.hidden_size)
...
        self.feed_forward_norm = nn.LayerNorm(config.hidden_size)
...
        x = x + self.dropout(self.attention(self.attention_norm(x), keep))
        x = x + self.dropout(self.feed_forward(self.feed_forward_norm(x)))
...
        self.norm = nn.LayerNorm(config.hidden_size)
...
        return self.norm(x)
```

In both sub-layer lines the norm is the innermost call: it runs first, on the input of the sub-layer. `self.norm` is the final one, applied once after the last block.

Each `nn.LayerNorm(256)` holds 512 parameters: 256 scales and 256 shifts. The model has 10 layer norms in all:

| Where | Width | Count | Parameters |
|---|---|---|---|
| After the embeddings (`Embeddings.norm`) | 128 | 1 | 256 |
| Before attention, in each block | 256 | 4 | 2,048 |
| Before the feed forward network, in each block | 256 | 4 | 2,048 |
| After the last block (`Encoder.norm`) | 256 | 1 | 512 |

The masked token head has one more (section 11), which is not part of the encoder.

To see the final norm doing its job, I measured the average length of a token vector on its way through a freshly initialised default model (a batch of 3 texts padded to 10 tokens):

```text
after the projection      3.56
after block 1             4.07
after block 2             4.54
after block 3             4.96
after block 4             5.36
after the final norm     16.00
```

The length grows with every block, because each one adds something. The final norm puts every vector on the same scale: 16 is the square root of 256, which is what mean 0 and spread 1 across 256 numbers gives. These numbers are for random weights. In a trained model the drift will be different; the point is that whatever it is, the final norm removes it.

### 8.4 What goes wrong without it

Without the final norm, everything that reads the encoder's output would receive vectors on whatever scale the 8 additions happened to produce: the masked token head, `mean_pool`, and later the classifiers. That scale would shift during training as the blocks change.

The final norm is also the 512 parameters by which the plan's count and the code's count differ (see "Where the docs and the code differ").

## 9. The feed forward network and GELU (CON-037)

### 9.1 The idea

Attention moves information between tokens. It does not do much with it: the output is a weighted average. The second half of each block is where each token, alone, processes what it has just gathered.

It is a small network of two linear layers with a bend in between:

1. Stretch the 256 numbers out to 1024.
2. Bend: apply a function that is not a straight line.
3. Squeeze back to 256.

The bend is essential. Two linear layers in a row, with nothing between them, are mathematically the same as one linear layer: the two matrices multiply into one. The function in the middle is what lets the network compute things a single matrix cannot.

### 9.2 Why it matters here

This is where most of a block's weights are. Of the 789,760 parameters in one block, the feed forward network holds 525,568, which is 67%.

### 9.3 How this project does it

`training/encoder.py`, class `Block`:

```python
        self.feed_forward = nn.Sequential(
            nn.Linear(config.hidden_size, config.feed_forward_size),
            nn.GELU(),
            nn.Linear(config.feed_forward_size, config.hidden_size),
        )
```

`nn.Sequential` runs the three in order. The same weights are used for every token position: a linear layer on a (B, T, 256) tensor acts on the last axis only. No mask is needed, because no token sees another.

The bend is **GELU**. The simplest bend, ReLU, is "keep positive numbers, turn negative numbers into zero". GELU is a smooth version of the same idea: multiply x by the probability that a standard bell curve random number is below x. For large positive x that probability is near 1, so x passes through. For large negative x it is near 0, so the result is near zero.

Measured with `nn.GELU()` and, for comparison, ReLU:

| x | -3 | -2 | -1 | -0.5 | 0 | 0.5 | 1 | 2 | 3 |
|---|---|---|---|---|---|---|---|---|---|
| GELU | -0.0041 | -0.0455 | -0.1587 | -0.1543 | 0 | 0.3457 | 0.8413 | 1.9545 | 2.9959 |
| ReLU | 0 | 0 | 0 | 0 | 0 | 0.5 | 1 | 2 | 3 |

For example, the probability that a bell curve number is below 1 is 0.8413, so GELU(1) is 1 × 0.8413.

Two differences from ReLU are visible in the table. GELU has no sharp corner at zero, and slightly negative inputs give slightly negative outputs. With ReLU, a negative input gives exactly zero and a gradient of exactly zero, so that unit learns nothing from that example. With GELU a small signal still gets through.

Whether GELU does better than ReLU for this model has not been measured. No comparison was run.

### 9.4 What goes wrong without it

Without the feed forward network, a block would only blend vectors. Without the GELU inside it, the two linear layers would collapse into one 256 to 256 matrix, and 525,568 parameters would do the work of 65,792.

## 10. Mean pooling: one vector per text (CON-038)

### 10.1 The idea

The encoder returns one vector per token. A classifier that answers "is this review positive?" needs one vector for the whole text. The simplest way to get it: average the token vectors.

The average must skip padding. A 3 token text padded to 10 has 7 junk vectors that are not part of it.

### 10.2 Why it matters here

This one vector is what the rest of the tool is built on. Today it is used by the probe (`training/probe.py`), which checks whether pretraining taught the encoder anything by training a plain linear classifier on these vectors. The sentence embeddings and classification heads in plan section 5 are not built yet.

Why the average and not the vector of `[CLS]`, the first token? Nothing in the pretraining of this project asks the `[CLS]` vector to summarise the text. The loss is computed only at hidden positions, and special tokens are never hidden (`mask_tokens` in `training/pretrain.py` only picks ids at or above `FIRST_NORMAL_ID`). The average uses what every position learned.

### 10.3 How this project does it

`training/encoder.py`, function `mean_pool`:

```python
def mean_pool(hidden: Tensor, mask: Tensor) -> Tensor:
    """Average the token vectors of each text, ignoring padding. (B, T, H) to (B, H)."""
    weights = mask.unsqueeze(-1).to(hidden.dtype)
    # clamp: a text with no tokens at all must give zeros, not divide by zero.
    return (hidden * weights).sum(dim=1) / weights.sum(dim=1).clamp(min=1.0)
```

1. `mask.unsqueeze(-1)` turns the (B, T) mask into (B, T, 1), and `.to(hidden.dtype)` makes it 1.0 and 0.0 in the same number type as the vectors.
2. `hidden * weights` zeroes the vector at every padding position.
3. `.sum(dim=1)` adds up along the token axis, giving (B, H).
4. `weights.sum(dim=1)` is the number of real tokens in each text. Dividing by it turns the sum into an average.
5. `.clamp(min=1.0)` raises a count of 0 to 1. A text with no real tokens then gives 0 divided by 1, which is zeros, where it would otherwise be 0 divided by 0.

The test uses numbers small enough to check in your head.

`tests/test_encoder.py`:

```python
def test_mean_pool_ignores_padding() -> None:
    hidden = torch.tensor([[[1.0, 1.0], [3.0, 5.0], [100.0, 100.0]]])
    mask = torch.tensor([[1, 1, 0]])
    assert torch.equal(mean_pool(hidden, mask), torch.tensor([[2.0, 3.0]]))
```

One text, three tokens, the third is padding. The average of [1, 1] and [3, 5] is [2, 3]. The [100, 100] is ignored.

The mask counts `[CLS]` and `[SEP]` as real tokens, so their vectors are part of the average.

The probe is where it is called.

`training/probe.py`, function `embed`:

```python
        mask = (ids != PAD_ID).long()
        vectors[indices] = mean_pool(encoder(ids, mask), mask).float().cpu().numpy()
```

The same mask goes to the encoder (to hide padding from attention) and to `mean_pool` (to leave padding out of the average).

### 10.4 What goes wrong without it

Without the mask in the average, the test example would give [34.67, 35.33]: the padding would dominate. In real use the effect is quieter and worse: a text's vector would shift depending on how much padding its batch needed. `test_embed_keeps_the_order_and_ignores_batching` in `tests/test_probe.py` guards the whole path by embedding the same texts in one batch of 4 and one at a time, and requiring the same vectors within 0.00001.

Without the clamp, a text with no real tokens would produce NaN. Section 6.5 explains why that cannot happen through today's callers, and why the guard is there anyway.

## 11. The masked token head and sharing the embedding table (weight tying) (CON-039)

### 11.1 The idea

Pretraining hides some tokens and asks the model to guess them ([chapter 07](07-pretraining.md)). The encoder gives a 256 number vector at each hidden position. Something has to turn that vector into 16,000 scores, one per token in the vocabulary. That something is the **head**.

The plain way is a 16,000 row matrix: one row of weights per token, and the score of a token is the dot product of its row with the vector. But the model already has a 16,000 row matrix whose rows describe tokens: the token embedding table. **Weight tying** means using that same table for both jobs. On the way in, row 4,821 is "the vector for token 4,821". On the way out, the score for token 4,821 is "how close is the predicted vector to row 4,821".

### 11.2 Why it matters here

A separate output matrix would be 16,000 × 128 = 2,048,000 parameters, about 39% on top of a 5.26 million parameter encoder. Those weights would be trained for days and then left behind: the probe loads only the encoder's weights from a checkpoint, as section 11.3 shows.

With tying, the head adds only 49,152 parameters of its own. And every prediction the head makes sends a learning signal into the same table the encoder reads from, so the table is trained from both ends.

### 11.3 How this project does it

`training/encoder.py`, class `MaskedTokenHead`:

```python
        self.transform = nn.Sequential(
            nn.Linear(config.hidden_size, config.embedding_size),
            nn.GELU(),
            nn.LayerNorm(config.embedding_size),
        )
        self.embeddings = embeddings
        self.bias = nn.Parameter(torch.zeros(config.vocab_size))
        self.apply(_init_linear)

    def forward(self, hidden: Tensor) -> Tensor:
        """hidden: (N, H), only the positions being predicted. Returns (N, vocab)."""
        return self.transform(hidden) @ self.embeddings.token.weight.T + self.bias
```

1. The encoder's vectors are 256 wide and the table's rows are 128 wide (section 3), so they cannot be compared directly. `self.transform` brings the vector down to 128, with a GELU and a layer norm.
2. `self.embeddings.token.weight` is the token table, (16000, 128). `.T` flips it to (128, 16000). The `@` computes the dot product of each predicted vector with every row of the table at once: (N, 128) times (128, 16000) gives (N, 16000).
3. `self.bias` adds one number per token, 16,000 in all. It lets the model score common tokens higher regardless of context.

The outputs are raw scores, called logits. Turning them into a loss is [chapter 07](07-pretraining.md).

The sharing is set up where the pretraining model is built.

`training/pretrain.py`, class `MaskedLanguageModel`:

```python
        self.encoder = Encoder(config)
        self.head = MaskedTokenHead(config, self.encoder.embeddings)
...
        hidden = self.encoder(corrupted, mask)
        # Pick out the hidden positions before the vocabulary sized layer.
        # Scoring all 16,000 tokens at every position would cost far more
        # than the encoder itself, for outputs nobody looks at.
        logits = self.head(hidden[chosen]).float()
```

The head is handed `self.encoder.embeddings`, the encoder's own object, not a copy. Measured: in a `MaskedLanguageModel`, `head.embeddings.token.weight is encoder.embeddings.token.weight` is `True`.

`hidden[chosen]` keeps only the hidden positions, which is why the head's input is (N, H) and not (B, T, H). The arithmetic behind the comment: a full batch is 128 texts of 128 tokens, 16,384 positions. Scoring all of them is 16,384 × 16,000 = 262 million numbers per step. About 15% of positions are hidden, so the head computes about 39 million.

Two things to know when counting parameters:

- `count_parameters(head)` on its own returns 2,113,792, because the shared `Embeddings` module is registered inside the head and gets counted. The head's own share is 2,113,792 minus 2,064,640 = 49,152. Counting the whole `MaskedLanguageModel` counts each tensor once. Measured: 5,306,368, which is 5,257,216 + 49,152.
- A saved checkpoint lists the table under two names, `encoder.embeddings.token.weight` and `head.embeddings.token.weight`. The probe keeps only the first.

`training/probe.py`, function `load_encoder`:

```python
    prefix = "encoder."
    weights = {k[len(prefix) :]: v for k, v in state["model"].items() if k.startswith(prefix)}
    encoder.load_state_dict(weights)
```

Only names starting with `encoder.` are loaded. The head's transform and bias are dropped.

The test checks the count for the tiny config.

`tests/test_encoder.py`, in `test_masked_token_head_shares_the_embedding_table`:

```python
    names = [name for name, _ in head.named_parameters()]
    shared = count_parameters(embeddings)
    # Counted once inside the encoder; the head adds only its small transform and a bias.
    assert count_parameters(head) - shared == 16 * 8 + 8 + 2 * 8 + TINY.vocab_size
    assert "embeddings.token.weight" in names
```

For the tiny config (hidden 16, embedding 8, vocabulary 50) the head's own parameters are 16 × 8 weights, 8 biases, 2 × 8 for the layer norm and 50 for the output bias: 202. If someone added a full output matrix to the head, this number would change and the test would fail.

A second test, `test_gradients_reach_every_parameter`, runs a backward pass through encoder and head and asserts that no encoder parameter is left without a gradient.

### 11.4 What goes wrong without it

Passing a fresh `Embeddings(config)` to the head would not crash. The shapes are the same. The model would silently gain 2,064,640 parameters, the output table would be trained separately from the input table, and the encoder's table would only learn from the input side. The tests in `tests/test_encoder.py` would not notice, since they build encoder and head from the same object themselves, and `tests/test_pretrain.py` has no check on the sharing. The protection is the one line in `MaskedLanguageModel.__init__` that passes `self.encoder.embeddings`.

## 12. Weight initialisation

### 12.1 The idea

Before training, every weight needs a starting value. All zeros does not work: every unit would compute the same thing and receive the same update for ever. Large random numbers do not work either: the model would start out confidently wrong. The usual answer is small random numbers.

### 12.2 Why it matters here

The first thing the model does is guess hidden tokens. A model that knows nothing should spread its guess evenly over the 16,000 tokens. The loss of a perfectly even guess is the natural logarithm of 16,000, which is 9.68 (the loss is explained in [chapter 07](07-pretraining.md)). A good initialisation starts there. A bad one starts much higher and spends its first steps undoing its own noise.

### 12.3 How this project does it

`training/encoder.py`:

```python
def _init_linear(module: nn.Module) -> None:
    if isinstance(module, nn.Linear):
        nn.init.normal_(module.weight, std=0.02)
        nn.init.zeros_(module.bias)
```

`Encoder.__init__` and `MaskedTokenHead.__init__` both end with `self.apply(_init_linear)`. `apply` calls the function on every module inside, however deeply nested. The function acts only on linear layers: weights drawn from a bell curve with a spread of 0.02, biases set to zero.

| What | Starting value | Set by |
|---|---|---|
| Token and position tables | Bell curve, spread 0.02 | The two `nn.init.normal_` lines in `Embeddings.__init__` (section 2.3) |
| Every linear layer's weights | Bell curve, spread 0.02 | `_init_linear` |
| Every linear layer's biases | 0 | `_init_linear` |
| Layer norm scale and shift | 1 and 0 | PyTorch's default, left alone |
| The head's output bias | 0 | `torch.zeros(config.vocab_size)` |

Because `_init_linear` ignores anything that is not a linear layer, an `Embeddings` object shared between two networks is not initialised a second time when the second network is built.

The value 0.02 is common in transformer code. Where it was first published is not verified here.

### 12.4 What goes wrong without it

Measured, on a freshly built `MaskedLanguageModel` with the default config, in evaluation mode, on one batch of 8 texts of 64 random tokens with 74 positions hidden:

| Initialisation | Loss before any training |
|---|---|
| The project's (spread 0.02) | 9.681 |
| PyTorch's defaults for the same layers | 45.9 |

The project's start is within 0.002 of the even guess value 9.680. With PyTorch's defaults, the embedding table has a spread of 1 (measured: 0.9999), fifty times larger. Since the head scores tokens by dot product with that same table, the scores start out large and random, and the model begins confidently wrong.

The log of the 120 step smoke run on this machine (`runs/smoke/log.jsonl`, not in git) is consistent with that: its first record, an average over steps 1 to 20, shows a loss of 9.37.

## 13. The parameter count, line by line

A parameter is one number that training can change. A linear layer from n inputs to m outputs has n × m weights and m biases. A layer norm of width n has 2 × n. An embedding table of r rows and n columns has r × n.

`tests/test_encoder.py`:

```python
def test_default_model_size() -> None:
    # 2,048,000 token vectors + 16,384 positions + 256 embedding norm
    # + 33,024 projection + 4 blocks of 789,760 + 512 final norm.
    assert count_parameters(Encoder(EncoderConfig())) == 5_257_216
```

First, one block:

| Part of a block | Calculation | Parameters |
|---|---|---|
| `attention_norm` | 2 × 256 | 512 |
| `attention.query` | 256 × 256 + 256 | 65,792 |
| `attention.key` | 256 × 256 + 256 | 65,792 |
| `attention.value` | 256 × 256 + 256 | 65,792 |
| `attention.out` | 256 × 256 + 256 | 65,792 |
| `feed_forward_norm` | 2 × 256 | 512 |
| `feed_forward`, first linear | 256 × 1024 + 1024 | 263,168 |
| `feed_forward`, second linear | 1024 × 256 + 256 | 262,400 |
| **One block** | | **789,760** |

Then the whole encoder:

| Part | Calculation | Parameters | Running total |
|---|---|---|---|
| Token table | 16,000 × 128 | 2,048,000 | 2,048,000 |
| Position table | 128 × 128 | 16,384 | 2,064,384 |
| Embedding norm | 2 × 128 | 256 | 2,064,640 |
| Projection | 128 × 256 + 256 | 33,024 | 2,097,664 |
| 4 blocks | 4 × 789,760 | 3,159,040 | 5,256,704 |
| Final norm | 2 × 256 | 512 | **5,257,216** |

The total matches the test. I also printed the size of every parameter tensor in the built model, and each line of both tables matches (measured).

Where the weight is:

- The embeddings (first three lines) are 2,064,640, which is 39% of the model.
- The four blocks are 3,159,040, which is 60%.
- The projection and the final norm together are under 1%.
- Heads, GELU and dropout have no parameters at all.

During pretraining the head adds 49,152 (32,768 + 128 for its linear layer, 256 for its layer norm, 16,000 for its bias), for 5,306,368 in total.

Look at the running total one line above the end: 5,256,704. That is the number in the plan. See the next but one section.

As plain arithmetic, 5,257,216 numbers at 4 bytes each (32 bit floats) are 21.0 MB. That is not a measured file size. No model file has been exported.

## 14. What has and has not been run

| Statement | Status |
|---|---|
| The 10 tests in `tests/test_encoder.py` pass | Run for this chapter with `uv run pytest tests/test_encoder.py`, on CPU |
| The encoder runs on a GPU (NVIDIA or Apple) | Not on NVIDIA. On the owner's Mac the Apple GPU crashed inside PyTorch on the first linear layer (BUG-009 in [chapter 13](13-bugs-and-known-gaps.md)), so `pick_device` in `training/pretrain.py` now uses the CPU there. Only the CPU branch has trained anything (GAP-002) |
| Attention in 16 bit floats | Not run. It is only switched on for NVIDIA GPUs |
| The encoder has been trained | Only a 120 step smoke run (`runs/smoke/`, not in git). The planned run is 100,000 steps, so that is about a thousandth of it. Nothing in this chapter is a statement about what a trained model has learned |
| Export to ONNX | Not built. No tracked file in the repository mentions ONNX (checked with `git grep`). The hand written attention is described in a code comment as being for export, but nothing uses it for that yet |
| Replaced token detection sharing the `Embeddings` module | Built. `ReplacedTokenDetector` in `training/pretrain.py` passes `embeddings=self.encoder.embeddings` to a second `Encoder` a quarter of the width (hidden size 64, feed forward size 256, 1 head for the default configuration). `test_generator_is_a_quarter_of_the_width_and_shares_the_embeddings` in `tests/test_rtd.py` checks the sharing on a tiny model. Tested on a CPU only, and the long run has not started. The method is taught in [chapter 07](07-pretraining.md) (CON-060) |
| The design choices beat their alternatives (narrow table, 4 heads, norm before, GELU, residuals) | Not measured. Only this one design has been built |

How the encoder gets trained is [chapter 07](07-pretraining.md). The tools and rules around the code are in [chapter 12](12-tech-stack-and-working-rules.md).

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` section 5 says the encoder has 5,256,704 parameters. The code (`training/encoder.py`) has 5,257,216, and `test_default_model_size` in `tests/test_encoder.py` asserts that number. The difference is 512: the final layer norm, `self.norm = nn.LayerNorm(config.hidden_size)` in `Encoder.__init__`. The plan's figure is the sum of everything else (section 13). The code is what runs. Rounded, both are the "5.26 million" of plan section 1.

> **Docs and code differ.** The comment in `SelfAttention.__init__` says of the fused attention: "Training uses it; export and the tests can turn it off." There is no export code at commit 0c7b942. Only two tests call `set_fused_attention`.

Observations:

- **The two attention paths disagree on a text with no real token.** The hand written path averages the padding values and the fused path returned zeros (PyTorch 2.15.0, CPU). Both are finite and `mean_pool` returns zeros either way, so no result changes. The agreement test does not cover this case, and the all padding test covers only the hand written path (section 6.5). This is not yet listed in [chapter 13](13-bugs-and-known-gaps.md).
- **The docstring of `Block` says the residual "is what lets gradients reach the early layers".** A gradient measurement at initialisation did not show that for this model (section 7.4). It may still matter during training; that was not tested.
- **Plan section 5 expects a float export of "about 10.5 MB".** 5,257,216 numbers at 4 bytes are 21.0 MB; 10.5 MB matches 2 bytes per number. This cannot be settled until export exists.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-030 | Token and position embeddings | [Section 2](#2-token-and-position-embeddings-con-030) |
| CON-031 | The narrow embedding table projected up to the hidden size, and what it saves | [Section 3](#3-the-narrow-embedding-table-projected-up-to-the-hidden-size-con-031) |
| CON-032 | Scaled dot product attention: queries, keys, values, the scaling, the softmax | [Section 4](#4-scaled-dot-product-attention-queries-keys-values-the-scaling-the-softmax-con-032) |
| CON-033 | Several attention heads | [Section 5](#5-several-attention-heads-con-033) |
| CON-034 | The attention mask: padding, the finite large negative number, the all padding row | [Section 6](#6-the-attention-mask-padding-the-finite-large-negative-number-the-all-padding-row-con-034) |
| CON-035 | Residual connections | [Section 7](#7-residual-connections-con-035) |
| CON-036 | Layer normalisation and why it comes before each sub-layer here | [Section 8](#8-layer-normalisation-and-why-it-comes-before-each-sub-layer-here-con-036) |
| CON-037 | The feed forward network and GELU | [Section 9](#9-the-feed-forward-network-and-gelu-con-037) |
| CON-038 | Mean pooling: one vector per text | [Section 10](#10-mean-pooling-one-vector-per-text-con-038) |
| CON-039 | The masked token head and sharing the embedding table (weight tying) | [Section 11](#11-the-masked-token-head-and-sharing-the-embedding-table-weight-tying-con-039) |

All concept ids across the folder are listed in [chapter 14](14-concept-index.md).

## Check your understanding

1. `test_all_padding_row_gives_finite_numbers` calls `model.set_fused_attention(False)` before running the model. What does that tell you about what the test proves, and what would happen in the hand written path if the fill value were minus infinity?
2. Someone deletes `self.norm` from `Encoder` and returns `x` straight from the last block. Which test fails, by how many parameters, and what changes for the code that reads the encoder's output?
3. With `heads=8` in place of `heads=4`, how many parameters does the encoder gain or lose, and which two numbers inside attention change?
4. In `SelfAttention.forward`, why is the dropout rate computed as `self.dropout if self.training else 0.0` and not just passed as `self.dropout`?
5. A colleague builds the pretraining model with `MaskedTokenHead(config, Embeddings(config))`. Nothing crashes. What is now different, and what would you look at to notice?
6. Why does the feed forward network need the GELU between its two linear layers, and why does it need no mask?

<details>
<summary>Answers</summary>

1. The test proves finiteness only for the hand written `attention` function in `training/encoder.py`. The fused path is not pinned by any test for this case; a measurement for this chapter found it finite on PyTorch 2.15.0 on CPU, and different from the hand written result (section 6.5). With minus infinity, the softmax of an all padding row is 0 divided by 0, which is NaN, and `mean_pool` cannot remove it because NaN times 0 is NaN (section 6.4).
2. `test_default_model_size` in `tests/test_encoder.py` fails: the count drops by 512 to 5,256,704, the number in `PLAN.md`. With the norm before each sub-layer, nothing else rescales the main path, so the head and `mean_pool` would receive vectors whose scale drifts with every block (section 8.3 shows lengths of 3.56 growing to 5.36 at initialisation).
3. None. The query, key, value and out layers are 256 by 256 whatever the number of heads (section 5.3). Each head would work with 32 numbers in place of 64, and the scaling divisor `math.sqrt(query.shape[-1])` would be the square root of 32 in place of 8.
4. Both `F.dropout` in the hand written `attention` function and `dropout_p` in the fused call apply dropout whenever the rate is above zero, whether or not the model is in evaluation mode. Passing 0.0 outside training is what switches it off (section 4.4). Without it, results in evaluation mode would be random.
5. The head has its own token table, so the model has 2,064,640 more parameters and the encoder's table no longer learns from the output side (section 11.4). Compare `count_parameters` of the whole model with 5,306,368, or check that `head.embeddings.token.weight is encoder.embeddings.token.weight`. The existing tests would not catch it, because they build both parts from one `Embeddings` object.
6. Two linear layers with nothing between them multiply into a single linear layer, so 525,568 parameters would do the work of one 256 by 256 matrix (section 9.4). It needs no mask because it processes each token's vector alone; no token reads another, so padding cannot leak through it (section 9.3).

</details>
