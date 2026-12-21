"""Step 6 - Integration (Yousif).

Runs every step in order and merges their results into one mapping:

    1  preprocess            preprocess.py   normalize each line (case, spaces)
    2  unchanged lines       unchanged.py    difflib: identical lines, same order
    3  candidates            candidates.py   Levenshtein (content) + cosine (context)
    4  resolve conflicts     conflicts.py    best candidate above the threshold, 1-to-1; close calls go to
                                             the line that stays between its unchanged neighbours
    4a position refinement   conflicts.py    near-ties go to the line that keeps its neighbours
    4b gap alignment         gaps.py         heavily edited lines paired by position
    5  splits                split.py        one old line -> several new lines
    5a split recovery        split.py        splits whose pieces were too small to match first
    5b merges                split.py        several old lines -> one new line
    5c neighbour extension   gaps.py         unmatched line next to a match -> the free line next to it

After each of steps 3-5b the output is checked against that step's contract. If a
step breaks it (e.g. two old lines matched to the same new line), you get a
PipelineError naming the step instead of a silently wrong answer.

Every step after 2 can be switched off (Steps(gaps=None), ...); experiments/ablation.py
uses that to measure what each step contributes.

Use from Python:
    from lhdiff import track_files, format_table
    result = track_files("old.java", "new.java")
    result.mapping   # {1: [1], 3: [3], 4: [8], ...}   (old lines with no match are left out)
    print(format_table(result))                         # rubric format, -1 = no match
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set, Union

from .candidates import generate_candidates
from .conflicts import refine_by_position, resolve_conflicts
from .gaps import align_gaps, extend_runs
from .models import Candidate, Line, Mapping
from .preprocess import preprocess_text, read_file
from .split import detect_merges, detect_splits, recover_unmatched_splits
from .unchanged import match_unchanged

# Where each match came from - handy for debugging and the report's failure analysis
UNCHANGED = "unchanged"  # step 2
SIMILAR = "similar"      # steps 3 + 4 (+ 4a)
GAP = "gap"              # step 4b
SPLIT = "split"          # step 5
MERGE = "merge"          # step 5b
EXTEND = "extend"        # step 5c


class PipelineError(Exception):
    """A step returned something that breaks its contract."""


@dataclass
class Steps:
    """The step functions the pipeline calls. None switches a step off; tests can swap in fakes."""

    candidates: Optional[Callable] = generate_candidates  # 3
    conflicts: Optional[Callable] = resolve_conflicts     # 4
    refine: Optional[Callable] = refine_by_position       # 4a
    gaps: Optional[Callable] = align_gaps                 # 4b
    splits: Optional[Callable] = detect_splits            # 5
    recover: Optional[Callable] = recover_unmatched_splits  # 5a
    merges: Optional[Callable] = detect_merges            # 5b
    extend: Optional[Callable] = extend_runs              # 5c


@dataclass
class TrackResult:
    mapping: Mapping                 # old line -> sorted list of new lines (unmatched old lines left out)
    source: Dict[int, str]           # old line -> which step matched it (UNCHANGED, SIMILAR, ...)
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

    skip_blank: don't send blank leftover lines to steps 3-5b. Every blank line
    looks identical, so similarity can't tell them apart. Blank lines that
    difflib matched in step 2 are still kept.
    """
    steps = steps or Steps()

    # Step 1
    old_lines = preprocess_text(old_text, remove_all_whitespace)
    new_lines = preprocess_text(new_text, remove_all_whitespace)

    # Step 2
    unchanged = match_unchanged(old_lines, new_lines)
    anchors = unchanged.matches
    mapping: Mapping = {o: [n] for o, n in anchors.items()}
    source = {o: UNCHANGED for o in mapping}

    left, right = unchanged.left, unchanged.right
    if skip_blank:
        left = [l for l in left if not l.is_blank]
        right = [l for l in right if not l.is_blank]
    left_set, right_set = _numbers(left), _numbers(right)

    # Step 3
    candidates = steps.candidates(old_lines, new_lines, left, right) if steps.candidates else {}
    _check_candidates(candidates, left_set, right_set)

    # Step 4
    chosen = steps.conflicts(candidates, old_lines, new_lines, dict(anchors)) if steps.conflicts else {}
    _check_chosen(chosen, candidates, "Step 4 (conflicts.py)")

    # Step 4a
    if steps.refine and chosen:
        refined = steps.refine(candidates, dict(chosen), dict(anchors), old_lines, new_lines)
        _check_chosen(refined, candidates, "Step 4a (conflicts.py refine_by_position)")
        if set(refined) != set(chosen):
            raise PipelineError("Step 4a (conflicts.py refine_by_position): must keep the same old lines as step 4")
        chosen = refined
    for o, n in chosen.items():
        mapping[o] = [n]
        source[o] = SIMILAR

    # Step 4b
    if steps.gaps:
        free_old = left_set - set(chosen)
        free_new = right_set - set(chosen.values())
        gap = steps.gaps(old_lines, new_lines, dict(anchors), set(free_old), set(free_new))
        _check_one_to_one(gap, free_old, free_new, "Step 4b (gaps.py)")
        for o, n in gap.items():
            mapping[o] = [n]
            source[o] = GAP
            chosen[o] = n

    # Step 5
    allowed_new = right_set - set(chosen.values())
    if steps.splits:
        before = {o: list(ns) for o, ns in mapping.items()}
        after = steps.splits(old_lines, new_lines, {o: list(ns) for o, ns in mapping.items()})
        _check_splits(before, after, left_set, allowed_new)
        for o, ns in after.items():
            if set(ns) != set(before.get(o, [])):
                source[o] = SPLIT
        mapping = {o: list(ns) for o, ns in after.items()}

    # Step 5a
    if steps.recover:
        taken_new = {n for ns in mapping.values() for n in ns}
        free_old = left_set - set(mapping)
        free_new = allowed_new - taken_new
        recovered = steps.recover(old_lines, new_lines, set(free_old), set(free_new))
        _check_recovered(recovered, free_old, free_new)
        for o, ns in recovered.items():
            mapping[o] = list(ns)
            source[o] = SPLIT

    # Step 5b
    if steps.merges:
        taken_new = {n for ns in mapping.values() for n in ns}
        free_old = left_set - set(mapping)
        free_new = allowed_new - taken_new
        merged = steps.merges(old_lines, new_lines, {o: list(ns) for o, ns in mapping.items()},
                              set(free_old), set(free_new))
        _check_merges(merged, free_old, free_new | taken_new)
        for o, ns in merged.items():
            mapping[o] = list(ns)
            source[o] = MERGE

    # Step 5c
    if steps.extend:
        taken_new = {n for ns in mapping.values() for n in ns}
        free_old = left_set - set(mapping)
        free_new = right_set - taken_new
        extended = steps.extend(old_lines, new_lines, {o: list(ns) for o, ns in mapping.items()},
                                set(free_old), set(free_new))
        _check_one_to_one(extended, free_old, free_new, "Step 5c (gaps.py extend_runs)")
        for o, n in extended.items():
            mapping[o] = [n]
            source[o] = EXTEND

    final = {o: sorted(set(ns)) for o, ns in sorted(mapping.items()) if ns}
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


def _check_candidates(candidates: Dict[int, List[Candidate]], left_ok: Set[int], right_ok: Set[int]) -> None:
    step = "Step 3 (candidates.py)"
    if not isinstance(candidates, dict):
        raise PipelineError(f"{step} must return a dict, got {type(candidates).__name__}")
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


def _check_chosen(chosen: Dict[int, int], candidates: Dict[int, List[Candidate]], step: str) -> None:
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


def _check_one_to_one(pairs: Dict[int, int], free_old: Set[int], free_new: Set[int], step: str) -> None:
    if not isinstance(pairs, dict):
        raise PipelineError(f"{step} must return a dict, got {type(pairs).__name__}")
    used: Dict[int, int] = {}
    for o, n in pairs.items():
        if o not in free_old:
            raise PipelineError(f"{step}: old line {o} is not an unmatched leftover line")
        if not isinstance(n, int) or n not in free_new:
            raise PipelineError(f"{step}: old line {o} -> {n!r}, which is not an unmatched leftover new line")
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


def _check_recovered(recovered: Mapping, free_old: Set[int], free_new: Set[int]) -> None:
    step = "Step 5a (split.py recover_unmatched_splits)"
    if not isinstance(recovered, dict):
        raise PipelineError(f"{step} must return a dict, got {type(recovered).__name__}")
    owner: Dict[int, int] = {}
    for o, ns in recovered.items():
        if o not in free_old:
            raise PipelineError(f"{step}: old line {o} is not an unmatched leftover line")
        if not isinstance(ns, (list, tuple)) or not ns or not all(isinstance(n, int) and n in free_new for n in ns):
            raise PipelineError(f"{step}: old line {o} maps to {ns!r}, expected unmatched new lines")
        for n in ns:
            if n in owner:
                raise PipelineError(f"{step}: new line {n} belongs to both old line {owner[n]} and old line {o}")
            owner[n] = o


def _check_merges(merged: Mapping, free_old: Set[int], allowed_new: Set[int]) -> None:
    """Merged old lines must be unmatched leftovers; several of them may share one new line,
    which can be a free leftover or a line an earlier step already matched (merge extension)."""
    step = "Step 5b (split.py detect_merges)"
    if not isinstance(merged, dict):
        raise PipelineError(f"{step} must return a dict, got {type(merged).__name__}")
    for o, ns in merged.items():
        if o not in free_old:
            raise PipelineError(f"{step}: old line {o} is not an unmatched leftover line")
        if not isinstance(ns, (list, tuple)) or len(ns) != 1 or ns[0] not in allowed_new:
            raise PipelineError(f"{step}: old line {o} maps to {ns!r}, expected [one new line]")
