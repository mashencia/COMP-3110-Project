"""Step 1 - Preprocessing (Yousif).

Many edits are cosmetic: re-indenting, extra spaces, changing case.
They don't change what a line means, so we remove them before comparing:

    "    FileReader  fr = new FileReader(path);"
 -> "filereader fr = new filereader(path);"

Rules (from the LHDiff paper / slides):
  1. Lowercase the line.
  2. Replace every run of whitespace (spaces, tabs) with ONE space.
  3. Trim leading/trailing whitespace (so indentation changes don't matter).

Optional (off by default): remove ALL whitespace, so "x = 1" == "x=1".
This catches more formatting edits but can make different lines look equal
("int a" vs "inta"), so we keep the paper's behaviour as the default.

We never throw away the original text or line number: later steps compare
`norm`, but the output must point at the real lines of the real file.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Union

from .models import Line


def normalize_line(text: str, remove_all_whitespace: bool = False) -> str:
    """Return the cleaned-up version of one line (see module docstring)."""
    words = text.lower().split()  # split() with no args eats all whitespace
    joiner = "" if remove_all_whitespace else " "
    return joiner.join(words)


def split_lines(content: str) -> List[str]:
    """Split file content into lines the way editors and diff count them.

    We don't use str.splitlines(): it also splits on characters like form
    feed (\\x0c) and \\u2028, which would shift our line numbers away from
    the ones a person sees in an editor (and in the ground truth).
    """
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    lines = content.split("\n")
    if lines and lines[-1] == "":
        lines.pop()  # file ended with a newline - not an extra line
    return lines


def preprocess_text(content: str, remove_all_whitespace: bool = False) -> List[Line]:
    """Turn the content of a file into a list of numbered, normalized lines."""
    return [
        Line(number=i, text=raw, norm=normalize_line(raw, remove_all_whitespace))
        for i, raw in enumerate(split_lines(content), start=1)
    ]


def read_file(path: Union[str, Path]) -> str:
    """Read any text file without crashing on odd encodings.

    utf-8-sig drops a BOM if there is one; bad bytes become U+FFFD instead of
    raising, because the tool should work on "any text file".
    """
    return Path(path).read_text(encoding="utf-8-sig", errors="replace")


def preprocess_file(path: Union[str, Path], remove_all_whitespace: bool = False) -> List[Line]:
    """Read a file and run step 1 on it."""
    return preprocess_text(read_file(path), remove_all_whitespace)
