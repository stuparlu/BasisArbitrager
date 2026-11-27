"""Background collector: while switched on, fetches a quote for every market on an enabled watchlist row each interval and stores it.
It is the only long-running process; start it from the app lifespan (never at import) and stop it on shutdown."""
import threading, time
from typing import Any

from ..repository import quotes
from . import exchanges


class Collector:
    def __init__(self):
        self.state: dict[str, Any] = dict(collecting=False, interval_s=10, history_days=7, runs=0, last_run_ms=None, took_s=None)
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
        with self._lock: return dict(self.state) | ({"errors": dict(self.errors)} if with_errors else {})

    def configure(self, collecting=None, interval_s=None, history_days=None):
        """Values arrive already range-checked by the service layer."""
        if interval_s is not None: self.state["interval_s"] = interval_s
        if history_days is not None: self.state["history_days"] = history_days
        if collecting is not None: self.state["collecting"] = collecting
        return self.snapshot(with_errors=False)

    # ---- work
    def run_cycle(self):
        """One fetch-and-store pass over the watched markets (also used by POST /api/refresh)."""
        t0 = time.time(); ms = quotes.watched_markets(); errs = {}
        for m in ms:
            a = exchanges.get(m["exchange"])
            if not a: errs[m["id"]] = f"no fetcher for exchange '{m['exchange']}'"; continue
            try: quotes.save_quote(m["id"], ts=int(t0 * 1000), **a.fetch(m))
            except Exception as e: errs[m["id"]] = f"{type(e).__name__}: {e}"
        if t0 - self._last_prune > 600: quotes.prune_history(self.state["history_days"]); self._last_prune = t0
        with self._lock:
            self.errors.clear(); self.errors.update(errs)
            self.state.update(runs=self.state["runs"] + 1, last_run_ms=int(time.time() * 1000), took_s=round(time.time() - t0, 1), markets=len(ms))

    def _loop(self):
        while not self._stop.is_set():
            if self.state["collecting"]:
                try: self.run_cycle()
                except Exception as e:
                    with self._lock: self.errors[0] = f"{type(e).__name__}: {e}"
            for _ in range(int(self.state["interval_s"])):
                if self._stop.is_set() or not self.state["collecting"]: break
                time.sleep(1)
            time.sleep(0.5)


collector = Collector()
