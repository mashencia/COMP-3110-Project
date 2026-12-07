def low_stock(items):
    limit = 10
    flagged = []
    # Preserve input ordering
    for item in items:
        if item["quantity"] < limit:
            flagged.append(item)
    return flagged
