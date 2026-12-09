"""One record per watched market: how it is served now (stream | rest), when its last quote arrived and the last error.
Status, errors and staleness are read from here only."""
import threading, time
from ...common.constants.BAFieldConstants import BAFieldConstants
from ...common.constants.BAVocabularyConstants import BAVocabularyConstants


class BARegistry:
    def __init__(self): self._d, self._lock = {}, threading.Lock()

    def sync(self, watched):
        """Make the records equal to the watched markets (new ones start as rest and never fetched, removed ones are dropped)."""
        ids = {m[BAFieldConstants.ID] for m in watched}
        with self._lock:
            for mid in set(self._d) - ids: del self._d[mid]
            for m in watched: self._d.setdefault(m[BAFieldConstants.ID], dict(exchange=m[BAFieldConstants.EXCHANGE], pair_id=m[BAFieldConstants.PAIR_ID], mode=BAVocabularyConstants.TRANSPORT_REST, last_quote_ms=None, error=None))

    def mode(self, mid, mode):
        with self._lock:
            if mid in self._d: self._d[mid][BAFieldConstants.MODE] = mode

    def ok(self, mid, ts_ms):
        with self._lock:
            if mid in self._d: self._d[mid].update(last_quote_ms=ts_ms, error=None)

    def fail(self, mid, message):
        with self._lock:
            if mid in self._d: self._d[mid][BAFieldConstants.ERROR] = message

    def last(self, mid):
        """ms of the last stored quote; 0 when it was never fetched (so it is first in line)."""
        with self._lock: return (self._d.get(mid) or {}).get(BAFieldConstants.LAST_QUOTE_MS) or 0

    def errors(self):
        with self._lock: return {mid: r[BAFieldConstants.ERROR] for mid, r in self._d.items() if r[BAFieldConstants.ERROR]}

    def status(self):
        now = time.time() * 1000
        with self._lock:
            recs = list(self._d.values())
        seen = [r[BAFieldConstants.LAST_QUOTE_MS] for r in recs if r[BAFieldConstants.LAST_QUOTE_MS]]
        return dict(markets=len(recs), streaming=sum(r[BAFieldConstants.MODE] == BAFieldConstants.STREAM for r in recs), rest=sum(r[BAFieldConstants.MODE] == BAVocabularyConstants.TRANSPORT_REST for r in recs),
                    oldest_age_s=round((now - min(seen)) / 1000, 1) if seen else None, never_fetched=sum(not r[BAFieldConstants.LAST_QUOTE_MS] for r in recs))
