def valid_email(address):
    if not isinstance(address, str):
        return False
    if "@" not in address:
        return False
    return True
