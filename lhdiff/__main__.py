"""
How to run
Command line: python -m lhdiff OLD_FILE NEW_FILE [options]

Prints one row per OLD line (1-based), -1 means the line has no counterpart:
    Old file line    New file line
    1                1
    2                3
    3                -1
    40               20,21,22     <- old line 40 was split into new lines 20-22
"""

from __future__ import annotations

import argparse
import json
import sys

from .pipeline import PipelineError, format_table, full_mapping, track_files


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="lhdiff", description="Track lines between two versions of a file.")
    parser.add_argument("old", help="old version of the file")
    parser.add_argument("new", help="new version of the file")
    parser.add_argument("--json", action="store_true", help='print {"old": [new, ...]} as JSON')
    parser.add_argument("--explain", action="store_true", help="also show which step matched each line, and the text")
    parser.add_argument("--remove-all-whitespace", action="store_true", help='treat "x = 1" and "x=1" as the same line')
    parser.add_argument("--keep-blank", action="store_true", help="also send blank leftover lines to steps 3-5")
    args = parser.parse_args(argv)

    try:
        result = track_files(
            args.old,
            args.new,
            remove_all_whitespace=args.remove_all_whitespace,
            skip_blank=not args.keep_blank,
        )
    except (OSError, PipelineError) as err:
        print(f"lhdiff: {err}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps({str(o): ns for o, ns in full_mapping(result).items()}, indent=2))
    elif args.explain:
        old_text = {l.number: l.text for l in result.old_lines}
        new_text = {l.number: l.text for l in result.new_lines}
        for o, ns in full_mapping(result).items():
            pair = f"{o}-{','.join(map(str, ns))}"
            joined = " | ".join(new_text[n].strip() for n in ns if n > 0) or "(deleted)"
            print(f"{pair:<12} [{result.source.get(o, 'none'):<9}] {old_text[o].strip()!r} -> {joined!r}")
    else:
        print(format_table(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
