"""One record per watched market: when its last quote arrived, when its last book arrived and the last error. Status, errors and
staleness are read from here only. Every market is served over REST, so a record carries no transport. (Was `BARegistry`.)"""
import threading, time

from ...common.constants.BAFieldConstants import BAFieldConstants
from .BAMemoryPart import BAMemoryPart


class BAMarketMemory(BAMemoryPart):
    def __init__(self): self._d, self._lock = {}, threading.Lock()

    def sync(self, watched, keep=()):
        """Make the records equal to the watched markets plus `keep` (markets somebody is looking at live); new ones start never
        fetched, the others are dropped."""
        ids = {m[BAFieldConstants.ID] for m in watched} | set(keep)
        with self._lock:
            for mid in set(self._d) - ids: del self._d[mid]
            for m in watched: self._d.setdefault(m[BAFieldConstants.ID], dict(exchange=m[BAFieldConstants.EXCHANGE], pair_id=m[BAFieldConstants.PAIR_ID], last_quote_ms=None, last_book_ms=None, error=None))

    def ok(self, mid, ts_ms):
        with self._lock:
            if mid in self._d: self._d[mid].update(last_quote_ms=ts_ms, error=None)

    def book_ok(self, mid, ts_ms):
        with self._lock:
            if mid in self._d: self._d[mid].update(last_book_ms=ts_ms, error=None)

    def fail(self, mid, message):
        """Record the error of one market; a market nobody watches but somebody views live (a book) gets a record too."""
        with self._lock:
            self._d.setdefault(mid, dict(exchange=None, pair_id=None, last_quote_ms=None, last_book_ms=None, error=None))[BAFieldConstants.ERROR] = message

    def last(self, mid):
        """ms of the last stored quote; 0 when it was never fetched (so it is first in line)."""
        with self._lock: return (self._d.get(mid) or {}).get(BAFieldConstants.LAST_QUOTE_MS) or 0

    def get(self, mid):
        """The record of one market (a copy) or None."""
        with self._lock: return dict(self._d[mid]) if mid in self._d else None

    def errors(self):
        with self._lock: return {mid: r[BAFieldConstants.ERROR] for mid, r in self._d.items() if r[BAFieldConstants.ERROR]}

    def clear(self):
        with self._lock: self._d.clear()

    def status(self):
        now = time.time() * 1000
        with self._lock:
            recs = list(self._d.values())
        seen = [r[BAFieldConstants.LAST_QUOTE_MS] for r in recs if r[BAFieldConstants.LAST_QUOTE_MS]]
        return dict(markets=len(recs), rest=len(recs), oldest_age_s=round((now - min(seen)) / 1000, 1) if seen else None, never_fetched=sum(not r[BAFieldConstants.LAST_QUOTE_MS] for r in recs))
