import time

import requests

from ....repository import settings


def get_json(url, **params):
    """GET with retry on 429 (Jupiter's keyless lite-api answers 429 when hit too fast); other HTTP errors raise.
    Timeout, attempts and backoff are settings (http.*)."""
    for i in range(settings.value("http.max_attempts")):
        r = requests.get(url, params=params, timeout=settings.value("http.timeout_s"))
        if r.status_code != 429: break
        time.sleep(settings.value("http.backoff_s") * (i + 1))
    r.raise_for_status(); return r.json()
