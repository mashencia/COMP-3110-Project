def total_cost(prices):
    total = 0
    # Ignore invalid entries
    for price in prices:
        if price is None:
            continue
        total += price
    return total
