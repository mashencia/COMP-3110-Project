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

from .candidates import(
    _content_similarity, 
    _context_vectors, 
    _cosine, 
    CONTENT_WEIGHT, 
    CONTEXT_WEIGHT
)

SIMILARITY_THRESHOLD = 0.6

def calculate_similarity(old_line, new_line, old_context, new_context):
    #recalculate exact count and context similarity
    content = _content_similarity(old_line.norm, new_line.norm)
    context = _cosine (old_context, new_context)
    return (CONTENT_WEIGHT * content + CONTEXT_WEIGHT * context)

def score_candidates(candidates, old_lines, new_lines):
    #recalculate similarity for each candidate pair
    scored_candidates = []

    old_contexts = _context_vectors(old_lines)
    new_contexts = _context_vectors(new_lines)

    old_lookup = {line.number: line for line in old_lines}
    new_lookup = {line.number: line for line in new_lines}

    for old_number, candidate_list in candidates.items():
        for candidate in candidate_list:
            new_number = candidate.new

            score = calculate_similarity( 
                old_lookup[old_number], 
                new_lookup[new_number], 
                old_contexts[old_number], 
                new_contexts[new_number]
            )

            scored_candidates.append((old_number, new_number, score))

    return scored_candidates

def filter_candidates(scored_candidates):
    #remove candidate matches below threshold
    return[
        candidate for candidate in scored_candidates
        if candidate[2] >= SIMILARITY_THRESHOLD
    ]


def resolve_conflicts(
    candidates: Dict[int, List[Candidate]],
    old_lines: List[Line],
    new_lines: List[Line],
) -> Dict[int, int]:

    #recalculate exact similarity scores
    scored_candidates = score_candidates(candidates, old_lines, new_lines)

    #remove candidates below the threshold
    filtered_candidates = filter_candidates(scored_candidates)

    #sort by highest similarity score first
    sorted_candidates = sorted(filtered_candidates, key=lambda c: (-c[2], c[0], c[1]))

    mappings = {}
    used_new_lines = set()

    #resolve competing matches
    for old_number, new_number, score in sorted_candidates:
        if (old_number not in mappings and new_number not in used_new_lines):
            mappings[old_number] = new_number
            used_new_lines.add(new_number)

    return mappings
