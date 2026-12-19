
"""Regression tests for multiline split recovery."""

import pytest

from lhdiff.pipeline import track_lines


@pytest.mark.parametrize(
    "old_text,new_text,expected",
    [
        (
            "int total = price + tax;",
            "int total = price +\n    tax;",
            {1: [1, 2]},
        ),
        (
            "result = first + second + third;",
            "result = first +\n    second +\n    third;",
            {1: [1, 2, 3]},
        ),
        (
            "processData(input, options);",
            "processData(\n    input,\n    options);",
            {1: [1, 2, 3]},
        ),
    ],
)
def test_valid_multiline_splits(old_text, new_text, expected):
    result = track_lines(old_text, new_text)
    assert result.mapping == expected


@pytest.mark.parametrize(
    "old_text,new_text",
    [
        (
            "int result = calculateTotal();",
            'logger.info("starting");\nreturn null;',
        ),
        (
            "int total = price + tax;",
            "int count = 0;\ncount++;\nreturn count;",
        ),
        (
            "processData(input, options);",
            "processData(\n    otherInput,\n    differentOptions);",
        ),
    ],
)
def test_unrelated_lines_are_not_recovered(old_text, new_text):
    result = track_lines(old_text, new_text)
    assert result.mapping == {}
