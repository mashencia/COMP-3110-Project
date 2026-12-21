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

GAP_THRESHOLD = 0.35  # minimum combined similarity to pair two lines in a gap (0.30-0.375 all give the same results)
MIN_CONTENT = 0.4     # and the line text itself must be at least 40% similar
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


# Step 5c - neighbour extension (added during integration).
#
# After every other step, an old line can still be unmatched although the line
# right before or after it is matched and the new line next to that match is free:
# e.g. one branch of an if-chain rewritten as a switch case scores 0.49, just under
# step 4's threshold, while the lines around it were matched. Lines usually move
# together, so we extend matched runs: the unmatched old line takes the free new line
# next to its neighbour's match if they pass the same bar as gap alignment
# (combined score >= GAP_THRESHOLD and text similarity >= MIN_CONTENT).
# Repeated until nothing changes, so a run can grow by more than one line.

MAX_EXTEND_ROUNDS = 5


def _nonblank_neighbours(lines: List[Line]):
    prev: Dict[int, int] = {}
    nxt: Dict[int, int] = {}
    last = None
    for line in lines:
        if line.is_blank:
            continue
        if last is not None:
            prev[line.number] = last
            nxt[last] = line.number
        last = line.number
    return prev, nxt


def extend_runs(
    old_lines: List[Line],
    new_lines: List[Line],
    mapping: Dict[int, List[int]],
    free_old: Set[int],
    free_new: Set[int],
) -> Dict[int, int]:
    """Return {old: new} for unmatched lines that continue a matched neighbour's run.

    mapping  : every match so far {old: [new, ...]}; only one-line matches are extended
    free_old : old lines still unmatched (and allowed to be matched)
    free_new : new lines still unmatched (and allowed to be matched)
    """
    if not free_old or not free_new:
        return {}
    old_by = {l.number: l for l in old_lines}
    new_by = {l.number: l for l in new_lines}
    old_ctx = _context_vectors(old_lines)
    new_ctx = _context_vectors(new_lines)
    old_prev, old_next = _nonblank_neighbours(old_lines)
    new_prev, new_next = _nonblank_neighbours(new_lines)

    single = {o: ns[0] for o, ns in mapping.items() if len(ns) == 1}
    free_old, free_new = set(free_old), set(free_new)
    added: Dict[int, int] = {}

    for _ in range(MAX_EXTEND_ROUNDS):
        changed = False
        for o in sorted(free_old):
            options = set()
            p = old_prev.get(o)
            if p in single and new_next.get(single[p]) in free_new:
                options.add(new_next[single[p]])
            q = old_next.get(o)
            if q in single and new_prev.get(single[q]) in free_new:
                options.add(new_prev[single[q]])
            best = None
            for n in sorted(options):
                content = _content_similarity(old_by[o].norm, new_by[n].norm)
                score = CONTENT_WEIGHT * content + CONTEXT_WEIGHT * _cosine(old_ctx[o], new_ctx[n])
                if score >= GAP_THRESHOLD and content >= MIN_CONTENT and (best is None or score > best[0]):
                    best = (score, n)
            if best is not None:
                n = best[1]
                added[o] = single[o] = n
                free_old.discard(o)
                free_new.discard(n)
                changed = True
        if not changed:
            break
    return added
