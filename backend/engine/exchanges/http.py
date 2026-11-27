import time

import requests


def get_json(url, **params):
    """GET with retry on 429 (Jupiter's keyless lite-api answers 429 when hit too fast); other HTTP errors raise."""
    for i in range(4):
        r = requests.get(url, params=params, timeout=15)
        if r.status_code != 429: break
        time.sleep(2 * (i + 1))
    r.raise_for_status(); return r.json()
