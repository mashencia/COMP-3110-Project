"""Tests for step 2 (detect unchanged lines with difflib)."""

from lhdiff.preprocess import preprocess_text
from lhdiff.unchanged import match_unchanged

# Example from the project slides (Step 2: Detect Unchanged Lines)
OLD_READER = """\
public void fileReader(String path){
    FileReader fr = new FileReader(path);
    LineReader r = new LineReader(fr);
    String line = null;
    while(line = lr.readLine()){
        System.out.println("line: "+line) ;
    }
}
"""

NEW_READER = """\
public void fileReader(String path){
    //Change the reader
    FileReader fr = new FileReader(path);
    BufferedReader r = new BufferedReader(fr);
    String line = null;
    while(line = r.readLine()){
        System.out.println("line: "+line);
    } fr.close();
}
"""


def run(old_text, new_text):
    return match_unchanged(preprocess_text(old_text), preprocess_text(new_text))


def test_slide_example_matches_unchanged_lines():
    result = run(OLD_READER, NEW_READER)
    assert result.matches == {1: 1, 2: 3, 4: 5, 8: 9}


def test_slide_example_leftover_lists():
    result = run(OLD_READER, NEW_READER)
    assert [l.number for l in result.left] == [3, 5, 6, 7]
    assert [l.number for l in result.right] == [2, 4, 6, 7, 8]
    # leftovers keep their original text for the later steps
    assert result.left[0].text.strip() == "LineReader r = new LineReader(fr);"


def test_closing_braces_line_up_from_the_end():
    # Plain difflib would match old line 3 "}" to new line 4 "}" (earliest
    # match). The real match is old 4 -> new 4; old 3 became "} x.close();".
    result = run("a\nb\n}\n}\n", "a\nb\n} x.close();\n}\n")
    assert result.matches == {1: 1, 2: 2, 4: 4}
    assert [l.number for l in result.left] == [3]
    assert [l.number for l in result.right] == [3]


def test_identical_files_match_everything():
    text = "int a = 1;\nint b = 2;\n\nreturn a + b;\n"
    result = run(text, text)
    assert result.matches == {1: 1, 2: 2, 3: 3, 4: 4}
    assert result.left == [] and result.right == []


def test_cosmetic_changes_count_as_unchanged():
    result = run("  INT  x = 0;\n", "int x = 0;\n")
    assert result.matches == {1: 1}


def test_inserted_and_deleted_lines():
    result = run("a\nb\nc\nd\n", "a\nNEW\nb\nd\n")
    assert result.matches == {1: 1, 2: 3, 4: 4}
    assert [l.number for l in result.left] == [3]   # "c" deleted
    assert [l.number for l in result.right] == [2]  # "NEW" added


def test_reordered_lines_are_left_for_later_steps():
    # diff can only keep one of two swapped lines; the other one is a
    # leftover that step 3 has to find (that's the whole point of LHDiff).
    result = run("foo();\nboo();\n", "boo();\nfoo();\n")
    assert len(result.matches) == 1
    assert len(result.left) == 1 and len(result.right) == 1


def test_empty_files():
    assert run("", "").matches == {}
    result = run("", "a\nb\n")
    assert result.matches == {} and [l.number for l in result.right] == [1, 2]
    result = run("a\nb\n", "")
    assert result.matches == {} and [l.number for l in result.left] == [1, 2]


def test_matches_are_one_to_one_and_in_order():
    result = run("x\ny\nx\ny\nz\n", "y\nx\nz\nx\n")
    news = list(result.matches.values())  # in old-line order
    assert len(set(news)) == len(news)  # no new line used twice
    assert news == sorted(news)          # diff matches never cross


def test_frequent_lines_still_match_in_big_files():
    # 300-line file where every statement was edited but the "return total;"
    # lines stayed. They are >1% of the file, so with difflib's default
    # autojunk=True only 1 of the 150 gets matched.
    old = "".join(f"x{i} = 1;\nreturn total;\n" for i in range(150))
    new = "".join(f"x{i} = 2;\nreturn total;\n" for i in range(150))
    result = run(old, new)
    assert len(result.matches) == 150
    assert all(o == n and o % 2 == 0 for o, n in result.matches.items())


def test_isolated_punctuation_lines_are_left_for_later_steps():
    # A "}" between two changed lines says nothing about where it belongs, so
    # step 2 does not anchor on it; steps 3-4 pick the right copy using context.
    result = run("x_old\nstart();\nfoo(1);\n}\nbar(1);\nend();\ny_old\n",
                 "x_new\nstart();\nfoo(2);\n}\nbar(2);\nend();\ny_new\n")
    assert result.matches == {2: 2, 6: 6}
    assert 4 in [l.number for l in result.left]


def test_punctuation_inside_an_unchanged_run_is_still_matched():
    result = run("start_old();\na = 1;\nb = 2;\n}\nc = 3;\nd = 4;\nchanged_old();\n",
                 "start_new();\na = 1;\nb = 2;\n}\nc = 3;\nd = 4;\nchanged_new();\n")
    assert result.matches == {2: 2, 3: 3, 4: 4, 5: 5, 6: 6}
