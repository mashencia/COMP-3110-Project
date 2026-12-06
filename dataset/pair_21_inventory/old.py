def low_stock(items):
    limit = 5
    flagged = []
    for item in items:
        if item["quantity"] < limit:
            flagged.append(item)
    return flagged
