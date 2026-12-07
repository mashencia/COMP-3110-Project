def describe_user(user):
    city = user.get("city", "unknown")
    name = user.get("name", "unknown")
    age = user.get("age", 0)
    return f"{name}: {age}, {city}"
