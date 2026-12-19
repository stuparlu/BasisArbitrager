"""Whole-database operations: statistics, cleanup, and the table-by-table reader/writer behind backup and load.
Tables are listed parents first; exchange_pair_mapping is not dumped (the pair_markets triggers rebuild it) and schema_migrations is only compared."""
import re

from ..database import DatabaseError, applied, engine, size, tx, vacuum
from . import BABootstrapRepository as bootstrap
from .BARepositoryUtil import readable
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BASqlConstants import BASqlConstants

TABLES = [BADatabaseConstants.TABLE_USERS, BADatabaseConstants.TABLE_USER_AUTH, BADatabaseConstants.TABLE_NOTIFIERS, BADatabaseConstants.TABLE_NOTIFIER_CONFIG, BADatabaseConstants.TABLE_USER_NOTIFIERS, BADatabaseConstants.TABLE_EXCHANGES, BADatabaseConstants.TABLE_TOKENS, BADatabaseConstants.TABLE_ACCOUNTS, BADatabaseConstants.TABLE_EXCHANGE_CREDENTIALS, BADatabaseConstants.TABLE_PAIRS, BADatabaseConstants.TABLE_PAIR_MARKETS,
          BADatabaseConstants.TABLE_OPPORTUNITIES, BADatabaseConstants.TABLE_CROSS_OPPORTUNITIES, BADatabaseConstants.TABLE_CROSS_OPPORTUNITY_EXCHANGES, BADatabaseConstants.TABLE_TRIANGULAR_OPPORTUNITIES, BADatabaseConstants.TABLE_OPPORTUNITY_EVENTS, BADatabaseConstants.TABLE_SETTINGS,
          BADatabaseConstants.TABLE_REPORTS, BADatabaseConstants.TABLE_REPORT_PAIRS, BAFieldConstants.REPORT_ROUTES, BADatabaseConstants.TABLE_REPORT_WINDOWS,
          BADatabaseConstants.TABLE_REPORT_TRIANGLES, BADatabaseConstants.TABLE_REPORT_TRIANGLE_ROUTES, BADatabaseConstants.TABLE_REPORT_TRIANGLE_WINDOWS,
          BADatabaseConstants.TABLE_LATEST_QUOTES, BADatabaseConstants.TABLE_QUOTE_HISTORY]
EPHEMERAL = [BADatabaseConstants.TABLE_SESSIONS, BADatabaseConstants.TABLE_LOGIN_ATTEMPTS]       # emptied by reset/load, never backed up (a restored backup logs everybody out)
PK = {BADatabaseConstants.TABLE_USER_AUTH: (BAFieldConstants.USER_ID,), BADatabaseConstants.TABLE_CROSS_OPPORTUNITIES: (BAFieldConstants.OPPORTUNITY_ID,), BADatabaseConstants.TABLE_CROSS_OPPORTUNITY_EXCHANGES: (BAFieldConstants.OPPORTUNITY_ID, BAFieldConstants.EXCHANGE_ID),
      BADatabaseConstants.TABLE_TRIANGULAR_OPPORTUNITIES: (BAFieldConstants.OPPORTUNITY_ID,), BADatabaseConstants.TABLE_SETTINGS: (BAFieldConstants.KEY,), BADatabaseConstants.TABLE_LATEST_QUOTES: (BAFieldConstants.PAIR_MARKET_ID,), BADatabaseConstants.TABLE_QUOTE_HISTORY: (BAFieldConstants.PAIR_MARKET_ID, BAFieldConstants.TS), BADatabaseConstants.TABLE_NOTIFIER_CONFIG: (BAFieldConstants.CONFIG_KEY, BAFieldConstants.NOTIFIER_ID)}
BATCH = {BADatabaseConstants.TABLE_QUOTE_HISTORY: 5000}
_NAME = re.compile(BAPatternConstants.NAME_PATTERN)


def stats():
    with tx() as c: counts = {t: c.execute(f"{BASqlConstants.SELECT_FRAGMENT_3}{t}").fetchone()[0] for t in TABLES}
    return dict(engine=engine, size_bytes=size(), rows=counts)


def reset():
    """Back to the state of a first start: every table emptied, identity counters restarted, then the single user 'admin' (what
    bootstrap.seed_defaults creates). schema_migrations is kept. One transaction for the data, VACUUM afterwards."""
    before = size()
    with tx() as c:
        for t in EPHEMERAL + TABLES[::-1]: c.execute(f"{BASqlConstants.DELETE_FRAGMENT}{t}")
        c.execute(BASqlConstants.DELETE_EXCHANGE_PAIR_MAPPING)
        for t in TABLES + EPHEMERAL:
            if t not in PK: c.execute(f"{BASqlConstants.SELECT_FRAGMENT_5}{t}{BAPatternConstants.ID_1_FALSE}")
    password = bootstrap.seed_defaults()
    vacuum()
    return dict(size_before=before, size_after=size(), admin_password=password)


def migrations(): return sorted(applied())


def dump_batches():
    """Yield (table, columns, rows) with rows as lists, parents first, in primary-key order using keyset pages (no big result sets)."""
    with tx() as c:
        for t in TABLES:
            pk, n, last, cols = PK.get(t, (BAFieldConstants.ID,)), BATCH.get(t, 2000), None, None
            order = BAPatternConstants.COMMA_SPACE.join(pk)
            while True:
                if last is None: rows = c.execute(f"{BASqlConstants.SELECT_FRAGMENT_2}{t}{BASqlConstants.ORDER_FRAGMENT}{order}{BAPatternConstants.LIMIT}{n}").fetchall()
                else: rows = c.execute(f"{BASqlConstants.SELECT_FRAGMENT_2}{t}{BASqlConstants.WHERE_FRAGMENT}{order}{BAPatternConstants.FRAGMENT}{BAPatternConstants.COMMA.join(BAPatternConstants.SQL_PLACEHOLDER * len(pk))}{BASqlConstants.SQL_FRAGMENT_2}{order}{BAPatternConstants.LIMIT}{n}", last).fetchall()
                if not rows: break
                cols = cols or list(rows[0].keys())
                yield t, cols, [list(r) for r in rows]
                last = tuple(rows[-1][k] for k in pk)
                if len(rows) < n: break


def replace_all(items):
    """items: iterator of ('table', cols, rows) batches, validated by the caller. Deletes everything, inserts the batches, in ONE transaction:
    any error rolls the database back to what it was."""
    try: _replace_all(items)
    except DatabaseError as e: raise BABadRequestError(BAErrorsConstants.errors.database.doesNotFit, message=str(readable(e)))


def _replace_all(items):
    with tx() as c:
        for t in EPHEMERAL + TABLES[::-1]: c.execute(f"{BASqlConstants.DELETE_FRAGMENT}{t}")
        c.execute(BASqlConstants.DELETE_EXCHANGE_PAIR_MAPPING)
        real = {}                                                  # the columns this schema really has, per table
        for r in c.execute(BASqlConstants.SELECT_TABLE_COLUMNS): real.setdefault(r[0], set()).add(r[1])
        for t, cols, rows in items:
            if t not in TABLES or not all(_NAME.match(x) for x in cols): raise BABadRequestError(BAErrorsConstants.errors.database.unexpectedTable, table=t)
            width, keep = len(cols), [i for i, x in enumerate(cols) if x in real.get(t, ())]
            cols = [cols[i] for i in keep]                         # a backup of an older schema names columns this schema dropped: they are skipped
            if not cols: continue
            per = max(1, 20000 // max(1, len(cols))); per = min(per, 500)
            for i in range(0, len(rows), per):
                chunk = rows[i:i + per]
                if any(len(r) != width for r in chunk): raise BABadRequestError(BAErrorsConstants.errors.database.rowWidth, table=t)
                part = [[r[j] for j in keep] for r in chunk]
                c.execute(f"{BASqlConstants.INSERT_FRAGMENT}{t}{BAPatternConstants.OPEN_PAREN}{BAPatternConstants.COMMA_SPACE.join(cols)}{BASqlConstants.SQL_FRAGMENT_4}" + BAPatternConstants.COMMA.join(BAPatternConstants.OPEN_PAREN + BAPatternConstants.COMMA.join(BAPatternConstants.SQL_PLACEHOLDER * len(cols)) + BAPatternConstants.CLOSE_PAREN for _ in part), [v for r in part for v in r])
        for t in TABLES:                                           # explicit ids were inserted: move every identity sequence past them
            if t not in PK: c.execute(f"{BASqlConstants.SELECT_FRAGMENT_5}{t}{BASqlConstants.SQL_FRAGMENT}{t}{BASqlConstants.SQL_FRAGMENT_5}{t}{BAPatternConstants.CLOSE_PAREN_TWICE}")
