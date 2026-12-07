def attendance_rate(present, enrolled):
    if enrolled <= 0:
        return 0.0
    return round(present / enrolled, 3)
