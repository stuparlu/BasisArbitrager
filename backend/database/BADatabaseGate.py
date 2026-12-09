"""Caps how many database connections the backend holds at once. The cap is the setting db.max_connections, pushed in by repository.settings
(the gate cannot read settings itself: reading them needs a connection). A thread that already holds a connection (a nested tx) does not take a second slot."""
import threading
from contextlib import contextmanager

from ..common.constants.BAErrorsConstants import BAErrorsConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.literals.BADatabaseLiterals import BADatabaseLiterals
from ..common.dependencies.errors import BAUpstreamError


class BADatabaseGate:
    def __init__(self, limit=BADatabaseLiterals.GATE_LIMIT): self._condition, self.limit, self.used, self._local = threading.Condition(), limit, 0, threading.local()

    def set_limit(self, n):
        with self._condition: self.limit = max(1, int(n)); self._condition.notify_all()

    @contextmanager
    def hold(self):
        if getattr(self._local, BAFieldConstants.DEPTH, 0): yield; return
        with self._condition:
            if not self._condition.wait_for(lambda: self.used < self.limit, BADatabaseLiterals.GATE_WAIT_S): raise BAUpstreamError(BAErrorsConstants.errors.gate.poolExhausted, limit=self.limit)
            self.used += 1
        self._local.depth = 1
        try: yield
        finally:
            self._local.depth = 0
            with self._condition: self.used -= 1; self._condition.notify()

    def status(self):
        with self._condition: return dict(limit=self.limit, used=self.used)
