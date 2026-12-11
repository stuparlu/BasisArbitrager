"""The one logger of the backend: every record goes through this class, nothing else opens a log file.

Where: `<backend>/logs` — derived from this file's own location, so the container path is `/app/backend/logs`, exactly where
the stack mounts the volume. One file per level per day (`basis_info_2026_12_11.log`) plus `server.log`, which holds every
level in one running file. The code writes ONLY to those files; the container's output follows `server.log` (the image's
entrypoint tails it), so `docker logs` shows exactly these records — one sink, one format.

Line: timestamp with milliseconds and offset · level · caller · thread · message, and a traceback indented under its record.
The caller is given at construction (`BALogger(BAMonitoringScheduler)` or `BALogger(__name__)` for module-level code), never
looked up by walking the stack.

Settings, read from the database on every record (no restart needed): `log.enabled`, `log.level`, `log.retain_days`. When the
settings table cannot be read — the migration CLI runs before the database answers — the fallbacks in `BALogLiterals` are used
instead of raising. Filtering is `configured >= record` (`BALogLevel.allows`), so `debug` writes everything and `none` nothing.

Threading: instances carry only their caller name; the sink (lock, open files, current day, retention) is class state, so the
collector thread, the request threads and the websocket loop append through one lock and prune once. When the directory cannot
be written, the records go to stderr and one notice names the directory: logging never takes the application down.
"""
import os, sys, threading, traceback
from datetime import date, datetime, timedelta
from pathlib import Path

from ..constants.BAEnvironmentConstants import BAEnvironmentConstants
from ..constants.BAHttpConstants import BAHttpConstants
from ..constants.BALogConstants import BALogConstants
from ..constants.BAPatternConstants import BAPatternConstants
from ..constants.BASettingKeyConstants import BASettingKeyConstants
from ..constants.BAVocabularyConstants import BAVocabularyConstants
from ..literals.BALogLiterals import BALogLiterals
from .BALogLevel import BALogLevel


class BALogger:
    """Writes one record; one instance per caller name, one shared sink per process."""

    _lock = threading.Lock()
    _handles = {}                 # Path -> open file, one per level file and one for server.log
    _day = None                   # day of the open files: a new day closes, prunes and reopens
    _retain = None                # retention the last prune ran with, so a changed setting prunes at once
    _reported = False             # the "cannot write the log files" notice is printed once
    directory = None              # tests point this at a temporary folder; otherwise resolved from this file

    def __init__(self, owner):
        try: self.owner = owner.__name__              # a class or a function: the caller column is its name
        except AttributeError: self.owner = str(owner)  # anything else (a module's last path segment, a label)

    # ---- the four levels -------------------------------------------------------------------------------------------
    def debug(self, message, *args, error=None): self._record(BALogLevel.DEBUG, message, args, error)

    def info(self, message, *args, error=None): self._record(BALogLevel.INFO, message, args, error)

    def warning(self, message, *args, error=None): self._record(BALogLevel.WARNING, message, args, error)

    def error(self, message, *args, error=None): self._record(BALogLevel.ERROR, message, args, error)

    def write(self, severity, message, error=None):
        """One record at a level chosen at runtime (the `logging` bridge); the four methods above are the fixed-level form."""
        self._record(severity, message, (), error)

    # ---- settings ---------------------------------------------------------------------------------------------------
    @property
    def enabled(self):
        """The `log.enabled` switch (fallback when the settings table cannot be read)."""
        return bool(self._setting(BASettingKeyConstants.LOG_ENABLED, BALogLiterals.ENABLED_FALLBACK))

    @property
    def level(self):
        """The configured level as a `BALogLevel`; an unknown stored value falls back to INFO."""
        stored = str(self._setting(BASettingKeyConstants.LOG_LEVEL, BALogLevel.INFO.name.lower())).upper()
        try: return BALogLevel[stored]
        except KeyError: return BALogLevel.INFO

    @property
    def retain_days(self):
        """`log.retain_days`: how many days of files and server.log records survive a prune."""
        try: return int(self._setting(BASettingKeyConstants.LOG_RETAIN_DAYS, BALogLiterals.RETAIN_DAYS_FALLBACK))
        except (TypeError, ValueError): return BALogLiterals.RETAIN_DAYS_FALLBACK

    @staticmethod
    def _setting(key, fallback):
        """One setting, read per record so a change applies at once. The repository import is lazy: it owns the database and
        imports this package itself (a top-level import would be a cycle), and a database that is not up yet must not turn a
        log record into an exception."""
        try:
            from ...repository import BASettingsRepository as settings
            return settings.value(key)
        except Exception:
            return fallback

    # ---- a record ---------------------------------------------------------------------------------------------------
    def _record(self, severity, message, args, error):
        if not self.enabled: return
        configured = self.level
        if not configured.allows(severity): return
        text = message % args if args else message
        line = BAPatternConstants.LOG_SEPARATOR.join((
            self._stamp(), severity.name.ljust(BALogLiterals.LEVEL_PAD), self.owner, threading.current_thread().name, text))
        if error is not None: line += BAPatternConstants.NEWLINE + self._trace(error)
        self._write(severity, line)

    @staticmethod
    def _stamp():
        """`2026-12-11 14:23:51.123 +0100`: local time (the container's TZ), milliseconds, UTC offset."""
        now = datetime.now().astimezone()
        cut = BALogLiterals.MICROSECOND_DIGITS - BALogLiterals.MILLISECOND_DIGITS
        return (now.strftime(BAPatternConstants.LOG_TIMESTAMP_FORMAT)[:-cut] + BAPatternConstants.SPACE
                + now.strftime(BAPatternConstants.LOG_OFFSET_FORMAT))

    @staticmethod
    def _trace(error):
        """The traceback of `error`, one indented line each: the pruner drops such a line with the record above it. Accepts a
        `sys.exc_info()` tuple as well as an exception."""
        kind, value, tb = error if isinstance(error, tuple) else (type(error), error, error.__traceback__)
        body = BAPatternConstants.EMPTY.join(traceback.format_exception(kind, value, tb)).rstrip()
        indent = BAPatternConstants.SPACE * BALogLiterals.TRACEBACK_INDENT
        return BAPatternConstants.NEWLINE.join(indent + line for line in body.splitlines())

    def _write(self, severity, line):
        today, retain = date.today(), self.retain_days
        with BALogger._lock:
            if BALogger._day != today or BALogger._retain != retain: BALogger._rotate(today, retain)
            written = False
            for path in (BALogger._level_file(severity, today), BALogger._server_file()):
                handle = BALogger._handle(path)
                if handle is None: continue
                handle.write(line + BAPatternConstants.NEWLINE); handle.flush(); written = True
            if not written: print(line, file=sys.stderr)                    # the directory is unusable: never lose the record

    # ---- the files --------------------------------------------------------------------------------------------------
    @classmethod
    def _directory(cls):
        if cls.directory is None: cls.directory = Path(__file__).resolve().parents[2] / BAEnvironmentConstants.LOG_DIR_NAME
        return cls.directory

    @classmethod
    def location(cls):
        """The folder the files are written to (the `directory` override resolved, else derived from this file)."""
        return cls._directory()

    @classmethod
    def _level_file(cls, severity, today):
        return cls._directory() / (cls._level_prefix(severity) + today.strftime(BAPatternConstants.LOG_FILE_DATE_FORMAT)
                                   + BAPatternConstants.LOG_FILE_SUFFIX)

    @classmethod
    def _server_file(cls):
        return cls._directory() / BAPatternConstants.LOG_SERVER_FILE

    @staticmethod
    def _level_prefix(severity):
        """`basis_info_` — the file name is lower case, like every stored name (the enum's own spelling is upper case)."""
        return BAPatternConstants.LOG_FILE_PREFIX + BAPatternConstants.UNDERSCORE + severity.name.lower() + BAPatternConstants.UNDERSCORE

    @classmethod
    def _file_day(cls, name):
        """The day encoded in a level file name, or None when the name is not one of ours."""
        for severity in BALogLevel:
            prefix = cls._level_prefix(severity)
            if not (name.startswith(prefix) and name.endswith(BAPatternConstants.LOG_FILE_SUFFIX)): continue
            try: return datetime.strptime(name[len(prefix):-len(BAPatternConstants.LOG_FILE_SUFFIX)], BAPatternConstants.LOG_FILE_DATE_FORMAT).date()
            except ValueError: return None
        return None

    @classmethod
    def _handle(cls, path):
        """The open file of that path, opened (and its folder created) the first time; None when it cannot be written."""
        handle = cls._handles.get(path)
        if handle is not None: return handle
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle = open(path, BAPatternConstants.LOG_APPEND_MODE, encoding=BAHttpConstants.CHARSET_UTF8)
        except OSError as failure:
            cls._report(path, failure); return None
        cls._handles[path] = handle
        return handle

    @classmethod
    def _report(cls, path, failure):
        if cls._reported: return
        cls._reported = True
        print(BALogConstants.log.logger.dirUnavailable % (path.parent, failure), file=sys.stderr)

    @classmethod
    def _rotate(cls, today, retain):
        """A new day or a changed retention: close the open files, prune, and let the next record reopen them."""
        cls._close()
        cls._prune_files(today, retain)
        cls._prune_server(today, retain)
        cls._day, cls._retain = today, retain

    @classmethod
    def _close(cls):
        for handle in cls._handles.values(): handle.close()
        cls._handles.clear()

    @classmethod
    def _prune_files(cls, today, retain):
        """Day files older than the retention are deleted whole."""
        cutoff = today - timedelta(days=retain)
        for path in cls._directory().glob(BAPatternConstants.LOG_FILE_GLOB):
            day = cls._file_day(path.name)
            if day is not None and day < cutoff: path.unlink(missing_ok=True)

    @classmethod
    def _prune_server(cls, today, retain):
        """server.log keeps only the records dated on or after the cutoff (a traceback line goes with the record above it)."""
        path = cls._server_file()
        if not path.exists(): return
        cutoff = today - timedelta(days=retain)
        lines = path.read_text(encoding=BAHttpConstants.CHARSET_UTF8).splitlines()
        kept, alive = [], False
        for line in lines:
            if line.startswith(BAPatternConstants.SPACE):                   # a continuation line of the record above
                if alive: kept.append(line)
                continue
            try: alive = datetime.strptime(line.partition(BAPatternConstants.SPACE)[0], BAPatternConstants.LOG_DAY_FORMAT).date() >= cutoff
            except ValueError: alive = True                                 # a line we cannot date: keep it
            if alive: kept.append(line)
        if len(kept) == len(lines): return
        swap = path.parent / (path.name + BAPatternConstants.LOG_SWAP_SUFFIX)
        body = BAPatternConstants.NEWLINE.join(kept) + (BAPatternConstants.NEWLINE if kept else BAPatternConstants.EMPTY)
        swap.write_text(body, encoding=BAHttpConstants.CHARSET_UTF8)
        os.replace(swap, path)


logger = BALogger(BAVocabularyConstants.APP_NAME)
