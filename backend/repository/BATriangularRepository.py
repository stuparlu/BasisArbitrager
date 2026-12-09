from ..database import DatabaseError, tx
from ..entity import TriangleWatch
from .BARepositoryUtil import need, now, readable
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BAPatternConstants import BAPatternConstants
from ..common.constants.BASqlConstants import BASqlConstants

_SQL = BASqlConstants.SELECT_TRIANGLES


def list_all(user_id=None, enabled_only=False):
    q = _SQL + BASqlConstants.WHERE + (BAFieldConstants.AND_O_ENABLED_1_AND_E_ENABLED_1 if enabled_only else BAPatternConstants.EMPTY) + BASqlConstants.ORDER_2
    with tx() as c: return [TriangleWatch.from_row(r) for r in c.execute(q, (user_id, user_id))]


def get(tid):
    with tx() as c:
        r = c.execute(_SQL + BASqlConstants.WHERE_5, (tid,)).fetchone()
        return TriangleWatch.from_row(r) if r else None


def add(user_id, exchange_id, market_ids, min_net_bps):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, user_id); need(c, BADatabaseConstants.TABLE_EXCHANGES, exchange_id)
        try:
            i = c.execute(BASqlConstants.INSERT_OPPORTUNITIES_2,
                          (user_id, min_net_bps, now())).lastrowid
            c.execute(BASqlConstants.INSERT_TRIANGULAR_OPPORTUNITIES,
                      (i, exchange_id, *market_ids))
        except DatabaseError as e: raise readable(e)
    return get(i)


def update(tid, min_net_bps=None, enabled=None):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_OPPORTUNITIES, tid)
        try:
            if min_net_bps is not None: c.execute(BASqlConstants.UPDATE_OPPORTUNITIES_BY_ID_2, (min_net_bps, tid))
            if enabled is not None: c.execute(BASqlConstants.UPDATE_OPPORTUNITIES_BY_ID, (int(bool(enabled)), tid))
        except DatabaseError as e: raise readable(e)
    return get(tid)


def delete(tid):
    with tx() as c: need(c, BADatabaseConstants.TABLE_OPPORTUNITIES, tid); c.execute(BASqlConstants.DELETE_OPPORTUNITIES_BY_ID, (tid,))
