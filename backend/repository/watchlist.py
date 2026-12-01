from ..db import DatabaseError, tx
from ..entity import Watch
from ._util import need, now, readable

_SQL = "SELECT w.*, p.base_symbol || '/' || p.quote_symbol AS pair FROM watchlist w JOIN pairs p ON p.id=w.pair_id"
_BAD_EXCHANGES = "exchange_ids must be exchanges where the pair has a market"


def _links(c, wid=None):
    """{watchlist_id: sorted [exchange_id]} from watchlist_exchanges (one watch, or all)."""
    q, a = ("SELECT watchlist_id, exchange_id FROM watchlist_exchanges", ()) if wid is None else ("SELECT watchlist_id, exchange_id FROM watchlist_exchanges WHERE watchlist_id=?", (wid,))
    out = {}
    for r in c.execute(q + " ORDER BY watchlist_id, exchange_id", a): out.setdefault(r["watchlist_id"], []).append(r["exchange_id"])
    return out


def _watch(r, links): return Watch.from_row(r, exchange_ids=links.get(r["id"], []))


def _check(c, pair_id, exchange_ids):
    """Every id must be an exchange where the pair has a market (exchange_pair_mapping); the composite FK is the backstop."""
    ok = {r["exchange_id"] for r in c.execute("SELECT exchange_id FROM exchange_pair_mapping WHERE pair_id=?", (pair_id,))}
    if not set(exchange_ids) <= ok: raise ValueError(_BAD_EXCHANGES)


def list_all(user_id=None):
    with tx() as c:
        links = _links(c)
        return [_watch(r, links) for r in c.execute(_SQL + " WHERE (? IS NULL OR w.user_id=?) ORDER BY w.id", (user_id, user_id))]


def get(wid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE w.id=?", (wid,)).fetchone()
        return _watch(r, _links(c, wid)) if r else None


def add(user_id, pair_id, exchange_ids, min_gap_bps=0.0):
    """exchange_ids: sorted unique ints (validated by the service); stored as watchlist_exchanges rows in the same transaction."""
    with tx() as c:
        need(c, "users", user_id, "user"); need(c, "pairs", pair_id, "pair")
        _check(c, pair_id, exchange_ids)
        try:
            i = c.execute("INSERT INTO watchlist(user_id, pair_id, min_gap_bps, created_at) VALUES(?,?,?,?)", (user_id, pair_id, min_gap_bps, now())).lastrowid
            for e in exchange_ids: c.execute("INSERT INTO watchlist_exchanges(watchlist_id, pair_id, exchange_id) VALUES(?,?,?)", (i, pair_id, e))
        except DatabaseError as e: raise readable(e)
    return get(i)


def update(wid, exchange_ids=None, min_gap_bps=None, enabled=None):
    with tx() as c:
        w = need(c, "watchlist", wid, "watch")
        try:
            if exchange_ids is not None:
                _check(c, w["pair_id"], exchange_ids)
                have = set(_links(c, wid).get(wid, []))
                for e in exchange_ids:                     # add first: removing the last link would delete the watch
                    if e not in have: c.execute("INSERT INTO watchlist_exchanges(watchlist_id, pair_id, exchange_id) VALUES(?,?,?)", (wid, w["pair_id"], e))
                for e in have - set(exchange_ids): c.execute("DELETE FROM watchlist_exchanges WHERE watchlist_id=? AND exchange_id=?", (wid, e))
            if min_gap_bps is not None: c.execute("UPDATE watchlist SET min_gap_bps=? WHERE id=?", (min_gap_bps, wid))
            if enabled is not None: c.execute("UPDATE watchlist SET enabled=? WHERE id=?", (int(bool(enabled)), wid))
        except DatabaseError as e: raise readable(e)
    return get(wid)


def delete(wid):
    with tx() as c: need(c, "watchlist", wid, "watch"); c.execute("DELETE FROM watchlist WHERE id=?", (wid,))
