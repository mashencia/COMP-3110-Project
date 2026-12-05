from split_detect import detect_splits

old_lines = {
    40: "protected size2d arrangerr (range withrange, range highrange, graphics2d g2){",
    41: "double w[]=new double[5];",
}
new_lines = {
    20: "protected size2d arrangerr",
    21: "(range withrange, range",
    22: "highrange, graphics2d g2){",
    23: "double w[]=new double[5];",
}
mapping = {40: 20, 41: 23}

def show(result, old_lines, new_lines):
    for old_no, new_nos in result.items():
        print(f"OLD {old_no}: {old_lines[old_no]}")
        for n in new_nos:
            print(f"  -> NEW {n}: {new_lines[n]}")
        print()

result = detect_splits(mapping, old_lines, new_lines)
show(result, old_lines, new_lines)
# goal: {40: [20, 21, 22], 41: [23]}