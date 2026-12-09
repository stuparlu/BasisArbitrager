"""The cycle's opportunities: the BAOpportunity objects BAMonitoringScheduler expands into markets. Replaced once per cycle; nothing
else writes it. Holds the objects the loader returned, never a view or a dict."""
import threading, time

from .BAMemoryPart import BAMemoryPart


class BAOpportunityMemory(BAMemoryPart):
    def __init__(self): self._items, self._loaded_at, self._lock = (), None, threading.Lock()

    def set(self, items):
        """Replace the current cycle's opportunities."""
        with self._lock: self._items, self._loaded_at = tuple(items or ()), time.time() * 1000

    def items(self):
        with self._lock: return self._items

    def clear(self):
        with self._lock: self._items, self._loaded_at = (), None

    def status(self):
        with self._lock: return dict(opportunities=len(self._items), opportunities_loaded_at=self._loaded_at)
