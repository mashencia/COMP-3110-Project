"""Ablation study: accuracy of the full pipeline vs. with one step or fix switched off.

Run from the repository root:
    python experiments/ablation.py

Uses the same datasets and scoring as evaluation/evaluate.py (exact match against the
XML ground truth, -1 correct only when the ground truth is -1).
"""

from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "evaluation")]

import evaluate as ev  # noqa: E402
import lhdiff.candidates as candidates  # noqa: E402
import lhdiff.conflicts as conflicts  # noqa: E402
import lhdiff.gaps as gaps  # noqa: E402
import lhdiff.split as split  # noqa: E402
import lhdiff.unchanged as unchanged  # noqa: E402
from lhdiff import track_files  # noqa: E402
from lhdiff.pipeline import Steps  # noqa: E402

ONLY_DIFFLIB = dict(candidates=None, conflicts=None, refine=None, gaps=None, splits=None, recover=None, merges=None,
                    extend=None)

# (label, pipeline steps to switch off, module settings to change)
CONFIGS = [
    ("Full pipeline", {}, {}),
    ("Steps 1-2 only (difflib, no similarity matching)", ONLY_DIFFLIB, {}),
    ("Without 4a position refinement", {"refine": None}, {}),
    ("Without 4b gap alignment", {"gaps": None}, {}),
    ("Without 5 split detection", {"splits": None}, {}),
    ("Without 5a split recovery", {"recover": None}, {}),
    ("Without 5b merge detection", {"merges": None}, {}),
    ("Without 5c neighbour extension", {"extend": None}, {}),
    ("Step 2 without junk lines (punctuation-only lines can anchor)", {}, {(unchanged, "_is_junk"): (lambda norm: False)}),
    ("Without split word guard", {}, {(split, "SPLIT_GUARD"): False}),
    ("Without minimum split improvement", {}, {(split, "MIN_SPLIT_IMPROVEMENT"): 0.0}),
    ("Without both split rules", {}, {(split, "SPLIT_GUARD"): False, (split, "MIN_SPLIT_IMPROVEMENT"): 0.0}),
    ("Without merge extension", {}, {(split, "MERGE_EXTEND"): False}),
    ("Without duplicate-line context rule", {}, {(conflicts, "DUPLICATE_CONTEXT_MIN"): 0.0}),
    ("Without step 4 position tie-breaker", {}, {(conflicts, "POSITION_BONUS"): 0.0}),
    ("Context without rarity weights (plain word counts)", {}, {(candidates, "CONTEXT_IDF"): False}),
    ("Gap alignment threshold 0.4 (before) instead of 0.35", {}, {(gaps, "GAP_THRESHOLD"): 0.4}),
    ("Gap alignment text floor 0.15 (before) instead of 0.4", {}, {(gaps, "MIN_CONTENT"): 0.15}),
]


@contextmanager
def settings(changes):
    saved = {key: getattr(*key) for key in changes}
    for (module, name), value in changes.items():
        setattr(module, name, value)
    try:
        yield
    finally:
        for (module, name), value in saved.items():
            setattr(module, name, value)


def score(cases, steps):
    totals = {}
    for case in cases:
        result = track_files(case.old_file, case.new_file, steps=steps)
        for old, accepted in case.truth.items():
            predicted = tuple(result.mapping.get(old, [-1]))
            total, correct = totals.get(case.dataset, (0, 0))
            totals[case.dataset] = (total + 1, correct + (predicted in accepted))
    return totals


def main() -> None:
    cases = ev.custom_cases(ROOT / "dataset") + ev.eclipse_cases(ROOT / "EvaluationDataset", False, False)[0]
    print("| Configuration | Our dataset | EvaluationDataset | Combined |")
    print("|---|---|---|---|")
    for label, off, changes in CONFIGS:
        with settings(changes):
            totals = score(cases, Steps(**off) if off else None)
        cells = []
        for ds in ("new_dataset", "professor_eclipse"):
            n, k = totals[ds]
            cells.append(f"{k}/{n} ({100 * k / n:.2f}%)")
        n = sum(t[0] for t in totals.values())
        k = sum(t[1] for t in totals.values())
        cells.append(f"{k}/{n} ({100 * k / n:.2f}%)")
        print(f"| {label} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
