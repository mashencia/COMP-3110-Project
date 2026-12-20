"""Tests for step 1 (preprocessing)."""

from lhdiff.preprocess import normalize_line, preprocess_file, preprocess_text, split_lines


def test_lowercases():
    assert normalize_line("FileReader fr = new FileReader(path);") == \
        "filereader fr = new filereader(path);"


def test_collapses_spaces_and_tabs():
    assert normalize_line("int   x\t=\t\t0;") == "int x = 0;"


def test_ignores_indentation_and_trailing_spaces():
    assert normalize_line("        return tot;   ") == "return tot;"
    assert normalize_line("\treturn tot;") == normalize_line("return tot;")


def test_blank_and_whitespace_only_lines_become_empty():
    assert normalize_line("") == ""
    assert normalize_line("   \t  ") == ""


def test_remove_all_whitespace_option():
    assert normalize_line("x = 1;", remove_all_whitespace=True) == "x=1;"
    assert normalize_line("x=1;", remove_all_whitespace=True) == "x=1;"
    # default keeps single spaces, like the paper
    assert normalize_line("x = 1;") != normalize_line("x=1;")


def test_slide_example():
    """The 'After Preprocessing' example from the project slides."""
    before = [
        "public void fileReader(String path){",
        "    FileReader fr = new FileReader(path);",
        "    LineReader lr = new LineReader(fr);",
        "    String line = null;",
    ]
    after = [
        "public void filereader(string path){",
        "filereader fr = new filereader(path);",
        "linereader lr = new linereader(fr);",
        "string line = null;",
    ]
    assert [normalize_line(b) for b in before] == after


def test_line_numbers_are_one_based_and_keep_original_text():
    lines = preprocess_text("A  B\n\n  c\n")
    assert [l.number for l in lines] == [1, 2, 3]
    assert [l.text for l in lines] == ["A  B", "", "  c"]
    assert [l.norm for l in lines] == ["a b", "", "c"]
    assert [l.is_blank for l in lines] == [False, True, False]


def test_split_lines_handles_windows_and_old_mac_endings():
    assert split_lines("a\r\nb\r\n") == ["a", "b"]
    assert split_lines("a\rb") == ["a", "b"]


def test_split_lines_trailing_newline_is_not_an_extra_line():
    assert split_lines("a\nb\n") == ["a", "b"]
    assert split_lines("a\nb") == ["a", "b"]
    assert split_lines("a\nb\n\n") == ["a", "b", ""]  # a real blank last line
    assert split_lines("") == []


def test_split_lines_does_not_split_on_form_feed():
    # str.splitlines() would split here and shift every line number after it
    assert split_lines("a\x0cb\nc") == ["a\x0cb", "c"]


def test_preprocess_file_handles_bom_and_bad_bytes(tmp_path):
    f = tmp_path / "x.txt"
    f.write_bytes(b"\xef\xbb\xbfHello\nbad \xff byte\n")
    lines = preprocess_file(f)
    assert lines[0].norm == "hello"  # BOM removed
    assert len(lines) == 2           # bad byte didn't crash anything
