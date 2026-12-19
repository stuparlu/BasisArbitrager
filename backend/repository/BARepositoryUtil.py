import time

from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError, BANotFoundError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

WHAT = {BADatabaseConstants.TABLE_USERS: BAErrorsConstants.errors.common.what.user, BADatabaseConstants.TABLE_PAIRS: BAErrorsConstants.errors.common.what.pair, BADatabaseConstants.TABLE_EXCHANGES: BAErrorsConstants.errors.common.what.exchange,
        BADatabaseConstants.TABLE_PAIR_MARKETS: BAErrorsConstants.errors.common.what.market, BADatabaseConstants.TABLE_ACCOUNTS: BAErrorsConstants.errors.common.what.account, BADatabaseConstants.TABLE_TOKENS: BAErrorsConstants.errors.common.what.token,
        BAFieldConstants.WATCHLIST: BAErrorsConstants.errors.common.what.watch, BADatabaseConstants.TABLE_OPPORTUNITIES: BAErrorsConstants.errors.common.what.watch, BADatabaseConstants.TABLE_REPORTS: BAErrorsConstants.errors.common.what.report,
        BADatabaseConstants.TABLE_NOTIFIERS: BAErrorsConstants.errors.common.what.notifier}


def now():
    return int(time.time() * 1000)


def need(c, table, rid):
    """Row `rid` of `table` or BANotFoundError (the text names the table's noun)."""
    r = c.execute(f"{BASqlConstants.SELECT_FRAGMENT_2}{table}{BASqlConstants.WHERE_FRAGMENT_2}", (rid,)).fetchone()
    if not r: raise BANotFoundError(BAErrorsConstants.errors.common.notFound, what=WHAT[table], id=rid)
    return r


def readable(e):
    """Constraint/trigger failures from the schema -> BABadRequestError with a key (the controller layer turns it into a 400). PostgreSQL's own message is
    used only for an error code this function does not know."""
    code = getattr(e, BAFieldConstants.SQLSTATE, None)
    if code == BADatabaseConstants.SQLSTATE_UNIQUE: return BABadRequestError(BAErrorsConstants.errors.db.duplicate, constraint=e.diag.constraint_name) if e.diag.constraint_name else BABadRequestError(BAErrorsConstants.errors.db.duplicateUnnamed)
    if code == BADatabaseConstants.SQLSTATE_CHECK: return BABadRequestError(BAErrorsConstants.errors.db.invalid, constraint=e.diag.constraint_name) if e.diag.constraint_name else BABadRequestError(BAErrorsConstants.errors.db.other, message=e.diag.message_primary)
    if code == BADatabaseConstants.SQLSTATE_FOREIGN_KEY: return BABadRequestError(BAErrorsConstants.errors.db.reference)
    return BABadRequestError(BAErrorsConstants.errors.db.other, message=(e.diag.message_primary or str(e)) if code else str(e))
