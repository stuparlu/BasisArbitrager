"""Cross-exchange opportunities. The table used to be `watchlist`; the API keeps its old field names (pair_id,
exchange_ids, min_gap_bps) so the existing UI and history/report code keep working, plus `type`."""
from ..db import DatabaseError, tx
from ..entity import Watch
from ._util import need, now, readable
from ..strings import T
from ..util.errors import BadRequest

_SQL = """SELECT o.id, o.user_id, o.type, c.pair_id, o.min_net_bps AS min_gap_bps, o.enabled, o.created_at,
                 p.base_symbol || '/' || p.quote_symbol AS pair
            FROM opportunities o JOIN cross_opportunities c ON c.opportunity_id=o.id JOIN pairs p ON p.id=c.pair_id"""


def _links(c, wid=None):
    """{opportunity_id: sorted [exchange_id]} from cross_opportunity_exchanges (one opportunity, or all)."""
    q, a = ("SELECT opportunity_id, exchange_id FROM cross_opportunity_exchanges", ()) if wid is None else ("SELECT opportunity_id, exchange_id FROM cross_opportunity_exchanges WHERE opportunity_id=?", (wid,))
    out = {}
    for r in c.execute(q + " ORDER BY opportunity_id, exchange_id", a): out.setdefault(r["opportunity_id"], []).append(r["exchange_id"])
    return out


def _watch(r, links): return Watch.from_row(r, exchange_ids=links.get(r["id"], []))


def _check(c, pair_id, exchange_ids):
    """Every id must be an exchange where the pair has a market (exchange_pair_mapping); the trigger is the backstop."""
    ok = {r["exchange_id"] for r in c.execute("SELECT exchange_id FROM exchange_pair_mapping WHERE pair_id=?", (pair_id,))}
    if not set(exchange_ids) <= ok: raise BadRequest(T.errors.watchlist.badExchanges)


def list_all(user_id=None):
    with tx() as c:
        links = _links(c)
        return [_watch(r, links) for r in c.execute(_SQL + " WHERE (? IS NULL OR o.user_id=?) ORDER BY o.id", (user_id, user_id))]


def get(wid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE o.id=?", (wid,)).fetchone()
        return _watch(r, _links(c, wid)) if r else None


def add(user_id, pair_id, exchange_ids, min_gap_bps=0.0):
    """exchange_ids: sorted unique ints (validated by the service); links are written in the same transaction."""
    with tx() as c:
        need(c, "users", user_id); need(c, "pairs", pair_id)
        _check(c, pair_id, exchange_ids)
        try:
            i = c.execute("INSERT INTO opportunities(user_id, type, min_net_bps, created_at) VALUES(?, 'cross', ?, ?)", (user_id, min_gap_bps, now())).lastrowid
            c.execute("INSERT INTO cross_opportunities(opportunity_id, pair_id) VALUES(?,?)", (i, pair_id))
            for e in exchange_ids: c.execute("INSERT INTO cross_opportunity_exchanges(opportunity_id, exchange_id) VALUES(?,?)", (i, e))
        except DatabaseError as e: raise readable(e)
    return get(i)


def update(wid, exchange_ids=None, min_gap_bps=None, enabled=None):
    with tx() as c:
        need(c, "opportunities", wid)
        pair = c.execute("SELECT pair_id FROM cross_opportunities WHERE opportunity_id=?", (wid,)).fetchone()
        if not pair: raise BadRequest(T.errors.watchlist.badExchanges)
        try:
            if exchange_ids is not None:
                _check(c, pair["pair_id"], exchange_ids)
                have = set(_links(c, wid).get(wid, []))
                for e in exchange_ids:                     # add first: removing the last link would delete the opportunity
                    if e not in have: c.execute("INSERT INTO cross_opportunity_exchanges(opportunity_id, exchange_id) VALUES(?,?)", (wid, e))
                for e in have - set(exchange_ids): c.execute("DELETE FROM cross_opportunity_exchanges WHERE opportunity_id=? AND exchange_id=?", (wid, e))
            if min_gap_bps is not None: c.execute("UPDATE opportunities SET min_net_bps=? WHERE id=?", (min_gap_bps, wid))
            if enabled is not None: c.execute("UPDATE opportunities SET enabled=? WHERE id=?", (int(bool(enabled)), wid))
        except DatabaseError as e: raise readable(e)
    return get(wid)


def delete(wid):
    with tx() as c: need(c, "opportunities", wid); c.execute("DELETE FROM opportunities WHERE id=?", (wid,))
