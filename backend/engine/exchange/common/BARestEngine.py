"""The REST transport of the venue adapters: the ONE place that calls `requests`. Every adapter (CEX and DEX) goes through this class —
no other module imports `requests` for a venue call.

Two entry points, because the venues differ in policy, not in transport:
  - `request(...)`  one GET, no retry, returns the response (a venue that must read a status code or a header, or that runs its own
                    retry loop with its own `dex.<name>.*` rules, builds on this);
  - `get_json(...)` the CEX default: the http.* timeout, a 429-only retry with the http.* backoff, the body of a 2xx, any other
                    HTTP error raised.
"""
import time

import requests

from ....repository import BASettingsRepository as settings
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants

Response = requests.Response          # so an adapter can annotate without importing requests
HTTPError = requests.HTTPError        # so an adapter can catch without importing requests


class BARestEngine:
    """Every adapter's HTTP entry point. Limits are settings (http.timeout_s / max_attempts / backoff_s), never code."""

    @staticmethod
    def request(url, params=None, headers=None, timeout=None):
        """One GET, no retry. `timeout` defaults to the http.timeout_s setting; the response is returned as it came (never raised)."""
        return requests.get(url, params=params, headers=headers, timeout=timeout if timeout is not None else settings.value(BASettingKeyConstants.HTTP_TIMEOUT_S))

    @staticmethod
    def get_json(url, **params):
        """GET -> the JSON body. A 429 is retried with a growing backoff (a keyless API answers 429 when hit too fast); any other HTTP error raises."""
        for i in range(settings.value(BASettingKeyConstants.HTTP_MAX_ATTEMPTS)):
            r = BARestEngine.request(url, params=params)
            if r.status_code != 429: break
            time.sleep(settings.value(BASettingKeyConstants.HTTP_BACKOFF_S) * (i + 1))
        r.raise_for_status(); return r.json()
