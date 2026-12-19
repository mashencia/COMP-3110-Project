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
| 1. Preprocess | `preprocess.py` | Normalises lines (whitespace, case) and numbers them |
| 2. Unchanged lines | `unchanged.py` | Matches identical lines in order with `difflib` |
| 3. Candidates | `candidates.py` | For each leftover old line, finds likely new lines by text similarity (Levenshtein) and surrounding-context similarity (cosine) |
| 4. Conflicts | `conflicts.py` | Rescores candidates, drops weak ones (threshold 0.5), prefers candidates near the expected position, resolves two old lines claiming the same new line |
| 4b. Gap alignment | `gaps.py` | Pairs heavily edited lines (e.g. variables renamed) by position between unchanged lines |
| 5. Splits and merges | `split.py` | Detects one old line becoming several new lines, and several old lines folded into one |

`pipeline.py` ties the steps together (`track_lines`, `track_files`).

## Bug-introducing changes (bonus)

`lhdiff/bugs.py` is an SZZ-style approach built on the line tracker:

1. Find bug-fixing commits (the message contains a whole word like *fix*, *bug*, *patch*).
2. Find the lines the fix deleted or rewrote in its parent commit. Whitespace, comment and re-wrap changes are ignored. If the fix only adds code, the existing code it guards is blamed.
3. Trace each line back through the history with the line tracker. It follows lines through moves, re-indents and splits, which `git blame` often loses.
4. The commit that last wrote or edited the most traced lines is the bug-introducing commit.

```
python -m lhdiff.bugs dataset/bugs_test_data.json
```

A commit history is a list of `{"id": ..., "msg": ..., "lines": [...]}` objects, oldest first.

## Tests and evaluation

```
python -m pytest tests evaluation/test_evaluator.py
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
| EvaluationDataset (27 cases) | 286 | 255 | 89.16% |
| Combined | 406 | 375 | 92.36% |

EvaluationDataset excludes version-1 files compared with themselves, and one case not marked `CHECKED=TRUE` (see `evaluation/results/final/evaluation_notes.json`). `evaluation/results/preliminary/` holds old baseline numbers and should be ignored.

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

The approach follows the LHDiff line-tracking technique (Asaduzzaman et al.). The bug-introducing-change idea is based on the SZZ algorithm.