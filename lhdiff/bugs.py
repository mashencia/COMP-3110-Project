# ASSUMES THIS FORMAT FOR COMMIT HISTORY:
# commit = {
#     "id": "",
#     "msg": "",
#     "lines": []
# }

import re
from functools import lru_cache

from .pipeline import track_lines


# whole words only, so "prefix"/"cute little ladybug" don't count as fixes
FIX_WORDS = re.compile(
    r"\b(fix(e[sd]|ing)?|bug(s|fix(es)?)?|defects?|patch(ed|es)?|hotfix|resolve[sd]?)\b",
    re.IGNORECASE,
)
COMMENT_START = ("//", "#", "/*", "*", "--", "'''", '"""')


def is_bugfix(commit):
    return FIX_WORDS.search(commit["msg"])


@lru_cache(maxsize=4096)
def run_tracker(old, new):
    # runs the whole line tracker (all 5 steps, splits + merges included)
    # cached because look_back asks about the same two versions once per changed line
    return track_lines("\n".join(old), "\n".join(new))


def line_tracker(old_lines, new_lines):
    """
    final output from the full line tracker program
    returns {old_no: [new_nos]} (a split line maps to several new lines)
    """
    result = run_tracker(tuple(old_lines), tuple(new_lines))
    return {o: list(ns) for o, ns in result.mapping.items()}   # {old_no: [new_no]}


def squash(text):
    return text.replace(" ", "")


def is_code(line):
    """
    checks that a line isnt a comment or blanks
    """
    if line.is_blank or line.text.strip().startswith(COMMENT_START):
        return False
    return line.norm.strip("{}();,") != ""


def changed_lines(old_lines, new_lines):
    """
    line numbers in old_lines that were deleted/modified after the fix commit
    """
    result = run_tracker(tuple(old_lines), tuple(new_lines))
    new_text = {l.number: l.norm for l in result.new_lines}
    changed = []

    for line in result.old_lines:
        if not is_code(line):
            continue
        targets = result.mapping.get(line.number)
        if not targets:
            changed.append(line.number)       # deleted
        elif squash("".join(new_text[n] for n in targets)) != squash(line.norm):
            changed.append(line.number)       # words changed -> modified

    return changed


def added_lines_context(old_lines, new_lines):
    """
    for fixes that ONLY ADD code (nothing deleted/modified so changed_lines is empty).
    can't trace a line that didn't exist yet, so blame the old code the new line
    guards: the first old code line below it (or the closest one above if the
    insert is at the very end)
    """
    result = run_tracker(tuple(old_lines), tuple(new_lines))
    old_of_new = {}
    for o, ns in result.mapping.items():
        for n in ns:
            old_of_new.setdefault(n, o)
    old_by_no = {l.number: l for l in result.old_lines}

    def usable(o):
        return o is not None and is_code(old_by_no[o])

    found = set()
    for new in result.new_lines:
        if new.number in old_of_new or not is_code(new):
            continue                          # not an inserted code line
        below = next((old_of_new[n] for n in range(new.number + 1, len(result.new_lines) + 1)
                      if usable(old_of_new.get(n))), None)
        above = next((old_of_new[n] for n in range(new.number - 1, 0, -1)
                      if usable(old_of_new.get(n))), None)
        pick = below if below is not None else above
        if pick is not None:
            found.add(pick)
    return sorted(found)


def invert(mapping, new_no):
    """
    mapping is {old_no: [new_nos]}
    return the old_no whose list contains new_no, or None (new line)
    """
    # for ex mapping = {2: [2], 3: [5]} 
    # invert(mapping, 5) should return 3
    for old_no, new_nos in mapping.items():
        if new_no in new_nos:
            return old_no
    return None


def look_back(history, v, line_no):
    """
    takes full commit history, keeps track of current commit # + line number
    returns history[v]["id"] where the line was created OR last had its words changed
    (same idea as git blame / SZZ: an edit to a line counts as writing it)
    otherwise it returns history[0]["id"], line never existed before the first commit looked at
    """
    # changed_lines goes back one commit so that's our start point, the commit before bugfix
    # v is the current commit number

    while v > 0:
        result = run_tracker(tuple(history[v-1]["lines"]), tuple(history[v]["lines"]))
        old_no = invert(result.mapping, line_no)
        if old_no is None:
            return history[v]["id"] # line didn't exist before this

        # line existed before -  was it edited here? 
        # reindent, move, wrap isn't an edit
        old_text = result.old_lines[old_no - 1].norm
        new_text = "".join(result.new_lines[n - 1].norm for n in result.mapping[old_no])
        if squash(old_text) != squash(new_text):
            return history[v]["id"] # this commit rewrote the line

        line_no = old_no
        v-=1
    return history[0]["id"] # loop finishes means line was in very first commit


def blame_fix(history, i):
    """
    traces fix commit i. returns what we looked at so it can be printed/explained:
    {"fix", "lines" (old line numbers), "origin" ({line: commit id}), "method", "bug_commit"}
    """
    commit = history[i]

    # look through  source lines immediately before a commit and the lines after it
    # checks which old lines were deleted/replaced
    method = "deleted/modified"
    changed = changed_lines(history[i-1]["lines"], commit["lines"])
    if not changed:
        # fix only added code, so blame the code next to the new lines instead
        method = "added-context"
        changed = added_lines_context(history[i-1]["lines"], commit["lines"])

    origin = {}
    for change in changed:
        origin[change] = look_back(history, i-1, change)

    if not origin:
        # nothing at all to trace (ex fix was only whitespace/comments) -> limitation
        return {"fix": commit["id"], "lines": [], "origin": {}, "method": "none", "bug_commit": None}

    # results based on the most common commit a bug is traced back to
    # ties goes to earliest commit
    counts = {}
    for answer in origin.values():
        counts[answer] = counts.get(answer, 0) + 1
    top = max(counts.values())
    candidates = [c for c, n in counts.items() if n == top]
    order = {c["id"]: idx for idx, c in enumerate(history)}
    bug_commit = min(candidates, key=lambda cid: order[cid])

    return {"fix": commit["id"], "lines": changed, "origin": origin,
            "method": method, "bug_commit": bug_commit}


def find_bug_intro(history):
    """returns {fix_commit_id: introducing_commit_id or None}."""
    results = {}
    for i, commit in enumerate(history):
        if i == 0 or not is_bugfix(commit):
            continue
        results[commit["id"]] = blame_fix(history, i)["bug_commit"]
    return results


# same functions under the names used in tests/test_bugs.py
analyze_fix = blame_fix
guarded_lines = added_lines_context

def main(argv=None):
    """python -m lhdiff.bugs HISTORY.json

    HISTORY.json is either one commit history (a list of commits, oldest first) or a list
    of test cases {"name", "commits", "expected"} like dataset/bugs_test_data.json.
    Prints each bug-fixing commit and the commit it traces back to.
    """
    import argparse
    import json

    parser = argparse.ArgumentParser(prog="lhdiff.bugs", description="Find bug-introducing commits from bug-fixing commits.")
    parser.add_argument("history", help="JSON file: a commit history, or a list of test cases")
    args = parser.parse_args(argv)
    with open(args.history, encoding="utf-8") as f:
        data = json.load(f)

    cases = data if data and isinstance(data[0], dict) and "commits" in data[0] else [{"name": args.history, "commits": data}]
    checked = correct = 0
    for case in cases:
        found = find_bug_intro(case["commits"])
        expected = case.get("expected")
        print(f"{case['name']}:")
        if not found:
            print("  no bug-fixing commits")
        for fix, intro in found.items():
            line = f"  fix {fix} -> introduced by {intro}"
            if expected is not None:
                ok = expected.get(fix) == intro
                line += "   (correct)" if ok else f"   (expected {expected.get(fix)})"
            print(line)
        if expected is not None:
            checked += 1
            correct += found == expected
    if checked:
        print(f"\n{correct}/{checked} histories fully correct")


if __name__ == "__main__":
    main()
