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

            if above_score <= below_score: # tie goes to above
                if above_score >= best:
                    break
                group.append(above)
                claimed.add(above)
                best = above_score
            else:
                if below_score >= best:
                    break
                group.append(below)
                claimed.add(below)
                best = below_score

        result[old_number] = sorted(set(group))

    return result
