from ..database import IntegrityError, tx
from ..entity import Token
from .BARepositoryUtil import need, now, readable
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_SQL = BASqlConstants.SELECT_PAIR_MARKETS_FILTERED_COUNT


def list_all():
    with tx() as c: return [Token.from_row(r) for r in c.execute(_SQL + BASqlConstants.ORDER_5)]


def get(tid):
    with tx() as c:
        r = c.execute(_SQL + BASqlConstants.WHERE_7, (tid,)).fetchone()
        return Token.from_row(r) if r else None


def add(chain, address, symbol, decimals):
    with tx() as c:
        try: i = c.execute(BASqlConstants.INSERT_TOKENS, (chain, address, symbol, int(decimals), now())).lastrowid
        except IntegrityError as e:
            if getattr(e, BAFieldConstants.SQLSTATE, None) == BADatabaseConstants.SQLSTATE_UNIQUE: raise BABadRequestError(BAErrorsConstants.errors.tokens.exists, chain=chain)
            raise readable(e)
    return get(i)


def set_enabled(tid, enabled):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_TOKENS, tid); c.execute(BASqlConstants.UPDATE_TOKENS_BY_ID, (int(bool(enabled)), tid))
    return get(tid)


def delete(tid):
    """Deletes the token AND every market that trades it (ON DELETE CASCADE; the UI confirm says how many)."""
    with tx() as c: need(c, BADatabaseConstants.TABLE_TOKENS, tid); c.execute(BASqlConstants.DELETE_TOKENS_BY_ID, (tid,))
