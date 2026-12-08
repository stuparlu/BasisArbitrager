"""Triangles on one exchange, for the three markets a user explicitly picked. No fetching of its own: the collector's
scheduler and the shared QuoteBoard keep those markets current, and this tracker only reads the board after every cycle.
Rising edges call `listeners` (fn(watch, hit)): the hook for alerts and a future trading layer. No orders."""
import threading

from ..repository import quotes, settings, triangles as watches
from .graph import board
from .graph.triangles import find_triangles, scan


def markets_for(w):
    """The three markets of a triangular opportunity (dicts from quotes.get_market)."""
    return [m for m in (quotes.get_market(i) for i in w.market_ids) if m]


class Triangular:
    def __init__(self):
        self.listeners = []                                  # fn(watch, hit): once per rising edge
        self.results, self._seen = {}, {}                    # opportunity id -> scan result; (id, triangle key) -> first seen ms
        self._lock = threading.Lock()

    def run(self, now_ms):
        """One evaluation of every enabled triangular opportunity (the collector calls it after each cycle)."""
        ws = watches.list_all(enabled_only=True)
        with self._lock:
            ids = {w.id for w in ws}
            for wid in set(self.results) - ids: del self.results[wid]
            for k in [k for k in self._seen if k[0] not in ids]: del self._seen[k]
        for w in ws:
            try: res = self._scan(w, now_ms)
            except Exception as e: res = dict(error=f"{type(e).__name__}: {e}", ts=now_ms)
            with self._lock: self.results[w.id] = res

    def _scan(self, w, now_ms):
        ms = markets_for(w); labels = {m["id"]: (m["market_symbol"] or f"{m['base_symbol']}/{m['quote_symbol']}") for m in ms}
        start = ms[0]["quote_symbol"].upper() if ms else None
        edges = [e for m in ms for e in board.get(m["exchange"], m["id"])]
        res = scan(find_triangles(edges, start, settings.value("tri.max_triangles")), now_ms, w.min_net_bps, settings.value("tri.max_rows"), labels)
        res.update(ts=now_ms, error=None, markets=len(ms))
        self._track(w, res, now_ms)
        return res

    def _track(self, w, res, now_ms):
        """`lasted_s` of every listed hit; listeners for the hits that are new (rising edge only)."""
        keys = res.pop("hit_keys")
        for k in [k for k in self._seen if k[0] == w.id and k[1] not in keys]: del self._seen[k]
        for h in res["hits"]:
            first = self._seen.get((w.id, h["key"]))
            if first is None:
                self._seen[(w.id, h["key"])] = now_ms; h["lasted_s"] = 0
                for fn in list(self.listeners):
                    try: fn(w, h)
                    except Exception: pass                    # a broken listener never stops the cycle
            else: h["lasted_s"] = round((now_ms - first) / 1000)
        for k in keys: self._seen.setdefault((w.id, k), now_ms)

    def result(self, wid):
        with self._lock: return self.results.get(wid)


triangular = Triangular()
