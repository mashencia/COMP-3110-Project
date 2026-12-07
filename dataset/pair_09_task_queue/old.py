def task_summary(queue):
    queued = len(queue)
    oldest = queue[0] if queue else None
    active = any(task["active"] for task in queue)
    return queued, oldest, active
