import pytest
from collections import Counter

from lhdiff.models import Line, Candidate
from lhdiff.conflicts import (
    calculate_similarity,
    score_candidates,
    filter_candidates,
    resolve_conflicts
)


def test_filter_candidates():
    scored_candidates = [
        (1, 5, 0.95),
        (2, 6, 0.40),
        (3, 7, 0.60)
    ]

    result = filter_candidates(scored_candidates)

    assert result == [
        (1, 5, 0.95),
        (3, 7, 0.60)
    ]


def test_all_candidates_pass():
    scored_candidates = [
        (1, 5, 0.95),
        (2, 6, 0.85),
        (3, 7, 0.75)
    ]

    assert filter_candidates(scored_candidates) == scored_candidates


def test_all_candidates_fail():
    scored_candidates = [
        (1, 5, 0.20),
        (2, 6, 0.40),
        (3, 7, 0.49) # updated due to changed threshold
    ]

    assert filter_candidates(scored_candidates) == []


def test_threshold_boundary():
    scored_candidates = [
        (1, 5, 0.49), # updated due to changed threshold
        (2, 6, 0.50),
        (3, 7, 0.51)
    ]

    assert filter_candidates(scored_candidates) == [
        (2, 6, 0.50),
        (3, 7, 0.51)
    ]


def test_empty_candidates():
    assert filter_candidates([]) == []

def test_identical_similarity():
    old_line = Line(1, "return x", "return x")
    new_line = Line(2, "return x", "return x")

    old_context = Counter({"print": 1})
    new_context = Counter({"print": 1})

    result = calculate_similarity(
        old_line, new_line, old_context, new_context
    )

    assert result == pytest.approx(1.0)


def test_different_similarity():
    old_line = Line(1, "abc", "abc")
    new_line = Line(2, "xyz", "xyz")

    old_context = Counter({"apple": 1})
    new_context = Counter({"banana": 1})

    result = calculate_similarity(
        old_line, new_line, old_context, new_context
    )

    assert result == pytest.approx(0.0)


def test_weighted_similarity():
    old_line = Line(1, "return x", "return x")
    new_line = Line(2, "return x", "return x")

    old_context = Counter({"apple": 1})
    new_context = Counter({"banana": 1})

    result = calculate_similarity(
        old_line, new_line, old_context, new_context
    )

    assert result == pytest.approx(0.6)

def test_score_candidates():
    old_lines = [
        Line(1, "return x", "return x")
    ]

    new_lines = [
        Line(5, "return x", "return x")
    ]

    candidates = {
        1: [Candidate(new=5, score=0.8)]
    }

    result = score_candidates(
        candidates, old_lines, new_lines
    )

    assert len(result) == 1
    assert result[0][0] == 1
    assert result[0][1] == 5
    assert result[0][2] == pytest.approx(0.6)


def test_score_empty_candidates():
    assert score_candidates({}, [], []) == []

def test_single_valid_match():
    old_lines = [
        Line(1, "return x", "return x")
    ]

    new_lines = [
        Line(5, "return x", "return x")
    ]

    candidates = {
        1: [Candidate(new=5, score=0.9)]
    }

    result = resolve_conflicts(
        candidates, old_lines, new_lines
    )

    assert result == {1: 5}


def test_reject_low_similarity():
    old_lines = [
        Line(1, "abc", "abc")
    ]

    new_lines = [
        Line(5, "xyz", "xyz")
    ]

    candidates = {
        1: [Candidate(new=5, score=0.2)]
    }

    result = resolve_conflicts(
        candidates, old_lines, new_lines
    )

    assert result == {}


def test_competing_old_lines():
    old_lines = [
        Line(1, "return x", "return x"),
        Line(2, "return y", "return y")
    ]

    new_lines = [
        Line(5, "return x", "return x")
    ]

    candidates = {
        1: [Candidate(new=5, score=0.95)],
        2: [Candidate(new=5, score=0.85)]
    }

    result = resolve_conflicts(
        candidates, old_lines, new_lines
    )

    assert result == {1: 5}


def test_multiple_candidates():
    old_lines = [
        Line(1, "return x", "return x")
    ]

    new_lines = [
        Line(5, "return y", "return y"),
        Line(6, "return x", "return x")
    ]

    candidates = {
        1: [
            Candidate(new=5, score=0.8),
            Candidate(new=6, score=0.95)
        ]
    }

    result = resolve_conflicts(
        candidates, old_lines, new_lines
    )

    assert result == {1: 6}


def test_empty_conflicts():
    assert resolve_conflicts({}, [], []) == {}

def test_tied_scores():
    old_lines = [
        Line(1, "abc", "abc"),
        Line(2, "abc", "abc")
    ]

    new_lines = [
        Line(5, "abc", "abc")
    ]

    candidates = {
        1: [Candidate(new=5, score=0.9)],
        2: [Candidate(new=5, score=0.9)]
    }

    assert resolve_conflicts(
        candidates, old_lines, new_lines
    ) == {1: 5}


def test_fallback_candidate():
    old_lines = [
        Line(1, "abc", "abc"),
        Line(2, "abc", "abc")
    ]

    new_lines = [
        Line(5, "abc", "abc"),
        Line(6, "abc", "abc")
    ]

    candidates = {
        1: [Candidate(new=5, score=1.0)],
        2: [
            Candidate(new=5, score=1.0),
            Candidate(new=6, score=1.0)
        ]
    }

    assert resolve_conflicts(
        candidates, old_lines, new_lines
    ) == {1: 5, 2: 6}


# position tie-breaker: step 2's unchanged lines say where a line should be

from lhdiff.conflicts import position_closeness  # noqa: E402
from lhdiff.preprocess import preprocess_text  # noqa: E402

COPY = ["a();", "total += 1;", "b();"] + ["}"] * 11   # new lines 1-14: a copy of the code elsewhere
OLD = preprocess_text("a();\ntotal += 1;\nb();")
ANCHORS = {1: 15, 3: 19}                              # a() -> new 15, b() -> new 19


def test_closeness_is_one_between_the_unchanged_neighbours():
    closeness = position_closeness(ANCHORS, 19)
    assert closeness(2, 17) == 1.0
    assert closeness(2, 2) == pytest.approx(1 / (1 + 13 / 5))  # 13 lines before new 15
    assert position_closeness({}, 19) is None


def test_identical_copy_elsewhere_loses_to_the_line_in_place():
    new = preprocess_text("\n".join(COPY + ["a();", "extra1();", "total += 1;", "extra2();", "b();"]))
    candidates = {2: [Candidate(new=2, score=0.9), Candidate(new=17, score=0.9)]}
    assert resolve_conflicts(candidates, OLD, new) == {2: 2}             # score alone: the copy (1.0 vs 0.86)
    assert resolve_conflicts(candidates, OLD, new, ANCHORS) == {2: 17}   # stays between a() and b()


def test_moved_line_with_a_much_better_score_still_wins():
    old = preprocess_text("a();\ntotal += compute(alpha, beta);\nb();")
    new = preprocess_text("\n".join(["a();", "total += compute(alpha, beta);", "b();"] + ["}"] * 11
                                    + ["a();", "extra1();", "total += compute(gamma);", "extra2();", "b();"]))
    candidates = {2: [Candidate(new=2, score=0.9), Candidate(new=17, score=0.9)]}
    assert resolve_conflicts(candidates, old, new, ANCHORS) == {2: 2}    # 1.0 vs 0.68: the bonus can't bridge that
