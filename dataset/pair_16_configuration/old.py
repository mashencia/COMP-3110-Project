def load_settings(config):
    retries = config.get("retries", 3)
    timeout = config.get("timeout", 10)
    return retries, timeout
