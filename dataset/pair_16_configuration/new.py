def load_settings(config):
    retries = config.get("retries", 3)
    retries = max(0, retries)
    timeout = config.get("timeout", 10)
    timeout = max(1, timeout)
    return retries, timeout
