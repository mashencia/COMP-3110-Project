# Tests for step 3 (lhdiff/candidates.py). Run from the repo root:
#   python -m pytest tests/
#   python tests/test_candidates.py

import sys
from pathlib import Path

import Levenshtein
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # for `import lhdiff`

import lhdiff.candidates as candidates  # noqa: E402
from lhdiff.candidates import TOP_K, generate_candidates  # noqa: E402
from lhdiff.preprocess import preprocess_file, preprocess_text  # noqa: E402
from lhdiff.unchanged import match_unchanged  # noqa: E402


def lines(*texts):
    return preprocess_text("\n".join(texts))


def pick(file_lines, *numbers):
    return [file_lines[n - 1] for n in numbers]


# ranking

def test_lightly_edited_line_ranks_first():
    old = lines(
        "FileReader fr = new FileReader(path);",
        "LineReader r = new LineReader(fr);",
        "String line = r.readLine();",
    )
    new = lines(
        "FileReader fr = new FileReader(path);",
        "//Change the reader",
        "BufferedReader r = new BufferedReader(fr);",
        "String line = r.readLine();",
    )
    cands = generate_candidates(old, new, pick(old, 2), pick(new, 2, 3))[2]

    assert [c.new for c in cands] == [3, 2]
    assert cands[0].content > cands[1].content


def test_context_breaks_tie_between_identical_candidates():
    old = lines(
        "int a = 1;",
        "total = total + x;",
        "int b = 2;",
    )
    new = lines(
        "log.info(start);",
        "total = total + y;",   # wrong surroundings
        "log.info(end);",
        "// todo",
        "// todo",
        "// todo",
        "// todo",
        "// todo",
        "int a = 1;",
        "total = total + y;",   # matching surroundings
        "int b = 2;",
    )
    cands = generate_candidates(old, new, pick(old, 2), pick(new, 2, 10))[2]

    assert cands[0].content == cands[1].content
    assert [c.new for c in cands] == [10, 2]
    assert cands[0].context > cands[1].context


def test_compares_norm_not_text():
    old = lines("    Foo   BAR = 1;")
    new = lines("foo bar = 1;")
    [cand] = generate_candidates(old, new, old, new)[1]
    assert cand.content == 1.0


def test_content_is_normalized_levenshtein():
    old = lines("LineReader r = new LineReader(fr);")
    new = lines("BufferedReader r = new BufferedReader(fr);")
    [cand] = generate_candidates(old, new, old, new)[1]
    a, b = old[0].norm, new[0].norm
    assert cand.content == pytest.approx(1 - Levenshtein.distance(a, b) / max(len(a), len(b)))
    assert cand.content == pytest.approx(0.667, abs=1e-3)  # Levenshtein.ratio gives 0.737


def test_blank_lines_do_not_use_up_the_context_window(monkeypatch):
    monkeypatch.setattr(candidates, "CONTEXT_IDF", False)  # plain counts: same surroundings score exactly 1
    old = lines("total = 0", "", "", "", "", "x = 1;", "", "print(total)")
    new = lines("total = 0", "x = 2;", "print(total)")
    [cand] = generate_candidates(old, new, pick(old, 6), pick(new, 2))[6]
    assert cand.context == pytest.approx(1.0)


def test_rare_context_words_weigh_more_than_common_ones(monkeypatch):
    monkeypatch.setattr(candidates, "K", 1)  # window = the line above and the line below
    f = lines("return;", "return;", "return;", "openSettings();", "x = 1;", "return;")
    ctx = candidates._context_vectors(f)[5]
    assert ctx["opensettings"] > ctx["return"] > 0  # step 1 lowercases; "return" is on 4 of 6 lines
    monkeypatch.setattr(candidates, "CONTEXT_IDF", False)
    assert candidates._context_vectors(f)[5] == {"opensettings": 1, "return": 1}


def test_shared_rare_neighbour_beats_shared_common_keyword(monkeypatch):
    # Both new "x = 1;" lines have the same text. Line 5 still sits under openSettings(),
    # line 8 only sits between two "return;" lines, which appear all over the file.
    monkeypatch.setattr(candidates, "K", 1)
    old = lines("return;", "return;", "return;", "openSettings();", "x = 1;", "return;")
    new = lines("return;", "return;", "return;", "openSettings();", "x = 1;", "close();",
                "return;", "x = 1;", "return;")
    ranked = [c.new for c in generate_candidates(old, new, pick(old, 5), pick(new, 5, 8))[5]]
    assert ranked == [5, 8]
    monkeypatch.setattr(candidates, "CONTEXT_IDF", False)  # plain counts prefer the "return" twin
    ranked = [c.new for c in generate_candidates(old, new, pick(old, 5), pick(new, 5, 8))[5]]
    assert ranked == [8, 5]


def test_score_is_weighted_sum():
    old = lines("a", "x = 1;", "b")
    new = lines("a", "x = 2;", "c")
    [cand] = generate_candidates(old, new, pick(old, 2), pick(new, 2))[2]
    assert cand.score == pytest.approx(0.6 * cand.content + 0.4 * cand.context)


# contract

def assert_contract(result, left, right):
    left_ok, right_ok = {l.number for l in left}, {l.number for l in right}
    assert set(result) <= left_ok
    for cands in result.values():
        assert 0 < len(cands) <= TOP_K
        assert {c.new for c in cands} <= right_ok
        assert all(0.0 <= c.score <= 1.0 for c in cands)
        assert all(0.0 <= c.content <= 1.0 and 0.0 <= c.context <= 1.0 for c in cands)
        scores = [c.score for c in cands]
        assert scores == sorted(scores, reverse=True)


@pytest.mark.parametrize("pair", sorted(p.name for p in (ROOT / "dataset").glob("pair_*")))
def test_contract_on_dataset_pairs(pair):
    folder = ROOT / "dataset" / pair
    old = preprocess_file(next(folder.glob("old.*")))
    new = preprocess_file(next(folder.glob("new.*")))
    step2 = match_unchanged(old, new)
    left = [l for l in step2.left if not l.is_blank]
    right = [l for l in step2.right if not l.is_blank]

    assert_contract(generate_candidates(old, new, left, right), left, right)


def test_keeps_only_top_k():
    old = lines("value = 0;")
    new = lines(*[f"value = {i};" for i in range(TOP_K + 10)])
    result = generate_candidates(old, new, old, new)
    assert len(result[1]) == TOP_K
    assert_contract(result, old, new)


def test_no_threshold_low_scores_are_kept():
    old = lines("x")
    new = lines("completely different")
    [cand] = generate_candidates(old, new, old, new)[1]
    assert cand.score < 0.2


# edge cases

@pytest.mark.parametrize("left_empty, right_empty", [(True, False), (False, True), (True, True)])
def test_empty_left_or_right(left_empty, right_empty):
    old = lines("a = 1;", "b = 2;")
    new = lines("a = 1;", "c = 3;")
    left = [] if left_empty else old
    right = [] if right_empty else new
    assert generate_candidates(old, new, left, right) == {}


def test_empty_files():
    assert generate_candidates([], [], [], []) == {}


def test_single_line_files_have_zero_context():
    old = lines("x = 1;")
    new = lines("x = 2;")
    [cand] = generate_candidates(old, new, old, new)[1]
    assert cand.context == 0.0
    assert cand.score == pytest.approx(0.6 * cand.content)


def test_lines_at_start_and_end_of_file():
    old = lines("import os", "a = 1", "b = 2", "c = 3", "print(done)")
    new = lines("import sys", "a = 1", "b = 2", "c = 3", "print(finished)")
    left, right = pick(old, 1, 5), pick(new, 1, 5)
    result = generate_candidates(old, new, left, right)

    assert result[1][0].new == 1
    assert result[5][0].new == 5
    assert result[1][0].context > 0  # only lines below
    assert result[5][0].context > 0  # only lines above
    assert_contract(result, left, right)


# SimHash mode

@pytest.fixture
def simhash_mode(monkeypatch):
    monkeypatch.setattr(candidates, "METHOD", "simhash")


def test_default_method_is_exact():
    assert candidates.METHOD == "exact"


def test_unknown_method_raises(monkeypatch):
    monkeypatch.setattr(candidates, "METHOD", "fuzzy")
    with pytest.raises(ValueError):
        generate_candidates(lines("a"), lines("a"), lines("a"), lines("a"))


def test_simhash_identical_lines_score_one(simhash_mode):
    text = ("def total(items):", "    s = 0", "    for i in items:", "        s += i", "    return s")
    old, new = lines(*text), lines(*text)
    result = generate_candidates(old, new, pick(old, 3), pick(new, 3))
    [cand] = result[3]
    assert (cand.score, cand.content, cand.context) == (1.0, 1.0, 1.0)


def test_simhash_punctuation_only_line_matches_itself(simhash_mode):
    old, new = lines("}"), lines("}")
    [cand] = generate_candidates(old, new, old, new)[1]
    assert cand.content == 1.0
    assert cand.context == 0.0  # empty context


def test_simhash_edited_line_ranks_above_unrelated(simhash_mode):
    old = lines(
        "FileReader fr = new FileReader(path);",
        "LineReader r = new LineReader(fr);",
        "String line = r.readLine();",
    )
    new = lines(
        "FileReader fr = new FileReader(path);",
        "//Change the reader",
        "BufferedReader r = new BufferedReader(fr);",
        "String line = r.readLine();",
    )
    cands = generate_candidates(old, new, pick(old, 2), pick(new, 2, 3))[2]
    assert [c.new for c in cands] == [3, 2]
    assert cands[0].content > cands[1].content


def test_simhash_scores_are_multiples_of_one_64th(simhash_mode):
    old = lines("a", "x = compute(a, b);", "b")
    new = lines("a", "y = compute(a, c);", "c")
    [cand] = generate_candidates(old, new, pick(old, 2), pick(new, 2))[2]
    assert (cand.content * 64).is_integer() and (cand.context * 64).is_integer()
    assert cand.score == pytest.approx(0.6 * cand.content + 0.4 * cand.context)


@pytest.mark.parametrize("pair", sorted(p.name for p in (ROOT / "dataset").glob("pair_*")))
def test_simhash_contract_on_dataset_pairs(simhash_mode, pair):
    test_contract_on_dataset_pairs(pair)


def test_simhash_keeps_only_top_k(simhash_mode):
    test_keeps_only_top_k()


def test_simhash_empty_inputs(simhash_mode):
    assert generate_candidates([], [], [], []) == {}
    assert generate_candidates(lines("a"), lines("b"), lines("a"), []) == {}


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))  # no .pytest_cache/
