from ..db import DatabaseError, tx
from ..entity import TriangleWatch
from ._util import need, now, readable

_SQL = """SELECT o.id, o.user_id, t.exchange_id, t.market_1_id, t.market_2_id, t.market_3_id,
                 o.min_net_bps, o.enabled, o.created_at, e.name AS exchange
            FROM opportunities o
            JOIN triangular_opportunities t ON t.opportunity_id=o.id
            JOIN exchanges e ON e.id=t.exchange_id"""


def list_all(user_id=None, enabled_only=False):
    q = _SQL + " WHERE (? IS NULL OR o.user_id=?)" + (" AND o.enabled=1 AND e.enabled=1" if enabled_only else "") + " ORDER BY o.id"
    with tx() as c: return [TriangleWatch.from_row(r) for r in c.execute(q, (user_id, user_id))]


def get(tid):
    with tx() as c:
        r = c.execute(_SQL + " WHERE o.id=?", (tid,)).fetchone()
        return TriangleWatch.from_row(r) if r else None


def add(user_id, exchange_id, market_ids, min_net_bps):
    with tx() as c:
        need(c, "users", user_id); need(c, "exchanges", exchange_id)
        try:
            i = c.execute("INSERT INTO opportunities(user_id, type, min_net_bps, created_at) VALUES(?, 'triangular', ?, ?)",
                          (user_id, min_net_bps, now())).lastrowid
            c.execute("INSERT INTO triangular_opportunities(opportunity_id, exchange_id, market_1_id, market_2_id, market_3_id) VALUES(?,?,?,?,?)",
                      (i, exchange_id, *market_ids))
        except DatabaseError as e: raise readable(e)
    return get(i)


def update(tid, min_net_bps=None, enabled=None):
    with tx() as c:
        need(c, "opportunities", tid)
        try:
            if min_net_bps is not None: c.execute("UPDATE opportunities SET min_net_bps=? WHERE id=?", (min_net_bps, tid))
            if enabled is not None: c.execute("UPDATE opportunities SET enabled=? WHERE id=?", (int(bool(enabled)), tid))
        except DatabaseError as e: raise readable(e)
    return get(tid)


def delete(tid):
    with tx() as c: need(c, "opportunities", tid); c.execute("DELETE FROM opportunities WHERE id=?", (tid,))
