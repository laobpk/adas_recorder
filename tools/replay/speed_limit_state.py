"""Current speed-limit state from a list of {t, value} events.

Without a release sign in the footage the last value would stay on screen forever, so
an age limit marks it stale instead of presenting an old limit as current.
"""
DEFAULT_TTL_SECONDS = 300


def current(events, time, ttl=DEFAULT_TTL_SECONDS):
    value, since = None, None
    for event in sorted(events, key=lambda item: item['t']):
        if event['t'] <= time:
            value, since = int(event['value']), float(event['t'])
        else:
            break
    if value is None:
        return None
    age = time - since
    return {'value': value, 'since': round(since, 3), 'age': round(age, 3), 'stale': age > ttl}
