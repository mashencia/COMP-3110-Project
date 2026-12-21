"""Step 4 - Resolve conflicts and pick the final match (This is for Natalies part).

PLACEHOLDER: picks nothing, so the pipeline still runs end to end.
Replace the body of resolve_conflicts() - keep the signature.

Contract (checked by pipeline.py - you'll get a clear error if it's broken):
  Inputs
    candidates           : output of step 3, {old_line_number: [Candidate, ...]}
    old_lines, new_lines : the FULL files as List[Line], in case you want to
                           recompute a textual similarity score.
    anchors              : step 2's unchanged matches {old: new} (optional), used
                           for the position tie-breaker below.
  Output
    {old_line_number: new_line_number}  - ONE new line per old line
    - only old lines that appear in `candidates`
    - only new lines that appear in their candidate list
    - no new line used twice (that's the conflict you're resolving)
    - leave an old line out if no candidate passes the threshold
"""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from typing import Callable, Dict, List, Optional

from .models import Candidate, Line

from .candidates import(
    _content_similarity, 
    _context_vectors, 
    _cosine, 
    CONTENT_WEIGHT, 
    CONTEXT_WEIGHT
)

SIMILARITY_THRESHOLD = 0.5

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


# A new line whose exact text appears more than once in the new file ("}", "try {",
# "} catch (JavaModelException e) {") can't be told apart from its copies by its text:
# every copy gets the same content score. For those, the surrounding lines must agree at
# least a little (context similarity >= DUPLICATE_CONTEXT_MIN) or the pair is dropped.
# Without this, a deleted "}" gets matched to a leftover "}" hundreds of lines away.
# Any value from 0.10 to 0.40 gives the same or better results on both datasets; we use 0.25.
DUPLICATE_CONTEXT_MIN = 0.25


class _DuplicateCheck:
    def __init__(self, old_lines, new_lines):
        self.counts = Counter(l.norm for l in new_lines if not l.is_blank)
        self.new_text = {l.number: l.norm for l in new_lines}
        self.old_ctx = _context_vectors(old_lines)
        self.new_ctx = _context_vectors(new_lines)

    def ok(self, old_number, new_number):
        if self.counts[self.new_text[new_number]] < 2:
            return True  # unique text: the content score is meaningful on its own
        return _cosine(self.old_ctx[old_number], self.new_ctx[new_number]) >= DUPLICATE_CONTEXT_MIN


def drop_ambiguous_duplicates(scored_candidates, old_lines, new_lines):
    check = _DuplicateCheck(old_lines, new_lines)
    return [c for c in scored_candidates if check.ok(c[0], c[1])]


# Position tie-breaker (added during integration).
#
# Most lines stay where they were: a line that sat between two unchanged lines
# (step 2's anchors) usually still sits between them in the new file. When the same
# or similar text appears in several places (copied loops, repeated "}" or
# "try {"), the highest score alone can pick a copy in a completely different method.
# So candidates are accepted in order of score + POSITION_BONUS * closeness, where
# closeness is 1.0 between the new positions of the line's nearest unchanged
# neighbours and falls off with distance: 1 / (1 + distance / POSITION_SCALE).
# It only changes the order: a candidate still needs SIMILARITY_THRESHOLD on its own
# score, and a moved line whose score is clearly higher still wins.
#
# Results are identical for POSITION_BONUS from 0.25 to 0.5 and POSITION_SCALE from
# 2 to 10 lines; on the held-out mutation benchmark it lowered the errors from 44 to
# 38 without changing the lines in moved blocks.

POSITION_BONUS = 0.3
POSITION_SCALE = 5.0


def position_closeness(anchors: Optional[Dict[int, int]], new_count: int) -> Optional[Callable[[int, int], float]]:
    """closeness(old, new): 1.0 if `new` lies between the new positions of the unchanged
    lines just above and below `old`, smaller the further away it is. None without anchors."""
    if not anchors:
        return None
    olds = sorted(anchors)

    def closeness(old: int, new: int) -> float:
        i = bisect_left(olds, old)
        low = anchors[olds[i - 1]] if i > 0 else 0
        high = anchors[olds[i]] if i < len(olds) else new_count + 1
        if low > high:
            low, high = high, low
        distance = 0 if low < new < high else min(abs(new - low), abs(new - high))
        return 1.0 / (1.0 + distance / POSITION_SCALE)

    return closeness


def resolve_conflicts(
    candidates: Dict[int, List[Candidate]],
    old_lines: List[Line],
    new_lines: List[Line],
    anchors: Optional[Dict[int, int]] = None,
) -> Dict[int, int]:

    #recalculate exact similarity scores
    scored_candidates = score_candidates(candidates, old_lines, new_lines)

    #duplicated lines ("}") need some support from their surroundings
    scored_candidates = drop_ambiguous_duplicates(scored_candidates, old_lines, new_lines)

    #remove candidates below the threshold
    filtered_candidates = filter_candidates(scored_candidates)

    #sort by highest similarity score first (plus the position tie-breaker when step 2's anchors are given)
    closeness = position_closeness(anchors, len(new_lines)) if POSITION_BONUS else None

    def priority(c):
        return c[2] + POSITION_BONUS * closeness(c[0], c[1]) if closeness else c[2]

    sorted_candidates = sorted(filtered_candidates, key=lambda c: (-priority(c), c[0], c[1]))

    mappings = {}
    used_new_lines = set()

    #resolve competing matches
    for old_number, new_number, score in sorted_candidates:
        if (old_number not in mappings and new_number not in used_new_lines):
            mappings[old_number] = new_number
            used_new_lines.add(new_number)

    return mappings


# Step 4a - position-aware refinement (added during integration).
#
# Step 4 picks the highest-scoring candidate for each old line. When a file has
# repeated code (copied blocks, renamed copies), several new lines score almost the
# same and the pick is close to random. Lines usually move together, so among
# candidates that pass the threshold we give a small bonus to the one that keeps the
# old line next to the same neighbours it had before (its previous/next non-blank
# old line is matched to the previous/next non-blank new line).
#
# ADJACENCY_BONUS: results are identical for any value from 0.10 to 0.30, we use the middle.

ADJACENCY_BONUS = 0.15
MAX_ROUNDS = 3


def _neighbours(lines: List[Line]):
    """previous / next non-blank line number for every non-blank line."""
    prev, nxt, last = {}, {}, None
    for line in lines:
        if line.is_blank:
            continue
        if last is not None:
            prev[line.number] = last
            nxt[last] = line.number
        last = line.number
    return prev, nxt


def refine_by_position(
    candidates: Dict[int, List[Candidate]],
    chosen: Dict[int, int],
    anchors: Dict[int, int],
    old_lines: List[Line],
    new_lines: List[Line],
) -> Dict[int, int]:
    """Re-pick step 4's matches using adjacency as a tie-breaker.

    candidates : step 3 output
    chosen     : step 4 output {old: new}
    anchors    : step 2 output {old: new} (unchanged lines)
    Returns the same old lines, possibly with different (still unused) new lines.
    """
    if not chosen:
        return chosen
    chosen = dict(chosen)
    duplicates = _DuplicateCheck(old_lines, new_lines)
    old_prev, old_next = _neighbours(old_lines)
    new_prev, new_next = _neighbours(new_lines)
    score = {o: {c.new: c.score for c in cands} for o, cands in candidates.items()}

    for _ in range(MAX_ROUNDS):
        full = {**anchors, **chosen}
        owner = {n: o for o, n in full.items()}
        changed = False
        for o in sorted(chosen):
            current = chosen[o]

            def adjacency(n):
                before = old_prev.get(o) in full and full[old_prev[o]] == new_prev.get(n)
                after = old_next.get(o) in full and full[old_next[o]] == new_next.get(n)
                return int(before) + int(after)

            best, best_value = current, score[o][current] + ADJACENCY_BONUS * adjacency(current)
            for n, s in score[o].items():
                if s < SIMILARITY_THRESHOLD or (n != current and (n in owner or not duplicates.ok(o, n))):
                    continue
                value = s + ADJACENCY_BONUS * adjacency(n)
                if value > best_value + 1e-9:
                    best, best_value = n, value
            if best != current:
                del owner[current]
                owner[best] = o
                chosen[o] = full[o] = best
                changed = True
        if not changed:
            break
    return chosen
