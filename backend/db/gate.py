"""Caps how many database connections the backend holds at once. The cap is the setting db.max_connections, pushed in by repository.settings
(the gate cannot read settings itself: reading them needs a connection). A thread that already holds a connection (a nested tx) does not take a second slot."""
import threading
from contextlib import contextmanager
from ..strings import T
from ..util.errors import Upstream

WAIT_S = 30


class Gate:
    def __init__(self, limit=20): self._cv, self.limit, self.used, self._local = threading.Condition(), limit, 0, threading.local()

    def set_limit(self, n):
        with self._cv: self.limit = max(1, int(n)); self._cv.notify_all()

    @contextmanager
    def hold(self):
        if getattr(self._local, "depth", 0): yield; return
        with self._cv:
            if not self._cv.wait_for(lambda: self.used < self.limit, WAIT_S): raise Upstream(T.errors.gate.poolExhausted, limit=self.limit)
            self.used += 1
        self._local.depth = 1
        try: yield
        finally:
            self._local.depth = 0
            with self._cv: self.used -= 1; self._cv.notify()

    def status(self):
        with self._cv: return dict(limit=self.limit, used=self.used)
