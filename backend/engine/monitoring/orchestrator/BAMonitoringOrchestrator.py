"""The monitoring cycle and its long-running thread: while switched on, one pass every interval — the scheduler decides and
fetches a quote for every market the opportunities need, the triangular detector prices them, the event recorder logs the
rising edges and the history and the event log are pruned now and then. It is the only long-running process: started by the application
lifespan, never at import; stopped on shutdown."""
import threading, time
from typing import Any

from ....repository import BAQuotesRepository as quotes
from ....repository import BASettingsRepository as settings
from ....repository import BAEventsRepository as events
from ...notifier.BAWebSocketsNotifier import hub
from ..recording.BAOpportunityEventRecorder import BAOpportunityEventRecorder
from .BAMonitoringScheduler import scheduler
from ...memory import memory
from ..detection.BATriangularOpportunityDetector import triangular
from ....common.constants.BASettingKeyConstants import BASettingKeyConstants
from ....common.constants.BALogConstants import BALogConstants
from ....common.constants.BAFieldConstants import BAFieldConstants
from ....common.constants.BAPatternConstants import BAPatternConstants
from ....common.literals.BAEngineLiterals import BAEngineLiterals
from ....common.logger import BALogger

log = BALogger(__name__.rsplit(BAPatternConstants.DOT, 1)[-1])          # the caller column: this module (= the class) name


class BAMonitoringOrchestrator:
    def __init__(self):
        self.state: dict[str, Any] = dict(runs=0, last_run_ms=None, took_s=None, overruns=0)
        self.errors = {}                           # market_id -> last error message (0 = the cycle itself failed)
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._thread = None
        self._last_prune = 0.0

    def reset(self):
        """Back to the freshly constructed state (tests, and a database reset): counters and the error map."""
        with self._lock: self.state = dict(runs=0, last_run_ms=None, took_s=None, overruns=0); self.errors.clear()

    # ---- lifecycle
    def start(self):
        if self._thread and self._thread.is_alive(): return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name=BAFieldConstants.COLLECTOR, daemon=True)
        self._thread.start()
        log.info(BALogConstants.log.collector.started)

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=BAEngineLiterals.PROCESS_JOIN_S)
            log.info(BALogConstants.log.collector.stopped)

    # ---- state
    def snapshot(self, with_errors=True):
        with self._lock: s = dict(self.state, collecting=settings.value(BASettingKeyConstants.COLLECTOR_ENABLED), interval_s=settings.value(BASettingKeyConstants.COLLECTOR_INTERVAL_S), history_days=settings.value(BASettingKeyConstants.COLLECTOR_HISTORY_DAYS))
        return s | ({BAFieldConstants.ERRORS: dict(self.errors)} if with_errors else {}) | {BAFieldConstants.SCHEDULER: scheduler.status()}

    def configure(self, collecting=None):
        """On/off is the stored setting collector.enabled (it survives restarts); interval, retention and workers are settings too."""
        if collecting is not None: settings.set_many({BASettingKeyConstants.COLLECTOR_ENABLED: bool(collecting)})
        return self.snapshot(with_errors=False)

    # ---- work
    def run_cycle(self):
        """One monitoring pass (also used by POST /api/refresh): the scheduler decides, fetches and stores; this records the outcome."""
        t0 = time.time()
        out = scheduler.run(t0)
        now = int(time.time() * 1000)
        try: triangular.run(now)        # triangles among the watched markets, from the board the scheduler just filled
        except Exception as e:
            out = dict(out, triangular_error=f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}")
            log.error(BALogConstants.log.collector.triangularFailed, error=e)
        try: BAOpportunityEventRecorder.detect(memory.opportunities(), now)      # rising edges of both opportunity types
        except Exception as e:
            out = dict(out, events_error=f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}")
            log.error(BALogConstants.log.collector.eventsFailed, error=e)
        if t0 - self._last_prune > settings.value(BASettingKeyConstants.COLLECTOR_PRUNE_EVERY_S):
            days = settings.value(BASettingKeyConstants.COLLECTOR_HISTORY_DAYS)
            quotes.prune_history(days); events.prune(days); self._last_prune = t0      # the event log keeps the quote retention
        with self._lock:
            self.errors.clear(); self.errors.update(memory.errors())
            self.state.update(runs=self.state[BAFieldConstants.RUNS] + 1, last_run_ms=int(time.time() * 1000), took_s=round(time.time() - t0, 1), **out)
        hub.notify()                                          # open browsers get the new quotes and the collector state pushed (no-op when nobody is connected)

    @staticmethod
    def _enabled():
        try: return settings.value(BASettingKeyConstants.COLLECTOR_ENABLED)
        except Exception: return False                      # database not reachable right now: stay idle, try again next tick

    def _pace(self, began, interval):
        """Wait until `began + interval`, so cycles start `interval` apart whatever a cycle took. The wait ends early when the collector is stopped or
        switched off. -> True when the cycle had already used up the interval (an overrun: the next one starts at once)."""
        left = began + interval - time.time()
        if left <= 0: return True
        while left > 0 and not self._stop.is_set() and self._enabled():
            time.sleep(min(BAEngineLiterals.CYCLE_PACE_STEP_S, left)); left = began + interval - time.time()
        return False

    def _loop(self):
        while not self._stop.is_set():
            began = time.time()
            if self._enabled():
                try: self.run_cycle()
                except Exception as e:
                    with self._lock: self.errors[0] = f"{type(e).__name__}{BAPatternConstants.COLON_SPACE}{e}"
                    log.error(BALogConstants.log.collector.cycleFailed, error=e)
            try: interval = int(settings.value(BASettingKeyConstants.COLLECTOR_INTERVAL_S))
            except Exception: interval = BAEngineLiterals.CYCLE_DEFAULT_INTERVAL_S
            if self._pace(began, interval) and self._enabled():
                with self._lock: self.state[BAFieldConstants.OVERRUNS] += 1
            time.sleep(BAEngineLiterals.CYCLE_SLEEP_S)                                     # never a hot loop, whatever the settings say


collector = BAMonitoringOrchestrator()
