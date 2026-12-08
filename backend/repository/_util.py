import time

from ..strings import T
from ..util.errors import BadRequest, NotFound

WHAT = {"users": T.errors.common.what.user, "pairs": T.errors.common.what.pair, "exchanges": T.errors.common.what.exchange,
        "pair_markets": T.errors.common.what.market, "accounts": T.errors.common.what.account, "tokens": T.errors.common.what.token,
        "watchlist": T.errors.common.what.watch, "opportunities": T.errors.common.what.watch, "reports": T.errors.common.what.report}


def now():
    return int(time.time() * 1000)


def need(c, table, rid):
    """Row `rid` of `table` or NotFound (the text names the table's noun)."""
    r = c.execute(f"SELECT * FROM {table} WHERE id=?", (rid,)).fetchone()
    if not r: raise NotFound(T.errors.common.notFound, what=WHAT[table], id=rid)
    return r


def readable(e):
    """Constraint/trigger failures from the schema -> BadRequest with a key (the controller layer turns it into a 400). PostgreSQL's own message is
    used only for an error code this function does not know."""
    code = getattr(e, "sqlstate", None)
    if code == "23505": return BadRequest(T.errors.db.duplicate, constraint=e.diag.constraint_name) if e.diag.constraint_name else BadRequest(T.errors.db.duplicateUnnamed)
    if code == "23514": return BadRequest(T.errors.db.invalid, constraint=e.diag.constraint_name) if e.diag.constraint_name else BadRequest(T.errors.db.other, message=e.diag.message_primary)
    if code == "23503": return BadRequest(T.errors.db.reference)
    return BadRequest(T.errors.db.other, message=(e.diag.message_primary or str(e)) if code else str(e))
