"""Log levels, ordered by DETAIL: DEBUG is the most detailed, NONE writes nothing.
Filtering is ONE comparison with the threshold on the left — `configured >= record` — so `debug` passes every record,
`error` only errors and `none` (0) nothing at all: NONE needs no special case.
The setting `log.level` stores these names lower-case (the UI capitalises them)."""
from enum import IntEnum


class BALogLevel(IntEnum):
    """How detailed a record is: a configured level passes every record at or below it."""

    NONE = 0
    ERROR = 1
    WARNING = 2
    INFO = 3
    DEBUG = 4

    @classmethod
    def choices(cls):
        """The names `log.level` accepts, lower-case and in enum order."""
        return tuple(level.name.lower() for level in cls)

    def allows(self, record):
        """True when a record of level `record` is written while `self` is the configured level (threshold on the left)."""
        return self >= record
