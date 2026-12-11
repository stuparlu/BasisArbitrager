"""The bridge from Python's `logging` into `BALogger`: uvicorn's own records (the access lines, its startup and its errors)
reach the same files in the same format, while its stdout handlers keep printing as before. Application code never uses this —
it calls `BALogger` directly; `install()` is the only thing `BAApplication` needs."""
import logging

from ..constants.BAEnvironmentConstants import BAEnvironmentConstants
from .BALogger import BALogger
from .BALogLevel import BALogLevel


class BALogHandler(logging.Handler):
    """A handler that forwards a `logging` record to the one logger, keeping its name as the caller column."""

    LEVELS = {logging.DEBUG: BALogLevel.DEBUG, logging.INFO: BALogLevel.INFO, logging.WARNING: BALogLevel.WARNING,
              logging.ERROR: BALogLevel.ERROR, logging.CRITICAL: BALogLevel.ERROR}
    # uvicorn's `uvicorn.access` logger sets propagate=False (its records never reach `uvicorn`), so it needs its own handler;
    # everything else under `uvicorn` propagates to the root of that tree and is caught there — one handler per tree, no double.
    TARGETS = (BAEnvironmentConstants.LOGGER_UVICORN_ROOT, BAEnvironmentConstants.LOGGER_UVICORN_ACCESS)

    def emit(self, record):
        try: BALogger(record.name).write(self.LEVELS.get(record.levelno, BALogLevel.ERROR), record.getMessage(), record.exc_info)
        except Exception: self.handleError(record)               # logging's contract: never let a handler take the app down

    @classmethod
    def install(cls):
        """Take over uvicorn's loggers, once per process: its own stdout handlers are REMOVED (there is one output path — the
        records go to the files and to the process output in this logger's format). The level threshold stays BALogger's
        business: a record below `log.level` is dropped there, not here."""
        for name in cls.TARGETS:
            target = logging.getLogger(name)
            for existing in list(target.handlers):
                if not isinstance(existing, cls): target.removeHandler(existing)
            if not any(isinstance(handler, cls) for handler in target.handlers):
                bridge = cls()
                bridge.setLevel(logging.DEBUG)
                target.addHandler(bridge)
