def roster_names(students):
    names = []
    for student in students:
        print("Checking student")
        names.append(student["name"])
    names.sort()
    return names
