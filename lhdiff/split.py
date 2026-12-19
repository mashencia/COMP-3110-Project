"""Step 5 - Detect line splits (Saras part).

Takes a candidate line
Computes levenshtein distance
Continuously checks: does it get better or worse by adding line above vs below?
If levenshtein distance went up/stayed the same then break out of loop
"""


from __future__ import annotations

from typing import List

import Levenshtein

from .models import Line, Mapping

MIN_SPLIT_IMPROVEMENT = 0.03

def norm_dist(a: str, b: str) -> float:
    return Levenshtein.distance(a,b)/(max(len(a),len(b), 1)) # 1 is necessary bc a line could be blank


def detect_splits(
    old_lines: List[Line],
    new_lines: List[Line],
    mapping: Mapping,
) -> Mapping:
    old_by_number = {line.number: line for line in old_lines}
    new_by_number = {line.number: line for line in new_lines}

    result: Mapping = {old: list(new_numbers) for old, new_numbers in mapping.items()}

    claimed = set(new_number for new_numbers in result.values() for new_number in new_numbers)

    # goes through each old line + the new line(s) it was matched to
    for old_number, new_numbers in result.items():
        # ex mapping.items() = (40, [20])
        old_line = old_by_number.get(old_number)
        if old_line is None or old_line.is_blank:
            continue

        # group starts with the singular or existing list of new lines  ex [20]
        group = [new_number for new_number in new_numbers if new_number in new_by_number]
        if not group:
            continue

        # score to beat
        best = norm_dist(
            old_line.norm,
            " ".join(new_by_number[new_number].norm for new_number in sorted(group)),
        )

        # TODO: cap of number of lines to include in a change is 5, to be tuned based on dataset later
        while len(group) < 5:
            above = min(group) - 1
            below = max(group) + 1

            # initializing above/below levenshtein scores to infinity
            above_score = float("inf")
            below_score = float("inf")

            # if group = [20,21] for ex, this joins together line 20 text with line 21 text
            # adding a space in between them
            if above in new_by_number and not new_by_number[above].is_blank and above not in claimed:
                joined = " ".join(
                    [new_by_number[above].norm]
                    + [new_by_number[new_number].norm for new_number in sorted(group)]
                )
                above_score = norm_dist(old_line.norm, joined)

            if below in new_by_number and not new_by_number[below].is_blank and below not in claimed:
                joined = " ".join(
                    [new_by_number[new_number].norm for new_number in sorted(group)]
                    + [new_by_number[below].norm]
                )
                below_score = norm_dist(old_line.norm, joined)

            if above_score == float("inf") and below_score == float("inf"):
                break

            if above_score <= below_score:
                if best - above_score < MIN_SPLIT_IMPROVEMENT:
                    break
                group.append(above)
                claimed.add(above)
                best = above_score
            else:
                if best - below_score < MIN_SPLIT_IMPROVEMENT:
                    break
                group.append(below)
                claimed.add(below)
                best = below_score

        # a split that opens a bracket ("header = (") is not finished until the line that closes it is included
        if CLOSE_BRACKETS:
            _close_brackets(group, new_by_number, claimed)

        result[old_number] = sorted(set(group))

    return result


CLOSE_BRACKETS = True
_OPEN, _CLOSE = "([{", ")]}"


def _imbalance(text: str) -> int:
    return sum(text.count(c) for c in _OPEN) - sum(text.count(c) for c in _CLOSE)


def _close_brackets(group: List[int], new_by_number, claimed) -> None:
    """Extend `group` downwards with lines made only of closing brackets (and ;,)
    while the group still has more opening than closing brackets."""
    if len(group) < 2:
        return  # nothing was split, so there is no continuation to complete
    while len(group) < 5:
        text = " ".join(new_by_number[n].norm for n in sorted(group))
        if _imbalance(text) <= 0:
            return
        nxt = max(group) + 1
        line = new_by_number.get(nxt)
        if line is None or nxt in claimed or line.is_blank:
            return
        if line.norm.strip(" ;,)]}") != "":
            return
        group.append(nxt)
        claimed.add(nxt)


"""
Step 5b - merges: takes into account when several old lines merge into ONE new line
"""

MERGE_THRESHOLD = 0.6  # minimum similarity between the joined old lines and the new line
MERGE_MARGIN = 0.1     # the join has to beat every single old line by this much
MAX_MERGE = 3          # most old lines folded into one new line



def recover_unmatched_splits(
    old_lines: List[Line],
    new_lines: List[Line],
    free_old: set,
    free_new: set,
) -> Mapping:
    """Find strong 2-3 line splits missed by earlier stages."""
    old_by_number = {line.number: line for line in old_lines}
    new_by_number = {line.number: line for line in new_lines}

    MIN_SIMILARITY = 0.95
    proposals = []

    for old_number in sorted(free_old):
        old = old_by_number[old_number]

        if old.is_blank or len(old.norm) < 15:
            continue

        for start in sorted(free_new):
            for size in (2, 3):
                group = list(range(start, start + size))

                if not all(n in free_new for n in group):
                    continue
                if any(new_by_number[n].is_blank for n in group):
                    continue

                joined = " ".join(
                    new_by_number[n].norm for n in group
                )
                similarity = 1.0 - norm_dist(old.norm, joined)

                if similarity >= MIN_SIMILARITY:
                    proposals.append(
                        (similarity, old_number, group)
                    )

    # Choose strongest non-overlapping proposals.
    proposals.sort(key=lambda p: (-p[0], p[1], p[2]))

    recovered = {}
    used_new = set()

    for score, old_number, group in proposals:
        if old_number in recovered:
            continue
        if any(n in used_new for n in group):
            continue

        recovered[old_number] = group
        used_new.update(group)

    return recovered

def detect_merges(
    old_lines: List[Line],
    new_lines: List[Line],
    mapping: Mapping,
    free_old: set,
    free_new: set,
) -> Mapping:
    """Return {old: [new]} for old lines folded into a single new line
    free_old / free_new are the line numbers that no earlier step matched
    Only runs of consecutive free, non-blank old lines are considered
    """
    
    old_by_number = {line.number: line for line in old_lines}
    new_by_number = {line.number: line for line in new_lines}

    proposals = []  # (score, new_number, [old numbers])
    for n in sorted(free_new):
        target = new_by_number[n].norm
        if not target:
            continue
        for start in sorted(free_old):
            run = [start]
            while True:
                text = " ".join(old_by_number[o].norm for o in run)
                sim = 1.0 - norm_dist(text, target)
                if len(run) >= 2:
                    best_single = max(1.0 - norm_dist(old_by_number[o].norm, target) for o in run)
                    if sim >= MERGE_THRESHOLD and sim >= best_single + MERGE_MARGIN:
                        proposals.append((sim, n, list(run)))
                nxt = run[-1] + 1
                if len(run) >= MAX_MERGE or nxt not in free_old or old_by_number[nxt].is_blank:
                    break
                run.append(nxt)

    result: Mapping = {}
    used_old: set = set()
    used_new: set = set()
    for sim, n, run in sorted(proposals, key=lambda p: (-p[0], p[1], p[2])):
        if n in used_new or any(o in used_old for o in run):
            continue
        used_new.add(n)
        used_old.update(run)
        for o in run:
            result[o] = [n]
    return result
