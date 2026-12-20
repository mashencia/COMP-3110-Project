"""Held-out check: track lines through synthetic edits of real source files.

Like the mutation-based evaluation in the LHDiff paper. We take real Python standard
library modules (not part of either dataset), apply known edits, and score the tracker
against the exact ground truth. Every new line remembers which old line(s) it came from,
so the expected mapping is never guessed.

Edits applied to each file (random positions, fixed seed):
  - rename an identifier inside a ~30-line window (twice)
  - small edits (number, operator or trailing comment)
  - split up to 3 long lines at ", "
  - merge up to 3 pairs of short adjacent lines with "; "
  - delete ~2.5% of lines, insert ~2.5% new lines
  - move one block of 3-8 lines somewhere else

Run from the repository root:
    python experiments/mutation_benchmark.py

Blank old lines are not scored (any blank line is as good as another). The exact numbers
depend on your Python version, because the standard library source differs between versions.
"""

from __future__ import annotations

import inspect
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lhdiff import track_lines  # noqa: E402

SEED = 3110
VERSIONS_PER_FILE = 3
MAX_LINES = 400
WORD = re.compile(r"\b[a-z_][a-z0-9_]{3,}\b")
MODULES = ["textwrap", "shlex", "csv", "json.decoder", "argparse", "difflib", "calendar", "fractions",
           "statistics", "ftplib", "smtplib", "pprint", "tarfile", "zipfile", "configparser", "logging",
           "gettext", "imaplib", "optparse", "pickletools"]


def _is_code(text, origins):
    return text.strip() and len(origins) == 1 and not text.strip().startswith("#")


def mutate(lines, rng):
    """Return (new_lines, truth) where truth[old_no] is a tuple of new line numbers or (-1,)."""
    cur = [(text, {i + 1}) for i, text in enumerate(lines)]  # (text, old lines it came from)

    def pick(cond, k):
        pool = [i for i, (t, o) in enumerate(cur) if cond(t, o)]
        return rng.sample(pool, min(k, len(pool)))

    for _ in range(2):  # renames
        start = rng.randrange(max(1, len(cur) - 30))
        words = [w for t, _ in cur[start:start + 30] for w in WORD.findall(t)]
        if words:
            word = rng.choice(words)
            new_word = word + rng.choice(["_v2", "X", "New"])
            cur[start:start + 30] = [(re.sub(rf"\b{word}\b", new_word, t), o) for t, o in cur[start:start + 30]]
    for i in pick(_is_code, max(1, len(cur) // 30)):  # small edits
        t, o = cur[i]
        t2 = re.sub(r"\d+", lambda m: str(int(m.group()) + 1), t, count=1)
        if t2 == t:
            t2 = t.replace(" == ", " != ", 1) if " == " in t else t.rstrip() + "  # changed"
        cur[i] = (t2, o)
    for i in sorted(pick(lambda t, o: _is_code(t, o) and len(t) > 60 and ", " in t, 3), reverse=True):  # splits
        t, o = cur[i]
        indent = t[:len(t) - len(t.lstrip())]
        parts = t.split(", ")
        cut = rng.randrange(1, len(parts))
        cur[i:i + 1] = [(", ".join(parts[:cut]) + ",", o), (indent + "    " + ", ".join(parts[cut:]), o)]
    for i in sorted(pick(lambda t, o: _is_code(t, o) and len(t) < 40, 3), reverse=True):  # merges
        if i + 1 < len(cur) and _is_code(*cur[i + 1]) and len(cur[i + 1][0]) < 40:
            (a, oa), (b, ob) = cur[i], cur[i + 1]
            cur[i:i + 2] = [(a.rstrip() + "; " + b.strip(), oa | ob)]
    for i in sorted(pick(_is_code, max(1, len(cur) // 40)), reverse=True):  # deletions
        del cur[i]
    for i in sorted(rng.sample(range(len(cur)), max(1, len(cur) // 40)), reverse=True):  # insertions
        indent = cur[i][0][:len(cur[i][0]) - len(cur[i][0].lstrip())]
        cur.insert(i, (indent + f'log_event("inserted {rng.randrange(10 ** 6)}")', set()))
    size = rng.randrange(3, 9)  # move a block
    start = rng.randrange(max(1, len(cur) - size))
    block = cur[start:start + size]
    del cur[start:start + size]
    dest = rng.randrange(len(cur) + 1)
    cur[dest:dest] = block

    found = {}
    for new_no, (_, origins) in enumerate(cur, 1):
        for old_no in origins:
            found.setdefault(old_no, []).append(new_no)
    truth = {o: tuple(sorted(found.get(o, [-1]))) for o in range(1, len(lines) + 1)}
    return [t for t, _ in cur], truth


def main() -> None:
    import importlib

    rng = random.Random(SEED)
    totals = {}
    for name in MODULES:
        lines = inspect.getsource(importlib.import_module(name)).split("\n")[:MAX_LINES]
        for _ in range(VERSIONS_PER_FILE):
            new_lines, truth = mutate(lines, rng)
            result = track_lines("\n".join(lines) + "\n", "\n".join(new_lines) + "\n")
            for old_no, expected in truth.items():
                if not lines[old_no - 1].strip():
                    continue
                kind = "deleted" if expected == (-1,) else "split" if len(expected) > 1 else "kept/edited/moved"
                predicted = tuple(result.mapping.get(old_no, [-1]))
                total, correct = totals.get(kind, (0, 0))
                totals[kind] = (total + 1, correct + (predicted == expected))
    n = sum(t for t, _ in totals.values())
    k = sum(c for _, c in totals.values())
    print(f"Mutation benchmark ({len(MODULES) * VERSIONS_PER_FILE} file pairs, Python {sys.version.split()[0]}): "
          f"{k}/{n} correct ({100 * k / n:.2f}%), {n - k} errors")
    for kind, (t, c) in sorted(totals.items()):
        print(f"  {kind:18} {c}/{t} ({100 * c / t:.2f}%)")


if __name__ == "__main__":
    main()
