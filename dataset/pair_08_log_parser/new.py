def parse_log(line):
    parts = line.split("|", 1)
    level = parts[0].strip()
    message = parts[1].strip()
    return level, message
