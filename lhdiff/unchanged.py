"""Step 2 - Detect unchanged lines (Yousif).

Lines that are identical after step 1 and still appear in the same order in
both files are matched right away. Everything that's left over goes to the
later steps:

    left  = old lines with no match yet  (deleted, edited, or moved)
    right = new lines with no match yet  (added, edited, or moved)

How it works:
  1. Match the common prefix and suffix of the two files (lines that are equal
     at the very start / very end). GNU diff and git do the same thing.
  2. Run difflib.SequenceMatcher on the middle part. It repeatedly finds the
     longest run of identical lines in the same order and matches it.

Why trim the prefix/suffix first? difflib breaks ties by picking the EARLIEST
match. With two closing braces at the end of the old file and one in the new
file, it would match the wrong "}" (the first one). Matching from the end
first lines them up the way a person would.

Why autojunk=False? By default difflib ignores lines that appear in more than
1% of a file with 200+ lines (e.g. "}" or blank lines) - so in big files it
would never match closing braces. We want every line considered.

Why are punctuation-only lines ("}", "{", ");") junk? They carry no information
of their own, so difflib should not anchor a match on one: an isolated "}"
between two changed lines would be paired with whichever "}" comes first, often
the wrong one. As junk, such a line is still matched when it extends a longer
run of identical lines (difflib adds junk at the edges of a match), and the
prefix/suffix step still matches it. Otherwise it is left for steps 3-4, which
use the surrounding lines to pick the right copy.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Dict, List

from .models import Line


def _is_junk(norm: str) -> bool:
    """A non-blank line with no letters or digits, e.g. "}" or ");"."""
    return norm != "" and not any(ch.isalnum() for ch in norm)


@dataclass
class UnchangedResult:
    matches: Dict[int, int]  # old line number -> new line number (1-to-1)
    left: List[Line]         # unmatched old lines, in file order
    right: List[Line]        # unmatched new lines, in file order


def match_unchanged(old: List[Line], new: List[Line]) -> UnchangedResult:
    """Match lines whose normalized text is identical and in the same order."""
    a = [line.norm for line in old]
    b = [line.norm for line in new]
    matches: Dict[int, int] = {}

    # 1. common prefix
    start = 0
    while start < len(a) and start < len(b) and a[start] == b[start]:
        matches[old[start].number] = new[start].number
        start += 1

    # 1. common suffix (never overlapping the prefix)
    end_a, end_b = len(a), len(b)
    while end_a > start and end_b > start and a[end_a - 1] == b[end_b - 1]:
        end_a -= 1
        end_b -= 1
        matches[old[end_a].number] = new[end_b].number

    # 2. difflib on the middle part
    matcher = SequenceMatcher(_is_junk, a[start:end_a], b[start:end_b], autojunk=False)
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            i = start + block.a + k
            j = start + block.b + k
            matches[old[i].number] = new[j].number

    matched_new = set(matches.values())
    left = [line for line in old if line.number not in matches]
    right = [line for line in new if line.number not in matched_new]
    return UnchangedResult(matches=dict(sorted(matches.items())), left=left, right=right)
