def reserve_slot(available_slots, requested_time):
    for candidate in available_slots:
        if candidate == requested_time:
            return candidate
    return None
