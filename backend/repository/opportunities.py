"""Read models for every opportunity type: the base row plus the markets it needs quoted."""
from ..db import tx
from . import quotes


def _base():
    return """SELECT o.id, o.user_id, o.type, o.min_net_bps, o.enabled, o.created_at,
                     c.pair_id, p.base_symbol || '/' || p.quote_symbol AS pair,
                     t.exchange_id, e.name AS exchange, t.market_1_id, t.market_2_id, t.market_3_id
                FROM opportunities o
                LEFT JOIN cross_opportunities c ON c.opportunity_id=o.id
                LEFT JOIN pairs p ON p.id=c.pair_id
                LEFT JOIN triangular_opportunities t ON t.opportunity_id=o.id
                LEFT JOIN exchanges e ON e.id=t.exchange_id"""


def _markets(r, links):
    """Cross: the pair's enabled markets on the selected enabled exchanges. Triangular: exactly its three markets."""
    if r["type"] == "cross":
        if not r["pair"]: return []
        base, _, quote = r["pair"].partition("/")
        ms = [dict(m, base_symbol=base, quote_symbol=quote) for m in quotes.markets_with_quotes(r["pair_id"])]
        return [m for m in ms if m["exchange_id"] in links.get(r["id"], [])]
    return [m for m in (quotes.get_market(i) for i in (r["market_1_id"], r["market_2_id"], r["market_3_id"])) if m]


def _links(c, oid=None):
    q = "SELECT opportunity_id, exchange_id FROM cross_opportunity_exchanges" + ("" if oid is None else " WHERE opportunity_id=?")
    out = {}
    for r in c.execute(q + " ORDER BY opportunity_id, exchange_id", () if oid is None else (oid,)): out.setdefault(r["opportunity_id"], []).append(r["exchange_id"])
    return out


def _row(r, links):
    d = dict(r)
    if d["type"] == "cross": d["exchange_ids"] = links.get(d["id"], [])
    else: d["market_ids"] = [d["market_1_id"], d["market_2_id"], d["market_3_id"]]
    d["markets"] = _markets(d, links)
    return d


def list_all(user_id=None, type=None, enabled_only=False):
    with tx() as c:
        links = _links(c)
        rows = c.execute(_base() + """ WHERE (? IS NULL OR o.user_id=?) AND (? IS NULL OR o.type=?)"""
                         + (" AND o.enabled=1" if enabled_only else "") + " ORDER BY o.id",
                         (user_id, user_id, type, type)).fetchall()
        return [_row(r, links) for r in rows]


def get(oid):
    with tx() as c:
        r = c.execute(_base() + " WHERE o.id=?", (oid,)).fetchone()
        return _row(r, _links(c)) if r else None
