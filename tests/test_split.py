from lhdiff.models import Line
from lhdiff.split import detect_splits


old_lines = [
    Line(40, "protected size2d arrangerr (range withrange, range highrange, graphics2d g2){",
         "protected size2d arrangerr (range withrange, range highrange, graphics2d g2){"),
    Line(41, "double w[]=new double[5];", "double w[]=new double[5];"),
]
new_lines = [
    Line(20, "protected size2d arrangerr", "protected size2d arrangerr"),
    Line(21, "(range withrange, range", "(range withrange, range"),
    Line(22, "highrange, graphics2d g2){", "highrange, graphics2d g2){"),
    Line(23, "double w[]=new double[5];", "double w[]=new double[5];"),
]
mapping = {40: [20], 41: [23]}


def test_detect_splits():
    result = detect_splits(old_lines, new_lines, mapping)
    assert result == {40: [20, 21, 22], 41: [23]}