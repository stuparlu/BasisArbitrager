"""Latest streamed quote per market id."""
import threading


class BALiveStore:
    """Latest streamed quote per market id (thread-safe: the feed thread writes, the collector and request threads read)."""
    def __init__(self): self._d, self._lock = {}, threading.Lock()

    def put(self, mid, quote, ts):
        with self._lock: self._d[mid] = (quote, ts)

    def get(self, mid):
        with self._lock: return self._d.get(mid)

    def drop(self, mids):
        with self._lock:
            for m in mids: self._d.pop(m, None)

    def clear(self):
        with self._lock: self._d.clear()
