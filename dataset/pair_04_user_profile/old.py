def describe_user(user):
    name = user.get("name", "unknown")
    age = user.get("age", 0)
    city = user.get("city", "unknown")
    return f"{name}: {age}, {city}"
