"""The REST transport of the venue adapters: the ONE place that calls `requests`. Every adapter (CEX and DEX) goes through this class —
no other module imports `requests` for a venue call.

Four entry points, because the venues differ in policy, not in transport:
  - `request(...)`  one GET, no retry, returns the response (a venue that must read a status code or a header, or that runs its own
                    retry loop with its own `dex.<name>.*` rules, builds on this);
  - `post(...)`     one POST with a JSON body, no retry, returns the response (a venue whose market data is POST + JSON);
  - `get_json(...)` the CEX default: the http.* timeout, a 429-only retry with the http.* backoff, the body of a 2xx, any other
                    HTTP error raised;
  - `post_json(...)` the same shape for a JSON POST body.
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
    def post(url, body=None, headers=None, timeout=None):
        """One POST with a JSON body, no retry. Same timeout rule as `request`; the response is returned as it came."""
        return requests.post(url, json=body, headers=headers, timeout=timeout if timeout is not None else settings.value(BASettingKeyConstants.HTTP_TIMEOUT_S))

    @staticmethod
    def get_json(url, headers=None, **params):
        """GET -> the JSON body. `headers` goes to the request; a 429 is retried with a growing backoff; any other HTTP error raises."""
        for i in range(settings.value(BASettingKeyConstants.HTTP_MAX_ATTEMPTS)):
            r = BARestEngine.request(url, params=params, headers=headers)
            if r.status_code != 429: break
            time.sleep(settings.value(BASettingKeyConstants.HTTP_BACKOFF_S) * (i + 1))
        r.raise_for_status(); return r.json()

    @staticmethod
    def post_json(url, body=None, headers=None):
        """POST -> the JSON body; the same 429 retry loop and the same error rule as `get_json`."""
        for i in range(settings.value(BASettingKeyConstants.HTTP_MAX_ATTEMPTS)):
            r = BARestEngine.post(url, body=body, headers=headers)
            if r.status_code != 429: break
            time.sleep(settings.value(BASettingKeyConstants.HTTP_BACKOFF_S) * (i + 1))
        r.raise_for_status(); return r.json()
