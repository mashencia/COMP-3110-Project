import json
from pathlib import Path

import pytest

from lhdiff.bugs import analyze_fix, changed_lines, find_bug_intro, guarded_lines, is_bugfix

DATA = json.loads((Path(__file__).parent.parent / "dataset" / "bugs_test_data.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", DATA, ids=[c["name"] for c in DATA])
def test_provided_histories(case):
    assert find_bug_intro(case["commits"]) == case["expected"]


def commit(cid, msg, lines):
    return {"id": cid, "msg": msg, "lines": lines}


BASE = ["def f(x):", "    y = x + 1", "    z = y * 2", "    return z"]


def test_whole_word_keywords():
    assert is_bugfix({"msg": "Fix crash"}) and is_bugfix({"msg": "bugfix: parser"})
    assert is_bugfix({"msg": "fixed typo in loop"})
    assert not is_bugfix({"msg": "add prefix"}) and not is_bugfix({"msg": "remove debug code"})


def test_majority_vote_picks_commit_with_most_buggy_lines():
    c0 = commit("c0", "init", BASE)
    c1 = commit("c1", "rewrite body", ["def f(x):", "    y = x - 1", "    z = y / 2", "    return z"])
    c2 = commit("c2", "fix bug", ["def f(x):", "    y = x + 1", "    z = y * 2", "    return z"])
    # both rewritten lines come from c1 -> c1 introduced the bug
    assert find_bug_intro([c0, c1, c2]) == {"c2": "c1"}


def test_ties_go_to_the_earliest_commit():
    c0 = commit("c0", "init", BASE)
    c1 = commit("c1", "tweak", ["def f(x):", "    y = x - 1", "    z = y * 2", "    return z"])
    c2 = commit("c2", "tweak more", ["def f(x):", "    y = x - 1", "    z = y / 2", "    return z"])
    c3 = commit("c3", "fix both", BASE)
    assert find_bug_intro([c0, c1, c2, c3]) == {"c3": "c1"}


def test_deleted_line_is_traced():
    c0 = commit("c0", "init", BASE)
    c1 = commit("c1", "add debug output", BASE[:2] + ["    print(y)  # leak"] + BASE[2:])
    c2 = commit("c2", "fix: remove leaking print", BASE)
    assert find_bug_intro([c0, c1, c2]) == {"c2": "c1"}


def test_whitespace_and_comment_only_changes_are_not_bug_lines():
    old = BASE
    new = ["# helper"] + ["  " + l.strip() if i else l for i, l in enumerate(BASE)]
    assert changed_lines(old, new) == []


def test_pure_insertion_blames_the_guarded_line():
    old = ["def f(x):", "    return 10 / x"]
    new = ["def f(x):", "    if x == 0:", "        return 0", "    return 10 / x"]
    assert guarded_lines(old, new) == [2]


def test_fix_with_nothing_to_trace_gives_none():
    c0 = commit("c0", "init", BASE)
    c1 = commit("c1", "fix whitespace", [l + "  " for l in BASE])
    assert find_bug_intro([c0, c1]) == {"c1": None}


def test_analyze_fix_reports_method():
    c0 = commit("c0", "init", ["def f(x):", "    return 10 / x"])
    c1 = commit("c1", "fix zero division", ["def f(x):", "    if x == 0:", "        return 0", "    return 10 / x"])
    info = analyze_fix([c0, c1], 1)
    assert info["method"] == "added-context" and info["bug_commit"] == "c0"
