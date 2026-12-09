"""Cross-exchange opportunities. The table used to be `watchlist`; the API keeps its old field names (pair_id,
exchange_ids, min_gap_bps) so the existing UI and history/report code keep working, plus `type`."""
from ..database import DatabaseError, tx
from ..entity import Watch
from .BARepositoryUtil import need, now, readable
from ..common.constants.BAErrorsConstants import BAErrorsConstants

from ..common.dependencies.errors import BABadRequestError
from ..common.constants.BADatabaseConstants import BADatabaseConstants
from ..common.constants.BAFieldConstants import BAFieldConstants
from ..common.constants.BASqlConstants import BASqlConstants

_SQL = BASqlConstants.SELECT_CROSS_WATCHES


def _links(c, wid=None):
    """{opportunity_id: sorted [exchange_id]} from cross_opportunity_exchanges (one opportunity, or all)."""
    q, a = (BASqlConstants.SELECT_CROSS_OPPORTUNITY_EXCHANGES, ()) if wid is None else (BASqlConstants.SELECT_CROSS_OPPORTUNITY_EXCHANGES_FILTERED, (wid,))
    out = {}
    for r in c.execute(q + BASqlConstants.ORDER_3, a): out.setdefault(r[BAFieldConstants.OPPORTUNITY_ID], []).append(r[BAFieldConstants.EXCHANGE_ID])
    return out


def _watch(r, links): return Watch.from_row(r, exchange_ids=links.get(r[BAFieldConstants.ID], []))


def _check(c, pair_id, exchange_ids):
    """Every id must be an exchange where the pair has a market (exchange_pair_mapping); the trigger is the backstop."""
    ok = {r[BAFieldConstants.EXCHANGE_ID] for r in c.execute(BASqlConstants.SELECT_EXCHANGE_PAIR_MAPPING_BY_PAIR, (pair_id,))}
    if not set(exchange_ids) <= ok: raise BABadRequestError(BAErrorsConstants.errors.watchlist.badExchanges)


def list_all(user_id=None):
    with tx() as c:
        links = _links(c)
        return [_watch(r, links) for r in c.execute(_SQL + BASqlConstants.WHERE_ORDERED_2, (user_id, user_id))]


def get(wid):
    with tx() as c:
        r = c.execute(_SQL + BASqlConstants.WHERE_5, (wid,)).fetchone()
        return _watch(r, _links(c, wid)) if r else None


def add(user_id, pair_id, exchange_ids, min_gap_bps=0.0):
    """exchange_ids: sorted unique ints (validated by the service); links are written in the same transaction."""
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_USERS, user_id); need(c, BADatabaseConstants.TABLE_PAIRS, pair_id)
        _check(c, pair_id, exchange_ids)
        try:
            i = c.execute(BASqlConstants.INSERT_OPPORTUNITIES, (user_id, min_gap_bps, now())).lastrowid
            c.execute(BASqlConstants.INSERT_CROSS_OPPORTUNITIES, (i, pair_id))
            for e in exchange_ids: c.execute(BASqlConstants.INSERT_CROSS_OPPORTUNITY_EXCHANGES, (i, e))
        except DatabaseError as e: raise readable(e)
    return get(i)


def update(wid, exchange_ids=None, min_gap_bps=None, enabled=None):
    with tx() as c:
        need(c, BADatabaseConstants.TABLE_OPPORTUNITIES, wid)
        pair = c.execute(BASqlConstants.SELECT_CROSS_OPPORTUNITIES_FILTERED, (wid,)).fetchone()
        if not pair: raise BABadRequestError(BAErrorsConstants.errors.watchlist.badExchanges)
        try:
            if exchange_ids is not None:
                _check(c, pair[BAFieldConstants.PAIR_ID], exchange_ids)
                have = set(_links(c, wid).get(wid, []))
                for e in exchange_ids:                     # add first: removing the last link would delete the opportunity
                    if e not in have: c.execute(BASqlConstants.INSERT_CROSS_OPPORTUNITY_EXCHANGES, (wid, e))
                for e in have - set(exchange_ids): c.execute(BASqlConstants.DELETE_CROSS_OPPORTUNITY_EXCHANGES_FILTERED, (wid, e))
            if min_gap_bps is not None: c.execute(BASqlConstants.UPDATE_OPPORTUNITIES_BY_ID_2, (min_gap_bps, wid))
            if enabled is not None: c.execute(BASqlConstants.UPDATE_OPPORTUNITIES_BY_ID, (int(bool(enabled)), wid))
        except DatabaseError as e: raise readable(e)
    return get(wid)


def delete(wid):
    with tx() as c: need(c, BADatabaseConstants.TABLE_OPPORTUNITIES, wid); c.execute(BASqlConstants.DELETE_OPPORTUNITIES_BY_ID, (wid,))
