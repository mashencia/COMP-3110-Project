# COMP-3110

Given two versions of a file, this tool works out which line in the old version corresponds to which line in the new version, handling additions, deletions, modifications, moves, splits and merges. It also includes an optional extension that uses the tracker to find **bug-introducing commits** from bug-fixing commits.

## Run

Requires Python 3.9+

```
pip install -r requirements.txt
python -m lhdiff OLD_FILE NEW_FILE
```

Output is one row per **old** line (1-based). `-1` means the line has no counterpart in the new file:

```
Old file line    New file line
1                1
2                3
3                -1
4                5
40               20,21,22      <- old line 40 was split into new lines 20-22
```

Options: `--json` (machine-readable), `--explain` (shows which step matched each line and the text), `--remove-all-whitespace`, `--keep-blank`.

## How it works

The pipeline in `lhdiff/` runs these steps in order:

| Step | File | What it does |
|---|---|---|
| 1. Preprocess | `preprocess.py` | Normalises lines (lowercase, collapse whitespace) and numbers them |
| 2. Unchanged lines | `unchanged.py` | Matches identical lines in order: common prefix/suffix, then `difflib`. Punctuation-only lines (`}`, `);`) never start a match on their own |
| 3. Candidates | `candidates.py` | For each leftover old line, scores leftover new lines: 0.6 × text similarity (Levenshtein) + 0.4 × context similarity (cosine of the words in the 4 lines above and below, each word weighted by how rare it is in the file) |
| 4. Conflicts | `conflicts.py` | Rescores candidates, drops weak ones (threshold 0.5), requires context support for lines whose text appears several times in the new file (e.g. `}`), resolves two old lines claiming the same new line; close calls go to the candidate that stays between the line's unchanged neighbours from step 2 |
| 4a. Position refinement | `conflicts.py` | Among near-equal candidates (repeated code), prefers the one that keeps the old line next to its matched neighbours |
| 4b. Gap alignment | `gaps.py` | Pairs heavily edited lines (e.g. variables renamed) by position between unchanged lines, if their text is still at least 40% similar |
| 5. Splits | `split.py` | One old line becoming several new lines. A new line only joins if it shares words with the old line and brings the joined text closer by at least 0.03 |
| 5a. Split recovery | `split.py` | Splits whose pieces are too small to be matched on their own: compares an unmatched old line with 2-3 consecutive unmatched new lines joined together (at least 95% similar) |
| 5b. Merges | `split.py` | Several old lines folded into one new line, including pieces of a merge that an earlier step already matched |
| 5c. Neighbour extension | `gaps.py` | An unmatched line next to a matched one takes the free line next to that match, if they are similar enough (same bar as 4b) |

`pipeline.py` ties the steps together (`track_lines`, `track_files`) and checks each step's output against its contract. Every step after 2 can be switched off, e.g. `track_files(a, b, steps=Steps(gaps=None))`.

## Bug-introducing changes (bonus)

`lhdiff/bugs.py` is an SZZ-style approach built on the line tracker:

1. Find bug-fixing commits (the message contains a whole word like *fix*, *bug*, *patch*).
2. Find the lines the fix deleted or rewrote in its parent commit. Whitespace, comment and re-wrap changes are ignored. If the fix only adds code, the existing code it guards is blamed.
3. Trace each line back through the history with the line tracker. It follows lines through moves, re-indents and splits, which `git blame` often loses.
4. The commit that last wrote or edited the most traced lines is the bug-introducing commit.

```
python -m lhdiff.bugs dataset/bugs_test_data.json      # prints each fix -> introducing commit (12/12 correct)
```

A commit history is a list of `{"id": ..., "msg": ..., "lines": [...]}` objects, oldest first. The command also accepts a file with a single history.

## Tests and evaluation

```
python -m pytest tests evaluation/test_evaluator.py      # 182 tests
```

Accuracy against ground truth (correct mappings / total, `-1` counts as correct only when the ground truth is `-1`):

```
python evaluation/evaluate.py --custom dataset --eclipse EvaluationDataset \
    --tracker team_tracker:track_lines --out evaluation/results/final
```

If it prints "Cannot locate lhdiff", set `PYTHONPATH` to the repository root first (PowerShell: `$env:PYTHONPATH="."`).

Reports are written to `evaluation/results/final/`: `summary.csv` (headline numbers), `per_case.csv`, `errors.csv` (every wrong prediction) and `mapping_details.csv`.

Latest results:

| Dataset | Mappings | Correct | Accuracy |
|---|---|---|---|
| Our dataset (25 pairs) | 120 | 120 | 100.00% |
| EvaluationDataset (27 cases) | 286 | 269 | 94.06% |
| Combined | 406 | 389 | 95.81% |

EvaluationDataset excludes version-1 files compared with themselves, and one case not marked `CHECKED=TRUE` (see `evaluation/results/final/evaluation_notes.json`). `evaluation/results/preliminary/` holds the steps 1-2-only baseline and should not be reported as final.

Two of the 17 EvaluationDataset errors are line splits in `RefreshLocal`: we output both new lines (`92 -> 64,65`), but the benchmark lists them as alternatives (`64`, or `ALT 65`), so exact-match scoring counts our answer as wrong. Counting a split as correct when every line in it is an accepted alternative gives 271/286 (94.76%).

### Experiments

```
python experiments/ablation.py             # accuracy with each step / fix switched off
python experiments/mutation_benchmark.py   # held-out check on synthetic edits of real source files
```

`mutation_benchmark.py` applies known edits (renames, small edits, splits, merges, deletions, insertions, a moved block) to 20 Python standard library modules, 3 versions each, so the ground truth is exact and none of it was used for tuning. Current result: 99.81% of ~20,000 lines (38 errors, down from 129 before the improvements in steps 2, 3, 4, 4a, 4b, 5, 5b and 5c).

## Repository layout

```
lhdiff/            the tracker (steps above) and bugs.py
dataset/           our dataset: old/new file pairs with mappings.xml (XML ground truth)
EvaluationDataset/ instructor's benchmark (different XML schema)
evaluation/        evaluator, adapter for the tracker, and results
experiments/       tuning and analysis scripts
tests/             unit tests
```

## Dataset format

Each `dataset/pair_*/mappings.xml` has one `<mapping old="N" new="M"/>` per old line (1-based). `new="-1"` means deleted, and `new="4,5"` means the old line was split across new lines 4 and 5.

## Acknowledgements

The approach follows the LHDiff line-tracking technique (Asaduzzaman et al., ICSM 2013): preprocessing, unchanged-line detection, candidate generation with 0.6/0.4 content/context weights over a 4-line context window (we add inverse document frequency weighting of the context words, a standard information-retrieval technique), conflict resolution and line-split detection. Step 2 uses Python's built-in `difflib`; steps 3-5 use the `python-Levenshtein` package (`levenshtein` on PyPI). The bug-introducing-change idea is based on the SZZ algorithm (Śliwerski, Zimmermann and Zeller, 2005).