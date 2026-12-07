def parse_log(line):
    parts = line.split(",")
    level = parts[0]
    message = parts[1]
    return level, message
