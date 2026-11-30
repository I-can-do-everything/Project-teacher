# 03. The profiler

What you will learn:

- How one file travels through the tool, and why it is read twice
- How CSV and JSONL files are read a batch at a time without stopping on bad rows
- Why a cell in an exported CSV can be dangerous, and how that is defused
- How the data quality flags work, and what they deliberately do not claim
- How keywords and themes are found, and why themes cluster on words and not on a model's vector
- How a fixed size random sample is drawn from a file of unknown length
- How the report is kept safe to open whatever the file contained

Before this, read: [chapter 01](01-the-big-picture.md) and [chapter 02](02-text-as-data-and-the-baseline-models.md) (TF-IDF rows, CON-071 and CON-072, are used throughout).

Checked against commit `f5917ca` of the code repository. Numbers about the sample file come from running the tool on it at that commit.

---

## 1. One file, two passes (CON-080)

### 1.1 The idea

Most of what the tool says about a row depends only on that row: its sentiment, its keywords, whether it is empty. Themes are different. A theme is a group of rows that resemble each other, so no row can be given a theme until every row has been seen.

That splits the work in three: a first pass over the file for everything that is decided row by row, a step in the middle that looks at all rows together, and a second pass that writes each row back out with its new columns.

### 1.2 Why it matters here

The alternative is to load the whole file into memory. That is simpler and falls over on the first large file. Read twice in batches, the tool only ever holds a few small numbers per row.

### 1.3 How this project does it

`src/sentext/pipeline.py`, the module docstring:

```python
"""The whole job: read a file, analyse every row, find the themes, write the results.

The file is read twice. The first pass analyses each batch and keeps only
small things per row (a label, a confidence, a short vector). Themes need
every row's vector before any row can be given one, so they are fitted
between the passes. The second pass writes each row back out with its new
columns. Nothing ever holds the whole file in memory as text.
"""
```

In plain text, for `sentext profile reviews.csv`:

```text
first pass, 256 rows at a time
    quality flags          quality.py
    TF-IDF rows            tfidf.py
    sentiment, emotions    baseline.py (and encoder.py, when one is installed)
    keywords               keywords.py
    kept per row: flags, 3 probabilities, 7 yes or no, content words

in between
    themes fitted on a sample, then given to every row      themes.py
    the report: counts, themes, keywords, sentiment by month

second pass
    every row written back with seven new columns           writers.py
    the report as JSON and as one HTML file                 report.py
```

The second pass rereads the input through the same function as the first, `iter_batches`, so both see the same rows in the same order. The writer checks that: if the file has more or fewer rows the second time, it stops with an error and does not write misaligned columns.

On the 200 row sample file the whole run takes about 0.15 seconds on the 4 vCPU build machine.

### 1.4 What goes wrong without it

`tests/test_pipeline.py`, test `test_every_row_comes_back_with_its_own_columns_untouched`, reads the output and the input side by side and checks every original cell is unchanged apart from the one formula (section 3). `test_same_file_gives_the_same_report` runs the pipeline twice and compares the reports: the same file must always give the same answer.

## 2. Reading files that were not made for you (CON-081)

### 2.1 The idea

Files exported from spreadsheets and survey tools are messy in predictable ways: an invisible marker at the start, semicolons where commas were expected, a newline inside a quoted cell, a few bytes that are not valid text, one line of a JSONL file cut off halfway. A reader that stops at the first oddity is no use on real exports. It has to carry on and say what it skipped.

### 2.2 Why it matters here

The tool's users are people with a file somebody else made. If row 400,000 of their file has a bad byte, they need the other rows analysed, not a traceback.

### 2.3 How this project does it

`src/sentext/readers.py`, function `_open_text`:

```python
def _open_text(path: Path) -> tuple[io.BufferedReader, io.TextIOWrapper]:
    raw = path.open("rb")
    # utf-8-sig drops the invisible marker Excel puts at the start of a CSV.
    # Bytes that are not valid UTF-8 become the replacement character
    # instead of stopping the run at row 400,000.
    return raw, io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")
```

Two decisions are in those lines. `utf-8-sig` removes the marker (called a byte order mark) that Excel writes at the start of a CSV; without that the first column would be named with an invisible character in front. `errors="replace"` turns undecodable bytes into the replacement character instead of raising, and the quality checks later flag those rows (section 4).

For JSONL, `src/sentext/readers.py`, function `_iter_rows`:

```python
        for line in text:
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                source.skipped += 1
                continue
            if not isinstance(record, dict):
                source.skipped += 1
                continue
            yield {str(key): _as_text(value) for key, value in record.items()}, raw.tell()
```

A line that is not valid JSON, or is valid but not an object, is counted in `source.skipped` and left out. The count ends up in the report as `lines_skipped`.

Other things the reader does, each with a test in `tests/test_readers_writers.py`:

- The delimiter is detected from the start of the file (comma, semicolon, tab or pipe).
- The text column, unless named, is the column whose values are longest on average over the first 200 rows.
- The limit on the size of one field is raised. Python's `csv` module refuses a field over 131,072 characters by default, and one long pasted document is enough to hit that.
- A row with fewer cells than the header gets empty strings; extra cells are dropped.

### 2.4 What goes wrong without it

`test_excel_byte_order_mark_and_semicolons`, `test_bad_bytes_do_not_stop_the_read`, `test_a_very_long_field_is_read` and `test_jsonl_skips_broken_lines_and_counts_them` each feed the reader one of these and check it carries on.

## 3. A cell that runs as a formula (CON-082)

### 3.1 The idea

When a spreadsheet opens a CSV, any cell that starts with `=`, `+`, `-` or `@` is treated as a formula. So if a customer types `=HYPERLINK("http://bad.example","click for your refund")` into a review box, and that review is later exported to CSV and opened by a colleague, they see a live link in their own spreadsheet. This is called CSV injection or formula injection.

### 3.2 Why it matters here

The tool's whole output is a CSV made from text that strangers typed, intended to be opened in a spreadsheet.

### 3.3 How this project does it

`src/sentext/writers.py`, function `sanitize_cell`:

```python
def sanitize_cell(value: str) -> str:
    """Make a cell safe to open in a spreadsheet.

    A leading apostrophe tells the spreadsheet to treat the cell as text.
    Plain numbers such as -5 or +3.2 are left alone: they are not formulas,
    and changing them would break anyone doing arithmetic on the column.
    """
    if value.startswith(_FORMULA_STARTS) and not _is_number(value):
        return "'" + value
    return value
```

A leading apostrophe makes the spreadsheet show the cell as text. The exception for plain numbers is deliberate: `-5` is not a formula, and putting an apostrophe in front of it would break anyone doing sums on that column.

It applies to every cell written, the file's own columns included, because the dangerous text is in the user's column, not in the ones the tool adds. `--raw-csv` on the command line turns it off for people who need the cells byte for byte.

### 3.4 What goes wrong without it

The sample file has exactly one such cell on purpose. `test_written_file_neutralises_formulas_from_the_input` checks it comes out with the apostrophe and that `-5` does not.

## 4. Quality flags as bits (CON-083)

### 4.1 The idea

A row can have several problems at once: short, and a repeat, and containing an email address. One way to store that compactly is a single whole number in which each problem is one binary digit: 1 for empty, 2 for short, 4 for duplicate, 8 for broken encoding and so on. A row that is short and a duplicate holds 2 + 4 = 6.

### 4.2 Why it matters here

Before trusting any score, a user needs to know what is wrong with the file itself. A third of the rows being repeats, or a block of rows in a language the models cannot read, changes how the sentiment chart should be read.

### 4.3 How this project does it

`src/sentext/quality.py`, the flag values:

```python
EMPTY = 1
SHORT = 2
DUPLICATE = 4
BROKEN_ENCODING = 8
NOT_LATIN_SCRIPT = 16
HAS_EMAIL = 32
HAS_URL = 64
HAS_PHONE = 128
```

Every check is a rule a person can read, not a model. Two are worth looking at.

Duplicates, `src/sentext/quality.py`, method `QualityChecker.check`:

```python
                # Only the second and later copies are flagged, so removing
                # every flagged row keeps exactly one of each text.
                key = _fingerprint(text)
                if key in self._seen:
                    value |= DUPLICATE
```

The first time a text is seen it is remembered (as a short hash of the text with case and spacing ignored) and not flagged. Only later copies are. So deleting every flagged row keeps exactly one of each.

Script, not language: `_mostly_not_latin` flags a row when more than half its letters are outside the Latin alphabet. It does not detect languages. French passes it. What it catches is text the English only models certainly cannot read, and such rows are left out of every count.

The pattern checks (email, link, phone) report that something of that shape is present and nothing more. The matched text is never stored or shown. They are not a personal data detector and the report does not call them one: a phone number written in words, or a name, goes straight past.

### 4.4 What goes wrong without it

On the sample file the flags find 2 empty rows, 2 short ones, 31 repeats, 1 with broken encoding, 1 in another script, 1 with an email address, 2 with links and 1 with a phone number. The table in `tests/test_quality.py`, test `test_patterns`, includes cases that must not match: an order number, a price, a version number.

## 5. Keywords (CON-084)

### 5.1 The idea

The keywords of a row are its terms with the highest TF-IDF weight ([chapter 02](02-text-as-data-and-the-baseline-models.md), CON-071), after removing the ones that carry grammar and no content: "the", "of", "was".

### 5.2 Why it matters here

They are the quickest way to see what a row, or the whole file, is about without reading it.

### 5.3 How this project does it

`src/sentext/keywords.py`, function `content_terms`:

```python
def content_terms(vocabulary: Sequence[str]) -> np.ndarray:
    """Which vocabulary entries are worth showing as a keyword. One True or False per term.

    A single word qualifies if it is not a stopword, has a letter in it and
    is longer than two characters. A pair qualifies if neither word is a
    stopword or punctuation: "battery life" yes, "of the" and "great !" no.
    """

    def good(word: str) -> bool:
        return word not in STOPWORDS and len(word) > 2 and any(c.isalpha() for c in word)

    return np.array([all(good(word) for word in term.split(" ")) for term in vocabulary])
```

It marks, once, which of the 30,000 vocabulary entries are worth showing. The list of stopwords above it in the file leaves out "not" and "no" on purpose, so "not working" survives as a keyword. That is exactly the kind of phrase a keyword list is for.

`row_keywords` then takes each row's three heaviest allowed terms, skipping a term that is part of one already chosen ("battery" once "battery life" is in). `KeywordTotals` adds the weights up across the whole file for the report.

### 5.4 What goes wrong without it

Without the filter, the top keyword of nearly every English text is "the". The limits are visible on the sample too: its file wide keywords include `came`, `far` and `honestly`, which are not stopwords but say little.

## 6. Themes: grouping rows by their content words (CON-085)

### 6.1 The idea

k-means finds k centre points such that every row is close to one of them. It starts from k guesses, then repeats two steps: give each row to its nearest centre, then move each centre to the average of its rows. It stops when no row changes group.

Its weakness is that it only ever improves on where it started. A bad start (two centres in the same clump) gives a bad answer. Two standard remedies are used here: choose the starting centres spread out (each new one is picked with a preference for rows far from the centres so far, a method called k-means++), and run the whole thing several times from different starts and keep the tightest result.

### 6.2 Why it matters here

Themes are the part of the report people look at first: what are these rows about, and how do people feel about each thing.

### 6.3 How this project does it

Each row is clustered on its TF-IDF row with only the content terms from section 5 kept and the length brought back to 1 (`keep_columns` in `src/sentext/themes.py`). Closeness between a row and a centre is their dot product, which for unit length vectors is the cosine of the angle between them.

`src/sentext/themes.py`, function `kmeans_sparse`:

```python
    best_centres, best_fit = None, -np.inf
    for attempt in range(restarts):
        centres = _kmeans_sparse_once(rows, k, np.random.default_rng([seed, attempt]), iterations)
        fit = float(project(rows, centres.T).max(axis=1).mean())
        if fit > best_fit:
            best_centres, best_fit = centres, fit
    assert best_centres is not None
    return best_centres
```

Eight starts. `fit` is how close rows are, on average, to their own centre; the run with the highest is kept.

Each theme is then named by the terms that are heavier inside it than in the file as a whole.

`src/sentext/themes.py`, function `theme_terms`:

```python
        lift = totals[index] / max(1.0, sizes[index]) - overall
        lift[~allowed] = -np.inf
```

`totals[index] / sizes[index]` is the average weight of each term in the theme and `overall` the average across all themed rows. A term common everywhere has a difference near zero and does not make the name.

The number of themes, unless asked for, comes from `choose_k`: 2 for a tiny file, then growing slowly with the number of rows to a ceiling of 10.

On the sample file this gives five themes, named by their top terms: battery, post and delivery, screen, money and price, support. Those are the five topics the sample was generated from.

> **Docs and code differ.** `PLAN.md` (section 5) has themes driven by sentence vectors. The code clusters on content words. The message of commit 845c417 records why: clustering on the baseline's dense vector "grouped reviews by how positive they were more than by what they were about", and a single start "merged battery and screen into one theme on the sample". The plan's own section 6 does say themes should use "whichever vectors cluster better". No measurement comparing the two on labelled topics exists yet.

### 6.4 What goes wrong without it

`tests/test_keywords_themes.py`, test `test_sparse_kmeans_separates_two_topics`, gives it four battery complaints and four delivery complaints and requires them in two clean groups. `test_rows_with_no_content_words_get_no_theme` covers a row made only of stopwords, which has no vector to compare and gets no theme.

## 7. A fair sample from a file of unknown length (CON-086)

### 7.1 The idea

Fitting themes on every row of a very large file would be slow and unnecessary. A random sample is enough. But the file is read as a stream, and its length is not known until the end, so "pick 20,000 rows at random" cannot be done by drawing row numbers in advance.

Reservoir sampling solves this in one pass. Keep the first N rows. For each later row, number n, pick a random number from 0 to n; if it is below N, the new row replaces whichever kept row sits at that position. When the file ends, every row has had exactly the same chance of being in the sample.

### 7.2 Why it matters here

It keeps the memory used for theme fitting fixed, whatever the size of the file, without a counting pass first.

### 7.3 How this project does it

`src/sentext/pipeline.py`, inside the first pass of `profile`:

```python
        for offset, text in enumerate(texts):
            row = rows_seen + offset
            if len(sample_rows) < THEME_SAMPLE:
                sample_rows.append(row)
                sample_texts.append(text[:EXAMPLE_CHARS])
            elif (slot := int(rng.integers(row + 1))) < THEME_SAMPLE:
                sample_rows[slot] = row
                sample_texts[slot] = text[:EXAMPLE_CHARS]
```

`THEME_SAMPLE` is 20,000. The sample keeps each row's number and the first 300 characters of its text, which are what the report shows as a theme's example rows. Themes are fitted on the sample and then every row in the file is given its nearest centre.

### 7.4 What goes wrong without it

Taking the first 20,000 rows instead would be simpler and wrong: files are often sorted by date, so the themes would describe only the oldest rows. No test in the repository exercises the replacement branch, because no test file has more than 20,000 rows. That is GAP-025 in [chapter 13](13-bugs-and-known-gaps.md).

## 8. The report, and text that must never become markup (CON-087)

### 8.1 The idea

The report shows text from the input file: example rows, keywords, the file name, the column name. If any of that were pasted into the HTML as it is, a row containing `<script>` would become a script running in the reader's browser. The fix is escaping: every character with a meaning in HTML is replaced by its harmless spelling, so `<` becomes `&lt;` and is displayed as a less than sign.

### 8.2 Why it matters here

The report is meant to be passed around, and the web demo shows reports made from files uploaded by strangers.

### 8.3 How this project does it

The numbers are computed once, as a plain dictionary that is also saved as JSON. The HTML is that dictionary poured into a template.

`src/sentext/report.py`:

```python
_ENVIRONMENT = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "assets"),
    # Escaping is on for everything. This is the line that keeps text from
    # the input file from being read as HTML.
    autoescape=True,
    # A misspelt name in the template is an error, not a silent blank.
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
```

`autoescape=True` escapes every value the template prints. `StrictUndefined` makes a misspelt name in the template an error instead of a silent blank.

The template (`src/sentext/assets/report.html.j2`) has no script at all and loads nothing from anywhere: the styles are inside the file and the bars are plain boxes with a width. It opens offline, follows the reader's light or dark setting, and fits a phone screen.

Two smaller decisions in the pipeline shape what the report says.

`src/sentext/pipeline.py`:

```python
    # Rows the models cannot say anything sensible about are left out of every
    # count below, and get empty cells in the output.
    usable = (flags & (EMPTY | NOT_LATIN_SCRIPT)) == 0
```

Empty rows and rows in another script get no sentiment, no theme and empty cells in the output. They keep their quality flags.

And "neutral" is only reported as an emotion when it is the only one found (the line `present[:, NEUTRAL] &= ~present[:, :NEUTRAL].any(axis=1)`), because "joy; neutral" tells a reader nothing.

Positivity, the one tone number so far, is the three sentiment probabilities weighted 0, 50 and 100.

`src/sentext/pipeline.py`, function `positivity`:

```python
def positivity(sentiment: np.ndarray) -> np.ndarray:
    """Sentiment as one number from 0 to 100: the probabilities weighted 0, 50 and 100."""
    return np.rint(sentiment @ np.array([0.0, 50.0, 100.0])).astype(np.int16)  # type: ignore[no-any-return]
```

### 8.4 What goes wrong without it

`tests/test_report.py`, test `test_text_from_the_file_is_escaped`, builds a file whose name, column header and rows all contain HTML, and checks that `<script>alert` appears nowhere in the report and `&lt;script&gt;` does. `test_report_is_self_contained` checks there is no script tag, no address of another site and no inline event handler.

A check of a different kind is in `tests/test_pipeline.py`, test `test_sentiment_agrees_with_the_star_ratings`. The sample file has a star rating beside each review, which the tool never reads. 80 of the 86 reviews rated 4 or 5 come out positive and 62 of the 72 rated 1 or 2 come out negative.

## 9. The command line (CON-088)

### 9.1 The idea

A command line tool has two kinds of failure. A bug should show a full traceback, because someone has to fix it. A mistake by the person running it (a mistyped column name, a file that is not there) should show one plain sentence and a non zero exit code, because the traceback would only bury the sentence they need.

### 9.2 Why it matters here

The people this tool is for are not all programmers.

### 9.3 How this project does it

`src/sentext/cli.py`, function `main`:

```python
    args = parser.parse_args(argv)
    try:
        return int(args.handler(args))
    except (SourceError, ValueError) as error:
        # A wrong column name or a missing file is the user's to fix, so it
        # gets one plain line and not a traceback.
        print(f"sentext: {error}", file=sys.stderr)
        return 2
```

`SourceError` and `ValueError` are what the reader and the pipeline raise for problems with the file or the options, with messages written for the user ("no column named 'body'; the file has: id, date, rating, review"). Anything else is left to crash loudly.

The commands at this commit:

| Command | What it does |
|---|---|
| `sentext profile FILE` | Analyses a file. Options: `--text-column`, `--date-column`, `-o`, `--max-rows`, `--backend`, `--raw-csv`, `--quiet` |
| `sentext text "..."` | Sentiment, positivity and emotions for one piece of text |
| `sentext serve` | Starts the demo web app (chapter 11, not written yet) |
| `sentext info` | The version and which models are in use |

### 9.4 What goes wrong without it

`tests/test_cli.py`, test `test_mistakes_get_one_line_and_exit_code_2`, asks for a missing file and for a column that does not exist, and checks the exit code is 2 and the word "Traceback" is not in the output.

## Where the docs and the code differ

> **Docs and code differ.** `PLAN.md` (section 4) lists text folders as an input and JSONL as an output. The code reads CSV and JSONL and writes CSV only.

> **Docs and code differ.** `PLAN.md` (section 5) has a `needs_review` flag for rows the model is unsure about. It does not exist. The confidence is written out as a column and nothing acts on it.

> **Docs and code differ.** `PLAN.md` (section 5) describes a tone profile of positivity, intensity and politeness. Only positivity exists, and it is derived from sentiment, not separately trained or checked against human ratings yet.

---

## Concepts covered

| ID | Concept | Where |
|---|---|---|
| CON-080 | Two passes over a file, with the whole dataset step in between | [Section 1](#1-one-file-two-passes-con-080) |
| CON-081 | Reading messy CSV and JSONL in batches | [Section 2](#2-reading-files-that-were-not-made-for-you-con-081) |
| CON-082 | Formula injection in exported CSV files | [Section 3](#3-a-cell-that-runs-as-a-formula-con-082) |
| CON-083 | Quality flags as bits, and rule based checks | [Section 4](#4-quality-flags-as-bits-con-083) |
| CON-084 | Keywords from TF-IDF weights and stopwords | [Section 5](#5-keywords-con-084) |
| CON-085 | k-means, k-means++ and restarts, on content words | [Section 6](#6-themes-grouping-rows-by-their-content-words-con-085) |
| CON-086 | Reservoir sampling | [Section 7](#7-a-fair-sample-from-a-file-of-unknown-length-con-086) |
| CON-087 | Escaping, and a report with no scripts | [Section 8](#8-the-report-and-text-that-must-never-become-markup-con-087) |
| CON-088 | User mistakes against bugs on the command line | [Section 9](#9-the-command-line-con-088) |

## Check your understanding

1. Why can sentiment be decided in the first pass but themes cannot?
2. A review in the input reads `-5 stars, awful`. What does the writer do with it, and what would it do with a cell that is just `-5`? Why the difference?
3. The same review appears three times in a file. How many of the three rows are flagged as duplicates, and why that number?
4. k-means is run eight times here. What can go wrong with a single run, and how is the best of the eight chosen?
5. Why is the theme sample drawn with reservoir sampling and not by taking the first 20,000 rows?
6. A row in an uploaded file contains `<script>alert(1)</script>`. Name the setting that stops it running when the report is opened.

<details>
<summary>Answers</summary>

1. Sentiment depends only on the row. A theme is a group of similar rows, so it can only be found once all rows have been seen (CON-080).
2. `-5 stars, awful` gets a leading apostrophe, because it starts with a character a spreadsheet treats as the start of a formula and is not a plain number. `-5` is left alone: `sanitize_cell` in `src/sentext/writers.py` skips anything `float` can read, so arithmetic on numeric columns still works (CON-082).
3. Two. The first copy is remembered and not flagged, so deleting flagged rows keeps exactly one of each (CON-083, `QualityChecker.check`).
4. It only improves on its starting centres, so a poor start can leave two topics sharing a centre or one topic split. The run kept is the one where rows are on average closest to their own centre (`kmeans_sparse` in `src/sentext/themes.py`, CON-085).
5. The length of the file is not known while it is being read, and the first rows of a file are often its oldest, so they are not a fair sample. Reservoir sampling gives every row the same chance in one pass (CON-086).
6. `autoescape=True` in the template environment in `src/sentext/report.py`, which turns `<` into `&lt;` for every value printed (CON-087).

</details>
