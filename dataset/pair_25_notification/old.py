def notify(user, message):
    print("Preparing notice")
    payload = {"user": user, "message": message}
    print(payload)
    return payload
