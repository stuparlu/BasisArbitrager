"""How hard the collector may call each exchange: a request budget per cycle and a cap on calls in flight. Both are settings
(sched.<exchange>.rps / .concurrent); an exchange without them is not limited."""
import threading

from ....repository import BASettingsRepository as settings
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants


class BAMonitoringRestRateLimiter:
    def __init__(self): self._left, self._used, self._sems, self._lock = {}, {}, {}, threading.Lock()

    def begin(self, interval_s):
        """New cycle: budget = requests per second x the cycle interval (at least one request)."""
        with self._lock: self._left, self._used, self._sems = {}, {}, {}
        self._interval = interval_s

    def take(self, exchange, n=1):
        """Spend n requests of the exchange's budget; False (nothing spent) when they do not fit. Called by the planning thread only."""
        with self._lock:
            if exchange not in self._left:
                try: self._left[exchange] = max(1, int(settings.value(BASettingKeyConstants.SCHED_RPS.format(exchange=exchange)) * self._interval))
                except KeyError: self._left[exchange] = None
            left = self._left[exchange]
            if left is not None and n > left: return False
            if left is not None: self._left[exchange] = left - n
            self._used[exchange] = self._used.get(exchange, 0) + n
            return True

    def slot(self, exchange):
        """Context manager: waits while the exchange already has `sched.<exchange>.concurrent` calls in flight."""
        with self._lock:
            if exchange not in self._sems:
                try: n = settings.value(BASettingKeyConstants.SCHED_CONCURRENT.format(exchange=exchange))
                except KeyError: n = 1 << 16
                self._sems[exchange] = threading.BoundedSemaphore(n)
            return self._sems[exchange]

    def status(self):
        with self._lock: return {ex: dict(used=u, left=self._left.get(ex)) for ex, u in self._used.items()}
