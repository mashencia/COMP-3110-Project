"""Step 5 - Detect line splits (Saras part).

Takes a candidate line
Computes levenshtein distance
Continuously checks: does it get better or worse by adding line above vs below?
If levenshtein distance went up/stayed the same then break out of loop
"""


from __future__ import annotations

import re
from typing import List

import Levenshtein

from .models import Line, Mapping


# A line only joins a split if it makes the joined text closer to the old line by at
# least this much (Linh). With the word guard below it doesn't change our results, but it
# stops a split from growing on tiny, accidental improvements.
MIN_SPLIT_IMPROVEMENT = 0.03


def norm_dist(a: str, b: str) -> float:
    return Levenshtein.distance(a,b)/(max(len(a),len(b), 1)) # 1 is necessary bc a line could be blank


# Only let a new line join a split if it actually brings back part of the old line.
# Without this, adding any short line ("break;", "}") can lower the NORMALIZED distance
# just because the joined text gets longer, even though it has nothing to do with the old line.
SPLIT_GUARD = True
_WORD = re.compile(r"\w+")


def _contributes(old_norm: str, line_norm: str) -> bool:
    words = _WORD.findall(line_norm)
    if words:  # must share at least one word with the old line
        return bool(set(words) & set(_WORD.findall(old_norm)))
    # punctuation-only line ("{", ");"): every symbol must appear in the old line
    return all(ch in old_norm for ch in line_norm if not ch.isspace())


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
            if (above in new_by_number and not new_by_number[above].is_blank and above not in claimed
                    and (not SPLIT_GUARD or _contributes(old_line.norm, new_by_number[above].norm))):
                joined = " ".join(
                    [new_by_number[above].norm]
                    + [new_by_number[new_number].norm for new_number in sorted(group)]
                )
                above_score = norm_dist(old_line.norm, joined)

            if (below in new_by_number and not new_by_number[below].is_blank and below not in claimed
                    and (not SPLIT_GUARD or _contributes(old_line.norm, new_by_number[below].norm))):
                joined = " ".join(
                    [new_by_number[new_number].norm for new_number in sorted(group)]
                    + [new_by_number[below].norm]
                )
                below_score = norm_dist(old_line.norm, joined)

            if above_score == float("inf") and below_score == float("inf"):
                break

            if above_score <= below_score: # tie goes to above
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


# Step 5a - recover splits that no earlier step anchored (Linh).
# detect_splits only grows a split from a line that is already matched. When a line is
# broken into small pieces ("processData(" / "input," / "options);"), no single piece is
# similar enough to be matched first, so the split is never found. Here we compare a free
# old line with every run of 2-3 consecutive free new lines joined together.
RECOVER_MIN_SIMILARITY = 0.95  # the joined lines must be almost exactly the old line
RECOVER_MIN_LENGTH = 15        # skip short old lines, too easy to match by accident


def recover_unmatched_splits(
    old_lines: List[Line],
    new_lines: List[Line],
    free_old: set,
    free_new: set,
) -> Mapping:
    """Find strong 2-3 line splits missed by earlier stages."""
    old_by_number = {line.number: line for line in old_lines}
    new_by_number = {line.number: line for line in new_lines}

    proposals = []

    for old_number in sorted(free_old):
        old = old_by_number[old_number]

        if old.is_blank or len(old.norm) < RECOVER_MIN_LENGTH:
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

                if similarity >= RECOVER_MIN_SIMILARITY:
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

    if MERGE_EXTEND:
        result.update(_extend_merges(old_by_number, new_by_number, mapping, set(free_old) - used_old))
    return result


# Part 2 of step 5b, the mirror image of detect_splits: an earlier step often matches
# the longest piece of a merge on its own ("\"hello world\";" -> "String msg = \"hello world\";"),
# which leaves the other pieces ("String msg =") unmatched. Starting from a matched pair,
# keep adding the free old line just above or below while the joined old text gets closer
# to the new line. Same guard as splits: the added line must share words with the new line.
MERGE_EXTEND = True


def _extend_merges(old_by_number, new_by_number, mapping: Mapping, free_old: set) -> Mapping:
    result: Mapping = {}
    for old_number, new_numbers in sorted(mapping.items()):
        if len(new_numbers) != 1 or old_number not in old_by_number:
            continue  # a split line is handled by step 5
        new_number = new_numbers[0]
        target = new_by_number[new_number].norm
        if not target:
            continue

        def usable(o):
            return (o in free_old and not old_by_number[o].is_blank
                    and _contributes(target, old_by_number[o].norm))

        group = [old_number]
        best = norm_dist(old_by_number[old_number].norm, target)
        while len(group) < MAX_MERGE:
            scores = {}
            for o in (min(group) - 1, max(group) + 1):
                if usable(o):
                    text = " ".join(old_by_number[x].norm for x in sorted(group + [o]))
                    scores[o] = norm_dist(text, target)
            if not scores:
                break
            pick = min(scores, key=lambda o: (scores[o], o))  # tie goes to the line above
            if scores[pick] >= best:
                break
            group.append(pick)
            free_old.discard(pick)
            best = scores[pick]
        for o in group:
            if o != old_number:
                result[o] = [new_number]
    return result
