DAY_MS = 24 * 60 * 60 * 1000


def expires_at(now_ms):
    return now_ms + 30 * DAY_MS
