"""PostgreSQL over a UNIX SOCKET (no TCP), migrations in data/migrations/postgres/.
Env: DB_SOCKET_DIR (default /run/basisarbitrager-db), DB_PORT (5432, only names the socket file), DB_NAME (basisarbitrager), DB_USER (basisarbitrager, peer auth),
BASISARBITRAGER_MIGRATIONS (migrations root, default data/migrations), DB_CONNECT_WAIT_S (how long start-up waits for the server).
The repositories are written with '?' placeholders and rows that read like dicts and tuples; this module adapts both to the driver."""
import os, re, time
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.types.string import TextLoader

from .gate import Gate

ROOT = Path(__file__).resolve().parents[2]

_TABLE = "CREATE TABLE IF NOT EXISTS schema_migrations(version TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at BIGINT NOT NULL)"
_INSERT = re.compile(r"^\s*INSERT\s+INTO\s+(\w+)", re.I)


class Row(tuple):
    """A row that reads like a tuple and like a dict: row[0], row['col'], row.keys(), dict(row)."""
    def __new__(cls, names, values):
        r = super().__new__(cls, values); r._names = names; return r
    def __getitem__(self, k): return super().__getitem__(self._names.index(k) if isinstance(k, str) else k)
    def keys(self): return list(self._names)


def _row_factory(cursor):
    names = tuple(d.name for d in cursor.description) if cursor.description else ()
    return lambda values: Row(names, values)


def _placeholders(sql):
    """'?' -> '%s' outside string literals; a literal '%' is doubled because the driver formats the query."""
    out, quote = [], False
    for ch in sql:
        if ch == "'": quote = not quote
        out.append("%%" if ch == "%" else "%s" if ch == "?" and not quote else ch)
    return "".join(out)


class Cursor:
    def __init__(self, cur, lastrowid=None): self._c, self.lastrowid = cur, lastrowid
    rowcount = property(lambda self: self._c.rowcount)
    def fetchone(self): return self._c.fetchone()
    def fetchall(self): return self._c.fetchall()
    def __iter__(self): return iter(self._c)


class Connection:
    """The slice of a DB-API connection the repositories use: execute(sql, params) with '?' placeholders, cursor.lastrowid, rowcount."""
    def __init__(self, raw, id_tables): self.raw, self._id_tables = raw, id_tables

    def execute(self, sql, params=()):
        m = _INSERT.match(sql)
        returning = bool(m and m.group(1).lower() in self._id_tables() and "returning" not in sql.lower())    # cursor.lastrowid
        q = (_placeholders(sql) if params else sql) + (" RETURNING id" if returning else "")
        cur = self.raw.execute(q, tuple(params) if params else None)
        last = None
        if returning:
            r = cur.fetchone(); last = r[0] if r else None
        return Cursor(cur, last)


class PostgresDatabase:
    name = "postgres"
    integrity_error = psycopg.IntegrityError          # constraint / foreign-key / trigger failures
    database_error = psycopg.DatabaseError            # any other driver error

    def __init__(self):
        self.migrations = Path(os.environ.get("BASISARBITRAGER_MIGRATIONS") or ROOT / "data" / "migrations") / self.name
        self.conninfo = dict(host=os.environ.get("DB_SOCKET_DIR", "/run/basisarbitrager-db"), port=int(os.environ.get("DB_PORT", "5432")),
                             dbname=os.environ.get("DB_NAME", "basisarbitrager"), user=os.environ.get("DB_USER", "basisarbitrager"), connect_timeout=10)
        self._ids = None
        self.gate = Gate()

    def _connect(self):
        c = psycopg.connect(**self.conninfo, cursor_factory=psycopg.ClientCursor, row_factory=_row_factory)   # client-side binding: '? IS NULL' works untyped
        c.adapters.register_loader("jsonb", TextLoader)          # JSON array columns come back as text
        return c

    def _id_tables(self):
        """Tables that have an integer `id` column (INSERT into them gets RETURNING id to fill cursor.lastrowid)."""
        if self._ids is None:
            with self._connect() as c:
                self._ids = {r[0] for r in c.execute("SELECT table_name FROM information_schema.columns WHERE table_schema = current_schema() AND column_name = 'id'")}
        return self._ids

    def vacuum(self):
        c = self._connect()
        try:
            c.autocommit = True
            c.execute("VACUUM (ANALYZE)")
        finally: c.close()

    def size(self):
        with self.tx() as c: return int(c.execute("SELECT pg_database_size(current_database())").fetchone()[0])

    @contextmanager
    def tx(self):
        with self.gate.hold():
            raw = self._connect()
            try:
                yield Connection(raw, self._id_tables); raw.commit()
            finally:
                raw.close()

    def init(self):
        """The server may still be starting (separate container): retry the connection for up to DB_CONNECT_WAIT_S seconds."""
        deadline = time.time() + float(os.environ.get("DB_CONNECT_WAIT_S", "30"))
        while True:
            try: self._connect().close(); break
            except psycopg.OperationalError:
                if time.time() > deadline: raise
                time.sleep(1)
        from . import migrate
        return migrate.run(self)

    def applied(self):
        with self.tx() as c:
            c.execute(_TABLE)
            return {r["version"]: r["checksum"] for r in c.execute("SELECT version, checksum FROM schema_migrations")}

    def apply(self, version, checksum, sql):
        with self._connect() as c:                                # one transaction: commits on success, rolls back on error
            c.execute("SELECT pg_advisory_xact_lock(727274)")     # two backends starting together apply a migration once
            if c.execute("SELECT 1 FROM schema_migrations WHERE version = %s", (version,)).fetchone(): return
            c.execute(sql)                                        # whole script, several statements, no parameters
            c.execute("INSERT INTO schema_migrations(version, checksum, applied_at) VALUES(%s, %s, %s)", (version, checksum, int(time.time() * 1000)))
        self._ids = None
