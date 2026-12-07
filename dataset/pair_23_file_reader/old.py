def read_lines(path):
    handle = open(path, "r")
    data = handle.readlines()
    handle.close()
    return data
