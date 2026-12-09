import time

import requests

from ....repository import BASettingsRepository as settings
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants


def get_json(url, **params):
    """GET with retry on 429 (BAJupiter's keyless lite-api answers 429 when hit too fast); other HTTP errors raise.
    Timeout, attempts and backoff are settings (http.*)."""
    for i in range(settings.value(BASettingKeyConstants.HTTP_MAX_ATTEMPTS)):
        r = requests.get(url, params=params, timeout=settings.value(BASettingKeyConstants.HTTP_TIMEOUT_S))
        if r.status_code != 429: break
        time.sleep(settings.value(BASettingKeyConstants.HTTP_BACKOFF_S) * (i + 1))
    r.raise_for_status(); return r.json()
