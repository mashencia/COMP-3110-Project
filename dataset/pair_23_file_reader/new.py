def read_lines(path):
    handle = open(path, "r", encoding="utf-8")
    data = handle.readlines()
    data = [line.rstrip("\n") for line in data]
    handle.close()
    return data
