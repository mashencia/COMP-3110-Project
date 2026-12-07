def reserve_slot(slots, requested):
    for slot in slots:
        if slot == requested:
            return slot
    return None
