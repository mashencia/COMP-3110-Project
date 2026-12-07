"""Step 3 - Generate candidate matches for leftover lines (This is for marias part).

PLACEHOLDER: returns no candidates, so the pipeline still runs end to end.
Replace the body of generate_candidates() - keep the signature.

Contract (checked by pipeline.py - you'll get a clear error if it's broken):
  Inputs
    old_lines, new_lines : the FULL files as List[Line]. Use them for context
                           (e.g. the 4 lines above and below a line).
    left                 : leftover OLD lines from step 2 - find matches for these.
    right                : leftover NEW lines from step 2 - the only allowed matches.
  Output
    {old_line_number: [Candidate(new=..., score=..., content=..., context=...), ...]}
    - keys must be line numbers from `left`
    - every Candidate.new must be a line number from `right`
    - score must be between 0 and 1 (higher = more similar)
    - list them best first; old lines with no candidates can be left out
  Compare line.norm (step 1 output), not line.text.
"""

from __future__ import annotations

from typing import Dict, List

from .models import Candidate, Line


def generate_candidates(
    old_lines: List[Line],
    new_lines: List[Line],
    left: List[Line],
    right: List[Line],
) -> Dict[int, List[Candidate]]:
    # TODO(Marias): Levenshtein (content) + cosine (context) similarity
    return {}
