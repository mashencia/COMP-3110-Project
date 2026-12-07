def task_summary(queue):
    active = any(task["active"] for task in queue)
    oldest = queue[0] if queue else None
    queued = len(queue)
    return queued, oldest, active
