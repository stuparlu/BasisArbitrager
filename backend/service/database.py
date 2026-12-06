"""Database maintenance for the admin: statistics, cleanup (= reset to the first-start state), backup (download) and load (restore).
The backup is a gzip-compressed JSON-lines file, the whole database as data (every table, parents first):
  line 1   {"app": "basisarbitrager", "format": 1, "engine", "migrations": [...], "created_at"}
  then     {"t": table, "c": [columns], "r": [[row values], ...]}   one line per batch, parents first
  last     {"end": true, "rows": {table: count}}                    a file without it is truncated and is refused
It holds EVERYTHING in the database, API credentials included in plain text: treat the file like a password."""
import json, time, zlib

from ..repository import database as repo, settings
from .. import db
from ..db import engine

FORMAT = 1
APP = "basisarbitrager"                                    # written into line 1 of every backup
APPS = (APP, "trade-hydra")                                 # accepted when loading: backups made before the project was renamed
MAX_LINE = 64 * 1024 * 1024


def info(): return repo.stats() | {"connections": db.connections()}


def cleanup():
    """Reset to the first-start state (see repository.database.reset): no exchanges, pairs, watchlists, accounts, settings, reports or prices; only user 'admin'."""
    r = repo.reset(); settings.invalidate()
    return r


def backup_name(): return "basisarbitrager-" + time.strftime("%Y%m%d-%H%M%S") + ".jsonl.gz"


def backup_stream():
    """Generator of gzip bytes. Streams table by table, so memory stays small however much history there is."""
    z = zlib.compressobj(6, zlib.DEFLATED, 31)
    line = lambda o: z.compress((json.dumps(o, separators=(",", ":")) + "\n").encode())
    yield line(dict(app=APP, format=FORMAT, engine=engine, migrations=repo.migrations(), created_at=int(time.time() * 1000)))
    counts = {}
    for t, cols, rows in repo.dump_batches():
        counts[t] = counts.get(t, 0) + len(rows)
        yield line(dict(t=t, c=cols, r=rows))
    yield line(dict(end=True, rows=counts))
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
            if len(buf) > MAX_LINE: raise ValueError("damaged backup: a line is too long")
        buf += d.flush()
    except zlib.error: raise ValueError("this is not a basisarbitrager backup (it is not a valid .gz file)")
    if buf.strip(): yield buf


def _items(fileobj, counts):
    first = True; ended = False
    for raw in _lines(fileobj):
        if not raw.strip(): continue
        try: o = json.loads(raw)
        except ValueError: raise ValueError("damaged backup: a line is not valid JSON")
        if first:
            first = False
            if o.get("app") not in APPS or o.get("format") != FORMAT: raise ValueError("this is not a basisarbitrager backup of a supported format")
            mine = repo.migrations()
            if o.get("migrations") != mine:
                raise ValueError(f"the backup has schema {o.get('migrations')} but this database is at {mine}: load it into a backend of the same version")
            continue
        if ended: raise ValueError("damaged backup: data after the end marker")
        if o.get("end"):
            ended = True
            if o.get("rows") != counts: raise ValueError("damaged backup: row counts do not match")
            continue
        counts[o["t"]] = counts.get(o["t"], 0) + len(o["r"])
        yield o["t"], o["c"], o["r"]
    if first: raise ValueError("the backup file is empty")
    if not ended: raise ValueError("the backup is incomplete (no end marker): nothing was changed")


def load(fileobj):
    """Replace the whole database with the backup. All or nothing."""
    counts = {}
    repo.replace_all(_items(fileobj, counts))
    settings.invalidate()
    return dict(loaded=counts)
