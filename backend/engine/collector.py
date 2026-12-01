"""Background collector: while switched on, fetches a quote for every market on an enabled watchlist row each interval and stores it.
It is the only long-running process; start it from the app lifespan (never at import) and stop it on shutdown."""
import threading, time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from ..repository import quotes, settings
from . import exchanges


class Collector:
    def __init__(self):
        self.state: dict[str, Any] = dict(runs=0, last_run_ms=None, took_s=None)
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

    def stop(self):
        self._stop.set()
        if self._thread: self._thread.join(timeout=3)

    # ---- state
    def snapshot(self, with_errors=True):
        with self._lock: return dict(self.state, collecting=settings.value("collector.enabled"), interval_s=settings.value("collector.interval_s"), history_days=settings.value("collector.history_days")) | ({"errors": dict(self.errors)} if with_errors else {})

    def configure(self, collecting=None):
        """On/off is the stored setting collector.enabled (it survives restarts); interval, retention and workers are settings too."""
        if collecting is not None: settings.set_many({"collector.enabled": bool(collecting)})
        return self.snapshot(with_errors=False)

    # ---- work
    def run_cycle(self):
        """One fetch-and-store pass over the watched markets (also used by POST /api/refresh)."""
        t0 = time.time(); ms = quotes.watched_markets(); errs = {}
        def fetch(m):
            a = exchanges.get(m["exchange"])
            if not a: return m, None, f"no fetcher for exchange '{m['exchange']}'"
            try: return m, a.fetch(m), None
            except Exception as e: return m, None, f"{type(e).__name__}: {e}"
        workers = settings.value("collector.workers")          # fetching runs in parallel, saving stays sequential (one writer)
        if workers > 1 and len(ms) > 1:
            with ThreadPoolExecutor(max_workers=workers) as pool: results = list(pool.map(fetch, ms))
        else: results = map(fetch, ms)
        for m, q, err in results:
            if err: errs[m["id"]] = err; continue
            try: quotes.save_quote(m["id"], ts=int(t0 * 1000), **q)
            except Exception as e: errs[m["id"]] = f"{type(e).__name__}: {e}"
        if t0 - self._last_prune > settings.value("collector.prune_every_s"): quotes.prune_history(settings.value("collector.history_days")); self._last_prune = t0
        with self._lock:
            self.errors.clear(); self.errors.update(errs)
            self.state.update(runs=self.state["runs"] + 1, last_run_ms=int(time.time() * 1000), took_s=round(time.time() - t0, 1), markets=len(ms))

    @staticmethod
    def _enabled():
        try: return settings.value("collector.enabled")
        except Exception: return False                      # database not reachable right now: stay idle, try again next tick

    def _loop(self):
        while not self._stop.is_set():
            if self._enabled():
                try: self.run_cycle()
                except Exception as e:
                    with self._lock: self.errors[0] = f"{type(e).__name__}: {e}"
            try: wait = int(settings.value("collector.interval_s"))
            except Exception: wait = 5
            for _ in range(wait):
                if self._stop.is_set() or not self._enabled(): break
                time.sleep(1)
            time.sleep(0.5)


collector = Collector()
