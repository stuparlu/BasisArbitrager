"""Whole-database operations: statistics, cleanup, and the table-by-table reader/writer behind backup and load.
Tables are listed parents first; exchange_pair_mapping is not dumped (the pair_markets triggers rebuild it) and schema_migrations is only compared."""
import re

from ..db import DatabaseError, applied, engine, size, tx, vacuum
from . import bootstrap
from ._util import readable
from ..strings import T
from ..util.errors import BadRequest

TABLES = ["users", "user_auth", "exchanges", "tokens", "accounts", "exchange_credentials", "pairs", "pair_markets",
          "opportunities", "cross_opportunities", "cross_opportunity_exchanges", "triangular_opportunities", "opportunity_events", "settings",
          "reports", "report_pairs", "report_routes", "report_windows", "latest_quotes", "quote_history"]
EPHEMERAL = ["sessions", "login_attempts"]       # emptied by reset/load, never backed up (a restored backup logs everybody out)
PK = {"user_auth": ("user_id",), "cross_opportunities": ("opportunity_id",), "cross_opportunity_exchanges": ("opportunity_id", "exchange_id"),
      "triangular_opportunities": ("opportunity_id",), "settings": ("key",), "latest_quotes": ("pair_market_id",), "quote_history": ("pair_market_id", "ts")}
BATCH = {"quote_history": 5000}
_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")


def stats():
    with tx() as c: counts = {t: c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    return dict(engine=engine, size_bytes=size(), rows=counts)


def reset():
    """Back to the state of a first start: every table emptied, identity counters restarted, then the single user 'admin' (what
    bootstrap.seed_defaults creates). schema_migrations is kept. One transaction for the data, VACUUM afterwards."""
    before = size()
    with tx() as c:
        for t in EPHEMERAL + TABLES[::-1]: c.execute(f"DELETE FROM {t}")
        c.execute("DELETE FROM exchange_pair_mapping")
        for t in TABLES + EPHEMERAL:
            if t not in PK: c.execute(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), 1, false)")
    password = bootstrap.seed_defaults()
    vacuum()
    return dict(size_before=before, size_after=size(), admin_password=password)


def migrations(): return sorted(applied())


def dump_batches():
    """Yield (table, columns, rows) with rows as lists, parents first, in primary-key order using keyset pages (no big result sets)."""
    with tx() as c:
        for t in TABLES:
            pk, n, last, cols = PK.get(t, ("id",)), BATCH.get(t, 2000), None, None
            order = ", ".join(pk)
            while True:
                if last is None: rows = c.execute(f"SELECT * FROM {t} ORDER BY {order} LIMIT {n}").fetchall()
                else: rows = c.execute(f"SELECT * FROM {t} WHERE ({order}) > ({','.join('?' * len(pk))}) ORDER BY {order} LIMIT {n}", last).fetchall()
                if not rows: break
                cols = cols or list(rows[0].keys())
                yield t, cols, [list(r) for r in rows]
                last = tuple(rows[-1][k] for k in pk)
                if len(rows) < n: break


def replace_all(items):
    """items: iterator of ('table', cols, rows) batches, validated by the caller. Deletes everything, inserts the batches, in ONE transaction:
    any error rolls the database back to what it was."""
    try: _replace_all(items)
    except DatabaseError as e: raise BadRequest(T.errors.database.doesNotFit, message=str(readable(e)))


def _replace_all(items):
    with tx() as c:
        for t in EPHEMERAL + TABLES[::-1]: c.execute(f"DELETE FROM {t}")
        c.execute("DELETE FROM exchange_pair_mapping")
        for t, cols, rows in items:
            if t not in TABLES or not all(_NAME.match(x) for x in cols): raise BadRequest(T.errors.database.unexpectedTable, table=t)
            per = max(1, 20000 // max(1, len(cols))); per = min(per, 500)
            for i in range(0, len(rows), per):
                part = rows[i:i + per]
                if any(len(r) != len(cols) for r in part): raise BadRequest(T.errors.database.rowWidth, table=t)
                c.execute(f"INSERT INTO {t}({', '.join(cols)}) VALUES " + ",".join("(" + ",".join("?" * len(cols)) + ")" for _ in part), [v for r in part for v in r])
        for t in TABLES:                                           # explicit ids were inserted: move every identity sequence past them
            if t not in PK: c.execute(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), (SELECT COALESCE(MAX(id), 1) FROM {t}), (SELECT MAX(id) IS NOT NULL FROM {t}))")
