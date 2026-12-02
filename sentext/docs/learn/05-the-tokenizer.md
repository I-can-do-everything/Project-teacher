# 05. The tokenizer

What you will learn:

- Why the model reads pieces of words, and not whole words or single characters
- How byte pair encoding (BPE) learns its pieces, followed by hand on four short words
- How raw text is cleaned and cut into words before any merge happens
- Why only 300 characters are allowed in, and the two ways a text can produce `[UNK]`
- How the fast trainer avoids recounting the corpus after every merge, and why a slow trainer sits next to it
- What the five special tokens are for and why their ids never move
- How a text becomes a list of ids at run time: merge ranks, the word cache, `max_length`
- What is inside `tokenizer.json` and how the shipped file was made

Before this, read: [chapter 01](01-the-big-picture.md) (where the tokenizer sits in the whole tool) and [chapter 04](04-neural-network-foundations.md) (why a model needs numbers, not text).

---

## 1. Where the tokenizer sits

A neural network cannot read letters. It reads whole numbers, each one naming an entry in a fixed list. The tokenizer is the part that turns a text into those numbers. The entries are called tokens, the list is the vocabulary, and a token's position in the list is its id.

Here is one review going through every step, with the ids the shipped tokenizer gives (I ran `Tokenizer.load(...).encode(...)` on the file in the repository at commit 0c7b942):

```text
"Great!! Didn't expect THAT."
   |  normalize: fold odd characters, control characters to spaces, lowercase
"great!! didn't expect that."
   |  split_words: cut into words, cap each at 64 characters
great   !   !   didn   '   t   expect   that   .
   |  word_to_symbols: single characters, the last one marked as the end of the word
g r e a t</w>     !</w>     ...
   |  merges: glue pairs back together, earliest learned merge first
great</w>  !</w>  !</w>  didn</w>  '</w>  t</w>  expect</w>  that</w>  .</w>
   |  look each piece up in the vocabulary, [CLS] in front, [SEP] behind
2  500  5  5  857  11  93  1913  409  18  3
```

The work is split over two files:

| Job | File | When it runs |
|---|---|---|
| Encoding: text to ids, with a list of merges that already exists | `src/sentext/bpe.py` | Every time the tool reads text, and during training |
| Learning: finding the merges from a corpus | `training/bpe_train.py` | Once, on the build machine |

The encoder lives inside the installed package and imports only the Python standard library (`itertools`, `json`, `re`, `unicodedata`, `pathlib`). The trainer lives under `training/` and borrows the text splitting from the package. Its import line says so.

`training/bpe_train.py`:

```python
from sentext.bpe import SPECIAL_TOKENS, Tokenizer, split_words, word_to_symbols
```

There is one definition of "what a word is", used by both sides. If training cut text one way and the installed tool cut it another way, the model would be shown pieces it never saw while learning. [Chapter 12](12-tech-stack-and-working-rules.md) covers the rule that `training/` may import the package but never the other way round.

## 2. Subword tokenization (CON-020)

### 2.1 The idea

There are three obvious choices for what a token could be.

| Token is | Vocabulary | Length of a text in tokens | A word never seen before |
|---|---|---|---|
| A whole word | Very large and never complete | Short | Has no entry at all |
| A single character | Tiny | Long | Always works |
| A piece of a word (a subword) | A size you pick | In between | Falls back to smaller pieces |

Subword tokenization takes the third row. Common words get one token each. Rare words are spelled out of a few smaller pieces that are themselves common. In the worst case a word is spelled letter by letter, so nothing ordinary is ever unknown.

An everyday comparison: a dictionary does not print "unhelpfulness" as a separate headword with nothing in common with "helpful". A reader who knows "un", "helpful" and "ness" can work it out. Subword tokens let the model do the same.

### 2.2 Why it matters here

Two numbers from this project show the squeeze from both sides.

**Whole words are too many.** The trainer counted 555,416 distinct words in the first 1,500,000 corpus documents. Every token needs its own row of learned numbers in the model. Each row is 128 numbers wide (`embedding_size` in `training/encoder.py`). A row per distinct word would be 555,416 x 128 = 71,093,248 numbers. With 16,000 tokens it is 16,000 x 128 = 2,048,000. That is arithmetic, not a measurement. And the word list would still be incomplete: review text keeps producing new typos, product names and stretched words.

**Characters are too slow.** The model reads at most 128 positions per text (`max_length` in `training/encoder.py`). The sentence "The battery lasts all day and the screen is lovely." is 51 characters, so a character model would spend 51 of its 128 positions on it. The shipped tokenizer spends 11 (13 with the start and end markers). A character model also has to learn from scratch that b, a, t, t, e, r, y next to each other mean one thing.

### 2.3 How this project does it

The project uses byte pair encoding with a vocabulary of 16,000 tokens. Sections 3 to 8 go through each part. Here is what the result looks like, from the shipped `src/sentext/assets/models/tokenizer.json` (I ran each of these through `Tokenizer.encode`):

| Text | Tokens |
|---|---|
| `battery` | `battery</w>` |
| `batteries` | `batteries</w>` |
| `battry` (a typo) | `bat` `try</w>` |
| `unreturnable` | `un` `retur` `n` `able</w>` |
| `loooove` | `loo` `oo` `ve</w>` |
| `zxqv` (nonsense) | `z` `x` `q` `v</w>` |

The `</w>` on the last piece marks the end of a word. Section 3 explains it.

### 2.4 What goes wrong without it

With whole words, the typo `battry` would have no entry and the model would see a blank where the most important word of the review was. With characters, most reviews would not fit in 128 positions and would be cut off. With subwords, `battry` still reaches the model as two known pieces, which is not perfect but is far from nothing.

## 3. Normalisation and word splitting (CON-023)

### 3.1 The idea

Before any merge is learned or applied, the text is cleaned and cut into words. Three reasons:

1. The same word should always look the same. "Great", "GREAT" and "great" typed with full width letters should all end up as `great`.
2. Merges are learned inside words only. A token never spans two words, which keeps the number of things to count small.
3. Junk that carries no meaning should not take up room in the vocabulary.

### 3.2 Why it matters here

sentext profiles text that people upload: reviews, comments, support tickets. That text has mixed case, emoji, characters pasted from other systems and stray bytes from scraping. Whatever cleaning is done at training time must be done identically at run time, which is why all of it lives in three small functions in the package.

### 3.3 How this project does it

`src/sentext/bpe.py`, the constants:

```python
END_OF_WORD = "</w>"

# A run of letters, digits and underscores is one word. Anything else that is
# not whitespace (punctuation, an emoji) is a word of its own.
_WORD_RE = re.compile(r"\w+|[^\w\s]")

# URLs and base64 blobs would otherwise fill the cache with one-off entries.
MAX_WORD_CHARS = 64
```

`src/sentext/bpe.py`, functions `normalize`, `split_words` and `word_to_symbols`:

```python
_CONTROL_TO_SPACE = {code: " " for code in [*range(0x20), *range(0x7F, 0xA0)]}


def normalize(text: str) -> str:
    """Fold compatibility characters (full width letters and so on) and lowercase."""
    return unicodedata.normalize("NFKC", text).translate(_CONTROL_TO_SPACE).lower()


def split_words(text: str) -> list[str]:
    """Normalise ``text`` and split it into the words that merges are learned within."""
    return [word[:MAX_WORD_CHARS] for word in _WORD_RE.findall(normalize(text))]


def word_to_symbols(word: str) -> list[str]:
    """Split a word into characters, marking the last one as the end of the word."""
    return [*word[:-1], word[-1] + END_OF_WORD]
```

Six things happen, in this order.

**1. NFKC.** Unicode often has several characters that look alike or mean the same thing. There is a full width "Ａ" used in East Asian text next to the plain "A". There is a single character for the "ﬁ" ligature next to "f" followed by "i". There is a circled "①" next to "1". Unicode defines a standard way to fold these onto one form, which it calls Normalization Form KC, or NFKC. Python does it with `unicodedata.normalize("NFKC", text)`. I ran `normalize` on a string holding the ligature, the circled digit, full width letters, an ideographic space (U+3000) and a no-break space (U+00A0), and got plain `fine 1 full width x` back. The test `test_split_words_folds_full_width_characters` in `tests/test_bpe.py` pins the full width case.

**2. Control characters become spaces.** Control characters are the invisible codes below 32 (null bytes, the escape character, tab, newline) and from 127 to 159. `_CONTROL_TO_SPACE` is a lookup table from each of those code points to a space, and `str.translate` applies it. They become spaces and are not deleted, so two words separated only by a tab stay two words.

**3. Lowercase.** `.lower()` runs last. The model never sees capitals. That removes the capitalised copies of every word from the vocabulary, at the price of losing the difference between "THAT" and "that".

**4. The word regex.** `\w+|[^\w\s]` reads: either a run of word characters, or exactly one character that is neither a word character nor whitespace. In Python a word character is a letter or digit in any script, or an underscore. So:

| Input | Words |
|---|---|
| `Great!! Didn't expect THAT.` | `great` `!` `!` `didn` `'` `t` `expect` `that` `.` |
| `well-made snake_case_name 3.5mm` | `well` `-` `made` `snake_case_name` `3` `.` `5mm` |
| a thumbs up with a skin tone | two words: the thumb and the skin tone character |

The first row is the test `test_split_words_lowercases_and_separates_punctuation`. I ran the other two. Whitespace is thrown away completely: it only separates words. Each punctuation mark and each emoji is a word of its own, one character long.

**5. The 64 character cap.** `word[:MAX_WORD_CHARS]` keeps the first 64 characters of each word and drops the rest. I checked: a run of 70 `x` characters comes out as one word of 64. This bounds the size of any cache key and the work the merge loop does on one word (section 8).

**6. The end of word marker.** `word_to_symbols` turns a word into a list of single characters and glues `</w>` onto the last one. `low` becomes `l`, `o`, `w</w>`. A one character word such as `!` becomes the single symbol `!</w>`. The marker does two jobs:

- It keeps "the end of a word" and "the middle of a word" apart. `est</w>` (as in "newest") and `est` (as in "estimate") are different tokens with different meanings to the model.
- It is the only record of where words stopped, since whitespace is gone. `Tokenizer.decode` turns every `</w>` back into a space.

### 3.4 What goes wrong without it

Without lowercasing and NFKC, the vocabulary would spend slots on "Great", "GREAT" and full width copies of common words. Without the marker, decoding could not tell `low est` from `lowest`. Before commit c594e9e, `normalize` did not replace control characters, and the first training run spent about a dozen base symbols on them; [chapter 13](13-bugs-and-known-gaps.md) tells that story as BUG-002.

One limit to know about: `decode` is lossy on purpose. Its docstring says "case and original spacing are gone". Decoding the ids of the example gives `great ! ! didn ' t expect that .`. The tool never needs to rebuild the original text from ids, so this costs nothing.

## 4. Byte pair encoding: how merges are learned (CON-021)

### 4.1 The idea

Start with every word split into single characters. Then repeat one step:

1. Count every pair of neighbouring symbols across all words.
2. Take the most common pair and glue it into one new symbol, everywhere it occurs.
3. Add the new symbol to the vocabulary and write the pair down in a list.

Stop when the vocabulary has reached the size you want. The list of pairs, in the order they were chosen, is called the merges. That list is the whole tokenizer: to encode a new text later, you replay the same merges.

The method needs no dictionary and no grammar. Pieces that occur often get glued, so common words and common endings become single tokens without anyone naming them.

The name: "byte pair encoding" comes from a data compression method that replaced the most common pair of bytes with a new byte, and was later adapted for splitting words. That history is not in this project's sources, so treat it as not verified. One thing is certain from the code: this implementation merges Unicode characters, not bytes. `word_to_symbols` splits a Python string into characters.

### 4.2 Why it matters here

The project's rule is that every model is trained in its own repository ([chapter 01](01-the-big-picture.md)). A tokenizer is a trained thing too, so it is written and trained here and not downloaded. BPE fits that rule well because the whole algorithm is a counting loop that can be checked by hand, which the next section does.

### 4.3 A worked example by hand

Take a corpus of four distinct words, with how often each occurs:

| Word | Count | Symbols at the start |
|---|---|---|
| low | 5 | `l` `o` `w</w>` |
| lower | 2 | `l` `o` `w` `e` `r</w>` |
| newest | 6 | `n` `e` `w` `e` `s` `t</w>` |
| widest | 3 | `w` `i` `d` `e` `s` `t</w>` |

The starting vocabulary is the 5 special tokens (section 7) plus the 11 distinct symbols: `d`, `e`, `i`, `l`, `n`, `o`, `r</w>`, `s`, `t</w>`, `w`, `w</w>`. Notice that `w` and `w</w>` are separate entries.

Now count pairs. Each word contributes its count to every pair inside it. The pair (`e`, `s`) is in "newest" (6) and "widest" (3), so it scores 9. The full starting table:

| Pair | Count | Pair | Count |
|---|---|---|---|
| (`e`, `s`) | 9 | (`o`, `w</w>`) | 5 |
| (`s`, `t</w>`) | 9 | (`d`, `e`) | 3 |
| (`w`, `e`) | 8 | (`i`, `d`) | 3 |
| (`l`, `o`) | 7 | (`w`, `i`) | 3 |
| (`e`, `w`) | 6 | (`e`, `r</w>`) | 2 |
| (`n`, `e`) | 6 | (`o`, `w`) | 2 |

**Merge 1.** Two pairs tie at 9. The rule for ties is "the pair that sorts first wins" (section 6.4), and `e` sorts before `s`, so (`e`, `s`) wins. The new token is `es`. "newest" becomes `n` `e` `w` `es` `t</w>` and "widest" becomes `w` `i` `d` `es` `t</w>`.

**Merge 2.** Count again. The pair (`s`, `t</w>`) has vanished, because every `s` is now inside `es`. The pair (`w`, `e`) has dropped from 8 to 2, because the `w` in "newest" is now followed by `es`. A new pair (`es`, `t</w>`) scores 9 and wins. The new token is `est</w>`.

**Merge 3.** (`l`, `o`) is now on top with 7. The new token is `lo`.

**Merge 4.** Three pairs tie at 6: (`e`, `w`), (`n`, `e`) and (`w`, `est</w>`). (`e`, `w`) sorts first. The new token is `ew`.

The whole run, which I checked by running `train` and `train_naive` from `training/bpe_train.py` on these four words (both give this list):

| # | Pair merged | Count | New token | Words that changed |
|---|---|---|---|---|
| 1 | `e` + `s` | 9 | `es` | `n e w es t</w>`, `w i d es t</w>` |
| 2 | `es` + `t</w>` | 9 | `est</w>` | `n e w est</w>`, `w i d est</w>` |
| 3 | `l` + `o` | 7 | `lo` | `lo w</w>`, `lo w e r</w>` |
| 4 | `e` + `w` | 6 | `ew` | `n ew est</w>` |
| 5 | `ew` + `est</w>` | 6 | `ewest</w>` | `n ewest</w>` |
| 6 | `n` + `ewest</w>` | 6 | `newest</w>` | `newest</w>` |
| 7 | `lo` + `w</w>` | 5 | `low</w>` | `low</w>` |
| 8 | `d` + `est</w>` | 3 | `dest</w>` | `w i dest</w>` |
| 9 | `i` + `dest</w>` | 3 | `idest</w>` | `w idest</w>` |
| 10 | `w` + `idest</w>` | 3 | `widest</w>` | `widest</w>` |
| 11 | `e` + `r</w>` | 2 | `er</w>` | `lo w er</w>` |
| 12 | `lo` + `w` | 2 | `low` | `low er</w>` |
| 13 | `low` + `er</w>` | 2 | `lower</w>` | `lower</w>` |

After merge 13 every word is a single token, no pairs are left, and training stops. The vocabulary has 5 + 11 + 13 = 29 tokens.

Three things to notice:

- The most frequent word, "newest", became one token after six merges. Frequent words always end up whole.
- Odd leftovers such as `ewest</w>` and `idest</w>` stay in the vocabulary. BPE never removes a token.
- `low</w>` (the word "low") and `low` (the start of "lower") are two different tokens, made by two different merges. That is the end of word marker at work.

Now encode words this tiny tokenizer never saw (again run, not guessed):

| New word | Tokens |
|---|---|
| lowest | `low` `est</w>` |
| newer | `n` `ew` `er</w>` |
| slow | `s` `low</w>` |
| wide | `w` `i` `d` `[UNK]` |

"lowest" was never in the corpus, yet it comes out as two sensible pieces. "wide" ends in `[UNK]` because `e</w>` was never a symbol: in these four words, "e" never stood at the end. Section 5 comes back to that.

### 4.4 How this project does it

The reader of the corpus does not keep the text. It keeps one count per distinct word.

`training/bpe_train.py`, function `count_words`:

```python
def count_words(lines: Iterable[str]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for line in lines:
        counts.update(split_words(line))
    return counts
```

This is the first saving. The training corpus had 140,903,381 words but only 555,416 distinct ones, about 254 times fewer. A merge is worked out once per distinct word and weighted by the word's count, exactly as in the hand example.

The plain version of the loop is `train_naive`. It is the algorithm from section 4.1 with nothing added.

`training/bpe_train.py`, function `train_naive`:

```python
    while len(vocab) < vocab_size:
        counts: Counter[Pair] = Counter()
        for symbols, freq in zip(words, freqs, strict=True):
            for pair in _pairs(symbols):
                counts[pair] += freq
        if not counts:
            break
        # Most common pair wins. On a tie, the pair that sorts first.
        best = min(counts, key=lambda pair: (-counts[pair], pair))
        if counts[best] < min_pair_count:
            break
        words = [_apply_merge(symbols, best) for symbols in words]
        merges.append(best)
        vocab.append(best[0] + best[1])
```

Line by line:

- `words` is a list of symbol lists, one per distinct word. `freqs` holds the matching counts.
- The two `for` loops recount every pair in every word, from zero, on every pass.
- `min(..., key=(-count, pair))` picks the highest count, and on a tie the pair that sorts first.
- There are three ways out. The vocabulary is full (`vocab_size`). There are no pairs left (the hand example ended this way). Or the best pair occurs fewer than `min_pair_count` times, which defaults to 2: a pair seen once is not a pattern. The test `test_stops_early_when_no_pair_repeats` covers the last one.
- `_apply_merge` rewrites one word, and the pair goes onto `merges` and its glued form onto `vocab`.

`training/bpe_train.py`, function `_apply_merge`:

```python
def _apply_merge(symbols: list[str], pair: Pair) -> list[str]:
    left, right = pair
    merged: list[str] = []
    i = 0
    while i < len(symbols):
        if i + 1 < len(symbols) and symbols[i] == left and symbols[i + 1] == right:
            merged.append(left + right)
            i += 2
        else:
            merged.append(symbols[i])
            i += 1
    return merged
```

It walks the word left to right. Where it sees `left` followed by `right` it writes the glued symbol and skips two places. Otherwise it copies one symbol.

### 4.5 What goes wrong without it

Without learned merges there is no vocabulary. The choices left are the two that section 2 ruled out, or a tokenizer downloaded from somewhere else, which breaks the project's own rule. The loop above has a cost problem though, and section 6 deals with it.

## 5. The alphabet cap and [UNK] (CON-025)

### 5.1 The idea

BPE starts from single characters, so every distinct character in the corpus wants a place in the starting vocabulary. Scraped text contains a long tail of characters that occur a handful of times: letters from other scripts, rare symbols, one-off emoji. Giving each a slot would take slots away from useful merges.

So the trainer keeps only the most common characters, which this chapter calls the alphabet. Everything else maps to one shared token, `[UNK]`, short for unknown.

### 5.2 Why it matters here

The vocabulary is fixed at 16,000. A slot spent on a character that occurs five times in 140 million words is a slot not spent on a word piece that occurs thousands of times. And at run time, users will upload characters the trainer never saw. The tokenizer must give an answer for those and must not crash.

### 5.3 How this project does it

`training/bpe_train.py`, function `choose_alphabet`:

```python
def choose_alphabet(word_counts: Counter[str], size: int) -> set[str]:
    """The ``size`` most common characters. Rare ones would each cost a vocabulary slot."""
    chars: Counter[str] = Counter()
    for word, count in word_counts.items():
        for char in word:
            chars[char] += count
    # Sort by count, then by the character itself, so ties never depend on
    # the order the corpus happened to be read in.
    ranked = sorted(chars.items(), key=lambda item: (-item[1], item[0]))
    return {char for char, _ in ranked[:size]}
```

Each character is counted once per occurrence, weighted by its word's count. The list is sorted by count, with the character itself as the tie break, and the top `size` are kept. The default `size` is 300 (`alphabet_size=300` in `train`, and `--alphabet-size` on the command line).

`training/bpe_train.py`, function `_prepare`:

```python
    for word, count in sorted(word_counts.items()):
        cleaned = "".join(char if char in alphabet else UNKNOWN_CHAR for char in word)
        words.append(word_to_symbols(cleaned))
        freqs.append(count)
    base = sorted({s for symbols in words for s in symbols if UNKNOWN_CHAR not in s})
    return words, freqs, [*SPECIAL_TOKENS, *base]
```

`UNKNOWN_CHAR` is the Unicode replacement character, U+FFFD. Every character outside the alphabet is swapped for it. Then two filters keep it out of everything:

- `base`, the starting vocabulary, skips any symbol that contains it.
- `_pairs`, which lists the neighbouring pairs of a word, skips any pair that touches it, so it never takes part in a merge.

`training/bpe_train.py`, function `_pairs`:

```python
def _pairs(symbols: list[str]) -> list[Pair]:
    return [
        (left, right)
        for left, right in itertools.pairwise(symbols)
        if UNKNOWN_CHAR not in left and UNKNOWN_CHAR not in right
    ]
```

At encoding time there is no swap step. It is not needed. A rare character becomes a symbol on its own, no merge mentions it, and the final lookup has a fallback.

`src/sentext/bpe.py`, method `Tokenizer.encode_word`:

```python
        ids = tuple(self._ids.get(symbol, UNK_ID) for symbol in self._merge_word(word))
```

`self._ids` maps each token to its id. `.get(symbol, UNK_ID)` returns id 1 for anything that is not in the vocabulary. The letters around the rare character still merge with each other as usual.

**What the shipped vocabulary holds.** I loaded `src/sentext/assets/models/tokenizer.json` and counted:

| Fact | Value |
|---|---|
| Distinct characters in the base symbols | 300 (exactly the cap) |
| Base symbols | 353 |
| Characters present both inside words and at the end (`a` and `a</w>`) | 53 |
| Characters present only at the end of a word (punctuation, emoji) | 234 |
| Characters present only inside a word | 13 |

53 x 2 + 234 + 13 = 353. Punctuation marks and emoji are always one character words, so they exist only in the `</w>` form.

**Two ways to get `[UNK]`.** Both are real and both were run against the shipped file:

1. A character outside the alphabet. `日本語 ok` encodes to `[1, 1, 1, 1501]`: three unknowns, then `ok</w>`.
2. A character inside the alphabet, in a position never seen in training. `ï` is one of the 13 characters that only ever occurred inside a word. `naïve` encodes without any `[UNK]`. A word ending in `ï` gets `[UNK]` for its last symbol, because `ï</w>` is not in the vocabulary. The "wide" row in section 4.3 is the same effect.

The test that guards the first case uses a deliberately tiny alphabet of 20 so that the thumbs up falls outside it.

`tests/test_bpe.py`:

```python
def test_characters_outside_the_alphabet_become_unk() -> None:
    word_counts = count_words(REVIEWS)
    alphabet = choose_alphabet(word_counts, 20)
    tokenizer = train(word_counts, 200, alphabet_size=20)
    assert "👍" not in alphabet
    assert UNK_ID in tokenizer.encode("great 👍", add_special_tokens=False)
    # A word the tokenizer has never seen still encodes, piece by piece.
    assert UNK_ID not in tokenizer.encode("teat", add_special_tokens=False)
```

In the shipped vocabulary the thumbs up did make the top 300: `great 👍` encodes to `great</w>` and `👍</w>` with no `[UNK]`.

### 5.4 What goes wrong without it

Without the cap, rare characters crowd out useful merges. Without the `[UNK]` fallback, the first review containing an unseen character would raise a `KeyError` in the lookup and stop a whole profiling run.

There is a cost. `[UNK]` tells the model "something was here" and nothing more. A review written entirely in a script outside the alphabet reaches the model as a row of identical unknowns. That is a known limit of an English centred vocabulary, not a fault in the code.

## 6. The fast trainer (CON-022)

### 6.1 The idea

`train_naive` recounts everything after every merge. For the shipped vocabulary that would mean 15,642 merges, each walking all 555,416 distinct words twice (once to count, once to apply): about 17 billion word visits in pure Python. The module docstring of `training/bpe_train.py` says this "takes hours". That was not timed for this chapter.

Almost all of that work is wasted. In the hand example, merge 3 (`l` + `o`) changed "low" and "lower" and left "newest" and "widest" alone. Their pair counts could not have changed. So the fast trainer keeps the counts between merges and only repairs what a merge touched. It needs three things kept up to date:

| Structure | Holds | Answers the question |
|---|---|---|
| `counts` | pair to current count | How common is this pair right now? |
| `where` | pair to the set of words that might contain it | Which words do I need to rewrite for this merge? |
| `heap` | entries of (negated count, pair) | Which pair is the most common, without scanning all of them? |

A heap is a list kept in a special order so that the smallest item is always at the front. Adding an item or removing the front one takes a number of steps that grows with the logarithm of the list's length, where a full scan grows with the length itself. Python's `heapq` module provides it. It only knows how to hand out the smallest item, so the counts are stored negated: the smallest negated count is the largest count.

### 6.2 Why it matters here

The tokenizer has to be retrained whenever the corpus or the splitting rules change. A training run that takes hours makes people avoid retraining and live with a worse vocabulary. A run of under two minutes does not.

### 6.3 How this project does it

**Setting up.** Count once, and build the index and the heap from that count.

`training/bpe_train.py`, function `train`:

```python
    counts: Counter[Pair] = Counter()
    # Which words might contain a pair. Entries are never removed, so a word
    # listed here may no longer hold the pair; that is checked before merging.
    where: defaultdict[Pair, set[int]] = defaultdict(set)
    for index, symbols in enumerate(words):
        for pair in _pairs(symbols):
            counts[pair] += freqs[index]
            where[pair].add(index)

    # Python's heap pops the smallest item, so counts go in negated. The pair
    # itself is the tie break, which matches train_naive.
    heap: list[tuple[int, Pair]] = [(-count, pair) for pair, count in counts.items()]
    heapq.heapify(heap)
```

For the four word example (words sorted: low is 0, lower is 1, newest is 2, widest is 3), `where[("e", "s")]` is `{2, 3}` and `where[("w", "e")]` is `{1, 2}`.

**Picking the next merge.** Pop the front of the heap, and check that it is still true.

`training/bpe_train.py`, function `train`, the top of the loop:

```python
    while len(vocab) < vocab_size and heap:
        negated, best = heapq.heappop(heap)
        current = counts.get(best, 0)
        if current != -negated:
            # A stale entry: the count changed after this was pushed. The
            # up to date entry is already somewhere in the heap.
            continue
        if current < min_pair_count:
            break
```

This is the part that needs care. When a pair's count changes, the trainer does not go looking for its old entry in the heap. `heapq` has no cheap way to find or change an entry in the middle. It pushes a fresh entry with the new count and leaves the old one where it is. The old one is now a lie, and is called a stale entry. The check `current != -negated` catches it when it reaches the front: an entry is believed only if its count equals the live count in `counts`. Stale entries are thrown away one by one as they surface.

Once a pair has been merged its count is zero and it is deleted from `counts`, so `counts.get(best, 0)` returns 0 and no leftover entry for it can ever match again.

The `min_pair_count` check can simply `break`. Entries come out in order of count, so if the best true one is below 2, every other one is as well.

**Applying the merge and repairing the counts.**

`training/bpe_train.py`, function `train`, the middle of the loop:

```python
        changed: set[Pair] = set()
        for index in where.pop(best, ()):
            symbols = words[index]
            merged = _apply_merge(symbols, best)
            if len(merged) == len(symbols):
                continue
            freq = freqs[index]
            for pair in _pairs(symbols):
                counts[pair] -= freq
                changed.add(pair)
            for pair in _pairs(merged):
                counts[pair] += freq
                where[pair].add(index)
                changed.add(pair)
            words[index] = merged
```

- `where.pop(best, ())` gives the words that might hold the pair, and removes the index entry, which will never be needed again.
- The word is rewritten with the same `_apply_merge` the slow trainer uses.
- `if len(merged) == len(symbols): continue` handles the second kind of staleness. The `where` sets only ever grow. A word can be listed under a pair it no longer holds, because an earlier merge swallowed one half of the pair. If the merge did not shorten the word, the pair was not there, and the word is skipped. In the example, `where[("w", "e")]` still lists "newest" after merge 1, although "newest" is by then `n e w es t</w>` and has no (`w`, `e`) left.
- For a word that did change, the repair is simple and blunt: take the word's count away from every pair of the old spelling, add it to every pair of the new spelling. Pairs that are in both cancel out. Words are at most 64 symbols, so recounting one whole word is cheap.

`training/bpe_train.py`, function `train`, the end of the loop:

```python
        for pair in changed:
            count = counts[pair]
            if count > 0:
                heapq.heappush(heap, (-count, pair))
            else:
                del counts[pair]
        merges.append(best)
        vocab.append(best[0] + best[1])
```

Every pair that was touched gets a fresh heap entry with its new count, or is deleted from `counts` if it dropped to zero.

**The example, traced.** I ran this loop on the four words with print statements added (in a scratch copy, the repository file was not changed). After merge 1 (`e` + `s`):

```text
deleted from counts:  (d, e)   (e, s)   (s, t</w>)
pushed:  (es, t</w>) 9   (w, es) 6   (e, w) 6   (n, e) 6
         (d, es) 3   (i, d) 3   (w, i) 3   (w, e) 2
still in the heap from before:  (s, t</w>) 9   (w, e) 8   and others

next pops:
  (es, t</w>) 9   live count 9   valid, becomes merge 2
  (s, t</w>)  9   live count 0   stale, skipped
  (w, e)      8   live count 2   stale, skipped
  (l, o)      7   live count 7   valid, becomes merge 3
```

The stale (`w`, `e`) entry said 8. The truth was 2, and a fresh entry saying 2 was already waiting further back in the heap. Nothing was lost by skipping the old one.

### 6.4 The tie break

Ties are common. The hand example had one on the very first merge. Both trainers must break them the same way, and the same way on every machine.

- The slow trainer uses `min(counts, key=lambda pair: (-counts[pair], pair))`.
- The fast trainer stores `(-count, pair)` in the heap.

Python compares tuples left to right. So in both, the higher count wins first, and on equal counts the pair that sorts first wins. Pairs are tuples of strings, compared by their left string and then their right string, character by character. That is why (`e`, `s`) beat (`s`, `t</w>`).

Without a fixed tie break the winner would depend on the order things happened to be stored in, which depends on the order the corpus was read. Two more places remove that dependence: `_prepare` walks `sorted(word_counts.items())`, and `choose_alphabet` sorts by count and then by character. A test proves the result.

`tests/test_bpe.py`:

```python
def test_training_does_not_depend_on_line_order() -> None:
    lines = random_corpus(7)
    shuffled = lines[:]
    random.Random(1).shuffle(shuffled)
    assert train(count_words(lines), 120).merges == train(count_words(shuffled), 120).merges
```

### 6.5 Why the slow trainer is kept

The fast trainer has two kinds of stale data and an incremental count. A mistake in any of them would not crash. It would produce a vocabulary that looks fine and is slightly wrong, and nobody would notice by reading the output.

The slow trainer's loop is fourteen lines with nothing clever in it (section 4.4 shows all of them). So it serves as the definition of the right answer, and the tests demand that the fast one matches it exactly, merge for merge.

`tests/test_bpe.py`:

```python
@pytest.mark.parametrize("seed", [0, 1, 2, 3])
@pytest.mark.parametrize("vocab_size", [40, 90, 400])
def test_fast_trainer_matches_naive_trainer(seed: int, vocab_size: int) -> None:
    word_counts = count_words(random_corpus(seed))
    fast = train(word_counts, vocab_size)
    naive = train_naive(word_counts, vocab_size)
    assert fast.merges == naive.merges
    assert fast.vocab == naive.vocab
```

That is 12 cases (4 seeds by 3 sizes). `random_corpus` builds made up words from seven letters, and its docstring gives the reason: "so pairs repeat and counts tie often". Ties and repeats are exactly where a stale entry bug would show. A second test, `test_fast_trainer_matches_naive_trainer_on_real_text`, does the same on the seven sample reviews at the top of the test file. I ran `uv run pytest tests/test_bpe.py` at commit 0c7b942: 26 passed.

### 6.6 What goes wrong without it

Without the fast trainer, retraining costs hours (by the docstring's estimate). Without the slow one beside it, a bug in the fast one has nothing to be compared against. The pattern is worth keeping for other projects: when you write a fast version of something, keep the obvious version and test one against the other.

## 7. Special tokens and their fixed ids (CON-024)

### 7.1 The idea

Some positions in the model's input are not text. The model needs a marker for "the text starts here", one for "the text ends here", one for "this slot is empty", one for "there was a character I do not know", and one for "a word has been hidden here, guess it". These markers are called special tokens. They sit in the vocabulary like any other token, but no text can produce them by accident.

### 7.2 Why it matters here

The ids of these five are written into other code as constants. The model's learned numbers are tied to them: after pretraining, row 4 of the model's token table means "hidden word" and nothing else. If a retrained tokenizer put them anywhere else, every trained model would be reading the wrong rows, and nothing would raise an error.

### 7.3 How this project does it

`src/sentext/bpe.py`:

```python
PAD, UNK, CLS, SEP, MASK = "[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"
SPECIAL_TOKENS = (PAD, UNK, CLS, SEP, MASK)
PAD_ID, UNK_ID, CLS_ID, SEP_ID, MASK_ID = range(5)
```

| Id | Token | Job | Who puts it there |
|---|---|---|---|
| 0 | `[PAD]` | Fills the end of shorter texts so a batch is a rectangle | Batching code, such as `training/pretrain.py` and `training/probe.py` |
| 1 | `[UNK]` | Stands in for a symbol that is not in the vocabulary | `Tokenizer.encode_word` (section 5) |
| 2 | `[CLS]` | Marks the start of a text | `Tokenizer.encode` |
| 3 | `[SEP]` | Marks the end of a text | `Tokenizer.encode`, and `training/data.py` between corpus documents |
| 4 | `[MASK]` | Replaces a token the model must guess during pretraining | `training/pretrain.py` |

[Chapter 06](06-the-transformer-encoder.md) explains what the model does with `[CLS]` and `[PAD]`. [Chapter 07](07-pretraining.md) explains `[MASK]`.

The ids are fixed in three places that back each other up.

First, the constants above: `range(5)` assigns 0 to 4 in the order of the names.

Second, the trainer always builds the vocabulary as `[*SPECIAL_TOKENS, *base]` (the last line of `_prepare`, shown in section 5.3), so the specials come first.

Third, the `Tokenizer` refuses any vocabulary that does not start that way.

`src/sentext/bpe.py`, method `Tokenizer.__init__`:

```python
        if tuple(vocab[: len(SPECIAL_TOKENS)]) != SPECIAL_TOKENS:
            raise ValueError("vocab must start with the special tokens, in order")
        if len(set(vocab)) != len(vocab):
            raise ValueError("vocab has duplicate tokens")
```

This runs on every load, so a hand edited or damaged `tokenizer.json` with the specials out of place fails at once. The tests `test_vocab_must_start_with_special_tokens` and `test_vocab_starts_with_special_tokens_and_has_no_duplicates` cover both sides.

**Text cannot forge a special token.** Suppose a review contains the literal characters `[MASK]`. `split_words` lowercases it and cuts it into three words: `[`, `mask`, `]`. I ran `[CLS] [MASK] hello` through the shipped tokenizer. The result holds id 2 once, at the very front, put there by `encode`. The typed "[CLS]" came out as `[</w>`, `c`, `ls</w>`, `]</w>` and the typed "[MASK]" as `[</w>`, `mask</w>`, `]</w>`. Id 4 does not appear. Every word that comes out of `split_words` is lowercased, and is either a run of letters, digits and underscores or one single other character. Merges never cross word boundaries. So no token built from text can hold a bracket next to a letter, let alone a capital one.

### 7.4 What goes wrong without it

If the ids could move, a model trained with `[MASK]` at 4 and run with it at 7 would treat some ordinary word piece as the mask signal. If text could forge them, an uploaded file could plant fake start and end markers in the middle of a row.

## 8. Encoding (CON-026)

### 8.1 The idea

Encoding replays the learned merges on new text. For each word: split it into characters, then keep gluing pairs in the same order the trainer learned them, until no learned pair is left. Then look up each piece's id.

"The same order" is the important part. Each merge has a rank, which is its position in the merges list: the first merge learned has rank 0. At every step, of all the neighbouring pairs in the word, the one with the lowest rank is applied.

Take "lowest" with the 13 merges from section 4.3:

| Step | Symbols | Known pairs and their ranks | Applied |
|---|---|---|---|
| 1 | `l o w e s t</w>` | (`l`, `o`) 2, (`e`, `s`) 0 | rank 0 |
| 2 | `l o w es t</w>` | (`l`, `o`) 2, (`es`, `t</w>`) 1 | rank 1 |
| 3 | `l o w est</w>` | (`l`, `o`) 2 | rank 2 |
| 4 | `lo w est</w>` | (`lo`, `w`) 11 | rank 11 |
| 5 | `low est</w>` | none | stop |

This gives the same result as replaying the whole list from the top, merge 0 then merge 1 and so on. A merge can only create pairs that contain its own new token, and those pairs were learned later, so they have higher ranks. Nothing with a lower rank can appear after the fact. The rank rule simply skips the merges this word does not need.

### 8.2 Why it matters here

Encoding is the half that runs on the user's machine, over every row of every file. It must give exactly the pieces the model was trained on, it must be quick, and it must not use more and more memory on a very large file.

### 8.3 How this project does it

**Ranks.** The constructor builds two lookup tables once: `self._ids` (token to id) and `self._ranks` (pair to rank).

`src/sentext/bpe.py`, method `Tokenizer._merge_word`:

```python
    def _merge_word(self, word: str) -> list[str]:
        symbols = word_to_symbols(word)
        while len(symbols) > 1:
            # Of all neighbouring pairs, apply the one that was learned first.
            best_rank = len(self.merges)
            for pair in itertools.pairwise(symbols):
                rank = self._ranks.get(pair, best_rank)
                if rank < best_rank:
                    best_rank = rank
            if best_rank == len(self.merges):
                break
            left, right = self.merges[best_rank]
```

- `itertools.pairwise(symbols)` yields each neighbouring pair.
- `best_rank` starts at `len(self.merges)`, which is one more than any real rank, so it doubles as "nothing found".
- If no pair has a rank, the loop ends. Otherwise the winning pair is looked up, and the rest of the method (not shown) is the same left to right rewrite as `_apply_merge` in section 4.4.

**The per word cache.** Real text repeats itself. "the" does not need its merges replayed every time.

`src/sentext/bpe.py`, method `Tokenizer.encode_word`:

```python
    def encode_word(self, word: str) -> tuple[int, ...]:
        """Token ids for one word, as produced by ``split_words``."""
        cached = self._cache.get(word)
        if cached is not None:
            return cached
        ids = tuple(self._ids.get(symbol, UNK_ID) for symbol in self._merge_word(word))
        if len(self._cache) >= self._cache_size:
            # Real text is mostly a small set of common words, so starting
            # over is cheap and keeps memory flat on very large files.
            self._cache.clear()
        self._cache[word] = ids
        return ids
```

The cache is a dictionary from word to its tuple of ids. The cap is `cache_size`, 200,000 by default. When the cache is full it is emptied completely and starts again. That is cruder than throwing out the least used entry, and it is enough: the common words are back in the cache within a few lines of text. The 64 character cap from section 3 bounds how long any one key can be, and this cap bounds how many keys there are. Together they keep memory flat.

The test `test_cache_is_capped_and_does_not_change_results` builds a tokenizer with `cache_size=3` and checks that it gives the same ids as an uncapped one and never holds more than 3 entries.

**Whole texts, `max_length` and the special tokens.**

`src/sentext/bpe.py`, method `Tokenizer.encode`:

```python
        budget = None
        if max_length is not None:
            budget = max_length - (2 if add_special_tokens else 0)
            if budget < 0:
                raise ValueError("max_length is too small to hold the special tokens")
        ids: list[int] = []
        for word in split_words(text):
            ids.extend(self.encode_word(word))
            if budget is not None and len(ids) >= budget:
                del ids[budget:]
                break
        if add_special_tokens:
            return [CLS_ID, *ids, SEP_ID]
        return ids
```

- `max_length` counts `[CLS]` and `[SEP]`. With a limit of 128, the text gets a budget of 126 and the result is never longer than 128. The model has exactly 128 position slots ([chapter 06](06-the-transformer-encoder.md)), so one extra id would be an error there.
- The loop stops as soon as the budget is reached. A very long document is not tokenized to the end only to be cut afterwards.
- `del ids[budget:]` trims the overshoot. The cut can fall in the middle of a word, leaving its first pieces without the piece that carries `</w>`.
- `[SEP]` is always kept, even when the text was cut.

I checked the edges on the shipped tokenizer. A text of 250 tokens with `max_length=128` returns 128 ids. An empty string returns `[2, 3]`. `max_length=1` raises the `ValueError`. The test `test_max_length_counts_the_special_tokens` pins the same three behaviours.

`add_special_tokens=False` is for callers that place their own markers. The corpus encoder in `training/data.py` uses it and then appends `[SEP]` after each document itself ([chapter 07](07-pretraining.md)).

**The file format.** A trained tokenizer is two lists and a version number.

`src/sentext/bpe.py`, method `Tokenizer.save`:

```python
        payload = {
            "version": FORMAT_VERSION,
            "vocab": self.vocab,
            "merges": [list(pair) for pair in self.merges],
        }
        Path(path).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
```

The shipped file is `src/sentext/assets/models/tokenizer.json`: one line of JSON, 491,854 bytes (measured with `os.path.getsize` at commit 0c7b942). `ensure_ascii=False` stores emoji and accented letters as themselves in UTF-8.

The start of each list, laid out over several lines for reading (the real file is one line):

```text
{"version": 1,
 "vocab":  ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "!</w>", "\"</w>", "#</w>", ...],
 "merges": [["t", "h"], ["i", "n"], ["th", "e</w>"], ["a", "n"], ["r", "e"], ...]}
```

The position of a token in `vocab` is its id. Because of how the trainer builds the list, the shipped file has three zones (checked by loading it):

| Ids | How many | What |
|---|---|---|
| 0 to 4 | 5 | The special tokens |
| 5 to 357 | 353 | The base symbols, sorted |
| 358 to 15,999 | 15,642 | One token per merge, in the order learned |

So merge number k made the token with id 358 + k. The third merge, `th` + `e</w>`, made `the</w>`, id 360, which is the id you can see for "the" in any encoded English sentence.

`Tokenizer.load` reads the file, refuses any `version` other than 1, turns the merge lists back into tuples and calls the constructor, which runs the two checks from section 7. The format is plain JSON on purpose: it can be read by eye and by any language, and loading it cannot run code, which loading a Python pickle can. The test `test_save_and_load_round_trip` checks that a saved and reloaded tokenizer encodes the same.

### 8.4 What goes wrong without it

If merges were applied in any other order than rank order, a word could come out as different pieces from the ones the trainer produced for it, and the model would see spellings it never trained on. Without the cache, every "the" would replay its merges from single characters. Without the caps, memory would grow with every new word in a large file. Without `max_length` counting the special tokens, a full length text would come out 130 long and overrun the model's 128 positions.

## 9. How the shipped vocabulary was trained

From `RUNBOOK.md`, section 2:

```bash
uv run python -m training.bpe_train data/corpus.txt --max-lines 1500000 --out src/sentext/assets/models/tokenizer.json
```

`data/corpus.txt` is the pretraining text, one document per line ([chapter 07](07-pretraining.md) describes what is in it). `--max-lines 1500000` makes the trainer read only the first 1,500,000 documents.

| Measured | Value |
|---|---|
| Documents read | The first 1,500,000 |
| Words | 140,903,381 in total, 555,416 distinct |
| Result | 16,000 tokens, 15,642 merges |
| Time | About 105 seconds on a 4 vCPU cloud machine |

The run prints its own word counts and elapsed time. The timer in `main` starts before the corpus is opened, so the 105 seconds include reading and counting the lines. The commit message of c594e9e records the same run as "under two minutes".

The runbook says the tokenizer "only needs retraining if the corpus or the way text is split changes". The other half of that sentence matters as much: retraining gives tokens new ids. Any file of encoded ids and any model trained on the old ids would then be meaningless and must be rebuilt. I found no check in `training/pretrain.py` or `training/data.py` that ties a checkpoint or an encoded corpus to one particular tokenizer file, so this is a rule to keep by hand.

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` section 5 says the tokenizer has "a base alphabet that keeps common emoji". The code (`training/bpe_train.py`, `choose_alphabet`) has no rule about emoji. It keeps the 300 most common characters of any kind. Emoji get in only by being common enough. In the shipped vocabulary many did, the thumbs up among them, so the outcome matches the plan's intent, but by frequency and not by a rule.

> **Docs and code differ.** The module docstring of `training/bpe_train.py` speaks of "16,000 merges". The real run made 15,642 merges. The vocabulary is 16,000: 5 special tokens, 353 base symbols and 15,642 merges.

> **Comment and behaviour differ slightly.** The comment on `MAX_WORD_CHARS` in `src/sentext/bpe.py` says "URLs and base64 blobs would otherwise fill the cache with one-off entries". Two details: a URL is already cut into short words at every `:`, `/`, `.` and `?` by the word regex (I ran one: 21 short words), so the 64 character cap mostly affects long unbroken runs of letters, digits and underscores. And the cap limits the length of each cache entry, not the number of them. The number is limited by `cache_size`.

> **Planned, not built yet.** `PLAN.md` section 4 says model files ship "with a sha256 manifest" and a checksum check in `models.py`. At commit 0c7b942 the only code module in the package besides `__init__.py` is `src/sentext/bpe.py`, and the models folder holds only `tokenizer.json`. `Tokenizer.load` checks the version number and the two constructor rules, nothing more.

Observations:

- `Tokenizer.load` does not check that every merge has its glued token in `vocab`. A file edited by hand to drop one would load, and that piece would quietly encode as `[UNK]`. Files written by `save` cannot have this problem.
- The 1,500,000 document cut for training is in the runbook command. The code and the runbook do not record why that number was chosen.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-020 | Subword tokenization: why not whole words, why not characters | [Section 2](#2-subword-tokenization-con-020) |
| CON-021 | Byte pair encoding: how merges are learned | [Section 4](#4-byte-pair-encoding-how-merges-are-learned-con-021) |
| CON-022 | The fast trainer: kept pair counts, the pair to words index, the heap with stale entries, the tie break, the slow reference | [Section 6](#6-the-fast-trainer-con-022) |
| CON-023 | Normalisation and word splitting: NFKC, lowercasing, control characters, the word regex, the end of word marker, the 64 character cap | [Section 3](#3-normalisation-and-word-splitting-con-023) |
| CON-024 | Special tokens and their fixed ids | [Section 7](#7-special-tokens-and-their-fixed-ids-con-024) |
| CON-025 | The alphabet cap and `[UNK]` | [Section 5](#5-the-alphabet-cap-and-unk-con-025) |
| CON-026 | Encoding: merge ranks, the capped per word cache, `max_length` and special tokens, the `tokenizer.json` format | [Section 8](#8-encoding-con-026) |

The full list of concepts across all chapters is in [chapter 14](14-concept-index.md).

## Check your understanding

1. In the worked example, the first merge is a tie at 9 between (`e`, `s`) and (`s`, `t</w>`). Which pair wins, by what rule, and what would stop being true about the trainer if that rule were removed?
2. The fast trainer pops an entry from the heap that says the pair (`w`, `e`) has count 8, but `counts` says 2. What does the code do, and why is no merge lost by doing it?
3. A review contains the text `日本語 ok`, and another contains a word that ends in `ï`. Both produce `[UNK]`. What is the difference between the two causes?
4. A user uploads a CSV in which one row contains the literal text `[MASK]`. Does the model receive token id 4 for it? Why or why not?
5. Why does the trainer put `</w>` on the last character of each word when it could simply forget where words ended?
6. Someone retrains the tokenizer on a bigger corpus, gets a new `tokenizer.json` that is also 16,000 tokens, and commits it without touching anything else. The tests pass. What is broken?

<details>
<summary>Answers</summary>

1. (`e`, `s`) wins, because on equal counts the pair that sorts first wins and `e` sorts before `s`. The slow trainer does this with `min(counts, key=lambda pair: (-counts[pair], pair))` and the fast one by storing `(-count, pair)` in the heap (`training/bpe_train.py`). Without the rule, the winner of a tie would depend on storage order, so the result could change with the order of corpus lines (`test_training_does_not_depend_on_line_order` would fail) and the fast and slow trainers could no longer be required to match exactly.
2. It skips the entry (`if current != -negated: continue` in `train`). The entry is stale: the count changed after it was pushed. When the count changed, the pair was in `changed`, so a fresh entry with count 2 was pushed at that moment and is still in the heap. The pair will be considered again at its true count.
3. `日`, `本` and `語` are outside the 300 character alphabet chosen by `choose_alphabet`, so they have no symbol in the vocabulary at all. `ï` is inside the alphabet, but in training it only ever occurred inside words, so the symbol `ï` exists and `ï</w>` does not. Both end at the same line, `self._ids.get(symbol, UNK_ID)` in `encode_word` (`src/sentext/bpe.py`).
4. No. `split_words` lowercases the text and the word regex cuts it into three words: `[`, `mask`, `]`. Those encode as ordinary tokens. Id 4 is only ever written by pretraining code (`training/pretrain.py`). The special tokens hold capitals and brackets joined to letters, and no word coming out of `split_words` can look like that (section 7.3).
5. Two reasons, both in section 3.3. It keeps a piece at the end of a word different from the same letters inside a word (`low</w>` and `low` are separate tokens in the worked example), which carries meaning. And since whitespace is thrown away by the word regex, it is the only record of word boundaries: `Tokenizer.decode` turns each `</w>` back into a space.
6. The ids now mean different tokens. Any encoded corpus on disk and any model trained with the old file were built on the old ids, so the model would read the wrong rows of its token table. Nothing raises an error: the file format is valid, the special tokens are still at 0 to 4, and the vocabulary size is unchanged so the model's shape still fits. The corpus must be encoded again and the model trained again (section 9; `RUNBOOK.md` section 2 gives the commands).

</details>
