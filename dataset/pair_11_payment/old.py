def charge(balance, amount):
    if amount > balance:
        return False
    new_balance = balance - amount
    return new_balance
