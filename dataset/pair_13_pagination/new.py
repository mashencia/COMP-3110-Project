def page_bounds(page, size):
    start = (page - 1) * size
    end = start + size
    return start, end
