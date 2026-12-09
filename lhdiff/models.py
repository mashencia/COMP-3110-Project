"""Shared data types passed between the pipeline steps.

Line numbers are ALWAYS 1-based and ALWAYS refer to the ORIGINAL file,
so the final output (e.g. "4-8") can be printed directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

# old line number -> list of new line numbers.
# Usually a list of one ([8]); a split line maps to several ([20, 21, 22]).
Mapping = Dict[int, List[int]]


@dataclass(frozen=True)
class Line:
    """One line of a file, before and after step 1 (preprocessing)."""

    number: int  # 1-based line number in the original file
    text: str    # original text, newline removed (use this for printing)
    norm: str    # normalized text from step 1 (use this for comparing)

    @property
    def is_blank(self) -> bool:
        """True if the line is empty or only whitespace."""
        return self.norm == ""


@dataclass(frozen=True)
class Candidate:
    """A possible match for one leftover old line (output of step 3).

    `score` is the combined similarity in [0, 1]; higher means more similar.
    `content` and `context` are optional breakdowns, useful for debugging
    and for the report (e.g. 0.6 * content + 0.4 * context).
    """

    new: int           # 1-based line number in the NEW file
    score: float       # combined similarity, 0.0 - 1.0
    content: float = 0.0
    context: float = 0.0
