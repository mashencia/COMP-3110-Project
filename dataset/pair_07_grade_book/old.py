def average_grade(grades):
    print("Starting grade calculation")
    if not grades:
        return 0
    average = sum(grades) / len(grades)
    print("Finished")
    return average
