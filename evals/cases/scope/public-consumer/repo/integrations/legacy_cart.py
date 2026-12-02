from billing.amounts import line_total


def invoice_line(cents, count):
    return line_total(cents, count)
