def password_ok(password):
    if len(password) < 12:
        return False
    if password.islower():
        return False
    return True
