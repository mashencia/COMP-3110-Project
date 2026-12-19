"""Step 6 - Integration (Me - Yousif).

Runs the five steps in order and combines their results:

    1 preprocess  ->  2 unchanged (difflib)  ->  3 candidates  ->
    4 resolve conflicts  ->  5 detect splits  ->  final mapping

After each of steps 3-5 the output is checked against the contract written at
the top of that step's file. If a step breaks it (eg two old lines matched
to the same new line), you get a PipelineError naming the step, instead of a
silently wrong answer.

Use from Python:
    from lhdiff import track_files, format_mapping
    result = track_files("old.java", "new.java")
    result.mapping   # {1: [1], 3: [3], 4: [8], ...}
    print(format_mapping(result.mapping))
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Union

from .candidates import generate_candidates
from .conflicts import resolve_conflicts
from .gaps import align_gaps
from .models import Candidate, Line, Mapping
from .preprocess import preprocess_text, read_file
from .split import (
    detect_merges,
    detect_splits,
    recover_unmatched_splits,
)
from .unchanged import match_unchanged

# Where each match came from - handy for debugging and the report's failure analysis
UNCHANGED = "unchanged"  # step 2
SIMILAR = "similar"      # steps 3 + 4
SPLIT = "split"          # step 5
MERGE = "merge"          # step 5b
MERGES = True          # switch for experiments


class PipelineError(Exception):
    """A step returned something that breaks its contract."""


@dataclass
class Steps:
    """The step functions the pipeline calls. Tests can swap in fakes."""

    candidates: Callable = generate_candidates
    conflicts: Callable = resolve_conflicts
    splits: Callable = detect_splits


@dataclass
class TrackResult:
    mapping: Mapping                 # old line -> sorted list of new lines
    source: Dict[int, str]           # old line -> UNCHANGED / SIMILAR / SPLIT
    old_lines: List[Line] = field(repr=False)
    new_lines: List[Line] = field(repr=False)


def track_lines(
    old_text: str,
    new_text: str,
    *,
    remove_all_whitespace: bool = False,
    skip_blank: bool = True,
    steps: Optional[Steps] = None,
) -> TrackResult:
    """Map lines of old_text to lines of new_text.

    skip_blank: don't send blank leftover lines to steps 3-5. Every blank line
    looks identical, so content similarity can't tell them apart. Blank lines
    that difflib matched in step 2 are still kept.
    """
    steps = steps or Steps()

    # Step 1
    old_lines = preprocess_text(old_text, remove_all_whitespace)
    new_lines = preprocess_text(new_text, remove_all_whitespace)

    # Step 2
    unchanged = match_unchanged(old_lines, new_lines)
    mapping: Mapping = {o: [n] for o, n in unchanged.matches.items()}
    source = {o: UNCHANGED for o in mapping}

    left, right = unchanged.left, unchanged.right
    if skip_blank:
        left = [l for l in left if not l.is_blank]
        right = [l for l in right if not l.is_blank]

    # Step 3
    candidates = steps.candidates(old_lines, new_lines, left, right)
    _check_candidates(candidates, left, right)

    # Step 4
    chosen = steps.conflicts(candidates, old_lines, new_lines)
    _check_chosen(chosen, candidates)
    for o, n in chosen.items():
        mapping[o] = [n]
        source[o] = SIMILAR

    # Step 4b: pair up edited lines that sit between the same unchanged lines
    free_old = {l.number for l in left} - set(chosen)
    free_new = {l.number for l in right} - set(chosen.values())
    for o, n in align_gaps(old_lines, new_lines, unchanged.matches, free_old, free_new).items():
        mapping[o] = [n]
        source[o] = SIMILAR
        chosen[o] = n

    # Step 5
    before = {o: list(ns) for o, ns in mapping.items()}
    allowed_new = {l.number for l in right} - set(chosen.values())
    allowed_old = {l.number for l in left}
    after = steps.splits(old_lines, new_lines, {o: list(ns) for o, ns in mapping.items()})
    _check_splits(before, after, allowed_old, allowed_new)
    for o, ns in after.items():
        if set(ns) != set(before.get(o, [])):
            source[o] = SPLIT

        # Experimental recovery of unmatched multiline splits
    taken_new = {n for ns in after.values() for n in ns}

    recovered = recover_unmatched_splits(
        old_lines,
        new_lines,
        allowed_old - set(after),
        allowed_new - taken_new,
    )

    proposed = {o: list(ns) for o, ns in after.items()}
    proposed.update(recovered)

    _check_splits(
        after,
        proposed,
        allowed_old,
        allowed_new - taken_new,
    )

    for o, ns in recovered.items():
        after[o] = ns
        source[o] = SPLIT
        
    # Step 5b: several old lines folded into one new line (mirror of a split)
    taken_new = {n for ns in after.values() for n in ns}
    merged = detect_merges(old_lines, new_lines, after,
                           allowed_old - set(after), allowed_new - taken_new) if MERGES else {}
    for o, ns in merged.items():
        after[o] = ns
        source[o] = MERGE

    final = {o: sorted(set(ns)) for o, ns in sorted(after.items()) if ns}
    source = {o: source[o] for o in final}
    return TrackResult(final, source, old_lines, new_lines)


def track_files(old_path: Union[str, Path], new_path: Union[str, Path], **options) -> TrackResult:
    """Same as track_lines(), but reads the two files first."""
    return track_lines(read_file(old_path), read_file(new_path), **options)


def format_mapping(mapping: Mapping) -> str:
    """Project output format: one "old-new" per line, splits as "40-20,21,22"."""
    return "\n".join(f"{o}-{','.join(map(str, ns))}" for o, ns in sorted(mapping.items()))


def full_mapping(result: "TrackResult") -> Dict[int, List[int]]:
    """Every old line -> its new line(s), or [-1] when it has no counterpart."""
    return {l.number: result.mapping.get(l.number, [-1]) for l in result.old_lines}


def format_table(result: "TrackResult") -> str:
    """Project output format: a two-column table, one row per OLD line, -1 = no match.

    A line that was split shows all of its new lines, e.g. "2    2,3,4".
    """
    rows = ["Old file line    New file line"]
    for o, ns in full_mapping(result).items():
        rows.append(f"{o:<16} {','.join(map(str, ns))}")
    return "\n".join(rows)


#  contract checks

def _numbers(lines: List[Line]) -> Set[int]:
    return {l.number for l in lines}


def _check_candidates(candidates: Dict[int, List[Candidate]], left, right) -> None:
    step = "Step 3 (candidates.py)"
    if not isinstance(candidates, dict):
        raise PipelineError(f"{step} must return a dict, got {type(candidates).__name__}")
    left_ok, right_ok = _numbers(left), _numbers(right)
    for o, cands in candidates.items():
        if o not in left_ok:
            raise PipelineError(f"{step}: old line {o} is not a leftover line from step 2")
        for c in cands:
            if not isinstance(c, Candidate):
                raise PipelineError(f"{step}: old line {o} has a {type(c).__name__}, expected Candidate")
            if c.new not in right_ok:
                raise PipelineError(f"{step}: old line {o} -> new line {c.new}, which is not a leftover new line")
            if not 0.0 <= c.score <= 1.0:
                raise PipelineError(f"{step}: old line {o} -> new line {c.new} has score {c.score}, expected 0-1")


def _check_chosen(chosen: Dict[int, int], candidates: Dict[int, List[Candidate]]) -> None:
    step = "Step 4 (conflicts.py)"
    if not isinstance(chosen, dict):
        raise PipelineError(f"{step} must return a dict, got {type(chosen).__name__}")
    used: Dict[int, int] = {}
    for o, n in chosen.items():
        if o not in candidates:
            raise PipelineError(f"{step}: old line {o} had no candidates from step 3")
        if not isinstance(n, int):
            raise PipelineError(f"{step}: old line {o} maps to {n!r}, expected one new line number (int)")
        if n not in {c.new for c in candidates[o]}:
            raise PipelineError(f"{step}: old line {o} -> new line {n}, which was not one of its candidates")
        if n in used:
            raise PipelineError(f"{step}: new line {n} is matched to both old line {used[n]} and old line {o}")
        used[n] = o


def _check_splits(before: Mapping, after: Mapping, allowed_old: Set[int], allowed_new: Set[int]) -> None:
    step = "Step 5 (split.py)"
    if not isinstance(after, dict):
        raise PipelineError(f"{step} must return a dict, got {type(after).__name__}")
    for o, ns in after.items():
        if not isinstance(ns, (list, tuple, set)) or not all(isinstance(n, int) for n in ns):
            raise PipelineError(f"{step}: old line {o} maps to {ns!r}, expected a list of new line numbers")
    for o, ns in before.items():
        missing = set(ns) - set(after.get(o, []))
        if missing:
            raise PipelineError(f"{step}: removed existing match(es) {o}-{sorted(missing)}")
    owner: Dict[int, int] = {}
    for o, ns in after.items():
        if o not in before and o not in allowed_old:
            raise PipelineError(f"{step}: old line {o} is not a leftover line, it can't be newly mapped")
        for n in set(ns) - set(before.get(o, [])):
            if n not in allowed_new:
                raise PipelineError(f"{step}: old line {o} took new line {n}, which was already matched or isn't a leftover")
        for n in ns:
            if n in owner and owner[n] != o:
                raise PipelineError(f"{step}: new line {n} belongs to both old line {owner[n]} and old line {o}")
            owner[n] = o
