"""Tests for step 5c (neighbour extension)."""

from lhdiff.gaps import extend_runs
from lhdiff.preprocess import preprocess_text


def test_unmatched_line_takes_the_free_line_next_to_its_neighbours_match():
    old = preprocess_text("for item in items:\n    total = total + item.price\nreturn total\n")
    new = preprocess_text("for item in items:\n    total += item.price * qty\nreturn total\n")
    assert extend_runs(old, new, {1: [1], 3: [3]}, {2}, {2}) == {2: 2}


def test_dissimilar_line_is_not_taken():
    old = preprocess_text("start();\ncompute_total(values);\nfinish();\n")
    new = preprocess_text("start();\nlog.debug('x');\nfinish();\n")
    assert extend_runs(old, new, {1: [1], 3: [3]}, {2}, {2}) == {}


def test_a_run_grows_by_more_than_one_line():
    old = preprocess_text("begin();\nalpha = load(a);\nbeta = load(b);\nend();\n")
    new = preprocess_text("begin();\nalpha = read(a);\nbeta = read(b);\nend();\n")
    assert extend_runs(old, new, {1: [1]}, {2, 3}, {2, 3}) == {2: 2, 3: 3}


def test_only_free_new_lines_are_used():
    old = preprocess_text("start();\ntotal = total + price;\nfinish();\n")
    new = preprocess_text("start();\ntotal = total + cost;\nfinish();\n")
    assert extend_runs(old, new, {1: [1], 3: [3]}, {2}, set()) == {}


def test_blank_lines_are_skipped_when_looking_for_neighbours():
    old = preprocess_text("start();\n\ntotal = total + price;\nfinish();\n")
    new = preprocess_text("start();\ntotal = total + cost;\n\nfinish();\n")
    assert extend_runs(old, new, {1: [1], 4: [4]}, {3}, {2}) == {3: 2}
