"""Background collector: while switched on, runs one scheduler cycle every interval (the scheduler fetches and stores a quote for every market on an enabled watchlist row).
It is the only long-running process; start it from the app lifespan (never at import) and stop it on shutdown."""
import threading, time
from typing import Any

from ..repository import quotes, settings
from .feeds import feeds
from .hub import hub
from .events import detect as detect_events
from .scheduler import scheduler
from .triangular import triangular


class Collector:
    def __init__(self):
        self.state: dict[str, Any] = dict(runs=0, last_run_ms=None, took_s=None, overruns=0)
        self.errors = {}                           # market_id -> last error message (0 = the cycle itself failed)
        self._lock, self._stop = threading.Lock(), threading.Event()
        self._thread = None
        self._last_prune = 0.0

    # ---- lifecycle
    def start(self):
        if self._thread and self._thread.is_alive(): return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="collector", daemon=True)
        self._thread.start()
        feeds.start()                                         # exchange websocket feeds (own thread; idle until feed.enabled and an exchange's stream switch are on)

    def stop(self):
        self._stop.set()
        feeds.stop()
        if self._thread: self._thread.join(timeout=3)

    # ---- state
    def snapshot(self, with_errors=True):
        with self._lock: s = dict(self.state, collecting=settings.value("collector.enabled"), interval_s=settings.value("collector.interval_s"), history_days=settings.value("collector.history_days"))
        return s | ({"errors": dict(self.errors)} if with_errors else {}) | {"feeds": feeds.status(), "scheduler": scheduler.status()}

    def configure(self, collecting=None):
        """On/off is the stored setting collector.enabled (it survives restarts); interval, retention and workers are settings too."""
        if collecting is not None: settings.set_many({"collector.enabled": bool(collecting)})
        return self.snapshot(with_errors=False)

    # ---- work
    def run_cycle(self):
        """One pass over the watched markets (also used by POST /api/refresh): the scheduler decides, fetches and stores; this records the outcome."""
        t0 = time.time()
        out = scheduler.run(t0)
        now = int(time.time() * 1000)
        try: triangular.run(now)        # triangles among the watched markets, from the board the scheduler just filled
        except Exception as e: out = dict(out, triangular_error=f"{type(e).__name__}: {e}")
        try: detect_events(getattr(scheduler, "opportunities", []), now)      # rising edges of both opportunity types
        except Exception as e: out = dict(out, events_error=f"{type(e).__name__}: {e}")
        if t0 - self._last_prune > settings.value("collector.prune_every_s"): quotes.prune_history(settings.value("collector.history_days")); self._last_prune = t0
        with self._lock:
            self.errors.clear(); self.errors.update(scheduler.registry.errors())
            self.state.update(runs=self.state["runs"] + 1, last_run_ms=int(time.time() * 1000), took_s=round(time.time() - t0, 1), **out)
        hub.notify()                                          # open browsers get the new quotes and the collector state pushed (no-op when nobody is connected)

    @staticmethod
    def _enabled():
        try: return settings.value("collector.enabled")
        except Exception: return False                      # database not reachable right now: stay idle, try again next tick

    def _pace(self, began, interval):
        """Wait until `began + interval`, so cycles start `interval` apart whatever a cycle took. The wait ends early when the collector is stopped or
        switched off. -> True when the cycle had already used up the interval (an overrun: the next one starts at once)."""
        left = began + interval - time.time()
        if left <= 0: return True
        while left > 0 and not self._stop.is_set() and self._enabled():
            time.sleep(min(1, left)); left = began + interval - time.time()
        return False

    def _loop(self):
        while not self._stop.is_set():
            began = time.time()
            if self._enabled():
                try: self.run_cycle()
                except Exception as e:
                    with self._lock: self.errors[0] = f"{type(e).__name__}: {e}"
            try: interval = int(settings.value("collector.interval_s"))
            except Exception: interval = 5
            if self._pace(began, interval) and self._enabled():
                with self._lock: self.state["overruns"] += 1
            time.sleep(0.2)                                     # never a hot loop, whatever the settings say


collector = Collector()
