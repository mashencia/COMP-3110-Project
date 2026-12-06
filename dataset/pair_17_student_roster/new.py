def roster_names(students):
    names = []
    for student in students:
        names.append(student["name"])
    names.sort()
    return names
