"""Tests for step 6 (integration).

End-to-end tests run the real steps on the examples from the project slides.
The wiring/contract tests swap steps 3-5b for tiny hard-coded fakes, so they check
how data flows between steps and that each step's contract is enforced, not the
matching logic itself (each step has its own test file for that).
"""

import json
from pathlib import Path

import pytest

from lhdiff import Candidate, PipelineError, format_table, full_mapping, track_files, track_lines
from lhdiff.__main__ import main
from lhdiff.pipeline import EXTEND, GAP, MERGE, SIMILAR, SPLIT, UNCHANGED, Steps

DATA = Path(__file__).parent / "data"
READER = (DATA / "reader_old.java", DATA / "reader_new.java")


def fake_steps(candidates=None, chosen=None, refine=None, gaps=None, splits=None, recover=None, merges=None,
               extend=None, spy=None):
    """Steps whose output is fixed in advance. Unset optional steps are switched off."""

    def cand(old_lines, new_lines, left, right):
        if spy is not None:
            spy["left"], spy["right"] = left, right
        return candidates or {}

    def conf(cands, old_lines, new_lines, anchors=None):
        return dict(chosen or {})

    def split(old_lines, new_lines, mapping):
        if spy is not None:
            spy["mapping_in"] = {o: list(ns) for o, ns in mapping.items()}
        return splits(mapping) if splits else mapping

    return Steps(
        candidates=cand,
        conflicts=conf,
        refine=refine,
        gaps=gaps,
        splits=split,
        recover=recover,
        merges=merges,
        extend=extend,
    )


# --------------------------------------------------------------- end to end (real steps)

def test_slide_example_reader():
    """Slides, step 2-4: LineReader became BufferedReader, the loop and println were edited."""
    result = track_files(*READER)
    assert result.mapping == {1: [1], 2: [3], 3: [4], 4: [5], 5: [6], 6: [7], 8: [9]}
    assert result.source[1] == UNCHANGED and result.source[3] == SIMILAR


def test_slide_example_reordered_comment():
    """Slides, problem statement: the comment moved below 'int sum = 0;'."""
    result = track_files(DATA / "foo_old.java", DATA / "foo_new.java")
    assert result.mapping == {1: [1], 2: [3], 3: [2], 4: [4], 5: [5], 6: [6]}


def test_slide_example_line_split():
    """Slides, step 5: old line 1 was split over new lines 1-3."""
    result = track_files(DATA / "split_old.java", DATA / "split_new.java")
    assert result.mapping == {1: [1, 2, 3], 2: [4], 3: [5], 4: [6]}
    assert result.source[1] == SPLIT


def test_identical_files():
    result = track_files(DATA / "foo_old.java", DATA / "foo_old.java")
    assert result.mapping == {i: [i] for i in range(1, 7)}


def test_merge_of_two_old_lines():
    old = "int total = 0;\nString msg =\n    \"hello world\";\nreturn total;\n"
    new = "int total = 0;\nString msg = \"hello world\";\nreturn total;\n"
    result = track_lines(old, new)
    assert result.mapping == {1: [1], 2: [2], 3: [2], 4: [3]}
    # step 4 matched the longer piece (old 3); step 5b folded old 2 into the same new line
    assert result.source[3] == SIMILAR and result.source[2] == MERGE


def test_every_step_can_be_switched_off():
    off = Steps(candidates=None, conflicts=None, refine=None, gaps=None, splits=None, recover=None, merges=None,
                extend=None)
    result = track_files(*READER, steps=off)
    assert result.mapping == {1: [1], 2: [3], 4: [5], 8: [9]}  # step 2 only


# --------------------------------------------------------------- wiring

def test_step3_gets_only_leftover_lines():
    spy = {}
    track_files(*READER, steps=fake_steps(spy=spy))
    assert [l.number for l in spy["left"]] == [3, 5, 6, 7]
    assert [l.number for l in spy["right"]] == [2, 4, 6, 7, 8]


def test_blank_leftovers_are_skipped_by_default():
    spy = {}
    track_lines("a\n\nb\n", "x\n\n\ny\n", steps=fake_steps(spy=spy))
    assert all(not l.is_blank for l in spy["left"] + spy["right"])
    track_lines("a\n\nb\n", "x\n\n\ny\n", skip_blank=False, steps=fake_steps(spy=spy))
    assert any(l.is_blank for l in spy["right"])


def test_step4_matches_are_added_to_the_result():
    steps = fake_steps(
        candidates={3: [Candidate(new=4, score=0.71), Candidate(new=2, score=0.43)]},
        chosen={3: 4},
    )
    result = track_files(*READER, steps=steps)
    assert result.mapping[3] == [4]
    assert result.source[3] == SIMILAR and result.source[1] == UNCHANGED


def test_step4a_gets_anchors_and_can_repick():
    seen = {}

    def refine(candidates, chosen, anchors, old_lines, new_lines):
        seen["anchors"] = anchors
        return {3: 2}  # switch to the other candidate

    steps = fake_steps(
        candidates={3: [Candidate(new=4, score=0.71), Candidate(new=2, score=0.70)]},
        chosen={3: 4},
        refine=refine,
    )
    result = track_files(*READER, steps=steps)
    assert seen["anchors"] == {1: 1, 2: 3, 4: 5, 8: 9}
    assert result.mapping[3] == [2]


def test_step4b_matches_are_added_and_tagged():
    steps = fake_steps(gaps=lambda old, new, anchors, free_old, free_new: {5: 6})
    result = track_files(*READER, steps=steps)
    assert result.mapping[5] == [6] and result.source[5] == GAP


def test_step5_sees_earlier_matches_and_can_add_splits():
    spy = {}

    def add_split(mapping):
        mapping[1] = [1, 2, 3]
        return mapping

    steps = fake_steps(candidates={1: [Candidate(new=1, score=0.5)]}, chosen={1: 1}, splits=add_split, spy=spy)
    result = track_files(DATA / "split_old.java", DATA / "split_new.java", steps=steps)
    assert spy["mapping_in"] == {1: [1], 2: [4], 3: [5], 4: [6]}  # step 2 + step 4
    assert result.mapping == {1: [1, 2, 3], 2: [4], 3: [5], 4: [6]}
    assert result.source[1] == SPLIT


def test_step5a_recovers_a_split_with_small_pieces():
    """No single piece is similar enough to be matched first, so only 5a finds it."""
    result = track_lines("processData(input, options);\n", "processData(\n    input,\n    options);\n")
    assert result.mapping == {1: [1, 2, 3]} and result.source[1] == SPLIT


def test_step5b_merges_can_share_a_new_line():
    steps = fake_steps(merges=lambda old, new, mapping, free_old, free_new: {5: [6], 6: [6]})
    result = track_files(*READER, steps=steps)
    assert result.mapping[5] == [6] and result.mapping[6] == [6]
    assert result.source[5] == MERGE


def test_step5c_matches_are_added_and_tagged():
    steps = fake_steps(extend=lambda old, new, mapping, free_old, free_new: {5: 6})
    result = track_files(*READER, steps=steps)
    assert result.mapping[5] == [6] and result.source[5] == EXTEND


# --------------------------------------------------------------- contracts

def test_step3_cannot_point_at_a_line_step2_already_matched():
    steps = fake_steps(candidates={3: [Candidate(new=1, score=0.9)]})  # new 1 is taken
    with pytest.raises(PipelineError, match="Step 3"):
        track_files(*READER, steps=steps)


def test_step3_scores_must_be_between_0_and_1():
    steps = fake_steps(candidates={3: [Candidate(new=4, score=71)]})
    with pytest.raises(PipelineError, match="score"):
        track_files(*READER, steps=steps)


def test_step4_cannot_give_one_new_line_to_two_old_lines():
    steps = fake_steps(
        candidates={3: [Candidate(new=4, score=0.7)], 5: [Candidate(new=4, score=0.6)]},
        chosen={3: 4, 5: 4},
    )
    with pytest.raises(PipelineError, match="Step 4.*new line 4"):
        track_files(*READER, steps=steps)


def test_step4_must_pick_from_the_candidates():
    steps = fake_steps(candidates={3: [Candidate(new=4, score=0.7)]}, chosen={3: 6})
    with pytest.raises(PipelineError, match="Step 4"):
        track_files(*READER, steps=steps)


def test_step4a_must_keep_the_same_old_lines():
    steps = fake_steps(
        candidates={3: [Candidate(new=4, score=0.7)], 5: [Candidate(new=6, score=0.7)]},
        chosen={3: 4, 5: 6},
        refine=lambda c, chosen, a, o, n: {3: 4},  # dropped old line 5
    )
    with pytest.raises(PipelineError, match="Step 4a"):
        track_files(*READER, steps=steps)


def test_step4b_cannot_reuse_a_matched_line():
    steps = fake_steps(gaps=lambda old, new, anchors, free_old, free_new: {5: 3})  # new 3 is taken
    with pytest.raises(PipelineError, match="Step 4b"):
        track_files(*READER, steps=steps)


def test_step5_cannot_remove_existing_matches():
    steps = fake_steps(splits=lambda m: {o: ns for o, ns in m.items() if o != 1})
    with pytest.raises(PipelineError, match="Step 5.*removed"):
        track_files(*READER, steps=steps)


def test_step5_must_return_lists():
    steps = fake_steps(splits=lambda m: {o: ns[0] for o, ns in m.items()})  # ints, not lists
    with pytest.raises(PipelineError, match="Step 5.*list"):
        track_files(*READER, steps=steps)


def test_step5_cannot_take_an_already_matched_new_line():
    def steal(mapping):
        mapping[3] = [3]  # new line 3 already belongs to old line 2
        return mapping

    with pytest.raises(PipelineError, match="Step 5"):
        track_files(*READER, steps=fake_steps(splits=steal))


def test_step5a_must_use_unmatched_lines():
    steps = fake_steps(recover=lambda old, new, free_old, free_new: {3: [3, 4]})  # new 3 is taken
    with pytest.raises(PipelineError, match="Step 5a"):
        track_files(*READER, steps=steps)


def test_step5c_cannot_reuse_a_matched_line():
    steps = fake_steps(extend=lambda old, new, mapping, free_old, free_new: {5: 3})  # new 3 is taken
    with pytest.raises(PipelineError, match="Step 5c"):
        track_files(*READER, steps=steps)


def test_step5b_must_use_unmatched_lines():
    steps = fake_steps(merges=lambda old, new, mapping, free_old, free_new: {1: [1]})  # old 1 is matched
    with pytest.raises(PipelineError, match="Step 5b"):
        track_files(*READER, steps=steps)


# --------------------------------------------------------------- output + CLI

def test_full_mapping_uses_minus_one_for_unmatched_lines():
    result = track_files(*READER)
    assert full_mapping(result)[7] == [-1]
    assert list(full_mapping(result)) == list(range(1, 9))  # every old line, in order


def test_format_table_matches_the_rubric():
    rows = format_table(track_files(*READER)).splitlines()
    assert rows[0].split() == ["Old", "file", "line", "New", "file", "line"]
    assert [r.split() for r in rows[1:]] == [
        ["1", "1"], ["2", "3"], ["3", "4"], ["4", "5"], ["5", "6"], ["6", "7"], ["7", "-1"], ["8", "9"]]


def test_cli_prints_the_table(capsys):
    assert main([str(READER[0]), str(READER[1])]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("Old file line") and out[7].split() == ["7", "-1"]


def test_cli_json(capsys):
    assert main([str(READER[0]), str(READER[1]), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["3"] == [4] and data["7"] == [-1]


def test_cli_explain(capsys):
    assert main([str(READER[0]), str(READER[1]), "--explain"]) == 0
    out = capsys.readouterr().out
    assert "[unchanged]" in out and "(deleted)" in out


def test_cli_missing_file(capsys):
    assert main(["does_not_exist.java", str(READER[1])]) == 1
    assert "lhdiff:" in capsys.readouterr().err
