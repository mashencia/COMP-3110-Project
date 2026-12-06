def invoice_total(items):
    subtotal = sum(items)
    tax = subtotal * 0.13
    amount = subtotal + tax
    return amount
