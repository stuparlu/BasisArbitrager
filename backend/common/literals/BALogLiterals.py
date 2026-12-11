"""Literals of the logger: every fixed number a line or a file name would otherwise carry as a magic value.
Read as `BALogLiterals.LEVEL_PAD`; the changeable ones stay settings (`log.enabled`, `log.level`, `log.retain_days`)."""


class BALogLiterals:
    """One class per literals type, the class named after the file."""

    LEVEL_PAD = 7                 # width of the level column, so the columns of a line up
    MILLISECOND_DIGITS = 3        # digits kept of the microseconds in a timestamp
    MICROSECOND_DIGITS = 6        # digits `%f` renders, cut down to MILLISECOND_DIGITS
    TRACEBACK_INDENT = 4          # spaces before a traceback line under its record
    ENABLED_FALLBACK = True       # used only when the settings table cannot be read (migration CLI, first start)
    RETAIN_DAYS_FALLBACK = 7      # the same case: the registry default, kept here so the logger needs no database
