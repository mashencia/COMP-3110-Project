def attendance_rate(present, enrolled):
    if enrolled == 0:
        return 0
    return present / enrolled
