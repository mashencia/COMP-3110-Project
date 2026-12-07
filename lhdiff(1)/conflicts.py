"""Step 4 - Resolve conflicts and pick the final match (This is for Natalies part).

PLACEHOLDER: picks nothing, so the pipeline still runs end to end.
Replace the body of resolve_conflicts() - keep the signature.

Contract (checked by pipeline.py - you'll get a clear error if it's broken):
  Inputs
    candidates           : output of step 3, {old_line_number: [Candidate, ...]}
    old_lines, new_lines : the FULL files as List[Line], in case you want to
                           recompute a textual similarity score.
  Output
    {old_line_number: new_line_number}  - ONE new line per old line
    - only old lines that appear in `candidates`
    - only new lines that appear in their candidate list
    - no new line used twice (that's the conflict you're resolving)
    - leave an old line out if no candidate passes the threshold
"""

from __future__ import annotations

from typing import Dict, List

from .models import Candidate, Line


def resolve_conflicts(
    candidates: Dict[int, List[Candidate]],
    old_lines: List[Line],
    new_lines: List[Line],
) -> Dict[int, int]:
    # TODO(Natalie): highest score above threshold, one old line per new line
    return {}
