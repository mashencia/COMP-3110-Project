"""Step 4b - Align leftover lines inside the gaps between unchanged lines.

Steps 3-4 match leftover lines globally by similarity, with a strict cut-off so
that unrelated lines are not paired up. That is right for moved lines, but it
throws away heavily edited lines (e.g. every variable renamed) even when it is
obvious from their POSITION what they became:

    old                         new
    def f(items):               def f(items):        <- unchanged (anchor)
        subtotal = sum(items)       net = sum(items)
        return subtotal             return net
    print(1)                    print(1)             <- unchanged (anchor)

Between two anchors the leftover old lines and the leftover new lines can only
correspond to each other (any other pairing would cross an anchor), so we align
them in order with a small dynamic program that maximises the total similarity 
and only pairs lines scoring >= GAP_THRESHOLD.
That threshold can be much lower than the global one, because position already
provides strong evidence.

Only lines that steps 3-4 left unmatched are considered, so moved lines and
confident matches are never disturbed.
"""

from __future__ import annotations

from typing import Dict, List, Set

from .candidates import CONTENT_WEIGHT, CONTEXT_WEIGHT, _content_similarity, _context_vectors, _cosine
from .models import Line

GAP_THRESHOLD = 0.4   # minimum combined similarity to pair two lines in a gap
MIN_CONTENT = 0.15    # and at least this much similarity of the line text itself
MAX_CELLS = 250_000   # skip gaps bigger than this many old x new pairs 

_NEG = float("-inf")


def align_gaps(
    old_lines: List[Line],
    new_lines: List[Line],
    anchors: Dict[int, int],
    free_old: Set[int],
    free_new: Set[int],
    threshold: float = None,
) -> Dict[int, int]:
    """Return {old: new} for leftover lines paired by in-order alignment.

    anchors   : old -> new matches that are in order (the step 2 matches).
    free_old  : old line numbers still unmatched (and allowed to be matched).
    free_new  : new line numbers still unmatched (and allowed to be matched).
    """
    if threshold is None:
        threshold = GAP_THRESHOLD
    if not free_old or not free_new:
        return {}

    old_by = {l.number: l for l in old_lines}
    new_by = {l.number: l for l in new_lines}
    old_ctx = _context_vectors(old_lines)
    new_ctx = _context_vectors(new_lines)

    # anchor boundaries, including virtual ones before line 1 and after the last line
    bounds = [(0, 0)] + sorted(anchors.items()) + [(len(old_lines) + 1, len(new_lines) + 1)]

    result: Dict[int, int] = {}
    for (oa, na), (ob, nb) in zip(bounds, bounds[1:]):
        olds = [o for o in range(oa + 1, ob) if o in free_old]
        news = [n for n in range(na + 1, nb) if n in free_new]
        if not olds or not news or len(olds) * len(news) > MAX_CELLS:
            continue
        result.update(_align(olds, news, old_by, new_by, old_ctx, new_ctx, threshold))
    return result


def _align(olds, news, old_by, new_by, old_ctx, new_ctx, threshold) -> Dict[int, int]:
    m, n = len(olds), len(news)
    sim = [[0.0] * n for _ in range(m)]
    for i, o in enumerate(olds):
        for j, nw in enumerate(news):
            content = _content_similarity(old_by[o].norm, new_by[nw].norm)
            context = _cosine(old_ctx[o], new_ctx[nw])
            sim[i][j] = CONTENT_WEIGHT * content + CONTEXT_WEIGHT * context if content >= MIN_CONTENT else 0.0

    # best[i][j] = best total gain aligning olds[:i] with news[:j]
    best = [[0.0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            s = sim[i - 1][j - 1]
            take = best[i - 1][j - 1] + s if s >= threshold else _NEG
            best[i][j] = max(best[i - 1][j], best[i][j - 1], take)

    pairs: Dict[int, int] = {}
    i, j = m, n
    while i > 0 and j > 0:
        s = sim[i - 1][j - 1]
        if s >= threshold and best[i][j] == best[i - 1][j - 1] + s:
            pairs[olds[i - 1]] = news[j - 1]
            i -= 1
            j -= 1
        elif best[i][j] == best[i - 1][j]:
            i -= 1
        else:
            j -= 1
    return pairs
