import json

from ..db import DatabaseError, tx
from ..entity import Watch
from ._util import need, now, readable

_SQL = "SELECT w.*, p.base_symbol || '/' || p.quote_symbol AS pair FROM watchlist w JOIN pairs p ON p.id=w.pair_id"


def _watch(r): return Watch.from_row(r, exchange_ids=json.loads(r["exchange_ids"]))


def list_all(user_id=None):
    with tx() as c: return [_watch(r) for r in c.execute(_SQL + " WHERE (? IS NULL OR w.user_id=?) ORDER BY w.id", (user_id, user_id))]


def get(wid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE w.id=?", (wid,)).fetchone()
        return _watch(r) if r else None


def add(user_id, pair_id, exchange_ids, min_gap_bps=0.0):
    """exchange_ids: sorted unique ints (validated by the service); stored as a JSON array."""
    with tx() as c:
        need(c, "users", user_id, "user"); need(c, "pairs", pair_id, "pair")
        try: i = c.execute("INSERT INTO watchlist(user_id, pair_id, exchange_ids, min_gap_bps, created_at) VALUES(?,?,?,?,?)", (user_id, pair_id, json.dumps(exchange_ids), min_gap_bps, now())).lastrowid
        except DatabaseError as e: raise readable(e)
    return get(i)


def update(wid, exchange_ids=None, min_gap_bps=None, enabled=None):
    with tx() as c:
        need(c, "watchlist", wid, "watch")
        try:
            if exchange_ids is not None: c.execute("UPDATE watchlist SET exchange_ids=? WHERE id=?", (json.dumps(exchange_ids), wid))
            if min_gap_bps is not None: c.execute("UPDATE watchlist SET min_gap_bps=? WHERE id=?", (min_gap_bps, wid))
            if enabled is not None: c.execute("UPDATE watchlist SET enabled=? WHERE id=?", (int(bool(enabled)), wid))
        except DatabaseError as e: raise readable(e)
    return get(wid)


def delete(wid):
    with tx() as c: need(c, "watchlist", wid, "watch"); c.execute("DELETE FROM watchlist WHERE id=?", (wid,))
