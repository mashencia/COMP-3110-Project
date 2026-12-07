def average_grade(grades):
    if not grades:
        return 0
    average = sum(grades) / len(grades)
    return average
