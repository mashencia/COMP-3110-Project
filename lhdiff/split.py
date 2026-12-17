"""Step 5 - Detect line splits (Saras part).

PLACEHOLDER: returns the mapping unchanged, so the pipeline still runs.
Replace the body of detect_splits() - keep the signature.

Contract (checked by pipeline.py - you'll get a clear error if it's broken):
  Inputs
    old_lines, new_lines : the FULL files as List[Line]
    mapping              : every match so far (steps 2 + 4), {old: [new]}
                           A new line is "unmatched" if it isn't in any list here.
  Output
    the updated mapping, e.g. {40: [20, 21, 22], ...}
    - you may ADD unmatched new lines to an old line's list
    - you may map an old line that isn't in `mapping` yet
    - don't remove or move matches that are already there
    - no new line can belong to two old lines
    (order inside a list doesn't matter - the pipeline sorts them)
"""

from __future__ import annotations

from typing import List

from .models import Line, Mapping


def detect_splits(
    old_lines: List[Line],
    new_lines: List[Line],
    mapping: Mapping,
) -> Mapping:
    # TODO(Sara): grow groups of consecutive unmatched new lines while the
    # normalized Levenshtein distance to the old line keeps going down
    return mapping
