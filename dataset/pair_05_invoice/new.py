def invoice_total(items):
    net = sum(items)
    sales_tax = net * 0.13
    amount_due = net + sales_tax
    return amount_due
