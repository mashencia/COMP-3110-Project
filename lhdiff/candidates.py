"""Step 3 - Generate candidate matches for leftover lines (This is for marias part).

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

import hashlib
import math
import re
from bisect import bisect_left
from collections import Counter
from typing import Dict, List, Optional

import Levenshtein

from .models import Candidate, Line

# LHDiff defaults (Asaduzzaman et al., 2013)
K = 4                 # context: 4 lines above + 4 below
TOP_K = 15            # candidates kept per old line
CONTENT_WEIGHT = 0.6  # the line itself counts most
CONTEXT_WEIGHT = 0.4  # surroundings break ties between lookalike lines

# Context words are weighted by how rare they are in the file (inverse document
# frequency, the standard smoothed form ln((1 + N) / (1 + df)) + 1, where N is the
# number of lines and df the number of lines containing the word). A rare identifier
# near a line ("fRightResource") says much more about where it belongs than "if",
# "int" or "return", which appear everywhere. This raised accuracy on both datasets
# and lowered the errors on the held-out mutation benchmark from 49 to 44.
CONTEXT_IDF = True

METHOD = "exact"      # or "simhash" (the paper's shortlist)
SIMHASH_BITS = 64

_WORD = re.compile(r"\w+")  # identifiers and numbers, no punctuation


def _content_similarity(a: str, b: str) -> float:
    return 1.0 - Levenshtein.distance(a, b) / max(len(a), len(b), 1)  # 1: both may be empty


def _idf(words: List[List[str]]) -> Dict[str, float]:
    """Smoothed inverse document frequency of each word, counting the file's lines as documents."""
    lines_with = Counter(w for line_words in words for w in set(line_words))
    n = len(words)
    return {w: math.log((1 + n) / (1 + df)) + 1 for w, df in lines_with.items()}


def _context_vectors(lines: List[Line]) -> Dict[int, Counter]:
    """Words in the K non-blank lines above and below each line (the line itself excluded).
    Each occurrence counts its rarity weight (CONTEXT_IDF) or 1."""
    words = [_WORD.findall(line.norm) for line in lines]
    weight = _idf(words) if CONTEXT_IDF else None
    nonblank = [i for i, line in enumerate(lines) if not line.is_blank]
    vectors = {}
    for i, line in enumerate(lines):
        pos = bisect_left(nonblank, i)
        after = pos + 1 if pos < len(nonblank) and nonblank[pos] == i else pos  # skip the line itself
        window = nonblank[max(0, pos - K):pos] + nonblank[after:after + K]
        vector = Counter()
        for j in window:
            for w in words[j]:
                vector[w] += weight[w] if weight else 1
        vectors[line.number] = vector
    return vectors


def _cosine(a: Counter, b: Counter) -> float:
    dot = sum(a[w] * b[w] for w in a.keys() & b.keys())
    if dot == 0:
        return 0.0
    length = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return min(1.0, dot / length)  # float rounding


def _simhash(words: Counter) -> Optional[int]:
    if not words:
        return None
    weights = [0] * SIMHASH_BITS
    for word, count in words.items():
        h = int.from_bytes(hashlib.blake2b(word.encode(), digest_size=SIMHASH_BITS // 8).digest(), "big")
        for bit in range(SIMHASH_BITS):
            weights[bit] += count if h >> bit & 1 else -count
    return sum(1 << bit for bit, w in enumerate(weights) if w > 0)


def _hash_similarity(a: Optional[int], b: Optional[int]) -> float:
    if a is None or b is None:
        return 0.0
    return 1.0 - bin(a ^ b).count("1") / SIMHASH_BITS


def _content_words(norm: str) -> Counter:
    return Counter(_WORD.findall(norm) or ([norm] if norm else []))  # "}" stays one word


def _features(lines: List[Line], context: Dict[int, Counter]) -> Dict[int, tuple]:
    if METHOD == "exact":
        return {l.number: (l.norm, context[l.number]) for l in lines}
    return {l.number: (_simhash(_content_words(l.norm)), _simhash(context[l.number])) for l in lines}


# METHOD -> (content similarity, context similarity)
_SIMILARITY = {
    "exact": (_content_similarity, _cosine),
    "simhash": (_hash_similarity, _hash_similarity),
}


def generate_candidates(
    old_lines: List[Line],
    new_lines: List[Line],
    left: List[Line],
    right: List[Line],
) -> Dict[int, List[Candidate]]:
    if METHOD not in _SIMILARITY:
        raise ValueError(f"METHOD must be one of {sorted(_SIMILARITY)}, got {METHOD!r}")
    if not left or not right:
        return {}
    content_sim, context_sim = _SIMILARITY[METHOD]
    old_f = _features(left, _context_vectors(old_lines))
    new_f = _features(right, _context_vectors(new_lines))

    result: Dict[int, List[Candidate]] = {}
    for old in left:
        old_content, old_context = old_f[old.number]
        cands = []
        for new in right:
            new_content, new_context = new_f[new.number]
            content = content_sim(old_content, new_content)
            context = context_sim(old_context, new_context)
            score = CONTENT_WEIGHT * content + CONTEXT_WEIGHT * context
            cands.append(Candidate(new=new.number, score=score, content=content, context=context))
        cands.sort(key=lambda c: (-c.score, c.new))  # best first, ties by line number
        result[old.number] = cands[:TOP_K]
    return result
