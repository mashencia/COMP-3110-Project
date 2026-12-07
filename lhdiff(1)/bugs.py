"""
todo:-------------
regex for identifying commits - just assuming anything with bug/fix is a bugfix is simplest
i need (fake?) github commit history data for testing
changes + commit messages including "bug/fix"

plan --------------
find fix commit: does commit msg include "bug" or "fix" anywhere. regex

find lines that the fix changed/deleted:
need to use line tracker to get rid of any lines that weren't changed in this commit
check only ones that were. use steps 1/2 for now

line history:
for each line from last step, trace back its changes across commits
check last commit ? bug can be introduced earlier than that though. how to decide how deep back it goes
actually it makes more sense that it goes far until that line just doesn't show up
whatever line it suspects
ok awesome sauce
ok wait to trace back in the first place
i guess use line tracker but in reverse

improvements?: ---------
- 

questions: ------------
- real commit history needed? or is fake fine
- how extensive should evaluation/testing be
- combining several answers is possible - how? earliest? most common?

"""

#TODO: change this formatting possibly
# ASSUMES THIS FORMAT FOR COMMIT HISTORY:
# commit = {
#     "id": "",
#     "msg": "",
#     "lines": []
# }

import re
import difflib

from unchanged import match_unchanged
from preprocess import preprocess_text


def is_bugfix(commit):
    return re.search(re.compile(r"fix|bug", re.IGNORECASE), commit["msg"])

# match_unchanged(old: List[Line], new: List[Line]) returns unmatched object which is 
# matches: Dict[int, int]      # old line number -> new line number (1-to-1)
#     left: List[Line]         # unmatched old lines, in file order
#     right: List[Line]        # unmatched new lines, in file order
def line_tracker(old_lines, new_lines):
    """
    this is unfinished bc it needs every line tracker step
    so far just steps 1/2 & i can't add the splits (5) yet (i could but it's a waste rn :P)
    final output from line tracker program will be here
    """
    old = preprocess_text("\n".join(old_lines))
    new = preprocess_text("\n".join(new_lines))
    result = match_unchanged(old, new)
    return {o: [n] for o, n in result.matches.items()}   # {old_no: [new_no]}


def changed_lines(old_lines, new_lines):
    """
    line numbers in old_lines that were deleted/modified after the fix commit
    """
    changed = []
    ops = difflib.SequenceMatcher(None, old_lines, new_lines,autojunk=False).get_opcodes()
    # get_opcodes returns a tuple with shape (tag, i1, i2, j1, j2)

    for tag, i1, i2, j1, j2 in ops:
        if tag == "replace":
            # replaced a[i1:i2] with b[j1:j2]
            changed.extend(range(i1+1, i2+1))
        elif tag == "delete":
            # deleted a[i1:i2] (j1 == j2)
            changed.extend(range(i1+1, i2+1))

    return changed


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
    returns history[v]["id"] where the line disappears (aka where it was first introduced)
    otherwise it returns history[0]["id"], line never existed before the first commit looked at
    """
    # changed_lines goes back one commit so that's our start point, the commit before bugfix
    # v is the current commit number

    while v > 0:
        mapping = line_tracker(history[v-1]["lines"], history[v]["lines"])
        line_no = invert(mapping, line_no)
        if line_no is None:
            return history[v]["id"] # line didn't exist before this
        v-=1
    return history[0]["id"] # loop finishes means line was in very first commit


def find_bug_intro(history):
    """returns {fix_commit_id: introducing_commit_id or None}."""
    results = {}
    for i, commit in enumerate(history):
        if i == 0 or not is_bugfix(commit):
            continue

        # look through  source lines immediately before a commit and the lines after it
        # checks which old lines were deleted/replaced
        changed = changed_lines(history[i-1]["lines"], commit["lines"])
        if not changed:
            continue

        for change in changed:
            look_back(history, i-1, change)
        # TODO: decide how to combine several answers (earliest? most common?)
        #       and store it in results[commit["id"]]
        ...
    return results