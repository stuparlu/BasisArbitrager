"""Database maintenance for the admin: statistics, cleanup (= reset to the first-start state), backup (download) and load (restore).
The backup is a gzip-compressed JSON-lines file, the whole database as data (every table, parents first):
  line 1   {"app": "basisarbitrager", "format": 1, "engine", "migrations": [...], "created_at"}
  then     {"t": table, "c": [columns], "r": [[row values], ...]}   one line per batch, parents first
  last     {"end": true, "rows": {table: count}}                    a file without it is truncated and is refused
It holds EVERYTHING in the database, API credentials included in plain text: treat the file like a password."""
import json, time, zlib

from ..repository import BADatabaseRepository as repo
from ..repository import BASettingsRepository as settings
from .. import database
from ..database import engine
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAEnvironmentConstants import BAEnvironmentConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAHttpConstants import BAHttpConstants
from ..common.constants.BALogConstants import BALogConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.logger import BALogger

log = BALogger(__name__.rsplit(BAPatternConstants.DOT, 1)[-1])          # the caller column: this module (= the class) name

FORMAT = 1
APP = BAFieldConstants.BASISARBITRAGER                                    # written into line 1 of every backup
APPS = (APP, BADatabaseConstants.OLD_BACKUP_MARKER)                                 # accepted when loading: backups made before the project was renamed
MAX_LINE = 64 * 1024 * 1024


def info(): return repo.stats() | {BAFieldConstants.CONNECTIONS: database.connections()}


def cleanup():
    """Reset to the first-start state (see repository.database.reset): no exchanges, pairs, watchlists, accounts, settings, reports or prices; only user 'admin'."""
    r = repo.reset(); settings.invalidate()
    log.warning(BALogConstants.log.database.cleaned)                 # destructive: say so in the log, with the counts the card showed
    return r


def backup_name(): return BAEnvironmentConstants.BACKUP_PREFIX + time.strftime(BAHttpConstants.DATETIME_STAMP) + BAEnvironmentConstants.BACKUP_SUFFIX


def backup_stream():
    """Generator of gzip bytes. Streams table by table, so memory stays small however much history there is."""
    z = zlib.compressobj(6, zlib.DEFLATED, 31)
    line = lambda o: z.compress((json.dumps(o, separators=(BAPatternConstants.COMMA, BAPatternConstants.COLON)) + BAPatternConstants.NEWLINE).encode())
    log.info(BALogConstants.log.database.backupStarted)
    yield line(dict(app=APP, format=FORMAT, engine=engine, migrations=repo.migrations(), created_at=int(time.time() * 1000)))
    counts = {}
    for t, cols, rows in repo.dump_batches():
        counts[t] = counts.get(t, 0) + len(rows)
        yield line(dict(t=t, c=cols, r=rows))
    yield line(dict(end=True, rows=counts))
    log.info(BALogConstants.log.database.backupDone, sum(counts.values()))
    yield z.flush()


def _lines(fileobj):
    d = zlib.decompressobj(31); buf = b""
    try:
        while True:
            chunk = fileobj.read(1 << 20)
            if not chunk: break
            buf += d.decompress(chunk)
            while (i := buf.find(b"\n")) >= 0:
                yield buf[:i]; buf = buf[i + 1:]
            if len(buf) > MAX_LINE: raise BABadRequestError(BAErrorsConstants.errors.database.lineTooLong)
        buf += d.flush()
    except zlib.error: raise BABadRequestError(BAErrorsConstants.errors.database.notGzip)
    if buf.strip(): yield buf


def _items(fileobj, counts):
    first = True; ended = False
    for raw in _lines(fileobj):
        if not raw.strip(): continue
        try: o = json.loads(raw)
        except ValueError: raise BABadRequestError(BAErrorsConstants.errors.database.lineNotJson)
        if first:
            first = False
            if o.get(BAFieldConstants.APP) not in APPS or o.get(BAFieldConstants.FORMAT) != FORMAT: raise BABadRequestError(BAErrorsConstants.errors.database.unsupportedFormat)
            mine = repo.migrations()
            if o.get(BAFieldConstants.MIGRATIONS) != mine:
                raise BABadRequestError(BAErrorsConstants.errors.database.schemaMismatch, backup=o.get(BAFieldConstants.MIGRATIONS), mine=mine)
            continue
        if ended: raise BABadRequestError(BAErrorsConstants.errors.database.dataAfterEnd)
        if o.get(BAFieldConstants.END):
            ended = True
            if o.get(BAFieldConstants.ROWS) != counts: raise BABadRequestError(BAErrorsConstants.errors.database.countsMismatch)
            continue
        counts[o[BAFieldConstants.T]] = counts.get(o[BAFieldConstants.T], 0) + len(o[BAFieldConstants.R])
        yield o[BAFieldConstants.T], o[BAFieldConstants.C], o[BAFieldConstants.R]
    if first: raise BABadRequestError(BAErrorsConstants.errors.database.empty)
    if not ended: raise BABadRequestError(BAErrorsConstants.errors.database.incomplete)


def load(fileobj):
    """Replace the whole database with the backup. All or nothing."""
    counts = {}
    log.info(BALogConstants.log.database.loadStarted)
    repo.replace_all(_items(fileobj, counts))
    settings.invalidate()
    log.info(BALogConstants.log.database.loaded, sum(counts.values()))
    return dict(loaded=counts)
