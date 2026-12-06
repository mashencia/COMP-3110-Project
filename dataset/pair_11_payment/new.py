def charge(balance, amount):
    if amount <= 0:
        return False
    if amount > balance:
        return False
    remaining_balance = balance - amount
    return remaining_balance
